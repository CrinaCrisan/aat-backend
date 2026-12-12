"""Start / stop ședință, preluare confirmată, grupuri și semnalări automate."""
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DB

from app.models import (Appointment, AppointmentStatus, Child, ExceptionCase,
                        ExceptionStatus, ExceptionType, Group, Session,
                        SessionStatus, User)
from app.timeutil import hm, local, now, stored

# --- praguri pentru semnalări (coordonatorul verifică) ---
SHORT_SESSION = timedelta(minutes=3)      # start și stop foarte apropiate
SERIES_WINDOW = timedelta(minutes=10)     # fereastra pentru „rapid în serie”
SERIES_COUNT = 3                          # atâtea opriri în fereastră = serie suspectă
EARLY_START = timedelta(minutes=15)       # cât de devreme se poate porni fără confirmare


def _conflict(code: str, message: str, **extra):
    raise HTTPException(409, {"code": code, "message": message, **extra})


def _flag(db: DB, session: Session, kind: ExceptionType, reason: str, user_id: int | None,
          related_id: int | None = None) -> ExceptionCase:
    e = ExceptionCase(type=kind, session_id=session.id, related_session_id=related_id,
                      reason=reason, created_by=user_id)
    db.add(e)
    return e


def has_pending(db: DB, session_id: int) -> bool:
    return db.scalar(select(ExceptionCase.id).where(
        ExceptionCase.session_id == session_id,
        ExceptionCase.status == ExceptionStatus.IN_ASTEPTARE).limit(1)) is not None


def _close(db: DB, s: Session, moment) -> None:
    s.end_real = moment
    if s.appointment_id:
        appt = db.get(Appointment, s.appointment_id)
        if appt and appt.status == AppointmentStatus.PLANIFICAT:
            appt.status = AppointmentStatus.EFECTUAT


def _settle(db: DB, s: Session) -> None:
    """Ședința închisă: de verificat dacă are excepții deschise, altfel închisă."""
    if s.status == SessionStatus.ANULATA:
        return
    db.flush()
    s.status = SessionStatus.NECESITA_VERIFICARE if has_pending(db, s.id) else SessionStatus.INCHISA


def group_unit(db: DB, appt: Appointment) -> list[Appointment]:
    """Programările care pornesc împreună: toți copiii grupului, la același terapeut și oră."""
    if not appt.group_id:
        return [appt]
    rows = db.scalars(select(Appointment).where(
        Appointment.group_id == appt.group_id,
        Appointment.therapist_id == appt.therapist_id,
        Appointment.start_planned == appt.start_planned,
        Appointment.status == AppointmentStatus.PLANIFICAT,
    ).order_by(Appointment.id)).all()
    started = set(db.scalars(select(Session.appointment_id).where(
        Session.appointment_id.in_([a.id for a in rows]),
        Session.status != SessionStatus.ANULATA)))
    unit = [a for a in rows if a.id not in started]
    return unit or [appt]


def start(db: DB, user: User, appointment_id: int, takeover: bool, reason: str | None,
          confirm_outside_schedule: bool = False) -> Session:
    appt = db.get(Appointment, appointment_id)
    if not appt or appt.therapist_id != user.id:
        raise HTTPException(404, "Programare inexistentă")
    if appt.status != AppointmentStatus.PLANIFICAT:
        _conflict("NU_E_PLANIFICATA", "Programarea nu mai este planificată (efectuată, anulată sau absență).")
    if db.scalar(select(Session.id).where(Session.appointment_id == appt.id,
                                          Session.status != SessionStatus.ANULATA).limit(1)):
        _conflict("DEJA_PORNITA", "Ședința pentru această programare a fost deja pornită.")

    moment = now()
    start_p, end_p = stored(appt.start_planned), stored(appt.end_planned)
    if local(start_p).date() != local(moment).date():
        _conflict("NU_E_AZI", "Poți porni doar ședințele programate azi.")

    unit = group_unit(db, appt)
    group_key = None
    if appt.group_id:
        group = db.get(Group, appt.group_id)
        if not group or not group.approved:
            _conflict("GRUP_NEAPROBAT", "Grupul nu este aprobat de coordonator.")
        if len(unit) > 1:
            group_key = f"g{appt.group_id}-t{user.id}-{local(start_p):%Y%m%d%H%M}"
    child_ids = {a.child_id for a in unit}

    # terapeutul nu poate avea altă ședință activă, cu alt copil
    mine = db.scalars(select(Session).where(Session.therapist_id == user.id,
                                            Session.status == SessionStatus.ACTIVA)).all()
    other = [s for s in mine if s.child_id not in child_ids]
    if other:
        name = db.get(Child, other[0].child_id).full_name
        _conflict("ALTA_SEDINTA_ACTIVA", f"Ai deja o ședință activă cu {name}. Oprește-o întâi.")

    # ora din zi: prea devreme sau după finalul programat cere confirmare și se semnalează
    outside = moment < start_p - EARLY_START or moment >= end_p
    if outside and not confirm_outside_schedule:
        _conflict("IN_AFARA_ORARULUI",
                  f"Ședința este programată {hm(start_p)}–{hm(end_p)}, acum este {hm(moment)}. "
                  "Dacă o pornești, coordonatorul va verifica.",
                  planned_start=start_p.isoformat(), planned_end=end_p.isoformat())

    # ședințe rămase deschise pentru acești copii
    open_sessions = db.scalars(select(Session).where(
        Session.child_id.in_(child_ids), Session.status == SessionStatus.ACTIVA,
    ).with_for_update()).all()
    if open_sessions:
        details = [{
            "session_id": s.id,
            "child": db.get(Child, s.child_id).full_name,
            "therapist": db.get(User, s.therapist_id).full_name,
            "same_therapist": s.therapist_id == user.id,
            "start_real": stored(s.start_real).isoformat(),
        } for s in open_sessions]
        if not takeover:
            _conflict("SEDINTA_DESCHISA", "Ședința anterioară este încă deschisă", open=details,
                      session_id=details[0]["session_id"], start_real=details[0]["start_real"])
        if not (reason or "").strip():
            raise HTTPException(422, "Motivul este obligatoriu la preluare")
        for s in open_sessions:
            _close(db, s, moment)
            s.status = SessionStatus.NECESITA_VERIFICARE  # eliberează indexul „o ședință activă”
        db.flush()

    created: list[Session] = []
    for a in unit:
        s = Session(appointment_id=a.id, child_id=a.child_id, therapist_id=user.id,
                    group_id=a.group_id, group_activity_key=group_key,
                    start_real=moment, status=SessionStatus.ACTIVA)
        db.add(s)
        created.append(s)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        _conflict("COPIL_ACTIV", "Copilul are deja o ședință activă.")

    by_child = {s.child_id: s for s in created}
    for old in open_sessions:
        new = by_child.get(old.child_id)
        _flag(db, old, ExceptionType.PRELUARE_CONFIRMATA, reason.strip(), user.id,
              related_id=new.id if new else None)
    if outside:
        for s in created:
            _flag(db, s, ExceptionType.START_AFARA_ORARULUI,
                  f"Pornită la {hm(moment)}, programată {hm(start_p)}–{hm(end_p)}", user.id)
    db.commit()
    return by_child.get(appt.child_id) or created[0]


def _flag_rapid(db: DB, s: Session, user: User, moment) -> None:
    duration = stored(s.end_real) - stored(s.start_real)
    if duration < SHORT_SESSION:
        sec = int(duration.total_seconds())
        _flag(db, s, ExceptionType.START_STOP_RAPID,
              f"Ședință foarte scurtă: {sec // 60} min {sec % 60:02d} s", user.id)


def _flag_series(db: DB, user: User, moment) -> None:
    recent = db.scalars(select(Session).where(
        Session.therapist_id == user.id,
        Session.end_real.is_not(None),
        Session.end_real >= moment - SERIES_WINDOW,
        Session.status != SessionStatus.ANULATA)).all()
    activities = {s.group_activity_key or f"s{s.id}" for s in recent}
    if len(activities) < SERIES_COUNT:
        return
    flagged = set(db.scalars(select(ExceptionCase.session_id).where(
        ExceptionCase.session_id.in_([s.id for s in recent]),
        ExceptionCase.type == ExceptionType.START_STOP_RAPID)))
    reason = (f"Start/stop rapid în serie: {len(activities)} ședințe oprite în "
              f"{int(SERIES_WINDOW.total_seconds() // 60)} minute")
    for s in recent:
        if s.id not in flagged:
            _flag(db, s, ExceptionType.START_STOP_RAPID, reason, user.id)
        if s.status == SessionStatus.INCHISA:
            s.status = SessionStatus.NECESITA_VERIFICARE


def stop(db: DB, user: User, session_id: int) -> Session:
    s = db.get(Session, session_id, with_for_update=True)
    if not s or s.therapist_id != user.id:
        raise HTTPException(404, "Ședință inexistentă")
    if s.status != SessionStatus.ACTIVA:
        _conflict("DEJA_OPRITA", "Ședința este deja închisă.")

    # la grup, Stop închide ședințele tuturor copiilor (o singură oră de activitate)
    together = [s]
    if s.group_activity_key:
        together = db.scalars(select(Session).where(
            Session.group_activity_key == s.group_activity_key,
            Session.therapist_id == user.id,
            Session.status == SessionStatus.ACTIVA).with_for_update()).all()

    moment = now()
    for x in together:
        _close(db, x, moment)
        _flag_rapid(db, x, user, moment)
    db.flush()
    _flag_series(db, user, moment)
    for x in together:
        _settle(db, x)
    db.commit()
    return s


def close_by_coordinator(db: DB, coordinator: User, session_id: int, end_real, reason: str) -> Session:
    """Ședință uitată deschisă, fără preluare (ex. ultima din zi): o închide coordonatorul."""
    s = db.get(Session, session_id, with_for_update=True)
    if not s:
        raise HTTPException(404, "Ședință inexistentă")
    if s.status != SessionStatus.ACTIVA:
        _conflict("DEJA_OPRITA", "Ședința este deja închisă.")
    moment = now()
    end = stored(end_real) if end_real else moment
    if end <= stored(s.start_real) or end > moment:
        raise HTTPException(422, "Ora de final trebuie să fie după start și cel târziu acum.")
    _close(db, s, end)
    s.correction_reason = reason
    s.corrected_by, s.corrected_at = coordinator.id, moment
    e = _flag(db, s, ExceptionType.CORECTIE, f"Închisă de coordonator: {reason}", coordinator.id)
    e.status = ExceptionStatus.APROBAT
    e.resolved_by, e.resolved_at, e.resolution_note = coordinator.id, moment, reason
    db.flush()
    s.status = SessionStatus.INCHISA
    db.commit()
    return s

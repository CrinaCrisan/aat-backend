from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DB

from app.models import (Appointment, AppointmentStatus, ExceptionCase,
                        ExceptionType, Group, Session, SessionStatus, User)


def now():
    return datetime.now(timezone.utc)


def mark_done(db: DB, appointment_id: int | None):
    if appointment_id:
        db.get(Appointment, appointment_id).status = AppointmentStatus.EFECTUAT


def start_one(db: DB, user: User, appointment_id: int, takeover: bool, reason: str | None):
    appt = db.get(Appointment, appointment_id)
    if not appt or appt.therapist_id != user.id:
        raise HTTPException(404, "Programare inexistentă")
    if appt.status != AppointmentStatus.PLANIFICAT:
        raise HTTPException(409, "Programarea nu mai este planificată")

    # aceeași cheie pentru copiii din grup = o singură oră pentru terapeut
    group_key = None
    if appt.group_id:
        if not db.get(Group, appt.group_id).approved:
            raise HTTPException(409, "Grupul nu este aprobat")
        group_key = f"g{appt.group_id}-t{user.id}-{appt.start_planned:%Y%m%d%H%M}"

    moment = now()
    old = db.scalar(select(Session).where(
        Session.child_id == appt.child_id,
        Session.status == SessionStatus.ACTIVA).with_for_update())
    if old:
        if not takeover:
            raise HTTPException(409, {
                "code": "SEDINTA_DESCHISA",
                "message": "Ședința anterioară este încă deschisă",
                "session_id": old.id,
                "start_real": old.start_real.isoformat()})
        if not (reason or "").strip():
            raise HTTPException(422, "Motivul este obligatoriu la preluare")
        old.end_real = moment
        old.status = SessionStatus.NECESITA_VERIFICARE
        mark_done(db, old.appointment_id)
        db.flush()

    # terapeutul nu poate avea altă ședință activă, decât în același grup
    others = db.scalars(select(Session).where(
        Session.therapist_id == user.id,
        Session.status == SessionStatus.ACTIVA)).all()
    if any(group_key is None or s.group_activity_key != group_key for s in others):
        raise HTTPException(409, "Ai deja o altă ședință activă")

    new = Session(appointment_id=appt.id, child_id=appt.child_id,
                  therapist_id=user.id, group_id=appt.group_id,
                  group_activity_key=group_key, start_real=moment,
                  status=SessionStatus.ACTIVA)
    db.add(new)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Copilul are deja o ședință activă")

    if old:
        db.add(ExceptionCase(type=ExceptionType.PRELUARE_CONFIRMATA,
                             session_id=old.id, related_session_id=new.id,
                             reason=reason.strip(), created_by=user.id))
    db.flush()
    return new


def stop(db: DB, user: User, session_id: int):
    s = db.get(Session, session_id, with_for_update=True)
    if not s or s.therapist_id != user.id:
        raise HTTPException(404, "Ședință inexistentă")
    if s.status != SessionStatus.ACTIVA:
        raise HTTPException(409, "Ședința este deja închisă")

    s.end_real = now()
    s.status = SessionStatus.INCHISA
    mark_done(db, s.appointment_id)
    db.flush()

    # semnalare: sub 2 minute sau mai mult de 3 opriri în 5 minute
    recent = db.scalars(select(Session).where(
        Session.therapist_id == user.id,
        Session.end_real >= s.end_real - timedelta(minutes=5))).all()
    count = len({r.group_activity_key or r.id for r in recent})
    if s.end_real - s.start_real < timedelta(minutes=2) or count > 3:
        s.status = SessionStatus.NECESITA_VERIFICARE
        db.add(ExceptionCase(type=ExceptionType.START_STOP_RAPID,
                             session_id=s.id, created_by=user.id,
                             reason="Start/stop rapid"))
    db.commit()
    return s

def start(db: DB, user: User, appointment_id: int, takeover: bool, reason: str | None):
    first = start_one(db, user, appointment_id, takeover, reason)
    if first.group_id:
        appt = db.get(Appointment, appointment_id)
        others = db.scalars(select(Appointment).where(
            Appointment.group_id == appt.group_id,
            Appointment.therapist_id == user.id,
            Appointment.start_planned == appt.start_planned,
            Appointment.status == AppointmentStatus.PLANIFICAT,
            Appointment.id != appt.id)).all()
        for other in others:
            started = db.scalar(select(Session.id).where(
                Session.appointment_id == other.id))
            if not started:
                start_one(db, user, other.id, takeover, reason)
    db.commit()
    return first


"""Cazurile de verificat de coordonator: preluări, start/stop rapid, porniri în afara orarului."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (Appointment, AppointmentStatus, Child, ExceptionCase,
                        ExceptionStatus, Role, Session, SessionStatus, User)
from app.services.audit import audit
from app.services.sessions import has_pending
from app.services.views import EXCEPTION_LABEL
from app.timeutil import aware, minutes_between, now, stored

router = APIRouter(prefix="/exceptions", tags=["exceptions"])


class ResolveIn(BaseModel):
    note: str | None = None
    # corecții opționale, doar la aprobare; ora înregistrată inițial se păstrează
    start_real: datetime | None = None
    end_real: datetime | None = None


def _session_info(db: DB, s: Session | None, users: dict) -> dict:
    if not s:
        return {}
    appt = db.get(Appointment, s.appointment_id) if s.appointment_id else None
    return {
        "child": db.get(Child, s.child_id).full_name,
        "child_id": s.child_id,
        "therapist": users.get(s.therapist_id),
        "therapist_id": s.therapist_id,
        "session_status": s.status.value,
        "start_real": stored(s.start_real),
        "end_real": stored(s.end_real),
        "start_real_recorded": stored(s.start_real_recorded),
        "end_real_recorded": stored(s.end_real_recorded),
        "real_minutes": minutes_between(s.start_real, s.end_real),
        "planned_start": stored(appt.start_planned) if appt else None,
        "planned_end": stored(appt.end_planned) if appt else None,
        "correction_reason": s.correction_reason,
    }


@router.get("")
def list_exceptions(status: Literal["IN_ASTEPTARE", "APROBAT", "RESPINS", "REZOLVATE", "TOATE"] = "IN_ASTEPTARE",
                    limit: int = 200, db: DB = Depends(get_db),
                    user: User = Depends(require_role(Role.COORDONATOR, Role.CONDUCERE))):
    q = select(ExceptionCase).order_by(ExceptionCase.id.desc()).limit(limit)
    if status == "REZOLVATE":
        q = q.where(ExceptionCase.status != ExceptionStatus.IN_ASTEPTARE)
    elif status != "TOATE":
        q = q.where(ExceptionCase.status == ExceptionStatus(status))
    users = {u.id: u.full_name for u in db.scalars(select(User))}
    result = []
    for e in db.scalars(q):
        s = db.get(Session, e.session_id) if e.session_id else None
        related = db.get(Session, e.related_session_id) if e.related_session_id else None
        result.append({
            "id": e.id, "type": e.type.value, "type_label": EXCEPTION_LABEL.get(e.type.value, e.type.value),
            "status": e.status.value, "reason": e.reason, "created_at": stored(e.created_at),
            "created_by": users.get(e.created_by),
            "session_id": e.session_id, "related_session_id": e.related_session_id,
            "taken_over_by": users.get(related.therapist_id) if related else None,
            "taken_over_at": stored(related.start_real) if related else None,
            "resolved_by": users.get(e.resolved_by), "resolved_at": stored(e.resolved_at),
            "resolution_note": e.resolution_note,
            **_session_info(db, s, users),
        })
    return result


def _resolve(db: DB, user: User, exception_id: int, decision: ExceptionStatus, body: ResolveIn):
    e = db.get(ExceptionCase, exception_id, with_for_update=True)
    if not e:
        raise HTTPException(404, "Excepție inexistentă")
    if e.status != ExceptionStatus.IN_ASTEPTARE:
        raise HTTPException(409, "Excepția a fost deja rezolvată")
    s = db.get(Session, e.session_id, with_for_update=True) if e.session_id else None
    note = (body.note or "").strip() or None

    if body.start_real or body.end_real:
        if decision != ExceptionStatus.APROBAT or not s:
            raise HTTPException(422, "Orele se corectează doar la aprobare")
        if not note:
            raise HTTPException(422, "Corecția necesită motiv")
        if s.status == SessionStatus.ACTIVA:
            raise HTTPException(409, "Ședința e încă activă; corectează după oprire")
        new_start = aware(body.start_real) if body.start_real else stored(s.start_real)
        new_end = aware(body.end_real) if body.end_real else stored(s.end_real)
        if new_end <= new_start:
            raise HTTPException(422, "Stop-ul trebuie să fie după start")
        if new_end > now():
            raise HTTPException(422, "Ora de final nu poate fi în viitor")
        old = {"start_real": stored(s.start_real).isoformat(),
               "end_real": stored(s.end_real).isoformat() if s.end_real else None}
        # ora înregistrată la apăsare rămâne vizibilă
        if s.start_real_recorded is None and new_start != stored(s.start_real):
            s.start_real_recorded = s.start_real
        if s.end_real_recorded is None and new_end != stored(s.end_real):
            s.end_real_recorded = s.end_real
        s.start_real, s.end_real = new_start, new_end
        s.correction_reason, s.corrected_by, s.corrected_at = note, user.id, now()
        audit(db, user, "session", s.id, "CORRECT_TIMES", old,
              {"start_real": new_start.isoformat(), "end_real": new_end.isoformat()}, note)

    if decision == ExceptionStatus.RESPINS:
        if not note:
            raise HTTPException(422, "Respingerea necesită motiv")
        if s and s.status == SessionStatus.ACTIVA:
            raise HTTPException(409, "Ședința e încă activă; o poți respinge după oprire")

    e.status = decision
    e.resolved_by, e.resolved_at, e.resolution_note = user.id, now(), note
    db.flush()

    if s and decision == ExceptionStatus.RESPINS:
        # ședința respinsă nu se numără; celelalte cazuri ale ei se închid odată cu ea
        for other in db.scalars(select(ExceptionCase).where(
                ExceptionCase.session_id == s.id,
                ExceptionCase.status == ExceptionStatus.IN_ASTEPTARE)):
            other.status, other.resolved_by, other.resolved_at = ExceptionStatus.RESPINS, user.id, now()
            other.resolution_note = f"Respinsă odată cu cazul #{e.id}"
        s.status = SessionStatus.ANULATA
        appt = db.get(Appointment, s.appointment_id) if s.appointment_id else None
        if appt and appt.status == AppointmentStatus.EFECTUAT:
            valid = db.scalar(select(Session.id).where(
                Session.appointment_id == appt.id, Session.id != s.id,
                Session.status != SessionStatus.ANULATA).limit(1))
            if not valid:
                appt.status = AppointmentStatus.PLANIFICAT
                appt.status_reason = f"Ședința #{s.id} respinsă de coordonator: {note}"
    elif s and s.status == SessionStatus.NECESITA_VERIFICARE and not has_pending(db, s.id):
        s.status = SessionStatus.INCHISA

    audit(db, user, "exception", e.id, decision.value, reason=note)
    db.commit()
    return {"id": e.id, "status": e.status.value,
            "session_status": s.status.value if s else None}


@router.post("/{exception_id}/approve")
def approve(exception_id: int, body: ResolveIn, db: DB = Depends(get_db),
            user: User = Depends(require_role(Role.COORDONATOR))):
    """Aprobă (opțional cu corecția orelor; motivul e obligatoriu la corecție)."""
    return _resolve(db, user, exception_id, ExceptionStatus.APROBAT, body)


@router.post("/{exception_id}/reject")
def reject(exception_id: int, body: ResolveIn, db: DB = Depends(get_db),
           user: User = Depends(require_role(Role.COORDONATOR))):
    """Respinge: ședința nu se numără ca efectuată; programarea redevine planificată."""
    return _resolve(db, user, exception_id, ExceptionStatus.RESPINS, body)

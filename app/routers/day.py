"""„Copil sosit” (la prima ședință a zilei) și „Copil predat” (după ultima)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (INACTIVE_APPOINTMENT, Appointment, ChildDayEvent,
                        DayEventType, Role, Session, SessionStatus, User)
from app.timeutil import day_bounds, now, stored, today

router = APIRouter(prefix="/children", tags=["sosit / predat"])


class NoteIn(BaseModel):
    note: str | None = None


def _today_appointments(db: DB, child_id: int, user: User, kind: DayEventType):
    start, end = day_bounds(today())
    appts = db.scalars(select(Appointment).where(
        Appointment.child_id == child_id,
        Appointment.status.notin_(INACTIVE_APPOINTMENT),
        Appointment.start_planned >= start,
        Appointment.start_planned < end,
    ).order_by(Appointment.start_planned)).all()
    if not any(a.therapist_id == user.id for a in appts):
        raise HTTPException(404, "Nu ai o programare azi cu acest copil")
    if db.scalar(select(ChildDayEvent.id).where(
            ChildDayEvent.child_id == child_id,
            ChildDayEvent.type == kind,
            ChildDayEvent.occurred_at >= start,
            ChildDayEvent.occurred_at < end).limit(1)):
        raise HTTPException(409, "Deja marcat pentru azi")
    return start, appts


def _save(db: DB, child_id, user, kind, moment, delay, body):
    db.add(ChildDayEvent(child_id=child_id, therapist_id=user.id, type=kind,
                         occurred_at=moment, parent_delay_minutes=delay,
                         note=body.note if body else None))
    db.commit()
    return {"child_id": child_id, "type": kind.value, "occurred_at": moment,
            "parent_delay_minutes": delay}


@router.post("/{child_id}/arrived")
def arrived(child_id: int, body: NoteIn | None = None, db: DB = Depends(get_db),
            user: User = Depends(require_role(Role.TERAPEUT))):
    """Copil sosit. Întârzierea se calculează față de prima programare a copilului azi."""
    _, appts = _today_appointments(db, child_id, user, DayEventType.SOSIT)
    moment = now()
    late = moment - stored(appts[0].start_planned)
    delay = max(0, int(late.total_seconds() // 60))
    return _save(db, child_id, user, DayEventType.SOSIT, moment, delay, body)


@router.post("/{child_id}/handed-over")
def handed_over(child_id: int, body: NoteIn | None = None, db: DB = Depends(get_db),
                user: User = Depends(require_role(Role.TERAPEUT))):
    """Copil predat părintelui. Se păstrează separat ora de final a ședinței și ora predării."""
    start, _ = _today_appointments(db, child_id, user, DayEventType.PREDAT)
    if db.scalar(select(Session.id).where(
            Session.child_id == child_id,
            Session.status == SessionStatus.ACTIVA).limit(1)):
        raise HTTPException(409, "Copilul are încă o ședință activă")
    last_end = db.scalar(select(Session.end_real).where(
        Session.child_id == child_id,
        Session.status != SessionStatus.ANULATA,
        Session.end_real >= start,
    ).order_by(Session.end_real.desc()).limit(1))
    if not last_end:
        raise HTTPException(409, "Copilul nu are nicio ședință încheiată azi")
    moment = now()
    delay = max(0, int((moment - stored(last_end)).total_seconds() // 60))
    return _save(db, child_id, user, DayEventType.PREDAT, moment, delay, body)

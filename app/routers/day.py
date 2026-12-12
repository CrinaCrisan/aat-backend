from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (Appointment, AppointmentStatus, ChildDayEvent,
                        DayEventType, Role, Session, SessionStatus, User)

router = APIRouter(prefix="/children", tags=["sosit / predat"])
TZ = ZoneInfo("Europe/Bucharest")


class NoteIn(BaseModel):
    note: str | None = None


def today_info(db: DB, child_id: int, user: User, kind: DayEventType):
    now = datetime.now(TZ)
    start = datetime.combine(now.date(), time.min, TZ)
    end = start + timedelta(days=1)
    appts = db.scalars(select(Appointment).where(
        Appointment.child_id == child_id,
        Appointment.status != AppointmentStatus.ANULAT_FAMILIE,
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
    return now, start, appts


def save(db: DB, child_id, user, kind, now, delay, body):
    db.add(ChildDayEvent(child_id=child_id, therapist_id=user.id, type=kind,
                         occurred_at=now, parent_delay_minutes=delay,
                         note=body.note if body else None))
    db.commit()
    return {"child_id": child_id, "type": kind, "occurred_at": now,
            "parent_delay_minutes": delay}


@router.post("/{child_id}/arrived")
def arrived(child_id: int, body: NoteIn | None = None, db: DB = Depends(get_db),
            user: User = Depends(require_role(Role.TERAPEUT))):
    kind = DayEventType.SOSIT
    now, _, appts = today_info(db, child_id, user, kind)
    late = now - appts[0].start_planned
    delay = max(0, int(late.total_seconds() // 60))
    return save(db, child_id, user, kind, now, delay, body)


@router.post("/{child_id}/handed-over")
def handed_over(child_id: int, body: NoteIn | None = None, db: DB = Depends(get_db),
                user: User = Depends(require_role(Role.TERAPEUT))):
    kind = DayEventType.PREDAT
    now, start, _ = today_info(db, child_id, user, kind)
    if db.scalar(select(Session.id).where(
            Session.child_id == child_id,
            Session.status == SessionStatus.ACTIVA).limit(1)):
        raise HTTPException(409, "Copilul are încă o ședință activă")
    last_end = db.scalar(select(Session.end_real).where(
        Session.child_id == child_id,
        Session.end_real >= start,
    ).order_by(Session.end_real.desc()).limit(1))
    if not last_end:
        raise HTTPException(409, "Copilul nu are nicio ședință încheiată azi")
    delay = int((now - last_end).total_seconds() // 60)
    return save(db, child_id, user, kind, now, delay, body)

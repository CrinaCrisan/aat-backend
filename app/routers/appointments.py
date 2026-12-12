"""Modificări de program făcute de coordonator. Programarea inițială nu se schimbă."""
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import Appointment, AppointmentStatus, Role, Session, User
from app.services.audit import audit, aware, stored

router = APIRouter(prefix="/appointments", tags=["appointments"])
coordinator = require_role(Role.COORDONATOR)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3)


class MoveIn(ReasonIn):
    start_planned: datetime | None = None
    end_planned: datetime | None = None
    therapist_id: int | None = None


def snapshot(a: Appointment) -> dict:
    return {"status": a.status.value, "therapist_id": a.therapist_id,
            "group_id": a.group_id,
            "start_planned": a.start_planned.isoformat(),
            "end_planned": a.end_planned.isoformat()}


def editable(db: DB, appointment_id: int) -> Appointment:
    a = db.get(Appointment, appointment_id, with_for_update=True)
    if not a:
        raise HTTPException(404, "Programare inexistentă")
    if a.status != AppointmentStatus.PLANIFICAT:
        raise HTTPException(409, "Se pot modifica doar programările planificate")
    if db.scalar(select(Session.id).where(Session.appointment_id == a.id).limit(1)):
        raise HTTPException(409, "Ședința a fost deja pornită")
    return a


def finish(db, user, a, action, old, reason):
    audit(db, user, "appointment", a.id, action, old, snapshot(a), reason)
    db.commit()
    return {"id": a.id, "status_reason": a.status_reason, **snapshot(a)}


def set_status(db, user, appointment_id, status, action, reason):
    a = editable(db, appointment_id)
    old = snapshot(a)
    a.status, a.status_reason = status, reason
    return finish(db, user, a, action, old, reason)


@router.post("/{appointment_id}/cancel")
def cancel(appointment_id: int, body: ReasonIn, db: DB = Depends(get_db),
           user: User = Depends(coordinator)):
    return set_status(db, user, appointment_id, AppointmentStatus.ANULAT_FAMILIE,
                      "CANCEL", body.reason)


@router.post("/{appointment_id}/absent")
def absent(appointment_id: int, body: ReasonIn, db: DB = Depends(get_db),
           user: User = Depends(coordinator)):
    return set_status(db, user, appointment_id, AppointmentStatus.ABSENT,
                      "ABSENT", body.reason)


@router.patch("/{appointment_id}")
def move(appointment_id: int, body: MoveIn, db: DB = Depends(get_db),
         user: User = Depends(coordinator)):
    a = editable(db, appointment_id)
    old = snapshot(a)
    start = aware(body.start_planned) if body.start_planned else stored(a.start_planned)
    if body.end_planned:
        end = aware(body.end_planned)
    else:  # păstrează durata
        end = start + (stored(a.end_planned) - stored(a.start_planned))
    if end <= start:
        raise HTTPException(422, "Ora de final trebuie să fie după ora de început")
    therapist_id = body.therapist_id or a.therapist_id
    therapist = db.get(User, therapist_id)
    if not therapist or therapist.role != Role.TERAPEUT or not therapist.is_active:
        raise HTTPException(422, "Terapeut inexistent sau inactiv")

    changed = (therapist_id != a.therapist_id or start != stored(a.start_planned)
               or end != stored(a.end_planned))
    if not changed:
        raise HTTPException(422, "Nu ai schimbat nimic")

    clash = db.scalar(select(Appointment.id).where(
        Appointment.id != a.id,
        Appointment.status.notin_((AppointmentStatus.ANULAT_FAMILIE,
                                   AppointmentStatus.ABSENT)),
        or_(Appointment.child_id == a.child_id,
            Appointment.therapist_id == therapist_id),
        Appointment.start_planned < end,
        Appointment.end_planned > start).limit(1))
    if clash:
        raise HTTPException(409, f"Se suprapune cu programarea {clash}")

    a.start_planned, a.end_planned, a.therapist_id = start, end, therapist_id
    a.group_id = None  # copilul mutat iese din ședința de grup
    a.status_reason = body.reason
    return finish(db, user, a, "MOVE", old, body.reason)

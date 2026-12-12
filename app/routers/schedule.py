from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from app.database import get_db
from app.deps import require_role
from app.models import INACTIVE_APPOINTMENT, Appointment, AppointmentStatus, Role
from app.schemas.schedule import ScheduleOut
from app.services.views import appointment_items
from app.timeutil import day_bounds, now, today

router = APIRouter(prefix="/schedule", tags=["schedule"])

UPCOMING_DAYS = 14


# ---------- GET /schedule/me (terapeut) ----------
@router.get("/me", response_model=ScheduleOut)
def my_schedule(
    date_from: Optional[date] = Query(None, description="Implicit: azi"),
    date_to: Optional[date] = Query(None, description=f"Inclusiv. Implicit: azi + {UPCOMING_DAYS} zile"),
    include_inactive: bool = Query(False, description="Include și anulate/absențe (implicit ascunse)"),
    db: DbSession = Depends(get_db),
    user=Depends(require_role(Role.TERAPEUT)),
):
    d_from = date_from or today()
    d_to = date_to or (d_from + timedelta(days=UPCOMING_DAYS))
    start, _ = day_bounds(d_from)
    _, end = day_bounds(d_to)

    stmt = select(Appointment).where(
        Appointment.therapist_id == user.id,
        Appointment.start_planned >= start,
        Appointment.start_planned < end,
    )
    if not include_inactive:
        # anulările și absențele dispar din lista activă a terapeutului
        stmt = stmt.where(Appointment.status.notin_(INACTIVE_APPOINTMENT))
    rows = db.scalars(stmt.order_by(Appointment.start_planned, Appointment.id)).all()
    items = appointment_items(db, rows)
    return ScheduleOut(date_from=start, date_to=end, count=len(items), server_time=now(), items=items)


# ---------- GET /schedule (coordonator / conducere) ----------
@router.get("", response_model=ScheduleOut)
def full_schedule(
    day: Optional[date] = Query(None, description="O singură zi. Implicit: azi"),
    date_from: Optional[date] = Query(None, description="Folosit dacă 'day' lipsește"),
    date_to: Optional[date] = Query(None, description="Inclusiv"),
    therapist_id: Optional[int] = None,
    child_id: Optional[int] = None,
    status: Optional[AppointmentStatus] = None,
    include_inactive: bool = Query(True, description="Coordonatorul vede implicit și anulate/absențe"),
    db: DbSession = Depends(get_db),
    user=Depends(require_role(Role.COORDONATOR, Role.CONDUCERE)),
):
    if day is not None:
        d_from, d_to = day, day
    else:
        d_from = date_from or today()
        d_to = date_to or d_from
    start, _ = day_bounds(d_from)
    _, end = day_bounds(d_to)

    stmt = select(Appointment).where(Appointment.start_planned >= start, Appointment.start_planned < end)
    if therapist_id is not None:
        stmt = stmt.where(Appointment.therapist_id == therapist_id)
    if child_id is not None:
        stmt = stmt.where(Appointment.child_id == child_id)
    if status is not None:
        stmt = stmt.where(Appointment.status == status)
    elif not include_inactive:
        stmt = stmt.where(Appointment.status.notin_(INACTIVE_APPOINTMENT))
    rows = db.scalars(stmt.order_by(Appointment.start_planned, Appointment.therapist_id, Appointment.id)).all()
    items = appointment_items(db, rows)
    return ScheduleOut(date_from=start, date_to=end, count=len(items), server_time=now(), items=items)

from datetime import date, datetime, time, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

import app.models as m
from app.database import get_db
from app.deps import require_role
from app.schemas.schedule import AppointmentOut, ScheduleOut, SessionBrief

router = APIRouter(prefix="/schedule", tags=["schedule"])

TZ = ZoneInfo("Europe/Bucharest")

Appointment = m.Appointment
AppointmentStatus = m.AppointmentStatus
Role = m.Role
User = m.User
Child = m.Child
# numele clasei de ședință poate fi Session sau TherapySession
SessionModel = getattr(m, "TherapySession", None) or getattr(m, "Session", None)

INACTIVE = (AppointmentStatus.ANULAT_FAMILIE, AppointmentStatus.ABSENT)


# ---------- helpere ----------
def _val(x):
    return x.value if hasattr(x, "value") else x


def _name(obj) -> str:
    if obj is None:
        return "?"
    for attr in ("full_name", "name"):
        v = getattr(obj, attr, None)
        if v:
            return v
    fn = getattr(obj, "first_name", "") or ""
    ln = getattr(obj, "last_name", "") or ""
    return f"{fn} {ln}".strip() or str(obj.id)


def _day_start(d: date) -> datetime:
    return datetime.combine(d, time.min, tzinfo=TZ)


def _today() -> date:
    return datetime.now(TZ).date()


def _build_items(db: DbSession, rows: list) -> list[AppointmentOut]:
    if not rows:
        return []

    child_ids = {r.child_id for r in rows}
    user_ids = {r.therapist_id for r in rows}
    appt_ids = [r.id for r in rows]

    children = {
        c.id: c for c in db.scalars(select(Child).where(Child.id.in_(child_ids)))
    }
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids)))}

    # ședințele asociate programărilor (dacă modelul are appointment_id)
    sessions_by_appt: dict = {}
    if SessionModel is not None and hasattr(SessionModel, "appointment_id"):
        srows = db.scalars(
            select(SessionModel)
            .where(SessionModel.appointment_id.in_(appt_ids))
            .order_by(SessionModel.start_real)
        ).all()
        for s in srows:
            sessions_by_appt[s.appointment_id] = s  # ultima ședință rămâne

    items: list[AppointmentOut] = []
    for r in rows:
        s = sessions_by_appt.get(r.id)
        minutes = int((r.end_planned - r.start_planned).total_seconds() // 60)
        items.append(
            AppointmentOut(
                id=r.id,
                child_id=r.child_id,
                child_name=_name(children.get(r.child_id)),
                therapist_id=r.therapist_id,
                therapist_name=_name(users.get(r.therapist_id)),
                start_planned=r.start_planned,
                end_planned=r.end_planned,
                planned_minutes=minutes,
                original_start_planned=r.original_start_planned,
                original_end_planned=r.original_end_planned,
                rescheduled=(
                    r.start_planned != r.original_start_planned
                    or r.end_planned != r.original_end_planned
                ),
                status=_val(r.status),
                status_reason=r.status_reason,
                group_id=r.group_id,
                is_group=r.group_id is not None,
                session=(
                    SessionBrief(
                        id=s.id,
                        status=_val(s.status),
                        start_real=s.start_real,
                        end_real=s.end_real,
                    )
                    if s is not None
                    else None
                ),
            )
        )
    return items


# ---------- GET /schedule/me (terapeut) ----------
@router.get("/me", response_model=ScheduleOut)
def my_schedule(
    date_from: Optional[date] = Query(None, description="Implicit: azi"),
    date_to: Optional[date] = Query(
        None, description="Inclusiv. Dacă lipsește: toate zilele viitoare"
    ),
    include_inactive: bool = Query(
        False, description="Include și anulate/absențe (implicit ascunse)"
    ),
    db: DbSession = Depends(get_db),
    user=Depends(require_role(Role.TERAPEUT)),
):
    d_from = date_from or _today()
    start = _day_start(d_from)

    stmt = select(Appointment).where(
        Appointment.therapist_id == user.id,
        Appointment.start_planned >= start,
    )
    end = None
    if date_to is not None:
        end = _day_start(date_to + timedelta(days=1))
        stmt = stmt.where(Appointment.start_planned < end)
    if not include_inactive:
        stmt = stmt.where(Appointment.status.notin_(INACTIVE))
    stmt = stmt.order_by(Appointment.start_planned)

    rows = db.scalars(stmt).all()
    items = _build_items(db, rows)
    return ScheduleOut(date_from=start, date_to=end, count=len(items), items=items)


# ---------- GET /schedule (coordonator / conducere) ----------
@router.get("", response_model=ScheduleOut)
def full_schedule(
    day: Optional[date] = Query(None, description="O singură zi. Implicit: azi"),
    date_from: Optional[date] = Query(None, description="Folosit dacă 'day' lipsește"),
    date_to: Optional[date] = Query(None, description="Inclusiv"),
    therapist_id: Optional[int] = None,
    child_id: Optional[int] = None,
    status: Optional[AppointmentStatus] = None,
    include_inactive: bool = Query(
        True, description="Coordonatorul vede implicit și anulate/absențe"
    ),
    db: DbSession = Depends(get_db),
    user=Depends(require_role(Role.COORDONATOR, Role.CONDUCERE)),
):
    if day is not None:
        d_from, d_to = day, day
    else:
        d_from = date_from or _today()
        d_to = date_to or d_from

    start = _day_start(d_from)
    end = _day_start(d_to + timedelta(days=1))

    stmt = select(Appointment).where(
        Appointment.start_planned >= start,
        Appointment.start_planned < end,
    )
    if therapist_id is not None:
        stmt = stmt.where(Appointment.therapist_id == therapist_id)
    if child_id is not None:
        stmt = stmt.where(Appointment.child_id == child_id)
    if status is not None:
        stmt = stmt.where(Appointment.status == status)
    elif not include_inactive:
        stmt = stmt.where(Appointment.status.notin_(INACTIVE))
    stmt = stmt.order_by(Appointment.start_planned, Appointment.therapist_id)

    rows = db.scalars(stmt).all()
    items = _build_items(db, rows)
    return ScheduleOut(date_from=start, date_to=end, count=len(items), items=items)
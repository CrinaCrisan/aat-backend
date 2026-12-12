from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (Appointment, AppointmentStatus, Child, DayOff, Role,
                        Session, SessionStatus, TherapistAvailability, User)

router = APIRouter(tags=["live"])
TZ = ZoneInfo("Europe/Bucharest")


@router.get("/live")
def live(db: DB = Depends(get_db),
         user: User = Depends(require_role(Role.COORDONATOR, Role.CONDUCERE))):
    now = datetime.now(TZ)

    # cine este în ședință
    active = {}
    q = (select(Session, Child.full_name)
         .join(Child, Child.id == Session.child_id)
         .where(Session.status == SessionStatus.ACTIVA))
    for s, child in db.execute(q):
        active.setdefault(s.therapist_id, []).append({
            "session_id": s.id, "child_id": s.child_id, "child": child,
            "start_real": s.start_real, "group": s.group_id is not None})

    # cine lucrează acum conform disponibilității
    working = set(db.scalars(select(TherapistAvailability.therapist_id).where(
        TherapistAvailability.weekday == now.weekday(),
        TherapistAvailability.start_time <= now.time(),
        TherapistAvailability.end_time > now.time())))

    # cine are o programare în acest moment
    booked = set(db.scalars(select(Appointment.therapist_id).where(
        Appointment.status == AppointmentStatus.PLANIFICAT,
        Appointment.start_planned <= now,
        Appointment.end_planned > now)))

    # concedii și zile nelucrătoare (therapist_id gol = toată asociația)
    off = set(db.scalars(select(DayOff.therapist_id).where(
        DayOff.date_from <= now.date(), DayOff.date_to >= now.date(),
        or_(DayOff.therapist_id.is_(None), DayOff.therapist_id.is_not(None)))))

    result = []
    for t in db.scalars(select(User).where(
            User.role == Role.TERAPEUT, User.is_active).order_by(User.full_name)):
        if t.id in active:
            state = "IN_SEDINTA"
        elif None in off or t.id in off or t.id not in working:
            state = "INDISPONIBIL"
        elif t.id in booked:
            state = "PROGRAMAT"
        else:
            state = "LIBER"
        result.append({"id": t.id, "name": t.full_name, "state": state,
                       "sessions": active.get(t.id, [])})

    return {"server_time": now, "therapists": result}

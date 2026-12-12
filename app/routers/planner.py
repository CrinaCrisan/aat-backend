from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import Role, User
from app.services import planner
from app.timeutil import today

router = APIRouter(prefix="/planner", tags=["planner"])


class RedistributeIn(BaseModel):
    therapist_id: int
    date: date
    dry_run: bool = True
    mark_absent: bool = True  # înregistrează și absența (concediu) terapeutului în acea zi
    reason: str | None = None


class ReplanIn(BaseModel):
    appointment_ids: list[int] = Field(min_length=1)
    dry_run: bool = True


@router.post("/redistribute")
def redistribute(body: RedistributeIn, db: DB = Depends(get_db),
                 user: User = Depends(require_role(Role.COORDONATOR))):
    """Terapeutul lipsește: propune (dry_run) sau aplică mutarea ședințelor lui."""
    try:
        return planner.redistribute(db, user, body.therapist_id, body.date, body.dry_run,
                                    body.mark_absent, body.reason)
    except ValueError as e:
        raise HTTPException(422, str(e))


@router.get("/problems")
def problems(date_from: date | None = None, date_to: date | None = None,
             db: DB = Depends(get_db),
             user: User = Depends(require_role(Role.COORDONATOR, Role.CONDUCERE))):
    """Programările care încalcă regulile (vizibile coordonatorului până le rezolvă)."""
    d_from = date_from or today()
    d_to = date_to or (d_from + timedelta(days=13))
    if d_to < d_from:
        raise HTTPException(422, "Interval invalid")
    return planner.problems_in_range(db, d_from, d_to)


@router.post("/replan")
def replan(body: ReplanIn, db: DB = Depends(get_db),
           user: User = Depends(require_role(Role.COORDONATOR))):
    """Încearcă să mute programările cu probleme în intervale libere și permise."""
    return planner.replan(db, user, body.appointment_ids, body.dry_run)

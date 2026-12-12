"""Copii, terapeuți, disponibilități, zile libere."""
from datetime import date, time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (Child, DayOff, DayOffType, Role, TherapistAvailability,
                        User)
from app.security import hash_password
from app.services.audit import audit

router = APIRouter(tags=["admin"])
reader = require_role(Role.COORDONATOR, Role.CONDUCERE)
writer = require_role(Role.COORDONATOR)


class ChildIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    notes: str | None = None


class ChildPatch(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=120)
    notes: str | None = None
    is_active: bool | None = None


class TherapistIn(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)
    email: str = Field(pattern=r"^\S+@\S+\.\S+$")
    password: str = Field(min_length=8, max_length=72)


class TherapistPatch(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=120)
    is_active: bool | None = None


class Interval(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def check(self):
        if self.end_time <= self.start_time:
            raise ValueError("Finalul trebuie să fie după început")
        return self


class DayOffIn(BaseModel):
    therapist_id: int | None = None  # gol = toată asociația
    date_from: date
    date_to: date
    type: DayOffType
    note: str | None = None


def child_out(c):
    return {"id": c.id, "full_name": c.full_name, "notes": c.notes,
            "is_active": c.is_active}


def user_out(u):
    return {"id": u.id, "full_name": u.full_name, "email": u.email,
            "is_active": u.is_active}


def therapist(db, therapist_id) -> User:
    u = db.get(User, therapist_id)
    if not u or u.role != Role.TERAPEUT:
        raise HTTPException(404, "Terapeut inexistent")
    return u


@router.get("/children")
def children(db: DB = Depends(get_db), user: User = Depends(reader)):
    return [child_out(c) for c in db.scalars(select(Child).order_by(Child.full_name))]


@router.post("/children", status_code=201)
def add_child(body: ChildIn, db: DB = Depends(get_db), user: User = Depends(writer)):
    c = Child(**body.model_dump())
    db.add(c)
    db.flush()
    audit(db, user, "child", c.id, "CREATE")
    db.commit()
    return child_out(c)


@router.patch("/children/{child_id}")
def edit_child(child_id: int, body: ChildPatch, db: DB = Depends(get_db),
               user: User = Depends(writer)):
    c = db.get(Child, child_id)
    if not c:
        raise HTTPException(404, "Copil inexistent")
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None or key == "notes":
            setattr(c, key, value)
    audit(db, user, "child", c.id, "UPDATE")
    db.commit()
    return child_out(c)


@router.get("/therapists")
def therapists(db: DB = Depends(get_db), user: User = Depends(reader)):
    q = select(User).where(User.role == Role.TERAPEUT).order_by(User.full_name)
    return [user_out(u) for u in db.scalars(q)]


@router.post("/therapists", status_code=201)
def add_therapist(body: TherapistIn, db: DB = Depends(get_db),
                  user: User = Depends(writer)):
    email = body.email.lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "Există deja un cont cu acest email")
    u = User(full_name=body.full_name, email=email, role=Role.TERAPEUT,
             password_hash=hash_password(body.password))
    db.add(u)
    db.flush()
    audit(db, user, "user", u.id, "CREATE")
    db.commit()
    return user_out(u)


@router.patch("/therapists/{therapist_id}")
def edit_therapist(therapist_id: int, body: TherapistPatch,
                   db: DB = Depends(get_db), user: User = Depends(writer)):
    u = therapist(db, therapist_id)
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(u, key, value)
    audit(db, user, "user", u.id, "UPDATE")
    db.commit()
    return user_out(u)


@router.get("/therapists/{therapist_id}/availability")
def availability(therapist_id: int, db: DB = Depends(get_db),
                 user: User = Depends(reader)):
    therapist(db, therapist_id)
    q = select(TherapistAvailability).where(
        TherapistAvailability.therapist_id == therapist_id
    ).order_by(TherapistAvailability.weekday, TherapistAvailability.start_time)
    return [{"weekday": a.weekday, "start_time": a.start_time,
             "end_time": a.end_time} for a in db.scalars(q)]


@router.put("/therapists/{therapist_id}/availability")
def set_availability(therapist_id: int, body: list[Interval],
                     db: DB = Depends(get_db), user: User = Depends(writer)):
    """Înlocuiește tot programul săptămânal al terapeutului."""
    therapist(db, therapist_id)
    db.execute(delete(TherapistAvailability).where(
        TherapistAvailability.therapist_id == therapist_id))
    db.add_all(TherapistAvailability(therapist_id=therapist_id, **i.model_dump())
               for i in body)
    audit(db, user, "availability", therapist_id, "REPLACE")
    db.commit()
    return body


@router.get("/days-off")
def days_off(db: DB = Depends(get_db), user: User = Depends(reader)):
    return [{"id": d.id, "therapist_id": d.therapist_id, "date_from": d.date_from,
             "date_to": d.date_to, "type": d.type.value, "note": d.note}
            for d in db.scalars(select(DayOff).order_by(DayOff.date_from))]


@router.post("/days-off", status_code=201)
def add_day_off(body: DayOffIn, db: DB = Depends(get_db),
                user: User = Depends(writer)):
    if body.date_to < body.date_from:
        raise HTTPException(422, "date_to este înainte de date_from")
    if body.therapist_id is not None:
        therapist(db, body.therapist_id)
    d = DayOff(**body.model_dump())
    db.add(d)
    db.flush()
    audit(db, user, "day_off", d.id, "CREATE")
    db.commit()
    return {"id": d.id}


@router.delete("/days-off/{day_off_id}", status_code=204)
def remove_day_off(day_off_id: int, db: DB = Depends(get_db),
                   user: User = Depends(writer)):
    d = db.get(DayOff, day_off_id)
    if not d:
        raise HTTPException(404, "Înregistrare inexistentă")
    audit(db, user, "day_off", d.id, "DELETE",
          {"therapist_id": d.therapist_id, "date_from": str(d.date_from),
           "date_to": str(d.date_to), "type": d.type.value})
    db.delete(d)
    db.commit()

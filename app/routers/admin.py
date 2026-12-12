"""Copii, terapeuți, reguli de orar (program, blocaje, relații, grupuri) și zile libere."""
from datetime import date, time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (Child, ChildAvailability, DayOff, DayOffType, DayOverride,
                        ForbiddenPair, Group, GroupMember, GroupTherapist,
                        Role, TherapistAvailability, TherapistBlock,
                        TherapistChild, User)
from app.security import hash_password
from app.services.audit import audit
from app.services.demo_rules import apply_demo_rules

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
    contract_hours_per_day: float | None = Field(None, ge=0, le=24)
    therapy_hours_per_day: float | None = Field(None, ge=0, le=24)


class TherapistPatch(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=120)
    is_active: bool | None = None
    contract_hours_per_day: float | None = Field(None, ge=0, le=24)
    therapy_hours_per_day: float | None = Field(None, ge=0, le=24)
    password: str | None = Field(None, min_length=8, max_length=72)


class Interval(BaseModel):
    weekday: int = Field(ge=0, le=6)
    start_time: time
    end_time: time

    @model_validator(mode="after")
    def check(self):
        if self.end_time <= self.start_time:
            raise ValueError("Finalul trebuie să fie după început")
        return self


class BlockIn(Interval):
    note: str | None = None


class DayOffIn(BaseModel):
    therapist_id: int | None = None  # gol = toată asociația
    date_from: date
    date_to: date
    type: DayOffType
    note: str | None = None


class OverrideIn(BaseModel):
    date: date
    as_weekday: int = Field(ge=0, le=6)
    note: str | None = None


class GroupIn(BaseModel):
    name: str | None = None
    child_ids: list[int] = Field(min_length=2)
    therapist_ids: list[int] = []
    approved: bool = False


class GroupPatch(BaseModel):
    name: str | None = None
    approved: bool | None = None
    therapist_ids: list[int] | None = None


class PairIn(BaseModel):
    child_a_id: int
    child_b_id: int
    note: str | None = None


def child_out(c, avail=None):
    out = {"id": c.id, "full_name": c.full_name, "notes": c.notes, "is_active": c.is_active}
    if avail is not None:
        out["availability"] = avail
    return out


def interval_out(rows):
    return [{"weekday": a.weekday, "start_time": a.start_time.strftime("%H:%M"),
             "end_time": a.end_time.strftime("%H:%M")} for a in rows]


def user_out(u, db: DB | None = None):
    out = {"id": u.id, "full_name": u.full_name, "email": u.email, "is_active": u.is_active,
           "contract_hours_per_day": u.contract_hours_per_day,
           "therapy_hours_per_day": u.therapy_hours_per_day}
    if db is not None:
        out["availability"] = interval_out(db.scalars(select(TherapistAvailability).where(
            TherapistAvailability.therapist_id == u.id).order_by(
            TherapistAvailability.weekday, TherapistAvailability.start_time)))
        out["blocks"] = [{**interval_out([b])[0], "id": b.id, "note": b.note,
                          "needs_clarification": b.needs_clarification}
                         for b in db.scalars(select(TherapistBlock).where(
                             TherapistBlock.therapist_id == u.id).order_by(
                             TherapistBlock.weekday, TherapistBlock.start_time))]
        out["child_ids"] = list(db.scalars(select(TherapistChild.child_id).where(
            TherapistChild.therapist_id == u.id)))
    return out


def therapist(db, therapist_id) -> User:
    u = db.get(User, therapist_id)
    if not u or u.role != Role.TERAPEUT:
        raise HTTPException(404, "Terapeut inexistent")
    return u


def child(db, child_id) -> Child:
    c = db.get(Child, child_id)
    if not c:
        raise HTTPException(404, "Copil inexistent")
    return c


# ---------- copii ----------
@router.get("/children")
def children(details: bool = False, db: DB = Depends(get_db), user: User = Depends(reader)):
    rows = db.scalars(select(Child).order_by(Child.full_name)).all()
    if not details:
        return [child_out(c) for c in rows]
    return [child_out(c, interval_out(db.scalars(select(ChildAvailability).where(
        ChildAvailability.child_id == c.id).order_by(ChildAvailability.weekday,
                                                     ChildAvailability.start_time)))) for c in rows]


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
    c = child(db, child_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        if value is not None or key == "notes":
            setattr(c, key, value)
    audit(db, user, "child", c.id, "UPDATE")
    db.commit()
    return child_out(c)


@router.put("/children/{child_id}/availability")
def set_child_availability(child_id: int, body: list[Interval], db: DB = Depends(get_db),
                           user: User = Depends(writer)):
    """Când poate veni copilul (ex. A.S. doar după 14:00). Listă goală = fără restricții."""
    child(db, child_id)
    old = interval_out(db.scalars(select(ChildAvailability).where(ChildAvailability.child_id == child_id)))
    db.execute(delete(ChildAvailability).where(ChildAvailability.child_id == child_id))
    db.add_all(ChildAvailability(child_id=child_id, **i.model_dump()) for i in body)
    audit(db, user, "child_availability", child_id, "REPLACE", {"items": old},
          {"items": [i.model_dump(mode="json") for i in body]})
    db.commit()
    return body


# ---------- terapeuți ----------
@router.get("/therapists")
def therapists(details: bool = False, db: DB = Depends(get_db), user: User = Depends(reader)):
    q = select(User).where(User.role == Role.TERAPEUT).order_by(User.full_name)
    return [user_out(u, db if details else None) for u in db.scalars(q)]


@router.post("/therapists", status_code=201)
def add_therapist(body: TherapistIn, db: DB = Depends(get_db),
                  user: User = Depends(writer)):
    email = body.email.strip().lower()
    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "Există deja un cont cu acest email")
    u = User(full_name=body.full_name, email=email, role=Role.TERAPEUT,
             password_hash=hash_password(body.password),
             contract_hours_per_day=body.contract_hours_per_day,
             therapy_hours_per_day=body.therapy_hours_per_day)
    db.add(u)
    db.flush()
    audit(db, user, "user", u.id, "CREATE")
    db.commit()
    return user_out(u)


@router.patch("/therapists/{therapist_id}")
def edit_therapist(therapist_id: int, body: TherapistPatch,
                   db: DB = Depends(get_db), user: User = Depends(writer)):
    u = therapist(db, therapist_id)
    data = body.model_dump(exclude_unset=True)
    password = data.pop("password", None)
    for key, value in data.items():
        if value is not None or key in ("contract_hours_per_day", "therapy_hours_per_day"):
            setattr(u, key, value)
    if password:
        u.password_hash = hash_password(password)
    audit(db, user, "user", u.id, "UPDATE", new={k: v for k, v in data.items()})
    db.commit()
    return user_out(u)


@router.get("/therapists/{therapist_id}/availability")
def availability(therapist_id: int, db: DB = Depends(get_db), user: User = Depends(reader)):
    therapist(db, therapist_id)
    q = select(TherapistAvailability).where(
        TherapistAvailability.therapist_id == therapist_id
    ).order_by(TherapistAvailability.weekday, TherapistAvailability.start_time)
    return interval_out(db.scalars(q))


@router.put("/therapists/{therapist_id}/availability")
def set_availability(therapist_id: int, body: list[Interval],
                     db: DB = Depends(get_db), user: User = Depends(writer)):
    """Înlocuiește tot programul săptămânal al terapeutului. Listă goală = fără limite."""
    therapist(db, therapist_id)
    db.execute(delete(TherapistAvailability).where(
        TherapistAvailability.therapist_id == therapist_id))
    db.add_all(TherapistAvailability(therapist_id=therapist_id, **i.model_dump()) for i in body)
    audit(db, user, "availability", therapist_id, "REPLACE",
          new={"items": [i.model_dump(mode="json") for i in body]})
    db.commit()
    return body


@router.put("/therapists/{therapist_id}/blocks")
def set_blocks(therapist_id: int, body: list[BlockIn], db: DB = Depends(get_db),
               user: User = Depends(writer)):
    """Înlocuiește intervalele blocate ale terapeutului (celulele roșii din orar)."""
    therapist(db, therapist_id)
    db.execute(delete(TherapistBlock).where(TherapistBlock.therapist_id == therapist_id))
    db.add_all(TherapistBlock(therapist_id=therapist_id, source="manual",
                              needs_clarification=False, **b.model_dump()) for b in body)
    audit(db, user, "blocks", therapist_id, "REPLACE",
          new={"items": [b.model_dump(mode="json") for b in body]})
    db.commit()
    return body


@router.put("/therapists/{therapist_id}/children")
def set_therapist_children(therapist_id: int, child_ids: list[int], db: DB = Depends(get_db),
                           user: User = Depends(writer)):
    """Copiii cu care poate lucra terapeutul. Listă goală = fără restricții."""
    therapist(db, therapist_id)
    for cid in child_ids:
        child(db, cid)
    db.execute(delete(TherapistChild).where(TherapistChild.therapist_id == therapist_id))
    db.add_all(TherapistChild(therapist_id=therapist_id, child_id=c) for c in set(child_ids))
    audit(db, user, "therapist_children", therapist_id, "REPLACE", new={"child_ids": sorted(set(child_ids))})
    db.commit()
    return sorted(set(child_ids))


# ---------- grupuri ----------
def group_out(g: Group, names: dict, users: dict):
    return {"id": g.id, "name": g.name, "approved": g.approved,
            "child_ids": [m.child_id for m in g.members],
            "children": [names.get(m.child_id) for m in g.members],
            "therapist_ids": [t.therapist_id for t in g.therapists],
            "therapists": [users.get(t.therapist_id) for t in g.therapists]}


def _names(db):
    return ({c.id: c.full_name for c in db.scalars(select(Child))},
            {u.id: u.full_name for u in db.scalars(select(User))})


def _forbidden_in(db: DB, ids) -> str | None:
    ids = sorted(set(ids))
    for p in db.scalars(select(ForbiddenPair)):
        if p.child_a_id in ids and p.child_b_id in ids:
            a, b = db.get(Child, p.child_a_id), db.get(Child, p.child_b_id)
            return f"{a.full_name} și {b.full_name} nu pot fi în același grup."
    return None


@router.get("/groups")
def groups(db: DB = Depends(get_db), user: User = Depends(reader)):
    names, users = _names(db)
    return [group_out(g, names, users) for g in db.scalars(select(Group).order_by(Group.id))]


@router.post("/groups", status_code=201)
def add_group(body: GroupIn, db: DB = Depends(get_db), user: User = Depends(writer)):
    ids = sorted(set(body.child_ids))
    if len(ids) < 2:
        raise HTTPException(422, "Un grup are cel puțin doi copii")
    for cid in ids:
        child(db, cid)
    problem = _forbidden_in(db, ids)
    if problem:
        raise HTTPException(409, problem)
    for g in db.scalars(select(Group)):
        if sorted(m.child_id for m in g.members) == ids:
            raise HTTPException(409, f"Există deja grupul „{g.name}”")
    names, users = _names(db)
    g = Group(name=body.name or "Grup " + " + ".join(names[i] for i in ids), approved=body.approved)
    g.members = [GroupMember(child_id=i) for i in ids]
    g.therapists = [GroupTherapist(therapist_id=therapist(db, t).id) for t in set(body.therapist_ids)]
    db.add(g)
    db.flush()
    audit(db, user, "group", g.id, "CREATE", new={"child_ids": ids, "approved": g.approved})
    db.commit()
    return group_out(g, names, users)


@router.patch("/groups/{group_id}")
def edit_group(group_id: int, body: GroupPatch, db: DB = Depends(get_db), user: User = Depends(writer)):
    g = db.get(Group, group_id)
    if not g:
        raise HTTPException(404, "Grup inexistent")
    old = {"approved": g.approved, "therapist_ids": [t.therapist_id for t in g.therapists]}
    if body.approved:
        problem = _forbidden_in(db, [m.child_id for m in g.members])
        if problem:
            raise HTTPException(409, problem)
    if body.approved is not None:
        g.approved = body.approved
    if body.name:
        g.name = body.name
    if body.therapist_ids is not None:
        g.therapists = [GroupTherapist(therapist_id=therapist(db, t).id) for t in set(body.therapist_ids)]
    audit(db, user, "group", g.id, "UPDATE", old,
          {"approved": g.approved, "therapist_ids": [t.therapist_id for t in g.therapists]})
    db.commit()
    names, users = _names(db)
    return group_out(g, names, users)


@router.get("/forbidden-pairs")
def forbidden_pairs(db: DB = Depends(get_db), user: User = Depends(reader)):
    names, _ = _names(db)
    return [{"id": p.id, "child_a_id": p.child_a_id, "child_b_id": p.child_b_id,
             "children": [names.get(p.child_a_id), names.get(p.child_b_id)], "note": p.note}
            for p in db.scalars(select(ForbiddenPair))]


@router.post("/forbidden-pairs", status_code=201)
def add_forbidden_pair(body: PairIn, db: DB = Depends(get_db), user: User = Depends(writer)):
    a, b = sorted((child(db, body.child_a_id).id, child(db, body.child_b_id).id))
    if a == b:
        raise HTTPException(422, "Alege doi copii diferiți")
    if db.scalar(select(ForbiddenPair.id).where(ForbiddenPair.child_a_id == a, ForbiddenPair.child_b_id == b)):
        raise HTTPException(409, "Perechea este deja interzisă")
    p = ForbiddenPair(child_a_id=a, child_b_id=b, note=body.note)
    db.add(p)
    for g in db.scalars(select(Group)):
        if {a, b} <= {m.child_id for m in g.members}:
            g.approved = False
    db.flush()
    audit(db, user, "forbidden_pair", p.id, "CREATE", new={"child_ids": [a, b]})
    db.commit()
    return {"id": p.id}


@router.delete("/forbidden-pairs/{pair_id}", status_code=204)
def remove_forbidden_pair(pair_id: int, db: DB = Depends(get_db), user: User = Depends(writer)):
    p = db.get(ForbiddenPair, pair_id)
    if not p:
        raise HTTPException(404, "Pereche inexistentă")
    audit(db, user, "forbidden_pair", p.id, "DELETE", {"child_ids": [p.child_a_id, p.child_b_id]})
    db.delete(p)
    db.commit()


# ---------- zile libere ----------
@router.get("/days-off")
def days_off(db: DB = Depends(get_db), user: User = Depends(reader)):
    names = {u.id: u.full_name for u in db.scalars(select(User))}
    return [{"id": d.id, "therapist_id": d.therapist_id, "therapist": names.get(d.therapist_id),
             "date_from": d.date_from, "date_to": d.date_to, "type": d.type.value, "note": d.note}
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
    audit(db, user, "day_off", d.id, "CREATE", new=body.model_dump(mode="json"))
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


# ---------- zile lucrate după programul altei zile ----------
@router.get("/day-overrides")
def day_overrides(db: DB = Depends(get_db), user: User = Depends(reader)):
    return [{"id": o.id, "date": o.date, "as_weekday": o.as_weekday, "note": o.note}
            for o in db.scalars(select(DayOverride).order_by(DayOverride.date))]


@router.post("/day-overrides", status_code=201)
def add_day_override(body: OverrideIn, db: DB = Depends(get_db), user: User = Depends(writer)):
    o = db.scalar(select(DayOverride).where(DayOverride.date == body.date))
    if o is None:
        o = DayOverride(date=body.date, as_weekday=body.as_weekday, note=body.note)
        db.add(o)
    else:
        o.as_weekday, o.note = body.as_weekday, body.note
    db.flush()
    audit(db, user, "day_override", o.id, "SET", new=body.model_dump(mode="json"))
    db.commit()
    return {"id": o.id}


@router.delete("/day-overrides/{override_id}", status_code=204)
def remove_day_override(override_id: int, db: DB = Depends(get_db), user: User = Depends(writer)):
    o = db.get(DayOverride, override_id)
    if not o:
        raise HTTPException(404, "Înregistrare inexistentă")
    audit(db, user, "day_override", o.id, "DELETE", {"date": str(o.date), "as_weekday": o.as_weekday})
    db.delete(o)
    db.commit()


# ---------- reguli demo ----------
@router.post("/rules/demo")
def demo_rules(db: DB = Depends(get_db), user: User = Depends(writer)):
    """Aplică regulile din foaia „Reguli demo” (norme, relații, disponibilitate, grupuri)."""
    result = apply_demo_rules(db)
    audit(db, user, "rules", None, "APPLY_DEMO", new={k: v for k, v in result.items() if k != "accounts_created"})
    db.commit()
    return result

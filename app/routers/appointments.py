"""Modificări de program făcute de coordonator. Programarea inițială nu se schimbă niciodată."""
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (INACTIVE_APPOINTMENT, Appointment, AppointmentStatus,
                        Role, Session, SessionStatus, User)
from app.services.audit import audit
from app.services.rules import Busy, Rules
from app.timeutil import aware, day_bounds, hm, local, stored

router = APIRouter(prefix="/appointments", tags=["appointments"])
coordinator = require_role(Role.COORDONATOR)


class ReasonIn(BaseModel):
    reason: str = Field(min_length=3)


class CancelIn(ReasonIn):
    by: Literal["familie", "asociatie"] = "familie"


class MoveIn(ReasonIn):
    start_planned: datetime | None = None
    end_planned: datetime | None = None
    therapist_id: int | None = None
    # la un grup: mută toți copiii împreună (altfel copilul iese din grup)
    whole_group: bool = True


class CreateIn(BaseModel):
    child_ids: list[int] = Field(min_length=1, description="Mai mulți copii = ședință de grup aprobat")
    therapist_id: int
    start_planned: datetime
    end_planned: datetime
    reason: str | None = None


class EarlyLeaveIn(ReasonIn):
    child_id: int
    leave_at: datetime


def snapshot(a: Appointment) -> dict:
    return {"status": a.status.value, "therapist_id": a.therapist_id,
            "group_id": a.group_id,
            "start_planned": stored(a.start_planned).isoformat(),
            "end_planned": stored(a.end_planned).isoformat()}


def rule_error(problems: list[str]):
    raise HTTPException(409, {"code": "REGULI_ORAR", "message": problems[0], "problems": problems})


def started(db: DB, appointment_id: int) -> bool:
    return db.scalar(select(Session.id).where(
        Session.appointment_id == appointment_id,
        Session.status != SessionStatus.ANULATA).limit(1)) is not None


def editable(db: DB, appointment_id: int) -> Appointment:
    a = db.get(Appointment, appointment_id, with_for_update=True)
    if not a:
        raise HTTPException(404, "Programare inexistentă")
    if a.status != AppointmentStatus.PLANIFICAT:
        raise HTTPException(409, "Se pot modifica doar programările planificate")
    if started(db, a.id):
        raise HTTPException(409, "Ședința a fost deja pornită")
    return a


def group_unit(db: DB, a: Appointment) -> list[Appointment]:
    if not a.group_id:
        return [a]
    rows = db.scalars(select(Appointment).where(
        Appointment.group_id == a.group_id,
        Appointment.therapist_id == a.therapist_id,
        Appointment.start_planned == a.start_planned,
        Appointment.status == AppointmentStatus.PLANIFICAT).order_by(Appointment.id)).all()
    return [x for x in rows if not started(db, x.id)] or [a]


def ungroup_leftover(db: DB, a: Appointment, user: User) -> None:
    """Dacă într-un grup rămâne un singur copil, ședința lui devine individuală."""
    if not a.group_id:
        return
    rest = db.scalars(select(Appointment).where(
        Appointment.group_id == a.group_id,
        Appointment.therapist_id == a.therapist_id,
        Appointment.start_planned == a.start_planned,
        Appointment.id != a.id,
        Appointment.status.notin_(INACTIVE_APPOINTMENT))).all()
    if len(rest) == 1 and not started(db, rest[0].id):
        old = snapshot(rest[0])
        rest[0].group_id = None
        audit(db, user, "appointment", rest[0].id, "UNGROUP", old, snapshot(rest[0]),
              "Singurul copil rămas din grup")


def finish(db, user, a, action, old, reason):
    audit(db, user, "appointment", a.id, action, old, snapshot(a), reason)
    db.commit()
    return {"id": a.id, "status_reason": a.status_reason, **snapshot(a)}


# ---------- creare ----------
@router.post("", status_code=201)
def create(body: CreateIn, db: DB = Depends(get_db), user: User = Depends(coordinator)):
    """Programare nouă. Cu mai mulți copii = grup aprobat (câte o programare pe copil).
    Dacă un copil are deja exact această oră la același terapeut, e adăugat în grup."""
    start, end = aware(body.start_planned), aware(body.end_planned)
    child_ids = list(dict.fromkeys(body.child_ids))
    rules = Rules(db)
    rules.ensure_day(local(start).date())

    existing = db.scalars(select(Appointment).where(
        Appointment.therapist_id == body.therapist_id,
        Appointment.child_id.in_(child_ids),
        Appointment.start_planned == start, Appointment.end_planned == end,
        Appointment.status == AppointmentStatus.PLANIFICAT)).all()
    attach = {a.child_id: a for a in existing if not started(db, a.id)}
    if len(child_ids) == 1 and attach:
        raise HTTPException(409, "Programarea există deja")

    group_id = None
    if len(child_ids) > 1:
        group_id, problem = rules.group_for(child_ids)
        if problem:
            rule_error([problem])
    problems = rules.problems(child_ids, body.therapist_id, start, end, group_id=group_id,
                              exclude={a.id for a in attach.values()})
    if problems:
        rule_error(problems)

    ids = []
    for cid in child_ids:
        a = attach.get(cid)
        if a:
            old = snapshot(a)
            a.group_id = group_id
            audit(db, user, "appointment", a.id, "GROUP_ATTACH", old, snapshot(a), body.reason)
        else:
            a = Appointment(child_id=cid, therapist_id=body.therapist_id, group_id=group_id,
                            start_planned=start, end_planned=end,
                            original_start_planned=start, original_end_planned=end,
                            status=AppointmentStatus.PLANIFICAT, created_by=user.id)
            db.add(a)
            db.flush()
            audit(db, user, "appointment", a.id, "CREATE", None, snapshot(a), body.reason)
        ids.append(a.id)
    db.commit()
    return {"ids": ids, "group_id": group_id}


# ---------- anulare / absență ----------
def set_status(db, user, appointment_id, status, action, reason):
    a = editable(db, appointment_id)
    old = snapshot(a)
    a.status, a.status_reason = status, reason
    ungroup_leftover(db, a, user)
    return finish(db, user, a, action, old, reason)


@router.post("/{appointment_id}/cancel")
def cancel(appointment_id: int, body: CancelIn, db: DB = Depends(get_db),
           user: User = Depends(coordinator)):
    """Anulare (de familie sau de asociație). Programarea rămâne în istoric și în raport."""
    status = AppointmentStatus.ANULAT_FAMILIE if body.by == "familie" else AppointmentStatus.ANULAT_ASOCIATIE
    return set_status(db, user, appointment_id, status, "CANCEL", body.reason.strip())


@router.post("/{appointment_id}/absent")
def absent(appointment_id: int, body: ReasonIn, db: DB = Depends(get_db),
           user: User = Depends(coordinator)):
    """Absență, marcată doar de coordonator după clarificare (lipsa unui start nu e absență)."""
    return set_status(db, user, appointment_id, AppointmentStatus.ABSENT, "ABSENT", body.reason.strip())


# ---------- plecare mai devreme ----------
@router.post("/early-leave")
def early_leave(body: EarlyLeaveIn, db: DB = Depends(get_db), user: User = Depends(coordinator)):
    """Copilul pleacă mai devreme: programarea în curs se scurtează, cele următoare se anulează."""
    leave = aware(body.leave_at)
    start, end = day_bounds(local(leave).date())
    rows = db.scalars(select(Appointment).where(
        Appointment.child_id == body.child_id,
        Appointment.status == AppointmentStatus.PLANIFICAT,
        Appointment.start_planned >= start, Appointment.start_planned < end,
        Appointment.end_planned > leave).order_by(Appointment.start_planned)).all()
    shortened, cancelled, skipped = [], [], []
    reason = f"Plecare mai devreme ({hm(leave)}): {body.reason.strip()}"
    for a in rows:
        if started(db, a.id):
            skipped.append(a.id)  # ședința rulează: terapeutul o oprește când pleacă copilul
            continue
        old = snapshot(a)
        if stored(a.start_planned) < leave:
            a.end_planned, a.status_reason = leave, reason
            audit(db, user, "appointment", a.id, "SHORTEN", old, snapshot(a), reason)
            shortened.append(a.id)
        else:
            a.status, a.status_reason = AppointmentStatus.ANULAT_FAMILIE, reason
            ungroup_leftover(db, a, user)
            audit(db, user, "appointment", a.id, "CANCEL", old, snapshot(a), reason)
            cancelled.append(a.id)
    db.commit()
    return {"shortened": shortened, "cancelled": cancelled, "running_not_changed": skipped}


# ---------- mutare / scurtare / alt terapeut ----------
def move_unit(db: DB, user: User, unit: list[Appointment], start, end, therapist_id: int,
              reason: str, rules: Rules | None = None, keep_group: bool = True) -> None:
    """Aplică mutarea (verificată deja). Păstrează programarea și terapeutul inițial."""
    for a in unit:
        old = snapshot(a)
        if therapist_id != a.therapist_id and a.original_therapist_id is None:
            a.original_therapist_id = a.therapist_id
        a.start_planned, a.end_planned, a.therapist_id = start, end, therapist_id
        if not keep_group:
            a.group_id = None
        a.status_reason = reason
        audit(db, user, "appointment", a.id, "MOVE", old, snapshot(a), reason)
        if rules is not None:
            rules.remove(a.id)
            rules.add(Busy(a.id, a.child_id, therapist_id, a.group_id, start, end))


@router.patch("/{appointment_id}")
def move(appointment_id: int, body: MoveIn, db: DB = Depends(get_db),
         user: User = Depends(coordinator)):
    a = editable(db, appointment_id)
    old = snapshot(a)
    unit = group_unit(db, a) if body.whole_group else [a]
    start = aware(body.start_planned) if body.start_planned else stored(a.start_planned)
    if body.end_planned:
        end = aware(body.end_planned)
    else:  # păstrează durata
        end = start + (stored(a.end_planned) - stored(a.start_planned))
    if end <= start:
        raise HTTPException(422, "Ora de final trebuie să fie după ora de început")
    therapist_id = body.therapist_id or a.therapist_id
    if (therapist_id == a.therapist_id and start == stored(a.start_planned)
            and end == stored(a.end_planned)):
        raise HTTPException(422, "Nu ai schimbat nimic")

    keep_group = len(unit) > 1
    rules = Rules(db)
    problems = rules.problems([x.child_id for x in unit], therapist_id, start, end,
                              group_id=a.group_id if keep_group else None,
                              exclude={x.id for x in unit}, check_group=keep_group)
    if problems:
        rule_error(problems)
    if a.group_id and not keep_group:
        ungroup_leftover(db, a, user)
    move_unit(db, user, unit, start, end, therapist_id, body.reason.strip(), keep_group=keep_group)
    db.commit()
    return {"id": a.id, "moved": [x.id for x in unit], "old": old, **snapshot(a)}

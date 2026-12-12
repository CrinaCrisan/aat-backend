"""Construiește lista de programări cu tot ce le trebuie ecranelor (terapeut, coordonator, rapoarte)."""
from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.models import (INACTIVE_APPOINTMENT, Appointment, Child,
                        ChildDayEvent, DayEventType, ExceptionCase,
                        ExceptionStatus, Group, Session, SessionStatus, User)
from app.timeutil import day_bounds, local, minutes_between, stored

EXCEPTION_LABEL = {
    "PRELUARE_CONFIRMATA": "Preluare confirmată",
    "START_STOP_RAPID": "Start/stop rapid",
    "START_AFARA_ORARULUI": "Pornită în afara orarului",
    "CORECTIE": "Corecție",
    "ALTA": "Altă excepție",
}


def session_dict(s: Session | None, pending: list | None = None) -> dict | None:
    if s is None:
        return None
    return {
        "id": s.id,
        "status": s.status.value,
        "start_real": stored(s.start_real),
        "end_real": stored(s.end_real),
        "start_real_recorded": stored(s.start_real_recorded),
        "end_real_recorded": stored(s.end_real_recorded),
        "corrected": bool(s.start_real_recorded or s.end_real_recorded),
        "correction_reason": s.correction_reason,
        "real_minutes": minutes_between(s.start_real, s.end_real),
        "group_activity_key": s.group_activity_key,
        "pending_review": pending or [],
    }


def day_context(db: DB, pairs: set[tuple[int, date]]) -> dict:
    """Pentru fiecare (copil, zi): programările active, sosirea și predarea."""
    ctx: dict = {}
    if not pairs:
        return ctx
    children = {c for c, _ in pairs}
    days = sorted({d for _, d in pairs})
    start, _ = day_bounds(days[0])
    _, end = day_bounds(days[-1])
    appts = db.scalars(select(Appointment).where(
        Appointment.child_id.in_(children),
        Appointment.status.notin_(INACTIVE_APPOINTMENT),
        Appointment.start_planned >= start, Appointment.start_planned < end,
    ).order_by(Appointment.start_planned, Appointment.id)).all()
    by_pair = defaultdict(list)
    for a in appts:
        by_pair[(a.child_id, local(a.start_planned).date())].append(a)
    events = db.scalars(select(ChildDayEvent).where(
        ChildDayEvent.child_id.in_(children),
        ChildDayEvent.occurred_at >= start, ChildDayEvent.occurred_at < end,
    ).order_by(ChildDayEvent.occurred_at)).all()
    ev = defaultdict(dict)
    for e in events:
        ev[(e.child_id, local(e.occurred_at).date())].setdefault(e.type, e)
    for pair in pairs:
        lst = by_pair.get(pair, [])
        arrived = ev[pair].get(DayEventType.SOSIT)
        handed = ev[pair].get(DayEventType.PREDAT)
        ctx[pair] = {
            "first_id": lst[0].id if lst else None,
            "last_id": lst[-1].id if lst else None,
            "arrived_at": stored(arrived.occurred_at) if arrived else None,
            "arrival_delay_minutes": arrived.parent_delay_minutes if arrived else None,
            "handed_over_at": stored(handed.occurred_at) if handed else None,
            "parent_delay_minutes": handed.parent_delay_minutes if handed else None,
        }
    return ctx


def appointment_items(db: DB, rows: list[Appointment]) -> list[dict]:
    if not rows:
        return []
    ids = [r.id for r in rows]
    children = {c.id: c.full_name for c in db.scalars(
        select(Child).where(Child.id.in_({r.child_id for r in rows})))}
    users = {u.id: u.full_name for u in db.scalars(select(User))}
    groups = {g.id: g.name for g in db.scalars(select(Group))}

    sessions: dict[int, Session] = {}
    for s in db.scalars(select(Session).where(Session.appointment_id.in_(ids))
                        .order_by(Session.start_real, Session.id)):
        # ședința validă cea mai recentă; una anulată doar dacă nu există alta
        cur = sessions.get(s.appointment_id)
        if cur is None or cur.status == SessionStatus.ANULATA or s.status != SessionStatus.ANULATA:
            sessions[s.appointment_id] = s
    sids = [s.id for s in sessions.values()]

    pending = defaultdict(list)
    takeovers = {}
    if sids:
        for e in db.scalars(select(ExceptionCase).where(
                ExceptionCase.session_id.in_(sids),
                ExceptionCase.status == ExceptionStatus.IN_ASTEPTARE)):
            pending[e.session_id].append(EXCEPTION_LABEL.get(e.type.value, e.type.value))
        # preluări: ședința nouă (a mea) a închis ședința altcuiva
        for e in db.scalars(select(ExceptionCase).where(
                ExceptionCase.related_session_id.in_(sids))):
            old = db.get(Session, e.session_id)
            takeovers[e.related_session_id] = {
                "exception_id": e.id,
                "status": e.status.value,
                "reason": e.reason,
                "closed_session_therapist": users.get(old.therapist_id) if old else None,
                "closed_session_start": stored(old.start_real) if old else None,
                "closed_at": stored(old.end_real_recorded or old.end_real) if old else None,
            }

    # copiii din același grup, la același terapeut și oră
    group_children = defaultdict(list)
    grouped = [r for r in rows if r.group_id]
    if grouped:
        for a in db.scalars(select(Appointment).where(
                Appointment.group_id.in_({r.group_id for r in grouped}),
                Appointment.status.notin_(INACTIVE_APPOINTMENT))):
            key = (a.group_id, a.therapist_id, stored(a.start_planned))
            group_children[key].append(a.child_id)
    missing = {c for lst in group_children.values() for c in lst} - set(children)
    if missing:
        children.update({c.id: c.full_name for c in db.scalars(select(Child).where(Child.id.in_(missing)))})

    ctx = day_context(db, {(r.child_id, local(r.start_planned).date()) for r in rows})

    items = []
    for r in rows:
        s = sessions.get(r.id)
        start, end = stored(r.start_planned), stored(r.end_planned)
        o_start, o_end = stored(r.original_start_planned), stored(r.original_end_planned)
        day = ctx.get((r.child_id, local(start).date()), {})
        key = (r.group_id, r.therapist_id, start)
        items.append({
            "id": r.id,
            "child_id": r.child_id,
            "child_name": children.get(r.child_id, "?"),
            "therapist_id": r.therapist_id,
            "therapist_name": users.get(r.therapist_id, "?"),
            "start_planned": start,
            "end_planned": end,
            "planned_minutes": int((end - start).total_seconds() // 60),
            "original_start_planned": o_start,
            "original_end_planned": o_end,
            "original_therapist_name": users.get(r.original_therapist_id) if r.original_therapist_id else None,
            "rescheduled": start != o_start or end != o_end or bool(
                r.original_therapist_id and r.original_therapist_id != r.therapist_id),
            "status": r.status.value,
            "status_reason": r.status_reason,
            "group_id": r.group_id,
            "group_name": groups.get(r.group_id) if r.group_id else None,
            "is_group": r.group_id is not None,
            "group_children": [children.get(c, "?") for c in group_children.get(key, [])] if r.group_id else [],
            "session": session_dict(s, pending.get(s.id) if s else None),
            "takeover": takeovers.get(s.id) if s else None,
            "is_first_of_day": day.get("first_id") == r.id,
            "is_last_of_day": day.get("last_id") == r.id,
            "child_arrived_at": day.get("arrived_at"),
            "child_arrival_delay_minutes": day.get("arrival_delay_minutes"),
            "child_handed_over_at": day.get("handed_over_at"),
            "parent_delay_minutes": day.get("parent_delay_minutes"),
        })
    return items

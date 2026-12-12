"""Redistribuirea ședințelor (foaia „Reguli demo”, demonstrația „Planner”).

Ex.: L. lipsește miercuri. Sistemul încearcă să mute ședințele numai la terapeuții
compatibili, în intervale libere și neblocate. Ce nu încape rămâne vizibil pentru coordonator.

Ordinea de căutare pentru fiecare ședință (sau grup):
1. alt terapeut compatibil, la aceeași oră;
2. un terapeut compatibil (inclusiv același, dacă nu lipsește) în altă oră liberă din aceeași zi,
   cât mai aproape de ora inițială.
"""
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.models import (Appointment, AppointmentStatus, DayOff, DayOffType,
                        Session, SessionStatus, User)
from app.services.rules import Rules
from app.timeutil import DAY_END, DAY_START, at, day_bounds, local, now, stored

STEP = timedelta(minutes=15)


def _units(db: DB, rows: list[Appointment]) -> list[list[Appointment]]:
    """Grupează programările: copiii aceluiași grup (terapeut + oră) se mută împreună."""
    units: dict[tuple, list] = {}
    for a in rows:
        key = (a.group_id, a.therapist_id, stored(a.start_planned)) if a.group_id else ("a", a.id)
        units.setdefault(key, []).append(a)
    return sorted(units.values(), key=lambda u: (stored(u[0].start_planned), u[0].id))


def _not_started(db: DB, rows):
    started = set(db.scalars(select(Session.appointment_id).where(
        Session.appointment_id.in_([a.id for a in rows] or [0]),
        Session.status != SessionStatus.ANULATA)))
    return [a for a in rows if a.id not in started]


def _describe(rules: Rules, unit, therapist_id=None, start=None, end=None) -> dict:
    a = unit[0]
    s, e = stored(a.start_planned), stored(a.end_planned)
    return {
        "appointment_ids": [x.id for x in unit],
        "children": [rules.child_name(x.child_id) for x in unit],
        "from_therapist": rules.therapist_name(a.therapist_id),
        "from_therapist_id": a.therapist_id,
        "date": local(s).date().isoformat(),
        "start": s, "end": e,
        "to_therapist": rules.therapist_name(therapist_id) if therapist_id else None,
        "to_therapist_id": therapist_id,
        "new_start": start, "new_end": end,
        "same_time": start == s if start else None,
    }


def find_place(rules: Rules, unit, exclude_therapists: set[int], not_before: datetime | None):
    a = unit[0]
    start, end = stored(a.start_planned), stored(a.end_planned)
    duration = end - start
    kids = [x.child_id for x in unit]
    ids = {x.id for x in unit}
    group_id = a.group_id if len(unit) > 1 else None
    d = local(start).date()
    candidates = [t for t in sorted(rules.therapists, key=lambda t: rules.therapist_name(t))
                  if t not in exclude_therapists and rules.therapists[t].is_active
                  and all(rules.compatible(t, k) for k in kids)]
    if group_id is not None:
        allowed = rules.groups.get(group_id, {}).get("therapists") or set()
        if allowed:
            candidates = [t for t in candidates if t in allowed]

    def ok(t, s):
        if not_before and s < not_before:
            return False
        return not rules.problems(kids, t, s, s + duration, group_id=group_id, exclude=ids,
                                  check_group=group_id is not None)

    # 1. aceeași oră, alt terapeut
    for t in candidates:
        if t != a.therapist_id and ok(t, start):
            return t, start
    # 2. altă oră liberă în aceeași zi, cât mai aproape de ora inițială
    slots = []
    s = at(d, DAY_START)
    while s + duration <= at(d, DAY_END):
        slots.append(s)
        s += STEP
    slots.sort(key=lambda x: (abs((x - start).total_seconds()), x))
    for s in slots:
        if s == start:
            continue
        for t in candidates:
            if ok(t, s):
                return t, s
    return None, None


def _apply(db: DB, user: User, rules: Rules, unit, therapist_id, start, reason):
    from app.routers.appointments import move_unit  # import local: evită dependența circulară
    duration = stored(unit[0].end_planned) - stored(unit[0].start_planned)
    move_unit(db, user, unit, start, start + duration, therapist_id, reason, rules=rules,
              keep_group=len(unit) > 1)


def redistribute(db: DB, user: User, therapist_id: int, d: date, dry_run: bool,
                 mark_absent: bool, reason: str | None) -> dict:
    """Terapeutul lipsește în ziua d: ședințele lui se mută la alți terapeuți compatibili."""
    rules = Rules(db)
    if therapist_id not in rules.therapists:
        raise ValueError("Terapeut inexistent")
    if mark_absent and not rules.day_off(therapist_id, d):
        off = DayOff(therapist_id=therapist_id, date_from=d, date_to=d, type=DayOffType.CONCEDIU,
                     note=reason or "Absent")
        db.add(off)
        db.flush()
        rules.days_off.append(off)
    rules.ensure_day(d)
    start, end = day_bounds(d)
    rows = db.scalars(select(Appointment).where(
        Appointment.therapist_id == therapist_id,
        Appointment.status == AppointmentStatus.PLANIFICAT,
        Appointment.start_planned >= start, Appointment.start_planned < end,
    ).order_by(Appointment.start_planned)).all()
    rows = _not_started(db, rows)
    name = rules.therapist_name(therapist_id)
    why = f"Redistribuire: {name} lipsește {d:%d.%m.%Y}" + (f" ({reason})" if reason else "")
    not_before = now() if d == local(now()).date() else None

    moved, unplaced = [], []
    for unit in _units(db, rows):
        t, s = find_place(rules, unit, {therapist_id}, not_before)
        if t is None:
            info = _describe(rules, unit)
            info["reasons"] = ["Niciun terapeut compatibil nu are un interval liber și neblocat în această zi."]
            unplaced.append(info)
            continue
        duration = stored(unit[0].end_planned) - stored(unit[0].start_planned)
        moved.append(_describe(rules, unit, t, s, s + duration))
        _apply(db, user, rules, unit, t, s, why)
    if dry_run:
        db.rollback()
    else:
        db.commit()
    return {"therapist": name, "date": d.isoformat(), "dry_run": dry_run,
            "moved": moved, "unplaced": unplaced}


def problems_in_range(db: DB, d_from: date, d_to: date) -> list[dict]:
    """Programările planificate care încalcă regulile (concediu, blocaj, disponibilitate...)."""
    rules = Rules(db)
    start, _ = day_bounds(d_from)
    _, end = day_bounds(d_to)
    rules.load_range(start, end)
    rows = _not_started(db, db.scalars(select(Appointment).where(
        Appointment.status == AppointmentStatus.PLANIFICAT,
        Appointment.start_planned >= start, Appointment.start_planned < end,
    ).order_by(Appointment.start_planned)).all())
    out = []
    for unit in _units(db, rows):
        a = unit[0]
        group_id = a.group_id if len(unit) > 1 else None
        problems = rules.problems([x.child_id for x in unit], a.therapist_id,
                                  stored(a.start_planned), stored(a.end_planned),
                                  group_id=group_id, exclude={x.id for x in unit},
                                  check_group=group_id is not None)
        if problems:
            info = _describe(rules, unit)
            info["reasons"] = problems
            out.append(info)
    return out


def replan(db: DB, user: User, appointment_ids: list[int], dry_run: bool) -> dict:
    """Încearcă să mute programările cu probleme (ex. după ce A.S. e disponibil doar după 14:00)."""
    rules = Rules(db)
    rows = _not_started(db, db.scalars(select(Appointment).where(
        Appointment.id.in_(appointment_ids or [0]),
        Appointment.status == AppointmentStatus.PLANIFICAT).order_by(Appointment.start_planned)).all())
    moved, unplaced, fine = [], [], []
    not_before = now()
    for unit in _units(db, rows):
        a = unit[0]
        rules.ensure_day(local(a.start_planned).date())
        group_id = a.group_id if len(unit) > 1 else None
        problems = rules.problems([x.child_id for x in unit], a.therapist_id,
                                  stored(a.start_planned), stored(a.end_planned), group_id=group_id,
                                  exclude={x.id for x in unit}, check_group=group_id is not None)
        if not problems:
            fine.append(_describe(rules, unit))
            continue
        # întâi același terapeut, altă oră; apoi alți terapeuți compatibili
        t, s = None, None
        off_or_blocked = bool(rules.day_off(a.therapist_id, local(a.start_planned).date()))
        exclude = {a.therapist_id} if off_or_blocked else set()
        t, s = find_place(rules, unit, exclude, not_before if stored(a.start_planned) > not_before else None)
        if t is None:
            info = _describe(rules, unit)
            info["reasons"] = problems + ["Nu am găsit alt interval liber, neblocat și compatibil în aceeași zi."]
            unplaced.append(info)
            continue
        duration = stored(a.end_planned) - stored(a.start_planned)
        moved.append(_describe(rules, unit, t, s, s + duration))
        _apply(db, user, rules, unit, t, s, "Replanificare automată: " + "; ".join(problems))
    if dry_run:
        db.rollback()
    else:
        db.commit()
    return {"dry_run": dry_run, "moved": moved, "unplaced": unplaced, "already_ok": fine}


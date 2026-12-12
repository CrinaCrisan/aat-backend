"""Importul orarului: terapeuți, copii, limite, blocaje, reguli demo și programări."""
import calendar
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DB

import app.models as m
from app.services.demo_rules import (CHILDREN as DEMO_CHILDREN, apply_demo_rules,
                                     get_or_create_child, get_or_create_therapist)
from app.services.excel_import import ParsedSheet
from app.services.rules import Busy, Rules
from app.timeutil import DAY_END, DAY_START, WEEKDAYS, at, today

MODES = ("luna", "saptamani", "zi")


def default_week_start() -> date:
    d = today()
    monday = d - timedelta(days=d.weekday())
    if d.weekday() >= 5:  # sâmbătă/duminică -> săptămâna viitoare
        monday += timedelta(days=7)
    return monday


def plan_dates(mode: str, week_start: date | None, weeks: int, source_weekday: int | None,
               target_date: date | None, skip_past: bool) -> tuple[date, list[tuple[date, int]]]:
    """Zilele în care se pune orarul: (data, ziua săptămânii din Excel)."""
    if mode == "zi":
        if target_date is None:
            raise ValueError("Pentru modul „zi” alege data (target_date).")
        wd = target_date.weekday() if source_weekday is None else source_weekday
        if wd > 4:
            raise ValueError("Alege ziua din Excel (luni–vineri) care se copiază pe data aleasă.")
        return target_date - timedelta(days=target_date.weekday()), [(target_date, wd)]

    monday = week_start or default_week_start()
    monday -= timedelta(days=monday.weekday())
    if mode == "saptamani":
        days = [monday + timedelta(days=i) for i in range(7 * weeks)]
    else:  # luna: aceeași săptămână se repetă în fiecare săptămână a lunii
        ref = week_start or monday
        last = date(ref.year, ref.month, calendar.monthrange(ref.year, ref.month)[1])
        days = [d for d in (monday + timedelta(days=i) for i in range((last - monday).days + 1))
                if d.month == ref.month]
    floor = today() if skip_past else date.min
    return monday, [(d, d.weekday()) for d in days if d.weekday() < 5 and d >= floor]


def run_import(db: DB, parsed: ParsedSheet, *, user_id: int | None, sheet: str, mode: str,
               week_start: date | None, weeks: int, source_weekday: int | None,
               target_date: date | None, apply_rules: bool, skip_past: bool) -> dict:
    warnings = list(parsed.warnings)
    conflicts: list[str] = []
    impossible: list[dict] = []
    seen: set[str] = set()

    def warn(msg):
        if msg not in seen:
            seen.add(msg)
            warnings.append(msg)

    # ---------- terapeuți și copii ----------
    accounts: list[dict] = []
    therapists = {name: get_or_create_therapist(db, name, accounts) for name in parsed.therapists}
    children_created: list[str] = []
    children: dict[str, m.Child] = {}
    for slot in parsed.slots:
        for k in slot.children:
            if k not in children:
                children[k] = get_or_create_child(db, k, children_created)

    # ---------- reguli din foaia „Reguli demo” ----------
    rules_result = None
    if apply_rules:
        rules_result = apply_demo_rules(db)
        accounts += rules_result["accounts_created"]
        children_created += [c for c in rules_result["children_created"] if c not in children_created]
        missing = [c for c in DEMO_CHILDREN if c not in children]
        for k in missing:
            children[k] = get_or_create_child(db, k)

    # ---------- limite de program și blocaje (celulele roșii) ----------
    for name, u in therapists.items():
        explicit = parsed.availability.get(name, {})
        current: dict[int, set] = {}
        for a in db.scalars(select(m.TherapistAvailability).where(m.TherapistAvailability.therapist_id == u.id)):
            current.setdefault(a.weekday, set()).add((a.start_time, a.end_time))
        added, kept = [], []
        for wd in range(5):
            a, b = explicit.get(wd, (DAY_START, DAY_END))
            if wd not in current:
                db.add(m.TherapistAvailability(therapist_id=u.id, weekday=wd, start_time=a, end_time=b))
                added.append(wd)
            elif current[wd] != {(a, b)}:
                kept.append(wd)  # modificat în Resurse: nu suprascriem la reimport
        if current and added:
            warn(f"{name}: am completat din Excel programul pentru {', '.join(WEEKDAYS[w] for w in added)}.")
        if kept:
            warn(f"{name}: programul din Resurse pentru {', '.join(WEEKDAYS[w] for w in kept)} "
                 "diferă de Excel; l-am păstrat pe cel din Resurse.")
        if not current and len(explicit) < 5:
            free = [WEEKDAYS[wd] for wd in range(5) if wd not in explicit]
            warn(f"{name}: fără limită scrisă pentru {', '.join(free)}; "
                 f"am folosit {DAY_START:%H:%M}–{DAY_END:%H:%M}.")
        db.execute(delete(m.TherapistBlock).where(m.TherapistBlock.therapist_id == u.id,
                                                  m.TherapistBlock.source == "import"))
    for b in parsed.blocks:
        db.add(m.TherapistBlock(therapist_id=therapists[b.therapist].id, weekday=b.weekday,
                                start_time=b.start, end_time=b.end, note=b.note,
                                needs_clarification=b.needs_clarification, source="import"))
    db.flush()

    # ---------- programări ----------
    monday, days = plan_dates(mode, week_start, weeks, source_weekday, target_date, skip_past)
    for d, wd in days:
        if d.weekday() != wd:
            # ex. orarul de vineri pus duminică: ziua se lucrează după programul de vineri
            o = db.scalar(select(m.DayOverride).where(m.DayOverride.date == d))
            if o is None:
                db.add(m.DayOverride(date=d, as_weekday=wd, note=f"Orarul de {WEEKDAYS[wd]} din Excel"))
            else:
                o.as_weekday = wd
            warn(f"{d:%d.%m.%Y} ({WEEKDAYS[d.weekday()]}) se lucrează după programul de {WEEKDAYS[wd]}.")
    db.flush()
    rules = Rules(db)
    for d, _ in days:
        rules.ensure_day(d)

    created = dups = skipped = 0
    preview: list[dict] = []
    keys = {(b.child_id, b.therapist_id, b.start) for lst in rules._by_child.values() for b in lst}
    used_days = []
    for d, wd in days:
        off = rules.day_off(None, d)
        if off and off.therapist_id is None:
            warn(f"{d:%d.%m.%Y}: zi nelucrătoare pentru asociație – nu s-a programat nimic.")
            continue
        used_days.append(d)
        for slot in (s for s in parsed.slots if s.weekday == wd):
            start, end = at(d, slot.start), at(d, slot.end)
            th = therapists[slot.therapist]
            kids = [children[k] for k in slot.children]
            when = f"{WEEKDAYS[d.weekday()]} {d:%d.%m} {slot.start:%H:%M}–{slot.end:%H:%M}"

            new_kids = [k for k in kids if (k.id, th.id, start) not in keys]
            dups += len(kids) - len(new_kids)
            if not new_kids:
                continue
            group_id = None
            if len(kids) > 1:
                group_id, _ = rules.group_for([k.id for k in kids])
            problems = rules.problems([k.id for k in new_kids], th.id, start, end, group_id=group_id,
                                      check_group=len(kids) > 1)
            if problems:
                skipped += 1
                names = [k.full_name for k in new_kids]
                impossible.append({"when": when, "therapist": th.full_name, "children": names,
                                   "source": slot.source, "reasons": problems})
                conflicts.append(f"{slot.source} · {when} · {th.full_name} cu {' + '.join(names)}: "
                                 f"{'; '.join(problems)}")
                continue
            for k in new_kids:
                a = m.Appointment(child_id=k.id, therapist_id=th.id, group_id=group_id,
                                  start_planned=start, end_planned=end,
                                  original_start_planned=start, original_end_planned=end,
                                  status=m.AppointmentStatus.PLANIFICAT, created_by=user_id)
                db.add(a)
                db.flush()
                rules.add(Busy(a.id, k.id, th.id, group_id, start, end))
                keys.add((k.id, th.id, start))
                created += 1
            if len(preview) < 80:
                preview.append({"therapist": th.full_name, "children": [k.full_name for k in new_kids],
                                "start_planned": start, "end_planned": end})

    return {
        "sheet": sheet, "mode": mode, "week_start": monday,
        "date_from": days[0][0] if days else monday,
        "date_to": days[-1][0] if days else monday,
        "weeks": weeks, "dates": used_days,
        "therapists_created": [a["name"] for a in accounts if a["name"] in therapists],
        "accounts": accounts,
        "children_created": children_created,
        "groups_created": rules_result["groups_created"] if rules_result else [],
        "rules_applied": bool(rules_result),
        "blocks_imported": len(parsed.blocks),
        "appointments_created": created,
        "duplicates_skipped": dups,
        "conflicts_skipped": skipped,
        "conflicts": conflicts[:300],
        "impossible": impossible[:300],
        "warnings": warnings,
        "preview": preview,
    }

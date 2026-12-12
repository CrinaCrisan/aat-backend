"""Raportul pentru conducere: aceleași cifre în ecran și în exportul Excel.

Reguli de numărare (din cerințe):
- fiecare copil are propria ședință: un grup de 2 copii = 2 ședințe efectuate;
- timpul terapeutului se numără o singură dată pe intervalul grupului (1 oră de activitate);
- se păstrează separat durata planificată și minutele reale (ex. 60 planificate, 50 reale);
- ședințele pornite/oprite rapid apar cu durata lor reală și sunt marcate „de verificat”;
- o ședință respinsă de coordonator nu se numără.
"""
from collections import defaultdict
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.models import (Appointment, Child, ChildDayEvent, DayEventType, DayOff,
                        DayOverride, ExceptionCase, User)
from app.services.rules import DAY_OFF_LABEL
from app.services.views import EXCEPTION_LABEL, appointment_items
from app.timeutil import day_bounds, hm, local, now, stored

STATUS_LABEL = {
    "PLANIFICAT": "Programată",
    "EFECTUAT": "Efectuată",
    "ANULAT_FAMILIE": "Anulată de familie",
    "ANULAT_ASOCIATIE": "Anulată de asociație",
    "ABSENT": "Absent",
}
SESSION_LABEL = {
    "ACTIVA": "În desfășurare",
    "INCHISA": "Închisă",
    "NECESITA_VERIFICARE": "De verificat",
    "ANULATA": "Respinsă de coordonator",
}


def union_minutes(intervals) -> int:
    """Minute acoperite de intervale (suprapunerile, ex. grupurile, se numără o dată)."""
    total, cur_s, cur_e = timedelta(), None, None
    for s, e in sorted(i for i in intervals if i[0] and i[1]):
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s
    return round(total.total_seconds() / 60)


def _working_days(d_from: date, d_to: date, offs: list[DayOff], therapist_id: int | None,
                  extra_days: set[date] = frozenset()) -> int:
    n, d = 0, d_from
    while d <= d_to:
        if (d.weekday() < 5 or d in extra_days) and not any(o.date_from <= d <= o.date_to and o.therapist_id in (None, therapist_id)
                                       for o in offs):
            n += 1
        d += timedelta(days=1)
    return n


def build(db: DB, d_from: date, d_to: date, child_id: int | None = None,
          therapist_id: int | None = None) -> dict:
    start, _ = day_bounds(d_from)
    _, end = day_bounds(d_to)
    q = select(Appointment).where(Appointment.start_planned >= start, Appointment.start_planned < end)
    if child_id:
        q = q.where(Appointment.child_id == child_id)
    if therapist_id:
        q = q.where(Appointment.therapist_id == therapist_id)
    appts = db.scalars(q.order_by(Appointment.start_planned, Appointment.therapist_id, Appointment.id)).all()
    items = appointment_items(db, appts)
    moment = now()

    users = {u.id: u for u in db.scalars(select(User))}
    child_names = {c.id: c.full_name for c in db.scalars(select(Child))}
    handovers = defaultdict(list)  # (terapeut, zi) -> predări
    for e in db.scalars(select(ChildDayEvent).where(
            ChildDayEvent.type == DayEventType.PREDAT,
            ChildDayEvent.occurred_at >= start, ChildDayEvent.occurred_at < end)):
        handovers[(e.therapist_id, local(e.occurred_at).date())].append(e)

    # copiii aceleiași activități (grup) – predarea lor nu explică întârzierea propriei ședințe
    activity_children = defaultdict(set)
    for it in items:
        if it["session"] and it["session"]["group_activity_key"]:
            activity_children[it["session"]["group_activity_key"]].add(it["child_id"])

    rows = []
    for it in items:
        s = it["session"]
        valid = s is not None and s["status"] != "ANULATA"
        done = valid and s["end_real"] is not None
        real = s["real_minutes"] if done else None
        status = it["status"]
        label = STATUS_LABEL.get(status, status)
        if status == "PLANIFICAT":
            if valid and s["status"] == "ACTIVA":
                label = "În desfășurare"
            elif it["end_planned"] < moment:
                label = "Neefectuată (fără start)"
        start_delay, cause = None, None
        if valid:
            start_delay = max(0, round((s["start_real"] - it["start_planned"]).total_seconds() / 60))
            if start_delay:
                day = local(it["start_planned"]).date()
                own = activity_children.get(s["group_activity_key"], set()) | {it["child_id"]}
                for h in handovers.get((it["therapist_id"], day), []):
                    at = stored(h.occurred_at)
                    if h.child_id not in own and it["start_planned"] <= at <= s["start_real"] + timedelta(minutes=2):
                        cause = (f"Predarea lui {child_names.get(h.child_id)} la {hm(at)}"
                                 + (f" (părinte întârziat {h.parent_delay_minutes} min)"
                                    if h.parent_delay_minutes else ""))
        rows.append({
            "appointment_id": it["id"],
            "date": local(it["start_planned"]).date().isoformat(),
            "planned_start": it["start_planned"], "planned_end": it["end_planned"],
            "original_start": it["original_start_planned"] if it["rescheduled"] else None,
            "original_end": it["original_end_planned"] if it["rescheduled"] else None,
            "original_therapist": it["original_therapist_name"],
            "child_id": it["child_id"], "child": it["child_name"],
            "therapist_id": it["therapist_id"], "therapist": it["therapist_name"],
            "type": f"Grup ({it['group_name']})" if it["is_group"] else "Individuală",
            "is_group": it["is_group"],
            "status": status, "status_label": label, "reason": it["status_reason"],
            "planned_minutes": it["planned_minutes"],
            "done": done,
            "arrived_at": it["child_arrived_at"] if it["is_first_of_day"] else None,
            "arrival_delay": it["child_arrival_delay_minutes"] if it["is_first_of_day"] else None,
            "start_real": s["start_real"] if valid else None,
            "end_real": s["end_real"] if valid else None,
            "start_real_recorded": s["start_real_recorded"] if valid else None,
            "end_real_recorded": s["end_real_recorded"] if valid else None,
            "correction_reason": s["correction_reason"] if valid else None,
            "real_minutes": real,
            "session_status": SESSION_LABEL.get(s["status"]) if s else None,
            "needs_review": bool(valid and s["status"] == "NECESITA_VERIFICARE"),
            "review_reasons": s["pending_review"] if s else [],
            "start_delay": start_delay or None, "start_delay_cause": cause,
            "handed_over_at": it["child_handed_over_at"] if it["is_last_of_day"] else None,
            "parent_delay": it["parent_delay_minutes"] if it["is_last_of_day"] else None,
            "_activity": (s["group_activity_key"] or f"s{s['id']}") if done else None,
        })

    offs = list(db.scalars(select(DayOff).where(DayOff.date_from <= d_to, DayOff.date_to >= d_from)))
    extra_days = set(db.scalars(select(DayOverride.date).where(DayOverride.date >= d_from,
                                                               DayOverride.date <= d_to)))

    def summarize(key_field: str, name_field: str):
        groups = defaultdict(list)
        for r in rows:
            groups[(r[key_field], r[name_field])].append(r)
        out = []
        for (key, name), lst in sorted(groups.items(), key=lambda x: x[0][1] or ""):
            done = [r for r in lst if r["done"]]
            out.append({
                "id": key, "name": name,
                "appointments": len(lst),
                "done": len(done),
                "needs_review": sum(r["needs_review"] for r in lst),
                "cancelled_family": sum(r["status"] == "ANULAT_FAMILIE" for r in lst),
                "cancelled_association": sum(r["status"] == "ANULAT_ASOCIATIE" for r in lst),
                "absent": sum(r["status"] == "ABSENT" for r in lst),
                "not_done": sum(r["status_label"] == "Neefectuată (fără start)" for r in lst),
                "planned_minutes": sum(r["planned_minutes"] for r in lst
                                       if r["status"] in ("PLANIFICAT", "EFECTUAT")),
                "planned_minutes_done": sum(r["planned_minutes"] for r in done),
                "real_minutes": sum(r["real_minutes"] or 0 for r in done),
                "_done_rows": done, "_rows": lst,
            })
        return out

    therapists = summarize("therapist_id", "therapist")
    for t in therapists:
        u = users.get(t["id"])
        t["activity_minutes"] = union_minutes((r["start_real"], r["end_real"]) for r in t.pop("_done_rows"))
        lst = t.pop("_rows")
        t["planned_activity_minutes"] = union_minutes(
            (r["planned_start"], r["planned_end"]) for r in lst if r["status"] in ("PLANIFICAT", "EFECTUAT"))
        t["group_sessions"] = sum(1 for r in lst if r["done"] and r["is_group"])
        t["activities_done"] = len({r["_activity"] for r in lst if r["done"]})
        t["therapy_hours_per_day"] = u.therapy_hours_per_day if u else None
        t["contract_hours_per_day"] = u.contract_hours_per_day if u else None
        t["working_days"] = _working_days(d_from, d_to, offs, t["id"], extra_days)
        t["target_therapy_minutes"] = (round(u.therapy_hours_per_day * 60 * t["working_days"])
                                       if u and u.therapy_hours_per_day else None)
        t["days_off"] = sum(1 for o in offs if o.therapist_id == t["id"])
    children = summarize("child_id", "child")
    for c in children:
        c.pop("_done_rows")
        c.pop("_rows")
    for r in rows:
        r.pop("_activity")

    days_off = []
    for o in sorted(offs, key=lambda o: (o.date_from, o.therapist_id or 0)):
        if therapist_id and o.therapist_id not in (None, therapist_id):
            continue
        d = max(o.date_from, d_from)
        while d <= min(o.date_to, d_to):
            days_off.append({"date": d.isoformat(), "weekday": d.weekday(),
                             "type": o.type.value, "type_label": DAY_OFF_LABEL.get(o.type, o.type.value),
                             "therapist": users[o.therapist_id].full_name if o.therapist_id else None,
                             "note": o.note})
            d += timedelta(days=1)

    session_ids = [it["session"]["id"] for it in items if it["session"]]
    exceptions = []
    if session_ids:
        for e in db.scalars(select(ExceptionCase).where(ExceptionCase.session_id.in_(session_ids))
                            .order_by(ExceptionCase.created_at)):
            r = next((x for x, it in zip(rows, items) if it["session"] and it["session"]["id"] == e.session_id), None)
            exceptions.append({
                "id": e.id, "type": EXCEPTION_LABEL.get(e.type.value, e.type.value),
                "status": e.status.value, "reason": e.reason,
                "resolution_note": e.resolution_note,
                "child": r["child"] if r else None, "therapist": r["therapist"] if r else None,
                "date": r["date"] if r else None,
                "created_at": stored(e.created_at), "resolved_at": stored(e.resolved_at),
            })

    done_rows = [r for r in rows if r["done"]]
    totals = {
        "appointments": len(rows),
        "done": len(done_rows),
        "needs_review": sum(r["needs_review"] for r in rows),
        "cancelled_family": sum(r["status"] == "ANULAT_FAMILIE" for r in rows),
        "cancelled_association": sum(r["status"] == "ANULAT_ASOCIATIE" for r in rows),
        "absent": sum(r["status"] == "ABSENT" for r in rows),
        "not_done": sum(r["status_label"] == "Neefectuată (fără start)" for r in rows),
        "planned_minutes": sum(r["planned_minutes"] for r in rows if r["status"] in ("PLANIFICAT", "EFECTUAT")),
        "planned_minutes_done": sum(r["planned_minutes"] for r in done_rows),
        "real_minutes": sum(r["real_minutes"] or 0 for r in done_rows),
        "therapist_activity_minutes": sum(t["activity_minutes"] for t in therapists),
        "days_off": len(days_off),
    }
    return {
        "date_from": d_from.isoformat(), "date_to": d_to.isoformat(),
        "child_id": child_id, "therapist_id": therapist_id,
        "child": child_names.get(child_id) if child_id else None,
        "therapist": users[therapist_id].full_name if therapist_id and therapist_id in users else None,
        "generated_at": moment,
        "totals": totals, "therapists": therapists, "children": children,
        "rows": rows, "days_off": days_off, "exceptions": exceptions,
    }

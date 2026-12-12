"""Vederea live: cine este în ședință, cine e liber și unde sunt copiii, corelat cu orarul."""
from collections import defaultdict

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.database import get_db
from app.deps import require_role
from app.models import (INACTIVE_APPOINTMENT, Appointment, AppointmentStatus,
                        Child, ChildDayEvent, DayEventType, ExceptionCase,
                        ExceptionStatus, Group, Role, Session, SessionStatus,
                        User)
from app.services.rules import DAY_OFF_LABEL, Rules
from app.timeutil import day_bounds, hm, local, now, stored

router = APIRouter(tags=["live"])


@router.get("/live")
def live(db: DB = Depends(get_db),
         user: User = Depends(require_role(Role.COORDONATOR, Role.CONDUCERE))):
    moment = now()
    loc = local(moment)
    day_start, day_end = day_bounds(loc.date())
    rules = Rules(db)
    children = {c.id: c.full_name for c in db.scalars(select(Child))}
    groups = {g.id: g.name for g in db.scalars(select(Group))}

    appts = db.scalars(select(Appointment).where(
        Appointment.start_planned >= day_start, Appointment.start_planned < day_end,
        Appointment.status.notin_(INACTIVE_APPOINTMENT)).order_by(Appointment.start_planned)).all()
    appt_by_id = {a.id: a for a in appts}

    active = db.scalars(select(Session).where(Session.status == SessionStatus.ACTIVA)
                        .order_by(Session.start_real)).all()
    pending = set(db.scalars(select(ExceptionCase.session_id).where(
        ExceptionCase.status == ExceptionStatus.IN_ASTEPTARE)))
    started_appts = set(db.scalars(select(Session.appointment_id).where(
        Session.appointment_id.in_(list(appt_by_id) or [0]),
        Session.status != SessionStatus.ANULATA)))

    def session_out(s: Session) -> dict:
        a = appt_by_id.get(s.appointment_id) or (db.get(Appointment, s.appointment_id) if s.appointment_id else None)
        return {
            "session_id": s.id, "child_id": s.child_id, "child": children.get(s.child_id),
            "start_real": stored(s.start_real), "group": s.group_id is not None,
            "group_name": groups.get(s.group_id) if s.group_id else None,
            "planned_start": stored(a.start_planned) if a else None,
            "planned_end": stored(a.end_planned) if a else None,
            "planned_minutes": int((stored(a.end_planned) - stored(a.start_planned)).total_seconds() // 60) if a else None,
            "started_other_day": local(s.start_real).date() != loc.date(),
            "flagged": s.id in pending,
        }

    by_th = defaultdict(list)
    for s in active:
        by_th[s.therapist_id].append(s)

    therapists = []
    for t in db.scalars(select(User).where(User.role == Role.TERAPEUT, User.is_active)
                        .order_by(User.full_name)):
        mine = [a for a in appts if a.therapist_id == t.id]
        now_planned = [a for a in mine if stored(a.start_planned) <= moment < stored(a.end_planned)
                       and a.status == AppointmentStatus.PLANIFICAT and a.id not in started_appts]
        upcoming = [a for a in mine if stored(a.start_planned) > moment
                    and a.status == AppointmentStatus.PLANIFICAT]
        off = rules.day_off(t.id, loc.date())
        wd = rules.weekday(loc.date())
        window = rules.therapist_window(t.id, wd)
        in_hours = window is None or any(s <= loc.time() < e for s, e in window)
        blocked = any(bwd == wd and bs <= loc.time() < be
                      for bwd, bs, be, _ in rules.blocks.get(t.id, []))
        if by_th.get(t.id):
            state = "IN_SEDINTA"
        elif off:
            state = "CONCEDIU"
        elif now_planned:
            state = "PROGRAMAT_NEINCEPUT"  # are programare acum, dar ședința nu a pornit
        elif not in_hours or blocked:
            state = "INDISPONIBIL"
        else:
            state = "LIBER"
        therapists.append({
            "id": t.id, "name": t.full_name, "state": state,
            "sessions": [session_out(s) for s in by_th.get(t.id, [])],
            "planned_now": [{"appointment_id": a.id, "child": children.get(a.child_id),
                             "start": stored(a.start_planned), "end": stored(a.end_planned)}
                            for a in now_planned],
            "next": ({"child": children.get(upcoming[0].child_id),
                      "start": stored(upcoming[0].start_planned),
                      "end": stored(upcoming[0].end_planned)} if upcoming else None),
            "hours_today": (None if window is None else
                            ", ".join(f"{hm(s)}–{hm(e)}" for s, e in window) or "nu lucrează azi"),
            "day_off": DAY_OFF_LABEL.get(off.type) if off else None,
            "appointments_today": len(mine),
        })

    # copiii cu program azi
    events = defaultdict(dict)
    for e in db.scalars(select(ChildDayEvent).where(
            ChildDayEvent.occurred_at >= day_start, ChildDayEvent.occurred_at < day_end)):
        events[e.child_id].setdefault(e.type, stored(e.occurred_at))
    active_by_child = {s.child_id: s for s in active}
    th_names = {u.id: u.full_name for u in db.scalars(select(User))}
    kids = []
    for cid in sorted({a.child_id for a in appts} | set(active_by_child), key=lambda c: children.get(c, "")):
        mine = [a for a in appts if a.child_id == cid]
        s = active_by_child.get(cid)
        arrived, handed = events[cid].get(DayEventType.SOSIT), events[cid].get(DayEventType.PREDAT)
        nxt = next((a for a in mine if stored(a.start_planned) > moment
                    and a.status == AppointmentStatus.PLANIFICAT), None)
        if s:
            state = "IN_SEDINTA"
        elif handed:
            state = "PREDAT"
        elif arrived:
            state = "IN_CENTRU"  # sosit, între ședințe
        elif mine and stored(mine[0].start_planned) <= moment:
            state = "NESOSIT"  # prima ședință a început conform orarului, dar sosirea nu e marcată
        else:
            state = "ASTEPTAT"
        kids.append({
            "id": cid, "name": children.get(cid), "state": state,
            "therapist": th_names.get(s.therapist_id) if s else None,
            "session_start": stored(s.start_real) if s else None,
            "arrived_at": arrived, "handed_over_at": handed,
            "next": ({"start": stored(nxt.start_planned), "therapist": th_names.get(nxt.therapist_id)}
                     if nxt else None),
            "appointments_today": len(mine),
        })

    return {"server_time": moment, "therapists": therapists, "children": kids}

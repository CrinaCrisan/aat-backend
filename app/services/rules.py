"""Regulile de orar, verificate la programare, mutare, import și redistribuire.

- relația copil–terapeut (dacă terapeutul are relații definite);
- programul de lucru al terapeutului și intervalele blocate (celulele roșii);
- disponibilitatea copilului (ex. A.S. doar după 14:00);
- concedii / zile nelucrătoare;
- același copil nu poate fi la doi terapeuți în același timp;
- terapeutul nu poate avea două programări suprapuse, decât în același grup aprobat;
- grupuri: doar combinații aprobate, fără perechi interzise, doar cu terapeuții permiși.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.models import (INACTIVE_APPOINTMENT, Appointment, Child,
                        ChildAvailability, DayOff, DayOffType, DayOverride, ForbiddenPair,
                        Group, Role, TherapistAvailability, TherapistBlock,
                        TherapistChild, User)
from app.timeutil import WEEKDAYS, day_bounds, hm, local, stored

DAY_OFF_LABEL = {
    DayOffType.CONCEDIU: "concediu",
    DayOffType.MEDICAL: "concediu medical",
    DayOffType.NELUCRATOR: "zi nelucrătoare",
}


@dataclass
class Busy:
    appointment_id: int | None
    child_id: int
    therapist_id: int
    group_id: int | None
    start: datetime
    end: datetime


def _overlap(a_s, a_e, b_s, b_e) -> bool:
    return a_s < b_e and b_s < a_e


def _intervals(items) -> str:
    return ", ".join(f"{hm(s)}–{hm(e)}" for s, e in items)


class Rules:
    """Încarcă regulile o singură dată; potrivit și pentru multe verificări (import, planificator)."""

    def __init__(self, db: DB):
        self.db = db
        self.therapists = {u.id: u for u in db.scalars(select(User).where(User.role == Role.TERAPEUT))}
        self.children = {c.id: c for c in db.scalars(select(Child))}

        self.th_avail: dict[int, list] = defaultdict(list)
        for a in db.scalars(select(TherapistAvailability)):
            self.th_avail[a.therapist_id].append((a.weekday, a.start_time, a.end_time))
        self.blocks: dict[int, list] = defaultdict(list)
        for b in db.scalars(select(TherapistBlock)):
            self.blocks[b.therapist_id].append((b.weekday, b.start_time, b.end_time, b.note))
        self.child_avail: dict[int, list] = defaultdict(list)
        for a in db.scalars(select(ChildAvailability)):
            self.child_avail[a.child_id].append((a.weekday, a.start_time, a.end_time))
        self.compat: dict[int, set] = defaultdict(set)
        for r in db.scalars(select(TherapistChild)):
            self.compat[r.therapist_id].add(r.child_id)
        self.forbidden = {frozenset((p.child_a_id, p.child_b_id)) for p in db.scalars(select(ForbiddenPair))}
        self.groups: dict[int, dict] = {}
        for g in db.scalars(select(Group)):
            self.groups[g.id] = {
                "name": g.name, "approved": g.approved,
                "members": frozenset(m.child_id for m in g.members),
                "therapists": {t.therapist_id for t in g.therapists},
            }
        self.days_off = list(db.scalars(select(DayOff)))
        self.overrides = {o.date: o.as_weekday for o in db.scalars(select(DayOverride))}

        self._by_id: dict[int, Busy] = {}
        self._by_child: dict[int, list[Busy]] = defaultdict(list)
        self._by_th: dict[int, list[Busy]] = defaultdict(list)
        self._loaded_days: set[date] = set()

    # ---------- nume ----------
    def child_name(self, child_id: int) -> str:
        c = self.children.get(child_id)
        return c.full_name if c else f"copilul #{child_id}"

    def therapist_name(self, therapist_id: int) -> str:
        t = self.therapists.get(therapist_id)
        return t.full_name if t else f"terapeutul #{therapist_id}"

    # ---------- ocupare ----------
    def load_range(self, start: datetime, end: datetime) -> None:
        rows = self.db.scalars(select(Appointment).where(
            Appointment.status.notin_(INACTIVE_APPOINTMENT),
            Appointment.start_planned < end,
            Appointment.end_planned > start))
        for a in rows:
            if a.id not in self._by_id:
                self.add(Busy(a.id, a.child_id, a.therapist_id, a.group_id,
                              stored(a.start_planned), stored(a.end_planned)))

    def ensure_day(self, d: date) -> None:
        if d not in self._loaded_days:
            self.load_range(*day_bounds(d))
            self._loaded_days.add(d)

    def add(self, b: Busy) -> None:
        if b.appointment_id is not None:
            self._by_id[b.appointment_id] = b
        self._by_child[b.child_id].append(b)
        self._by_th[b.therapist_id].append(b)

    def remove(self, appointment_id: int) -> Busy | None:
        b = self._by_id.pop(appointment_id, None)
        if b:
            self._by_child[b.child_id].remove(b)
            self._by_th[b.therapist_id].remove(b)
        return b

    def busy_for_therapist(self, therapist_id: int, d: date) -> list[Busy]:
        self.ensure_day(d)
        return [b for b in self._by_th[therapist_id] if local(b.start).date() == d]

    # ---------- reguli simple ----------
    def weekday(self, d: date) -> int:
        """Ziua săptămânii după care se lucrează în data d (ține cont de zilele speciale)."""
        return self.overrides.get(d, d.weekday())

    def day_off(self, therapist_id: int | None, d: date) -> DayOff | None:
        for off in self.days_off:
            if off.date_from <= d <= off.date_to and off.therapist_id in (None, therapist_id):
                return off
        return None

    def therapist_window(self, therapist_id: int, weekday: int):
        """None = fără limite definite; listă (poate goală) = intervalele zilei."""
        rows = self.th_avail.get(therapist_id)
        if not rows:
            return None
        return sorted((s, e) for wd, s, e in rows if wd == weekday)

    def child_window(self, child_id: int, weekday: int):
        rows = self.child_avail.get(child_id)
        if not rows:
            return None
        return sorted((s, e) for wd, s, e in rows if wd == weekday)

    def compatible(self, therapist_id: int, child_id: int) -> bool:
        allowed = self.compat.get(therapist_id)
        return not allowed or child_id in allowed

    def group_for(self, child_ids) -> tuple[int | None, str | None]:
        ids = frozenset(child_ids)
        if len(ids) < 2:
            return None, None
        names = " + ".join(sorted(self.child_name(c) for c in ids))
        for a in ids:
            for b in ids:
                if a < b and frozenset((a, b)) in self.forbidden:
                    return None, (f"{self.child_name(a)} și {self.child_name(b)} nu pot fi "
                                  "în același grup (combinație interzisă).")
        same = [gid for gid, g in self.groups.items() if g["members"] == ids]
        approved = [gid for gid in same if self.groups[gid]["approved"]]
        if approved:
            return approved[0], None
        if same:
            return None, f"Grupul {names} nu este încă aprobat de coordonator."
        return None, f"{names} nu formează un grup aprobat."

    # ---------- verificarea unui interval ----------
    def problems(self, child_ids, therapist_id: int, start: datetime, end: datetime, *,
                 group_id: int | None = None, exclude=frozenset(),
                 check_group: bool = True) -> list[str]:
        start, end = stored(start), stored(end)
        out: list[str] = []
        if end <= start:
            return ["Ora de final trebuie să fie după ora de început."]
        ls, le = local(start), local(end)
        d = ls.date()
        wd = self.weekday(d)
        if le.date() != d and not (le.time() == time(0, 0)):
            out.append("Programarea trebuie să înceapă și să se termine în aceeași zi.")
        self.ensure_day(d)
        when = f"{WEEKDAYS[ls.weekday()]} {hm(ls)}–{hm(le)}"
        th = self.therapists.get(therapist_id)
        tname = self.therapist_name(therapist_id)
        child_ids = list(dict.fromkeys(child_ids))

        if not th:
            return ["Terapeut inexistent."]
        if not th.is_active:
            out.append(f"{tname} este inactiv.")

        off = self.day_off(therapist_id, d)
        if off:
            who = "Asociația are" if off.therapist_id is None else f"{tname} are"
            out.append(f"{who} {DAY_OFF_LABEL.get(off.type, 'zi liberă')} pe {d:%d.%m.%Y}.")

        window = self.therapist_window(therapist_id, wd)
        if window is not None:
            if not window:
                out.append(f"{tname} nu lucrează {WEEKDAYS[wd]}.")
            elif not any(s <= ls.time() and le.time() <= e for s, e in window):
                out.append(f"{when} este în afara programului lui {tname} ({_intervals(window)}).")
        for bwd, bs, be, note in self.blocks.get(therapist_id, []):
            if bwd == wd and bs < le.time() and ls.time() < be:
                out.append(f"{tname} are interval blocat {WEEKDAYS[wd]} {hm(bs)}–{hm(be)}"
                           + (f" ({note})" if note else "") + ".")

        for b in self._by_th[therapist_id]:
            if b.appointment_id in exclude or not _overlap(start, end, b.start, b.end):
                continue
            if group_id is not None and b.group_id == group_id and b.start == start and b.end == end:
                continue  # același grup, aceeași oră
            out.append(f"{tname} are deja o programare {hm(b.start)}–{hm(b.end)} "
                       f"cu {self.child_name(b.child_id)}.")
            break

        for cid in child_ids:
            c = self.children.get(cid)
            cname = self.child_name(cid)
            if not c:
                out.append("Copil inexistent.")
                continue
            if not c.is_active:
                out.append(f"{cname} este inactiv.")
            if not self.compatible(therapist_id, cid):
                out.append(f"{tname} nu lucrează cu {cname} (relație copil–terapeut nepermisă).")
            cwin = self.child_window(cid, wd)
            if cwin is not None:
                if not cwin:
                    out.append(f"{cname} nu este disponibil {WEEKDAYS[wd]}.")
                elif not any(s <= ls.time() and le.time() <= e for s, e in cwin):
                    out.append(f"{cname} nu este disponibil {when} (disponibil {_intervals(cwin)}).")
            for b in self._by_child[cid]:
                if b.appointment_id in exclude or not _overlap(start, end, b.start, b.end):
                    continue
                out.append(f"{cname} are deja o programare {hm(b.start)}–{hm(b.end)} "
                           f"cu {self.therapist_name(b.therapist_id)}.")
                break

        if check_group and len(child_ids) > 1:
            gid, problem = self.group_for(child_ids)
            if problem:
                out.append(problem)
            elif gid is not None:
                allowed = self.groups[gid]["therapists"]
                if allowed and therapist_id not in allowed:
                    names = ", ".join(sorted(self.therapist_name(t) for t in allowed))
                    out.append(f"Grupul poate fi luat doar de: {names}.")
        return list(dict.fromkeys(out))

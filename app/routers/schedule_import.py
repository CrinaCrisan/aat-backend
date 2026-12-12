import re
import unicodedata
from datetime import date, datetime, time as _t, timedelta
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session as DbSession

import app.models as m
from app.database import get_db
from app.deps import require_role
from app.schemas.importer import ImportOut, PreviewItem
from app.security import hash_password
from app.services.excel_import import parse_schedule

router = APIRouter(prefix="/schedule", tags=["schedule"])

TZ = ZoneInfo("Europe/Bucharest")
DEFAULT_PASSWORD = "parola123"

# Reguli de grup din foaia "Reguli demo" (aprobate pentru demo)
DEMO_GROUPS = [
    ("A.C.", "A.S."),
    ("A.C.", "N.D."),
    ("A.S.", "N.D."),
    ("A.C.", "A.S.", "N.D."),
]

ACTIVE_STATUSES = (m.AppointmentStatus.PLANIFICAT, m.AppointmentStatus.EFECTUAT)


def _slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]", "", s) or "x"


def _default_week_start() -> date:
    today = datetime.now(TZ).date()
    monday = today - timedelta(days=today.weekday())
    if today.weekday() >= 5:  # sâmbătă/duminică -> săptămâna viitoare
        monday += timedelta(days=7)
    return monday


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo is not None else d.replace(tzinfo=ZoneInfo("UTC"))


def _overlap(a_s, a_e, b_s, b_e) -> bool:
    return a_s < b_e and b_s < a_e


@router.post("/import", response_model=ImportOut)
def import_schedule(
    file: UploadFile = File(..., description="Fișier .xlsx cu orarul"),
    sheet: str = Query("Demo 10 copii", description="Numele foii din Excel"),
    week_start: Optional[date] = Query(
        None,
        description="O dată din prima săptămână de importat (se ia luni). "
        "Implicit: săptămâna curentă (sau cea viitoare, în weekend).",
    ),
    weeks: int = Query(1, ge=1, le=8, description="De câte ori se repetă săptămâna"),
    dry_run: bool = Query(True, description="True = doar previzualizare, nu salvează nimic"),
    create_demo_groups: bool = Query(
        False, description="Creează grupurile aprobate din foaia 'Reguli demo'"
    ),
    db: DbSession = Depends(get_db),
    user=Depends(require_role(m.Role.COORDONATOR)),
):
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(400, "Fișierul trebuie să fie .xlsx")

    try:
        parsed = parse_schedule(file.file.read(), sheet)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # fișier corupt etc.
        raise HTTPException(400, f"Nu am putut citi fișierul: {e}")

    monday = (week_start or _default_week_start())
    monday = monday - timedelta(days=monday.weekday())

    warnings: list[str] = list(parsed.warnings)
    conflicts: list[str] = []
    seen: set[str] = set()

    def warn(msg: str):
        if msg not in seen:
            seen.add(msg)
            warnings.append(msg)

    def conflict(msg: str):
        if msg not in seen:
            seen.add(msg)
            conflicts.append(msg)

    try:
        # ---------- terapeuți ----------
        existing_users = {
            u.full_name.strip().lower(): u
            for u in db.scalars(select(m.User).where(m.User.role == m.Role.TERAPEUT))
        }
        therapists: dict[str, m.User] = {}
        therapists_created: list[str] = []
        for name in parsed.therapists:
            u = existing_users.get(name.lower())
            if u is None:
                base = f"terapeut.{_slug(name)}@aat.ro"
                email, n = base, 1
                while db.scalar(select(m.User.id).where(m.User.email == email)):
                    n += 1
                    email = base.replace("@", f"{n}@")
                u = m.User(
                    full_name=name,
                    email=email,
                    password_hash=hash_password(DEFAULT_PASSWORD),
                    role=m.Role.TERAPEUT,
                    is_active=True,
                )
                db.add(u)
                db.flush()
                therapists_created.append(name)
            therapists[name] = u

        # ---------- copii ----------
        existing_children = {
            c.full_name.strip().lower(): c for c in db.scalars(select(m.Child))
        }
        children: dict[str, m.Child] = {}
        children_created: list[str] = []
        for slot in parsed.slots:
            for k in slot.children:
                if k in children:
                    continue
                c = existing_children.get(k.lower())
                if c is None:
                    c = m.Child(full_name=k, is_active=True)
                    db.add(c)
                    db.flush()
                    existing_children[k.lower()] = c
                    children_created.append(k)
                children[k] = c

        # ---------- disponibilitate terapeuți ----------
        for name, u in therapists.items():
            for wd, (a, b) in parsed.availability.get(name, {}).items():
                db.execute(
                    delete(m.TherapistAvailability).where(
                        m.TherapistAvailability.therapist_id == u.id,
                        m.TherapistAvailability.weekday == wd,
                    )
                )
                db.add(
                    m.TherapistAvailability(
                        therapist_id=u.id, weekday=wd, start_time=a, end_time=b
                    )
                )
            db.flush()
            has_any = db.scalar(
                select(func.count())
                .select_from(m.TherapistAvailability)
                .where(m.TherapistAvailability.therapist_id == u.id)
            )
            if not has_any:
                warn(
                    f"{name}: foaia nu are interval de lucru; am pus implicit luni–vineri 08:00–18:00."
                )
                for wd in range(5):
                    db.add(
                        m.TherapistAvailability(
                            therapist_id=u.id,
                            weekday=wd,
                            start_time=_t(8, 0),
                            end_time=_t(18, 0),
                        )
                    )

        # ---------- grupuri ----------
        groups_created: list[str] = []
        if create_demo_groups:
            for combo in DEMO_GROUPS:
                kids = [existing_children.get(k.lower()) for k in combo]
                if any(k is None for k in kids):
                    continue
                gname = "Grup " + "+".join(combo)
                if db.scalar(select(m.Group.id).where(m.Group.name == gname)):
                    continue
                g = m.Group(name=gname, approved=True)
                db.add(g)
                db.flush()
                for k in kids:
                    db.add(m.GroupMember(group_id=g.id, child_id=k.id))
                groups_created.append(gname)
            db.flush()

        members: dict[int, set] = {}
        for gm in db.scalars(select(m.GroupMember)):
            members.setdefault(gm.group_id, set()).add(gm.child_id)
        approved = {g.id for g in db.scalars(select(m.Group).where(m.Group.approved == True))}  # noqa: E712
        group_by_members = {
            frozenset(ids): gid for gid, ids in members.items() if gid in approved
        }

        # ---------- programări existente în interval ----------
        range_start = datetime.combine(monday, datetime.min.time(), tzinfo=TZ)
        range_end = range_start + timedelta(days=7 * weeks)
        existing = db.scalars(
            select(m.Appointment).where(
                m.Appointment.start_planned >= range_start,
                m.Appointment.start_planned < range_end,
            )
        ).all()
        keys = {(a.child_id, a.therapist_id, _aware(a.start_planned)) for a in existing}
        child_busy: dict[int, list] = {}
        th_busy: dict[int, list] = {}
        for a in existing:
            if a.status in ACTIVE_STATUSES:
                a_s, a_e = _aware(a.start_planned), _aware(a.end_planned)
                child_busy.setdefault(a.child_id, []).append((a_s, a_e))
                th_busy.setdefault(a.therapist_id, []).append((a_s, a_e, a.group_id))

        # ---------- creare programări ----------
        created = 0
        dups = 0
        skipped = 0
        preview: list[PreviewItem] = []

        for w in range(weeks):
            for slot in parsed.slots:
                day = monday + timedelta(days=slot.weekday + 7 * w)
                start = datetime.combine(day, slot.start, tzinfo=TZ)
                end = datetime.combine(day, slot.end, tzinfo=TZ)
                th = therapists[slot.therapist]
                kids = [children[k] for k in slot.children]
                when = f"{day.isoformat()} {slot.start:%H:%M}-{slot.end:%H:%M}"

                group_id = None
                if len(kids) > 1:
                    group_id = group_by_members.get(frozenset(k.id for k in kids))
                    if group_id is None:
                        conflict(
                            f"{slot.source}: grup neaprobat ({' + '.join(slot.children)}) "
                            f"la {slot.therapist}; programarea nu a fost importată."
                        )
                        skipped += 1
                        continue

                new_kids = [k for k in kids if (k.id, th.id, start) not in keys]
                dups += len(kids) - len(new_kids)
                if not new_kids:
                    continue

                bad = None
                for k in new_kids:
                    for s, e in child_busy.get(k.id, []):
                        if _overlap(start, end, s, e):
                            bad = f"{when}: {k.full_name} are deja altă programare suprapusă."
                            break
                    if bad:
                        break
                if not bad:
                    for s, e, gid in th_busy.get(th.id, []):
                        if _overlap(start, end, s, e) and not (
                            group_id is not None and gid == group_id
                        ):
                            bad = f"{when}: terapeutul {th.full_name} are deja altă programare suprapusă."
                            break
                if bad:
                    conflict(bad)
                    skipped += 1
                    continue

                for k in new_kids:
                    db.add(
                        m.Appointment(
                            child_id=k.id,
                            therapist_id=th.id,
                            group_id=group_id,
                            start_planned=start,
                            end_planned=end,
                            original_start_planned=start,
                            original_end_planned=end,
                            status=m.AppointmentStatus.PLANIFICAT,
                            created_by=user.id,
                        )
                    )
                    keys.add((k.id, th.id, start))
                    child_busy.setdefault(k.id, []).append((start, end))
                    created += 1
                th_busy.setdefault(th.id, []).append((start, end, group_id))
                if len(preview) < 60:
                    preview.append(
                        PreviewItem(
                            therapist=th.full_name,
                            children=[k.full_name for k in new_kids],
                            start_planned=start,
                            end_planned=end,
                        )
                    )

        if not dry_run:
            db.add(
                m.AuditLog(
                    user_id=user.id,
                    entity_type="schedule",
                    entity_id=None,
                    action="IMPORT",
                    new_value={
                        "file": file.filename,
                        "sheet": sheet,
                        "week_start": monday.isoformat(),
                        "weeks": weeks,
                        "appointments_created": created,
                        "duplicates_skipped": dups,
                        "conflicts_skipped": skipped,
                    },
                    reason="Import orar din Excel",
                )
            )
            db.commit()
        else:
            db.rollback()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise

    return ImportOut(
        dry_run=dry_run,
        sheet=sheet,
        week_start=monday,
        weeks=weeks,
        therapists_created=therapists_created,
        children_created=children_created,
        groups_created=groups_created,
        appointments_created=created,
        duplicates_skipped=dups,
        conflicts_skipped=skipped,
        conflicts=conflicts,
        warnings=warnings,
        preview=preview,
    )
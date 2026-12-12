"""Regulile din foaia „Reguli demo” a fișierului „Date Demo Hackathon AAT.xlsx”.

Se aplică idempotent: se pot rula de mai multe ori fără să dubleze date și
fără să șteargă modificările făcute ulterior de coordonator (ex. disponibilitatea lui A.S.).
"""
import re
import unicodedata
from datetime import time

from sqlalchemy import select
from sqlalchemy.orm import Session as DB

from app.models import (Child, ChildAvailability, ForbiddenPair, Group,
                        GroupMember, GroupTherapist, Role, TherapistChild,
                        User)
from app.security import hash_password

DEFAULT_PASSWORD = "parola123"

# 1. Norme: terapeut -> (ore contract/zi, ore terapie/zi)
NORMS = {"A.A.": (8.0, 6.5), "L.": (6.0, 5.0), "Ș.": (8.0, 6.5)}

# 1. Relații copil–terapeut din eșantion
COMPAT = {
    "A.A.": ["A.C.", "A.M.", "A.S.", "D.B.", "D.C.", "N.D."],
    "L.": ["A.C.", "A.R.", "A.S.", "D.B.", "M.B.", "N.D.", "R.A."],
    "Ș.": ["A.C.", "A.R.", "A.M.", "A.S.", "D.C.", "M.B.", "M.N.", "N.D.", "R.A."],
}

# 2. Toți cei 10 copii sunt disponibili luni–vineri, 08:00–18:30
CHILD_DAYS = range(5)
CHILD_FROM, CHILD_TO = time(8, 0), time(18, 30)

# 3. Grupuri: perechile sunt permise; trio-ul doar dacă îl aprobă coordonatorul
GROUP_THERAPISTS = ["A.A.", "L."]
GROUPS = [
    (("A.C.", "A.S."), True),
    (("A.C.", "N.D."), True),
    (("A.S.", "N.D."), True),
    (("A.C.", "A.S.", "N.D."), False),
]
FORBIDDEN = [("D.B.", "D.C.")]

CHILDREN = sorted({c for kids in COMPAT.values() for c in kids})


def slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name)
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]", "", s) or "x"


def therapist_email(name: str) -> str:
    return f"terapeut.{slug(name)}@aat.ro"


def get_or_create_therapist(db: DB, name: str, created: list | None = None) -> User:
    u = db.scalar(select(User).where(User.role == Role.TERAPEUT, User.full_name == name))
    if u is None:
        base = therapist_email(name)
        email, n = base, 1
        while db.scalar(select(User.id).where(User.email == email)):
            n += 1
            email = base.replace("@", f"{n}@")
        u = User(full_name=name, email=email, role=Role.TERAPEUT, is_active=True,
                 password_hash=hash_password(DEFAULT_PASSWORD))
        db.add(u)
        db.flush()
        if created is not None:
            created.append({"name": name, "email": email, "password": DEFAULT_PASSWORD})
    return u


def get_or_create_child(db: DB, name: str, created: list | None = None) -> Child:
    c = db.scalar(select(Child).where(Child.full_name == name))
    if c is None:
        c = Child(full_name=name, is_active=True)
        db.add(c)
        db.flush()
        if created is not None:
            created.append(name)
    return c


def apply_demo_rules(db: DB) -> dict:
    """Creează/actualizează normele, relațiile, disponibilitatea, grupurile și perechile interzise."""
    accounts: list = []
    children_created: list = []
    th = {n: get_or_create_therapist(db, n, accounts) for n in COMPAT}
    ch = {n: get_or_create_child(db, n, children_created) for n in CHILDREN}

    for name, (contract, therapy) in NORMS.items():
        th[name].contract_hours_per_day = contract
        th[name].therapy_hours_per_day = therapy

    links = 0
    for name, kids in COMPAT.items():
        have = set(db.scalars(select(TherapistChild.child_id).where(
            TherapistChild.therapist_id == th[name].id)))
        for k in kids:
            if ch[k].id not in have:
                db.add(TherapistChild(therapist_id=th[name].id, child_id=ch[k].id))
                links += 1

    avail = 0
    for k in CHILDREN:
        if not db.scalar(select(ChildAvailability.id).where(
                ChildAvailability.child_id == ch[k].id).limit(1)):
            for wd in CHILD_DAYS:
                db.add(ChildAvailability(child_id=ch[k].id, weekday=wd,
                                         start_time=CHILD_FROM, end_time=CHILD_TO))
            avail += 1

    groups_created = []
    allowed = [th[n].id for n in GROUP_THERAPISTS]
    existing = {frozenset(m.child_id for m in g.members): g for g in db.scalars(select(Group))}
    for kids, approved in GROUPS:
        ids = frozenset(ch[k].id for k in kids)
        g = existing.get(ids)
        if g is None:
            g = Group(name="Grup " + " + ".join(kids), approved=approved)
            g.members = [GroupMember(child_id=i) for i in sorted(ids)]
            db.add(g)
            db.flush()
            groups_created.append(g.name)
        if not g.therapists:
            g.therapists = [GroupTherapist(therapist_id=t) for t in allowed]

    forbidden_created = 0
    for a, b in FORBIDDEN:
        x, y = sorted((ch[a].id, ch[b].id))
        if not db.scalar(select(ForbiddenPair.id).where(
                ForbiddenPair.child_a_id == x, ForbiddenPair.child_b_id == y)):
            db.add(ForbiddenPair(child_a_id=x, child_b_id=y, note="Interzis în exercițiul demo"))
            forbidden_created += 1
        # un grup existent cu perechea interzisă nu mai rămâne aprobat
        for ids, g in existing.items():
            if {x, y} <= ids and g.approved:
                g.approved = False

    db.flush()
    return {
        "accounts_created": accounts,
        "children_created": children_created,
        "compat_links_created": links,
        "children_with_default_availability": avail,
        "groups_created": groups_created,
        "forbidden_pairs_created": forbidden_created,
    }

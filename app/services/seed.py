"""Date demo: conturi, regulile din „Reguli demo” și orarul din foaia „Demo 10 copii”."""
import logging
from datetime import date
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DB

from app.models import Role, User
from app.security import hash_password
from app.services.demo_rules import DEFAULT_PASSWORD, apply_demo_rules
from app.services.excel_import import parse_schedule
from app.services.schedule_import import run_import

log = logging.getLogger("aat.seed")
DEMO_FILE = Path(__file__).resolve().parents[2] / "data" / "Date_Demo_Hackaton_AAT.xlsx"

BASE_ACCOUNTS = [
    ("Maria Coordonator", "coordonator@aat.ro", Role.COORDONATOR),
    ("Ion Conducere", "conducere@aat.ro", Role.CONDUCERE),
]


def ensure_accounts(db: DB) -> list[str]:
    created = []
    for name, email, role in BASE_ACCOUNTS:
        if not db.scalar(select(User.id).where(User.email == email)):
            db.add(User(full_name=name, email=email, role=role,
                        password_hash=hash_password(DEFAULT_PASSWORD)))
            created.append(email)
    db.flush()
    return created


def seed_demo(db: DB, *, mode: str = "luna", target_date: date | None = None,
              source_weekday: int | None = None) -> dict:
    """Idempotent: nu dublează date. mode='zi' pune o zi din Excel pe target_date (util în weekend)."""
    accounts = ensure_accounts(db)
    rules = apply_demo_rules(db)
    result = {"accounts": accounts, "rules": rules, "import": None}
    if DEMO_FILE.exists():
        parsed = parse_schedule(DEMO_FILE.read_bytes(), "Demo 10 copii")
        coord = db.scalar(select(User).where(User.email == "coordonator@aat.ro"))
        result["import"] = run_import(
            db, parsed, user_id=coord.id if coord else None, sheet="Demo 10 copii", mode=mode,
            week_start=None, weeks=1, source_weekday=source_weekday, target_date=target_date,
            apply_rules=False, skip_past=mode != "zi")
    db.commit()
    return result


def seed_if_empty(session_factory) -> None:
    db = session_factory()
    try:
        if db.scalar(select(func.count()).select_from(User)):
            return
        r = seed_demo(db)
        log.info("Baza era goală: am încărcat datele demo (%s programări).",
                 r["import"]["appointments_created"] if r["import"] else 0)
    except Exception:
        db.rollback()
        log.exception("Nu am putut încărca datele demo")
    finally:
        db.close()

"""Aduce schema bazei de date la zi la pornirea aplicației.

Pe Render nu e nevoie de o comandă separată `alembic upgrade head`:
la fiecare deploy aplicația rulează singură migrările lipsă.
Un lock Postgres împiedică două procese să migreze în același timp.
"""
import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text

from app.database import engine

log = logging.getLogger("aat.migrations")

ROOT = Path(__file__).resolve().parents[1]
FIRST_REVISION = "6e68748beddc"
LOCK_ID = 727274


def _config(connection) -> Config:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.attributes["configure_logger"] = False
    cfg.attributes["connection"] = connection
    return cfg


def upgrade_database() -> None:
    with engine.connect() as conn:
        is_pg = conn.dialect.name == "postgresql"
        if is_pg:
            conn.execute(text("SELECT pg_advisory_lock(:id)"), {"id": LOCK_ID})
            conn.commit()
        try:
            tables = set(inspect(conn).get_table_names())
            cfg = _config(conn)
            if "alembic_version" not in tables and "users" in tables:
                # baza a fost creată fără Alembic: o marcăm la prima versiune
                log.info("Baza existentă fără alembic_version: stamp %s", FIRST_REVISION)
                command.stamp(cfg, FIRST_REVISION)
                conn.commit()
            command.upgrade(cfg, "head")
            conn.commit()
        finally:
            if is_pg:
                conn.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": LOCK_ID})
                conn.commit()

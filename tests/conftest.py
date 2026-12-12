"""Testele rulează pe o bază Postgres separată (TEST_DATABASE_URL), golită la început.

    TEST_DATABASE_URL=postgresql+psycopg://user@host/aat_test pytest -q
"""
import os
from datetime import datetime
from pathlib import Path

import pytest

TEST_DB = os.environ.get("TEST_DATABASE_URL")
if not TEST_DB:
    pytest.skip("Setează TEST_DATABASE_URL (o bază Postgres de test, va fi golită)",
                allow_module_level=True)
os.environ["DATABASE_URL"] = TEST_DB
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ["SEED_IF_EMPTY"] = "false"
os.environ["AUTO_MIGRATE"] = "true"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import timeutil  # noqa: E402
from app.database import engine  # noqa: E402

DEMO_XLSX = Path(__file__).resolve().parents[1] / "data" / "Date_Demo_Hackaton_AAT.xlsx"


def at(y, mo, d, h, mi=0, s=0):
    return datetime(y, mo, d, h, mi, s, tzinfo=timeutil.TZ)


@pytest.fixture(scope="session")
def client():
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    from app.main import app
    from app.services.seed import ensure_accounts
    from app.database import SessionLocal
    with TestClient(app) as c:
        db = SessionLocal()
        ensure_accounts(db)
        db.commit()
        db.close()
        yield c
    timeutil.freeze(None)


class Api:
    def __init__(self, client, email):
        self.c = client
        r = client.post("/auth/login", json={"email": email, "password": "parola123"})
        assert r.status_code == 200, r.text
        self.h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    def get(self, path, **kw):
        return self.c.get(path, headers=self.h, **kw)

    def post(self, path, json=None, **kw):
        return self.c.post(path, headers=self.h, json=json, **kw)

    def put(self, path, json=None):
        return self.c.put(path, headers=self.h, json=json)

    def patch(self, path, json=None):
        return self.c.patch(path, headers=self.h, json=json)


@pytest.fixture(scope="session")
def login(client):
    cache = {}

    def get(email):
        if email not in cache:
            cache[email] = Api(client, email)
        return cache[email]
    return get

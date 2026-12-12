import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import SessionLocal
from app.routers import (admin, appointments, auth, day, exceptions, live,
                         planner, reports, schedule, schedule_import,
                         sessions, ws)
from app.services.realtime import broadcast

log = logging.getLogger("aat")


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.AUTO_MIGRATE:
        from app.migrations import upgrade_database
        await run_in_threadpool(upgrade_database)
    if settings.SEED_IF_EMPTY:
        from app.services.seed import seed_if_empty
        await run_in_threadpool(seed_if_empty, SessionLocal)
    yield


app = FastAPI(title="AAT Backend", lifespan=lifespan)

origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "https://aat-zg99.onrender.com",
    "https://aat-tracker.onrender.com",
] + [o.strip().rstrip("/") for o in settings.CORS_ORIGINS.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    # telefoanele din aceeași rețea, în dezvoltare (http://192.168.x.x:3000)
    allow_origin_regex=r"http://(192\.168|10)\.\d+\.\d+(\.\d+)?:3000",
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


@app.middleware("http")
async def notify_live(request: Request, call_next):
    """După orice modificare reușită, ecranele live (coordonator/conducere) se actualizează imediat."""
    response = await call_next(request)
    if (request.method in ("POST", "PUT", "PATCH", "DELETE") and response.status_code < 400
            and not request.url.path.startswith("/auth")):
        try:
            await broadcast()
        except Exception:  # notificarea nu are voie să strice răspunsul
            log.exception("broadcast eșuat")
    return response


app.include_router(auth.router)
app.include_router(sessions.router)
app.include_router(schedule.router)
app.include_router(schedule_import.router)
app.include_router(live.router)
app.include_router(ws.router)
app.include_router(reports.router)
app.include_router(appointments.router)
app.include_router(exceptions.router)
app.include_router(admin.router)
app.include_router(day.router)
app.include_router(planner.router)


@app.get("/")
def root():
    return {"service": "AAT Backend", "docs": "/docs"}


@app.get("/health")
def health():
    return {"ok": True}

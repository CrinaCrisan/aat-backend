from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import (auth, live, reports, schedule, schedule_import,
                         sessions, ws)

from app.routers import admin, appointments, exceptions

from app.routers import day

app = FastAPI(title="AAT Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "https://aat-zg99.onrender.com",
        "https://aat-tracker.onrender.com",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sessions.router)
app.include_router(auth.router)
app.include_router(schedule.router)
app.include_router(schedule_import.router)
app.include_router(live.router)
app.include_router(ws.router)
app.include_router(reports.router)
app.include_router(appointments.router)
app.include_router(exceptions.router)
app.include_router(admin.router)
app.include_router(day.router)


@app.get("/")
def root():
    return {"service": "AAT Backend", "docs": "/docs"}


@app.get("/health")
def health():
    return {"ok": True}

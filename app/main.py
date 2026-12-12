from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import sessions


from app.routers import auth, schedule

from app.routers import live

from app.routers import ws

from app.routers import reports

app = FastAPI(title="AAT Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # îl restrângem mai târziu la domeniul frontend-ului
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sessions.router)
app.include_router(auth.router)
app.include_router(schedule.router)


@app.get("/")
def root():
    return {"service": "AAT Backend", "docs": "/docs"}


@app.get("/health")
def health():
    return {"ok": True}

app.include_router(live.router)
app.include_router(ws.router)
app.include_router(reports.router)

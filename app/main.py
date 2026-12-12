from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import sessions


from app.routers import auth

from app.routers import live

from app.routers import ws

from app.routers import reports

from app.routers import day

app = FastAPI(title="AAT Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # îl restrângem mai târziu la domeniul frontend-ului
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sessions.router)
app.include_router(auth.router)


@app.get("/")
def root():
    return {"service": "AAT Backend", "docs": "/docs"}


@app.get("/health")
def health():
    return {"ok": True}

app.include_router(live.router)
app.include_router(ws.router)
app.include_router(reports.router)
app.include_router(day.router)

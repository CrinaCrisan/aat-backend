from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import sessions


app = FastAPI(title="AAT Backend")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # îl restrângem mai târziu la domeniul frontend-ului
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(sessions.router)
@app.get("/health")
def health():
    return {"ok": True}

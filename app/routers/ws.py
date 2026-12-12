from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt

from app.config import settings

router = APIRouter()
clients: set[WebSocket] = set()


async def broadcast():
    for ws in list(clients):
        try:
            await ws.send_json({"type": "live_changed"})
        except Exception:
            clients.discard(ws)


@router.websocket("/ws/live")
async def ws_live(ws: WebSocket, token: str):
    try:
        data = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except JWTError:
        await ws.close(code=1008)
        return
    if data.get("role") not in ("COORDONATOR", "CONDUCERE"):
        await ws.close(code=1008)
        return

    await ws.accept()
    clients.add(ws)
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        clients.discard(ws)

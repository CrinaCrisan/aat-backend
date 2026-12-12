from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.security import decode_access_token
from app.services.realtime import clients

router = APIRouter()


@router.websocket("/ws/live")
async def ws_live(ws: WebSocket, token: str):
    """Coordonatorul și conducerea primesc {"type": "live_changed"} după orice modificare."""
    data = decode_access_token(token)
    if not data or data.get("role") not in ("COORDONATOR", "CONDUCERE"):
        await ws.close(code=1008)
        return

    await ws.accept()
    clients.add(ws)
    try:
        while True:
            await ws.receive_text()  # ping-urile clientului țin conexiunea deschisă
    except WebSocketDisconnect:
        pass
    finally:
        clients.discard(ws)

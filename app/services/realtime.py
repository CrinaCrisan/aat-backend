"""Notificări live prin WebSocket: după orice modificare, ecranele live se reîncarcă."""
import asyncio
import logging

from fastapi import WebSocket

log = logging.getLogger("aat.realtime")
clients: set[WebSocket] = set()


async def broadcast(kind: str = "live_changed") -> None:
    dead = []
    for ws in list(clients):
        try:
            await asyncio.wait_for(ws.send_json({"type": kind}), timeout=2)
        except Exception:  # client închis sau blocat
            dead.append(ws)
    for ws in dead:
        clients.discard(ws)

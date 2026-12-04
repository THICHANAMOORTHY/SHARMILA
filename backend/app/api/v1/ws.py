from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect, status

from app.api.v1.helpers import assert_battery_read_access, resolve_battery
from app.authentication.dependencies import _resolve_profile_from_claims
from app.authentication.security import decode_and_verify_token
from app.core.database import SessionLocal
from app.services.websocket_hub import ws_hub

router = APIRouter(tags=["WebSocket"])


@router.websocket("/ws/battery/{battery_id}")
async def battery_websocket(
    websocket: WebSocket,
    battery_id: str,
    token: str = Query(default=""),
):
    auth_header = websocket.headers.get("authorization", "")
    raw_token = token or (auth_header[7:].strip() if auth_header.lower().startswith("bearer ") else "")
    if not raw_token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    db = SessionLocal()
    try:
        claims = decode_and_verify_token(raw_token)
        user = _resolve_profile_from_claims(db, claims)
        battery = resolve_battery(db, battery_id)
        assert_battery_read_access(user, battery)
        resolved_id = str(battery.id)
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        db.close()
        return
    finally:
        db.close()

    await ws_hub.connect(resolved_id, websocket)
    try:
        await websocket.send_json(
            {
                "event_type": "connected",
                "battery_id": resolved_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        while True:
            try:
                msg = await asyncio.wait_for(websocket.receive_text(), timeout=25.0)
                if msg == "ping":
                    await websocket.send_json({"event_type": "pong", "timestamp": datetime.now(timezone.utc).isoformat()})
            except asyncio.TimeoutError:
                await websocket.send_json({"event_type": "heartbeat", "timestamp": datetime.now(timezone.utc).isoformat()})
    except WebSocketDisconnect:
        await ws_hub.disconnect(resolved_id, websocket)
    except Exception:
        await ws_hub.disconnect(resolved_id, websocket)

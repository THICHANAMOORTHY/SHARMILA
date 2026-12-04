from __future__ import annotations

import asyncio
import json
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any, Dict, Set

from fastapi import WebSocket


class BatteryWebSocketHub:
    """
    Manages authenticated WebSocket connections grouped by battery_id.
    Note: For multi-worker cloud deployments, back this hub with Redis pub/sub or Supabase Realtime.
    """

    def __init__(self) -> None:
        self._connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, battery_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[battery_id].add(websocket)

    async def disconnect(self, battery_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            if battery_id in self._connections:
                self._connections[battery_id].discard(websocket)
                if not self._connections[battery_id]:
                    del self._connections[battery_id]

    async def broadcast(self, battery_id: str, event_type: str, payload: Dict[str, Any]) -> None:
        message = json.dumps(
            {
                "event_id": str(uuid.uuid4()),
                "event_type": event_type,
                "battery_id": battery_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "payload": payload,
            },
            default=str,
        )
        async with self._lock:
            sockets = list(self._connections.get(battery_id, set()))

        stale: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)

        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections.get(battery_id, set()).discard(ws)

    def active_subscriber_count(self, battery_id: str | None = None) -> int:
        if battery_id:
            return len(self._connections.get(battery_id, set()))
        return sum(len(s) for s in self._connections.values())


ws_hub = BatteryWebSocketHub()

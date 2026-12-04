import { useEffect, useRef, useState } from "react";
import { getStoredToken, WS_BASE_URL } from "@/services/api";

export interface WsEventMessage {
  event_id?: string;
  event_type: string;
  battery_id?: string;
  timestamp: string;
  payload?: Record<string, unknown>;
}

export function useBatterySocket(
  batteryId: string | undefined,
  onEvent: (msg: WsEventMessage) => void
) {
  const [wsState, setWsState] = useState<"connecting" | "connected" | "disconnected">("disconnected");
  const seenIds = useRef<Set<string>>(new Set());
  const onEventRef = useRef(onEvent);
  onEventRef.current = onEvent;

  useEffect(() => {
    if (!batteryId) {
      setWsState("disconnected");
      return;
    }
    const token = getStoredToken();
    if (!token) {
      setWsState("disconnected");
      return;
    }

    let closedByUser = false;
    let ws: WebSocket | null = null;
    let reconnectTimer: number | null = null;
    let pingTimer: number | null = null;

    const connect = () => {
      setWsState("connecting");
      const url = `${WS_BASE_URL}/ws/battery/${encodeURIComponent(batteryId)}?token=${encodeURIComponent(token)}`;
      ws = new WebSocket(url);

      ws.onopen = () => {
        setWsState("connected");
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send("ping");
          }
        }, 20000);
      };

      ws.onmessage = (ev) => {
        try {
          const data: WsEventMessage = JSON.parse(ev.data);
          if (data.event_id) {
            if (seenIds.current.has(data.event_id)) return;
            seenIds.current.add(data.event_id);
            if (seenIds.current.size > 300) {
              const first = seenIds.current.values().next().value;
              if (first) seenIds.current.delete(first);
            }
          }
          onEventRef.current(data);
        } catch {
          // ignore malformed event
        }
      };

      ws.onclose = () => {
        setWsState("disconnected");
        if (pingTimer) window.clearInterval(pingTimer);
        if (!closedByUser) {
          reconnectTimer = window.setTimeout(connect, 3000);
        }
      };

      ws.onerror = () => {
        ws?.close();
      };
    };

    connect();

    return () => {
      closedByUser = true;
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      if (pingTimer) window.clearInterval(pingTimer);
      ws?.close();
    };
  }, [batteryId]);

  return { wsState };
}

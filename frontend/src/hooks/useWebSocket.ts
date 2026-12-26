import { useEffect, useRef, useState } from 'react';
import type { LiveEvent } from '../types';

export interface WsMessage {
  type: string;
  data: any;
}

export function useLiveWebSocket() {
  const [connected, setConnected] = useState(false);
  const [latestReadings, setLatestReadings] = useState<LiveEvent[]>([]);
  const [liveAlerts, setLiveAlerts] = useState<any[]>([]);
  const [lastMessageAt, setLastMessageAt] = useState<string | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    let alive = true;
    let reconnectTimer: number | undefined;

    const connect = () => {
      if (!alive) return;
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = `${proto}//${window.location.host}/ws/live`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (alive) setConnected(true);
      };

      ws.onmessage = (evt) => {
        if (!alive) return;
        try {
          const parsed: WsMessage = JSON.parse(evt.data);
          setLastMessageAt(new Date().toISOString());
          if (parsed.type === 'reading') {
            setLatestReadings((prev) => [...prev.slice(-119), parsed.data as LiveEvent]);
          } else if (parsed.type === 'alert' || parsed.type === 'anomaly') {
            setLiveAlerts((prev) => [parsed.data, ...prev.slice(0, 29)]);
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        if (!alive) return;
        setConnected(false);
        reconnectTimer = window.setTimeout(connect, 3000);
      };

      ws.onerror = () => {
        ws.close();
      };
    };

    connect();
    const pingTimer = window.setInterval(() => {
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        wsRef.current.send('ping');
      }
    }, 15000);

    return () => {
      alive = false;
      window.clearInterval(pingTimer);
      if (reconnectTimer) window.clearTimeout(reconnectTimer);
      wsRef.current?.close();
    };
  }, []);

  return { connected, latestReadings, liveAlerts, lastMessageAt };
}

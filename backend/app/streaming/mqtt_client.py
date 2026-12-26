from __future__ import annotations

import json
import socket
import threading
from datetime import datetime, timezone
from typing import Any, Callable, Optional

import paho.mqtt.client as mqtt

from app.core.config import get_settings
from app.core.prometheus_metrics import (
    MQTT_CONNECTED_GAUGE,
    MQTT_MESSAGES_PUBLISHED,
    MQTT_MESSAGES_RECEIVED,
)


settings = get_settings()


class MQTTService:
    """Real Mosquitto MQTT publisher/subscriber with genuine socket & broker health checks."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._client: Optional[mqtt.Client] = None
        self._connected: bool = False
        self._last_error: Optional[str] = None
        self._last_checked_at: Optional[datetime] = None
        self._messages_published: int = 0
        self._messages_received: int = 0
        self._on_message_cb: Optional[Callable[[str, dict[str, Any]], None]] = None

    def _build_client(self, client_id_suffix: str) -> mqtt.Client:
        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=f"volterra-{client_id_suffix}",
        )
        if settings.MQTT_USERNAME:
            client.username_pw_set(settings.MQTT_USERNAME, settings.MQTT_PASSWORD)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        return client

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        with self._lock:
            self._connected = reason_code == 0
            self._last_checked_at = datetime.now(timezone.utc)
            if reason_code == 0:
                self._last_error = None
                MQTT_CONNECTED_GAUGE.set(1)
                if self._on_message_cb is not None:
                    client.subscribe(f"{settings.MQTT_TOPIC_PREFIX}/+/telemetry", qos=1)
                    client.subscribe(f"{settings.MQTT_TOPIC_PREFIX}/+/status", qos=1)
            else:
                self._last_error = f"MQTT broker rejected connection (code={reason_code})"
                MQTT_CONNECTED_GAUGE.set(0)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        with self._lock:
            self._connected = False
            MQTT_CONNECTED_GAUGE.set(0)
            if reason_code != 0:
                self._last_error = f"MQTT disconnected (reason={reason_code})"

    def _on_message(self, client, userdata, msg):
        with self._lock:
            self._messages_received += 1
        MQTT_MESSAGES_RECEIVED.inc()
        if self._on_message_cb:
            try:
                payload = json.loads(msg.payload.decode("utf-8"))
                self._on_message_cb(msg.topic, payload)
            except Exception as exc:
                with self._lock:
                    self._last_error = f"MQTT message parse error: {exc}"

    def connect(self, on_message: Optional[Callable[[str, dict[str, Any]], None]] = None) -> bool:
        self._on_message_cb = on_message
        try:
            if self._client is None:
                self._client = self._build_client("backend")
            self._client.connect(settings.MQTT_HOST, settings.MQTT_PORT, keepalive=30)
            self._client.loop_start()
            return True
        except Exception as exc:
            with self._lock:
                self._connected = False
                self._last_checked_at = datetime.now(timezone.utc)
                self._last_error = f"MQTT broker unreachable at {settings.MQTT_HOST}:{settings.MQTT_PORT}: {exc}"
            MQTT_CONNECTED_GAUGE.set(0)
            return False

    def disconnect(self) -> None:
        if self._client is not None:
            try:
                self._client.loop_stop()
                self._client.disconnect()
            except Exception:
                pass
        with self._lock:
            self._connected = False
        MQTT_CONNECTED_GAUGE.set(0)

    def publish_reading(self, device_code: str, payload: dict[str, Any]) -> bool:
        if not self._connected:
            # Attempt a quick reconnect if broker came online
            if not self.probe_health()["connected"]:
                return False
            self.connect(self._on_message_cb)
        if self._client is None or not self._connected:
            return False
        topic = f"{settings.MQTT_TOPIC_PREFIX}/{device_code}/telemetry"
        try:
            info = self._client.publish(topic, json.dumps(payload, default=str), qos=1)
            if info.rc == mqtt.MQTT_ERR_SUCCESS:
                with self._lock:
                    self._messages_published += 1
                MQTT_MESSAGES_PUBLISHED.inc()
                return True
            return False
        except Exception as exc:
            with self._lock:
                self._last_error = str(exc)
            return False

    def probe_health(self) -> dict[str, Any]:
        """Perform an actual TCP reachability + client state check against Mosquitto."""
        now = datetime.now(timezone.utc)
        tcp_ok = False
        tcp_err: Optional[str] = None
        try:
            with socket.create_connection((settings.MQTT_HOST, settings.MQTT_PORT), timeout=0.8):
                tcp_ok = True
        except OSError as exc:
            tcp_err = f"Cannot reach Mosquitto broker at {settings.MQTT_HOST}:{settings.MQTT_PORT} ({exc})"

        with self._lock:
            if not tcp_ok:
                self._connected = False
                self._last_error = tcp_err
                MQTT_CONNECTED_GAUGE.set(0)
            elif self._connected:
                MQTT_CONNECTED_GAUGE.set(1)
            self._last_checked_at = now
            return {
                "service": "mqtt_mosquitto",
                "host": settings.MQTT_HOST,
                "port": settings.MQTT_PORT,
                "topic_prefix": settings.MQTT_TOPIC_PREFIX,
                "status": "connected" if (tcp_ok and self._connected) else ("reachable_not_bound" if tcp_ok else "disconnected"),
                "connected": bool(tcp_ok and self._connected),
                "tcp_reachable": tcp_ok,
                "messages_published": self._messages_published,
                "messages_received": self._messages_received,
                "last_error": self._last_error,
                "last_checked_at": now.isoformat(),
            }


mqtt_service = MQTTService()

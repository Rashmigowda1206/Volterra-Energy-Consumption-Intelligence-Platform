from __future__ import annotations

import json
import socket
import threading
import time
from collections import deque
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from kafka import KafkaAdminClient, KafkaConsumer, KafkaProducer
from kafka.errors import KafkaError

from app.core.config import get_settings
from app.core.prometheus_metrics import (
    KAFKA_CONNECTED_GAUGE,
    KAFKA_MESSAGES_PROCESSED,
    KAFKA_MESSAGES_RECEIVED,
    KAFKA_PROCESSING_ERRORS,
)
from app.streaming.topics import ALL_TOPICS, KAFKA_TOPICS


settings = get_settings()


class KafkaPipelineService:
    """Real Apache Kafka Producer & Consumer manager with retry logic, logs, and genuine health checks."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._producer: Optional[KafkaProducer] = None
        self._consumer_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._connected: bool = False
        self._consumer_running: bool = False
        self._last_error: Optional[str] = None
        self._last_checked_at: Optional[datetime] = None

        self._messages_received: int = 0
        self._messages_processed: int = 0
        self._processing_errors: int = 0
        self._topic_counts: dict[str, int] = {t: 0 for t in ALL_TOPICS}
        self._logs: deque[dict[str, Any]] = deque(maxlen=120)

    def _log(self, level: str, topic: str, message: str) -> None:
        with self._lock:
            self._logs.appendleft(
                {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "level": level,
                    "topic": topic,
                    "message": message,
                }
            )

    def _tcp_reachable(self) -> tuple[bool, Optional[str]]:
        servers = [s.strip() for s in settings.KAFKA_BOOTSTRAP_SERVERS.split(",") if s.strip()]
        for srv in servers:
            host, _, port_str = srv.partition(":")
            port = int(port_str or "9092")
            try:
                with socket.create_connection((host, port), timeout=0.8):
                    return True, None
            except OSError as exc:
                last_err = f"Kafka broker unreachable at {host}:{port} ({exc})"
        return False, last_err if servers else "No KAFKA_BOOTSTRAP_SERVERS configured"

    def connect_producer(self) -> bool:
        tcp_ok, err = self._tcp_reachable()
        if not tcp_ok:
            with self._lock:
                self._connected = False
                self._last_error = err
            KAFKA_CONNECTED_GAUGE.set(0)
            return False

        try:
            self._producer = KafkaProducer(
                bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS.split(","),
                value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                key_serializer=lambda k: k.encode("utf-8") if k else None,
                retries=3,
                retry_backoff_ms=300,
                request_timeout_ms=3000,
                max_block_ms=3000,
            )
            with self._lock:
                self._connected = True
                self._last_error = None
            KAFKA_CONNECTED_GAUGE.set(1)
            self._log("INFO", KAFKA_TOPICS["RAW_READINGS"], "KafkaProducer connected")
            return True
        except Exception as exc:
            with self._lock:
                self._connected = False
                self._last_error = str(exc)
            KAFKA_CONNECTED_GAUGE.set(0)
            return False

    def publish(self, topic: str, payload: dict[str, Any], key: Optional[str] = None) -> bool:
        if self._producer is None and not self.connect_producer():
            return False
        try:
            future = self._producer.send(topic, key=key, value=payload)
            future.get(timeout=2.5)
            with self._lock:
                self._topic_counts[topic] = self._topic_counts.get(topic, 0) + 1
            return True
        except KafkaError as exc:
            with self._lock:
                self._connected = False
                self._last_error = f"Kafka publish error on {topic}: {exc}"
                self._processing_errors += 1
            KAFKA_CONNECTED_GAUGE.set(0)
            KAFKA_PROCESSING_ERRORS.inc()
            self._log("ERROR", topic, f"Publish failed: {exc}")
            return False

    def start_consumer(self, handler: Callable[[dict[str, Any]], None]) -> bool:
        if self._consumer_thread and self._consumer_thread.is_alive():
            return True
        tcp_ok, err = self._tcp_reachable()
        if not tcp_ok:
            with self._lock:
                self._consumer_running = False
                self._last_error = err
            return False

        self._stop_event.clear()

        def _loop():
            consumer = None
            while not self._stop_event.is_set():
                try:
                    consumer = KafkaConsumer(
                        KAFKA_TOPICS["RAW_READINGS"],
                        bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS.split(","),
                        group_id=settings.KAFKA_CONSUMER_GROUP,
                        auto_offset_reset=settings.KAFKA_AUTO_OFFSET_RESET,
                        enable_auto_commit=True,
                        value_deserializer=lambda b: json.loads(b.decode("utf-8")),
                        consumer_timeout_ms=1000,
                    )
                    with self._lock:
                        self._consumer_running = True
                        self._connected = True
                        self._last_error = None
                    KAFKA_CONNECTED_GAUGE.set(1)
                    self._log("INFO", KAFKA_TOPICS["RAW_READINGS"], f"Consumer subscribed (group={settings.KAFKA_CONSUMER_GROUP})")

                    while not self._stop_event.is_set():
                        for record in consumer:
                            if self._stop_event.is_set():
                                break
                            self.record_received()
                            try:
                                handler(record.value)
                                self.record_processed(KAFKA_TOPICS["PROCESSED_READINGS"])
                            except Exception as exc:
                                self.record_error(KAFKA_TOPICS["RAW_READINGS"], str(exc))
                except Exception as exc:
                    with self._lock:
                        self._consumer_running = False
                        self._last_error = f"Kafka consumer error: {exc}"
                    self._log("ERROR", KAFKA_TOPICS["RAW_READINGS"], f"Consumer retrying in 5s: {exc}")
                    time.sleep(5)
                finally:
                    if consumer is not None:
                        try:
                            consumer.close()
                        except Exception:
                            pass

        self._consumer_thread = threading.Thread(target=_loop, name="volterra-kafka-consumer", daemon=True)
        self._consumer_thread.start()
        return True

    def stop(self) -> None:
        self._stop_event.set()
        if self._producer is not None:
            try:
                self._producer.flush(timeout=2)
                self._producer.close(timeout=2)
            except Exception:
                pass
            self._producer = None
        with self._lock:
            self._consumer_running = False
            self._connected = False
        KAFKA_CONNECTED_GAUGE.set(0)

    def record_received(self) -> None:
        with self._lock:
            self._messages_received += 1
        KAFKA_MESSAGES_RECEIVED.inc()

    def record_processed(self, topic: str, note: Optional[str] = None) -> None:
        with self._lock:
            self._messages_processed += 1
            self._topic_counts[topic] = self._topic_counts.get(topic, 0) + 1
        KAFKA_MESSAGES_PROCESSED.inc()
        if note:
            self._log("INFO", topic, note)

    def record_error(self, topic: str, error: str) -> None:
        with self._lock:
            self._processing_errors += 1
            self._last_error = error
        KAFKA_PROCESSING_ERRORS.inc()
        self._log("ERROR", topic, error)

    def probe_health(self) -> dict[str, Any]:
        now = datetime.now(timezone.utc)
        tcp_ok, tcp_err = self._tcp_reachable()
        topics_present: list[str] = []
        broker_ok = False
        broker_err = tcp_err

        if tcp_ok:
            try:
                admin = KafkaAdminClient(
                    bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS.split(","),
                    request_timeout_ms=1500,
                )
                topics_present = sorted(admin.list_topics())
                admin.close()
                broker_ok = True
                broker_err = None
            except Exception as exc:
                broker_ok = False
                broker_err = f"Kafka metadata check failed: {exc}"

        with self._lock:
            self._connected = broker_ok
            if broker_err:
                self._last_error = broker_err
            self._last_checked_at = now
            KAFKA_CONNECTED_GAUGE.set(1 if broker_ok else 0)
            return {
                "service": "apache_kafka",
                "bootstrap_servers": settings.KAFKA_BOOTSTRAP_SERVERS,
                "consumer_group": settings.KAFKA_CONSUMER_GROUP,
                "status": "connected" if broker_ok else "disconnected",
                "connected": broker_ok,
                "consumer_healthy": bool(broker_ok and self._consumer_running),
                "configured_topics": ALL_TOPICS,
                "discovered_topics": topics_present,
                "topic_message_counts": dict(self._topic_counts),
                "messages_received": self._messages_received,
                "messages_processed": self._messages_processed,
                "processing_errors": self._processing_errors,
                "last_error": self._last_error,
                "recent_logs": list(self._logs)[:25],
                "last_checked_at": now.isoformat(),
            }


kafka_pipeline = KafkaPipelineService()

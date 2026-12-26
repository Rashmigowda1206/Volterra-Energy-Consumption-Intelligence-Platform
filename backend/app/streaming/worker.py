"""Standalone MQTT -> Kafka Producer -> Kafka Consumer -> TimescaleDB streaming worker."""
from __future__ import annotations

import logging
import signal
import sys
import time
from typing import Any

from app.core.database import SessionLocal
from app.services.ingestion_service import ingestion_service
from app.streaming.kafka_pipeline import kafka_pipeline
from app.streaming.mqtt_client import mqtt_service
from app.streaming.topics import KAFKA_TOPICS


logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("volterra.streaming.worker")


def on_mqtt_telemetry(topic: str, payload: dict[str, Any]) -> None:
    device_code = str(payload.get("device_code", "unknown"))
    if topic.endswith("/status"):
        kafka_pipeline.publish(KAFKA_TOPICS["DEVICE_STATUS"], payload, key=device_code)
        return
    kafka_pipeline.publish(KAFKA_TOPICS["RAW_READINGS"], payload, key=device_code)


def on_kafka_raw_reading(payload: dict[str, Any]) -> None:
    payload["ingested_via"] = "mqtt_kafka"
    with SessionLocal() as db:
        ingestion_service.process_reading(db, payload)
        db.commit()


def main() -> None:
    running = True

    def _handle_sig(_sig, _frame):
        nonlocal running
        running = False

    signal.signal(signal.SIGINT, _handle_sig)
    signal.signal(signal.SIGTERM, _handle_sig)

    logger.info("Starting VOLTERRA MQTT -> Kafka -> TimescaleDB streaming worker...")
    while running:
        if not mqtt_service.probe_health()["connected"]:
            mqtt_service.connect(on_message=on_mqtt_telemetry)
        if not kafka_pipeline.probe_health()["connected"]:
            kafka_pipeline.connect_producer()
        kafka_pipeline.start_consumer(on_kafka_raw_reading)
        time.sleep(5)

    logger.info("Shutting down streaming worker...")
    kafka_pipeline.stop()
    mqtt_service.disconnect()


if __name__ == "__main__":
    main()

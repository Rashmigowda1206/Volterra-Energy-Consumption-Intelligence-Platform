from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram, generate_latest, CONTENT_TYPE_LATEST

MQTT_MESSAGES_PUBLISHED = Counter(
    "volterra_mqtt_messages_published_total",
    "Total IoT telemetry messages published via MQTT",
)
MQTT_MESSAGES_RECEIVED = Counter(
    "volterra_mqtt_messages_received_total",
    "Total IoT telemetry messages received from MQTT",
)
KAFKA_MESSAGES_RECEIVED = Counter(
    "volterra_kafka_messages_received_total",
    "Total messages received by Kafka pipeline",
)
KAFKA_MESSAGES_PROCESSED = Counter(
    "volterra_kafka_messages_processed_total",
    "Total messages successfully processed and persisted",
)
KAFKA_PROCESSING_ERRORS = Counter(
    "volterra_kafka_processing_errors_total",
    "Total errors during Kafka message validation or persistence",
)
READING_INGESTION_LATENCY = Histogram(
    "volterra_reading_ingestion_latency_seconds",
    "Latency to validate and persist energy readings",
)
MQTT_CONNECTED_GAUGE = Gauge(
    "volterra_mqtt_connected",
    "1 when Mosquitto MQTT broker connection is active, 0 otherwise",
)
KAFKA_CONNECTED_GAUGE = Gauge(
    "volterra_kafka_connected",
    "1 when Apache Kafka broker connection is active, 0 otherwise",
)
ACTIVE_DEVICES_GAUGE = Gauge(
    "volterra_active_devices",
    "Current count of connected IoT devices",
)
LATEST_POWER_DEMAND_KW = Gauge(
    "volterra_latest_power_demand_kw",
    "Latest total active power demand across monitored fleet (kW)",
)
ANOMALIES_DETECTED_TOTAL = Counter(
    "volterra_anomalies_detected_total",
    "Total anomalies detected across energy readings",
)


def export_prometheus_metrics() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST

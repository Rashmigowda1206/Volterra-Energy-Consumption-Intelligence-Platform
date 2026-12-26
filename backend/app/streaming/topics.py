KAFKA_TOPICS = {
    "RAW_READINGS": "energy.raw.readings",
    "PROCESSED_READINGS": "energy.processed.readings",
    "ANOMALIES": "energy.anomalies",
    "ALERTS": "energy.alerts",
    "DEVICE_STATUS": "energy.device.status",
}

ALL_TOPICS = list(KAFKA_TOPICS.values())

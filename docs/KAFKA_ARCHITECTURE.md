# VOLTERRA Kafka & MQTT Streaming Architecture

## Pipeline Topology
```text
IoT Simulator / Physical Hardware
   │ MQTT QoS 1 (volterra/devices/{device_code}/telemetry)
   ▼
Mosquitto Broker (:1883)
   │ Python MQTT Subscriber (app/streaming/worker.py)
   ▼
KafkaProducer (kafka-python-ng, retries=3)
   │
   ├── Topic 1: energy.raw.readings
   ├── Topic 2: energy.processed.readings
   ├── Topic 3: energy.anomalies
   ├── Topic 4: energy.alerts
   └── Topic 5: energy.device.status
   │
   ▼ KafkaConsumer (group: volterra-energy-consumers)
IngestionService.process_reading()
   ├── Schema & electrical bounds validation
   ├── TimescaleDB / SQLAlchemy persistence (device_readings + energy_consumption)
   ├── Real-time anomaly & alert trigger
   ├── Prometheus metrics update
   └── WebSocket broadcast (/ws/live) -> React Dashboard
```

## Genuine Health Monitoring
`/api/v1/streaming/status` performs live TCP socket checks, `paho-mqtt` connection state verification, and `KafkaAdminClient.list_topics()` broker metadata probes. When brokers are offline, the UI reports `disconnected` with exact diagnostic errors and uses `DIRECT_LOCAL_FALLBACK` transparently for local simulator testing.

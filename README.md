# VOLTERRA – Energy Consumption Intelligence Platform

> **Understand Energy. Predict Demand. Eliminate Waste.**

VOLTERRA is an end-to-end, full-stack Energy Consumption Intelligence Platform combining IoT telemetry simulation, MQTT + Apache Kafka event streaming, TimescaleDB/PostgreSQL time-series storage, Machine Learning demand forecasting, Isolation Forest anomaly detection, evidence-backed efficiency recommendations, Grafana observability, and a VoltEdge dark fintech React UI.

## Live Deployment & Source

- **Live Web App (Vercel):** [https://volterra-energy-platform.vercel.app](https://volterra-energy-platform.vercel.app)
- **GitHub Repository:** [Rashmigowda1206/Volterra-Energy-Consumption-Intelligence-Platform](https://github.com/Rashmigowda1206/Volterra-Energy-Consumption-Intelligence-Platform)

> **Cloud Serverless vs. Full Stack:** The Vercel deployment runs the Vite React frontend and FastAPI backend together via [Vercel Services](vercel.json). When external `DATABASE_URL` / `POSTGRES_URL`, Kafka, MQTT, Redis, and Grafana services are not attached, the cloud instance uses container-local `/tmp/volterra` SQLite storage (ephemeral across cold starts) and accurately reports streaming/monitoring services as `disconnected`. Run `docker compose up -d --build` locally for persistent TimescaleDB, Mosquitto MQTT, Apache Kafka, Redis, Prometheus, and Grafana.

---

## Key Capabilities & Data Transparency

VOLTERRA strictly distinguishes **three separate data origins** across database tables, APIs, and UI views:

1. **HISTORICAL** — Public datasets (UCI Individual Household Electric Power Consumption, REFIT Electrical Load Measurements) and user-uploaded CSV/Excel datasets. Preserves original source URL, license, attribution, and site/household keys.
2. **SIMULATED** — Physics-informed diurnal, weekday/weekend, and appliance-specific IoT simulation engine labeled `SIMULATED` on every telemetry packet.
3. **LIVE HARDWARE** — Physical meter webhook & MQTT integration (`/api/v1/hardware/ingest`), explicitly reporting **`NOT CONFIGURED`** unless physical hardware devices are registered and configured.

---

## Architecture

```text
IoT Simulator / Physical Devices
        │
        ▼ (MQTT: volterra/devices/{device_code}/telemetry)
Mosquitto MQTT Broker
        │
        ▼ (Python MQTT Subscriber -> Kafka Producer)
Apache Kafka (5 Topics: raw.readings, processed.readings, anomalies, alerts, device.status)
        │
        ▼ (Kafka Consumer -> Validation, Normalization, Anomaly Evaluation)
PostgreSQL / TimescaleDB (Hypertables) + Redis Cache
        │
        ├──► FastAPI REST API + WebSocket (/ws/live) ──► React + TypeScript + Recharts Dashboard
        └──► Prometheus (/metrics) ──► Grafana (6 Provisioned Dashboards)
```

---

## Quick Start (Full Stack via Docker Compose)

```bash
cp .env.example .env
docker compose up -d --build
```

Services started:
- **React Frontend**: http://localhost:3000
- **FastAPI Backend & Swagger Docs**: http://localhost:8000 / http://localhost:8000/docs
- **Grafana**: http://localhost:3001 (`admin` / `volterra_grafana`)
- **Prometheus**: http://localhost:9090
- **TimescaleDB (PostgreSQL 16)**: `localhost:5432`
- **Apache Kafka (KRaft)**: `localhost:9092`
- **Mosquitto MQTT**: `localhost:1883`
- **Redis**: `localhost:6379`

---

## Standalone Local Development (Without Docker)

### 1. Backend Setup
```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Optional CLI import of authentic UCI Household Electric Power Consumption dataset:
```powershell
.\.venv\Scripts\python.exe scripts\download_sample_datasets.py 25000
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

**Default Bootstrap Admin (local dev only; configurable via `.env`):**
- Email: `admin@volterra.energy`
- Password: `VolterraAdmin!2026`

> **Note on Local Standalone Mode:** When external Mosquitto (`:1883`), Kafka (`:9092`), Redis (`:6379`), or Grafana (`:3001`) services are not running, VOLTERRA performs live socket/client probes and accurately displays them as `disconnected` in **Data Sources** and **Grafana Monitoring**, routing simulated readings via an explicitly labeled `DIRECT_LOCAL_FALLBACK` path without fabricating broker connectivity.

---

## Documentation Index

- [API Documentation](docs/API_DOCUMENTATION.md)
- [Dataset Documentation](docs/DATASET_DOCUMENTATION.md)
- [ML Methodology](docs/ML_METHODOLOGY.md)
- [Kafka & MQTT Streaming Architecture](docs/KAFKA_ARCHITECTURE.md)
- [IoT Simulation Engine](docs/IOT_SIMULATION.md)
- [Grafana Setup & Provisioning Guide](docs/GRAFANA_SETUP.md)
- [Testing & Validation Guide](docs/TESTING.md)

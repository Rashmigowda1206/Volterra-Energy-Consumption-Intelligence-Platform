# VOLTERRA Grafana Setup & Provisioning Guide

## Provisioned Datasources (`infrastructure/grafana/provisioning/datasources/datasources.yml`)
1. **Volterra-TimescaleDB** (`uid: volterra-timescaledb`): PostgreSQL 16 + TimescaleDB querying `device_readings`, `energy_consumption`, `devices`, `buildings`, `anomalies`.
2. **Volterra-Prometheus** (`uid: volterra-prometheus`): Scraping FastAPI `/metrics` every 10s.

## Provisioned Dashboards (`infrastructure/grafana/dashboards/`)
1. `01_live_electricity_consumption.json`
2. `02_power_demand_monitoring.json`
3. `03_iot_device_health.json`
4. `04_kafka_streaming_performance.json`
5. `05_energy_consumption_trends.json`
6. `06_anomaly_monitoring.json`

## Running Grafana
```bash
docker compose up -d postgres prometheus grafana
```
Access Grafana at http://localhost:3001 (default credentials `admin` / `volterra_grafana`, viewer embedding enabled for development inside VOLTERRA's **Grafana Monitoring** page).

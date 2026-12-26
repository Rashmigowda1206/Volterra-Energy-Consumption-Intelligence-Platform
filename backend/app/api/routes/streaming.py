from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import urllib.request

from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import check_database_health
from app.core.redis_client import redis_cache
from app.models.entities import User
from app.services.simulator_service import simulator_engine
from app.services.websocket_manager import ws_manager
from app.streaming.kafka_pipeline import kafka_pipeline
from app.streaming.mqtt_client import mqtt_service


router = APIRouter(prefix="/api/v1/streaming", tags=["Streaming & Infrastructure Health"])
settings = get_settings()


def _probe_http(url: str, label: str) -> dict:
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=0.8) as resp:
            return {"service": label, "url": url, "status": "connected" if resp.status < 400 else "degraded", "http_status": resp.status}
    except Exception as exc:
        return {"service": label, "url": url, "status": "disconnected", "detail": str(exc)}


@router.get("/status")
def get_streaming_status(_: User = Depends(get_current_user)):
    with ThreadPoolExecutor(max_workers=4) as pool:
        f_mqtt = pool.submit(mqtt_service.probe_health)
        f_kafka = pool.submit(kafka_pipeline.probe_health)
        f_db = pool.submit(check_database_health)
        f_redis = pool.submit(redis_cache.health)
        mqtt_status = f_mqtt.result()
        kafka_status = f_kafka.result()
        db_status = f_db.result()
        redis_status = f_redis.result()
    sim_status = simulator_engine.status()

    return {
        "mqtt": mqtt_status,
        "kafka": kafka_status,
        "database": db_status,
        "redis": redis_status,
        "websocket": {
            "status": "active",
            "connected_clients": ws_manager.active_connections_count,
            "endpoint": "/ws/live",
        },
        "simulator": sim_status,
        "pipeline_summary": {
            "full_broker_streaming": bool(mqtt_status["connected"] and kafka_status["connected"]),
            "active_transport": sim_status["transport_mode"],
            "note": (
                "Full MQTT -> Kafka -> TimescaleDB streaming active."
                if (mqtt_status["connected"] and kafka_status["connected"])
                else "External MQTT/Kafka brokers are disconnected; simulator uses explicit local fallback until Mosquitto/Kafka are started (e.g., via docker compose up)."
            ),
        },
    }


@router.get("/grafana-status")
def get_grafana_integration_status(_: User = Depends(get_current_user)):
    grafana_probe = _probe_http(f"{settings.GRAFANA_URL}/api/health", "grafana")
    prom_probe = _probe_http(f"{settings.PROMETHEUS_URL}/-/healthy", "prometheus")
    dashboards = [
        {
            "uid": "volterra-live-consumption",
            "title": "Live Electricity Consumption",
            "file": "01_live_electricity_consumption.json",
            "datasource": "Volterra-TimescaleDB",
            "url": f"{settings.GRAFANA_URL}/d/volterra-live-consumption",
        },
        {
            "uid": "volterra-power-demand",
            "title": "Power Demand Monitoring",
            "file": "02_power_demand_monitoring.json",
            "datasource": "Volterra-TimescaleDB",
            "url": f"{settings.GRAFANA_URL}/d/volterra-power-demand",
        },
        {
            "uid": "volterra-device-health",
            "title": "IoT Device Health",
            "file": "03_iot_device_health.json",
            "datasource": "Volterra-Prometheus / TimescaleDB",
            "url": f"{settings.GRAFANA_URL}/d/volterra-device-health",
        },
        {
            "uid": "volterra-kafka-streaming",
            "title": "Kafka & MQTT Streaming Performance",
            "file": "04_kafka_streaming_performance.json",
            "datasource": "Volterra-Prometheus",
            "url": f"{settings.GRAFANA_URL}/d/volterra-kafka-streaming",
        },
        {
            "uid": "volterra-energy-trends",
            "title": "Energy Consumption Trends",
            "file": "05_energy_consumption_trends.json",
            "datasource": "Volterra-TimescaleDB",
            "url": f"{settings.GRAFANA_URL}/d/volterra-energy-trends",
        },
        {
            "uid": "volterra-anomaly-monitoring",
            "title": "Anomaly Monitoring",
            "file": "06_anomaly_monitoring.json",
            "datasource": "Volterra-TimescaleDB",
            "url": f"{settings.GRAFANA_URL}/d/volterra-anomaly-monitoring",
        },
    ]
    return {
        "grafana": grafana_probe,
        "prometheus": prom_probe,
        "grafana_url": settings.GRAFANA_URL,
        "prometheus_url": settings.PROMETHEUS_URL,
        "dashboards": dashboards,
    }

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    alerts,
    analytics,
    anomalies,
    auth,
    buildings,
    dashboard,
    datasets,
    devices,
    forecasting,
    hardware,
    recommendations,
    reports,
    settings as settings_route,
    simulator,
    streaming,
    users,
)
from app.core.config import IS_VERCEL, get_settings
from app.core.database import Base, SessionLocal, check_database_health, engine
from app.core.prometheus_metrics import export_prometheus_metrics
from app.services.seed_service import seed_initial_data
from app.services.simulator_service import simulator_engine
from app.services.websocket_manager import ws_manager
from app.streaming.kafka_pipeline import kafka_pipeline
from app.streaming.mqtt_client import mqtt_service


settings = get_settings()
_INITIALIZED = False


def ensure_app_initialized() -> None:
    global _INITIALIZED
    if _INITIALIZED:
        return
    settings.ensure_directories()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_initial_data(db)
    _INITIALIZED = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    ensure_app_initialized()
    ws_manager.set_loop(asyncio.get_running_loop())

    if not IS_VERCEL:
        mqtt_service.probe_health()
        kafka_pipeline.probe_health()
    yield

    if simulator_engine.status()["state"] != "stopped":
        simulator_engine.stop()
    kafka_pipeline.stop()
    mqtt_service.disconnect()


app = FastAPI(
    title="VOLTERRA – Energy Consumption Intelligence Platform",
    description="Real-time energy monitoring, IoT streaming, ML demand forecasting, anomaly detection, and efficiency analytics.",
    version="1.0.0",
    lifespan=lifespan,
)


@app.middleware("http")
async def ensure_initialized_middleware(request, call_next):
    ensure_app_initialized()
    return await call_next(request)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in [
    auth.router,
    users.router,
    settings_route.router,
    devices.router,
    hardware.router,
    datasets.router,
    simulator.router,
    streaming.router,
    dashboard.router,
    analytics.router,
    buildings.router,
    forecasting.router,
    anomalies.router,
    recommendations.router,
    alerts.router,
    reports.router,
]:
    app.include_router(router)


@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "database": check_database_health(),
        "mqtt": mqtt_service.probe_health()["status"],
        "kafka": kafka_pipeline.probe_health()["status"],
        "simulator": simulator_engine.status()["state"],
    }


@app.get("/metrics")
def prometheus_metrics():
    payload, content_type = export_prometheus_metrics()
    return Response(content=payload, media_type=content_type)


@app.websocket("/ws/live")
async def websocket_live_stream(websocket: WebSocket):
    await ws_manager.connect(websocket)
    try:
        await websocket.send_json(
            {
                "type": "connected",
                "data": {
                    "simulator": simulator_engine.status(),
                    "mqtt_connected": mqtt_service.probe_health()["connected"],
                    "kafka_connected": kafka_pipeline.probe_health()["connected"],
                },
            }
        )
        while True:
            # Keep connection alive; echo ping/pong if client sends heartbeat
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong", "data": {}})
    except WebSocketDisconnect:
        ws_manager.disconnect(websocket)
    except Exception:
        ws_manager.disconnect(websocket)

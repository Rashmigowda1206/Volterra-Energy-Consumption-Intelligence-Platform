from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import ApplicationSetting, Device, User
from app.schemas.common import HardwareReadingInput


router = APIRouter(prefix="/api/v1/hardware", tags=["Live Hardware Integration"])


@router.get("/status")
def hardware_status(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cfg = db.execute(
        select(ApplicationSetting).where(ApplicationSetting.setting_key == "live_hardware_configured")
    ).scalar_one_or_none()
    is_configured = cfg is not None and cfg.setting_value.lower() == "true"

    hw_devices = db.execute(select(Device).where(Device.data_origin == "LIVE_HARDWARE")).scalars().all()
    if not is_configured or len(hw_devices) == 0:
        return {
            "status": "NOT CONFIGURED",
            "configured": False,
            "connected_devices": 0,
            "endpoint": "/api/v1/hardware/ingest",
            "protocol_support": ["MQTT (TLS/Auth)", "HTTPS Telemetry Webhook"],
            "detail": (
                "No physical smart meters or hardware gateways are configured. "
                "VOLTERRA will never fabricate live hardware readings."
            ),
        }

    connected = sum(1 for d in hw_devices if d.connection_status == "connected")
    return {
        "status": "CONFIGURED" if connected > 0 else "CONFIGURED_WAITING_DATA",
        "configured": True,
        "connected_devices": connected,
        "total_hardware_devices": len(hw_devices),
        "endpoint": "/api/v1/hardware/ingest",
        "detail": f"{connected} of {len(hw_devices)} physical devices reporting.",
    }


@router.post("/ingest")
def ingest_hardware_reading(
    payload: HardwareReadingInput,
    x_volterra_hardware_key: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    cfg = db.execute(
        select(ApplicationSetting).where(ApplicationSetting.setting_key == "live_hardware_configured")
    ).scalar_one_or_none()
    if cfg is None or cfg.setting_value.lower() != "true":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="LIVE HARDWARE NOT CONFIGURED: Physical meter integration is disabled.",
        )

    if not x_volterra_hardware_key:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing X-Volterra-Hardware-Key header")

    device = db.execute(
        select(Device).where(Device.device_code == payload.device_code, Device.data_origin == "LIVE_HARDWARE")
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail=f"Hardware device '{payload.device_code}' is not registered")

    from app.services.ingestion_service import ingestion_service

    reading_dict = {
        "device_code": payload.device_code,
        "recorded_at": (payload.recorded_at or datetime.now(timezone.utc)).isoformat(),
        "origin_type": "LIVE_HARDWARE",
        "voltage_v": payload.voltage_v,
        "current_a": payload.current_a,
        "active_power_w": payload.active_power_w,
        "reactive_power_var": payload.reactive_power_var,
        "energy_kwh": payload.energy_kwh,
        "power_factor": payload.power_factor,
        "frequency_hz": payload.frequency_hz,
        "ingested_via": "hardware_webhook",
    }
    res = ingestion_service.process_reading(db, reading_dict)
    db.commit()
    return {"accepted": True, "reading": res}

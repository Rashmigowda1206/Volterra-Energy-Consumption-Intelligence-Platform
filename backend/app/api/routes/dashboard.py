from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import Building, Device, DeviceReading, User
from app.services.analytics_service import get_dashboard_overview


router = APIRouter(prefix="/api/v1/dashboard", tags=["Command Centre & Live Monitoring"])


@router.get("/overview")
def dashboard_overview(
    origin_type: str = "ALL",
    building_id: Optional[int] = None,
    date_range: str = "all",
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_dashboard_overview(db=db, origin_type=origin_type, building_id=building_id, date_range=date_range)


@router.get("/live-feed")
def get_live_feed(
    building_id: Optional[int] = None,
    floor_id: Optional[int] = None,
    device_id: Optional[int] = None,
    category: Optional[str] = None,
    origin_type: str = "SIMULATED",
    limit: int = 80,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    dev_stmt = select(Device)
    if building_id is not None:
        dev_stmt = dev_stmt.where(Device.building_id == building_id)
    if floor_id is not None:
        dev_stmt = dev_stmt.where(Device.floor_id == floor_id)
    if device_id is not None:
        dev_stmt = dev_stmt.where(Device.id == device_id)
    if category:
        dev_stmt = dev_stmt.where(Device.category == category)

    devs = db.execute(dev_stmt).scalars().all()
    dev_map = {d.id: d for d in devs}
    b_map = {b.id: b.name for b in db.execute(select(Building)).scalars().all()}

    r_stmt = select(DeviceReading).order_by(desc(DeviceReading.recorded_at)).limit(min(limit, 300))
    if origin_type != "ALL":
        r_stmt = r_stmt.where(DeviceReading.origin_type == origin_type)
    if building_id is not None:
        r_stmt = r_stmt.where(DeviceReading.building_id == building_id)
    if device_id is not None:
        r_stmt = r_stmt.where(DeviceReading.device_id == device_id)
    elif floor_id is not None or category:
        if dev_map:
            r_stmt = r_stmt.where(DeviceReading.device_id.in_(list(dev_map.keys())))
        else:
            r_stmt = r_stmt.where(DeviceReading.id == -1)

    rows = db.execute(r_stmt).scalars().all()
    events = []
    for r in reversed(rows):
        d = dev_map.get(r.device_id)
        events.append(
            {
                "id": r.id,
                "device_id": r.device_id,
                "device_code": d.device_code if d else (r.household_or_site_key or "HISTORICAL"),
                "device_name": d.name if d else "Historical Dataset",
                "category": d.category if d else "aggregate",
                "building_id": r.building_id,
                "building_name": b_map.get(r.building_id, "Dataset Scope"),
                "origin_type": r.origin_type,
                "recorded_at": r.recorded_at.isoformat(),
                "voltage_v": r.voltage_v,
                "current_a": r.current_a,
                "active_power_w": r.active_power_w,
                "power_kw": round(r.active_power_w / 1000.0, 3),
                "reactive_power_var": r.reactive_power_var,
                "energy_kwh": r.energy_kwh,
                "power_factor": r.power_factor,
                "frequency_hz": r.frequency_hz,
                "ingested_via": r.ingested_via,
            }
        )

    return {
        "events": events,
        "devices": [
            {
                "id": d.id,
                "device_code": d.device_code,
                "name": d.name,
                "category": d.category,
                "building_id": d.building_id,
                "building_name": b_map.get(d.building_id, ""),
                "connection_status": d.connection_status,
                "data_origin": d.data_origin,
                "rated_power_w": d.rated_power_w,
                "fault_mode": d.fault_mode,
                "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
            }
            for d in devs
        ],
    }

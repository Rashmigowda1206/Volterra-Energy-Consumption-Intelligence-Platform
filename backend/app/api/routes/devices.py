from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import Building, Department, Device, DeviceReading, Floor, Organization, User
from app.schemas.common import BuildingCreate, DepartmentCreate, DeviceCreate, DeviceUpdate, FloorCreate


router = APIRouter(prefix="/api/v1/devices", tags=["Devices & Hierarchy"])


def _device_to_dict(d: Device, building_name: str = "", floor_name: str = "", dept_name: str = "") -> dict:
    return {
        "id": d.id,
        "device_code": d.device_code,
        "name": d.name,
        "category": d.category,
        "data_origin": d.data_origin,
        "organization_id": d.organization_id,
        "building_id": d.building_id,
        "building_name": building_name,
        "floor_id": d.floor_id,
        "floor_name": floor_name,
        "department_id": d.department_id,
        "department_name": dept_name,
        "nominal_voltage_v": d.nominal_voltage_v,
        "rated_power_w": d.rated_power_w,
        "sampling_interval_sec": d.sampling_interval_sec,
        "connection_status": d.connection_status,
        "is_enabled": d.is_enabled,
        "fault_mode": d.fault_mode,
        "last_seen_at": d.last_seen_at.isoformat() if d.last_seen_at else None,
        "metadata": d.metadata_json,
        "created_at": d.created_at.isoformat(),
    }


@router.get("/hierarchy")
def get_hierarchy(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    orgs = db.execute(select(Organization).order_by(Organization.id)).scalars().all()
    buildings = db.execute(select(Building).order_by(Building.id)).scalars().all()
    floors = db.execute(select(Floor).order_by(Floor.building_id, Floor.floor_number)).scalars().all()
    departments = db.execute(select(Department).order_by(Department.id)).scalars().all()
    devices = db.execute(select(Device).order_by(Device.id)).scalars().all()

    b_map = {b.id: b.name for b in buildings}
    f_map = {f.id: f.name for f in floors}
    dep_map = {dp.id: dp.name for dp in departments}

    tree = []
    for org in orgs:
        org_buildings = []
        for b in [b for b in buildings if b.organization_id == org.id]:
            b_floors = []
            for f in [f for f in floors if f.building_id == b.id]:
                f_depts = []
                for dp in [dp for dp in departments if dp.floor_id == f.id]:
                    dp_devs = [
                        _device_to_dict(dv, b_map.get(dv.building_id, ""), f_map.get(dv.floor_id, ""), dep_map.get(dv.department_id, ""))
                        for dv in devices
                        if dv.department_id == dp.id
                    ]
                    f_depts.append(
                        {
                            "id": dp.id,
                            "name": dp.name,
                            "code": dp.code,
                            "cost_center": dp.cost_center,
                            "devices": dp_devs,
                        }
                    )
                unassigned_floor_devs = [
                    _device_to_dict(dv, b_map.get(dv.building_id, ""), f_map.get(dv.floor_id, ""), "")
                    for dv in devices
                    if dv.floor_id == f.id and dv.department_id is None
                ]
                b_floors.append(
                    {
                        "id": f.id,
                        "floor_number": f.floor_number,
                        "name": f.name,
                        "area_sqm": f.area_sqm,
                        "departments": f_depts,
                        "unassigned_devices": unassigned_floor_devs,
                    }
                )
            unassigned_bld_devs = [
                _device_to_dict(dv, b_map.get(dv.building_id, ""), "", "")
                for dv in devices
                if dv.building_id == b.id and dv.floor_id is None
            ]
            org_buildings.append(
                {
                    "id": b.id,
                    "name": b.name,
                    "code": b.code,
                    "building_type": b.building_type,
                    "floor_area_sqm": b.floor_area_sqm,
                    "operating_hours": b.operating_hours,
                    "floors": b_floors,
                    "unassigned_devices": unassigned_bld_devs,
                }
            )
        tree.append(
            {
                "id": org.id,
                "name": org.name,
                "code": org.code,
                "industry": org.industry,
                "buildings": org_buildings,
            }
        )
    return {"organizations": tree}


@router.get("/")
def list_devices(
    building_id: Optional[int] = None,
    floor_id: Optional[int] = None,
    category: Optional[str] = None,
    connection_status: Optional[str] = None,
    data_origin: Optional[str] = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Device).order_by(Device.id)
    if building_id is not None:
        stmt = stmt.where(Device.building_id == building_id)
    if floor_id is not None:
        stmt = stmt.where(Device.floor_id == floor_id)
    if category:
        stmt = stmt.where(Device.category == category)
    if connection_status:
        stmt = stmt.where(Device.connection_status == connection_status)
    if data_origin:
        stmt = stmt.where(Device.data_origin == data_origin)

    devices = db.execute(stmt).scalars().all()
    b_map = {b.id: b.name for b in db.execute(select(Building)).scalars().all()}
    f_map = {f.id: f.name for f in db.execute(select(Floor)).scalars().all()}
    dep_map = {dp.id: dp.name for dp in db.execute(select(Department)).scalars().all()}
    return [
        _device_to_dict(d, b_map.get(d.building_id, ""), f_map.get(d.floor_id, ""), dep_map.get(d.department_id, ""))
        for d in devices
    ]


@router.get("/{device_id}")
def get_device_detail(device_id: int, _: User = Depends(get_current_user), db: Session = Depends(get_db)):
    device = db.execute(select(Device).where(Device.id == device_id)).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")

    bld = db.execute(select(Building).where(Building.id == device.building_id)).scalar_one_or_none()
    fl = db.execute(select(Floor).where(Floor.id == device.floor_id)).scalar_one_or_none() if device.floor_id else None
    dept = (
        db.execute(select(Department).where(Department.id == device.department_id)).scalar_one_or_none()
        if device.department_id
        else None
    )

    recent_readings = db.execute(
        select(DeviceReading)
        .where(DeviceReading.device_id == device.id)
        .order_by(desc(DeviceReading.recorded_at))
        .limit(60)
    ).scalars().all()

    agg = db.execute(
        select(
            func.count(DeviceReading.id),
            func.coalesce(func.sum(DeviceReading.energy_kwh), 0.0),
            func.coalesce(func.avg(DeviceReading.active_power_w), 0.0),
            func.coalesce(func.max(DeviceReading.active_power_w), 0.0),
        ).where(DeviceReading.device_id == device.id)
    ).one()

    return {
        "device": _device_to_dict(
            device,
            bld.name if bld else "",
            fl.name if fl else "",
            dept.name if dept else "",
        ),
        "summary": {
            "reading_count": int(agg[0]),
            "total_energy_kwh": round(float(agg[1]), 4),
            "avg_power_w": round(float(agg[2]), 2),
            "peak_power_w": round(float(agg[3]), 2),
        },
        "recent_readings": [
            {
                "id": r.id,
                "recorded_at": r.recorded_at.isoformat(),
                "origin_type": r.origin_type,
                "voltage_v": r.voltage_v,
                "current_a": r.current_a,
                "active_power_w": r.active_power_w,
                "reactive_power_var": r.reactive_power_var,
                "energy_kwh": r.energy_kwh,
                "power_factor": r.power_factor,
                "frequency_hz": r.frequency_hz,
                "ingested_via": r.ingested_via,
            }
            for r in reversed(recent_readings)
        ],
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
def create_device(
    payload: DeviceCreate,
    request: Request,
    current_user: User = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    if db.execute(select(Device).where(Device.device_code == payload.device_code)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Device code already exists")
    bld = db.execute(select(Building).where(Building.id == payload.building_id)).scalar_one_or_none()
    if bld is None:
        raise HTTPException(status_code=404, detail="Building not found")

    initial_status = "not_configured" if payload.data_origin == "LIVE_HARDWARE" else "disconnected"
    device = Device(
        device_code=payload.device_code.strip(),
        name=payload.name.strip(),
        category=payload.category,
        data_origin=payload.data_origin,
        organization_id=bld.organization_id,
        building_id=bld.id,
        floor_id=payload.floor_id,
        department_id=payload.department_id,
        nominal_voltage_v=payload.nominal_voltage_v,
        rated_power_w=payload.rated_power_w,
        sampling_interval_sec=payload.sampling_interval_sec,
        connection_status=initial_status,
        is_enabled=payload.is_enabled,
        fault_mode=payload.fault_mode,
        metadata_json={"simulated": payload.data_origin == "SIMULATED"},
    )
    db.add(device)
    db.flush()
    record_audit_log(
        db,
        action="device.create",
        resource_type="device",
        resource_id=str(device.id),
        user=current_user,
        request=request,
        details={"device_code": device.device_code, "origin": device.data_origin},
    )
    db.commit()
    db.refresh(device)
    return _device_to_dict(device, bld.name)


@router.patch("/{device_id}")
def update_device(
    device_id: int,
    payload: DeviceUpdate,
    request: Request,
    current_user: User = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    device = db.execute(select(Device).where(Device.id == device_id)).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(device, field, val)
    record_audit_log(
        db,
        action="device.update",
        resource_type="device",
        resource_id=str(device.id),
        user=current_user,
        request=request,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    db.refresh(device)
    bld = db.execute(select(Building).where(Building.id == device.building_id)).scalar_one_or_none()
    return _device_to_dict(device, bld.name if bld else "")


@router.delete("/{device_id}")
def delete_device(
    device_id: int,
    request: Request,
    current_user: User = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    device = db.execute(select(Device).where(Device.id == device_id)).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Device not found")
    code = device.device_code
    db.delete(device)
    record_audit_log(
        db,
        action="device.delete",
        resource_type="device",
        resource_id=str(device_id),
        user=current_user,
        request=request,
        details={"device_code": code},
    )
    db.commit()
    return {"deleted": True, "device_id": device_id}


@router.post("/buildings", status_code=status.HTTP_201_CREATED)
def create_building(
    payload: BuildingCreate,
    request: Request,
    current_user: User = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    org_id = payload.organization_id
    if org_id is None:
        org = db.execute(select(Organization).order_by(Organization.id)).scalar_one_or_none()
        if org is None:
            raise HTTPException(status_code=404, detail="No organization found")
        org_id = org.id
    if db.execute(select(Building).where(Building.code == payload.code)).scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Building code already exists")

    bld = Building(
        organization_id=org_id,
        name=payload.name.strip(),
        code=payload.code.strip(),
        building_type=payload.building_type,
        address=payload.address,
        floor_area_sqm=payload.floor_area_sqm,
        occupancy_capacity=payload.occupancy_capacity,
        operating_hours=payload.operating_hours,
    )
    db.add(bld)
    db.flush()
    record_audit_log(
        db,
        action="building.create",
        resource_type="building",
        resource_id=str(bld.id),
        user=current_user,
        request=request,
        details={"code": bld.code},
    )
    db.commit()
    return {"id": bld.id, "name": bld.name, "code": bld.code, "building_type": bld.building_type}


@router.post("/floors", status_code=status.HTTP_201_CREATED)
def create_floor(
    payload: FloorCreate,
    current_user: User = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    fl = Floor(
        building_id=payload.building_id,
        floor_number=payload.floor_number,
        name=payload.name.strip(),
        area_sqm=payload.area_sqm,
    )
    db.add(fl)
    db.commit()
    db.refresh(fl)
    return {"id": fl.id, "building_id": fl.building_id, "floor_number": fl.floor_number, "name": fl.name}


@router.post("/departments", status_code=status.HTTP_201_CREATED)
def create_department(
    payload: DepartmentCreate,
    current_user: User = Depends(require_permission("devices:write")),
    db: Session = Depends(get_db),
):
    dp = Department(
        floor_id=payload.floor_id,
        building_id=payload.building_id,
        name=payload.name.strip(),
        code=payload.code.strip(),
        cost_center=payload.cost_center,
    )
    db.add(dp)
    db.commit()
    db.refresh(dp)
    return {"id": dp.id, "name": dp.name, "code": dp.code}

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import User
from app.schemas.common import SimulatorConfigUpdate, SimulatorFaultRequest
from app.services.simulator_service import simulator_engine


router = APIRouter(prefix="/api/v1/simulator", tags=["IoT Simulation Engine"])


@router.get("/status")
def get_simulator_status(_: User = Depends(get_current_user)):
    return simulator_engine.status()


@router.post("/start")
def start_simulator(
    request: Request,
    current_user: User = Depends(require_permission("simulator:control")),
    db: Session = Depends(get_db),
):
    res = simulator_engine.start()
    record_audit_log(db, action="simulator.start", resource_type="simulator", user=current_user, request=request)
    db.commit()
    return res


@router.post("/pause")
def pause_simulator(
    current_user: User = Depends(require_permission("simulator:control")),
):
    return simulator_engine.pause()


@router.post("/resume")
def resume_simulator(
    current_user: User = Depends(require_permission("simulator:control")),
):
    return simulator_engine.resume()


@router.post("/stop")
def stop_simulator(
    request: Request,
    current_user: User = Depends(require_permission("simulator:control")),
    db: Session = Depends(get_db),
):
    res = simulator_engine.stop()
    record_audit_log(db, action="simulator.stop", resource_type="simulator", user=current_user, request=request)
    db.commit()
    return res


@router.post("/tick")
def trigger_single_tick(
    current_user: User = Depends(require_permission("simulator:control")),
    db: Session = Depends(get_db),
):
    readings = simulator_engine.generate_single_tick(db)
    return {"emitted_count": len(readings), "readings": readings, "simulator": simulator_engine.status()}


@router.patch("/config")
def update_simulator_config(
    payload: SimulatorConfigUpdate,
    current_user: User = Depends(require_permission("simulator:control")),
):
    return simulator_engine.update_config(
        speed_multiplier=payload.speed_multiplier,
        interval_seconds=payload.interval_seconds,
        simulated_hour_override=payload.simulated_hour_override,
        weekend_override=payload.weekend_override,
    )


@router.post("/fault")
def set_device_fault(
    payload: SimulatorFaultRequest,
    request: Request,
    current_user: User = Depends(require_permission("simulator:control")),
    db: Session = Depends(get_db),
):
    try:
        res = simulator_engine.set_device_fault(db, payload.device_id, payload.fault_mode)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    record_audit_log(
        db,
        action="simulator.fault",
        resource_type="device",
        resource_id=str(payload.device_id),
        user=current_user,
        request=request,
        details={"fault_mode": payload.fault_mode},
    )
    db.commit()
    return res

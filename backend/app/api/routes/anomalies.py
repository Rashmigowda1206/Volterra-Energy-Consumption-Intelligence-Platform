from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import Anomaly, Building, Device, User
from app.schemas.common import AnomalyDetectRequest, StatusNoteRequest
from app.services.anomaly_service import run_anomaly_detection_scan


router = APIRouter(prefix="/api/v1/anomalies", tags=["Anomaly Detection"])


@router.get("/")
def list_anomalies(
    origin_type: str = "ALL",
    severity: Optional[str] = None,
    status: Optional[str] = None,
    building_id: Optional[int] = None,
    limit: int = 100,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Anomaly).order_by(desc(Anomaly.detected_at)).limit(min(limit, 500))
    if origin_type != "ALL":
        stmt = stmt.where(Anomaly.origin_type == origin_type)
    if severity:
        stmt = stmt.where(Anomaly.severity == severity)
    if status:
        stmt = stmt.where(Anomaly.status == status)
    if building_id is not None:
        stmt = stmt.where(Anomaly.building_id == building_id)

    rows = db.execute(stmt).scalars().all()
    b_map = {b.id: b.name for b in db.execute(select(Building)).scalars().all()}
    d_map = {d.id: d.device_code for d in db.execute(select(Device)).scalars().all()}

    items = [
        {
            "id": a.id,
            "anomaly_code": a.anomaly_code,
            "device_id": a.device_id,
            "device_code": d_map.get(a.device_id, "Dataset Aggregate"),
            "building_id": a.building_id,
            "building_name": b_map.get(a.building_id, "Unassigned"),
            "dataset_id": a.dataset_id,
            "origin_type": a.origin_type,
            "detected_at": a.detected_at.isoformat(),
            "reading_timestamp": a.reading_timestamp.isoformat(),
            "observed_value": a.observed_value,
            "expected_value": a.expected_value,
            "deviation_pct": a.deviation_pct,
            "anomaly_score": a.anomaly_score,
            "severity": a.severity,
            "detection_method": a.detection_method,
            "anomaly_type": a.anomaly_type,
            "explanation": a.explanation,
            "status": a.status,
            "resolution_note": a.resolution_note,
        }
        for a in rows
    ]

    # Aggregations for anomaly dashboard charts
    sev_counts = {"low": 0, "medium": 0, "high": 0, "critical": 0}
    by_device: dict[str, int] = {}
    by_building: dict[str, int] = {}
    trend_buckets: dict[str, int] = {}
    for item in items:
        sev_counts[item["severity"]] = sev_counts.get(item["severity"], 0) + 1
        by_device[item["device_code"]] = by_device.get(item["device_code"], 0) + 1
        by_building[item["building_name"]] = by_building.get(item["building_name"], 0) + 1
        day_key = item["reading_timestamp"][:13] + ":00"
        trend_buckets[day_key] = trend_buckets.get(day_key, 0) + 1

    return {
        "items": items,
        "summary": {
            "total": len(items),
            "open": sum(1 for i in items if i["status"] == "open"),
            "acknowledged": sum(1 for i in items if i["status"] == "acknowledged"),
            "resolved": sum(1 for i in items if i["status"] == "resolved"),
        },
        "severity_distribution": [{"severity": k, "count": v} for k, v in sev_counts.items()],
        "most_affected_devices": sorted(
            [{"device": k, "count": v} for k, v in by_device.items()],
            key=lambda x: x["count"],
            reverse=True,
        )[:10],
        "most_affected_buildings": sorted(
            [{"building": k, "count": v} for k, v in by_building.items()],
            key=lambda x: x["count"],
            reverse=True,
        ),
        "trends": [{"period": k, "count": v} for k, v in sorted(trend_buckets.items())[-24:]],
    }


@router.post("/detect")
def trigger_anomaly_scan(
    payload: AnomalyDetectRequest,
    request: Request,
    current_user: User = Depends(require_permission("anomalies:manage")),
    db: Session = Depends(get_db),
):
    res = run_anomaly_detection_scan(
        db=db,
        origin_type=payload.origin_type,
        building_id=payload.building_id,
        dataset_id=payload.dataset_id,
        limit_points=payload.limit_points,
    )
    record_audit_log(
        db,
        action="anomalies.scan",
        resource_type="anomaly",
        user=current_user,
        request=request,
        details=res,
    )
    db.commit()
    return res


@router.patch("/{anomaly_id}")
def update_anomaly_status(
    anomaly_id: int,
    payload: StatusNoteRequest,
    request: Request,
    current_user: User = Depends(require_permission("anomalies:manage")),
    db: Session = Depends(get_db),
):
    anomaly = db.execute(select(Anomaly).where(Anomaly.id == anomaly_id)).scalar_one_or_none()
    if anomaly is None:
        raise HTTPException(status_code=404, detail="Anomaly not found")

    if payload.status not in {"open", "acknowledged", "resolved"}:
        raise HTTPException(status_code=400, detail="Invalid anomaly status")
    anomaly.status = payload.status
    if payload.status == "acknowledged":
        anomaly.acknowledged_by = current_user.id
        anomaly.acknowledged_at = datetime.now(timezone.utc)
    elif payload.status == "resolved":
        anomaly.resolved_at = datetime.now(timezone.utc)
    if payload.note is not None:
        anomaly.resolution_note = payload.note

    record_audit_log(
        db,
        action="anomaly.update",
        resource_type="anomaly",
        resource_id=str(anomaly.id),
        user=current_user,
        request=request,
        details={"status": payload.status},
    )
    db.commit()
    return {"id": anomaly.id, "status": anomaly.status, "resolution_note": anomaly.resolution_note}

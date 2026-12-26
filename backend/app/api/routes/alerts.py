from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import Alert, Building, Device, User
from app.schemas.common import StatusNoteRequest


router = APIRouter(prefix="/api/v1/alerts", tags=["Alerts & Notifications"])


@router.get("/")
def list_alerts(
    status: Optional[str] = None,
    severity: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = 100,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Alert).order_by(desc(Alert.triggered_at)).limit(min(limit, 500))
    if status:
        stmt = stmt.where(Alert.status == status)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if category:
        stmt = stmt.where(Alert.category == category)

    rows = db.execute(stmt).scalars().all()
    b_map = {b.id: b.name for b in db.execute(select(Building)).scalars().all()}
    d_map = {d.id: d.device_code for d in db.execute(select(Device)).scalars().all()}

    items = [
        {
            "id": a.id,
            "alert_code": a.alert_code,
            "category": a.category,
            "severity": a.severity,
            "origin_type": a.origin_type,
            "device_id": a.device_id,
            "device_code": d_map.get(a.device_id, "-"),
            "building_id": a.building_id,
            "building_name": b_map.get(a.building_id, "Campus Wide"),
            "title": a.title,
            "description": a.description,
            "metric_value": a.metric_value,
            "threshold_value": a.threshold_value,
            "status": a.status,
            "triggered_at": a.triggered_at.isoformat(),
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
            "resolution_note": a.resolution_note,
        }
        for a in rows
    ]

    return {
        "items": items,
        "counts": {
            "total": len(items),
            "active": sum(1 for i in items if i["status"] == "active"),
            "acknowledged": sum(1 for i in items if i["status"] == "acknowledged"),
            "resolved": sum(1 for i in items if i["status"] == "resolved"),
        },
    }


@router.patch("/{alert_id}")
def update_alert_status(
    alert_id: int,
    payload: StatusNoteRequest,
    request: Request,
    current_user: User = Depends(require_permission("alerts:manage")),
    db: Session = Depends(get_db),
):
    alert = db.execute(select(Alert).where(Alert.id == alert_id)).scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found")
    if payload.status not in {"acknowledged", "resolved", "open"}:
        raise HTTPException(status_code=400, detail="Alert status must be acknowledged, resolved, or open")

    alert.status = "active" if payload.status == "open" else payload.status
    if payload.status == "acknowledged":
        alert.acknowledged_by = current_user.id
        alert.acknowledged_at = datetime.now(timezone.utc)
    elif payload.status == "resolved":
        alert.resolved_by = current_user.id
        alert.resolved_at = datetime.now(timezone.utc)
    if payload.note is not None:
        alert.resolution_note = payload.note

    record_audit_log(
        db,
        action="alert.update",
        resource_type="alert",
        resource_id=str(alert.id),
        user=current_user,
        request=request,
        details={"status": alert.status},
    )
    db.commit()
    return {"id": alert.id, "status": alert.status, "resolution_note": alert.resolution_note}

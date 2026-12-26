from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import Building, Device, Recommendation, User
from app.schemas.common import StatusNoteRequest
from app.services.recommendation_service import generate_recommendations


router = APIRouter(prefix="/api/v1/recommendations", tags=["Energy Efficiency & Recommendations"])


@router.get("/")
def list_recommendations(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Recommendation).order_by(desc(Recommendation.created_at))
    if status:
        stmt = stmt.where(Recommendation.status == status)
    if priority:
        stmt = stmt.where(Recommendation.priority == priority)

    rows = db.execute(stmt).scalars().all()
    b_map = {b.id: b.name for b in db.execute(select(Building)).scalars().all()}
    d_map = {d.id: d.device_code for d in db.execute(select(Device)).scalars().all()}

    items = [
        {
            "id": r.id,
            "title": r.title,
            "category": r.category,
            "reason": r.reason,
            "supporting_data": r.supporting_data_json,
            "building_id": r.building_id,
            "building_name": b_map.get(r.building_id, "Campus Wide"),
            "device_id": r.device_id,
            "device_code": d_map.get(r.device_id, "-"),
            "priority": r.priority,
            "estimated_kwh_savings_monthly": r.estimated_kwh_savings_monthly,
            "estimated_cost_savings_monthly": r.estimated_cost_savings_monthly,
            "tariff_assumed_per_kwh": r.tariff_assumed_per_kwh,
            "calculation_assumptions": r.calculation_assumptions,
            "is_estimated": r.is_estimated,
            "status": r.status,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]

    total_est_kwh = sum(i["estimated_kwh_savings_monthly"] for i in items if i["status"] != "dismissed")
    total_est_cost = sum(i["estimated_cost_savings_monthly"] for i in items if i["status"] != "dismissed")
    return {
        "items": items,
        "summary": {
            "total_recommendations": len(items),
            "open_count": sum(1 for i in items if i["status"] == "open"),
            "estimated_monthly_kwh_savings": round(total_est_kwh, 2),
            "estimated_monthly_cost_savings": round(total_est_cost, 2),
            "disclaimer": "All savings figures are transparent estimates based on observed patterns and configured tariffs, not guaranteed billing reductions.",
        },
    }


@router.post("/generate")
def run_recommendation_engine(
    request: Request,
    current_user: User = Depends(require_permission("recommendations:manage")),
    db: Session = Depends(get_db),
):
    res = generate_recommendations(db)
    record_audit_log(db, action="recommendations.generate", resource_type="recommendation", user=current_user, request=request, details=res)
    db.commit()
    return res


@router.patch("/{rec_id}")
def update_recommendation(
    rec_id: int,
    payload: StatusNoteRequest,
    request: Request,
    current_user: User = Depends(require_permission("recommendations:manage")),
    db: Session = Depends(get_db),
):
    rec = db.execute(select(Recommendation).where(Recommendation.id == rec_id)).scalar_one_or_none()
    if rec is None:
        raise HTTPException(status_code=404, detail="Recommendation not found")
    if payload.status not in {"open", "in_progress", "implemented", "dismissed"}:
        raise HTTPException(status_code=400, detail="Invalid recommendation status")
    rec.status = payload.status
    record_audit_log(
        db,
        action="recommendation.update",
        resource_type="recommendation",
        resource_id=str(rec_id),
        user=current_user,
        request=request,
        details={"status": payload.status},
    )
    db.commit()
    return {"id": rec.id, "status": rec.status}

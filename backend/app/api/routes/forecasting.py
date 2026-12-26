from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Request
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import ModelRegistry, User
from app.schemas.common import ForecastTrainRequest
from app.services.forecasting_service import get_forecast_view, train_and_forecast


router = APIRouter(prefix="/api/v1/forecasting", tags=["ML Forecasting & Models"])


@router.post("/train")
def train_forecast_models(
    payload: ForecastTrainRequest,
    request: Request,
    current_user: User = Depends(require_permission("forecasting:train")),
    db: Session = Depends(get_db),
):
    res = train_and_forecast(
        db=db,
        origin_type=payload.origin_type,
        dataset_id=payload.dataset_id,
        building_id=payload.building_id,
        horizon=payload.horizon,
        model_names=payload.models,
        trained_by=current_user.id,
    )
    record_audit_log(
        db,
        action="forecasting.train",
        resource_type="model_registry",
        user=current_user,
        request=request,
        details={"horizon": payload.horizon, "status": res["status"], "champion": res.get("champion_model")},
    )
    db.commit()
    return res


@router.get("/predict")
def get_predictions(
    horizon: str = "24h",
    model_run_id: Optional[int] = None,
    origin_type: str = "ALL",
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_forecast_view(db=db, horizon=horizon, model_run_id=model_run_id, origin_type=origin_type)


@router.get("/models")
def list_model_runs(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    runs = (
        db.execute(
            select(ModelRegistry)
            .options(joinedload(ModelRegistry.metrics))
            .order_by(desc(ModelRegistry.created_at))
            .limit(50)
        )
        .unique()
        .scalars()
        .all()
    )
    result = []
    for r in runs:
        m = r.metrics[0] if r.metrics else None
        result.append(
            {
                "id": r.id,
                "model_name": r.model_name,
                "model_version": r.model_version,
                "target_scope": r.target_scope,
                "origin_type": r.origin_type,
                "artifact_path": r.artifact_path,
                "feature_columns": r.feature_columns_json,
                "hyperparameters": r.hyperparameters_json,
                "train_size": r.train_size,
                "test_size": r.test_size,
                "train_start": r.train_start.isoformat() if r.train_start else None,
                "train_end": r.train_end.isoformat() if r.train_end else None,
                "test_start": r.test_start.isoformat() if r.test_start else None,
                "test_end": r.test_end.isoformat() if r.test_end else None,
                "status": r.status,
                "error_message": r.error_message,
                "is_active": r.is_active,
                "created_at": r.created_at.isoformat(),
                "metrics": {
                    "mae": m.mae,
                    "rmse": m.rmse,
                    "mape": m.mape,
                    "r2_score": m.r2_score,
                    "baseline_mae": m.baseline_mae,
                    "baseline_rmse": m.baseline_rmse,
                    "skill_vs_naive_pct": m.skill_vs_naive_pct,
                    "evaluation_notes": m.evaluation_notes,
                }
                if m
                else None,
            }
        )
    return result

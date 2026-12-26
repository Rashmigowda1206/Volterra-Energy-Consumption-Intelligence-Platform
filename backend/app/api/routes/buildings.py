from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.services.analytics_service import get_building_comparison


router = APIRouter(prefix="/api/v1/buildings", tags=["Building Intelligence"])


@router.get("/compare")
def compare_buildings(
    origin_type: str = "ALL",
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_building_comparison(db=db, origin_type=origin_type)

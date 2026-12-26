from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.entities import User
from app.services.analytics_service import get_full_analytics


router = APIRouter(prefix="/api/v1/analytics", tags=["Energy Analytics"])


@router.get("/")
def analytics_summary(
    origin_type: str = "ALL",
    building_id: Optional[int] = None,
    device_id: Optional[int] = None,
    category: Optional[str] = None,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_full_analytics(
        db=db,
        origin_type=origin_type,
        building_id=building_id,
        device_id=device_id,
        category=category,
    )

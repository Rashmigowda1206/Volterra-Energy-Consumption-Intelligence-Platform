from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, record_audit_log, require_permission
from app.core.database import get_db
from app.models.entities import ApplicationSetting, User
from app.schemas.common import SettingUpdateItem


router = APIRouter(prefix="/api/v1/settings", tags=["Settings"])


@router.get("/")
def list_settings(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(ApplicationSetting).order_by(ApplicationSetting.category, ApplicationSetting.setting_key)
    ).scalars().all()
    return [
        {
            "id": r.id,
            "setting_key": r.setting_key,
            "setting_value": r.setting_value,
            "value_type": r.value_type,
            "category": r.category,
            "description": r.description,
            "updated_at": r.updated_at.isoformat(),
        }
        for r in rows
    ]


@router.put("/")
def update_settings(
    items: list[SettingUpdateItem],
    request: Request,
    current_user: User = Depends(require_permission("settings:manage")),
    db: Session = Depends(get_db),
):
    updated = []
    for item in items:
        row = db.execute(
            select(ApplicationSetting).where(ApplicationSetting.setting_key == item.setting_key)
        ).scalar_one_or_none()
        if row is not None:
            row.setting_value = str(item.setting_value)
            row.updated_by = current_user.id
            updated.append(item.setting_key)
    record_audit_log(
        db,
        action="settings.update",
        resource_type="application_settings",
        user=current_user,
        request=request,
        details={"updated_keys": updated},
    )
    db.commit()
    return {"updated": updated}

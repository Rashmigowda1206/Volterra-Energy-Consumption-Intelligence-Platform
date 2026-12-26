from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, record_audit_log, require_roles
from app.api.routes.auth import _to_user_out
from app.core.database import get_db
from app.core.security import hash_password
from app.models.entities import AuditLog, Role, User
from app.schemas.common import RoleOut, UserCreateRequest, UserOut, UserUpdateRequest


router = APIRouter(prefix="/api/v1/users", tags=["User Management"])


@router.get("/roles", response_model=list[RoleOut])
def list_roles(_: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return list(db.execute(select(Role).order_by(Role.id)).scalars().all())


@router.get("/", response_model=list[UserOut])
def list_users(
    _: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    users = db.execute(select(User).options(joinedload(User.role)).order_by(User.id)).scalars().all()
    return [_to_user_out(u) for u in users]


@router.post("/", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreateRequest,
    request: Request,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    email = payload.email.lower().strip()
    if db.execute(select(User).where(User.email == email)).scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail="Email already exists")

    role = db.execute(select(Role).where(Role.name == payload.role_name)).scalar_one_or_none()
    if role is None:
        raise HTTPException(status_code=404, detail=f"Role '{payload.role_name}' not found")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=role.id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    loaded = db.execute(select(User).options(joinedload(User.role)).where(User.id == user.id)).scalar_one()
    record_audit_log(
        db,
        action="user.create",
        resource_type="user",
        resource_id=str(user.id),
        user=admin,
        request=request,
        details={"email": email, "role": role.name},
    )
    db.commit()
    return _to_user_out(loaded)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdateRequest,
    request: Request,
    admin: User = Depends(require_roles("Administrator")),
    db: Session = Depends(get_db),
):
    user = db.execute(select(User).options(joinedload(User.role)).where(User.id == user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")

    if payload.full_name is not None:
        user.full_name = payload.full_name.strip()
    if payload.role_name is not None:
        role = db.execute(select(Role).where(Role.name == payload.role_name)).scalar_one_or_none()
        if role is None:
            raise HTTPException(status_code=404, detail=f"Role '{payload.role_name}' not found")
        user.role_id = role.id
    if payload.is_active is not None:
        if user.id == admin.id and not payload.is_active:
            raise HTTPException(status_code=400, detail="Administrators cannot deactivate their own account")
        user.is_active = payload.is_active

    record_audit_log(
        db,
        action="user.update",
        resource_type="user",
        resource_id=str(user.id),
        user=admin,
        request=request,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    refreshed = db.execute(select(User).options(joinedload(User.role)).where(User.id == user.id)).scalar_one()
    return _to_user_out(refreshed)


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 100,
    _: User = Depends(require_roles("Administrator", "Energy Manager")),
    db: Session = Depends(get_db),
):
    rows = db.execute(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(min(limit, 500))).scalars().all()
    return [
        {
            "id": r.id,
            "user_id": r.user_id,
            "user_email": r.user_email,
            "action": r.action,
            "resource_type": r.resource_type,
            "resource_id": r.resource_id,
            "ip_address": r.ip_address,
            "details": r.details_json,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]

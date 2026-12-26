from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.deps import get_current_user, get_optional_user, record_audit_log
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.entities import Role, User
from app.schemas.common import LoginRequest, RegisterRequest, TokenResponse, UserOut


router = APIRouter(prefix="/api/v1/auth", tags=["Authentication"])


def _to_user_out(user: User) -> UserOut:
    perms = (user.role.permissions_json or {}).get("permissions", []) if user.role else []
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role_id=user.role_id,
        role_name=user.role.name if user.role else "",
        permissions=perms,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    viewer_role = db.execute(select(Role).where(Role.name == "Viewer")).scalar_one_or_none()
    if viewer_role is None:
        raise HTTPException(status_code=500, detail="Default Viewer role not initialized")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role_id=viewer_role.id,
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    db.refresh(user)

    user_loaded = db.execute(
        select(User).options(joinedload(User.role)).where(User.id == user.id)
    ).scalar_one()
    record_audit_log(
        db,
        action="user.register",
        resource_type="user",
        resource_id=str(user.id),
        user=user_loaded,
        request=request,
        details={"role": "Viewer"},
    )
    db.commit()

    token = create_access_token(
        subject=str(user.id),
        extra_claims={"email": user.email, "role": viewer_role.name},
    )
    return TokenResponse(access_token=token, user=_to_user_out(user_loaded))


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    email = payload.email.lower().strip()
    user = (
        db.execute(select(User).options(joinedload(User.role)).where(User.email == email))
        .scalar_one_or_none()
    )
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    user.last_login_at = datetime.now(timezone.utc)
    record_audit_log(
        db,
        action="user.login",
        resource_type="user",
        resource_id=str(user.id),
        user=user,
        request=request,
    )
    db.commit()

    token = create_access_token(
        subject=str(user.id),
        extra_claims={"email": user.email, "role": user.role.name},
    )
    return TokenResponse(access_token=token, user=_to_user_out(user))


@router.post("/logout")
def logout(
    request: Request,
    current_user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    if current_user is not None:
        record_audit_log(
            db,
            action="user.logout",
            resource_type="user",
            resource_id=str(current_user.id),
            user=current_user,
            request=request,
        )
        db.commit()
    return {"status": "logged_out"}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return _to_user_out(current_user)

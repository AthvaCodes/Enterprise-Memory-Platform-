"""Authentication & corporate hierarchy role endpoints."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    ROLE_CAPABILITIES,
    ROLE_HIERARCHY,
    ROLE_LABELS,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    record_audit_log,
    require_min_role,
    verify_password,
)
from app.models.db_models import Department, User
from app.schemas.api_schemas import LoginRequest, RegisterUserRequest, TokenResponse, UserOut
from app.services.rag_service import index_employee

router = APIRouter(prefix="/auth", tags=["Authentication & Hierarchy"])


def serialize_user(user: User) -> UserOut:
    role = user.role if user.role in ROLE_HIERARCHY else "employee"
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=role,
        role_label=ROLE_LABELS.get(role, role.title()),
        hierarchy_level=ROLE_HIERARCHY.get(role, 1),
        job_title=user.job_title,
        clearance_level=user.clearance_level,
        department_id=user.department_id,
        department_name=user.department.name if user.department else None,
        is_active=user.is_active,
        capabilities=ROLE_CAPABILITIES.get(role, ROLE_CAPABILITIES["employee"]),
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == payload.email.lower().strip()).first()
    ip = request.client.host if request.client else "unknown"
    if not user or not verify_password(payload.password, user.hashed_password):
        record_audit_log(
            db,
            user_id=user.id if user else None,
            user_email=payload.email,
            action="auth_login_failed",
            resource_type="auth",
            ip_address=ip,
            status_label="denied",
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated")

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)

    access = create_access_token(user.id, user.email, user.role, user.clearance_level)
    refresh = create_refresh_token(user.id)

    record_audit_log(
        db,
        user_id=user.id,
        user_email=user.email,
        action="auth_login_success",
        resource_type="auth",
        resource_id=str(user.id),
        details={"role": user.role, "clearance_level": user.clearance_level},
        ip_address=ip,
    )
    return TokenResponse(access_token=access, refresh_token=refresh, user=serialize_user(user))


@router.post("/refresh")
def refresh_token(refresh_token_value: str, db: Session = Depends(get_db)):
    payload = decode_token(refresh_token_value, expected_type="refresh")
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid user")
    access = create_access_token(user.id, user.email, user.role, user.clearance_level)
    return {"access_token": access, "token_type": "bearer"}


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register_user(
    payload: RegisterUserRequest,
    request: Request,
    admin_user: User = Depends(require_min_role("hr_admin")),
    db: Session = Depends(get_db),
):
    """Provision a new employee or manager account (restricted to HR Admin & Executive)."""
    email = payload.email.lower().strip()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email already exists")
    if payload.role not in ROLE_HIERARCHY:
        raise HTTPException(status_code=400, detail="Invalid hierarchy role")
    if payload.role == "executive" and admin_user.role != "executive":
        raise HTTPException(status_code=403, detail="Only Executives can create Executive accounts")
    if payload.department_id is not None and not db.query(Department).filter(Department.id == payload.department_id).first():
        raise HTTPException(status_code=400, detail="Department not found")

    clearance = ROLE_CAPABILITIES[payload.role]["max_clearance"]
    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
        job_title=payload.job_title,
        clearance_level=clearance,
        department_id=payload.department_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    index_employee(user)

    record_audit_log(
        db,
        user_id=admin_user.id,
        user_email=admin_user.email,
        action="user_provisioned",
        resource_type="user",
        resource_id=str(user.id),
        details={"new_user": user.email, "role": user.role},
        ip_address=request.client.host if request.client else "unknown",
    )
    return serialize_user(user)


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return serialize_user(current_user)


@router.get("/hierarchy")
def list_hierarchy_tiers() -> List[Dict[str, object]]:
    """Public metadata describing corporate login tiers for the login UI."""
    tiers = []
    for role_key, level in sorted(ROLE_HIERARCHY.items(), key=lambda x: x[1], reverse=True):
        caps = ROLE_CAPABILITIES[role_key]
        tiers.append(
            {
                "role": role_key,
                "label": ROLE_LABELS[role_key],
                "hierarchy_level": level,
                "max_clearance": caps["max_clearance"],
                "allowed_managers": caps["allowed_managers"],
                "summary": {
                    "executive": "Company-wide visibility, all 5 AI Managers, Audit Logs, Org & Security Admin",
                    "hr_admin": "HR & Legal Confidential Docs, Onboarding/Offboarding, Compliance & Audit",
                    "dept_manager": "Department Reports, Team Scheduling, Internal & Dept Docs, Task Assignment",
                    "team_lead": "Team Standups, Sprint Tasks, Department Memory & Reports",
                    "employee": "Personal & Team Tasks, Public/Internal Docs, AI Assistant Queries",
                }[role_key],
            }
        )
    return tiers

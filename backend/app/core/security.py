"""Enterprise security: password hashing, JWT tokens, hierarchical RBAC, clearance, and rate limiting."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Dict, Iterable, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.database import get_db

# Corporate hierarchy definition (level 1 -> level 5)
ROLE_HIERARCHY: Dict[str, int] = {
    "employee": 1,
    "team_lead": 2,
    "dept_manager": 3,
    "hr_admin": 4,
    "executive": 5,
}

ROLE_LABELS: Dict[str, str] = {
    "employee": "Employee (IC)",
    "team_lead": "Team Lead",
    "dept_manager": "Department Manager",
    "hr_admin": "HR & Compliance Officer",
    "executive": "Executive / C-Suite",
}

# Document sensitivity levels mapped to minimum required clearance level
SENSITIVITY_LEVELS: Dict[str, int] = {
    "public": 1,
    "internal": 1,
    "department": 2,
    "confidential": 4,
    "restricted": 5,
}

ROLE_CAPABILITIES: Dict[str, Dict[str, Any]] = {
    "employee": {
        "max_clearance": 2,
        "can_create_tasks": True,
        "can_assign_others": False,
        "can_schedule_meetings": False,
        "can_upload_docs": True,
        "can_generate_reports": False,
        "can_view_audit_logs": False,
        "can_manage_org": False,
        "can_manage_integrations": False,
        "allowed_managers": ["operations", "documentation", "technology"],
    },
    "team_lead": {
        "max_clearance": 3,
        "can_create_tasks": True,
        "can_assign_others": True,
        "can_schedule_meetings": True,
        "can_upload_docs": True,
        "can_generate_reports": True,
        "can_view_audit_logs": False,
        "can_manage_org": False,
        "can_manage_integrations": False,
        "allowed_managers": ["operations", "documentation", "technology"],
    },
    "dept_manager": {
        "max_clearance": 3,
        "can_create_tasks": True,
        "can_assign_others": True,
        "can_schedule_meetings": True,
        "can_upload_docs": True,
        "can_generate_reports": True,
        "can_view_audit_logs": False,
        "can_manage_org": False,
        "can_manage_integrations": True,
        "allowed_managers": ["operations", "documentation", "technology", "hr"],
    },
    "hr_admin": {
        "max_clearance": 4,
        "can_create_tasks": True,
        "can_assign_others": True,
        "can_schedule_meetings": True,
        "can_upload_docs": True,
        "can_generate_reports": True,
        "can_view_audit_logs": True,
        "can_manage_org": True,
        "can_manage_integrations": False,
        "allowed_managers": ["operations", "hr", "documentation", "legal"],
    },
    "executive": {
        "max_clearance": 5,
        "can_create_tasks": True,
        "can_assign_others": True,
        "can_schedule_meetings": True,
        "can_upload_docs": True,
        "can_generate_reports": True,
        "can_view_audit_logs": True,
        "can_manage_org": True,
        "can_manage_integrations": True,
        "allowed_managers": ["operations", "hr", "documentation", "technology", "legal"],
    },
}

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    """Hash password with per-user random salt via bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify plaintext password against stored bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def hash_secret_token(raw: str) -> str:
    """Hash webhook secrets / tokens with SHA-256."""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def create_access_token(user_id: int, email: str, role: str, clearance_level: int) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "role": role,
        "hierarchy_level": ROLE_HIERARCHY.get(role, 1),
        "clearance_level": clearance_level,
        "type": "access",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(user_id: int) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": "refresh",
        "jti": str(uuid.uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)).timestamp()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str, expected_type: str = "access") -> Dict[str, Any]:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"require": ["exp", "sub", "type"]},
        )
        if payload.get("type") != expected_type:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid token type",
            )
        return payload
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials.",
        ) from exc


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
):
    """Resolve authenticated, active User from JWT Bearer token."""
    from app.models.db_models import User

    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_token(credentials.credentials, expected_type="access")
    user_id = int(payload["sub"])
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found or disabled",
        )
    return user


def require_min_role(min_role: str) -> Callable:
    """FastAPI dependency enforcing corporate hierarchy minimum role."""
    required_level = ROLE_HIERARCHY[min_role]

    def _checker(user=Depends(get_current_user)):
        user_level = ROLE_HIERARCHY.get(user.role, 1)
        if user_level < required_level:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient corporate clearance. Requires '{min_role}' or higher.",
            )
        return user

    return _checker


def require_roles(allowed_roles: Iterable[str]) -> Callable:
    """FastAPI dependency enforcing explicit allowed role list."""
    allowed = set(allowed_roles)

    def _checker(user=Depends(get_current_user)):
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access restricted to roles: {', '.join(sorted(allowed))}",
            )
        return user

    return _checker


def can_access_document(user, doc) -> bool:
    """Enforce zero-leakage document access control across sensitivity & department."""
    if user.role == "executive":
        return True
    required_clearance = SENSITIVITY_LEVELS.get(doc.sensitivity, 1)
    if user.clearance_level < required_clearance:
        return False
    if doc.sensitivity == "department" and doc.department_id and user.department_id != doc.department_id:
        # HR Admin can access HR/Legal docs across departments
        if user.role == "hr_admin" and doc.manager_domain in {"hr", "legal"}:
            return True
        return False
    if doc.sensitivity == "confidential" and user.role == "hr_admin":
        return doc.manager_domain in {"hr", "legal", "documentation", "operations"}
    return True


def can_access_task(user, task) -> bool:
    """Keep task visibility scoped to its owner/creator and responsible department."""
    if user.role == "executive":
        return True
    if user.id in {task.owner_id, task.created_by_id}:
        return True
    if user.role == "hr_admin" and task.manager_domain in {"hr", "legal"}:
        return True
    if user.department_id is not None and task.department_id == user.department_id:
        if user.role in {"team_lead", "dept_manager"}:
            return True
    return False


def can_access_meeting(user, meeting) -> bool:
    """Limit meeting notes and transcripts to participants and their department."""
    if user.role == "executive":
        return True
    if user.id == meeting.organizer_id:
        return True
    try:
        participants = json.loads(meeting.participants_json or "[]")
    except (TypeError, ValueError):
        participants = []
    if user.full_name in participants:
        return True
    if user.department_id is not None and meeting.department_id == user.department_id:
        return True
    return False


def can_manage_task(user, task) -> bool:
    """Owners may update their own tasks; departmental leads may manage scoped tasks."""
    if user.role == "executive":
        return True
    if user.id == task.owner_id:
        return True
    if user.role == "hr_admin" and task.manager_domain in {"hr", "legal"}:
        return True
    if user.department_id is not None and user.department_id == task.department_id:
        if user.role in {"team_lead", "dept_manager"}:
            return True
    return False


def can_access_report(user, report) -> bool:
    """Reports contain aggregated operational data; expose only to their creator or executives."""
    return user.role == "executive" or report.created_by_id == user.id


def record_audit_log(
    db: Session,
    *,
    user_id: Optional[int],
    user_email: Optional[str],
    action: str,
    resource_type: str,
    resource_id: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None,
    ip_address: str = "internal",
    status_label: str = "success",
) -> None:
    """Write an immutable security & activity audit entry."""
    import json
    from app.models.db_models import AuditLog

    entry = AuditLog(
        user_id=user_id,
        user_email=user_email,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        details_json=json.dumps(details or {}),
        ip_address=ip_address,
        status=status_label,
    )
    db.add(entry)
    db.commit()


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach hardened HTTP security headers to every API response."""

    async def dispatch(self, request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Cache-Control"] = "no-store"
        return response


class SlidingWindowRateLimiter(BaseHTTPMiddleware):
    """Lightweight in-memory sliding-window rate limiter per client IP."""

    def __init__(self, app, max_requests_per_minute: int = 120):
        super().__init__(app)
        self.max_requests = max_requests_per_minute
        self.hits: Dict[str, deque] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next) -> Response:
        if request.url.path in {"/health", "/api/v1/health"}:
            return await call_next(request)
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        window_start = now - 60.0
        bucket = self.hits[client_ip]
        while bucket and bucket[0] < window_start:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return Response(
                content='{"detail":"Rate limit exceeded. Please retry shortly."}',
                status_code=429,
                media_type="application/json",
            )
        bucket.append(now)
        return await call_next(request)

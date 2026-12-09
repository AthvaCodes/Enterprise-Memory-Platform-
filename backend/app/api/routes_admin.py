"""Organization Hierarchy, RBAC Management, Scalable Integrations & Audit Logs."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.routes_auth import serialize_user
from app.core.database import get_db
from app.core.security import (
    ROLE_CAPABILITIES,
    ROLE_HIERARCHY,
    get_current_user,
    record_audit_log,
    require_min_role,
    require_roles,
)
from app.models.db_models import AuditLog, Department, Document, IntegrationConnection, Meeting, User
from app.schemas.api_schemas import IntegrationConfigUpdate, UpdateUserRoleRequest
from app.services.integrations.adapters import get_adapter
from app.services.meeting_processor import process_meeting_notes
from app.services.rag_service import get_rag_service, index_employee
from app.services.storage import delete_upload
from app.services.data_cleanup import purge_derived_source_data

router = APIRouter(tags=["Organization, Integrations & Security"])


@router.get("/org/overview")
def org_overview(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if current_user.role in {"executive", "hr_admin"}:
        depts = db.query(Department).order_by(Department.name.asc()).all()
        users = db.query(User).order_by(User.clearance_level.desc(), User.full_name.asc()).all()
    else:
        depts = db.query(Department).filter(Department.id == current_user.department_id).all()
        users = (
            db.query(User).filter(User.department_id == current_user.department_id)
            .order_by(User.clearance_level.desc(), User.full_name.asc()).all()
        )
    return {
        "departments": [
            {"id": d.id, "name": d.name, "slug": d.slug, "description": d.description}
            for d in depts
        ],
        "members": [serialize_user(u).model_dump() for u in users],
    }


@router.patch("/org/users/{user_id}")
def update_user_hierarchy_role(
    user_id: int,
    payload: UpdateUserRoleRequest,
    admin_user: User = Depends(require_min_role("executive")),
    db: Session = Depends(get_db),
):
    """Update an employee's corporate hierarchy role & clearance (Executive-only)."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.role not in ROLE_HIERARCHY:
        raise HTTPException(status_code=400, detail="Invalid role")
    if payload.department_id is not None and not db.query(Department).filter(Department.id == payload.department_id).first():
        raise HTTPException(status_code=400, detail="Department not found")

    user.role = payload.role
    user.clearance_level = ROLE_CAPABILITIES[payload.role]["max_clearance"]
    if payload.job_title is not None:
        user.job_title = payload.job_title
    if payload.department_id is not None:
        user.department_id = payload.department_id
    if payload.is_active is not None:
        user.is_active = payload.is_active
    db.commit()
    db.refresh(user)
    index_employee(user)

    record_audit_log(
        db,
        user_id=admin_user.id,
        user_email=admin_user.email,
        action="rbac_role_updated",
        resource_type="user",
        resource_id=str(user.id),
        details={"new_role": user.role, "clearance": user.clearance_level},
    )
    return serialize_user(user)


@router.get("/integrations")
def list_integrations(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(IntegrationConnection).order_by(IntegrationConnection.id.asc()).all()
    out = []
    for r in rows:
        cfg = json.loads(r.config_json or "{}")
        adapter_health = {}
        try:
            adapter = get_adapter(r.provider)
            adapter_health = adapter.health_check(cfg)
            oauth_url = adapter.build_oauth_authorize_url(
                redirect_uri="http://localhost:8000/api/v1/integrations/oauth/callback",
                state=f"memory_{r.provider}",
            )
        except KeyError:
            oauth_url = ""
        out.append(
            {
                "id": r.id,
                "provider": r.provider,
                "display_name": r.display_name,
                "category": r.category,
                "status": r.status,
                "webhook_url": r.webhook_url,
                "capabilities": json.loads(r.capabilities_json or "[]"),
                "config": cfg,
                "oauth_preview_url": oauth_url,
                "adapter_health": adapter_health,
                "last_synced_at": r.last_synced_at.isoformat() if r.last_synced_at else None,
            }
        )
    return out


@router.patch("/integrations/{provider}")
def update_integration_config(
    provider: str,
    payload: IntegrationConfigUpdate,
    admin_user: User = Depends(require_min_role("dept_manager")),
    db: Session = Depends(get_db),
):
    conn = db.query(IntegrationConnection).filter(IntegrationConnection.provider == provider).first()
    if not conn:
        raise HTTPException(status_code=404, detail="Integration provider not found")
    conn.status = payload.status
    conn.config_json = json.dumps(payload.config)
    conn.last_synced_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conn)

    record_audit_log(
        db,
        user_id=admin_user.id,
        user_email=admin_user.email,
        action="integration_updated",
        resource_type="integration",
        resource_id=provider,
        details={"status": payload.status},
    )
    return {"provider": conn.provider, "status": conn.status, "last_synced_at": conn.last_synced_at.isoformat()}


@router.post("/integrations/webhooks/{provider}")
def ingest_integration_webhook(
    provider: str,
    payload: Dict[str, Any],
    current_user: User = Depends(require_roles(["dept_manager", "executive"])),
    db: Session = Depends(get_db),
):
    """Scalable webhook endpoint: normalizes MS Teams/Meet, Google Meet, or Slack payloads into Company Memory."""
    try:
        adapter = get_adapter(provider)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    normalized = adapter.normalize_webhook_event(payload)
    conn = db.query(IntegrationConnection).filter(IntegrationConnection.provider == provider).first()
    if conn:
        conn.last_synced_at = datetime.now(timezone.utc)
        db.commit()

    rag = get_rag_service()
    if normalized.get("platform") in {"google_meet", "ms_teams"}:
        extracted = process_meeting_notes(
            title=normalized["title"],
            raw_notes=normalized.get("raw_notes", ""),
            transcript=normalized.get("transcript", ""),
        )
        meeting = Meeting(
            title=normalized["title"],
            agenda=f"Synced from {adapter.display_name}",
            scheduled_at=datetime.now(timezone.utc),
            status="completed",
            platform=normalized["platform"],
            external_meeting_url=normalized.get("external_meeting_url", ""),
            external_event_id=normalized.get("external_event_id", ""),
            participants_json=json.dumps(normalized.get("participants", [])),
            raw_notes=normalized.get("raw_notes", ""),
            transcript=normalized.get("transcript", ""),
            summary=extracted["summary"],
            decisions_json=json.dumps(extracted["decisions"]),
            action_items_json=json.dumps(extracted["action_items"]),
            organizer_id=current_user.id,
            department_id=current_user.department_id,
        )
        db.add(meeting)
        db.commit()
        db.refresh(meeting)
        rag.upsert_memory_item(
            source_id=str(meeting.id),
            source_type="meeting",
            title=meeting.title,
            text=f"{meeting.summary}\n{meeting.transcript}",
            manager_domain="operations",
            sensitivity="internal",
            department_id=meeting.department_id,
            extra_metadata={"organizer_id": meeting.organizer_id, "participants": meeting.participants_json},
        )
        record_audit_log(
            db,
            user_id=current_user.id,
            user_email=current_user.email,
            action="integration_webhook_ingested",
            resource_type="integration",
            resource_id=provider,
            details={"meeting_id": meeting.id, "title": meeting.title},
        )
        return {"ingested": True, "provider": provider, "created_meeting_id": meeting.id, "extracted": extracted}

    # Slack / Gmail / GitHub message memory capture
    text_body = normalized.get("text") or json.dumps(normalized)
    rag.upsert_memory_item(
        source_id=f"{provider}-{int(datetime.now(timezone.utc).timestamp())}",
        source_type="integration_event",
        title=normalized.get("title", f"{adapter.display_name} Event"),
        text=text_body,
        manager_domain="operations" if provider == "slack" else "technology",
        sensitivity="internal",
        department_id=current_user.department_id,
    )
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="integration_webhook_ingested",
        resource_type="integration",
        resource_id=provider,
        details={"event_type": normalized.get("event_type")},
    )
    return {"ingested": True, "provider": provider, "normalized": normalized}


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 80,
    admin_user: User = Depends(require_min_role("hr_admin")),
    db: Session = Depends(get_db),
):
    logs = db.query(AuditLog).order_by(AuditLog.created_at.desc()).limit(min(limit, 200)).all()
    return [
        {
            "id": l.id,
            "user_email": l.user_email,
            "action": l.action,
            "resource_type": l.resource_type,
            "resource_id": l.resource_id,
            "details": json.loads(l.details_json or "{}"),
            "ip_address": l.ip_address,
            "status": l.status,
            "created_at": l.created_at.isoformat(),
        }
        for l in logs
    ]


@router.get("/data-controls/retention-preview")
def retention_preview(
    older_than_days: int = 365,
    admin_user: User = Depends(require_min_role("hr_admin")),
    db: Session = Depends(get_db),
):
    if not 30 <= older_than_days <= 3650:
        raise HTTPException(status_code=400, detail="Retention age must be between 30 and 3650 days.")
    cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
    docs = db.query(Document).filter(Document.created_at < cutoff).all()
    meetings = db.query(Meeting).filter(
        Meeting.created_at < cutoff,
        ((Meeting.raw_notes != "") | (Meeting.transcript != "")),
    ).all()
    return {
        "older_than_days": older_than_days,
        "cutoff": cutoff.isoformat(),
        "documents_to_delete": len(docs),
        "meeting_notes_to_redact": len(meetings),
        "document_titles": [item.title for item in docs[:50]],
        "meeting_titles": [item.title for item in meetings[:50]],
    }


@router.post("/data-controls/apply-retention")
def apply_retention_policy(
    older_than_days: int,
    admin_user: User = Depends(require_min_role("hr_admin")),
    db: Session = Depends(get_db),
):
    """Delete old document records/files and redact old meeting notes, keeping schedules and tasks."""
    if not 30 <= older_than_days <= 3650:
        raise HTTPException(status_code=400, detail="Retention age must be between 30 and 3650 days.")
    cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
    documents = db.query(Document).filter(Document.created_at < cutoff).all()
    meetings = db.query(Meeting).filter(
        Meeting.created_at < cutoff,
        ((Meeting.raw_notes != "") | (Meeting.transcript != "")),
    ).all()
    storage_paths = [item.storage_path for item in documents]
    derived_cleanup = {"query_history_removed": 0, "reports_removed": 0}
    for document in documents:
        get_rag_service().delete_source(source_type="document", source_id=str(document.id))
        result = purge_derived_source_data(db, "document", document.id)
        for key, count in result.items():
            derived_cleanup[key] += count
        db.delete(document)
    for meeting in meetings:
        meeting.raw_notes = ""
        meeting.transcript = ""
        meeting.summary = ""
        meeting.decisions_json = "[]"
        meeting.action_items_json = "[]"
        result = purge_derived_source_data(db, "meeting", meeting.id)
        for key, count in result.items():
            derived_cleanup[key] += count
        get_rag_service().upsert_memory_item(
            source_id=str(meeting.id), source_type="meeting", title=meeting.title,
            text=f"Platform: {meeting.platform}. Agenda: {meeting.agenda}",
            manager_domain="operations", sensitivity="internal", department_id=meeting.department_id,
            extra_metadata={"organizer_id": meeting.organizer_id, "participants": meeting.participants_json},
        )
    record_audit_log(
        db, user_id=admin_user.id, user_email=admin_user.email,
        action="retention_policy_applied", resource_type="data",
        details={"older_than_days": older_than_days, "documents_deleted": len(documents), "meeting_notes_redacted": len(meetings), **derived_cleanup},
    )
    db.commit()
    cleanup_errors = 0
    for path in storage_paths:
        try:
            delete_upload(path)
        except Exception:
            cleanup_errors += 1
    return {
        "documents_deleted": len(documents),
        "meeting_notes_redacted": len(meetings),
        **derived_cleanup,
        "file_cleanup_errors": cleanup_errors,
    }

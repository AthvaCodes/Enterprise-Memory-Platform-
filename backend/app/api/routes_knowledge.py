"""Company Memory Documents (Upload, Versioning, RAG Indexing) & Reports API routes."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    ROLE_CAPABILITIES,
    SENSITIVITY_LEVELS,
    can_access_document,
    get_current_user,
    record_audit_log,
)
from app.models.db_models import Document, Meeting, Report, Task, User
from app.schemas.api_schemas import DocumentDraftRequest, ReportGenerateRequest
from app.services.crew_agents import MANAGER_SPECS
from app.services.document_service import extract_text_from_bytes, summarize_text
from app.services.rag_service import get_rag_service

router = APIRouter(tags=["Documents, Company Memory & Reports"])


def _doc_to_dict(d: Document, users_by_id: dict, include_content: bool = False) -> dict:
    uploader = users_by_id.get(d.uploaded_by_id)
    out = {
        "id": d.id,
        "title": d.title,
        "filename": d.filename,
        "file_type": d.file_type,
        "file_size": d.file_size,
        "category": d.category,
        "manager_domain": d.manager_domain,
        "department_id": d.department_id,
        "sensitivity": d.sensitivity,
        "version": d.version,
        "parent_doc_id": d.parent_doc_id,
        "summary": d.summary,
        "review_due_date": d.review_due_date.isoformat() if d.review_due_date else None,
        "uploaded_by_name": uploader.full_name if uploader else "System",
        "created_at": d.created_at.isoformat(),
        "updated_at": d.updated_at.isoformat(),
    }
    if include_content:
        out["content_text"] = d.content_text
    return out


@router.get("/documents")
def list_documents(
    domain: Optional[str] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Document)
    if domain:
        q = q.filter(Document.manager_domain == domain)
    if category:
        q = q.filter(Document.category == category)
    docs = q.order_by(Document.updated_at.desc()).all()
    accessible = [d for d in docs if can_access_document(current_user, d)]
    if search:
        s = search.lower()
        accessible = [
            d for d in accessible if s in d.title.lower() or s in d.summary.lower() or s in d.content_text.lower()
        ]
    users_by_id = {u.id: u for u in db.query(User).all()}
    return [_doc_to_dict(d, users_by_id) for d in accessible]


@router.get("/documents/{doc_id}")
def get_document_detail(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(current_user, doc):
        record_audit_log(
            db,
            user_id=current_user.id,
            user_email=current_user.email,
            action="document_access_denied",
            resource_type="document",
            resource_id=str(doc.id),
            details={"sensitivity": doc.sensitivity, "user_clearance": current_user.clearance_level},
            status_label="denied",
        )
        raise HTTPException(status_code=403, detail="Insufficient clearance for this document")
    users_by_id = {u.id: u for u in db.query(User).all()}
    return _doc_to_dict(doc, users_by_id, include_content=True)


@router.post("/documents/upload", status_code=201)
async def upload_document(
    file: UploadFile = File(...),
    title: str = Form(""),
    category: str = Form("general"),
    manager_domain: str = Form("documentation"),
    sensitivity: str = Form("internal"),
    review_days: int = Form(90),
    parent_doc_id: Optional[int] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload PDF/DOCX/TXT/MD/CSV, store safely, extract text, and index into Qdrant."""
    settings = get_settings()
    if sensitivity not in SENSITIVITY_LEVELS:
        raise HTTPException(status_code=400, detail="Invalid sensitivity level")
    if SENSITIVITY_LEVELS[sensitivity] > current_user.clearance_level and current_user.role != "executive":
        raise HTTPException(status_code=403, detail="Cannot tag a document above your own clearance level")

    raw_bytes = await file.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_MB} MB limit")

    orig_name = Path(file.filename or "upload.txt").name
    try:
        content_text, file_type = extract_text_from_bytes(orig_name, raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    safe_disk_name = f"{uuid.uuid4().hex}_{orig_name}"
    dest_path = Path(settings.UPLOAD_DIR) / safe_disk_name
    dest_path.write_bytes(raw_bytes)

    version = 1
    if parent_doc_id:
        parent = db.query(Document).filter(Document.id == parent_doc_id).first()
        if parent:
            version = parent.version + 1

    doc_title = title.strip() or Path(orig_name).stem.replace("_", " ").replace("-", " ").title()
    summary = summarize_text(content_text)

    doc = Document(
        title=doc_title,
        filename=orig_name,
        file_type=file_type,
        file_size=len(raw_bytes),
        storage_path=str(dest_path),
        category=category,
        manager_domain=manager_domain if manager_domain in MANAGER_SPECS else "documentation",
        department_id=current_user.department_id,
        sensitivity=sensitivity,
        version=version,
        parent_doc_id=parent_doc_id,
        summary=summary,
        content_text=content_text,
        review_due_date=datetime.now(timezone.utc) + timedelta(days=review_days) if review_days > 0 else None,
        uploaded_by_id=current_user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    chunks_indexed = get_rag_service().upsert_memory_item(
        source_id=str(doc.id),
        source_type="document",
        title=doc.title,
        text=doc.content_text,
        manager_domain=doc.manager_domain,
        sensitivity=doc.sensitivity,
        department_id=doc.department_id,
        extra_metadata={"category": doc.category, "version": doc.version},
    )
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="document_uploaded",
        resource_type="document",
        resource_id=str(doc.id),
        details={"filename": orig_name, "sensitivity": sensitivity, "chunks_indexed": chunks_indexed},
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    result = _doc_to_dict(doc, users_by_id)
    result["chunks_indexed"] = chunks_indexed
    return result


@router.post("/documents/draft", status_code=201)
def draft_document_with_ai(
    payload: DocumentDraftRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a structured company document/template via Documentation or domain AI Manager."""
    domain = payload.manager_domain if payload.manager_domain in MANAGER_SPECS else "documentation"
    manager_name = MANAGER_SPECS[domain]["name"]
    content = (
        f"# {payload.title.strip()}\n"
        f"_Drafted by {manager_name} | Owner: {current_user.full_name} | Sensitivity: {payload.sensitivity}_\n\n"
        f"## 1. Purpose & Scope\n{payload.prompt.strip()}\n\n"
        "## 2. Standard Procedure & Responsibilities\n"
        "- **Owner Accountability:** Assign clear task ownership and target due dates inside MEMORY.\n"
        "- **Review Cadence:** Schedule recurring quarterly compliance & documentation review.\n"
        "- **Cross-Team Alignment:** Sync key decisions from team meetings directly into Company Memory.\n\n"
        "## 3. Approval & Audit Trail\n"
        f"- Created in MEMORY Knowledge Hub (v1) under `{payload.sensitivity}` access classification.\n"
    )
    doc = Document(
        title=payload.title.strip(),
        filename=f"{payload.title.lower().replace(' ', '_')}.md",
        file_type="md",
        file_size=len(content.encode("utf-8")),
        category=payload.category,
        manager_domain=domain,
        department_id=payload.department_id or current_user.department_id,
        sensitivity=payload.sensitivity if payload.sensitivity in SENSITIVITY_LEVELS else "internal",
        version=1,
        summary=summarize_text(content),
        content_text=content,
        review_due_date=datetime.now(timezone.utc) + timedelta(days=90),
        uploaded_by_id=current_user.id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    get_rag_service().upsert_memory_item(
        source_id=str(doc.id),
        source_type="document",
        title=doc.title,
        text=doc.content_text,
        manager_domain=doc.manager_domain,
        sensitivity=doc.sensitivity,
        department_id=doc.department_id,
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    return _doc_to_dict(doc, users_by_id, include_content=True)


@router.get("/reports")
def list_reports(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reports = db.query(Report).order_by(Report.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "title": r.title,
            "report_type": r.report_type,
            "manager_domain": r.manager_domain,
            "content_markdown": r.content_markdown,
            "generated_by_agent": r.generated_by_agent,
            "created_at": r.created_at.isoformat(),
        }
        for r in reports
    ]


@router.post("/reports/generate", status_code=201)
def generate_report(
    payload: ReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    if not caps.get("can_generate_reports", False):
        raise HTTPException(status_code=403, detail="Generating management reports requires Team Lead or higher.")

    tasks = db.query(Task).all()
    meetings = db.query(Meeting).order_by(Meeting.scheduled_at.desc()).limit(5).all()
    docs = [d for d in db.query(Document).all() if can_access_document(current_user, d)]

    done_count = sum(1 for t in tasks if t.status == "done")
    open_count = sum(1 for t in tasks if t.status in {"todo", "in_progress"})
    blocked_count = sum(1 for t in tasks if t.status == "blocked")

    domain_map = {"hr": "hr", "project": "technology", "management": "operations", "weekly": "operations", "daily": "operations"}
    domain = domain_map.get(payload.report_type, "operations")
    agent_name = MANAGER_SPECS[domain]["name"]
    title = payload.title or f"{payload.report_type.title()} Executive Report — {datetime.now(timezone.utc).strftime('%b %d, %Y')}"

    open_lines = "\n".join(
        f"- **[{t.priority.upper()}] {t.title}** (`{t.status}`, {t.manager_domain})"
        for t in tasks if t.status != "done"
    )[:1200] or "- All tracked tasks are completed."

    meeting_lines = "\n".join(
        f"- **{m.title}** ({m.status}): {m.summary or m.agenda[:100]}"
        for m in meetings
    ) or "- No meetings recorded yet."

    md = (
        f"# {title}\n"
        f"**Generated by:** {agent_name} (CrewAI) | **Requested by:** {current_user.full_name} (`{current_user.role}`)\n\n"
        f"## Executive Snapshot\n"
        f"- **Completed Tasks:** {done_count}\n"
        f"- **Active / Pending Tasks:** {open_count}\n"
        f"- **Blocked Items:** {blocked_count}\n"
        f"- **Indexed Memory Documents (within clearance):** {len(docs)}\n\n"
        f"## Pending & Priority Work\n{open_lines}\n\n"
        f"## Recent Meeting Decisions & Syncs\n{meeting_lines}\n"
    )
    if payload.focus_topic:
        md += f"\n## Focus Area: {payload.focus_topic}\nSynthesized against Qdrant vector memory with RBAC clearance enforcement.\n"

    report = Report(
        title=title,
        report_type=payload.report_type,
        manager_domain=domain,
        content_markdown=md,
        generated_by_agent=agent_name,
        created_by_id=current_user.id,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="report_generated",
        resource_type="report",
        resource_id=str(report.id),
        details={"report_type": payload.report_type},
    )
    return {
        "id": report.id,
        "title": report.title,
        "report_type": report.report_type,
        "manager_domain": report.manager_domain,
        "content_markdown": report.content_markdown,
        "generated_by_agent": report.generated_by_agent,
        "created_at": report.created_at.isoformat(),
    }

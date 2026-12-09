"""Company Memory Documents (Upload, Versioning, RAG Indexing) & Reports API routes."""

from __future__ import annotations

import json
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
    can_access_meeting,
    can_access_report,
    can_access_task,
    can_access_document,
    get_current_user,
    record_audit_log,
)
from app.models.db_models import Department, Document, Meeting, Report, ReportSource, Task, User
from app.schemas.api_schemas import DocumentDraftRequest, ReportGenerateRequest
from app.services.crew_agents import MANAGER_SPECS, draft_document_content
from app.services.document_service import extract_text_from_bytes, summarize_text
from app.services.rag_service import get_rag_service, index_report
from app.services.storage import delete_upload, store_upload
from app.services.data_cleanup import purge_derived_source_data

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
        "uploaded_by_id": d.uploaded_by_id,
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


@router.get("/documents/{doc_id}/versions")
def list_document_versions(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(current_user, doc):
        raise HTTPException(status_code=403, detail="Insufficient clearance for this document")
    all_docs = db.query(Document).all()
    by_id = {item.id: item for item in all_docs}
    root = doc
    visited = set()
    while root.parent_doc_id and root.parent_doc_id in by_id and root.id not in visited:
        visited.add(root.id)
        root = by_id[root.parent_doc_id]
    chain_ids = {root.id}
    changed = True
    while changed:
        changed = False
        for item in all_docs:
            if item.parent_doc_id in chain_ids and item.id not in chain_ids:
                chain_ids.add(item.id)
                changed = True
    versions = [by_id[item_id] for item_id in chain_ids if can_access_document(current_user, by_id[item_id])]
    versions.sort(key=lambda item: (item.version, item.created_at))
    return [{"id": item.id, "title": item.title, "version": item.version, "created_at": item.created_at.isoformat()} for item in versions]


@router.delete("/documents/{doc_id}")
def delete_document(
    doc_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete an uploaded document and its searchable copy; owners or compliance admins may do this."""
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if not can_access_document(current_user, doc):
        raise HTTPException(status_code=403, detail="You cannot delete this document.")
    is_admin = current_user.role in {"hr_admin", "executive"}
    if not is_admin and doc.uploaded_by_id != current_user.id:
        raise HTTPException(status_code=403, detail="Only the uploader or a compliance administrator can delete this document.")

    details = {"title": doc.title, "filename": doc.filename, "sensitivity": doc.sensitivity}
    storage_path = doc.storage_path
    get_rag_service().delete_source(source_type="document", source_id=str(doc.id))
    details.update(purge_derived_source_data(db, "document", doc.id))
    db.delete(doc)
    record_audit_log(
        db, user_id=current_user.id, user_email=current_user.email,
        action="document_deleted", resource_type="document", resource_id=str(doc_id), details=details,
    )
    db.commit()
    try:
        delete_upload(storage_path)
    except Exception:
        # The record and search index are already removed; preserve audit state if blob cleanup needs retry.
        raise HTTPException(status_code=503, detail="Document record was removed, but stored file cleanup failed.")
    return {"deleted": True, "id": doc_id}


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
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    if manager_domain not in caps.get("allowed_managers", []):
        raise HTTPException(status_code=403, detail="Your role cannot upload documents for this manager domain.")

    raw_bytes = await file.read()
    max_bytes = settings.MAX_UPLOAD_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.MAX_UPLOAD_MB} MB limit")

    orig_name = Path(file.filename or "upload.txt").name
    try:
        content_text, file_type = extract_text_from_bytes(orig_name, raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    version = 1
    if parent_doc_id:
        parent = db.query(Document).filter(Document.id == parent_doc_id).first()
        if not parent:
            raise HTTPException(status_code=404, detail="Parent document not found")
        if not can_access_document(current_user, parent):
            raise HTTPException(status_code=403, detail="You cannot create a version of this document.")
        version = parent.version + 1

    try:
        stored_path = store_upload(orig_name, raw_bytes)
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Document storage is unavailable. Check storage configuration.") from exc

    doc_title = title.strip() or Path(orig_name).stem.replace("_", " ").replace("-", " ").title()
    summary = summarize_text(content_text)

    doc = Document(
        title=doc_title,
        filename=orig_name,
        file_type=file_type,
        file_size=len(raw_bytes),
        storage_path=stored_path,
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
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    sensitivity = payload.sensitivity if payload.sensitivity in SENSITIVITY_LEVELS else "internal"
    if SENSITIVITY_LEVELS[sensitivity] > current_user.clearance_level and current_user.role != "executive":
        raise HTTPException(status_code=403, detail="Cannot create a document above your clearance level.")
    if domain not in caps.get("allowed_managers", []):
        raise HTTPException(status_code=403, detail="Your role cannot create documents for this manager domain.")
    if current_user.role != "executive" and payload.department_id not in {None, current_user.department_id}:
        raise HTTPException(status_code=403, detail="You can only create documents in your department.")
    if payload.department_id is not None and not db.query(Department).filter(Department.id == payload.department_id).first():
        raise HTTPException(status_code=400, detail="Department not found.")
    try:
        content, generation_mode = draft_document_content(
            title=payload.title,
            prompt=payload.prompt,
            manager_domain=domain,
            user=current_user,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    doc = Document(
        title=payload.title.strip(),
        filename=f"{payload.title.lower().replace(' ', '_')}.md",
        file_type="md",
        file_size=len(content.encode("utf-8")),
        category=payload.category,
        manager_domain=domain,
        department_id=payload.department_id or current_user.department_id,
        sensitivity=sensitivity,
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
        extra_metadata={"category": doc.category, "version": doc.version},
    )
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="document_drafted",
        resource_type="document",
        resource_id=str(doc.id),
        details={"manager_domain": domain, "generation_mode": generation_mode},
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    result = _doc_to_dict(doc, users_by_id, include_content=True)
    result["generation_mode"] = generation_mode
    return result


@router.get("/reports")
def list_reports(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    reports = [r for r in db.query(Report).order_by(Report.created_at.desc()).all() if can_access_report(current_user, r)]
    source_map: dict[int, list[dict]] = {}
    for source in db.query(ReportSource).filter(ReportSource.report_id.in_([r.id for r in reports] or [-1])).all():
        source_record = None
        if source.source_type == "task":
            source_record = db.query(Task).filter(Task.id == source.source_id).first()
            allowed = source_record is not None and can_access_task(current_user, source_record)
        elif source.source_type == "meeting":
            source_record = db.query(Meeting).filter(Meeting.id == source.source_id).first()
            allowed = source_record is not None and can_access_meeting(current_user, source_record)
        else:
            source_record = db.query(Document).filter(Document.id == source.source_id).first()
            allowed = source_record is not None and can_access_document(current_user, source_record)
        if allowed:
            source_map.setdefault(source.report_id, []).append({"type": source.source_type, "id": source.source_id, "title": source.title})
    return [
        {
            "id": r.id,
            "title": r.title,
            "report_type": r.report_type,
            "manager_domain": r.manager_domain,
            "content_markdown": r.content_markdown,
            "generated_by_agent": r.generated_by_agent,
            "created_at": r.created_at.isoformat(),
            "sources": source_map.get(r.id, []),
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

    tasks = [t for t in db.query(Task).all() if can_access_task(current_user, t)]
    meetings = [m for m in db.query(Meeting).order_by(Meeting.scheduled_at.desc()).all() if can_access_meeting(current_user, m)][:5]
    docs = [d for d in db.query(Document).all() if can_access_document(current_user, d)]

    done_count = sum(1 for t in tasks if t.status == "done")
    open_count = sum(1 for t in tasks if t.status in {"todo", "in_progress"})
    blocked_count = sum(1 for t in tasks if t.status == "blocked")

    domain_map = {"hr": "hr", "project": "technology", "management": "operations", "weekly": "operations", "daily": "operations", "meeting": "operations", "task": "operations"}
    domain = domain_map.get(payload.report_type, "operations")
    if domain not in ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"]).get("allowed_managers", []):
        raise HTTPException(status_code=403, detail="Your role cannot generate reports for this manager domain.")
    IST = timezone(timedelta(hours=5, minutes=30))
    generator_name = "MEMORY report generator"
    title = payload.title or f"{payload.report_type.title()} Report — {datetime.now(IST).strftime('%b %d, %Y')}"

    relevant_tasks = [t for t in tasks if payload.report_type != "project" or t.manager_domain == "technology"]
    relevant_meetings = meetings
    relevant_docs = docs
    if payload.report_type == "hr":
        relevant_tasks = [t for t in tasks if t.manager_domain == "hr"]
        relevant_meetings = [m for m in meetings if m.department_id == current_user.department_id or current_user.role == "executive"]
        relevant_docs = [d for d in docs if d.manager_domain == "hr"]
    elif payload.report_type == "meeting":
        relevant_tasks = []
        relevant_docs = []
    elif payload.report_type == "task":
        relevant_meetings = []
        relevant_docs = []
    elif payload.report_type == "project":
        relevant_docs = [d for d in docs if d.manager_domain == "technology"]

    if payload.focus_topic.strip():
        focus = payload.focus_topic.strip().lower()
        focus_terms = [term for term in focus.split() if len(term) > 2]

        def matches_focus(*values: object) -> bool:
            text = " ".join(str(value or "") for value in values).lower()
            return focus in text or (bool(focus_terms) and any(term in text for term in focus_terms))

        relevant_tasks = [t for t in relevant_tasks if matches_focus(t.title, t.description, t.manager_domain)]
        relevant_meetings = [m for m in relevant_meetings if matches_focus(m.title, m.agenda, m.summary, m.raw_notes, m.transcript)]
        relevant_docs = [d for d in relevant_docs if matches_focus(d.title, d.summary, d.manager_domain)]

    status_labels = {"todo": "Pending", "in_progress": "In progress", "blocked": "Blocked", "done": "Done"}
    now_utc = datetime.now(timezone.utc)

    def _as_utc(value: datetime) -> datetime:
        return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)

    def _task_attention(t: Task) -> str:
        if t.status == "blocked":
            return "BLOCKED"
        if (t.priority or "").lower() in {"urgent", "critical"}:
            return (t.priority or "urgent").upper()
        if t.due_date and t.status != "done" and _as_utc(t.due_date) < now_utc:
            return "OVERDUE"
        return ""

    open_tasks = [t for t in relevant_tasks if t.status != "done"]
    open_tasks.sort(key=lambda t: (
        0 if _task_attention(t) in {"BLOCKED", "URGENT", "CRITICAL", "OVERDUE"} else 1,
        _as_utc(t.due_date) if t.due_date else datetime.max.replace(tzinfo=timezone.utc),
    ))
    def _task_line(t: Task) -> str:
        marker = f"[{_task_attention(t)}] " if _task_attention(t) else ""
        due_text = f" · due {_as_utc(t.due_date).astimezone(IST).strftime('%b %d')}" if t.due_date else ""
        return f"- **{marker}{t.title}** — {status_labels.get(t.status, t.status)}{due_text}"

    open_lines = "\n".join(_task_line(t) for t in open_tasks)[:4000] or "- No open tasks in this report scope."

    attention_items = [t for t in open_tasks if _task_attention(t)]
    attention_lines = "\n".join(
        f"- **{_task_attention(t)}: {t.title}** ({status_labels.get(t.status, t.status)})"
        for t in attention_items
    )[:2500] or "- No blocked, urgent, critical, or overdue tasks are recorded in this scope."

    def _fmt_action(a: object) -> str:
        if isinstance(a, dict):
            return str(a.get("title") or a.get("detail") or a)
        return str(a)

    meeting_lines_list = []
    for m in relevant_meetings:
        line = f"- **{m.title}** ({_as_utc(m.scheduled_at).astimezone(IST).strftime('%b %d · %I:%M %p IST')}): {m.summary or m.agenda[:160]}"
        decs = json.loads(m.decisions_json or "[]") if m.decisions_json else []
        acts = json.loads(m.action_items_json or "[]") if m.action_items_json else []
        if decs:
            line += f"\n  - **Decisions:** {', '.join(str(x) for x in decs)}"
        if acts:
            line += f"\n  - **Actions:** {', '.join(_fmt_action(x) for x in acts)}"
        meeting_lines_list.append(line)
    meeting_lines = "\n".join(meeting_lines_list) or "- No meetings recorded in this report scope."

    md = (
        f"# {title}\n"
        f"**Prepared for:** {current_user.full_name} · **Generated:** {datetime.now(IST).strftime('%b %d, %Y at %I:%M %p IST')}\n\n"
        f"## {payload.report_type.title()} Snapshot\n"
        f"### At a glance\n"
        f"- **Completed tasks:** {sum(1 for t in relevant_tasks if t.status == 'done')}\n"
        f"- **Open tasks:** {len(open_tasks)}\n"
        f"- **Meetings included:** {len(relevant_meetings)}\n"
        f"- **Documents in scope:** {len(relevant_docs)}\n\n"
        f"## Requires attention\n{attention_lines}\n\n"
        f"## Open work\n{open_lines}\n\n"
        f"## Meetings and recorded outcomes\n{meeting_lines}\n\n"
        f"---\n_This report reflects records currently available to your account; it does not infer unrecorded updates._\n"
    )
    if payload.focus_topic:
        md += f"\n_Requested focus: {payload.focus_topic}. Records above were filtered against this topic; an empty section means no matching record was found._\n"

    report = Report(
        title=title,
        report_type=payload.report_type,
        manager_domain=domain,
        content_markdown=md,
        generated_by_agent=generator_name,
        created_by_id=current_user.id,
    )
    db.add(report)
    db.flush()
    source_refs = (
        [("task", t.id, t.title) for t in relevant_tasks]
        + [("meeting", m.id, m.title) for m in relevant_meetings]
        + [("document", d.id, d.title) for d in relevant_docs]
    )
    db.add_all([ReportSource(report_id=report.id, source_type=kind, source_id=item_id, title=source_title) for kind, item_id, source_title in source_refs])
    db.commit()
    db.refresh(report)
    index_report(report)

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
        "sources": [{"type": kind, "id": item_id, "title": source_title} for kind, item_id, source_title in source_refs],
    }

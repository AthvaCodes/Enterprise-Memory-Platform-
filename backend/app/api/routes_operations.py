"""Daily Operations, Tasks, and Meeting & Call Notes API routes."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    ROLE_CAPABILITIES,
    can_access_document,
    get_current_user,
    record_audit_log,
)
from app.models.db_models import Document, Meeting, Task, TaskComment, User
from app.schemas.api_schemas import (
    MeetingCreate,
    MeetingNotesCaptureRequest,
    TaskCommentCreate,
    TaskCreate,
    TaskUpdate,
)
from app.services.document_service import extract_text_from_bytes
from app.services.meeting_processor import process_meeting_notes
from app.services.rag_service import get_rag_service

router = APIRouter(tags=["Operations, Tasks & Meetings"])


def _task_to_dict(t: Task, users_by_id: dict) -> dict:
    owner = users_by_id.get(t.owner_id)
    return {
        "id": t.id,
        "title": t.title,
        "description": t.description,
        "status": t.status,
        "priority": t.priority,
        "due_date": t.due_date.isoformat() if t.due_date else None,
        "is_recurring": t.is_recurring,
        "recurrence_rule": t.recurrence_rule,
        "dependencies": json.loads(t.dependencies_json or "[]"),
        "manager_domain": t.manager_domain,
        "owner_id": t.owner_id,
        "owner_name": owner.full_name if owner else "Unassigned",
        "department_id": t.department_id,
        "source_meeting_id": t.source_meeting_id,
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }


def _meeting_to_dict(m: Meeting, users_by_id: dict) -> dict:
    org = users_by_id.get(m.organizer_id)
    return {
        "id": m.id,
        "title": m.title,
        "agenda": m.agenda,
        "scheduled_at": m.scheduled_at.isoformat(),
        "duration_minutes": m.duration_minutes,
        "is_recurring": m.is_recurring,
        "recurrence_rule": m.recurrence_rule,
        "status": m.status,
        "platform": m.platform,
        "external_meeting_url": m.external_meeting_url,
        "participants": json.loads(m.participants_json or "[]"),
        "raw_notes": m.raw_notes,
        "transcript": m.transcript,
        "summary": m.summary,
        "decisions": json.loads(m.decisions_json or "[]"),
        "action_items": json.loads(m.action_items_json or "[]"),
        "organizer_id": m.organizer_id,
        "organizer_name": org.full_name if org else "Operations AI",
        "department_id": m.department_id,
        "created_at": m.created_at.isoformat(),
    }


@router.get("/operations/daily")
def get_daily_operations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Daily Operations cockpit: meetings, overdue/pending tasks, review alerts, activity."""
    now = datetime.now(timezone.utc)
    users_by_id = {u.id: u for u in db.query(User).all()}

    tasks = db.query(Task).order_by(Task.due_date.asc().nullslast()).all()
    pending_tasks = [_task_to_dict(t, users_by_id) for t in tasks if t.status != "done"]
    overdue_tasks = [
        _task_to_dict(t, users_by_id)
        for t in tasks
        if t.status != "done" and t.due_date and t.due_date.replace(tzinfo=timezone.utc) < now
    ]
    blocked_tasks = [_task_to_dict(t, users_by_id) for t in tasks if t.status == "blocked"]

    meetings = db.query(Meeting).order_by(Meeting.scheduled_at.desc()).limit(8).all()
    all_docs = db.query(Document).all()
    accessible_docs = [d for d in all_docs if can_access_document(current_user, d)]
    attention_docs = [
        {
            "id": d.id,
            "title": d.title,
            "manager_domain": d.manager_domain,
            "sensitivity": d.sensitivity,
            "review_due_date": d.review_due_date.isoformat() if d.review_due_date else None,
        }
        for d in accessible_docs
        if d.review_due_date and d.review_due_date.replace(tzinfo=timezone.utc) <= now + timedelta(days=14)
    ]

    alerts = []
    if overdue_tasks:
        alerts.append(
            {
                "severity": "warning",
                "manager": "operations",
                "message": f"{len(overdue_tasks)} task(s) are overdue and need immediate follow-up.",
            }
        )
    if blocked_tasks:
        alerts.append(
            {
                "severity": "danger",
                "manager": "technology",
                "message": f"{len(blocked_tasks)} blocked task(s) detected across active sprints.",
            }
        )
    if attention_docs:
        alerts.append(
            {
                "severity": "info",
                "manager": "legal",
                "message": f"{len(attention_docs)} accessible document(s) or agreement(s) are due for review within 14 days.",
            }
        )

    return {
        "metrics": {
            "total_tasks": len(tasks),
            "pending_tasks": len(pending_tasks),
            "overdue_tasks": len(overdue_tasks),
            "blocked_tasks": len(blocked_tasks),
            "upcoming_meetings": len([m for m in meetings if m.status == "scheduled"]),
            "accessible_documents": len(accessible_docs),
        },
        "pending_tasks": pending_tasks[:8],
        "overdue_tasks": overdue_tasks,
        "meetings": [_meeting_to_dict(m, users_by_id) for m in meetings[:5]],
        "attention_docs": attention_docs,
        "manager_alerts": alerts,
    }


@router.get("/tasks")
def list_tasks(
    status: Optional[str] = None,
    domain: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Task)
    if status:
        q = q.filter(Task.status == status)
    if domain:
        q = q.filter(Task.manager_domain == domain)
    tasks = q.order_by(Task.created_at.desc()).all()
    users_by_id = {u.id: u for u in db.query(User).all()}
    return [_task_to_dict(t, users_by_id) for t in tasks]


@router.post("/tasks", status_code=201)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    owner_id = payload.owner_id or current_user.id
    if owner_id != current_user.id and not caps.get("can_assign_others", False):
        raise HTTPException(status_code=403, detail="Your role can only create tasks assigned to yourself.")

    task = Task(
        title=payload.title.strip(),
        description=payload.description.strip(),
        status=payload.status,
        priority=payload.priority,
        due_date=payload.due_date,
        is_recurring=payload.is_recurring,
        recurrence_rule=payload.recurrence_rule,
        dependencies_json=json.dumps(payload.dependencies),
        manager_domain=payload.manager_domain,
        owner_id=owner_id,
        created_by_id=current_user.id,
        department_id=payload.department_id or current_user.department_id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    get_rag_service().upsert_memory_item(
        source_id=str(task.id),
        source_type="task",
        title=task.title,
        text=f"Status: {task.status}, Priority: {task.priority}. {task.description}",
        manager_domain=task.manager_domain,
        sensitivity="internal",
        department_id=task.department_id,
    )
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="task_created",
        resource_type="task",
        resource_id=str(task.id),
        details={"title": task.title, "priority": task.priority},
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    return _task_to_dict(task, users_by_id)


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: int,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    for field in ("title", "description", "status", "priority", "due_date", "owner_id", "is_recurring", "recurrence_rule"):
        val = getattr(payload, field)
        if val is not None:
            setattr(task, field, val)
    db.commit()
    db.refresh(task)

    get_rag_service().upsert_memory_item(
        source_id=str(task.id),
        source_type="task",
        title=task.title,
        text=f"Status: {task.status}, Priority: {task.priority}. {task.description}",
        manager_domain=task.manager_domain,
        sensitivity="internal",
        department_id=task.department_id,
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    return _task_to_dict(task, users_by_id)


@router.post("/tasks/{task_id}/comments", status_code=201)
def add_task_comment(
    task_id: int,
    payload: TaskCommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    comment = TaskComment(task_id=task.id, author_id=current_user.id, content=payload.content.strip())
    db.add(comment)
    db.commit()
    db.refresh(comment)
    return {
        "id": comment.id,
        "task_id": comment.task_id,
        "author_name": current_user.full_name,
        "content": comment.content,
        "created_at": comment.created_at.isoformat(),
    }


@router.get("/tasks/{task_id}/comments")
def list_task_comments(task_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    comments = db.query(TaskComment).filter(TaskComment.task_id == task_id).order_by(TaskComment.created_at.asc()).all()
    users_by_id = {u.id: u for u in db.query(User).all()}
    return [
        {
            "id": c.id,
            "task_id": c.task_id,
            "author_name": users_by_id[c.author_id].full_name if c.author_id in users_by_id else "User",
            "content": c.content,
            "created_at": c.created_at.isoformat(),
        }
        for c in comments
    ]


@router.get("/meetings")
def list_meetings(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    meetings = db.query(Meeting).order_by(Meeting.scheduled_at.desc()).all()
    users_by_id = {u.id: u for u in db.query(User).all()}
    return [_meeting_to_dict(m, users_by_id) for m in meetings]


@router.post("/meetings", status_code=201)
def create_meeting(
    payload: MeetingCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    if not caps.get("can_schedule_meetings", False):
        raise HTTPException(status_code=403, detail="Scheduling meetings requires Team Lead clearance or higher.")

    meeting = Meeting(
        title=payload.title.strip(),
        agenda=payload.agenda.strip(),
        scheduled_at=payload.scheduled_at or (datetime.now(timezone.utc) + timedelta(hours=2)),
        duration_minutes=payload.duration_minutes,
        is_recurring=payload.is_recurring,
        recurrence_rule=payload.recurrence_rule,
        status="scheduled",
        platform=payload.platform,
        external_meeting_url=payload.external_meeting_url,
        participants_json=json.dumps(payload.participants or [current_user.full_name]),
        organizer_id=current_user.id,
        department_id=payload.department_id or current_user.department_id,
    )
    db.add(meeting)
    db.commit()
    db.refresh(meeting)

    get_rag_service().upsert_memory_item(
        source_id=str(meeting.id),
        source_type="meeting",
        title=meeting.title,
        text=f"Platform: {meeting.platform}. Agenda: {meeting.agenda}",
        manager_domain="operations",
        sensitivity="internal",
        department_id=meeting.department_id,
    )
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="meeting_scheduled",
        resource_type="meeting",
        resource_id=str(meeting.id),
        details={"title": meeting.title, "platform": meeting.platform},
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    return _meeting_to_dict(meeting, users_by_id)


@router.post("/meetings/{meeting_id}/capture-notes")
def capture_meeting_notes(
    meeting_id: int,
    payload: MeetingNotesCaptureRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Capture live meeting/call notes or transcript, extract decisions & create follow-up tasks."""
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")

    extracted = process_meeting_notes(
        title=meeting.title,
        raw_notes=payload.raw_notes,
        transcript=payload.transcript,
    )
    meeting.raw_notes = payload.raw_notes
    meeting.transcript = payload.transcript
    meeting.summary = extracted["summary"]
    meeting.decisions_json = json.dumps(extracted["decisions"])
    meeting.action_items_json = json.dumps(extracted["action_items"])
    meeting.status = "completed"
    db.commit()

    created_tasks: List[dict] = []
    rag = get_rag_service()
    if payload.auto_create_tasks and extracted["action_items"]:
        users = db.query(User).all()
        for item in extracted["action_items"]:
            assignee_id = current_user.id
            if item.get("suggested_assignee"):
                match_name = item["suggested_assignee"].lower()
                for u in users:
                    if match_name in u.full_name.lower():
                        assignee_id = u.id
                        break
            due_dt = datetime.fromisoformat(item["due_date"]) if item.get("due_date") else None
            t = Task(
                title=item["title"],
                description=f"Auto-extracted from meeting '{meeting.title}'.",
                status="todo",
                priority=item["priority"],
                due_date=due_dt,
                manager_domain=item["manager_domain"],
                owner_id=assignee_id,
                created_by_id=current_user.id,
                department_id=meeting.department_id,
                source_meeting_id=meeting.id,
            )
            db.add(t)
            db.commit()
            db.refresh(t)
            rag.upsert_memory_item(
                source_id=str(t.id),
                source_type="task",
                title=t.title,
                text=t.description,
                manager_domain=t.manager_domain,
                sensitivity="internal",
                department_id=t.department_id,
            )
            created_tasks.append({"id": t.id, "title": t.title, "priority": t.priority})

    memory_blob = (
        f"Summary: {meeting.summary}\n"
        f"Decisions: {'; '.join(extracted['decisions'])}\n"
        f"Notes: {payload.raw_notes}\n"
        f"Transcript: {payload.transcript[:2500]}"
    )
    rag.upsert_memory_item(
        source_id=str(meeting.id),
        source_type="meeting",
        title=meeting.title,
        text=memory_blob,
        manager_domain="operations",
        sensitivity="internal",
        department_id=meeting.department_id,
    )
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="meeting_notes_captured",
        resource_type="meeting",
        resource_id=str(meeting.id),
        details={"decisions": len(extracted["decisions"]), "tasks_created": len(created_tasks)},
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    return {
        "meeting": _meeting_to_dict(meeting, users_by_id),
        "created_tasks": created_tasks,
    }


@router.post("/meetings/{meeting_id}/upload-transcript")
async def upload_meeting_transcript(
    meeting_id: int,
    file: UploadFile = File(...),
    auto_create_tasks: bool = True,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Upload a call transcript (.txt, .vtt, .srt, .md, .docx, .pdf) directly to a meeting."""
    raw = await file.read()
    text, _ = extract_text_from_bytes(file.filename or "transcript.txt", raw)
    return capture_meeting_notes(
        meeting_id=meeting_id,
        payload=MeetingNotesCaptureRequest(raw_notes="", transcript=text, auto_create_tasks=auto_create_tasks),
        current_user=current_user,
        db=db,
    )

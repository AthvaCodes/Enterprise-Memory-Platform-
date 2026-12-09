"""Daily Operations, Tasks, and Meeting & Call Notes API routes."""

from __future__ import annotations

import json
from calendar import monthrange
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import (
    ROLE_CAPABILITIES,
    can_access_meeting,
    can_access_task,
    can_manage_task,
    can_access_document,
    get_current_user,
    record_audit_log,
)
from app.models.db_models import AuditLog, Department, Document, Meeting, Task, TaskComment, User
from app.schemas.api_schemas import (
    MeetingCreate,
    MeetingNotesCaptureRequest,
    MeetingUpdate,
    TaskCommentCreate,
    TaskCreate,
    TaskUpdate,
)
from app.services.document_service import extract_text_from_bytes
from app.services.meeting_processor import process_meeting_notes
from app.services.rag_service import get_rag_service
from app.services.data_cleanup import purge_derived_source_data

router = APIRouter(tags=["Operations, Tasks & Meetings"])


def _recurrence_occurrences(start: datetime, frequency: str, count: int = 12) -> list[datetime]:
    occurrences = [start]
    for _ in range(1, count):
        previous = occurrences[-1]
        if frequency == "FREQ=WEEKLY":
            occurrences.append(previous + timedelta(weeks=1))
        elif frequency == "FREQ=MONTHLY":
            month_index = start.month - 1 + len(occurrences)
            year = start.year + month_index // 12
            month = month_index % 12 + 1
            day = min(start.day, monthrange(year, month)[1])
            occurrences.append(start.replace(year=year, month=month, day=day))
    return occurrences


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
    # SQLite drops timezone metadata from DateTime(timezone=True) values. All
    # meeting timestamps are stored as UTC, so mark naive values as UTC before
    # returning them; browsers can then convert them to IST correctly.
    scheduled_at = m.scheduled_at
    if scheduled_at.tzinfo is None:
        scheduled_at = scheduled_at.replace(tzinfo=timezone.utc)
    else:
        scheduled_at = scheduled_at.astimezone(timezone.utc)
    return {
        "id": m.id,
        "title": m.title,
        "agenda": m.agenda,
        "scheduled_at": scheduled_at.isoformat(),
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


def _validated_dependencies(db: Session, user: User, dependency_ids: List[int], task_id: Optional[int] = None) -> List[int]:
    ids = list(dict.fromkeys(dependency_ids))
    if task_id is not None and task_id in ids:
        raise HTTPException(status_code=400, detail="A task cannot depend on itself.")
    dependencies = db.query(Task).filter(Task.id.in_(ids)).all() if ids else []
    if len(dependencies) != len(ids):
        raise HTTPException(status_code=400, detail="One or more task dependencies do not exist.")
    if any(not can_access_task(user, dependency) for dependency in dependencies):
        raise HTTPException(status_code=403, detail="You cannot use an inaccessible task as a dependency.")
    if task_id is not None:
        pending = list(ids)
        visited = set()
        while pending:
            dependency_id = pending.pop()
            if dependency_id == task_id:
                raise HTTPException(status_code=400, detail="Task dependencies cannot contain a cycle.")
            if dependency_id in visited:
                continue
            visited.add(dependency_id)
            dependency = next((item for item in dependencies if item.id == dependency_id), None)
            if dependency is None:
                dependency = db.query(Task).filter(Task.id == dependency_id).first()
            if dependency:
                try:
                    pending.extend(json.loads(dependency.dependencies_json or "[]"))
                except (TypeError, ValueError):
                    continue
    return ids


@router.get("/operations/daily")
def get_daily_operations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Daily Operations cockpit: meetings, overdue/pending tasks, review alerts, activity."""
    now = datetime.now(timezone.utc)
    users_by_id = {u.id: u for u in db.query(User).all()}

    tasks = [t for t in db.query(Task).order_by(Task.due_date.asc().nullslast()).all() if can_access_task(current_user, t)]
    pending_tasks = [_task_to_dict(t, users_by_id) for t in tasks if t.status != "done"]
    overdue_tasks = [
        _task_to_dict(t, users_by_id)
        for t in tasks
        if t.status != "done" and t.due_date and t.due_date.replace(tzinfo=timezone.utc) < now
    ]
    blocked_tasks = [_task_to_dict(t, users_by_id) for t in tasks if t.status == "blocked"]
    due_soon = [t for t in tasks if t.status != "done" and t.due_date and now <= t.due_date.replace(tzinfo=timezone.utc) <= now + timedelta(hours=24)]

    meetings = [m for m in db.query(Meeting).order_by(Meeting.scheduled_at.desc()).all() if can_access_meeting(current_user, m)][:8]
    upcoming_soon = [m for m in meetings if m.status == "scheduled" and now <= m.scheduled_at.replace(tzinfo=timezone.utc) <= now + timedelta(hours=24)]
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
    if due_soon:
        alerts.append({"severity": "warning", "manager": "operations", "message": f"{len(due_soon)} task(s) are due within 24 hours."})
    if upcoming_soon:
        alerts.append({"severity": "info", "manager": "operations", "message": f"{len(upcoming_soon)} meeting(s) are scheduled within 24 hours."})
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
    tasks = [t for t in q.order_by(Task.created_at.desc()).all() if can_access_task(current_user, t)]
    users_by_id = {u.id: u for u in db.query(User).all()}
    return [_task_to_dict(t, users_by_id) for t in tasks]


@router.post("/tasks", status_code=201)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.status not in {"todo", "in_progress", "blocked", "done"}:
        raise HTTPException(status_code=400, detail="Invalid task status.")
    if payload.priority not in {"low", "medium", "high", "urgent"}:
        raise HTTPException(status_code=400, detail="Invalid task priority.")
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    owner_id = payload.owner_id or current_user.id
    if owner_id != current_user.id and not caps.get("can_assign_others", False):
        raise HTTPException(status_code=403, detail="Your role can only create tasks assigned to yourself.")

    if payload.manager_domain not in caps.get("allowed_managers", []):
        raise HTTPException(status_code=403, detail="Your role cannot create tasks for this manager domain.")
    owner = db.query(User).filter(User.id == owner_id, User.is_active.is_(True)).first()
    if not owner:
        raise HTTPException(status_code=400, detail="Task owner was not found or is inactive.")
    department_id = payload.department_id or current_user.department_id
    if department_id is not None and not db.query(Department).filter(Department.id == department_id).first():
        raise HTTPException(status_code=400, detail="Department not found.")
    if current_user.role != "executive" and department_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="You can only create tasks in your department.")
    if owner_id != current_user.id and current_user.role != "executive" and owner.department_id != department_id:
        raise HTTPException(status_code=403, detail="You can only assign tasks within your department.")
    dependencies = _validated_dependencies(db, current_user, payload.dependencies)

    task = Task(
        title=payload.title.strip(),
        description=payload.description.strip(),
        status=payload.status,
        priority=payload.priority,
        due_date=payload.due_date,
        is_recurring=payload.is_recurring,
        recurrence_rule=payload.recurrence_rule,
        dependencies_json=json.dumps(dependencies),
        manager_domain=payload.manager_domain,
        owner_id=owner_id,
        created_by_id=current_user.id,
        department_id=department_id,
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
        extra_metadata={"owner_id": task.owner_id, "created_by_id": task.created_by_id},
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

    if not can_manage_task(current_user, task):
        raise HTTPException(status_code=403, detail="You cannot modify this task.")
    if payload.status is not None and payload.status not in {"todo", "in_progress", "blocked", "done"}:
        raise HTTPException(status_code=400, detail="Invalid task status.")
    if payload.priority is not None and payload.priority not in {"low", "medium", "high", "urgent"}:
        raise HTTPException(status_code=400, detail="Invalid task priority.")
    if payload.dependencies is not None:
        dependencies = _validated_dependencies(db, current_user, payload.dependencies, task.id)
    else:
        dependencies = None
    if payload.status == "done":
        dependency_ids = dependencies if dependencies is not None else json.loads(task.dependencies_json or "[]")
        incomplete = db.query(Task).filter(Task.id.in_(dependency_ids), Task.status != "done").count() if dependency_ids else 0
        if incomplete:
            raise HTTPException(status_code=409, detail="Complete this task's dependencies before marking it done.")

    previous = {"status": task.status, "priority": task.priority, "owner_id": task.owner_id, "due_date": task.due_date.isoformat() if task.due_date else None}
    if payload.owner_id is not None and payload.owner_id != task.owner_id:
        caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
        if not caps.get("can_assign_others"):
            raise HTTPException(status_code=403, detail="Your role cannot reassign tasks.")
        owner = db.query(User).filter(User.id == payload.owner_id, User.is_active.is_(True)).first()
        if not owner:
            raise HTTPException(status_code=400, detail="Task owner was not found or is inactive.")
        if current_user.role != "executive" and owner.department_id != task.department_id:
            raise HTTPException(status_code=403, detail="You can only assign tasks within your department.")

    for field in ("title", "description", "status", "priority", "due_date", "owner_id", "is_recurring", "recurrence_rule"):
        val = getattr(payload, field)
        if val is not None:
            setattr(task, field, val)
    if dependencies is not None:
        task.dependencies_json = json.dumps(dependencies)
    db.commit()
    db.refresh(task)

    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="task_updated",
        resource_type="task",
        resource_id=str(task.id),
        details={"before": previous, "after": {"status": task.status, "priority": task.priority, "owner_id": task.owner_id, "due_date": task.due_date.isoformat() if task.due_date else None}},
    )

    get_rag_service().upsert_memory_item(
        source_id=str(task.id),
        source_type="task",
        title=task.title,
        text=f"Status: {task.status}, Priority: {task.priority}. {task.description}",
        manager_domain=task.manager_domain,
        sensitivity="internal",
        department_id=task.department_id,
        extra_metadata={"owner_id": task.owner_id, "created_by_id": task.created_by_id},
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
    if not can_access_task(current_user, task):
        raise HTTPException(status_code=403, detail="You cannot access comments for this task.")
    if not can_manage_task(current_user, task):
        raise HTTPException(status_code=403, detail="You cannot comment on this task.")
    comment = TaskComment(task_id=task.id, author_id=current_user.id, content=payload.content.strip())
    db.add(comment)
    db.commit()
    db.refresh(comment)
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="task_comment_added",
        resource_type="task",
        resource_id=str(task.id),
    )
    return {
        "id": comment.id,
        "task_id": comment.task_id,
        "author_name": current_user.full_name,
        "content": comment.content,
        "created_at": comment.created_at.isoformat(),
    }


@router.get("/tasks/{task_id}/comments")
def list_task_comments(task_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not can_access_task(current_user, task):
        raise HTTPException(status_code=403, detail="You cannot access comments for this task.")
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


@router.get("/tasks/{task_id}/history")
def list_task_history(task_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    if not can_access_task(current_user, task):
        raise HTTPException(status_code=403, detail="You cannot access history for this task.")
    events = db.query(AuditLog).filter(
        AuditLog.resource_type == "task", AuditLog.resource_id == str(task_id)
    ).order_by(AuditLog.created_at.asc()).all()
    return [{"action": event.action, "user_email": event.user_email, "details": json.loads(event.details_json or "{}"), "created_at": event.created_at.isoformat()} for event in events]


@router.get("/meetings")
def list_meetings(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    meetings = [m for m in db.query(Meeting).order_by(Meeting.scheduled_at.desc()).all() if can_access_meeting(current_user, m)]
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
    if current_user.role != "executive" and payload.department_id not in {None, current_user.department_id}:
        raise HTTPException(status_code=403, detail="You can only schedule meetings in your department.")
    if payload.duration_minutes < 1 or payload.duration_minutes > 600:
        raise HTTPException(status_code=400, detail="Meeting duration must be between 1 and 600 minutes.")
    if payload.is_recurring and payload.recurrence_rule not in {"FREQ=WEEKLY", "FREQ=MONTHLY"}:
        raise HTTPException(status_code=400, detail="Recurring meetings must repeat weekly or monthly.")
    if payload.department_id is not None and not db.query(Department).filter(Department.id == payload.department_id).first():
        raise HTTPException(status_code=400, detail="Department not found.")
    participants = payload.participants or [current_user.full_name]
    if current_user.role != "executive":
        allowed_names = {
            name for (name,) in db.query(User.full_name).filter(
                User.is_active.is_(True), User.department_id == current_user.department_id
            ).all()
        }
        invalid_names = [name for name in participants if name not in allowed_names]
        if invalid_names:
            raise HTTPException(status_code=403, detail="Meeting participants must be active members of your department.")

    scheduled_at = payload.scheduled_at or (datetime.now(timezone.utc) + timedelta(hours=2))
    recurrence_times = _recurrence_occurrences(scheduled_at, payload.recurrence_rule) if payload.is_recurring else [scheduled_at]
    meetings = [Meeting(
        title=payload.title.strip(),
        agenda=payload.agenda.strip(),
        scheduled_at=occurrence,
        duration_minutes=payload.duration_minutes,
        is_recurring=payload.is_recurring,
        recurrence_rule=payload.recurrence_rule,
        status="scheduled",
        platform=payload.platform,
        external_meeting_url=payload.external_meeting_url,
        participants_json=json.dumps(participants),
        organizer_id=current_user.id,
        department_id=payload.department_id or current_user.department_id,
    ) for occurrence in recurrence_times]
    db.add_all(meetings)
    db.commit()
    meeting = meetings[0]
    db.refresh(meeting)

    rag = get_rag_service()
    for occurrence in meetings:
        rag.upsert_memory_item(
            source_id=str(occurrence.id),
            source_type="meeting",
            title=occurrence.title,
            text=f"Platform: {occurrence.platform}. Agenda: {occurrence.agenda}",
            manager_domain="operations",
            sensitivity="internal",
            department_id=occurrence.department_id,
            extra_metadata={"organizer_id": occurrence.organizer_id, "participants": occurrence.participants_json},
        )
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="meeting_scheduled",
        resource_type="meeting",
        resource_id=str(meeting.id),
        details={"title": meeting.title, "platform": meeting.platform, "occurrences_created": len(meetings)},
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    return _meeting_to_dict(meeting, users_by_id)


@router.patch("/meetings/{meeting_id}")
def update_meeting(
    meeting_id: int,
    payload: MeetingUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if not can_access_meeting(current_user, meeting):
        raise HTTPException(status_code=403, detail="You cannot access this meeting.")
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    if not caps.get("can_schedule_meetings", False):
        raise HTTPException(status_code=403, detail="Your role cannot manage meetings.")
    if payload.duration_minutes is not None and not 1 <= payload.duration_minutes <= 600:
        raise HTTPException(status_code=400, detail="Meeting duration must be between 1 and 600 minutes.")
    if payload.status is not None and payload.status not in {"scheduled", "cancelled"}:
        raise HTTPException(status_code=400, detail="Meeting status must be scheduled or cancelled.")

    for field in ("title", "agenda", "scheduled_at", "duration_minutes", "is_recurring", "recurrence_rule", "status"):
        value = getattr(payload, field)
        if value is not None:
            setattr(meeting, field, value)
    db.commit()
    db.refresh(meeting)
    get_rag_service().upsert_memory_item(
        source_id=str(meeting.id),
        source_type="meeting",
        title=meeting.title,
        text=f"{meeting.agenda}\n{meeting.summary}\n{meeting.raw_notes}\n{meeting.transcript}",
        manager_domain="operations",
        sensitivity="internal",
        department_id=meeting.department_id,
        extra_metadata={"organizer_id": meeting.organizer_id, "participants": meeting.participants_json},
    )
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="meeting_updated",
        resource_type="meeting",
        resource_id=str(meeting.id),
        details={"status": meeting.status},
    )
    users_by_id = {u.id: u for u in db.query(User).all()}
    return _meeting_to_dict(meeting, users_by_id)


@router.delete("/meetings/{meeting_id}")
def delete_meeting(
    meeting_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if not can_access_meeting(current_user, meeting):
        raise HTTPException(status_code=403, detail="You cannot access this meeting.")
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    if not caps.get("can_schedule_meetings", False):
        raise HTTPException(status_code=403, detail="Your role cannot delete meetings.")

    # Detach any tasks linked to this meeting before deleting
    db.query(Task).filter(Task.source_meeting_id == meeting.id).update({"source_meeting_id": None})
    title = meeting.title
    derived_cleanup = purge_derived_source_data(db, "meeting", meeting.id)
    db.delete(meeting)
    db.commit()

    get_rag_service().delete_source(source_type="meeting", source_id=str(meeting_id))
    record_audit_log(
        db,
        user_id=current_user.id,
        user_email=current_user.email,
        action="meeting_deleted",
        resource_type="meeting",
        resource_id=str(meeting_id),
        details={"title": title, **derived_cleanup},
    )
    return {"deleted": True, "id": meeting_id}


@router.delete("/meetings/{meeting_id}/notes")
def delete_meeting_notes(
    meeting_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Redact transcript and notes while retaining the meeting schedule and linked follow-up tasks."""
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if not can_access_meeting(current_user, meeting):
        raise HTTPException(status_code=403, detail="You cannot access this meeting.")
    caps = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"])
    if not caps.get("can_schedule_meetings", False):
        raise HTTPException(status_code=403, detail="Your role cannot redact meeting records.")

    meeting.raw_notes = ""
    meeting.transcript = ""
    meeting.summary = ""
    meeting.decisions_json = "[]"
    meeting.action_items_json = "[]"
    derived_cleanup = purge_derived_source_data(db, "meeting", meeting.id)
    db.commit()
    get_rag_service().upsert_memory_item(
        source_id=str(meeting.id), source_type="meeting", title=meeting.title,
        text=f"Platform: {meeting.platform}. Agenda: {meeting.agenda}",
        manager_domain="operations", sensitivity="internal", department_id=meeting.department_id,
        extra_metadata={"organizer_id": meeting.organizer_id, "participants": meeting.participants_json},
    )
    record_audit_log(
        db, user_id=current_user.id, user_email=current_user.email,
        action="meeting_notes_redacted", resource_type="meeting", resource_id=str(meeting.id),
        details={"transcript_and_notes_removed": True, **derived_cleanup},
    )
    db.commit()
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
    if not can_access_meeting(current_user, meeting):
        raise HTTPException(status_code=403, detail="You cannot access this meeting.")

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
        allowed_domains = ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"]).get("allowed_managers", [])
        for item in extracted["action_items"]:
            if item["manager_domain"] not in allowed_domains:
                continue
            assignee_id = current_user.id
            if item.get("suggested_assignee") and ROLE_CAPABILITIES.get(current_user.role, ROLE_CAPABILITIES["employee"]).get("can_assign_others", False):
                match_name = item["suggested_assignee"].lower()
                for u in users:
                    if match_name in u.full_name.lower() and (
                        current_user.role == "executive" or u.department_id == meeting.department_id
                    ):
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
                extra_metadata={"owner_id": t.owner_id, "created_by_id": t.created_by_id},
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
        extra_metadata={"organizer_id": meeting.organizer_id, "participants": meeting.participants_json},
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
    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
    if not meeting:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if not can_access_meeting(current_user, meeting):
        raise HTTPException(status_code=403, detail="You cannot access this meeting.")
    raw = await file.read()
    try:
        text, _ = extract_text_from_bytes(file.filename or "transcript.txt", raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return capture_meeting_notes(
        meeting_id=meeting_id,
        payload=MeetingNotesCaptureRequest(raw_notes="", transcript=text, auto_create_tasks=auto_create_tasks),
        current_user=current_user,
        db=db,
    )

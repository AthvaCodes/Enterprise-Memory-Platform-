"""Pydantic request and response schemas for MEMORY API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterUserRequest(BaseModel):
    email: str
    full_name: str = Field(min_length=2, max_length=140)
    password: str = Field(min_length=8, max_length=128)
    role: str = "employee"
    job_title: str = "Team Member"
    department_id: Optional[int] = None


class UpdateUserRoleRequest(BaseModel):
    role: str
    job_title: Optional[str] = None
    department_id: Optional[int] = None
    is_active: Optional[bool] = None


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    role_label: str
    hierarchy_level: int
    job_title: str
    clearance_level: int
    department_id: Optional[int] = None
    department_name: Optional[str] = None
    is_active: bool
    capabilities: Dict[str, Any]


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class AIQueryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    execute_actions: bool = True


class CitationItem(BaseModel):
    source_id: str
    source_type: str
    title: str
    manager_domain: str
    sensitivity: str
    score: float
    excerpt: str


class AIQueryResponse(BaseModel):
    query: str
    primary_manager: str
    primary_manager_label: str
    activated_managers: List[Dict[str, Any]]
    routing_reasoning: str
    response_markdown: str
    citations: List[CitationItem]
    actions_taken: List[Dict[str, Any]]
    execution_mode: str
    execution_ms: int


class TaskCreate(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    description: str = ""
    priority: str = "medium"
    status: str = "todo"
    due_date: Optional[datetime] = None
    is_recurring: bool = False
    recurrence_rule: str = ""
    dependencies: List[int] = Field(default_factory=list)
    manager_domain: str = "operations"
    owner_id: Optional[int] = None
    department_id: Optional[int] = None


class TaskUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    due_date: Optional[datetime] = None
    owner_id: Optional[int] = None
    dependencies: Optional[List[int]] = None
    is_recurring: Optional[bool] = None
    recurrence_rule: Optional[str] = None


class TaskCommentCreate(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class MeetingCreate(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    agenda: str = ""
    scheduled_at: Optional[datetime] = None
    duration_minutes: int = 30
    is_recurring: bool = False
    recurrence_rule: str = ""
    platform: str = "internal"
    external_meeting_url: str = ""
    participants: List[str] = Field(default_factory=list)
    department_id: Optional[int] = None


class MeetingUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=240)
    agenda: Optional[str] = None
    scheduled_at: Optional[datetime] = None
    duration_minutes: Optional[int] = None
    is_recurring: Optional[bool] = None
    recurrence_rule: Optional[str] = None
    status: Optional[str] = None


class MeetingNotesCaptureRequest(BaseModel):
    raw_notes: str = ""
    transcript: str = ""
    auto_create_tasks: bool = True


class DocumentDraftRequest(BaseModel):
    title: str = Field(min_length=2, max_length=240)
    prompt: str = Field(min_length=4, max_length=2000)
    category: str = "sop"
    manager_domain: str = "documentation"
    sensitivity: str = "internal"
    department_id: Optional[int] = None


class ReportGenerateRequest(BaseModel):
    report_type: Literal["daily", "weekly", "meeting", "task", "hr", "project", "management"] = "weekly"
    title: Optional[str] = None
    focus_topic: str = ""


class IntegrationConfigUpdate(BaseModel):
    status: str
    config: Dict[str, Any] = Field(default_factory=dict)

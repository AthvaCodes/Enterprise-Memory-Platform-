"""CrewAI 5-Manager Multi-Agent System & Single-Box Query Router for MEMORY."""

from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.config import DATA_DIR, get_settings
from app.core.security import ROLE_CAPABILITIES, can_access_document, can_access_meeting, can_access_task, record_audit_log
from app.models.db_models import Document, Meeting, QueryHistory, Task, User
from app.services.rag_service import get_rag_service

# Ensure CrewAI stores internal telemetry/credentials safely inside project data dir
_CREWAI_DATA = DATA_DIR / "crewai_appdata"
_CREWAI_DATA.mkdir(parents=True, exist_ok=True)
os.environ.setdefault("CREWAI_DISABLE_TELEMETRY", "true")
os.environ.setdefault("OTEL_SDK_DISABLED", "true")
os.environ.setdefault("CREWAI_STORAGE_DIR", str(_CREWAI_DATA))
if os.name == "nt":
    # On Windows sandboxes LOCALAPPDATA may not be writable; scope CrewAI appdata safely
    try:
        cred_dir = Path(os.environ.get("LOCALAPPDATA", "")) / "crewai" / "credentials"
        cred_dir.mkdir(parents=True, exist_ok=True)
        probe = cred_dir / ".write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except OSError:
        os.environ["LOCALAPPDATA"] = str(_CREWAI_DATA)

from crewai import Agent, Crew, LLM, Process, Task as CrewTask  # noqa: E402
from crewai.tools import BaseTool  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402


MANAGER_SPECS: Dict[str, Dict[str, Any]] = {
    "operations": {
        "key": "operations",
        "name": "Operations / Executive Manager",
        "short_name": "Operations Manager",
        "role": "Enterprise Operations & Executive Manager AI",
        "goal": (
            "Keep daily company operations running smoothly by tracking tasks, follow-ups, "
            "meetings, standups, schedules, weekly reports, and cross-team coordination."
        ),
        "backstory": (
            "You are the company's chief operations coordinator inside MEMORY. You synthesize "
            "pending tasks, meeting decisions, deadlines, and team updates into crisp executive action."
        ),
        "accent": "#4F46E5",
        "keywords": {
            "pending": 3.0,
            "week": 2.0,
            "today": 2.2,
            "daily": 2.4,
            "standup": 4.0,
            "schedule": 3.5,
            "meeting": 3.2,
            "decide": 3.0,
            "decision": 3.0,
            "report": 3.0,
            "weekly": 3.2,
            "task": 2.8,
            "tasks": 2.8,
            "overdue": 3.2,
            "follow": 2.5,
            "blocker": 3.0,
            "deadline": 2.5,
            "operations": 3.5,
            "summary": 1.8,
        },
    },
    "hr": {
        "key": "hr",
        "name": "HR Manager",
        "short_name": "HR Manager",
        "role": "Enterprise Human Resources Manager AI",
        "goal": (
            "Manage employee lifecycle workflows including onboarding, offboarding, employee documents, "
            "leave, attendance, HR policies, payroll records, and people reminders."
        ),
        "backstory": (
            "You are the dedicated HR Manager AI inside MEMORY. You protect employee privacy, track "
            "pending onboarding/employee documents, and execute compliant HR workflows."
        ),
        "accent": "#0D9488",
        "keywords": {
            "employee": 3.8,
            "employees": 3.8,
            "onboarding": 4.5,
            "offboarding": 4.5,
            "hr": 4.5,
            "leave": 3.8,
            "attendance": 3.8,
            "payroll": 4.0,
            "salary": 3.2,
            "hire": 3.5,
            "hiring": 3.5,
            "joining": 3.2,
            "verification": 2.8,
            "handbook": 2.6,
            "pto": 3.5,
            "benefits": 3.2,
        },
    },
    "documentation": {
        "key": "documentation",
        "name": "Documentation Manager",
        "short_name": "Documentation Manager",
        "role": "Enterprise Knowledge & Documentation Manager AI",
        "goal": (
            "Organize company SOPs, policies, templates, document drafts, summaries, "
            "version history, and scheduled document review reminders."
        ),
        "backstory": (
            "You are the Documentation Manager AI inside MEMORY. You turn scattered notes and policies "
            "into structured, searchable, versioned company documentation."
        ),
        "accent": "#0284C7",
        "keywords": {
            "sop": 4.5,
            "template": 4.0,
            "draft": 3.5,
            "create": 2.2,
            "document": 3.0,
            "documents": 2.8,
            "documentation": 4.2,
            "policy": 2.5,
            "manual": 3.5,
            "guide": 3.0,
            "wiki": 3.5,
            "review": 2.4,
            "version": 3.0,
            "summarize": 2.8,
        },
    },
    "technology": {
        "key": "technology",
        "name": "Technology Manager",
        "short_name": "Technology Manager",
        "role": "Enterprise Engineering & Technology Manager AI",
        "goal": (
            "Oversee technical documentation, software architecture records (ADRs), engineering projects, "
            "technical decisions, sprint updates, security posture, and release information."
        ),
        "backstory": (
            "You are the Technology Manager AI inside MEMORY. You maintain architectural clarity, "
            "track technical debt and deployments, and bridge engineering execution with company goals."
        ),
        "accent": "#7C3AED",
        "keywords": {
            "architecture": 4.5,
            "adr": 4.5,
            "technical": 3.8,
            "tech": 3.5,
            "api": 3.8,
            "backend": 3.8,
            "frontend": 3.8,
            "database": 3.5,
            "qdrant": 4.0,
            "fastapi": 4.0,
            "release": 3.6,
            "deployment": 3.8,
            "deploy": 3.5,
            "bug": 3.2,
            "engineering": 3.6,
            "security": 2.6,
            "integration": 3.2,
            "slack": 2.5,
            "teams": 2.2,
        },
    },
    "legal": {
        "key": "legal",
        "name": "Legal / Compliance Manager",
        "short_name": "Legal Manager",
        "role": "Enterprise Legal & Compliance Manager AI",
        "goal": (
            "Safeguard legal documents, agreements, vendor contracts, NDAs, renewal deadlines, "
            "regulatory compliance records, and contract review reminders."
        ),
        "backstory": (
            "You are the Legal & Compliance Manager AI inside MEMORY. You monitor contract renewals, "
            "NDAs, compliance obligations, and sensitive legal risks with precision."
        ),
        "accent": "#D97706",
        "keywords": {
            "legal": 4.5,
            "compliance": 4.5,
            "agreement": 4.2,
            "agreements": 4.2,
            "contract": 4.2,
            "contracts": 4.2,
            "nda": 4.8,
            "renewal": 4.2,
            "renewals": 4.2,
            "audit": 3.2,
            "gdpr": 4.0,
            "soc2": 4.0,
            "terms": 3.2,
            "attention": 2.6,
            "expiry": 3.8,
            "expiration": 3.8,
            "clause": 3.8,
        },
    },
}


class _MemorySearchInput(BaseModel):
    query: str = Field(..., description="Search query for company memory in Qdrant")


class QdrantMemorySearchTool(BaseTool):
    name: str = "search_company_memory"
    description: str = "Search RBAC-filtered company documents, meeting notes, and decisions stored in Qdrant."
    args_schema: type[BaseModel] = _MemorySearchInput
    user_role: str = "employee"
    user_clearance: int = 1
    user_department_id: Optional[int] = None
    user_id: Optional[int] = None
    user_name: Optional[str] = None
    manager_domains: Optional[List[str]] = None

    def _run(self, query: str) -> str:
        rag = get_rag_service()
        hits = rag.search_memory(
            query=query,
            user_role=self.user_role,
            user_clearance=self.user_clearance,
            user_department_id=self.user_department_id,
            user_id=self.user_id,
            user_name=self.user_name,
            manager_domains=self.manager_domains,
            limit=6,
        )
        if not hits:
            return "No accessible matching memory records found for your clearance level."
        return json.dumps(hits, indent=2)


def route_query_to_managers(query: str) -> Dict[str, Any]:
    """Single-box intelligent router activating the right AI manager(s) for any query."""
    tokens = re.findall(r"[a-z0-9]+", query.lower())
    scores: Dict[str, float] = {k: 0.0 for k in MANAGER_SPECS}
    matched_terms: Dict[str, List[str]] = {k: [] for k in MANAGER_SPECS}

    for key, spec in MANAGER_SPECS.items():
        kw_map = spec["keywords"]
        for tok in tokens:
            if tok in kw_map:
                scores[key] += kw_map[tok]
                if tok not in matched_terms[key]:
                    matched_terms[key].append(tok)

    # Multi-word phrase boosts matching V1 Product Brief examples
    lower_q = query.lower()
    if "employee" in lower_q and ("document" in lower_q or "onboarding" in lower_q):
        scores["hr"] += 5.0
        scores["documentation"] += 2.0
    if "agreement" in lower_q or "renewal" in lower_q or "nda" in lower_q:
        scores["legal"] += 5.0
    if "standup" in lower_q or "pending this week" in lower_q or "last meeting" in lower_q:
        scores["operations"] += 4.5
    if "weekly report" in lower_q or "daily update" in lower_q:
        scores["operations"] += 4.5
    if "architecture" in lower_q or "release" in lower_q or "api" in lower_q:
        scores["technology"] += 4.5
    if "sop" in lower_q or "template" in lower_q:
        scores["documentation"] += 4.0

    ranked = sorted(scores.items(), key=lambda item: item[1], reverse=True)
    primary_key, top_score = ranked[0]
    if top_score == 0.0:
        primary_key = "operations"

    activated: List[Dict[str, Any]] = []
    for key, score in ranked:
        if key == primary_key or (score >= 3.0 and score >= top_score * 0.55):
            activated.append(
                {
                    "key": key,
                    "name": MANAGER_SPECS[key]["name"],
                    "short_name": MANAGER_SPECS[key]["short_name"],
                    "accent": MANAGER_SPECS[key]["accent"],
                    "confidence": round(min(0.99, 0.55 + (score / 18.0)), 2) if score > 0 else 0.62,
                    "matched_signals": matched_terms[key],
                    "is_primary": key == primary_key,
                }
            )
        if len(activated) >= 3:
            break

    reasons = []
    for item in activated:
        sigs = ", ".join(item["matched_signals"]) if item["matched_signals"] else "general company coordination"
        reasons.append(f"{item['short_name']} ({sigs})")

    return {
        "primary_manager": primary_key,
        "activated_managers": activated,
        "routing_reasoning": "Activated via single-box intent routing: " + " + ".join(reasons),
    }


def build_crewai_agent(manager_key: str, user: User, llm: Optional[LLM] = None) -> Agent:
    """Instantiate an authentic CrewAI Agent for the requested managerial role."""
    spec = MANAGER_SPECS[manager_key]
    search_tool = QdrantMemorySearchTool(
        user_role=user.role,
        user_clearance=user.clearance_level,
        user_department_id=user.department_id,
        user_id=user.id,
        user_name=user.full_name,
        manager_domains=None if manager_key == "operations" else [manager_key, "documentation"],
    )
    kwargs: Dict[str, Any] = {
        "role": spec["role"],
        "goal": spec["goal"],
        "backstory": spec["backstory"],
        "tools": [search_tool],
        "verbose": False,
        "allow_delegation": False,
    }
    if llm is not None:
        kwargs["llm"] = llm
    return Agent(**kwargs)


def _resolve_crewai_llm() -> Optional[LLM]:
    settings = get_settings()
    provider = settings.effective_llm_provider
    if provider == "openai" and settings.OPENAI_API_KEY:
        return LLM(model=settings.OPENAI_MODEL, api_key=settings.OPENAI_API_KEY)
    if provider == "gemini" and settings.GEMINI_API_KEY:
        return LLM(model=settings.GEMINI_MODEL, api_key=settings.GEMINI_API_KEY)
    if provider == "ollama":
        return LLM(model=f"ollama/{settings.OLLAMA_MODEL}", base_url=settings.OLLAMA_BASE_URL)
    return None


def draft_document_content(*, title: str, prompt: str, manager_domain: str, user: User) -> Tuple[str, str]:
    """Draft against the caller's accessible company context, using the configured LLM when available."""
    rag = get_rag_service()
    context = rag.search_memory(
        query=prompt,
        user_role=user.role,
        user_clearance=user.clearance_level,
        user_department_id=user.department_id,
        user_id=user.id,
        user_name=user.full_name,
        manager_domains=None,
        limit=5,
    )
    provider = get_settings().effective_llm_provider
    llm = _resolve_crewai_llm()
    if llm is None:
        context_lines = [f"- **{item['title']}**: {item['excerpt']}" for item in context]
        context_section = "\n".join(context_lines) if context_lines else "No matching company context was found for this draft."
        content = (
            f"# {title.strip()}\n\n"
            f"## Draft brief\n{prompt.strip()}\n\n"
            "## Relevant company context\n"
            f"{context_section}\n\n"
            "## Items to complete before approval\n"
            "- Confirm the responsible owner and approver.\n"
            "- Add any required dates, systems, and department-specific steps.\n"
            "- Review this outline with the relevant team before adoption.\n"
        )
        return content, "local-outline"

    try:
        agent = build_crewai_agent(manager_domain, user=user, llm=llm)
        task = CrewTask(
            description=(
                f"Draft a useful, specific company document titled '{title.strip()}'.\n"
                f"Document brief:\n{prompt.strip()}\n\n"
                f"Accessible company context (use as factual sources only):\n{json.dumps(context, indent=2)}\n\n"
                "Produce a complete Markdown draft with a clear purpose, actionable sections, and owner/review guidance. "
                "Do not invent company policy or facts absent from the brief or sources; mark missing decisions as TBD."
            ),
            expected_output="A complete, factual Markdown document draft grounded in the provided company context.",
            agent=agent,
        )
        result = Crew(agents=[agent], tasks=[task], process=Process.sequential, verbose=False).kickoff()
        content = str(result).strip()
        if not content:
            raise RuntimeError("The configured AI provider returned an empty draft.")
        return content, f"crewai-{provider}"
    except Exception as exc:
        raise RuntimeError("The configured AI provider could not generate this draft.") from exc


IST = timezone(timedelta(hours=5, minutes=30))


def _parse_natural_datetime(text: str, default_days: int = 0, default_hour: int = 10) -> datetime:
    """Parse natural-language dates/times in IST (Asia/Kolkata, UTC+05:30)."""
    lower = text.lower()
    now_ist = datetime.now(IST)
    base = now_ist
    if "tomorrow" in lower:
        base = now_ist + timedelta(days=1)
    elif "next week" in lower:
        base = now_ist + timedelta(days=7)
    elif default_days > 0:
        base = now_ist + timedelta(days=default_days)

    time_match = re.search(r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", lower)
    if time_match:
        hour = int(time_match.group(1))
        minute = int(time_match.group(2) or 0)
        meridiem = time_match.group(3)
        if meridiem == "pm" and hour < 12:
            hour += 12
        elif meridiem == "am" and hour == 12:
            hour = 0
        return base.replace(hour=hour, minute=minute, second=0, microsecond=0).astimezone(timezone.utc)

    if "tomorrow" in lower or default_days > 0:
        return base.replace(hour=default_hour, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    return (now_ist + timedelta(hours=2)).replace(minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def _maybe_execute_authorized_action(
    db: Session,
    *,
    query: str,
    primary_manager: str,
    user: User,
    execute_actions: bool,
) -> List[Dict[str, Any]]:
    """Perform safe, RBAC-checked actions requested in natural language via the single search box."""
    if not execute_actions:
        return []

    lower = query.lower()
    caps = ROLE_CAPABILITIES.get(user.role, ROLE_CAPABILITIES["employee"])
    actions: List[Dict[str, Any]] = []
    rag = get_rag_service()

    # 1. Schedule a meeting / standup
    if any(verb in lower for verb in ("schedule", "book", "set up", "prepare")) and any(
        noun in lower for noun in ("standup", "meeting", "meet", "sync", "call")
    ):
        if not caps.get("can_schedule_meetings", False):
            actions.append(
                {
                    "type": "permission_denied",
                    "action": "schedule_meeting",
                    "detail": f"Role '{user.role}' cannot schedule company meetings (requires Team Lead or higher).",
                }
            )
        else:
            when = _parse_natural_datetime(query, default_days=0, default_hour=10)
            open_tasks = [
                task for task in db.query(Task)
                .filter(Task.status.in_(["todo", "in_progress", "blocked"]))
                .order_by(Task.priority.desc()).all()
                if can_access_task(user, task)
            ][:5]
            agenda_lines = ["1. Quick progress & blockers check"] + [
                f"{idx + 2}. Review [{t.priority.upper()}] {t.title}" for idx, t in enumerate(open_tasks)
            ]
            topic_match = re.search(r"\b(?:about|for|on)\s+([a-z0-9\s\-&]{3,50}?)(?:\s+(?:tomorrow|today|at|next)\b|$)", query, flags=re.IGNORECASE)
            if "standup" in lower:
                title = "Team Standup"
            elif topic_match:
                title = f"{topic_match.group(1).strip().title()} Meeting"
            else:
                title = "Operations Sync Meeting"
            meeting = Meeting(
                title=title,
                agenda="\n".join(agenda_lines),
                scheduled_at=when,
                duration_minutes=20 if "standup" in lower else 45,
                is_recurring="daily" in lower or "standup" in lower,
                recurrence_rule="FREQ=DAILY;BYDAY=MO,TU,WE,TH,FR" if "standup" in lower else "",
                status="scheduled",
                platform="internal",
                participants_json=json.dumps(["Operations Team", user.full_name]),
                organizer_id=user.id,
                department_id=user.department_id,
            )
            db.add(meeting)
            db.commit()
            db.refresh(meeting)
            rag.upsert_memory_item(
                source_id=str(meeting.id),
                source_type="meeting",
                title=meeting.title,
                text=f"Scheduled at {meeting.scheduled_at.isoformat()}\nAgenda:\n{meeting.agenda}",
                manager_domain="operations",
                sensitivity="internal",
                department_id=meeting.department_id,
                extra_metadata={"organizer_id": meeting.organizer_id, "participants": meeting.participants_json},
            )
            record_audit_log(
                db,
                user_id=user.id,
                user_email=user.email,
                action="ai_agent_schedule_meeting",
                resource_type="meeting",
                resource_id=str(meeting.id),
                details={"manager": primary_manager, "title": meeting.title},
            )
            local_when = meeting.scheduled_at.astimezone(IST).strftime("%b %d at %I:%M %p IST")
            actions.append(
                {
                    "type": "meeting_scheduled",
                    "meeting_id": meeting.id,
                    "title": meeting.title,
                    "scheduled_at": meeting.scheduled_at.isoformat(),
                    "detail": f"Scheduled '{meeting.title}' for {local_when}.",
                }
            )

    # 2. Create a document (e.g. "Create the employee onboarding document")
    elif any(verb in lower for verb in ("create", "draft", "generate")) and any(
        noun in lower for noun in ("document", "onboarding", "sop", "template", "checklist")
    ):
        domain = "hr" if "onboarding" in lower or "employee" in lower else "documentation"
        if domain not in caps.get("allowed_managers", []):
            return [{"type": "permission_denied", "action": "create_document", "detail": "Your role cannot create documents for this manager domain."}]
        title = "Employee Onboarding Document" if "onboarding" in lower else "Company SOP Draft"
        content = (
            f"# {title}\n"
            f"Prepared by {MANAGER_SPECS[domain]['name']} for {user.full_name}\n\n"
            "## Phase 1: Day 1 Access & Identity\n"
            "- Provision corporate email, SSO, and MEMORY hierarchy role (`employee` clearance).\n"
            "- Issue workstation and review Information Security & Acceptable Use Policy.\n\n"
            "## Phase 2: Mandatory HR & Legal Documents\n"
            "- Signed Employment Agreement & Mutual NDA (Legal / Compliance).\n"
            "- Government ID, Tax & Payroll Bank Verification (HR Manager).\n\n"
            "## Phase 3: Team & Technical Ramp-Up\n"
            "- Assign onboarding buddy and schedule Day-3 Operations check-in.\n"
            "- Review Architecture Overview and Department SOPs inside MEMORY.\n"
        )
        doc = Document(
            title=title,
            filename=f"{title.lower().replace(' ', '_')}.md",
            file_type="md",
            file_size=len(content.encode("utf-8")),
            category="hr" if domain == "hr" else "sop",
            manager_domain=domain,
            department_id=user.department_id,
            sensitivity="internal",
            version=1,
            summary=f"AI-generated {title} covering Day 1 access, HR/legal docs, and ramp-up.",
            content_text=content,
            review_due_date=datetime.now(timezone.utc) + timedelta(days=90),
            uploaded_by_id=user.id,
        )
        db.add(doc)
        db.commit()
        db.refresh(doc)
        rag.upsert_memory_item(
            source_id=str(doc.id),
            source_type="document",
            title=doc.title,
            text=doc.content_text,
            manager_domain=doc.manager_domain,
            sensitivity=doc.sensitivity,
            department_id=doc.department_id,
        )
        record_audit_log(
            db,
            user_id=user.id,
            user_email=user.email,
            action="ai_agent_create_document",
            resource_type="document",
            resource_id=str(doc.id),
            details={"manager": domain, "title": doc.title},
        )
        actions.append(
            {
                "type": "document_created",
                "document_id": doc.id,
                "title": doc.title,
                "detail": f"Created & indexed '{doc.title}' in Company Memory.",
            }
        )

    # 3. Schedule / Create task ("schedule task ...", "create task ...", "assign task ...", "remind me to ...")
    elif re.search(r"\b(schedule|create|add|new|assign)\s+(?:a\s+)?task\b", lower) or re.search(r"\bremind\s+me\s+to\b", lower):
        if not caps.get("can_create_tasks", False):
            return [{"type": "permission_denied", "action": "create_task", "detail": "Your role cannot create tasks."}]
        if primary_manager not in caps.get("allowed_managers", []):
            return [{"type": "permission_denied", "action": "create_task", "detail": "Your role cannot create tasks for this manager domain."}]
        clean_title = re.sub(
            r"^(?:schedule|create|add|new|assign)\s+(?:a\s+)?task\s*(?:(?:to|for|about|called|named)\s+)?|^remind\s+me\s+to\s+",
            "",
            query,
            flags=re.IGNORECASE,
        ).strip(" \t:-")
        if clean_title:
            due_dt = _parse_natural_datetime(query, default_days=2, default_hour=17)
            task = Task(
                title=clean_title[:200],
                description=f"Scheduled via MEMORY Assistant by {user.full_name}.",
                status="todo",
                priority="high" if "urgent" in lower or "high" in lower else "medium",
                due_date=due_dt,
                manager_domain=primary_manager,
                owner_id=user.id,
                created_by_id=user.id,
                department_id=user.department_id,
            )
            db.add(task)
            db.commit()
            db.refresh(task)
            rag.upsert_memory_item(
                source_id=str(task.id),
                source_type="task",
                title=task.title,
                text=f"Task status: {task.status}, priority: {task.priority}. {task.description}",
                manager_domain=task.manager_domain,
                sensitivity="internal",
                department_id=task.department_id,
                extra_metadata={"owner_id": task.owner_id, "created_by_id": task.created_by_id},
            )
            actions.append(
                {
                    "type": "task_created",
                    "task_id": task.id,
                    "title": task.title,
                    "detail": f"Created task #{task.id}: '{task.title}'.",
                }
            )

    return actions


def _friendly_status(status: str) -> str:
    return {
        "todo": "Pending",
        "in_progress": "Almost Done",
        "blocked": "Needs Attention",
        "done": "Done",
    }.get(status, status.replace("_", " ").title())


def _build_local_rag_synthesis(
    db: Session,
    *,
    query: str,
    user: User,
    primary_manager: str,
    activated_managers: List[Dict[str, Any]],
    citations: List[Dict[str, Any]],
    actions_taken: List[Dict[str, Any]],
) -> str:
    """Synthesize a clean, user-friendly response from company memory without exposing internal agents or scores."""
    lower = query.lower()
    sections: List[str] = []

    if actions_taken:
        action_lines = [f"- {a['detail']}" for a in actions_taken if a.get("detail")]
        if action_lines:
            sections.append("## Completed\n" + "\n".join(action_lines))

    added_titles = set()

    # Live tasks & follow-ups
    if primary_manager == "operations" or any(k in lower for k in ("pending", "task", "week", "report", "standup", "meeting", "decide", "overdue")):
        pending_tasks = [
            t for t in (
            db.query(Task)
            .filter(Task.status.in_(["todo", "in_progress", "blocked"]))
            .order_by(Task.due_date.asc().nullslast())
            .all()
            ) if can_access_task(user, t)
        ][:6]
        recent_meetings = [
            m for m in db.query(Meeting).order_by(Meeting.scheduled_at.desc()).all()
            if can_access_meeting(user, m)
        ][:3]

        if pending_tasks and any(k in lower for k in ("pending", "task", "week", "report", "standup", "overdue")):
            lines = []
            for t in pending_tasks:
                due_str = f" — due {t.due_date.strftime('%b %d')}" if t.due_date else ""
                priority = (t.priority or "medium").lower()
                urgency = "URGENT · " if priority == "urgent" else "CRITICAL · " if priority == "critical" else ""
                if not urgency and t.due_date and t.status != "done":
                    due = t.due_date.replace(tzinfo=timezone.utc) if t.due_date.tzinfo is None else t.due_date.astimezone(timezone.utc)
                    if due < datetime.now(timezone.utc):
                        urgency = "OVERDUE · "
                lines.append(f"- **{urgency}{t.title}** ({_friendly_status(t.status)}{due_str})")
                added_titles.add(t.title)
            sections.append("#### Pending & Active Tasks\n" + "\n".join(lines))

        if recent_meetings and any(k in lower for k in ("meeting", "decide", "decision", "last", "report", "standup")):
            m_lines = []
            for m in recent_meetings:
                decs = json.loads(m.decisions_json or "[]")
                dec_text = f" Key decision: {decs[0]}" if decs else ""
                m_lines.append(f"- **{m.title}** — {m.summary or m.agenda[:120]}{dec_text}")
                added_titles.add(m.title)
            sections.append("#### Recent Meetings & Decisions\n" + "\n".join(m_lines))

    # Documents & agreements
    if primary_manager in {"hr", "legal", "documentation"} or any(k in lower for k in ("document", "agreement", "attention", "pending", "onboarding", "renewal", "policy", "sop", "architecture")):
        all_docs = db.query(Document).order_by(Document.updated_at.desc()).all()
        visible_docs = [d for d in all_docs if can_access_document(user, d)]
        domain_docs = [d for d in visible_docs if d.manager_domain == primary_manager] or visible_docs[:4]
        if domain_docs:
            doc_lines = []
            for d in domain_docs[:4]:
                rev = f" (Review by {d.review_due_date.strftime('%b %d, %Y')})" if d.review_due_date else ""
                doc_lines.append(f"- **{d.title}** — {d.summary}{rev}")
                added_titles.add(d.title)
            sections.append("#### Relevant Documents & Notes\n" + "\n".join(doc_lines))

    # Weave in any additional retrieved knowledge cleanly without raw scores or RAG jargon
    extra_insights = []
    for c in citations:
        if c["title"] not in added_titles:
            snippet = c["excerpt"].replace(c["title"], "").strip()
            if len(snippet) > 220:
                snippet = snippet[:217].rstrip() + "..."
            extra_insights.append(f"- **{c['title']}**: {snippet}")
            added_titles.add(c["title"])
        if len(extra_insights) >= 3:
            break

    if extra_insights:
        sections.append("#### Helpful Context\n" + "\n".join(extra_insights))
    if not sections:
        sections.append("No matching tasks, meetings, or documents were found in the records available to you.")

    return "\n\n".join(sections)


def execute_single_box_query(
    db: Session,
    *,
    query: str,
    user: User,
    execute_actions: bool = True,
) -> Dict[str, Any]:
    """Route a single-box query to specialized CrewAI manager agent(s) with Qdrant RAG."""
    start = time.perf_counter()
    routing = route_query_to_managers(query)
    requested_primary = routing["primary_manager"]
    caps = ROLE_CAPABILITIES.get(user.role, ROLE_CAPABILITIES["employee"])
    allowed_managers = set(caps.get("allowed_managers", []))
    activated = [m for m in routing["activated_managers"] if m["key"] in allowed_managers]
    if not activated:
        fallback = next((key for key in ("operations", "documentation", "technology", "hr", "legal") if key in allowed_managers), "operations")
        activated = [{
            "key": fallback,
            "name": MANAGER_SPECS[fallback]["name"],
            "short_name": MANAGER_SPECS[fallback]["short_name"],
            "accent": MANAGER_SPECS[fallback]["accent"],
            "confidence": 0.55,
            "matched_signals": [],
            "is_primary": True,
        }]
    primary_key = next((m["key"] for m in activated if m["key"] == routing["primary_manager"]), activated[0]["key"])
    for manager in activated:
        manager["is_primary"] = manager["key"] == primary_key
    routing["primary_manager"] = primary_key
    routing["activated_managers"] = activated

    rag = get_rag_service()
    # Query Qdrant scoped strictly to user's clearance and department
    citations = rag.search_memory(
        query=query,
        user_role=user.role,
        user_clearance=user.clearance_level,
        user_department_id=user.department_id,
        user_id=user.id,
        user_name=user.full_name,
        manager_domains=None,
        limit=6,
    )

    actions_taken = _maybe_execute_authorized_action(
        db,
        query=query,
        primary_manager=requested_primary,
        user=user,
        execute_actions=execute_actions,
    )

    llm = _resolve_crewai_llm()
    # Local mode uses the deterministic RAG synthesis below and must not trigger
    # CrewAI's implicit OpenAI default when no provider is configured.
    crew_agents = [build_crewai_agent(m["key"], user=user, llm=llm) for m in activated] if llm is not None else []
    execution_mode = "crewai-local-rag"
    response_markdown = ""

    if llm is not None:
        try:
            context_blob = json.dumps(
                {
                    "user": {"name": user.full_name, "role": user.role, "clearance": user.clearance_level},
                    "citations": citations,
                    "actions_taken": actions_taken,
                },
                indent=2,
            )
            primary_agent = crew_agents[0]
            crew_task = CrewTask(
                description=(
                    f"User ({user.full_name}) asked:\n"
                    f"'{query}'\n\n"
                    f"Ground your answer ONLY in this internal company context:\n{context_blob}\n\n"
                    "Answer the user's actual question directly in concise, natural Markdown; skip greetings, filler, and generic claims. "
                    "Use only facts supported by the supplied context or actions. If evidence is missing, say what is unknown instead of guessing. "
                    "Use a short heading and bullets when they improve scanning, and tables only for direct comparisons. "
                    "Mark genuinely urgent, critical, or overdue items with those exact words. Include a Mermaid flowchart only when a process or dependency is hard to explain in prose. "
                    "Do NOT mention internal AI agent names, Qdrant, RAG, vector scores, or technical clearance jargon."
                ),
                expected_output="A direct, factual Markdown answer with useful structure and no filler or unsupported claims.",
                agent=primary_agent,
            )
            crew = Crew(agents=crew_agents, tasks=[crew_task], process=Process.sequential, verbose=False)
            result = crew.kickoff()
            response_markdown = str(result).strip()
            execution_mode = f"crewai-{get_settings().effective_llm_provider}"
        except Exception:
            # Graceful resilience fallback if external API quota/network fails
            response_markdown = ""

    if not response_markdown:
        response_markdown = _build_local_rag_synthesis(
            db,
            query=query,
            user=user,
            primary_manager=primary_key,
            activated_managers=activated,
            citations=citations,
            actions_taken=actions_taken,
        )

    elapsed_ms = int((time.perf_counter() - start) * 1000)

    history = QueryHistory(
        user_id=user.id,
        query_text=query,
        primary_manager=primary_key,
        routed_managers_json=json.dumps(activated),
        response_markdown=response_markdown,
        citations_json=json.dumps(citations),
        actions_taken_json=json.dumps(actions_taken),
        execution_mode=execution_mode,
        execution_ms=elapsed_ms,
    )
    db.add(history)
    db.commit()

    record_audit_log(
        db,
        user_id=user.id,
        user_email=user.email,
        action="ai_single_box_query",
        resource_type="ai_manager",
        resource_id=primary_key,
        details={"query_preview": query[:120], "mode": execution_mode, "citations": len(citations)},
    )

    return {
        "query": query,
        "primary_manager": primary_key,
        "primary_manager_label": MANAGER_SPECS[primary_key]["name"],
        "activated_managers": activated,
        "routing_reasoning": routing["routing_reasoning"],
        "response_markdown": response_markdown,
        "citations": citations,
        "actions_taken": actions_taken,
        "execution_mode": execution_mode,
        "execution_ms": elapsed_ms,
    }

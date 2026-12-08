"""Initial company seed data so MEMORY launches ready for live multi-role demonstration."""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import ROLE_CAPABILITIES, hash_password
from app.models.db_models import (
    Department,
    Document,
    IntegrationConnection,
    Meeting,
    Report,
    Task,
    User,
)
from app.services.rag_service import get_rag_service, index_employee, index_report


def seed_initial_company_data(db: Session) -> None:
    """Populate realistic V1 company data if database is empty, and ensure Qdrant index is warm."""
    if db.query(User).count() > 0:
        # Refresh operational payload metadata so existing installations receive the
        # same task/meeting access filtering as newly indexed records.
        rag = get_rag_service()
        for task in db.query(Task).all():
            rag.upsert_memory_item(
                source_id=str(task.id),
                source_type="task",
                title=task.title,
                text=f"Status: {task.status}, Priority: {task.priority}. {task.description}",
                manager_domain=task.manager_domain,
                sensitivity="internal",
                department_id=task.department_id,
                extra_metadata={"owner_id": task.owner_id, "created_by_id": task.created_by_id},
            )
        for meeting in db.query(Meeting).all():
            rag.upsert_memory_item(
                source_id=str(meeting.id),
                source_type="meeting",
                title=meeting.title,
                text=f"{meeting.agenda}\n{meeting.summary}\n{meeting.raw_notes}\n{meeting.transcript}",
                manager_domain="operations",
                sensitivity="internal",
                department_id=meeting.department_id,
                extra_metadata={"organizer_id": meeting.organizer_id, "participants": meeting.participants_json},
            )
        for document in db.query(Document).all():
            rag.upsert_memory_item(
                source_id=str(document.id),
                source_type="document",
                title=document.title,
                text=document.content_text,
                manager_domain=document.manager_domain,
                sensitivity=document.sensitivity,
                department_id=document.department_id,
                extra_metadata={"category": document.category, "version": document.version},
            )
        for user in db.query(User).filter(User.is_active.is_(True)).all():
            index_employee(user)
        for report in db.query(Report).all():
            index_report(report)
        return

    now = datetime.now(timezone.utc)

    # 1. Departments
    depts = {
        "exec": Department(name="Executive & Operations", slug="operations", description="Company leadership & daily ops"),
        "eng": Department(name="Engineering & Technology", slug="technology", description="Product architecture, backend & AI"),
        "hr": Department(name="People & HR", slug="hr", description="Talent, onboarding, leave & payroll"),
        "legal": Department(name="Legal & Compliance", slug="legal", description="Contracts, NDAs & regulatory compliance"),
    }
    db.add_all(depts.values())
    db.commit()
    for d in depts.values():
        db.refresh(d)

    # 2. Hierarchical Company Users (default demo password: Memory@2026!)
    demo_pw = hash_password(get_settings().DEMO_PASSWORD)
    users = {
        "ceo": User(
            email="ceo@memory.ai",
            full_name="Aarav Mehta",
            hashed_password=demo_pw,
            role="executive",
            job_title="Chief Executive Officer",
            clearance_level=ROLE_CAPABILITIES["executive"]["max_clearance"],
            department_id=depts["exec"].id,
        ),
        "hr": User(
            email="hr@memory.ai",
            full_name="Priya Nair",
            hashed_password=demo_pw,
            role="hr_admin",
            job_title="Head of People & Compliance",
            clearance_level=ROLE_CAPABILITIES["hr_admin"]["max_clearance"],
            department_id=depts["hr"].id,
        ),
        "mgr": User(
            email="tech.manager@memory.ai",
            full_name="Rohan Kulkarni",
            hashed_password=demo_pw,
            role="dept_manager",
            job_title="Engineering Manager",
            clearance_level=ROLE_CAPABILITIES["dept_manager"]["max_clearance"],
            department_id=depts["eng"].id,
        ),
        "lead": User(
            email="lead@memory.ai",
            full_name="Sneha Verma",
            hashed_password=demo_pw,
            role="team_lead",
            job_title="Platform Team Lead",
            clearance_level=ROLE_CAPABILITIES["team_lead"]["max_clearance"],
            department_id=depts["eng"].id,
        ),
        "emp": User(
            email="employee@memory.ai",
            full_name="Kabir Sharma",
            hashed_password=demo_pw,
            role="employee",
            job_title="Software Engineer",
            clearance_level=ROLE_CAPABILITIES["employee"]["max_clearance"],
            department_id=depts["eng"].id,
        ),
    }
    db.add_all(users.values())
    db.commit()
    for u in users.values():
        db.refresh(u)

    rag = get_rag_service()

    # 3. Sample Meetings (including decisions & action items)
    m1 = Meeting(
        title="Weekly Product & Architecture Standup",
        agenda="1. Review Qdrant RAG pipeline\n2. Finalize RBAC hierarchy clearances\n3. Plan V2 MS Teams & Slack webhooks",
        scheduled_at=now - timedelta(days=1),
        duration_minutes=30,
        is_recurring=True,
        recurrence_rule="FREQ=WEEKLY;BYDAY=MO",
        status="completed",
        platform="google_meet",
        external_meeting_url="https://meet.google.com/abc-defg-hij",
        participants_json=json.dumps(["Aarav Mehta", "Rohan Kulkarni", "Sneha Verma", "Kabir Sharma"]),
        raw_notes=(
            "Discussed Qdrant vector isolation for department documents.\n"
            "Decision: We agreed to enforce clearance_level filtering directly inside Qdrant search queries.\n"
            "Action: @Rohan Kulkarni to finalize SOC2 access audit checklist by Friday.\n"
            "Action: @Kabir Sharma to complete FastAPI rate-limiter integration tests by tomorrow."
        ),
        summary="Reviewed Qdrant RBAC filtering and V2 external integration adapters. Recorded 1 architectural decision and 2 action items.",
        decisions_json=json.dumps(["Enforce clearance_level filtering directly inside Qdrant search queries."]),
        action_items_json=json.dumps([
            {"title": "Finalize SOC2 access audit checklist", "priority": "high", "manager_domain": "legal"},
            {"title": "Complete FastAPI rate-limiter integration tests", "priority": "high", "manager_domain": "technology"},
        ]),
        organizer_id=users["mgr"].id,
        department_id=depts["eng"].id,
    )
    m2 = Meeting(
        title="Tomorrow's Operations & HR Sync",
        agenda="1. Review pending employee onboarding docs\n2. Upcoming vendor NDA renewals",
        scheduled_at=now + timedelta(days=1),
        duration_minutes=25,
        is_recurring=False,
        status="scheduled",
        platform="ms_teams",
        external_meeting_url="https://teams.microsoft.com/l/meetup-join/sync-ops",
        participants_json=json.dumps(["Aarav Mehta", "Priya Nair"]),
        organizer_id=users["ceo"].id,
        department_id=depts["exec"].id,
    )
    db.add_all([m1, m2])
    db.commit()
    db.refresh(m1)
    db.refresh(m2)

    for m in (m1, m2):
        rag.upsert_memory_item(
            source_id=str(m.id),
            source_type="meeting",
            title=m.title,
            text=f"{m.agenda}\n{m.summary}\n{m.raw_notes}",
            manager_domain="operations",
            sensitivity="internal",
            department_id=m.department_id,
            extra_metadata={"organizer_id": m.organizer_id, "participants": m.participants_json},
        )

    # 4. Tasks across domains
    tasks = [
        Task(
            title="Collect pending PAN & signed NDA for 2 new engineering hires",
            description="Employee onboarding documents pending verification before payroll run.",
            status="in_progress",
            priority="high",
            due_date=now + timedelta(days=2),
            manager_domain="hr",
            owner_id=users["hr"].id,
            created_by_id=users["ceo"].id,
            department_id=depts["hr"].id,
        ),
        Task(
            title="Renew Cloud Infrastructure Master Service Agreement (MSA) & Mutual NDA",
            description="Current vendor agreement expires in 10 days; Legal review required.",
            status="todo",
            priority="urgent",
            due_date=now + timedelta(days=3),
            manager_domain="legal",
            owner_id=users["hr"].id,
            created_by_id=users["ceo"].id,
            department_id=depts["legal"].id,
        ),
        Task(
            title="Finalize SOC2 access audit checklist",
            description="Auto-created from Weekly Product & Architecture Standup.",
            status="todo",
            priority="high",
            due_date=now + timedelta(days=4),
            manager_domain="legal",
            owner_id=users["mgr"].id,
            created_by_id=users["mgr"].id,
            department_id=depts["eng"].id,
            source_meeting_id=m1.id,
        ),
        Task(
            title="Complete FastAPI rate-limiter integration tests",
            description="Verify sliding-window protection on /ai/query and /auth/login.",
            status="in_progress",
            priority="high",
            due_date=now + timedelta(days=1),
            manager_domain="technology",
            owner_id=users["emp"].id,
            created_by_id=users["lead"].id,
            department_id=depts["eng"].id,
            source_meeting_id=m1.id,
        ),
        Task(
            title="Publish Q4 Engineering SOP & Incident Response Playbook",
            description="Needs final formatting and version 2 tag.",
            status="blocked",
            priority="medium",
            due_date=now - timedelta(days=1),
            manager_domain="documentation",
            owner_id=users["lead"].id,
            created_by_id=users["mgr"].id,
            department_id=depts["eng"].id,
        ),
    ]
    db.add_all(tasks)
    db.commit()
    for t in tasks:
        db.refresh(t)
        rag.upsert_memory_item(
            source_id=str(t.id),
            source_type="task",
            title=t.title,
            text=f"Status: {t.status}, Priority: {t.priority}. {t.description}",
            manager_domain=t.manager_domain,
            sensitivity="internal",
            department_id=t.department_id,
            extra_metadata={"owner_id": t.owner_id, "created_by_id": t.created_by_id},
        )

    # 5. Multi-sensitivity Documents across all 5 AI Manager domains
    docs = [
        Document(
            title="Employee Onboarding & Leave Policy Handbook",
            filename="employee_onboarding_handbook.md",
            file_type="md",
            file_size=1420,
            category="hr",
            manager_domain="hr",
            department_id=depts["hr"].id,
            sensitivity="internal",
            version=2,
            summary="Standard onboarding checklist, mandatory identity/tax forms, 24-day annual leave policy, and attendance rules.",
            content_text=(
                "Every new joiner must submit government ID, tax declaration, bank details, and signed NDA within 5 business days. "
                "Currently pending onboarding verification: Kabir Sharma (Bank Mandate) and Ananya Rao (Signed NDA). "
                "Annual leave entitlement is 24 paid days plus 10 public holidays."
            ),
            review_due_date=now + timedelta(days=45),
            uploaded_by_id=users["hr"].id,
        ),
        Document(
            title="MEMORY Platform System Architecture Record (ADR-001)",
            filename="adr_001_memory_architecture.md",
            file_type="md",
            file_size=1680,
            category="architecture",
            manager_domain="technology",
            department_id=depts["eng"].id,
            sensitivity="department",
            version=1,
            summary="Backend FastAPI + CrewAI 5-manager routing + Qdrant vector store with RBAC payload filtering.",
            content_text=(
                "Architecture Decision Record ADR-001: MEMORY uses FastAPI for REST APIs, SQLAlchemy for relational operational records, "
                "Qdrant for 384-dim dense vector retrieval, and CrewAI for orchestrating 5 specialized AI Manager agents. "
                "Every Qdrant query enforces clearance_required <= user.clearance_level to prevent cross-tier data leakage."
            ),
            review_due_date=now + timedelta(days=60),
            uploaded_by_id=users["mgr"].id,
        ),
        Document(
            title="Document Control & SOP Writing Standard",
            filename="sop_writing_standard.md",
            file_type="md",
            file_size=980,
            category="sop",
            manager_domain="documentation",
            department_id=depts["exec"].id,
            sensitivity="public",
            version=3,
            summary="Company-wide template and versioning rules for SOPs, meeting summaries, and 90-day review cycles.",
            content_text=(
                "All company SOPs follow v1, v2, v3 semantic versioning with a mandatory owner, sensitivity tag, "
                "and 90-day review reminder date stored in MEMORY."
            ),
            review_due_date=now + timedelta(days=12),
            uploaded_by_id=users["lead"].id,
        ),
        Document(
            title="Confidential Vendor MSA & Acme Cloud NDA Renewal",
            filename="acme_cloud_nda_renewal.md",
            file_type="md",
            file_size=1350,
            category="legal",
            manager_domain="legal",
            department_id=depts["legal"].id,
            sensitivity="confidential",
            version=1,
            summary="Acme Cloud MSA ($48k/yr) and Mutual NDA expire in 10 days; auto-renewal clause requires 7-day notice.",
            content_text=(
                "CONFIDENTIAL LEGAL RECORD: Acme Cloud Infrastructure Master Service Agreement and Mutual NDA #LGL-2026-09 "
                "are up for renewal in 10 days. Auto-renewal triggers unless Legal/Executive submits written modification 7 days prior. "
                "Data Processing Addendum (DPA) requires SOC2 Type II verification."
            ),
            review_due_date=now + timedelta(days=7),
            uploaded_by_id=users["hr"].id,
        ),
        Document(
            title="Restricted Executive Board Strategy & Compensation Memo",
            filename="board_q4_restricted_memo.md",
            file_type="md",
            file_size=1100,
            category="report",
            manager_domain="operations",
            department_id=depts["exec"].id,
            sensitivity="restricted",
            version=1,
            summary="C-Suite Q4 hiring budget, executive compensation bands, and Series A expansion runway.",
            content_text=(
                "RESTRICTED EXECUTIVE ONLY: Q4 operating runway is 22 months. Approved headcount budget for Q1 adds 4 engineers "
                "and 1 legal compliance counsel. Confidential M&A partnership evaluation underway with Vertex Labs."
            ),
            review_due_date=now + timedelta(days=30),
            uploaded_by_id=users["ceo"].id,
        ),
    ]
    db.add_all(docs)
    db.commit()
    for d in docs:
        db.refresh(d)
        rag.upsert_memory_item(
            source_id=str(d.id),
            source_type="document",
            title=d.title,
            text=d.content_text,
            manager_domain=d.manager_domain,
            sensitivity=d.sensitivity,
            department_id=d.department_id,
            extra_metadata={"category": d.category, "version": d.version},
        )

    # 6. Initial Executive Report
    rep = Report(
        title="Weekly Operations Snapshot — Baseline",
        report_type="weekly",
        manager_domain="operations",
        content_markdown=(
            "# Weekly Operations Snapshot\n"
            "- **Active Tasks:** 5 tracked across HR, Legal, Technology & Documentation.\n"
            "- **Key Alert:** Acme Cloud NDA & MSA renewal requires Legal attention within 7 days.\n"
            "- **Architecture:** Qdrant vector store & CrewAI 5-Manager routing operational."
        ),
        generated_by_agent="Operations / Executive Manager",
        created_by_id=users["ceo"].id,
    )
    db.add(rep)

    # 7. Scalable External Integrations Registry (V2-ready)
    integrations = [
        IntegrationConnection(
            provider="microsoft_meet",
            display_name="Microsoft Teams & Meet",
            category="conferencing",
            status="ready_for_oauth",
            webhook_url="/api/v1/integrations/webhooks/microsoft_meet",
            capabilities_json=json.dumps(["OnlineMeetings Graph API", "VTT Transcript Ingest", "Outlook Calendar Sync"]),
            config_json=json.dumps({"tenant_id": "", "client_id": "", "auto_extract_tasks": True}),
        ),
        IntegrationConnection(
            provider="google_meet",
            display_name="Google Meet & Calendar",
            category="conferencing",
            status="ready_for_oauth",
            webhook_url="/api/v1/integrations/webhooks/google_meet",
            capabilities_json=json.dumps(["Calendar Event Sync", "Meet Link Creation", "Transcript Webhook"]),
            config_json=json.dumps({"workspace_domain": "memory.ai", "auto_extract_tasks": True}),
        ),
        IntegrationConnection(
            provider="slack",
            display_name="Slack Workspace",
            category="messaging",
            status="ready_for_oauth",
            webhook_url="/api/v1/integrations/webhooks/slack",
            capabilities_json=json.dumps(["/memory Slash Command", "Channel Thread Capture", "Standup Digests"]),
            config_json=json.dumps({"bot_channel": "#ops-standup", "digest_enabled": True}),
        ),
        IntegrationConnection(
            provider="gmail",
            display_name="Gmail / Microsoft 365 Mail",
            category="email",
            status="ready_for_oauth",
            webhook_url="/api/v1/integrations/webhooks/gmail",
            capabilities_json=json.dumps(["Thread Ingestion", "Follow-up Reminders"]),
            config_json=json.dumps({}),
        ),
        IntegrationConnection(
            provider="google_drive",
            display_name="Google Drive & Docs",
            category="storage",
            status="ready_for_oauth",
            webhook_url="/api/v1/integrations/webhooks/google_drive",
            capabilities_json=json.dumps(["Folder Sync", "Permission Mirroring"]),
            config_json=json.dumps({}),
        ),
        IntegrationConnection(
            provider="github",
            display_name="GitHub Engineering",
            category="engineering",
            status="ready_for_oauth",
            webhook_url="/api/v1/integrations/webhooks/github",
            capabilities_json=json.dumps(["ADR Sync", "Release Notes Ingest"]),
            config_json=json.dumps({}),
        ),
    ]
    db.add_all(integrations)
    db.commit()
    for user in users.values():
        index_employee(user)
    index_report(rep)

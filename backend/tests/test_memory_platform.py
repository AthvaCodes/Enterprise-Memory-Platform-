"""End-to-end integration tests for MEMORY FastAPI + CrewAI + Qdrant + RBAC."""

from __future__ import annotations

import os
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

# Configure isolated temp DB & Qdrant directory before importing app
_TMP_DIR = Path(tempfile.mkdtemp(prefix="memory_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP_DIR / 'test_memory.db').as_posix()}"
os.environ["QDRANT_MODE"] = "memory"
os.environ["UPLOAD_DIR"] = str(_TMP_DIR / "uploads")
os.environ["MEMORY_SECRET_KEY"] = "test-only-super-secret-key-at-least-32-chars"
os.environ["LLM_PROVIDER"] = "local"
os.environ["OPENAI_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""

from app.main import app  # noqa: E402
from app.services import rag_service  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _login(client: TestClient, email: str, password: str = "Memory@2026!") -> dict:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def test_health_and_security_headers(client: TestClient):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "healthy"
    assert res.headers.get("X-Content-Type-Options") == "nosniff"
    assert res.headers.get("X-Frame-Options") == "DENY"


def test_invalid_login_rejected(client: TestClient):
    res = client.post("/api/v1/auth/login", json={"email": "ceo@memory.ai", "password": "wrong"})
    assert res.status_code == 401


def test_crewai_single_box_routing_all_five_managers(client: TestClient):
    ceo_token = _login(client, "ceo@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {ceo_token}"}

    cases = [
        ("What is pending this week?", "operations"),
        ("Which employee documents are pending?", "hr"),
        ("Draft a new SOP template for documentation review", "documentation"),
        ("Summarize our backend FastAPI Qdrant architecture ADR", "technology"),
        ("Which NDA agreements or legal renewals need attention?", "legal"),
    ]
    for query, expected_manager in cases:
        res = client.post(
            "/api/v1/ai/query",
            json={"query": query, "execute_actions": False},
            headers=headers,
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["primary_manager"] == expected_manager
        assert len(data["activated_managers"]) >= 1
        assert len(data["response_markdown"]) > 20
        assert "Retrieved Company Memory (Qdrant RAG)" not in data["response_markdown"]
        assert "Manager Response" not in data["response_markdown"]


def test_rbac_zero_leakage_between_employee_and_executive(client: TestClient):
    emp_token = _login(client, "employee@memory.ai")["access_token"]
    ceo_token = _login(client, "ceo@memory.ai")["access_token"]

    # Employee should NOT receive restricted board memo or confidential legal NDA in Qdrant citations
    emp_res = client.post(
        "/api/v1/ai/query",
        json={"query": "board runway hiring budget Vertex Labs M&A", "execute_actions": False},
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert emp_res.status_code == 200
    emp_titles = [c["title"] for c in emp_res.json()["citations"]]
    assert "Restricted Executive Board Strategy & Compensation Memo" not in emp_titles

    # Executive SHOULD retrieve restricted memo from Qdrant
    ceo_res = client.post(
        "/api/v1/ai/query",
        json={"query": "board runway hiring budget Vertex Labs M&A", "execute_actions": False},
        headers={"Authorization": f"Bearer {ceo_token}"},
    )
    assert ceo_res.status_code == 200
    ceo_titles = [c["title"] for c in ceo_res.json()["citations"]]
    assert "Restricted Executive Board Strategy & Compensation Memo" in ceo_titles

    # Employee blocked from executive audit logs & meeting scheduling
    assert client.get("/api/v1/audit-logs", headers={"Authorization": f"Bearer {emp_token}"}).status_code == 403
    sched_res = client.post(
        "/api/v1/meetings",
        json={"title": "Unauthorized Meeting"},
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert sched_res.status_code == 403


def test_meeting_notes_capture_and_auto_task_creation(client: TestClient):
    mgr_token = _login(client, "tech.manager@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {mgr_token}"}

    m_res = client.post(
        "/api/v1/meetings",
        json={"title": "Q4 Release Readiness", "agenda": "Check deployment checklist", "platform": "ms_teams"},
        headers=headers,
    )
    assert m_res.status_code == 201
    meeting_id = m_res.json()["id"]

    cap_res = client.post(
        f"/api/v1/meetings/{meeting_id}/capture-notes",
        json={
            "raw_notes": (
                "Reviewed staging deploy metrics.\n"
                "Decision: Confirmed Friday 18:00 production release window.\n"
                "Action: @Kabir Sharma to verify zero-downtime database migration by tomorrow."
            ),
            "transcript": "",
            "auto_create_tasks": True,
        },
        headers=headers,
    )
    assert cap_res.status_code == 200
    body = cap_res.json()
    assert len(body["meeting"]["decisions"]) == 1
    assert len(body["created_tasks"]) == 1


def test_document_upload_and_rag_retrieval(client: TestClient):
    hr_token = _login(client, "hr@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {hr_token}"}

    up_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("travel_policy.md", b"Employees receive $500 annual remote equipment stipend and travel reimbursement within 7 days.", "text/markdown")},
        data={
            "title": "Remote Stipend & Travel Policy",
            "category": "hr",
            "manager_domain": "hr",
            "sensitivity": "internal",
        },
        headers=headers,
    )
    assert up_res.status_code == 201
    assert up_res.json()["chunks_indexed"] >= 1
    first_version_id = up_res.json()["id"]

    version_res = client.post(
        "/api/v1/documents/upload",
        files={"file": ("travel_policy_v2.md", b"Updated stipend policy provides a $650 annual equipment allowance.", "text/markdown")},
        data={"title": "Remote Stipend & Travel Policy", "category": "hr", "manager_domain": "hr", "sensitivity": "internal", "parent_doc_id": str(first_version_id)},
        headers=headers,
    )
    assert version_res.status_code == 201, version_res.text
    assert version_res.json()["version"] == 2
    versions = client.get(f"/api/v1/documents/{first_version_id}/versions", headers=headers)
    assert versions.status_code == 200
    assert [version["version"] for version in versions.json()] == [1, 2]

    # Employee should now find this internal policy via Single-Box AI Search
    emp_token = _login(client, "employee@memory.ai")["access_token"]
    q_res = client.post(
        "/api/v1/ai/query",
        json={"query": "What is the remote equipment stipend policy?", "execute_actions": False},
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert q_res.status_code == 200
    assert any("Remote Stipend" in c["title"] for c in q_res.json()["citations"])


def test_scalable_integrations_webhooks(client: TestClient):
    ceo_token = _login(client, "ceo@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {ceo_token}"}

    for provider, payload in [
        ("google_meet", {"title": "GMeet Demo Sync", "transcript": "Decision: Approved V2 calendar sync."}),
        ("microsoft_meet", {"subject": "Teams Architecture Call", "vtt_transcript": "Action: Review Graph API scopes."}),
        ("slack", {"type": "slack.message_capture", "event": {"channel": "#ops", "text": "Standup green"}}),
    ]:
        res = client.post(f"/api/v1/integrations/webhooks/{provider}", json=payload, headers=headers)
        assert res.status_code == 200
        assert res.json()["ingested"] is True

    employee_token = _login(client, "employee@memory.ai")["access_token"]
    denied = client.post(
        "/api/v1/integrations/webhooks/google_meet",
        json={"title": "Untrusted meeting"},
        headers={"Authorization": f"Bearer {employee_token}"},
    )
    assert denied.status_code == 403


def test_employee_task_meeting_and_report_scope(client: TestClient):
    from app.core.database import SessionLocal
    from app.models.db_models import Task

    emp_token = _login(client, "employee@memory.ai")["access_token"]
    ceo_token = _login(client, "ceo@memory.ai")["access_token"]
    emp_headers = {"Authorization": f"Bearer {emp_token}"}
    ceo_headers = {"Authorization": f"Bearer {ceo_token}"}

    employee_tasks = client.get("/api/v1/tasks", headers=emp_headers)
    assert employee_tasks.status_code == 200
    assert all("onboarding documents pending" not in t["description"] for t in employee_tasks.json())

    with SessionLocal() as db:
        restricted_task = db.query(Task).filter(Task.title.like("Collect pending PAN%" )).first()
        assert restricted_task is not None
        restricted_task_id = restricted_task.id
    denied_update = client.patch(
        f"/api/v1/tasks/{restricted_task_id}",
        json={"status": "done"},
        headers=emp_headers,
    )
    assert denied_update.status_code == 403

    employee_meetings = client.get("/api/v1/meetings", headers=emp_headers)
    assert employee_meetings.status_code == 200
    assert all(m["title"] != "Tomorrow's Operations & HR Sync" for m in employee_meetings.json())

    ceo_meetings = client.get("/api/v1/meetings", headers=ceo_headers).json()
    restricted_meeting = next(m for m in ceo_meetings if m["title"] == "Tomorrow's Operations & HR Sync")
    denied_notes = client.post(
        f"/api/v1/meetings/{restricted_meeting['id']}/capture-notes",
        json={"raw_notes": "Decision: disclose payroll details"},
        headers=emp_headers,
    )
    assert denied_notes.status_code == 403

    accessible_meeting = next(m for m in employee_meetings.json() if m["title"] == "Weekly Product & Architecture Standup")
    bad_transcript = client.post(
        f"/api/v1/meetings/{accessible_meeting['id']}/upload-transcript",
        files={"file": ("transcript.exe", b"not a transcript", "application/octet-stream")},
        headers=emp_headers,
    )
    assert bad_transcript.status_code == 400

    reports = client.get("/api/v1/reports", headers=emp_headers)
    assert reports.status_code == 200
    assert reports.json() == []


def test_document_draft_clearance_and_ai_action_permissions(client: TestClient):
    emp_token = _login(client, "employee@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {emp_token}"}

    denied_draft = client.post(
        "/api/v1/documents/draft",
        json={"title": "Restricted memo", "prompt": "Write restricted content", "sensitivity": "restricted"},
        headers=headers,
    )
    assert denied_draft.status_code == 403

    ai_response = client.post(
        "/api/v1/ai/query",
        json={"query": "Create an employee onboarding document", "execute_actions": True},
        headers=headers,
    )
    assert ai_response.status_code == 200
    assert ai_response.json()["actions_taken"][0]["type"] == "permission_denied"


def test_task_dependencies_comments_assignment_and_history(client: TestClient):
    emp_token = _login(client, "employee@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {emp_token}"}
    base = client.post("/api/v1/tasks", json={"title": "Phase 2 prerequisite", "manager_domain": "technology"}, headers=headers)
    assert base.status_code == 201, base.text
    base_id = base.json()["id"]

    dependent = client.post(
        "/api/v1/tasks",
        json={"title": "Phase 2 dependent", "manager_domain": "technology", "dependencies": [base_id]},
        headers=headers,
    )
    assert dependent.status_code == 201, dependent.text
    dependent_id = dependent.json()["id"]
    assert dependent.json()["dependencies"] == [base_id]

    blocked_completion = client.patch(f"/api/v1/tasks/{dependent_id}", json={"status": "done"}, headers=headers)
    assert blocked_completion.status_code == 409
    cycle = client.patch(f"/api/v1/tasks/{base_id}", json={"dependencies": [dependent_id]}, headers=headers)
    assert cycle.status_code == 400

    comment = client.post(f"/api/v1/tasks/{dependent_id}/comments", json={"content": "Waiting on the prerequisite."}, headers=headers)
    assert comment.status_code == 201
    assert len(client.get(f"/api/v1/tasks/{dependent_id}/comments", headers=headers).json()) == 1

    assert client.patch(f"/api/v1/tasks/{base_id}", json={"status": "done"}, headers=headers).status_code == 200
    assert client.patch(f"/api/v1/tasks/{dependent_id}", json={"status": "done"}, headers=headers).status_code == 200
    history = client.get(f"/api/v1/tasks/{dependent_id}/history", headers=headers)
    assert history.status_code == 200
    assert any(event["action"] == "task_updated" for event in history.json())


def test_meeting_schedule_fields_and_cancel_workflow(client: TestClient):
    mgr_token = _login(client, "tech.manager@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {mgr_token}"}
    scheduled = client.post(
        "/api/v1/meetings",
        json={
            "title": "Phase 2 recurring review",
            "agenda": "Review delivery and blockers",
            "duration_minutes": 45,
            "is_recurring": True,
            "recurrence_rule": "FREQ=WEEKLY",
            "participants": ["Kabir Sharma"],
        },
        headers=headers,
    )
    assert scheduled.status_code == 201, scheduled.text
    meeting = scheduled.json()
    assert meeting["is_recurring"] is True
    assert meeting["participants"] == ["Kabir Sharma"]

    cancelled = client.patch(f"/api/v1/meetings/{meeting['id']}", json={"status": "cancelled"}, headers=headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"


def test_company_memory_indexes_people_reports_and_document_drafts(client: TestClient):
    ceo_token = _login(client, "ceo@memory.ai")["access_token"]
    ceo_headers = {"Authorization": f"Bearer {ceo_token}"}
    people_query = client.post(
        "/api/v1/ai/query",
        json={"query": "Rohan Kulkarni Engineering Manager architecture", "execute_actions": False},
        headers=ceo_headers,
    )
    assert people_query.status_code == 200
    assert any(item["source_type"] == "employee" and item["title"] == "Rohan Kulkarni" for item in people_query.json()["citations"])

    report_query = client.post(
        "/api/v1/ai/query",
        json={"query": "Weekly Operations Snapshot Baseline", "execute_actions": False},
        headers=ceo_headers,
    )
    assert report_query.status_code == 200
    assert any(item["source_type"] == "report" for item in report_query.json()["citations"])

    draft = client.post(
        "/api/v1/documents/draft",
        json={"title": "Engineering Release Checklist", "prompt": "Prepare a release checklist covering deployment verification and rollback decisions.", "manager_domain": "documentation"},
        headers=ceo_headers,
    )
    assert draft.status_code == 201, draft.text
    assert draft.json()["generation_mode"] in {"local-outline", "crewai-openai", "crewai-gemini", "crewai-ollama"}
    assert "deployment verification" in draft.json()["content_text"].lower()


def test_llm_provider_environment_selection():
    from app.core.config import Settings

    assert Settings(LLM_PROVIDER="openai", OPENAI_API_KEY="test-key").effective_llm_provider == "openai"
    assert Settings(LLM_PROVIDER="gemini", GEMINI_API_KEY="test-key").effective_llm_provider == "gemini"
    assert Settings(LLM_PROVIDER="ollama").effective_llm_provider == "ollama"
    assert Settings(LLM_PROVIDER="local").effective_llm_provider == "local"


def test_task_report_uses_task_scope_and_daily_operations_includes_due_reminders(client: TestClient):
    token = _login(client, "ceo@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    report = client.post("/api/v1/reports/generate", json={"report_type": "task"}, headers=headers)
    assert report.status_code == 201, report.text
    content = report.json()["content_markdown"]
    assert "Task Snapshot" in content
    assert "No meetings recorded in this report scope" in content

    task = client.post(
        "/api/v1/tasks",
        json={"title": "Reminder verification", "manager_domain": "operations", "due_date": (datetime.now(timezone.utc) + timedelta(hours=12)).isoformat()},
        headers=headers,
    )
    assert task.status_code == 201, task.text
    daily = client.get("/api/v1/operations/daily", headers=headers)
    assert any("due within 24 hours" in alert["message"] for alert in daily.json()["manager_alerts"])


def test_ai_create_task_and_schedule_meeting_persist_to_workspace_lists(client: TestClient):
    token = _login(client, "lead@memory.ai")["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    task_response = client.post(
        "/api/v1/ai/query",
        json={"query": "Create a task named Verify AI-created task workflow", "execute_actions": True},
        headers=headers,
    )
    assert task_response.status_code == 200, task_response.text
    assert any(action["type"] == "task_created" for action in task_response.json()["actions_taken"])
    assert any(task["title"] == "Verify AI-created task workflow" for task in client.get("/api/v1/tasks", headers=headers).json())

    meeting_response = client.post(
        "/api/v1/ai/query",
        json={"query": "Schedule a meet tomorrow", "execute_actions": True},
        headers=headers,
    )
    assert meeting_response.status_code == 200, meeting_response.text
    assert any(action["type"] == "meeting_scheduled" for action in meeting_response.json()["actions_taken"])
    assert any(meeting["title"] == "Operations Sync Meeting" for meeting in client.get("/api/v1/meetings", headers=headers).json())


def test_qdrant_remote_credentials_are_trimmed(monkeypatch):
    captured = {}

    class FakeQdrantClient:
        def __init__(self, *, url, api_key):
            captured.update(url=url, api_key=api_key)

        def get_collections(self):
            return SimpleNamespace(collections=[SimpleNamespace(name="company_memory")])

        def create_payload_index(self, **kwargs):
            return None

    monkeypatch.setattr(rag_service, "QdrantClient", FakeQdrantClient)
    service = rag_service.QdrantRAGService.__new__(rag_service.QdrantRAGService)
    service.settings = SimpleNamespace(
        QDRANT_MODE=" remote\n",
        QDRANT_URL="https://cluster.example.qdrant.io\n",
        QDRANT_API_KEY="test-key\n",
        QDRANT_COLLECTION="company_memory",
        VECTOR_DIM=384,
    )
    service._lock = threading.Lock()
    service._client = None

    service._ensure_client()

    assert captured == {"url": "https://cluster.example.qdrant.io", "api_key": "test-key"}

"""End-to-end integration tests for MEMORY FastAPI + CrewAI + Qdrant + RBAC."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Configure isolated temp DB & Qdrant directory before importing app
_TMP_DIR = Path(tempfile.mkdtemp(prefix="memory_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP_DIR / 'test_memory.db').as_posix()}"
os.environ["QDRANT_MODE"] = "memory"
os.environ["UPLOAD_DIR"] = str(_TMP_DIR / "uploads")
os.environ["MEMORY_SECRET_KEY"] = "test-only-super-secret-key-at-least-32-chars"

from app.main import app  # noqa: E402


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

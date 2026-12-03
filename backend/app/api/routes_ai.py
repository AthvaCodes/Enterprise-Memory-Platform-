"""Single-Box AI Query & CrewAI 5-Manager Orchestration Routes."""

from __future__ import annotations

import json
from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.db_models import QueryHistory, User
from app.schemas.api_schemas import AIQueryRequest, AIQueryResponse
from app.services.crew_agents import MANAGER_SPECS, execute_single_box_query
from app.services.rag_service import get_rag_service

router = APIRouter(prefix="/ai", tags=["AI Managers & Single-Box Search"])


@router.post("/query", response_model=AIQueryResponse)
def single_box_ai_query(
    payload: AIQueryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Single-box entry point: routes query to the right CrewAI manager(s) with Qdrant RAG."""
    result = execute_single_box_query(
        db,
        query=payload.query.strip(),
        user=current_user,
        execute_actions=payload.execute_actions,
    )
    return AIQueryResponse(**result)


@router.get("/managers")
def list_ai_managers(current_user: User = Depends(get_current_user)) -> List[Dict[str, Any]]:
    """Return the 5 specialized V1 AI Manager roles with CrewAI metadata."""
    settings = get_settings()
    managers = []
    for key, spec in MANAGER_SPECS.items():
        managers.append(
            {
                "key": key,
                "name": spec["name"],
                "short_name": spec["short_name"],
                "role": spec["role"],
                "goal": spec["goal"],
                "accent": spec["accent"],
                "framework": "CrewAI",
                "llm_mode": settings.effective_llm_provider,
            }
        )
    return managers


@router.get("/history")
def get_query_history(
    limit: int = 15,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(QueryHistory)
        .filter(QueryHistory.user_id == current_user.id)
        .order_by(QueryHistory.created_at.desc())
        .limit(min(limit, 50))
        .all()
    )
    return [
        {
            "id": r.id,
            "query": r.query_text,
            "primary_manager": r.primary_manager,
            "activated_managers": json.loads(r.routed_managers_json or "[]"),
            "response_markdown": r.response_markdown,
            "citations": json.loads(r.citations_json or "[]"),
            "actions_taken": json.loads(r.actions_taken_json or "[]"),
            "execution_mode": r.execution_mode,
            "execution_ms": r.execution_ms,
            "created_at": r.created_at.isoformat(),
        }
        for r in rows
    ]


@router.get("/vector-stats")
def vector_db_stats(current_user: User = Depends(get_current_user)):
    return get_rag_service().collection_stats()

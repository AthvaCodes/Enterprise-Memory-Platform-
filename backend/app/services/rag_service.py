"""Qdrant Vector Database & RBAC-filtered RAG Service for MEMORY."""

from __future__ import annotations

import hashlib
import json
import math
import re
import threading
import uuid
from typing import Any, Dict, List, Optional

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from app.core.config import get_settings
from app.core.security import SENSITIVITY_LEVELS

# Lightweight domain concept expansion so offline dense vectors capture enterprise semantics
_CONCEPT_EXPANSIONS: Dict[str, List[str]] = {
    "standup": ["meeting", "daily", "sync", "operations", "agenda", "team"],
    "onboarding": ["employee", "hr", "checklist", "joining", "offer", "documents"],
    "offboarding": ["exit", "hr", "handover", "revoke", "clearance"],
    "nda": ["legal", "agreement", "contract", "confidentiality", "renewal", "compliance"],
    "contract": ["legal", "agreement", "vendor", "renewal", "compliance", "expiry"],
    "architecture": ["technology", "system", "design", "api", "database", "adr", "release"],
    "deployment": ["release", "technology", "ci", "cd", "server", "production"],
    "sop": ["documentation", "policy", "procedure", "template", "guideline"],
    "pending": ["overdue", "todo", "in_progress", "action", "task", "deadline"],
    "payroll": ["hr", "salary", "compensation", "leave", "attendance"],
    "report": ["summary", "weekly", "daily", "metrics", "status", "update"],
}


class LocalSemanticEmbedder:
    """Zero-dependency 384-d deterministic feature-hashed semantic embedder."""

    def __init__(self, dim: int = 384) -> None:
        self.dim = dim

    def embed(self, text: str) -> List[float]:
        vec = np.zeros(self.dim, dtype=np.float32)
        cleaned = re.sub(r"[^a-z0-9_\s]", " ", text.lower())
        tokens = [t for t in cleaned.split() if len(t) > 1]
        if not tokens:
            vec[0] = 1.0
            return vec.tolist()

        # Word unigrams + bigrams + domain concept expansion + char 3-grams
        features: List[tuple[str, float]] = []
        for idx, tok in enumerate(tokens):
            features.append((f"w:{tok}", 1.5))
            if tok in _CONCEPT_EXPANSIONS:
                for syn in _CONCEPT_EXPANSIONS[tok]:
                    features.append((f"w:{syn}", 0.55))
            if idx + 1 < len(tokens):
                features.append((f"bg:{tok}_{tokens[idx + 1]}", 1.2))
            if len(tok) >= 4:
                for i in range(len(tok) - 2):
                    features.append((f"c3:{tok[i:i+3]}", 0.35))

        for feat, weight in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx_val = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx_val] += sign * weight

        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        else:
            vec[0] = 1.0
        return vec.tolist()


class QdrantRAGService:
    """Manages Qdrant vector storage, chunking, indexing, and clearance-filtered retrieval."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.embedder = LocalSemanticEmbedder(dim=self.settings.VECTOR_DIM)
        self._lock = threading.Lock()
        self._client: Optional[QdrantClient] = None
        self._ensure_client()

    def _ensure_client(self) -> QdrantClient:
        if self._client is not None:
            return self._client

        with self._lock:
            if self._client is not None:
                return self._client

            if self.settings.QDRANT_MODE.strip().lower() == "remote" and self.settings.QDRANT_URL.strip():
                self._client = QdrantClient(
                    url=self.settings.QDRANT_URL.strip(),
                    api_key=self.settings.QDRANT_API_KEY.strip() or None,
                )
            elif self.settings.QDRANT_MODE == "memory":
                self._client = QdrantClient(":memory:")
            else:
                self._client = QdrantClient(path=self.settings.QDRANT_PATH)

            collections = [c.name for c in self._client.get_collections().collections]
            if self.settings.QDRANT_COLLECTION not in collections:
                self._client.create_collection(
                    collection_name=self.settings.QDRANT_COLLECTION,
                    vectors_config=qmodels.VectorParams(
                        size=self.settings.VECTOR_DIM,
                        distance=qmodels.Distance.COSINE,
                    ),
                )
            # Qdrant Cloud requires payload indexes for fields used in filtered
            # deletes and searches. Ensure them for both new and existing collections.
            if self.settings.QDRANT_MODE.strip().lower() == "remote":
                for field_name, field_schema in (
                    ("source_type", qmodels.PayloadSchemaType.KEYWORD),
                    ("source_id", qmodels.PayloadSchemaType.KEYWORD),
                    ("manager_domain", qmodels.PayloadSchemaType.KEYWORD),
                    ("clearance_required", qmodels.PayloadSchemaType.INTEGER),
                    ("department_id", qmodels.PayloadSchemaType.INTEGER),
                ):
                    self._client.create_payload_index(
                        collection_name=self.settings.QDRANT_COLLECTION,
                        field_name=field_name,
                        field_schema=field_schema,
                        wait=True,
                    )
            return self._client

    def _embed_text(self, text: str) -> List[float]:
        # Use OpenAI embeddings when OPENAI_API_KEY is explicitly configured and dimension matches,
        # otherwise use deterministic local semantic embedder so Qdrant runs 100% locally & free.
        return self.embedder.embed(text)

    @staticmethod
    def chunk_text(text: str, chunk_size: int = 700, overlap: int = 120) -> List[str]:
        normalized = re.sub(r"\s+", " ", (text or "").strip())
        if not normalized:
            return []
        if len(normalized) <= chunk_size:
            return [normalized]
        chunks: List[str] = []
        start = 0
        while start < len(normalized):
            end = min(len(normalized), start + chunk_size)
            chunks.append(normalized[start:end].strip())
            if end == len(normalized):
                break
            start = max(0, end - overlap)
        return chunks

    def upsert_memory_item(
        self,
        *,
        source_id: str,
        source_type: str,
        title: str,
        text: str,
        manager_domain: str,
        sensitivity: str = "internal",
        department_id: Optional[int] = None,
        extra_metadata: Optional[Dict[str, Any]] = None,
    ) -> int:
        """Delete previous chunks for this source and upsert fresh vectors into Qdrant."""
        client = self._ensure_client()
        self.delete_source(source_type=source_type, source_id=source_id)

        full_text = f"{title}\n{text}".strip()
        chunks = self.chunk_text(full_text)
        if not chunks:
            return 0

        clearance_required = SENSITIVITY_LEVELS.get(sensitivity, 1)
        points: List[qmodels.PointStruct] = []
        for idx, chunk in enumerate(chunks):
            point_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{source_type}:{source_id}:{idx}"))
            payload: Dict[str, Any] = {
                "source_id": str(source_id),
                "source_type": source_type,
                "chunk_index": idx,
                "title": title,
                "text": chunk,
                "manager_domain": manager_domain,
                "sensitivity": sensitivity,
                "clearance_required": clearance_required,
                "department_id": department_id if department_id is not None else -1,
            }
            if extra_metadata:
                payload.update(extra_metadata)
            points.append(
                qmodels.PointStruct(
                    id=point_uuid,
                    vector=self._embed_text(chunk),
                    payload=payload,
                )
            )

        with self._lock:
            client.upsert(collection_name=self.settings.QDRANT_COLLECTION, points=points)
        return len(points)

    def delete_source(self, *, source_type: str, source_id: str) -> None:
        client = self._ensure_client()
        with self._lock:
            client.delete(
                collection_name=self.settings.QDRANT_COLLECTION,
                points_selector=qmodels.FilterSelector(
                    filter=qmodels.Filter(
                        must=[
                            qmodels.FieldCondition(
                                key="source_type",
                                match=qmodels.MatchValue(value=source_type),
                            ),
                            qmodels.FieldCondition(
                                key="source_id",
                                match=qmodels.MatchValue(value=str(source_id)),
                            ),
                        ]
                    )
                ),
            )

    def search_memory(
        self,
        *,
        query: str,
        user_role: str,
        user_clearance: int,
        user_department_id: Optional[int],
        user_id: Optional[int] = None,
        user_name: Optional[str] = None,
        manager_domains: Optional[List[str]] = None,
        limit: int = 8,
    ) -> List[Dict[str, Any]]:
        """Query Qdrant with strict corporate hierarchy & sensitivity filtering."""
        client = self._ensure_client()
        query_vector = self._embed_text(query)

        must_conditions: List[qmodels.Condition] = []
        if user_role != "executive":
            must_conditions.append(
                qmodels.FieldCondition(
                    key="clearance_required",
                    range=qmodels.Range(lte=user_clearance),
                )
            )

        if manager_domains:
            must_conditions.append(
                qmodels.FieldCondition(
                    key="manager_domain",
                    match=qmodels.MatchAny(any=manager_domains),
                )
            )

        qfilter = qmodels.Filter(must=must_conditions) if must_conditions else None
        raw_limit = max(limit * 3, 15)

        with self._lock:
            results = client.query_points(
                collection_name=self.settings.QDRANT_COLLECTION,
                query=query_vector,
                query_filter=qfilter,
                limit=raw_limit,
                with_payload=True,
            ).points

        # Secondary strict RBAC & department isolation guard (defense-in-depth)
        filtered: List[Dict[str, Any]] = []
        seen_sources = set()
        for hit in results:
            payload = hit.payload or {}
            sens = payload.get("sensitivity", "internal")
            req_clr = int(payload.get("clearance_required", 1))
            doc_dept = payload.get("department_id", -1)
            domain = payload.get("manager_domain", "operations")

            if payload.get("source_type") == "task" and user_role != "executive":
                owner_id = payload.get("owner_id")
                creator_id = payload.get("created_by_id")
                dept_id = payload.get("department_id", -1)
                is_department_lead = user_role in {"team_lead", "dept_manager"} and user_department_id is not None and dept_id == user_department_id
                is_hr_scope = user_role == "hr_admin" and domain in {"hr", "legal"}
                is_related_user = user_id is not None and user_id in {owner_id, creator_id}
                if not is_related_user and not is_department_lead and not is_hr_scope:
                    continue

            if payload.get("source_type") == "meeting" and user_role != "executive":
                dept_id = payload.get("department_id", -1)
                participants = payload.get("participants", [])
                if isinstance(participants, str):
                    try:
                        participants = json.loads(participants)
                    except (TypeError, ValueError):
                        participants = []
                is_participant = user_name is not None and user_name in participants
                is_department_scope = user_department_id is not None and dept_id == user_department_id and user_role in {
                    "employee", "team_lead", "dept_manager", "hr_admin"
                }
                if payload.get("organizer_id") != user_id and not is_participant and not is_department_scope:
                    continue

            if payload.get("source_type") == "integration_event" and user_role != "executive":
                if user_department_id is None or payload.get("department_id", -1) != user_department_id:
                    continue

            if payload.get("source_type") == "report" and user_role != "executive":
                if payload.get("created_by_id") != user_id:
                    continue

            if payload.get("source_type") == "employee" and user_role not in {"executive", "hr_admin"}:
                if user_department_id is None or payload.get("department_id", -1) != user_department_id:
                    continue

            if user_role != "executive":
                if req_clr > user_clearance:
                    continue
                if sens == "confidential" and user_role == "hr_admin" and domain not in {
                    "hr", "legal", "documentation", "operations"
                }:
                    continue
                if sens == "department" and doc_dept != -1 and doc_dept != (user_department_id or -999):
                    if not (user_role == "hr_admin" and domain in {"hr", "legal"}):
                        continue

            source_key = (payload.get("source_type"), payload.get("source_id"), payload.get("chunk_index"))
            if source_key in seen_sources:
                continue
            seen_sources.add(source_key)

            filtered.append(
                {
                    "source_id": str(payload.get("source_id", "")),
                    "source_type": str(payload.get("source_type", "document")),
                    "title": str(payload.get("title", "Untitled Memory")),
                    "manager_domain": str(domain),
                    "sensitivity": str(sens),
                    "score": round(float(hit.score or 0.0), 4),
                    "excerpt": str(payload.get("text", ""))[:420],
                }
            )
            if len(filtered) >= limit:
                break

        return filtered

    def collection_stats(self) -> Dict[str, Any]:
        client = self._ensure_client()
        info = client.get_collection(self.settings.QDRANT_COLLECTION)
        return {
            "collection": self.settings.QDRANT_COLLECTION,
            "mode": self.settings.QDRANT_MODE,
            "points_count": info.points_count or 0,
            "vector_size": self.settings.VECTOR_DIM,
            "status": str(info.status),
        }


_rag_instance: Optional[QdrantRAGService] = None


def get_rag_service() -> QdrantRAGService:
    global _rag_instance
    if _rag_instance is None:
        _rag_instance = QdrantRAGService()
    return _rag_instance


def index_employee(user) -> int:
    if not user.is_active:
        get_rag_service().delete_source(source_type="employee", source_id=str(user.id))
        return 0
    department_name = user.department.name if user.department else "Company-wide"
    text = f"{user.full_name}, {user.job_title}. Role: {user.role}. Department: {department_name}."
    return get_rag_service().upsert_memory_item(
        source_id=str(user.id),
        source_type="employee",
        title=user.full_name,
        text=text,
        manager_domain="hr",
        sensitivity="internal",
        department_id=user.department_id,
        extra_metadata={"role": user.role, "job_title": user.job_title},
    )


def index_report(report) -> int:
    return get_rag_service().upsert_memory_item(
        source_id=str(report.id),
        source_type="report",
        title=report.title,
        text=report.content_markdown,
        manager_domain=report.manager_domain,
        sensitivity="internal",
        extra_metadata={"created_by_id": report.created_by_id, "report_type": report.report_type},
    )

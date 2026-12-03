"""Meeting & Call Notes Processor: extracts summaries, decisions, and actionable tasks."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List


_DECISION_MARKERS = (
    "decided",
    "decision:",
    "agreed",
    "approved",
    "confirmed",
    "finalized",
    "resolved",
    "we will go with",
    "consensus",
)

_ACTION_MARKERS = (
    "action:",
    "action item",
    "todo:",
    "to-do:",
    "follow up",
    "follow-up",
    "needs to",
    "assigned to",
    "will prepare",
    "will schedule",
    "will share",
    "will review",
    "will implement",
    "deadline",
    "by friday",
    "by tomorrow",
    "due ",
)


def _infer_priority(line: str) -> str:
    lower = line.lower()
    if any(k in lower for k in ("urgent", "blocker", "critical", "asap", "immediately")):
        return "urgent"
    if any(k in lower for k in ("high", "important", "tomorrow", "compliance", "security")):
        return "high"
    if any(k in lower for k in ("low", "later", "nice to have")):
        return "low"
    return "medium"


def _infer_domain(line: str) -> str:
    lower = line.lower()
    if any(k in lower for k in ("hr", "onboard", "leave", "payroll", "employee", "hire")):
        return "hr"
    if any(k in lower for k in ("nda", "contract", "legal", "compliance", "policy", "renewal")):
        return "legal"
    if any(k in lower for k in ("api", "deploy", "architecture", "database", "bug", "release", "qdrant", "backend")):
        return "technology"
    if any(k in lower for k in ("sop", "template", "documentation", "manual", "handbook")):
        return "documentation"
    return "operations"


def process_meeting_notes(
    *,
    title: str,
    raw_notes: str,
    transcript: str = "",
) -> Dict[str, Any]:
    """Parse raw meeting notes and call transcripts into structured memory."""
    combined = "\n".join(part.strip() for part in (raw_notes, transcript) if part and part.strip())
    if not combined:
        return {
            "summary": f"Meeting '{title}' recorded with no transcript content yet.",
            "decisions": [],
            "action_items": [],
        }

    lines = [
        re.sub(r"^[\-\*\u2022\d\.\)\s]+", "", line).strip()
        for line in combined.splitlines()
        if line.strip()
    ]

    decisions: List[str] = []
    action_items: List[Dict[str, Any]] = []
    narrative_lines: List[str] = []

    for line in lines:
        lower = line.lower()
        # Strip timestamp prefix from VTT/Zoom/Teams transcripts like [00:01:12] Speaker: ...
        clean_line = re.sub(r"^\[?\d{1,2}:\d{2}(?::\d{2})?\]?\s*", "", line).strip()
        if not clean_line:
            continue

        is_decision = any(m in lower for m in _DECISION_MARKERS)
        is_action = any(m in lower for m in _ACTION_MARKERS)

        if is_decision:
            cleaned_dec = re.sub(r"^(decision|decided)\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            decisions.append(cleaned_dec)
        elif is_action:
            cleaned_act = re.sub(r"^(action(\s*item)?|todo|to-do)\s*:\s*", "", clean_line, flags=re.IGNORECASE).strip()
            # Detect optional @Name or "Speaker:" hint
            assignee_match = re.search(r"@([A-Za-z]+(?:\s[A-Za-z]+)?)", cleaned_act)
            due_days = 1 if "tomorrow" in lower else (3 if "week" in lower else 5)
            action_items.append(
                {
                    "title": cleaned_act[:180],
                    "priority": _infer_priority(cleaned_act),
                    "manager_domain": _infer_domain(cleaned_act),
                    "suggested_assignee": assignee_match.group(1) if assignee_match else None,
                    "due_date": (datetime.now(timezone.utc) + timedelta(days=due_days)).isoformat(),
                }
            )
        else:
            narrative_lines.append(clean_line)

    summary_parts: List[str] = []
    if narrative_lines:
        summary_parts.append(" ".join(narrative_lines[:3]))
    if decisions:
        summary_parts.append(f"Recorded {len(decisions)} key decision(s).")
    if action_items:
        summary_parts.append(f"Extracted {len(action_items)} follow-up action item(s).")

    summary = " ".join(summary_parts).strip()
    if len(summary) > 550:
        summary = summary[:547].rstrip() + "..."

    return {
        "summary": summary or f"Captured notes for {title}.",
        "decisions": decisions,
        "action_items": action_items,
    }

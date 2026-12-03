"""Scalable Integration Adapter Interfaces for future MS Teams/Meet, Slack, Google Meet, etc."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List


class IntegrationAdapter(ABC):
    """Base contract that every external workplace integration implements."""

    provider: str
    display_name: str
    category: str
    supported_capabilities: List[str]

    @abstractmethod
    def normalize_webhook_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Convert external webhook payload into MEMORY internal event schema."""

    @abstractmethod
    def build_oauth_authorize_url(self, redirect_uri: str, state: str) -> str:
        """Return OAuth2 authorization URL template for V2 live connection."""

    @abstractmethod
    def health_check(self, config: Dict[str, Any]) -> Dict[str, Any]:
        """Validate connector readiness and configuration completeness."""

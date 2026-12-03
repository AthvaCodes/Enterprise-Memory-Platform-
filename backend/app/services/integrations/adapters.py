"""Concrete scalable adapters for Microsoft Meet/Teams, Google Meet, Slack, Drive, GitHub."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List

from app.services.integrations.base import IntegrationAdapter


class GoogleMeetAdapter(IntegrationAdapter):
    provider = "google_meet"
    display_name = "Google Meet & Calendar"
    category = "conferencing"
    supported_capabilities = [
        "calendar_event_sync",
        "meet_link_generation",
        "transcript_webhook_ingest",
        "attendee_resolution",
    ]

    def normalize_webhook_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "event_type": payload.get("event_type", "meeting.transcript_ready"),
            "platform": "google_meet",
            "external_event_id": payload.get("conference_id", f"gmeet-{int(datetime.now(timezone.utc).timestamp())}"),
            "title": payload.get("title", "Google Meet Sync"),
            "external_meeting_url": payload.get("meet_url", "https://meet.google.com/new"),
            "participants": payload.get("participants", []),
            "transcript": payload.get("transcript", ""),
            "raw_notes": payload.get("notes", ""),
        }

    def build_oauth_authorize_url(self, redirect_uri: str, state: str) -> str:
        return (
            "https://accounts.google.com/o/oauth2/v2/auth"
            f"?response_type=code&scope=https://www.googleapis.com/auth/calendar.events"
            f"&redirect_uri={redirect_uri}&state={state}"
        )

    def health_check(self, config: Dict[str, Any]) -> Dict[str, Any]:
        configured = bool(config.get("client_id") or config.get("workspace_domain"))
        return {"provider": self.provider, "adapter_ready": True, "oauth_configured": configured}


class MicrosoftMeetAdapter(IntegrationAdapter):
    provider = "microsoft_meet"
    display_name = "Microsoft Teams & Meet"
    category = "conferencing"
    supported_capabilities = [
        "graph_online_meetings",
        "teams_transcript_ingest",
        "outlook_calendar_sync",
        "channel_digest_post",
    ]

    def normalize_webhook_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "event_type": payload.get("event_type", "teams.callRecord.created"),
            "platform": "ms_teams",
            "external_event_id": payload.get("online_meeting_id", f"msteams-{int(datetime.now(timezone.utc).timestamp())}"),
            "title": payload.get("subject", "Microsoft Teams / Meet Call"),
            "external_meeting_url": payload.get("join_web_url", "https://teams.microsoft.com/l/meetup-join/demo"),
            "participants": payload.get("attendees", []),
            "transcript": payload.get("vtt_transcript", payload.get("transcript", "")),
            "raw_notes": payload.get("summary_notes", ""),
        }

    def build_oauth_authorize_url(self, redirect_uri: str, state: str) -> str:
        return (
            "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
            f"?response_type=code&scope=OnlineMeetings.ReadWrite%20Calendars.ReadWrite"
            f"&redirect_uri={redirect_uri}&state={state}"
        )

    def health_check(self, config: Dict[str, Any]) -> Dict[str, Any]:
        configured = bool(config.get("tenant_id") and config.get("client_id"))
        return {"provider": self.provider, "adapter_ready": True, "oauth_configured": configured}


class SlackAdapter(IntegrationAdapter):
    provider = "slack"
    display_name = "Slack Workspace"
    category = "messaging"
    supported_capabilities = [
        "slash_command_memory",
        "channel_thread_capture",
        "standup_reminders",
        "decision_indexing",
    ]

    def normalize_webhook_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        event = payload.get("event", payload)
        return {
            "event_type": payload.get("type", "slack.message_capture"),
            "platform": "slack",
            "channel": event.get("channel", "#general"),
            "sender": event.get("user", "slack-user"),
            "text": event.get("text", ""),
            "title": f"Slack Capture ({event.get('channel', '#general')})",
        }

    def build_oauth_authorize_url(self, redirect_uri: str, state: str) -> str:
        return (
            "https://slack.com/oauth/v2/authorize"
            f"?scope=channels:history,chat:write,commands&redirect_uri={redirect_uri}&state={state}"
        )

    def health_check(self, config: Dict[str, Any]) -> Dict[str, Any]:
        configured = bool(config.get("workspace_id") or config.get("bot_channel"))
        return {"provider": self.provider, "adapter_ready": True, "oauth_configured": configured}


class GenericStubAdapter(IntegrationAdapter):
    def __init__(self, provider: str, display_name: str, category: str, capabilities: List[str], oauth_base: str):
        self.provider = provider
        self.display_name = display_name
        self.category = category
        self.supported_capabilities = capabilities
        self._oauth_base = oauth_base

    def normalize_webhook_event(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "event_type": payload.get("event_type", f"{self.provider}.sync"),
            "platform": self.provider,
            "title": payload.get("title", f"{self.display_name} Update"),
            "text": payload.get("text", payload.get("summary", "")),
        }

    def build_oauth_authorize_url(self, redirect_uri: str, state: str) -> str:
        return f"{self._oauth_base}?redirect_uri={redirect_uri}&state={state}"

    def health_check(self, config: Dict[str, Any]) -> Dict[str, Any]:
        return {"provider": self.provider, "adapter_ready": True, "oauth_configured": bool(config)}


ADAPTER_REGISTRY: Dict[str, IntegrationAdapter] = {
    "google_meet": GoogleMeetAdapter(),
    "microsoft_meet": MicrosoftMeetAdapter(),
    "slack": SlackAdapter(),
    "gmail": GenericStubAdapter(
        "gmail",
        "Gmail / Microsoft 365 Mail",
        "email",
        ["thread_ingestion", "action_extraction", "digest_delivery"],
        "https://accounts.google.com/o/oauth2/v2/auth",
    ),
    "google_drive": GenericStubAdapter(
        "google_drive",
        "Google Drive & Docs",
        "storage",
        ["folder_sync", "permission_mirroring", "auto_reindexing"],
        "https://accounts.google.com/o/oauth2/v2/auth",
    ),
    "github": GenericStubAdapter(
        "github",
        "GitHub Engineering",
        "engineering",
        ["adr_sync", "release_notes_ingest", "pr_decision_capture"],
        "https://github.com/login/oauth/authorize",
    ),
}


def get_adapter(provider: str) -> IntegrationAdapter:
    if provider not in ADAPTER_REGISTRY:
        raise KeyError(f"Unknown integration provider: {provider}")
    return ADAPTER_REGISTRY[provider]

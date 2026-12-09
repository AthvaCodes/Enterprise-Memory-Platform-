"""Background delivery for meeting reminders and optional email alerts."""

from __future__ import annotations

import asyncio
import json
import logging
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

import httpx
from sqlalchemy.exc import IntegrityError

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.db_models import Meeting, User, UserNotification

logger = logging.getLogger(__name__)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def _send_email(to_email: str, meeting: Meeting, scheduled_at: datetime) -> None:
    settings = get_settings()
    if not settings.SMTP_FROM_EMAIL:
        return
    meeting_time = scheduled_at.astimezone(timezone(timedelta(hours=5, minutes=30))).strftime("%b %d at %I:%M %p IST")
    subject = f"Meeting in 5 minutes: {meeting.title}"
    body = f"Your meeting starts in about five minutes.\n\n{meeting.title}\n{meeting_time}\n\n{meeting.agenda or ''}"
    if settings.SENDGRID_API_KEY:
        response = httpx.post(
            "https://api.sendgrid.com/v3/mail/send",
            headers={"Authorization": f"Bearer {settings.SENDGRID_API_KEY}"},
            json={"personalizations": [{"to": [{"email": to_email}]}], "from": {"email": settings.SMTP_FROM_EMAIL}, "subject": subject, "content": [{"type": "text/plain", "value": body}]},
            timeout=15,
        )
        response.raise_for_status()
        return
    if not settings.SMTP_HOST:
        return
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = settings.SMTP_FROM_EMAIL
    message["To"] = to_email
    message.set_content(body)
    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=15) as server:
        if settings.SMTP_USE_TLS:
            server.starttls()
        if settings.SMTP_USERNAME:
            server.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        server.send_message(message)


def dispatch_due_reminders() -> None:
    """Persist one reminder per organizer/participant and send email when configured."""
    now = datetime.now(timezone.utc)
    settings = get_settings()
    with SessionLocal() as db:
        meetings = db.query(Meeting).filter(Meeting.status == "scheduled").all()
        for meeting in meetings:
            scheduled_at = _utc(meeting.scheduled_at)
            if not now < scheduled_at <= now + timedelta(minutes=5):
                continue
            participant_names = set(json.loads(meeting.participants_json or "[]"))
            recipients = db.query(User).filter(User.is_active.is_(True)).all()
            recipients = [u for u in recipients if u.id == meeting.organizer_id or u.full_name in participant_names]
            for recipient in recipients:
                notification = db.query(UserNotification).filter_by(
                    meeting_id=meeting.id, user_id=recipient.id, kind="meeting_reminder"
                ).first()
                if notification is None:
                    notification = UserNotification(
                        user_id=recipient.id,
                        meeting_id=meeting.id,
                        kind="meeting_reminder",
                        title=f"Meeting in 5 minutes: {meeting.title}",
                        body=meeting.agenda or "Your scheduled meeting is about to start.",
                        scheduled_at=scheduled_at,
                    )
                    db.add(notification)
                    try:
                        db.commit()
                    except IntegrityError:
                        db.rollback()
                        notification = db.query(UserNotification).filter_by(
                            meeting_id=meeting.id, user_id=recipient.id, kind="meeting_reminder"
                        ).first()
                email_enabled = settings.SMTP_FROM_EMAIL and (settings.SMTP_HOST or settings.SENDGRID_API_KEY)
                if notification and notification.email_sent_at is None and email_enabled:
                    try:
                        _send_email(recipient.email, meeting, scheduled_at)
                        notification.email_sent_at = now
                        db.commit()
                    except Exception:
                        db.rollback()
                        logger.exception("Could not email meeting reminder for meeting %s", meeting.id)


async def reminder_loop() -> None:
    settings = get_settings()
    while True:
        try:
            await asyncio.to_thread(dispatch_due_reminders)
        except Exception:
            logger.exception("Meeting reminder dispatcher failed")
        await asyncio.sleep(max(10, settings.REMINDER_POLL_SECONDS))

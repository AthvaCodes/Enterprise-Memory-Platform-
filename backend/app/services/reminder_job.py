"""One-shot entrypoint for a scheduled job runner such as Render Cron Jobs."""

import logging

from app.services.meeting_reminders import dispatch_due_reminders

logging.basicConfig(level=logging.INFO)

if __name__ == "__main__":
    dispatch_due_reminders()

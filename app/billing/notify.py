"""C3: emails the workspace OWNERS (the only people who manage billing) about a verified subscription change. Called by the webhook after the
change is saved. Best effort: a failed or unavailable email never affects the webhook's answer. Owners with a confirmed address only."""
from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.config import Settings
from app.email import templates
from app.email.audience import recipients
from app.email.sender import EmailSender, send_safely
from app.models.enums import Role
from app.models.identity import Workspace


def queue_billing_emails(db: Session, settings: Settings, sender: EmailSender, background: BackgroundTasks, notices: list) -> int:
    if not notices or not sender.available or not settings.frontend_url:
        return 0
    link, queued = settings.frontend_url.rstrip("/"), 0
    for n in notices:
        ws = db.get(Workspace, n["workspace_id"])
        if ws is None:
            continue
        for email in recipients(db, ws.id, (Role.OWNER,)):
            if n["kind"] == "payment_failed":
                msg = templates.payment_failed(settings.app_name, email, ws.name, link)
            elif n["kind"] == "plan_renewed":
                msg = templates.plan_renewed(settings.app_name, email, ws.name, n["until"])
            else:
                msg = templates.plan_ended(settings.app_name, email, ws.name, link)
            background.add_task(send_safely, sender, msg)
            queued += 1
    return queued

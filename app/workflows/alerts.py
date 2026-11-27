"""B6c: approval alerts. Run by the scheduler worker after each pass (never by the API). Emails a workspace's owners and admins, at most one
email each per workspace per APPROVAL_ALERT_GAP_MINUTES, saying HOW MANY AI actions wait for approval (a count, never their content).

Rules: only people who are active, hold owner/admin in an active workspace, and have a CONFIRMED address (B6a) are written to. An approval is
marked before the send, so a crash can never cause a repeat (a failed send is lost, as everywhere in B5: the page still shows the approval).
When email is off nothing is marked, so turning it on later alerts about whatever is still waiting. Only still-pending, unexpired approvals count."""
import logging
from datetime import timedelta
from typing import Callable, Dict, List

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.email import templates
from app.email.sender import EmailSender, send_safely
from app.models.base import utcnow
from app.models.enums import ApprovalStatus, Role
from app.models.identity import Membership, User, Workspace
from app.models.kernel import Approval

logger = logging.getLogger(__name__)
MAX_WORKSPACES_PER_PASS = 50


def send_approval_alerts(settings: Settings, session_factory: Callable[[], Session], sender: EmailSender) -> int:
    """Returns how many emails were handed to the sender. Never raises."""
    if not settings.approval_alerts_enabled or not sender.available or not settings.frontend_url:
        return 0
    sent = 0
    db = session_factory()
    try:
        now = utcnow()
        waiting = db.execute(select(Approval.workspace_id, func.count()).where(
            Approval.status == ApprovalStatus.PENDING, Approval.alert_sent_at.is_(None),
            (Approval.expires_at.is_(None)) | (Approval.expires_at > now)).group_by(Approval.workspace_id)
            .order_by(func.min(Approval.created_at)).limit(MAX_WORKSPACES_PER_PASS)).all()
        gap = now - timedelta(minutes=settings.approval_alert_gap_minutes)
        for ws_id, count in waiting:
            try:
                recent = db.scalar(select(func.max(Approval.alert_sent_at)).where(Approval.workspace_id == ws_id))
                if recent is not None and (recent if recent.tzinfo else recent.replace(tzinfo=now.tzinfo)) >= gap:
                    continue                                   # told recently: these join the next email
                ws = db.get(Workspace, ws_id)
                people: List[str] = []
                if ws is not None and ws.is_active:
                    people = list(db.scalars(select(User.email).join(Membership, Membership.user_id == User.id).where(
                        Membership.workspace_id == ws_id, Membership.is_active.is_(True), Membership.role.in_((Role.OWNER, Role.ADMIN)),
                        User.is_active.is_(True), User.email_verified_at.is_not(None), User.email_approvals.is_(True)).order_by(User.email)))
                marked = db.execute(update(Approval).where(
                    Approval.workspace_id == ws_id, Approval.status == ApprovalStatus.PENDING, Approval.alert_sent_at.is_(None),
                    (Approval.expires_at.is_(None)) | (Approval.expires_at > now)).values(alert_sent_at=now))
                db.commit()                                    # marked first: at most once
                if not people or not marked.rowcount:
                    continue
                for email in people:
                    if send_safely(sender, templates.approval_alert(settings.app_name, email, ws.name, marked.rowcount, settings.frontend_url.rstrip("/"))):
                        sent += 1
            except Exception as exc:                           # one workspace never stops the others
                db.rollback()
                logger.warning("Approval alert could not be sent for a workspace: %s", exc.__class__.__name__)
    except Exception as exc:
        db.rollback()
        logger.warning("Approval alerts failed: %s", exc.__class__.__name__)
    finally:
        db.close()
    return sent


def send_usage_alerts(settings: Settings, session_factory: Callable[[], Session], sender: EmailSender) -> int:
    """C3: emails owners and admins once a month at the warning level and once when the allowance is used up. Counts only, never content.
    A row in usage_alerts is written BEFORE the send (and is unique per workspace, month and level), so nobody is told twice. Never raises."""
    from sqlalchemy.exc import IntegrityError
    from app.email.audience import recipients
    from app.llm import usage as u
    from app.models.usage import AiUsageDaily, UsageAlert
    if not settings.usage_alerts_enabled or not sender.available or not settings.frontend_url:
        return 0
    sent = 0
    db = session_factory()
    try:
        today = u.today()
        period, resets = u.month_start(today).strftime("%Y-%m"), u.next_month_start(today).strftime("%d %B %Y")
        warn = settings.ai_usage_warn_percent
        ids = list(db.scalars(select(AiUsageDaily.workspace_id).where(AiUsageDaily.day >= u.month_start(today)).distinct().order_by(AiUsageDaily.workspace_id).limit(200)))
        for ws_id in ids:
            try:
                pct = u.usage_percent(db, settings, ws_id)
                if pct is None or pct < warn:
                    continue
                level = 100 if pct >= 100 else warn
                have = set(db.scalars(select(UsageAlert.level).where(UsageAlert.workspace_id == ws_id, UsageAlert.period == period)))
                if level in have or (level == warn and 100 in have):
                    continue
                db.add(UsageAlert(workspace_id=ws_id, period=period, level=level))
                try:
                    db.commit()                                # marked first: at most once, even across two workers
                except IntegrityError:
                    db.rollback()
                    continue
                ws = db.get(Workspace, ws_id)
                for email in recipients(db, ws_id, (Role.OWNER, Role.ADMIN), "usage"):
                    if send_safely(sender, templates.usage_alert(settings.app_name, email, ws.name, pct, level == 100, resets, settings.frontend_url.rstrip("/"))):
                        sent += 1
            except Exception as exc:
                db.rollback()
                logger.warning("Usage alert could not be sent for a workspace: %s", exc.__class__.__name__)
    except Exception as exc:
        db.rollback()
        logger.warning("Usage alerts failed: %s", exc.__class__.__name__)
    finally:
        db.close()
    return sent


def send_renewal_reminders(settings: Settings, session_factory: Callable[[], Session], sender: EmailSender) -> int:
    """C15: emails the confirmed OWNERS of a workspace once, RENEWAL_REMINDER_DAYS before an active paid plan renews (or ends, if it was set to end).
    Plan and date only: no price, no card detail. One reminder per period end: the row is claimed with a single conditional UPDATE BEFORE the send,
    so two workers can never both send. A workspace with no confirmed owner is skipped without being marked, so an owner who confirms inside the window
    still gets it. Only status \"active\" is covered (a trial or a past-due plan has its own wording and the failed-payment email). Never raises."""
    from datetime import timedelta, timezone
    from sqlalchemy import or_, update
    from app.email.audience import recipients
    from app.models.base import utcnow
    from app.models.billing import WorkspaceSubscription as Sub
    if not settings.renewal_reminders_enabled or not settings.billing_enabled or not sender.available or not settings.frontend_url:
        return 0
    sent = 0
    db = session_factory()
    try:
        now = utcnow()
        horizon = now + timedelta(days=settings.renewal_reminder_days)
        link = settings.frontend_url.rstrip("/")
        for row in list(db.scalars(select(Sub).where(Sub.status == "active", Sub.current_period_end.is_not(None)).order_by(Sub.current_period_end).limit(1000))):
            try:
                end_db = row.current_period_end
                end = end_db if end_db.tzinfo else end_db.replace(tzinfo=timezone.utc)
                if not now < end <= horizon:
                    continue
                if row.renewal_reminded_for is not None and row.renewal_reminded_for == end_db:
                    continue
                ws = db.get(Workspace, row.workspace_id)
                audience = recipients(db, row.workspace_id, (Role.OWNER,)) if ws is not None else []        # (recipients() also returns nobody for an inactive workspace)
                if not audience:
                    continue
                claimed = db.execute(update(Sub).where(Sub.id == row.id, or_(Sub.renewal_reminded_for.is_(None), Sub.renewal_reminded_for != end_db))
                                     .values(renewal_reminded_for=end_db)).rowcount
                db.commit()                                    # marked first: at most once, even across two workers
                if claimed != 1:
                    continue
                when = end.strftime("%d %B %Y")
                for email in audience:
                    make = templates.plan_ending_reminder if row.cancel_at_period_end else templates.plan_renewal_reminder
                    if send_safely(sender, make(settings.app_name, email, ws.name, when, link)):
                        sent += 1
            except Exception as exc:
                db.rollback()
                logger.warning("Renewal reminder could not be sent for a workspace: %s", exc.__class__.__name__)
    except Exception as exc:
        db.rollback()
        logger.warning("Renewal reminders failed: %s", exc.__class__.__name__)
    finally:
        db.close()
    return sent

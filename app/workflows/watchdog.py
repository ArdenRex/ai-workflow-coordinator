"""C4: tells the OPERATOR when the scheduler worker stops, and when it recovers.

Run it from anything that is not the worker (a cron job, a second small service, a scheduled CI job): `python -m app.workflows.watchdog`.
Exit code 0 = the worker is running, 1 = stale or never reported (so a plain cron monitor works too). With OPERATOR_ALERT_EMAIL and email set up
it also writes to you: once when the worker goes down, a reminder every WATCHDOG_REPEAT_MINUTES while it stays down, and once when it recovers.
The message holds only the state and the last beat time. No customer data. The outage is remembered in `operator_alerts`."""
import sys
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.email import templates
from app.email.sender import EmailSender, build_sender, send_safely
from app.models.base import utcnow
from app.models.operator_alert import OperatorAlert
from app.models.scheduler import GRACE_PASSES, WORKER_NAME, SchedulerHeartbeat

KIND = "scheduler_down"


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def heartbeat_state(db: Session, now: Optional[datetime] = None) -> Tuple[str, Optional[datetime]]:
    """("running" | "stale" | "never", last beat). Same rule as the workspace scheduler endpoint: three of the worker's own intervals."""
    row = db.scalar(select(SchedulerHeartbeat).where(SchedulerHeartbeat.name == WORKER_NAME))
    if row is None:
        return "never", None
    beat = _aware(row.beat_at)
    fresh = ((_aware(now) if now else utcnow()) - beat).total_seconds() <= GRACE_PASSES * row.interval_seconds
    return ("running" if fresh else "stale"), beat


def check(settings: Settings, session_factory: Callable[[], Session], sender: EmailSender, now: Optional[datetime] = None) -> str:
    """Returns the state. Writes to the operator on a change or a reminder. Never raises."""
    now = now or utcnow()
    db = None
    try:
        db = session_factory()
        state, beat = heartbeat_state(db, now)
        to = settings.operator_alert_email
        mailable = bool(to) and sender.available
        row = db.scalar(select(OperatorAlert).where(OperatorAlert.kind == KIND))
        if state == "running":
            if row is not None:
                db.delete(row)
                db.commit()
                if mailable:
                    send_safely(sender, templates.worker_recovered(settings.app_name, to))
            return state
        due = row is None or _aware(row.last_sent_at) <= now - timedelta(minutes=settings.watchdog_repeat_minutes)
        if due:
            if row is None:
                db.add(OperatorAlert(kind=KIND, last_sent_at=now))
            else:
                row.last_sent_at = now
            db.commit()                                         # recorded before sending: at most once per gap
            if mailable:
                send_safely(sender, templates.worker_down(settings.app_name, to, state, beat.strftime("%Y-%m-%d %H:%M UTC") if beat else None))
        return state
    except Exception:
        if db is not None:
            db.rollback()
        return "unknown"
    finally:
        if db is not None:
            db.close()


def main() -> int:
    from app.database import get_session_factory
    settings = get_settings()
    state = check(settings, get_session_factory(), build_sender(settings))
    print(f"scheduler worker: {state}")
    return 0 if state == "running" else 1


if __name__ == "__main__":
    sys.exit(main())

"""A7b: the scheduler worker. A separate process that calls the scheduler on a timer, so recurring tasks run by themselves.

    python -m app.workflows.ticker           # loop: one pass every SCHEDULER_INTERVAL_SECONDS (default 60) until stopped
    python -m app.workflows.ticker --once    # one pass, then exit (for a platform cron job)

Why a worker and not a web route: it adds no network surface, needs no shared secret and no long-lived token. It reads the
same database the API uses and calls the SAME `Scheduler.tick` the admin's "Run due tasks now" button calls, so nothing new
can run: every schedule still fires and drives AS the admin who armed it, with that person's CURRENT role re-read from the
database each time (a removed or demoted admin's schedules switch themselves off), and every step still goes through the
agent run, policy, approval and audit path.

Isolation: a pass finds the workspaces that have something to do and ticks them ONE AT A TIME, each with its own database
session and its own model credentials, so one tenant's schedules, runs and errors never touch another's. A workspace with no
usable model key is skipped for that pass and its tasks stay "Due"; nothing is half-started. One failing workspace never
stops the others. Work per pass is bounded (SCHEDULER_MAX_WORKSPACES, plus the existing per-tick limits).

Run exactly ONE worker per database. Two would not start a slot twice (the schedule advances with a compare-and-swap), but they
could both try to drive the same run. Logs and the returned summary hold counts and fixed codes only, never content.
"""
import argparse
import logging
import signal
import threading
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.registry import AgentRegistry
from app.api.workflows import _engine, _wf
from app.config import Settings, get_settings
from app.database import get_session_factory
from app.llm import errors as llm_errors
from app.llm import usage as llm_usage
from app.llm.credentials import workspace_llm
from app.models.base import utcnow
from app.models.enums import WorkflowRunStatus as R
from app.models.scheduler import WORKER_NAME, SchedulerHeartbeat
from app.models.workflows import WorkflowRunRecord, WorkflowScheduleRecord
from app.workflows.alerts import send_approval_alerts, send_renewal_reminders, send_usage_alerts
from app.workflows.scheduler import Scheduler

logger = logging.getLogger(__name__)


@dataclass
class PassResult:
    workspaces: int = 0
    fired: int = 0
    skipped: int = 0
    disabled: int = 0
    driven: int = 0
    no_model: int = 0                                         # workspaces skipped because no model key could be used
    over_budget: int = 0                                      # workspaces skipped because their monthly AI allowance is used up (B3)
    errors: Dict[str, int] = field(default_factory=dict)      # fixed code -> count


def _add(out: Dict[str, int], code: str, n: int = 1) -> None:
    out[code] = out.get(code, 0) + n


def workspaces_with_work(db: Session, svc, limit: int) -> List[str]:
    """Workspaces with a due schedule or a scheduled/event run still pending or running, oldest work first, at most `limit`."""
    now = svc.now()
    due = db.execute(select(WorkflowScheduleRecord.workspace_id, WorkflowScheduleRecord.next_fire_at).where(
        WorkflowScheduleRecord.enabled.is_(True), WorkflowScheduleRecord.next_fire_at <= now)
        .order_by(WorkflowScheduleRecord.next_fire_at)).all()
    live = db.execute(select(WorkflowRunRecord.workspace_id, WorkflowRunRecord.created_at).where(
        WorkflowRunRecord.trigger_type.in_(("schedule", "event")), WorkflowRunRecord.status.in_((R.PENDING, R.RUNNING)))
        .order_by(WorkflowRunRecord.created_at)).all()
    seen: List[str] = []
    for ws_id, _ in sorted([*due, *live], key=lambda r: str(r[1])):
        if ws_id not in seen:
            seen.append(ws_id)
    return seen[:limit]


def run_pass(settings: Settings, session_factory: Callable[[], Session], agents: AgentRegistry, tools,
             llm_for: Callable[..., AbstractContextManager] = workspace_llm) -> PassResult:
    """One pass over every workspace that has work. Never raises for a workspace-level failure."""
    out = PassResult()
    db = session_factory()
    try:
        ids = workspaces_with_work(db, _wf(db, settings, agents), settings.scheduler_max_workspaces)
    finally:
        db.close()
    for ws_id in ids:
        db = session_factory()
        try:
            svc = _wf(db, settings, agents)
            if llm_usage.blocked_scope(db, settings, ws_id, llm_usage.source_for(db, ws_id)) is not None:
                out.over_budget += 1                          # tasks stay "Due": nothing is fired just to fail on the first model call
                continue
            with llm_for(db, settings, ws_id) as llm:
                t = Scheduler(db, svc, _engine(db, settings, agents, tools, llm, svc), settings).tick(drive=True, workspace_id=ws_id)
            out.workspaces += 1
            out.fired += t.fired; out.skipped += t.skipped; out.disabled += t.disabled; out.driven += t.driven
            for code, n in t.errors.items():
                _add(out.errors, code, n)
        except llm_errors.LLMError:
            db.rollback()
            out.no_model += 1
        except Exception as exc:                              # one workspace must never stop the others
            db.rollback()
            _add(out.errors, getattr(exc, "code", None) or "unexpected")
            logger.warning("Scheduler worker could not serve a workspace: %s", exc.__class__.__name__)
        finally:
            db.close()
    return out


def record_heartbeat(settings: Settings, session_factory: Callable[[], Session]) -> None:
    """Refreshes the one heartbeat row after a pass (also an idle one). Never raises: a failed write must not stop the worker."""
    db = session_factory()
    try:
        row = db.scalar(select(SchedulerHeartbeat).where(SchedulerHeartbeat.name == WORKER_NAME))
        if row is None:
            db.add(SchedulerHeartbeat(name=WORKER_NAME, beat_at=utcnow(), interval_seconds=settings.scheduler_interval_seconds))
        else:
            row.beat_at, row.interval_seconds = utcnow(), settings.scheduler_interval_seconds
        db.commit()
    except Exception as exc:
        db.rollback()
        logger.warning("Scheduler heartbeat could not be written: %s", exc.__class__.__name__)
    finally:
        db.close()


def _log(out: PassResult) -> None:
    if out.workspaces or out.no_model or out.over_budget or out.errors:
        logger.info("Scheduler pass: %d workspaces, %d fired, %d driven, %d skipped, %d disabled, %d without a model, %d over budget, errors=%s",
                    out.workspaces, out.fired, out.driven, out.skipped, out.disabled, out.no_model, out.over_budget, out.errors or "none")


def serve(settings: Optional[Settings] = None, *, stop: Optional[threading.Event] = None, once: bool = False) -> PassResult:
    """Builds the same tool and agent registries the API uses, then runs passes until `stop` is set (or once)."""
    from app.agents.starter import build_agent_registry
    from app.runtime import build_runtime
    settings = settings or get_settings()
    stop = stop or threading.Event()
    from app.observability import init_error_tracking
    init_error_tracking(settings, "worker")
    tools, connectors = build_runtime(settings)
    agents = build_agent_registry(tools)
    last = PassResult()
    from app.email.sender import build_sender
    sender = build_sender(settings)
    try:
        while True:
            try:
                last = run_pass(settings, get_session_factory(), agents, tools)
                _log(last)
                send_approval_alerts(settings, get_session_factory(), sender)      # B6c: counts only, never raises
                send_usage_alerts(settings, get_session_factory(), sender)         # C3: allowance warnings, once a month per level, never raises
                send_renewal_reminders(settings, get_session_factory(), sender)    # C15: owners, once before a paid plan renews or ends, never raises
                record_heartbeat(settings, get_session_factory())      # only after a pass that completed, so a failing worker goes quiet
            except Exception as exc:                          # a bad pass (e.g. the database was briefly down) must not end the worker
                logger.warning("Scheduler pass failed: %s", exc.__class__.__name__)
            if once or stop.wait(settings.scheduler_interval_seconds):
                return last
    finally:
        connectors.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="AI OS scheduler worker")
    parser.add_argument("--once", action="store_true", help="run one pass and exit")
    args = parser.parse_args(argv)
    from app.logging_config import configure_logging
    settings = get_settings()
    configure_logging(settings.log_level)
    stop = threading.Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stop.set())
    logger.info("Scheduler worker started (%s)", "one pass" if args.once else f"every {settings.scheduler_interval_seconds}s")
    serve(settings, stop=stop, once=args.once)
    logger.info("Scheduler worker stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

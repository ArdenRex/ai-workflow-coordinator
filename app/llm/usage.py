"""B3: AI usage metering and caps. Counts only: no prompt, completion or name ever touches these tables.

Two caps, both per workspace and per UTC calendar month, counted in tokens (input + output; the provider's own count):
  * the PLATFORM cap (AI_PLATFORM_MONTHLY_CAP_UNITS, set by the operator) limits what a workspace may use of the operator's model key;
    a workspace that brings its own key is not limited by it, because it costs the operator nothing;
  * the WORKSPACE cap (set by that workspace's admins) limits everything the workspace uses, on either key.
The check runs BEFORE a call and the count is added AFTER it, so a call already in flight when the cap is crossed may overshoot by
at most one call's size (bounded by llm_max_input_chars and llm_max_output_tokens). Tokens are not money: prices differ per provider and model.
"""
from datetime import date, datetime, timezone
from typing import Dict, Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.billing.plan import platform_cap_units as plan_cap
from app.config import Settings
from app.llm.errors import LLMBudgetExceededError
from app.models.credentials import Credential
from app.models.usage import AiUsageDaily, WorkspaceAiLimit

LLM_PROVIDER = "llm"


def today() -> date:
    return datetime.now(timezone.utc).date()


def month_start(d: Optional[date] = None) -> date:
    d = d or today()
    return d.replace(day=1)


def next_month_start(d: Optional[date] = None) -> date:
    m = month_start(d)
    return date(m.year + 1, 1, 1) if m.month == 12 else date(m.year, m.month + 1, 1)


def source_for(db: Session, workspace_id: str) -> str:
    """\"workspace\" when the workspace has its own active model key, else \"platform\". Reads a row count only; no secret is opened."""
    own = db.scalar(select(Credential.id).where(Credential.workspace_id == workspace_id, Credential.provider == LLM_PROVIDER,
                                                Credential.is_active.is_(True)).limit(1))
    return "workspace" if own else "platform"


def record_usage(db: Session, workspace_id: str, source: str, *, input_units: int = 0, output_units: int = 0, ok: bool = True) -> None:
    """Adds one call to today's row. Does not commit (the caller's commit makes it atomic with the call's audit event)."""
    day = today()

    def find() -> Optional[AiUsageDaily]:
        return db.scalar(select(AiUsageDaily).where(AiUsageDaily.workspace_id == workspace_id, AiUsageDaily.day == day,
                                                    AiUsageDaily.source == source))
    row = find()
    if row is None:
        try:
            with db.begin_nested():
                row = AiUsageDaily(workspace_id=workspace_id, day=day, source=source, calls=0, failed_calls=0, input_units=0, output_units=0)
                db.add(row)
                db.flush()
        except IntegrityError:                                # another worker created it first
            row = find()
    if row is None:
        return
    row.calls = (row.calls or 0) + 1
    if not ok:
        row.failed_calls = (row.failed_calls or 0) + 1
    row.input_units = (row.input_units or 0) + max(0, int(input_units))
    row.output_units = (row.output_units or 0) + max(0, int(output_units))


def month_totals(db: Session, workspace_id: str, d: Optional[date] = None) -> Dict[str, Dict[str, int]]:
    """{"platform": {...}, "workspace": {...}} for the month holding `d`. Always both keys."""
    start, end = month_start(d), next_month_start(d)
    out = {s: {"calls": 0, "failed_calls": 0, "units": 0} for s in ("platform", "workspace")}
    rows = db.execute(select(AiUsageDaily.source, func.sum(AiUsageDaily.calls), func.sum(AiUsageDaily.failed_calls),
                             func.sum(AiUsageDaily.input_units + AiUsageDaily.output_units))
                      .where(AiUsageDaily.workspace_id == workspace_id, AiUsageDaily.day >= start, AiUsageDaily.day < end)
                      .group_by(AiUsageDaily.source)).all()
    for src, calls, failed, units in rows:
        if src in out:
            out[src] = {"calls": int(calls or 0), "failed_calls": int(failed or 0), "units": int(units or 0)}
    return out


def workspace_cap(db: Session, workspace_id: str) -> Optional[int]:
    return db.scalar(select(WorkspaceAiLimit.monthly_cap_units).where(WorkspaceAiLimit.workspace_id == workspace_id))


def platform_cap(db: Session, settings: Settings, workspace_id: str) -> Optional[int]:
    return plan_cap(db, settings, workspace_id)       # B4: depends on the workspace's plan when billing is on


def blocked_scope(db: Session, settings: Settings, workspace_id: str, source: str) -> Optional[str]:
    """None when a call may go ahead, else the cap that stops it: \"workspace\" or \"platform\" (the workspace's own cap wins a tie)."""
    totals = month_totals(db, workspace_id)
    wcap = workspace_cap(db, workspace_id)
    if wcap is not None and totals["platform"]["units"] + totals["workspace"]["units"] >= wcap:
        return "workspace"
    pcap = platform_cap(db, settings, workspace_id)
    if source == "platform" and pcap is not None and totals["platform"]["units"] >= pcap:
        return "platform"
    return None


def check_budget(db: Session, settings: Settings, workspace_id: str, source: str) -> None:
    scope = blocked_scope(db, settings, workspace_id, source)
    if scope is not None:
        raise LLMBudgetExceededError(scope)


def usage_percent(db: Session, settings: Settings, workspace_id: str) -> Optional[int]:
    """How much of the tightest applicable cap this month's use has taken (0-100), or None when nothing caps this workspace. Same rule the
    usage screen shows: the workspace's own cap counts everything, the plan allowance counts only use of the operator's key."""
    source = source_for(db, workspace_id)
    totals = month_totals(db, workspace_id)
    p, w = totals["platform"]["units"], totals["workspace"]["units"]
    wcap, pcap = workspace_cap(db, workspace_id), platform_cap(db, settings, workspace_id)
    shares = []
    if wcap:
        shares.append((p + w) * 100 // wcap)
    if pcap and source == "platform":
        shares.append(p * 100 // pcap)
    if blocked_scope(db, settings, workspace_id, source) is not None:
        return 100
    return min(max(shares), 100) if shares else None

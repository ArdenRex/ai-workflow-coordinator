"""B3: AI usage and caps for one workspace. Counts only (calls and tokens), never prompts or answers.

GET /workspaces/{id}/ai-usage          this UTC month: used, caps, status, a day-by-day series and last month's total. `audit:read` (admin, owner).
PUT /workspaces/{id}/ai-usage/limit    set or clear the workspace's own monthly cap. `policy:update` (admin, owner); the change is audited.
The operator's platform cap is read-only here: it is set by AI_PLATFORM_MONTHLY_CAP_UNITS, not by a workspace.
"""
from datetime import date, timedelta
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.identity.context import WorkspaceContext, require_permission
from app.kernel.audit import record_event
from app.llm import usage as u
from app.models.usage import AiUsageDaily, WorkspaceAiLimit

router = APIRouter(prefix="/workspaces/{workspace_id}/ai-usage", tags=["ai-usage"])
MIN_CAP, MAX_CAP = 1_000, 10_000_000_000


class DayView(BaseModel):
    day: date
    units: int
    calls: int


class UsageView(BaseModel):
    month: str
    resets_on: date
    source: Literal["platform", "workspace"]
    platform_units: int
    own_key_units: int
    total_units: int
    calls: int
    failed_calls: int
    platform_cap_units: Optional[int]
    workspace_cap_units: Optional[int]
    status: Literal["ok", "warning", "blocked"]
    blocked_by: Optional[Literal["platform", "workspace"]]
    percent: Optional[int]
    days: List[DayView]
    last_month_units: int


class LimitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    monthly_cap_units: Optional[int] = Field(default=None, ge=MIN_CAP, le=MAX_CAP)    # null clears the cap


def _view(db: Session, settings: Settings, workspace_id: str) -> UsageView:
    today = u.today()
    totals = u.month_totals(db, workspace_id, today)
    p, w = totals["platform"], totals["workspace"]
    total = p["units"] + w["units"]
    source = u.source_for(db, workspace_id)
    wcap, pcap = u.workspace_cap(db, workspace_id), u.platform_cap(db, settings, workspace_id)
    blocked = u.blocked_scope(db, settings, workspace_id, source)
    shares = []
    if wcap:
        shares.append(total * 100 // wcap)
    if pcap and source == "platform":
        shares.append(p["units"] * 100 // pcap)
    percent = min(max(shares), 100) if shares else None
    status = "blocked" if blocked else ("warning" if percent is not None and percent >= settings.ai_usage_warn_percent else "ok")
    start, end = u.month_start(today), u.next_month_start(today)
    series = db.execute(select(AiUsageDaily.day, func.sum(AiUsageDaily.input_units + AiUsageDaily.output_units), func.sum(AiUsageDaily.calls))
                        .where(AiUsageDaily.workspace_id == workspace_id, AiUsageDaily.day >= start, AiUsageDaily.day < end)
                        .group_by(AiUsageDaily.day).order_by(AiUsageDaily.day)).all()
    prev = u.month_totals(db, workspace_id, start - timedelta(days=1))
    return UsageView(month=start.strftime("%Y-%m"), resets_on=end, source=source, platform_units=p["units"], own_key_units=w["units"],
                     total_units=total, calls=p["calls"] + w["calls"], failed_calls=p["failed_calls"] + w["failed_calls"],
                     platform_cap_units=pcap, workspace_cap_units=wcap, status=status, blocked_by=blocked, percent=percent,
                     days=[DayView(day=d, units=int(n or 0), calls=int(c or 0)) for d, n, c in series],
                     last_month_units=prev["platform"]["units"] + prev["workspace"]["units"])


@router.get("", response_model=UsageView)
def get_usage(ctx: WorkspaceContext = Depends(require_permission("audit:read")), db: Session = Depends(get_db),
              settings: Settings = Depends(get_settings)) -> UsageView:
    return _view(db, settings, ctx.workspace.id)


@router.put("/limit", response_model=UsageView)
def set_limit(body: LimitRequest, ctx: WorkspaceContext = Depends(require_permission("policy:update")),
              db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> UsageView:
    row = db.scalar(select(WorkspaceAiLimit).where(WorkspaceAiLimit.workspace_id == ctx.workspace.id))
    before = row.monthly_cap_units if row else None
    if row is None:
        row = WorkspaceAiLimit(workspace_id=ctx.workspace.id)
        db.add(row)
    row.monthly_cap_units, row.updated_by = body.monthly_cap_units, ctx.user.id
    record_event(db, workspace_id=ctx.workspace.id, event_type="ai.limit_changed", actor=ctx.user.id,
                 payload={"from": before, "to": body.monthly_cap_units})
    db.commit()
    return _view(db, settings, ctx.workspace.id)

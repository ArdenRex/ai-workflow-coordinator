"""B3: AI usage metering and per-workspace caps.

`ai_usage_daily`: one row per workspace, UTC day and source ("platform" = the operator's model key, "workspace" = the workspace's own key).
It holds only counts: calls, failed calls and token totals. Never a prompt, a completion, a name or any other content.
`workspace_ai_limits`: at most one row per workspace, the optional monthly cap its admins set for themselves.
Token columns are called *_units so they never look like secrets to the export and log guards.
"""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin

SOURCES = ("platform", "workspace")


class AiUsageDaily(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "ai_usage_daily"
    __table_args__ = (UniqueConstraint("workspace_id", "day", "source", name="uq_ai_usage_daily_ws_day_source"),)

    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    day: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(16))
    calls: Mapped[int] = mapped_column(Integer, default=0)
    failed_calls: Mapped[int] = mapped_column(Integer, default=0)
    input_units: Mapped[int] = mapped_column(BigInteger, default=0)
    output_units: Mapped[int] = mapped_column(BigInteger, default=0)


class WorkspaceAiLimit(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workspace_ai_limits"

    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), unique=True, index=True)
    monthly_cap_units: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)   # None = no workspace cap
    updated_by: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)


class UsageAlert(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """B6/C3: which allowance emails were already sent, one row per workspace, month ("YYYY-MM") and level (the warning percent, or 100).
    Holds no address and no content; it only stops the same email going out twice in a month."""
    __tablename__ = "usage_alerts"
    __table_args__ = (UniqueConstraint("workspace_id", "period", "level", name="uq_usage_alerts_ws_period_level"),)

    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), index=True)
    period: Mapped[str] = mapped_column(String(7))
    level: Mapped[int] = mapped_column(Integer)

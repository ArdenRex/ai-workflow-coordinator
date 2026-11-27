"""B4: one subscription state row per workspace. Written ONLY by the verified Polar webhook; nothing a browser sends can set it.
Holds Polar's ids and the plan state, never a card number or any payment detail (those stay with Polar)."""
from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class WorkspaceSubscription(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "workspace_subscriptions"

    workspace_id: Mapped[str] = mapped_column(String(36), ForeignKey("workspaces.id"), unique=True, index=True)
    polar_customer_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    polar_subscription_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    status: Mapped[str] = mapped_column(String(24))
    current_period_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    cancel_at_period_end: Mapped[bool] = mapped_column(Boolean, default=False)
    renewal_reminded_for: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)   # C15: the period end the owners were last reminded about (one reminder per period)
    source_modified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)   # Polar's own timestamp: older events are ignored

"""B4: a workspace's plan. "paid" only while the webhook-recorded subscription is in a paid status; everything else is "free".
Unknown or missing state is free: the safe direction when anything is unclear."""
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models.billing import WorkspaceSubscription

PAID_STATUSES = {"active", "trialing", "past_due"}      # past_due: Polar is still retrying the card, so access continues and the page says so
KNOWN_STATUSES = {"incomplete", "incomplete_expired", "trialing", "active", "past_due", "canceled", "unpaid", "revoked"}


def subscription(db: Session, workspace_id: str) -> Optional[WorkspaceSubscription]:
    return db.scalar(select(WorkspaceSubscription).where(WorkspaceSubscription.workspace_id == workspace_id))


def is_paid(db: Session, workspace_id: str) -> bool:
    row = subscription(db, workspace_id)
    return bool(row and row.status in PAID_STATUSES)


def plan_for(db: Session, settings: Settings, workspace_id: str) -> str:
    return "paid" if settings.billing_enabled and is_paid(db, workspace_id) else "free"


def platform_cap_units(db: Session, settings: Settings, workspace_id: str) -> Optional[int]:
    """Monthly tokens on the platform key. Billing off: the single operator cap. Billing on: the free or the paid cap. None = no cap."""
    if not settings.billing_enabled:
        return settings.ai_platform_monthly_cap_units or None
    cap = settings.ai_paid_monthly_cap_units if is_paid(db, workspace_id) else settings.ai_free_monthly_cap_units
    return cap or None

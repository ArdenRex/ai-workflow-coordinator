"""B4: applies a VERIFIED Polar subscription event to the workspace it names. The only writer of workspace_subscriptions.

A workspace is found by the Polar customer's external id (we set it to the workspace id at checkout), falling back to the checkout metadata.
Anything unexpected (other product, unknown workspace, unknown status, an older event than the one stored) is ignored with a fixed outcome:
the endpoint still answers 200 so Polar does not retry it for days, and nothing is granted."""
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.billing.plan import KNOWN_STATUSES, PAID_STATUSES, subscription
from app.config import Settings
from app.kernel.audit import record_event
from app.models.billing import WorkspaceSubscription
from app.models.identity import Workspace


def _dt(v: Any) -> Optional[datetime]:
    if not isinstance(v, str) or not v:
        return None
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _str(v: Any, n: int = 64) -> Optional[str]:
    return v[:n] if isinstance(v, str) and v else None


def _aware(d: Optional[datetime]) -> Optional[datetime]:
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def apply_event(db: Session, settings: Settings, event: Any, notices: Optional[list] = None) -> str:
    """Returns a fixed outcome word. Commits only when state changed."""
    if not isinstance(event, dict) or not isinstance(event.get("type"), str) or not event["type"].startswith("subscription."):
        return "ignored_event"
    data = event.get("data")
    if not isinstance(data, dict):
        return "ignored_event"
    product = _str(data.get("product_id")) or _str((data.get("product") or {}).get("id") if isinstance(data.get("product"), dict) else None)
    if product != (settings.polar_product_id or "").strip():
        return "ignored_product"
    status = data.get("status")
    if status not in KNOWN_STATUSES:
        return "ignored_status"
    customer = data.get("customer") if isinstance(data.get("customer"), dict) else {}
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    ws_id = _str(customer.get("external_id"), 36) or _str(meta.get("workspace_id"), 36)
    ws = db.get(Workspace, ws_id) if ws_id else None
    if ws is None:
        return "ignored_workspace"
    modified = _dt(data.get("modified_at"))
    row = subscription(db, ws.id)
    if row is not None and modified and row.source_modified_at and modified < row.source_modified_at.replace(tzinfo=row.source_modified_at.tzinfo or timezone.utc):
        return "ignored_stale"
    before = row.status if row else None
    old_end = _aware(row.current_period_end) if row else None
    if row is None:
        row = WorkspaceSubscription(workspace_id=ws.id, status=status)
        db.add(row)
    row.status = status
    row.polar_customer_id = _str(customer.get("id")) or row.polar_customer_id
    row.polar_subscription_id = _str(data.get("id")) or row.polar_subscription_id
    row.current_period_end = _dt(data.get("current_period_end"))
    row.cancel_at_period_end = bool(data.get("cancel_at_period_end"))
    row.source_modified_at = modified or row.source_modified_at
    record_event(db, workspace_id=ws.id, event_type="billing.subscription_changed", actor=None,
                 payload={"from": before, "to": status, "paid": status in PAID_STATUSES})
    if notices is not None:                                  # C3: what the owners should hear about (decided here, sent by the caller after the commit)
        new_end = _aware(row.current_period_end)
        if status == "past_due" and before != "past_due":
            notices.append({"workspace_id": ws.id, "kind": "payment_failed"})
        elif status in PAID_STATUSES and before in PAID_STATUSES and old_end and new_end and new_end > old_end:
            notices.append({"workspace_id": ws.id, "kind": "plan_renewed", "until": new_end.strftime("%d %B %Y")})
        elif before in PAID_STATUSES and status not in PAID_STATUSES:
            notices.append({"workspace_id": ws.id, "kind": "plan_ended"})
    db.commit()
    return "applied"

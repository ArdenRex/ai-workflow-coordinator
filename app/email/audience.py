"""C3: who may be written to about a workspace. Only active people with a CONFIRMED address (B6a) and one of the given roles."""
from typing import Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import Role
from app.models.identity import Membership, User, Workspace


def recipients(db: Session, workspace_id: str, roles: Iterable[Role], kind: Optional[str] = None) -> List[str]:
    """`kind="usage"` leaves out people who switched allowance alerts off (C10). No kind = no switch (payment emails). Approval alerts apply their own switch in alerts.py."""
    ws = db.get(Workspace, workspace_id)
    if ws is None or not ws.is_active:
        return []
    q = select(User.email).join(Membership, Membership.user_id == User.id).where(
        Membership.workspace_id == workspace_id, Membership.is_active.is_(True), Membership.role.in_(tuple(roles)),
        User.is_active.is_(True), User.email_verified_at.is_not(None))
    if kind == "usage":
        q = q.where(User.email_usage.is_(True))
    elif kind is not None:
        raise ValueError("unknown alert kind")
    return list(db.scalars(q.order_by(User.email)))

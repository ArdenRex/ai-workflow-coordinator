"""WorkspaceContext: who is calling, in which workspace, as what role -> kernel Principal."""
from dataclasses import dataclass
from typing import FrozenSet, Optional

import logging

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import Settings, get_settings
from app.database import get_db
from app.identity.roles import permissions_for
from app.kernel.permissions import Principal
from app.models.enums import Role
from app.models.identity import Membership, User, Workspace
from app.security import workspace_limits as limits
from app.security.confirmed_email import MESSAGE as CONFIRM_MESSAGE, enforcing, needs_confirmed_email

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class WorkspaceContext:
    user: User
    workspace: Workspace
    membership: Membership

    @property
    def role(self) -> Role:
        return self.membership.role

    @property
    def permissions(self) -> FrozenSet[str]:
        return permissions_for(self.role)

    def principal(self, *, agent: Optional[str] = None,
                  agent_scope: Optional[FrozenSet[str]] = None) -> Principal:
        """The only way request identity becomes a kernel Principal."""
        return Principal(user_id=self.user.id, workspace_id=self.workspace.id,
                         permissions=self.permissions, agent=agent, agent_scope=agent_scope)


def load_context(db: Session, user: User, workspace_id: str) -> WorkspaceContext | None:
    row = db.execute(
        select(Membership, Workspace).join(Workspace, Workspace.id == Membership.workspace_id)
        .where(Membership.workspace_id == workspace_id, Membership.user_id == user.id,
               Membership.is_active.is_(True), Workspace.is_active.is_(True))).first()
    return WorkspaceContext(user, row[1], row[0]) if row else None


def get_workspace_context(workspace_id: str, request: Request, user: User = Depends(get_current_user),
                          db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> WorkspaceContext:
    """Any route with a {workspace_id} path parameter. Non-member, inactive membership,
    inactive workspace and nonexistent workspace all look identical (404): no existence leak."""
    ctx = load_context(db, user, workspace_id)
    if ctx is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Workspace not found")
    kind = "read" if request.method in limits.READ_METHODS else "write"      # C5: counted only for real members, never for outsiders
    # C13: the person's own window comes first, so a noisy member's refused requests never use up the workspace's allowance for everyone else
    wait = limits.LIMITER.hit(f"{ctx.workspace.id}:{user.id}", f"person-{kind}", settings.person_max_reads_per_minute if kind == "read" else settings.person_max_writes_per_minute)
    if wait is not None:
        logger.warning("User %s is over their %s request limit in workspace %s", user.id, kind, ctx.workspace.id)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "You are sending requests too fast. Please wait a moment and try again.",
                            headers={"Retry-After": str(wait)})
    wait = limits.LIMITER.hit(ctx.workspace.id, kind, settings.workspace_max_reads_per_minute if kind == "read" else settings.workspace_max_writes_per_minute)
    if wait is not None:
        logger.warning("Workspace %s is over its %s request limit", ctx.workspace.id, kind)
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "This workspace is sending requests too fast. Please wait a moment and try again.",
                            headers={"Retry-After": str(wait)})
    if user.email_verified_at is None and needs_confirmed_email(request.method, request.url.path, user.id) and enforcing(settings, request):
        raise HTTPException(status.HTTP_403_FORBIDDEN, CONFIRM_MESSAGE)           # C12: only for a real member, after the workspace checks
    return ctx


def require_permission(permission: str):
    def dep(ctx: WorkspaceContext = Depends(get_workspace_context)) -> WorkspaceContext:
        if not ctx.principal().can(permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient permissions")
        return ctx
    return dep

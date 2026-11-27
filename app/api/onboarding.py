"""C6: what a new workspace has already done, for the Home "Getting started" checklist.

GET /workspaces/{id}/onboarding   four yes/no answers and nothing else (no names, counts, ids or addresses).
Each answer is shown only to a role that could already see that area; otherwise it is null ("unknown"), so this route
never tells someone anything their role could not already read. It is read-only and never changes anything.
"""
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.identity.context import WorkspaceContext, get_workspace_context
from app.models.base import utcnow
from app.models.credentials import Credential
from app.models.identity import Membership
from app.models.invite import WorkspaceInvite
from app.models.orchestration import PlanRecord
from app.models.policy import WorkspacePolicyRecord

router = APIRouter(prefix="/workspaces/{workspace_id}/onboarding", tags=["onboarding"])


class OnboardingView(BaseModel):
    has_system: Optional[bool] = None      # an active connected business system (needs connection:read)
    has_rule: Optional[bool] = None        # the AI rules were saved at least once (needs policy:read)
    has_goal: Optional[bool] = None        # at least one goal was given to the AI (needs agent:run)
    has_teammate: Optional[bool] = None    # another active member, or a pending invitation (needs member:manage)


def _exists(db: Session, q) -> bool:
    return db.execute(select(func.count()).select_from(q.subquery())).scalar_one() > 0


@router.get("", response_model=OnboardingView)
def onboarding(ctx: WorkspaceContext = Depends(get_workspace_context), db: Session = Depends(get_db)) -> OnboardingView:
    p, ws = ctx.principal(), ctx.workspace.id
    out = OnboardingView()
    if p.can("connection:read"):
        out.has_system = _exists(db, select(Credential.id).where(Credential.workspace_id == ws, Credential.is_active.is_(True), Credential.provider != "llm"))
    if p.can("policy:read"):
        out.has_rule = _exists(db, select(WorkspacePolicyRecord.id).where(WorkspacePolicyRecord.workspace_id == ws))
    if p.can("agent:run"):
        out.has_goal = _exists(db, select(PlanRecord.id).where(PlanRecord.workspace_id == ws))
    if p.can("member:manage"):
        others = _exists(db, select(Membership.id).where(Membership.workspace_id == ws, Membership.is_active.is_(True), Membership.user_id != ctx.user.id))
        pending = _exists(db, select(WorkspaceInvite.id).where(WorkspaceInvite.workspace_id == ws, WorkspaceInvite.accepted_at.is_(None),
                                                               WorkspaceInvite.revoked_at.is_(None), WorkspaceInvite.expires_at > utcnow()))
        out.has_teammate = others or pending
    return out

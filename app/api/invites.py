"""B6b: team invitations by email.

POST   /workspaces/{id}/invites           invite an address (`member:manage`; cannot grant a role above your own). Needs email set up.
GET    /workspaces/{id}/invites           pending invitations (`member:manage`). Never returns a token.
DELETE /workspaces/{id}/invites/{iid}     revoke a pending invitation (`member:manage`).
POST   /invites/preview                   signed in: what a link offers (workspace name, role), only if it is valid and for this account.
POST   /invites/accept                    signed in: join. One use, short life, address must match AND be confirmed (B6a).
Every outcome is audited in the workspace's activity trail."""
import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import Settings, get_settings
from app.database import get_db
from app.email import templates
from app.email.sender import send_safely
from app.identity.context import WorkspaceContext, require_permission
from app.identity.roles import outranks_or_equals
from app.identity.service import IdentityService
from app.kernel.audit import record_event
from app.models.base import utcnow
from app.models.enums import Role
from app.models.identity import Membership, User, Workspace
from app.models.invite import WorkspaceInvite
from app.schemas_workspace import MemberAdd

logger = logging.getLogger(__name__)
ws_router = APIRouter(prefix="/workspaces/{workspace_id}/invites", tags=["invites"])
router = APIRouter(prefix="/invites", tags=["invites"])

_COOLDOWN_SECONDS = 60          # one email per invited address per workspace per minute
_MAX_PENDING = 50
_BAD = HTTPException(status.HTTP_400_BAD_REQUEST, "This invitation is invalid, has expired, or was sent to a different address.")


class InviteOut(BaseModel):
    id: str
    email: str
    role: Role
    created_at: datetime
    expires_at: datetime


class TokenBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=200)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _pending(now):
    return (WorkspaceInvite.accepted_at.is_(None), WorkspaceInvite.revoked_at.is_(None), WorkspaceInvite.expires_at > now)


@ws_router.post("", response_model=InviteOut, status_code=status.HTTP_201_CREATED)
def create_invite(body: MemberAdd, request: Request, background: BackgroundTasks,
                  ctx: WorkspaceContext = Depends(require_permission("member:manage")), db: Session = Depends(get_db),
                  settings: Settings = Depends(get_settings)) -> WorkspaceInvite:
    sender = request.app.state.email_sender
    if not sender.available or not settings.frontend_url:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Invitations by email are not available right now. Add the person directly or contact support.")
    if not outranks_or_equals(ctx.role, body.role):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cannot grant a role above your own")
    email, now = body.email.strip().lower(), utcnow()
    existing = db.scalar(select(Membership.id).join(User, User.id == Membership.user_id).where(
        Membership.workspace_id == ctx.workspace.id, Membership.is_active.is_(True), User.email == email))
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT, "That person is already a member")
    last = db.scalar(select(func.max(WorkspaceInvite.created_at)).where(WorkspaceInvite.workspace_id == ctx.workspace.id, WorkspaceInvite.email == email))
    if last and _aware(last) >= now - timedelta(seconds=_COOLDOWN_SECONDS):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "An invitation was just sent to that address. Wait a minute before sending another.")
    if db.scalar(select(func.count()).where(WorkspaceInvite.workspace_id == ctx.workspace.id, *_pending(now))) >= _MAX_PENDING:
        raise HTTPException(status.HTTP_409_CONFLICT, "Too many pending invitations. Revoke some first.")
    db.execute(update(WorkspaceInvite).where(WorkspaceInvite.workspace_id == ctx.workspace.id, WorkspaceInvite.email == email,
                                             WorkspaceInvite.accepted_at.is_(None), WorkspaceInvite.revoked_at.is_(None)).values(revoked_at=now))   # a newer invite replaces older ones
    token = secrets.token_urlsafe(32)
    inv = WorkspaceInvite(workspace_id=ctx.workspace.id, email=email, role=body.role, invited_by=ctx.user.id, token_hash=_hash(token),
                          expires_at=now + timedelta(days=settings.invite_ttl_days))
    db.add(inv)
    record_event(db, workspace_id=ctx.workspace.id, event_type="invite.created", actor=ctx.user.id, payload={"role": body.role.value})   # no address in the trail
    db.commit()
    link = f"{settings.frontend_url.rstrip('/')}/accept-invite#token={token}"
    inviter = ctx.user.full_name or ctx.user.email
    background.add_task(send_safely, sender, templates.workspace_invite(settings.app_name, email, link, ctx.workspace.name, inviter, body.role.value, settings.invite_ttl_days))
    return inv


@ws_router.get("", response_model=list[InviteOut])
def list_invites(ctx: WorkspaceContext = Depends(require_permission("member:manage")), db: Session = Depends(get_db)):
    return list(db.scalars(select(WorkspaceInvite).where(WorkspaceInvite.workspace_id == ctx.workspace.id, *_pending(utcnow())).order_by(WorkspaceInvite.created_at.desc())))


@ws_router.delete("/{invite_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_invite(invite_id: str, ctx: WorkspaceContext = Depends(require_permission("member:manage")), db: Session = Depends(get_db)) -> Response:
    inv = db.scalar(select(WorkspaceInvite).where(WorkspaceInvite.id == invite_id, WorkspaceInvite.workspace_id == ctx.workspace.id,
                                                  WorkspaceInvite.accepted_at.is_(None), WorkspaceInvite.revoked_at.is_(None)))
    if inv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Invitation not found")
    inv.revoked_at = utcnow()
    record_event(db, workspace_id=ctx.workspace.id, event_type="invite.revoked", actor=ctx.user.id, payload={"invite_id": inv.id})
    db.commit()
    return Response(status_code=204)


def _usable(db: Session, token: str, user: User) -> WorkspaceInvite:
    """The invite behind a token, only if valid, for THIS account's address, and still backed by an inviter who may grant the role."""
    inv = db.scalar(select(WorkspaceInvite).where(WorkspaceInvite.token_hash == _hash(token)))
    now = utcnow()
    if inv is None or inv.accepted_at is not None or inv.revoked_at is not None or _aware(inv.expires_at) < now or inv.email != user.email:
        raise _BAD
    ws = db.get(Workspace, inv.workspace_id)
    inviter = db.scalar(select(Membership).where(Membership.workspace_id == inv.workspace_id, Membership.user_id == inv.invited_by, Membership.is_active.is_(True)))
    if ws is None or not ws.is_active or inviter is None or inviter.role not in (Role.OWNER, Role.ADMIN) or not outranks_or_equals(inviter.role, inv.role):
        raise _BAD
    if user.email_verified_at is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Confirm your email address first, then open the invitation again.")
    return inv


@router.post("/preview")
def preview(body: TokenBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    inv = _usable(db, body.token, user)
    return {"workspace_name": db.get(Workspace, inv.workspace_id).name, "role": inv.role.value}


@router.post("/accept")
def accept(body: TokenBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    inv = _usable(db, body.token, user)
    now = utcnow()
    claimed = db.execute(update(WorkspaceInvite).where(WorkspaceInvite.id == inv.id, WorkspaceInvite.accepted_at.is_(None), WorkspaceInvite.revoked_at.is_(None)).values(accepted_at=now))
    if claimed.rowcount != 1:                       # a second use of the same link, even at the same instant, loses
        db.rollback()
        raise _BAD
    m = db.scalar(select(Membership).where(Membership.workspace_id == inv.workspace_id, Membership.user_id == user.id).with_for_update())
    if m is None:
        db.add(Membership(workspace_id=inv.workspace_id, user_id=user.id, role=inv.role))
    elif not m.is_active:
        m.is_active, m.role = True, inv.role
    # already an active member: nothing changes (an invitation never changes an existing role)
    record_event(db, workspace_id=inv.workspace_id, event_type="invite.accepted", actor=user.id, payload={"user_id": user.id, "role": inv.role.value})
    db.commit()
    return {"workspace_id": inv.workspace_id, "role": (m.role if m is not None and m.is_active and m.role else inv.role).value}

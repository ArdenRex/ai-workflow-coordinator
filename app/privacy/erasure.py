"""B2: deletion.

Workspace: HARD delete. Every table that has a `workspace_id` column is emptied for that workspace, children before parents (the foreign-key
order SQLAlchemy already knows), then the workspace row itself. Found by looking at the schema, so a table added later is covered without
anyone remembering; a test fails if a new table has neither a workspace_id nor an entry in NOT_WORKSPACE_DATA.

Account: the person's row is kept but ANONYMISED (the audit trail in other workspaces must keep pointing at a valid id, and the identity
rules say history survives). Email, name and password are removed, the account is deactivated and every token revoked; the person's
memberships, private preferences, in-flight OAuth handshakes and sign-in records are deleted. Notes the person wrote into a workspace
stay with that workspace (they are the business's knowledge).
"""
from typing import Dict, List

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.database import Base
from app.models.enums import Role
from app.models.identity import AuthEvent, Membership, User, Workspace
from app.models.memory import MemoryRecord
from app.models.oauth import OAuthState
from app.models.password_reset import PasswordResetToken
from app.models.email_verification import EmailVerificationToken
from app.models.mfa import MfaBackupCode, UserMfa

import app.models  # noqa: F401

NOT_WORKSPACE_DATA = {"users", "auth_events", "workspaces", "scheduler_heartbeats", "operator_alerts", "password_reset_tokens", "email_verification_tokens", "user_mfa", "mfa_backup_codes"}     # every other table must carry workspace_id


def workspace_tables() -> List[str]:
    return [t.name for t in reversed(Base.metadata.sorted_tables) if "workspace_id" in t.c]


def delete_workspace_data(db: Session, workspace_id: str) -> Dict[str, int]:
    """Deletes the workspace and everything in it. Does not commit. Returns row counts only (never content)."""
    counts: Dict[str, int] = {}
    for t in reversed(Base.metadata.sorted_tables):
        if "workspace_id" in t.c:
            counts[t.name] = db.execute(t.delete().where(t.c.workspace_id == workspace_id)).rowcount or 0
    counts["workspaces"] = db.execute(Workspace.__table__.delete().where(Workspace.id == workspace_id)).rowcount or 0
    return counts


def sole_owner_workspaces(db: Session, user_id: str) -> List[str]:
    """Names of workspaces where this person is the only active owner (they must hand over or delete those first)."""
    out = []
    mine = db.execute(select(Workspace.id, Workspace.name).join(Membership, Membership.workspace_id == Workspace.id)
                      .where(Membership.user_id == user_id, Membership.role == Role.OWNER, Membership.is_active.is_(True), Workspace.is_active.is_(True))).all()
    for ws_id, name in mine:
        others = db.scalar(select(Membership.id).join(User, User.id == Membership.user_id).where(
            Membership.workspace_id == ws_id, Membership.role == Role.OWNER, Membership.is_active.is_(True),
            Membership.user_id != user_id, User.is_active.is_(True)).limit(1))
        if others is None:
            out.append(name)
    return out


def anonymised_email(user_id: str) -> str:
    return f"deleted-{user_id}@deleted.invalid"


def erase_account(db: Session, user: User) -> None:
    """Anonymises and deactivates the account and deletes the person's own data. Does not commit."""
    db.execute(MemoryRecord.__table__.delete().where(MemoryRecord.owner_user_id == user.id))
    db.execute(OAuthState.__table__.delete().where(OAuthState.user_id == user.id))
    db.execute(PasswordResetToken.__table__.delete().where(PasswordResetToken.user_id == user.id))
    db.execute(EmailVerificationToken.__table__.delete().where(EmailVerificationToken.user_id == user.id))
    db.execute(MfaBackupCode.__table__.delete().where(MfaBackupCode.user_id == user.id))
    db.execute(UserMfa.__table__.delete().where(UserMfa.user_id == user.id))
    db.execute(Membership.__table__.delete().where(Membership.user_id == user.id))
    db.execute(AuthEvent.__table__.delete().where(AuthEvent.user_id == user.id))
    db.execute(update(User).where(User.id == user.id).values(
        email=anonymised_email(user.id), full_name=None, password_hash=None, is_active=False, last_login_at=None,
        token_version=User.token_version + 1))

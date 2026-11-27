"""B6b: workspace invitations. Only a SHA-256 hash of the emailed token is stored; each invite works once, expires, and can only be accepted
by a signed-in person whose confirmed address is the one invited. Belongs to a workspace (deleted with it)."""
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String

from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import UUIDPrimaryKeyMixin, utcnow
from app.models.enums import Role
from app.models.base import str_enum


class WorkspaceInvite(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "workspace_invites"

    workspace_id: Mapped[str] = mapped_column(ForeignKey("workspaces.id"), index=True)
    email: Mapped[str] = mapped_column(String(320), index=True)
    role: Mapped[Role] = mapped_column(str_enum(Role), default=Role.MEMBER)
    invited_by: Mapped[str] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    accepted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

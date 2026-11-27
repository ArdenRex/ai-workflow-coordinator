"""C16: two-factor sign-in. One row per person who started setup (enabled_at is NULL until they prove a first code), plus their single-use backup
codes. The TOTP secret is stored ENCRYPTED (AES-GCM, bound to the user id); backup codes are stored only as keyed hashes. Both belong to the person and are
deleted with the account."""
from datetime import datetime
from typing import Optional

from sqlalchemy import BigInteger, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import UUIDPrimaryKeyMixin, utcnow


class UserMfa(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "user_mfa"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), unique=True, index=True)
    secret_enc: Mapped[str] = mapped_column(Text)
    enabled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    last_step: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)       # the newest 30-second step already used: a code is never accepted twice
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class MfaBackupCode(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "mfa_backup_codes"

    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

"""Request/response models for authentication endpoints."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.identity import EMAIL_RE
from app.security.passwords import WeakPasswordError, validate_password_strength


def _email(v: str) -> str:
    v = (v or "").strip().lower()
    if not EMAIL_RE.match(v) or len(v) > 320:
        raise ValueError("Invalid email address")
    return v


class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = Field(default=None, max_length=200)

    _e = field_validator("email")(_email)

    @field_validator("password")
    @classmethod
    def _strong(cls, v: str) -> str:
        try:
            return validate_password_strength(v)
        except WeakPasswordError as exc:
            raise ValueError(str(exc))

    @field_validator("full_name")
    @classmethod
    def _name(cls, v):
        v = (v or "").strip()
        return v or None


class PasswordChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(max_length=1024)
    new_password: str
    remember_me: bool = False

    @field_validator("new_password")
    @classmethod
    def _strong(cls, v: str) -> str:
        try:
            return validate_password_strength(v)
        except WeakPasswordError as exc:
            raise ValueError(str(exc))


class ForgotPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=320)

    _e = field_validator("email")(_email)


class VerifyEmailRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=200)


class ResetPasswordRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=20, max_length=200)
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _strong(cls, v: str) -> str:
        try:
            return validate_password_strength(v)
        except WeakPasswordError as exc:
            raise ValueError(str(exc))


class ActivityOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    event_type: str
    ip: Optional[str]
    created_at: datetime


class LoginRequest(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=1024)
    remember_me: bool = False


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: Optional[str]
    is_active: bool
    email_verified: bool = False
    email_confirmation_required: bool = False     # C12: true when this person's unconfirmed address currently blocks sensitive actions
    created_at: datetime


class EmailPreferences(BaseModel):
    """C10: the optional alert emails a person gets as an owner or admin. Payment-problem emails have no switch."""
    model_config = ConfigDict(from_attributes=True)
    email_approvals: bool
    email_usage: bool


class EmailPreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_approvals: Optional[bool] = None
    email_usage: Optional[bool] = None


class MfaChallenge(BaseModel):
    """C16: returned INSTEAD of a session when the person has two-factor sign-in on. Send it back with a code to /auth/login/mfa."""
    mfa_required: bool = True
    mfa_token: str
    expires_in: int


class MfaCodeLogin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mfa_token: str = Field(max_length=2000)
    code: str = Field(min_length=1, max_length=32)


class MfaStatus(BaseModel):
    enabled: bool
    pending: bool = False
    backup_codes_remaining: int = 0


class MfaPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(max_length=1024)


class MfaEnable(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=32)


class MfaPasswordCode(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(max_length=1024)
    code: str = Field(min_length=1, max_length=32)


class MfaSetup(BaseModel):
    secret: str
    otpauth_uri: str


class MfaBackupCodes(BaseModel):
    backup_codes: list

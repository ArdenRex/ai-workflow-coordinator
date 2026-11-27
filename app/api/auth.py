"""Auth endpoints: register, login, me. Workspace creation/membership arrives in 4.3."""
import hashlib
import logging
from typing import Union
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.config import Settings, get_settings
from app.database import get_db
from app.models.base import utcnow
from app.models.identity import AuthEvent, User
from app.email import templates
from app.email.sender import send_safely
from app.models.email_verification import EmailVerificationToken
from app.models.password_reset import PasswordResetToken
from app.schemas_auth import (ActivityOut, EmailPreferences, EmailPreferencesUpdate, ForgotPasswordRequest, LoginRequest, PasswordChangeRequest, RegisterRequest, ResetPasswordRequest,
                              MfaChallenge, TokenResponse, UserOut, VerifyEmailRequest)
from app.security.clientip import client_ip
from app.security.confirmed_email import enforcing
from app.security.passwords import burn_verify, hash_password, needs_rehash, verify_password
from app.security.tokens import create_access_token, create_mfa_challenge

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

def _mfa_on(db: Session, user_id: str) -> bool:
    from app.models.mfa import UserMfa
    return db.scalar(select(UserMfa.enabled_at).where(UserMfa.user_id == user_id)) is not None


_BAD_LOGIN = HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid email or password",
                           headers={"WWW-Authenticate": "Bearer"})


def _client_ip(request: Request) -> str:
    return client_ip(request)      # direct peer unless TRUSTED_PROXY_COUNT is set (see app/security/clientip.py)


def _too_many(wait: int) -> HTTPException:
    return HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many attempts. Try again later.", headers={"Retry-After": str(wait)})


def _log(db: Session, user_id: str, event_type: str, request: Request) -> None:
    db.add(AuthEvent(user_id=user_id, event_type=event_type, ip=_client_ip(request)[:64]))


def _throttle_request(request: Request) -> None:
    wait = request.app.state.auth_throttle.check_request(_client_ip(request))
    if wait is not None:
        raise _too_many(wait)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
             settings: Settings = Depends(get_settings)) -> User:
    _throttle_request(request)
    if db.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(email=body.email, password_hash=hash_password(body.password), full_name=body.full_name)
    db.add(user)
    try:
        db.flush()
        _log(db, user.id, "register", request)
        db.commit()
    except IntegrityError:                      # concurrent registration of the same email
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    _send_verification(db, user, request, background, settings)      # never fails the registration
    logger.info("user registered", extra={"user_id": user.id})
    return user


@router.post("/login", response_model=Union[TokenResponse, MfaChallenge])
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db),
          settings: Settings = Depends(get_settings)) -> Union[TokenResponse, MfaChallenge]:
    throttle, ip, email = request.app.state.auth_throttle, _client_ip(request), body.email.strip().lower()
    _throttle_request(request)
    wait = throttle.check_login(email, ip)      # before any password work: a locked key can't be used to test guesses
    if wait is not None:
        raise _too_many(wait)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        burn_verify(body.password)              # equalize timing: unknown email vs wrong password
        throttle.record_failure(email, ip)
        raise _BAD_LOGIN
    ok = verify_password(body.password, user.password_hash)
    if not ok or not user.is_active:            # same response for wrong password and disabled account
        throttle.record_failure(email, ip)
        _log(db, user.id, "login_failed", request)
        db.commit()
        raise _BAD_LOGIN
    throttle.record_success(email, ip)
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(body.password)
    if _mfa_on(db, user.id):                    # C16: the password was right; a code is still needed, and no session exists yet
        _log(db, user.id, "login_mfa_required", request)
        db.commit()
        challenge, ttl = create_mfa_challenge(settings, user.id, user.token_version or 0, body.remember_me)
        return MfaChallenge(mfa_token=challenge, expires_in=ttl)
    user.last_login_at = utcnow()
    _log(db, user.id, "login", request)
    db.commit()
    token, ttl = create_access_token(settings, user.id, version=user.token_version or 0, remember=body.remember_me)
    return TokenResponse(access_token=token, expires_in=ttl)


@router.post("/logout", status_code=204)
def logout(request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    """Invalidates EVERY token issued to this user so far (this device and others). Log in again for a new one."""
    db.execute(update(User).where(User.id == user.id).values(token_version=User.token_version + 1))   # atomic, no lost update
    _log(db, user.id, "logout", request)
    db.commit()
    return Response(status_code=204)


@router.post("/password", response_model=TokenResponse)
def change_password(body: PasswordChangeRequest, request: Request, background: BackgroundTasks, user: User = Depends(get_current_user),
                    db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> TokenResponse:
    """Changes the password and invalidates every token issued so far (all devices); the response carries a fresh one for this caller."""
    throttle, ip = request.app.state.auth_throttle, _client_ip(request)
    _throttle_request(request)
    wait = throttle.check_login(user.email, ip)         # guessing the current password is throttled exactly like login
    if wait is not None:
        raise _too_many(wait)
    if not verify_password(body.current_password, user.password_hash):
        throttle.record_failure(user.email, ip)
        _log(db, user.id, "password_change_failed", request)
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Current password is incorrect")
    if verify_password(body.new_password, user.password_hash):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "New password must differ from the current one")
    throttle.record_success(user.email, ip)
    db.execute(update(User).where(User.id == user.id).values(password_hash=hash_password(body.new_password),
                                                             token_version=User.token_version + 1))
    _log(db, user.id, "password_changed", request)
    db.commit()
    db.refresh(user)
    background.add_task(send_safely, request.app.state.email_sender, templates.password_changed(settings.app_name, user.email))
    token, ttl = create_access_token(settings, user.id, version=user.token_version or 0, remember=body.remember_me)
    return TokenResponse(access_token=token, expires_in=ttl)


_RESET_COOLDOWN_SECONDS = 60          # one reset email per account per minute
_RESET_MAX_PER_HOUR = 5               # and at most five an hour, so nobody can flood an inbox through this form
_BAD_RESET = HTTPException(status.HTTP_400_BAD_REQUEST, "This reset link is invalid or has expired. Request a new one.")


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@router.post("/forgot-password", status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: ForgotPasswordRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                    settings: Settings = Depends(get_settings)) -> dict:
    """Always answers the same way whether or not the address has an account (and the email is sent after the answer, so timing does not
    tell either). Unavailable (503) only when the service itself has no email set up, which says nothing about any account."""
    _throttle_request(request)
    sender = request.app.state.email_sender
    if not sender.available or not settings.frontend_url:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Password reset by email is not available right now. Please contact support.")
    reply = {"detail": "If that email has an account, a reset link is on its way."}
    user = db.scalar(select(User).where(User.email == body.email))
    if user is None or not user.is_active or not user.password_hash:
        burn_verify(body.email)                              # roughly equalise the work done for known and unknown addresses
        return reply
    now = utcnow()
    recent = db.execute(select(func.count(), func.max(PasswordResetToken.created_at)).where(
        PasswordResetToken.user_id == user.id, PasswordResetToken.created_at >= now - timedelta(hours=1))).one()
    if recent[0] >= _RESET_MAX_PER_HOUR or (recent[1] and _aware(recent[1]) >= now - timedelta(seconds=_RESET_COOLDOWN_SECONDS)):
        return reply
    db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)).values(used_at=now))   # older links stop working
    token = secrets.token_urlsafe(32)
    db.add(PasswordResetToken(user_id=user.id, token_hash=_hash_token(token), expires_at=now + timedelta(minutes=settings.password_reset_ttl_minutes)))
    _log(db, user.id, "reset_requested", request)
    db.commit()
    link = f"{settings.frontend_url.rstrip('/')}/reset-password#token={token}"      # in the fragment: never sent to a server or logged
    background.add_task(send_safely, sender, templates.password_reset(settings.app_name, user.email, link, settings.password_reset_ttl_minutes))
    return reply


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(body: ResetPasswordRequest, request: Request, background: BackgroundTasks, db: Session = Depends(get_db),
                   settings: Settings = Depends(get_settings)) -> Response:
    """Sets a new password from an emailed link. One use, short life, and every sign-in on every device is closed."""
    _throttle_request(request)
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == _hash_token(body.token)))
    now = utcnow()
    if row is None or row.used_at is not None or _aware(row.expires_at) < now:
        raise _BAD_RESET
    user = db.get(User, row.user_id)
    if user is None or not user.is_active or not user.password_hash:
        raise _BAD_RESET
    claimed = db.execute(update(PasswordResetToken).where(PasswordResetToken.id == row.id, PasswordResetToken.used_at.is_(None)).values(used_at=now))
    if claimed.rowcount != 1:                                # a second use of the same link, even at the same instant, loses
        db.rollback()
        raise _BAD_RESET
    db.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None)).values(used_at=now))
    db.execute(update(User).where(User.id == user.id).values(password_hash=hash_password(body.new_password), token_version=User.token_version + 1))
    _log(db, user.id, "password_reset", request)
    db.commit()
    background.add_task(send_safely, request.app.state.email_sender, templates.password_changed(settings.app_name, user.email))
    return Response(status_code=204)


_VERIFY_COOLDOWN_SECONDS = 60
_VERIFY_MAX_PER_HOUR = 5
_BAD_VERIFY = HTTPException(status.HTTP_400_BAD_REQUEST, "This confirmation link is invalid or has expired. Request a new one.")


def _send_verification(db: Session, user: User, request: Request, background: BackgroundTasks, settings: Settings) -> bool:
    """Issues a one-time link for the account's current address and queues the email. False (and nothing stored) when email is off, the
    address is already confirmed, or the per-account limits are reached."""
    sender = request.app.state.email_sender
    if not sender.available or not settings.frontend_url or user.email_verified_at is not None:
        return False
    now = utcnow()
    recent = db.execute(select(func.count(), func.max(EmailVerificationToken.created_at)).where(
        EmailVerificationToken.user_id == user.id, EmailVerificationToken.created_at >= now - timedelta(hours=1))).one()
    if recent[0] >= _VERIFY_MAX_PER_HOUR or (recent[1] and _aware(recent[1]) >= now - timedelta(seconds=_VERIFY_COOLDOWN_SECONDS)):
        return False
    db.execute(update(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id, EmailVerificationToken.used_at.is_(None)).values(used_at=now))
    token = secrets.token_urlsafe(32)
    db.add(EmailVerificationToken(user_id=user.id, email=user.email, token_hash=_hash_token(token),
                                  expires_at=now + timedelta(minutes=settings.email_verification_ttl_minutes)))
    db.commit()
    link = f"{settings.frontend_url.rstrip('/')}/verify-email#token={token}"        # fragment: never sent to a server or logged
    background.add_task(send_safely, sender, templates.email_verification(settings.app_name, user.email, link, settings.email_verification_ttl_minutes))
    return True


@router.post("/verify-email/request", status_code=status.HTTP_202_ACCEPTED)
def request_email_verification(request: Request, background: BackgroundTasks, user: User = Depends(get_current_user),
                               db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> dict:
    """Signed-in people ask for a fresh confirmation link for their own address."""
    sender = request.app.state.email_sender
    if not sender.available or not settings.frontend_url:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Email confirmation is not available right now. Please contact support.")
    if user.email_verified_at is not None:
        return {"detail": "Your email address is already confirmed."}
    _send_verification(db, user, request, background, settings)
    return {"detail": "If a confirmation email can be sent, it is on its way."}


@router.post("/verify-email", status_code=status.HTTP_204_NO_CONTENT)
def verify_email(body: VerifyEmailRequest, request: Request, db: Session = Depends(get_db)) -> Response:
    """Confirms an address from an emailed link. Public (the link is the proof), one use, and only for the address it was sent to."""
    _throttle_request(request)
    row = db.scalar(select(EmailVerificationToken).where(EmailVerificationToken.token_hash == _hash_token(body.token)))
    now = utcnow()
    if row is None or row.used_at is not None or _aware(row.expires_at) < now:
        raise _BAD_VERIFY
    user = db.get(User, row.user_id)
    if user is None or not user.is_active or user.email != row.email:
        raise _BAD_VERIFY
    claimed = db.execute(update(EmailVerificationToken).where(EmailVerificationToken.id == row.id, EmailVerificationToken.used_at.is_(None)).values(used_at=now))
    if claimed.rowcount != 1:
        db.rollback()
        raise _BAD_VERIFY
    db.execute(update(EmailVerificationToken).where(EmailVerificationToken.user_id == user.id, EmailVerificationToken.used_at.is_(None)).values(used_at=now))
    db.execute(update(User).where(User.id == user.id, User.email_verified_at.is_(None)).values(email_verified_at=now))
    _log(db, user.id, "email_verified", request)
    db.commit()
    return Response(status_code=204)


@router.get("/activity", response_model=list[ActivityOut])
def activity(limit: int = Query(50, ge=1, le=200), user: User = Depends(get_current_user),
             db: Session = Depends(get_db)) -> list[AuthEvent]:
    """The caller's own recent account activity, newest first."""
    return list(db.scalars(select(AuthEvent).where(AuthEvent.user_id == user.id)
                           .order_by(AuthEvent.created_at.desc(), AuthEvent.id).limit(limit)))


@router.get("/email-preferences", response_model=EmailPreferences)
def get_email_preferences(user: User = Depends(get_current_user)) -> User:
    return user


@router.put("/email-preferences", response_model=EmailPreferences)
def set_email_preferences(body: EmailPreferencesUpdate, request: Request, user: User = Depends(get_current_user),
                          db: Session = Depends(get_db)) -> User:
    """Changes only the switches that are sent. Content-free audit entry: it records that preferences changed, not which."""
    changes = body.model_dump(exclude_none=True)
    if changes and any(getattr(user, k) != v for k, v in changes.items()):
        for k, v in changes.items():
            setattr(user, k, v)
        _log(db, user.id, "email_preferences_changed", request)
        db.commit()
    return user


@router.get("/me", response_model=UserOut)
def me(request: Request, user: User = Depends(get_current_user), settings: Settings = Depends(get_settings)) -> UserOut:
    out = UserOut.model_validate(user)
    out.email_confirmation_required = user.email_verified_at is None and enforcing(settings, request)      # C12: lets the app nudge, never blocks
    return out

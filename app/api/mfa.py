"""C16: two-factor sign-in with an authenticator app (TOTP) and single-use backup codes.

Opt-in per person. Starting setup, turning it off and making new backup codes all need the CURRENT PASSWORD, so someone holding a stolen session
cannot lock the real owner out or quietly turn protection off. Every code check (second sign-in step, turning off, new backup codes) goes through the
sign-in throttle under a per-person key, so codes cannot be guessed. A TOTP code works once (replay-proof); a backup code works once."""
import logging
import time
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.api.auth import _client_ip, _log, _throttle_request, _too_many
from app.api.deps import get_current_user
from app.config import Settings, get_settings
from app.database import get_db
from app.email import templates
from app.email.sender import send_safely
from app.models.base import utcnow
from app.models.identity import User
from app.models.mfa import MfaBackupCode, UserMfa
from app.schemas_auth import (MfaBackupCodes, MfaEnable, MfaPassword, MfaPasswordCode, MfaSetup, MfaStatus, TokenResponse, MfaCodeLogin)
from app.security import totp
from app.security.crypto import CredentialCipher
from app.security.passwords import verify_password
from app.security.tokens import InvalidTokenError, create_access_token, decode_mfa_challenge, derive_key

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

def bad_code(status_code: int) -> HTTPException:
    """401 only on the public second sign-in step. On routes that need a session a wrong code is 400: the app treats any 401 there as
    "your session ended" and would sign the person out for a typo."""
    return HTTPException(status_code, "That code is not valid")


def _aad(user_id: str) -> str:
    return f"mfa:{user_id}"


def _cipher(settings: Settings) -> CredentialCipher:
    return CredentialCipher(settings)


def _backup_hash(settings: Settings, code: str) -> str:
    import hashlib
    import hmac
    return hmac.new(derive_key(settings, "mfa-backup"), totp.normalize_backup(code).encode(), hashlib.sha256).hexdigest()


def get_row(db: Session, user_id: str) -> Optional[UserMfa]:
    return db.scalar(select(UserMfa).where(UserMfa.user_id == user_id))


def is_enabled(db: Session, user_id: str) -> bool:
    row = get_row(db, user_id)
    return row is not None and row.enabled_at is not None


def _new_backup_codes(db: Session, settings: Settings, user_id: str) -> list:
    db.execute(MfaBackupCode.__table__.delete().where(MfaBackupCode.user_id == user_id))
    codes = totp.new_backup_codes()
    for c in codes:
        db.add(MfaBackupCode(user_id=user_id, code_hash=_backup_hash(settings, c)))
    return [totp.format_backup(c) for c in codes]


def _check_password(request: Request, db: Session, user: User, password: str) -> None:
    """Same throttle as changing a password: guessing the password here is as hard as at sign-in."""
    throttle, ip = request.app.state.auth_throttle, _client_ip(request)
    _throttle_request(request)
    wait = throttle.check_login(user.email, ip)
    if wait is not None:
        raise _too_many(wait)
    if not verify_password(password, user.password_hash or ""):
        throttle.record_failure(user.email, ip)
        _log(db, user.id, "mfa_password_failed", request)
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Current password is incorrect")
    throttle.record_success(user.email, ip)


def check_second_factor(request: Request, db: Session, settings: Settings, user: User, code: str, now: Optional[float] = None,
                        fail_status: int = status.HTTP_400_BAD_REQUEST) -> str:
    """Verifies a TOTP or backup code for a person with two-factor ON. Throttled per person. Returns "totp" or "backup" or raises 401/429.
    A TOTP step is claimed with one conditional UPDATE and a backup code with one conditional UPDATE, so neither can be used twice even in a race."""
    throttle, ip, key = request.app.state.auth_throttle, _client_ip(request), f"mfa:{user.id}"
    wait = throttle.check_login(key, ip)
    if wait is not None:
        raise _too_many(wait)
    row = get_row(db, user.id)
    ok_kind = None
    if row is not None and row.enabled_at is not None:
        if totp.looks_like_totp(code):
            try:
                secret = _cipher(settings).decrypt(row.secret_enc, _aad(user.id))
            except Exception:
                secret = None
            step = totp.verify(secret, code, now, row.last_step) if secret else None
            if step is not None:
                claimed = db.execute(update(UserMfa).where(UserMfa.id == row.id, (UserMfa.last_step.is_(None)) | (UserMfa.last_step < step))
                                     .values(last_step=step)).rowcount
                ok_kind = "totp" if claimed == 1 else None
        else:
            h = _backup_hash(settings, code)
            claimed = db.execute(update(MfaBackupCode).where(MfaBackupCode.user_id == user.id, MfaBackupCode.code_hash == h,
                                                             MfaBackupCode.used_at.is_(None)).values(used_at=utcnow())).rowcount
            ok_kind = "backup" if claimed == 1 else None
    if ok_kind is None:
        throttle.record_failure(key, ip)
        _log(db, user.id, "mfa_failed", request)
        db.commit()
        raise bad_code(fail_status)
    throttle.record_success(key, ip)
    return ok_kind


@router.post("/login/mfa", response_model=TokenResponse)
def login_with_code(body: MfaCodeLogin, request: Request, db: Session = Depends(get_db), settings: Settings = Depends(get_settings)) -> TokenResponse:
    """Second sign-in step. The challenge from /auth/login proves the password was right; it is no session and expires in minutes."""
    _throttle_request(request)
    try:
        user_id, version, remember = decode_mfa_challenge(settings, body.mfa_token)
    except InvalidTokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This sign-in step has expired. Please sign in again.")
    user = db.get(User, user_id)
    if user is None or not user.is_active or (user.token_version or 0) != version or not is_enabled(db, user.id):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "This sign-in step has expired. Please sign in again.")
    kind = check_second_factor(request, db, settings, user, body.code, fail_status=status.HTTP_401_UNAUTHORIZED)
    if kind == "backup":
        _log(db, user.id, "mfa_backup_used", request)
    user.last_login_at = utcnow()
    _log(db, user.id, "login", request)
    db.commit()
    token, ttl = create_access_token(settings, user.id, version=user.token_version or 0, remember=remember)
    return TokenResponse(access_token=token, expires_in=ttl)


@router.get("/mfa", response_model=MfaStatus)
def mfa_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> MfaStatus:
    row = get_row(db, user.id)
    if row is None:
        return MfaStatus(enabled=False)
    remaining = len(list(db.scalars(select(MfaBackupCode.id).where(MfaBackupCode.user_id == user.id, MfaBackupCode.used_at.is_(None)))))
    return MfaStatus(enabled=row.enabled_at is not None, pending=row.enabled_at is None, backup_codes_remaining=remaining if row.enabled_at else 0)


@router.post("/mfa/setup", response_model=MfaSetup)
def mfa_setup(body: MfaPassword, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db),
              settings: Settings = Depends(get_settings)) -> MfaSetup:
    """Starts setup with a fresh secret (replacing an unfinished one). Nothing changes for sign-in until /auth/mfa/enable proves a code."""
    _check_password(request, db, user, body.password)
    row = get_row(db, user.id)
    if row is not None and row.enabled_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Two-factor sign-in is already on. Turn it off first to set it up again.")
    secret = totp.new_secret()
    enc = _cipher(settings).encrypt(secret, _aad(user.id))
    if row is None:
        db.add(UserMfa(user_id=user.id, secret_enc=enc))
    else:
        row.secret_enc, row.last_step = enc, None
    db.commit()
    return MfaSetup(secret=secret, otpauth_uri=totp.otpauth_uri(settings.app_name, user.email, secret))


@router.post("/mfa/enable", response_model=MfaBackupCodes)
def mfa_enable(body: MfaEnable, request: Request, background: BackgroundTasks, user: User = Depends(get_current_user), db: Session = Depends(get_db),
               settings: Settings = Depends(get_settings)) -> MfaBackupCodes:
    """Turns it on once a first code from the app is proven, and returns the backup codes ONCE."""
    row = get_row(db, user.id)
    if row is None or row.enabled_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Start setup first." if row is None else "Two-factor sign-in is already on.")
    throttle, ip, key = request.app.state.auth_throttle, _client_ip(request), f"mfa:{user.id}"
    wait = throttle.check_login(key, ip)
    if wait is not None:
        raise _too_many(wait)
    try:
        secret = _cipher(settings).decrypt(row.secret_enc, _aad(user.id))
    except Exception:
        raise HTTPException(status.HTTP_409_CONFLICT, "Start setup again.")
    step = totp.verify(secret, body.code)
    if step is None:
        throttle.record_failure(key, ip)
        _log(db, user.id, "mfa_failed", request)
        db.commit()
        raise bad_code(status.HTTP_400_BAD_REQUEST)
    throttle.record_success(key, ip)
    row.enabled_at, row.last_step = utcnow(), step
    codes = _new_backup_codes(db, settings, user.id)
    _log(db, user.id, "mfa_enabled", request)
    db.commit()
    background.add_task(send_safely, request.app.state.email_sender, templates.mfa_changed(settings.app_name, user.email, True))
    return MfaBackupCodes(backup_codes=codes)


@router.post("/mfa/disable", status_code=204)
def mfa_disable(body: MfaPasswordCode, request: Request, background: BackgroundTasks, user: User = Depends(get_current_user),
                db: Session = Depends(get_db), settings: Settings = Depends(get_settings)):
    from fastapi import Response
    if not is_enabled(db, user.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Two-factor sign-in is not on.")
    _check_password(request, db, user, body.password)
    check_second_factor(request, db, settings, user, body.code)
    db.execute(MfaBackupCode.__table__.delete().where(MfaBackupCode.user_id == user.id))
    db.execute(UserMfa.__table__.delete().where(UserMfa.user_id == user.id))
    _log(db, user.id, "mfa_disabled", request)
    db.commit()
    background.add_task(send_safely, request.app.state.email_sender, templates.mfa_changed(settings.app_name, user.email, False))
    return Response(status_code=204)


@router.post("/mfa/backup-codes", response_model=MfaBackupCodes)
def mfa_new_backup_codes(body: MfaPasswordCode, request: Request, user: User = Depends(get_current_user), db: Session = Depends(get_db),
                         settings: Settings = Depends(get_settings)) -> MfaBackupCodes:
    """Replaces ALL backup codes (old ones stop working) and shows the new ones once."""
    if not is_enabled(db, user.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Two-factor sign-in is not on.")
    _check_password(request, db, user, body.password)
    check_second_factor(request, db, settings, user, body.code)
    codes = _new_backup_codes(db, settings, user.id)
    _log(db, user.id, "mfa_codes_renewed", request)
    db.commit()
    return MfaBackupCodes(backup_codes=codes)

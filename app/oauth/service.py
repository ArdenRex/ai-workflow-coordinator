"""One-click connect: start (record a single-use state, build the consent URL) and finish (claim the state, re-check the
person's rights, swap the code for credentials, store them encrypted through CredentialService).

Nothing secret is logged, audited or returned: audit events carry the provider and a fixed result code only, errors are
fixed codes (never the provider's text), and the person is sent back to the web app with a short code in the URL."""
import hashlib
import json
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Tuple
from urllib.parse import quote, urlencode

import httpx
from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.config import Settings
from app.connectors import registry as connector_registry
from app.connectors.errors import ConnectorConfigError
from app.connectors.kit import MAX_SECRET_CHARS
from app.credentials_service import CredentialExistsError, CredentialService
from app.identity.context import load_context
from app.kernel.audit import record_event
from app.models.identity import User
from app.models.oauth import OAuthState
from app.oauth.providers import (ASANA_AUTH, ASANA_TOKEN, GOOGLE_AUTH, GOOGLE_TOKEN, HUBSPOT_AUTH, HUBSPOT_TOKEN, PROVIDERS,
                                 SLACK_AUTH, SLACK_TOKEN, OAuthProvider, client_credentials, redirect_uri)

STATE_TTL = timedelta(minutes=10)
MAX_RESPONSE_BYTES = 65_536
HTTP_TRANSPORT: Optional[httpx.BaseTransport] = None          # tests only
_GOOGLE_BASE_SCOPES = {"openid", "email", "profile"}
_SLACK_TOKEN_RE = re.compile(r"^xoxb-[A-Za-z0-9-]{8,300}$")


class ConnectFailed(Exception):
    """`code` is a fixed word the web app turns into a plain sentence."""
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def _hash(state: str) -> str:
    return hashlib.sha256(state.encode()).hexdigest()


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def start(db: Session, settings: Settings, *, workspace_id: str, user_id: str, provider: OAuthProvider,
          name: Optional[str], allow_write: bool) -> str:
    creds = client_credentials(settings, provider.family)
    allow_write = bool(allow_write and provider.write_scopes)          # Asana has nothing to write with: never stored as allowed
    now = datetime.now(timezone.utc)
    db.execute(delete(OAuthState).where(OAuthState.expires_at < now - timedelta(days=1)))      # housekeeping
    state = secrets.token_urlsafe(32)
    db.add(OAuthState(workspace_id=workspace_id, user_id=user_id, provider=provider.id, name=name,
                      allow_write=allow_write, state_hash=_hash(state), expires_at=now + STATE_TTL))
    db.commit()
    scopes = sorted(provider.scopes(allow_write))
    if provider.family == "google":
        q = {"client_id": creds[0], "redirect_uri": redirect_uri(settings), "response_type": "code", "scope": " ".join(scopes),
             "access_type": "offline", "prompt": "consent", "state": state}
        return f"{GOOGLE_AUTH}?{urlencode(q)}"
    if provider.family == "hubspot":
        q = {"client_id": creds[0], "redirect_uri": redirect_uri(settings), "scope": " ".join(scopes), "state": state}
        return f"{HUBSPOT_AUTH}?{urlencode(q, quote_via=quote)}"
    if provider.family == "asana":
        q = {"client_id": creds[0], "redirect_uri": redirect_uri(settings), "response_type": "code", "state": state}
        return f"{ASANA_AUTH}?{urlencode(q)}"
    q = {"client_id": creds[0], "redirect_uri": redirect_uri(settings), "scope": ",".join(scopes), "state": state}
    return f"{SLACK_AUTH}?{urlencode(q)}"


def _post(url: str, form: Dict[str, str]) -> dict:
    return _call("POST", url, data=form)


def _call(method: str, url: str, *, data: Optional[Dict[str, str]] = None, bearer: Optional[str] = None) -> dict:
    headers = {"Accept": "application/json", **({"Authorization": f"Bearer {bearer}"} if bearer else {})}
    try:
        with httpx.Client(timeout=httpx.Timeout(10.0), follow_redirects=False, transport=HTTP_TRANSPORT) as c:
            with c.stream(method, url, data=data, headers=headers) as r:
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_RESPONSE_BYTES:
                        raise ConnectFailed("provider_error")
                status = r.status_code
    except httpx.HTTPError:
        raise ConnectFailed("provider_error") from None
    if status != 200:
        raise ConnectFailed("provider_refused")
    try:
        body = json.loads(bytes(buf))
    except ValueError:
        raise ConnectFailed("provider_error") from None
    if not isinstance(body, dict):
        raise ConnectFailed("provider_error")
    return body


def _check_scopes(granted, allowed) -> None:
    if granted is not None:
        if not isinstance(granted, str):
            raise ConnectFailed("provider_error")
        if not set(granted.replace(",", " ").split()) <= allowed:
            raise ConnectFailed("too_much_access")


def _exchange(settings: Settings, provider: OAuthProvider, code: str, allow_write: bool) -> Tuple[str, Dict[str, str]]:
    """Returns (the secret string to store, extra connection config) for this provider."""
    cid, csecret = client_credentials(settings, provider.family)
    form = {"code": code, "client_id": cid, "client_secret": csecret, "redirect_uri": redirect_uri(settings)}
    allowed = set(provider.scopes(allow_write))
    if provider.family == "google":
        body = _post(GOOGLE_TOKEN, {**form, "grant_type": "authorization_code"})
        _check_scopes(body.get("scope"), allowed | _GOOGLE_BASE_SCOPES)
        refresh = body.get("refresh_token")
        if not isinstance(refresh, str) or not refresh:
            raise ConnectFailed("no_refresh_token")
        parts = (cid, csecret, refresh)
        if any(":" in p or " " in p or len(p) > MAX_SECRET_CHARS for p in parts):
            raise ConnectFailed("provider_error")
        return ":".join(parts), {}
    if provider.family in ("hubspot", "asana"):
        return _exchange_refreshing(provider, form, allowed, cid, csecret)
    body = _post(SLACK_TOKEN, form)
    if body.get("ok") is not True:
        raise ConnectFailed("provider_refused")
    _check_scopes(body.get("scope"), allowed)
    token = body.get("access_token")
    if not isinstance(token, str) or not _SLACK_TOKEN_RE.match(token) or body.get("token_type", "bot") != "bot":
        raise ConnectFailed("provider_error")
    return token, {}


_ASANA_GID = re.compile(r"^[0-9]{1,30}$")
_REFRESH_RE = re.compile(r"^[A-Za-z0-9._~+/=:\-]{8,4096}$")


def _exchange_refreshing(provider: OAuthProvider, form: Dict[str, str], allowed, cid: str, csecret: str):
    """HubSpot and Asana: access tokens expire within about an hour, so we keep the refresh token (the connectors
    renew access themselves). Asana also needs the workspace id, read once with the fresh access token."""
    hubspot = provider.family == "hubspot"
    body = _post(HUBSPOT_TOKEN if hubspot else ASANA_TOKEN, {**form, "grant_type": "authorization_code"})
    _check_scopes(body.get("scope"), allowed)
    refresh, access = body.get("refresh_token"), body.get("access_token")
    if not isinstance(refresh, str) or not _REFRESH_RE.match(refresh):
        raise ConnectFailed("no_refresh_token")
    if not isinstance(access, str) or not access or str(body.get("token_type", "bearer")).lower() != "bearer":
        raise ConnectFailed("provider_error")
    if any(":" in p or " " in p or len(p) > MAX_SECRET_CHARS for p in (cid, csecret)) or len(refresh) > MAX_SECRET_CHARS:
        raise ConnectFailed("provider_error")
    secret = f"{cid}:{csecret}:{refresh}"
    if hubspot:
        return secret, {"auth": "oauth", "oauth_url": HUBSPOT_TOKEN}
    me = _call("GET", f"{provider.base_url}/users/me?opt_fields=workspaces.gid", bearer=access)
    ws = ((me.get("data") or {}).get("workspaces") if isinstance(me.get("data"), dict) else None)
    if not isinstance(ws, list) or len(ws) != 1 or not isinstance(ws[0], dict) or not _ASANA_GID.match(str(ws[0].get("gid", ""))):
        raise ConnectFailed("choose_workspace")          # several (or no) Asana workspaces: needs a choice we do not offer yet
    return secret, {"auth": "oauth", "oauth_url": ASANA_TOKEN, "workspace_gid": str(ws[0]["gid"])}


def _fail(db: Session, ws: Optional[str], user: Optional[str], provider: str, code: str) -> ConnectFailed:
    if ws:
        record_event(db, workspace_id=ws, event_type="oauth.failed", actor=user, payload={"provider": provider, "code": code})
        db.commit()
    return ConnectFailed(code)


def finish(db: Session, settings: Settings, *, state: str, code: str) -> Tuple[str, str]:
    """Returns (provider id, credential name). Raises ConnectFailed(code)."""
    row = db.scalar(select(OAuthState).where(OAuthState.state_hash == _hash(state)))
    now = datetime.now(timezone.utc)
    if row is None or row.used_at is not None or _aware(row.expires_at) < now:
        raise ConnectFailed("invalid_state")
    claimed = db.execute(update(OAuthState).where(OAuthState.id == row.id, OAuthState.used_at.is_(None))
                         .values(used_at=now)).rowcount
    db.commit()
    if claimed != 1:                                                       # lost a race: the other request owns it
        raise ConnectFailed("invalid_state")
    provider = PROVIDERS.get(row.provider)
    user = db.get(User, row.user_id)
    ctx = load_context(db, user, row.workspace_id) if user is not None and user.is_active else None
    if provider is None or ctx is None or not ctx.principal().can("connection:write"):
        raise _fail(db, row.workspace_id, row.user_id, row.provider, "not_allowed")
    try:
        secret, extra = _exchange(settings, provider, code, row.allow_write)
        config = {"base_url": provider.base_url, "allow_write": bool(row.allow_write and provider.write_scopes), **extra}
        try:
            connector_registry.validate_config(provider.id, config, settings)
        except ConnectorConfigError:
            raise ConnectFailed("provider_error") from None
    except ConnectFailed as exc:
        raise _fail(db, row.workspace_id, row.user_id, provider.id, exc.code) from None
    base = row.name or provider.label
    svc = CredentialService(db, settings)
    for i in range(1, 7):
        name = base if i == 1 else f"{base} {i}"[:64]
        try:
            svc.create(row.workspace_id, user, provider=provider.id, name=name, secret=secret, config=config)
            break
        except CredentialExistsError:
            continue
    else:
        raise _fail(db, row.workspace_id, row.user_id, provider.id, "name_taken")
    record_event(db, workspace_id=row.workspace_id, event_type="oauth.connected", actor=row.user_id,
                 payload={"provider": provider.id, "allow_write": bool(row.allow_write)})
    db.commit()
    return provider.id, name


def cancel(db: Session, state: str) -> None:
    """The person declined at the provider: mark the state spent."""
    db.execute(update(OAuthState).where(OAuthState.state_hash == _hash(state), OAuthState.used_at.is_(None))
               .values(used_at=datetime.now(timezone.utc)))
    db.commit()

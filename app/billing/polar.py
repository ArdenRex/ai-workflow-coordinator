"""B4: the only code that talks to Polar. Outbound: create a checkout and a customer-portal session. Inbound: verify a webhook.

Fails closed: missing configuration, a bad signature, an unexpected answer from Polar and every network problem all end in a fixed error,
never in a plan being granted. Secrets and payment details are never logged or returned. Card data never touches this service."""
import base64
import binascii
import hashlib
import hmac
import time
from typing import Dict, Optional
from urllib.parse import urlparse

import httpx

from app.config import Settings

HTTP_TRANSPORT: Optional[httpx.BaseTransport] = None        # tests only
TOLERANCE_SECONDS = 300
MAX_WEBHOOK_BYTES = 256 * 1024


class BillingError(Exception):
    def __init__(self, code: str, http: int, message: str):
        super().__init__(message)
        self.code, self.http, self.message = code, http, message


def _secret(v) -> str:
    return v.get_secret_value().strip() if v else ""


def require_configured(settings: Settings) -> None:
    if not settings.billing_enabled:
        raise BillingError("billing_off", 409, "Billing is not turned on for this service")


def _call(settings: Settings, path: str, body: dict) -> dict:
    token = _secret(settings.polar_access_token)
    if not token:
        raise BillingError("billing_not_configured", 503, "Billing is not set up yet")
    try:
        with httpx.Client(timeout=httpx.Timeout(10.0), follow_redirects=False, transport=HTTP_TRANSPORT) as c:
            r = c.post(f"{settings.polar_api_base.rstrip('/')}{path}", json=body,
                       headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        if r.status_code not in (200, 201):
            raise BillingError("billing_provider_error", 502, "The payment provider could not complete that. Try again shortly")
        data = r.json()
    except BillingError:
        raise
    except (httpx.HTTPError, ValueError):
        raise BillingError("billing_provider_unreachable", 502, "The payment provider could not be reached. Try again shortly") from None
    return data if isinstance(data, dict) else {}


def _polar_url(value) -> str:
    """Only an https link on a polar.sh host is ever handed to a browser."""
    u = urlparse(value) if isinstance(value, str) else None
    if not u or u.scheme != "https" or not u.hostname or not (u.hostname == "polar.sh" or u.hostname.endswith(".polar.sh")):
        raise BillingError("billing_provider_error", 502, "The payment provider gave an unexpected answer")
    return value


def create_checkout(settings: Settings, *, workspace_id: str, email: str, success_url: str) -> str:
    require_configured(settings)
    data = _call(settings, "/v1/checkouts/", {"products": [settings.polar_product_id], "external_customer_id": workspace_id,
                                              "customer_email": email, "success_url": success_url, "metadata": {"workspace_id": workspace_id}})
    return _polar_url(data.get("url"))


def create_portal(settings: Settings, *, workspace_id: str, return_url: str) -> str:
    require_configured(settings)
    data = _call(settings, "/v1/customer-sessions/", {"external_customer_id": workspace_id, "return_url": return_url})
    return _polar_url(data.get("customer_portal_url"))


# ------------------------------------------------------------------ webhook signature (Standard Webhooks, both of Polar's key derivations)
def _keys(secret: str) -> list:
    """Polar secrets made before 2026-09-08 use the whole secret text as the HMAC key; newer ones are Standard Webhooks (the part after
    the prefix is base64). Both are tried, so rotating the secret needs no code change."""
    keys = [secret.encode()]
    bare = secret
    for prefix in ("whsec_", "polar_whs_"):
        if bare.startswith(prefix):
            bare = bare[len(prefix):]
            break
    try:
        keys.append(base64.b64decode(bare, validate=True))
    except (binascii.Error, ValueError):
        pass
    return keys


def verify_webhook(settings: Settings, raw: bytes, headers: Dict[str, str], now: Optional[float] = None) -> None:
    """Returns None when genuine; raises BillingError otherwise. Missing secret = refuse (never skip the check)."""
    require_configured(settings)
    secret = _secret(settings.polar_webhook_secret)
    if not secret:
        raise BillingError("billing_not_configured", 503, "Billing is not set up yet")
    bad = BillingError("invalid_signature", 401, "Invalid signature")
    msg_id, ts, sigs = headers.get("webhook-id", ""), headers.get("webhook-timestamp", ""), headers.get("webhook-signature", "")
    if not msg_id or not ts or not sigs or len(raw) > MAX_WEBHOOK_BYTES:
        raise bad
    try:
        age = abs((now if now is not None else time.time()) - int(ts))
    except ValueError:
        raise bad from None
    if age > TOLERANCE_SECONDS:
        raise bad
    signed = msg_id.encode() + b"." + ts.encode() + b"." + raw
    given = [p.split(",", 1)[1] for p in sigs.split() if p.startswith("v1,") and len(p) > 3]
    for key in _keys(secret):
        want = base64.b64encode(hmac.new(key, signed, hashlib.sha256).digest()).decode()
        if any(hmac.compare_digest(want, g) for g in given):
            return
    raise bad

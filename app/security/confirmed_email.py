"""C12: which workspace actions need a CONFIRMED email address (B6a).

Signing in is never blocked, and neither are reading, running the AI, or a person's own privacy rights (download or delete their data, leave a
workspace). What an unconfirmed address cannot do is act on other people or on money or access: change the team, connect systems or AI keys,
decide approvals, change AI rules and limits, or open billing. Enforcement only exists while email can actually be sent, because otherwise nobody
could ever confirm.

The list is explicit on purpose. A sweep test requires every mutating workspace route to be named here or in NOT_GATED, so a new route cannot
silently skip the decision.
"""
import re
from typing import Optional

# (method, path after /workspaces/{id}/ as a regex)
GATED = (
    ("POST", r"members"), ("PATCH", r"members/[^/]+"), ("DELETE", r"members/[^/]+"),
    ("POST", r"invites"), ("DELETE", r"invites/[^/]+"),
    ("POST", r"credentials"), ("DELETE", r"credentials/[^/]+"), ("POST", r"credentials/[^/]+/rotate"), ("POST", r"oauth/start"),
    ("POST", r"approvals/[^/]+/approve"), ("POST", r"approvals/[^/]+/reject"),
    ("PUT", r"policy"), ("PUT", r"ai-usage/limit"),
    ("POST", r"billing/checkout"), ("POST", r"billing/portal"),
)
_COMPILED = tuple((m, re.compile(p)) for m, p in GATED)
_PREFIX = re.compile(r"^/workspaces/[^/]+/(.+?)/?$")
_MEMBER = re.compile(r"^members/([^/]+)$")

MESSAGE = "Please confirm your email address first. Open Account and press Send confirmation email."


def needs_confirmed_email(method: str, path: str, caller_id: Optional[str] = None) -> bool:
    m = _PREFIX.match(path)
    if not m:
        return False
    rest = m.group(1)
    if method == "DELETE":
        own = _MEMBER.match(rest)
        if own and caller_id is not None and own.group(1) == caller_id:
            return False                                     # leaving a workspace yourself is never blocked
    return any(method == meth and rx.fullmatch(rest) for meth, rx in _COMPILED)


def enforcing(settings, request) -> bool:
    """On only while the setting is on AND the app can really send the confirmation email."""
    sender = getattr(request.app.state, "email_sender", None)
    return bool(settings.require_confirmed_email and sender is not None and sender.available and settings.frontend_url)

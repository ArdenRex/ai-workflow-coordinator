"""C4: error tracking (Sentry) that cannot leak. Off unless SENTRY_DSN is set.

Everything that leaves the process passes through `scrub_event`: no request body, headers, cookies, query string, user, local variables,
source lines, breadcrumbs, extra data or server name. What remains is the error's type, a redacted message, the stack (file, function, line),
the request method and PATH, and the component ("api" or "worker"). Messages are redacted (emails, tokens, keys, passwords, query strings).
Performance traces are off. Nothing here can change what the app does: initialisation failing only logs, and a missing SDK with a DSN set stops startup."""
import logging
import re
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)

_UUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_BEARER = re.compile(r"(?i)\b(bearer|basic)\s+[\w.~+/=-]+")
_JWT = re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+")
_KV = re.compile(r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|credential)s?(['\"]?\s*[:=]\s*['\"]?)[^\s,;'\"&}]+")
_QUERY = re.compile(r"\?[^\s'\"]+")
_LONG = re.compile(r"[A-Za-z0-9_+/=-]{24,}")
MAX_LEN = 300
_KEEP_TAGS = {"component"}


def redact(text: Any) -> str:
    s = str(text)
    s = _JWT.sub("[token]", s)
    s = _BEARER.sub(lambda m: f"{m.group(1)} [token]", s)
    s = _KV.sub(lambda m: f"{m.group(1)}{m.group(2)}[redacted]", s)
    s = _EMAIL.sub("[email]", s)
    s = _QUERY.sub("?[redacted]", s)
    s = _LONG.sub(lambda m: m.group(0) if _UUID.match(m.group(0)) else "[redacted]", s)
    return s[:MAX_LEN]


def _frames(stacktrace: Any) -> Any:
    if not isinstance(stacktrace, dict):
        return None
    keep = ("filename", "function", "module", "lineno", "in_app")
    return {"frames": [{k: f[k] for k in keep if k in f} for f in stacktrace.get("frames", []) if isinstance(f, dict)]}


def scrub_event(event: Dict[str, Any], hint: Optional[dict] = None) -> Optional[Dict[str, Any]]:
    """Builds a NEW event from an allow-list, so a field the SDK adds later is dropped rather than leaked."""
    out: Dict[str, Any] = {k: event[k] for k in ("event_id", "timestamp", "level", "platform", "release", "environment", "type") if k in event}
    if isinstance(event.get("exception"), dict):
        values = []
        for v in event["exception"].get("values", []) or []:
            if isinstance(v, dict):
                item = {"type": str(v.get("type", ""))[:100], "value": redact(v.get("value", "")), "module": v.get("module")}
                fr = _frames(v.get("stacktrace"))
                if fr is not None:
                    item["stacktrace"] = fr
                values.append(item)
        out["exception"] = {"values": values}
    if event.get("message"):
        out["message"] = redact(event["message"])
    if isinstance(event.get("logentry"), dict) and event["logentry"].get("message"):
        out["logentry"] = {"message": redact(event["logentry"].get("formatted") or event["logentry"]["message"])}
    if isinstance(event.get("logger"), str):
        out["logger"] = event["logger"][:100]
    req = event.get("request")
    if isinstance(req, dict):
        path = re.sub(r"^[a-z]+://[^/]+", "", str(req.get("url", "")).split("?")[0].split("#")[0])
        out["request"] = {"method": str(req.get("method", ""))[:10], "url": redact(path)}
    tags = event.get("tags")
    if isinstance(tags, dict):
        out["tags"] = {k: str(v)[:40] for k, v in tags.items() if k in _KEEP_TAGS}
    return out


def init_error_tracking(settings: Any, component: str, *, transport: Any = None) -> bool:
    """Returns True when error tracking is on. A DSN with no SDK installed is a startup error (the operator asked for it)."""
    dsn = settings.sentry_dsn.get_secret_value().strip() if getattr(settings, "sentry_dsn", None) else ""
    if not dsn:
        return False
    try:
        import sentry_sdk
        from sentry_sdk.integrations.logging import LoggingIntegration
    except ImportError as exc:
        raise RuntimeError("SENTRY_DSN is set but the sentry-sdk package is not installed (pip install -r requirements.txt)") from exc
    from app import __version__
    try:
        sentry_sdk.init(dsn=dsn, environment=settings.sentry_environment or settings.app_env, release=__version__, server_name="",
                        send_default_pii=False, max_breadcrumbs=0, include_local_variables=False, include_source_context=False,
                        attach_stacktrace=True, traces_sample_rate=0.0, max_request_body_size="never", shutdown_timeout=2,
                        integrations=[LoggingIntegration(level=None, event_level=logging.ERROR)],
                        before_send=scrub_event, before_send_transaction=lambda e, h: None, before_breadcrumb=lambda c, h: None,
                        **({"transport": transport} if transport is not None else {}))
        sentry_sdk.set_tag("component", component)
    except Exception as exc:                       # error tracking must never stop the app
        logger.warning("Error tracking could not start: %s", exc.__class__.__name__)
        return False
    logger.info("Error tracking is on (%s)", component)
    return True

"""Providers that support one-click connect. Scopes come from the connectors themselves, so the consent screen can
never ask for more than the connector will accept (read-only unless the connection allows changes)."""
from dataclasses import dataclass
from typing import Dict, FrozenSet, Optional, Tuple

from app.config import Settings
from app.connectors.calendar.google_calendar import CALENDAR_SCOPES, CALENDAR_WRITE_SCOPES
from app.connectors.email.gmail import GMAIL_SCOPES, GMAIL_WRITE_SCOPES
from app.connectors.oauth_variants import ASANA_TOKEN_URL, HUBSPOT_SCOPES, HUBSPOT_TOKEN_URL, HUBSPOT_WRITE_SCOPES

GOOGLE_AUTH, GOOGLE_TOKEN = "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token"
SLACK_AUTH, SLACK_TOKEN = "https://slack.com/oauth/v2/authorize", "https://slack.com/api/oauth.v2.access"
HUBSPOT_AUTH, HUBSPOT_TOKEN = "https://app.hubspot.com/oauth/authorize", HUBSPOT_TOKEN_URL
ASANA_AUTH, ASANA_TOKEN = "https://app.asana.com/-/oauth_authorize", ASANA_TOKEN_URL


@dataclass(frozen=True)
class OAuthProvider:
    id: str
    label: str
    family: str                       # "google" | "slack"
    base_url: str                     # stored in the connection's config
    read_scopes: FrozenSet[str]
    write_scopes: FrozenSet[str]

    def scopes(self, allow_write: bool) -> FrozenSet[str]:
        return self.read_scopes | (self.write_scopes if allow_write else frozenset())


PROVIDERS: Dict[str, OAuthProvider] = {
    "gmail": OAuthProvider("gmail", "Gmail", "google", "https://gmail.googleapis.com", GMAIL_SCOPES, GMAIL_WRITE_SCOPES),
    "google_calendar": OAuthProvider("google_calendar", "Google Calendar", "google", "https://www.googleapis.com",
                                     CALENDAR_SCOPES, CALENDAR_WRITE_SCOPES),
    "slack": OAuthProvider("slack", "Slack", "slack", "https://slack.com/api",
                           frozenset({"channels:read", "channels:history"}), frozenset({"chat:write"})),
    "hubspot": OAuthProvider("hubspot", "HubSpot", "hubspot", "https://api.hubapi.com", HUBSPOT_SCOPES, HUBSPOT_WRITE_SCOPES),
    # Asana: the connector is read-only and the app's own scopes bound access, so there is nothing extra to ask for.
    "asana": OAuthProvider("asana", "Asana", "asana", "https://app.asana.com/api/1.0", frozenset(), frozenset()),
}


def client_credentials(settings: Settings, family: str) -> Optional[Tuple[str, str]]:
    cid = getattr(settings, f"oauth_{family}_client_id", None)
    sec = getattr(settings, f"oauth_{family}_client_secret", None)
    secret = sec.get_secret_value().strip() if sec else ""
    return (cid.strip(), secret) if cid and cid.strip() and secret else None


def is_available(settings: Settings, provider: OAuthProvider) -> bool:
    return bool(settings.oauth_redirect_base and settings.frontend_url and client_credentials(settings, provider.family))


def redirect_uri(settings: Settings) -> str:
    return f"{(settings.oauth_redirect_base or '').rstrip('/')}/oauth/callback"

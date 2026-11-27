"""HubSpot and Asana with OAuth refresh tokens (U5b).

Their access tokens expire within about an hour, so these connections store `client_id:client_secret:refresh_token`
(config `auth: "oauth"`, plus `oauth_url`, the provider's token endpoint) and use the same TokenManager as Gmail. The
existing static-token connectors are untouched and still used whenever `auth` is absent.
"""
from typing import Any, Dict, FrozenSet

from app.connectors.project.asana import AsanaConnector, check_asana_config
from app.connectors.crm.hubspot import HubSpotConnector
from app.connectors.errors import ConnectorConfigError
from app.connectors.oauth import OAuthConnector, check_oauth_config

HUBSPOT_SCOPES: FrozenSet[str] = frozenset({"crm.objects.contacts.read"})
HUBSPOT_WRITE_SCOPES: FrozenSet[str] = frozenset({"crm.objects.contacts.write"})
HUBSPOT_TOKEN_URL = "https://api.hubapi.com/oauth/v1/token"
ASANA_TOKEN_URL = "https://app.asana.com/-/oauth_token"


def is_oauth(config: Dict[str, Any]) -> bool:
    return isinstance(config, dict) and config.get("auth") == "oauth"


def check_auth_mode(config: Dict[str, Any]) -> None:
    if isinstance(config, dict) and "auth" in config and config["auth"] != "oauth":
        raise ConnectorConfigError('config.auth must be "oauth" when present')
    if is_oauth(config) and not config.get("oauth_url"):
        raise ConnectorConfigError("config.oauth_url is required for OAuth connections")


def check_hubspot_config(config: Dict[str, Any]) -> None:
    check_auth_mode(config)
    check_oauth_config(config)            # allow_write must be a boolean; oauth_url, when present, must be a public URL


def check_asana_any_config(config: Dict[str, Any]) -> None:
    check_asana_config(config)
    check_auth_mode(config)
    if is_oauth(config):
        check_oauth_config(config)


class HubSpotOAuthConnector(OAuthConnector, HubSpotConnector):
    allowed_scopes = HUBSPOT_SCOPES
    write_scopes = HUBSPOT_WRITE_SCOPES

    def __init__(self, config, *, allow_write: bool = False, **kw):
        super().__init__(config, allow_write=allow_write, **kw)
        self.allow_write = allow_write      # HubSpotConnector.__init__ ran with its default; restore the real value


class AsanaOAuthConnector(OAuthConnector, AsanaConnector):
    allowed_scopes: FrozenSet[str] = frozenset()      # Asana returns no scope field; the app's own scopes bound access
    secret_tail_has_colon = True

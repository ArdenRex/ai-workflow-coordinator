"""U5b: HubSpot and Asana with OAuth refresh tokens. Fake provider servers only; no network."""
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr

from app.config import Settings
from app.connectors import registry as creg
from app.connectors.base import ConnectorConfig
from app.connectors.errors import ConnectorConfigError
from app.connectors.oauth_variants import AsanaOAuthConnector, HubSpotOAuthConnector
from app.connectors.crm.hubspot import HubSpotConnector
from app.connectors.project.asana import AsanaConnector
from tests.conftest import TEST_DB_URL
from tests.test_workspace_connectors import public_dns  # noqa: F401  (autouse fixture)

TOKEN_URL = "https://oauth.test/token"
HS_SECRET = "hs-client-id:hs-client-secret:hs-refresh-SECRET-1"
AS_REFRESH = "1/1200:asana-refresh-SECRET-2"                 # Asana refresh tokens contain ":"
AS_SECRET = f"as-client-id:as-client-secret:{AS_REFRESH}"


class Fake:
    def __init__(self):
        self.token_forms, self.api, self.n = [], [], 0
        self.transport = httpx.MockTransport(self.handle)

    def handle(self, req):
        if req.url.host == "oauth.test":
            self.token_forms.append({k: v[0] for k, v in parse_qs(req.content.decode()).items()})
            self.n += 1
            return httpx.Response(200, json={"access_token": f"tok-{self.n}-abcdef", "expires_in": 1800, "token_type": "bearer"})
        self.api.append((req.url.host, req.url.path, req.headers.get("authorization")))
        if req.url.path == "/crm/v3/objects/contacts":
            return httpx.Response(200, json={"results": [], "paging": None})
        if req.url.path == "/users/me":
            return httpx.Response(200, json={"data": {"gid": "1", "name": "A"}})
        return httpx.Response(404)


def cfg(url, secret):
    return ConnectorConfig(base_url=url, auth_token=SecretStr(secret))


def test_hubspot_refreshes_its_token_and_keeps_the_write_flag():
    f = Fake()
    for flag in (False, True):
        c = HubSpotOAuthConnector(cfg("https://hub.test", HS_SECRET), allow_write=flag, token_url=TOKEN_URL, transport=f.transport)
        assert c.allow_write is flag
        assert ("lead.create" in [x.name for x in c.capabilities()]) is flag
    c._request("GET", "/crm/v3/objects/contacts", params={"limit": 1})
    assert f.token_forms[-1] == {"grant_type": "refresh_token", "refresh_token": "hs-refresh-SECRET-1",
                                 "client_id": "hs-client-id", "client_secret": "hs-client-secret"}
    assert f.api[-1] == ("hub.test", "/crm/v3/objects/contacts", f"Bearer tok-{f.n}-abcdef")
    assert all("SECRET" not in str(a) for a in f.api)


def test_asana_keeps_a_refresh_token_that_contains_a_colon_and_the_workspace():
    f = Fake()
    c = AsanaOAuthConnector(cfg("https://asana.test", AS_SECRET), workspace_gid="1200", token_url=TOKEN_URL, transport=f.transport)
    assert c.workspace_gid == "1200"
    c._request("GET", "/users/me", params={})
    assert f.token_forms[-1]["refresh_token"] == AS_REFRESH and f.token_forms[-1]["client_secret"] == "as-client-secret"
    assert f.api[-1][2] == f"Bearer tok-{f.n}-abcdef"


def test_a_gmail_style_secret_is_still_strict_about_colons():
    from app.connectors.email.gmail import GmailConnector
    with pytest.raises(ConnectorConfigError):
        GmailConnector(cfg("https://gmail.test", "a:b:c:d"), token_url=TOKEN_URL, transport=Fake().transport)


def settings():
    return Settings(app_env="test", database_url=TEST_DB_URL, _env_file=None)


def test_the_registry_uses_the_oauth_variant_only_when_the_connection_says_so():
    s = settings()
    hub = {"base_url": "https://api.hubapi.com", "allow_write": True}
    assert type(creg.get_spec("hubspot").build(hub, "pat-na1-static-token-1", s)) is HubSpotConnector
    c = creg.get_spec("hubspot").build({**hub, "auth": "oauth", "oauth_url": "https://api.hubapi.com/oauth/v1/token"}, HS_SECRET, s)
    assert type(c) is HubSpotOAuthConnector and c.allow_write is True
    asa = {"base_url": "https://app.asana.com/api/1.0", "workspace_gid": "1200"}
    assert type(creg.get_spec("asana").build(asa, "1/2:static-pat-12345678", s)) is AsanaConnector
    a = creg.get_spec("asana").build({**asa, "auth": "oauth", "oauth_url": "https://app.asana.com/-/oauth_token"}, AS_SECRET, s)
    assert type(a) is AsanaOAuthConnector and a.workspace_gid == "1200"


@pytest.mark.parametrize("provider,config", [
    ("hubspot", {"base_url": "https://api.hubapi.com", "auth": "basic"}),
    ("hubspot", {"base_url": "https://api.hubapi.com", "auth": "oauth"}),                      # no oauth_url
    ("hubspot", {"base_url": "https://api.hubapi.com", "auth": "oauth", "oauth_url": "http://127.0.0.1/t"}),
    ("asana", {"base_url": "https://app.asana.com/api/1.0", "workspace_gid": "1", "auth": "oauth"}),
    ("asana", {"base_url": "https://app.asana.com/api/1.0", "workspace_gid": "x", "auth": "oauth", "oauth_url": "https://a.test/t"}),
])
def test_bad_oauth_config_is_refused_when_the_connection_is_created(provider, config):
    with pytest.raises(ConnectorConfigError):
        creg.validate_config(provider, config, settings())

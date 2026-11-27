"""U5: one-click connect. The provider's servers are replaced by an in-memory transport; no network is used."""
import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from sqlalchemy import select, text

from app.config import Settings, get_settings
from app.credentials_service import CredentialService
from app.models.credentials import Credential
from app.models.kernel import SystemEvent
from app.models.oauth import OAuthState
from app.oauth import service
from tests.conftest import TEST_DB_URL
from tests.test_credentials_api import team  # noqa: F401  (fixture)

GCODE, REFRESH, XOXB = "auth-code-123456", "1//refresh-token-abcdef", "xoxb-1234-5678-abcdefgh"


def conf(**kw):
    base = dict(app_env="test", database_url=TEST_DB_URL, _env_file=None, oauth_redirect_base="https://api.test",
                frontend_url="https://app.test", oauth_google_client_id="gcid.apps", oauth_google_client_secret="GOCSPX-sec",
                oauth_slack_client_id="123.456", oauth_slack_client_secret="slack-sec",
                oauth_hubspot_client_id="hs-cid", oauth_hubspot_client_secret="hs-sec",
                oauth_asana_client_id="9876", oauth_asana_client_secret="as-sec")
    base.update(kw)
    return Settings(**base)


def partial(**kw):
    """Settings that startup validation would refuse, to prove the routes still behave if they ever occur."""
    s = conf()
    for k, v in kw.items():
        setattr(s, k, v)
    return s


@pytest.fixture
def oauth(app, monkeypatch):
    s = conf()
    app.dependency_overrides[get_settings] = lambda: s
    seen = []

    def fake(request: httpx.Request):
        form = parse_qs(request.content.decode())
        seen.append((str(request.url), form))
        host = request.url.host
        if "googleapis" in host:
            return httpx.Response(200, json=fake.google)
        if "hubapi" in host:
            return httpx.Response(200, json=fake.hubspot)
        if "asana" in host:
            return httpx.Response(200, json=fake.asana_me if request.url.path.endswith("/users/me") else fake.asana)
        return httpx.Response(200, json=fake.slack)
    fake.google = {"access_token": "ya29.abcdefgh", "token_type": "Bearer", "expires_in": 3600, "refresh_token": REFRESH,
                   "scope": "https://www.googleapis.com/auth/gmail.readonly openid"}
    fake.slack = {"ok": True, "access_token": XOXB, "token_type": "bot", "scope": "channels:read,channels:history"}
    monkeypatch.setattr(service, "HTTP_TRANSPORT", httpx.MockTransport(fake))
    fake.hubspot = {"access_token": "CJSP5qf1KhICAQE-access", "refresh_token": "hs-refresh-token-77", "expires_in": 1800, "token_type": "bearer"}
    fake.asana = {"access_token": "asana-access-token-1", "refresh_token": "1/1200:asana-refresh-88", "expires_in": 3600,
                  "token_type": "bearer", "data": {"id": 1, "name": "A"}}
    fake.asana_me = {"data": {"workspaces": [{"gid": "1200"}]}}
    return s, fake, seen


def begin(client, h, ws, provider="gmail", **kw):
    r = client.post(f"/workspaces/{ws['id']}/oauth/start", json={"provider": provider, **kw}, headers=h)
    assert r.status_code == 200, r.text
    url = r.json()["authorize_url"]
    return url, parse_qs(urlparse(url).query)["state"][0]


def back(client, state, code=GCODE, **extra):
    r = client.get("/oauth/callback", params={"state": state, "code": code, **extra}, follow_redirects=False)
    assert r.status_code == 303
    return r.headers["location"], r


def creds(db, ws):
    return list(db.scalars(select(Credential).where(Credential.workspace_id == ws["id"])))


def test_providers_are_listed_for_connectors_only_and_availability_follows_config(client, team, app):
    hs, ws = team
    url = f"/workspaces/{ws['id']}/oauth/providers"
    app.dependency_overrides[get_settings] = lambda: conf()
    r = client.get(url, headers=hs["admin"])
    assert {p["provider"]: p["available"] for p in r.json()} == {"gmail": True, "google_calendar": True, "slack": True, "hubspot": True, "asana": True}
    app.dependency_overrides[get_settings] = lambda: partial(oauth_slack_client_secret=None, frontend_url=None)
    assert not any(p["available"] for p in client.get(url, headers=hs["admin"]).json())
    assert client.get(url, headers=hs["member"]).status_code == 403 and client.get(url, headers=hs["viewer"]).status_code == 403
    assert client.get(url, headers=hs["outsider"]).status_code == 404 and client.get(url).status_code == 401


def test_start_asks_only_for_read_access_unless_changes_are_allowed(client, team, oauth):
    hs, ws = team
    url, state = begin(client, hs["admin"], ws)
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://accounts.google.com/") and q["client_id"] == ["gcid.apps"] and q["access_type"] == ["offline"]
    assert q["redirect_uri"] == ["https://api.test/oauth/callback"] and q["scope"] == ["https://www.googleapis.com/auth/gmail.readonly"]
    assert "GOCSPX" not in url
    write = parse_qs(urlparse(begin(client, hs["admin"], ws, allow_write=True)[0]).query)["scope"][0]
    assert "gmail.send" in write and "gmail.readonly" in write
    sl = parse_qs(urlparse(begin(client, hs["admin"], ws, "slack")[0]).query)
    assert sl["scope"] == ["channels:history,channels:read"] and "slack-sec" not in str(sl)


def test_start_is_permission_checked_and_rejects_unknown_or_unconfigured(client, team, oauth, app):
    hs, ws = team
    u = f"/workspaces/{ws['id']}/oauth/start"
    assert client.post(u, json={"provider": "gmail"}, headers=hs["member"]).status_code == 403
    assert client.post(u, json={"provider": "gmail"}, headers=hs["outsider"]).status_code == 404
    assert client.post(u, json={"provider": "gmail"}).status_code == 401
    assert client.post(u, json={"provider": "nope"}, headers=hs["admin"]).status_code == 422
    assert client.post(u, json={"provider": "gmail", "name": "bad/name"}, headers=hs["admin"]).status_code == 422
    app.dependency_overrides[get_settings] = lambda: partial(oauth_google_client_id=None)
    r = client.post(u, json={"provider": "gmail"}, headers=hs["admin"])
    assert r.status_code == 503 and "not set up" in r.json()["detail"]


def test_google_connect_stores_an_encrypted_read_only_connection_and_returns_nothing_secret(client, team, oauth, db_session):
    hs, ws = team
    s, fake, seen = oauth
    _, state = begin(client, hs["admin"], ws)
    loc, resp = back(client, state)
    assert loc == "https://app.test/connections?connected=gmail"
    assert resp.headers["cache-control"] == "no-store" and resp.headers["referrer-policy"] == "no-referrer"
    assert GCODE not in resp.text and REFRESH not in resp.text and REFRESH not in loc
    (c,) = creds(db_session, ws)
    assert (c.provider, c.name, c.is_active) == ("gmail", "Gmail", True)
    assert c.config == {"base_url": "https://gmail.googleapis.com", "allow_write": False}
    assert CredentialService(db_session, s).reveal_secret(ws["id"], c.id) == f"gcid.apps:GOCSPX-sec:{REFRESH}"
    assert REFRESH not in c.secret_ciphertext
    assert seen[0][1]["code"] == [GCODE] and seen[0][1]["grant_type"] == ["authorization_code"]
    dump = " ".join(str(v) for t in ("system_events", "oauth_states") for r_ in db_session.execute(text(f"select * from {t}")).all() for v in r_)
    assert REFRESH not in dump and GCODE not in dump and "GOCSPX" not in dump
    ev = db_session.scalars(select(SystemEvent).where(SystemEvent.event_type == "oauth.connected")).one()
    assert ev.workspace_id == ws["id"] and ev.payload == {"provider": "gmail", "allow_write": False}
    assert client.get(f"/workspaces/{ws['id']}/credentials", headers=hs["admin"]).json()[0]["provider"] == "gmail"


def test_slack_connect_stores_the_bot_token_and_a_second_connection_gets_a_free_name(client, team, oauth, db_session):
    hs, ws = team
    s, fake, seen = oauth
    for _ in range(2):
        _, st = begin(client, hs["admin"], ws, "slack")
        assert back(client, st, "slack-code")[0].endswith("connected=slack")
    a, b = sorted(creds(db_session, ws), key=lambda c: c.name)
    assert (a.name, b.name) == ("Slack", "Slack 2")
    assert CredentialService(db_session, s).reveal_secret(ws["id"], a.id) == XOXB
    assert a.config["base_url"] == "https://slack.com/api"


def test_the_state_works_once_and_bad_states_create_nothing(client, team, oauth, db_session):
    hs, ws = team
    _, state = begin(client, hs["admin"], ws)
    assert "connected=gmail" in back(client, state)[0]
    assert back(client, state)[0].endswith("connect_error=invalid_state")                 # replay
    assert back(client, "x" * 40)[0].endswith("connect_error=invalid_state")             # unknown
    assert client.get("/oauth/callback", follow_redirects=False).headers["location"].endswith("connect_error=invalid_state")
    assert len(creds(db_session, ws)) == 1
    _, old = begin(client, hs["admin"], ws)
    row = db_session.scalars(select(OAuthState).where(OAuthState.used_at.is_(None))).one()
    row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
    db_session.commit()
    assert back(client, old)[0].endswith("connect_error=invalid_state") and len(creds(db_session, ws)) == 1


def test_declining_at_the_provider_is_a_calm_cancel_and_spends_the_state(client, team, oauth, db_session):
    hs, ws = team
    _, state = begin(client, hs["admin"], ws)
    loc, _ = back(client, state, error="access_denied")
    assert loc.endswith("connect_error=cancelled") and creds(db_session, ws) == []
    assert back(client, state)[0].endswith("connect_error=invalid_state")


@pytest.mark.parametrize("patch,code", [
    ({"refresh_token": None}, "no_refresh_token"),
    ({"scope": "https://www.googleapis.com/auth/gmail.readonly https://mail.google.com/"}, "too_much_access"),
    ({"scope": "https://www.googleapis.com/auth/gmail.send"}, "too_much_access"),          # write scope without allow_write
])
def test_google_responses_that_are_unsafe_are_refused(client, team, oauth, db_session, patch, code):
    hs, ws = team
    s, fake, seen = oauth
    fake.google = {**fake.google, **patch}
    _, state = begin(client, hs["admin"], ws)
    assert back(client, state)[0].endswith(f"connect_error={code}") and creds(db_session, ws) == []
    ev = db_session.scalars(select(SystemEvent).where(SystemEvent.event_type == "oauth.failed")).one()
    assert ev.payload == {"provider": "gmail", "code": code}


def test_provider_failures_never_echo_provider_text(client, team, oauth, db_session):
    hs, ws = team
    s, fake, seen = oauth
    fake.slack = {"ok": False, "error": "invalid_code SECRET-DETAIL"}
    _, st = begin(client, hs["admin"], ws, "slack")
    loc, resp = back(client, st)
    assert loc.endswith("connect_error=provider_refused") and "SECRET-DETAIL" not in loc + resp.text and creds(db_session, ws) == []
    fake.slack = {"ok": True, "access_token": "not-a-bot-token", "token_type": "bot"}
    _, st = begin(client, hs["admin"], ws, "slack")
    assert back(client, st)[0].endswith("connect_error=provider_error")


def test_a_person_who_lost_the_right_in_between_connects_nothing(client, team, oauth, db_session):
    hs, ws = team
    _, state = begin(client, hs["admin"], ws)
    from app.models.identity import Membership
    m = db_session.scalars(select(Membership).where(Membership.workspace_id == ws["id"], Membership.role == "admin")).one()
    m.is_active = False
    db_session.commit()
    assert back(client, state)[0].endswith("connect_error=not_allowed") and creds(db_session, ws) == []


def test_the_connection_lands_only_in_the_workspace_that_started_it(client, team, oauth, db_session):
    from tests.test_workspaces_api import mkws
    hs, ws = team
    other = mkws(client, hs["outsider"], "Other")
    _, state = begin(client, hs["admin"], ws)
    back(client, state)
    assert len(creds(db_session, ws)) == 1 and creds(db_session, other) == []


def test_misconfigured_one_click_settings_fail_at_startup():
    for bad in ({"app_env": "production", "oauth_redirect_base": "http://api.test"},
                {"app_env": "production", "frontend_url": "http://app.test"},
                {"oauth_redirect_base": "ftp://x"}, {"oauth_google_client_id": "only-an-id"},
                {"oauth_slack_client_secret": "only-a-secret"}):
        with pytest.raises(ValueError):
            Settings(database_url=TEST_DB_URL, _env_file=None, **{"app_env": "test", **bad})
    assert Settings(app_env="test", database_url=TEST_DB_URL, _env_file=None).oauth_google_client_id is None


def test_hubspot_connect_keeps_a_refresh_token_and_asks_for_read_access_first(client, team, oauth, db_session):
    hs, ws = team
    s, fake, seen = oauth
    url, state = begin(client, hs["admin"], ws, "hubspot")
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://app.hubspot.com/oauth/authorize") and q["scope"] == ["crm.objects.contacts.read"]
    assert "hs-sec" not in url and "scope=crm.objects.contacts.read" in url
    wq = parse_qs(urlparse(begin(client, hs["admin"], ws, "hubspot", allow_write=True)[0]).query)["scope"][0]
    assert set(wq.split()) == {"crm.objects.contacts.read", "crm.objects.contacts.write"}
    assert back(client, state)[0].endswith("connected=hubspot")
    (c,) = creds(db_session, ws)
    assert c.config == {"base_url": "https://api.hubapi.com", "allow_write": False, "auth": "oauth",
                        "oauth_url": "https://api.hubapi.com/oauth/v1/token"}
    assert CredentialService(db_session, s).reveal_secret(ws["id"], c.id) == "hs-cid:hs-sec:hs-refresh-token-77"
    assert "CJSP5qf1KhICAQE-access" not in c.secret_ciphertext and seen[-1][1]["grant_type"] == ["authorization_code"]


def test_asana_connect_finds_the_single_workspace_and_keeps_a_colon_refresh_token(client, team, oauth, db_session):
    hs, ws = team
    s, fake, seen = oauth
    url, state = begin(client, hs["admin"], ws, "asana", allow_write=True)               # nothing to write with: ignored
    assert url.startswith("https://app.asana.com/-/oauth_authorize") and "scope" not in parse_qs(urlparse(url).query)
    assert back(client, state)[0].endswith("connected=asana")
    (c,) = creds(db_session, ws)
    assert c.config == {"base_url": "https://app.asana.com/api/1.0", "allow_write": False, "auth": "oauth",
                        "oauth_url": "https://app.asana.com/-/oauth_token", "workspace_gid": "1200"}
    assert CredentialService(db_session, s).reveal_secret(ws["id"], c.id) == "9876:as-sec:1/1200:asana-refresh-88"
    me = [x for x in seen if x[0].endswith("/users/me?opt_fields=workspaces.gid")]
    assert me


@pytest.mark.parametrize("me", [{"data": {"workspaces": [{"gid": "1"}, {"gid": "2"}]}}, {"data": {"workspaces": []}},
                                {"data": {"workspaces": [{"gid": "abc"}]}}, {"data": None}])
def test_asana_with_no_single_workspace_connects_nothing(client, team, oauth, db_session, me):
    hs, ws = team
    oauth[1].asana_me = me
    _, state = begin(client, hs["admin"], ws, "asana")
    assert back(client, state)[0].endswith("connect_error=choose_workspace") and creds(db_session, ws) == []


def test_a_refresh_token_is_required_for_hubspot_and_asana(client, team, oauth, db_session):
    hs, ws = team
    fake = oauth[1]
    fake.hubspot = {k: v for k, v in fake.hubspot.items() if k != "refresh_token"}
    fake.asana = {k: v for k, v in fake.asana.items() if k != "refresh_token"}
    for prov in ("hubspot", "asana"):
        _, state = begin(client, hs["admin"], ws, prov)
        assert back(client, state)[0].endswith("connect_error=no_refresh_token")
    assert creds(db_session, ws) == []

"""C12: sensitive workspace actions need a confirmed email, but only while email can be sent. Proves: each listed action is refused for an
unconfirmed member and allowed once confirmed; nothing is enforced when email is off or the setting is off; sign-in, reads, running the AI,
a person's own privacy rights and leaving a workspace are never blocked; outsiders still get 404 (no leak); /auth/me tells the app when to nudge;
and a sweep forces a decision for every mutating workspace route, so a new route cannot skip it."""
import re

import pytest
from sqlalchemy import select

from app.api.deps import get_current_user  # noqa: F401
from app.config import get_settings
from app.models.base import utcnow
from app.models.enums import Role
from app.models.identity import Membership, User
from app.security.confirmed_email import GATED, MESSAGE, needs_confirmed_email
from tests.route_discovery import api_routes
from tests.test_approval_alerts import person, workspace
from tests.test_auth_api import reg
from tests.test_invites import H
from tests.test_password_reset import mail  # noqa: F401

SAMPLE = {"POST": {}, "PUT": {}, "PATCH": {}, "DELETE": None}


def unconfirmed_owner(c, db, email="newbie@example.com"):
    reg(c, email)
    ws = c.post("/workspaces", json={"name": "Fresh Co"}, headers=H(c, email)).json()["id"]
    assert db.scalar(select(User).where(User.email == email)).email_verified_at is None
    return ws, H(c, email)


def concrete(template, ws):
    return re.sub(r"{[^}]+}", "00000000-0000-0000-0000-000000000000", template.replace("{workspace_id}", ws))


GATED_SAMPLES = [("POST", "members"), ("PATCH", "members/X"), ("DELETE", "members/X"), ("POST", "invites"), ("DELETE", "invites/X"),
                 ("POST", "credentials"), ("DELETE", "credentials/X"), ("POST", "credentials/X/rotate"), ("POST", "oauth/start"),
                 ("POST", "approvals/X/approve"), ("POST", "approvals/X/reject"), ("PUT", "policy"), ("PUT", "ai-usage/limit"),
                 ("POST", "billing/checkout"), ("POST", "billing/portal")]


@pytest.mark.parametrize("method,rest", GATED_SAMPLES)
def test_each_listed_action_is_refused_until_confirmed(mail, db_session, method, rest):
    c, _, _ = mail
    ws, h = unconfirmed_owner(c, db_session)
    url = f"/workspaces/{ws}/{rest.replace('X', '00000000-0000-0000-0000-000000000000')}"
    r = c.request(method, url, headers=h, json={})
    assert r.status_code == 403 and r.json()["detail"] == MESSAGE, (method, rest, r.status_code, r.text[:120])
    db_session.scalar(select(User).where(User.email == "newbie@example.com")).email_verified_at = utcnow(); db_session.commit()
    r = c.request(method, url, headers=H(c, "newbie@example.com"), json={})
    assert r.json().get("detail") != MESSAGE                                    # past the gate (it may fail later for other reasons)


def test_the_listed_samples_cover_the_whole_gated_list():
    assert len(GATED_SAMPLES) == len(GATED)
    for method, rest in GATED_SAMPLES:
        assert needs_confirmed_email(method, f"/workspaces/w1/{rest}"), (method, rest)


def test_nothing_is_enforced_when_email_is_off_or_the_setting_is_off(mail, db_session, app):
    c, _, application = mail
    ws, h = unconfirmed_owner(c, db_session)
    s = application.dependency_overrides[get_settings]()
    s.require_confirmed_email = False
    assert c.put(f"/workspaces/{ws}/policy", headers=h, json={}).json().get("detail") != MESSAGE
    s.require_confirmed_email = True
    assert c.put(f"/workspaces/{ws}/policy", headers=h, json={}).status_code == 403
    application.state.email_sender.available = False                           # email cannot be sent: nobody could ever confirm
    assert c.put(f"/workspaces/{ws}/policy", headers=h, json={}).json().get("detail") != MESSAGE


def test_default_settings_with_email_disabled_never_enforce(client, db_session):
    reg(client, "solo@example.com")
    ws = client.post("/workspaces", json={"name": "Solo"}, headers=H(client, "solo@example.com")).json()["id"]
    assert client.put(f"/workspaces/{ws}/policy", headers=H(client, "solo@example.com"), json={}).json().get("detail") != MESSAGE


def blocked(r):
    try:
        body = r.json()
    except ValueError:
        return False
    return isinstance(body, dict) and body.get("detail") == MESSAGE


def test_sign_in_reads_ai_work_and_privacy_rights_are_never_blocked(mail, db_session):
    c, _, _ = mail
    ws, h = unconfirmed_owner(c, db_session)
    for method, url, body in (("GET", f"/workspaces/{ws}/members", None), ("GET", f"/workspaces/{ws}/approvals", None),
                              ("POST", f"/workspaces/{ws}/memory", {}), ("POST", f"/workspaces/{ws}/agents/runs", {}),
                              ("POST", f"/workspaces/{ws}/activity/export", {}), ("POST", "/workspaces", {"name": "Second"}),
                              ("GET", "/auth/me", None), ("GET", "/auth/me/export", None), ("GET", f"/workspaces/{ws}/export", None)):
        r = c.request(method, url, headers=h, json=body) if body is not None else c.request(method, url, headers=h)
        assert not blocked(r), (method, url)
    assert c.post("/auth/login", json={"email": "newbie@example.com", "password": "Correct-Horse-9!"}).status_code != 403
    r = c.delete(f"/workspaces/{ws}", headers=h)                                 # deleting what you made is a right, not a sensitive action
    assert not blocked(r) and r.status_code != 403


def test_leaving_a_workspace_yourself_is_never_blocked(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    person(c, db_session, "mem@example.com", ws, Role.MEMBER, verified=False)
    uid = db_session.scalar(select(User.id).where(User.email == "mem@example.com"))
    r = c.delete(f"/workspaces/{ws}/members/{uid}", headers=H(c, "mem@example.com"))
    assert r.status_code != 403 or r.json()["detail"] != MESSAGE
    assert needs_confirmed_email("DELETE", f"/workspaces/w/members/{uid}", caller_id=uid) is False
    assert needs_confirmed_email("DELETE", f"/workspaces/w/members/{uid}", caller_id="someone-else") is True


def test_an_outsider_still_gets_404_not_403(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    reg(c, "stranger@example.com")
    r = c.put(f"/workspaces/{ws}/policy", headers=H(c, "stranger@example.com"), json={})
    assert r.status_code == 404


def test_me_says_when_to_nudge_and_only_then(mail, db_session):
    c, _, application = mail
    reg(c, "ann@example.com")
    assert c.get("/auth/me", headers=H(c, "ann@example.com")).json()["email_confirmation_required"] is True
    db_session.scalar(select(User).where(User.email == "ann@example.com")).email_verified_at = utcnow(); db_session.commit()
    assert c.get("/auth/me", headers=H(c, "ann@example.com")).json()["email_confirmation_required"] is False
    reg(c, "bob@example.com")
    application.state.email_sender.available = False
    assert c.get("/auth/me", headers=H(c, "bob@example.com")).json()["email_confirmation_required"] is False


def test_the_path_rules_are_exact():
    assert needs_confirmed_email("PUT", "/workspaces/w/policy") and needs_confirmed_email("PUT", "/workspaces/w/policy/")
    assert not needs_confirmed_email("GET", "/workspaces/w/policy")
    assert not needs_confirmed_email("PUT", "/workspaces/w/policy/extra")
    assert not needs_confirmed_email("POST", "/workspaces/w/members/x/extra")
    assert not needs_confirmed_email("POST", "/workspaces/w/memory") and not needs_confirmed_email("POST", "/auth/password")
    assert not needs_confirmed_email("POST", "/workspaces")


NOT_GATED = {
    ("DELETE", "/workspaces/{workspace_id}"),                                   # a person's own right to delete what they made
    ("POST", "/workspaces/{workspace_id}/credentials/{credential_id}/test"),
    ("POST", "/workspaces/{workspace_id}/ai/understand"), ("POST", "/workspaces/{workspace_id}/ai/plan"),
    ("POST", "/workspaces/{workspace_id}/agents/runs"), ("POST", "/workspaces/{workspace_id}/agents/runs/{run_id}/cancel"),
    ("POST", "/workspaces/{workspace_id}/agents/runs/{run_id}/resume"),
    ("POST", "/workspaces/{workspace_id}/plans"), ("POST", "/workspaces/{workspace_id}/plans/{plan_id}/run"),
    ("POST", "/workspaces/{workspace_id}/plans/{plan_id}/cancel"),
    ("POST", "/workspaces/{workspace_id}/activity/export"),
    ("DELETE", "/workspaces/{workspace_id}/memory/documents/{document_id}"), ("PUT", "/workspaces/{workspace_id}/memory/documents/{document_id}"),
    ("POST", "/workspaces/{workspace_id}/memory/search"), ("POST", "/workspaces/{workspace_id}/memory"),
    ("DELETE", "/workspaces/{workspace_id}/memory/{memory_id}"),
    ("POST", "/workspaces/{workspace_id}/workflows"), ("POST", "/workspaces/{workspace_id}/workflows/{key}/versions/{version}/archive"),
    ("POST", "/workspaces/{workspace_id}/workflows/{key}/runs"), ("POST", "/workspaces/{workspace_id}/workflow-runs/{run_id}/drive"),
    ("POST", "/workspaces/{workspace_id}/workflow-runs/{run_id}/cancel"), ("POST", "/workspaces/{workspace_id}/workflow-events"),
    ("POST", "/workspaces/{workspace_id}/workflow-schedules"), ("POST", "/workspaces/{workspace_id}/workflow-schedules/disarm"),
    ("POST", "/workspaces/{workspace_id}/workflow-tick"),
    ("POST", "/workspaces/{workspace_id}/capabilities/attention"), ("POST", "/workspaces/{workspace_id}/capabilities/opportunities"),
    ("POST", "/workspaces/{workspace_id}/capabilities/changes"), ("POST", "/workspaces/{workspace_id}/capabilities/meetings"),
}


def test_every_mutating_workspace_route_is_decided(app):
    seen = set()
    for route in api_routes(app, startswith="/workspaces/{workspace_id}"):
        for method in route.methods:
            if method in ("POST", "PUT", "PATCH", "DELETE"):
                seen.add((method, route.path))
    sample = lambda p: re.sub(r"{[^}]+}", "x", p)
    gated = {k for k in seen if needs_confirmed_email(k[0], sample(k[1]))}
    assert seen - gated == NOT_GATED, ("decide gated or not for:", sorted((seen - gated) ^ NOT_GATED))
    assert len(gated) == len(GATED)                                              # every gated entry is a real route

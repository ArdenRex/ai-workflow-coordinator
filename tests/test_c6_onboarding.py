"""C6: the onboarding read. Proves: a fresh workspace reports nothing done; each fact flips only for its real cause; answers a role could not
already read are null; one workspace's progress never leaks into another; the reply holds only the four booleans; outsiders get 404."""
from datetime import timedelta

from app.models.base import utcnow
from app.models.invite import WorkspaceInvite
from app.models.orchestration import PlanRecord
from tests.test_agent_runs_api import rig  # noqa: F401
from tests.test_credentials_api import create

KEYS = {"has_system", "has_rule", "has_goal", "has_teammate"}


def get(client, h, ws):
    return client.get(f"/workspaces/{ws['id']}/onboarding", headers=h)


def test_a_fresh_workspace_has_nothing_done_and_only_four_booleans(rig):
    client, hs, ws, other, _ = rig
    r = get(client, hs["outsider"], other)
    assert r.status_code == 200 and set(r.json()) == KEYS
    assert r.json() == {"has_system": False, "has_rule": False, "has_goal": False, "has_teammate": False}


def test_each_fact_flips_for_its_own_cause(rig):
    client, hs, ws, other, _ = rig
    h = hs["outsider"]
    assert create(client, h, other).status_code == 201
    assert get(client, h, other).json() == {"has_system": True, "has_rule": False, "has_goal": False, "has_teammate": False}
    assert client.put(f"/workspaces/{other['id']}/policy", json={"expected_version": 0, "autonomy_level": 2}, headers=h).status_code == 200
    assert get(client, h, other).json()["has_rule"] is True
    assert client.post(f"/workspaces/{other['id']}/members", json={"email": "viewer@x.com", "role": "viewer"}, headers=h).status_code == 201
    assert get(client, h, other).json()["has_teammate"] is True


def test_a_goal_counts_and_a_pending_invite_counts_but_an_expired_one_does_not(rig, db_session):
    client, hs, ws, other, _ = rig
    h = hs["outsider"]
    me = client.get("/auth/me", headers=h).json()["id"]
    db_session.add(PlanRecord(workspace_id=other["id"], requested_by=me, goal_digest="d" * 64, goal_chars=5, plan_digest="p" * 64, step_count=1))
    db_session.add(WorkspaceInvite(workspace_id=other["id"], email="a@x.com", invited_by=me, token_hash="h" * 64, expires_at=utcnow() - timedelta(days=1)))
    db_session.commit()
    j = get(client, h, other).json()
    assert j["has_goal"] is True and j["has_teammate"] is False                  # expired invitation is not progress
    db_session.add(WorkspaceInvite(workspace_id=other["id"], email="b@x.com", invited_by=me, token_hash="g" * 64, expires_at=utcnow() + timedelta(days=1)))
    db_session.commit()
    assert get(client, h, other).json()["has_teammate"] is True
    inv = db_session.query(WorkspaceInvite).filter_by(email="b@x.com").one()
    inv.revoked_at = utcnow(); db_session.commit()
    assert get(client, h, other).json()["has_teammate"] is False                 # revoked invitation is not progress


def test_a_role_only_learns_what_it_could_already_read(rig):
    client, hs, ws, other, _ = rig
    m = get(client, hs["member"], ws).json()                                     # member: can run goals, cannot read connections, rules or team admin
    assert m["has_goal"] is False and m["has_system"] is None and m["has_rule"] is None and m["has_teammate"] is None
    v = get(client, hs["viewer"], ws).json()
    assert v == {"has_system": None, "has_rule": None, "has_goal": None, "has_teammate": None}
    a = get(client, hs["admin"], ws).json()
    assert all(a[k] is not None for k in KEYS) and a["has_teammate"] is True


def test_progress_never_leaks_between_workspaces(rig):
    client, hs, ws, other, _ = rig
    assert create(client, hs["owner"], ws).status_code == 201
    assert get(client, hs["owner"], ws).json()["has_system"] is True
    assert get(client, hs["outsider"], other).json()["has_system"] is False


def test_outsiders_and_signed_out_callers_get_nothing(rig):
    client, hs, ws, other, _ = rig
    assert get(client, hs["outsider"], ws).status_code == 404
    assert client.get(f"/workspaces/{ws['id']}/onboarding").status_code == 401


def test_an_ai_provider_key_is_not_a_connected_business_system(rig):
    client, hs, ws, other, _ = rig
    h = hs["outsider"]
    r = client.post(f"/workspaces/{other['id']}/credentials", headers=h,
                    json={"provider": "llm", "name": "n1", "secret": "sk-cccccccc", "config": {"base_url": "https://llm.example/v1", "model": "m"}})
    assert r.status_code == 201, r.text
    assert get(client, h, other).json()["has_system"] is False


def test_a_removed_teammate_is_not_progress(rig):
    client, hs, ws, other, _ = rig
    h = hs["outsider"]
    uid = client.post(f"/workspaces/{other['id']}/members", json={"email": "viewer@x.com", "role": "viewer"}, headers=h).json()["user_id"]
    assert get(client, h, other).json()["has_teammate"] is True
    assert client.delete(f"/workspaces/{other['id']}/members/{uid}", headers=h).status_code in (200, 204)
    assert get(client, h, other).json()["has_teammate"] is False

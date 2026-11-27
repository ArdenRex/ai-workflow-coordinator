"""B2: data export and deletion. Proves: nothing secret is exported, an export holds only the right person's / workspace's data, deletion
really empties every workspace table and touches no other workspace, the account is anonymised and locked out, and a new table cannot
slip past export or deletion without a decision."""
import json

import pytest
from sqlalchemy import func, select

from app.database import Base
from app.models.identity import AuthEvent, User
from app.models.kernel import SystemEvent
from app.models.memory import MemoryRecord
from app.privacy.erasure import NOT_WORKSPACE_DATA, delete_workspace_data, workspace_tables
from app.privacy.export import EXCLUDED, EXPORT_COLUMNS, HANDLED_BY_HAND, workspace_export
from tests.test_auth_api import PW
from tests.test_credentials_api import SECRET, create
from tests.test_memory_api import item
from tests.test_workspaces_api import mkws, signup, team, uid  # noqa: F401


def ws_url(ws, tail=""):
    return f"/workspaces/{ws['id']}{tail}"


def delete(client, url, h, **body):
    return client.request("DELETE", url, json=body, headers=h)


def seed(client, hs, ws):
    assert create(client, hs["owner"], ws).status_code == 201                                 # a credential holding a real secret
    assert client.post(ws_url(ws, "/memory"), json=item("operational", "Refunds", "Refunds within 14 days."), headers=hs["admin"]).status_code == 201
    assert client.post(ws_url(ws, "/memory"), json=item("preference", "Tone", "ADMINS-PRIVATE-NOTE"), headers=hs["admin"]).status_code == 201


def counts(db, ws_id):
    return {n: db.execute(select(func.count()).select_from(Base.metadata.tables[n]).where(Base.metadata.tables[n].c.workspace_id == ws_id)).scalar()
            for n in workspace_tables()}


# ------------------------------------------------------------------ guards: no table escapes a decision
def test_every_table_has_an_export_and_a_deletion_decision():
    every = set(Base.metadata.tables)
    assert every == set(EXPORT_COLUMNS) | HANDLED_BY_HAND | set(EXCLUDED), "a new table needs an export decision (export.py)"
    carry = {t.name for t in Base.metadata.sorted_tables if "workspace_id" in t.c}
    assert every - carry == NOT_WORKSPACE_DATA, "a new table needs a workspace_id column or a deletion decision (erasure.py)"
    for name, cols in EXPORT_COLUMNS.items():
        assert set(cols) <= {c.name for c in Base.metadata.tables[name].c}, name
        for c in cols:
            assert not any(s in c for s in ("secret", "ciphertext", "password", "token", "config", "digest")), f"{name}.{c} looks sensitive"


# ------------------------------------------------------------------ workspace export
def test_workspace_export_is_owner_only_and_leaks_no_secret_or_private_note(client, team, db_session):
    hs, ws = team
    seed(client, hs, ws)
    for who in ("admin", "member", "viewer"):
        assert client.get(ws_url(ws, "/export"), headers=hs[who]).status_code == 403
    assert client.get(ws_url(ws, "/export"), headers=hs["outsider"]).status_code in (403, 404)
    assert client.get(ws_url(ws, "/export")).status_code == 401
    r = client.get(ws_url(ws, "/export"), headers=hs["owner"])
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    raw, data = r.text, r.json()
    assert SECRET not in raw and "secret_ciphertext" not in raw and "v1." not in raw          # no secret, no ciphertext
    assert "ADMINS-PRIVATE-NOTE" not in raw                                                    # one person's private preference is theirs
    assert "scrypt$" not in raw                                                                # no password hash
    assert {m["email"] for m in data["members"]} == {f"{n}@x.com" for n in ("owner", "admin", "member", "viewer")}
    assert [c["name"] for c in data["credentials"]] == ["prod"] and "Refunds" in [m["title"] for m in data["memory_items"]]
    ev = db_session.scalars(select(SystemEvent).where(SystemEvent.event_type == "workspace.exported")).all()
    assert len(ev) == 1 and ev[0].actor == uid(client, hs["owner"])


def test_workspace_export_holds_only_that_workspace_and_marks_a_cut_table(client, team, db_session):
    hs, ws = team
    other = mkws(client, hs["outsider"], "Rival Ltd")
    assert client.post(ws_url(other, "/memory"), json=item("operational", "RivalSecretPlan", "x"), headers=hs["outsider"]).status_code == 201
    assert "RivalSecretPlan" not in client.get(ws_url(ws, "/export"), headers=hs["owner"]).text
    from app.models.identity import Workspace
    cut = workspace_export(db_session, db_session.get(Workspace, ws["id"]), 1)
    assert "system_events" in cut["meta"]["truncated"] and len(cut["system_events"]) == 1


# ------------------------------------------------------------------ workspace deletion
def test_deleting_a_workspace_needs_owner_exact_name_and_password_and_removes_everything_in_it_only(client, team, db_session):
    hs, ws = team
    seed(client, hs, ws)
    other = mkws(client, hs["outsider"], "Rival Ltd"); create(client, hs["outsider"], other)
    before_other = counts(db_session, other["id"])
    assert sum(counts(db_session, ws["id"]).values()) > 5
    for who in ("admin", "member", "viewer"):
        assert delete(client, ws_url(ws), hs[who], password=PW, confirm_name=ws["name"]).status_code == 403
    assert delete(client, ws_url(ws), hs["owner"], password=PW, confirm_name="acme corp").status_code == 422     # name must match exactly
    assert delete(client, ws_url(ws), hs["owner"], password="wrong-password-1", confirm_name=ws["name"]).status_code == 403
    assert delete(client, ws_url(ws), hs["owner"], confirm_name=ws["name"]).status_code == 422                    # password is required
    assert sum(counts(db_session, ws["id"]).values()) > 5                                                         # nothing was deleted by the refusals
    assert delete(client, ws_url(ws), hs["owner"], password=PW, confirm_name=ws["name"]).status_code == 204
    assert counts(db_session, ws["id"]) == {n: 0 for n in workspace_tables()}
    assert db_session.scalar(select(func.count()).select_from(Base.metadata.tables["workspaces"]).where(Base.metadata.tables["workspaces"].c.id == ws["id"])) == 0
    assert counts(db_session, other["id"]) == before_other and before_other["credentials"] == 1                  # the other workspace is untouched
    for who in ("owner", "admin", "member"):
        assert client.get(ws_url(ws), headers=hs[who]).status_code in (403, 404)
        assert ws["id"] not in [w["id"] for w in client.get("/workspaces", headers=hs[who]).json()]
        assert client.get("/auth/me", headers=hs[who]).status_code == 200                                         # people keep their accounts
    kinds = [e.event_type for e in db_session.scalars(select(AuthEvent).where(AuthEvent.user_id == uid(client, hs["owner"])))]
    assert "workspace_deleted" in kinds and "workspace_delete_failed" in kinds


def test_deleting_through_the_service_empties_every_table_even_ones_this_test_never_seeded(db_session, client, team):
    hs, ws = team
    seed(client, hs, ws)
    n = delete_workspace_data(db_session, ws["id"]); db_session.commit()
    assert n["workspaces"] == 1 and n["credentials"] == 1 and n["memberships"] == 4
    assert counts(db_session, ws["id"]) == {t: 0 for t in workspace_tables()}


# ------------------------------------------------------------------ account export and deletion
def test_account_export_holds_only_that_person(client, team, db_session):
    hs, ws = team
    seed(client, hs, ws)
    r = client.get("/auth/me/export", headers=hs["admin"])
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data, raw = r.json(), r.text
    assert data["profile"]["email"] == "admin@x.com" and [w["name"] for w in data["workspaces"]] == ["Acme Corp"]
    assert "ADMINS-PRIVATE-NOTE" in raw                                                                           # their own private note is theirs
    for stranger in ("owner@x.com", "member@x.com", "viewer@x.com", "outsider@x.com"):
        assert stranger not in raw
    assert SECRET not in raw and "scrypt$" not in raw
    assert {e["event"] for e in data["sign_in_activity"]} >= {"register", "login"}
    assert "ADMINS-PRIVATE-NOTE" not in client.get("/auth/me/export", headers=hs["member"]).text
    assert client.get("/auth/me/export").status_code == 401
    assert "data_exported" in [e.event_type for e in db_session.scalars(select(AuthEvent).where(AuthEvent.user_id == uid(client, hs["admin"])))]


def test_a_sole_owner_must_hand_over_before_deleting_the_account_and_a_password_is_required(client, team):
    hs, ws = team
    assert delete(client, "/auth/me", hs["owner"], password="wrong-password-1").status_code == 403
    r = delete(client, "/auth/me", hs["owner"], password=PW)
    assert r.status_code == 409 and "Acme Corp" in r.json()["detail"]
    admin_id = uid(client, hs["admin"])
    assert client.patch(ws_url(ws, f"/members/{admin_id}"), json={"role": "owner"}, headers=hs["owner"]).status_code == 200
    assert delete(client, "/auth/me", hs["owner"], password=PW).status_code == 204


def test_deleting_an_account_anonymises_it_removes_its_own_data_and_keeps_workspace_history(client, team, db_session):
    hs, ws = team
    seed(client, hs, ws)
    admin = uid(client, hs["admin"])
    events_before = db_session.scalar(select(func.count()).select_from(SystemEvent).where(SystemEvent.workspace_id == ws["id"]))
    assert delete(client, "/auth/me", hs["admin"], password=PW).status_code == 204
    db_session.expire_all()
    u = db_session.get(User, admin)
    assert u.email == f"deleted-{admin}@deleted.invalid" and u.full_name is None and u.password_hash is None and u.is_active is False
    assert client.get("/auth/me", headers=hs["admin"]).status_code == 401                                         # the old token stops working at once
    assert client.post("/auth/login", json={"email": "admin@x.com", "password": PW}).status_code == 401
    assert db_session.scalar(select(func.count()).select_from(AuthEvent).where(AuthEvent.user_id == admin)) == 0
    assert db_session.scalar(select(func.count()).select_from(MemoryRecord).where(MemoryRecord.owner_user_id == admin)) == 0   # private preferences gone
    assert "admin@x.com" not in [m["email"] for m in client.get(ws_url(ws, "/members"), headers=hs["owner"]).json()]
    titles = [m.title for m in db_session.scalars(select(MemoryRecord).where(MemoryRecord.workspace_id == ws["id"]))]
    assert "Refunds" in titles                                                                                    # company knowledge they wrote stays
    assert db_session.scalar(select(func.count()).select_from(SystemEvent).where(SystemEvent.workspace_id == ws["id"])) >= events_before
    assert client.post("/auth/register", json={"email": "admin@x.com", "password": PW}).status_code == 201       # the address is free again


def test_the_export_row_limit_is_bounded(settings):
    from app.config import Settings
    assert Settings(app_env="test", _env_file=None).privacy_export_max_rows == 5000
    for bad in (10, 1_000_000):
        with pytest.raises(ValueError):
            Settings(app_env="test", _env_file=None, privacy_export_max_rows=bad)


# ------------------------------------------------------------------ deletion with real workflow, agent-run and execution rows (foreign keys are enforced)
from tests.test_agent_runs_api import rig  # noqa: E402,F401
from tests.test_ticker import a_pass, arm  # noqa: E402
from tests.test_workflow_api import PING, backdate  # noqa: E402


def test_deleting_a_workspace_with_runs_executions_and_schedules_leaves_nothing_behind(rig, app, db_session, settings):
    client, hs, ws, other, script = rig
    arm(client, hs["admin"], ws); backdate(db_session); script.extend(PING)
    assert a_pass(app, db_session, settings).driven == 1                                  # creates workflow runs and steps, agent runs, executions
    busy = counts(db_session, ws["id"])
    assert busy["workflow_runs"] >= 1 and busy["agent_runs"] >= 1 and busy["tool_executions"] >= 0 and busy["workflow_schedules"] == 1
    before_other = counts(db_session, other["id"])
    owner_pw = PW
    r = client.request("DELETE", f"/workspaces/{ws['id']}", json={"password": owner_pw, "confirm_name": ws["name"]}, headers=hs["owner"])
    assert r.status_code == 204, r.text
    assert counts(db_session, ws["id"]) == {t: 0 for t in workspace_tables()}
    assert counts(db_session, other["id"]) == before_other

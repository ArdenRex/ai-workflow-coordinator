"""C13: per-person request limits inside a workspace. Proves: one member who floods their own allowance is told to wait while the other members
of the same workspace carry on; the person's refused requests never use up the workspace's allowance; reads and writes are separate; each
person is counted per workspace; the window slides; outsiders and signed-out callers are never counted; the workspace limit still applies on
top; 0 means unlimited and production refuses it; the two messages differ so people know whose limit they hit."""
import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.security import workspace_limits as wl
from tests.test_agent_runs_api import rig  # noqa: F401
from tests.test_c5_rate_limits import Clock, fresh_limiter  # noqa: F401
from tests.test_production_config import prod

PERSON_MSG = "You are sending requests too fast. Please wait a moment and try again."
WORKSPACE_MSG = "This workspace is sending requests too fast. Please wait a moment and try again."


def limits(app, settings, **kw):
    wl.LIMITER.reset()
    s = settings.model_copy(update={**dict(workspace_max_reads_per_minute=1000, workspace_max_writes_per_minute=1000,
                                           person_max_reads_per_minute=1000, person_max_writes_per_minute=1000), **kw})
    app.dependency_overrides[get_settings] = lambda: s
    return s


def test_one_noisy_member_is_stopped_and_the_others_carry_on(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, person_max_reads_per_minute=4)
    url = f"/workspaces/{ws['id']}/members"
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(4)] == [200] * 4
    r = client.get(url, headers=hs["owner"])
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1 and r.json() == {"detail": PERSON_MSG}
    assert client.get(url, headers=hs["admin"]).status_code == 200                      # a different person in the same workspace is fine
    assert client.get(url, headers=hs["member"]).status_code == 200


def test_a_noisy_persons_refused_requests_do_not_use_up_the_workspace(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, person_max_reads_per_minute=2, workspace_max_reads_per_minute=5)
    url = f"/workspaces/{ws['id']}/members"
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(2)] == [200, 200]
    for _ in range(50):
        assert client.get(url, headers=hs["owner"]).status_code == 429                   # refused, and not counted against the workspace
    assert [client.get(url, headers=hs["admin"]).status_code for _ in range(2)] == [200, 200]
    assert [client.get(url, headers=hs["member"]).status_code for _ in range(1)] == [200]       # 2 + 2 + 1 = 5 allowed in total
    r = client.get(url, headers=hs["viewer"])
    assert r.status_code == 429 and r.json() == {"detail": WORKSPACE_MSG}                # now it really is the workspace's limit


def test_the_workspace_limit_still_applies_on_top(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, person_max_reads_per_minute=50, workspace_max_reads_per_minute=3)
    url = f"/workspaces/{ws['id']}/members"
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(3)] == [200] * 3
    r = client.get(url, headers=hs["admin"])
    assert r.status_code == 429 and r.json() == {"detail": WORKSPACE_MSG}


def test_reads_and_writes_are_separate_per_person(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, person_max_writes_per_minute=2, person_max_reads_per_minute=2)
    put = lambda who: client.put(f"/workspaces/{ws['id']}/ai-usage/limit", json={"monthly_cap_units": None}, headers=hs[who])
    assert [put("owner").status_code for _ in range(2)] == [200, 200]
    assert put("owner").status_code == 429
    url = f"/workspaces/{ws['id']}/members"
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(2)] == [200, 200]      # the writes did not use up the reads
    assert client.get(url, headers=hs["owner"]).status_code == 429


def test_the_same_person_is_counted_separately_in_each_workspace(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, person_max_reads_per_minute=2)
    second = client.post("/workspaces", json={"name": "Second Co"}, headers=hs["owner"]).json()["id"]      # the owner now belongs to two workspaces
    a, b = f"/workspaces/{ws['id']}/members", f"/workspaces/{second}/members"
    assert [client.get(a, headers=hs["owner"]).status_code for _ in range(3)] == [200, 200, 429]
    assert [client.get(b, headers=hs["owner"]).status_code for _ in range(3)] == [200, 200, 429]            # a fresh window there
    assert client.get(f"/workspaces/{other['id']}/members", headers=hs["outsider"]).status_code == 200       # and other people are untouched


def test_outsiders_and_signed_out_callers_are_never_counted(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, person_max_reads_per_minute=2)
    url = f"/workspaces/{ws['id']}/members"
    for _ in range(20):
        assert client.get(url, headers=hs["outsider"]).status_code == 404
        assert client.get(url).status_code == 401
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(2)] == [200, 200]


def test_the_window_slides(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, person_max_reads_per_minute=2)
    clock = Clock(); wl.LIMITER.clock = clock
    url = f"/workspaces/{ws['id']}/members"
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(3)] == [200, 200, 429]
    clock.t += 61
    assert client.get(url, headers=hs["owner"]).status_code == 200


def test_zero_means_unlimited_for_a_person(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, person_max_reads_per_minute=0, person_max_writes_per_minute=0)
    assert all(client.get(f"/workspaces/{ws['id']}/members", headers=hs["owner"]).status_code == 200 for _ in range(30))


def test_settings_are_bounded_and_production_refuses_unlimited():
    base = dict(app_env="test", database_url="sqlite://", _env_file=None)
    s = Settings(**base)
    assert (s.person_max_reads_per_minute, s.person_max_writes_per_minute) == (300, 60)
    for field in ("person_max_reads_per_minute", "person_max_writes_per_minute"):
        for bad in (-1, 1_000_001):
            with pytest.raises(ValidationError):
                Settings(**base, **{field: bad})
        assert Settings(**base, **{field: 0}).is_production is False
        with pytest.raises(ValidationError, match="Per-person request limits cannot be disabled in production"):
            prod(**{field: 0})
    assert prod().person_max_reads_per_minute == 300

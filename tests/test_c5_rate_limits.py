"""C5: per-workspace request limits. Proves: a workspace that floods its own limit is told to wait (429 + Retry-After) while every other
workspace is unaffected; reads and writes are counted separately; only confirmed MEMBERS are counted (an outsider cannot use up a workspace's
allowance or learn anything); the window slides; 0 means unlimited; the counters are bounded and thread-safe; production refuses 0."""
import threading

import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.security import workspace_limits as wl
from tests.test_agent_runs_api import rig  # noqa: F401
from tests.test_production_config import prod


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture(autouse=True)
def fresh_limiter():
    wl.LIMITER.reset()
    yield
    wl.LIMITER.reset()
    wl.LIMITER.clock = __import__("time").monotonic


def limits(app, settings, reads=5, writes=3):
    wl.LIMITER.reset()                                         # the rig's own setup requests already counted; start the test from zero
    s = settings.model_copy(update=dict(workspace_max_reads_per_minute=reads, workspace_max_writes_per_minute=writes))
    app.dependency_overrides[get_settings] = lambda: s
    return s


# ------------------------------------------------------------------ the limiter itself
def test_sliding_window_blocks_then_recovers():
    clock = Clock()
    lim = wl.WorkspaceLimiter(clock=clock)
    assert [lim.hit("w", "read", 3) for _ in range(3)] == [None, None, None]
    wait = lim.hit("w", "read", 3)
    assert isinstance(wait, int) and 1 <= wait <= 61
    clock.t += 30
    assert lim.hit("w", "read", 3) is not None                 # still inside the window
    clock.t += 31
    assert lim.hit("w", "read", 3) is None                     # the old hits have slid out


def test_workspaces_and_kinds_are_counted_separately_and_zero_is_unlimited():
    lim = wl.WorkspaceLimiter(clock=Clock())
    assert lim.hit("a", "read", 1) is None and lim.hit("a", "read", 1) is not None
    assert lim.hit("b", "read", 1) is None                     # another workspace
    assert lim.hit("a", "write", 1) is None                    # the other kind
    for _ in range(1000):
        assert lim.hit("a", "x", 0) is None
    assert ("a", "x") not in lim._hits                         # unlimited counts nothing, so it costs no memory


def test_memory_is_bounded():
    lim = wl.WorkspaceLimiter(clock=Clock(), max_keys=50)
    for i in range(500):
        lim.hit(f"w{i}", "read", 5)
    assert len(lim._hits) <= 50


def test_it_is_exact_under_concurrent_requests(monkeypatch):
    import collections
    import time

    class SlowDeque(collections.deque):                        # widens the check-then-add gap so a missing lock cannot go unnoticed
        def __len__(self):
            n = super().__len__()
            time.sleep(0.002)
            return n
    monkeypatch.setattr(wl, "deque", SlowDeque)
    lim, allowed = wl.WorkspaceLimiter(), []
    gate = threading.Barrier(30)

    def work():
        gate.wait()
        allowed.append(lim.hit("w", "write", 10) is None)
    threads = [threading.Thread(target=work) for _ in range(30)]
    [t.start() for t in threads]; [t.join() for t in threads]
    assert sum(allowed) == 10


# ------------------------------------------------------------------ through the API
def test_a_flooding_workspace_is_told_to_wait_and_others_are_not(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, reads=5)
    url = f"/workspaces/{ws['id']}/members"
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(5)] == [200] * 5
    r = client.get(url, headers=hs["admin"])                   # a different member of the SAME workspace shares the limit
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    assert r.json() == {"detail": "This workspace is sending requests too fast. Please wait a moment and try again."}
    assert client.get(f"/workspaces/{other['id']}/members", headers=hs["outsider"]).status_code == 200      # another workspace is untouched
    assert client.get("/auth/me", headers=hs["owner"]).status_code == 200                                    # non-workspace routes are not counted


def test_reads_and_writes_have_separate_allowances(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, reads=50, writes=3)
    put = lambda: client.put(f"/workspaces/{ws['id']}/ai-usage/limit", json={"monthly_cap_units": None}, headers=hs["owner"])
    assert [put().status_code for _ in range(3)] == [200] * 3
    assert put().status_code == 429
    assert client.get(f"/workspaces/{ws['id']}/members", headers=hs["owner"]).status_code == 200            # reading still works


def test_outsiders_and_signed_out_callers_cannot_use_up_a_workspaces_allowance(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, reads=3)
    url = f"/workspaces/{ws['id']}/members"
    for _ in range(20):
        assert client.get(url, headers=hs["outsider"]).status_code == 404          # not a member: refused before anything is counted
        assert client.get(url).status_code == 401
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(3)] == [200] * 3
    assert client.get(url, headers=hs["owner"]).status_code == 429


def test_the_window_slides_through_the_api(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, reads=2)
    clock = Clock()
    wl.LIMITER.clock = clock
    url = f"/workspaces/{ws['id']}/members"
    assert [client.get(url, headers=hs["owner"]).status_code for _ in range(3)] == [200, 200, 429]
    clock.t += 61
    assert client.get(url, headers=hs["owner"]).status_code == 200


def test_zero_means_unlimited(rig, app, settings):
    client, hs, ws, other, _ = rig
    limits(app, settings, reads=0, writes=0)
    assert all(client.get(f"/workspaces/{ws['id']}/members", headers=hs["owner"]).status_code == 200 for _ in range(30))


# ------------------------------------------------------------------ settings
def test_settings_are_bounded_and_production_refuses_unlimited():
    base = dict(app_env="test", database_url="sqlite://", _env_file=None)
    assert Settings(**base).workspace_max_reads_per_minute == 600 and Settings(**base).workspace_max_writes_per_minute == 120
    for field in ("workspace_max_reads_per_minute", "workspace_max_writes_per_minute"):
        for bad in (-1, 1_000_001):
            with pytest.raises(ValidationError):
                Settings(**base, **{field: bad})
        assert Settings(**base, **{field: 0}).is_production is False                      # fine in development
        with pytest.raises(ValidationError, match="cannot be disabled in production"):
            prod(**{field: 0})
    assert prod().workspace_max_reads_per_minute == 600

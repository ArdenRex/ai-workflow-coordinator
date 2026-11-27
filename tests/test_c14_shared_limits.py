"""C14: shared rate-limit counters (Redis). Proves: two processes sharing one store enforce ONE limit (workspace, person and sign-in); the sliding
window and the wait are right; a failed sign-in in one process locks the account in the other and a success clears it; keys are hashed so no email
or address is stored; keys expire; when Redis is down the limits keep working per process, an outage costs one slow request not one per request,
and Redis is retried afterwards; logs hold no address or URL; settings and startup behave; with REDIS_URL unset nothing changes.

Tests marked "real Redis" run only when TEST_REDIS_URL points at a throwaway Redis (e.g. redis://localhost:6380/1) and are skipped otherwise."""
import logging
import os
import time

import pytest
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.security import workspace_limits as wl
from app.security.shared_store import SharedStoreUnavailable, SharedWindows, build_shared_store
from app.security.throttle import Throttle
from tests.test_agent_runs_api import rig  # noqa: F401
from tests.test_c5_rate_limits import fresh_limiter  # noqa: F401

REDIS_URL = os.environ.get("TEST_REDIS_URL", "")
real = pytest.mark.skipif(not REDIS_URL, reason="set TEST_REDIS_URL to a throwaway Redis to run these")


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def client(url=None, **kw):
    import redis
    return redis.Redis.from_url(url or REDIS_URL, socket_timeout=0.25, socket_connect_timeout=0.25, **kw)


@pytest.fixture
def store():
    c = client(); c.flushdb()
    yield SharedWindows(c, pepper="test-pepper")
    c.flushdb()


@pytest.fixture
def second_host(store):
    """A second 'process': its own client and its own SharedWindows, same Redis."""
    return SharedWindows(client(), pepper="test-pepper")


def dead_store(clock=None, retry=15.0):
    return SharedWindows(client("redis://127.0.0.1:1/0"), pepper="p", retry_seconds=retry, clock=clock or time.monotonic)


# ------------------------------------------------------------------ the store (real Redis)
@real
def test_two_hosts_share_one_sliding_window(store, second_host):
    assert [store.hit(("ws", "w", "read"), 4, 60) for _ in range(2)] == [None, None]
    assert [second_host.hit(("ws", "w", "read"), 4, 60) for _ in range(2)] == [None, None]
    wait = store.hit(("ws", "w", "read"), 4, 60)
    assert isinstance(wait, int) and 1 <= wait <= 61
    assert second_host.hit(("ws", "w", "read"), 4, 60) is not None                 # the other host sees the same full window


@real
def test_the_window_slides_and_the_wait_is_in_seconds(store):
    assert store.hit(("k",), 1, 2) is None
    wait = store.hit(("k",), 1, 2)
    assert wait in (1, 2, 3)
    time.sleep(2.2)
    assert store.hit(("k",), 1, 2) is None                                       # the old hit slid out


@real
def test_keys_and_kinds_are_separate(store):
    assert store.hit(("ws", "a", "read"), 1, 60) is None and store.hit(("ws", "a", "read"), 1, 60) is not None
    assert store.hit(("ws", "b", "read"), 1, 60) is None                          # another workspace
    assert store.hit(("ws", "a", "write"), 1, 60) is None                         # the other kind


@real
def test_peek_counts_nothing_and_add_counts_always(store):
    for _ in range(10):
        assert store.peek(("p",), 2, 60) is None                                  # peeking never fills it
    store.add(("p",), 60); store.add(("p",), 60)
    assert store.peek(("p",), 2, 60) is not None                                  # two recorded events fill a limit of 2
    store.add(("p",), 60)                                                         # add still records when full
    assert store.client.zcard(store.key(("p",))) == 3
    store.clear(("p",))
    assert store.peek(("p",), 2, 60) is None


@real
def test_exact_under_concurrent_hosts(store):
    import threading
    hosts = [SharedWindows(client(), pepper="test-pepper") for _ in range(6)]
    gate, out = threading.Barrier(30), []

    def work(i):
        gate.wait()
        out.append(hosts[i % 6].hit(("burst",), 10, 60) is None)
    ts = [threading.Thread(target=work, args=(i,)) for i in range(30)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert sum(out) == 10                                                         # atomic in Redis: never 11


@real
def test_keys_are_hashed_and_expire(store):
    store.hit(("fail", "secret.person@example.com", "203.0.113.9"), 5, 60)
    store.add(("ip", "203.0.113.9"), 60)
    keys = [k.decode() for k in store.client.keys("*")]
    assert keys and all(k.startswith("aios:rl:") for k in keys)
    blob = " ".join(keys)
    assert "secret.person" not in blob and "example.com" not in blob and "203.0.113" not in blob
    assert all(0 < store.client.ttl(k) <= 62 for k in keys)                       # window + 1: memory is bounded
    other = SharedWindows(client(), pepper="a-different-pepper")
    assert other.key(("ip", "203.0.113.9")) != store.key(("ip", "203.0.113.9"))   # keyed: not a guessable plain hash


# ------------------------------------------------------------------ outage handling (needs no server)
def test_an_unreachable_redis_raises_once_then_is_skipped_until_the_retry_time():
    records = []

    class Keep(logging.Handler):
        def emit(self, record):
            records.append(record)
    log = logging.getLogger("app.security.shared_store")
    h, old = Keep(level=logging.DEBUG), (log.level, log.disabled)
    log.addHandler(h); log.setLevel(logging.WARNING); log.disabled = False        # own handler: other tests may change propagation
    clock = Clock()
    s = dead_store(clock, retry=15)
    try:
        with pytest.raises(SharedStoreUnavailable):
            s.hit(("x",), 5, 60)
        calls = []
        s.client.execute_command = lambda *a, **k: calls.append(a)                # any real call would land here
        for _ in range(50):
            with pytest.raises(SharedStoreUnavailable):
                s.hit(("x",), 5, 60)
    finally:
        log.removeHandler(h); log.setLevel(old[0]); log.disabled = old[1]
    assert calls == []                                                            # skipped: no network call per request during the outage
    assert len([r for r in records if "unavailable" in r.getMessage()]) == 1
    text = " ".join(r.getMessage() + str(r.__dict__) for r in records)
    assert "127.0.0.1" not in text and "redis://" not in text and "ConnectionError" in text


def test_workspace_limits_fall_back_to_this_process_when_redis_is_down():
    lim = wl.WorkspaceLimiter(clock=Clock())
    lim.shared = dead_store()
    assert [lim.hit("w", "read", 3) for _ in range(3)] == [None, None, None]
    assert lim.hit("w", "read", 3) is not None                                    # still limited, per process
    assert lim.hit("other", "read", 3) is None


def test_the_sign_in_throttle_falls_back_when_redis_is_down():
    t = Throttle(max_failures=2, window_seconds=60, max_requests_per_minute=3, clock=Clock())
    t.shared = dead_store()
    assert [t.check_request("1.2.3.4") for _ in range(3)] == [None, None, None] and t.check_request("1.2.3.4") is not None
    t.record_failure("a@x.com", "1.2.3.4"); t.record_failure("a@x.com", "1.2.3.4")
    assert t.check_login("a@x.com", "1.2.3.4") is not None                        # lockout still works per process
    t.record_success("a@x.com", "1.2.3.4")
    assert t.check_login("a@x.com", "1.2.3.4") is None


@real
def test_redis_is_used_again_after_the_retry_time(store):
    clock = Clock()
    flaky = SharedWindows(client(), pepper="test-pepper", retry_seconds=10, clock=clock)
    real_script = flaky._hit
    flaky._hit = lambda **kw: (_ for _ in ()).throw(ConnectionError("down"))
    with pytest.raises(SharedStoreUnavailable):
        flaky.hit(("r",), 5, 60)
    clock.t += 5
    with pytest.raises(SharedStoreUnavailable):
        flaky.hit(("r",), 5, 60)                                                  # still inside the retry gap
    flaky._hit = real_script
    clock.t += 6
    assert flaky.hit(("r",), 5, 60) is None                                       # tried again, and it worked


# ------------------------------------------------------------------ the limiters on top of a real shared store
@real
def test_the_workspace_and_person_limits_are_shared_by_two_processes(store, second_host):
    a, b = wl.WorkspaceLimiter(clock=Clock()), wl.WorkspaceLimiter(clock=Clock())
    a.shared, b.shared = store, second_host
    assert [a.hit("w", "read", 4) for _ in range(2)] == [None, None]
    assert [b.hit("w", "read", 4) for _ in range(2)] == [None, None]
    assert a.hit("w", "read", 4) is not None and b.hit("w", "read", 4) is not None       # 4 in total, not 4 each
    assert a.hit("w:user1", "person-read", 1) is None and b.hit("w:user1", "person-read", 1) is not None
    assert b.hit("w:user2", "person-read", 1) is None                                    # another person has their own window


@real
def test_a_lockout_in_one_process_applies_in_the_other_and_a_success_clears_it(store, second_host):
    p1 = Throttle(max_failures=2, window_seconds=60, max_requests_per_minute=100)
    p2 = Throttle(max_failures=2, window_seconds=60, max_requests_per_minute=100)
    p1.shared, p2.shared = store, second_host
    p1.record_failure("a@x.com", "1.1.1.1"); p2.record_failure("a@x.com", "1.1.1.1")
    assert p1.check_login("a@x.com", "1.1.1.1") is not None and p2.check_login("a@x.com", "1.1.1.1") is not None
    assert p1._hits == {} and p2._hits == {}                                      # with a healthy store nothing is kept in process memory
    assert p2.check_login("a@x.com", "9.9.9.9") is None                           # a different address is not locked by the per-address count
    p2.record_success("a@x.com", "1.1.1.1")
    assert p1.check_login("a@x.com", "1.1.1.1") is None                           # cleared for everyone
    for _ in range(8):
        p1.record_failure("b@x.com", "1.1.1.1" if _ % 2 else "2.2.2.2")
    assert p2.check_login("b@x.com", "3.3.3.3") is not None                       # the email-wide limit (4x) holds across addresses and processes
    assert [p1.check_request("5.5.5.5") for _ in range(3)] == [None] * 3


@real
def test_through_the_api_the_person_limit_holds_with_a_shared_store(rig, app, settings, store):
    client_, hs, ws, other, _ = rig
    wl.LIMITER.reset(); wl.LIMITER.shared = store
    s = settings.model_copy(update=dict(workspace_max_reads_per_minute=1000, person_max_reads_per_minute=3))
    app.dependency_overrides[get_settings] = lambda: s
    url = f"/workspaces/{ws['id']}/members"
    uid = client_.get("/auth/me", headers=hs["owner"]).json()["id"]
    try:
        assert [client_.get(url, headers=hs["owner"]).status_code for _ in range(4)] == [200, 200, 200, 429]
        assert client_.get(url, headers=hs["admin"]).status_code == 200
        peer = wl.WorkspaceLimiter()                                              # a second API process, same Redis
        peer.shared = SharedWindows(client(), pepper="test-pepper")
        assert peer.hit(f"{ws['id']}:{uid}", "person-read", 3) is not None        # it sees the owner's window already full
    finally:
        wl.LIMITER.shared = None


# ------------------------------------------------------------------ settings, startup, and "unset changes nothing"
def test_settings_validate_the_url_and_timeout():
    base = dict(app_env="test", database_url="sqlite://", _env_file=None)
    assert Settings(**base).redis_url is None and Settings(**base).redis_timeout_seconds == 0.25
    for bad in ("http://x", "localhost:6379", "redis"):
        with pytest.raises(ValidationError):
            Settings(**base, redis_url=bad)
    assert Settings(**base, redis_url="rediss://:pw@host:6380/0").redis_url.get_secret_value().startswith("rediss://")
    for t in (0, 0.001, 6):
        with pytest.raises(ValidationError):
            Settings(**base, redis_timeout_seconds=t)
    assert "pw" not in repr(Settings(**base, redis_url="redis://:pw@h:1/0"))       # the URL (it may hold a password) never shows in repr


def test_unset_means_no_store_and_changes_nothing(app):
    s = Settings(app_env="test", database_url="sqlite://", _env_file=None)
    assert build_shared_store(s) is None and build_shared_store(s.model_copy(update=dict(redis_url=None))) is None
    assert wl.LIMITER.shared is None and app.state.auth_throttle.shared is None


def test_a_missing_package_stops_startup_clearly_but_an_unreachable_server_does_not(monkeypatch):
    import builtins
    real_import = builtins.__import__
    monkeypatch.setattr(builtins, "__import__", lambda n, *a, **k: (_ for _ in ()).throw(ImportError("no")) if n == "redis" else real_import(n, *a, **k))
    s = Settings(app_env="test", database_url="sqlite://", _env_file=None, redis_url="redis://127.0.0.1:1/0")
    with pytest.raises(RuntimeError, match="'redis' package is not installed"):
        build_shared_store(s)
    monkeypatch.undo()
    store = build_shared_store(s)                                                  # unreachable server: builds fine, falls back at use time
    assert isinstance(store, SharedWindows)
    with pytest.raises(SharedStoreUnavailable):
        store.hit(("x",), 1, 60)


def test_create_app_attaches_the_store_to_both_limiters_and_resets_it():
    from app.main import create_app
    s = Settings(app_env="test", database_url="sqlite://", _env_file=None, redis_url="redis://127.0.0.1:1/0")
    a = create_app(s)
    try:
        assert isinstance(a.state.auth_throttle.shared, SharedWindows) and wl.LIMITER.shared is a.state.auth_throttle.shared
    finally:
        create_app(Settings(app_env="test", database_url="sqlite://", _env_file=None))
    assert wl.LIMITER.shared is None

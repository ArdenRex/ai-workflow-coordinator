"""C14: optional shared counters (Redis) for the request limits, so they hold across several API processes or hosts.

WHAT USES IT: the per-workspace and per-person limits (C5, C13) and the sign-in throttle (14.1). Without REDIS_URL nothing changes: each process
counts for itself, exactly as before. The connector call limiter stays per connection and per process on purpose (it protects someone else's API
from one runaway agent, not the platform).

HOW: one Redis sorted set per key holds the timestamps of recent requests (a true sliding window, same maths as the in-process limiter). One small
Lua script per operation runs atomically inside Redis, so two hosts can never both take the last slot. Time comes from the Redis server, so hosts
whose clocks differ still agree. Keys expire on their own after the window, which bounds memory.

PRIVACY: keys are a keyed hash (HMAC with the app secret) of the parts, e.g. an email address or client address, so no address is stored in Redis.

WHEN REDIS FAILS: the call raises SharedStoreUnavailable, and the caller falls back to its own in-process counters. Limits keep working per process
instead of the app failing or, worse, going unlimited. After a failure Redis is not tried again for RETRY_SECONDS, so an outage costs one slow
request, not one per request. Logs hold the error class only (never a key, address or URL).
"""
import hashlib
import hmac
import logging
import time
import uuid
from typing import Callable, Optional, Tuple

logger = logging.getLogger(__name__)

RETRY_SECONDS = 15.0
KEY_PREFIX = "aios:rl:"

# Each script: KEYS[1] = the key, ARGV = see below. Returns 0 = allowed/ok, or the number of seconds to wait.
_LUA_HIT = """
local t = redis.call('TIME'); local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local window = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
  local first = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return math.max(1, math.floor(window - (now - tonumber(first[2]))) + 1)
end
redis.call('ZADD', KEYS[1], now, ARGV[3]); redis.call('EXPIRE', KEYS[1], math.ceil(window) + 1)
return 0
"""
_LUA_PEEK = """
local t = redis.call('TIME'); local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local window = tonumber(ARGV[2])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[1]) then
  local first = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return math.max(1, math.floor(window - (now - tonumber(first[2]))) + 1)
end
return 0
"""
_LUA_ADD = """
local t = redis.call('TIME'); local now = tonumber(t[1]) + tonumber(t[2]) / 1000000
local window = tonumber(ARGV[1])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - window)
redis.call('ZADD', KEYS[1], now, ARGV[2]); redis.call('EXPIRE', KEYS[1], math.ceil(window) + 1)
return 0
"""


class SharedStoreUnavailable(Exception):
    """Redis could not be reached (or is being skipped after a recent failure). Callers fall back to in-process counting."""


class SharedWindows:
    def __init__(self, client, *, pepper: str, retry_seconds: float = RETRY_SECONDS, clock: Callable[[], float] = time.monotonic) -> None:
        self.client, self._pepper = client, pepper.encode()
        self.retry_seconds, self.clock = retry_seconds, clock
        self._down_until = 0.0
        self._hit = client.register_script(_LUA_HIT)
        self._peek = client.register_script(_LUA_PEEK)
        self._add = client.register_script(_LUA_ADD)

    # ------------------------------------------------------------------ helpers
    def key(self, parts: Tuple[str, ...]) -> str:
        return KEY_PREFIX + hmac.new(self._pepper, "\x1f".join(parts).encode(), hashlib.sha256).hexdigest()[:40]

    def _call(self, fn):
        if self.clock() < self._down_until:
            raise SharedStoreUnavailable()
        try:
            return fn()
        except Exception as exc:                                    # any client or network error: count locally for a while instead
            self._down_until = self.clock() + self.retry_seconds
            logger.warning("shared rate-limit store unavailable (%s); counting in this process for %ss", type(exc).__name__, int(self.retry_seconds))
            raise SharedStoreUnavailable() from None

    @staticmethod
    def _wait(n) -> Optional[int]:
        n = int(n)
        return None if n == 0 else n

    # ------------------------------------------------------------------ operations (None = fine / allowed, int = seconds to wait)
    def hit(self, parts: Tuple[str, ...], limit: int, window: float) -> Optional[int]:
        """Counts one request if there is room."""
        k = self.key(parts)
        return self._wait(self._call(lambda: self._hit(keys=[k], args=[limit, window, uuid.uuid4().hex])))

    def peek(self, parts: Tuple[str, ...], limit: int, window: float) -> Optional[int]:
        """Counts nothing: the wait if the key is already full."""
        k = self.key(parts)
        return self._wait(self._call(lambda: self._peek(keys=[k], args=[limit, window])))

    def add(self, parts: Tuple[str, ...], window: float) -> None:
        """Records one event whether or not the key is full (a failed sign-in)."""
        k = self.key(parts)
        self._call(lambda: self._add(keys=[k], args=[window, uuid.uuid4().hex]))

    def clear(self, parts: Tuple[str, ...]) -> None:
        k = self.key(parts)
        self._call(lambda: self.client.delete(k))


def build_shared_store(settings) -> Optional[SharedWindows]:
    """None when REDIS_URL is unset. With it set, a missing package or a malformed URL stops startup with a clear message; an unreachable
    server does NOT (the app starts and counts per process until Redis answers)."""
    url = settings.redis_url.get_secret_value() if settings.redis_url else ""
    if not url:
        return None
    try:
        import redis
    except ImportError as exc:
        raise RuntimeError("REDIS_URL is set but the 'redis' package is not installed (pip install -r requirements.txt)") from exc
    client = redis.Redis.from_url(url, socket_timeout=settings.redis_timeout_seconds, socket_connect_timeout=settings.redis_timeout_seconds,
                                  health_check_interval=0, decode_responses=False)
    return SharedWindows(client, pepper=settings.app_secret_key)

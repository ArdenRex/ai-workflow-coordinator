"""C5: per-workspace request limits, so one workspace (a stuck script, a runaway integration, an attacker with a stolen sign-in) cannot flood the
API for everyone else. Two sliding one-minute windows per workspace: READS (GET/HEAD/OPTIONS) and WRITES (everything else, which includes every
action that starts AI work). Applied in the one dependency every /workspaces/{id}/... route passes through, AFTER membership is confirmed, so
an outsider who guesses a workspace id can neither read anything nor use up that workspace's allowance.

LIMITS: by default the counters live in this process. With several API workers or hosts each has its own, so the effective limit is multiplied,
unless REDIS_URL is set (C14), which makes them shared (app/security/shared_store.py). The scheduler worker does not go through HTTP and is not affected. Memory is bounded (stalest keys dropped first)."""
import threading
import time
from collections import deque
from typing import Callable, Deque, Dict, Optional, Tuple

from app.security.shared_store import SharedStoreUnavailable

MAX_KEYS = 20000
WINDOW_SECONDS = 60


class WorkspaceLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic, max_keys: int = MAX_KEYS) -> None:
        self.clock, self.max_keys = clock, max_keys
        self._hits: Dict[Tuple[str, str], Deque[float]] = {}
        self._lock = threading.Lock()
        self.shared = None                                       # C14: a SharedWindows (Redis) when REDIS_URL is set; the in-process counters below are the fallback

    def hit(self, workspace_id: str, kind: str, limit: int, window: int = WINDOW_SECONDS) -> Optional[int]:
        """Counts one request. None = allowed; otherwise the seconds to wait. limit <= 0 means unlimited (and counts nothing)."""
        if limit <= 0:
            return None
        if self.shared is not None:
            try:
                return self.shared.hit(("ws", workspace_id, kind), limit, window)      # C14: one count for every API process
            except SharedStoreUnavailable:
                pass                                                                    # Redis is down: count in this process instead
        key, now = (workspace_id, kind), self.clock()
        with self._lock:
            q = self._hits.get(key)
            if q is None:
                if len(self._hits) >= self.max_keys:
                    stalest = min(self._hits, key=lambda k: self._hits[k][-1] if self._hits[k] else 0.0)
                    del self._hits[stalest]
                q = self._hits[key] = deque()
            while q and now - q[0] >= window:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(window - (now - q[0])) + 1)
            q.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


LIMITER = WorkspaceLimiter()
READ_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

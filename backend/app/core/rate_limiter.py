"""A sliding-window rate limiter kept in memory, used to slow down password guessing.

Counts live in this server process only: they reset on restart, and each process keeps its own.
That suits the single uvicorn process this app runs; several processes or instances would each
allow the full limit.
"""

import time
from collections import deque
from collections.abc import Callable


class RateLimiter:
    """Allows at most ``limit`` hits per key in any ``window_seconds``. A limit of 0 allows everything."""

    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] = time.monotonic) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._next_sweep = 0.0

    def hit(self, key: str) -> float | None:
        """Record a hit for ``key`` if it is allowed.

        Returns None when the hit is allowed, otherwise the seconds until the next one will be.
        A refused hit is not recorded, so retrying after that wait succeeds.
        """
        wait = self.wait(key)
        if wait is None and self.limit > 0:
            self._hits.setdefault(key, deque()).append(self._clock())
        return wait

    def wait(self, key: str) -> float | None:
        """Without recording anything: None if a hit is allowed now, otherwise the seconds until one is."""
        if self.limit <= 0:
            return None
        now = self._clock()
        self._forget_idle_keys(now)

        hits = self._hits.get(key)
        if not hits:
            return None
        while hits and hits[0] <= now - self.window_seconds:
            hits.popleft()
        if len(hits) >= self.limit:
            return hits[0] + self.window_seconds - now
        return None

    def clear(self, key: str) -> None:
        """Forget every hit for ``key``."""
        self._hits.pop(key, None)

    def _forget_idle_keys(self, now: float) -> None:
        # At most once a window, drop keys whose hits have all expired, so the table stays small.
        if now < self._next_sweep:
            return
        self._next_sweep = now + self.window_seconds
        cutoff = now - self.window_seconds
        self._hits = {key: hits for key, hits in self._hits.items() if hits and hits[-1] > cutoff}

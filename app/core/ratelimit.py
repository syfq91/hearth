"""In-memory sliding-window rate limiting for login attempts."""

import time
from collections import deque
from collections.abc import Callable


class SlidingWindowLimiter:
    """Track timestamps per key and report when the window is saturated.

    The limiter is process-local by design: a single-node home server needs no
    shared store, and losing counters on restart is acceptable for login
    throttling. Operations contain no ``await`` points, so concurrent requests
    cannot interleave inside a check/hit pair.
    """

    def __init__(
        self,
        *,
        limit: int,
        window_seconds: float,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        if limit < 1:
            raise ValueError("limit must be at least 1")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._max_keys = max(1, max_keys)
        self._events: dict[str, deque[float]] = {}

    def _sweep_expired(self, now: float) -> None:
        cutoff = now - self.window_seconds
        expired_keys = [
            key for key, events in self._events.items() if not events or events[-1] <= cutoff
        ]
        for key in expired_keys:
            self._events.pop(key, None)

    def _prune(self, key: str, now: float) -> deque[float]:
        if len(self._events) >= self._max_keys:
            self._sweep_expired(now)
            while len(self._events) >= self._max_keys and key not in self._events:
                oldest_key = next(iter(self._events))
                self._events.pop(oldest_key, None)
        events = self._events.get(key)
        if events is None:
            events = deque()
            self._events[key] = events
        cutoff = now - self.window_seconds
        while events and events[0] <= cutoff:
            events.popleft()
        if not events:
            self._events.pop(key, None)
            events = deque()
            self._events[key] = events
        return events

    def retry_after(self, key: str) -> float:
        """Return seconds until the key may retry, or 0 when allowed now."""
        now = self._clock()
        events = self._prune(key, now)
        if len(events) < self.limit:
            return 0.0
        return max(0.0, (events[0] + self.window_seconds) - now)

    def hit(self, key: str) -> None:
        """Record one failed attempt for a key."""
        now = self._clock()
        events = self._prune(key, now)
        events.append(now)

    def reset(self, key: str) -> None:
        """Clear a key after a successful authentication."""
        self._events.pop(key, None)

    def clear(self) -> None:
        """Drop all counters (used by tests)."""
        self._events.clear()

"""Small in-memory limiter (per server process) so one visitor cannot hammer the database."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque


class SlidingWindowLimiter:
    def __init__(self):
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int, now: float | None = None) -> int:
        """Records a hit and returns 0 if allowed; otherwise seconds until a slot frees (hit not recorded)."""
        now = time.time() if now is None else now
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - window_seconds:
                q.popleft()
            if len(q) >= limit:
                return max(1, int(q[0] + window_seconds - now) + 1)
            q.append(now)
            return 0

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()

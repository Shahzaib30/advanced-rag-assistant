"""Per-visitor request limits, held in memory (so counted per server process)."""

import threading
import time
from collections import deque
from collections.abc import Callable


class RateLimiter:
    def __init__(self, limit: int, seconds: float, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.seconds = seconds
        self._clock = clock
        self._requests: dict[str, deque[float]] = {}
        self._next_cleanup = clock() + seconds
        self._lock = threading.Lock()

    def __len__(self) -> int:
        return len(self._requests)

    def allow(self, key: str) -> bool:
        with self._lock:
            now = self._clock()
            if now >= self._next_cleanup:
                self._requests = {k: v for k, v in self._requests.items() if v[-1] > now - self.seconds}
                self._next_cleanup = now + self.seconds
            times = self._requests.setdefault(key, deque())
            while times and times[0] <= now - self.seconds:
                times.popleft()
            if len(times) >= self.limit:
                return False
            times.append(now)
            return True

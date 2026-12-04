"""Einfaches In-Memory-Rate-Limit (Sliding Window) pro Schlüssel.

Ergänzt das Rate Limiting im Nginx und die Kontosperre in der DB. Gilt pro Prozess.
"""

import threading
import time
from collections import defaultdict, deque


class RateLimiter:
    def __init__(self, limit: int, window_seconds: float = 60.0) -> None:
        self.limit = limit
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str) -> bool:
        """Registriert einen Versuch. False, wenn das Limit überschritten ist."""
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return False
            q.append(now)
            if len(self._hits) > 10_000:  # Speicher begrenzen
                for k in [k for k, v in self._hits.items() if not v][:5_000]:
                    del self._hits[k]
            return True

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()

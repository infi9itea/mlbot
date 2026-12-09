"""Small in-memory limits for the shared demo.

Render's free plan runs one process, so a process-local sliding window is
enough to stop a single reviewer (or a leaked link) from draining the API
quota. It is not a security control and it resets on deploy; the password
gate in `app/main.py` is the access control.
"""

from __future__ import annotations

import time
from collections import deque


class RateLimiter:
    def __init__(self) -> None:
        self._by_ip: dict[str, deque[float]] = {}
        self._global: deque[float] = deque()

    def allow(
        self,
        ip: str,
        per_hour: int,
        per_day: int,
        now: float | None = None,
    ) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds). Zero disables a limit."""

        if per_hour <= 0 and per_day <= 0:
            return True, 0

        now = time.monotonic() if now is None else now
        while self._global and self._global[0] < now - 86400:
            self._global.popleft()
        hits = self._by_ip.setdefault(ip, deque())
        while hits and hits[0] < now - 3600:
            hits.popleft()

        if per_day > 0 and len(self._global) >= per_day:
            return False, max(int(self._global[0] + 86400 - now) + 1, 1)
        if per_hour > 0 and len(hits) >= per_hour:
            return False, max(int(hits[0] + 3600 - now) + 1, 1)

        hits.append(now)
        self._global.append(now)
        return True, 0

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Dict, Tuple

from fastapi import HTTPException, status


class LocalRateLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._store: Dict[str, Tuple[int, float]] = defaultdict(lambda: (0, 0.0))

    def check(self, key: str, limit: int, per_seconds: int = 60) -> None:
        now = time.monotonic()
        with self._lock:
            count, reset = self._store[key]
            if now > reset:
                self._store[key] = (1, now + per_seconds)
                return
            if count >= limit:
                retry = max(1, int(reset - now))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="Rate limit exceeded",
                    headers={"Retry-After": str(retry)},
                )
            self._store[key] = (count + 1, reset)


def get_rate_limiter() -> LocalRateLimiter:
    # Simple singleton for the application process
    global _LOCAL_LIMITER
    try:
        return _LOCAL_LIMITER
    except NameError:  # pragma: no cover - first call only
        _LOCAL_LIMITER = LocalRateLimiter()
        return _LOCAL_LIMITER

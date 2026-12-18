from __future__ import annotations

import threading
import time
from collections import deque

from fastapi import Depends, Request

from app.core.config import Settings, get_settings
from app.core.exceptions import RateLimitError


class SlidingWindowRateLimiter:
    """Lightweight in-process sliding-window rate limiter keyed by client identifier."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check(self, key: str, max_requests: int, window_seconds: int) -> None:
        now = time.monotonic()
        window = max(1, window_seconds)
        cutoff = now - window
        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= max_requests:
                retry_after = max(1, int(window - (now - bucket[0])) + 1)
                raise RateLimitError(
                    message=(
                        "Too many registration attempts from this address. "
                        f"Please retry in {retry_after} seconds."
                    ),
                    retry_after_seconds=retry_after,
                )
            bucket.append(now)


register_rate_limiter = SlidingWindowRateLimiter()


def extract_client_key(request: Request) -> str:
    """Identify the caller IP cleanly, respecting proxy X-Forwarded-For first hop when present."""
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        first_hop = forwarded_for.split(",", maxsplit=1)[0].strip()
        if first_hop:
            return first_hop
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


async def enforce_register_rate_limit(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """FastAPI dependency enforcing sliding-window rate limiting on public registration."""
    key = f"register:{extract_client_key(request)}"
    register_rate_limiter.check(
        key=key,
        max_requests=settings.AUTH_REGISTER_RATE_LIMIT_MAX,
        window_seconds=settings.AUTH_REGISTER_RATE_LIMIT_WINDOW_SECONDS,
    )


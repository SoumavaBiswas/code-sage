"""Redis-backed (with in-memory fallback) rate limiter."""

from __future__ import annotations

import time
from collections import defaultdict, deque

import redis
from fastapi import HTTPException, Request, status

from app.core.config import settings


class RateLimiter:
    def __init__(self) -> None:
        self._memory_windows: dict[str, deque[float]] = defaultdict(deque)
        self._redis: redis.Redis | None = None
        try:
            client = redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=1)
            client.ping()
            self._redis = client
        except Exception:
            self._redis = None

    def check(self, key: str, limit: int = 120, window_seconds: int = 60) -> None:
        if self._redis is not None:
            try:
                pipe = self._redis.pipeline()
                now_bucket = int(time.time() // window_seconds)
                redis_key = f"rl:{key}:{now_bucket}"
                pipe.incr(redis_key)
                pipe.expire(redis_key, window_seconds + 5)
                count, _ = pipe.execute()
                if int(count) > limit:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please wait briefly before retrying.",
                    )
                return
            except HTTPException:
                raise
            except Exception:
                pass

        now = time.time()
        q = self._memory_windows[key]
        while q and now - q[0] > window_seconds:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please wait briefly before retrying.",
            )
        q.append(now)


rate_limiter = RateLimiter()


def enforce_rate_limit(request: Request, limit: int = 120, window_seconds: int = 60) -> None:
    client_host = request.client.host if request.client else "unknown"
    rate_limiter.check(f"{client_host}:{request.url.path}", limit=limit, window_seconds=window_seconds)

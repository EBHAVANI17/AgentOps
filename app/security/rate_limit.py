"""HTTP rate limiter (launch hardening).

Per-client limit keyed by API key header hash when present, else client IP.
With Postgres configured (AGENTOPS_GUARD_DURABLE on/auto) the count is shared by
every API server (sliding window, app/shared_state.py), so running N servers does
not multiply the limit by N. Without a database it is a per-process token bucket.
Exempts health probes and static console assets. Configure via:

  AGENTOPS_HTTP_RATE_LIMIT=120          # requests per window (0 = off)
  AGENTOPS_HTTP_RATE_WINDOW_SECONDS=60
"""

from __future__ import annotations

import hashlib
import logging
import os
import threading
import time
from typing import Callable, Optional

from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

logger = logging.getLogger("agentops.security.rate_limit")


def configured_limit() -> int:
    raw = os.getenv("AGENTOPS_HTTP_RATE_LIMIT", "120").strip()
    try:
        return max(0, int(raw))
    except ValueError:
        return 120


def configured_window() -> float:
    raw = os.getenv("AGENTOPS_HTTP_RATE_WINDOW_SECONDS", "60").strip()
    try:
        return max(1.0, float(raw))
    except ValueError:
        return 60.0


def _exempt(path: str) -> bool:
    if path == "/health" or path.startswith("/health/"):
        return True
    if path in {"/status", "/api/v1/status", "/terms", "/privacy", "/dpa"}:
        return True
    if path.startswith("/assets/"):
        return True
    if path in {"/docs", "/redoc", "/openapi.json", "/favicon.ico"}:
        return True
    if path.startswith("/docs") or path.startswith("/redoc"):
        return True
    return False


def _client_key(request: Request) -> str:
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer ") and len(auth) > 10:
        digest = hashlib.sha256(auth.encode("utf-8", errors="replace")).hexdigest()[:24]
        return f"key:{digest}"
    api_key = request.headers.get("x-api-key") or ""
    if api_key.strip():
        digest = hashlib.sha256(api_key.encode("utf-8", errors="replace")).hexdigest()[:24]
        return f"key:{digest}"
    forwarded = (request.headers.get("x-forwarded-for") or "").split(",")[0].strip()
    if forwarded:
        return f"ip:{forwarded}"
    client = request.client.host if request.client else "unknown"
    return f"ip:{client}"


class _Bucket:
    __slots__ = ("tokens", "updated")

    def __init__(self, capacity: float, now: float) -> None:
        self.tokens = capacity
        self.updated = now


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Shared limiter when Postgres is configured; per-process token bucket otherwise."""

    def __init__(self, app, *, limit: Optional[int] = None, window: Optional[float] = None) -> None:
        super().__init__(app)
        self._explicit_limit = float(limit) if limit is not None else None
        self._limit = float(limit if limit is not None else configured_limit())
        self._window = float(window if window is not None else configured_window())
        self._buckets: dict[str, _Bucket] = {}
        self._lock = threading.Lock()
        self._last_prune = time.monotonic()

    def _allow(self, key: str) -> tuple[bool, int]:
        if self._limit <= 0:
            return True, 0
        now = time.monotonic()
        fill = self._limit / self._window
        with self._lock:
            if now - self._last_prune > 120:
                stale = [k for k, b in self._buckets.items() if now - b.updated > self._window * 3]
                for k in stale:
                    self._buckets.pop(k, None)
                self._last_prune = now
            bucket = self._buckets.get(key)
            if bucket is None:
                bucket = _Bucket(self._limit, now)
                self._buckets[key] = bucket
            elapsed = max(0.0, now - bucket.updated)
            bucket.tokens = min(self._limit, bucket.tokens + elapsed * fill)
            bucket.updated = now
            if bucket.tokens < 1.0:
                retry = max(1, int((1.0 - bucket.tokens) / fill)) if fill > 0 else int(self._window)
                return False, retry
            bucket.tokens -= 1.0
            return True, 0

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        path = request.url.path or "/"
        active_limit = self._explicit_limit if self._explicit_limit is not None else float(configured_limit())
        if active_limit <= 0 or _exempt(path):
            return await call_next(request)

        from app import shared_state

        key = _client_key(request)
        if shared_state.is_shared():
            ok, retry_after = await run_in_threadpool(
                shared_state.throttle, f"http:{key}", active_limit, self._window
            )
        else:
            ok, retry_after = self._allow(key)
        if not ok:
            return JSONResponse(
                status_code=429,
                content={
                    "type": "about:blank",
                    "title": "Too Many Requests",
                    "status": 429,
                    "detail": "HTTP rate limit exceeded. Retry later.",
                },
                headers={"Retry-After": str(retry_after or int(self._window))},
            )
        return await call_next(request)

"""Optional Sentry error tracking for production.

Off unless ``SENTRY_DSN`` is set. Agent payloads and tool results can hold customer data, so:

- request bodies, cookies, user info (IP), stack-frame variables, query data and
  LLM/MCP inputs and outputs are not collected (``data_collection``);
- auth and API-key headers are replaced with ``[Filtered]``;
- every event is passed through ``SensitiveDataScrubber`` before it leaves the process.

Settings:

| Variable | Default | Meaning |
|---|---|---|
| ``SENTRY_DSN`` | empty | Project DSN. Empty turns error tracking off. |
| ``SENTRY_ENVIRONMENT`` | ``production`` | Environment tag shown in Sentry. |
| ``SENTRY_TRACES_SAMPLE_RATE`` | ``0`` | Share of requests sent as performance traces (0.0-1.0). |
| ``SENTRY_RELEASE`` | ``RENDER_GIT_COMMIT`` if set | Release tag, so errors map to a deploy. |
"""

from __future__ import annotations

import logging
import os
from typing import Any

from app.observability.scrubber import SensitiveDataScrubber

logger = logging.getLogger("agentops.observability.error_tracking")

_initialized = False


def _sample_rate() -> float:
    raw = os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0").strip()
    try:
        rate = float(raw)
    except ValueError:
        logger.warning("SENTRY_TRACES_SAMPLE_RATE=%r is not a number; using 0.", raw)
        return 0.0
    return min(max(rate, 0.0), 1.0)


def scrub_event(event: dict[str, Any], _hint: dict[str, Any] | None = None) -> dict[str, Any]:
    """Sentry ``before_send`` hook: redact secrets anywhere in the event."""
    request = event.get("request")
    if isinstance(request, dict):
        # Belt and braces: never ship bodies or cookies even if SDK defaults change.
        request.pop("data", None)
        request.pop("cookies", None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            for name in list(headers):
                if name.lower() in {"authorization", "cookie", "x-api-key", "x-agentops-api-key"}:
                    headers[name] = "[Filtered]"
    return SensitiveDataScrubber.scrub_data(event)


def init_error_tracking(service_version: str | None = None) -> bool:
    """Start Sentry when ``SENTRY_DSN`` is set. Returns True when it is running.

    Call before the FastAPI app is created so the SDK's FastAPI/Starlette
    integrations can hook in.
    """
    global _initialized
    if _initialized:
        return True
    dsn = os.getenv("SENTRY_DSN", "").strip()
    if not dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        logger.warning("SENTRY_DSN is set but sentry-sdk is not installed; error tracking is off.")
        return False

    release = os.getenv("SENTRY_RELEASE") or os.getenv("RENDER_GIT_COMMIT") or service_version
    sentry_sdk.init(
        dsn=dsn,
        environment=os.getenv("SENTRY_ENVIRONMENT", "production"),
        release=release,
        traces_sample_rate=_sample_rate(),
        max_request_body_size="never",
        # sentry-sdk 3.x: what integrations may collect. Keep everything that can
        # carry customer or agent data off.
        data_collection={
            "user_info": False,
            "cookies": {"mode": "off"},
            "http_bodies": [],
            "url_query_params": {"mode": "denylist"},
            "gen_ai": {"inputs": False, "outputs": False},
            "mcp": {"inputs": False, "outputs": False},
            "database_query_data": False,
            "stack_frame_variables": False,
        },
        before_send=scrub_event,
    )
    _initialized = True
    logger.info("Sentry error tracking enabled (environment=%s).", os.getenv("SENTRY_ENVIRONMENT", "production"))
    return True

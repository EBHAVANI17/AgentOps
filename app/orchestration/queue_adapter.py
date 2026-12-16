"""
Queue adapter layer (slice A++).

`QueueAdapter` protocol + implementations. The DURABLE `public.approval_outbox`
remains the source of truth in every case; adapters only deliver transient
notifications and are never required for correctness.

- `PgNotifyQueueAdapter` — REAL, uses PostgreSQL `pg_notify` (+ your outbox).
- `RedisCeleryQueueAdapter` — ADDITIVE, NOT VERIFIED here: optional Redis +
  Celery layer. No Redis/Celery container in this environment; falls back
  honestly to requiring explicit deps. Does not change atomic claim semantics.
"""

from __future__ import annotations

from typing import Any, Callable, Protocol, runtime_checkable

import sqlalchemy as sa

__all__ = ["QueueAdapter", "PgNotifyQueueAdapter", "RedisCeleryQueueAdapter", "CHANNEL"]

CHANNEL = "agent_dispatch"


@runtime_checkable
class QueueAdapter(Protocol):
    def publish(self, topic: str, payload: dict[str, Any]) -> None: ...
    def drain(self, max_items: int = 100) -> int: ...


class PgNotifyQueueAdapter:
    """Real adapter: transient PostgreSQL NOTIFY + durable outbox drain."""

    def __init__(self, session_factory, *, channel: str = CHANNEL, tenant_id: str | None = None, drain_fn: Callable[[int], int] | None = None) -> None:
        self._session_factory = session_factory
        self._channel = channel
        self._tenant_id = tenant_id
        self._drain_fn = drain_fn

    def publish(self, topic: str, payload: dict[str, Any]) -> None:
        import json

        session = self._session_factory()
        try:
            session.execute(sa.text("SELECT pg_notify(:chan, :payload)"), {"chan": self._channel if topic == CHANNEL else topic, "payload": json.dumps(payload)})
            session.commit()
        finally:
            session.close()

    def drain(self, max_items: int = 100) -> int:
        if self._drain_fn is None:
            return 0
        return self._drain_fn(max_items)


class RedisCeleryQueueAdapter:
    """
    Optional Redis + Celery adapter (ADDITIVE, NOT VERIFIED in this environment).

    Requires `redis` + `celery` packages and a running Redis broker. The
    durable outbox remains source of truth; Celery is just a wake-up transport.
    No claim that this is active; nothing is started automatically.
    """

    def __init__(self, redis_url: str, celery_app: Any, *, topic: str = CHANNEL, drain_fn: Callable[[int], int] | None = None) -> None:
        self._redis_url = redis_url
        self._celery_app = celery_app
        self._topic = topic
        self._drain_fn = drain_fn

    def publish(self, topic: str, payload: dict[str, Any]) -> None:
        self._celery_app.send_task(topic or self._topic, kwargs={"payload": payload})

    def drain(self, max_items: int = 100) -> int:
        if self._drain_fn is None:
            return 0
        return self._drain_fn(max_items)

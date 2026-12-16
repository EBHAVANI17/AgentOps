"""
Real-time event bus for Server-Sent Events (SSE).

Each process keeps a per-task fan-out and replay buffer. To reach other
processes (API servers, `scripts/run_worker.py`), attach a relay: the Postgres
LISTEN/NOTIFY relay in `app/observability/event_relay.py` sends every local
event out and delivers events from other processes here. Events carry an id,
so replay and live delivery never show the same event twice. Events are also
durably appended to `public.audit_events` separately; the bus itself is not durable.
"""

from __future__ import annotations

import asyncio
import logging
import threading
import uuid
from collections import defaultdict
from typing import Any

__all__ = ["EventBus", "EVENT_BUS"]

logger = logging.getLogger("agentops.events")


class EventBus:
    """Thread-safe per-task fan-out with replay buffer."""

    def __init__(self, buffer_size: int = 256) -> None:
        self._subs: dict[str, list[asyncio.Queue]] = defaultdict(list)
        self._history: dict[str, list[dict[str, Any]]] = defaultdict(list)
        self._lock = threading.RLock()
        self._buffer_size = buffer_size
        self._loop: asyncio.AbstractEventLoop | None = None
        self._relay: Any = None

    def attach_relay(self, relay: Any) -> None:
        """relay.send(task_id, msg) is called for every locally published event."""
        self._relay = relay

    def detach_relay(self) -> None:
        self._relay = None

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def publish(self, task_id: str, event: str, data: dict[str, Any]) -> None:
        msg = {"id": uuid.uuid4().hex, "event": event, "data": data}
        self._deliver(task_id, msg)
        relay = self._relay
        if relay is not None:
            try:
                relay.send(task_id, msg)
            except Exception:
                logger.warning("Event relay failed for %r on task %s.", event, task_id, exc_info=True)

    def deliver_remote(self, task_id: str, msg: dict[str, Any]) -> None:
        """An event published by another process (never relayed again)."""
        if not isinstance(msg, dict) or "event" not in msg:
            return
        msg.setdefault("id", uuid.uuid4().hex)
        msg.setdefault("data", {})
        with self._lock:
            if any(m.get("id") == msg["id"] for m in self._history.get(task_id, [])):
                return
        self._deliver(task_id, msg)

    def _deliver(self, task_id: str, msg: dict[str, Any]) -> None:
        event = msg["event"]
        with self._lock:
            self._history[task_id].append(msg)
            if len(self._history[task_id]) > self._buffer_size:
                self._history[task_id] = self._history[task_id][-self._buffer_size :]
            queues = list(self._subs.get(task_id, []))
        for q in queues:
            loop = self._loop
            try:
                if loop and loop.is_running():
                    loop.call_soon_threadsafe(q.put_nowait, msg)
                else:
                    q.put_nowait(msg)
            except Exception:
                logger.warning("Dropped SSE event %r for task %s.", event, task_id, exc_info=True)

    def history(self, task_id: str) -> list[dict[str, Any]]:
        with self._lock:
            return list(self._history.get(task_id, []))

    def subscribe(self, task_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        with self._lock:
            self._subs[task_id].append(q)
        return q

    def unsubscribe(self, task_id: str, q: asyncio.Queue) -> None:
        with self._lock:
            if q in self._subs.get(task_id, []):
                self._subs[task_id].remove(q)


EVENT_BUS = EventBus()

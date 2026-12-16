"""
Cross-process event relay over PostgreSQL LISTEN/NOTIFY.

Every event published on this process's EVENT_BUS is sent with
`pg_notify('agentops_events', ...)`; a listener thread delivers events from
other processes into the local bus. That lets an SSE client connected to any
API server see events from every server and from `scripts/run_worker.py`.
No new infrastructure: the database the platform already uses carries it.

Delivery is best-effort and live only (NOTIFY is not stored): a process that
was down misses events, and durable history stays in `public.audit_events`.
Payloads over the NOTIFY limit are sent with their data replaced by a marker.

Environment:
  AGENTOPS_EVENT_RELAY   "auto" (default: on when AGENTOPS_DB_RUNTIME_PASSWORD is set),
                         "postgres" (always on) or "off".
"""

from __future__ import annotations

import json
import logging
import os
import queue
import threading
import time
import uuid
from typing import Any, Callable, Optional

logger = logging.getLogger("agentops.events.relay")

CHANNEL = "agentops_events"
MAX_PAYLOAD_BYTES = 7_500  # PostgreSQL's NOTIFY payload limit is 8000 bytes
_RETRY_SECONDS = (1, 2, 5, 10, 30)


def relay_mode() -> str:
    mode = os.getenv("AGENTOPS_EVENT_RELAY", "auto").strip().lower()
    if mode in {"off", "false", "0", "no"}:
        return "off"
    if mode == "postgres":
        return "postgres"
    return "postgres" if os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip() else "off"


def runtime_dsn() -> str:
    from app.db.config import build_runtime_database_url

    return build_runtime_database_url().set(drivername="postgresql").render_as_string(hide_password=False)


def encode(origin: str, task_id: str, msg: dict[str, Any]) -> str:
    body = {"o": origin, "t": task_id, "m": msg}
    text = json.dumps(body, default=str, separators=(",", ":"))
    if len(text.encode("utf-8")) <= MAX_PAYLOAD_BYTES:
        return text
    data = msg.get("data") if isinstance(msg.get("data"), dict) else {}
    slim = {**msg, "data": {"truncated": True, "keys": sorted(data)[:50]}}
    text = json.dumps({"o": origin, "t": task_id, "m": slim}, default=str, separators=(",", ":"))
    if len(text.encode("utf-8")) > MAX_PAYLOAD_BYTES:
        text = json.dumps({"o": origin, "t": task_id[:200], "m": {"id": msg.get("id"), "event": str(msg.get("event"))[:100], "data": {"truncated": True}}})
    return text


def decode(payload: str) -> Optional[tuple[str, str, dict[str, Any]]]:
    try:
        body = json.loads(payload)
        origin, task_id, msg = body["o"], body["t"], body["m"]
    except (ValueError, KeyError, TypeError):
        return None
    if not isinstance(task_id, str) or not isinstance(msg, dict):
        return None
    return str(origin), task_id, msg


class PostgresEventRelay:
    """Sender thread (batches pg_notify) + optional listener thread, each with its own autocommit connection."""

    def __init__(self, bus, dsn: str, *, receive: bool = True, connect: Optional[Callable[[str], Any]] = None) -> None:
        self._bus = bus
        self._dsn = dsn
        self._receive = receive
        self._connect = connect or self._default_connect
        self.origin = uuid.uuid4().hex
        self._outbox: "queue.Queue[str]" = queue.Queue(maxsize=10_000)
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self.listening = threading.Event()
        self.sent = 0
        self.received = 0
        self.dropped = 0

    @staticmethod
    def _default_connect(dsn: str):
        import psycopg

        return psycopg.connect(dsn, autocommit=True, connect_timeout=5)

    # ------------------------------------------------------------- lifecycle
    def start(self) -> "PostgresEventRelay":
        self._bus.attach_relay(self)
        self._threads = [threading.Thread(target=self._send_loop, name="event-relay-send", daemon=True)]
        if self._receive:
            self._threads.append(threading.Thread(target=self._listen_loop, name="event-relay-listen", daemon=True))
        for t in self._threads:
            t.start()
        logger.info("Event relay started (origin %s, receive=%s).", self.origin[:8], self._receive)
        return self

    def stop(self, timeout: float = 5.0) -> None:
        self._bus.detach_relay()
        self._stop.set()
        for t in self._threads:
            t.join(timeout)
        logger.info("Event relay stopped (sent=%s received=%s dropped=%s).", self.sent, self.received, self.dropped)

    # ------------------------------------------------------------- outbound
    def send(self, task_id: str, msg: dict[str, Any]) -> None:
        try:
            self._outbox.put_nowait(encode(self.origin, task_id, msg))
        except queue.Full:
            self.dropped += 1
            logger.warning("Event relay queue full; dropped event for task %s.", task_id)

    def flush(self, timeout: float = 5.0) -> bool:
        """Wait until queued events are sent (tests, worker shutdown)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._outbox.unfinished_tasks == 0:
                return True
            time.sleep(0.02)
        return False

    def _send_loop(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            try:
                with self._connect(self._dsn) as conn:
                    attempt = 0
                    while not self._stop.is_set() or not self._outbox.empty():
                        try:
                            payload = self._outbox.get(timeout=0.5)
                        except queue.Empty:
                            continue
                        try:
                            conn.execute("SELECT pg_notify(%s, %s)", (CHANNEL, payload))
                            self.sent += 1
                        finally:
                            self._outbox.task_done()
                    return
            except Exception:
                wait = _RETRY_SECONDS[min(attempt, len(_RETRY_SECONDS) - 1)]
                attempt += 1
                logger.warning("Event relay sender lost its connection; retrying in %ss.", wait, exc_info=True)
                self._stop.wait(wait)

    # ------------------------------------------------------------- inbound
    def _listen_loop(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            try:
                with self._connect(self._dsn) as conn:
                    conn.execute(f"LISTEN {CHANNEL}")
                    self.listening.set()
                    attempt = 0
                    while not self._stop.is_set():
                        for note in conn.notifies(timeout=1.0, stop_after=100):
                            self._on_payload(note.payload)
            except Exception:
                self.listening.clear()
                wait = _RETRY_SECONDS[min(attempt, len(_RETRY_SECONDS) - 1)]
                attempt += 1
                logger.warning("Event relay listener lost its connection; retrying in %ss.", wait, exc_info=True)
                self._stop.wait(wait)
        self.listening.clear()

    def _on_payload(self, payload: str) -> None:
        decoded = decode(payload)
        if decoded is None:
            logger.warning("Ignoring malformed event relay payload.")
            return
        origin, task_id, msg = decoded
        if origin == self.origin:
            return
        self.received += 1
        self._bus.deliver_remote(task_id, msg)


_ACTIVE: Optional[PostgresEventRelay] = None


def start_event_relay(*, receive: bool = True) -> Optional[PostgresEventRelay]:
    """Start the relay for this process's EVENT_BUS when enabled. Safe to call twice."""
    global _ACTIVE
    if _ACTIVE is not None:
        return _ACTIVE
    if relay_mode() == "off":
        logger.info("Event relay off: SSE streams only see events published in this process.")
        return None
    from app.observability.events import EVENT_BUS

    try:
        dsn = runtime_dsn()
    except Exception:
        logger.warning("Event relay not started: runtime database settings are missing.", exc_info=True)
        return None
    _ACTIVE = PostgresEventRelay(EVENT_BUS, dsn, receive=receive).start()
    return _ACTIVE


def stop_event_relay() -> None:
    global _ACTIVE
    if _ACTIVE is not None:
        _ACTIVE.flush(2.0)
        _ACTIVE.stop()
        _ACTIVE = None


def active_relay() -> Optional[PostgresEventRelay]:
    return _ACTIVE

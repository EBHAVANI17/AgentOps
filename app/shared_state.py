"""State that every API server has to agree on.

One process keeps this in memory. With several servers (or several worker
processes) behind a load balancer, each would keep its own copy: a client could
send N times the rate limit, a login lockout would only hold on one server, and an
alert could go out once per server. When Postgres is configured
(AGENTOPS_GUARD_DURABLE on/auto, migration e2e5020), all of it lives in the
database instead:

  hit(key, window)          sliding-window counter (rate limit, login lockout, deny bursts)
  clear(key)                forget a counter (successful login)
  claim(key, seconds)       True for exactly one caller per period (alert dedupe)
  swap(key, value, seconds) set a short-lived value and get the previous one back
  take(key)                 read and delete a value

Keys are hashed before they are stored, so the tables never hold an IP address,
an API key or a tenant id in readable form.

Failures never break a request: if a database call fails, it is answered from
this process's memory, the database is skipped for 30 seconds, and a warning is
logged (at most once a minute).
"""

from __future__ import annotations

import hashlib
import logging
import math
import os
import threading
import time
from dataclasses import dataclass
from typing import Optional, Protocol

logger = logging.getLogger("agentops.shared_state")

MAX_WINDOW_SECONDS = 86_400
MAX_TTL_SECONDS = 30 * 86_400
MAX_ADD = 10_000_000  # largest single add (fn_shared_add refuses more)
MAX_COUNT = 2_000_000_000  # counters saturate here instead of overflowing
MAX_VALUE_LENGTH = 2048
_PURGE_EVERY_SECONDS = 300.0
_WARN_EVERY_SECONDS = 60.0


def key_hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8", errors="replace")).hexdigest()


@dataclass(frozen=True)
class Hit:
    """Counts for the current and the previous fixed window, and how far into the current one we are."""

    current: int
    previous: int
    elapsed: float
    window: float

    @property
    def estimate(self) -> float:
        """Sliding-window estimate: the part of the previous window still inside the last `window` seconds, plus the current one."""
        overlap = max(0.0, 1.0 - self.elapsed / self.window)
        return self.previous * overlap + self.current

    def retry_after(self, limit: float) -> int:
        """Seconds until one more event fits under `limit` again, if nothing else is counted (0 = now)."""
        room = limit - 1  # after waiting, the next event adds 1
        if self.estimate <= room:
            return 0
        w, e = self.window, self.elapsed
        if self.current <= room:
            # Only the previous window's tail is in the way: wait for it to slide out.
            t = w * (1.0 - (room - self.current) / self.previous) - e
        else:
            # The current window alone is too full: wait for it to end and slide out far enough.
            t = (w - e) + w * (1.0 - max(room, 0.0) / self.current)
        return max(1, math.ceil(t))


class Backend(Protocol):
    name: str

    def hit(self, key: str, window: int, record: bool) -> Hit: ...
    def add(self, key: str, window: int, amount: int) -> Hit: ...
    def clear(self, key: str) -> None: ...
    def claim(self, key: str, seconds: int) -> bool: ...
    def swap(self, key: str, value: Optional[str], seconds: int) -> Optional[str]: ...
    def take(self, key: str) -> Optional[str]: ...
    def purge(self) -> int: ...


class MemoryBackend:
    """One process only. Used when no database is configured, and as the fallback."""

    name = "memory"

    def __init__(self, clock=time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._counters: dict[tuple[str, int, int], int] = {}
        self._flags: dict[str, tuple[str, float]] = {}
        self._last_purge = 0.0

    def _maybe_purge(self, now: float) -> None:
        if now - self._last_purge < 60:
            return
        self._last_purge = now
        self._counters = {
            k: v for k, v in self._counters.items() if (k[2] + 2) * k[1] > now
        }
        self._flags = {k: v for k, v in self._flags.items() if v[1] > now}

    def hit(self, key: str, window: int, record: bool) -> Hit:
        return self.add(key, window, 1 if record else 0)

    def add(self, key: str, window: int, amount: int) -> Hit:
        now = self._clock()
        index = int(now // window)
        with self._lock:
            self._maybe_purge(now)
            current_key = (key, window, index)
            if amount:
                self._counters[current_key] = min(self._counters.get(current_key, 0) + amount, MAX_COUNT)
            current = self._counters.get(current_key, 0)
            previous = self._counters.get((key, window, index - 1), 0)
        return Hit(current, previous, now - index * window, float(window))

    def clear(self, key: str) -> None:
        with self._lock:
            for k in [k for k in self._counters if k[0] == key]:
                del self._counters[k]

    def claim(self, key: str, seconds: int) -> bool:
        now = self._clock()
        with self._lock:
            held = self._flags.get(key)
            if held is not None and held[1] > now:
                return False
            self._flags[key] = ("1", now + seconds)
            return True

    def swap(self, key: str, value: Optional[str], seconds: int) -> Optional[str]:
        now = self._clock()
        with self._lock:
            held = self._flags.pop(key, None)
            if value is not None:
                self._flags[key] = (value, now + seconds)
        return held[0] if held is not None and held[1] > now else None

    def take(self, key: str) -> Optional[str]:
        return self.swap(key, None, 1)

    def purge(self) -> int:
        with self._lock:
            before = len(self._counters) + len(self._flags)
            self._last_purge = 0.0
            self._maybe_purge(self._clock())
            return before - len(self._counters) - len(self._flags)


class PostgresBackend:
    """Shared by every server that uses the same database."""

    name = "postgres"

    def __init__(self, session_factory) -> None:
        self._session_factory = session_factory

    def _call(self, sql: str, params: dict):
        import sqlalchemy as sa

        session = self._session_factory()
        try:
            with session.begin():
                return session.execute(sa.text(sql), params).fetchone()
        finally:
            session.close()

    def hit(self, key: str, window: int, record: bool) -> Hit:
        row = self._call(
            "SELECT * FROM public.fn_shared_hit(:k, :w, :r)",
            {"k": key, "w": window, "r": record},
        )
        return Hit(int(row[0]), int(row[1]), float(row[2]), float(window))

    def add(self, key: str, window: int, amount: int) -> Hit:
        row = self._call(
            "SELECT * FROM public.fn_shared_add(:k, :w, :a)",
            {"k": key, "w": window, "a": amount},
        )
        return Hit(int(row[0]), int(row[1]), float(row[2]), float(window))

    def clear(self, key: str) -> None:
        self._call("SELECT public.fn_shared_clear(:k)", {"k": key})

    def claim(self, key: str, seconds: int) -> bool:
        row = self._call("SELECT public.fn_shared_claim(:k, :s)", {"k": key, "s": seconds})
        return bool(row[0])

    def swap(self, key: str, value: Optional[str], seconds: int) -> Optional[str]:
        row = self._call(
            "SELECT public.fn_shared_swap(:k, :v, :s)", {"k": key, "v": value, "s": seconds}
        )
        return row[0] if row else None

    def take(self, key: str) -> Optional[str]:
        return self.swap(key, None, 1)

    def purge(self) -> int:
        row = self._call("SELECT public.fn_shared_purge()", {})
        return int(row[0] or 0)


# ---------------------------------------------------------------------------
# Backend selection (same switch as the other durable stores)
# ---------------------------------------------------------------------------
def durable_mode() -> str:
    mode = os.getenv("AGENTOPS_GUARD_DURABLE", "auto").strip().lower()
    if mode in {"off", "false", "0", "no", "memory"}:
        return "off"
    if mode in {"on", "true", "1", "yes", "postgres"}:
        return "on"
    return "auto"


_MEMORY = MemoryBackend()
_BACKEND: Optional[Backend] = None
_INIT_LOCK = threading.Lock()
_last_warning = 0.0
_last_purge = 0.0
_down_until = 0.0
_COOL_OFF_SECONDS = 30.0
_add_missing = False


def _probe() -> Optional[Backend]:
    mode = durable_mode()
    if mode == "off":
        return None
    if mode == "auto" and not os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "").strip():
        return None
    try:
        from app.db.session import get_default_session_factory

        backend = PostgresBackend(get_default_session_factory())
        backend.purge()
        logger.info("shared state in postgres (rate limits, login lockout, alerts are shared by all servers)")
        return backend
    except Exception as exc:  # noqa: BLE001
        log = logger.error if mode == "on" else logger.warning
        log("shared state unavailable, using this process's memory: %s", exc)
        return None


def backend() -> Backend:
    """The backend in use: Postgres when available, else this process's memory."""
    global _BACKEND
    with _INIT_LOCK:
        if _BACKEND is None:
            _BACKEND = _probe() or _MEMORY
        return _BACKEND


def is_shared() -> bool:
    return backend().name != "memory"


def use_backend(new: Optional[Backend]) -> None:
    """Tests: force a backend (None = choose again on next use)."""
    global _BACKEND, _MEMORY, _down_until, _add_missing
    with _INIT_LOCK:
        _down_until = 0.0
        _add_missing = False
        _BACKEND = new
        if new is None:
            _MEMORY = MemoryBackend()


def _warn(op: str, exc: Exception) -> None:
    global _last_warning
    now = time.monotonic()
    if now - _last_warning >= _WARN_EVERY_SECONDS:
        _last_warning = now
        logger.warning("shared state %s failed; answering from memory: %s", op, exc)


def _maybe_purge(b: Backend) -> None:
    global _last_purge
    now = time.monotonic()
    if now - _last_purge < _PURGE_EVERY_SECONDS:
        return
    _last_purge = now
    try:
        b.purge()
    except Exception as exc:  # noqa: BLE001
        _warn("purge", exc)


def _run(op: str, fn):
    global _down_until
    b = backend()
    if b is _MEMORY or time.monotonic() < _down_until:
        return fn(_MEMORY)
    try:
        result = fn(b)
    except Exception as exc:  # noqa: BLE001
        # Don't make every request wait on a database that is down: use memory for a while.
        _down_until = time.monotonic() + _COOL_OFF_SECONDS
        _warn(op, exc)
        return fn(_MEMORY)
    _maybe_purge(b)
    return result


def _window(seconds: float) -> int:
    return max(1, min(MAX_WINDOW_SECONDS, int(math.ceil(seconds))))


def _ttl(seconds: float) -> int:
    return max(1, min(MAX_TTL_SECONDS, int(math.ceil(seconds))))


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def hit(key: str, window_seconds: float, *, record: bool = True) -> Hit:
    """Count one event for `key` (unless record=False) and return the window counts."""
    k, w = key_hash(key), _window(window_seconds)
    return _run("hit", lambda b: b.hit(k, w, record))


def add(key: str, amount: int, window_seconds: float) -> Hit:
    """Add `amount` (0 just reads) to `key`'s sliding-window counter and return the counts.

    Needs migration e2e5023 on Postgres; until then the call fails over to memory.
    """
    k, w = key_hash(key), _window(window_seconds)
    n = max(0, min(int(amount), MAX_ADD))

    def op(b: Backend) -> Hit:
        global _add_missing
        if b is _MEMORY or _add_missing:
            return _MEMORY.add(k, w, n)
        try:
            return b.add(k, w, n)
        except Exception as exc:  # noqa: BLE001
            if "fn_shared_add" not in str(exc):
                raise
            # Database not migrated yet: keep the other shared state in Postgres.
            _add_missing = True
            logger.warning("fn_shared_add is missing (run migration e2e5023); data limits count per server")
            return _MEMORY.add(k, w, n)

    return _run("add", op)


def throttle(key: str, limit: float, window_seconds: float) -> tuple[bool, int]:
    """Count one request; (allowed, retry_after_seconds). Requests over the limit are counted too."""
    h = hit(key, window_seconds)
    if h.estimate <= limit:
        return True, 0
    return False, h.retry_after(limit)


def clear(key: str) -> None:
    k = key_hash(key)
    _run("clear", lambda b: b.clear(k))


def claim(key: str, seconds: float) -> bool:
    """True for exactly one caller (across all servers) per `seconds`."""
    k, s = key_hash(key), _ttl(seconds)
    return _run("claim", lambda b: b.claim(k, s))


def swap(key: str, value: Optional[str], seconds: float) -> Optional[str]:
    """Store `value` for `seconds` (None deletes) and return the previous unexpired value."""
    if value is not None and len(value) > MAX_VALUE_LENGTH:
        raise ValueError("shared value too long")
    k, s = key_hash(key), _ttl(seconds)
    return _run("swap", lambda b: b.swap(k, value, s))


def take(key: str) -> Optional[str]:
    """Read and delete a value (None if unset or expired)."""
    k = key_hash(key)
    return _run("take", lambda b: b.take(k))

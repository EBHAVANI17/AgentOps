"""
PG LISTEN/NOTIFY worker fleet member (slice A).

Wraps `app.orchestration.worker.TaskWorker`. Listens on PostgreSQL
`LISTEN agent_dispatch` for the transient `NOTIFY` poke emitted by the gateway,
then calls `TaskWorker.process_one()`. Also periodically `drain()`s as a
safety net, because the durable `public.approval_outbox` is the source of
truth — a missed `NOTIFY` is never a lost job.

HONESTY NOTE: single-process async member; run N processes for a fleet.
Atomic no-double-claim comes from `claim_approval_for_dispatch`
(`FOR UPDATE SKIP LOCKED`). No external Redis/Celery required.
"""

from __future__ import annotations

import asyncio
import logging

from app.orchestration.fencing_worker import FencingTaskWorker
from app.orchestration.worker import TaskWorker

logger = logging.getLogger("agentops.listen_worker")

CHANNEL = "agent_dispatch"


class ListeningWorker:
    def __init__(
        self,
        worker: TaskWorker | None = None,
        dsn: str = "",
        *,
        channel: str = CHANNEL,
        poll_seconds: float = 5.0,
        fencing_worker: FencingTaskWorker | None = None,
    ) -> None:
        self._worker = worker
        self._dsn = dsn
        self._channel = channel
        self._poll_seconds = poll_seconds
        self._fencing_worker = fencing_worker

    def _drain(self, max_items: int) -> int:
        """Combined drain: fencing-claim durable tasks AND governed tool work."""
        n = 0
        if self._fencing_worker is not None:
            while n < max_items and self._fencing_worker.process_one() is not None:
                n += 1
        if self._worker is not None:
            remaining = max_items - n
            if remaining > 0:
                n += self._worker.drain(max_items=remaining)
        return n

    async def run(
        self,
        *,
        stop_after_idle_seconds: float | None = None,
        max_items: int = 10_000,
        stop_event: asyncio.Event | None = None,
    ) -> int:
        """
        LISTEN + drain. Returns number of items processed.

        Stops when any of these happens:
        - ``max_items`` items have been processed;
        - ``stop_after_idle_seconds`` is set and a wake-up cycle found no work
          after at least that many seconds without processing anything;
        - ``stop_event`` is set.
        With neither ``stop_after_idle_seconds`` nor ``stop_event`` it runs
        until ``max_items`` (daemon mode).
        """
        import psycopg

        loop = asyncio.get_running_loop()
        processed = 0
        # initial drain in case work arrived before we started listening
        processed += await asyncio.to_thread(self._drain, max_items)
        last_work_at = loop.time()

        conn = await psycopg.AsyncConnection.connect(self._dsn, autocommit=True)
        try:
            await conn.execute(f"LISTEN {self._channel}")
            while processed < max_items:
                if stop_event is not None and stop_event.is_set():
                    break
                try:
                    async with asyncio.timeout(self._poll_seconds):
                        async for _notify in conn.notifies():
                            break
                except (TimeoutError, asyncio.TimeoutError):
                    pass
                # on notify OR timeout, drain available work (durable truth)
                n = await asyncio.to_thread(self._drain, max_items - processed)
                processed += n
                now = loop.time()
                if n:
                    last_work_at = now
                elif self._idle_expired(last_work_at, now, stop_after_idle_seconds):
                    break
        finally:
            await conn.close()
        return processed

    @staticmethod
    def _idle_expired(last_work_at: float, now: float, stop_after_idle_seconds: float | None) -> bool:
        return stop_after_idle_seconds is not None and (now - last_work_at) >= stop_after_idle_seconds

    async def drain_async(self, max_items: int = 100) -> int:
        return await asyncio.to_thread(self._drain, max_items)

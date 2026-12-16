"""
LIVE cross-process event relay over real PostgreSQL LISTEN/NOTIFY.

Two relays with separate connections stand in for two processes (an API server
and a worker): events published on one reach the other's SSE bus. Skipped if
the database is down.
"""

from __future__ import annotations

import time
from uuid import uuid4

import pytest

from app.db.config import create_runtime_engine
from app.observability.event_relay import PostgresEventRelay, runtime_dsn
from app.observability.events import EventBus


def _db_up() -> bool:
    try:
        with create_runtime_engine().connect() as c:
            c.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="Live PostgreSQL not reachable.")


def _wait(cond, timeout=10.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return False


@pytest.fixture
def pair():
    api_bus, worker_bus = EventBus(), EventBus()
    api = PostgresEventRelay(api_bus, runtime_dsn()).start()
    worker = PostgresEventRelay(worker_bus, runtime_dsn(), receive=False).start()
    assert _wait(lambda: api.listening.is_set()), "API relay did not start listening"
    yield api_bus, worker_bus, api, worker
    worker.stop()
    api.stop()


def test_worker_events_reach_api_server_stream(pair):
    api_bus, worker_bus, api, worker = pair
    task_id = f"task-{uuid4().hex[:8]}"
    q = api_bus.subscribe(task_id)
    worker_bus.publish(task_id, "worker_claimed", {"worker_id": "w1"})
    worker_bus.publish(task_id, "execution_completed", {"status": "COMPLETED"})
    assert worker.flush(5.0)
    assert _wait(lambda: q.qsize() == 2)
    got = [q.get_nowait()["event"] for _ in range(2)]
    assert got == ["worker_claimed", "execution_completed"]
    assert [m["id"] for m in api_bus.history(task_id)] == [m["id"] for m in worker_bus.history(task_id)]


def test_large_payload_is_truncated_not_lost(pair):
    api_bus, worker_bus, api, worker = pair
    task_id = f"task-{uuid4().hex[:8]}"
    worker_bus.publish(task_id, "execution_completed", {"output": "x" * 50_000, "status": "COMPLETED"})
    assert worker.flush(5.0)
    assert _wait(lambda: len(api_bus.history(task_id)) == 1)
    assert api_bus.history(task_id)[0]["data"]["truncated"] is True


def test_api_server_does_not_receive_its_own_events_twice(pair):
    api_bus, worker_bus, api, worker = pair
    task_id = f"task-{uuid4().hex[:8]}"
    api_bus.publish(task_id, "task_accepted", {"status": "QUEUED"})
    assert api.flush(5.0)
    time.sleep(0.5)
    assert len(api_bus.history(task_id)) == 1
    assert worker_bus.history(task_id) == []  # send-only relay (worker) does not listen

"""Event bus ids/remote delivery and the Postgres event relay (with a fake connection)."""

import json
import queue
import threading
import time
from types import SimpleNamespace

import pytest

from app.observability import event_relay
from app.observability.event_relay import MAX_PAYLOAD_BYTES, PostgresEventRelay, decode, encode
from app.observability.events import EventBus


class RecordingRelay:
    def __init__(self):
        self.sent = []

    def send(self, task_id, msg):
        self.sent.append((task_id, msg))


def test_publish_assigns_ids_and_relays():
    bus, relay = EventBus(), RecordingRelay()
    bus.attach_relay(relay)
    bus.publish("t1", "worker_claimed", {"w": 1})
    bus.publish("t1", "execution_completed", {"status": "COMPLETED"})
    hist = bus.history("t1")
    assert [m["event"] for m in hist] == ["worker_claimed", "execution_completed"]
    assert len({m["id"] for m in hist}) == 2
    assert [m for _, m in relay.sent] == hist


def test_remote_events_are_delivered_once_and_never_relayed_again():
    bus, relay = EventBus(), RecordingRelay()
    bus.attach_relay(relay)
    q = bus.subscribe("t1")
    msg = {"id": "abc", "event": "execution_completed", "data": {"status": "COMPLETED"}}
    bus.deliver_remote("t1", dict(msg))
    bus.deliver_remote("t1", dict(msg))  # duplicate
    bus.deliver_remote("t1", {"no": "event"})  # malformed
    assert bus.history("t1") == [msg]
    assert q.qsize() == 1
    assert relay.sent == []


def test_broken_relay_does_not_break_local_publish():
    class Broken:
        def send(self, *a):
            raise RuntimeError("down")

    bus = EventBus()
    bus.attach_relay(Broken())
    bus.publish("t1", "task_accepted", {})
    assert bus.history("t1")[0]["event"] == "task_accepted"


def test_encode_decode_roundtrip_and_truncation():
    msg = {"id": "1", "event": "execution_completed", "data": {"status": "COMPLETED"}}
    assert decode(encode("origin", "t1", msg)) == ("origin", "t1", msg)
    big = {"id": "2", "event": "execution_completed", "data": {"output": "x" * 20_000, "status": "ok"}}
    text = encode("origin", "t1", big)
    assert len(text.encode()) <= MAX_PAYLOAD_BYTES
    _, _, out = decode(text)
    assert out["id"] == "2" and out["data"] == {"truncated": True, "keys": ["output", "status"]}
    assert decode("not json") is None and decode(json.dumps({"o": 1})) is None


@pytest.mark.parametrize("env,expected", [({}, "off"), ({"AGENTOPS_DB_RUNTIME_PASSWORD": "x"}, "postgres"),
                                          ({"AGENTOPS_DB_RUNTIME_PASSWORD": "x", "AGENTOPS_EVENT_RELAY": "off"}, "off"),
                                          ({"AGENTOPS_EVENT_RELAY": "postgres"}, "postgres")])
def test_relay_mode(monkeypatch, env, expected):
    monkeypatch.delenv("AGENTOPS_DB_RUNTIME_PASSWORD", raising=False)
    monkeypatch.delenv("AGENTOPS_EVENT_RELAY", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert event_relay.relay_mode() == expected


class FakeNetwork:
    """Stands in for Postgres NOTIFY: every pg_notify reaches every listening connection."""

    def __init__(self):
        self.listeners: list[queue.Queue] = []
        self.lock = threading.Lock()
        self.fail_next_connects = 0

    def connect(self, dsn):
        if self.fail_next_connects:
            self.fail_next_connects -= 1
            raise OSError("connection refused")
        return FakeConn(self)


class FakeConn:
    def __init__(self, net):
        self.net, self.inbox = net, None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        if sql.startswith("LISTEN"):
            self.inbox = queue.Queue()
            with self.net.lock:
                self.net.listeners.append(self.inbox)
        elif "pg_notify" in sql:
            with self.net.lock:
                for q in self.net.listeners:
                    q.put(params[1])

    def notifies(self, timeout=None, stop_after=None):
        try:
            yield SimpleNamespace(payload=self.inbox.get(timeout=timeout))
        except queue.Empty:
            return


def _wait(cond, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_two_processes_see_each_others_events():
    net = FakeNetwork()
    bus_a, bus_b = EventBus(), EventBus()
    a = PostgresEventRelay(bus_a, "dsn", connect=net.connect).start()
    b = PostgresEventRelay(bus_b, "dsn", connect=net.connect).start()
    try:
        assert _wait(lambda: a.listening.is_set() and b.listening.is_set())
        bus_a.publish("task-1", "worker_claimed", {"worker_id": "w1"})
        assert _wait(lambda: len(bus_b.history("task-1")) == 1)
        assert bus_b.history("task-1")[0]["data"] == {"worker_id": "w1"}
        assert bus_b.history("task-1")[0]["id"] == bus_a.history("task-1")[0]["id"]
        time.sleep(0.2)
        assert len(bus_a.history("task-1")) == 1  # own event not echoed back
        assert a.sent == 1 and b.received == 1 and a.received == 0
    finally:
        a.stop()
        b.stop()


def test_send_only_relay_and_reconnect_after_failure():
    net = FakeNetwork()
    net.fail_next_connects = 1
    bus_w, bus_api = EventBus(), EventBus()
    api = PostgresEventRelay(bus_api, "dsn", connect=net.connect)
    event_relay._RETRY_SECONDS = (0.05,)  # speed up the retry for this test
    try:
        api.start()
        worker = PostgresEventRelay(bus_w, "dsn", receive=False, connect=net.connect).start()
        assert _wait(lambda: api.listening.is_set())
        bus_w.publish("task-9", "execution_completed", {"status": "COMPLETED"})
        assert worker.flush(3.0)
        assert _wait(lambda: [m["event"] for m in bus_api.history("task-9")] == ["execution_completed"])
        assert not worker.listening.is_set()
        worker.stop()
    finally:
        api.stop()
        event_relay._RETRY_SECONDS = (1, 2, 5, 10, 30)

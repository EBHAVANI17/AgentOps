"""Shared state for running more than one API server against one database.

Two "servers" are simulated by two app instances (or two stores) that share one
backend. The Postgres tests run when the runtime DB and migration e2e5020 are there.
"""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import shared_state
from app.notify import alerts
from app.security import operator_auth
from app.security.rate_limit import RateLimitMiddleware
from app.shared_state import Hit, MemoryBackend


class Clock:
    def __init__(self, now: float = 1_000_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class SharedFake(MemoryBackend):
    """Stands in for Postgres: one store that several 'servers' talk to."""

    name = "fake-shared"

    def __init__(self, clock=None) -> None:
        super().__init__(clock or Clock())
        self.calls = 0

    def hit(self, key, window, record):
        self.calls += 1
        return super().hit(key, window, record)


class Broken(MemoryBackend):
    name = "broken"

    def __init__(self) -> None:
        super().__init__()
        self.calls = 0

    def _fail(self, *args, **kwargs):
        self.calls += 1
        raise RuntimeError("database is down")

    hit = clear = claim = swap = take = purge = _fail


@pytest.fixture(autouse=True)
def _reset_backend():
    shared_state.use_backend(None)
    yield
    shared_state.use_backend(None)


@pytest.fixture
def shared():
    backend = SharedFake()
    shared_state.use_backend(backend)
    return backend


# ---------------------------------------------------------------------------
# Sliding window maths
# ---------------------------------------------------------------------------
def test_estimate_weights_the_previous_window_by_its_overlap():
    assert Hit(current=2, previous=10, elapsed=15, window=60).estimate == pytest.approx(2 + 10 * 0.75)
    assert Hit(current=2, previous=10, elapsed=60, window=60).estimate == 2
    assert Hit(current=0, previous=0, elapsed=0, window=60).estimate == 0


@pytest.mark.parametrize(
    "current,previous,elapsed",
    [(5, 0, 10), (3, 8, 5), (6, 6, 30), (10, 10, 59), (1, 20, 1)],
)
def test_retry_after_is_when_the_next_request_fits(current, previous, elapsed):
    window, limit = 60.0, 5
    h = Hit(current, previous, elapsed, window)
    wait = h.retry_after(limit)
    assert wait >= 1

    def later(t: float) -> Hit:
        e = elapsed + t
        if e < window:
            return Hit(current, previous, e, window)
        return Hit(0, current, e - window, window)  # the next window has started

    assert later(wait).estimate + 1 <= limit + 1e-9  # one more request fits after waiting
    if wait > 1:
        assert later(wait - 1).estimate + 1 > limit  # and not a whole second earlier


def test_retry_after_is_zero_when_there_is_room():
    assert Hit(1, 1, 30, 60).retry_after(5) == 0


# ---------------------------------------------------------------------------
# Memory backend
# ---------------------------------------------------------------------------
def test_memory_counter_slides_and_clears():
    clock = Clock(60 * 1000)  # start of a window
    b = MemoryBackend(clock)
    for _ in range(4):
        b.hit("k", 60, True)
    clock.now += 60 + 30  # halfway into the next window
    h = b.hit("k", 60, True)
    assert (h.current, h.previous) == (1, 4)
    assert h.estimate == pytest.approx(1 + 4 * 0.5)
    assert b.hit("k", 60, False).current == 1  # a read doesn't count
    b.clear("k")
    assert b.hit("k", 60, False).estimate == 0


def test_memory_claim_and_swap_expire():
    clock = Clock()
    b = MemoryBackend(clock)
    assert b.claim("a", 10) is True
    assert b.claim("a", 10) is False
    clock.now += 11
    assert b.claim("a", 10) is True

    assert b.swap("s", "one", 5) is None
    assert b.swap("s", "two", 5) == "one"
    clock.now += 6
    assert b.swap("s", "three", 5) is None  # "two" expired
    assert b.take("s") == "three"
    assert b.take("s") is None


def test_keys_are_hashed_before_they_reach_the_backend(shared):
    shared_state.swap("slack-msg:abc", "C1\t123.4", 60)
    shared_state.hit("http:ip:10.0.0.1", 60)
    stored = list(shared._flags) + [k[0] for k in shared._counters]
    assert stored and all(len(k) == 64 and "10.0.0.1" not in k and "abc" not in k for k in stored)


def test_throttle_counts_requests_across_callers(shared):
    allowed = [shared_state.throttle("http:x", 3, 60)[0] for _ in range(4)]
    assert allowed == [True, True, True, False]
    ok, retry = shared_state.throttle("http:x", 3, 60)
    assert not ok and retry >= 1


def test_a_failing_database_falls_back_to_memory_and_backs_off():
    broken = Broken()
    shared_state.use_backend(broken)
    assert shared_state.throttle("http:y", 1, 60) == (True, 0)  # answered from memory
    assert shared_state.throttle("http:y", 1, 60)[0] is False  # memory still enforces it
    assert shared_state.claim("alert:x", 60) is True
    assert broken.calls == 1  # skipped the database while it is down


def test_values_are_size_checked(shared):
    with pytest.raises(ValueError):
        shared_state.swap("k", "x" * (shared_state.MAX_VALUE_LENGTH + 1), 60)


# ---------------------------------------------------------------------------
# HTTP rate limit: one budget for all servers
# ---------------------------------------------------------------------------
def _server(limit: int) -> TestClient:
    app = FastAPI()
    app.add_middleware(RateLimitMiddleware, limit=limit, window=60)

    @app.get("/ping")
    def ping():
        return {"ok": True}

    return TestClient(app)


def test_two_servers_share_one_rate_limit(shared):
    a, b = _server(3), _server(3)
    headers = {"X-API-Key": "agentops_live_same_key"}
    codes = [a.get("/ping", headers=headers).status_code for _ in range(2)]
    codes += [b.get("/ping", headers=headers).status_code for _ in range(2)]
    assert codes == [200, 200, 200, 429]
    blocked = b.get("/ping", headers=headers)
    assert blocked.status_code == 429 and int(blocked.headers["retry-after"]) >= 1
    # Another client has its own budget.
    assert a.get("/ping", headers={"X-API-Key": "agentops_live_other"}).status_code == 200


def test_without_a_database_each_server_counts_alone(monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "off")
    shared_state.use_backend(None)
    a, b = _server(2), _server(2)
    assert [a.get("/ping").status_code for _ in range(3)] == [200, 200, 429]
    assert b.get("/ping").status_code == 200


# ---------------------------------------------------------------------------
# Login lockout holds on every server
# ---------------------------------------------------------------------------
def test_login_lockout_is_shared_and_cleared_on_success(shared):
    key = f"bob|10.0.0.{uuid4().int % 250}"
    for _ in range(operator_auth.MAX_FAILURES - 1):
        operator_auth._record_failure(key)
        assert not operator_auth._locked_out(key)
    operator_auth._record_failure(key)
    assert operator_auth._locked_out(key)
    operator_auth._clear_failures(key)
    assert not operator_auth._locked_out(key)


def test_login_lockout_counts_failures_that_straddle_a_window_boundary():
    clock = Clock(operator_auth.LOCKOUT_SECONDS * 1000)  # start of a window
    shared_state.use_backend(SharedFake(clock))
    key = "carol|10.1.1.1"
    for _ in range(3):
        operator_auth._record_failure(key)
    clock.now += operator_auth.LOCKOUT_SECONDS + 1  # just into the next window
    for _ in range(2):
        operator_auth._record_failure(key)
    assert operator_auth._locked_out(key)


def test_reset_login_throttle_clears_shared_counts(shared):
    key = "dave|10.2.2.2"
    for _ in range(operator_auth.MAX_FAILURES):
        operator_auth._record_failure(key)
    operator_auth.reset_login_throttle()
    assert not operator_auth._locked_out(key)


# ---------------------------------------------------------------------------
# Alerts: one alert, not one per server
# ---------------------------------------------------------------------------
@pytest.fixture
def no_webhook(monkeypatch):
    monkeypatch.delenv("AGENTOPS_ALERT_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("AGENTOPS_ALERT_RULES", raising=False)
    alerts.clear_alert_state()


def test_alert_dedupe_is_shared(shared, no_webhook):
    assert alerts.send_alert("Disk", "full", dedupe_key="disk")["status"] == "stubbed"
    assert alerts.send_alert("Disk", "full", dedupe_key="disk")["status"] == "deduped"


def test_usage_transition_alerts_once_across_servers(shared, no_webhook):
    tenant = f"t-{uuid4().hex[:6]}"
    warn = SimpleNamespace(tenant_id=tenant, state="warn", decisions=8000, monthly_limit=10000, used_pct=80, plan_code="free")
    assert alerts.maybe_alert_usage(warn)["status"] == "stubbed"
    # A second server (its own in-process cache) sees the same state: no second alert.
    alerts._SEEN_USAGE_STATE.clear()
    assert alerts.maybe_alert_usage(warn) is None
    over = SimpleNamespace(**{**warn.__dict__, "state": "over"})
    assert alerts.maybe_alert_usage(over)["status"] == "stubbed"


def test_deny_burst_counts_denies_from_every_server(shared, no_webhook, monkeypatch):
    monkeypatch.setenv("AGENTOPS_ALERT_DENY_BURST", "3")
    tenant = f"t-{uuid4().hex[:6]}"
    assert alerts.maybe_alert_deny_burst(tenant, status="deny") is None
    assert alerts.maybe_alert_deny_burst(tenant, status="allow") is None
    assert alerts.maybe_alert_deny_burst(tenant, status="deny") is None
    assert alerts.maybe_alert_deny_burst(tenant, status="deny")["status"] == "stubbed"
    assert alerts.maybe_alert_deny_burst(tenant, status="deny")["status"] == "deduped"


# ---------------------------------------------------------------------------
# Slack: any server can update the message
# ---------------------------------------------------------------------------
def test_slack_message_link_is_shared_and_used_once(shared):
    from app.integrations import slack

    slack._remember_message("appr-1", "C123", "1700000000.0001")
    assert slack._forget_message("appr-1") == ("C123", "1700000000.0001")
    assert slack._forget_message("appr-1") is None
    assert slack._forget_message("") is None


# ---------------------------------------------------------------------------
# Approval inbox: drop runs another server already resolved
# ---------------------------------------------------------------------------
def test_cached_pending_run_resolved_elsewhere_is_dropped(monkeypatch):
    from app import live_ops
    from app.approvals import durable

    rows: dict[str, dict] = {}
    fake_store = SimpleNamespace(get_by_id=lambda approval_id: rows.get(approval_id))
    monkeypatch.setattr(durable, "get_pending_store", lambda: fake_store)

    approval_id = str(uuid4())
    with live_ops._PENDING_LOCK:
        live_ops._PENDING_RUNS[approval_id] = {"req": SimpleNamespace(tenant_id="t"), "created_monotonic": 0}
    try:
        from datetime import datetime, timedelta, timezone

        rows[approval_id] = {"status": "PENDING", "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5)}
        assert live_ops.pending_approval_exists(approval_id) is True
        rows[approval_id] = {"status": "APPROVED", "expires_at": datetime.now(timezone.utc) + timedelta(minutes=5)}
        assert live_ops.pending_approval_exists(approval_id) is False
        assert approval_id not in live_ops._PENDING_RUNS
    finally:
        with live_ops._PENDING_LOCK:
            live_ops._PENDING_RUNS.pop(approval_id, None)


def test_db_lookup_failure_keeps_the_cached_run(monkeypatch):
    from app import live_ops
    from app.approvals import durable

    def boom(_):
        raise RuntimeError("down")

    monkeypatch.setattr(durable, "get_pending_store", lambda: SimpleNamespace(get_by_id=boom))
    approval_id = str(uuid4())
    with live_ops._PENDING_LOCK:
        live_ops._PENDING_RUNS[approval_id] = {"req": SimpleNamespace(tenant_id="t"), "created_monotonic": 0}
    try:
        assert live_ops.pending_approval_exists(approval_id) is True
    finally:
        with live_ops._PENDING_LOCK:
            live_ops._PENDING_RUNS.pop(approval_id, None)


# ---------------------------------------------------------------------------
# Postgres (runs when the runtime DB and migration e2e5020 are available)
# ---------------------------------------------------------------------------
@pytest.fixture
def pg():
    from app.db.session import get_default_session_factory

    try:
        backend = shared_state.PostgresBackend(get_default_session_factory())
        backend.purge()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"shared state functions not available: {exc}")
    return backend


def test_postgres_backend_round_trip(pg):
    k = shared_state.key_hash(f"test:{uuid4()}")
    assert pg.hit(k, 60, True).current == 1
    h = pg.hit(k, 60, True)
    assert h.current == 2 and 0 <= h.elapsed < 60
    assert pg.hit(k, 60, False).current == 2
    pg.clear(k)
    assert pg.hit(k, 60, False).current == 0

    assert pg.claim(k, 60) is True
    assert pg.claim(k, 60) is False

    s = shared_state.key_hash(f"swap:{uuid4()}")
    assert pg.swap(s, "one", 60) is None
    assert pg.swap(s, "two", 60) == "one"
    assert pg.take(s) == "two"
    assert pg.take(s) is None


def test_postgres_rejects_unhashed_keys(pg):
    with pytest.raises(Exception):
        pg.hit("not-a-hash", 60, True)


def test_runtime_role_cannot_read_the_tables_directly(pg):
    import sqlalchemy as sa

    from app.db.session import get_default_session_factory

    session = get_default_session_factory()()
    try:
        with pytest.raises(Exception):
            with session.begin():
                session.execute(sa.text("SELECT * FROM public.shared_flags LIMIT 1"))
    finally:
        session.close()


def test_concurrent_claims_have_one_winner(pg):
    from concurrent.futures import ThreadPoolExecutor

    k = shared_state.key_hash(f"race:{uuid4()}")
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: pg.claim(k, 60), range(16)))
    assert results.count(True) == 1


def test_two_servers_see_one_decision_state(monkeypatch):
    """Server A cached a pending decision; server B resolved it. A must report B's answer."""
    from app.guard.store import ALLOW, PENDING, Decision, GuardDecisionStore

    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", "auto")
    server_a, server_b = GuardDecisionStore(), GuardDecisionStore()
    if server_a._ensure_persistent() is None or server_b._ensure_persistent() is None:
        pytest.skip("guard_decisions in Postgres not available")
    tenant = f"tenant-ss-{uuid4().hex[:8]}"
    d = Decision(f"run-{uuid4().hex[:8]}", tenant, "bot", "agent", "sdk", "refund:issue", "r", "", False, PENDING, "Waiting", "tr")
    server_a.add(d)

    on_b = server_b.get(d.decision_id, tenant_id=tenant)
    assert on_b is not None and on_b.status == PENDING
    on_b.status, on_b.reason = ALLOW, "Approved by alice, bob."
    server_b.save(on_b)

    on_a = server_a.get(d.decision_id, tenant_id=tenant)
    assert on_a.status == ALLOW and on_a.reason == "Approved by alice, bob."
    assert next(x for x in server_a.recent(tenant, 10) if x.decision_id == d.decision_id).status == ALLOW
    # A stale in-place update on A must not undo B's answer.
    server_a.update(d.decision_id, trace_id="tr-2")
    assert server_b.get(d.decision_id, tenant_id=tenant).status == ALLOW

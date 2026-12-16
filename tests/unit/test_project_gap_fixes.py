"""
Unit tests for the whole-project gap fixes (no database required):

- one shared trusted-issuer default for JWTs and approval keys;
- no hard-coded approval HMAC secret fallback;
- ListeningWorker honours stop_after_idle_seconds / stop_event / max_items;
- the fencing claim honours lease_duration_seconds;
- the worker runner CLI parses arguments and fails cleanly without DB config.
"""

from __future__ import annotations

import asyncio
import importlib.util
import selectors
import sys
from pathlib import Path

import pytest

from app.agents import runtime
from app.db.fencing import CLAIM_TASK_CTE_SQL, FencingClaimEngine
from app.orchestration.listen_worker import ListeningWorker
from app.security import settings

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_HARDCODED_SECRET = "agentops-master-approval-key-3.2"


def _run(coro):
    return asyncio.run(coro, loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))


# ---------------------------------------------------------------------------
# Trusted issuer
# ---------------------------------------------------------------------------
def test_trusted_issuer_default_matches_sdk(monkeypatch):
    from agentops_client.token import DEFAULT_AUDIENCE, DEFAULT_ISSUER

    monkeypatch.delenv("AGENTOPS_TRUSTED_ISSUER", raising=False)
    monkeypatch.delenv("AGENTOPS_AUDIENCE", raising=False)
    assert settings.trusted_issuer() == DEFAULT_ISSUER
    assert settings.expected_audience() == DEFAULT_AUDIENCE


def test_trusted_issuer_env_override_and_blank(monkeypatch):
    monkeypatch.setenv("AGENTOPS_TRUSTED_ISSUER", "corp-idp")
    assert settings.trusted_issuer() == "corp-idp"
    monkeypatch.setenv("AGENTOPS_TRUSTED_ISSUER", "   ")
    assert settings.trusted_issuer() == settings.DEFAULT_TRUSTED_ISSUER


def test_jwt_verifier_and_approval_route_use_same_issuer_source():
    deps = (REPO_ROOT / "app/security/dependencies.py").read_text(encoding="utf-8")
    tasks = (REPO_ROOT / "app/router/tasks.py").read_text(encoding="utf-8")
    assert 'os.getenv("AGENTOPS_TRUSTED_ISSUER"' not in deps
    assert 'os.getenv("AGENTOPS_TRUSTED_ISSUER"' not in tasks
    assert "trusted_issuer()" in tasks


# ---------------------------------------------------------------------------
# Approval secret
# ---------------------------------------------------------------------------
def test_approval_secret_uses_env_when_set(monkeypatch):
    monkeypatch.setenv("AGENTOPS_APPROVAL_SECRET", "configured-secret-value")
    assert runtime._resolve_approval_secret() == "configured-secret-value"


def test_approval_secret_is_random_per_process_when_unset(monkeypatch, caplog):
    monkeypatch.delenv("AGENTOPS_APPROVAL_SECRET", raising=False)
    with caplog.at_level("WARNING", logger="agentops.runtime"):
        a = runtime._resolve_approval_secret()
        b = runtime._resolve_approval_secret()
    assert isinstance(a, bytes) and len(a) == 32
    assert a != b
    assert "AGENTOPS_APPROVAL_SECRET is not set" in caplog.text

    engine = runtime.AgentRuntimeEngine()
    assert engine._approval_engine._secret_key != OLD_HARDCODED_SECRET.encode()


def test_hardcoded_secret_literal_removed_from_source():
    assert OLD_HARDCODED_SECRET not in (REPO_ROOT / "app/agents/runtime.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# ListeningWorker
# ---------------------------------------------------------------------------
class _FakeConn:
    def __init__(self):
        self.closed = False
        self.executed = []

    async def execute(self, sql):
        self.executed.append(sql)

    async def notifies(self):
        # Never delivers a NOTIFY; the worker wakes on its poll timeout.
        while True:
            await asyncio.sleep(3600)
            yield None  # pragma: no cover

    async def close(self):
        self.closed = True


@pytest.fixture
def fake_pg(monkeypatch):
    import psycopg

    conn = _FakeConn()

    async def connect(*args, **kwargs):
        return conn

    monkeypatch.setattr(psycopg.AsyncConnection, "connect", staticmethod(connect))
    return conn


def _worker_with_drain(results):
    worker = ListeningWorker(dsn="postgresql://fake", poll_seconds=0.01)
    calls = []

    def drain(max_items):
        calls.append(max_items)
        return results.pop(0) if results else 0

    worker._drain = drain  # type: ignore[method-assign]
    return worker, calls


def test_listen_worker_stops_after_real_idle_period(fake_pg):
    # initial drain: 2, then 1 more item, then idle.
    worker, calls = _worker_with_drain([2, 1])
    processed = _run(worker.run(stop_after_idle_seconds=0.05, max_items=100))
    assert processed == 3
    # It must keep polling while idle until the idle period elapses (not break after one cycle).
    assert len(calls) >= 4
    assert fake_pg.closed is True
    assert fake_pg.executed == ["LISTEN agent_dispatch"]


def test_listen_worker_respects_max_items(fake_pg):
    worker, calls = _worker_with_drain([3, 3, 3, 3])
    processed = _run(worker.run(max_items=6))
    assert processed == 6
    # never asks for more than the remaining budget
    assert calls[1] == 3


def test_listen_worker_stop_event(fake_pg):
    worker, _ = _worker_with_drain([])

    async def go():
        ev = asyncio.Event()
        ev.set()
        return await worker.run(stop_event=ev, max_items=100)

    assert _run(go()) == 0
    assert fake_pg.closed is True


def test_idle_expired_helper():
    assert ListeningWorker._idle_expired(0.0, 1.0, 0.5) is True
    assert ListeningWorker._idle_expired(0.0, 0.2, 0.5) is False
    assert ListeningWorker._idle_expired(0.0, 99.0, None) is False


# ---------------------------------------------------------------------------
# Fencing lease duration
# ---------------------------------------------------------------------------
class _CapturingSession:
    def __init__(self):
        self.params = None

    def execute(self, stmt, params):
        self.params = params

        class _R:
            def fetchone(self_inner):
                return None

        return _R()


def test_fencing_claim_uses_requested_lease_duration():
    assert "INTERVAL '30 seconds'" not in CLAIM_TASK_CTE_SQL
    assert "make_interval(secs => :lease_seconds)" in CLAIM_TASK_CTE_SQL
    session = _CapturingSession()
    assert FencingClaimEngine(session).claim_next_queued_task("tenant-a", "w-1", lease_duration_seconds=45) is None
    assert session.params == {"tenant_id": "tenant-a", "worker_id": "w-1", "lease_seconds": 45}


@pytest.mark.parametrize("bad", [0, -5])
def test_fencing_claim_rejects_non_positive_lease(bad):
    with pytest.raises(ValueError):
        FencingClaimEngine(_CapturingSession()).claim_next_queued_task("tenant-a", "w-1", lease_duration_seconds=bad)


# ---------------------------------------------------------------------------
# Worker runner CLI
# ---------------------------------------------------------------------------
def _load_run_worker():
    spec = importlib.util.spec_from_file_location("run_worker_cli", REPO_ROOT / "scripts" / "run_worker.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["run_worker_cli"] = module
    spec.loader.exec_module(module)
    return module


def test_run_worker_parses_arguments():
    mod = _load_run_worker()
    args = mod._parse_args(["--tenant-id", "tenant-acme", "--agent-id", "worker-agent", "--once", "--poll-seconds", "2"])
    assert args.tenant_id == "tenant-acme"
    assert args.once is True
    assert args.poll_seconds == 2.0
    assert args.permissions == mod.DEFAULT_PERMISSIONS


def test_run_worker_fails_cleanly_without_db_credentials(monkeypatch):
    mod = _load_run_worker()
    monkeypatch.setattr("app.db.config.load_dotenv", lambda *a, **k: None, raising=False)
    monkeypatch.delenv("AGENTOPS_DB_RUNTIME_PASSWORD", raising=False)
    rc = mod.main(["--tenant-id", "tenant-acme", "--agent-id", "worker-agent", "--once"])
    assert rc == 2

"""
LIVE crash-safety of the dispatch path on real PostgreSQL (app/orchestration/dispatch.py).

- A worker that loses its lease while the tool runs writes nothing.
- A worker that dies mid-run leaves an "executing" checkpoint: on re-claim a
  non-idempotent tool is parked for reconciliation (never run twice), an
  idempotent tool runs again and completes.
- Failures are retried, then dead-lettered; drain() keeps going.
Skipped if the database is down.
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from pydantic import BaseModel, Field

from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import admin_session, create_admin_session_factory, create_session_factory, set_tenant_context, tenant_session
from app.orchestration import dispatch
from app.orchestration.worker import TaskWorker
from app.security.authorization import AuthorizationPolicy
from app.security.identity import AgentIdentity
from app.tools.audit import InMemoryAuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

VERSION = "1.0.0"
MUTATING = "deploy.restart_service"
READ_ONLY = "deploy.get_status"


class _Args(BaseModel):
    service: str = Field(min_length=1)


class _Crash(BaseException):
    """Stands in for the worker process dying (not an Exception, so nothing handles it)."""


def _db_up() -> bool:
    try:
        with create_runtime_engine().connect() as c:
            c.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _db_up(), reason="Live PostgreSQL not reachable.")


class Env:
    def __init__(self) -> None:
        self.runtime = create_session_factory(create_runtime_engine())
        self.admin = create_admin_session_factory(create_migrator_engine())
        suffix = uuid4().hex[:10]
        self.tenant = f"tenant-crash-{suffix}"
        self.agent = f"agent-{suffix}"
        self.calls: list[str] = []
        self.behaviour: dict[str, object] = {}
        self.identity = AgentIdentity(
            agent_id=self.agent, tenant_id=self.tenant, issuer="agentops-client", subject_type="service",
            permissions=frozenset({"deploy:write", "deploy:read", "tools:execute"}),
        )
        registry = ToolRegistry()
        for name, idem, perm in ((MUTATING, False, "deploy:write"), (READ_ONLY, True, "deploy:read")):
            registry.register(
                ToolContract(name=name, version=VERSION, description=f"{name} for crash tests.", args_schema=_Args,
                             risk_level=ToolRiskLevel.LOW, required_permissions=frozenset({perm}), idempotent=idem),
                handler=self._handler(name),
            )
        self.executor = ToolExecutor(registry=registry, authorization_policy=AuthorizationPolicy(), audit_sink=InMemoryAuditSink())

    def _handler(self, name):
        def run(args):
            self.calls.append(name)
            action = self.behaviour.pop(name, None)
            if callable(action):
                action()
            return {"service": args.service, "ok": True}
        return run

    def worker(self, worker_id: str) -> TaskWorker:
        return TaskWorker(executor=self.executor, session_factory=self.runtime, identity=self.identity, dispatch_id=worker_id, lease_seconds=60)

    def seed(self, tool: str) -> tuple[str, str]:
        task_id, outbox_id, now = str(uuid4()), str(uuid4()), datetime.now(timezone.utc)
        with admin_session(self.admin) as s:
            set_tenant_context(s, self.tenant)
            s.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'QUEUED','{}'::jsonb,:n,:n)"),
                      {"id": task_id, "t": self.tenant, "a": self.agent, "n": now})
            s.execute(sa.text(
                "INSERT INTO public.approval_outbox (outbox_id, approval_id, tenant_id, execution_id, task_id, principal_id, agent_id, tool_name, tool_version, risk_tier, status, payload_snapshot, tool_class, created_at, updated_at) "
                "VALUES (:o,:ap,:t,:e,:task,:a,:a,:tool,:v,'LOW','pending_claim',CAST(:snap AS jsonb),'class_c',:n,:n)"),
                {"o": outbox_id, "ap": str(uuid4()), "t": self.tenant, "e": uuid4().hex, "task": task_id, "a": self.agent,
                 "tool": tool, "v": VERSION, "snap": '{"parameters": {"service": "payments"}}', "n": now})
        return task_id, outbox_id

    def admin_exec(self, sql: str, **params) -> None:
        with admin_session(self.admin) as s:
            set_tenant_context(s, self.tenant)
            s.execute(sa.text(sql), params)

    def state(self, task_id: str, outbox_id: str) -> dict:
        with tenant_session(self.tenant, session_factory=self.runtime) as s:
            ob = s.execute(sa.text("SELECT status, claimed_by, claim_lease_expires_at FROM public.approval_outbox WHERE outbox_id=:o"), {"o": outbox_id}).mappings().one()
            task = s.execute(sa.text("SELECT task_execution_state FROM public.tasks WHERE id=:t"), {"t": task_id}).scalar_one()
            stages = [r[0].get("stage") for r in s.execute(sa.text("SELECT snapshot_state FROM public.task_checkpoints WHERE task_id=:t ORDER BY checkpoint_sequence"), {"t": task_id})]
        return {"status": ob["status"], "claimed_by": ob["claimed_by"], "lease": ob["claim_lease_expires_at"], "task": task, "stages": stages}

    def cleanup(self) -> None:
        try:
            for table, col in (("approval_outbox", "tenant_id"), ("task_checkpoints", "tenant_id"), ("tasks", "tenant_id")):
                self.admin_exec(f"DELETE FROM public.{table} WHERE {col} = :t", t=self.tenant)
        except Exception:
            pass


@pytest.fixture
def env():
    e = Env()
    yield e
    e.cleanup()


def test_happy_path_brackets_the_run(env):
    task_id, outbox_id = env.seed(MUTATING)
    res = env.worker("w1").process_one()
    assert res["status"] == "dispatched_complete"
    st = env.state(task_id, outbox_id)
    assert st["status"] == "dispatched_complete" and st["task"] == "COMPLETED"
    assert st["stages"][-2:] == ["executing", "completed"]


def test_lease_taken_over_during_run_writes_nothing(env):
    task_id, outbox_id = env.seed(MUTATING)
    # While w1's tool runs, its lease "expires" and w2 re-claims the row.
    env.behaviour[MUTATING] = lambda: env.admin_exec(
        "UPDATE public.approval_outbox SET claimed_by='w2', assignment_generation=assignment_generation+1 WHERE outbox_id=:o", o=outbox_id)
    res = env.worker("w1").process_one()
    assert res["status"] == "lease_lost"
    st = env.state(task_id, outbox_id)
    assert st["status"] == "claimed" and st["claimed_by"] == "w2"
    assert st["task"] == "RUNNING" and "completed" not in st["stages"]


def test_crash_mid_run_non_idempotent_is_parked_not_rerun(env):
    task_id, outbox_id = env.seed(MUTATING)

    def die():
        raise _Crash()

    env.behaviour[MUTATING] = die
    with pytest.raises(_Crash):
        env.worker("w1").process_one()
    assert env.calls == [MUTATING]
    env.admin_exec("UPDATE public.approval_outbox SET claim_lease_expires_at = now() - interval '1 second' WHERE outbox_id=:o", o=outbox_id)

    res = env.worker("w2").process_one()
    assert res["status"] == "reconciliation_required"
    assert env.calls == [MUTATING]  # not run a second time
    st = env.state(task_id, outbox_id)
    assert st["task"] == "AWAITING_RECONCILIATION"
    assert st["claimed_by"] == dispatch.PARKED_RECONCILIATION and st["stages"][-1] == "reconciliation_required"
    assert env.worker("w3").process_one() is None  # parked rows are never re-claimed


def test_crash_mid_run_idempotent_reruns_and_completes(env):
    task_id, outbox_id = env.seed(READ_ONLY)

    def die():
        raise _Crash()

    env.behaviour[READ_ONLY] = die
    with pytest.raises(_Crash):
        env.worker("w1").process_one()
    env.admin_exec("UPDATE public.approval_outbox SET claim_lease_expires_at = now() - interval '1 second' WHERE outbox_id=:o", o=outbox_id)
    res = env.worker("w2").process_one()
    assert res["status"] == "dispatched_complete"
    assert env.calls == [READ_ONLY, READ_ONLY]
    assert env.state(task_id, outbox_id)["task"] == "COMPLETED"


def test_failures_retry_then_dead_letter_and_drain_continues(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_MAX_DISPATCH_ATTEMPTS", "2")
    task_id, outbox_id = env.seed(READ_ONLY)

    def boom():
        raise ValueError("downstream 503")

    env.behaviour[READ_ONLY] = boom
    with pytest.raises(dispatch.DispatchItemFailed) as first:
        env.worker("w1").process_one()
    assert first.value.outcome == "retry"
    st = env.state(task_id, outbox_id)
    assert st["status"] == "pending_claim" and st["task"] == "QUEUED"

    env.behaviour[READ_ONLY] = boom
    handled = env.worker("w1").drain(max_items=5)  # second attempt fails -> dead letter; drain does not raise
    assert handled == 1
    st = env.state(task_id, outbox_id)
    assert st["task"] == "FAILED" and st["claimed_by"] == dispatch.PARKED_DEAD_LETTER
    assert st["stages"][-1] == "dead_letter"
    assert env.worker("w2").process_one() is None


def test_mutating_tool_failure_after_start_is_parked(env):
    task_id, outbox_id = env.seed(MUTATING)

    def boom():
        raise RuntimeError("connection reset after request sent")

    env.behaviour[MUTATING] = boom
    with pytest.raises(dispatch.DispatchItemFailed) as exc:
        env.worker("w1").process_one()
    assert exc.value.outcome == "reconciliation_required"
    assert env.state(task_id, outbox_id)["task"] == "AWAITING_RECONCILIATION"


def test_operator_resolves_parked_item_and_retry_runs_once_more(env):
    task_id, outbox_id = env.seed(MUTATING)

    def die():
        raise _Crash()

    env.behaviour[MUTATING] = die
    with pytest.raises(_Crash):
        env.worker("w1").process_one()
    env.admin_exec("UPDATE public.approval_outbox SET claim_lease_expires_at = now() - interval '1 second' WHERE outbox_id=:o", o=outbox_id)
    assert env.worker("w2").process_one()["status"] == "reconciliation_required"

    with tenant_session(env.tenant, session_factory=env.runtime) as s:
        parked = dispatch.list_parked(s, env.tenant)
    assert [p["outbox_id"] for p in parked] == [outbox_id] and parked[0]["parked_as"] == dispatch.PARKED_RECONCILIATION

    with tenant_session(env.tenant, session_factory=env.runtime) as s:
        dispatch.resolve_parked(s, env.tenant, outbox_id, "retry", resolved_by="alice", note="no restart seen")
    res = env.worker("w3").process_one()
    assert res["status"] == "dispatched_complete"
    assert env.calls == [MUTATING, MUTATING]
    with tenant_session(env.tenant, session_factory=env.runtime) as s:
        assert dispatch.list_parked(s, env.tenant) == []
        with pytest.raises(KeyError):
            dispatch.resolve_parked(s, env.tenant, outbox_id, "done", resolved_by="alice")


def test_operator_marks_parked_item_done_without_rerun(env):
    task_id, outbox_id = env.seed(MUTATING)

    def boom():
        raise RuntimeError("timeout after request sent")

    env.behaviour[MUTATING] = boom
    with pytest.raises(dispatch.DispatchItemFailed):
        env.worker("w1").process_one()
    with tenant_session(env.tenant, session_factory=env.runtime) as s:
        dispatch.resolve_parked(s, env.tenant, outbox_id, "done", resolved_by="bob")
    st = env.state(task_id, outbox_id)
    assert st["status"] == "dispatched_complete" and st["task"] == "COMPLETED" and st["stages"][-1] == "resolved_done"
    assert env.worker("w2").process_one() is None and env.calls == [MUTATING]

"""
LIVE production worker E2E on real PostgreSQL.

A `TaskWorker` atomically claims a pending outbox row, executes a registered
tool through the REAL ToolExecutor, writes `execution_succeeded`, marks
`dispatched_complete`, and emits `execution_completed`. Skipped if DB down.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from pydantic import BaseModel, Field

from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import (
    admin_session,
    create_admin_session_factory,
    create_session_factory,
    set_tenant_context,
    tenant_session,
)
from app.orchestration.worker import TaskWorker
from app.security.authorization import AuthorizationPolicy
from app.security.identity import AgentIdentity
from app.tools.audit import InMemoryAuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

TOOL = "kubernetes.get_pod_status"
TOOL_VERSION = "1.0.0"


class _Args(BaseModel):
    service: str = Field(min_length=1)


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


def test_live_worker_claims_executes_completes():
    runtime_engine = create_runtime_engine()
    if not _db_available(runtime_engine):
        pytest.skip("Live PostgreSQL not reachable; skipping live worker E2E.")

    runtime_factory = create_session_factory(runtime_engine)
    migrator_factory = create_admin_session_factory(create_migrator_engine())

    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-worker-{suffix}"
    agent_id = f"worker-{suffix}"
    task_id = str(uuid4())
    execution_id = uuid4().hex
    outbox_id = str(uuid4())
    approval_id = str(uuid4())

    identity = AgentIdentity(
        agent_id=agent_id,
        tenant_id=tenant_id,
        issuer="agentops-client",
        subject_type="service",
        permissions=frozenset({"kubernetes:read", "tools:execute"}),
    )

    registry = ToolRegistry()
    registry.register(
        ToolContract(
            name=TOOL,
            version=TOOL_VERSION,
            description="Read pod status for a service (read-only diagnostic).",
            args_schema=_Args,
            risk_level=ToolRiskLevel.LOW,
            required_permissions=frozenset({"kubernetes:read"}),
            requires_approval=False,
            idempotent=True,
        ),
        handler=lambda args: {"service": args.service, "phase": "Running", "reason": None},
    )
    executor = ToolExecutor(registry=registry, authorization_policy=AuthorizationPolicy(), audit_sink=InMemoryAuditSink())

    # seed durable task + a pending claimable low-risk row in live PostgreSQL
    now = datetime.now(timezone.utc)
    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        session.execute(
            sa.text(
                "INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) "
                "VALUES (:id, :t, :agent, 'QUEUED', '{}'::jsonb, :now, :now)"
            ),
            {"id": task_id, "t": tenant_id, "agent": agent_id, "now": now},
        )
        session.execute(
            sa.text(
                "INSERT INTO public.approval_outbox "
                "(outbox_id, approval_id, tenant_id, execution_id, task_id, principal_id, agent_id, tool_name, tool_version, risk_tier, status, payload_snapshot, tool_class, created_at, updated_at) "
                "VALUES (:o, :a, :t, :e, :task, :agent, :agent, :tool, :ver, 'LOW', 'pending_claim', CAST(:snap AS jsonb), 'class_c', :now, :now)"
            ),
            {
                "o": outbox_id, "a": approval_id, "t": tenant_id, "e": execution_id, "task": task_id, "agent": agent_id,
                "tool": TOOL, "ver": TOOL_VERSION, "snap": '{"parameters": {"service": "payment-api"}}', "now": now,
            },
        )

    worker = TaskWorker(executor=executor, session_factory=runtime_factory, identity=identity, dispatch_id="worker-01", lease_seconds=60, tool_class="class_c")
    result = worker.process_one()
    assert result is not None
    assert result["status"] == "dispatched_complete"
    assert result["task_id"] == task_id
    assert result["tool_name"] == TOOL

    with tenant_session(tenant_id, session_factory=runtime_factory) as session:
        status = session.execute(sa.text("SELECT status FROM public.approval_outbox WHERE outbox_id = :o"), {"o": outbox_id}).scalar_one()
        assert status == "dispatched_complete"
        ev = session.execute(sa.text("SELECT event_type FROM public.audit_events WHERE execution_id = :e AND tenant_id = :t"), {"e": execution_id, "t": tenant_id}).all()
        assert any(e[0] == "execution_succeeded" for e in ev)

    from app.observability.events import EVENT_BUS

    events = [m["event"] for m in EVENT_BUS.history(task_id)]
    assert "worker_claimed" in events and "execution_completed" in events

    # idle returns None
    assert worker.process_one() is None

    try:
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(sa.text("DELETE FROM public.approval_outbox WHERE tenant_id = :t"), {"t": tenant_id})
    except Exception:
        pass

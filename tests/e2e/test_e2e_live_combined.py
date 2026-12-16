"""Slice A++ LIVE: FencingTaskWorker + TaskWorker combined in ListeningWorker."""

from __future__ import annotations

import asyncio
import selectors
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from pydantic import BaseModel, Field

from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import admin_session, create_admin_session_factory, create_session_factory, set_tenant_context
from app.orchestration.fencing_worker import FencingTaskWorker
from app.orchestration.listen_worker import ListeningWorker
from app.orchestration.worker import TaskWorker
from app.security.authorization import AuthorizationPolicy
from app.security.identity import AgentIdentity
from app.tools.audit import InMemoryAuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

TOOL = "kubernetes.get_pod_status"


class _Args(BaseModel):
    service: str = Field(min_length=1)


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


def _dsn() -> str:
    import os
    return f"postgresql://{os.getenv('AGENTOPS_DB_RUNTIME_USER','agentops_runtime')}:{os.getenv('AGENTOPS_DB_RUNTIME_PASSWORD','')}@{os.getenv('AGENTOPS_DB_HOST','127.0.0.1')}:{os.getenv('AGENTOPS_DB_PORT','5433')}/{os.getenv('AGENTOPS_DB_NAME','agentops')}"


def test_live_combined_fencing_plus_tool_worker():
    runtime_engine = create_runtime_engine()
    if not _db_available(runtime_engine):
        pytest.skip("Live PostgreSQL not reachable.")
    runtime_factory = create_session_factory(runtime_engine)
    migrator_factory = create_admin_session_factory(create_migrator_engine())

    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-comb-{suffix}"
    agent_id = f"comb-{suffix}"
    task_id = str(uuid4())
    outbox_task = str(uuid4())
    outbox_id = str(uuid4())
    now = datetime.now(timezone.utc)

    identity = AgentIdentity(agent_id=agent_id, tenant_id=tenant_id, issuer="agentops-client", subject_type="service", permissions=frozenset({"kubernetes:read", "tools:execute"}))
    registry = ToolRegistry()
    registry.register(ToolContract(name=TOOL, version="1.0.0", description="Read pod status (read-only diagnostic).", args_schema=_Args, risk_level=ToolRiskLevel.LOW, required_permissions=frozenset({"kubernetes:read"}), requires_approval=False, idempotent=True), handler=lambda a: {"service": a.service, "phase": "Running"})
    executor = ToolExecutor(registry=registry, authorization_policy=AuthorizationPolicy(), audit_sink=InMemoryAuditSink())

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        # durable task for fencing worker
        session.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'QUEUED','{}'::jsonb,:now,:now)"), {"id": task_id, "t": tenant_id, "a": agent_id, "now": now})
        # separate durable task + approval_outbox for tool worker
        session.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'QUEUED','{}'::jsonb,:now,:now)"), {"id": outbox_task, "t": tenant_id, "a": agent_id, "now": now})
        session.execute(sa.text("INSERT INTO public.approval_outbox (outbox_id, approval_id, tenant_id, execution_id, task_id, agent_id, tool_name, tool_version, risk_tier, status, payload_snapshot, tool_class, created_at, updated_at) VALUES (:o,:ap,:t,:e,:task,:a,:tool,'1.0.0','LOW','pending_claim','{\"parameters\":{\"service\":\"payment-api\"}}'::jsonb,'class_c',:now,:now)"), {"o": outbox_id, "ap": str(uuid4()), "t": tenant_id, "e": uuid4().hex, "task": outbox_task, "a": agent_id, "tool": TOOL, "now": now})

    fencing = FencingTaskWorker(session_factory=runtime_factory, tenant_id=tenant_id, agent_id=agent_id, worker_id="comb-1", lease_seconds=30)
    tool_worker = TaskWorker(executor=executor, session_factory=runtime_factory, identity=identity, dispatch_id="comb-1", tool_class="class_c")
    listener = ListeningWorker(worker=tool_worker, dsn=_dsn(), poll_seconds=1.0, fencing_worker=fencing)

    async def go():
        return await listener.run(stop_after_idle_seconds=0.1, max_items=100)

    processed = asyncio.run(go(), loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    assert processed >= 2  # at least one fencing + one tool item

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        assert session.execute(sa.text("SELECT status FROM public.approval_outbox WHERE outbox_id=:o"), {"o": outbox_id}).scalar_one() == "dispatched_complete"
        assert session.execute(sa.text("SELECT task_execution_state FROM public.tasks WHERE id=:t"), {"t": task_id}).scalar_one() == "COMPLETED"

    try:
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            for t in ("task_checkpoints", "task_fencing_tokens", "approval_outbox", "tasks"):
                session.execute(sa.text(f"DELETE FROM public.{t} WHERE tenant_id=:t"), {"t": tenant_id})
    except Exception:
        pass

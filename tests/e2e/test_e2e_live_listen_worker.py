"""LIVE PG LISTEN/NOTIFY worker fleet member (slice A)."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from pydantic import BaseModel, Field

from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import admin_session, create_admin_session_factory, create_session_factory, set_tenant_context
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

    host = os.getenv("AGENTOPS_DB_HOST", "127.0.0.1")
    port = os.getenv("AGENTOPS_DB_PORT", "5433")
    name = os.getenv("AGENTOPS_DB_NAME", "agentops")
    user = os.getenv("AGENTOPS_DB_RUNTIME_USER", "agentops_runtime")
    pwd = os.getenv("AGENTOPS_DB_RUNTIME_PASSWORD", "")
    return f"postgresql://{user}:{pwd}@{host}:{port}/{name}"


def test_live_pg_listen_notify_worker():
    runtime_engine = create_runtime_engine()
    if not _db_available(runtime_engine):
        pytest.skip("Live PostgreSQL not reachable.")

    runtime_factory = create_session_factory(runtime_engine)
    migrator_factory = create_admin_session_factory(create_migrator_engine())

    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-lw-{suffix}"
    agent_id = f"lw-{suffix}"
    task_id = str(uuid4())
    execution_id = uuid4().hex
    outbox_id = str(uuid4())
    now = datetime.now(timezone.utc)

    identity = AgentIdentity(agent_id=agent_id, tenant_id=tenant_id, issuer="agentops-client", subject_type="service", permissions=frozenset({"kubernetes:read", "tools:execute"}))
    registry = ToolRegistry()
    registry.register(
        ToolContract(name=TOOL, version="1.0.0", description="Read pod status (read-only diagnostic).", args_schema=_Args, risk_level=ToolRiskLevel.LOW, required_permissions=frozenset({"kubernetes:read"}), requires_approval=False, idempotent=True),
        handler=lambda args: {"service": args.service, "phase": "Running"},
    )
    executor = ToolExecutor(registry=registry, authorization_policy=AuthorizationPolicy(), audit_sink=InMemoryAuditSink())
    worker = TaskWorker(executor=executor, session_factory=runtime_factory, identity=identity, dispatch_id="lw-01", tool_class="class_c")
    listener = ListeningWorker(worker, _dsn(), poll_seconds=2.0)

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        session.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'QUEUED','{}'::jsonb,:now,:now)"), {"id": task_id, "t": tenant_id, "a": agent_id, "now": now})
        session.execute(
            sa.text("INSERT INTO public.approval_outbox (outbox_id, approval_id, tenant_id, execution_id, task_id, agent_id, tool_name, tool_version, risk_tier, status, payload_snapshot, tool_class, created_at, updated_at) VALUES (:o,:ap,:t,:e,:task,:a,:tool,'1.0.0','LOW','pending_claim','{\"parameters\":{\"service\":\"payment-api\"}}'::jsonb,'class_c',:now,:now)"),
            {"o": outbox_id, "ap": str(uuid4()), "t": tenant_id, "e": execution_id, "task": task_id, "a": agent_id, "tool": TOOL, "now": now},
        )

    async def go():
        return await listener.run(stop_after_idle_seconds=0.1, max_items=10)

    import selectors

    processed = asyncio.run(go(), loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))
    assert processed >= 1

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        st = session.execute(sa.text("SELECT status FROM public.approval_outbox WHERE outbox_id=:o"), {"o": outbox_id}).scalar_one()
        assert st == "dispatched_complete"
        assert session.execute(sa.text("SELECT count(*) FROM public.task_checkpoints WHERE task_id=:t"), {"t": task_id}).scalar_one() >= 1

    try:
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(sa.text("DELETE FROM public.task_checkpoints WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.approval_outbox WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.tasks WHERE tenant_id=:t"), {"t": tenant_id})
    except Exception:
        pass

"""Slice B LIVE: sandboxed external worker (real child OS process) on live PostgreSQL."""

from __future__ import annotations

from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa

from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import admin_session, create_admin_session_factory, create_session_factory, set_tenant_context, tenant_session
from app.orchestration.sandbox_worker import SandboxedSubprocessWorker
from app.security.identity import AgentIdentity

TOOL = "kubernetes.get_pod_status"


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


def test_live_sandboxed_subprocess_worker():
    runtime_engine = create_runtime_engine()
    if not _db_available(runtime_engine):
        pytest.skip("Live PostgreSQL not reachable.")
    runtime_factory = create_session_factory(runtime_engine)
    migrator_factory = create_admin_session_factory(create_migrator_engine())

    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-sb-{suffix}"
    agent_id = f"sb-{suffix}"
    task_id = str(uuid4())
    outbox_id = str(uuid4())
    now = datetime.now(timezone.utc)

    identity = AgentIdentity(agent_id=agent_id, tenant_id=tenant_id, issuer="agentops-client", subject_type="service", permissions=frozenset({"kubernetes:read", "tools:execute"}))

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        session.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'QUEUED','{}'::jsonb,:now,:now)"), {"id": task_id, "t": tenant_id, "a": agent_id, "now": now})
        session.execute(sa.text("INSERT INTO public.approval_outbox (outbox_id, approval_id, tenant_id, execution_id, task_id, agent_id, tool_name, tool_version, risk_tier, status, payload_snapshot, tool_class, created_at, updated_at) VALUES (:o,:ap,:t,:e,:task,:a,:tool,'1.0.0','LOW','pending_claim','{\"parameters\":{\"service\":\"payment-api\"}}'::jsonb,'class_c',:now,:now)"), {"o": outbox_id, "ap": str(uuid4()), "t": tenant_id, "e": uuid4().hex, "task": task_id, "a": agent_id, "tool": TOOL, "now": now})

    worker = SandboxedSubprocessWorker(session_factory=runtime_factory, identity=identity, dispatch_id="sb-1", tool_class="class_c", timeout_seconds=60.0, project_root=str(Path(__file__).resolve().parents[2]))
    res = worker.process_one()
    assert res is not None and res["status"] == "dispatched_complete", res
    assert res["output"]["sandboxed"] is True
    assert res["sandbox_profile"] == "PROFILE_A"
    assert isinstance(res["containment_supported"], bool)

    with tenant_session(tenant_id, session_factory=runtime_factory) as session:
        assert session.execute(sa.text("SELECT status FROM public.approval_outbox WHERE outbox_id=:o"), {"o": outbox_id}).scalar_one() == "dispatched_complete"
        assert session.execute(sa.text("SELECT task_execution_state FROM public.tasks WHERE id=:t"), {"t": task_id}).scalar_one() == "COMPLETED"
        assert session.execute(sa.text("SELECT count(*) FROM public.task_checkpoints WHERE task_id=:t"), {"t": task_id}).scalar_one() >= 1
        ev = session.execute(sa.text("SELECT event_type FROM public.audit_events WHERE execution_id=:e AND tenant_id=:t"), {"e": res["execution_id"], "t": tenant_id}).all()
        assert any(e[0] == "execution_succeeded" for e in ev)

    # idle
    assert worker.process_one() is None

    try:
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(sa.text("DELETE FROM public.task_checkpoints WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.approval_outbox WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.tasks WHERE tenant_id=:t"), {"t": tenant_id})
    except Exception:
        pass

"""Slice A+ LIVE: FencingClaimEngine + FencingTaskWorker + zombie guard on real PostgreSQL."""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa

from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.fencing import FencingClaimEngine
from app.db.session import admin_session, create_admin_session_factory, create_session_factory, set_tenant_context, tenant_session
from app.orchestration.fencing_worker import FencingTaskWorker


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


def test_live_fencing_claim_and_zombie_guard_and_worker():
    runtime_engine = create_runtime_engine()
    if not _db_available(runtime_engine):
        pytest.skip("Live PostgreSQL not reachable.")
    runtime_factory = create_session_factory(runtime_engine)
    migrator_factory = create_admin_session_factory(create_migrator_engine())

    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-fence-{suffix}"
    agent_id = f"fence-{suffix}"
    task_id = str(uuid4())

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        session.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'QUEUED','{}'::jsonb,now(),now())"), {"id": task_id, "t": tenant_id, "a": agent_id})

    # atomic fencing claim
    with tenant_session(tenant_id, session_factory=runtime_factory) as session:
        claimed = FencingClaimEngine(session).claim_next_queued_task(tenant_id=tenant_id, worker_id="w-1", lease_duration_seconds=30)
    assert claimed is not None
    assert claimed["fencing_token"] == 1
    assert str(claimed["task_id"]) == task_id
    assert claimed["leased_to_worker"] == "w-1"

    # task now RUNNING; validate lease holder
    with tenant_session(tenant_id, session_factory=runtime_factory) as session:
        assert FencingClaimEngine(session).validate_fencing_token(task_id=claimed["task_id"], expected_token=1, worker_id="w-1") is True
        # zombie: wrong token / wrong worker rejected
        assert FencingClaimEngine(session).validate_fencing_token(task_id=claimed["task_id"], expected_token=999, worker_id="w-1") is False
        assert FencingClaimEngine(session).validate_fencing_token(task_id=claimed["task_id"], expected_token=1, worker_id="w-2") is False
        st = session.execute(sa.text("SELECT task_execution_state FROM public.tasks WHERE id=:t"), {"t": task_id}).scalar_one()
        assert st == "RUNNING"

    try:
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(sa.text("DELETE FROM public.task_checkpoints WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.task_fencing_tokens WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.tasks WHERE tenant_id=:t"), {"t": tenant_id})
    except Exception:
        pass


def test_live_fencing_task_worker_process_one():
    runtime_engine = create_runtime_engine()
    if not _db_available(runtime_engine):
        pytest.skip("Live PostgreSQL not reachable.")
    runtime_factory = create_session_factory(runtime_engine)
    migrator_factory = create_admin_session_factory(create_migrator_engine())

    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-fw-{suffix}"
    agent_id = f"fw-{suffix}"
    task_id = str(uuid4())

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        session.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'QUEUED','{}'::jsonb,now(),now())"), {"id": task_id, "t": tenant_id, "a": agent_id})

    worker = FencingTaskWorker(session_factory=runtime_factory, tenant_id=tenant_id, agent_id=agent_id, worker_id="fw-1", lease_seconds=30)
    res = worker.process_one()
    assert res is not None and res["status"] == "COMPLETED" and res["fencing_token"] == 1
    # idle
    assert worker.process_one() is None

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        st = session.execute(sa.text("SELECT task_execution_state FROM public.tasks WHERE id=:t"), {"t": task_id}).scalar_one()
        assert st == "COMPLETED"
        assert session.execute(sa.text("SELECT count(*) FROM public.task_checkpoints WHERE task_id=:t"), {"t": task_id}).scalar_one() >= 1

    try:
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(sa.text("DELETE FROM public.task_checkpoints WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.task_fencing_tokens WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.tasks WHERE tenant_id=:t"), {"t": tenant_id})
    except Exception:
        pass

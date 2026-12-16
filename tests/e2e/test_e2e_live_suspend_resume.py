"""
Slice A++ LIVE full chain: suspension -> approval -> resume (high-risk tool).

suspend_with_checkpoint -> AWAITING_APPROVAL + checkpoint + NOTIFY
-> Ed25519 CryptographicApprovalGrant verify (agentops_client)
-> app VerifiedApprovalGrant
-> release approval_outbox -> atomic re-claim
-> TaskWorker executes registered CRITICAL tool through real ToolExecutor
-> COMPLETED + dispatched_complete + execution_succeeded + execution_completed
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from pydantic import BaseModel, Field

from agentops_client import generate_ed25519_keypair, sign_approval_grant, verify_approval_grant
from agentops_client.approvals import compute_tool_arguments_digest
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import admin_session, create_admin_session_factory, create_session_factory, set_tenant_context, tenant_session
from app.orchestration.worker import TaskWorker
from app.security.authorization import AuthorizationPolicy, VerifiedApprovalGrant
from app.security.identity import AgentIdentity
from app.tools.audit import InMemoryAuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

TOOL = "kubernetes.rollback_deployment"
TOOL_VERSION = "1.0.0"
ROLLBACK_ARGS = {"service": "payment-api", "revision": 12}


class _RollbackArgs(BaseModel):
    service: str = Field(min_length=1)
    revision: int = Field(ge=1)


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


def test_live_suspension_approval_resume_high_risk():
    runtime_engine = create_runtime_engine()
    if not _db_available(runtime_engine):
        pytest.skip("Live PostgreSQL not reachable.")
    runtime_factory = create_session_factory(runtime_engine)
    migrator_factory = create_admin_session_factory(create_migrator_engine())

    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-sr-{suffix}"
    agent_id = f"sr-{suffix}"
    task_id = str(uuid4())
    execution_id = uuid4().hex
    outbox_id = str(uuid4())
    approval_id = str(uuid4())
    op = generate_ed25519_keypair()
    rolled: list[dict] = []

    identity = AgentIdentity(agent_id=agent_id, tenant_id=tenant_id, issuer="agentops-client", subject_type="service", permissions=frozenset({"kubernetes:rollback", "tools:execute"}))
    registry = ToolRegistry()
    registry.register(
        ToolContract(name=TOOL, version=TOOL_VERSION, description="Roll back a deployment (high-risk mutating).", args_schema=_RollbackArgs, risk_level=ToolRiskLevel.CRITICAL, required_permissions=frozenset({"kubernetes:rollback"}), requires_approval=True, idempotent=False),
        handler=lambda a: (rolled.append({"service": a.service, "revision": a.revision}) or {"service": a.service, "revision": a.revision, "status": "rolled_back"}),
    )
    executor = ToolExecutor(registry=registry, authorization_policy=AuthorizationPolicy(), audit_sink=InMemoryAuditSink())
    worker = TaskWorker(executor=executor, session_factory=runtime_factory, identity=identity, dispatch_id="sr-1", tool_class="class_c")

    digest = compute_tool_arguments_digest(ROLLBACK_ARGS)
    now = datetime.now(timezone.utc)
    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        session.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'RUNNING','{}'::jsonb,:now,:now)"), {"id": task_id, "t": tenant_id, "a": agent_id, "now": now})
        session.execute(sa.text("INSERT INTO public.approval_outbox (outbox_id, approval_id, tenant_id, execution_id, task_id, agent_id, tool_name, tool_version, risk_tier, tool_arguments_digest, status, payload_snapshot, tool_class, created_at, updated_at) VALUES (:o,:ap,:t,:e,:task,:a,:tool,:ver,'CRITICAL',:dig,'claimed','{}'::jsonb,'class_c',:now,:now)"), {"o": outbox_id, "ap": approval_id, "t": tenant_id, "e": execution_id, "task": task_id, "a": agent_id, "tool": TOOL, "ver": TOOL_VERSION, "dig": digest, "now": now})

    # 1. SUSPEND
    worker.suspend_with_checkpoint(tenant_id=tenant_id, task_id=task_id, snapshot={"stage": "suspended", "pending_tool_call": ROLLBACK_ARGS, "turn": 2})
    with tenant_session(tenant_id, session_factory=runtime_factory) as session:
        assert session.execute(sa.text("SELECT task_execution_state FROM public.tasks WHERE id=:t"), {"t": task_id}).scalar_one() == "AWAITING_APPROVAL"
        assert session.execute(sa.text("SELECT count(*) FROM public.task_checkpoints WHERE task_id=:t"), {"t": task_id}).scalar_one() >= 1
        session.execute(sa.text("UPDATE public.approval_outbox SET status='pending_claim', claimed_by=NULL, claim_lease_expires_at=NULL WHERE outbox_id=:o"), {"o": outbox_id})

    # checkpoint restored
    cps = worker.load_checkpoints(tenant_id=tenant_id, task_id=task_id)
    assert cps and cps[-1]["snapshot_state"]["pending_tool_call"] == ROLLBACK_ARGS

    # 2. OPERATOR signs approval slip; verify (agentops_client)
    grant = sign_approval_grant(op.private_key_pem, kid="op", approval_id=approval_id, tenant_id=tenant_id, execution_id=execution_id, task_id=task_id, agent_id=agent_id, tool_name=TOOL, tool_version=TOOL_VERSION, risk_tier="CRITICAL", tool_arguments=ROLLBACK_ARGS, approved_by="operator", expires_in_seconds=300)
    payload = verify_approval_grant(grant, operator_public_key_pem=op.public_key_pem, expected_tenant_id=tenant_id, expected_execution_id=execution_id, expected_task_id=task_id, expected_agent_id=agent_id, expected_tool_name=TOOL, expected_tool_version=TOOL_VERSION, expected_risk_tier="CRITICAL", expected_tool_arguments_digest=digest)
    assert payload.tool_arguments_digest == digest

    # 3. app VerifiedApprovalGrant for real ToolExecutor
    app_grant = VerifiedApprovalGrant(
        approval_id=approval_id, tenant_id=tenant_id, agent_id=agent_id, tool_name=TOOL, tool_version=TOOL_VERSION, execution_id=execution_id, approved_by="operator", expires_at=datetime.fromtimestamp(payload.expires_at_epoch, tz=timezone.utc)
    )

    # 4. RESUME: atomic re-claim + execute + complete
    res = worker.process_one(approval=app_grant)
    assert res is not None and res["status"] == "dispatched_complete", res
    assert rolled and rolled[-1]["revision"] == 12

    with tenant_session(tenant_id, session_factory=runtime_factory) as session:
        assert session.execute(sa.text("SELECT task_execution_state FROM public.tasks WHERE id=:t"), {"t": task_id}).scalar_one() == "COMPLETED"
        assert session.execute(sa.text("SELECT status FROM public.approval_outbox WHERE outbox_id=:o"), {"o": outbox_id}).scalar_one() == "dispatched_complete"
        ev = session.execute(sa.text("SELECT event_type FROM public.audit_events WHERE execution_id=:e AND tenant_id=:t"), {"e": execution_id, "t": tenant_id}).all()
        assert any(e[0] == "execution_succeeded" for e in ev)

    from app.observability.events import EVENT_BUS

    assert any(m["event"] == "execution_completed" for m in EVENT_BUS.history(task_id))

    try:
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(sa.text("DELETE FROM public.task_checkpoints WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.approval_outbox WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.tasks WHERE tenant_id=:t"), {"t": tenant_id})
    except Exception:
        pass

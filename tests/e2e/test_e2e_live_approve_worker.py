"""
APPROVE LIVE: production POST /approve constructs app VerifiedApprovalGrant
for the worker; TaskWorker auto-picks it up + real ToolExecutor runs high-risk.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from agentops_client import generate_ed25519_keypair, issue_agent_jwt, sign_approval_grant
from agentops_client.approvals import compute_tool_arguments_digest
from app import security
from app.db.agent_repository import AgentRepository
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import admin_session, create_admin_session_factory, create_session_factory, set_tenant_context, tenant_session
from app.main import app
from app.orchestration.worker import TaskWorker
from app.security.approval_store import APPROVAL_GRANT_STORE
from app.security.authorization import AuthorizationPolicy
from app.security.identity import AgentIdentity
from app.tools.audit import InMemoryAuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolRegistry

TOOL = "kubernetes.rollback_deployment"
TOOL_VERSION = "1.0.0"
ROLLBACK_ARGS = {"service": "payment-api", "revision": 12}
ISS = "agentops-client"
AUD = "agentops-runtime"


class _Rollback(BaseModel):
    service: str = Field(min_length=1)
    revision: int = Field(ge=1)


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


def test_live_approve_constructs_grant_worker_executes(monkeypatch):
    runtime_engine = create_runtime_engine()
    if not _db_available(runtime_engine):
        pytest.skip("Live PostgreSQL not reachable.")
    runtime_factory = create_session_factory(runtime_engine)
    migrator_factory = create_admin_session_factory(create_migrator_engine())

    monkeypatch.setenv("AGENTOPS_TRUSTED_ISSUER", ISS)
    monkeypatch.setenv("AGENTOPS_AUDIENCE", AUD)
    security.dependencies._default_jwt_verifier = None
    security.dependencies._default_identity_resolver = None
    import app.db.session as db_session
    db_session._default_session_factory = runtime_factory

    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-ap-{suffix}"
    worker_agent = f"w-{suffix}"
    sre = f"sre-{suffix}"
    op_agent = f"op-{suffix}"
    sre_kid = f"kid-sre-{suffix}"
    op_kid = f"kid-op-{suffix}"
    sre_kp = generate_ed25519_keypair()
    op_kp = generate_ed25519_keypair()
    now = datetime.now(timezone.utc)
    task_id = str(uuid4())
    execution_id = uuid4().hex
    outbox_id = str(uuid4())
    approval_id = str(uuid4())
    digest = compute_tool_arguments_digest(ROLLBACK_ARGS)

    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        r = AgentRepository(session)
        for agent, kid, kp, perms in [
            (sre, sre_kid, sre_kp, ["approvals:submit", "tasks:status"]),
            (worker_agent, f"kid-w-{suffix}", generate_ed25519_keypair(), ["kubernetes:rollback", "tools:execute"]),
            (op_agent, op_kid, op_kp, ["approvals:submit"]),
        ]:
            r.register_agent(tenant_id=tenant_id, agent_id=agent, issuer=ISS, display_name=agent, baseline_permissions=perms, subject_type="service")
            r.register_credential(tenant_id=tenant_id, agent_id=agent, issuer=ISS, kid=kid, algorithm="EdDSA", public_key_pem=kp.public_key_pem, expires_at=now + timedelta(days=1), not_before=now - timedelta(minutes=1), status="active")
        session.execute(sa.text("INSERT INTO public.tasks (id, tenant_id, agent_id, task_execution_state, prompt_payload, created_at, updated_at) VALUES (:id,:t,:a,'RUNNING','{}'::jsonb,:now,:now)"), {"id": task_id, "t": tenant_id, "a": worker_agent, "now": now})
        session.execute(
            sa.text("INSERT INTO public.approval_outbox (outbox_id, approval_id, tenant_id, execution_id, task_id, agent_id, tool_name, tool_version, risk_tier, tool_arguments_digest, status, payload_snapshot, tool_class, created_at, updated_at) VALUES (:o,:ap,:t,:e,:task,:a,:tool,:ver,'CRITICAL',:dig,'pending_claim','{}'::jsonb,'class_c',:now,:now)"),
            {"o": outbox_id, "ap": approval_id, "t": tenant_id, "e": execution_id, "task": task_id, "a": worker_agent, "tool": TOOL, "ver": TOOL_VERSION, "dig": digest, "now": now},
        )

    rolled: list[dict] = []
    registry = ToolRegistry()
    registry.register(ToolContract(name=TOOL, version=TOOL_VERSION, description="Roll back a deployment (high-risk).", args_schema=_Rollback, risk_level=ToolRiskLevel.CRITICAL, required_permissions=frozenset({"kubernetes:rollback"}), requires_approval=True, idempotent=False), handler=lambda a: (rolled.append({"s": a.service, "r": a.revision}) or {"service": a.service, "revision": a.revision, "status": "rolled_back"}))
    executor = ToolExecutor(registry=registry, authorization_policy=AuthorizationPolicy(), audit_sink=InMemoryAuditSink())
    worker_identity = AgentIdentity(agent_id=worker_agent, tenant_id=tenant_id, issuer=ISS, subject_type="service", permissions=frozenset({"kubernetes:rollback", "tools:execute"}))
    worker = TaskWorker(executor=executor, session_factory=runtime_factory, identity=worker_identity, dispatch_id="w-1", tool_class="class_c")

    # pending call comes from checkpoint (no args in outbox)
    worker.suspend_with_checkpoint(tenant_id=tenant_id, task_id=task_id, snapshot={"pending_tool_call": ROLLBACK_ARGS})

    grant = sign_approval_grant(op_kp.private_key_pem, kid=op_kid, approval_id=approval_id, tenant_id=tenant_id, execution_id=execution_id, task_id=task_id, agent_id=worker_agent, tool_name=TOOL, tool_version=TOOL_VERSION, risk_tier="CRITICAL", tool_arguments=ROLLBACK_ARGS, approved_by=op_agent, expires_in_seconds=300)
    sre_tok = issue_agent_jwt(sre_kp.private_key_pem, kid=sre_kid, tenant_id=tenant_id, agent_id=sre, issuer=ISS, audience=AUD, expires_in_seconds=600)

    # worker suspension released tasks to AWAITING_APPROVAL + checkpoint; reset outbox pending
    with admin_session(migrator_factory) as session:
        set_tenant_context(session, tenant_id)
        session.execute(sa.text("UPDATE public.approval_outbox SET status='pending_claim' WHERE outbox_id=:o"), {"o": outbox_id})

    with TestClient(app) as client:
        a = client.post(f"/api/v1/tasks/{task_id}/approve", json=grant.to_dict(), headers={"Authorization": f"Bearer {sre_tok}"})
        assert a.status_code == 200, a.text

    # app-level VerifiedApprovalGrant constructed + handed off
    stored = APPROVAL_GRANT_STORE.get(approval_id)
    assert stored is not None and stored.execution_id == execution_id and stored.tool_name == TOOL

    # worker auto-picks it up; real ToolExecutor authorizes + runs CRITICAL
    res = worker.process_one()
    assert res is not None and res["status"] == "dispatched_complete", res
    assert rolled and rolled[-1]["r"] == 12

    with tenant_session(tenant_id, session_factory=runtime_factory) as session:
        assert session.execute(sa.text("SELECT task_execution_state FROM public.tasks WHERE id=:t"), {"t": task_id}).scalar_one() == "COMPLETED"

    try:
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(sa.text("DELETE FROM public.task_checkpoints WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.approval_outbox WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.tasks WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.agent_credentials WHERE tenant_id=:t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.agents WHERE tenant_id=:t"), {"t": tenant_id})
    except Exception:
        pass

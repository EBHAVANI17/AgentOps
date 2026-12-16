"""
LIVE production gateway E2E on real PostgreSQL (no mocks, no shims).

Requires Docker `agentops-postgres`, applied migrations incl. additive
`e2e5001` (public.approval_outbox + claim_approval_for_dispatch). Skipped if
DB unreachable. Uses the REAL app.main app + REAL PersistentKeyManager +
IdentityResolver + get_default_session_factory + my production task routes.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from agentops_client import generate_ed25519_keypair, issue_agent_jwt, sign_approval_grant
from agentops_client.approvals import compute_tool_arguments_digest

from app import security
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import admin_session, create_admin_session_factory, tenant_session
from app.main import app

from app.db.agent_repository import AgentRepository

ISSUER = "agentops-client"
AUDIENCE = "agentops-runtime"
TOOL = "kubernetes.rollback_deployment"
TOOL_VERSION = "1.0.0"
ROLLBACK_ARGS = {"service": "payment-api", "revision": 12}


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def runtime_engine():
    e = create_runtime_engine()
    if not _db_available(e):
        pytest.skip("Live PostgreSQL not reachable; skipping live gateway E2E.")
    return e


@pytest.fixture(scope="module")
def migrator_factory(runtime_engine):
    return create_admin_session_factory(create_migrator_engine())


@pytest.fixture(autouse=True)
def reset_app_env(monkeypatch, runtime_engine):
    monkeypatch.setenv("AGENTOPS_TRUSTED_ISSUER", ISSUER)
    monkeypatch.setenv("AGENTOPS_AUDIENCE", AUDIENCE)
    # reset cached singletons
    security.dependencies._default_jwt_verifier = None
    security.dependencies._default_identity_resolver = None
    import app.db.session as db_session

    db_session._default_session_factory = None
    yield


def _seed_agent(migrator_factory, tenant_id, agent_id, kid, kp, perms):
    now = datetime.now(timezone.utc)
    with admin_session(migrator_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(tenant_id=tenant_id, agent_id=agent_id, issuer=ISSUER, display_name=agent_id, baseline_permissions=perms, subject_type="service")
        repo.register_credential(tenant_id=tenant_id, agent_id=agent_id, issuer=ISSUER, kid=kid, algorithm="EdDSA", public_key_pem=kp.public_key_pem, expires_at=now + timedelta(days=1), not_before=now - timedelta(minutes=1), status="active")


def _token(seed_kp, kid, tenant_id, agent_id):
    return issue_agent_jwt(seed_kp.private_key_pem, kid=kid, tenant_id=tenant_id, agent_id=agent_id, issuer=ISSUER, audience=AUDIENCE, expires_in_seconds=600)


def test_live_production_gateway_dispatch_approve(runtime_engine, migrator_factory):
    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-gw-{suffix}"
    worker_agent = f"worker-{suffix}"
    sre_agent = f"sre-{suffix}"
    operator_agent = f"operator-{suffix}"
    sre_kid = f"kid-sre-{suffix}"
    op_kid = f"kid-op-{suffix}"
    sre_kp = generate_ed25519_keypair()
    op_kp = generate_ed25519_keypair()

    _seed_agent(migrator_factory, tenant_id, worker_agent, f"kid-worker-{suffix}", generate_ed25519_keypair(), ["tasks:status"])
    _seed_agent(migrator_factory, tenant_id, sre_agent, sre_kid, sre_kp, ["tasks:dispatch", "tasks:status", "approvals:submit"])
    _seed_agent(migrator_factory, tenant_id, operator_agent, op_kid, op_kp, ["approvals:submit"])

    from app.db.session import create_session_factory

    runtime_factory = create_session_factory(runtime_engine)

    with TestClient(app) as client:
        token = _token(sre_kp, sre_kid, tenant_id, sre_agent)
        hdr = {"Authorization": f"Bearer {token}"}

        # --- dispatch ---
        r = client.post(
            "/api/v1/tasks/dispatch",
            json={"prompt": "remediate payment-api", "agent_id": worker_agent, "parameters": {"service": "payment-api"}},
            headers=hdr,
        )
        assert r.status_code == 202, r.text
        task_id = r.json()["task_id"]
        execution_id = r.json()["execution_id"]

        # durable outbox row in live PostgreSQL + RLS
        with tenant_session(tenant_id, session_factory=runtime_factory) as session:
            row = session.execute(sa.text("SELECT * FROM public.approval_outbox WHERE task_id = :t"), {"t": task_id}).mappings().one()
            assert row["tenant_id"] == tenant_id
            assert row["status"] == "pending_claim"
            assert row["agent_id"] == worker_agent
            # atomic claim via real procedure
            claimed = session.execute(sa.text("SELECT * FROM public.claim_approval_for_dispatch(:d, 60, 'class_c')"), {"d": "disp-01"}).mappings().one()
            assert claimed["status"] == "claimed"
            assert claimed["assignment_generation"] == 1
            # audit execution_requested in same DB
            ev = session.execute(sa.text("SELECT event_type FROM public.audit_events WHERE execution_id = :e AND tenant_id = :t"), {"e": execution_id, "t": tenant_id}).all()
            assert any(e[0] == "execution_requested" for e in ev)

        # SSE replay buffer
        from app.observability.events import EVENT_BUS

        assert any(m["event"] == "task_accepted" for m in EVENT_BUS.history(task_id))

        # --- task status ---
        s = client.get(f"/api/v1/tasks/{task_id}", headers=hdr)
        assert s.status_code == 200, s.text
        assert s.json()["task_id"] == task_id

        # --- approval: build suspended high-risk row ---
        from app.db.session import set_tenant_context

        digest = compute_tool_arguments_digest(ROLLBACK_ARGS)
        approval_id = row["approval_id"]
        with admin_session(migrator_factory) as session:
            set_tenant_context(session, tenant_id)
            session.execute(
                sa.text(
                    "UPDATE public.approval_outbox SET status='pending_claim', claimed_by=NULL, claim_lease_expires_at=NULL, "
                    "tool_name=:tool, tool_version=:ver, risk_tier='CRITICAL', tool_arguments_digest=:dig, agent_id=:agent WHERE task_id=:t"
                ),
                {"tool": TOOL, "ver": TOOL_VERSION, "dig": digest, "agent": worker_agent, "t": task_id},
            )

        grant = sign_approval_grant(
            op_kp.private_key_pem,
            kid=op_kid,
            approval_id=str(approval_id),
            tenant_id=tenant_id,
            execution_id=execution_id,
            task_id=task_id,
            agent_id=worker_agent,
            tool_name=TOOL,
            tool_version=TOOL_VERSION,
            risk_tier="CRITICAL",
            tool_arguments=ROLLBACK_ARGS,
            approved_by=operator_agent,
            expires_in_seconds=300,
        )

        a = client.post(f"/api/v1/tasks/{task_id}/approve", json=grant.to_dict(), headers=hdr)
        assert a.status_code == 200, a.text
        assert a.json()["status"] == "approval_staged"

        # re-claimable for worker after approval
        with tenant_session(tenant_id, session_factory=runtime_factory) as session:
            reclaimed = session.execute(sa.text("SELECT * FROM public.claim_approval_for_dispatch(:d, 60, 'class_c')"), {"d": "disp-01"}).mappings().one()
            assert reclaimed["task_id"] == task_id
            assert reclaimed["status"] == "claimed"
            assert reclaimed["assignment_generation"] >= 1
            assert reclaimed["tool_name"] == TOOL
            assert reclaimed["tool_arguments_digest"] == digest

    # cleanup (best-effort)
    try:
        with admin_session(migrator_factory) as session:
            session.execute(sa.text("DELETE FROM public.approval_outbox WHERE tenant_id = :t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.agent_credentials WHERE tenant_id = :t"), {"t": tenant_id})
            session.execute(sa.text("DELETE FROM public.agents WHERE tenant_id = :t"), {"t": tenant_id})
    except Exception:
        pass

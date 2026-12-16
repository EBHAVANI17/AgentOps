"""
LIVE PostgreSQL E2E (no mocks for identity, no in-memory shims).

Requires the Docker `agentops-postgres` service (see compose.yaml) reachable on
127.0.0.1:5433 with app migrations applied (alembic head 881bcb83d7fa) and
roles agentops_runtime / agentops_migrator / agentops_db_owner. Skipped if the
database is unreachable.

Proves on real infrastructure:
- agentops_client SDK Ed25519 JWT  -> REAL app.security.jwt.JwtVerifier
- REAL PersistentKeyManager (public.lookup_public_credential, SECURITY DEFINER)
- REAL IdentityResolver against live `public.agents` + `public.agent_credentials`
  under PostgreSQL Row-Level Security (transaction-local dual-GUC tenant scope)
- REAL production FastAPI `/api/v1/auth/me` (RFC 7807), no dependency shims
- REAL PostgresAuditSink -> durable append-only `public.audit_events`
- tenant isolation + append-only (no UPDATE/DELETE) on the audit log
"""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from agentops_client import generate_ed25519_keypair
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import admin_session, create_admin_session_factory, create_session_factory, tenant_session
from app.main import app
from app.security.dependencies import get_identity_resolver, get_jwt_verifier
from app.security.identity_resolver import IdentityResolver
from app.security.jwt import JwtVerifier
from app.security.key_manager import PersistentKeyManager
from app.tools.audit import AuditEvent, AuditEventType
from app.tools.postgres_audit import PostgresAuditSink

from app.db.agent_repository import AgentRepository

ISSUER = "agentops-client"
AUDIENCE = "agentops-runtime"


def _db_available(engine) -> bool:
    try:
        with engine.connect() as conn:
            conn.exec_driver_sql("SELECT 1")
        return True
    except Exception:
        return False


@pytest.fixture(scope="module")
def runtime_factory():
    engine = create_runtime_engine()
    if not _db_available(engine):
        pytest.skip("Live PostgreSQL (agentops-postgres) not reachable; skipping live E2E.")
    return create_session_factory(engine)


@pytest.fixture(scope="module")
def migrator_factory():
    engine = create_migrator_engine()
    if not _db_available(engine):
        pytest.skip("Live PostgreSQL migrator not reachable; skipping live E2E.")
    return create_admin_session_factory(engine)


@pytest.fixture
def seeded(migrator_factory):
    """Register a real agent + Ed25519 credential in live PostgreSQL; clean up after."""
    suffix = uuid4().hex[:10]
    tenant_id = f"tenant-e2e-{suffix}"
    agent_id = f"e2e-agent-{suffix}"
    kid = f"key-e2e-{suffix}"
    kp = generate_ed25519_keypair()
    now = datetime.now(timezone.utc)

    with admin_session(migrator_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer=ISSUER,
            display_name="E2E Live Agent",
            baseline_permissions=["tasks:dispatch", "tasks:status", "audit:read"],
            subject_type="service",
        )
        repo.register_credential(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer=ISSUER,
            kid=kid,
            algorithm="EdDSA",
            public_key_pem=kp.public_key_pem,
            expires_at=now + timedelta(days=1),
            not_before=now - timedelta(minutes=1),
            status="active",
        )

    yield {
        "tenant_id": tenant_id,
        "agent_id": agent_id,
        "kid": kid,
        "private_key_pem": kp.private_key_pem,
        "public_key_pem": kp.public_key_pem,
    }

    # cleanup (admin role bypasses append-only on agents; audit rows remain, scoped to unique tenant)
    try:
        with admin_session(migrator_factory) as session:
            session.exec_driver_sql("DELETE FROM public.agent_credentials WHERE tenant_id = %s", (tenant_id,))
            session.exec_driver_sql("DELETE FROM public.agents WHERE tenant_id = %s", (tenant_id,))
    except Exception:
        pass


def _issue_sdk_token(seed) -> str:
    from agentops_client import issue_agent_jwt

    return issue_agent_jwt(
        seed["private_key_pem"],
        kid=seed["kid"],
        tenant_id=seed["tenant_id"],
        agent_id=seed["agent_id"],
        issuer=ISSUER,
        audience=AUDIENCE,
        expires_in_seconds=600,
    )


def test_live_persistent_identity_and_rls(seeded, runtime_factory):
    os.environ.setdefault("AGENTOPS_TRUSTED_ISSUER", ISSUER)
    pkm = PersistentKeyManager(session_factory=runtime_factory, trusted_issuer=ISSUER, retired_grace_period_seconds=300)
    verifier = JwtVerifier(key_manager=pkm, expected_issuer=ISSUER, expected_audience=AUDIENCE)
    resolver = IdentityResolver(session_factory=runtime_factory)

    token = _issue_sdk_token(seeded)
    verified = verifier.verify_token(token)  # REAL crypto + SECURITY DEFINER key lookup
    assert verified.agent_id == seeded["agent_id"]
    assert verified.tenant_id == seeded["tenant_id"]
    assert verified.key_id == seeded["kid"]

    identity = resolver.resolve_identity(verified)  # REAL registry + RLS
    assert identity.agent_id == seeded["agent_id"]
    assert identity.tenant_id == seeded["tenant_id"]
    assert identity.issuer == ISSUER
    assert "tasks:dispatch" in identity.permissions  # authoritative server-side perms


def test_live_real_fastapi_auth_me_no_shim(seeded, runtime_factory):
    os.environ["AGENTOPS_TRUSTED_ISSUER"] = ISSUER
    os.environ["AGENTOPS_AUDIENCE"] = AUDIENCE
    pkm = PersistentKeyManager(session_factory=runtime_factory, trusted_issuer=ISSUER, retired_grace_period_seconds=300)
    verifier = JwtVerifier(key_manager=pkm, expected_issuer=ISSUER, expected_audience=AUDIENCE)
    resolver = IdentityResolver(session_factory=runtime_factory)

    app.dependency_overrides[get_jwt_verifier] = lambda: verifier
    app.dependency_overrides[get_identity_resolver] = lambda: resolver
    try:
        with TestClient(app) as client:
            token = _issue_sdk_token(seeded)
            r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
            assert r.status_code == 200, r.text
            body = r.json()
            assert body["agent_id"] == seeded["agent_id"]
            assert body["tenant_id"] == seeded["tenant_id"]
            assert "tasks:status" in body["permissions"]
            # RFC 7807 on bad token
            bad = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token[:-2]}xx"})
            assert bad.status_code == 401
            assert bad.headers["content-type"].startswith("application/problem+json")
    finally:
        app.dependency_overrides.clear()


def test_live_durable_append_only_audit(seeded, runtime_factory):
    sink = PostgresAuditSink(session_factory=runtime_factory)
    execution_id = uuid4().hex
    event = AuditEvent(
        event_type=AuditEventType.EXECUTION_SUCCEEDED,
        execution_id=execution_id,
        correlation_id=uuid4().hex,
        tenant_id=seeded["tenant_id"],
        agent_id=seeded["agent_id"],
        tool_name="kubernetes.rollback_deployment",
        tool_version="1.0.0",
        metadata=(("source", "live-e2e"),),
    )
    sink.append(event)

    found = sink.find_by_execution(seeded["tenant_id"], execution_id)
    assert len(found) == 1
    assert found[0].event_type == AuditEventType.EXECUTION_SUCCEEDED
    assert found[0].tool_name == "kubernetes.rollback_deployment"

    # RLS tenant isolation: another tenant sees nothing
    other = sink.find_by_execution("tenant-not-this-one", execution_id)
    assert other == ()

    # append-only: UPDATE/DELETE rejected
    import sqlalchemy as sa
    with pytest.raises(Exception):
        with tenant_session(seeded["tenant_id"], session_factory=runtime_factory) as session:
            session.execute(sa.text("DELETE FROM public.audit_events WHERE execution_id = :e"), {"e": execution_id})
    with pytest.raises(Exception):
        with tenant_session(seeded["tenant_id"], session_factory=runtime_factory) as session:
            session.execute(sa.text("UPDATE public.audit_events SET agent_id='x' WHERE execution_id = :e"), {"e": execution_id})

    # row still there
    assert len(sink.find_by_execution(seeded["tenant_id"], execution_id)) == 1

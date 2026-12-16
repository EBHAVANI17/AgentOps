
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from app.db.agent_repository import AgentRepository
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import (
    admin_session,
    create_admin_session_factory,
    create_session_factory,
)
from app.security.jwt import (
    ExpiredSigningKey,
    InvalidAgentIdentity,
    JwtVerifier,
    RevokedSigningKey,
    UnknownSigningKey,
    encode_agent_jwt,
)
from app.security.key_manager import PersistentKeyManager, serialize_public_key_to_pem


@pytest.fixture
def admin_factory():
    engine = create_migrator_engine()
    factory = create_admin_session_factory(engine)
    yield factory
    engine.dispose()


@pytest.fixture
def runtime_factory():
    engine = create_runtime_engine()
    factory = create_session_factory(engine)
    yield factory
    engine.dispose()


@pytest.fixture
def ed_pair():
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_pem = serialize_public_key_to_pem(priv.public_key())
    return priv, pub_pem


def test_persistent_key_manager_verification_flow(admin_factory, runtime_factory, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-pkm-{uuid4()}"
    agent_id = f"agent-pkm-{uuid4()}"
    kid = f"kid-pkm-{uuid4()}"
    now = datetime.now(timezone.utc)

    # Admin registers agent and credential in PostgreSQL
    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="PKM Test Agent",
            baseline_permissions=["tools:execute"],
        )
        repo.register_credential(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            kid=kid,
            algorithm="EdDSA",
            public_key_pem=pem,
            expires_at=now + timedelta(days=30),
        )

    # Runtime PersistentKeyManager
    pkm = PersistentKeyManager(
        session_factory=runtime_factory,
        trusted_issuer="agentops-auth",
        retired_grace_period_seconds=300,
    )
    verifier = JwtVerifier(
        key_manager=pkm,
        expected_issuer="agentops-auth",
        expected_audience="agentops-runtime",
    )

    # Sign token
    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    verified = verifier.verify_token(token)
    assert verified.agent_id == agent_id
    assert verified.tenant_id == tenant_id
    assert verified.key_id == kid


def test_persistent_key_manager_unknown_kid(runtime_factory, ed_pair):
    priv, _ = ed_pair
    pkm = PersistentKeyManager(
        session_factory=runtime_factory,
        trusted_issuer="agentops-auth",
    )
    verifier = JwtVerifier(
        key_manager=pkm,
        expected_issuer="agentops-auth",
        expected_audience="agentops-runtime",
    )

    token = encode_agent_jwt(
        priv,
        kid="unknown-database-kid",
        algorithm="EdDSA",
        tenant_id="tenant-x",
        agent_id="agent-x",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    with pytest.raises(UnknownSigningKey):
        verifier.verify_token(token)


def test_persistent_key_manager_revocation(admin_factory, runtime_factory, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-rev-{uuid4()}"
    agent_id = f"agent-rev-{uuid4()}"
    kid = f"kid-rev-{uuid4()}"
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Revoke Test Agent",
        )
        repo.register_credential(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            kid=kid,
            algorithm="EdDSA",
            public_key_pem=pem,
            expires_at=now + timedelta(days=30),
        )

    pkm = PersistentKeyManager(
        session_factory=runtime_factory,
        trusted_issuer="agentops-auth",
    )
    verifier = JwtVerifier(
        key_manager=pkm,
        expected_issuer="agentops-auth",
        expected_audience="agentops-runtime",
    )

    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
    )
    assert verifier.verify_token(token).agent_id == agent_id

    # Admin revokes key in DB
    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.revoke_credential("agentops-auth", kid)

    with pytest.raises(RevokedSigningKey):
        verifier.verify_token(token)


def test_persistent_key_manager_retired_grace_period(admin_factory, runtime_factory, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-ret-{uuid4()}"
    agent_id = f"agent-ret-{uuid4()}"
    kid = f"kid-ret-{uuid4()}"
    # Use a simulated reference time 10 minutes in the past so iat is not in the future of wall clock
    retired_time = datetime.now(timezone.utc) - timedelta(minutes=10)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Retire Test Agent",
        )
        repo.register_credential(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            kid=kid,
            algorithm="EdDSA",
            public_key_pem=pem,
            expires_at=retired_time + timedelta(days=30),
        )
        repo.retire_credential("agentops-auth", kid, now=retired_time)

    # 300 second grace period
    pkm = PersistentKeyManager(
        session_factory=runtime_factory,
        trusted_issuer="agentops-auth",
        retired_grace_period_seconds=300,
    )
    verifier = JwtVerifier(
        key_manager=pkm,
        expected_issuer="agentops-auth",
        expected_audience="agentops-runtime",
        leeway_seconds=30,
    )

    # Token issued at retired_time
    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
        expires_in_seconds=3600,
        now=retired_time,
    )

    # Accepted within grace period (at retired_time + 60s)
    verified = verifier.verify_token(token, now=retired_time + timedelta(seconds=60))
    assert verified.agent_id == agent_id

    # Rejected past grace period (at retired_time + 400s)
    with pytest.raises(ExpiredSigningKey, match="retired and verification grace period expired"):
        verifier.verify_token(token, now=retired_time + timedelta(seconds=400))

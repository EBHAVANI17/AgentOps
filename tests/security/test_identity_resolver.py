
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from cryptography.hazmat.primitives.asymmetric import ed25519

from app.db.agent_repository import AgentRepository
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import (
    admin_session,
    create_admin_session_factory,
    create_session_factory,
)
from app.security.identity import AgentIdentity
from app.security.identity_resolver import (
    AgentDecommissionedError,
    AgentNotFoundError,
    AgentSuspendedError,
    CredentialExpiredError,
    CredentialNotFoundError,
    CredentialRetiredError,
    CredentialRevokedError,
    IdentityResolver,
    IssuerMismatchError,
)
from app.security.jwt import JwtVerifier, VerifiedToken, encode_agent_jwt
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


def test_resolve_valid_identity(admin_factory, runtime_factory, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-res-{uuid4()}"
    agent_id = f"agent-res-{uuid4()}"
    kid = f"kid-res-{uuid4()}"
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Resolver Test Agent",
            baseline_permissions=["tools:execute", "read:logs"],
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

    pkm = PersistentKeyManager(runtime_factory, "agentops-auth")
    verifier = JwtVerifier(pkm, "agentops-auth", "agentops-runtime")

    # Generate token with extra claims attempting to elevate privileges
    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
        extra_claims={
            "permissions": ["admin:root", "cluster:destroy"],
            "role": "superadmin",
        },
    )

    verified_token = verifier.verify_token(token)
    resolver = IdentityResolver(session_factory=runtime_factory)
    identity = resolver.resolve_identity(verified_token)

    assert isinstance(identity, AgentIdentity)
    assert identity.agent_id == agent_id
    assert identity.tenant_id == tenant_id
    assert identity.issuer == "agentops-auth"
    assert identity.subject_type == "service"
    # Authoritative permissions from DB only:
    assert identity.permissions == frozenset({"tools:execute", "read:logs"})
    # Untrusted token claims were ignored:
    assert "admin:root" not in identity.permissions
    assert "cluster:destroy" not in identity.permissions


def test_reject_unverified_input(runtime_factory):
    resolver = IdentityResolver(session_factory=runtime_factory)
    with pytest.raises(TypeError, match="Expected VerifiedToken"):
        resolver.resolve_identity({"agent_id": "test"})


def test_reject_unknown_agent(runtime_factory, ed_pair):
    _, pem = ed_pair
    tenant_id = f"tenant-unk-{uuid4()}"
    agent_id = f"agent-unk-{uuid4()}"
    now = datetime.now(timezone.utc)

    # Synthetic VerifiedToken for an agent not present in the database
    verified = VerifiedToken(
        agent_id=agent_id,
        tenant_id=tenant_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
        key_id="some-kid",
        algorithm="EdDSA",
        jti=str(uuid4()),
        issued_at=now,
        not_before=now,
        expires_at=now + timedelta(hours=1),
    )

    resolver = IdentityResolver(session_factory=runtime_factory)
    with pytest.raises(AgentNotFoundError):
        resolver.resolve_identity(verified)


def test_reject_suspended_agent(admin_factory, runtime_factory, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-susp-{uuid4()}"
    agent_id = f"agent-susp-{uuid4()}"
    kid = f"kid-susp-{uuid4()}"
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Suspended Agent",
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
        # Suspend agent
        repo.suspend_agent(tenant_id, agent_id)

    pkm = PersistentKeyManager(runtime_factory, "agentops-auth")
    verifier = JwtVerifier(pkm, "agentops-auth", "agentops-runtime")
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

    resolver = IdentityResolver(session_factory=runtime_factory)
    with pytest.raises(AgentSuspendedError, match="currently suspended"):
        resolver.resolve_identity(verified)


def test_reject_decommissioned_agent(admin_factory, runtime_factory, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-decom-{uuid4()}"
    agent_id = f"agent-decom-{uuid4()}"
    kid = f"kid-decom-{uuid4()}"
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Decom Agent",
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
        repo.decommission_agent(tenant_id, agent_id)

    pkm = PersistentKeyManager(runtime_factory, "agentops-auth")
    verifier = JwtVerifier(pkm, "agentops-auth", "agentops-runtime")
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

    resolver = IdentityResolver(session_factory=runtime_factory)
    with pytest.raises(AgentDecommissionedError, match="permanently decommissioned"):
        resolver.resolve_identity(verified)


def test_reject_issuer_mismatch(admin_factory, runtime_factory, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-iss-{uuid4()}"
    agent_id = f"agent-iss-{uuid4()}"
    kid = f"kid-iss-{uuid4()}"
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        # Agent registered under authoritative-issuer
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="authoritative-issuer",
            display_name="Issuer Test Agent",
        )
        repo.register_credential(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="authoritative-issuer",
            kid=kid,
            algorithm="EdDSA",
            public_key_pem=pem,
            expires_at=now + timedelta(days=30),
        )

    # Token claims a different issuer
    verified = VerifiedToken(
        agent_id=agent_id,
        tenant_id=tenant_id,
        issuer="different-issuer",
        audience="agentops-runtime",
        key_id=kid,
        algorithm="EdDSA",
        jti=str(uuid4()),
        issued_at=now,
        not_before=now,
        expires_at=now + timedelta(hours=1),
    )

    resolver = IdentityResolver(session_factory=runtime_factory)
    with pytest.raises(IssuerMismatchError, match="does not match token issuer"):
        resolver.resolve_identity(verified)

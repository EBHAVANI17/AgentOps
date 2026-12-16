
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from sqlalchemy.exc import IntegrityError

from app.db.agent_repository import (
    AgentRepository,
    validate_agent_id,
    validate_permissions_list,
)
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import (
    admin_session,
    create_admin_session_factory,
    create_session_factory,
    tenant_session,
)
from app.security.key_manager import AllowedAlgorithm, serialize_public_key_to_pem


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
def ed_key():
    priv = ed25519.Ed25519PrivateKey.generate()
    return priv, serialize_public_key_to_pem(priv.public_key())


@pytest.fixture
def ec_key():
    priv = ec.generate_private_key(ec.SECP256R1())
    return priv, serialize_public_key_to_pem(priv.public_key())


# Identifier validation unit tests
def test_validate_agent_id_valid():
    assert validate_agent_id("agent-123") == "agent-123"
    assert validate_agent_id("agent.worker_01") == "agent.worker_01"


@pytest.mark.parametrize(
    "invalid_id",
    [
        "a",
        "ab",
        "  agent-1",
        "agent-1  ",
        "agent 1",
        "agent@special!",
        "x" * 129,
    ],
)
def test_validate_agent_id_invalid(invalid_id):
    with pytest.raises(ValueError):
        validate_agent_id(invalid_id)


def test_validate_permissions_list():
    assert validate_permissions_list(["tools:read", "tools:execute", "tools:read"]) == [
        "tools:read",
        "tools:execute",
    ]
    with pytest.raises(ValueError):
        validate_permissions_list([""])
    with pytest.raises(TypeError):
        validate_permissions_list([123])


# Repository operations with database
def test_register_and_get_agent(admin_factory):
    tenant_id = f"tenant-repo-{uuid4()}"
    agent_id = f"agent-{uuid4()}"

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        created = repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Incident Response Agent",
            baseline_permissions=["tools:read", "deployment:status"],
            subject_type="service",
        )
        assert created.agent_id == agent_id
        assert created.status == "active"
        assert created.baseline_permissions == ["tools:read", "deployment:status"]

        fetched = repo.get_agent(tenant_id, agent_id)
        assert fetched is not None
        assert fetched.agent_id == agent_id
        assert fetched.display_name == "Incident Response Agent"


def test_reject_duplicate_agent_in_same_tenant(admin_factory):
    tenant_id = f"tenant-dup-{uuid4()}"
    agent_id = "agent-unique"

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Agent 1",
            baseline_permissions=["tools:read"],
        )

        with pytest.raises(IntegrityError):
            repo.register_agent(
                tenant_id=tenant_id,
                agent_id=agent_id,
                issuer="agentops-auth",
                display_name="Agent 2 Duplicate",
                baseline_permissions=["tools:read"],
            )


def test_suspend_and_decommission_agent(admin_factory):
    tenant_id = f"tenant-status-{uuid4()}"
    agent_id = f"agent-{uuid4()}"

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Agent Life",
            baseline_permissions=["tools:read"],
        )

        suspended = repo.suspend_agent(tenant_id, agent_id)
        assert suspended.status == "suspended"
        assert suspended.suspended_at is not None

        decommissioned = repo.decommission_agent(tenant_id, agent_id)
        assert decommissioned.status == "decommissioned"
        assert decommissioned.decommissioned_at is not None


def test_register_and_get_credential(admin_factory, ed_key, ec_key):
    tenant_id = f"tenant-cred-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid_ed = f"kid-ed-{uuid4()}"
    kid_ec = f"kid-ec-{uuid4()}"
    _, pem_ed = ed_key
    _, pem_ec = ec_key
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name="Agent Keyed",
            baseline_permissions=["tools:read"],
        )

        # Register EdDSA key
        cred_ed = repo.register_credential(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            kid=kid_ed,
            algorithm=AllowedAlgorithm.EDDSA.value,
            public_key_pem=pem_ed,
            expires_at=now + timedelta(days=30),
        )
        assert cred_ed.kid == kid_ed
        assert cred_ed.status == "active"

        # Register ES256 key (rotation)
        cred_ec = repo.register_credential(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            kid=kid_ec,
            algorithm=AllowedAlgorithm.ES256.value,
            public_key_pem=pem_ec,
            expires_at=now + timedelta(days=60),
            rotation_group="rot-2026",
        )
        assert cred_ec.kid == kid_ec
        assert cred_ec.rotation_group == "rot-2026"

        # Fetch credentials
        by_kid = repo.get_credential_by_kid("agentops-auth", kid_ed)
        assert by_kid is not None
        assert by_kid.kid == kid_ed

        agent_creds = repo.list_agent_credentials(tenant_id, agent_id)
        assert len(agent_creds) == 2


def test_reject_duplicate_kid_under_same_issuer(admin_factory, ed_key):
    _, pem = ed_key
    kid = f"dup-kid-{uuid4()}"
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_credential(
            tenant_id="tenant-1",
            agent_id="agent-1",
            issuer="agentops-auth",
            kid=kid,
            algorithm="EdDSA",
            public_key_pem=pem,
            expires_at=now + timedelta(days=1),
        )

        with pytest.raises(IntegrityError):
            repo.register_credential(
                tenant_id="tenant-2",
                agent_id="agent-2",
                issuer="agentops-auth",
                kid=kid,
                algorithm="EdDSA",
                public_key_pem=pem,
                expires_at=now + timedelta(days=1),
            )


def test_reject_malformed_or_mismatched_public_key(admin_factory, ed_key):
    _, pem_ed = ed_key
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        # Malformed PEM
        with pytest.raises(ValueError, match="Invalid public key PEM data"):
            repo.register_credential(
                tenant_id="tenant-1",
                agent_id="agent-1",
                issuer="agentops-auth",
                kid="bad-pem",
                algorithm="EdDSA",
                public_key_pem="not-a-valid-pem-content",
                expires_at=now + timedelta(days=1),
            )

        # EdDSA key registered as ES256
        with pytest.raises(ValueError, match="Algorithm ES256 requires an EC key"):
            repo.register_credential(
                tenant_id="tenant-1",
                agent_id="agent-1",
                issuer="agentops-auth",
                kid="mismatched-key",
                algorithm="ES256",
                public_key_pem=pem_ed,
                expires_at=now + timedelta(days=1),
            )


def test_revoke_and_retire_credential(admin_factory, ed_key):
    _, pem = ed_key
    kid = f"lifecycle-kid-{uuid4()}"
    now = datetime.now(timezone.utc)

    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_credential(
            tenant_id="tenant-1",
            agent_id="agent-1",
            issuer="agentops-auth",
            kid=kid,
            algorithm="EdDSA",
            public_key_pem=pem,
            expires_at=now + timedelta(days=1),
        )

        # Retire
        retired = repo.retire_credential("agentops-auth", kid)
        assert retired.status == "retired"
        assert retired.revoked_at is not None

        # Revoke
        revoked = repo.revoke_credential("agentops-auth", kid)
        assert revoked.status == "revoked"

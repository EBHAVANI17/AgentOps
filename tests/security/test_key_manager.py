
from datetime import datetime, timedelta, timezone
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from app.security.key_manager import (
    AllowedAlgorithm,
    ExpiredSigningKey,
    KeyManager,
    KeyOwnershipMismatch,
    KeyStatus,
    PublicKeyEntry,
    RevokedSigningKey,
    UnknownSigningKey,
    load_public_key_from_pem,
    serialize_public_key_to_pem,
)


@pytest.fixture
def ed25519_keypair():
    priv = ed25519.Ed25519PrivateKey.generate()
    pub = priv.public_key()
    return priv, pub


@pytest.fixture
def es256_keypair():
    priv = ec.generate_private_key(ec.SECP256R1())
    pub = priv.public_key()
    return priv, pub


def test_register_and_get_eddsa_key(ed25519_keypair):
    _, pub = ed25519_keypair
    km = KeyManager()

    now = datetime.now(timezone.utc)
    entry = PublicKeyEntry.create(
        kid="ed-key-1",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-a",
        agent_id="agent-01",
        expires_at=now + timedelta(days=30),
    )
    km.register_key(entry)

    retrieved = km.get_key("ed-key-1")
    assert retrieved.kid == "ed-key-1"
    assert retrieved.algorithm == AllowedAlgorithm.EDDSA
    assert retrieved.issuer == "agentops-auth"
    assert retrieved.tenant_id == "tenant-a"
    assert retrieved.agent_id == "agent-01"
    assert retrieved.status == KeyStatus.ACTIVE


def test_register_and_get_es256_key(es256_keypair):
    _, pub = es256_keypair
    km = KeyManager()

    now = datetime.now(timezone.utc)
    entry = PublicKeyEntry.create(
        kid="es-key-1",
        algorithm=AllowedAlgorithm.ES256,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-b",
        agent_id="agent-02",
        expires_at=now + timedelta(days=30),
    )
    km.register_key(entry)

    retrieved = km.get_key("es-key-1")
    assert retrieved.kid == "es-key-1"
    assert retrieved.algorithm == AllowedAlgorithm.ES256


def test_register_from_pem_string(ed25519_keypair):
    _, pub = ed25519_keypair
    pem = serialize_public_key_to_pem(pub)
    km = KeyManager()

    entry = PublicKeyEntry.create(
        kid="pem-key-1",
        algorithm="EdDSA",
        public_key_material=pem,
        issuer="agentops-auth",
        tenant_id="tenant-c",
        agent_id="agent-03",
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
    )
    km.register_key(entry)

    retrieved = km.get_key("pem-key-1")
    assert retrieved.kid == "pem-key-1"


def test_reject_duplicate_kid_with_different_data(ed25519_keypair):
    _, pub = ed25519_keypair
    km = KeyManager()

    now = datetime.now(timezone.utc)
    entry1 = PublicKeyEntry.create(
        kid="dup-key",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-a",
        agent_id="agent-01",
        expires_at=now + timedelta(days=30),
    )
    entry2 = PublicKeyEntry.create(
        kid="dup-key",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-DIFFERENT",
        agent_id="agent-01",
        expires_at=now + timedelta(days=30),
    )
    km.register_key(entry1)

    with pytest.raises(ValueError, match="already registered"):
        km.register_key(entry2)


def test_unknown_key_raises_unknown_signing_key():
    km = KeyManager()
    with pytest.raises(UnknownSigningKey):
        km.get_key("non-existent-kid")


def test_revoked_key_raises_revoked_signing_key(ed25519_keypair):
    _, pub = ed25519_keypair
    km = KeyManager()

    entry = PublicKeyEntry.create(
        kid="rev-key-1",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-a",
        agent_id="agent-01",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    km.register_key(entry)

    # Valid before revocation
    assert km.verify_key_validity("rev-key-1").status == KeyStatus.ACTIVE

    # Revoke
    km.revoke_key("rev-key-1", reason="Compromised credential")

    with pytest.raises(RevokedSigningKey, match="Compromised credential"):
        km.verify_key_validity("rev-key-1")


def test_expired_key_raises_expired_signing_key(ed25519_keypair):
    _, pub = ed25519_keypair
    km = KeyManager()

    past = datetime.now(timezone.utc) - timedelta(hours=1)
    entry = PublicKeyEntry.create(
        kid="exp-key-1",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-a",
        agent_id="agent-01",
        expires_at=past,
    )
    km.register_key(entry)

    with pytest.raises(ExpiredSigningKey):
        km.verify_key_validity("exp-key-1")


def test_validate_key_ownership_matches(ed25519_keypair):
    _, pub = ed25519_keypair
    km = KeyManager()

    entry = PublicKeyEntry.create(
        kid="own-key-1",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-corp",
        agent_id="agent-finance",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    km.register_key(entry)

    # Valid matching ownership
    valid_key = km.validate_key_ownership(
        kid="own-key-1",
        expected_issuer="agentops-auth",
        expected_tenant_id="tenant-corp",
        expected_agent_id="agent-finance",
    )
    assert valid_key.kid == "own-key-1"


def test_validate_key_ownership_mismatch_tenant(ed25519_keypair):
    _, pub = ed25519_keypair
    km = KeyManager()

    entry = PublicKeyEntry.create(
        kid="own-key-2",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-corp",
        agent_id="agent-finance",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    km.register_key(entry)

    with pytest.raises(KeyOwnershipMismatch, match="tenant"):
        km.validate_key_ownership(
            kid="own-key-2",
            expected_issuer="agentops-auth",
            expected_tenant_id="tenant-ATTACKER",
            expected_agent_id="agent-finance",
        )


def test_validate_key_ownership_mismatch_agent(ed25519_keypair):
    _, pub = ed25519_keypair
    km = KeyManager()

    entry = PublicKeyEntry.create(
        kid="own-key-3",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub,
        issuer="agentops-auth",
        tenant_id="tenant-corp",
        agent_id="agent-finance",
        expires_at=datetime.now(timezone.utc) + timedelta(days=30),
    )
    km.register_key(entry)

    with pytest.raises(KeyOwnershipMismatch, match="agent"):
        km.validate_key_ownership(
            kid="own-key-3",
            expected_issuer="agentops-auth",
            expected_tenant_id="tenant-corp",
            expected_agent_id="agent-ATTACKER",
        )


def test_key_rotation_support(ed25519_keypair):
    _, pub1 = ed25519_keypair
    priv2 = ed25519.Ed25519PrivateKey.generate()
    pub2 = priv2.public_key()

    km = KeyManager()
    now = datetime.now(timezone.utc)

    # Register Key V1
    k1 = PublicKeyEntry.create(
        kid="agent-v1",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub1,
        issuer="agentops-auth",
        tenant_id="tenant-corp",
        agent_id="agent-app",
        expires_at=now + timedelta(days=5),
    )
    km.register_key(k1)

    # Register Key V2 (rotation)
    k2 = PublicKeyEntry.create(
        kid="agent-v2",
        algorithm=AllowedAlgorithm.EDDSA,
        public_key_material=pub2,
        issuer="agentops-auth",
        tenant_id="tenant-corp",
        agent_id="agent-app",
        expires_at=now + timedelta(days=30),
    )
    km.register_key(k2)

    # Both keys valid and queryable for agent
    agent_keys = km.list_keys_for_agent("tenant-corp", "agent-app")
    assert len(agent_keys) == 2

    # Verify both can be validated by their respective kid
    assert km.verify_key_validity("agent-v1").kid == "agent-v1"
    assert km.verify_key_validity("agent-v2").kid == "agent-v2"

    # Now revoke V1, V2 remains active
    km.revoke_key("agent-v1", reason="Scheduled rotation")
    with pytest.raises(RevokedSigningKey):
        km.verify_key_validity("agent-v1")

    assert km.verify_key_validity("agent-v2").kid == "agent-v2"


def test_algorithm_mismatch_at_registration(ed25519_keypair, es256_keypair):
    _, pub_ed = ed25519_keypair
    _, pub_es = es256_keypair

    now = datetime.now(timezone.utc)

    # Attempt to register EC key with EdDSA algorithm
    with pytest.raises(ValueError, match="requires an Ed25519 public key"):
        PublicKeyEntry.create(
            kid="bad-alg-1",
            algorithm=AllowedAlgorithm.EDDSA,
            public_key_material=pub_es,
            issuer="agentops-auth",
            tenant_id="tenant-a",
            agent_id="agent-1",
            expires_at=now + timedelta(days=1),
        )

    # Attempt to register Ed25519 key with ES256 algorithm
    with pytest.raises(ValueError, match="requires an EC SECP256R1 public key"):
        PublicKeyEntry.create(
            kid="bad-alg-2",
            algorithm=AllowedAlgorithm.ES256,
            public_key_material=pub_ed,
            issuer="agentops-auth",
            tenant_id="tenant-a",
            agent_id="agent-1",
            expires_at=now + timedelta(days=1),
        )

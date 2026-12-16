
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
import jwt
from cryptography.hazmat.primitives.asymmetric import ec, ed25519

from app.security.jwt import (
    AlgorithmMismatchError,
    ExpiredSigningKey,
    ExpiredToken,
    InvalidAgentIdentity,
    InvalidAudience,
    InvalidIssuer,
    InvalidSignature,
    InvalidToken,
    InvalidTokenClaims,
    JwtVerifier,
    RevokedSigningKey,
    UnknownSigningKey,
    encode_agent_jwt,
)
from app.security.key_manager import AllowedAlgorithm, KeyManager, PublicKeyEntry


@pytest.fixture
def ed25519_pair():
    priv = ed25519.Ed25519PrivateKey.generate()
    pub = priv.public_key()
    return priv, pub


@pytest.fixture
def es256_pair():
    priv = ec.generate_private_key(ec.SECP256R1())
    pub = priv.public_key()
    return priv, pub


@pytest.fixture
def key_manager(ed25519_pair, es256_pair):
    km = KeyManager()
    _, pub_ed = ed25519_pair
    _, pub_es = es256_pair
    now = datetime.now(timezone.utc)

    # Register EdDSA key
    km.register_key(
        PublicKeyEntry.create(
            kid="agent-ed-key-1",
            algorithm=AllowedAlgorithm.EDDSA,
            public_key_material=pub_ed,
            issuer="agentops-auth",
            tenant_id="tenant-acme",
            agent_id="agent-001",
            expires_at=now + timedelta(days=30),
        )
    )

    # Register ES256 key
    km.register_key(
        PublicKeyEntry.create(
            kid="agent-es-key-1",
            algorithm=AllowedAlgorithm.ES256,
            public_key_material=pub_es,
            issuer="agentops-auth",
            tenant_id="tenant-acme",
            agent_id="agent-002",
            expires_at=now + timedelta(days=30),
        )
    )
    return km


@pytest.fixture
def verifier(key_manager):
    return JwtVerifier(
        key_manager=key_manager,
        expected_issuer="agentops-auth",
        expected_audience="agentops-runtime",
        leeway_seconds=30,
    )


# 1. Valid EdDSA token
def test_valid_eddsa_token(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    verified = verifier.verify_token(token)
    assert verified.agent_id == "agent-001"
    assert verified.tenant_id == "tenant-acme"
    assert verified.issuer == "agentops-auth"
    assert verified.audience == "agentops-runtime"
    assert verified.algorithm == "EdDSA"
    assert verified.key_id == "agent-ed-key-1"


# 2. Valid ES256 token
def test_valid_es256_token(verifier, es256_pair):
    priv, _ = es256_pair
    token = encode_agent_jwt(
        priv,
        kid="agent-es-key-1",
        algorithm="ES256",
        tenant_id="tenant-acme",
        agent_id="agent-002",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    verified = verifier.verify_token(token)
    assert verified.agent_id == "agent-002"
    assert verified.tenant_id == "tenant-acme"
    assert verified.algorithm == "ES256"


# 3. Tampered payload
def test_tampered_payload(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    # Tamper with the payload part (middle segment)
    parts = token.split(".")
    tampered_token = f"{parts[0]}.eyJzdWIiOiAiaGFja2VyIn0.{parts[2]}"

    with pytest.raises(InvalidSignature):
        verifier.verify_token(tampered_token)


# 4. Tampered signature
def test_tampered_signature(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    # Invert characters in the signature segment
    parts = token.split(".")
    bad_sig = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
    tampered_token = f"{parts[0]}.{parts[1]}.{bad_sig}"

    with pytest.raises(InvalidSignature):
        verifier.verify_token(tampered_token)


# 5. Expired token
def test_expired_token(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    # Expired 60 seconds ago (exceeding 30s leeway)
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
        expires_in_seconds=-60,
    )

    with pytest.raises(ExpiredToken):
        verifier.verify_token(token)


# 6. Future not-before claim
def test_future_not_before_claim(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    # Valid only in future (+60 seconds, exceeding 30s leeway)
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
        not_before_offset_seconds=60,
    )

    with pytest.raises(InvalidTokenClaims, match="nbf in future"):
        verifier.verify_token(token)


# 7. Invalid issuer
def test_invalid_issuer(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="untrusted-rogue-issuer",
        audience="agentops-runtime",
    )

    with pytest.raises(InvalidIssuer):
        verifier.verify_token(token)


# 8. Invalid audience
def test_invalid_audience(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="wrong-audience-service",
    )

    with pytest.raises(InvalidAudience):
        verifier.verify_token(token)


# 9. Missing subject
def test_missing_subject(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    # Custom token creation with empty sub
    token = jwt.encode(
        {
            "iss": "agentops-auth",
            "aud": "agentops-runtime",
            "sub": "",
            "tenant_id": "tenant-acme",
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "nbf": int(datetime.now(timezone.utc).timestamp()),
            "exp": int(datetime.now(timezone.utc).timestamp()) + 3600,
            "jti": str(uuid4()),
        },
        priv,
        algorithm="EdDSA",
        headers={"kid": "agent-ed-key-1", "alg": "EdDSA"},
    )

    with pytest.raises(InvalidTokenClaims, match="sub"):
        verifier.verify_token(token)


# 10. Missing tenant ID
def test_missing_tenant_id(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    token = jwt.encode(
        {
            "iss": "agentops-auth",
            "aud": "agentops-runtime",
            "sub": "agent-001",
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "nbf": int(datetime.now(timezone.utc).timestamp()),
            "exp": int(datetime.now(timezone.utc).timestamp()) + 3600,
            "jti": str(uuid4()),
        },
        priv,
        algorithm="EdDSA",
        headers={"kid": "agent-ed-key-1", "alg": "EdDSA"},
    )

    with pytest.raises(InvalidTokenClaims, match="tenant_id"):
        verifier.verify_token(token)


# 11. Missing JTI
def test_missing_jti(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    token = jwt.encode(
        {
            "iss": "agentops-auth",
            "aud": "agentops-runtime",
            "sub": "agent-001",
            "tenant_id": "tenant-acme",
            "iat": int(datetime.now(timezone.utc).timestamp()),
            "nbf": int(datetime.now(timezone.utc).timestamp()),
            "exp": int(datetime.now(timezone.utc).timestamp()) + 3600,
        },
        priv,
        algorithm="EdDSA",
        headers={"kid": "agent-ed-key-1", "alg": "EdDSA"},
    )

    with pytest.raises(InvalidTokenClaims, match="jti"):
        verifier.verify_token(token)


# 12. Unknown KID
def test_unknown_kid(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    token = encode_agent_jwt(
        priv,
        kid="unknown-kid-999",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    with pytest.raises(UnknownSigningKey):
        verifier.verify_token(token)


# 13. Revoked signing key
def test_revoked_signing_key(verifier, key_manager, ed25519_pair):
    priv, _ = ed25519_pair
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    key_manager.revoke_key("agent-ed-key-1", reason="Key compromised")

    with pytest.raises(RevokedSigningKey):
        verifier.verify_token(token)


# 14. Expired signing key
def test_expired_signing_key(key_manager, ed25519_pair):
    priv, pub = ed25519_pair
    past = datetime.now(timezone.utc) - timedelta(days=1)
    key_manager.register_key(
        PublicKeyEntry.create(
            kid="already-expired-key",
            algorithm=AllowedAlgorithm.EDDSA,
            public_key_material=pub,
            issuer="agentops-auth",
            tenant_id="tenant-acme",
            agent_id="agent-001",
            expires_at=past,
        )
    )

    verifier = JwtVerifier(key_manager, "agentops-auth", "agentops-runtime")
    token = encode_agent_jwt(
        priv,
        kid="already-expired-key",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    with pytest.raises(ExpiredSigningKey):
        verifier.verify_token(token)


# 15. Algorithm substitution (Token alg header != Registered key alg)
def test_algorithm_substitution(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    # Valid EdDSA signature, but referencing a kid registered as ES256
    token = encode_agent_jwt(
        priv,
        kid="agent-es-key-1",  # Key registered as ES256!
        algorithm="EdDSA",      # Token claims EdDSA!
        tenant_id="tenant-acme",
        agent_id="agent-002",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    with pytest.raises(AlgorithmMismatchError, match="does not match registered key algorithm"):
        verifier.verify_token(token)


# 16. Symmetric algorithm rejection (HS256, none)
def test_symmetric_algorithm_rejected(verifier):
    token_hs = jwt.encode(
        {
            "iss": "agentops-auth",
            "aud": "agentops-runtime",
            "sub": "agent-001",
            "tenant_id": "tenant-acme",
            "exp": int(datetime.now(timezone.utc).timestamp()) + 3600,
        },
        "a-very-long-symmetric-secret-key-that-is-at-least-32-bytes!",
        algorithm="HS256",
        headers={"kid": "agent-ed-key-1", "alg": "HS256"},
    )

    with pytest.raises(AlgorithmMismatchError, match="not permitted"):
        verifier.verify_token(token_hs)

    # 'none' algorithm
    token_none = jwt.encode(
        {
            "iss": "agentops-auth",
            "aud": "agentops-runtime",
            "sub": "agent-001",
            "tenant_id": "tenant-acme",
        },
        key="",
        algorithm=None,
        headers={"kid": "agent-ed-key-1", "alg": "none"},
    )
    with pytest.raises(AlgorithmMismatchError, match="not permitted"):
        verifier.verify_token(token_none)


# 17. Unknown agent in token
def test_unknown_agent_mismatch(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    # Key is registered to agent-001, but token claims agent-UNKNOWN
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-UNKNOWN",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    with pytest.raises(InvalidAgentIdentity, match="agent"):
        verifier.verify_token(token)


# 18. Key belonging to another tenant
def test_key_belonging_to_another_tenant(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    # Key is registered to tenant-acme, but token claims tenant-ROGUE
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-ROGUE",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    with pytest.raises(InvalidAgentIdentity, match="tenant"):
        verifier.verify_token(token)


# 19. Key belonging to another agent
def test_key_belonging_to_another_agent(verifier, ed25519_pair):
    priv, _ = ed25519_pair
    # Key is registered to agent-001, but token claims agent-002
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-002",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    with pytest.raises(InvalidAgentIdentity, match="agent"):
        verifier.verify_token(token)


# 20. Key rotation support
def test_key_rotation_in_flight(key_manager, ed25519_pair):
    priv_v1, pub_v1 = ed25519_pair
    priv_v2 = ed25519.Ed25519PrivateKey.generate()
    pub_v2 = priv_v2.public_key()
    now = datetime.now(timezone.utc)

    # Register Key V1 & V2 for same agent
    key_manager.register_key(
        PublicKeyEntry.create(
            kid="rotation-v1",
            algorithm=AllowedAlgorithm.EDDSA,
            public_key_material=pub_v1,
            issuer="agentops-auth",
            tenant_id="tenant-acme",
            agent_id="agent-rotate",
            expires_at=now + timedelta(days=2),
        )
    )
    key_manager.register_key(
        PublicKeyEntry.create(
            kid="rotation-v2",
            algorithm=AllowedAlgorithm.EDDSA,
            public_key_material=pub_v2,
            issuer="agentops-auth",
            tenant_id="tenant-acme",
            agent_id="agent-rotate",
            expires_at=now + timedelta(days=30),
        )
    )

    verifier = JwtVerifier(key_manager, "agentops-auth", "agentops-runtime")

    # Tokens signed with either key are valid
    token_v1 = encode_agent_jwt(
        priv_v1,
        kid="rotation-v1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-rotate",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )
    token_v2 = encode_agent_jwt(
        priv_v2,
        kid="rotation-v2",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-rotate",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    v1_verified = verifier.verify_token(token_v1)
    v2_verified = verifier.verify_token(token_v2)

    assert v1_verified.key_id == "rotation-v1"
    assert v2_verified.key_id == "rotation-v2"


# 21. Clock-skew boundary
def test_clock_skew_leeway_boundary(key_manager, ed25519_pair):
    priv, pub = ed25519_pair
    now = datetime.now(timezone.utc)

    key_manager.register_key(
        PublicKeyEntry.create(
            kid="skew-key",
            algorithm=AllowedAlgorithm.EDDSA,
            public_key_material=pub,
            issuer="agentops-auth",
            tenant_id="tenant-acme",
            agent_id="agent-skew",
            expires_at=now + timedelta(days=1),
        )
    )

    verifier = JwtVerifier(
        key_manager,
        "agentops-auth",
        "agentops-runtime",
        leeway_seconds=30,  # 30 second leeway
    )

    # Token expired 15 seconds ago: within 30s leeway -> should succeed
    token_within_leeway = encode_agent_jwt(
        priv,
        kid="skew-key",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-skew",
        issuer="agentops-auth",
        audience="agentops-runtime",
        expires_in_seconds=-15,
    )
    verified = verifier.verify_token(token_within_leeway)
    assert verified.agent_id == "agent-skew"

    # Token expired 45 seconds ago: outside 30s leeway -> ExpiredToken
    token_outside_leeway = encode_agent_jwt(
        priv,
        kid="skew-key",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-skew",
        issuer="agentops-auth",
        audience="agentops-runtime",
        expires_in_seconds=-45,
    )
    with pytest.raises(ExpiredToken):
        verifier.verify_token(token_outside_leeway)


# 22. Permission claims cannot override server-side permissions
def test_permissions_in_jwt_are_untrusted(verifier, ed25519_pair):
    priv, _ = ed25519_pair

    # Malicious or untrusted token attempting to inject root admin permissions in token claims
    token = encode_agent_jwt(
        priv,
        kid="agent-ed-key-1",
        algorithm="EdDSA",
        tenant_id="tenant-acme",
        agent_id="agent-001",
        issuer="agentops-auth",
        audience="agentops-runtime",
        extra_claims={
            "permissions": ["admin:*", "deployment:destroy", "root:access"],
            "role": "superadmin",
        },
    )

    verified = verifier.verify_token(token)

    # Verify that untrusted claims are segregated
    assert "permissions" in verified.untrusted_claims
    assert verified.untrusted_claims["permissions"] == ["admin:*", "deployment:destroy", "root:access"]
    assert verified.untrusted_claims["role"] == "superadmin"

    # VerifiedToken itself exposes NO trusted permissions property!
    assert not hasattr(verified, "permissions")

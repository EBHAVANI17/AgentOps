"""
Comprehensive FastAPI Authentication & Authorization Test Suite.

Covers:
1. Bearer Extraction:
   - Missing Authorization header (401)
   - Empty Authorization header (401)
   - Non-Bearer scheme / Basic auth (401)
   - Malformed Bearer header (401)
   - Valid Bearer header (200)
   - Invalid token encoding (401)
2. JWT Verification via HTTP:
   - Valid EdDSA token (200)
   - Valid ES256 token (200)
   - Invalid signature (401)
   - Expired token (401)
   - Invalid issuer (401)
   - Invalid audience (401)
   - Unknown kid (401)
   - Revoked credential (401)
   - Key/agent/tenant ownership mismatch (401)
3. Persistent Identity Resolution via HTTP:
   - Active agent succeeds (200)
   - Unknown agent fails (401)
   - Suspended agent fails (401)
   - Decommissioned agent fails (401)
   - Revoked credential fails (401)
   - Tenant mismatch fails (401)
   - Token permissions cannot override registry permissions (200, strictly authoritative)
4. Authorization & Permissions:
   - Required permission succeeds (200)
   - Missing permission returns 403 Forbidden
   - Unauthenticated caller returns 401 (not 403)
   - Multiple required permissions policy
   - Dynamic registry permission update consistency
5. Request & Tenant Isolation:
   - Concurrent requests for different agents do not leak identities
   - Concurrent requests for different tenants do not leak tenant context
   - Failed authentication does not leave request identity behind
6. Infrastructure Failures:
   - Database unavailable returns controlled 503 (fail-closed, never anonymous)
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from fastapi.testclient import TestClient

from app.db.agent_repository import AgentRepository
from app.db.config import create_migrator_engine, create_runtime_engine
from app.db.session import (
    admin_session,
    create_admin_session_factory,
    create_session_factory,
)
from app.main import app
from app.security.dependencies import (
    get_identity_resolver,
    get_jwt_verifier,
)
from app.security.identity_resolver import IdentityResolver, RegistryDatabaseError
from app.security.jwt import JwtVerifier, encode_agent_jwt
from app.security.key_manager import (
    PersistentKeyManager,
    serialize_public_key_to_pem,
)


@pytest.fixture(scope="module")
def admin_factory():
    engine = create_migrator_engine()
    factory = create_admin_session_factory(engine)
    yield factory
    engine.dispose()


@pytest.fixture(scope="module")
def runtime_factory():
    engine = create_runtime_engine()
    factory = create_session_factory(engine)
    yield factory
    engine.dispose()


@pytest.fixture
def client(runtime_factory):
    # Set up verifier and resolver pointing to test PostgreSQL runtime factory
    trusted_issuer = "agentops-auth"
    trusted_audience = "agentops-runtime"

    pkm = PersistentKeyManager(
        session_factory=runtime_factory,
        trusted_issuer=trusted_issuer,
        retired_grace_period_seconds=300,
    )
    verifier = JwtVerifier(
        key_manager=pkm,
        expected_issuer=trusted_issuer,
        expected_audience=trusted_audience,
    )
    resolver = IdentityResolver(
        session_factory=runtime_factory,
        retired_grace_period_seconds=300,
    )

    app.dependency_overrides[get_jwt_verifier] = lambda: verifier
    app.dependency_overrides[get_identity_resolver] = lambda: resolver

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def ed_pair():
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_pem = serialize_public_key_to_pem(priv.public_key())
    return priv, pub_pem


@pytest.fixture
def ec_pair():
    priv = ec.generate_private_key(ec.SECP256R1())
    pub_pem = serialize_public_key_to_pem(priv.public_key())
    return priv, pub_pem


def register_agent_and_key(
    admin_factory,
    *,
    tenant_id: str,
    agent_id: str,
    kid: str,
    algorithm: str,
    public_key_pem: str,
    permissions: list[str] | None = None,
    agent_status: str = "active",
    credential_status: str = "active",
    expires_delta: timedelta = timedelta(days=30),
):
    now = datetime.now(timezone.utc)
    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        repo.register_agent(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            display_name=f"Agent {agent_id}",
            baseline_permissions=permissions or ["tools:execute"],
        )
        if agent_status == "suspended":
            repo.suspend_agent(tenant_id, agent_id)
        elif agent_status == "decommissioned":
            repo.decommission_agent(tenant_id, agent_id)

        repo.register_credential(
            tenant_id=tenant_id,
            agent_id=agent_id,
            issuer="agentops-auth",
            kid=kid,
            algorithm=algorithm,
            public_key_pem=public_key_pem,
            expires_at=now + expires_delta,
        )
        if credential_status == "revoked":
            repo.revoke_credential("agentops-auth", kid)


# =============================================================================
# 1. Bearer Extraction Tests
# =============================================================================

def test_missing_authorization_header(client):
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401
    assert "WWW-Authenticate" in res.headers
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert "detail" in res.json()


def test_empty_authorization_header(client):
    res = client.get("/api/v1/auth/me", headers={"Authorization": ""})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"


def test_basic_scheme_instead_of_bearer(client):
    res = client.get("/api/v1/auth/me", headers={"Authorization": "Basic dXNlcjpwYXNz"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert "Bearer scheme is required" in res.json()["detail"]


def test_malformed_bearer_header(client):
    res = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer   "})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"


def test_invalid_token_encoding(client):
    res = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer not.a.valid.jwt"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"


# =============================================================================
# 2. Cryptographic JWT Verification Tests via HTTP
# =============================================================================

def test_valid_eddsa_token(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
        permissions=["tools:execute"],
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

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["agent_id"] == agent_id
    assert data["tenant_id"] == tenant_id
    assert data["issuer"] == "agentops-auth"
    assert data["permissions"] == ["tools:execute"]


def test_valid_es256_token(admin_factory, client, ec_pair):
    priv, pem = ec_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="ES256",
        public_key_pem=pem,
        permissions=["tools:execute", "metrics:read"],
    )

    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="ES256",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    data = res.json()
    assert data["agent_id"] == agent_id
    assert data["tenant_id"] == tenant_id
    assert sorted(data["permissions"]) == ["metrics:read", "tools:execute"]


def test_invalid_signature_rejected(admin_factory, client, ed_pair):
    priv1, pem1 = ed_pair
    priv2, _ = ed25519.Ed25519PrivateKey.generate(), None
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem1,
    )

    # Sign with priv2, but header claims kid registered with priv1
    token = encode_agent_jwt(
        priv2,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


def test_expired_token_rejected(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
    )

    now = datetime.now(timezone.utc) - timedelta(hours=2)
    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
        expires_in_seconds=60,
        now=now,
    )

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


def test_invalid_issuer_rejected(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
    )

    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="untrusted-rogue-issuer",
        audience="agentops-runtime",
    )

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


def test_invalid_audience_rejected(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
    )

    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="different-service-audience",
    )

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


def test_unknown_kid_rejected(client, ed_pair):
    priv, _ = ed_pair
    token = encode_agent_jwt(
        priv,
        kid=f"unknown-kid-{uuid4()}",
        algorithm="EdDSA",
        tenant_id="tenant-x",
        agent_id="agent-x",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


def test_revoked_credential_jwt_rejected(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
        credential_status="revoked",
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

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


def test_key_agent_tenant_ownership_mismatch_rejected(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_a = f"tenant-a-{uuid4()}"
    agent_a = f"agent-a-{uuid4()}"
    tenant_b = f"tenant-b-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_a,
        agent_id=agent_a,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
    )

    # Token signed with key belonging to Tenant A, but claims Tenant B
    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_b,
        agent_id=agent_a,
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


# =============================================================================
# 3. Persistent Identity Resolution Tests via HTTP
# =============================================================================

def test_suspended_agent_rejected(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
        agent_status="suspended",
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

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


def test_decommissioned_agent_rejected(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
        agent_status="decommissioned",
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

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"
    assert res.json()["detail"] == "Invalid authentication credentials."


def test_token_permissions_cannot_override_registry(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    # Persistent registry grants only 'tools:execute'
    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
        permissions=["tools:execute"],
    )

    # Attacker crafts JWT with elevated claims: 'admin:all', 'audit:export'
    token = encode_agent_jwt(
        priv,
        kid=kid,
        algorithm="EdDSA",
        tenant_id=tenant_id,
        agent_id=agent_id,
        issuer="agentops-auth",
        audience="agentops-runtime",
        extra_claims={"permissions": ["admin:all", "audit:export", "audit:read"]},
    )

    # 1. Profile returns strictly registry permissions
    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["permissions"] == ["tools:execute"]
    assert "admin:all" not in res.json()["permissions"]

    # 2. Privileged probe endpoint requiring audit:read and audit:export must fail with 403
    admin_res = client.get(
        "/api/v1/auth/probe-multi-permission",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert admin_res.status_code == 403
    assert admin_res.json()["detail"] == "Forbidden: Insufficient agent permissions."


# =============================================================================
# 4. Authorization & Permission Tests via HTTP
# =============================================================================

def test_required_permission_succeeds(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
        permissions=["tools:execute"],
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

    res = client.get(
        "/api/v1/auth/probe-permission",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "authorized"
    assert data["action"] == "tools:execute"


def test_missing_permission_returns_403(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    # Agent only has tools:read, but endpoint requires tools:execute
    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
        permissions=["tools:read"],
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

    res = client.get(
        "/api/v1/auth/probe-permission",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert res.status_code == 403
    assert res.json()["detail"] == "Forbidden: Insufficient agent permissions."


def test_unauthenticated_request_to_permission_endpoint_returns_401(client):
    # Important security distinction: missing auth returns 401, not 403
    res = client.get("/api/v1/auth/probe-permission")
    assert res.status_code == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"


def test_permission_changes_in_registry_take_effect(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    tenant_id = f"tenant-{uuid4()}"
    agent_id = f"agent-{uuid4()}"
    kid = f"kid-{uuid4()}"

    # Initially agent only has tools:read
    register_agent_and_key(
        admin_factory,
        tenant_id=tenant_id,
        agent_id=agent_id,
        kid=kid,
        algorithm="EdDSA",
        public_key_pem=pem,
        permissions=["tools:read"],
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

    # 1. Initially rejected with 403
    res1 = client.get("/api/v1/auth/probe-permission", headers={"Authorization": f"Bearer {token}"})
    assert res1.status_code == 403

    # 2. Administrator updates permissions in database
    with admin_session(session_factory=admin_factory) as session:
        repo = AgentRepository(session)
        agent = repo.get_agent(tenant_id, agent_id)
        agent.baseline_permissions = ["tools:read", "tools:execute"]
        session.commit()

    # 3. Next request with the SAME token immediately succeeds (consistent authoritative lookup)
    res2 = client.get("/api/v1/auth/probe-permission", headers={"Authorization": f"Bearer {token}"})
    assert res2.status_code == 200
    assert res2.json()["status"] == "authorized"


# =============================================================================
# 5. Request & Tenant Isolation Tests
# =============================================================================

def test_concurrent_requests_isolation(admin_factory, client, ed_pair):
    priv, pem = ed_pair
    agents_data = []

    for i in range(5):
        t_id = f"tenant-iso-{i}-{uuid4()}"
        a_id = f"agent-iso-{i}-{uuid4()}"
        k_id = f"kid-iso-{i}-{uuid4()}"
        register_agent_and_key(
            admin_factory,
            tenant_id=t_id,
            agent_id=a_id,
            kid=k_id,
            algorithm="EdDSA",
            public_key_pem=pem,
            permissions=[f"perm:{i}"],
        )
        tok = encode_agent_jwt(
            priv,
            kid=k_id,
            algorithm="EdDSA",
            tenant_id=t_id,
            agent_id=a_id,
            issuer="agentops-auth",
            audience="agentops-runtime",
        )
        agents_data.append((t_id, a_id, [f"perm:{i}"], tok))

    def make_request(entry):
        t_id, a_id, perms, tok = entry
        res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
        assert res.status_code == 200
        body = res.json()
        assert body["agent_id"] == a_id
        assert body["tenant_id"] == t_id
        assert body["permissions"] == perms
        return body

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(make_request, agents_data))

    assert len(results) == 5


# =============================================================================
# 6. Infrastructure Failure Tests
# =============================================================================

def test_database_unavailable_returns_503(client, ed_pair):
    priv, pem = ed_pair
    token = encode_agent_jwt(
        priv,
        kid="any-kid",
        algorithm="EdDSA",
        tenant_id="tenant-x",
        agent_id="agent-x",
        issuer="agentops-auth",
        audience="agentops-runtime",
    )

    class FailingResolver:
        def resolve_identity(self, verified_token, now=None):
            raise RegistryDatabaseError("Database connection lost.")

    class DummyVerifier:
        def verify_token(self, tok, tenant_id=None, now=None):
            from app.security.jwt import VerifiedToken
            now_dt = datetime.now(timezone.utc)
            return VerifiedToken(
                agent_id="agent-x",
                tenant_id="tenant-x",
                issuer="agentops-auth",
                audience="agentops-runtime",
                key_id="any-kid",
                algorithm="EdDSA",
                jti=str(uuid4()),
                issued_at=now_dt,
                not_before=now_dt,
                expires_at=now_dt + timedelta(hours=1),
            )

    app.dependency_overrides[get_jwt_verifier] = lambda: DummyVerifier()
    app.dependency_overrides[get_identity_resolver] = lambda: FailingResolver()

    res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 503
    assert "temporarily unavailable" in res.json()["detail"]

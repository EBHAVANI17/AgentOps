"""
E2E over the REAL FastAPI application (httpx TestClient, no network).

Proves Phase 3.5 steps 1-3 against `app.main:app`:
- Ed25519 JWT issued by the `agentops_client` SDK verifies with the REAL
  `JwtVerifier` (strict kid lookup + ownership + claims).
- Persistent identity resolution is swapped for an in-memory registry shim
  (Tier-2) because no PostgreSQL is running; everything else is production code.
- RFC 7807 problem responses on 401/403.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security.dependencies import get_identity_resolver, get_jwt_verifier

from tests.e2e.harness import SRE_AGENT_ID, TENANT_ID, ISSUER, E2EHarness


class _InMemoryIdentityResolverShim:
    """Adapter exposing `resolve_identity` over the harness in-memory registry."""

    def __init__(self, harness: E2EHarness) -> None:
        self._harness = harness

    def resolve_identity(self, verified_token, now=None):  # noqa: ANN001
        return self._harness.registry.resolve(
            tenant_id=verified_token.tenant_id,
            agent_id=verified_token.agent_id,
            kid=verified_token.key_id,
            issuer=verified_token.issuer,
        )


@pytest.fixture
def harness() -> E2EHarness:
    return E2EHarness()


@pytest.fixture
def client(harness: E2EHarness) -> TestClient:
    app.dependency_overrides[get_jwt_verifier] = lambda: harness.jwt_verifier
    app.dependency_overrides[get_identity_resolver] = lambda: _InMemoryIdentityResolverShim(harness)
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_real_fastapi_health(client: TestClient) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_real_fastapi_auth_me_with_sdk_token(client: TestClient, harness: E2EHarness) -> None:
    token = harness.make_client().issue_token()
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["agent_id"] == SRE_AGENT_ID
    assert body["tenant_id"] == TENANT_ID
    assert body["issuer"] == ISSUER
    # server-side authoritative permissions (not token claims)
    assert "tasks:dispatch" in body["permissions"]
    assert isinstance(body["permissions"], list)


def test_real_fastapi_rejects_missing_bearer(client: TestClient) -> None:
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401
    assert r.headers.get("WWW-Authenticate") == "Bearer"
    assert r.headers["content-type"].startswith("application/problem+json")


def test_real_fastapi_rejects_tampered_token(client: TestClient, harness: E2EHarness) -> None:
    token = harness.make_client().issue_token()
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token[:-2]}xx"})
    assert r.status_code == 401
    assert r.headers["content-type"].startswith("application/problem+json")


def test_real_fastapi_rejects_symmetric_alg(client: TestClient, harness: E2EHarness) -> None:
    # forge an HS256 token with a symmetric secret; must be rejected (alg not allowed)
    import jwt as pyjwt
    import time

    now = int(time.time())
    forged = pyjwt.encode(
        {"iss": ISSUER, "aud": "agentops-runtime", "sub": SRE_AGENT_ID, "tenant_id": TENANT_ID,
         "iat": now, "nbf": now, "exp": now + 3600, "jti": "x"},
        "supersecret",
        algorithm="HS256",
        headers={"kid": "key-sre-01", "alg": "HS256", "typ": "JWT"},
    )
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"})
    assert r.status_code == 401

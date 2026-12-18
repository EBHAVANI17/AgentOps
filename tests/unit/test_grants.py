"""Action grants: issue, verify, redeem once, rotate keys; SDK grant_audience and the verifier."""

from __future__ import annotations

import base64
import threading
import time
from uuid import uuid4

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from fastapi.testclient import TestClient

from agentops_client import Guard, GuardUnavailable, current_grant
from agentops_client.client import TransportResponse
from agentops_client.grants import (
    GrantAlreadyUsed,
    GrantVerificationError,
    GrantVerifier,
    grant_args_digest,
    verify_grant,
)
from app.guard import api_keys, grants
from app.main import app

client = TestClient(app)
AUD = "refund-service"


def _new_key_env() -> tuple[str, str]:
    """(private PEM as base64, public PEM as base64)."""
    private = ed25519.Ed25519PrivateKey.generate()
    pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    pub = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    return base64.b64encode(pem).decode(), base64.b64encode(pub).decode()


class AppTransport:
    def request(self, method, path, *, json=None, headers=None):
        r = client.request(method, path, json=json, headers=headers)
        try:
            body = r.json()
        except ValueError:
            body = r.text
        return TransportResponse(r.status_code, body, dict(r.headers))


@pytest.fixture(params=["off", "auto"])
def env(monkeypatch, request):
    """An agent key on a fresh tenant and a signing key. "auto" uses Postgres when it is up."""
    monkeypatch.setenv("AGENTOPS_DASHBOARD_AUTH", "off")
    monkeypatch.setenv("AGENTOPS_GUARD_DURABLE", request.param)
    monkeypatch.setenv("AGENTOPS_HTTP_RATE_LIMIT", "0")
    for name in (
        "AGENTOPS_GUARD_DENY",
        "AGENTOPS_GUARD_REQUIRE_APPROVAL",
        "AGENTOPS_GUARD_ALLOWED_REGIONS",
        "AGENTOPS_GUARD_ARG_RULES",
        "AGENTOPS_GUARD_PII_MODE",
        "AGENTOPS_GRANT_PREVIOUS_KEYS",
        "AGENTOPS_PUBLIC_URL",
        "AGENTOPS_GRANT_MAX_DECISION_AGE",
    ):
        monkeypatch.delenv(name, raising=False)
    private, _ = _new_key_env()
    monkeypatch.setenv("AGENTOPS_GRANT_SIGNING_KEY", private)
    key = api_keys.generate_key()
    tenant = f"tenant-gr-{uuid4().hex[:8]}"
    monkeypatch.setenv("AGENTOPS_API_KEYS", api_keys.config_entry("bot", tenant, key, ("agent",)))
    return {"key": key, "tenant": tenant}


def _h(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def _check(key: str, action: str = "payments:refund", **body) -> dict:
    r = client.post("/api/v1/guard/check", json={"agent_id": "billing-bot", "action": action, **body}, headers=_h(key))
    assert r.status_code == 200, r.text
    return r.json()


def _grant(key: str, decision_id: str, audience: str = AUD, **extra):
    return client.post(f"/api/v1/guard/decisions/{decision_id}/grant", json={"audience": audience, **extra}, headers=_h(key))


def _jwks() -> dict:
    return client.get("/.well-known/jwks.json").json()


def _consume(token: str, audience: str = AUD):
    return client.post("/api/v1/grants/consume", json={"grant": token, "audience": audience})


ARGS = {"order_id": "A-1001", "amount": 120.0, "currency": "USD"}


# ---------------------------------------------------------------- issue + verify
def test_grant_is_signed_bound_and_verifiable(env):
    d = _check(env["key"], args=ARGS)
    assert d["status"] == "allow" and "args_sha256" not in d
    r = _grant(env["key"], d["decision_id"], ttl_seconds=30)
    assert r.status_code == 200, r.text
    body = r.json()
    g = verify_grant(body["grant"], audience=AUD, jwks=_jwks(), issuer="agentops", action="payments:refund", args=ARGS)
    assert g.agent_id == "billing-bot" and g.tenant_id == env["tenant"] and g.decision_id == d["decision_id"]
    assert g.args_sha256 == body["args_sha256"] == grant_args_digest(ARGS)
    assert 25 <= g.expires_at - int(time.time()) <= 31
    header = jwt.get_unverified_header(body["grant"])
    assert header["alg"] == "EdDSA" and header["typ"] == "agentops-grant+jwt"
    # Same arguments in another key order and 120 vs 120.0 hash the same (RFC 8785).
    verify_grant(body["grant"], audience=AUD, jwks=_jwks(), args={"currency": "USD", "amount": 120, "order_id": "A-1001"})


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"audience": "deploy-service"}, "different service"),
        ({"action": "payments:payout"}, "not 'payments:payout'"),
        ({"args": {**ARGS, "amount": 1200}}, "differ"),
        ({"issuer": "https://other.example"}, "different AgentOps"),
    ],
)
def test_grant_rejected_for_anything_else(env, kwargs, message):
    d = _check(env["key"], args=ARGS)
    token = _grant(env["key"], d["decision_id"]).json()["grant"]
    with pytest.raises(GrantVerificationError, match=message):
        verify_grant(token, jwks=_jwks(), **{"audience": AUD, **kwargs})


def test_tampered_foreign_and_expired_grants_fail(env, monkeypatch):
    d = _check(env["key"], args=ARGS)
    token = _grant(env["key"], d["decision_id"]).json()["grant"]
    head, payload, sig = token.split(".")
    claims = jwt.decode(token, options={"verify_signature": False})
    claims["act"] = "payments:payout"
    forged_payload = base64.urlsafe_b64encode(__import__("json").dumps(claims).encode()).rstrip(b"=").decode()
    with pytest.raises(GrantVerificationError, match="failed verification"):
        verify_grant(f"{head}.{forged_payload}.{sig}", audience=AUD, jwks=_jwks())
    # Signed by a key AgentOps never published, with the same kid.
    other = ed25519.Ed25519PrivateKey.generate()
    foreign = jwt.encode(claims, other, algorithm="EdDSA", headers=jwt.get_unverified_header(token))
    with pytest.raises(GrantVerificationError):
        verify_grant(foreign, audience=AUD, jwks=_jwks())
    assert _consume(foreign).status_code == 401
    # Not a grant at all, e.g. an HS256 token.
    with pytest.raises(GrantVerificationError, match="Not an AgentOps"):
        verify_grant(jwt.encode({"a": 1}, "secret" * 6, algorithm="HS256"), audience=AUD, jwks=_jwks())
    # Expired.
    real = time.time
    monkeypatch.setattr(grants.time, "time", lambda: real() - 3600)
    old = _grant(env["key"], d["decision_id"]).json()["grant"]
    monkeypatch.setattr(grants.time, "time", real)
    with pytest.raises(GrantVerificationError, match="expired"):
        verify_grant(old, audience=AUD, jwks=_jwks())
    assert _consume(old).status_code == 401


def test_only_allowed_recent_own_decisions_get_grants(env, monkeypatch):
    monkeypatch.setenv("AGENTOPS_GUARD_DENY", "db:")
    denied = _check(env["key"], action="db:drop")
    assert denied["status"] == "deny"
    assert _grant(env["key"], denied["decision_id"]).status_code == 409
    pending = _check(env["key"], action="payments:wire_transfer", risk="high")
    assert pending["status"] == "pending"
    assert _grant(env["key"], pending["decision_id"]).status_code == 409
    # Another tenant's key cannot see the decision.
    other_key = api_keys.generate_key()
    monkeypatch.setenv(
        "AGENTOPS_API_KEYS",
        ",".join([
            api_keys.config_entry("bot", env["tenant"], env["key"], ("agent",)),
            api_keys.config_entry("other", f"tenant-x-{uuid4().hex[:6]}", other_key, ("agent",)),
        ]),
    )
    ok = _check(env["key"], args=ARGS)
    assert _grant(other_key, ok["decision_id"]).status_code == 404
    # Too old.
    monkeypatch.setattr(grants, "max_decision_age", lambda: -1)
    r = _grant(env["key"], ok["decision_id"])
    assert r.status_code == 409 and "too old" in r.text


def test_no_signing_key_means_503(env, monkeypatch):
    monkeypatch.delenv("AGENTOPS_GRANT_SIGNING_KEY")
    d = _check(env["key"], args=ARGS)
    r = _grant(env["key"], d["decision_id"])
    assert r.status_code == 503 and "AGENTOPS_GRANT_SIGNING_KEY" in r.text
    assert _jwks() == {"keys": []}


# ---------------------------------------------------------------- single use
def test_redeemed_once_per_decision(env):
    d = _check(env["key"], args=ARGS)
    first = _grant(env["key"], d["decision_id"]).json()["grant"]
    retry = _grant(env["key"], d["decision_id"]).json()["grant"]  # e.g. the agent retried
    ok = _consume(first)
    assert ok.status_code == 200 and ok.json()["claims"]["did"] == d["decision_id"]
    again = _consume(first)
    assert again.status_code == 409 and again.json()["detail"] == "This grant was already used."
    other = _consume(retry)
    assert other.status_code == 409 and "decision was already used" in other.text
    assert _grant(env["key"], d["decision_id"]).status_code == 409
    assert _consume(_grant(env["key"], _check(env["key"], args=ARGS)["decision_id"]).json()["grant"], "x").status_code == 401


def test_grant_limit_per_decision(env):
    d = _check(env["key"], args=ARGS)
    for _ in range(grants.MAX_GRANTS_PER_DECISION):
        assert _grant(env["key"], d["decision_id"]).status_code == 200
    assert _grant(env["key"], d["decision_id"]).status_code == 429


def test_key_rotation_keeps_old_grants_valid(env, monkeypatch):
    d = _check(env["key"], args=ARGS)
    old_token = _grant(env["key"], d["decision_id"]).json()["grant"]
    old_private = grants.signing_key().private
    old_public = base64.b64encode(
        old_private.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    ).decode()
    new_private, _ = _new_key_env()
    monkeypatch.setenv("AGENTOPS_GRANT_SIGNING_KEY", new_private)
    monkeypatch.setenv("AGENTOPS_GRANT_PREVIOUS_KEYS", old_public)
    assert len(_jwks()["keys"]) == 2
    verify_grant(old_token, audience=AUD, jwks=_jwks())
    new_token = _grant(env["key"], _check(env["key"], args=ARGS)["decision_id"]).json()["grant"]
    assert jwt.get_unverified_header(new_token)["kid"] != jwt.get_unverified_header(old_token)["kid"]
    monkeypatch.delenv("AGENTOPS_GRANT_PREVIOUS_KEYS")
    with pytest.raises(GrantVerificationError, match="unknown key"):
        verify_grant(old_token, audience=AUD, jwks=_jwks())


# ---------------------------------------------------------------- SDK end to end
def test_protect_with_grant_audience_and_verifier(env):
    guard = Guard("http://unused", env["key"], agent_id="billing-bot", transport=AppTransport(), poll_interval=0.05)
    verifier = GrantVerifier("http://testserver", audience=AUD, client=client)
    seen = []

    def refund_service(grant: str, order_id: str, amount: float) -> str:
        """Stands in for the real refund API, which holds the payment credentials."""
        g = verifier.verify(grant, action="payments:refund", args={"order_id": order_id, "amount": amount})
        seen.append(g.decision_id)
        return "refunded"

    @guard.protect(action="payments:refund", grant_audience=AUD)
    def refund(order_id: str, amount: float) -> str:
        return refund_service(current_grant(), order_id, amount)

    assert refund("A-1", 50.0) == "refunded" and len(seen) == 1
    assert current_grant() is None  # reset after the call
    # The agent can't replay the grant, and can't skip AgentOps.
    with pytest.raises(GrantVerificationError):
        refund_service("", "A-1", 50.0)


def test_grant_after_two_reviewers_lists_them(env):
    guard = Guard(
        "http://unused", env["key"], agent_id="billing-bot", transport=AppTransport(),
        poll_interval=0.05, approval_timeout=10,
    )
    action = f"payments:wire_{uuid4().hex[:8]}"

    def approve():
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            for a in client.get("/api/v1/live/approvals").json()["approvals"]:
                if a["action"] == action:
                    for who in ("alice", "bob"):
                        client.post(f"/api/v1/live/approvals/{a['approval_id']}/sign", json={"approver_id": who})
                    return
            time.sleep(0.05)

    t = threading.Thread(target=approve, daemon=True)
    t.start()
    with guard.action(action, payload={"amount": 9000}, risk="high", grant_audience="bank-gw"):
        token = current_grant()
    t.join(5)
    g = verify_grant(token, audience="bank-gw", jwks=_jwks(), args={"amount": 9000})
    assert sorted(g.approvers) == ["alice", "bob"]


def test_sdk_grant_errors_are_guard_unavailable(env, monkeypatch):
    guard = Guard("http://unused", env["key"], agent_id="billing-bot", transport=AppTransport())
    monkeypatch.delenv("AGENTOPS_GRANT_SIGNING_KEY")

    @guard.protect(action="payments:refund", grant_audience=AUD)
    def refund(amount: int) -> str:
        return "should not run"

    with pytest.raises(GuardUnavailable, match="503"):
        refund(5)


def test_canonical_digest_is_stable_across_languages():
    """The TypeScript SDK test checks the same value (sdk-ts/test/grants.test.mjs)."""
    args = {"b": [1, 2.5, "é"], "a": {"z": None, "y": True}, "amount": 120.0}
    assert grant_args_digest(args) == "480f5d00c14acdabd6a30960b5f9ddd58fc57c9a2d3b69a9dcea4249804a8788"

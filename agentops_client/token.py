"""
Ed25519-signed JWT issuance for AgentOps clients.

Produces JWTs compatible with the server-side strict verifier
(``app.security.jwt.JwtVerifier``):

- ``alg="EdDSA"``, asymmetric Ed25519 only (no "none", no HS*).
- Required claims: iss, aud, sub, tenant_id, iat, nbf, exp, jti.
- ``kid`` header identifies the registered public key (e.g. "key-sre-01").
- Default issuer ``"agentops-client"`` per the Phase 3.5 E2E specification.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import jwt

from agentops_client.keys import load_private_key_pem

__all__ = ["ALGORITHM", "issue_agent_jwt", "decode_unverified"]

ALGORITHM = "EdDSA"
DEFAULT_ISSUER = "agentops-client"
DEFAULT_AUDIENCE = "agentops-runtime"


def issue_agent_jwt(
    private_key_pem: str | bytes,
    *,
    kid: str,
    tenant_id: str,
    agent_id: str,
    issuer: str = DEFAULT_ISSUER,
    audience: str = DEFAULT_AUDIENCE,
    expires_in_seconds: int = 3600,
    not_before_offset_seconds: int = 0,
    jti: str | None = None,
    extra_claims: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> str:
    """
    Construct and sign a valid AgentOps JWT (EdDSA / Ed25519).

    NOTE (honesty): any permission claims passed in ``extra_claims`` are NOT
    trusted by the server; effective permissions are resolved server-side from
    the persistent agent registry. They are included only as untrusted data.
    """
    if not kid or not kid.strip():
        raise ValueError("kid must be a non-empty string.")
    if not tenant_id or not tenant_id.strip():
        raise ValueError("tenant_id must be a non-empty string.")
    if not agent_id or not agent_id.strip():
        raise ValueError("agent_id must be a non-empty string.")
    if not issuer or not issuer.strip():
        raise ValueError("issuer must be a non-empty string.")
    if not audience or not audience.strip():
        raise ValueError("audience must be a non-empty string.")
    if expires_in_seconds <= 0:
        raise ValueError("expires_in_seconds must be positive.")

    private_key = load_private_key_pem(private_key_pem)
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    current_epoch = int(current_time.timestamp())

    payload: dict[str, Any] = {
        "iss": issuer,
        "aud": audience,
        "sub": agent_id,
        "tenant_id": tenant_id,
        "iat": current_epoch,
        "nbf": current_epoch + not_before_offset_seconds,
        "exp": current_epoch + expires_in_seconds,
        "jti": jti or str(uuid4()),
    }
    if extra_claims:
        payload.update(extra_claims)

    headers = {"kid": kid, "typ": "JWT", "alg": ALGORITHM}

    return jwt.encode(payload, private_key, algorithm=ALGORITHM, headers=headers)


def decode_unverified(token: str) -> dict[str, Any]:
    """
    Decode claims WITHOUT verifying the signature.

    WARNING: for inspection/testing only. Never trust unverified claims for
    security decisions; use server-side JwtVerifier.
    """
    return jwt.decode(token, options={"verify_signature": False})

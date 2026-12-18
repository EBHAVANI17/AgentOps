"""
Verify AgentOps action grants in the service that does the work.

An agent that was allowed to act gets a short-lived grant from AgentOps
(`Guard.grant(...)` or `@guard.protect(..., grant_audience="refund-service")`) and sends it to
your service. Your service accepts the call only with a valid grant, so an agent that skips
AgentOps cannot act, and the real credentials stay with your service:

    from agentops_client.grants import GrantVerifier, GrantVerificationError

    verifier = GrantVerifier("https://agentops.example.com", audience="refund-service")

    def refund(request):
        try:
            grant = verifier.verify(
                request.headers["X-AgentOps-Grant"],
                action="payments:refund",
                args={"order_id": request.json["order_id"], "amount": request.json["amount"]},
            )
        except GrantVerificationError as exc:
            return 403, str(exc)
        ...  # do the refund; grant.agent_id, grant.approvers are for your logs

`verify` checks the signature (keys from /.well-known/jwks.json, cached), expiry, audience,
action and the arguments' digest, then redeems the grant (POST /api/v1/grants/consume), so each
allowed decision runs once. Pass consume=False to skip that (replays within the grant's lifetime
are then possible). `verify_grant` does the offline part with JWKS you supply.
"""

from __future__ import annotations

import hashlib
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import httpx
import jwt

from agentops_client.canonical import canonicalize_json_rfc8785

__all__ = [
    "GrantVerificationError",
    "GrantAlreadyUsed",
    "VerifiedGrant",
    "GrantVerifier",
    "grant_args_digest",
    "verify_grant",
]

TOKEN_TYPE = "agentops-grant+jwt"
ALGORITHM = "EdDSA"
_UNSET: Any = object()


class GrantVerificationError(Exception):
    """The grant is missing, invalid, expired, for something else, or could not be checked."""


class GrantAlreadyUsed(GrantVerificationError):
    """The grant, or another grant for the same decision, was already redeemed."""


@dataclass(frozen=True)
class VerifiedGrant:
    agent_id: str
    tenant_id: str
    action: str
    resource: str
    decision_id: str
    approvers: tuple[str, ...]
    args_sha256: Optional[str]
    jti: str
    expires_at: int
    claims: dict[str, Any] = field(repr=False, compare=False)

    @classmethod
    def from_claims(cls, claims: dict[str, Any]) -> "VerifiedGrant":
        return cls(
            agent_id=str(claims.get("sub", "")),
            tenant_id=str(claims.get("tid", "")),
            action=str(claims.get("act", "")),
            resource=str(claims.get("res", "")),
            decision_id=str(claims.get("did", "")),
            approvers=tuple(str(a) for a in claims.get("apv") or ()),
            args_sha256=claims.get("args"),
            jti=str(claims.get("jti", "")),
            expires_at=int(claims.get("exp", 0)),
            claims=dict(claims),
        )


def grant_args_digest(args: dict[str, Any]) -> str:
    """SHA-256 of the RFC 8785 canonical JSON of the arguments, as AgentOps computes it."""
    return hashlib.sha256(canonicalize_json_rfc8785(args)).hexdigest()


def _key_for(token: str, jwks: dict[str, Any]) -> Any:
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise GrantVerificationError("Not a valid grant.") from exc
    if header.get("alg") != ALGORITHM or header.get("typ") != TOKEN_TYPE:
        raise GrantVerificationError("Not an AgentOps action grant.")
    kid = header.get("kid")
    for jwk in jwks.get("keys") or []:
        if jwk.get("kid") == kid and jwk.get("kty") == "OKP" and jwk.get("crv") == "Ed25519":
            return jwt.PyJWK(jwk, algorithm=ALGORITHM).key
    raise GrantVerificationError("Grant signed with an unknown key.")


def verify_grant(
    token: str,
    *,
    audience: str,
    jwks: dict[str, Any],
    issuer: Optional[str] = None,
    action: Optional[str] = None,
    args: Any = _UNSET,
    leeway: int = 5,
) -> VerifiedGrant:
    """Offline check. `action` must match exactly; `args` (if given) must match the digest the
    grant carries. Does not redeem the grant: use GrantVerifier for single use."""
    if not token:
        raise GrantVerificationError("No grant.")
    key = _key_for(token, jwks)
    options: dict[str, Any] = {"require": ["exp", "iat", "nbf", "jti", "aud", "iss", "sub"]}
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[ALGORITHM],
            audience=audience,
            issuer=issuer,
            leeway=leeway,
            options=options,
        )
    except jwt.ExpiredSignatureError as exc:
        raise GrantVerificationError("Grant expired.") from exc
    except jwt.InvalidAudienceError as exc:
        raise GrantVerificationError("Grant is for a different service.") from exc
    except jwt.InvalidIssuerError as exc:
        raise GrantVerificationError("Grant is from a different AgentOps server.") from exc
    except jwt.PyJWTError as exc:
        raise GrantVerificationError("Grant failed verification.") from exc
    grant = VerifiedGrant.from_claims(claims)
    if action is not None and grant.action != action:
        raise GrantVerificationError(f"Grant is for '{grant.action}', not '{action}'.")
    if args is not _UNSET:
        if not grant.args_sha256:
            raise GrantVerificationError("Grant is not bound to arguments.")
        try:
            digest = grant_args_digest(args)
        except (TypeError, ValueError) as exc:
            raise GrantVerificationError("Arguments cannot be checked against the grant.") from exc
        if digest != grant.args_sha256:
            raise GrantVerificationError("Arguments differ from the ones AgentOps allowed.")
    return grant


class GrantVerifier:
    """Verifies and redeems grants against one AgentOps server."""

    def __init__(
        self,
        base_url: str,
        *,
        audience: str,
        issuer: Optional[str] = None,
        cache_seconds: float = 300.0,
        timeout_seconds: float = 5.0,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.audience = audience
        self.issuer = issuer
        self.cache_seconds = cache_seconds
        self._client = client or httpx.Client(timeout=timeout_seconds)
        self._jwks: Optional[dict[str, Any]] = None
        self._fetched = 0.0
        self._lock = threading.Lock()

    def _get_jwks(self, refresh: bool = False) -> dict[str, Any]:
        with self._lock:
            fresh = self._jwks is not None and time.monotonic() - self._fetched < self.cache_seconds
            if fresh and not refresh:
                return self._jwks  # type: ignore[return-value]
            try:
                resp = self._client.get(f"{self.base_url}/.well-known/jwks.json")
                resp.raise_for_status()
                data = resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                if self._jwks is not None and not refresh:
                    return self._jwks
                raise GrantVerificationError(f"Could not load AgentOps keys: {exc}") from exc
            self._jwks, self._fetched = data, time.monotonic()
            return data

    def verify(
        self,
        token: str,
        *,
        action: Optional[str] = None,
        args: Any = _UNSET,
        consume: bool = True,
    ) -> VerifiedGrant:
        kwargs = dict(audience=self.audience, issuer=self.issuer, action=action, args=args)
        try:
            grant = verify_grant(token, jwks=self._get_jwks(), **kwargs)
        except GrantVerificationError as exc:
            if "unknown key" not in str(exc):
                raise
            # The server may have rotated its key since we cached the set.
            grant = verify_grant(token, jwks=self._get_jwks(refresh=True), **kwargs)
        if consume:
            self._consume(token)
        return grant

    def _consume(self, token: str) -> None:
        try:
            resp = self._client.post(
                f"{self.base_url}/api/v1/grants/consume", json={"grant": token, "audience": self.audience}
            )
        except httpx.HTTPError as exc:
            # Fail closed: without the redeem step the grant could be replayed.
            raise GrantVerificationError(f"Could not redeem the grant with AgentOps: {exc}") from exc
        if resp.status_code == 200:
            return
        try:
            detail = resp.json().get("detail")
        except ValueError:
            detail = resp.text
        if resp.status_code == 409:
            raise GrantAlreadyUsed(str(detail or "Grant already used."))
        raise GrantVerificationError(f"AgentOps refused the grant: {detail}")

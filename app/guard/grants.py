"""
Action grants: short-lived, signed proof that AgentOps allowed one specific action.

Why: the guard is only as strong as the path an agent cannot skip. If the service that does
the work (a refund API, a deploy endpoint) accepts a call only with a valid grant, an agent
that bypasses AgentOps has nothing to show, and the real credentials never have to be given
to the agent at all.

Flow:
  1. The agent asks /api/v1/guard/check and gets "allow" (directly or after approval).
  2. It asks POST /api/v1/guard/decisions/{id}/grant {"audience": "refund-service"} and gets
     a JWT (EdDSA / Ed25519) that expires within minutes.
  3. It calls the receiving service with the grant. That service checks the signature against
     GET /.well-known/jwks.json, the audience, the action and (optionally) the arguments, then
     redeems it with POST /api/v1/grants/consume so the decision runs once.

Claims: iss, aud, sub (agent id), tid (tenant), act (action), res (resource), did (decision
id), apv (approvers), args (SHA-256 of the RFC 8785 canonical arguments, when the check had
structured arguments), iat, nbf, exp, jti.

Settings:
  AGENTOPS_GRANT_SIGNING_KEY       Ed25519 private key, PEM (literal "\\n" allowed) or base64
                                   of the PEM. Make one with scripts/generate_grant_key.py.
                                   Without it, grants are off (the endpoint answers 503).
  AGENTOPS_GRANT_PREVIOUS_KEYS     comma-separated public keys (PEM or base64 PEM) still
                                   published in the JWKS after a rotation.
  AGENTOPS_GRANT_MAX_DECISION_AGE  seconds after the decision during which grants can be
                                   issued (default 900).
  AGENTOPS_PUBLIC_URL              used as the issuer (default "agentops").
"""

from __future__ import annotations

import base64
import hashlib
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Optional

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from agentops_client.canonical import canonicalize_json_rfc8785

logger = logging.getLogger("agentops.guard.grants")

ALGORITHM = "EdDSA"
TOKEN_TYPE = "agentops-grant+jwt"
DEFAULT_TTL = 60
MIN_TTL = 5
MAX_TTL = 300
MAX_GRANTS_PER_DECISION = 5
LEEWAY_SECONDS = 5
AUDIENCE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.:/\-]{0,127}$"


class GrantError(Exception):
    def __init__(self, status_code: int, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


# ----------------------------------------------------------------------
# Keys
# ----------------------------------------------------------------------
def _pem_bytes(value: str) -> bytes:
    text = value.strip().replace("\\n", "\n")
    if "-----BEGIN" in text:
        return text.encode()
    try:
        return base64.b64decode(text, validate=True)
    except ValueError as exc:
        raise ValueError("not a PEM key or base64 of one") from exc


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _raw_public(public: ed25519.Ed25519PublicKey) -> bytes:
    return public.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)


def key_id(public: ed25519.Ed25519PublicKey) -> str:
    return hashlib.sha256(_raw_public(public)).hexdigest()[:16]


@dataclass(frozen=True)
class SigningKey:
    private: ed25519.Ed25519PrivateKey
    kid: str


_KEY_CACHE: dict[str, Any] = {}
_KEY_LOCK = threading.Lock()


def signing_key() -> Optional[SigningKey]:
    raw = os.getenv("AGENTOPS_GRANT_SIGNING_KEY", "").strip()
    if not raw:
        return None
    with _KEY_LOCK:
        cached = _KEY_CACHE.get("signing")
        if cached and cached[0] == raw:
            return cached[1]
        try:
            private = serialization.load_pem_private_key(_pem_bytes(raw), password=None)
        except (ValueError, TypeError) as exc:
            logger.error("AGENTOPS_GRANT_SIGNING_KEY cannot be read; grants are off: %s", exc)
            return None
        if not isinstance(private, ed25519.Ed25519PrivateKey):
            logger.error("AGENTOPS_GRANT_SIGNING_KEY must be an Ed25519 key; grants are off")
            return None
        key = SigningKey(private=private, kid=key_id(private.public_key()))
        _KEY_CACHE["signing"] = (raw, key)
        return key


def _previous_keys() -> list[ed25519.Ed25519PublicKey]:
    raw = os.getenv("AGENTOPS_GRANT_PREVIOUS_KEYS", "").strip()
    keys: list[ed25519.Ed25519PublicKey] = []
    for item in (p for p in raw.split(",") if p.strip()):
        try:
            public = serialization.load_pem_public_key(_pem_bytes(item))
        except (ValueError, TypeError):
            logger.warning("ignoring an unreadable key in AGENTOPS_GRANT_PREVIOUS_KEYS")
            continue
        if isinstance(public, ed25519.Ed25519PublicKey):
            keys.append(public)
    return keys


def public_keys() -> dict[str, ed25519.Ed25519PublicKey]:
    keys: dict[str, ed25519.Ed25519PublicKey] = {}
    current = signing_key()
    if current is not None:
        keys[current.kid] = current.private.public_key()
    for public in _previous_keys():
        keys.setdefault(key_id(public), public)
    return keys


def jwks() -> dict[str, Any]:
    return {
        "keys": [
            {"kty": "OKP", "crv": "Ed25519", "x": _b64url(_raw_public(pub)), "kid": kid, "use": "sig", "alg": ALGORITHM}
            for kid, pub in public_keys().items()
        ]
    }


def issuer() -> str:
    return os.getenv("AGENTOPS_PUBLIC_URL", "").strip().rstrip("/") or "agentops"


def max_decision_age() -> int:
    try:
        return max(30, int(os.getenv("AGENTOPS_GRANT_MAX_DECISION_AGE", "900")))
    except ValueError:
        return 900


def args_digest(args: Optional[dict[str, Any]]) -> Optional[str]:
    """SHA-256 of the RFC 8785 canonical JSON of the arguments (None without arguments)."""
    if args is None:
        return None
    try:
        return hashlib.sha256(canonicalize_json_rfc8785(args)).hexdigest()
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------------
# Issue / verify
# ----------------------------------------------------------------------
def issue(decision: Any, audience: str, ttl_seconds: int = DEFAULT_TTL) -> tuple[str, dict[str, Any]]:
    key = signing_key()
    if key is None:
        raise GrantError(503, "Action grants are not configured on this server (AGENTOPS_GRANT_SIGNING_KEY).")
    ttl = max(MIN_TTL, min(MAX_TTL, int(ttl_seconds)))
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": issuer(),
        "aud": audience,
        "sub": decision.agent_id,
        "tid": decision.tenant_id,
        "act": decision.action,
        "res": decision.resource,
        "did": decision.decision_id,
        "apv": list(decision.approvers or []),
        "iat": now,
        "nbf": now,
        "exp": now + ttl,
        "jti": str(uuid.uuid4()),
    }
    if decision.args_sha256:
        claims["args"] = decision.args_sha256
    token = jwt.encode(claims, key.private, algorithm=ALGORITHM, headers={"kid": key.kid, "typ": TOKEN_TYPE})
    return token, claims


def verify(token: str, audience: str) -> dict[str, Any]:
    """Check signature, type, issuer, audience and time. Raises GrantError(401) if invalid."""
    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise GrantError(401, "Not a valid grant.") from exc
    if header.get("alg") != ALGORITHM or header.get("typ") != TOKEN_TYPE:
        raise GrantError(401, "Not an AgentOps action grant.")
    public = public_keys().get(str(header.get("kid") or ""))
    if public is None:
        raise GrantError(401, "Grant signed with an unknown key.")
    try:
        return jwt.decode(
            token,
            public,
            algorithms=[ALGORITHM],
            audience=audience,
            issuer=issuer(),
            leeway=LEEWAY_SECONDS,
            options={"require": ["exp", "iat", "nbf", "jti", "aud", "iss", "sub"]},
        )
    except jwt.ExpiredSignatureError as exc:
        raise GrantError(401, "Grant expired.") from exc
    except jwt.InvalidAudienceError as exc:
        raise GrantError(401, "Grant is for a different audience.") from exc
    except jwt.PyJWTError as exc:
        raise GrantError(401, "Grant failed verification.") from exc


# ----------------------------------------------------------------------
# Store: memory, plus Postgres (public.guard_grants) when durable mode is on
# ----------------------------------------------------------------------
@dataclass
class GrantRecord:
    jti: str
    tenant_id: str
    decision_id: str
    agent_id: str
    action: str
    audience: str
    args_sha256: Optional[str]
    issued_at: datetime
    expires_at: datetime
    consumed_at: Optional[datetime] = None


class _MemoryGrants:
    def __init__(self) -> None:
        self._items: dict[str, GrantRecord] = {}
        self._lock = threading.Lock()

    def add(self, rec: GrantRecord) -> None:
        with self._lock:
            now = datetime.now(timezone.utc)
            # Drop long-expired grants so memory stays bounded.
            for jti in [j for j, r in self._items.items() if (now - r.expires_at).total_seconds() > 3600]:
                self._items.pop(jti, None)
            self._items[rec.jti] = rec

    def stats(self, tenant_id: str, decision_id: str) -> tuple[int, bool]:
        with self._lock:
            mine = [r for r in self._items.values() if r.tenant_id == tenant_id and r.decision_id == decision_id]
        return len(mine), any(r.consumed_at for r in mine)

    def consume(self, tenant_id: str, jti: str) -> str:
        with self._lock:
            rec = self._items.get(jti)
            if rec is None or rec.tenant_id != tenant_id:
                return "unknown"
            if rec.consumed_at is not None:
                return "used"
            if rec.expires_at <= datetime.now(timezone.utc):
                return "expired"
            if any(
                r.consumed_at for r in self._items.values()
                if r.tenant_id == tenant_id and r.decision_id == rec.decision_id
            ):
                return "decision_used"
            rec.consumed_at = datetime.now(timezone.utc)
            return "ok"


class _PostgresGrants:
    def __init__(self, session_factory: Any) -> None:
        self._session_factory = session_factory

    def add(self, rec: GrantRecord) -> None:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(rec.tenant_id, session_factory=self._session_factory) as session:
            session.execute(
                sa.text(
                    """
                    INSERT INTO public.guard_grants (
                        jti, tenant_id, decision_id, agent_id, action, audience,
                        args_sha256, issued_at, expires_at
                    ) VALUES (
                        CAST(:jti AS uuid), :t, :did, :agent, :action, :aud, :args, :iat, :exp
                    )
                    """
                ),
                {
                    "jti": rec.jti,
                    "t": rec.tenant_id,
                    "did": rec.decision_id,
                    "agent": rec.agent_id,
                    "action": rec.action,
                    "aud": rec.audience,
                    "args": rec.args_sha256,
                    "iat": rec.issued_at,
                    "exp": rec.expires_at,
                },
            )

    def stats(self, tenant_id: str, decision_id: str) -> tuple[int, bool]:
        import sqlalchemy as sa

        from app.db.session import tenant_session

        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                sa.text(
                    "SELECT count(*) AS n, bool_or(consumed_at IS NOT NULL) AS used "
                    "FROM public.guard_grants WHERE tenant_id = :t AND decision_id = :d"
                ),
                {"t": tenant_id, "d": decision_id},
            ).mappings().one()
        return int(row["n"] or 0), bool(row["used"])

    def consume(self, tenant_id: str, jti: str) -> str:
        import sqlalchemy as sa
        from sqlalchemy.exc import IntegrityError

        from app.db.session import tenant_session

        try:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                done = session.execute(
                    sa.text(
                        """
                        UPDATE public.guard_grants SET consumed_at = now()
                        WHERE jti = CAST(:j AS uuid) AND tenant_id = :t
                          AND consumed_at IS NULL AND expires_at > now()
                        RETURNING jti
                        """
                    ),
                    {"j": jti, "t": tenant_id},
                ).first()
        except IntegrityError:
            # Another grant for the same decision was redeemed first (unique partial index).
            return "decision_used"
        if done is not None:
            return "ok"
        with tenant_session(tenant_id, session_factory=self._session_factory) as session:
            row = session.execute(
                sa.text(
                    "SELECT consumed_at, expires_at > now() AS live FROM public.guard_grants "
                    "WHERE jti = CAST(:j AS uuid) AND tenant_id = :t"
                ),
                {"j": jti, "t": tenant_id},
            ).mappings().one_or_none()
        if row is None:
            return "unknown"
        if row["consumed_at"] is not None:
            return "used"
        return "expired" if not row["live"] else "unknown"


class GrantStore:
    """Follows AGENTOPS_GUARD_DURABLE like the decision store."""

    def __init__(self) -> None:
        self._memory = _MemoryGrants()
        self._persistent: Optional[_PostgresGrants] = None
        self._init_lock = threading.Lock()
        self._init_attempted = False

    def _backend(self) -> Any:
        from app.guard.store import _auto_enabled, durable_mode

        mode = durable_mode()
        if mode == "off" or (mode == "auto" and not _auto_enabled()):
            return self._memory
        with self._init_lock:
            if self._persistent is not None:
                return self._persistent
            if self._init_attempted and mode == "auto":
                return self._memory
            self._init_attempted = True
            try:
                import sqlalchemy as sa

                from app.db.session import get_default_session_factory

                factory = get_default_session_factory()
                session = factory()
                try:
                    with session.begin():
                        session.execute(sa.text("SELECT 1 FROM public.guard_grants WHERE false"))
                finally:
                    session.close()
                self._persistent = _PostgresGrants(factory)
            except Exception as exc:  # noqa: BLE001
                if mode == "on":
                    raise
                logger.warning("guard grant store unavailable; using memory only: %s", exc)
                return self._memory
            return self._persistent

    def add(self, rec: GrantRecord) -> None:
        self._backend().add(rec)

    def stats(self, tenant_id: str, decision_id: str) -> tuple[int, bool]:
        return self._backend().stats(tenant_id, decision_id)

    def consume(self, tenant_id: str, jti: str) -> str:
        return self._backend().consume(tenant_id, jti)


GRANTS = GrantStore()

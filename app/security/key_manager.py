
from datetime import datetime, timezone
from enum import StrEnum
from threading import RLock
from typing import Any

from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, ed25519
from pydantic import BaseModel, ConfigDict, Field, field_validator


class KeyStatus(StrEnum):
    ACTIVE = "active"
    REVOKED = "revoked"
    EXPIRED = "expired"


class AllowedAlgorithm(StrEnum):
    EDDSA = "EdDSA"
    ES256 = "ES256"


# Disallowed algorithms explicitly blocked from registration or verification
FORBIDDEN_ALGORITHMS = frozenset({
    "none",
    "HS256",
    "HS384",
    "HS512",
    "RS256",
    "RS384",
    "RS512",
})


class KeyManagerError(Exception):
    """Base error for key manager operations."""


class UnknownSigningKey(KeyManagerError):
    """Raised when a key identifier (kid) is not found."""


class RevokedSigningKey(KeyManagerError):
    """Raised when a requested key has been revoked."""


class ExpiredSigningKey(KeyManagerError):
    """Raised when a requested key has passed its expiration time."""


class KeyOwnershipMismatch(KeyManagerError):
    """Raised when a key does not belong to the claimed issuer, tenant, or agent."""


def load_public_key_from_pem(pem_str: str) -> ed25519.Ed25519PublicKey | ec.EllipticCurvePublicKey:
    """Load and parse an asymmetric public key from PEM string."""
    try:
        key = serialization.load_pem_public_key(pem_str.encode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Invalid public key PEM data: {exc}") from exc

    if not isinstance(key, (ed25519.Ed25519PublicKey, ec.EllipticCurvePublicKey)):
        raise ValueError(
            f"Unsupported public key type: {type(key).__name__}. Only Ed25519 and EC SECP256R1 keys are allowed."
        )

    if isinstance(key, ec.EllipticCurvePublicKey) and not isinstance(key.curve, ec.SECP256R1):
        raise ValueError(
            f"Unsupported EC curve: {type(key.curve).__name__}. Only SECP256R1 (P-256) is supported for ES256."
        )

    return key


def serialize_public_key_to_pem(key: ed25519.Ed25519PublicKey | ec.EllipticCurvePublicKey) -> str:
    """Serialize an asymmetric public key to SubjectPublicKeyInfo PEM string."""
    pem_bytes = key.public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return pem_bytes.decode("utf-8")


class PublicKeyEntry(BaseModel):
    """
    Immutable representation of a registered asymmetric public signing key.

    Bound to a specific issuer, tenant, and agent identity.
    """

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        frozen=True,
        extra="forbid",
    )

    kid: str = Field(min_length=1, max_length=128)
    algorithm: AllowedAlgorithm
    public_key: Any
    public_key_pem: str
    issuer: str = Field(min_length=1, max_length=256)
    tenant_id: str = Field(min_length=1, max_length=128)
    agent_id: str = Field(min_length=1, max_length=128)
    status: KeyStatus = KeyStatus.ACTIVE
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    revoked_at: datetime | None = None
    revocation_reason: str | None = None

    @field_validator("created_at", "expires_at", "revoked_at")
    @classmethod
    def require_tz_aware(cls, value: datetime | None) -> datetime | None:
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise ValueError("All timestamps must be timezone-aware (UTC).")
        return value

    @classmethod
    def create(
        cls,
        *,
        kid: str,
        algorithm: str | AllowedAlgorithm,
        public_key_material: ed25519.Ed25519PublicKey | ec.EllipticCurvePublicKey | str,
        issuer: str,
        tenant_id: str,
        agent_id: str,
        expires_at: datetime,
        created_at: datetime | None = None,
        status: KeyStatus = KeyStatus.ACTIVE,
    ) -> "PublicKeyEntry":
        alg = AllowedAlgorithm(algorithm)

        if isinstance(public_key_material, str):
            parsed_key = load_public_key_from_pem(public_key_material)
            pem_str = public_key_material
        else:
            parsed_key = public_key_material
            pem_str = serialize_public_key_to_pem(public_key_material)

        # Validate algorithm corresponds to public key type
        if alg == AllowedAlgorithm.EDDSA and not isinstance(parsed_key, ed25519.Ed25519PublicKey):
            raise ValueError("Algorithm EdDSA requires an Ed25519 public key.")
        if alg == AllowedAlgorithm.ES256 and not isinstance(parsed_key, ec.EllipticCurvePublicKey):
            raise ValueError("Algorithm ES256 requires an EC SECP256R1 public key.")

        now_utc = created_at or datetime.now(timezone.utc)

        return cls(
            kid=kid,
            algorithm=alg,
            public_key=parsed_key,
            public_key_pem=pem_str,
            issuer=issuer,
            tenant_id=tenant_id,
            agent_id=agent_id,
            status=status,
            created_at=now_utc,
            expires_at=expires_at,
        )


class KeyManager:
    """
    Registry and lifecycle manager for asymmetric public keys.

    Enforces:
    1. Key lookup by kid.
    2. Strict algorithm binding (EdDSA or ES256).
    3. Strict identity binding (issuer, tenant_id, agent_id).
    4. Key status checks (active, revoked, expired).
    5. Safe key rotation (multiple keys per agent/tenant with unique kids).
    """

    def __init__(self) -> None:
        self._keys: dict[str, PublicKeyEntry] = {}
        self._lock = RLock()

    def register_key(self, entry: PublicKeyEntry) -> None:
        """Register a public key entry. Rejects duplicate or conflicting kids."""
        if not isinstance(entry, PublicKeyEntry):
            raise TypeError("entry must be an instance of PublicKeyEntry.")

        with self._lock:
            existing = self._keys.get(entry.kid)
            if existing is not None:
                if existing == entry:
                    return
                raise ValueError(
                    f"A different signing key is already registered with kid '{entry.kid}'."
                )
            self._keys[entry.kid] = entry

    def get_key(self, kid: str) -> PublicKeyEntry:
        """Retrieve a key by kid. Raises UnknownSigningKey if not found."""
        with self._lock:
            entry = self._keys.get(kid)
            if entry is None:
                raise UnknownSigningKey(f"Unknown signing key ID: '{kid}'.")
            return entry

    def verify_key_validity(
        self,
        kid: str,
        tenant_id: str | None = None,
        now: datetime | None = None,
    ) -> PublicKeyEntry:
        """
        Retrieve and verify that a key is currently valid (not revoked, not expired).
        """
        entry = self.get_key(kid)
        current_time = now or datetime.now(timezone.utc)

        if entry.status == KeyStatus.REVOKED or entry.revoked_at is not None:
            raise RevokedSigningKey(
                f"Signing key '{kid}' has been revoked: {entry.revocation_reason or 'No reason provided'}."
            )

        if entry.status == KeyStatus.EXPIRED or entry.expires_at <= current_time:
            raise ExpiredSigningKey(
                f"Signing key '{kid}' expired at {entry.expires_at.isoformat()}."
            )

        return entry

    def validate_key_ownership(
        self,
        *,
        kid: str,
        expected_issuer: str,
        expected_tenant_id: str,
        expected_agent_id: str,
        now: datetime | None = None,
    ) -> PublicKeyEntry:
        """
        Verify key validity and verify that the key belongs to the expected issuer, tenant, and agent.
        """
        entry = self.verify_key_validity(kid, now=now)

        if entry.issuer != expected_issuer:
            raise KeyOwnershipMismatch(
                f"Signing key '{kid}' belongs to issuer '{entry.issuer}', expected '{expected_issuer}'."
            )

        if entry.tenant_id != expected_tenant_id:
            raise KeyOwnershipMismatch(
                f"Signing key '{kid}' belongs to tenant '{entry.tenant_id}', expected '{expected_tenant_id}'."
            )

        if entry.agent_id != expected_agent_id:
            raise KeyOwnershipMismatch(
                f"Signing key '{kid}' belongs to agent '{entry.agent_id}', expected '{expected_agent_id}'."
            )

        return entry

    def revoke_key(
        self,
        kid: str,
        reason: str | None = None,
        now: datetime | None = None,
    ) -> PublicKeyEntry:
        """
        Revoke an active signing key.
        """
        with self._lock:
            entry = self.get_key(kid)
            if entry.status == KeyStatus.REVOKED:
                return entry

            current_time = now or datetime.now(timezone.utc)
            revoked_entry = PublicKeyEntry(
                kid=entry.kid,
                algorithm=entry.algorithm,
                public_key=entry.public_key,
                public_key_pem=entry.public_key_pem,
                issuer=entry.issuer,
                tenant_id=entry.tenant_id,
                agent_id=entry.agent_id,
                status=KeyStatus.REVOKED,
                created_at=entry.created_at,
                expires_at=entry.expires_at,
                revoked_at=current_time,
                revocation_reason=reason or "Revoked by administrator",
            )
            self._keys[kid] = revoked_entry
            return revoked_entry

    def list_keys_for_agent(
        self,
        tenant_id: str,
        agent_id: str,
    ) -> tuple[PublicKeyEntry, ...]:
        """List all registered keys (active, revoked, expired) for a specific agent."""
        with self._lock:
            return tuple(
                k for k in self._keys.values()
                if k.tenant_id == tenant_id and k.agent_id == agent_id
            )

    def clear(self) -> None:
        """Clear all registered keys. For test isolation only."""
        with self._lock:
            self._keys.clear()


class PersistentKeyManager:
    """
    Database-backed KeyManager for AgentOps JWT verification.

    Scoped to a server-configured trusted issuer.
    Resolves public keys and validates credential lifecycle (active, retired grace period,
    revocation, expiration) from the persistent PostgreSQL repository.
    """

    def __init__(
        self,
        session_factory: Any,
        trusted_issuer: str,
        retired_grace_period_seconds: int = 300,
    ) -> None:
        if not trusted_issuer or not trusted_issuer.strip():
            raise ValueError("trusted_issuer must be a non-empty string.")
        if retired_grace_period_seconds < 0:
            raise ValueError("retired_grace_period_seconds cannot be negative.")

        self._session_factory = session_factory
        self._trusted_issuer = trusted_issuer.strip()
        self._retired_grace_period_seconds = retired_grace_period_seconds

    @property
    def trusted_issuer(self) -> str:
        return self._trusted_issuer

    def _convert_record_to_entry(self, record: Any) -> PublicKeyEntry:
        """Convert a database AgentCredentialRecord to PublicKeyEntry."""
        return PublicKeyEntry.create(
            kid=record.kid,
            algorithm=record.algorithm,
            public_key_material=record.public_key_pem,
            issuer=record.issuer,
            tenant_id=record.tenant_id,
            agent_id=record.agent_id,
            expires_at=record.expires_at,
            created_at=record.created_at,
            status=KeyStatus(record.status) if record.status in ("active", "revoked", "expired") else KeyStatus.ACTIVE,
        )

    def get_key(self, kid: str, tenant_id: str | None = None) -> PublicKeyEntry:
        """Retrieve a credential record by kid under the trusted issuer."""
        from app.db.agent_repository import AgentRepository
        from app.db.session import tenant_session

        if tenant_id:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                repo = AgentRepository(session)
                record = repo.get_credential_by_kid(self._trusted_issuer, kid)
                if record is None:
                    raise UnknownSigningKey(
                        f"Unknown signing key ID: '{kid}' under issuer '{self._trusted_issuer}'."
                    )
                return self._convert_record_to_entry(record)
        else:
            session = self._session_factory()
            try:
                repo = AgentRepository(session)
                record = repo.lookup_public_credential(self._trusted_issuer, kid)
                if record is None:
                    raise UnknownSigningKey(
                        f"Unknown signing key ID: '{kid}' under issuer '{self._trusted_issuer}'."
                    )
                return self._convert_record_to_entry(record)
            finally:
                session.close()

    def verify_key_validity(
        self,
        kid: str,
        tenant_id: str | None = None,
        now: datetime | None = None,
    ) -> PublicKeyEntry:
        """
        Retrieve and verify credential lifecycle validity from the persistent repository.
        Enforces revocation, expiration, and retired grace-period policies.
        """
        from datetime import timedelta
        from app.db.agent_repository import AgentRepository
        from app.db.session import tenant_session

        current_time = now or datetime.now(timezone.utc)

        def _evaluate_record(record: Any) -> PublicKeyEntry:
            if record is None:
                raise UnknownSigningKey(
                    f"Unknown signing key ID: '{kid}' under issuer '{self._trusted_issuer}'."
                )

            # 1. Immediate rejection for revoked keys
            if record.status == "revoked":
                raise RevokedSigningKey(f"Signing key '{kid}' has been revoked.")

            # 2. Expiration rejection
            if record.status == "expired" or record.expires_at <= current_time:
                raise ExpiredSigningKey(
                    f"Signing key '{kid}' expired at {record.expires_at.isoformat()}."
                )

            # 3. Retired key grace-period handling
            if record.status == "retired":
                retired_at = record.revoked_at or record.created_at
                grace_limit = retired_at + timedelta(seconds=self._retired_grace_period_seconds)
                if current_time > grace_limit:
                    raise ExpiredSigningKey(
                        f"Signing key '{kid}' is retired and verification grace period expired at {grace_limit.isoformat()}."
                    )

            # 4. Active key not_before check
            if record.status == "active" and record.not_before > current_time:
                raise KeyManagerError(f"Signing key '{kid}' is not valid yet.")

            return self._convert_record_to_entry(record)

        if tenant_id:
            with tenant_session(tenant_id, session_factory=self._session_factory) as session:
                repo = AgentRepository(session)
                record = repo.get_credential_by_kid(self._trusted_issuer, kid)
                return _evaluate_record(record)
        else:
            session = self._session_factory()
            try:
                repo = AgentRepository(session)
                record = repo.lookup_public_credential(self._trusted_issuer, kid)
                return _evaluate_record(record)
            finally:
                session.close()

    def validate_key_ownership(
        self,
        *,
        kid: str,
        expected_issuer: str,
        expected_tenant_id: str,
        expected_agent_id: str,
        now: datetime | None = None,
    ) -> PublicKeyEntry:
        """Verify key validity and confirm matching issuer, tenant, and agent ownership."""
        entry = self.verify_key_validity(kid, tenant_id=None, now=now)

        if entry.issuer != expected_issuer:
            raise KeyOwnershipMismatch(
                f"Signing key '{kid}' belongs to issuer '{entry.issuer}', expected '{expected_issuer}'."
            )

        if entry.tenant_id != expected_tenant_id:
            raise KeyOwnershipMismatch(
                f"Signing key '{kid}' belongs to tenant '{entry.tenant_id}', expected '{expected_tenant_id}'."
            )

        if entry.agent_id != expected_agent_id:
            raise KeyOwnershipMismatch(
                f"Signing key '{kid}' belongs to agent '{entry.agent_id}', expected '{expected_agent_id}'."
            )

        return entry

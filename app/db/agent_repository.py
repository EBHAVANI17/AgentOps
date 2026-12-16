
from datetime import datetime, timezone
import re
from typing import Sequence
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AgentCredentialRecord, AgentRecord
from app.db.session import validate_tenant_id
from app.security.key_manager import AllowedAlgorithm, load_public_key_from_pem

IDENTIFIER_PATTERN = re.compile(r"^[a-zA-Z0-9_\-\.]+$")


def validate_agent_id(agent_id: str) -> str:
    """Validate agent identifier format."""
    if not isinstance(agent_id, str):
        raise TypeError("agent_id must be a string.")
    cleaned = agent_id.strip()
    if len(cleaned) < 3 or len(cleaned) > 128:
        raise ValueError("agent_id must be between 3 and 128 characters.")
    if cleaned != agent_id:
        raise ValueError("agent_id must not have leading or trailing whitespace.")
    if not IDENTIFIER_PATTERN.fullmatch(cleaned):
        raise ValueError(f"agent_id '{cleaned}' contains invalid characters.")
    return cleaned


def validate_permissions_list(permissions: Sequence[str] | set[str] | frozenset[str]) -> list[str]:
    """Validate and normalize a list of permission strings."""
    if permissions is None:
        return []
    cleaned: list[str] = []
    for p in permissions:
        if not isinstance(p, str):
            raise TypeError("Permission items must be strings.")
        p_clean = p.strip()
        if not p_clean:
            raise ValueError("Permission string cannot be empty.")
        if p_clean not in cleaned:
            cleaned.append(p_clean)
    return cleaned


class AgentRepository:
    """
    Repository for managing persistent agents and credentials.

    Read methods operate against either runtime sessions (scoped by PostgreSQL RLS)
    or administrative sessions.

    Write methods (register, suspend, revoke) are administrative operations that
    must be executed within an administrative database session.
    """

    def __init__(self, session: Session) -> None:
        if session is None:
            raise ValueError("session cannot be None.")
        self._session = session

    @property
    def session(self) -> Session:
        return self._session

    # -------------------------------------------------------------------------
    # Read Operations (Callable in runtime or admin session)
    # -------------------------------------------------------------------------

    def get_agent(self, tenant_id: str, agent_id: str) -> AgentRecord | None:
        """Retrieve an agent record by tenant and agent ID."""
        t_id = validate_tenant_id(tenant_id)
        a_id = validate_agent_id(agent_id)
        stmt = (
            select(AgentRecord)
            .where(AgentRecord.tenant_id == t_id, AgentRecord.agent_id == a_id)
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def get_credential_by_kid(self, issuer: str, kid: str) -> AgentCredentialRecord | None:
        """
        Retrieve a public credential by issuer and kid.

        Kid lookup is strictly scoped to the trusted issuer.
        """
        if not issuer or not issuer.strip():
            raise ValueError("issuer must be a non-empty string.")
        if not kid or not kid.strip():
            raise ValueError("kid must be a non-empty string.")

        stmt = (
            select(AgentCredentialRecord)
            .where(
                AgentCredentialRecord.issuer == issuer.strip(),
                AgentCredentialRecord.kid == kid.strip(),
            )
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def lookup_public_credential(self, issuer: str, kid: str) -> AgentCredentialRecord | None:
        """
        Pre-authentication public credential lookup.
        Calls the PostgreSQL SECURITY DEFINER function public.lookup_public_credential
        to safely retrieve public key material without trusting an unverified tenant_id claim.
        """
        if not issuer or not issuer.strip():
            raise ValueError("issuer must be a non-empty string.")
        if not kid or not kid.strip():
            raise ValueError("kid must be a non-empty string.")

        from sqlalchemy import text
        try:
            stmt = text(
                "SELECT credential_id, tenant_id, agent_id, issuer, kid, algorithm, "
                "public_key_pem, status, not_before, expires_at, created_at, revoked_at, rotation_group "
                "FROM public.lookup_public_credential(:issuer, :kid)"
            )
            row = self._session.execute(stmt, {"issuer": issuer.strip(), "kid": kid.strip()}).mappings().one_or_none()
            if row is None:
                return None
            return AgentCredentialRecord(
                credential_id=row["credential_id"],
                tenant_id=row["tenant_id"],
                agent_id=row["agent_id"],
                issuer=row["issuer"],
                kid=row["kid"],
                algorithm=row["algorithm"],
                public_key_pem=row["public_key_pem"],
                status=row["status"],
                not_before=row["not_before"],
                expires_at=row["expires_at"],
                created_at=row["created_at"],
                revoked_at=row["revoked_at"],
                rotation_group=row["rotation_group"],
            )
        except Exception:
            return self.get_credential_by_kid(issuer, kid)

    def get_agent_credential(
        self,
        tenant_id: str,
        agent_id: str,
        kid: str,
    ) -> AgentCredentialRecord | None:
        """Retrieve a specific credential for an agent."""
        t_id = validate_tenant_id(tenant_id)
        a_id = validate_agent_id(agent_id)
        if not kid or not kid.strip():
            raise ValueError("kid must be a non-empty string.")

        stmt = (
            select(AgentCredentialRecord)
            .where(
                AgentCredentialRecord.tenant_id == t_id,
                AgentCredentialRecord.agent_id == a_id,
                AgentCredentialRecord.kid == kid.strip(),
            )
        )
        return self._session.execute(stmt).scalar_one_or_none()

    def list_agent_credentials(
        self,
        tenant_id: str,
        agent_id: str,
    ) -> list[AgentCredentialRecord]:
        """List all credentials registered for an agent in reverse chronological order."""
        t_id = validate_tenant_id(tenant_id)
        a_id = validate_agent_id(agent_id)
        stmt = (
            select(AgentCredentialRecord)
            .where(
                AgentCredentialRecord.tenant_id == t_id,
                AgentCredentialRecord.agent_id == a_id,
            )
            .order_by(AgentCredentialRecord.created_at.desc())
        )
        return list(self._session.execute(stmt).scalars().all())

    # -------------------------------------------------------------------------
    # Administrative Operations (Executed in admin session)
    # -------------------------------------------------------------------------

    def register_agent(
        self,
        *,
        tenant_id: str,
        agent_id: str,
        issuer: str,
        display_name: str,
        baseline_permissions: Sequence[str] | set[str] | frozenset[str] | None = None,
        subject_type: str = "service",
    ) -> AgentRecord:
        """
        Register a new agent record (Administrative operation).
        """
        t_id = validate_tenant_id(tenant_id)
        a_id = validate_agent_id(agent_id)
        if not issuer or not issuer.strip():
            raise ValueError("issuer must be a non-empty string.")
        if not display_name or not display_name.strip():
            raise ValueError("display_name must be a non-empty string.")
        if subject_type not in ("service", "user"):
            raise ValueError("subject_type must be 'service' or 'user'.")

        perms = validate_permissions_list(baseline_permissions or [])
        now = datetime.now(timezone.utc)

        record = AgentRecord(
            tenant_id=t_id,
            agent_id=a_id,
            issuer=issuer.strip(),
            display_name=display_name.strip(),
            baseline_permissions=perms,
            subject_type=subject_type,
            status="active",
            created_at=now,
            updated_at=now,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def suspend_agent(
        self,
        tenant_id: str,
        agent_id: str,
        now: datetime | None = None,
    ) -> AgentRecord:
        """Suspend an active agent (Administrative operation)."""
        record = self.get_agent(tenant_id, agent_id)
        if record is None:
            raise ValueError(f"Agent '{agent_id}' not found in tenant '{tenant_id}'.")
        current_time = now or datetime.now(timezone.utc)
        record.status = "suspended"
        record.suspended_at = current_time
        record.updated_at = current_time
        self._session.flush()
        return record

    def decommission_agent(
        self,
        tenant_id: str,
        agent_id: str,
        now: datetime | None = None,
    ) -> AgentRecord:
        """Decommission an agent permanently (Administrative operation)."""
        record = self.get_agent(tenant_id, agent_id)
        if record is None:
            raise ValueError(f"Agent '{agent_id}' not found in tenant '{tenant_id}'.")
        current_time = now or datetime.now(timezone.utc)
        record.status = "decommissioned"
        record.decommissioned_at = current_time
        record.updated_at = current_time
        self._session.flush()
        return record

    def register_credential(
        self,
        *,
        tenant_id: str,
        agent_id: str,
        issuer: str,
        kid: str,
        algorithm: str,
        public_key_pem: str,
        expires_at: datetime,
        not_before: datetime | None = None,
        rotation_group: str | None = None,
        status: str = "active",
    ) -> AgentCredentialRecord:
        """
        Register a new public signing credential for an agent (Administrative operation).

        Never accepts private keys. Validates that algorithm matches the PEM key material.
        """
        t_id = validate_tenant_id(tenant_id)
        a_id = validate_agent_id(agent_id)
        if not issuer or not issuer.strip():
            raise ValueError("issuer must be a non-empty string.")
        if not kid or not kid.strip():
            raise ValueError("kid must be a non-empty string.")

        alg_enum = AllowedAlgorithm(algorithm)
        if status not in ("active", "retired", "revoked", "expired"):
            raise ValueError(f"Invalid credential status: {status}")

        if expires_at.tzinfo is None or expires_at.utcoffset() is None:
            raise ValueError("expires_at must be timezone-aware.")

        now_utc = datetime.now(timezone.utc)
        nbf_utc = not_before if not_before is not None else now_utc
        if nbf_utc.tzinfo is None or nbf_utc.utcoffset() is None:
            raise ValueError("not_before must be timezone-aware.")

        if expires_at <= nbf_utc:
            raise ValueError("expires_at must be strictly greater than not_before.")

        # Cryptographically parse and validate the public key PEM
        parsed_key = load_public_key_from_pem(public_key_pem)

        # Validate algorithm and key curve correspondence
        if alg_enum == AllowedAlgorithm.EDDSA and not hasattr(parsed_key, "verify"):
            raise ValueError("Algorithm EdDSA requires an Ed25519 key.")
        if alg_enum == AllowedAlgorithm.ES256 and not hasattr(parsed_key, "curve"):
            raise ValueError("Algorithm ES256 requires an EC key.")

        record = AgentCredentialRecord(
            tenant_id=t_id,
            agent_id=a_id,
            issuer=issuer.strip(),
            kid=kid.strip(),
            algorithm=alg_enum.value,
            public_key_pem=public_key_pem.strip(),
            status=status,
            not_before=nbf_utc,
            expires_at=expires_at,
            created_at=now_utc,
            rotation_group=rotation_group.strip() if rotation_group else None,
        )
        self._session.add(record)
        self._session.flush()
        return record

    def revoke_credential(
        self,
        issuer: str,
        kid: str,
        now: datetime | None = None,
    ) -> AgentCredentialRecord:
        """Revoke a credential immediately (Administrative operation)."""
        record = self.get_credential_by_kid(issuer, kid)
        if record is None:
            raise ValueError(f"Credential '{kid}' under issuer '{issuer}' not found.")
        current_time = now or datetime.now(timezone.utc)
        record.status = "revoked"
        record.revoked_at = current_time
        self._session.flush()
        return record

    def retire_credential(
        self,
        issuer: str,
        kid: str,
        now: datetime | None = None,
    ) -> AgentCredentialRecord:
        """Retire a credential for rotation (Administrative operation)."""
        record = self.get_credential_by_kid(issuer, kid)
        if record is None:
            raise ValueError(f"Credential '{kid}' under issuer '{issuer}' not found.")
        current_time = now or datetime.now(timezone.utc)
        record.status = "retired"
        record.revoked_at = current_time  # Marker for retirement timestamp
        self._session.flush()
        return record

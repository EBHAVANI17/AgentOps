
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.db.agent_repository import AgentRepository
from app.db.session import get_default_session_factory, tenant_session
from app.security.identity import AgentIdentity
from app.security.jwt import VerifiedToken


class IdentityResolutionError(Exception):
    """Base exception for identity resolution failures."""


class AgentNotFoundError(IdentityResolutionError):
    """Raised when the agent record does not exist in the tenant registry."""


class AgentSuspendedError(IdentityResolutionError):
    """Raised when the agent is currently in a suspended lifecycle state."""


class AgentDecommissionedError(IdentityResolutionError):
    """Raised when the agent has been permanently decommissioned."""


class AgentInactiveError(IdentityResolutionError):
    """Raised when the agent is not in an active lifecycle state."""


class CredentialNotFoundError(IdentityResolutionError):
    """Raised when the credential matching the verified token is not registered."""


class CredentialRevokedError(IdentityResolutionError):
    """Raised when the credential has been revoked."""


class CredentialExpiredError(IdentityResolutionError):
    """Raised when the credential has passed its expiration time."""


class CredentialRetiredError(IdentityResolutionError):
    """Raised when a retired credential's verification grace period has expired."""


class CredentialOwnershipMismatchError(IdentityResolutionError):
    """Raised when the credential is bound to a different agent or tenant."""


class TenantMismatchError(IdentityResolutionError):
    """Raised when tenant claims do not match the authoritative registry record."""


class IssuerMismatchError(IdentityResolutionError):
    """Raised when issuer claims do not match the authoritative registry record."""


class RegistryDatabaseError(IdentityResolutionError):
    """Raised when a database error occurs during identity resolution."""


class IdentityResolver:
    """
    Authoritative identity resolution boundary for AgentOps.

    Translates a cryptographically verified token into a trusted, immutable AgentIdentity.
    Enforces:
    1. Agent existence and lifecycle status in the persistent registry (active only).
    2. Tenant and issuer match against server-side records.
    3. Credential existence and lifecycle state (not revoked, not expired, grace period).
    4. Authoritative server-side permissions from public.agents.baseline_permissions.
       Token-supplied permission claims are never trusted or applied.
    """

    def __init__(
        self,
        session_factory: sessionmaker[Session] | None = None,
        retired_grace_period_seconds: int = 300,
    ) -> None:
        if retired_grace_period_seconds < 0:
            raise ValueError("retired_grace_period_seconds cannot be negative.")

        self._session_factory = (
            session_factory
            if session_factory is not None
            else get_default_session_factory()
        )
        self._retired_grace_period_seconds = retired_grace_period_seconds

    def resolve_identity(
        self,
        verified_token: VerifiedToken,
        now: datetime | None = None,
    ) -> AgentIdentity:
        """
        Resolve and return a trusted AgentIdentity from a VerifiedToken.
        """
        if not isinstance(verified_token, VerifiedToken):
            raise TypeError(
                f"Expected VerifiedToken, got {type(verified_token).__name__}. "
                "Unverified tokens or raw dictionaries cannot be resolved."
            )

        current_time = now or datetime.now(timezone.utc)

        try:
            with tenant_session(
                tenant_id=verified_token.tenant_id,
                session_factory=self._session_factory,
            ) as session:
                repo = AgentRepository(session)

                # 1. Fetch persistent agent record scoped by tenant RLS
                agent = repo.get_agent(
                    tenant_id=verified_token.tenant_id,
                    agent_id=verified_token.agent_id,
                )

                if agent is None:
                    raise AgentNotFoundError(
                        f"Agent '{verified_token.agent_id}' is not registered in tenant '{verified_token.tenant_id}'."
                    )

                # 2. Verify issuer consistency
                if agent.issuer != verified_token.issuer:
                    raise IssuerMismatchError(
                        f"Agent '{agent.agent_id}' issuer '{agent.issuer}' does not match token issuer '{verified_token.issuer}'."
                    )

                # 3. Enforce agent lifecycle status
                if agent.status == "suspended":
                    raise AgentSuspendedError(
                        f"Agent '{agent.agent_id}' is currently suspended and cannot execute operations."
                    )
                if agent.status == "decommissioned":
                    raise AgentDecommissionedError(
                        f"Agent '{agent.agent_id}' has been permanently decommissioned."
                    )
                if agent.status != "active":
                    raise AgentInactiveError(
                        f"Agent '{agent.agent_id}' is not active (current status: '{agent.status}')."
                    )

                # 4. Fetch persistent credential record
                credential = repo.get_agent_credential(
                    tenant_id=verified_token.tenant_id,
                    agent_id=verified_token.agent_id,
                    kid=verified_token.key_id,
                )

                if credential is None:
                    raise CredentialNotFoundError(
                        f"Signing key '{verified_token.key_id}' is not registered for agent '{agent.agent_id}' in tenant '{agent.tenant_id}'."
                    )

                if credential.issuer != verified_token.issuer:
                    raise CredentialOwnershipMismatchError(
                        f"Credential '{credential.kid}' issuer '{credential.issuer}' does not match token issuer '{verified_token.issuer}'."
                    )

                # 5. Enforce credential lifecycle status
                if credential.status == "revoked" or credential.revoked_at is not None:
                    raise CredentialRevokedError(
                        f"Credential '{credential.kid}' for agent '{agent.agent_id}' has been revoked."
                    )

                if credential.status == "expired" or credential.expires_at <= current_time:
                    raise CredentialExpiredError(
                        f"Credential '{credential.kid}' for agent '{agent.agent_id}' expired at {credential.expires_at.isoformat()}."
                    )

                if credential.status == "retired":
                    retired_at = credential.revoked_at or credential.created_at
                    grace_limit = retired_at + timedelta(seconds=self._retired_grace_period_seconds)
                    if current_time > grace_limit:
                        raise CredentialRetiredError(
                            f"Credential '{credential.kid}' is retired and verification grace period expired at {grace_limit.isoformat()}."
                        )

                if credential.not_before > current_time:
                    raise CredentialExpiredError(
                        f"Credential '{credential.kid}' is not valid yet (not_before: {credential.not_before.isoformat()})."
                    )

                # 6. Authoritative server-side permissions ONLY
                # Token-supplied claims (in untrusted_claims) are completely ignored.
                authoritative_permissions = frozenset(agent.baseline_permissions or [])

                # 7. Construct and return trusted AgentIdentity
                return AgentIdentity(
                    agent_id=agent.agent_id,
                    tenant_id=agent.tenant_id,
                    issuer=agent.issuer,
                    subject_type=agent.subject_type,
                    permissions=authoritative_permissions,
                )

        except (SQLAlchemyError, DBAPIError) as exc:
            raise RegistryDatabaseError(
                f"Database error during identity resolution: {exc}"
            ) from exc

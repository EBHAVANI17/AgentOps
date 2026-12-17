"""
FastAPI Authentication and Authorization Dependencies for AgentOps.

Implements the strict multi-stage identity resolution pipeline:
1. Extract Bearer token via HTTPBearer.
2. Verify token cryptographically via JwtVerifier (safe pre-auth key lookup).
3. Resolve persistent AgentIdentity via IdentityResolver under tenant RLS.
4. Establish request-scoped trusted identity context.
5. Authorize access via authoritative server-side permissions (fail-closed).
"""

import logging
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.db.session import get_default_session_factory
from app.security.identity import AgentIdentity
from app.security.identity_resolver import (
    IdentityResolutionError,
    IdentityResolver,
    RegistryDatabaseError,
)
from app.security.jwt import AuthenticationError, JwtVerifier, VerifiedToken
from app.security.key_manager import PersistentKeyManager
from app.security.settings import expected_audience as configured_audience
from app.security.settings import trusted_issuer as configured_trusted_issuer

logger = logging.getLogger("agentops.security")

# HTTPBearer with auto_error=False allows returning custom 401 responses with WWW-Authenticate header
security_scheme = HTTPBearer(auto_error=False)

# Module-level singletons for dependency injection
_default_jwt_verifier: JwtVerifier | None = None
_default_identity_resolver: IdentityResolver | None = None


def get_jwt_verifier() -> JwtVerifier:
    """Dependency provider for JwtVerifier. Configured from environment."""
    global _default_jwt_verifier
    if _default_jwt_verifier is None:
        trusted_issuer = configured_trusted_issuer()
        trusted_audience = configured_audience()
        runtime_factory = get_default_session_factory()
        pkm = PersistentKeyManager(
            session_factory=runtime_factory,
            trusted_issuer=trusted_issuer,
            retired_grace_period_seconds=300,
        )
        _default_jwt_verifier = JwtVerifier(
            key_manager=pkm,
            expected_issuer=trusted_issuer,
            expected_audience=trusted_audience,
        )
    return _default_jwt_verifier


def get_identity_resolver() -> IdentityResolver:
    """Dependency provider for IdentityResolver. Uses runtime session factory."""
    global _default_identity_resolver
    if _default_identity_resolver is None:
        runtime_factory = get_default_session_factory()
        _default_identity_resolver = IdentityResolver(
            session_factory=runtime_factory,
            retired_grace_period_seconds=300,
        )
    return _default_identity_resolver


def get_bearer_token(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(security_scheme)],
) -> str:
    """
    Validates the Authorization header shape and returns the raw Bearer token.

    Runs before the verifier and resolver dependencies (which open database
    sessions), so a missing or malformed header is always a 401, even when the
    registry database is unreachable.
    """
    # Inspect raw header first to provide explicit scheme error if not Bearer
    auth_header = request.headers.get("authorization")
    if auth_header:
        scheme, _, _ = auth_header.partition(" ")
        if scheme.lower() != "bearer":
            logger.warning("Authentication rejected: Invalid authentication scheme '%s'.", scheme)
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication scheme. Bearer scheme is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    if credentials is None:
        logger.warning("Authentication rejected: Missing or empty Authorization header.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or empty Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if credentials.scheme.lower() != "bearer":
        logger.warning("Authentication rejected: Invalid authentication scheme '%s'.", credentials.scheme)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication scheme. Bearer scheme is required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = credentials.credentials
    if not token or not token.strip():
        logger.warning("Authentication rejected: Empty Bearer token value.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or empty Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return token


def get_current_agent(
    request: Request,
    # Declared first: FastAPI resolves dependencies in order, so header checks
    # reject bad requests before the DB-backed verifier/resolver are built.
    token: Annotated[str, Depends(get_bearer_token)],
    verifier: Annotated[JwtVerifier, Depends(get_jwt_verifier)],
    resolver: Annotated[IdentityResolver, Depends(get_identity_resolver)],
) -> AgentIdentity:
    """
    Authoritative FastAPI authentication dependency for AgentOps.

    Extracts Bearer token, cryptographically verifies asymmetric signature,
    and resolves authoritative AgentIdentity from the persistent registry.

    Never constructs AgentIdentity from unverified request parameters or JWT claims.
    """
    # 1. Cryptographic token verification (Safe pre-authentication public key lookup)
    try:
        verified_token: VerifiedToken = verifier.verify_token(token)
    except AuthenticationError as exc:
        logger.warning(
            "Authentication rejected during JWT verification: error_type=%s, reason=%s",
            type(exc).__name__,
            str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except Exception as exc:
        logger.error("Unexpected error during JWT verification: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # 2. Authoritative persistent identity resolution (Tenant-scoped under PostgreSQL RLS)
    try:
        identity: AgentIdentity = resolver.resolve_identity(verified_token)
    except RegistryDatabaseError as exc:
        logger.error("Authentication registry database unavailable: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication registry service temporarily unavailable.",
        ) from exc
    except IdentityResolutionError as exc:
        logger.warning(
            "Authentication rejected during identity resolution: agent_id=%s, tenant_id=%s, error_type=%s, reason=%s",
            verified_token.agent_id,
            verified_token.tenant_id,
            type(exc).__name__,
            str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except Exception as exc:
        logger.error("Unexpected error during identity resolution: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    # 3. Request-scoped trusted context binding
    request.state.identity = identity
    request.state.tenant_id = identity.tenant_id

    logger.info(
        "Authentication succeeded: agent_id=%s, tenant_id=%s, kid=%s",
        identity.agent_id,
        identity.tenant_id,
        verified_token.key_id,
    )

    return identity


def get_current_tenant_id(
    identity: Annotated[AgentIdentity, Depends(get_current_agent)],
) -> str:
    """Extract and return the cryptographically verified and registered tenant ID."""
    return identity.tenant_id


def require_permissions(*required_permissions: str):
    """
    Factory creating a FastAPI authorization dependency.

    Evaluates permissions authoritatively against the trusted AgentIdentity.
    Fails closed with HTTP 403 Forbidden if any required permission is missing.
    """
    clean_permissions = [p.strip() for p in required_permissions if p and p.strip()]

    def _permission_checker(
        identity: Annotated[AgentIdentity, Depends(get_current_agent)],
    ) -> AgentIdentity:
        missing = [p for p in clean_permissions if p not in identity.permissions]
        if missing:
            logger.warning(
                "Authorization denied: agent_id=%s, tenant_id=%s, missing_permissions=%s",
                identity.agent_id,
                identity.tenant_id,
                missing,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Forbidden: Insufficient agent permissions.",
            )
        return identity

    return _permission_checker

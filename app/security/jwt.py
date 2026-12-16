
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import jwt
from jwt.exceptions import (
    DecodeError,
    ExpiredSignatureError,
    ImmatureSignatureError,
    InvalidAlgorithmError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidKeyError,
    InvalidSignatureError,
    InvalidTokenError,
    MissingRequiredClaimError,
)
from pydantic import BaseModel, ConfigDict, Field

from app.security.key_manager import (
    AllowedAlgorithm,
    ExpiredSigningKey as KMExpiredSigningKey,
    FORBIDDEN_ALGORITHMS,
    KeyManager,
    KeyOwnershipMismatch,
    PublicKeyEntry,
    RevokedSigningKey as KMRevokedSigningKey,
    UnknownSigningKey as KMUnknownSigningKey,
)


class AuthenticationError(Exception):
    """Base exception for all authentication and token verification failures."""


class InvalidToken(AuthenticationError):
    """Raised when a token format is invalid, malformed, or unparseable."""


class ExpiredToken(AuthenticationError):
    """Raised when a token has expired."""


class InvalidSignature(AuthenticationError):
    """Raised when cryptographic signature verification fails."""


class UnknownSigningKey(AuthenticationError):
    """Raised when the key identifier (kid) is not recognized."""


class RevokedSigningKey(AuthenticationError):
    """Raised when the signing key has been explicitly revoked."""


class ExpiredSigningKey(AuthenticationError):
    """Raised when the signing key has passed its expiration time."""


class InvalidIssuer(AuthenticationError):
    """Raised when the token issuer (iss) is untrusted or does not match expectations."""


class InvalidAudience(AuthenticationError):
    """Raised when the token audience (aud) does not match the service audience."""


class InvalidAgentIdentity(AuthenticationError):
    """Raised when agent or tenant claims do not match key ownership or are invalid."""


class InvalidTokenClaims(AuthenticationError):
    """Raised when required claims are missing, ill-formed, or violate constraints."""


class AlgorithmMismatchError(AuthenticationError):
    """Raised when an algorithm is disallowed, substituted, or mismatches the key."""


ALLOWED_ALGORITHMS = frozenset({AllowedAlgorithm.EDDSA.value, AllowedAlgorithm.ES256.value})


class VerifiedToken(BaseModel):
    """
    Cryptographically verified token claims.

    Important Security Rule:
    Permissions included in `untrusted_claims` are NOT trusted by the platform.
    Effective permissions must be resolved independently from the persistent agent registry
    and authorization policy by the identity resolver.
    """

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    agent_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=128)
    issuer: str = Field(min_length=1, max_length=256)
    audience: str = Field(min_length=1, max_length=256)
    key_id: str = Field(min_length=1, max_length=128)
    algorithm: str = Field(min_length=1, max_length=32)
    jti: str = Field(min_length=1, max_length=128)
    issued_at: datetime
    not_before: datetime
    expires_at: datetime
    untrusted_claims: dict[str, Any] = Field(default_factory=dict)


class JwtVerifier:
    """
    Strict asymmetric JWT verifier for AgentOps.

    Enforces:
    1. Allowed asymmetric algorithms only (EdDSA, ES256). Explicitly rejects symmetric/none.
    2. Exact key lookup via KeyManager using the header 'kid'.
    3. Strict algorithm matching: token header alg must match registered key algorithm.
    4. Key validity checks (not revoked, not expired).
    5. Key ownership binding: verified claims (iss, tenant_id, sub) must match key registration.
    6. Strict claims validation: iss, aud, exp, nbf, iat, sub, jti, tenant_id.
    7. Configurable clock-skew leeway (default: 30 seconds).
    8. Permissions from token are never marked as trusted.
    """

    def __init__(
        self,
        key_manager: KeyManager,
        expected_issuer: str,
        expected_audience: str,
        leeway_seconds: int = 30,
    ) -> None:
        if not expected_issuer or not expected_issuer.strip():
            raise ValueError("expected_issuer must be a non-empty string.")
        if not expected_audience or not expected_audience.strip():
            raise ValueError("expected_audience must be a non-empty string.")
        if leeway_seconds < 0:
            raise ValueError("leeway_seconds cannot be negative.")

        self._key_manager = key_manager
        self._expected_issuer = expected_issuer
        self._expected_audience = expected_audience
        self._leeway_seconds = leeway_seconds

    @property
    def expected_issuer(self) -> str:
        return self._expected_issuer

    @property
    def expected_audience(self) -> str:
        return self._expected_audience

    def verify_token(
        self,
        token: str,
        tenant_id: str | None = None,
        now: datetime | None = None,
    ) -> VerifiedToken:
        """
        Verify an incoming JWT token string and return a VerifiedToken.
        """
        if not isinstance(token, str) or not token.strip():
            raise InvalidToken("Token must be a non-empty string.")

        # 1. Extract unverified header to obtain algorithm and kid
        try:
            unverified_header = jwt.get_unverified_header(token)
        except Exception as exc:
            raise InvalidToken(f"Malformed token header: {exc}") from exc

        if not isinstance(unverified_header, dict):
            raise InvalidToken("Invalid token header format.")

        header_alg = unverified_header.get("alg")
        if not header_alg:
            raise InvalidTokenClaims("Token header is missing 'alg'.")

        # Reject forbidden or unallowed algorithms immediately
        if header_alg in FORBIDDEN_ALGORITHMS or header_alg not in ALLOWED_ALGORITHMS:
            raise AlgorithmMismatchError(
                f"Algorithm '{header_alg}' is not permitted. Only EdDSA and ES256 are allowed."
            )

        kid = unverified_header.get("kid")
        if not kid or not isinstance(kid, str) or not kid.strip():
            raise InvalidTokenClaims("Token header is missing or has empty 'kid'.")

        # 2. Retrieve key from KeyManager and verify validity
        # Important Security Rule: Never parse unverified payload claims (such as tenant_id)
        # to establish database context before cryptographic signature verification.
        current_time = now or datetime.now(timezone.utc)
        try:
            key_entry: PublicKeyEntry = self._key_manager.verify_key_validity(
                kid, tenant_id=tenant_id, now=current_time
            )
        except KMUnknownSigningKey as exc:
            raise UnknownSigningKey(str(exc)) from exc
        except KMRevokedSigningKey as exc:
            raise RevokedSigningKey(str(exc)) from exc
        except KMExpiredSigningKey as exc:
            raise ExpiredSigningKey(str(exc)) from exc

        # 3. Verify algorithm binding: header algorithm must match registered key algorithm
        if key_entry.algorithm.value != header_alg:
            raise AlgorithmMismatchError(
                f"Token algorithm '{header_alg}' does not match registered key algorithm '{key_entry.algorithm.value}'."
            )

        # 4. Perform cryptographic signature and standard claim validation via PyJWT
        try:
            decoded_payload = jwt.decode(
                token,
                key=key_entry.public_key,
                algorithms=[header_alg],
                issuer=self._expected_issuer,
                audience=self._expected_audience,
                leeway=self._leeway_seconds,
                options={
                    "require": ["exp", "nbf", "iat", "iss", "aud", "sub", "jti"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except ExpiredSignatureError as exc:
            raise ExpiredToken(f"Token has expired: {exc}") from exc
        except ImmatureSignatureError as exc:
            raise InvalidTokenClaims(f"Token not valid yet (nbf in future): {exc}") from exc
        except InvalidIssuerError as exc:
            raise InvalidIssuer(f"Invalid token issuer: {exc}") from exc
        except InvalidAudienceError as exc:
            raise InvalidAudience(f"Invalid token audience: {exc}") from exc
        except (InvalidSignatureError, InvalidKeyError) as exc:
            raise InvalidSignature(f"Token signature verification failed: {exc}") from exc
        except MissingRequiredClaimError as exc:
            raise InvalidTokenClaims(f"Missing required security claim: {exc}") from exc
        except (InvalidAlgorithmError, DecodeError, InvalidTokenError) as exc:
            raise InvalidToken(f"Invalid token: {exc}") from exc

        # 5. Validate custom security claims: tenant_id, sub, jti
        tenant_id = decoded_payload.get("tenant_id")
        if not tenant_id or not isinstance(tenant_id, str) or not tenant_id.strip():
            raise InvalidTokenClaims("Token is missing required 'tenant_id' claim.")

        sub = decoded_payload.get("sub")
        if not sub or not isinstance(sub, str) or not sub.strip():
            raise InvalidTokenClaims("Token is missing required 'sub' claim.")

        jti = decoded_payload.get("jti")
        if not jti or not isinstance(jti, str) or not jti.strip():
            raise InvalidTokenClaims("Token is missing required 'jti' claim.")

        # 6. Verify key ownership binding against validated claims
        # Key must belong to the exact issuer, tenant_id, and agent_id (sub)
        try:
            self._key_manager.validate_key_ownership(
                kid=kid,
                expected_issuer=decoded_payload["iss"],
                expected_tenant_id=tenant_id,
                expected_agent_id=sub,
                now=current_time,
            )
        except KeyOwnershipMismatch as exc:
            raise InvalidAgentIdentity(str(exc)) from exc

        # 7. Convert epoch timestamps to timezone-aware UTC datetime objects
        iat_dt = datetime.fromtimestamp(decoded_payload["iat"], tz=timezone.utc)
        nbf_dt = datetime.fromtimestamp(decoded_payload["nbf"], tz=timezone.utc)
        exp_dt = datetime.fromtimestamp(decoded_payload["exp"], tz=timezone.utc)

        # 8. Separate standard verified claims from untrusted claims
        standard_claim_keys = {"iss", "aud", "exp", "nbf", "iat", "sub", "jti", "tenant_id"}
        untrusted = {k: v for k, v in decoded_payload.items() if k not in standard_claim_keys}

        return VerifiedToken(
            agent_id=sub,
            tenant_id=tenant_id,
            issuer=decoded_payload["iss"],
            audience=decoded_payload["aud"],
            key_id=kid,
            algorithm=header_alg,
            jti=jti,
            issued_at=iat_dt,
            not_before=nbf_dt,
            expires_at=exp_dt,
            untrusted_claims=untrusted,
        )


def encode_agent_jwt(
    private_key: Any,
    *,
    kid: str,
    algorithm: str | AllowedAlgorithm,
    tenant_id: str,
    agent_id: str,
    issuer: str,
    audience: str,
    expires_in_seconds: int = 3600,
    not_before_offset_seconds: int = 0,
    jti: str | None = None,
    extra_claims: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> str:
    """
    Helper function to construct and sign a valid AgentOps JWT.

    Used by tests and trusted identity issuers.
    """
    alg_str = algorithm.value if isinstance(algorithm, AllowedAlgorithm) else algorithm
    current_time = now or datetime.now(timezone.utc)
    current_epoch = int(current_time.timestamp())

    payload = {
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

    headers = {
        "kid": kid,
        "typ": "JWT",
        "alg": alg_str,
    }

    return jwt.encode(
        payload,
        private_key,
        algorithm=alg_str,
        headers=headers,
    )

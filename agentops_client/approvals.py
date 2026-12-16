"""
Cryptographic Approval Grants (Ed25519).

Implements the Phase 3.5 / Phase 3.1 E2E requirement (steps 19-21):

- An SRE operator reviews a suspended high-risk tool call and signs a
  ``CryptographicApprovalGrant`` with their Ed25519 private key.
- The worker verifies the grant signature, expiry, single-use nonce, and
  matches ``tool_arguments_digest`` (SHA-256 of canonical tool arguments)
  against the suspended invocation before re-dispatch.

HONESTY NOTE: the platform's in-process ``app.security.authorization.\
VerifiedApprovalGrant`` + ``AuthorizationPolicy`` validate approval *fields*
and single-use consumption but do NOT themselves verify an Ed25519 signature
(it states so explicitly). Signature verification is performed here, at the
gateway/worker boundary, before constructing a ``VerifiedApprovalGrant`` for
the real ``AuthorizationPolicy``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from agentops_client.canonical import canonicalize_json, compute_params_hash
from agentops_client.keys import load_private_key_pem, load_public_key_pem

__all__ = [
    "GRANT_SCHEMA_VERSION",
    "ApprovalGrantPayload",
    "CryptographicApprovalGrant",
    "ApprovalGrantVerificationError",
    "sign_approval_grant",
    "verify_approval_grant",
    "compute_tool_arguments_digest",
]

GRANT_SCHEMA_VERSION = "v1.2"

# Risk tiers used by the platform runtime.
RISK_READ_ONLY = "READ_ONLY"
RISK_LOW_RISK_LOCAL = "LOW_RISK_LOCAL"
RISK_HIGH_RISK_MUTATING = "HIGH_RISK_MUTATING"
RISK_CRITICAL = "CRITICAL"


class ApprovalGrantVerificationError(Exception):
    """Raised when a cryptographic approval grant fails verification."""


@dataclass(frozen=True, slots=True)
class ApprovalGrantPayload:
    """Canonical, signed content of an approval grant."""

    approval_id: str
    tenant_id: str
    execution_id: str
    task_id: str
    agent_id: str
    tool_name: str
    tool_version: str
    risk_tier: str
    tool_arguments_digest: str
    nonce: str
    approved_by: str
    issued_at_epoch: int
    expires_at_epoch: int
    schema_version: str = GRANT_SCHEMA_VERSION

    def to_canonical_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "approval_id": self.approval_id,
            "tenant_id": self.tenant_id,
            "execution_id": self.execution_id,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "tool_name": self.tool_name,
            "tool_version": self.tool_version,
            "risk_tier": self.risk_tier,
            "tool_arguments_digest": self.tool_arguments_digest,
            "nonce": self.nonce,
            "approved_by": self.approved_by,
            "issued_at_epoch": self.issued_at_epoch,
            "expires_at_epoch": self.expires_at_epoch,
        }


@dataclass(frozen=True, slots=True)
class CryptographicApprovalGrant:
    """A signed approval grant: canonical payload + Ed25519 signature."""

    payload: ApprovalGrantPayload
    signature_hex: str
    kid: str
    algorithm: str = "EdDSA"

    def to_dict(self) -> dict[str, Any]:
        return {
            "alg": self.algorithm,
            "kid": self.kid,
            "payload": self.payload.to_canonical_dict(),
            "signature": self.signature_hex,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CryptographicApprovalGrant":
        p = data["payload"]
        return cls(
            payload=ApprovalGrantPayload(
                approval_id=p["approval_id"],
                tenant_id=p["tenant_id"],
                execution_id=p["execution_id"],
                task_id=p["task_id"],
                agent_id=p["agent_id"],
                tool_name=p["tool_name"],
                tool_version=p["tool_version"],
                risk_tier=p["risk_tier"],
                tool_arguments_digest=p["tool_arguments_digest"],
                nonce=p["nonce"],
                approved_by=p["approved_by"],
                issued_at_epoch=int(p["issued_at_epoch"]),
                expires_at_epoch=int(p["expires_at_epoch"]),
                schema_version=p.get("schema_version", GRANT_SCHEMA_VERSION),
            ),
            signature_hex=data["signature"],
            kid=data["kid"],
            algorithm=data.get("alg", "EdDSA"),
        )


def compute_tool_arguments_digest(arguments: dict[str, Any]) -> str:
    """SHA-256 digest of canonical tool arguments."""
    return compute_params_hash(arguments)


def sign_approval_grant(
    operator_private_key_pem: str | bytes,
    *,
    kid: str,
    approval_id: str,
    tenant_id: str,
    execution_id: str,
    task_id: str,
    agent_id: str,
    tool_name: str,
    tool_version: str,
    risk_tier: str,
    tool_arguments: dict[str, Any] | None = None,
    tool_arguments_digest: str | None = None,
    approved_by: str,
    expires_in_seconds: int = 300,
    nonce: str | None = None,
    now: datetime | None = None,
) -> CryptographicApprovalGrant:
    """
    Sign a ``CryptographicApprovalGrant`` with the operator's Ed25519 key.

    Provide either ``tool_arguments`` (digest computed here) or a precomputed
    ``tool_arguments_digest``.
    """
    if tool_arguments_digest is None:
        if tool_arguments is None:
            raise ValueError("Provide tool_arguments or tool_arguments_digest.")
        tool_arguments_digest = compute_tool_arguments_digest(tool_arguments)

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    issued = int(current_time.timestamp())

    payload = ApprovalGrantPayload(
        approval_id=approval_id,
        tenant_id=tenant_id,
        execution_id=execution_id,
        task_id=task_id,
        agent_id=agent_id,
        tool_name=tool_name,
        tool_version=tool_version,
        risk_tier=risk_tier,
        tool_arguments_digest=tool_arguments_digest,
        nonce=nonce or str(uuid4()),
        approved_by=approved_by,
        issued_at_epoch=issued,
        expires_at_epoch=issued + expires_in_seconds,
    )

    private_key = load_private_key_pem(operator_private_key_pem)
    signature = private_key.sign(canonicalize_json(payload.to_canonical_dict()))

    return CryptographicApprovalGrant(
        payload=payload,
        signature_hex=signature.hex(),
        kid=kid,
        algorithm="EdDSA",
    )


def verify_approval_grant(
    grant: CryptographicApprovalGrant | dict[str, Any],
    *,
    operator_public_key_pem: str | bytes,
    expected_tenant_id: str | None = None,
    expected_execution_id: str | None = None,
    expected_task_id: str | None = None,
    expected_agent_id: str | None = None,
    expected_tool_name: str | None = None,
    expected_tool_version: str | None = None,
    expected_risk_tier: str | None = None,
    expected_tool_arguments_digest: str | None = None,
    tool_arguments: dict[str, Any] | None = None,
    now: datetime | None = None,
) -> ApprovalGrantPayload:
    """
    Verify a cryptographic approval grant. Fails closed.

    Checks (all mandatory when the corresponding expectation is provided):
    1. Ed25519 signature over canonical payload against operator public key.
    2. schema_version == v1.2.
    3. Not expired (expires_at_epoch > now).
    4. Single-use nonce present (replay tracking is the caller's job).
    5. Field equality: tenant/execution/task/agent/tool/version/risk.
    6. ``tool_arguments_digest`` match (against digest or recomputed args).
    """
    if isinstance(grant, dict):
        grant = CryptographicApprovalGrant.from_dict(grant)

    if grant.algorithm != "EdDSA":
        raise ApprovalGrantVerificationError(f"Unsupported grant algorithm: {grant.algorithm}.")

    payload = grant.payload
    if payload.schema_version != GRANT_SCHEMA_VERSION:
        raise ApprovalGrantVerificationError(f"Unsupported grant schema_version: {payload.schema_version}.")

    # 1. Cryptographic signature verification
    public_key = load_public_key_pem(operator_public_key_pem)
    try:
        public_key.verify(bytes.fromhex(grant.signature_hex), canonicalize_json(payload.to_canonical_dict()))
    except Exception as exc:
        raise ApprovalGrantVerificationError("Approval grant signature verification failed.") from exc

    # 2. Expiry
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("now must be timezone-aware.")
    now_epoch = int(current_time.timestamp())
    if now_epoch >= payload.expires_at_epoch:
        raise ApprovalGrantVerificationError("Approval grant has expired.")
    if now_epoch < payload.issued_at_epoch - 60:
        raise ApprovalGrantVerificationError("Approval grant issued in the future.")

    # 3. Nonce presence
    if not payload.nonce or not payload.nonce.strip():
        raise ApprovalGrantVerificationError("Approval grant missing nonce.")

    # 4. Field matching
    checks = [
        ("tenant_id", expected_tenant_id),
        ("execution_id", expected_execution_id),
        ("task_id", expected_task_id),
        ("agent_id", expected_agent_id),
        ("tool_name", expected_tool_name),
        ("tool_version", expected_tool_version),
        ("risk_tier", expected_risk_tier),
    ]
    for field, expected_value in checks:
        if expected_value is not None and getattr(payload, field) != expected_value:
            raise ApprovalGrantVerificationError(f"Approval grant {field} mismatch.")

    # 5. Tool arguments digest match
    expected_digest = expected_tool_arguments_digest
    if expected_digest is None and tool_arguments is not None:
        expected_digest = compute_tool_arguments_digest(tool_arguments)
    if expected_digest is not None and payload.tool_arguments_digest != expected_digest:
        raise ApprovalGrantVerificationError("Approval grant tool_arguments_digest mismatch.")

    return payload

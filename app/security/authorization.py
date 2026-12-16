
from dataclasses import dataclass
from datetime import datetime, timezone
from threading import Lock

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)

from app.security.identity import AgentIdentity
from app.tools.contracts import ToolContract


class AuthorizationDenied(Exception):
    """Raised when a tool invocation violates access policy."""


class VerifiedApprovalGrant(BaseModel):
    """
    Approval evidence issued by a trusted approval service.

    Important:
    This model validates approval data. It does not independently
    prove that a trusted approval service issued that data.
    """

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    approval_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    agent_id: str = Field(min_length=1)
    tool_name: str = Field(min_length=3)
    tool_version: str = Field(min_length=1)
    execution_id: str = Field(min_length=1)
    approved_by: str = Field(min_length=1)
    expires_at: datetime
    # optional frozen post-approval invariance binding (SHA-256 canonical args)
    sanitized_params_hash: str | None = None

    @field_validator("expires_at")
    @classmethod
    def require_timezone_aware(
        cls,
        value: datetime,
    ) -> datetime:

        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError(
                "Approval expiry must include a timezone."
            )

        return value


@dataclass(frozen=True, slots=True)
class AuthorizationDecision:
    allowed: bool
    agent_id: str
    tenant_id: str
    tool_name: str
    tool_version: str
    execution_id: str


class AuthorizationPolicy:
    """
    Enforces agent permissions and approval requirements.

    Consumed approvals are tracked in memory for this process.
    A persistent atomic store is required for multi-worker deployment.
    """

    def __init__(self) -> None:
        self._consumed_approvals: set[tuple[str, str]] = set()
        self._approval_lock = Lock()

    def authorize(
        self,
        identity: AgentIdentity,
        contract: ToolContract,
        execution_id: str,
        approval: VerifiedApprovalGrant | None = None,
        now: datetime | None = None,
    ) -> AuthorizationDecision:

        if not isinstance(identity, AgentIdentity):
            raise AuthorizationDenied(
                "A trusted agent identity is required."
            )

        if not isinstance(contract, ToolContract):
            raise AuthorizationDenied(
                "A valid tool contract is required."
            )

        if not isinstance(execution_id, str) or not execution_id.strip():
            raise AuthorizationDenied(
                "Execution ID is required."
            )

        missing_permissions = (
            contract.required_permissions - identity.permissions
        )

        if missing_permissions:
            raise AuthorizationDenied(
                "Agent lacks required permissions: "
                + ", ".join(sorted(missing_permissions))
            )

        if contract.requires_approval:
            self._validate_approval(
                identity=identity,
                contract=contract,
                execution_id=execution_id,
                approval=approval,
                now=now,
            )

            # Consume only after all approval checks succeed.
            self._consume_approval(
                tenant_id=identity.tenant_id,
                approval=approval,
            )

        return AuthorizationDecision(
            allowed=True,
            agent_id=identity.agent_id,
            tenant_id=identity.tenant_id,
            tool_name=contract.name,
            tool_version=contract.version,
            execution_id=execution_id,
        )

    @staticmethod
    def _validate_approval(
        identity: AgentIdentity,
        contract: ToolContract,
        execution_id: str,
        approval: VerifiedApprovalGrant | None,
        now: datetime | None,
    ) -> None:

        if not isinstance(approval, VerifiedApprovalGrant):
            raise AuthorizationDenied(
                "This operation requires verified approval."
            )

        current_time = now or datetime.now(timezone.utc)

        if (
            current_time.tzinfo is None
            or current_time.utcoffset() is None
        ):
            raise ValueError(
                "Current time must be timezone-aware."
            )

        expected = {
            "tenant_id": identity.tenant_id,
            "agent_id": identity.agent_id,
            "tool_name": contract.name,
            "tool_version": contract.version,
            "execution_id": execution_id,
        }

        for field, expected_value in expected.items():
            if getattr(approval, field) != expected_value:
                raise AuthorizationDenied(
                    f"Approval does not match invocation: {field}."
                )

        if approval.expires_at <= current_time:
            raise AuthorizationDenied(
                "Approval has expired."
            )

    def _consume_approval(
        self,
        tenant_id: str,
        approval: VerifiedApprovalGrant,
    ) -> None:
        """
        Atomically mark an approval as consumed.

        The lock prevents two threads in this process from consuming
        the same approval successfully at the same time.
        """

        approval_key = (
            tenant_id,
            approval.approval_id,
        )

        with self._approval_lock:
            if approval_key in self._consumed_approvals:
                raise AuthorizationDenied(
                    "Approval has already been consumed."
                )

            self._consumed_approvals.add(approval_key)

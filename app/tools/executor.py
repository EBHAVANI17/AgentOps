
import json
import math

from dataclasses import dataclass
from time import monotonic_ns
from typing import Any
from uuid import uuid4

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
)

from app.security.authorization import (
    AuthorizationDecision,
    AuthorizationDenied,
    AuthorizationPolicy,
    VerifiedApprovalGrant,
)
from app.agents.runtime import compute_params_hash
from app.security.identity import AgentIdentity
from app.tools.audit import (
    AuditEvent,
    AuditEventType,
    AuditSink,
    InMemoryAuditSink,
)
from app.tools.registry import (
    ToolNotFoundError,
    ToolRegistry,
)


class ToolArgumentValidationError(Exception):
    """Raised when tool arguments violate the registered schema."""


class ToolExecutionFailed(Exception):
    """Raised when a trusted tool handler fails during execution."""


class ToolOutputValidationError(Exception):
    """Raised when handler output violates the output contract."""


class AuditPersistenceFailureAfterExecution(Exception):
    """
    Raised when a tool handler has completed execution, but persisting
    the final audit event (EXECUTION_SUCCEEDED) failed.

    Crucial for enterprise safety: external side effects have already occurred,
    so callers must not blindly retry, but the audit failure is not lost.
    """

    def __init__(
        self,
        message: str,
        result: "ToolExecutionResult",
        audit_error: Exception,
    ) -> None:
        super().__init__(message)
        self.result = result
        self.audit_error = audit_error


class ToolInvocationRequest(BaseModel):
    """
    Invocation envelope.

    Identity and approval must originate from trusted application
    infrastructure, never directly from model-generated arguments.
    """

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        frozen=True,
        extra="forbid",
    )

    tool_name: str = Field(min_length=3, max_length=128)
    tool_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")

    execution_id: str = Field(min_length=1, max_length=128)

    correlation_id: str = Field(
        default_factory=lambda: str(uuid4()),
        min_length=1,
        max_length=128,
    )

    arguments: dict[str, Any]

    identity: AgentIdentity
    approval: VerifiedApprovalGrant | None = None


@dataclass(frozen=True, slots=True)
class ToolExecutionResult:
    execution_id: str
    tool_name: str
    tool_version: str
    tenant_id: str
    agent_id: str
    output: Any
    duration_ms: float
    authorization: AuthorizationDecision


def validate_tool_output(
    output: Any,
    max_bytes: int = 65_536,
    max_depth: int = 32,
) -> Any:
    """
    Validate and normalize handler output into JSON-native values.

    Enforces:
    - JSON-compatible Python values only.
    - String dictionary keys.
    - Finite floating-point numbers.
    - Maximum nesting depth.
    - Circular-reference rejection.
    - Maximum serialized UTF-8 byte size.
    """

    if max_bytes <= 0:
        raise ValueError("max_bytes must be positive.")

    if max_depth < 0:
        raise ValueError("max_depth cannot be negative.")

    active_containers: set[int] = set()

    def validate(value: Any, depth: int = 0) -> None:

        if depth > max_depth:
            raise ToolOutputValidationError(
                "Tool output exceeds maximum nesting depth."
            )

        if value is None or isinstance(value, (str, bool, int)):
            return

        if isinstance(value, float):
            if not math.isfinite(value):
                raise ToolOutputValidationError(
                    "Tool output contains a non-finite number."
                )
            return

        if isinstance(value, (list, dict)):
            object_id = id(value)

            if object_id in active_containers:
                raise ToolOutputValidationError(
                    "Tool output contains a circular reference."
                )

            active_containers.add(object_id)

            try:
                if isinstance(value, list):
                    for item in value:
                        validate(item, depth + 1)

                else:
                    for key, item in value.items():

                        if not isinstance(key, str):
                            raise ToolOutputValidationError(
                                "Tool output dictionary keys "
                                "must be strings."
                            )

                        validate(item, depth + 1)

            finally:
                active_containers.remove(object_id)

            return

        raise ToolOutputValidationError(
            f"Unsupported tool output type: "
            f"{type(value).__name__}."
        )

    validate(output)

    try:
        serialized = json.dumps(
            output,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
        )

        encoded = serialized.encode("utf-8")

    except (
        TypeError,
        ValueError,
        OverflowError,
        RecursionError,
        UnicodeError,
    ) as exc:
        raise ToolOutputValidationError(
            "Tool output could not be serialized."
        ) from exc

    if len(encoded) > max_bytes:
        raise ToolOutputValidationError(
            f"Tool output exceeds the {max_bytes}-byte limit."
        )

    try:
        return json.loads(serialized)

    except (ValueError, RecursionError) as exc:
        raise ToolOutputValidationError(
            "Tool output could not be normalized."
        ) from exc


class ToolExecutor:
    """
    Governed execution boundary for registered agent tools.

    Responsibilities:
    1. Resolve an exact registered tool version.
    2. Validate invocation arguments.
    3. Authorize the trusted agent identity.
    4. Execute only registered handlers.
    5. Validate and normalize handler output.
    6. Record structured audit events.

    Execution is synchronous. Timeout enforcement and process
    isolation are responsibilities of a future worker layer.
    """

    def __init__(
        self,
        registry: ToolRegistry,
        authorization_policy: AuthorizationPolicy,
        max_output_bytes: int = 65_536,
        audit_sink: AuditSink | None = None,
    ) -> None:

        if max_output_bytes <= 0:
            raise ValueError(
                "max_output_bytes must be positive."
            )

        self._registry = registry
        self._authorization_policy = authorization_policy
        self._max_output_bytes = max_output_bytes

        self._audit_sink = (
            audit_sink
            if audit_sink is not None
            else InMemoryAuditSink()
        )

    @property
    def audit_sink(self) -> AuditSink:
        return self._audit_sink

    def contract_for(self, name: str, version: str):
        """The registered ToolContract for name@version, or None (used by workers to read idempotency)."""
        try:
            return self._registry.resolve(name, version).contract
        except ToolNotFoundError:
            return None

    def _record_event(
        self,
        request: ToolInvocationRequest,
        event_type: AuditEventType,
        tool_name: str | None = None,
        tool_version: str | None = None,
        duration_ms: float | None = None,
        error_code: str | None = None,
        metadata: tuple[
            tuple[str, str | int | float | bool | None], ...
        ] = (),
    ) -> None:

        event = AuditEvent(
            event_type=event_type,
            execution_id=request.execution_id,
            correlation_id=request.correlation_id,
            tenant_id=request.identity.tenant_id,
            agent_id=request.identity.agent_id,
            tool_name=tool_name or request.tool_name,
            tool_version=tool_version or request.tool_version,
            duration_ms=duration_ms,
            error_code=error_code,
            metadata=metadata,
        )

        self._audit_sink.append(event)

    def execute(
        self,
        request: ToolInvocationRequest,
    ) -> ToolExecutionResult:

        # 1. Record the incoming execution request.
        self._record_event(
            request=request,
            event_type=AuditEventType.EXECUTION_REQUESTED,
        )

        # 2. Resolve the exact registered capability.
        try:
            registered_tool = self._registry.resolve(
                name=request.tool_name,
                version=request.tool_version,
            )

        except ToolNotFoundError:
            self._record_event(
                request=request,
                event_type=AuditEventType.EXECUTION_DENIED,
                error_code="TOOL_NOT_REGISTERED",
            )
            raise

        contract = registered_tool.contract

        # 3. Validate invocation arguments.
        try:
            validated_arguments = (
                contract.args_schema.model_validate(
                    request.arguments
                )
            )

        except ValidationError as exc:
            self._record_event(
                request=request,
                event_type=AuditEventType.EXECUTION_DENIED,
                error_code="INVALID_TOOL_ARGUMENTS",
            )

            raise ToolArgumentValidationError(
                f"Invalid arguments for tool {contract.name}."
            ) from exc

        # 3.5 Post-Approval Invariance Assertion (frozen): if approval carries
        # sanitized_params_hash, recompute SHA-256 of canonical args NOW and
        # reject any post-approval mutation. (409-style; app uses AuthorizationDenied.)
        _approval = request.approval
        if _approval is not None and getattr(_approval, "sanitized_params_hash", None):
            _recomputed = compute_params_hash(dict(request.arguments))
            if _recomputed != _approval.sanitized_params_hash:
                raise AuthorizationDenied(
                    "SECURITY_PARAMETER_MUTATION_DETECTED: recomputed_params_hash != approval.sanitized_params_hash."
                )

        # 4. Authorize before invoking the handler.
        try:
            authorization = self._authorization_policy.authorize(
                identity=request.identity,
                contract=contract,
                execution_id=request.execution_id,
                approval=request.approval,
            )

        except AuthorizationDenied:
            self._record_event(
                request=request,
                event_type=AuditEventType.EXECUTION_DENIED,
                tool_name=contract.name,
                tool_version=contract.version,
                error_code="AUTHORIZATION_DENIED",
                metadata=(
                    (
                        "approval_required",
                        contract.requires_approval,
                    ),
                ),
            )
            raise

        # 5. Record the start before performing side effects.
        self._record_event(
            request=request,
            event_type=AuditEventType.EXECUTION_STARTED,
            tool_name=contract.name,
            tool_version=contract.version,
            metadata=(
                ("risk_level", contract.risk_level.value),
                ("approval_required", contract.requires_approval),
            ),
        )

        started_at = monotonic_ns()

        # 6. Execute only the registered handler.
        try:
            raw_output = registered_tool.handler(
                validated_arguments
            )

        except Exception as exc:
            duration_ms = (
                monotonic_ns() - started_at
            ) / 1_000_000

            try:
                self._record_event(
                    request=request,
                    event_type=AuditEventType.EXECUTION_FAILED,
                    tool_name=contract.name,
                    tool_version=contract.version,
                    duration_ms=duration_ms,
                    error_code="HANDLER_EXECUTION_FAILED",
                )
            except Exception as audit_exc:
                raise ToolExecutionFailed(
                    f"Execution failed for tool {contract.name}, and audit recording failed: {audit_exc}"
                ) from exc

            raise ToolExecutionFailed(
                f"Execution failed for tool {contract.name}."
            ) from exc

        duration_ms = (
            monotonic_ns() - started_at
        ) / 1_000_000

        # 7. Validate and normalize handler output.
        try:
            output = validate_tool_output(
                raw_output,
                max_bytes=self._max_output_bytes,
            )

        except ToolOutputValidationError as out_exc:
            try:
                self._record_event(
                    request=request,
                    event_type=AuditEventType.EXECUTION_FAILED,
                    tool_name=contract.name,
                    tool_version=contract.version,
                    duration_ms=duration_ms,
                    error_code="INVALID_TOOL_OUTPUT",
                )
            except Exception as audit_exc:
                raise ToolOutputValidationError(
                    f"Tool output validation failed for {contract.name}, and audit recording failed: {audit_exc}"
                ) from out_exc
            raise

        # 8. Construct result and record successful completion.
        result = ToolExecutionResult(
            execution_id=request.execution_id,
            tool_name=contract.name,
            tool_version=contract.version,
            tenant_id=request.identity.tenant_id,
            agent_id=request.identity.agent_id,
            output=output,
            duration_ms=duration_ms,
            authorization=authorization,
        )

        try:
            self._record_event(
                request=request,
                event_type=AuditEventType.EXECUTION_SUCCEEDED,
                tool_name=contract.name,
                tool_version=contract.version,
                duration_ms=duration_ms,
            )
        except Exception as audit_exc:
            raise AuditPersistenceFailureAfterExecution(
                f"Tool '{contract.name}' executed successfully, but recording EXECUTION_SUCCEEDED "
                f"audit event failed: {audit_exc}",
                result=result,
                audit_error=audit_exc,
            ) from audit_exc

        return result

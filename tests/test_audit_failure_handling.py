
from typing import Any
import pytest
from pydantic import BaseModel

from app.security.authorization import (
    AuthorizationDecision,
    AuthorizationPolicy,
)
from app.security.identity import AgentIdentity
from app.tools.audit import AuditEvent, AuditEventType, AuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import (
    AuditPersistenceFailureAfterExecution,
    ToolArgumentValidationError,
    ToolExecutionFailed,
    ToolExecutor,
    ToolInvocationRequest,
    ToolOutputValidationError,
)
from app.tools.registry import ToolRegistry


class DummyArgs(BaseModel):
    message: str


def make_policy() -> AuthorizationPolicy:
    return AuthorizationPolicy()


def make_identity(tenant_id: str = "tenant-1") -> AgentIdentity:
    return AgentIdentity(
        agent_id="test-agent",
        tenant_id=tenant_id,
        issuer="agentops-auth",
        subject_type="service",
        permissions=frozenset({"tool:execute"}),
    )


def make_contract(name: str = "test.dummy") -> ToolContract:
    return ToolContract(
        name=name,
        version="1.0.0",
        description="A test tool",
        args_schema=DummyArgs,
        risk_level=ToolRiskLevel.LOW,
        required_permissions=frozenset({"tool:execute"}),
        requires_approval=False,
    )


class FailingAuditSink:
    """An audit sink designed to fail on specific event types."""

    def __init__(self, fail_on_types: set[AuditEventType]) -> None:
        self.fail_on_types = fail_on_types
        self.recorded_events: list[AuditEvent] = []

    def append(self, event: AuditEvent) -> None:
        if event.event_type in self.fail_on_types:
            raise RuntimeError(f"Database connection lost on {event.event_type.value}")
        self.recorded_events.append(event)


def test_failure_on_execution_requested_aborts_before_handler():
    handler_called = False

    def handler(args: DummyArgs) -> dict[str, Any]:
        nonlocal handler_called
        handler_called = True
        return {"status": "ok"}

    registry = ToolRegistry()
    registry.register(make_contract(), handler)

    failing_sink = FailingAuditSink(fail_on_types={AuditEventType.EXECUTION_REQUESTED})
    executor = ToolExecutor(
        registry=registry,
        authorization_policy=make_policy(),
        audit_sink=failing_sink,
    )

    request = ToolInvocationRequest(
        tool_name="test.dummy",
        tool_version="1.0.0",
        execution_id="exec-req-fail",
        arguments={"message": "hello"},
        identity=make_identity(),
    )

    with pytest.raises(RuntimeError, match="Database connection lost on execution_requested"):
        executor.execute(request)

    assert not handler_called, "Handler must NOT be executed if pre-execution audit fails!"


def test_failure_on_execution_started_aborts_before_handler():
    handler_called = False

    def handler(args: DummyArgs) -> dict[str, Any]:
        nonlocal handler_called
        handler_called = True
        return {"status": "ok"}

    registry = ToolRegistry()
    registry.register(make_contract(), handler)

    failing_sink = FailingAuditSink(fail_on_types={AuditEventType.EXECUTION_STARTED})
    executor = ToolExecutor(
        registry=registry,
        authorization_policy=make_policy(),
        audit_sink=failing_sink,
    )

    request = ToolInvocationRequest(
        tool_name="test.dummy",
        tool_version="1.0.0",
        execution_id="exec-start-fail",
        arguments={"message": "hello"},
        identity=make_identity(),
    )

    with pytest.raises(RuntimeError, match="Database connection lost on execution_started"):
        executor.execute(request)

    assert not handler_called, "Handler must NOT be executed if audit cannot record EXECUTION_STARTED!"


def test_failure_on_execution_succeeded_raises_specialized_exception_with_result():
    handler_called = False

    def handler(args: DummyArgs) -> dict[str, Any]:
        nonlocal handler_called
        handler_called = True
        return {"deployed": True, "commit": "abc1234"}

    registry = ToolRegistry()
    registry.register(make_contract(), handler)

    failing_sink = FailingAuditSink(fail_on_types={AuditEventType.EXECUTION_SUCCEEDED})
    executor = ToolExecutor(
        registry=registry,
        authorization_policy=make_policy(),
        audit_sink=failing_sink,
    )

    request = ToolInvocationRequest(
        tool_name="test.dummy",
        tool_version="1.0.0",
        execution_id="exec-succ-fail",
        arguments={"message": "deploy now"},
        identity=make_identity(),
    )

    with pytest.raises(AuditPersistenceFailureAfterExecution) as exc_info:
        executor.execute(request)

    assert handler_called, "Handler should have executed!"
    # Verify the exception preserves the actual execution result
    err = exc_info.value
    assert err.result is not None
    assert err.result.output == {"deployed": True, "commit": "abc1234"}
    assert err.result.execution_id == "exec-succ-fail"
    assert "Database connection lost on execution_succeeded" in str(err.audit_error)


def test_failure_on_execution_failed_chains_audit_error():
    def handler(args: DummyArgs) -> dict[str, Any]:
        raise ValueError("Handler internal crash!")

    registry = ToolRegistry()
    registry.register(make_contract(), handler)

    failing_sink = FailingAuditSink(fail_on_types={AuditEventType.EXECUTION_FAILED})
    executor = ToolExecutor(
        registry=registry,
        authorization_policy=make_policy(),
        audit_sink=failing_sink,
    )

    request = ToolInvocationRequest(
        tool_name="test.dummy",
        tool_version="1.0.0",
        execution_id="exec-double-fail",
        arguments={"message": "test"},
        identity=make_identity(),
    )

    with pytest.raises(ToolExecutionFailed) as exc_info:
        executor.execute(request)

    assert "audit recording failed" in str(exc_info.value)

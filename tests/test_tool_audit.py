
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel

from app.security.authorization import (
    AuthorizationDenied,
    AuthorizationPolicy,
    VerifiedApprovalGrant,
)
from app.security.identity import AgentIdentity
from app.tools.audit import (
    AuditEvent,
    AuditEventType,
    InMemoryAuditSink,
)
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import (
    ToolArgumentValidationError,
    ToolExecutionFailed,
    ToolExecutor,
    ToolInvocationRequest,
    ToolOutputValidationError,
)
from app.tools.registry import ToolRegistry


class DeploymentArgs(BaseModel):
    service_name: str


def make_identity(permissions=None):
    return AgentIdentity(
        agent_id="incident-response-agent",
        tenant_id="tenant-acme",
        issuer="agentops-auth",
        subject_type="service",
        permissions=frozenset(
            permissions or {"deployment:read"}
        ),
    )


def make_executor(
    handler=None,
    audit_sink=None,
):
    registry = ToolRegistry()

    def default_handler(args):
        return {
            "service": args.service_name,
            "status": "healthy",
        }

    registry.register(
        ToolContract(
            name="deployment.get_status",
            version="1.0.0",
            description="Retrieve deployment health information.",
            args_schema=DeploymentArgs,
            risk_level=ToolRiskLevel.LOW,
            required_permissions=frozenset(
                {"deployment:read"}
            ),
        ),
        handler or default_handler,
    )

    sink = audit_sink or InMemoryAuditSink()

    executor = ToolExecutor(
        registry=registry,
        authorization_policy=AuthorizationPolicy(),
        audit_sink=sink,
    )

    return executor, sink


def make_request(
    execution_id="exec-audit-001",
    arguments=None,
    identity=None,
    correlation_id="corr-001",
):
    return ToolInvocationRequest(
        tool_name="deployment.get_status",
        tool_version="1.0.0",
        execution_id=execution_id,
        correlation_id=correlation_id,
        arguments=arguments or {
            "service_name": "payments-api"
        },
        identity=identity or make_identity(),
    )


def test_successful_execution_records_complete_lifecycle():
    executor, sink = make_executor()

    request = make_request()

    result = executor.execute(request)

    events = sink.find_by_execution(
        request.execution_id
    )

    assert [
        event.event_type for event in events
    ] == [
        AuditEventType.EXECUTION_REQUESTED,
        AuditEventType.EXECUTION_STARTED,
        AuditEventType.EXECUTION_SUCCEEDED,
    ]

    assert result.output["status"] == "healthy"

    assert all(
        event.tenant_id == "tenant-acme"
        for event in events
    )

    assert all(
        event.agent_id == "incident-response-agent"
        for event in events
    )

    assert all(
        event.correlation_id == "corr-001"
        for event in events
    )

    assert events[-1].duration_ms >= 0


def test_unknown_tool_records_denial():
    executor, sink = make_executor()

    request = make_request()

    request = request.model_copy(
        update={
            "tool_name": "deployment.delete",
        }
    )

    from app.tools.registry import ToolNotFoundError

    with pytest.raises(ToolNotFoundError):
        executor.execute(request)

    events = sink.find_by_execution(
        request.execution_id
    )

    assert [
        event.event_type for event in events
    ] == [
        AuditEventType.EXECUTION_REQUESTED,
        AuditEventType.EXECUTION_DENIED,
    ]

    assert events[-1].error_code == "TOOL_NOT_REGISTERED"


def test_invalid_arguments_record_denial():
    executor, sink = make_executor()

    request = make_request(
        arguments={
            "unexpected": "value",
        }
    )

    with pytest.raises(ToolArgumentValidationError):
        executor.execute(request)

    events = sink.find_by_execution(
        request.execution_id
    )

    assert events[-1].event_type == (
        AuditEventType.EXECUTION_DENIED
    )

    assert events[-1].error_code == (
        "INVALID_TOOL_ARGUMENTS"
    )


def test_unauthorized_agent_records_denial():
    executor, sink = make_executor()

    request = make_request(
        execution_id="exec-audit-denied",
        identity=make_identity(
            {"incident:read"}
        ),
    )

    with pytest.raises(AuthorizationDenied):
        executor.execute(request)

    events = sink.find_by_execution(
        request.execution_id
    )

    assert [
        event.event_type for event in events
    ] == [
        AuditEventType.EXECUTION_REQUESTED,
        AuditEventType.EXECUTION_DENIED,
    ]

    assert events[-1].error_code == (
        "AUTHORIZATION_DENIED"
    )


def test_handler_failure_records_failure():
    def failing_handler(args):
        raise RuntimeError(
            "Sensitive database connection details"
        )

    executor, sink = make_executor(
        handler=failing_handler
    )

    request = make_request(
        execution_id="exec-audit-failure"
    )

    with pytest.raises(ToolExecutionFailed):
        executor.execute(request)

    events = sink.find_by_execution(
        request.execution_id
    )

    assert [
        event.event_type for event in events
    ] == [
        AuditEventType.EXECUTION_REQUESTED,
        AuditEventType.EXECUTION_STARTED,
        AuditEventType.EXECUTION_FAILED,
    ]

    assert events[-1].error_code == (
        "HANDLER_EXECUTION_FAILED"
    )

    serialized_events = str(events)

    assert "Sensitive database connection details" not in (
        serialized_events
    )


def test_invalid_handler_output_records_failure():
    def invalid_output_handler(args):
        return {
            "connection": object(),
        }

    executor, sink = make_executor(
        handler=invalid_output_handler
    )

    request = make_request(
        execution_id="exec-audit-output-failure"
    )

    with pytest.raises(ToolOutputValidationError):
        executor.execute(request)

    events = sink.find_by_execution(
        request.execution_id
    )

    assert [
        event.event_type for event in events
    ] == [
        AuditEventType.EXECUTION_REQUESTED,
        AuditEventType.EXECUTION_STARTED,
        AuditEventType.EXECUTION_FAILED,
    ]

    assert events[-1].error_code == (
        "INVALID_TOOL_OUTPUT"
    )


def test_raw_arguments_and_outputs_are_not_logged():
    executor, sink = make_executor()

    secret_marker = "SENSITIVE-ARGUMENT-123"

    request = make_request(
        arguments={
            "service_name": secret_marker,
        }
    )

    executor.execute(request)

    serialized_events = str(
        sink.find_by_execution(
            request.execution_id
        )
    )

    assert secret_marker not in serialized_events
    assert "healthy" not in serialized_events


def test_audit_events_are_immutable():
    executor, sink = make_executor()

    request = make_request()

    executor.execute(request)

    event = sink.find_by_execution(
        request.execution_id
    )[0]

    with pytest.raises(Exception):
        event.tenant_id = "another-tenant"


def test_audit_event_rejects_naive_timestamp():
    with pytest.raises(ValueError):
        AuditEvent(
            event_type=AuditEventType.EXECUTION_REQUESTED,
            occurred_at=datetime.now(),
            execution_id="exec-001",
            correlation_id="corr-001",
            tenant_id="tenant-acme",
            agent_id="incident-response-agent",
            tool_name="deployment.get_status",
        )


def test_audit_sink_returns_immutable_snapshot():
    sink = InMemoryAuditSink()

    event = AuditEvent(
        event_type=AuditEventType.EXECUTION_REQUESTED,
        execution_id="exec-001",
        correlation_id="corr-001",
        tenant_id="tenant-acme",
        agent_id="incident-response-agent",
        tool_name="deployment.get_status",
    )

    sink.append(event)

    snapshot = sink.list_events()

    assert isinstance(snapshot, tuple)
    assert len(snapshot) == 1

    sink.clear()

    assert len(snapshot) == 1
    assert len(sink) == 0

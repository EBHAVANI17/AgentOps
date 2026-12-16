
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import BaseModel

from app.security.authorization import (
    AuthorizationDenied,
    AuthorizationPolicy,
    VerifiedApprovalGrant,
)
from app.security.identity import AgentIdentity
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import (
    ToolArgumentValidationError,
    ToolExecutionFailed,
    ToolExecutor,
    ToolInvocationRequest,
)
from app.tools.registry import ToolNotFoundError, ToolRegistry


class DeploymentStatusArgs(BaseModel):
    service_name: str


class RollbackArgs(BaseModel):
    service_name: str
    target_version: str


def make_identity(permissions=None):
    return AgentIdentity(
        agent_id="incident-response-agent",
        tenant_id="tenant-acme",
        issuer="agentops-auth",
        subject_type="service",
        permissions=frozenset(
            permissions or {"deployment:read", "deployment:rollback"}
        ),
    )


def make_approval(execution_id):
    return VerifiedApprovalGrant(
        approval_id=f"approval-{execution_id}",
        tenant_id="tenant-acme",
        agent_id="incident-response-agent",
        tool_name="deployment.rollback",
        tool_version="1.0.0",
        execution_id=execution_id,
        approved_by="security-operator",
        expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
    )


def make_executor():
    registry = ToolRegistry()
    policy = AuthorizationPolicy()

    handler_calls = []

    def get_deployment_status(args):
        handler_calls.append(args.service_name)

        return {
            "service": args.service_name,
            "status": "healthy",
            "version": "2.4.1",
        }

    def rollback_deployment(args):
        handler_calls.append(args.service_name)

        return {
            "service": args.service_name,
            "rollback_target": args.target_version,
            "status": "rollback_initiated",
        }

    registry.register(
        ToolContract(
            name="deployment.get_status",
            version="1.0.0",
            description="Retrieve the health and version of a deployment.",
            args_schema=DeploymentStatusArgs,
            risk_level=ToolRiskLevel.LOW,
            required_permissions=frozenset({"deployment:read"}),
        ),
        get_deployment_status,
    )

    registry.register(
        ToolContract(
            name="deployment.rollback",
            version="1.0.0",
            description="Initiate a controlled rollback of a deployment.",
            args_schema=RollbackArgs,
            risk_level=ToolRiskLevel.CRITICAL,
            required_permissions=frozenset({"deployment:rollback"}),
            requires_approval=True,
        ),
        rollback_deployment,
    )

    return ToolExecutor(registry, policy), handler_calls


def test_successful_deployment_status_execution():
    executor, handler_calls = make_executor()

    result = executor.execute(
        ToolInvocationRequest(
            tool_name="deployment.get_status",
            tool_version="1.0.0",
            execution_id="exec-status-001",
            arguments={"service_name": "payments-api"},
            identity=make_identity(),
        )
    )

    assert result.output["status"] == "healthy"
    assert result.output["version"] == "2.4.1"
    assert result.tool_name == "deployment.get_status"
    assert result.tenant_id == "tenant-acme"
    assert result.duration_ms >= 0
    assert handler_calls == ["payments-api"]


def test_unknown_tool_is_rejected():
    executor, handler_calls = make_executor()

    request = ToolInvocationRequest(
        tool_name="deployment.delete",
        tool_version="1.0.0",
        execution_id="exec-unknown-001",
        arguments={"service_name": "payments-api"},
        identity=make_identity(),
    )

    with pytest.raises(ToolNotFoundError):
        executor.execute(request)

    assert handler_calls == []


def test_invalid_arguments_do_not_reach_handler():
    executor, handler_calls = make_executor()

    request = ToolInvocationRequest(
        tool_name="deployment.get_status",
        tool_version="1.0.0",
        execution_id="exec-invalid-001",
        arguments={"unexpected_field": "value"},
        identity=make_identity(),
    )

    with pytest.raises(ToolArgumentValidationError):
        executor.execute(request)

    assert handler_calls == []


def test_unauthorized_agent_does_not_reach_handler():
    executor, handler_calls = make_executor()

    request = ToolInvocationRequest(
        tool_name="deployment.get_status",
        tool_version="1.0.0",
        execution_id="exec-denied-001",
        arguments={"service_name": "payments-api"},
        identity=make_identity({"incident:read"}),
    )

    with pytest.raises(AuthorizationDenied):
        executor.execute(request)

    assert handler_calls == []


def test_rollback_requires_approval():
    executor, handler_calls = make_executor()

    request = ToolInvocationRequest(
        tool_name="deployment.rollback",
        tool_version="1.0.0",
        execution_id="exec-rollback-001",
        arguments={
            "service_name": "payments-api",
            "target_version": "2.4.0",
        },
        identity=make_identity(),
    )

    with pytest.raises(AuthorizationDenied):
        executor.execute(request)

    assert handler_calls == []


def test_approved_rollback_executes():
    executor, handler_calls = make_executor()

    execution_id = "exec-rollback-002"

    request = ToolInvocationRequest(
        tool_name="deployment.rollback",
        tool_version="1.0.0",
        execution_id=execution_id,
        arguments={
            "service_name": "payments-api",
            "target_version": "2.4.0",
        },
        identity=make_identity(),
        approval=make_approval(execution_id),
    )

    result = executor.execute(request)

    assert result.output["status"] == "rollback_initiated"
    assert result.output["rollback_target"] == "2.4.0"
    assert result.authorization.allowed is True
    assert handler_calls == ["payments-api"]


def test_handler_exception_is_wrapped():
    registry = ToolRegistry()

    def failing_handler(args):
        raise RuntimeError("Internal database connection details")

    registry.register(
        ToolContract(
            name="deployment.get_status",
            version="1.0.0",
            description="Retrieve deployment health information.",
            args_schema=DeploymentStatusArgs,
            risk_level=ToolRiskLevel.LOW,
            required_permissions=frozenset({"deployment:read"}),
        ),
        failing_handler,
    )

    executor = ToolExecutor(registry, AuthorizationPolicy())

    request = ToolInvocationRequest(
        tool_name="deployment.get_status",
        tool_version="1.0.0",
        execution_id="exec-failure-001",
        arguments={"service_name": "payments-api"},
        identity=make_identity(),
    )

    with pytest.raises(ToolExecutionFailed) as exc_info:
        executor.execute(request)

    # Public error does not expose the handler's internal message.
    assert "Internal database connection details" not in str(exc_info.value)

    # The original exception remains available for internal diagnostics.
    assert isinstance(exc_info.value.__cause__, RuntimeError)

"""
Validation rules for tool contracts, the tool registry and tool arguments.

Covers what test_tool_executor.py does not: the ToolContract invariants
(naming, versioning, permissions, risk policy), registry registration rules,
and argument validation strictness (type coercion limits, extra fields,
constraints, failure audit events).
"""

import pytest
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.security.authorization import AuthorizationPolicy
from app.security.identity import AgentIdentity
from app.tools.audit import AuditEventType, InMemoryAuditSink
from app.tools.contracts import ToolContract, ToolRiskLevel
from app.tools.executor import (
    ToolArgumentValidationError,
    ToolExecutor,
    ToolInvocationRequest,
)
from app.tools.registry import ToolAlreadyRegisteredError, ToolRegistry


class ScaleArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    service_name: str = Field(min_length=1, max_length=64)
    replicas: int = Field(ge=0, le=50)


class LenientArgs(BaseModel):
    service_name: str


def make_contract(**overrides):
    values = dict(
        name="deployment.scale",
        version="1.0.0",
        description="Scale a deployment to a number of replicas.",
        args_schema=ScaleArgs,
        risk_level=ToolRiskLevel.LOW,
        required_permissions=frozenset({"deployment:scale"}),
    )
    values.update(overrides)
    return ToolContract(**values)


def make_identity():
    return AgentIdentity(
        agent_id="ops-agent",
        tenant_id="tenant-acme",
        issuer="agentops-client",
        subject_type="service",
        permissions=frozenset({"deployment:scale"}),
    )


def make_executor(contract=None, sink=None):
    registry = ToolRegistry()
    calls = []

    def handler(args):
        calls.append(args)
        return {"service": args.service_name}

    registry.register(contract or make_contract(), handler)
    # Note: an empty InMemoryAuditSink is falsy (len 0), so don't use `sink or ...`.
    executor = ToolExecutor(registry, AuthorizationPolicy(), audit_sink=sink if sink is not None else InMemoryAuditSink())
    return executor, calls


def request(arguments, tool_name="deployment.scale"):
    return ToolInvocationRequest(
        tool_name=tool_name,
        tool_version="1.0.0",
        execution_id="exec-validation-001",
        arguments=arguments,
        identity=make_identity(),
    )


# ---------------------------------------------------------------------------
# ToolContract invariants
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "bad_name",
    ["scale", "Deployment.scale", "deployment.", "deployment..scale", "deployment-scale.run", "1deploy.scale"],
)
def test_contract_rejects_names_without_namespace_action_format(bad_name):
    with pytest.raises(ValidationError):
        make_contract(name=bad_name)


@pytest.mark.parametrize("bad_version", ["1.0", "v1.0.0", "1.0.0-beta", "latest", ""])
def test_contract_requires_semantic_version(bad_version):
    with pytest.raises(ValidationError):
        make_contract(version=bad_version)


def test_contract_requires_at_least_one_non_blank_permission():
    with pytest.raises(ValidationError):
        make_contract(required_permissions=frozenset())
    with pytest.raises(ValidationError):
        make_contract(required_permissions=frozenset({"   "}))


@pytest.mark.parametrize("risk", [ToolRiskLevel.HIGH, ToolRiskLevel.CRITICAL])
def test_high_risk_contracts_must_require_approval(risk):
    with pytest.raises(ValidationError):
        make_contract(risk_level=risk, requires_approval=False)
    # The same contract is valid once approval is required.
    assert make_contract(risk_level=risk, requires_approval=True).requires_approval is True


def test_contract_rejects_non_pydantic_args_schema():
    with pytest.raises(ValidationError):
        make_contract(args_schema=dict)


@pytest.mark.parametrize("timeout", [0, -1, 121])
def test_contract_timeout_bounds(timeout):
    with pytest.raises(ValidationError):
        make_contract(timeout_seconds=timeout)


def test_contract_is_immutable_and_rejects_unknown_fields():
    contract = make_contract()
    with pytest.raises(ValidationError):
        contract.risk_level = ToolRiskLevel.CRITICAL  # frozen
    with pytest.raises(ValidationError):
        make_contract(run_as_root=True)  # extra="forbid"


def test_contract_exposes_json_schema_for_llm_tool_interface():
    schema = make_contract().input_json_schema()
    assert set(schema["required"]) == {"service_name", "replicas"}
    assert schema["properties"]["replicas"]["maximum"] == 50


# ---------------------------------------------------------------------------
# Registry rules
# ---------------------------------------------------------------------------
def test_registry_rejects_duplicate_name_and_version():
    registry = ToolRegistry()
    registry.register(make_contract(), lambda a: None)
    with pytest.raises(ToolAlreadyRegisteredError):
        registry.register(make_contract(), lambda a: None)


def test_registry_allows_new_version_of_same_tool():
    registry = ToolRegistry()
    registry.register(make_contract(), lambda a: None)
    registry.register(make_contract(version="1.1.0"), lambda a: None)
    assert len(registry) == 2
    assert [c.version for c in registry.list_contracts()] == ["1.0.0", "1.1.0"]


def test_registry_rejects_invalid_contract_or_handler():
    registry = ToolRegistry()
    with pytest.raises(TypeError):
        registry.register({"name": "deployment.scale"}, lambda a: None)  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        registry.register(make_contract(), "not-callable")  # type: ignore[arg-type]
    assert len(registry) == 0


# ---------------------------------------------------------------------------
# Argument validation at execution time
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "arguments",
    [
        {},  # missing required fields
        {"service_name": "payments-api"},  # missing replicas
        {"service_name": "payments-api", "replicas": "3"},  # strict: no str -> int coercion
        {"service_name": "payments-api", "replicas": 51},  # above maximum
        {"service_name": "payments-api", "replicas": -1},  # below minimum
        {"service_name": "", "replicas": 1},  # empty name
        {"service_name": "payments-api", "replicas": 1, "force": True},  # unexpected field
    ],
)
def test_invalid_arguments_never_reach_the_handler(arguments):
    executor, calls = make_executor()
    with pytest.raises(ToolArgumentValidationError):
        executor.execute(request(arguments))
    assert calls == []


def test_valid_arguments_reach_handler_as_validated_model():
    executor, calls = make_executor()
    result = executor.execute(request({"service_name": "payments-api", "replicas": 3}))
    assert result.output == {"service": "payments-api"}
    assert len(calls) == 1 and isinstance(calls[0], ScaleArgs)
    assert calls[0].replicas == 3


def test_validation_failure_is_audited_without_leaking_arguments():
    sink = InMemoryAuditSink()
    executor, _ = make_executor(sink=sink)
    secret_value = "sk_live_do_not_log_me"
    with pytest.raises(ToolArgumentValidationError) as exc_info:
        executor.execute(request({"service_name": secret_value, "replicas": "nope"}))

    assert secret_value not in str(exc_info.value)
    denied = [e for e in sink.list_events() if e.event_type == AuditEventType.EXECUTION_DENIED]
    assert denied and denied[-1].error_code == "INVALID_TOOL_ARGUMENTS"
    assert secret_value not in repr(denied[-1])


def test_non_strict_schema_coerces_compatible_values():
    """Strictness is a property of the tool's own schema, not of the executor."""
    contract = make_contract(name="deployment.describe", args_schema=LenientArgs)
    executor, calls = make_executor(contract=contract)
    executor.execute(request({"service_name": "payments-api"}, tool_name="deployment.describe"))
    assert calls[0].service_name == "payments-api"


import pytest
from pydantic import BaseModel, ValidationError

from app.tools.contracts import (
    ToolContract,
    ToolRiskLevel,
)


class DeploymentArgs(BaseModel):
    service_name: str


def build_contract(**overrides):
    config = {
        "name": "deployment.get_status",
        "version": "1.0.0",
        "description": "Retrieve deployment status for a service.",
        "args_schema": DeploymentArgs,
        "risk_level": ToolRiskLevel.LOW,
        "required_permissions": frozenset({"deployment:read"}),
        "timeout_seconds": 10,
        "requires_approval": False,
        "idempotent": True,
    }

    config.update(overrides)
    return ToolContract(**config)


def test_valid_contract():
    contract = build_contract()

    assert contract.name == "deployment.get_status"
    assert contract.version == "1.0.0"


def test_high_risk_tool_requires_approval():
    with pytest.raises(ValidationError):
        build_contract(
            risk_level=ToolRiskLevel.HIGH,
            requires_approval=False,
        )


def test_critical_tool_requires_approval():
    with pytest.raises(ValidationError):
        build_contract(
            risk_level=ToolRiskLevel.CRITICAL,
            requires_approval=False,
        )


def test_high_risk_tool_with_approval_is_valid():
    contract = build_contract(
        risk_level=ToolRiskLevel.HIGH,
        requires_approval=True,
    )

    assert contract.requires_approval is True


def test_empty_permissions_are_rejected():
    with pytest.raises(ValidationError):
        build_contract(required_permissions=frozenset())


def test_invalid_tool_name_is_rejected():
    with pytest.raises(ValidationError):
        build_contract(name="execute arbitrary code")


def test_invalid_semantic_version_is_rejected():
    with pytest.raises(ValidationError):
        build_contract(version="v1")


def test_timeout_above_limit_is_rejected():
    with pytest.raises(ValidationError):
        build_contract(timeout_seconds=500)


def test_contract_is_immutable():
    contract = build_contract()

    with pytest.raises(ValidationError):
        contract.name = "deployment.execute"

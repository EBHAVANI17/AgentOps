
import pytest
from pydantic import BaseModel

from app.tools.contracts import (
    ToolContract,
    ToolRiskLevel,
)
from app.tools.registry import (
    ToolAlreadyRegisteredError,
    ToolNotFoundError,
    ToolRegistry,
)


class DeploymentStatusArgs(BaseModel):
    service_name: str


def get_deployment_status(args: DeploymentStatusArgs) -> dict:
    return {
        "service": args.service_name,
        "status": "healthy",
    }


def create_contract(
    version: str = "1.0.0",
) -> ToolContract:
    return ToolContract(
        name="deployment.get_status",
        version=version,
        description="Retrieve deployment status for a service.",
        args_schema=DeploymentStatusArgs,
        risk_level=ToolRiskLevel.LOW,
        required_permissions=frozenset({
            "deployment:read",
        }),
        idempotent=True,
    )


def test_register_and_resolve_tool():
    registry = ToolRegistry()
    contract = create_contract()

    registry.register(contract, get_deployment_status)

    registered = registry.resolve(
        "deployment.get_status",
        "1.0.0",
    )

    assert registered.contract == contract
    assert registered.handler is get_deployment_status


def test_duplicate_registration_is_rejected():
    registry = ToolRegistry()
    contract = create_contract()

    registry.register(contract, get_deployment_status)

    with pytest.raises(ToolAlreadyRegisteredError):
        registry.register(contract, get_deployment_status)


def test_unknown_tool_is_rejected():
    registry = ToolRegistry()

    with pytest.raises(ToolNotFoundError):
        registry.resolve(
            "deployment.delete",
            "1.0.0",
        )


def test_exact_version_resolution():
    registry = ToolRegistry()

    v1 = create_contract("1.0.0")
    v2 = create_contract("2.0.0")

    registry.register(v1, get_deployment_status)
    registry.register(v2, get_deployment_status)

    assert registry.resolve(
        "deployment.get_status",
        "1.0.0",
    ).contract.version == "1.0.0"

    assert registry.resolve(
        "deployment.get_status",
        "2.0.0",
    ).contract.version == "2.0.0"


def test_list_contracts_returns_sorted_snapshot():
    registry = ToolRegistry()

    second = ToolContract(
        name="incident.get_details",
        version="1.0.0",
        description="Retrieve details about an incident.",
        args_schema=DeploymentStatusArgs,
        risk_level=ToolRiskLevel.LOW,
        required_permissions=frozenset({"incident:read"}),
    )

    first = create_contract()

    registry.register(second, get_deployment_status)
    registry.register(first, get_deployment_status)

    contracts = registry.list_contracts()

    assert len(contracts) == 2
    assert contracts[0].name == "deployment.get_status"
    assert contracts[1].name == "incident.get_details"


def test_registry_rejects_non_callable_handler():
    registry = ToolRegistry()

    with pytest.raises(TypeError):
        registry.register(
            create_contract(),
            "not-a-function",
        )

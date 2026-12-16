
from pydantic import BaseModel, Field, ValidationError

from app.tools.contracts import (
    ToolContract,
    ToolRiskLevel,
)


class DeploymentStatusArgs(BaseModel):
    environment: str = Field(
        pattern=r"^(development|staging|production)$"
    )
    service_name: str = Field(min_length=2, max_length=100)


contract = ToolContract(
    name="deployment.get_status",
    version="1.0.0",
    description="Retrieve the current deployment status of a service.",
    args_schema=DeploymentStatusArgs,
    risk_level=ToolRiskLevel.LOW,
    required_permissions=frozenset({
        "deployment:read",
    }),
    timeout_seconds=5,
    requires_approval=False,
    idempotent=True,
)

print("CONTRACT CREATED")
print(contract.model_dump(exclude={"args_schema"}))

print("\nLLM INPUT SCHEMA")
print(contract.input_json_schema())

print("\nARGUMENT VALIDATION")

valid_arguments = DeploymentStatusArgs(
    environment="production",
    service_name="payment-service",
)

print(valid_arguments.model_dump())

print("\nINVALID ARGUMENT TEST")

try:
    DeploymentStatusArgs(
        environment="unknown",
        service_name="payment-service",
    )
except ValidationError as exc:
    print("Rejected invalid arguments:")
    print(exc)

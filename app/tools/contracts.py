
from enum import StrEnum
from typing import Type

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


class ToolRiskLevel(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ToolContract(BaseModel):
    """
    Immutable metadata contract for an executable agent tool.

    This model describes what a tool is allowed to do.
    It does not execute the tool.
    """

    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        frozen=True,
        extra="forbid",
    )

    name: str = Field(
        min_length=3,
        max_length=128,
        description="Globally unique tool identifier.",
    )

    version: str = Field(
        pattern=r"^\d+\.\d+\.\d+$",
        description="Semantic version of the tool contract.",
    )

    description: str = Field(
        min_length=10,
        max_length=1000,
    )

    args_schema: Type[BaseModel] = Field(
        description="Pydantic model defining accepted arguments."
    )

    risk_level: ToolRiskLevel

    required_permissions: frozenset[str] = Field(
        min_length=1,
    )

    timeout_seconds: float = Field(
        default=10.0,
        gt=0,
        le=120,
    )

    requires_approval: bool = False

    idempotent: bool = False

    @field_validator("name")
    @classmethod
    def validate_tool_name(cls, value: str) -> str:
        import re

        if not re.fullmatch(
            r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+",
            value,
        ):
            raise ValueError(
                "Tool name must use namespace.action format. "
                "Example: deployment.get_status"
            )

        return value

    @field_validator("required_permissions")
    @classmethod
    def validate_permissions(
        cls,
        permissions: frozenset[str],
    ) -> frozenset[str]:

        if not permissions:
            raise ValueError(
                "Every tool must require at least one permission."
            )

        for permission in permissions:
            if not permission.strip():
                raise ValueError(
                    "Permission names cannot be empty."
                )

        return permissions

    @field_validator("args_schema")
    @classmethod
    def validate_argument_schema(
        cls,
        schema: Type[BaseModel],
    ) -> Type[BaseModel]:

        if not isinstance(schema, type) or not issubclass(
            schema, BaseModel
        ):
            raise ValueError(
                "args_schema must be a Pydantic BaseModel class."
            )

        return schema

    @model_validator(mode="after")
    def enforce_risk_policy(self):

        if (
            self.risk_level in {
                ToolRiskLevel.HIGH,
                ToolRiskLevel.CRITICAL,
            }
            and not self.requires_approval
        ):
            raise ValueError(
                "High-risk and critical tools must require approval."
            )

        return self

    def input_json_schema(self) -> dict:
        """
        Return the JSON Schema consumed by an LLM tool interface.
        """

        return self.args_schema.model_json_schema()

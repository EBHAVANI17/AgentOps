
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AgentIdentity(BaseModel):
    """
    Trusted identity context created by the authentication layer.

    Never construct this directly from an LLM response or an
    unverified HTTP request body.
    """

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
    )

    agent_id: str = Field(
        min_length=3,
        max_length=128,
    )

    tenant_id: str = Field(
        min_length=1,
        max_length=128,
    )

    issuer: str = Field(
        min_length=1,
        max_length=256,
    )

    subject_type: Literal["service", "user"] = "service"

    permissions: frozenset[str] = Field(
        default_factory=frozenset,
    )

    @field_validator("permissions")
    @classmethod
    def validate_permissions(
        cls,
        permissions: frozenset[str],
    ) -> frozenset[str]:

        if any(not permission.strip() for permission in permissions):
            raise ValueError("Permission names cannot be empty.")

        return permissions

"""
AgentOps Platform — Domain & Transport Schemas.

Defines pure Pydantic v2 transport models for declarative tool definitions,
tool invocation envelopes, and client task submission contracts.

NOTE: These schemas represent decoupled API transport interchange contracts.
They do NOT imply or guarantee durable database persistence, general-purpose
worker dispatch, or multi-turn task execution under SQL Contract Revision 1.10.
"""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Any, Dict, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


class ToolRiskLevel(StrEnum):
    """Enumeration of operational risk categories for tools."""
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class ToolDefinition(BaseModel):
    """Declarative specification for an agent tool contract."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[a-zA-Z0-9_\-\.]+$",
        description="Unique identifier for the tool."
    )
    version: str = Field(
        pattern=r"^\d+\.\d+\.\d+$",
        description="Semantic version string (e.g. 1.0.0)."
    )
    description: str = Field(
        min_length=1,
        max_length=2048,
        description="Human-readable description of tool capability and side effects."
    )
    risk_level: ToolRiskLevel = Field(
        default=ToolRiskLevel.LOW,
        description="Operational risk tier determining approval and sandbox policies."
    )
    requires_approval: bool = Field(
        default=False,
        description="Whether tool invocation requires explicit human/operator authorization."
    )
    parameter_schema: Dict[str, Any] = Field(
        default_factory=dict,
        description="JSON Schema specification for tool arguments."
    )


class ToolInvocationRequest(BaseModel):
    """In-memory invocation payload for tool execution."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    execution_id: UUID = Field(
        description="Unique execution identifier bounding this tool action."
    )
    tool_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[a-zA-Z0-9_\-\.]+$",
        description="Name of the target tool to invoke."
    )
    arguments: Dict[str, Any] = Field(
        default_factory=dict,
        description="Arguments passed to the tool, matching its parameter_schema."
    )


class ToolInvocationResponse(BaseModel):
    """Result envelope of a tool execution attempt."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    execution_id: UUID = Field(
        description="Unique execution identifier bounding this tool action."
    )
    tool_name: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[a-zA-Z0-9_\-\.]+$",
        description="Name of the invoked tool."
    )
    status: str = Field(
        pattern=r"^(SUCCESS|FAILED|DENIED)$",
        description="Outcome status of the invocation."
    )
    output: Optional[Any] = Field(
        default=None,
        description="Tool execution output if succeeded."
    )
    error: Optional[str] = Field(
        default=None,
        description="Error description if execution failed or was denied."
    )
    duration_ms: int = Field(
        ge=0,
        description="Execution duration in milliseconds."
    )


class TaskSubmissionRequest(BaseModel):
    """
    Client transport envelope for submitting an agent task.

    DISCLAIMER: Transport representation only. This model defines the client
    task submission envelope. It does NOT imply or guarantee durable database
    creation, database persistence, worker claiming, or execution under
    frozen SQL Contract Revision 1.10.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    prompt: str = Field(
        min_length=1,
        max_length=32768,
        description="Natural language instruction or goal for the agent."
    )
    agent_id: str = Field(
        min_length=1,
        max_length=128,
        description="Target registered agent identity to execute the task."
    )
    parameters: Dict[str, Any] = Field(
        default_factory=dict,
        description="Optional execution parameters and constraints."
    )


class TaskStatusResponse(BaseModel):
    """
    Client transport envelope representing task execution status.

    DISCLAIMER: Transport representation only. General-purpose task lifecycle
    and status retrieval are unsupported by frozen Revision 1.10 database tables.
    """
    model_config = ConfigDict(frozen=True, extra="forbid")

    task_id: UUID = Field(
        description="Unique identifier for the submitted task."
    )
    status: str = Field(
        pattern=r"^(SUBMITTED|PENDING|EXECUTING|COMPLETED|FAILED)$",
        description="Current lifecycle status of the task."
    )
    result: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Final task output or synthesis if completed."
    )
    error: Optional[str] = Field(
        default=None,
        description="Error description if task failed."
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp of task submission."
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="UTC timestamp of last status update."
    )

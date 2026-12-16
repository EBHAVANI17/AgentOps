"""
AgentOps Platform — Canonical 24 Physical Tables Schema Declarations.
Architecture Version: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Specification: AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md (§6.1)

Defines production SQLAlchemy declarative models for all 24 Canonical Tables:
1.  public.tenants
2.  public.principals
3.  public.agents
4.  public.workflows
5.  public.workflow_nodes
6.  public.tasks
7.  public.task_attempts
8.  public.task_checkpoints
9.  public.task_fencing_tokens
10. public.tool_registrations
11. public.tool_invocations
12. public.side_effect_records
13. public.idempotency_records
14. public.interactive_approvals
15. public.approval_signatures
16. public.provider_deployments
17. public.policies
18. public.policy_versions
19. public.memory_records (LIST-partitioned)
20. public.evaluation_datasets
21. public.evaluation_runs
22. public.transactional_outbox (RANGE-partitioned)
23. public.transactional_inbox
24. public.audit_events (RANGE-partitioned & WORM protected)

Relationship to the deployed database (read before using these models):
- These models describe the Phase 4 TARGET schema. Most of these tables have
  no Alembic migration yet (Phase 4 schema work is deferred), and Alembic's
  env.py does not load this module, so autogenerate never sees them.
- Three tables already exist through the additive interim migration
  ``e2e5002``: ``tasks``, ``task_checkpoints`` and ``task_fencing_tokens``.
  The deployed versions use ``tenant_id varchar(128)`` without a foreign key
  to ``tenants`` (that table does not exist yet), ``tasks.principal_id`` is
  nullable, and ``task_fencing_tokens.leased_to_worker`` is nullable. The
  runtime accesses those tables with raw SQL, not through these models.
- ``tenant_id`` on checkpoints and fencing tokens is part of both designs:
  RLS depends on it and the claim/checkpoint SQL writes it.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


# ==============================================================================
# DOMAIN 1: TENANCY & IDENTITY (Tables 1, 2, 3, 16, 17, 18)
# ==============================================================================

class TenantModel(Base):
    """Table 1: public.tenants — Root multi-tenant entity."""
    __tablename__ = "tenants"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    data_residency_region: Mapped[str] = mapped_column(String(32), nullable=False, default="us-east-1")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PrincipalModel(Base):
    """Table 2: public.principals — Security principals within tenants."""
    __tablename__ = "principals"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "external_id", name="uq_principals_tenant_ext_id"),
        Index("ix_principals_tenant", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    external_id: Mapped[str] = mapped_column(String(256), nullable=False)
    principal_type: Mapped[str] = mapped_column(String(32), nullable=False, default="USER")
    roles: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    permissions: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class CanonicalAgentModel(Base):
    """Table 3: public.agents — Registered agent instances."""
    __tablename__ = "canonical_agents"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "agent_name", name="uq_canonical_agents_tenant_name"),
        Index("ix_canonical_agents_tenant", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    baseline_model: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ProviderDeploymentModel(Base):
    """Table 16: public.provider_deployments — External model provider configurations."""
    __tablename__ = "provider_deployments"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "provider_id", "model_id", name="uq_provider_deployments_tenant_model"),
        Index("ix_provider_deployments_tenant", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    provider_id: Mapped[str] = mapped_column(String(64), nullable=False)
    model_id: Mapped[str] = mapped_column(String(64), nullable=False)
    residency_region: Mapped[str] = mapped_column(String(32), nullable=False)
    revocation_check_url: Mapped[str] = mapped_column(String(512), nullable=False)
    has_subprocessors: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    signature_envelope: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PolicyModel(Base):
    """Table 17: public.policies — Governance & compliance policies."""
    __tablename__ = "policies"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "policy_name", name="uq_policies_tenant_name"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    policy_name: Mapped[str] = mapped_column(String(128), nullable=False)
    policy_type: Mapped[str] = mapped_column(String(64), nullable=False, default="REGO_OPA")
    is_enforced: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PolicyVersionModel(Base):
    """Table 18: public.policy_versions — Versioned Rego/WASM policy scripts."""
    __tablename__ = "policy_versions"
    __table_args__ = (
        ForeignKeyConstraint(["policy_id"], ["policies.id"], ondelete="CASCADE"),
        UniqueConstraint("policy_id", "version", name="uq_policy_versions_ver"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    policy_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    version: Mapped[str] = mapped_column(String(32), nullable=False)
    rego_script: Mapped[str] = mapped_column(Text, nullable=False)
    compiled_wasm_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


# ==============================================================================
# DOMAIN 2: WORKFLOWS & TASKS (Tables 4, 5, 6, 7, 8, 9)
# ==============================================================================

class WorkflowModel(Base):
    """Table 4: public.workflows — Orchestrated multi-step workflows."""
    __tablename__ = "workflows"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        Index("ix_workflows_tenant", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class WorkflowNodeModel(Base):
    """Table 5: public.workflow_nodes — DAG nodes within workflows."""
    __tablename__ = "workflow_nodes"
    __table_args__ = (
        ForeignKeyConstraint(["workflow_id"], ["workflows.id"], ondelete="CASCADE"),
        UniqueConstraint("workflow_id", "node_key", name="uq_workflow_nodes_key"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    workflow_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    node_key: Mapped[str] = mapped_column(String(64), nullable=False)
    step_type: Mapped[str] = mapped_column(String(64), nullable=False)
    dependencies: Mapped[List[str]] = mapped_column(JSONB, nullable=False, default=list)


class TaskModel(Base):
    """Table 6: public.tasks — Core unit of agent execution."""
    __tablename__ = "tasks"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        Index("ix_tasks_tenant_state", "tenant_id", "task_execution_state"),
        CheckConstraint(
            "task_execution_state IN ('QUEUED', 'RUNNING', 'AWAITING_APPROVAL', 'COMPLETED', 'FAILED', 'CANCELLED', 'AWAITING_RECONCILIATION')",
            name="ck_tasks_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    principal_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False)
    task_execution_state: Mapped[str] = mapped_column(String(32), nullable=False, default="QUEUED")
    prompt_payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result_payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class TaskAttemptModel(Base):
    """Table 7: public.task_attempts — Individual attempt records per task."""
    __tablename__ = "task_attempts"
    __table_args__ = (
        ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        Index("ix_task_attempts_task", "task_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    attempt_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    worker_node_id: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="STARTED")
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class TaskCheckpointModel(Base):
    """Table 8: public.task_checkpoints — Incremental execution checkpoints."""
    __tablename__ = "task_checkpoints"
    __table_args__ = (
        ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("task_id", "checkpoint_sequence", name="uq_task_checkpoints_seq"),
        Index("ix_task_checkpoints_task", "task_id", "checkpoint_sequence"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    # tenant_id: required by RLS and written by app.orchestration.worker._checkpoint
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    checkpoint_sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_state: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class TaskFencingTokenModel(Base):
    """Table 9: public.task_fencing_tokens — Monotonic fencing leases for tasks."""
    __tablename__ = "task_fencing_tokens"
    __table_args__ = (
        ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("task_id", name="uq_task_fencing_tokens_task"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    # tenant_id: required by RLS and inserted by app.db.fencing.CLAIM_TASK_CTE_SQL
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    current_token: Mapped[int] = mapped_column(BigInteger, nullable=False, default=1)
    leased_to_worker: Mapped[str] = mapped_column(String(128), nullable=False)
    lease_expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


# ==============================================================================
# DOMAIN 3: TOOLS, SIDE EFFECTS & APPROVALS (Tables 10, 11, 12, 13, 14, 15)
# ==============================================================================

class ToolRegistrationModel(Base):
    """Table 10: public.tool_registrations — Declarative tool contracts."""
    __tablename__ = "tool_registrations"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "tool_name", "tool_version", name="uq_tool_reg_tenant_ver"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    tool_version: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_level: Mapped[str] = mapped_column(String(32), nullable=False, default="LOW")
    requires_approval: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    parameter_schema: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ToolInvocationModel(Base):
    """Table 11: public.tool_invocations — Tool call execution instances."""
    __tablename__ = "tool_invocations"
    __table_args__ = (
        ForeignKeyConstraint(["task_id"], ["tasks.id"], ondelete="CASCADE"),
        Index("ix_tool_invocations_task", "task_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    tool_version: Mapped[str] = mapped_column(String(32), nullable=False)
    canonical_argument_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    invocation_state: Mapped[str] = mapped_column(String(32), nullable=False, default="RUNNING")
    effective_arguments: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result_payload: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    dispatched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class SideEffectRecordModel(Base):
    """Table 12: public.side_effect_records — External side-effect correlation ledger."""
    __tablename__ = "side_effect_records"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "client_operation_id", name="uq_side_effects_tenant_op"),
        Index("ix_side_effects_tenant", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    client_operation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    business_operation_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    tool_invocation_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    canonical_argument_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    side_effect_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    downstream_response: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    dispatched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class IdempotencyRecordModel(Base):
    """Table 13: public.idempotency_records — Request-level idempotency store."""
    __tablename__ = "idempotency_records"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_idempotency_tenant_key"),
        Index("ix_idempotency_tenant", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(256), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class InteractiveApprovalModel(Base):
    """Table 14: public.interactive_approvals — Multi-party human approval records."""
    __tablename__ = "interactive_approvals"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "nonce", name="uq_approvals_tenant_nonce"),
        Index("ix_approvals_tenant", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    task_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    nonce: Mapped[str] = mapped_column(String(64), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    tool_version: Mapped[str] = mapped_column(String(32), nullable=False)
    risk_tier: Mapped[str] = mapped_column(String(32), nullable=False)
    approval_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    approval_state: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    required_quorum: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class ApprovalSignatureModel(Base):
    """Table 15: public.approval_signatures — Individual cryptographic signatures on approvals."""
    __tablename__ = "approval_signatures"
    __table_args__ = (
        ForeignKeyConstraint(["approval_id"], ["interactive_approvals.id"], ondelete="CASCADE"),
        Index("ix_approval_signatures_app", "approval_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    approval_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    approver_id: Mapped[str] = mapped_column(String(128), nullable=False)
    signature_data: Mapped[str] = mapped_column(Text, nullable=False)
    signed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


# ==============================================================================
# DOMAIN 4: MEMORY & EVALUATION (Tables 19, 20, 21)
# ==============================================================================

class MemoryRecordModel(Base):
    """Table 19: public.memory_records — LIST-partitioned long-term agent memory."""
    __tablename__ = "canonical_memory_records"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        Index("ix_memory_records_tenant", "tenant_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False)
    memory_type: Mapped[str] = mapped_column(String(32), nullable=False, default="EPISODIC")
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding_metadata: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class EvaluationDatasetModel(Base):
    """Table 20: public.evaluation_datasets — Golden evaluation benchmarks."""
    __tablename__ = "evaluation_datasets"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    item_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class EvaluationRunModel(Base):
    """Table 21: public.evaluation_runs — Automated agent evaluation results."""
    __tablename__ = "canonical_evaluation_runs"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        ForeignKeyConstraint(["dataset_id"], ["evaluation_datasets.id"], ondelete="CASCADE"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    dataset_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    metrics: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


# ==============================================================================
# DOMAIN 5: MESSAGING & AUDIT (Tables 22, 23, 24)
# ==============================================================================

class TransactionalOutboxModel(Base):
    """Table 22: public.transactional_outbox — Guaranteed event delivery outbox."""
    __tablename__ = "transactional_outbox"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        Index("ix_outbox_tenant_status", "tenant_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    destination_topic: Mapped[str] = mapped_column(String(128), nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class TransactionalInboxModel(Base):
    """Table 23: public.transactional_inbox — Deduplication and idempotent consumer inbox."""
    __tablename__ = "transactional_inbox"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "message_id", name="uq_inbox_tenant_message"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    message_id: Mapped[str] = mapped_column(String(128), nullable=False)
    source_topic: Mapped[str] = mapped_column(String(128), nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class CanonicalAuditEventModel(Base):
    """Table 24: public.audit_events — Immutable, RANGE-partitioned WORM audit log."""
    __tablename__ = "canonical_audit_events"
    __table_args__ = (
        ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="CASCADE"),
        Index("ix_canonical_audit_tenant_time", "tenant_id", "occurred_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    tenant_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    execution_id: Mapped[str] = mapped_column(String(128), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(128), nullable=False)
    agent_id: Mapped[str] = mapped_column(String(128), nullable=False)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    duration_ms: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    chain_hmac: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    metadata_payload: Mapped[Dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)

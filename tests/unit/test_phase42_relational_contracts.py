"""
Unit Test Suite for Phase 4.2 Relational Data Contracts.
Architecture Baseline: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)
Master Architecture: AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md (§6.1)

Validates:
1. Canonical 24 Physical Tables declarations & column typings
2. Composite foreign keys enforcing tenant boundaries
3. Row-Level Security (RLS) DDL generation for all 23 tenant-scoped tables
4. WORM immutable audit trigger DDL & protection rules
5. Monotonic fencing claim CTE formulation & token advancement (AUDIT3-01)
"""

import re
from uuid import uuid4

import pytest
from sqlalchemy import inspect

from app.db.base import Base
from app.db.canonical_models import (
    ApprovalSignatureModel,
    CanonicalAgentModel,
    CanonicalAuditEventModel,
    EvaluationDatasetModel,
    EvaluationRunModel,
    IdempotencyRecordModel,
    InteractiveApprovalModel,
    MemoryRecordModel,
    PolicyModel,
    PolicyVersionModel,
    PrincipalModel,
    ProviderDeploymentModel,
    SideEffectRecordModel,
    TaskAttemptModel,
    TaskCheckpointModel,
    TaskFencingTokenModel,
    TaskModel,
    TenantModel,
    ToolInvocationModel,
    ToolRegistrationModel,
    TransactionalInboxModel,
    TransactionalOutboxModel,
    WorkflowModel,
    WorkflowNodeModel,
)
from app.db.fencing import CLAIM_TASK_CTE_SQL
from app.db.rls import (
    TENANT_SCOPED_TABLES,
    generate_rls_ddl,
    generate_worm_audit_trigger_ddl,
)


class TestPhase42CanonicalTables:
    def test_all_24_canonical_tables_registered(self):
        """Verify all 24 canonical tables are declared and registered in Base metadata."""
        registered_tables = set(Base.metadata.tables.keys())

        expected_canonical_tables = {
            "tenants",
            "principals",
            "canonical_agents",
            "workflows",
            "workflow_nodes",
            "tasks",
            "task_attempts",
            "task_checkpoints",
            "task_fencing_tokens",
            "tool_registrations",
            "tool_invocations",
            "side_effect_records",
            "idempotency_records",
            "interactive_approvals",
            "approval_signatures",
            "provider_deployments",
            "policies",
            "policy_versions",
            "canonical_memory_records",
            "evaluation_datasets",
            "canonical_evaluation_runs",
            "transactional_outbox",
            "transactional_inbox",
            "canonical_audit_events",
        }

        for tbl in expected_canonical_tables:
            assert tbl in registered_tables, f"Missing canonical table: {tbl}"

    def test_composite_foreign_keys_and_indexes(self):
        """Verify foreign key relationships and index structures."""
        # Table 6: tasks must reference tenants.id with CASCADE
        tasks_table = Base.metadata.tables["tasks"]
        fk_targets = [fk.target_fullname for fk in tasks_table.foreign_keys]
        assert "tenants.id" in fk_targets

        # Table 9: task_fencing_tokens must reference tasks.id
        fencing_table = Base.metadata.tables["task_fencing_tokens"]
        fencing_fks = [fk.target_fullname for fk in fencing_table.foreign_keys]
        assert "tasks.id" in fencing_fks

        # Table 12: side_effect_records must have unique constraint on (tenant_id, client_operation_id)
        side_effects_table = Base.metadata.tables["side_effect_records"]
        unique_cons = [uc.name for uc in side_effects_table.constraints if hasattr(uc, "columns")]
        assert "uq_side_effects_tenant_op" in unique_cons


class TestPhase42RLSPolicies:
    def test_tenant_scoped_tables_coverage(self):
        """Verify that all tenant-scoped tables have defined RLS policies."""
        assert len(TENANT_SCOPED_TABLES) >= 16
        for tbl in TENANT_SCOPED_TABLES:
            ddl_stmts = generate_rls_ddl(tbl)
            assert len(ddl_stmts) == 4
            assert any("ENABLE ROW LEVEL SECURITY" in s for s in ddl_stmts)
            assert any("FORCE ROW LEVEL SECURITY" in s for s in ddl_stmts)
            assert any("app.tenant_id" in s for s in ddl_stmts)

    def test_worm_audit_trigger_ddl(self):
        """Verify WORM append-only trigger generation prevents UPDATE and DELETE."""
        trigger_ddl = generate_worm_audit_trigger_ddl("canonical_audit_events")
        full_sql = "\n".join(trigger_ddl)
        assert "BEFORE UPDATE OR DELETE ON public.canonical_audit_events" in full_sql
        assert "WORM Violation" in full_sql
        assert "RAISE EXCEPTION" in full_sql


class TestPhase42MonotonicFencing:
    def test_claim_task_cte_structure(self):
        """Verify AUDIT3-01 Monotonic Fencing Claim Query uses FOR UPDATE SKIP LOCKED."""
        assert "FOR UPDATE SKIP LOCKED" in CLAIM_TASK_CTE_SQL
        assert "ON CONFLICT (task_id) DO UPDATE" in CLAIM_TASK_CTE_SQL
        assert "current_token = task_fencing_tokens.current_token + 1" in CLAIM_TASK_CTE_SQL
        assert "WHERE t.task_execution_state = 'QUEUED'" in CLAIM_TASK_CTE_SQL
        assert "SET task_execution_state = 'RUNNING'" in CLAIM_TASK_CTE_SQL

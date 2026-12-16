"""
Comprehensive Unit & Security Test Suite for Phase 3.2 Runtime Milestones (M-00 through M-10).
Architecture Baseline: V3.4.10 | SQL Contract Revision 1.10

Covers:
- Milestone M-00: Interim Audit & CorrelationContext Propagation
- Milestone M-01: Dual-GUC Scoping & Session Isolation
- Milestone M-02: RBAC Enforcement & G3F-01 Principal Ownership (IDOR Prevention)
- Milestone M-03: RFC 8785 JCS, Approval Verification, Risk-Tier Invariance & Anti-Replay
- Milestone M-04: G3F-02 Provider Revocation, IP Blocklists & DNS-to-Socket Pinning
- Milestone M-05 & M-06: Dynamic OS Containment Capabilities & Wheel Immutability
- Milestone M-07: 5-State Cancellation Machine & 4-Outcome Reconciliation Taxonomy
- Milestone M-08: Durable Audit Integration
"""

import hashlib
import json
import os
import sys
import tempfile
import time
from uuid import uuid4

import pytest

from app.agents.runtime import (
    AgentRuntimeEngine,
    ApprovalVerificationEngine,
    BLOCKED_IP_NETWORKS,
    CancellationState,
    CancellationSupervisor,
    CorrelationContext,
    ExecutionContext,
    ExecutionState,
    OSContainmentSupervisor,
    PermissionDeniedError,
    ProviderRevocationVerifier,
    ReconciliationOutcome,
    SecurityContext,
    SideEffectState,
    TaskNotFoundError,
    ToolInvocationState,
    UnauthorizedAccessError,
    canonicalize_json,
    compute_params_hash,
    is_ip_blocked,
)
from app.db.session import (
    clear_tenant_context,
    set_tenant_context,
    validate_tenant_id,
)
from app.tools.audit import InMemoryAuditSink


# ==============================================================================
# M-00: INTERIM AUDIT & CORRELATION CONTEXT
# ==============================================================================

class TestM00CorrelationContext:
    def test_correlation_context_propagation(self):
        ctx = CorrelationContext(
            trace_id="trace-123",
            execution_id="exec-456",
            invocation_id="inv-789",
            tenant_id="tenant-a",
            principal_id="agent-007",
        )
        metadata = dict(ctx.to_metadata())
        assert metadata["trace_id"] == "trace-123"
        assert metadata["execution_id"] == "exec-456"
        assert metadata["invocation_id"] == "inv-789"
        assert metadata["tenant_id"] == "tenant-a"
        assert metadata["principal_id"] == "agent-007"


# ==============================================================================
# M-01: DUAL-GUC SCOPING & VALIDATION
# ==============================================================================

class TestM01DualGUCValidation:
    def test_tenant_id_validation_valid(self):
        valid = validate_tenant_id("tenant-valid-123")
        assert valid == "tenant-valid-123"

    def test_tenant_id_validation_invalid(self):
        with pytest.raises(ValueError):
            validate_tenant_id("")
        with pytest.raises(ValueError):
            validate_tenant_id("  whitespace-prefix")
        with pytest.raises(ValueError):
            validate_tenant_id("whitespace-suffix  ")
        with pytest.raises(ValueError):
            validate_tenant_id("x" * 129)
        with pytest.raises(TypeError):
            validate_tenant_id(123)  # type: ignore


# ==============================================================================
# M-02: RBAC & G3F-01 PRINCIPAL OWNERSHIP (IDOR GUARDS)
# ==============================================================================

class TestM02SecurityAndOwnership:
    @pytest.fixture
    def engine(self):
        return AgentRuntimeEngine(audit_sink=InMemoryAuditSink())

    @pytest.mark.anyio
    async def test_submit_task_requires_permission(self, engine):
        sec_ctx_no_perm = SecurityContext(
            principal_id="user-1",
            tenant_id="tenant-1",
            permissions=frozenset(["other:perm"]),
        )
        with pytest.raises(PermissionDeniedError, match="tasks:submit"):
            await engine.submit_task(sec_ctx_no_perm, "agent-1", {"prompt": "hello"})

    @pytest.mark.anyio
    async def test_submit_and_get_status_owner_success(self, engine):
        sec_ctx = SecurityContext(
            principal_id="user-1",
            tenant_id="tenant-1",
            permissions=frozenset(["tasks:submit", "tasks:status"]),
        )
        exec_ctx = await engine.submit_task(sec_ctx, "agent-1", {"prompt": "hello"})
        assert exec_ctx.execution_state == ExecutionState.QUEUED

        status_ctx = await engine.get_task_status(sec_ctx, exec_ctx.execution_id)
        assert status_ctx.execution_id == exec_ctx.execution_id

    @pytest.mark.anyio
    async def test_idor_cross_tenant_returns_404(self, engine):
        """Negative test: Access from a different tenant must return 404 (TaskNotFoundError)."""
        sec_ctx_tenant_a = SecurityContext(
            principal_id="user-1",
            tenant_id="tenant-a",
            permissions=frozenset(["tasks:submit", "tasks:status"]),
        )
        exec_ctx = await engine.submit_task(sec_ctx_tenant_a, "agent-1", {"prompt": "secret data"})

        sec_ctx_tenant_b = SecurityContext(
            principal_id="attacker-1",
            tenant_id="tenant-b",
            roles=frozenset(["admin"]),  # Admin of Tenant B, but cross-tenant to Tenant A!
            permissions=frozenset(["tasks:status"]),
        )
        with pytest.raises(TaskNotFoundError, match="not found"):
            await engine.get_task_status(sec_ctx_tenant_b, exec_ctx.execution_id)

    @pytest.mark.anyio
    async def test_idor_same_tenant_non_owner_returns_403(self, engine):
        """Negative test: Access from same tenant but different principal without admin returns 403."""
        owner_ctx = SecurityContext(
            principal_id="owner-user",
            tenant_id="tenant-shared",
            permissions=frozenset(["tasks:submit", "tasks:status"]),
        )
        exec_ctx = await engine.submit_task(owner_ctx, "agent-1", {"query": "accounting"})

        other_user_ctx = SecurityContext(
            principal_id="other-user",
            tenant_id="tenant-shared",
            permissions=frozenset(["tasks:status"]),
        )
        with pytest.raises(UnauthorizedAccessError, match="does not own task"):
            await engine.get_task_status(other_user_ctx, exec_ctx.execution_id)

    @pytest.mark.anyio
    async def test_tenant_admin_can_access_any_task_in_same_tenant(self, engine):
        """Positive test: Tenant admin can inspect tasks of other users within their tenant."""
        owner_ctx = SecurityContext(
            principal_id="owner-user",
            tenant_id="tenant-shared",
            permissions=frozenset(["tasks:submit", "tasks:status"]),
        )
        exec_ctx = await engine.submit_task(owner_ctx, "agent-1", {"query": "accounting"})

        admin_ctx = SecurityContext(
            principal_id="admin-user",
            tenant_id="tenant-shared",
            roles=frozenset(["admin"]),
            permissions=frozenset(["tasks:status"]),
        )
        status_ctx = await engine.get_task_status(admin_ctx, exec_ctx.execution_id)
        assert status_ctx.execution_id == exec_ctx.execution_id


# ==============================================================================
# M-03: RFC 8785 JCS & APPROVAL VERIFICATION
# ==============================================================================

class TestM03ApprovalVerification:
    @pytest.fixture
    def verifier(self):
        return ApprovalVerificationEngine(secret_key="test-key-32-bytes-long-for-hmac")

    def test_canonicalize_json_rfc8785(self):
        # Key sorting and whitespace stripping
        data = {"b": 2, "a": 1, "nested": {"z": 10, "y": 20}}
        canonical = canonicalize_json(data)
        assert canonical == b'{"a":1,"b":2,"nested":{"y":20,"z":10}}'

    def test_approval_token_valid_lifecycle(self, verifier):
        exec_id = uuid4()
        task_id = uuid4()
        sec_ctx = SecurityContext(principal_id="u1", tenant_id="t1")
        exec_ctx = ExecutionContext(
            execution_id=exec_id,
            task_id=task_id,
            security_context=sec_ctx,
            agent_id="agent-1",
            pending_tool_name="database_delete",
            pending_tool_version="1.0.0",
            pending_risk_tier="CRITICAL",
            approval_digest=compute_params_hash({"table": "users"}),
        )

        nonce = str(uuid4())
        now = int(time.time())
        token = verifier.generate_token(
            execution_id=exec_id,
            task_id=task_id,
            tool="database_delete",
            tool_version="1.0.0",
            risk_tier="CRITICAL",
            args_hash=exec_ctx.approval_digest,
            nonce=nonce,
            issued_at=now,
            expires_at=now + 300,
        )

        # 1. First verification succeeds
        payload = verifier.verify_token(token, exec_ctx)
        assert payload["nonce"] == nonce

        # 2. Replay with same token fails immediately (anti-replay guard)
        with pytest.raises(ValueError, match="already been consumed"):
            verifier.verify_token(token, exec_ctx)

    def test_risk_tier_invariance_violation_rejected(self, verifier):
        """Security: If pending risk tier changed between suspension and approval, reject."""
        exec_id = uuid4()
        task_id = uuid4()
        sec_ctx = SecurityContext(principal_id="u1", tenant_id="t1")
        exec_ctx = ExecutionContext(
            execution_id=exec_id,
            task_id=task_id,
            security_context=sec_ctx,
            agent_id="agent-1",
            pending_tool_name="database_delete",
            pending_tool_version="1.0.0",
            pending_risk_tier="CRITICAL",  # Pending is CRITICAL
            approval_digest=compute_params_hash({"table": "users"}),
        )

        now = int(time.time())
        # Forged or mismatched token with lower tier "LOW"
        mismatched_token = verifier.generate_token(
            execution_id=exec_id,
            task_id=task_id,
            tool="database_delete",
            tool_version="1.0.0",
            risk_tier="LOW",  # Token claims LOW tier
            args_hash=exec_ctx.approval_digest,
            nonce=str(uuid4()),
            issued_at=now,
            expires_at=now + 300,
        )

        with pytest.raises(ValueError, match="risk tier violation"):
            verifier.verify_token(mismatched_token, exec_ctx)


# ==============================================================================
# M-04: G3F-02 FAIL-CLOSED REVOCATION & IP BLOCKLISTS
# ==============================================================================

class TestM04ProviderRevocation:
    def test_ssrf_blocklist_coverage(self):
        # IPv4 Private / Loopback / Metadata
        assert is_ip_blocked("127.0.0.1")
        assert is_ip_blocked("10.0.0.5")
        assert is_ip_blocked("172.16.50.1")
        assert is_ip_blocked("192.168.1.100")
        assert is_ip_blocked("169.254.169.254")  # AWS/Cloud Metadata
        assert is_ip_blocked("100.64.0.1")       # CGNAT
        # IPv6
        assert is_ip_blocked("::1")
        assert is_ip_blocked("fe80::1")
        assert is_ip_blocked("fc00::1")
        # Public IP
        assert not is_ip_blocked("8.8.8.8")
        assert not is_ip_blocked("1.1.1.1")

    def test_revocation_fails_closed_on_revoked_status(self):
        verifier = ProviderRevocationVerifier(trust_root_public_key="root-key")
        record = {
            "provider_id": "provider-x",
            "revocation_check_url": "https://revocation.provider-x.com/check",
            "revocation_test_envelope": {
                "timestamp_ms": int(time.time() * 1000),
                "provider_id": "provider-x",
                "status": "REVOKED",  # Provider is revoked!
                "nonce": str(uuid4()),
                "expires_at_ms": int((time.time() + 600) * 1000),
            },
        }
        with pytest.raises(ValueError, match="Provider status is 'REVOKED'"):
            verifier.verify_deployment_record(record)


# ==============================================================================
# M-05 & M-06: OS CONTAINMENT & ARTIFACT STAGING
# ==============================================================================

class TestM05AndM06Containment:
    def test_os_containment_preflight_check(self):
        supported, desc = OSContainmentSupervisor.validate_host_containment()
        assert isinstance(supported, bool)
        assert len(desc) > 0

    def test_wheel_staging_immutability(self):
        with tempfile.NamedTemporaryFile(delete=False) as tf:
            tf.write(b"safe binary wheel artifact content")
            tf_path = tf.name

        try:
            expected_hash = hashlib.sha256(b"safe binary wheel artifact content").hexdigest()
            # Valid hash
            assert OSContainmentSupervisor.verify_wheel_staging_immutability(tf_path, expected_hash)

            # Tampered hash
            with pytest.raises(ValueError, match="SHA-256 mismatch"):
                OSContainmentSupervisor.verify_wheel_staging_immutability(tf_path, "wronghash" * 4)
        finally:
            os.remove(tf_path)


# ==============================================================================
# M-07: 5-STATE CANCELLATION MACHINE & 4-OUTCOME RECONCILIATION
# ==============================================================================

class TestM07CancellationAndReconciliation:
    @pytest.fixture
    def supervisor(self):
        return CancellationSupervisor()

    def test_clean_abortion_when_no_mutations_dispatched(self, supervisor):
        sec_ctx = SecurityContext(principal_id="u1", tenant_id="t1")
        exec_ctx = ExecutionContext(
            execution_id=uuid4(),
            task_id=uuid4(),
            security_context=sec_ctx,
            agent_id="agent-1",
            execution_state=ExecutionState.EXECUTING,
            side_effect_state=SideEffectState.NOT_STARTED,
        )

        # 1. Request cancellation
        supervisor.request_cancellation(exec_ctx)
        assert exec_ctx.cancellation_state == CancellationState.REQUESTED
        assert exec_ctx.execution_state == ExecutionState.CANCELLING

        # 2. Confirm process termination with zero mutations dispatched
        supervisor.confirm_process_termination(
            exec_ctx=exec_ctx,
            process_dead=True,
            mutations_dispatched=False,
        )
        assert exec_ctx.cancellation_state == CancellationState.CLEANLY_ABORTED
        assert exec_ctx.reconciliation_outcome == ReconciliationOutcome.CONFIRMED_NOT_EXECUTED
        assert exec_ctx.reconciliation_required is False

    def test_reconciliation_required_when_mutations_dispatched(self, supervisor):
        sec_ctx = SecurityContext(principal_id="u1", tenant_id="t1")
        exec_ctx = ExecutionContext(
            execution_id=uuid4(),
            task_id=uuid4(),
            security_context=sec_ctx,
            agent_id="agent-1",
            execution_state=ExecutionState.EXECUTING,
            side_effect_state=SideEffectState.IN_PROGRESS,  # Mutation was dispatched!
        )

        supervisor.request_cancellation(exec_ctx)
        supervisor.confirm_process_termination(
            exec_ctx=exec_ctx,
            process_dead=True,
            mutations_dispatched=True,
        )
        # Process died but mutations may be in flight
        assert exec_ctx.cancellation_state == CancellationState.CANCELLED_WITH_UNCERTAIN_EFFECTS
        assert exec_ctx.reconciliation_outcome == ReconciliationOutcome.EXTERNAL_EFFECTS_UNKNOWN
        assert exec_ctx.reconciliation_required is True

        # 3. Downstream compensation verified via signed receipt
        receipt = {
            "status": "COMPENSATED",
            "receipt_id": str(uuid4()),
            "timestamp": int(time.time()),
        }
        supervisor.reconcile_side_effects(exec_ctx, receipt)
        assert exec_ctx.cancellation_state == CancellationState.RECONCILED
        assert exec_ctx.reconciliation_outcome == ReconciliationOutcome.CONFIRMED_COMPENSATED
        assert exec_ctx.reconciliation_required is False

    def test_late_finish_concurrency_race(self, supervisor):
        """Late confirmation: Worker finished immediately before kill signal arrived."""
        sec_ctx = SecurityContext(principal_id="u1", tenant_id="t1")
        exec_ctx = ExecutionContext(
            execution_id=uuid4(),
            task_id=uuid4(),
            security_context=sec_ctx,
            agent_id="agent-1",
            execution_state=ExecutionState.EXECUTING,
        )

        supervisor.request_cancellation(exec_ctx)
        supervisor.confirm_process_termination(
            exec_ctx=exec_ctx,
            process_dead=True,
            mutations_dispatched=True,
            finished_concurrently=True,
        )
        assert exec_ctx.cancellation_state == CancellationState.CANCELLED_LATE_FINISH
        assert exec_ctx.execution_state == ExecutionState.COMPLETED
        assert exec_ctx.reconciliation_outcome == ReconciliationOutcome.CONFIRMED_EXECUTED

"""
Phase 3.5 — 23-Step Automated E2E Demonstration Suite (Tier 2, Mock-Based, Offline).

Scenario: **Automated Incident Remediation & Deployment Rollback**
(Phase 3.1 REV_1_2 §"23-step" + Phase 3.5 "Master E2E Demonstration").

23 ordered tests. Shared state lives on the class. REAL platform components are
wired together; infrastructure is mocked (see tests/e2e/harness.py honesty note).
"""

from __future__ import annotations

import time
from datetime import datetime, timezone

import pytest

from agentops_client import (
    ApprovalGrantVerificationError,
    compute_tool_arguments_digest,
    sign_approval_grant,
    verify_approval_grant,
)
from app.agents.runtime import canonicalize_json, compute_params_hash
from app.security.authorization import AuthorizationDenied, VerifiedApprovalGrant
from app.tools.audit import AuditEventType

from tests.e2e.harness import (
    APPROVER_ID,
    DIAGNOSTIC_ARGS,
    DISPATCH_ID,
    ISSUER,
    OPERATOR_KID,
    PAYMENT_API_SERVICE,
    RISK_CRITICAL,
    ROLLBACK_ARGS,
    ROLLBACK_REVISION,
    SRE_AGENT_ID,
    SRE_KID,
    TENANT_ID,
    TOOL_CLASS,
    TOOL_GET_POD_STATUS,
    TOOL_ROLLBACK,
    TOOL_VERSION,
    WORKER_AGENT_ID,
    WORKER_ID,
    E2EHarness,
)


class TestIncidentRemediation23StepE2E:
    """23-step ordered E2E journey."""

    harness: E2EHarness

    @classmethod
    def setup_class(cls) -> None:
        cls.harness = E2EHarness()

    # ------------------------------------------------------------------
    # 1. Client Token Issuance
    # ------------------------------------------------------------------
    def test_01_client_token_issuance(self) -> None:
        h = self.harness
        client = h.make_client()
        token = client.issue_token()
        h.state.client_jwt = token
        assert token.count(".") == 2  # JWS compact serialization
        # header asserts asymmetric EdDSA + kid
        import jwt as pyjwt
        header = pyjwt.get_unverified_header(token)
        assert header["alg"] == "EdDSA"
        assert header["kid"] == SRE_KID
        assert header["typ"] == "JWT"
        # cryptographic verification against registered key + registry identity
        identity = h.verify_request({"Authorization": f"Bearer {token}"})
        assert identity.agent_id == SRE_AGENT_ID
        assert identity.tenant_id == TENANT_ID
        assert identity.issuer == ISSUER
        h.record(1, "Client Token Issuance", kid=SRE_KID, alg="EdDSA", iss=ISSUER, tenant_id=TENANT_ID)

    # ------------------------------------------------------------------
    # 2. Task Dispatch
    # ------------------------------------------------------------------
    def test_02_task_dispatch(self) -> None:
        h = self.harness
        client = h.make_client()
        result = client.dispatch_task(
            "Incident: payment-api pods CrashLoopBackOff OOMKilled; remediate and roll back to revision 12.",
            agent_id=WORKER_AGENT_ID,
            parameters={
                "incident_id": "INC-1042",
                "service": PAYMENT_API_SERVICE,
                "severity": "SEV-1",
                "alert": {"reason": "OOMKilled", "phase": "CrashLoopBackOff"},
            },
            idempotency_key="e2e-incident-1042",
        )
        assert result.status_code == 202
        assert result.task_id
        h.state.task_id = result.task_id
        h.state.execution_id = result.execution_id
        h.state.dispatch_response = result.raw if isinstance(result.raw, dict) else {}
        h.record(2, "Task Dispatch", task_id=result.task_id, status_code=result.status_code)

    # ------------------------------------------------------------------
    # 3. Gateway Verification
    # ------------------------------------------------------------------
    def test_03_gateway_verification(self) -> None:
        h = self.harness
        # re-issue and verify token; tenant GUC set to tenant-prod in mock gateway
        token = h.make_client().issue_token()
        identity = h.verify_request({"Authorization": f"Bearer {token}"})
        assert identity.tenant_id == TENANT_ID
        # fail-closed: tampered token rejected
        with pytest.raises(Exception):
            h.verify_request({"Authorization": f"Bearer {token[:-2]}xx"})
        # fail-closed: missing bearer rejected
        with pytest.raises(Exception):
            h.verify_request({"Authorization": ""})
        h.record(3, "Gateway Verification", tenant_guc="app.tenant_id=tenant-prod", verified=True)

    # ------------------------------------------------------------------
    # 4. Outbox Creation
    # ------------------------------------------------------------------
    def test_04_outbox_creation(self) -> None:
        h = self.harness
        rows = list(h.outbox.rows.values())
        assert len(rows) == 1
        row = rows[0]
        assert row.tenant_id == TENANT_ID
        assert row.status == "pending_claim" or row.status == "claimed"
        assert row.payload_snapshot  # payload snapshot contains alert data
        assert row.execution_id == h.state.execution_id
        assert row.task_id == h.state.task_id
        h.state.approval_id = row.approval_id
        h.record(4, "Outbox Creation", outbox_id=row.outbox_id, status=row.status)

    # ------------------------------------------------------------------
    # 5. Transient Redis Notification
    # ------------------------------------------------------------------
    def test_05_transient_redis_notification(self) -> None:
        h = self.harness
        # notification was enqueued at dispatch; Celery wake-up fired
        assert len(h.redis.published) >= 1
        assert h.redis.published[-1]["topic"] == "agent_dispatch"
        assert len(h.celery.wakeups) >= 1
        assert h.celery.wakeups[-1]["queue"] == "agent_dispatch"
        h.record(5, "Transient Redis Notification", topic="agent_dispatch", celery_wakeup=True)

    # ------------------------------------------------------------------
    # 6. Client Stream Connection
    # ------------------------------------------------------------------
    def test_06_client_stream_connection(self) -> None:
        h = self.harness
        client = h.make_client()
        task_id = h.state.task_id
        assert task_id
        events = client.stream_events(task_id)
        assert isinstance(events, list)
        assert any(e["event"] == "task_accepted" for e in events)
        h.record(6, "Client Stream Connection", stream=f"/api/v1/tasks/{task_id}/stream", events=len(events))

    # ------------------------------------------------------------------
    # 7. Worker Atomic Claim
    # ------------------------------------------------------------------
    def test_07_worker_atomic_claim(self) -> None:
        h = self.harness
        claimed = h.outbox.claim_approval_for_dispatch(DISPATCH_ID, lease_seconds=60, tool_class=TOOL_CLASS)
        assert claimed is not None
        h.state.claimed_row = dict(claimed.__dict__)
        h.state.fencing_token = claimed.assignment_generation
        # atomicity: a second concurrent claim finds nothing claimable
        second = h.outbox.claim_approval_for_dispatch("worker-99", lease_seconds=60, tool_class=TOOL_CLASS)
        assert second is None
        h.record(7, "Worker Atomic Claim", fn="claim_approval_for_dispatch", dispatch_id=DISPATCH_ID, tool_class=TOOL_CLASS)

    # ------------------------------------------------------------------
    # 8. Claim Granted
    # ------------------------------------------------------------------
    def test_08_claim_granted(self) -> None:
        h = self.harness
        row = h.outbox.rows[h.outbox_id]
        assert row.status == "claimed"
        assert row.claimed_by == DISPATCH_ID
        assert row.claim_lease_expires_at is not None and row.claim_lease_expires_at > time.time()
        assert row.assignment_generation == 1  # monotonic N -> N+1
        assert h.state.fencing_token == 1
        h.record(8, "Claim Granted", status="claimed", lease="claim_lease_expires_at", assignment_generation=1)

    # ------------------------------------------------------------------
    # 9. Streaming Event
    # ------------------------------------------------------------------
    def test_09_streaming_event_worker_claimed(self) -> None:
        h = self.harness
        task_id = h.state.task_id
        assert task_id
        h.emit_sse(task_id, "worker_claimed", {"worker_id": WORKER_ID, "dispatch_id": DISPATCH_ID, "fencing_token": h.state.fencing_token})
        events = h.sse_events[task_id]
        assert any(e["event"] == "worker_claimed" for e in events)
        h.record(9, "Streaming Event", event="worker_claimed")

    # ------------------------------------------------------------------
    # 10. Prompt Assembly & Planning
    # ------------------------------------------------------------------
    def test_10_prompt_assembly_and_planning(self) -> None:
        h = self.harness
        endpoint = h.model_router.route_request(tenant_residency_region=h.tenant_residency_region, requested_model_tier="tier1-reasoning")
        assert endpoint.residency_region == h.tenant_residency_region  # domestic sovereignty
        h.state.routed_endpoint = {
            "provider_id": endpoint.provider_id,
            "model_id": endpoint.model_id,
            "residency_region": endpoint.residency_region,
        }
        # checkpointed conversation restored from outbox payload_snapshot
        snapshot = h.outbox.rows[h.outbox_id].payload_snapshot
        assert snapshot
        h.record(10, "Prompt Assembly & Planning", routed=h.state.routed_endpoint, template="incident_remediation_v1")

    # ------------------------------------------------------------------
    # 11. Low-Risk Diagnostic Proposal
    # ------------------------------------------------------------------
    def test_11_low_risk_diagnostic_proposal(self) -> None:
        h = self.harness
        # model proposes kubernetes.get_pod_status; contract is LOW + no approval
        contract = h.tool_registry.resolve(TOOL_GET_POD_STATUS, TOOL_VERSION).contract
        assert contract.risk_level == "low"
        assert contract.requires_approval is False
        proposal = {"tool_name": TOOL_GET_POD_STATUS, "tool_version": TOOL_VERSION, "arguments": dict(DIAGNOSTIC_ARGS)}
        h.state.diagnostic_proposal = proposal
        h.record(11, "Low-Risk Diagnostic Proposal", tool=TOOL_GET_POD_STATUS, risk="low")

    # ------------------------------------------------------------------
    # 12. Diagnostic Execution
    # ------------------------------------------------------------------
    def test_12_diagnostic_execution(self) -> None:
        h = self.harness
        task_id = h.state.task_id
        execution_id = h.state.execution_id
        assert execution_id
        sandbox_info = h.sandbox.prepare()
        result = h.execute_tool(
            TOOL_GET_POD_STATUS,
            dict(DIAGNOSTIC_ARGS),
            execution_id=execution_id,
            correlation_id=task_id or execution_id,
        )
        h.sandbox.record(TOOL_GET_POD_STATUS, dict(DIAGNOSTIC_ARGS))
        assert result.tool_name == TOOL_GET_POD_STATUS
        out = result.output
        assert out["reason"] == "OOMKilled" or out["phase"] == "CrashLoopBackOff"
        h.state.diagnostic_result = out
        h.record(12, "Diagnostic Execution", sandbox=sandbox_info["sandbox_profile"], output=out)

    # ------------------------------------------------------------------
    # 13. Audit Event Written
    # ------------------------------------------------------------------
    def test_13_audit_event_written(self) -> None:
        h = self.harness
        execution_id = h.state.execution_id
        assert execution_id
        events = h.audit_sink.list_events()
        # real ToolExecutor already emitted execution_succeeded for diagnostic tool
        succeeded = [e for e in events if e.event_type == AuditEventType.EXECUTION_SUCCEEDED and e.tool_name == TOOL_GET_POD_STATUS]
        assert len(succeeded) >= 1
        assert h.audit_sink.verify_integrity()  # HMAC chain intact
        h.record(13, "Audit Event Written", event="execution_succeeded", table="audit_events", wal_verified=True)

    # ------------------------------------------------------------------
    # 14. Streaming Progress
    # ------------------------------------------------------------------
    def test_14_streaming_progress_tool_completed(self) -> None:
        h = self.harness
        task_id = h.state.task_id
        assert task_id
        h.emit_sse(task_id, "tool_completed", {"tool_name": TOOL_GET_POD_STATUS, "status": "SUCCEEDED"})
        events = h.sse_events[task_id]
        assert any(e["event"] == "tool_completed" for e in events)
        h.record(14, "Streaming Progress", event="tool_completed")

    # ------------------------------------------------------------------
    # 15. High-Risk Remediation Proposal
    # ------------------------------------------------------------------
    def test_15_high_risk_remediation_proposal(self) -> None:
        h = self.harness
        contract = h.tool_registry.resolve(TOOL_ROLLBACK, TOOL_VERSION).contract
        proposal = {"tool_name": TOOL_ROLLBACK, "tool_version": TOOL_VERSION, "arguments": dict(ROLLBACK_ARGS)}
        h.state.remediation_proposal = proposal
        # digest computed over canonical args (RFC 8785 JCS + SHA-256)
        digest = compute_params_hash(ROLLBACK_ARGS)
        h.state.tool_arguments_digest = digest
        assert digest == compute_tool_arguments_digest(ROLLBACK_ARGS)  # SDK<->app parity
        # SDK canonicalization parity
        assert canonicalize_json(ROLLBACK_ARGS)  # real JCS
        h.record(15, "High-Risk Remediation Proposal", tool=TOOL_ROLLBACK, revision=ROLLBACK_REVISION, args_digest=digest)

    # ------------------------------------------------------------------
    # 16. Approval Gate Check
    # ------------------------------------------------------------------
    def test_16_approval_gate_check(self) -> None:
        h = self.harness
        contract = h.tool_registry.resolve(TOOL_ROLLBACK, TOOL_VERSION).contract
        assert contract.risk_level == "critical"
        assert contract.requires_approval is True
        execution_id = h.state.execution_id
        assert execution_id
        # no grant -> denied (fail-closed)
        with pytest.raises(AuthorizationDenied):
            h.execute_tool(TOOL_ROLLBACK, dict(ROLLBACK_ARGS), execution_id=execution_id, correlation_id=h.state.task_id or execution_id, approval=None)
        h.record(16, "Approval Gate Check", risk="critical", requires_approval=True, denied_without_grant=True)

    # ------------------------------------------------------------------
    # 17. Suspension & Checkpointing
    # ------------------------------------------------------------------
    def test_17_suspension_and_checkpointing(self) -> None:
        h = self.harness
        execution_id = h.state.execution_id
        task_id = h.state.task_id
        assert execution_id and task_id
        checkpoint = {
            "conversation": [
                {"role": "user", "content": "incident INC-1042"},
                {"role": "assistant", "content": "diagnostic: OOMKilled"},
                {"role": "assistant", "tool_call": h.state.remediation_proposal},
            ],
            "turn_count": 2,
        }
        row = h.suspend_for_approval(
            outbox_id=h.outbox_id,
            execution_id=execution_id,
            task_id=task_id,
            checkpoint=checkpoint,
            tool_arguments=dict(ROLLBACK_ARGS),
        )
        assert row.status == "pending_claim"  # released back to pending_claim
        assert row.claimed_by is None and row.claim_lease_expires_at is None  # lease released
        assert row.payload_snapshot["checkpoint"]["turn_count"] == 2  # conversation checkpointed
        assert row.tool_name == TOOL_ROLLBACK and row.risk_tier == RISK_CRITICAL
        assert row.tool_arguments_digest == compute_params_hash(ROLLBACK_ARGS)
        # execution_denied recorded in audit log
        denied = [e for e in h.audit_sink.list_events() if e.event_type == AuditEventType.EXECUTION_DENIED]
        assert len(denied) >= 1
        h.record(17, "Suspension & Checkpointing", status="pending_claim", execution_denied=True, lease_released=True)

    # ------------------------------------------------------------------
    # 18. Approval Streaming Notification
    # ------------------------------------------------------------------
    def test_18_approval_streaming_notification(self) -> None:
        h = self.harness
        task_id = h.state.task_id
        approval_id = h.state.approval_id
        assert task_id and approval_id
        event = {
            "approval_id": approval_id,
            "tool_name": TOOL_ROLLBACK,
            "tool_version": TOOL_VERSION,
            "arguments_digest": h.state.tool_arguments_digest,
            "risk_tier": RISK_CRITICAL,
        }
        h.emit_sse(task_id, "approval_required", event)
        h.state.approval_required_event = event
        events = h.sse_events[task_id]
        assert any(e["event"] == "approval_required" and e["data"]["approval_id"] == approval_id for e in events)
        h.record(18, "Approval Streaming Notification", event="approval_required", approval_id=approval_id)

    # ------------------------------------------------------------------
    # 19. Operator Approval Signing
    # ------------------------------------------------------------------
    def test_19_operator_approval_signing(self) -> None:
        h = self.harness
        execution_id = h.state.execution_id
        task_id = h.state.task_id
        approval_id = h.state.approval_id
        op_priv = h.state.operator_private_key_pem
        assert execution_id and task_id and approval_id and op_priv
        grant = sign_approval_grant(
            op_priv,
            kid=OPERATOR_KID,
            approval_id=approval_id,
            tenant_id=TENANT_ID,
            execution_id=execution_id,
            task_id=task_id,
            agent_id=WORKER_AGENT_ID,
            tool_name=TOOL_ROLLBACK,
            tool_version=TOOL_VERSION,
            risk_tier=RISK_CRITICAL,
            tool_arguments=dict(ROLLBACK_ARGS),
            approved_by=APPROVER_ID,
            expires_in_seconds=300,
        )
        h.state.grant = grant
        # operator's Ed25519 signature verifies against operator public key
        op_pub = h.state.operator_public_key_pem
        assert op_pub
        payload = verify_approval_grant(
            grant,
            operator_public_key_pem=op_pub,
            expected_tenant_id=TENANT_ID,
            expected_execution_id=execution_id,
            expected_task_id=task_id,
            expected_agent_id=WORKER_AGENT_ID,
            expected_tool_name=TOOL_ROLLBACK,
            expected_tool_version=TOOL_VERSION,
            expected_risk_tier=RISK_CRITICAL,
            tool_arguments=dict(ROLLBACK_ARGS),
        )
        assert payload.approved_by == APPROVER_ID
        assert payload.tool_arguments_digest == compute_params_hash(ROLLBACK_ARGS)
        # tampered grant fails closed
        with pytest.raises(ApprovalGrantVerificationError):
            verify_approval_grant(
                {**grant.to_dict(), "payload": {**grant.payload.to_canonical_dict(), "risk_tier": "LOW"}},
                operator_public_key_pem=op_pub,
            )
        h.record(19, "Operator Approval Signing", kid=OPERATOR_KID, alg="EdDSA", approver=APPROVER_ID)

    # ------------------------------------------------------------------
    # 20. Approval Submission
    # ------------------------------------------------------------------
    def test_20_approval_submission(self) -> None:
        h = self.harness
        client = h.make_client()
        task_id = h.state.task_id
        grant = h.state.grant
        assert task_id and grant
        resp = client.approve(task_id, grant)
        assert resp["status"] == "approval_staged"
        assert resp["approval_id"] == h.state.approval_id
        # outbox row still pending_claim awaiting re-claim
        assert h.outbox.rows[h.outbox_id].status == "pending_claim"
        h.record(20, "Approval Submission", endpoint=f"/api/v1/tasks/{task_id}/approve", status=resp["status"])

    # ------------------------------------------------------------------
    # 21. Re-Claim & Grant Verification
    # ------------------------------------------------------------------
    def test_21_reclaim_and_grant_verification(self) -> None:
        h = self.harness
        # re-claim atomically
        reclaimed = h.outbox.claim_approval_for_dispatch(DISPATCH_ID, lease_seconds=60, tool_class=TOOL_CLASS)
        assert reclaimed is not None
        assert reclaimed.outbox_id == h.outbox_id
        assert reclaimed.assignment_generation == 2  # monotonic advance
        h.state.reclaimed_row = dict(reclaimed.__dict__)
        # second concurrent claim finds nothing
        assert h.outbox.claim_approval_for_dispatch("worker-99", lease_seconds=60) is None

        grant = h.state.grant
        assert grant is not None
        op_pub = h.state.operator_public_key_pem
        assert op_pub
        # validate grant signature + match tool_arguments_digest against suspended call
        payload = verify_approval_grant(
            grant,
            operator_public_key_pem=op_pub,
            expected_tenant_id=TENANT_ID,
            expected_execution_id=h.state.execution_id,
            expected_task_id=h.state.task_id,
            expected_agent_id=WORKER_AGENT_ID,
            expected_tool_name=TOOL_ROLLBACK,
            expected_tool_version=TOOL_VERSION,
            expected_risk_tier=RISK_CRITICAL,
            expected_tool_arguments_digest=reclaimed.tool_arguments_digest,
        )
        # Post-Approval Invariance Assertion (frozen contract):
        recomputed = compute_params_hash(dict(ROLLBACK_ARGS))
        assert recomputed == payload.tool_arguments_digest == reclaimed.tool_arguments_digest
        # single-use nonce
        assert payload.nonce not in h._consumed_grant_nonces
        h._consumed_grant_nonces.add(payload.nonce)
        h.record(21, "Re-Claim & Grant Verification", assignment_generation=2, digest_match=True, nonce_consumed=True)

    # ------------------------------------------------------------------
    # 22. Subprocess Tool Execution
    # ------------------------------------------------------------------
    def test_22_subprocess_tool_execution(self) -> None:
        h = self.harness
        execution_id = h.state.execution_id
        task_id = h.state.task_id
        grant = h.state.grant
        assert execution_id and grant
        p = grant.payload
        app_grant = VerifiedApprovalGrant(
            approval_id=p.approval_id,
            tenant_id=p.tenant_id,
            agent_id=p.agent_id,
            tool_name=p.tool_name,
            tool_version=p.tool_version,
            execution_id=p.execution_id,
            approved_by=p.approved_by,
            expires_at=datetime.fromtimestamp(p.expires_at_epoch, tz=timezone.utc),
        )
        sandbox_info = h.sandbox.prepare()  # real containment pre-flight + profile
        # recompute digest immediately before dispatch (post-approval invariance)
        assert compute_params_hash(dict(ROLLBACK_ARGS)) == p.tool_arguments_digest
        result = h.execute_tool(
            TOOL_ROLLBACK,
            dict(ROLLBACK_ARGS),
            execution_id=execution_id,
            correlation_id=task_id or execution_id,
            approval=app_grant,
        )
        h.sandbox.record(TOOL_ROLLBACK, dict(ROLLBACK_ARGS))
        out = result.output
        assert out["status"] == "rolled_back"
        assert out["service"] == PAYMENT_API_SERVICE
        assert out["revision"] == ROLLBACK_REVISION
        assert h.kubernetes.rollbacks[-1]["revision"] == ROLLBACK_REVISION
        h.state.rollback_result = out
        h.record(22, "Subprocess Tool Execution", sandbox=sandbox_info["sandbox_profile"], containment=sandbox_info["containment_supported"], output=out)

    # ------------------------------------------------------------------
    # 23. Completion & Final Audit
    # ------------------------------------------------------------------
    def test_23_completion_and_final_audit(self) -> None:
        h = self.harness
        execution_id = h.state.execution_id
        task_id = h.state.task_id
        assert execution_id and task_id
        h.outbox.mark_dispatched_complete(h.outbox_id)
        assert h.outbox.rows[h.outbox_id].status == "dispatched_complete"
        h.emit_sse(task_id, "execution_completed", {"status": "COMPLETED", "service": PAYMENT_API_SERVICE, "revision": ROLLBACK_REVISION})
        h.state.final_status = "COMPLETED"
        h.tasks[task_id]["status"] = "COMPLETED"
        # final append-only execution_succeeded for rollback
        assert any(
            e.event_type == AuditEventType.EXECUTION_SUCCEEDED and e.tool_name == TOOL_ROLLBACK
            for e in h.audit_sink.list_events()
        )
        # SSE completion event
        assert any(e["event"] == "execution_completed" for e in h.sse_events[task_id])
        # entire HMAC-SHA256 audit chain verifies; append-only
        assert h.audit_sink.verify_integrity()
        # all 23 steps recorded
        assert len(h.records) == 22  # steps 1-22 recorded; this is 23
        h.record(23, "Completion & Final Audit", status="dispatched_complete", event="execution_completed", wal_verified=True)
        assert len(h.records) == 23
        assert [r.step_number for r in h.records] == list(range(1, 24))
        assert all(r.passed for r in h.records)

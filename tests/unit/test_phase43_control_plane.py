"""
Unit Test Suite for Phase 4.3 Control & Orchestration Plane.
Architecture Baseline: V3.4.10 (FROZEN) | SQL Contract Revision 1.10 (FROZEN)

Covers:
1. SPIFFE Workload Identity parsing, trust-domain validation & minting
2. Embedded OPA Policy evaluation & data residency compliance (ADR-05, ADR-07)
3. Kahn's Algorithm DAG topological validator & cyclic dependency detection (ADR-08)
4. Distributed Saga compensation reverse-order rollback (ADR-08)
5. Multi-Signature Approval Quorum CAS service (ADV-40-04)
"""

from uuid import uuid4
import pytest

from app.identity.spiffe import SpiffeIdentityEngine, SpiffeId
from app.policy.engine import PolicyEngine
from app.orchestration.dag import DAGNode, NodeStatus, WorkflowDAG, CyclicDependencyDetectedError
from app.orchestration.saga import SagaCoordinator, SagaStatus, SagaStep
from app.approvals.quorum import ApprovalQuorumService, ApprovalQuorumStatus


class TestPhase43SpiffeIdentity:
    def test_spiffe_id_parsing_valid(self):
        engine = SpiffeIdentityEngine(expected_trust_domain="agentops.internal")
        spiffe_uri = "spiffe://agentops.internal/ns/tenant-omega/sa/agent-planner-v1"
        parsed = engine.parse_spiffe_id(spiffe_uri)
        assert parsed.trust_domain == "agentops.internal"
        assert parsed.tenant_id == "tenant-omega"
        assert parsed.agent_id == "agent-planner-v1"

    def test_spiffe_id_rejects_foreign_trust_domain(self):
        engine = SpiffeIdentityEngine(expected_trust_domain="agentops.internal")
        foreign_uri = "spiffe://rogue.cloud/ns/tenant-omega/sa/agent-planner-v1"
        with pytest.raises(ValueError, match="trust domain mismatch"):
            engine.parse_spiffe_id(foreign_uri)

    def test_spiffe_id_minting(self):
        engine = SpiffeIdentityEngine()
        uri = engine.mint_spiffe_id(tenant_id="tenant-100", agent_id="agent-eval")
        assert uri == "spiffe://agentops.internal/ns/tenant-100/sa/agent-eval"


class TestPhase43PolicyEngine:
    def test_policy_data_residency_compliance(self):
        engine = PolicyEngine()
        ctx_eu = {
            "allowed_residency_regions": ["eu-central-1", "eu-west-1"],
            "target_region": "eu-central-1",
        }
        res_ok = engine.evaluate(principal_roles=["user"], action="tools:invoke", resource="tool/search", context=ctx_eu)
        assert res_ok.allowed is True

        ctx_us = {
            "allowed_residency_regions": ["eu-central-1"],
            "target_region": "us-east-1",  # Violates policy
        }
        res_fail = engine.evaluate(principal_roles=["user"], action="tools:invoke", resource="tool/search", context=ctx_us)
        assert res_fail.allowed is False
        assert any("violates residency policy" in v for v in res_fail.violations)

    def test_critical_action_guard_requires_admin(self):
        engine = PolicyEngine()
        ctx = {"allowed_residency_regions": ["us-east-1"], "target_region": "us-east-1"}

        res_user = engine.evaluate(principal_roles=["user"], action="critical:drop_index", resource="db", context=ctx)
        assert res_user.allowed is False

        res_admin = engine.evaluate(principal_roles=["admin"], action="critical:drop_index", resource="db", context=ctx)
        assert res_admin.allowed is True


class TestPhase43DAGScheduler:
    def test_kahns_algorithm_topological_sort(self):
        dag = WorkflowDAG()
        # A -> B, A -> C, B -> D, C -> D
        dag.add_node(DAGNode(node_id="A", action="fetch_data"))
        dag.add_node(DAGNode(node_id="B", action="process_data", dependencies={"A"}))
        dag.add_node(DAGNode(node_id="C", action="validate_data", dependencies={"A"}))
        dag.add_node(DAGNode(node_id="D", action="store_data", dependencies={"B", "C"}))

        stages = dag.validate_and_sort()
        assert stages[0] == ["A"]
        assert set(stages[1]) == {"B", "C"}
        assert stages[2] == ["D"]

    def test_kahns_algorithm_cyclic_dependency_detected(self):
        dag = WorkflowDAG()
        # A -> B -> C -> A (cycle!)
        dag.add_node(DAGNode(node_id="A", action="step_a", dependencies={"C"}))
        dag.add_node(DAGNode(node_id="B", action="step_b", dependencies={"A"}))
        dag.add_node(DAGNode(node_id="C", action="step_c", dependencies={"B"}))

        with pytest.raises(CyclicDependencyDetectedError, match="CYCLIC_DEPENDENCY_DETECTED"):
            dag.validate_and_sort()


class TestPhase43SagaCompensations:
    def test_saga_successful_forward_execution(self):
        log = []
        coordinator = SagaCoordinator(saga_id="saga-101")
        coordinator.add_step(SagaStep("step1", lambda: log.append("step1_exec"), lambda: log.append("step1_comp")))
        coordinator.add_step(SagaStep("step2", lambda: log.append("step2_exec"), lambda: log.append("step2_comp")))

        success = coordinator.execute()
        assert success is True
        assert coordinator.status == SagaStatus.COMPLETED
        assert log == ["step1_exec", "step2_exec"]

    def test_saga_failure_triggers_reverse_compensation(self):
        log = []
        coordinator = SagaCoordinator(saga_id="saga-102")
        coordinator.add_step(SagaStep("step1", lambda: log.append("step1_exec"), lambda: log.append("step1_comp")))
        coordinator.add_step(SagaStep("step2", lambda: log.append("step2_exec"), lambda: log.append("step2_comp")))
        def fail_step():
            raise RuntimeError("Out of disk space")
        coordinator.add_step(SagaStep("step3", fail_step, lambda: log.append("step3_comp")))

        success = coordinator.execute()
        assert success is False
        assert coordinator.status == SagaStatus.COMPENSATED
        # Notice reverse order of compensations: step2 then step1
        assert log == ["step1_exec", "step2_exec", "step2_comp", "step1_comp"]


class TestPhase43ApprovalQuorums:
    def test_approval_quorum_requires_threshold(self):
        service = ApprovalQuorumService()
        approval_id = uuid4()
        nonce = str(uuid4())

        req = service.create_request(
            approval_id=approval_id,
            tenant_id="tenant-1",
            tool_name="financial_transfer",
            tool_version="1.0.0",
            risk_tier="CRITICAL",
            args_digest="digest-abc",
            nonce=nonce,
            required_quorum=2,  # 2 of N required
        )
        assert req.status == ApprovalQuorumStatus.PENDING

        # Approver 1 signs
        req = service.submit_signature(approval_id, "approver-alice", "sig-alice")
        assert req.status == ApprovalQuorumStatus.PENDING
        assert len(req.signatures) == 1

        # Duplicate vote by Approver 1 rejected
        with pytest.raises(ValueError, match="already submitted a signature"):
            service.submit_signature(approval_id, "approver-alice", "sig-alice-dup")

        # Approver 2 signs -> Quorum reached!
        req = service.submit_signature(approval_id, "approver-bob", "sig-bob")
        assert req.status == ApprovalQuorumStatus.APPROVED
        assert len(req.signatures) == 2

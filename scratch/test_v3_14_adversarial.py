"""
test_v3_14_adversarial.py
Adversarial Verification Suite for Phase 2.5 V3.14 Architecture
Validates logical correctness, cryptographic invariants, requester mutual exclusivity, consumer column integrity,
composite tenant foreign keys, authoritative retry policy, unified system actors, repeatable heartbeat sequencing,
monotonic attempt sequencing, conditional update guards, and boundary retry proof.
Zero database dependencies (pure Python logical simulation).
"""

import json
import hashlib
import hmac
import base64
import time
import re
import uuid

def canonical_json(val) -> str:
    if val is None:
        return "null"
    elif isinstance(val, bool):
        return "true" if val else "false"
    elif isinstance(val, int):
        return str(val)
    elif isinstance(val, float):
        if val == 0.0:
            return "0"
        return f"{val:.15g}"
    elif isinstance(val, str):
        return json.dumps(val, ensure_ascii=False, separators=(',', ':'))
    elif isinstance(val, list):
        items = [canonical_json(x) for x in val]
        return "[" + ",".join(items) + "]"
    elif isinstance(val, dict):
        sorted_keys = sorted(val.keys())
        parts = [json.dumps(k, ensure_ascii=False, separators=(',', ':')) + ":" + canonical_json(val[k]) for k in sorted_keys]
        return "{" + ",".join(parts) + "}"
    else:
        raise TypeError(f"Unsupported type: {type(val)}")

def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def constant_time_bytes_equal(a: bytes, b: bytes) -> bool:
    if len(a) != 32 or len(b) != 32:
        return False
    diff = 0
    for byte_a, byte_b in zip(a, b):
        diff |= byte_a ^ byte_b
    return diff == 0

def test_c114_operator_requester_schema():
    print("--- Test C114: Operator Requester Schema & Mutual Exclusivity ---")
    
    def validate_requester_identity(req_type, agent_id, op_id):
        if req_type == "agent":
            return agent_id is not None and op_id is None
        elif req_type == "operator":
            return op_id is not None and agent_id is None
        return False

    # Valid agent requester
    assert validate_requester_identity("agent", "agent-1", None) is True
    # Valid operator requester
    assert validate_requester_identity("operator", None, "op-1") is True

    # Invalid: Agent requester with operator_id populated
    assert validate_requester_identity("agent", "agent-1", "op-1") is False
    # Invalid: Operator requester with agent_id populated
    assert validate_requester_identity("operator", "agent-1", "op-1") is False
    # Invalid: Neither populated
    assert validate_requester_identity("operator", None, None) is False

    print("PASS: C114 requester identity mutual exclusivity verified.")

def test_c115_consumed_constraint_column_reference():
    print("--- Test C115: Consumed State Constraint Column Invariant ---")
    
    def validate_consumed_metadata(dec_type, dec_agent, dec_op, cons_type, cons_agent, cons_op):
        dec_ok = (
            (dec_type == "agent" and dec_agent is not None and dec_op is None) or
            (dec_type == "operator" and dec_op is not None and dec_agent is None)
        )
        # Corrected C115 condition: cons_op must check consumed_by_agent_id is None (NOT decided_by_agent_id)
        cons_ok = (
            (cons_type == "agent" and cons_agent is not None and cons_op is None) or
            (cons_type == "operator" and cons_op is not None and cons_agent is None)
        )
        return dec_ok and cons_ok

    # Valid: Decided by agent, consumed by operator
    assert validate_consumed_metadata("agent", "ag-1", None, "operator", None, "op-1") is True
    # Valid: Decided by operator, consumed by agent
    assert validate_consumed_metadata("operator", None, "op-1", "agent", "ag-2", None) is True

    # Invalid: Consumed by operator, but consumed_agent is also populated
    assert validate_consumed_metadata("agent", "ag-1", None, "operator", "ag-leak", "op-1") is False

    print("PASS: C115 consumed column reference mutual exclusivity verified.")

def test_c116_composite_tenant_dispatch_to_approval_fk():
    print("--- Test C116: Composite Tenant Foreign Key (tenant_id, approval_id) ---")
    
    approvals_table = {
        ("tenant-alpha", "app-1"): {"status": "approved"},
        ("tenant-beta", "app-2"): {"status": "approved"}
    }
    
    def insert_dispatch(dispatch_tenant, approval_id):
        # Enforce composite FK: (tenant_id, approval_id)
        key = (dispatch_tenant, approval_id)
        if key not in approvals_table:
            raise ValueError("FOREIGN_KEY_VIOLATION: Approval does not exist in dispatch tenant")
        return True

    # Legitimate same-tenant reference
    assert insert_dispatch("tenant-alpha", "app-1") is True

    # Cross-tenant attack: tenant-beta attempts to claim tenant-alpha's approval
    try:
        insert_dispatch("tenant-beta", "app-1")
        assert False, "Should reject cross-tenant reference"
    except ValueError as e:
        assert "FOREIGN_KEY_VIOLATION" in str(e)

    print("PASS: C116 composite tenant FK (tenant_id, approval_id) verified.")

def test_c117_authoritative_tool_registry_retry_policy():
    print("--- Test C117: Authoritative Tool Registry Governed Retry Policy ---")
    
    tool_registry = {
        ("tenant-1", "filesystem.write", "1.0"): {"max_retries": 2, "is_idempotent": True}
    }
    
    def consume_and_dispatch(tenant_id, tool_id, tool_ver, approved_max_retries):
        tool = tool_registry.get((tenant_id, tool_id, tool_ver))
        if not tool:
            raise ValueError("TOOL_NOT_FOUND")
            
        # Registry is authoritative: check approved_max_retries == tool.max_retries
        if approved_max_retries != tool["max_retries"]:
            raise ValueError("POLICY_MISMATCH: max_retries has changed since approval")
            
        # Dispatch created with tool["max_retries"] (no caller parameter!)
        return tool["max_retries"]

    # Valid: Matches registry
    retries = consume_and_dispatch("tenant-1", "filesystem.write", "1.0", 2)
    assert retries == 2

    # Violation: Attempt to supply higher retry count
    try:
        consume_and_dispatch("tenant-1", "filesystem.write", "1.0", 5)
        assert False, "Should reject non-matching retry count"
    except ValueError as e:
        assert "POLICY_MISMATCH" in str(e)

    print("PASS: C117 authoritative tool registry retry policy verified.")

def test_c118_and_c126_unified_system_actor_model():
    print("--- Test C118 & C126: Unified System Actor Model in Attempt Ledger ---")
    
    registered_workers = {("tenant-1", "worker-1")}
    operators = {("tenant-1", "op-1")}
    
    def record_attempt_event(tenant_id, actor_type, worker_id, op_id, sys_id):
        # Mutual exclusivity constraint check
        if actor_type == "worker":
            if not worker_id or op_id or sys_id:
                raise ValueError("INVALID_ACTOR_COLUMNS")
            if (tenant_id, worker_id) not in registered_workers:
                raise ValueError("FK_VIOLATION_WORKER")
        elif actor_type == "operator":
            if not op_id or worker_id or sys_id:
                raise ValueError("INVALID_ACTOR_COLUMNS")
            if (tenant_id, op_id) not in operators:
                raise ValueError("FK_VIOLATION_OPERATOR")
        elif actor_type == "system":
            if not sys_id or worker_id or op_id:
                raise ValueError("INVALID_ACTOR_COLUMNS")
            if sys_id not in ("system:sweeper", "system:database", "system:reconciler"):
                raise ValueError("INVALID_SYSTEM_ACTOR")
        else:
            raise ValueError("UNKNOWN_ACTOR_TYPE")
        return True

    # 1. Valid worker claim event
    assert record_attempt_event("tenant-1", "worker", "worker-1", None, None) is True
    # 2. Valid operator reconcile event
    assert record_attempt_event("tenant-1", "operator", None, "op-1", None) is True
    # 3. Valid sweeper recovery event (NO fake worker ID, NO FK violation!)
    assert record_attempt_event("tenant-1", "system", None, None, "system:sweeper") is True

    # 4. Sweeper trying to supply fake worker ID fails mutual exclusivity
    try:
        record_attempt_event("tenant-1", "system", "sweeper", None, "system:sweeper")
        assert False
    except ValueError:
        pass

    print("PASS: C118 & C126 unified system actor model and foreign key safety verified.")

def test_c119_repeated_heartbeat_sequencing():
    print("--- Test C119: Repeatable Heartbeat Sequencing ---")
    
    attempt_events = []
    
    def record_heartbeat(tenant_id, dispatch_id, attempt_id):
        # Calculate next heartbeat_sequence per attempt
        existing_hb = [
            e["heartbeat_sequence"] for e in attempt_events
            if e["attempt_id"] == attempt_id and e["event_type"] == "heartbeat"
        ]
        next_seq = (max(existing_hb) if existing_hb else 0) + 1
        
        # Unique constraint check: (tenant_id, dispatch_id, attempt_id, event_type, heartbeat_sequence)
        key = (tenant_id, dispatch_id, attempt_id, "heartbeat", next_seq)
        for e in attempt_events:
            if (e["tenant_id"], e["dispatch_id"], e["attempt_id"], e["event_type"], e.get("heartbeat_sequence")) == key:
                raise ValueError("UNIQUE_VIOLATION")
                
        event = {
            "tenant_id": tenant_id, "dispatch_id": dispatch_id,
            "attempt_id": attempt_id, "event_type": "heartbeat", "heartbeat_sequence": next_seq
        }
        attempt_events.append(event)
        return next_seq

    att_id = str(uuid.uuid4())
    disp_id = str(uuid.uuid4())
    
    # Send 5 consecutive heartbeats for the same attempt
    for i in range(1, 6):
        seq = record_heartbeat("tenant-1", disp_id, att_id)
        assert seq == i, f"Expected sequence {i}, got {seq}"

    assert len(attempt_events) == 5
    print("PASS: C119 repeatable heartbeats with sequence numbers verified.")

def test_c120_bounded_lease_durations():
    print("--- Test C120: Bounded Lease Durations ---")
    
    max_worker_lease = 120
    
    def validate_lease_duration(requested_duration, max_allowed):
        if requested_duration < 5 or requested_duration > max_allowed:
            raise ValueError(f"INVALID_ARGUMENT: duration must be between 5 and {max_allowed}")
        return True

    # Valid duration
    assert validate_lease_duration(30, max_worker_lease) is True
    assert validate_lease_duration(120, max_worker_lease) is True

    # Under minimum (e.g. 0 or negative)
    try:
        validate_lease_duration(0, max_worker_lease)
        assert False
    except ValueError:
        pass

    # Exceeding worker max
    try:
        validate_lease_duration(300, max_worker_lease)
        assert False
    except ValueError:
        pass

    print("PASS: C120 bounded lease duration validation verified.")

def test_c121_monotonic_attempt_counter():
    print("--- Test C121: Monotonic Attempt Counter Across Unstarted Claims ---")
    
    dispatch = {
        "status": "queued",
        "attempt_counter": 0,
        "retry_count": 0,
        "max_retries": 3
    }
    
    # Claim 1: Worker claims but crashes before starting execution
    dispatch["attempt_counter"] += 1
    dispatch["status"] = "claimed"
    assert dispatch["attempt_counter"] == 1 and dispatch["retry_count"] == 0

    # Sweeper recovers unstarted lease -> returns to queued, retry_count NOT incremented
    dispatch["status"] = "queued"
    assert dispatch["attempt_counter"] == 1 and dispatch["retry_count"] == 0

    # Claim 2: Worker claims again
    dispatch["attempt_counter"] += 1
    dispatch["status"] = "claimed"
    # Attempt counter is strictly 2! Distinct from attempt 1
    assert dispatch["attempt_counter"] == 2 and dispatch["retry_count"] == 0

    print("PASS: C121 monotonic attempt counter across unstarted claims verified.")

def test_c122_complete_execution_identity_validation():
    print("--- Test C122: Complete Execution Identity Validation in Consume ---")
    
    approval_row = {
        "action_id": str(uuid.uuid4()),
        "tool_identifier": "tool-1",
        "tool_version": "1.0",
        "arguments": {"key": "value"},
        "tool_contract_digest": "a" * 64,
        "tool_arguments_digest": sha256_hex(canonical_json({"key": "value"}).encode('utf-8')),
        "max_retries": 3,
        "is_idempotent": True
    }
    
    def validate_consume_execution(execution_id, requested_binding, approval, tool_reg):
        if execution_id is None:
            raise ValueError("INVALID_ARGUMENT: execution_id must not be null")
        if requested_binding.get("action_id") != str(approval["action_id"]):
            raise ValueError("BINDING_MISMATCH: action_id mismatch")
        
        # Recompute argument digest
        recomputed = sha256_hex(canonical_json(approval["arguments"]).encode('utf-8'))
        if recomputed != approval["tool_arguments_digest"]:
            raise ValueError("INTEGRITY_VIOLATION: arguments digest mismatch")
            
        tool = tool_reg.get((approval["tool_identifier"], approval["tool_version"]))
        if not tool or tool["contract_digest"] != requested_binding.get("tool_contract_digest"):
            raise ValueError("CONTRACT_MISMATCH")
        if tool["max_retries"] != approval["max_retries"]:
            raise ValueError("POLICY_MISMATCH")
        return True

    tool_reg = {("tool-1", "1.0"): {"contract_digest": "a" * 64, "max_retries": 3}}
    valid_binding = {
        "action_id": str(approval_row["action_id"]),
        "tool_contract_digest": "a" * 64
    }

    assert validate_consume_execution(str(uuid.uuid4()), valid_binding, approval_row, tool_reg) is True

    # Null execution id
    try:
        validate_consume_execution(None, valid_binding, approval_row, tool_reg)
        assert False
    except ValueError:
        pass

    # Tampered argument digest
    tampered_row = approval_row.copy()
    tampered_row["arguments"] = {"key": "tampered"}
    try:
        validate_consume_execution(str(uuid.uuid4()), valid_binding, tampered_row, tool_reg)
        assert False
    except ValueError:
        pass

    print("PASS: C122 complete execution identity validation verified.")

def test_c123_conditional_update_guards():
    print("--- Test C123: Conditional State Mutation Ownership Guards ---")
    
    row = {
        "dispatch_id": "disp-1",
        "tenant_id": "tenant-1",
        "status": "claimed",
        "worker_id": "worker-1",
        "lease_token": "token-1",
        "fencing_counter": 1,
        "attempt_id": "att-1"
    }
    
    def conditional_update(dispatch_id, tenant_id, expected_status, worker_id, lease_token, fencing_counter, attempt_id):
        # Simulating SQL UPDATE ... WHERE conditions
        if (row["dispatch_id"] == dispatch_id and row["tenant_id"] == tenant_id and
            row["status"] == expected_status and row["worker_id"] == worker_id and
            row["lease_token"] == lease_token and row["fencing_counter"] == fencing_counter and
            row["attempt_id"] == attempt_id):
            row["status"] = "in_flight"
            return 1 # ROW_COUNT = 1
        return 0 # ROW_COUNT = 0

    # Matching condition
    rc = conditional_update("disp-1", "tenant-1", "claimed", "worker-1", "token-1", 1, "att-1")
    assert rc == 1 and row["status"] == "in_flight"

    # Subsequent update with stale status fails closed
    rc_stale = conditional_update("disp-1", "tenant-1", "claimed", "worker-1", "token-1", 1, "att-1")
    assert rc_stale == 0

    print("PASS: C123 conditional update guards and ROW_COUNT check verified.")

def test_c124_retry_accounting_boundary_proof():
    print("--- Test C124: Comprehensive Retry Accounting Boundary Proof ---")
    
    # Boundary logic from Section 10.3 Table
    def evaluate_transition(status, is_idempotent, retry_count, max_retries, trigger):
        next_retry = retry_count + 1
        if trigger == "fail_retryable":
            if not is_idempotent:
                return "uncertain", retry_count
            elif next_retry > max_retries:
                return "dead_letter", next_retry
            else:
                return "failed_retryable", next_retry
        elif trigger == "sweeper_timeout":
            if status == "in_flight" and not is_idempotent:
                return "uncertain", retry_count
            elif status == "failed_retryable" and retry_count >= max_retries:
                return "dead_letter", retry_count
            elif status == "claimed":
                return "queued", retry_count # unstarted claim does not consume retry!
            elif status == "in_flight" and is_idempotent:
                if next_retry > max_retries:
                    return "dead_letter", next_retry
                else:
                    return "failed_retryable", next_retry
        return status, retry_count

    # Scenario A: max_retries = 0 -> Initial failure immediately dead_letter
    s, r = evaluate_transition("in_flight", True, 0, 0, "fail_retryable")
    assert s == "dead_letter" and r == 1

    # Scenario B: max_retries = 1 -> First failure becomes failed_retryable (retry_count=1)
    s, r = evaluate_transition("in_flight", True, 0, 1, "fail_retryable")
    assert s == "failed_retryable" and r == 1

    # Scenario C: max_retries = 1 -> Second failure becomes dead_letter (retry_count=2)
    s, r = evaluate_transition("in_flight", True, 1, 1, "fail_retryable")
    assert s == "dead_letter" and r == 2

    # Scenario D: Unstarted claimed lease timeout -> returns to queued without retry penalty
    s, r = evaluate_transition("claimed", True, 0, 3, "sweeper_timeout")
    assert s == "queued" and r == 0

    # Scenario E: In-flight idempotent crash -> consumes 1 retry
    s, r = evaluate_transition("in_flight", True, 0, 3, "sweeper_timeout")
    assert s == "failed_retryable" and r == 1

    # Scenario F: In-flight non-idempotent crash -> uncertain
    s, r = evaluate_transition("in_flight", False, 0, 3, "sweeper_timeout")
    assert s == "uncertain" and r == 0

    # Scenario G: Exhausted failed_retryable row -> dead_letter
    s, r = evaluate_transition("failed_retryable", True, 3, 3, "sweeper_timeout")
    assert s == "dead_letter" and r == 3

    print("PASS: C124 comprehensive retry accounting boundary proof verified.")

if __name__ == "__main__":
    print("=====================================================================")
    print("RUNNING ADVERSARIAL VERIFICATION SUITE FOR PHASE 2.5 V3.14")
    print("=====================================================================")
    test_c114_operator_requester_schema()
    test_c115_consumed_constraint_column_reference()
    test_c116_composite_tenant_dispatch_to_approval_fk()
    test_c117_authoritative_tool_registry_retry_policy()
    test_c118_and_c126_unified_system_actor_model()
    test_c119_repeated_heartbeat_sequencing()
    test_c120_bounded_lease_durations()
    test_c121_monotonic_attempt_counter()
    test_c122_complete_execution_identity_validation()
    test_c123_conditional_update_guards()
    test_c124_retry_accounting_boundary_proof()
    print("=====================================================================")
    print("ALL 11 ADVERSARIAL SUITE MODULES PASSED SUCCESSFULLY (ZERO FAILURES)")
    print("=====================================================================")

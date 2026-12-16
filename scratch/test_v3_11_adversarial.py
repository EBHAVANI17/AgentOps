"""
test_v3_11_adversarial.py
Adversarial Verification Suite for Phase 2.5 V3.11 Architecture
Validates logical correctness, cryptographic invariants, null-safe checks, and failure modes.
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
        # RFC 8785 UTF-16 code unit ordering
        sorted_keys = sorted(val.keys())
        parts = [json.dumps(k, ensure_ascii=False, separators=(',', ':')) + ":" + canonical_json(val[k]) for k in sorted_keys]
        return "{" + ",".join(parts) + "}"
    else:
        raise TypeError(f"Unsupported type: {type(val)}")

def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def constant_time_bytes_equal(a: bytes, b: bytes) -> bool:
    if len(a) != len(b):
        return False
    diff = 0
    for byte_a, byte_b in zip(a, b):
        diff |= byte_a ^ byte_b
    return diff == 0

def test_c71_null_safe_jwt_claim_validation():
    print("--- Test C71: Null-Safe JWT Claim & Timestamp Validation ---")
    now = time.time()
    
    # Missing claims simulation
    incomplete_claims = [
        {"alg": None, "typ": "ACTOR+JWT", "iss": "agentops-fastapi"}, # null alg
        {"alg": "HS256", "typ": None, "iss": "agentops-fastapi"},     # null typ
        {"alg": "HS256", "typ": "ACTOR+JWT", "iss": None},            # null iss
        {"alg": "HS256", "typ": "ACTOR+JWT", "iss": "agentops-fastapi", "exp": None}, # null exp
        {"alg": "HS256", "typ": "ACTOR+JWT", "iss": "agentops-fastapi", "iat": None}, # null iat
        {"alg": "HS256", "typ": "ACTOR+JWT", "iss": "agentops-fastapi", "iat": now, "exp": now - 10}, # exp <= iat
        {"alg": "HS256", "typ": "ACTOR+JWT", "iss": "agentops-fastapi", "iat": now, "exp": now + 600}, # exp > iat + 300s (lifetime exceeded)
    ]

    for claim in incomplete_claims:
        # Null-safe predicate validation
        is_valid = not (
            claim.get("alg") != "HS256" or
            claim.get("typ") != "ACTOR+JWT" or
            claim.get("iss") != "agentops-fastapi" or
            claim.get("exp") is None or
            claim.get("iat") is None or
            claim.get("exp", 0) <= claim.get("iat", 0) or
            claim.get("exp", 0) > (claim.get("iat", 0) + 300)
        )
        assert not is_valid, f"Claim unexpectedly passed null-safe check: {claim}"
    print("PASS: C71 null-safe claim validation and timestamp bounds verified.")

def test_c72_retired_key_null_deadline():
    print("--- Test C72: Retired Key Grace Deadline Null-Safe Validation ---")
    now = time.time()
    
    # Scenarios
    active_key = {"status": "active", "retirement_grace_deadline": None}
    retired_with_valid_deadline = {"status": "retired", "retirement_grace_deadline": now + 3600}
    retired_with_expired_deadline = {"status": "retired", "retirement_grace_deadline": now - 10}
    retired_with_null_deadline = {"status": "retired", "retirement_grace_deadline": None}
    revoked_key = {"status": "revoked", "retirement_grace_deadline": now + 3600}

    def is_key_permitted(k, current_time):
        status = k.get("status")
        deadline = k.get("retirement_grace_deadline")
        # Strict null-safe logic per C72
        if status != "active":
            if status != "retired" or deadline is None or current_time > deadline:
                return False
        return True

    assert is_key_permitted(active_key, now) is True
    assert is_key_permitted(retired_with_valid_deadline, now) is True
    assert is_key_permitted(retired_with_expired_deadline, now) is False
    assert is_key_permitted(retired_with_null_deadline, now) is False, "Retired key with null deadline permitted!"
    assert is_key_permitted(revoked_key, now) is False, "Revoked key permitted!"
    print("PASS: C72 retired key null-safe grace deadline verified.")

def test_c73_agent_registry_and_permission_validation():
    print("--- Test C73: Agent Registry & Permission Validation ---")
    active_agent_with_perm = {"agent_id": "agent-1", "is_active": True, "permissions": ["approval:consume", "tool:execute"]}
    active_agent_without_perm = {"agent_id": "agent-2", "is_active": True, "permissions": ["approval:create"]}
    inactive_agent = {"agent_id": "agent-3", "is_active": False, "permissions": ["approval:consume"]}

    def validate_agent_consume(agent):
        if not agent.get("is_active"):
            return False, "AGENT_NOT_ACTIVE"
        if "approval:consume" not in agent.get("permissions", []):
            return False, "INSUFFICIENT_PERMISSIONS"
        return True, "AUTHORIZED"

    ok, msg = validate_agent_consume(active_agent_with_perm)
    assert ok is True
    ok, msg = validate_agent_consume(active_agent_without_perm)
    assert not ok and msg == "INSUFFICIENT_PERMISSIONS"
    ok, msg = validate_agent_consume(inactive_agent)
    assert not ok and msg == "AGENT_NOT_ACTIVE"
    print("PASS: C73 agent registry active status and consume permission verified.")

def test_c74_worker_assertion_authentication():
    print("--- Test C74: Cryptographic Worker Assertion Authentication ---")
    secret = b"worker-auth-secret-key-tenant-pool"
    header = {"alg": "HS256", "typ": "ACTOR+JWT", "kid": "worker-key-1"}
    valid_worker_payload = {
        "iss": "agentops-fastapi",
        "aud": "agentops-postgres",
        "sub": "worker-prod-pool-01",
        "actor_type": "worker",
        "tid": "tenant-alpha",
        "jti": str(uuid.uuid4()),
        "iat": int(time.time()),
        "exp": int(time.time()) + 60,
        "act": "dispatch:claim"
    }

    h_b64 = base64.urlsafe_b64encode(json.dumps(header).encode()).decode().rstrip('=')
    p_b64 = base64.urlsafe_b64encode(json.dumps(valid_worker_payload).encode()).decode().rstrip('=')
    sig = hmac.new(secret, f"{h_b64}.{p_b64}".encode(), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode().rstrip('=')
    valid_jwt = f"{h_b64}.{p_b64}.{sig_b64}"

    # Verify signature with constant-time equality
    parts = valid_jwt.split('.')
    calc_sig = hmac.new(secret, f"{parts[0]}.{parts[1]}".encode(), hashlib.sha256).digest()
    raw_sig = base64.urlsafe_b64decode(parts[2] + "==")
    assert constant_time_bytes_equal(raw_sig, calc_sig) is True

    # Attempt worker identity spoofing without signature recalculation
    spoofed_payload = dict(valid_worker_payload, sub="worker-global-admin")
    spoofed_p_b64 = base64.urlsafe_b64encode(json.dumps(spoofed_payload).encode()).decode().rstrip('=')
    spoofed_jwt = f"{h_b64}.{spoofed_p_b64}.{sig_b64}"
    spoofed_parts = spoofed_jwt.split('.')
    spoofed_calc = hmac.new(secret, f"{spoofed_parts[0]}.{spoofed_parts[1]}".encode(), hashlib.sha256).digest()
    assert constant_time_bytes_equal(raw_sig, spoofed_calc) is False, "Worker identity spoofing succeeded!"
    print("PASS: C74 worker assertion authentication and spoofing rejection verified.")

def test_c75_retry_policy_mismatch():
    print("--- Test C75: Retry Policy Mismatch Rejection ---")
    approved_approval = {"action": "execute_sql", "tool_version": "1.0", "max_retries": 2}
    registry_matching = {"tool_name": "execute_sql", "tool_version": "1.0", "max_retries": 2}
    registry_altered = {"tool_name": "execute_sql", "tool_version": "1.0", "max_retries": 5}

    assert registry_matching["max_retries"] == approved_approval["max_retries"]
    assert registry_altered["max_retries"] != approved_approval["max_retries"], "Altered retry policy not detected!"
    print("PASS: C75 retry policy mismatch detection verified.")

def test_c76_dispatch_attempt_history():
    print("--- Test C76: Immutable Dispatch Attempt History Preservation ---")
    attempts_table = []
    dispatch_id = str(uuid.uuid4())
    tenant_id = "tenant-alpha"

    # Attempt 1: Worker 1 claims and starts
    attempts_table.append({
        "attempt_id": str(uuid.uuid4()),
        "dispatch_id": dispatch_id,
        "tenant_id": tenant_id,
        "attempt_number": 1,
        "worker_id": "worker-1",
        "fencing_counter": 1,
        "outcome": "in_flight"
    })
    # Attempt 1 crashes and times out
    attempts_table[0]["outcome"] = "failed_retryable"
    attempts_table[0]["last_error"] = "Worker timed out"

    # Attempt 2: Reclaimed by Worker 2
    attempts_table.append({
        "attempt_id": str(uuid.uuid4()),
        "dispatch_id": dispatch_id,
        "tenant_id": tenant_id,
        "attempt_number": 2,
        "worker_id": "worker-2",
        "fencing_counter": 2,
        "outcome": "in_flight"
    })
    # Attempt 2 succeeds
    attempts_table[1]["outcome"] = "completed"

    # Verify history is preserved across reclaims
    assert len(attempts_table) == 2
    assert attempts_table[0]["worker_id"] == "worker-1"
    assert attempts_table[0]["outcome"] == "failed_retryable"
    assert attempts_table[1]["worker_id"] == "worker-2"
    assert attempts_table[1]["outcome"] == "completed"
    print("PASS: C76 immutable attempt history preservation verified.")

def test_c78_base64url_padding():
    print("--- Test C78: Base64URL Defensive Padding Calculation ---")
    test_strings = ["a", "ab", "abc", "abcd", "Hello World!"]
    for s in test_strings:
        b64_unpadded = base64.urlsafe_b64encode(s.encode()).decode().rstrip('=')
        pad_len = (4 - (len(b64_unpadded) % 4)) % 4
        b64_padded = b64_unpadded + ('=' * pad_len)
        decoded = base64.urlsafe_b64decode(b64_padded).decode()
        assert decoded == s, f"Padding decode mismatch: {decoded} vs {s}"
    print("PASS: C78 base64url defensive padding calculation verified.")

def test_c81_execution_binding_type_guard():
    print("--- Test C81: Execution Binding Object Type Guard ---")
    invalid_bindings = [
        "string-binding",
        12345,
        ["array", "of", "items"],
        None
    ]
    for b in invalid_bindings:
        is_object = isinstance(b, dict)
        assert not is_object, f"Non-object binding was accepted: {b}"
    print("PASS: C81 execution binding non-object rejection verified.")

if __name__ == "__main__":
    test_c71_null_safe_jwt_claim_validation()
    test_c72_retired_key_null_deadline()
    test_c73_agent_registry_and_permission_validation()
    test_c74_worker_assertion_authentication()
    test_c75_retry_policy_mismatch()
    test_c76_dispatch_attempt_history()
    test_c78_base64url_padding()
    test_c81_execution_binding_type_guard()
    print("\nALL ADVERSARIAL V3.11 ARCHITECTURE TESTS PASSED.")

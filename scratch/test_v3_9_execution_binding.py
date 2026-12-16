import json
import hashlib
import unicodedata

def rfc8785_canonicalize(obj) -> bytes:
    if obj is None:
        return b"null"
    elif isinstance(obj, bool):
        return b"true" if obj else b"false"
    elif isinstance(obj, int):
        return str(obj).encode("utf-8")
    elif isinstance(obj, float):
        import math
        if math.isnan(obj) or math.isinf(obj):
            raise ValueError("Non-finite float")
        if obj == 0.0:
            return b"0"
        if obj.is_integer():
            return str(int(obj)).encode("utf-8")
        return json.dumps(obj).encode("utf-8")
    elif isinstance(obj, str):
        escaped = []
        for ch in obj:
            code = ord(ch)
            if ch == '"':
                escaped.append('\\"')
            elif ch == '\\':
                escaped.append('\\\\')
            elif ch == '\b':
                escaped.append('\\b')
            elif ch == '\f':
                escaped.append('\\f')
            elif ch == '\n':
                escaped.append('\\n')
            elif ch == '\r':
                escaped.append('\\r')
            elif ch == '\t':
                escaped.append('\\t')
            elif code < 0x20:
                escaped.append(f'\\u{code:04x}')
            else:
                escaped.append(ch)
        return ('"' + "".join(escaped) + '"').encode("utf-8")
    elif isinstance(obj, list):
        items = [rfc8785_canonicalize(x) for x in obj]
        return b"[" + b",".join(items) + b"]"
    elif isinstance(obj, dict):
        sorted_keys = sorted(obj.keys(), key=lambda k: k.encode("utf-16-be"))
        members = [rfc8785_canonicalize(k) + b":" + rfc8785_canonicalize(obj[k]) for k in sorted_keys]
        return b"{" + b",".join(members) + b"}"
    else:
        raise TypeError(f"Unsupported: {type(obj)}")

def compute_canonical_idempotency_token(tenant_id: str, execution_id: str, approval_id: str) -> str:
    envelope = {
        "approval_id": approval_id,
        "execution_id": execution_id,
        "tenant_id": tenant_id
    }
    jcs_bytes = rfc8785_canonicalize(envelope)
    return hashlib.sha256(jcs_bytes).hexdigest()

def verify_execution_binding(binding: dict, approved_action: str, approved_args: dict, approved_digest: str, approved_version: str) -> bool:
    if not isinstance(binding, dict):
        return False
    required_keys = {
        "binding_version", "execution_id", "tool_name",
        "tool_version", "contract_digest", "canonical_argument_hash",
        "requested_by_agent_id", "tenant_id"
    }
    if set(binding.keys()) != required_keys:
        return False
    if binding.get("binding_version") != "1.0":
        return False
    if not binding.get("execution_id") or len(binding["execution_id"]) < 8:
        return False
    if binding.get("tool_name") != approved_action:
        return False
    if binding.get("tool_version") != approved_version:
        return False
    if binding.get("contract_digest") != approved_digest:
        return False
    
    # Recompute argument hash
    arg_jcs = rfc8785_canonicalize(approved_args)
    recomputed_hash = hashlib.sha256(arg_jcs).hexdigest()
    if binding.get("canonical_argument_hash") != recomputed_hash:
        return False
    return True

print("=== Running V3.9 Execution Binding & Idempotency Token Tests ===")
tenant = "tenant-alpha"
exec_id = "exec-2026-prod-001"
appr_id = "11111111-2222-3333-4444-555555555555"

token = compute_canonical_idempotency_token(tenant, exec_id, appr_id)
print("Canonical Idempotency Token:", token)
assert len(token) == 64

# Verify canonical envelope exact bytes
expected_envelope = {"approval_id": appr_id, "execution_id": exec_id, "tenant_id": tenant}
expected_jcs = rfc8785_canonicalize(expected_envelope)
print("JCS Envelope:", expected_jcs.decode("utf-8"))
assert hashlib.sha256(expected_jcs).hexdigest() == token

# Test execution binding verification
args = {"target": "prod-db", "action": "backup"}
arg_hash = hashlib.sha256(rfc8785_canonicalize(args)).hexdigest()
binding = {
    "binding_version": "1.0",
    "execution_id": exec_id,
    "tool_name": "tools:db_backup",
    "tool_version": "2.1.0",
    "contract_digest": "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
    "canonical_argument_hash": arg_hash,
    "requested_by_agent_id": "agent-01",
    "tenant_id": tenant
}

res = verify_execution_binding(binding, "tools:db_backup", args, "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890", "2.1.0")
print("Execution Binding Valid:", res)
assert res is True

# Test tampered binding: changed argument
tampered_args = {"target": "prod-db", "action": "drop"}
res_tampered = verify_execution_binding(binding, "tools:db_backup", tampered_args, "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890", "2.1.0")
print("Tampered Argument Binding Rejected:", not res_tampered)
assert res_tampered is False

# Test missing execution_id
bad_binding = binding.copy()
bad_binding["execution_id"] = ""
assert verify_execution_binding(bad_binding, "tools:db_backup", args, "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890", "2.1.0") is False

print("ALL SCRATCH TESTS PASSED SUCCESSFULLY.")

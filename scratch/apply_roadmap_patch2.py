file_path = r"agentops-platform/docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Update Header / Chronology
old_hdr = """# AgentOps 4.0 — Enterprise Implementation Roadmap & Gating Specifications
## Dependency-Ordered Phased Engineering Roadmap — Day 3 Acceptance Assessment

**Document ID:** `AGENTOPS-4.0-IMPLEMENTATION-ROADMAP`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 3 of Six-Day Architecture Acceptance Sprint (26 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

new_hdr = """# AgentOps 4.0 — Enterprise Implementation Roadmap & Gating Specifications
## Dependency-Ordered Phased Engineering Roadmap — Day 3.1 Acceptance Hardening

**Document ID:** `AGENTOPS-4.0-IMPLEMENTATION-ROADMAP`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 3.1 Acceptance Hardening (24 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

assert old_hdr in content, "old_hdr not found"
content = content.replace(old_hdr, new_hdr)
print("Updated Roadmap Header")

# 2. Update Deliverables in Phase 4.2
old_p42 = """  5. Daily/Monthly range partitioning for `transactional_outbox`, `tool_invocations`, and `audit_events`.
  6. Atomic worker task claim CTE advancing `public.task_fencing_tokens.current_token + 1`, synchronizing `tasks.fencing_token`, and enforcing positive claim predicate `task_execution_state = 'QUEUED' AND side_effect_status = 'NOT_STARTED' AND cancellation_state = 'NONE'` (AUDIT3-01).
- **Verification Tests:** Automated schema linter verifying column types, composite foreign keys, unique constraints, RLS bypass immunity, atomic fencing token increments, and negative claim tests ensuring tasks in `AWAITING_RECONCILIATION` with `side_effect_status = 'UNKNOWN'` are never claimed by automated workers."""

new_p42 = """  5. Daily/Monthly range partitioning for `transactional_outbox`, `tool_invocations`, and `audit_events`.
  6. Atomic worker task claim CTE advancing `public.task_fencing_tokens.current_token + 1`, synchronizing `tasks.fencing_token`, and enforcing positive dual claim predicate:
     `((recovery_state = 'CLEAN_START' AND side_effect_status = 'NOT_STARTED') OR (recovery_state = 'RESUMING_IN_FLIGHT' AND side_effect_status = 'COMMITTED')) AND cancellation_state = 'NONE'` (AUDIT3-01).
- **Verification Tests:** Automated schema linter verifying column types, composite foreign keys, unique constraints, RLS bypass immunity, atomic fencing token increments, and workflow resumption tests ensuring tasks in `RESUMING_IN_FLIGHT` load checkpoints without re-executing committed invocations, while tasks in `AWAITING_RECONCILIATION` (`RECONCILIATION_REQUIRED`) are strictly excluded from worker claims."""

assert old_p42 in content, "old_p42 not found"
content = content.replace(old_p42, new_p42)
print("Updated Phase 4.2")

# 3. Update Deliverables in Phase 4.3
old_p43 = """  6. Versioned canonical RFC 8785 (JCS) JSON preimage object for idempotency key derivation, pre-dispatch schema argument normalization, and stable `tool_invocation_id` persistence across retries (AUDIT3-02).
- **Verification Tests:** Unit and integration tests verifying cyclic DAG rejection (`400 Bad Request`), dual-authorization enforcement, approval CAS atomicity, JCS delimiter injection immunity, and stable idempotency derivation across retries."""

new_p43 = """  6. Versioned canonical RFC 8785 (JCS) JSON preimage object for idempotency key derivation, schema-governed field-specific normalization (whitespace trimming and NFC normalization applied only to explicitly annotated fields), identical effective arguments for policy/dispatch, and stable `tool_invocation_id` persistence across retries (AUDIT3-02).
- **Verification Tests:** Unit and integration tests verifying cyclic DAG rejection (`400 Bad Request`), dual-authorization enforcement, approval CAS atomicity, JCS delimiter injection immunity, IEEE 754 number constraint validation, business string preservation, and stable idempotency derivation across retries."""

assert old_p43 in content, "old_p43 not found"
content = content.replace(old_p43, new_p43)
print("Updated Phase 4.3")

# 4. Update Deliverables in Phase 4.4
old_p44 = """  2. Four explicit Workload Trust Profiles (AUDIT3-04):
     - Profile A: Untrusted CPU (Tier 3 gVisor `runsc`).
     - Profile B: Trusted GPU (Tier 2 Hardened Bubblewrap with static allowlisted host binary, verified model weights, minimal `--dev-bind /dev/nvidia0`, completely revoked network `--unshare-net`, confidential compute enclaves for high assurance).
     - Profile C: Untrusted GPU (Fails closed / rejected with 403 Forbidden).
     - Profile D: Unsupported Hardware (Fails closed / rejected with 400 Bad Request)."""

new_p44 = """  2. Four explicit Workload Trust Profiles (AUDIT3-04):
     - Profile A: Untrusted CPU (Tier 3 gVisor `runsc`).
     - Profile B: Trusted GPU (Tier 2 Hardened Bubblewrap + external cgroup v2 supervisor with static allowlisted host binary, verified model weights, minimal character device mounts `/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`, completely revoked network `--unshare-net`, confidential compute enclaves AMD SEV-SNP, Intel TDX, NVIDIA CC for high assurance).
     - Profile C: Untrusted GPU (Fails closed / rejected with 403 Forbidden).
     - Profile D: Unsupported Hardware (Fails closed / rejected with 400 Bad Request)."""

assert old_p44 in content, "old_p44 not found"
content = content.replace(old_p44, new_p44)
print("Updated Phase 4.4")

# 5. Update Deliverables in Phase 4.6
old_p46 = """  2. Ordered 9-Step Audit WAL Recycling Protocol (AUDIT3-03): S3 Object Version ID, full-object SHA-256 verification via `x-amz-checksum-sha256` across concatenated payload (multipart composite ETags strictly discarded), Object Lock Compliance Mode retention hold, RFC 3161 TSA signed token, durable local `AnchorReceipt` (`O_SYNC`).
  3. Continuous sequence-gap and missing-anchor background scanner.
  4. WAL Buffer Saturation admission shedding (`503 Service Unavailable (AUDIT_BUFFER_SATURATION)`) and worker claim pause at 90% threshold."""

new_p46 = """  2. Ordered 9-Step Audit WAL Recycling Protocol (AUDIT3-03): S3 Object Version ID, full-object SHA-256 verification via `x-amz-checksum-sha256` across concatenated payload (multipart composite ETags strictly discarded), Object Lock Compliance Mode retention hold, RFC 3161 TSA signed token, durable local `AnchorReceipt` (`O_SYNC`).
  3. Continuous sequence-gap and missing-anchor background scanner.
  4. Disaster recovery and host/disk loss sequence rehydration from remote S3 Object Lock metadata.
  5. WAL Buffer Saturation admission shedding (`503 Service Unavailable (AUDIT_BUFFER_SATURATION)`) and worker claim pause at 90% threshold."""

assert old_p46 in content, "old_p46 not found"
content = content.replace(old_p46, new_p46)
print("Updated Phase 4.6")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("Roadmap updated successfully")

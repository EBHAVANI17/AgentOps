file_path = r"agentops-platform/docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Update header
old_hdr = """# AgentOps 4.0 — Enterprise Implementation Roadmap & Gating Specifications
## Dependency-Ordered Phased Engineering Roadmap — Day 2 Architecture Consolidation

**Document ID:** `AGENTOPS-4.0-IMPLEMENTATION-ROADMAP`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 2 of Six-Day Architecture Acceptance Sprint (25 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

new_hdr = """# AgentOps 4.0 — Enterprise Implementation Roadmap & Gating Specifications
## Dependency-Ordered Phased Engineering Roadmap — Day 3 Acceptance Assessment

**Document ID:** `AGENTOPS-4.0-IMPLEMENTATION-ROADMAP`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 3 of Six-Day Architecture Acceptance Sprint (26 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

assert old_hdr in content, "old_hdr not found"
content = content.replace(old_hdr, new_hdr)

# Update Phase 4.2 deliverables
old_p42 = """  5. Daily/Monthly range partitioning for `transactional_outbox`, `tool_invocations`, and `audit_events`.
  6. Atomic worker task claim predicate query with `side_effect_status NOT IN ('UNKNOWN', 'PENDING')` exclusion (AUDIT3-01).
- **Verification Tests:** Automated schema linter verifying column types, composite foreign keys, unique constraints, RLS bypass immunity, and negative claim tests ensuring tasks in `AWAITING_RECONCILIATION` are never claimed by workers."""

new_p42 = """  5. Daily/Monthly range partitioning for `transactional_outbox`, `tool_invocations`, and `audit_events`.
  6. Atomic worker task claim CTE advancing `public.task_fencing_tokens.current_token + 1`, synchronizing `tasks.fencing_token`, and enforcing positive claim predicate `task_execution_state = 'QUEUED' AND side_effect_status = 'NOT_STARTED' AND cancellation_state = 'NONE'` (AUDIT3-01).
- **Verification Tests:** Automated schema linter verifying column types, composite foreign keys, unique constraints, RLS bypass immunity, atomic fencing token increments, and negative claim tests ensuring tasks in `AWAITING_RECONCILIATION` with `side_effect_status = 'UNKNOWN'` are never claimed by automated workers."""

assert old_p42 in content, "old_p42 not found"
content = content.replace(old_p42, new_p42)

# Update Phase 4.3 deliverables
old_p43 = """  6. Disambiguation of logical `tool_invocation_id` from physical `attempt_id` across execution loops (AUDIT3-02).
- **Verification Tests:** Unit and integration tests verifying cyclic DAG rejection (`400 Bad Request`), dual-authorization enforcement, approval CAS atomicity, and stable idempotency derivation across retries."""

new_p43 = """  6. Versioned canonical RFC 8785 (JCS) JSON preimage object for idempotency key derivation, pre-dispatch schema argument normalization, and stable `tool_invocation_id` persistence across retries (AUDIT3-02).
- **Verification Tests:** Unit and integration tests verifying cyclic DAG rejection (`400 Bad Request`), dual-authorization enforcement, approval CAS atomicity, JCS delimiter injection immunity, and stable idempotency derivation across retries."""

assert old_p43 in content, "old_p43 not found"
content = content.replace(old_p43, new_p43)

# Update Phase 4.4 deliverables
old_p44 = """  2. Four explicit Workload Trust Profiles (AUDIT3-04):
     - Profile A: Untrusted CPU (Tier 3 gVisor `runsc`).
     - Profile B: Trusted GPU (Tier 2 Bubblewrap with zero network access and signed model binary).
     - Profile C: Untrusted GPU (Fails closed / rejected with 403 Forbidden).
     - Profile D: Unsupported Hardware (Fails closed / rejected with 400 Bad Request)."""

new_p44 = """  2. Four explicit Workload Trust Profiles (AUDIT3-04):
     - Profile A: Untrusted CPU (Tier 3 gVisor `runsc`).
     - Profile B: Trusted GPU (Tier 2 Hardened Bubblewrap with static allowlisted host binary, verified model weights, minimal `--dev-bind /dev/nvidia0`, completely revoked network `--unshare-net`, confidential compute enclaves for high assurance).
     - Profile C: Untrusted GPU (Fails closed / rejected with 403 Forbidden).
     - Profile D: Unsupported Hardware (Fails closed / rejected with 400 Bad Request)."""

assert old_p44 in content, "old_p44 not found"
content = content.replace(old_p44, new_p44)

# Update Phase 4.5 deliverables
old_p45 = """  2. `LeaseEngine` issuing monotonic fencing tokens via `FOR UPDATE SKIP LOCKED`.
  3. Capability-based 4-profile execution protocol integration.
  4. `SideEffectReconciler` daemon querying external APIs for `UNKNOWN` states and alerting operators.
  5. Task exclusion logic preventing automated claims on tasks in `AWAITING_RECONCILIATION` (AUDIT3-01)."""

new_p45 = """  2. `LeaseEngine` executing atomic CTE task claims that advance monotonic fencing generations and enforce CAS verification on all subsequent worker state mutations.
  3. Capability-based 4-profile execution protocol integration with fail-closed anti-replay upon downstream retention window expiration.
  4. `SideEffectReconciler` daemon querying external APIs for `UNKNOWN` states and alerting operators.
  5. Positive task claim eligibility predicate preventing automated worker claims on tasks in `AWAITING_RECONCILIATION` (AUDIT3-01)."""

assert old_p45 in content, "old_p45 not found"
content = content.replace(old_p45, new_p45)

# Update Phase 4.6 deliverables
old_p46 = """  2. Ordered 9-Step Audit WAL Recycling Protocol (AUDIT3-03): S3 Object Version ID, SHA-256 checksum verification (rejecting ETag alone), Object Lock Compliance Mode retention hold, RFC 3161 TSA signed token, durable local receipt.
  3. Continuous sequence-gap and missing-anchor background scanner."""

new_p46 = """  2. Ordered 9-Step Audit WAL Recycling Protocol (AUDIT3-03): S3 Object Version ID, full-object SHA-256 verification via `x-amz-checksum-sha256` across concatenated payload (multipart composite ETags strictly discarded), Object Lock Compliance Mode retention hold, RFC 3161 TSA signed token, durable local `AnchorReceipt` (`O_SYNC`).
  3. Continuous sequence-gap and missing-anchor background scanner.
  4. WAL Buffer Saturation admission shedding (`503 Service Unavailable (AUDIT_BUFFER_SATURATION)`) and worker claim pause at 90% threshold."""

assert old_p46 in content, "old_p46 not found"
content = content.replace(old_p46, new_p46)

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("Updated AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md successfully")

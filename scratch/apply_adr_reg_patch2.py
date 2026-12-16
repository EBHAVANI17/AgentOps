file_path = r"agentops-platform/docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Update Header / Chronology
old_hdr = """# AgentOps 4.0 — Authoritative Architecture Decision Register (ADR)
## Consolidated Technical Decisions — Day 2 Architecture Consolidation

**Document ID:** `AGENTOPS-4.0-ARCHITECTURE-DECISION-REGISTER`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 2 of Six-Day Architecture Acceptance Sprint (25 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

new_hdr = """# AgentOps 4.0 — Authoritative Architecture Decision Register (ADR)
## Consolidated Technical Decisions — Day 3.1 Acceptance Hardening

**Document ID:** `AGENTOPS-4.0-ARCHITECTURE-DECISION-REGISTER`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 3.1 Acceptance Hardening (24 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

assert old_hdr in content, "old_hdr not found"
content = content.replace(old_hdr, new_hdr)
print("Updated ADR header")

# 2. Update ADR-04
old_adr04 = """### ADR-04: Multi-Tier Isolation Sandboxing, Workload Trust Profiles & Hardware Isolation (AUDIT3-04)
- **Status:** **ACCEPTED (HARDENED IN DAY 3 ACCEPTANCE)**
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor (`runsc`). Bubblewrap provides namespace/cgroup isolation but does not virtualize kernel device ioctl interfaces. Model signatures prove weight authenticity, not binary execution safety.
- **Decision:** Establish four explicit workload trust profiles:
  1. *Untrusted CPU Workloads (Tier 3 gVisor):* Syscall virtualization (`runsc`), isolated network namespace, no direct device access, drop RFC 1918/3927.
  2. *Trusted GPU Workloads (Tier 2 Hardened Bubblewrap with Minimal Device Passthrough):* Restrict strictly to static allowlisted host binaries and pre-approved signed model artifacts. Minimal `--dev-bind /dev/nvidia0` without exposing host character devices, PCI control devices, or host root filesystems. Completely revoke network access (`--unshare-net`). Require dual admin approval. Dedicated host deployment or confidential compute enclaves for high-assurance tenants.
  3. *Untrusted GPU Workloads (FAILS CLOSED / REJECTED):* Untrusted arbitrary user code requesting GPU acceleration is **rejected with 403 Forbidden (`UNTRUSTED_GPU_PROHIBITED`)** because host GPU drivers cannot be safely isolated against kernel exploits without hardware-level virtualization.
  4. *Unsupported Hardware/Runtime Combinations:* Fails closed with 400 Bad Request.
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU execution; protects host kernel from driver vulnerabilities."""

new_adr04 = """### ADR-04: Multi-Tier Isolation Sandboxing, Workload Trust Profiles & Hardware Isolation (AUDIT3-04)
- **Status:** **ACCEPTED (HARDENED IN DAY 3.1 CORRECTION)**
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor (`runsc`). Bubblewrap provides namespace and filesystem isolation but does not independently configure or manage cgroup resource limits. Model signatures prove weight provenance at rest, not runtime execution safety. Exposing NVIDIA GPU nodes (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`) exposes the proprietary host driver attack surface.
- **Decision:** Establish four explicit workload trust profiles:
  1. *Untrusted CPU Workloads (Tier 3 gVisor):* Syscall virtualization (`runsc`), isolated network namespace, no direct device access, drop RFC 1918/3927.
  2. *Trusted GPU Workloads (Tier 2 Hardened Bubblewrap + External cgroup v2 Supervisor):* Restrict strictly to static allowlisted host binaries and pre-approved signed model artifacts. Enforce memory/CPU limits via host cgroups prior to invocation. Minimal device mounts (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`). Completely revoke network access (`--unshare-net`). Require dual admin approval. Dedicated physical host deployment or verified hardware confidential computing enclaves (AMD SEV-SNP, Intel TDX, NVIDIA CC) for high-assurance tenants.
  3. *Untrusted GPU Workloads (FAILS CLOSED / REJECTED):* Untrusted arbitrary user code requesting GPU acceleration is **rejected with 403 Forbidden (`UNTRUSTED_GPU_PROHIBITED`)** because host GPU drivers cannot be safely isolated against kernel exploits without hardware-level virtualization.
  4. *Unsupported Hardware/Runtime Combinations:* Fails closed with 400 Bad Request.
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU execution; protects host kernel from driver vulnerabilities; documents distinct threat protections of confidential compute technologies."""

assert old_adr04 in content, "old_adr04 not found"
content = content.replace(old_adr04, new_adr04)
print("Updated ADR-04")

# 3. Update ADR-09 through ADR-12
old_adr09_12 = """### ADR-09: Cryptographic Audit Chaining with 9-Step WAL Durability, Full-Object Checksum & Saturation Controls (AUDIT3-03)
- **Status:** **ACCEPTED (HARDENED IN DAY 3 ACCEPTANCE)**
- **Context:** In-database audit tables are vulnerable to administrator tampering; premature WAL recycling risks event loss if remote S3 uploads or retention policies are not independently verified. S3 ETags for multipart uploads are composite MD5 hashes that do not prove full-object content integrity or WORM retention. Buffer exhaustion risks unlogged operations.
- **Decision:** Out-of-process collector writes local `O_SYNC` WAL. Recycles WAL segments only after completing the 9-step verification:
  1. Seal WAL segment upon 1,000 events or 5 minutes; compute binary SHA-256 digest across entire segment payload.
  2. Upload segment to AWS S3 Object Lock bucket via TLS 1.3 / PrivateLink with SHA-256 trailer.
  3. Extract S3 Object Version ID (`x-amz-version-id`).
  4. Verify full-object SHA-256 checksum (`x-amz-checksum-sha256`) bit-for-bit across concatenated payload (multipart composite ETags strictly discarded).
  5. Query `GetObjectRetention`: verify `ObjectLockMode == 'COMPLIANCE'` and `RetainUntilDate >= clock_timestamp() + INTERVAL '7 years'`.
  6. Submit Merkle root to external RFC 3161 TSA and validate signed timestamp token.
  7. Durably persist verified `AnchorReceipt` locally with `O_SYNC` (binding version ID, full-object SHA-256, sequence range, retention date, TSA token).
  8. Associate `AnchorReceipt` with exact WAL segment filename, sequence range, and digest.
  9. Mark WAL segment eligible for background disk reclamation.
  *Buffer Saturation Invariant:* If local WAL buffer reaches 90% capacity, API gateway activates admission shedding (`503 Service Unavailable (AUDIT_BUFFER_SATURATION)` per RFC 7807) and distributed schedulers pause worker task claims until buffer drains below 70%.
- **Consequences:** Tamper-evident audit trails bounded by a 5-minute pre-anchoring window; zero unverified WAL recycling; no reliance on ambiguous ETags; fail-closed audit protection during storage saturation.

### ADR-10: Capability-Based Downstream Fencing Over Database Network Locks & Retention Expiry (REV11-01)
- **Status:** **ACCEPTED (HARDENED IN DAY 3 ACCEPTANCE)**
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and fails during network partitions. Replaying expired downstream idempotency keys causes duplicate actions.
- **Decision:** Prohibit database transactions across external network calls. Classify downstreams into a 4-profile capability matrix: fencing tokens for token-aware services, idempotency keys for idempotency-aware services, both, or Profile 4 fail-closed anti-retry with transition to `UNKNOWN`. If downstream retention period (e.g. 24h for Stripe) expires before retry/reconciliation, automated replay is strictly prohibited and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Eliminates database starvation and deadlock hazards; prevents duplicate transactions after downstream retention window expires.

### ADR-11: Atomic Worker-Claim Fencing Token Generation & Positive Eligibility Predicate (AUDIT3-01)
- **Status:** **ACCEPTED (HARDENED IN DAY 3 ACCEPTANCE)**
- **Context:** When a Profile 4 tool invocation times out, its status is marked `UNKNOWN` and the task enters `AWAITING_RECONCILIATION`. If a worker claims a task, returning a static fencing token without incrementing the generation counter fails to fence out previous worker instances. Negative filtering predicates risk claiming invalid states.
- **Decision:** Establish a formal Task Execution State $\\times$ External Side-Effect State Eligibility Matrix. Worker task-claiming queries execute an atomic CTE that claims an eligible task using a positive predicate (`task_execution_state = 'QUEUED' AND side_effect_status = 'NOT_STARTED' AND cancellation_state = 'NONE'`), atomically increments the generation counter in `public.task_fencing_tokens.current_token = current_token + 1`, and synchronizes it to `public.tasks.fencing_token`. Subsequent worker mutations require CAS validation:
  ```sql
  WITH claimed_task AS (
      SELECT id, tenant_id FROM public.tasks
      WHERE tenant_id = :tenant_id
        AND task_execution_state = 'QUEUED'
        AND side_effect_status = 'NOT_STARTED'
        AND cancellation_state = 'NONE'
      ORDER BY priority DESC, created_at ASC
      LIMIT 1
      FOR UPDATE SKIP LOCKED
  ),
  advanced_token AS (
      INSERT INTO public.task_fencing_tokens (tenant_id, task_id, current_token, updated_at)
      SELECT tenant_id, id, 1, clock_timestamp() FROM claimed_task
      ON CONFLICT (tenant_id, task_id) DO UPDATE
      SET current_token = public.task_fencing_tokens.current_token + 1,
          updated_at = clock_timestamp()
      RETURNING tenant_id, task_id, current_token
  )
  UPDATE public.tasks t
  SET worker_id = :worker_id,
      claimed_at = clock_timestamp(),
      lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
      fencing_token = a.current_token,
      task_execution_state = 'CLAIMED'
  FROM advanced_token a
  WHERE t.tenant_id = a.tenant_id AND t.id = a.task_id
  RETURNING t.id, t.fencing_token, t.lease_expires_at;
  ```
  Tasks in `AWAITING_RECONCILIATION` with `side_effect_status = 'UNKNOWN'` are strictly non-claimable by automated workers.
- **Consequences:** Eliminates split-brain execution across workers; guarantees monotonic fencing generation on every claim; prevents duplicate execution of uncertain side effects.

### ADR-12: Canonical RFC 8785 (JCS) JSON Preimage for Idempotency Key Derivation (AUDIT3-02)
- **Status:** **ACCEPTED (HARDENED IN DAY 3 ACCEPTANCE)**
- **Context:** String delimiter concatenation (`v1:tenant:...`) is vulnerable to delimiter injection if fields contain colons, plus whitespace/key ordering serialization discrepancies. Ephemeral attempt IDs break retry deduplication.
- **Decision:** Strictly separate three identifier layers:
  1. `task_id UUID`: Parent task.
  2. `tool_invocation_id UUID`: Stable logical tool invocation decided by the planning engine, preserved across retries.
  3. `attempt_id UUID`: Unique physical execution attempt instance ID.
  The external idempotency key is derived using a versioned canonical JSON object serialized strictly via RFC 8785 (JCS):
  $$\\text{IdempotencyKey} = \\text{sha256}(\\text{UTF8}(\\text{JCS}(\\text{preimage\\_object})))$$
  Perform deterministic argument normalization (schema validation, default injection, whitespace trimming, NFC normalization) before authorization evaluation and downstream dispatch. If downstream provider retention expires, automated replay is blocked and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Permanently prevents delimiter injection attacks; guarantees deterministic deduplication across worker retries; isolates distinct logical calls within the same turn."""

new_adr09_12 = """### ADR-09: Cryptographic Audit Chaining with 9-Step WAL Durability, Full-Object Checksum & Disaster Recovery (AUDIT3-03)
- **Status:** **ACCEPTED (HARDENED IN DAY 3.1 CORRECTION)**
- **Context:** In-database audit tables are vulnerable to administrator tampering; premature WAL recycling risks event loss if remote S3 uploads or retention policies are not independently verified. S3 ETags for multipart uploads are composite MD5 hashes that do not prove full-object content integrity or WORM retention. Host or local disk failure risks event loss. Buffer exhaustion risks unlogged operations.
- **Decision:** Out-of-process collector writes local `O_SYNC` WAL. Recycles WAL segments only after completing the 9-step verification:
  1. Seal WAL segment upon 1,000 events or 5 minutes; compute binary SHA-256 digest across entire segment payload.
  2. Upload segment to AWS S3 Object Lock bucket via TLS 1.3 / PrivateLink with SHA-256 trailer.
  3. Extract S3 Object Version ID (`x-amz-version-id`).
  4. Verify full-object SHA-256 checksum (`x-amz-checksum-sha256`) bit-for-bit across concatenated payload (multipart composite ETags strictly discarded).
  5. Query `GetObjectRetention`: verify `ObjectLockMode == 'COMPLIANCE'` and `RetainUntilDate >= clock_timestamp() + INTERVAL '7 years'`.
  6. Submit Merkle root to external RFC 3161 TSA and validate signed timestamp token.
  7. Durably persist verified `AnchorReceipt` locally with `O_SYNC` (binding version ID, full-object SHA-256, sequence range, retention date, TSA token).
  8. Associate `AnchorReceipt` with exact WAL segment filename, sequence range, and digest.
  9. Mark WAL segment eligible for background disk reclamation.
  *Disaster Recovery Boundary:* In case of physical host/disk loss, un-anchored in-memory/in-buffer events are lost (bounded by 5-minute interval). Previously anchored history remains permanently immutable in S3. Replacement daemons query S3 `ListObjectsV2` and `GetObjectRetention` to resume sequence tracking without collisions.
  *Buffer Saturation Invariant:* If local WAL buffer reaches 90% capacity, API gateway activates admission shedding (`503 Service Unavailable (AUDIT_BUFFER_SATURATION)` per RFC 7807) and distributed schedulers pause worker task claims until buffer drains below 70%.
- **Consequences:** Tamper-evident audit trails bounded by a 5-minute pre-anchoring window; zero unverified WAL recycling; no reliance on ambiguous ETags; fail-closed audit protection during storage saturation.

### ADR-10: Capability-Based Downstream Fencing Over Database Network Locks & Retention Expiry (REV11-01)
- **Status:** **ACCEPTED (HARDENED IN DAY 3.1 CORRECTION)**
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and fails during network partitions. Database CAS alone cannot prevent an already-dispatched external call from executing on a third-party server. Replaying expired downstream idempotency keys causes duplicate actions.
- **Decision:** Prohibit database transactions across external network calls. Formally distinguish database CAS (which protects internal state) from downstream side-effect fencing (which requires downstream protocol support). Classify downstreams into a 4-profile capability matrix: fencing tokens for token-aware services, idempotency keys for idempotency-aware services, both, or Profile 4 fail-closed anti-retry with transition to `UNKNOWN`. If downstream retention period (e.g. 24h for Stripe) expires before retry/reconciliation, automated replay is strictly prohibited and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Eliminates database starvation and deadlock hazards; prevents duplicate transactions after downstream retention window expires; explicitly bounds external side-effect guarantees.

### ADR-11: Atomic Worker-Claim CTE, Positive Predicate & Workflow Resumption Protocol (AUDIT3-01)
- **Status:** **ACCEPTED (HARDENED IN DAY 3.1 CORRECTION)**
- **Context:** When a task commits an initial external side effect and crashes before subsequent tool invocations, simplistic `side_effect_status = 'NOT_STARTED'` predicates permanently strand the workflow. Database claim queries missing monotonic fencing increments risk split-brain execution across workers.
- **Decision:** Distinguish task-level aggregate recovery state (`recovery_state`: `CLEAN_START`, `RESUMING_IN_FLIGHT`, `RECONCILIATION_REQUIRED`) from per-invocation side-effect records. Worker task-claiming queries execute an atomic CTE claiming eligible tasks via a positive dual predicate:
  ```sql
  WITH claimed_task AS (
      SELECT id, tenant_id, recovery_state FROM public.tasks
      WHERE tenant_id = :tenant_id
        AND task_execution_state = 'QUEUED'
        AND (
            (recovery_state = 'CLEAN_START' AND side_effect_status = 'NOT_STARTED')
            OR
            (recovery_state = 'RESUMING_IN_FLIGHT' AND side_effect_status = 'COMMITTED')
        )
        AND cancellation_state = 'NONE'
      ORDER BY priority DESC, created_at ASC
      LIMIT 1
      FOR UPDATE SKIP LOCKED
  ),
  advanced_token AS (
      INSERT INTO public.task_fencing_tokens (tenant_id, task_id, current_token, updated_at)
      SELECT tenant_id, id, 1, clock_timestamp() FROM claimed_task
      ON CONFLICT (tenant_id, task_id) DO UPDATE
      SET current_token = public.task_fencing_tokens.current_token + 1,
          updated_at = clock_timestamp()
      RETURNING tenant_id, task_id, current_token
  )
  UPDATE public.tasks t
  SET worker_id = :worker_id,
      claimed_at = clock_timestamp(),
      lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
      fencing_token = a.current_token,
      task_execution_state = 'CLAIMED'
  FROM advanced_token a
  WHERE t.tenant_id = a.tenant_id AND t.id = a.task_id
  RETURNING t.id, t.fencing_token, t.recovery_state, t.lease_expires_at;
  ```
  On resumption (`RESUMING_IN_FLIGHT`), workers rehydrate from the latest checkpoint, inspect `side_effect_records`, skip already-committed tool calls, and resume at the unexecuted step. Tasks in `AWAITING_RECONCILIATION` (`RECONCILIATION_REQUIRED`) are strictly non-claimable by automated workers.
- **Consequences:** Eliminates split-brain execution; guarantees monotonic fencing generation on every claim; provides safe, deterministic resumption of partially executed workflows without duplicate external calls.

### ADR-12: Canonical RFC 8785 (JCS) JSON Preimage with Schema-Governed Normalization (AUDIT3-02)
- **Status:** **ACCEPTED (HARDENED IN DAY 3.1 CORRECTION)**
- **Context:** String delimiter concatenation (`v1:tenant:...`) is vulnerable to delimiter injection. Blanket whitespace trimming or blanket Unicode NFC normalization alters valid business strings (passwords, code blocks, literal IDs). Discrepancies between authorization evaluation and downstream dispatch create security bypass risks.
- **Decision:** Strictly separate logical `tool_invocation_id` (stable across retries) from physical `attempt_id` (ephemeral). Derive the idempotency key using a versioned canonical JSON object serialized strictly via RFC 8785 (JCS):
  $$\\text{IdempotencyKey} = \\text{sha256}(\\text{UTF8}(\\text{JCS}(\\text{preimage\\_object})))$$
  Enforce schema-governed field-specific normalization: whitespace trimming and NFC normalization occur **only on explicitly annotated fields**. The authorization policy engine and downstream dispatch evaluate and transmit the **exact same effective argument dictionary**. Enforce RFC 8785 constraints (acyclic trees, IEEE 754 number representation rules, lexicographical key sorting). If downstream provider retention expires, automated replay is blocked and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Permanently prevents delimiter injection attacks; preserves business data fidelity; guarantees deterministic deduplication across worker retries; isolates distinct logical calls within the same turn."""

assert old_adr09_12 in content, "old_adr09_12 not found"
content = content.replace(old_adr09_12, new_adr09_12)
print("Updated ADRs 09 through 12")

# 4. Update Register Governance Summary
old_summary = """DECISION STATE: 100% ACCEPTED ARCHITECTURAL SPECIFICATIONS
DAY 3 ACCEPTANCE HARDENING: ADR-04, ADR-09, ADR-10, ADR-11, ADR-12 FULLY HARMONIZED
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED"""

new_summary = """DECISION STATE: 100% ACCEPTED ARCHITECTURAL SPECIFICATIONS
DAY 3.1 CORRECTION PASS (24 NOV 2026): ADR-04, ADR-09, ADR-10, ADR-11, ADR-12 FULLY HARMONIZED
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED"""

assert old_summary in content, "old_summary not found"
content = content.replace(old_summary, new_summary)
print("Updated summary")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("File updated completely")

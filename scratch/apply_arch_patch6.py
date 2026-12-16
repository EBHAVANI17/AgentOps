file_path = r"agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

old_adrs = """### ADR-04: Multi-Tier Isolation Sandboxing, Workload Trust Profiles & Hardware Isolation (AUDIT3-04)
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor. Bubblewrap provides namespace/cgroup isolation but does not virtualize kernel device ioctl interfaces. Model signatures prove weight authenticity, not binary execution safety.
- **Decision:** Establish four explicit workload trust profiles:
  1. *Untrusted CPU Workloads (Tier 3 gVisor `runsc`):* Full syscall virtualization, isolated network namespace, drop RFC 1918/3927.
  2. *Trusted GPU Workloads (Tier 2 Hardened Bubblewrap `bwrap`):* Restrict strictly to static allowlisted host binaries and pre-approved signed model artifacts. Minimal `--dev-bind /dev/nvidia0` without exposing host character devices, PCI control devices, or host root filesystems. Completely revoke network access (`--unshare-net`). Require dual admin approval. Dedicated host deployment or confidential compute enclaves for high-assurance tenants.
  3. *Untrusted GPU Workloads (FAILS CLOSED / REJECTED):* Untrusted arbitrary tool code requesting GPU acceleration is **rejected with 403 Forbidden (`UNTRUSTED_GPU_PROHIBITED`)** because host GPU drivers cannot be safely isolated against kernel exploits without hardware-level virtualization.
  4. *Unsupported Hardware/Runtime Combinations:* Fails closed with 400 Bad Request.
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU execution; protects host kernel from driver vulnerabilities.

### ADR-05: Transactional Outbox/Inbox with Monotonic Fencing Tokens
- **Context:** Asynchronous event publishing can desynchronize from database state during crashes.
- **Decision:** Persist events atomically in `public.transactional_outbox` within the same transaction as state changes. Use monotonic `fencing_token` for distributed worker coordination.
- **Consequences:** Guarantees at-least-once delivery without dual-write inconsistencies.

### ADR-06: Strict Tenant-Scoped Approvals with Atomic CAS Nonces
- **Context:** Cross-tenant approval replay and concurrent approval races.
- **Decision:** Require tenant-scoped atomic CAS updates (`WHERE tenant_id = :tenant_id AND nonce = :nonce AND status = 'ISSUED'`) with composite unique constraints `(tenant_id, nonce)`.
- **Consequences:** Permanently prevents approval replay attacks and cross-tenant nonce collision.

### ADR-07: Declarative Partitioned pgvector for Cross-Tenant Memory Isolation
- **Context:** Shared vector indices can leak confidential context across tenants during approximate nearest neighbor (ANN) graph traversal.
- **Decision:** Partition `public.memory_records` by `LIST (tenant_id)` with dedicated per-partition HNSW vector indices.
- **Consequences:** Absolute physical isolation of vector embeddings; prevents cross-tenant memory leakage.

### ADR-08: Kahn's Algorithm for Workflow DAGs with Reverse-Chronological Sagas
- **Context:** Unbounded or circular agent delegation graphs cause deadlocks and runaway cloud billing.
- **Decision:** Validate DAG acyclicity statically via Kahn's algorithm; bound tree depth to 3 and sub-agents to 8; execute saga compensations in reverse chronological order based on `public.side_effect_records`.
- **Consequences:** Deterministic workflow execution; clean failure recovery.

### ADR-09: Cryptographic Audit Chaining with 9-Step WAL Durability, Full-Object Checksum & Saturation Controls (AUDIT3-03)
- **Context:** In-database audit tables are vulnerable to administrator tampering; premature WAL recycling risks event loss. S3 ETags for multipart uploads are composite MD5 hashes that do not prove full-object content integrity or WORM retention. Buffer exhaustion risks unlogged operations.
- **Decision:** Out-of-process collector writes local `O_SYNC` WAL. Recycles WAL segments only after completing the 9-step verification: S3 Object Version ID, full-object SHA-256 checksum verification via `x-amz-checksum-sha256` across the concatenated payload (rejecting ETag alone), Object Lock Compliance Mode retention verification, RFC 3161 TSA signed token validation, and durable local `AnchorReceipt` persistence. If local WAL buffer reaches 90%, system activates admission shedding (503 RFC 7807) and halts worker task claims until drained.
- **Consequences:** Tamper-evident audit trails bounded by a 5-minute pre-anchoring window; zero unverified WAL recycling; fail-closed audit protection during storage saturation.

### ADR-10: Capability-Based Downstream Fencing Over Database Network Locks & Retention Expiry (REV11-01)
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and fails during network partitions. Replaying expired downstream idempotency keys causes duplicate actions.
- **Decision:** Prohibit database transactions across external network calls. Classify downstreams into a 4-profile capability matrix: fencing tokens for token-aware services, idempotency keys for idempotency-aware services, both, or Profile 4 fail-closed anti-retry with transition to `UNKNOWN`. If downstream retention period (e.g. 24h) expires before retry/reconciliation, automated replay is strictly prohibited and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Eliminates database starvation and deadlock hazards; prevents duplicate transactions after downstream retention window expires.

### ADR-11: Atomic Worker-Claim Fencing Token Generation & Positive Eligibility Predicate (AUDIT3-01)
- **Context:** When a Profile 4 tool invocation times out, its status is marked `UNKNOWN` and the task enters `AWAITING_RECONCILIATION`. If a worker claims a task, returning a static fencing token without incrementing the generation counter fails to fence out previous worker instances. Negative filtering predicates risk claiming invalid states.
- **Decision:** Worker task-claiming queries execute an atomic CTE that claims an eligible task using a positive predicate (`task_execution_state = 'QUEUED' AND side_effect_status = 'NOT_STARTED' AND cancellation_state = 'NONE'`), atomically increments the generation counter in `public.task_fencing_tokens.current_token = current_token + 1`, and synchronizes it to `public.tasks.fencing_token`. Subsequent worker mutations require CAS validation. Tasks in `AWAITING_RECONCILIATION` with `side_effect_status = 'UNKNOWN'` are strictly non-claimable by automated workers.
- **Consequences:** Eliminates split-brain execution across workers; guarantees monotonic fencing generation on every claim; prevents duplicate execution of uncertain side effects.

### ADR-12: Canonical RFC 8785 (JCS) JSON Preimage for Idempotency Key Derivation (AUDIT3-02)
- **Context:** String delimiter concatenation (`v1:tenant:...`) is vulnerable to delimiter injection if fields contain colons, plus whitespace/key ordering serialization discrepancies. Ephemeral attempt IDs break retry deduplication.
- **Decision:** Separate logical `tool_invocation_id` (stable across retries) from physical `attempt_id` (ephemeral). Derive the idempotency key using a versioned canonical JSON object serialized strictly via RFC 8785 (JCS):
  $$\\text{IdempotencyKey} = \\text{sha256}(\\text{UTF8}(\\text{JCS}(\\text{preimage\\_object})))$$
  Perform deterministic argument normalization (schema validation, default injection, whitespace trimming, NFC normalization) before authorization evaluation and downstream dispatch.
- **Consequences:** Permanently prevents delimiter injection attacks; guarantees deterministic deduplication across worker retries; isolates distinct logical calls within the same turn."""

new_adrs = """### ADR-04: Multi-Tier Isolation Sandboxing, Workload Trust Profiles & Hardware Isolation (AUDIT3-04)
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor. Bubblewrap provides namespace and filesystem isolation but does not independently configure or manage cgroup resource limits. Model signatures prove weight provenance at rest, not binary execution safety. NVIDIA GPU passthrough requires exposing proprietary driver ioctl device nodes (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`).
- **Decision:** Establish four explicit workload trust profiles:
  1. *Untrusted CPU Workloads (Tier 3 gVisor `runsc`):* Full syscall virtualization, isolated network namespace, drop RFC 1918/3927.
  2. *Trusted GPU Workloads (Tier 2 Hardened Bubblewrap `bwrap` + External cgroup v2 Supervisor):* Restrict strictly to static allowlisted host binaries and pre-approved signed model artifacts. Enforce memory/CPU limits via host cgroups prior to invocation. Minimal device mounts (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`). Completely revoke network access (`--unshare-net`). Require dual admin approval. Dedicated physical host deployment or verified confidential computing enclaves (AMD SEV-SNP, Intel TDX, NVIDIA CC) for high-assurance tenants.
  3. *Untrusted GPU Workloads (FAILS CLOSED / REJECTED):* Untrusted arbitrary tool code requesting GPU acceleration is **rejected with 403 Forbidden (`UNTRUSTED_GPU_PROHIBITED`)** because host GPU drivers cannot be safely isolated against kernel exploits without hardware virtualization.
  4. *Unsupported Hardware/Runtime Combinations:* Fails closed with 400 Bad Request.
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU execution; protects host kernel from driver vulnerabilities; documents distinct threat protections of confidential compute technologies.

### ADR-05: Transactional Outbox/Inbox with Monotonic Fencing Tokens
- **Context:** Asynchronous event publishing can desynchronize from database state during crashes.
- **Decision:** Persist events atomically in `public.transactional_outbox` within the same transaction as state changes. Use monotonic `fencing_token` for distributed worker coordination.
- **Consequences:** Guarantees at-least-once delivery without dual-write inconsistencies.

### ADR-06: Strict Tenant-Scoped Approvals with Atomic CAS Nonces
- **Context:** Cross-tenant approval replay and concurrent approval races.
- **Decision:** Require tenant-scoped atomic CAS updates (`WHERE tenant_id = :tenant_id AND nonce = :nonce AND status = 'ISSUED'`) with composite unique constraints `(tenant_id, nonce)`.
- **Consequences:** Permanently prevents approval replay attacks and cross-tenant nonce collision.

### ADR-07: Declarative Partitioned pgvector for Cross-Tenant Memory Isolation
- **Context:** Shared vector indices can leak confidential context across tenants during approximate nearest neighbor (ANN) graph traversal.
- **Decision:** Partition `public.memory_records` by `LIST (tenant_id)` with dedicated per-partition HNSW vector indices.
- **Consequences:** Absolute physical isolation of vector embeddings; prevents cross-tenant memory leakage.

### ADR-08: Kahn's Algorithm for Workflow DAGs with Reverse-Chronological Sagas
- **Context:** Unbounded or circular agent delegation graphs cause deadlocks and runaway cloud billing.
- **Decision:** Validate DAG acyclicity statically via Kahn's algorithm; bound tree depth to 3 and sub-agents to 8; execute saga compensations in reverse chronological order based on `public.side_effect_records`.
- **Consequences:** Deterministic workflow execution; clean failure recovery.

### ADR-09: Cryptographic Audit Chaining with 9-Step WAL Durability, Full-Object Checksum & Disaster Recovery (AUDIT3-03)
- **Context:** In-database audit tables are vulnerable to administrator tampering; premature WAL recycling risks event loss. S3 ETags for multipart uploads are composite MD5 hashes that do not prove full-object content integrity or WORM retention. Host or local disk failure risks event loss. Buffer exhaustion risks unlogged operations.
- **Decision:** Out-of-process collector writes local `O_SYNC` WAL. Recycles WAL segments only after completing the 9-step verification: S3 Object Version ID, full-object SHA-256 checksum verification via `x-amz-checksum-sha256` across the concatenated payload (rejecting ETag alone), Object Lock Compliance Mode retention verification, RFC 3161 TSA signed token validation, and durable local `AnchorReceipt` persistence (`O_SYNC`). Local disk loss recovery relies on remote S3 immutability and sequence rehydration. If local WAL buffer reaches 90%, system activates admission shedding (503 RFC 7807) and halts worker task claims until drained.
- **Consequences:** Tamper-evident audit trails bounded by a 5-minute pre-anchoring window; zero unverified WAL recycling; fail-closed audit protection during storage saturation.

### ADR-10: Capability-Based Downstream Fencing Over Database Network Locks & Retention Expiry (REV11-01)
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and fails during network partitions. Database CAS alone cannot prevent an already-dispatched external call from executing on a third-party server. Replaying expired downstream idempotency keys causes duplicate actions.
- **Decision:** Prohibit database transactions across external network calls. Formally distinguish database CAS (which protects internal state) from downstream side-effect fencing (which requires downstream protocol support). Classify downstreams into a 4-profile capability matrix: fencing tokens for token-aware services, idempotency keys for idempotency-aware services, both, or Profile 4 fail-closed anti-retry with transition to `UNKNOWN`. If downstream retention period (e.g. 24h) expires before retry/reconciliation, automated replay is strictly prohibited and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Eliminates database starvation and deadlock hazards; prevents duplicate transactions after downstream retention window expires; explicitly bounds external side-effect guarantees.

### ADR-11: Atomic Worker-Claim CTE, Positive Predicate & Workflow Resumption Protocol (AUDIT3-01)
- **Context:** When a task commits an initial external side effect and crashes before subsequent tool invocations, simplistic `side_effect_status = 'NOT_STARTED'` predicates permanently strand the workflow. Database claim queries missing monotonic fencing increments risk split-brain execution across workers.
- **Decision:** Distinguish task-level aggregate recovery state (`recovery_state`: `CLEAN_START`, `RESUMING_IN_FLIGHT`, `RECONCILIATION_REQUIRED`) from per-invocation side-effect records. Worker task-claiming queries execute an atomic CTE claiming eligible tasks via a positive dual predicate:
  `((recovery_state = 'CLEAN_START' AND side_effect_status = 'NOT_STARTED') OR (recovery_state = 'RESUMING_IN_FLIGHT' AND side_effect_status = 'COMMITTED')) AND cancellation_state = 'NONE'`.
  Atomically increment `public.task_fencing_tokens.current_token = current_token + 1` and synchronize to `public.tasks.fencing_token`. On resumption (`RESUMING_IN_FLIGHT`), workers rehydrate from the latest checkpoint, inspect `side_effect_records`, skip already-committed tool calls, and resume at the unexecuted step. Tasks in `AWAITING_RECONCILIATION` (`RECONCILIATION_REQUIRED`) are strictly non-claimable by automated workers.
- **Consequences:** Eliminates split-brain execution; guarantees monotonic fencing generation on every claim; provides safe, deterministic resumption of partially executed workflows without duplicate external calls.

### ADR-12: Canonical RFC 8785 (JCS) JSON Preimage with Schema-Governed Normalization (AUDIT3-02)
- **Context:** String delimiter concatenation (`v1:tenant:...`) is vulnerable to delimiter injection. Blanket whitespace trimming or blanket Unicode NFC normalization alters valid business strings (passwords, code blocks, literal IDs). Discrepancies between authorization evaluation and downstream dispatch create security bypass risks.
- **Decision:** Strictly separate logical `tool_invocation_id` (stable across retries) from physical `attempt_id` (ephemeral). Derive the idempotency key using a versioned canonical JSON object serialized strictly via RFC 8785 (JCS):
  $$\\text{IdempotencyKey} = \\text{sha256}(\\text{UTF8}(\\text{JCS}(\\text{preimage\\_object})))$$
  Enforce schema-governed field-specific normalization: whitespace trimming and NFC normalization occur **only on explicitly annotated fields**. The authorization policy engine and downstream dispatch evaluate and transmit the **exact same effective argument dictionary**. Enforce RFC 8785 constraints (acyclic trees, IEEE 754 number representation rules, lexicographical key sorting). If downstream provider retention expires, automated replay is blocked and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Permanently prevents delimiter injection attacks; preserves business data fidelity; guarantees deterministic deduplication across worker retries; isolates distinct logical calls within the same turn."""

assert old_adrs in content, "old_adrs not found"
content = content.replace(old_adrs, new_adrs)
print("Updated ADRs successfully")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

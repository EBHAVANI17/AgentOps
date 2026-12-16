file_path = r"agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Let's inspect Table 6 and Table 9
old_t6 = """#### Table 6: `public.tasks`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:**
  - `CONSTRAINT fk_tasks_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id)`
  - `CONSTRAINT fk_tasks_principal FOREIGN KEY (tenant_id, created_by_principal_id) REFERENCES public.principals (tenant_id, id)`
  - `CONSTRAINT fk_tasks_agent FOREIGN KEY (tenant_id, agent_id, agent_version) REFERENCES public.agents (tenant_id, id, version)`
- **Unique Constraints:** `CONSTRAINT uq_tasks_tenant_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** `ALTER TABLE public.tasks FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at` (monthly) in high-throughput enterprise deployments
- **Retention & Lifecycle:** 90 days active retention; cold archived to S3 Parquet
- **Authoritative Writer:** Distributed Scheduler & Execution Engine"""

new_t6 = """#### Table 6: `public.tasks`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Fencing & State Columns:**
  - `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'` (Permitted: `QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`)
  - `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED'` (Permitted: `NOT_STARTED`, `PENDING`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`)
  - `fencing_token BIGINT NOT NULL DEFAULT 0` (Denormalized active lease generation counter, atomically synchronized from `task_fencing_tokens`)
  - `worker_id VARCHAR(128)` (Identifier of worker node currently holding lease)
  - `lease_expires_at TIMESTAMPTZ` (Heartbeat expiry timestamp; enforced via CAS queries)
- **Foreign Keys:**
  - `CONSTRAINT fk_tasks_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id)`
  - `CONSTRAINT fk_tasks_principal FOREIGN KEY (tenant_id, created_by_principal_id) REFERENCES public.principals (tenant_id, id)`
  - `CONSTRAINT fk_tasks_agent FOREIGN KEY (tenant_id, agent_id, agent_version) REFERENCES public.agents (tenant_id, id, version)`
- **Unique Constraints:** `CONSTRAINT uq_tasks_tenant_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** `ALTER TABLE public.tasks FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at` (monthly) in high-throughput enterprise deployments
- **Retention & Lifecycle:** 90 days active retention; cold archived to S3 Parquet
- **Authoritative Writer:** Distributed Scheduler & Execution Engine (via atomic CTE lease claims and CAS mutations)"""

assert old_t6 in content, "old_t6 not found"
content = content.replace(old_t6, new_t6)
print("Updated Table 6")

# Let's check Table 9: public.task_fencing_tokens
old_t9 = """#### Table 9: `public.task_fencing_tokens`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, task_id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_task_fencing_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_task_fencing_token UNIQUE (tenant_id, task_id)`
- **RLS Enforcement:** `ALTER TABLE public.task_fencing_tokens FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Deleted upon task terminal state transition
- **Authoritative Writer:** Distributed Lease Engine"""

new_t9 = """#### Table 9: `public.task_fencing_tokens`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, task_id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Monotonic Generation Counter:** `current_token BIGINT NOT NULL DEFAULT 1` (Atomically incremented via `ON CONFLICT (tenant_id, task_id) DO UPDATE SET current_token = task_fencing_tokens.current_token + 1`)
- **Foreign Keys:** `CONSTRAINT fk_task_fencing_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_task_fencing_token UNIQUE (tenant_id, task_id)`
- **RLS Enforcement:** `ALTER TABLE public.task_fencing_tokens FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Deleted upon task terminal state transition
- **Authoritative Writer:** Distributed Lease Engine (Atomic Worker-Claim CTE)"""

assert old_t9 in content, "old_t9 not found"
content = content.replace(old_t9, new_t9)
print("Updated Table 9")

# Now let's update ADR-04, ADR-09, ADR-10, ADR-11, ADR-12 in Section 9
old_adrs = """### ADR-04: Multi-Tier Isolation Sandboxing & Workload Trust Profiles (AUDIT3-04)
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor.
- **Decision:** Establish four explicit workload trust profiles: Untrusted CPU (Tier 3 gVisor), Trusted GPU (Tier 2 Bubblewrap with explicit dual admin approval and model weight signatures), Untrusted GPU (Fails closed / rejected), and Unsupported Hardware (Fails closed).
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU workloads.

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

### ADR-09: Cryptographic Audit Chaining with 9-Step WAL Durability (AUDIT3-03)
- **Context:** In-database audit tables are vulnerable to administrator tampering; premature WAL recycling risks event loss.
- **Decision:** Out-of-process collector writes local `O_SYNC` WAL. Recycles WAL segments only after completing the 9-step verification: S3 Object Version ID, SHA-256 checksum verification (rejecting ETag alone), Object Lock Compliance Mode retention verification, RFC 3161 TSA signed token validation, and durable local receipt persistence.
- **Consequences:** Tamper-evident audit trails bounded by a 5-minute pre-anchoring window; zero unverified WAL recycling.

### ADR-10: Capability-Based Downstream Fencing Over Database Network Locks (REV11-01)
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and fails during network partitions.
- **Decision:** Prohibit database transactions across external network calls. Classify downstreams into a 4-profile capability matrix: fencing tokens for token-aware services, idempotency keys for idempotency-aware services, both, or Profile 4 fail-closed anti-retry with transition to `UNKNOWN`.
- **Consequences:** Eliminates database starvation and deadlock hazards; safely bounds downstream side-effect risks.

### ADR-11: Exclusion of Uncertain Side-Effect Tasks from Scheduler Lease Claims (AUDIT3-01)
- **Context:** When a Profile 4 tool invocation times out, its status is marked `UNKNOWN` and the task enters `AWAITING_RECONCILIATION`. If the worker lease expires, automated worker claiming queries might pick up the task and re-execute it.
- **Decision:** Worker task-claiming queries (`SELECT ... FOR UPDATE SKIP LOCKED`) must explicitly enforce:
  `WHERE task_execution_state = 'QUEUED' AND side_effect_status NOT IN ('UNKNOWN', 'PENDING') AND cancellation_state = 'NONE'`. Tasks in `AWAITING_RECONCILIATION` are strictly excluded from automated worker leases until reconciled.
- **Consequences:** Prevents worker thrashing and duplicate external mutations; mandates explicit reconciliation.

### ADR-12: Invocation-Instance UUID Scoping for Idempotency Hash Preimages (AUDIT3-02)
- **Context:** If `tool_invocation_id` refers to the registered tool definition ID, an agent calling the same tool multiple times in a single turn with different arguments would suffer an idempotency key collision.
- **Decision:** Separate logical `tool_invocation_id` from physical `attempt_id`. The idempotency key binds to the stable logical invocation UUID:
  $$\\text{IdempotencyKey} = \\text{sha256}(\\text{"v1:"} \\parallel \\text{tenant\\_id} \\parallel ":" \\parallel \\text{task\\_id} \\parallel ":" \\parallel \\text{tool\\_name} \\parallel ":" \\parallel \\text{tool\\_version} \\parallel ":" \\parallel \\text{tool\\_invocation\\_id} \\parallel ":" \\parallel \\text{JCS}(\\text{arguments}))$$
- **Consequences:** Eliminates key collision across multiple calls in the same turn while maintaining deterministic deduplication for retries of the same call."""

new_adrs = """### ADR-04: Multi-Tier Isolation Sandboxing, Workload Trust Profiles & Hardware Isolation (AUDIT3-04)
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

assert old_adrs in content, "old_adrs not found"
content = content.replace(old_adrs, new_adrs)
print("Updated ADRs successfully")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("File updated completely")

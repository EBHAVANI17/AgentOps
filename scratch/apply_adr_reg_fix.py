file_path = r"agentops-platform/docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Let's inspect ADR-04, ADR-09, ADR-10, ADR-11, ADR-12 in AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md
old_adr_text = """### ADR-04: Multi-Tier Isolation Sandboxing & Workload Trust Profiles (AUDIT3-04)
- **Status:** **ACCEPTED (HARDENED IN DAY 2)**
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor (`runsc`). Treating Bubblewrap as a security-equivalent fallback for arbitrary untrusted code weakens the isolation boundary.
- **Decision:** Establish four explicit workload trust profiles:
  1. *Untrusted CPU Workloads (Tier 3 gVisor):* Syscall virtualization (`runsc`), isolated network namespace, no direct device access, drop RFC 1918/3927.
  2. *Trusted GPU Workloads (Tier 2 Bubblewrap with Explicit Attestation):* Restrict strictly to internal, cryptographically signed agent models. Requires dual admin approval + digital signature verification of model weights. Namespace isolation, cgroup memory/device limits (`--dev-bind /dev/nvidia*`), strict network isolation (no internet access).
  3. *Untrusted GPU Workloads (FAILS CLOSED / REJECTED):* Untrusted arbitrary tool code requesting GPU acceleration is **rejected with 403 Forbidden (UNTRUSTED_GPU_EXECUTION_PROHIBITED)** because host driver and GPU device exposure cannot be safely virtualized without hardware-level virtualization/confidential compute.
  4. *Unsupported Hardware/Runtime Combinations:* Fails closed with 400 Bad Request.
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU workloads; prevents privilege escalation via host GPU drivers."""

new_adr_text = """### ADR-04: Multi-Tier Isolation Sandboxing, Workload Trust Profiles & Hardware Isolation (AUDIT3-04)
- **Status:** **ACCEPTED (HARDENED IN DAY 3 ACCEPTANCE)**
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor (`runsc`). Bubblewrap provides namespace/cgroup isolation but does not virtualize kernel device ioctl interfaces. Model signatures prove weight authenticity, not binary execution safety.
- **Decision:** Establish four explicit workload trust profiles:
  1. *Untrusted CPU Workloads (Tier 3 gVisor):* Syscall virtualization (`runsc`), isolated network namespace, no direct device access, drop RFC 1918/3927.
  2. *Trusted GPU Workloads (Tier 2 Hardened Bubblewrap with Minimal Device Passthrough):* Restrict strictly to static allowlisted host binaries and pre-approved signed model artifacts. Minimal `--dev-bind /dev/nvidia0` without exposing host character devices, PCI control devices, or host root filesystems. Completely revoke network access (`--unshare-net`). Require dual admin approval. Dedicated host deployment or confidential compute enclaves for high-assurance tenants.
  3. *Untrusted GPU Workloads (FAILS CLOSED / REJECTED):* Untrusted arbitrary user code requesting GPU acceleration is **rejected with 403 Forbidden (`UNTRUSTED_GPU_PROHIBITED`)** because host GPU drivers cannot be safely isolated against kernel exploits without hardware-level virtualization.
  4. *Unsupported Hardware/Runtime Combinations:* Fails closed with 400 Bad Request.
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU execution; protects host kernel from driver vulnerabilities."""

assert old_adr_text in content, "old_adr_text not found in ADR register"
content = content.replace(old_adr_text, new_adr_text)

# Next: ADR-09, ADR-10, ADR-11, ADR-12
old_adr9_12 = """### ADR-09: Cryptographic Audit Chaining with 9-Step WAL Durability (AUDIT3-03)
- **Status:** **ACCEPTED (HARDENED IN DAY 2)**
- **Context:** In-database audit tables are vulnerable to administrator tampering; premature WAL recycling risks event loss if remote S3 uploads or retention policies are not independently verified.
- **Decision:** Out-of-process collector writes local `O_SYNC` WAL. Recycles WAL segments only after completing the 9-step verification:
  1. Seal WAL segment upon 1,000 events or 5 minutes; compute binary SHA-256 digest.
  2. Upload segment to AWS S3 Object Lock bucket via TLS 1.3 / PrivateLink.
  3. Extract S3 Object Version ID (`x-amz-version-id`).
  4. Verify full-object SHA-256 checksum (`x-amz-checksum-sha256`) bit-for-bit (rejecting an S3 ETag alone as proof of content or WORM).
  5. Verify S3 Object Lock Compliance Mode retention metadata and retention-until date.
  6. Submit Merkle root to external RFC 3161 TSA and validate signed timestamp token.
  7. Durably persist verified `AnchorReceipt` locally with `O_SYNC`.
  8. Associate `AnchorReceipt` with exact WAL segment filename, sequence range, and digest.
  9. Mark WAL segment eligible for background disk reclamation.
- **Consequences:** Tamper-evident audit trails bounded by a 5-minute pre-anchoring window; zero unverified WAL recycling; no reliance on ambiguous ETags.

### ADR-10: Capability-Based Downstream Fencing Over Database Network Locks (REV11-01)
- **Status:** **ACCEPTED**
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and fails during network partitions.
- **Decision:** Prohibit database transactions across external network calls. Classify downstreams into a 4-profile capability matrix: fencing tokens for token-aware services, idempotency keys for idempotency-aware services, both, or Profile 4 fail-closed anti-retry with transition to `UNKNOWN`.
- **Consequences:** Eliminates database starvation and deadlock hazards; safely bounds downstream side-effect risks.

### ADR-11: Exclusion of Uncertain Side-Effect Tasks from Scheduler Lease Claims (AUDIT3-01)
- **Status:** **ACCEPTED (HARDENED IN DAY 2)**
- **Context:** When a Profile 4 tool invocation times out, its status is marked `UNKNOWN` and the task enters `AWAITING_RECONCILIATION`. If the worker lease expires, automated worker claiming queries might pick up the task and re-execute it.
- **Decision:** Establish a formal Task Execution State $\\times$ External Side-Effect State Eligibility Matrix. Worker task-claiming queries (`SELECT ... FOR UPDATE SKIP LOCKED`) must explicitly enforce:
  ```sql
  UPDATE public.tasks
  SET worker_id = :worker_id,
      claimed_at = clock_timestamp(),
      lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
      task_execution_state = 'CLAIMED'
  WHERE (tenant_id, id) IN (
      SELECT tenant_id, id FROM public.tasks
      WHERE tenant_id = :tenant_id
        AND task_execution_state = 'QUEUED'
        AND side_effect_status NOT IN ('UNKNOWN', 'PENDING')
        AND cancellation_state = 'NONE'
      ORDER BY priority DESC, created_at ASC
      LIMIT 1
      FOR UPDATE SKIP LOCKED
  )
  RETURNING id, fencing_token;
  ```
  Tasks with unresolved external side effects are strictly excluded from automated worker leases until reconciled.
- **Consequences:** Prevents worker thrashing and duplicate external mutations; mandates explicit reconciliation.

### ADR-12: Invocation-Instance UUID Scoping for Idempotency Hash Preimages (AUDIT3-02)
- **Status:** **ACCEPTED (HARDENED IN DAY 2)**
- **Context:** If `tool_invocation_id` refers to the registered tool definition ID, an agent calling the same tool multiple times in a single turn with different arguments would suffer an idempotency key collision. Conversely, deriving a key from an ephemeral attempt ID on every retry breaks deduplication across retries.
- **Decision:** Strictly separate three identifier layers:
  1. `task_id UUID`: Parent task.
  2. `tool_invocation_id UUID`: Stable logical tool invocation decided by the planning engine, preserved across retries.
  3. `attempt_id UUID`: Unique physical execution attempt instance ID.
  The external idempotency key binds strictly to the stable logical invocation UUID:
  $$\\text{IdempotencyKey} = \\text{sha256}("v1:" \\parallel \\text{tenant\\_id} \\parallel ":" \\parallel \\text{task\\_id} \\parallel ":" \\parallel \\text{tool\\_name} \\parallel ":" \\parallel \\text{tool\\_version} \\parallel ":" \\parallel \\text{tool\\_invocation\\_id} \\parallel ":" \\parallel \\text{JCS}(\\text{arguments}))$$
- **Consequences:** Eliminates key collisions across multiple calls in the same turn while maintaining deterministic deduplication for retries of the same call."""

new_adr9_12 = """### ADR-09: Cryptographic Audit Chaining with 9-Step WAL Durability, Full-Object Checksum & Saturation Controls (AUDIT3-03)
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

assert old_adr9_12 in content, "old_adr9_12 not found in ADR register"
content = content.replace(old_adr9_12, new_adr9_12)

# Update Register Governance Summary in ADR register
old_summary = """DECISION STATE: 100% ACCEPTED ARCHITECTURAL SPECIFICATIONS
DAY 2 HARDENING: ADR-04, ADR-09, ADR-11, ADR-12 FORMALLY RECONCILED
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED"""

new_summary = """DECISION STATE: 100% ACCEPTED ARCHITECTURAL SPECIFICATIONS
DAY 3 ACCEPTANCE HARDENING: ADR-04, ADR-09, ADR-10, ADR-11, ADR-12 FULLY HARMONIZED
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED"""

assert old_summary in content, "old_summary not found"
content = content.replace(old_summary, new_summary)

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("Updated AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md successfully")

import os

arch_path = r"agentops-platform\docs\AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"
with open(arch_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update Profile 1 Protocol in Section 5.3.2
old_p1_text = """**Detailed Profile 1 Downstream Atomic Protocol Specification (DAY5-CC-07, ADR-10):**
A downstream service supporting Profile 1 fencing must atomically evaluate and bind five distinct protocol elements:
1. *Tenant and Resource Scope:* The operation must be bound to the authenticated `tenant_id` and target resource identifier.
2. *Monotonic Token Check:* The downstream service evaluates `fencing_token` against its authoritative registered generation.
3. *Stale-Token Rejection:* Any request where `fencing_token < current_registered_token` is rejected immediately with `412 Precondition Failed`.
4. *Duplicate-Request vs Conflict Detection:* If `fencing_token == current_registered_token`:
   - If the request payload and idempotency key match the previously executed operation, the downstream system returns the cached response without re-executing (safe duplicate replay).
   - If the request payload or operation identity differs from the previously executed operation, the downstream system rejects the request with `409 Conflict` (same-token concurrent execution attempt).
5. *Atomic Mutation and Advancement:* If `fencing_token > current_registered_token`, the downstream system atomically records the new token generation, binds the request digest and response, and executes the state change in a single transaction."""

new_p1_text = """**Detailed Profile 1 Downstream Atomic Protocol Specification (DAY5-CC-07, ADR-10):**
A downstream service supporting Profile 1 fencing must atomically evaluate and bind five distinct protocol elements in strict sequential order:
1. *Tenant and Resource Scope Authentication:* The operation must be bound to the authenticated `tenant_id` and target resource identifier validated via the caller's cryptographically signed SPIFFE JWT SVID.
2. *Authenticated Idempotency Lookup (Prior to Fencing Check):* Downstream looks up the idempotency record by `(tenant_id, idempotency_key)`. If an existing committed record matches the RFC 8785 canonical payload digest, downstream immediately returns the cached result without evaluating fencing tokens. This eliminates the subtle replay hazard where subsequent worker turns advance the token while replaying an already-committed idempotent call.
3. *Payload Digest Verification & Conflict Detection:* If an idempotency record exists with an identical key but a mismatched payload hash, downstream rejects the request immediately with `409 Conflict`.
4. *Fencing-Token Authority & Monotonic Advancement:* If no matching idempotency record exists (genuinely new operation):
   - *Token Authority Check:* Downstream verifies that the supplied `fencing_token` is legitimately signed in the caller's SPIFFE JWT claim by the platform authority binding `(tenant_id, task_id, fencing_token)`. Callers cannot advance or forge arbitrary token numbers.
   - *Monotonic Token Check:* If `fencing_token <= current_registered_token`, downstream rejects the call with `412 Precondition Failed` (stale worker generation).
   - *Atomic Reservation & In-Flight Transition:* If `fencing_token > current_registered_token`, downstream atomically creates an `idempotency_records` reservation with `status = 'IN_FLIGHT'`, `lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds'`, and updates `current_registered_token = fencing_token` in a single transaction before dispatching the mutation.
5. *External Side Effects, Lost Responses & Recovery (DAY5-CC-07):*
   - *Non-Atomic Boundary:* A local database reservation cannot make an external third-party HTTP call (e.g. payment gateway, email provider) atomic with the database state. If the external operation succeeds but the network connection drops or times out before receiving the response, the outcome is uncertain.
   - *Mandatory UNKNOWN State:* Under no circumstances is the operation blindly retried. The invocation state transitions to `side_effect_status = 'UNKNOWN'`, and `public.tasks.recovery_state` transitions to `RECONCILIATION_REQUIRED` (`AWAITING_RECONCILIATION`). Automated worker re-claims are locked out.
   - *Reconciliation Probe Daemon:* A dedicated `SideEffectReconciler` daemon probes the external target using the external transaction correlation ID (`side_effect_records.external_transaction_id`) to ascertain whether the downstream mutation succeeded before any recovery, retry, or compensation is permitted.
   - *Idempotency Retention Expiry:* Downstream idempotency records enforce an explicit retention horizon (e.g., 24 hours). If a request arrives after retention expiry (`CLOCK_TIMESTAMP() > retention_expires_at`), the downstream gateway bars automatic replay and returns `410 Gone / 422 Unprocessable`, preventing expired requests from silently executing as new mutations.
   - *Crash During Reservation:* If a worker crashes while holding an `IN_FLIGHT` reservation, the reservation lease expires (`lease_expires_at < CLOCK_TIMESTAMP()`). Resuming workers detect the expired lease and transition the invocation to `UNKNOWN` / `AWAITING_RECONCILIATION` to probe external state before executing."""

if old_p1_text in text:
    text = text.replace(old_p1_text, new_p1_text)
    print("Updated Profile 1 specification in Section 5.3.2")
else:
    print("WARNING: old_p1_text not found")

# 2. Update Table 16 Provider Deployments in Section 5.4 / Catalog
old_t16_rls = """- **RLS Enforcement:** `ALTER TABLE public.provider_deployments FORCE ROW LEVEL SECURITY;` (DAY5-CC-04)
  - *Read Policy:* `CREATE POLICY provider_deployments_read ON public.provider_deployments FOR SELECT TO agentops_app_role USING (tenant_id IS NULL OR tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid);`
  - *Mutation Policy:* `CREATE POLICY provider_deployments_write ON public.provider_deployments FOR ALL TO agentops_app_role USING (tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid) WITH CHECK (tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid AND tenant_id IS NOT NULL);`
  - *Global Catalog Administration:* Normal tenant principals are strictly barred from creating, modifying, or deleting global catalog rows (`tenant_id IS NULL`). Global provider management is restricted to platform administrators with `BYPASSRLS` privileges."""

new_t16_rls = """- **RLS Enforcement:** `ALTER TABLE public.provider_deployments FORCE ROW LEVEL SECURITY;` (DAY5-CC-04)
  - *Read Policy (USING):* `CREATE POLICY provider_deployments_read ON public.provider_deployments FOR SELECT TO agentops_app_role USING (tenant_id IS NULL OR tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid);`
    - Evaluates on `SELECT`. Global catalog rows (`tenant_id IS NULL`) are visible to all authenticated tenants. Tenant custom overrides are visible exclusively to the owning tenant (`tenant_id = current_tenant_id`). Rows of other tenants return `FALSE` and are completely invisible.
  - *Mutation Policy (USING and WITH CHECK):* `CREATE POLICY provider_deployments_write ON public.provider_deployments FOR ALL TO agentops_app_role USING (tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid) WITH CHECK (tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid AND tenant_id IS NOT NULL);`
    - `USING` evaluates existing targeted rows on `UPDATE` or `DELETE`. Tenants can only target their own rows (`tenant_id = current_tenant_id`). Targeting a global row (`tenant_id IS NULL`) evaluates to `NULL = current_tenant_id` which is `UNKNOWN` (false), resulting in 0 rows modified.
    - `WITH CHECK` evaluates new or modified rows on `INSERT` or `UPDATE`. If a tenant attempts to insert `tenant_id = NULL` (forging a global catalog entry) or `tenant_id = other_tenant`, `WITH CHECK` fails, raising PostgreSQL RLS violation error `42501`.
  - *Role Assumptions & BYPASSRLS Administration:* Standard application sessions connect as `agentops_app_role` (without `BYPASSRLS`). Global provider catalog management (`tenant_id IS NULL`) is strictly restricted to platform administrative connections running under role `agentops_catalog_admin` (possessing the PostgreSQL `BYPASSRLS` attribute).
  - *Negative Tenant-Isolation Test Cases:*
    1. Tenant A attempts to `INSERT` global deployment (`tenant_id = NULL`): Rejected with RLS `WITH CHECK` violation (`42501`).
    2. Tenant A attempts to `INSERT` deployment with `tenant_id = Tenant B`: Rejected with RLS `WITH CHECK` violation (`42501`).
    3. Tenant A attempts to `UPDATE` or `DELETE` global deployment: 0 rows modified (rejected by `USING`).
    4. Tenant A attempts to `UPDATE` or `DELETE` Tenant B's deployment: 0 rows modified (rejected by `USING`).
    5. Tenant A attempts to `SELECT` Tenant B's deployment: 0 rows returned (filtered by `USING`)."""

if old_t16_rls in text:
    text = text.replace(old_t16_rls, new_t16_rls)
    print("Updated Table 16 RLS in Master Architecture")
else:
    print("WARNING: old_t16_rls not found")

# 3. Update Table 11 Tool Invocations
old_t11_text = """- **Core Normalization & Fencing Columns (DAY5-CC-08, AUDIT3-02):**
  - `canonical_argument_hash VARCHAR(64) NOT NULL`: SHA-256 digest of RFC 8785 canonical bytes evaluated by OPA policy.
  - `effective_arguments JSONB NOT NULL`: Immutable schema-validated, normalized argument representation dispatched to tool.
  - `logical_invocation_id VARCHAR(128) NOT NULL`: Stable logical tool invocation identity preserved across retries.
  - `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED'`: Permitted: `NOT_STARTED`, `PENDING`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`.
  - `fencing_token BIGINT NOT NULL DEFAULT 0`: Monotonic fencing token generation active during tool dispatch.
  - `result JSONB`: Execution output or error DTO."""

new_t11_text = """- **Core Normalization & Fencing Columns (DAY5-CC-08, AUDIT3-02):**
  - `canonical_argument_hash VARCHAR(64) NOT NULL`: SHA-256 digest of RFC 8785 canonical bytes evaluated by OPA policy.
  - `effective_arguments JSONB NOT NULL`: Immutable schema-validated, normalized argument representation dispatched to tool. Guarantees that authorization (OPA Rego) and execution dispatch operate on identical, byte-invariant argument structures.
  - `logical_invocation_id VARCHAR(128) NOT NULL`: Stable logical tool invocation identity preserved across retries and turn rehydrations.
  - `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED'`: Permitted: `NOT_STARTED`, `PENDING`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`.
  - `fencing_token BIGINT NOT NULL DEFAULT 0`: Monotonic fencing token generation active during tool dispatch.
  - `result JSONB`: Execution output or error DTO.
- **Separation of Architectural Concerns (DAY5-CC-08):**
  - *Logical Invocation Identity (`public.tool_invocations`):* `logical_invocation_id` represents the stable semantic tool call within the agent DAG plan.
  - *Physical Execution Attempt (`public.task_attempts`):* `attempt_id UUID` (Table 7) tracks the physical worker process execution instance and heartbeat. A single logical tool invocation may span multiple physical attempts during recovery.
  - *External Correlation Ledger (`public.side_effect_records`):* `external_transaction_id` (Table 12) tracks the third-party external transaction reference, ensuring clean three-tier separation of concerns."""

if old_t11_text in text:
    text = text.replace(old_t11_text, new_t11_text)
    print("Updated Table 11 in Master Architecture")
else:
    print("WARNING: old_t11_text not found")

# 4. Update Section 5.12.2 Disaster Recovery & Audit Loss Boundary
old_sec512 = """  3. *Post-Disaster Daemon Recovery (DAY5-CC-09):* When a replacement host is provisioned, the audit collector daemon executes full sequence rehydration from remote S3 Object Lock metadata:
     - It invokes `ListObjectsV2` across the S3 bucket and extracts the `[seq_start, seq_end]` sequence boundaries and `x-amz-checksum-sha256` from each object's user metadata.
     - It executes sequence-gap detection ($seq_{i+1}.\text{start} == seq_i.\text{end} + 1$) and duplicate-object detection across the entire historical range.
     - Merely taking the maximum sequence number is strictly prohibited. If an intermediate sequence gap is detected (indicating an unanchored micro-segment lost during host destruction), the daemon logs an audit gap alert and records the gap boundary before initializing sequence generation.
     - Only after contiguous sequence verification is completed does the daemon initialize the sequence counter at verified $\text{seq\_end} + 1$."""

new_sec512 = """  3. *Post-Disaster Daemon Recovery & Explicit Loss Boundary (DAY5-CC-09):* When a replacement host is provisioned, the audit collector daemon executes full sequence rehydration from remote S3 Object Lock metadata:
     - It invokes `ListObjectsV2` across the S3 bucket and extracts the `[seq_start, seq_end]` sequence boundaries and `x-amz-checksum-sha256` from each object's user metadata.
     - It executes sequence-gap detection ($seq_{i+1}.\text{start} == seq_i.\text{end} + 1$) and duplicate-object detection across the entire historical range.
     - *Explicit Audit Loss Boundary Declaration:* If the highest finalized remote S3 segment ends at sequence $N$, and the local host NVMe volume was destroyed, $N$ is established as the highest recoverable anchored sequence. The system **CANNOT** prove no events were generated after $N$ prior to host crash. Therefore, the daemon:
       a) Emits an immutable tombstone record `AUDIT_UNRECOVERABLE_INTERVAL_DECLARED(loss_window_start_seq=N+1, declared_at=CLOCK_TIMESTAMP())` anchored to S3.
       b) Never silently reuses sequence numbers; new sequences resume strictly at $N+1$ (or after the recorded loss window).
       c) Requires an explicit, cryptographically signed recovery decision by the platform security officer before resuming normal audit generation.
       d) Distinguishes verified historical continuity from an acknowledged, auditable gap in all verification reports.
     - *Cryptographic Chain Authenticity Binding:* Remote S3 metadata alone does not constitute proof of authenticity. True regulatory non-repudiation ties together:
       1. AWS S3 Object Lock (Compliance Mode) preserving raw segment files.
       2. Exact SHA-256 payload checksum in S3 metadata (`x-amz-checksum-sha256`).
       3. Internal event Merkle tree root $R_{batch}$ recalculating from all events in the segment.
       4. Sequential hash link binding `prev_batch_hash` to the preceding batch.
       5. External RFC 3161 Timestamp Authority (TSA) signed token bundle verifiable against trusted public roots.
     - Only after contiguous sequence verification and loss-boundary logging are completed does the daemon initialize the sequence counter at verified $N+1$."""

if old_sec512 in text:
    text = text.replace(old_sec512, new_sec512)
    print("Updated Section 5.12.2 Disaster Recovery & Audit Loss Boundary")
else:
    print("WARNING: old_sec512 not found")

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(text)
print("Finished updating AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md")

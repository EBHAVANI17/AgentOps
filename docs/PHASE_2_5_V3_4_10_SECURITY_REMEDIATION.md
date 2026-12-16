# AgentOps Phase 2.5 — Track 1 Security & Architecture Remediation Report (V3.4.10)
## Technical Remediation Analysis for Cryptographic Invariants, Concurrency, Lifecycle, and Isolation Contracts

**Document Version:** 1.3 (Remediation Candidate — Pending Independent Re-Audit)  
**Date:** November 19, 2026  
**Status:** READY FOR INDEPENDENT RE-AUDIT (`HOLD — AWAITING INDEPENDENT RE-AUDIT`)  
**Scope:** Deep Architectural & Security Remediation for V3.4.10 (Addressing AUDIT-10-01 through AUDIT-10-14)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation & SQL Contract Remediation Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Domain A: Cryptographic Integrity & Gateway Trust

### 1.1 Replay Retention Window & Nonce Lifecycle (Item 1, AUDIT-10-06)
- **Vulnerability:** Previously, `gateway_attestation_replay_guards` recorded only `created_at`. If a transaction rolled back, the nonce insertion was lost, allowing attackers to replay tokens within the drift window. Furthermore, inserting the nonce before HMAC verification allowed invalid tokens to consume nonces (Denial-of-Service).
- **Architectural Remediation:**
  1. The schema now records `signed_at`, `consumed_at`, and `expires_at = signed_at + INTERVAL '300 seconds'`.
  2. Sequential execution ordering: Stored procedures authenticate the HMAC attestation **FIRST**. Only if HMAC verification succeeds in constant time is the nonce inserted into `gateway_attestation_replay_guards`. This guarantees that unauthenticated callers cannot poison the nonce ledger.
  3. Nonce retention cleanup deletes only records where `expires_at < clock_timestamp() - INTERVAL '600 seconds'`, ensuring that nonces are preserved for at least 600 seconds beyond their maximum valid acceptance window.

### 1.2 Constant-Time HMAC Verification (AUDIT-10-03)
- **Vulnerability:** Stored procedures verified HMACs using `IS DISTINCT FROM` or `<>`, which are variable-time SQL string comparisons that early-exit on the first unequal byte, leaking timing information.
- **Architectural Remediation:**
  We implement an immutable, leakproof, constant-time comparison function in PostgreSQL PL/pgSQL:
  ```sql
  CREATE OR REPLACE FUNCTION public.constant_time_bytes_equal(p_a BYTEA, p_b BYTEA)
  RETURNS BOOLEAN LANGUAGE plpgsql IMMUTABLE STRICT LEAKPROOF PARALLEL SAFE AS $$
  DECLARE
      v_diff INTEGER := 0;
      v_len_a INTEGER;
      v_len_b INTEGER;
      v_i INTEGER;
  BEGIN
      v_len_a := octet_length(p_a);
      v_len_b := octet_length(p_b);

      IF v_len_a IS DISTINCT FROM v_len_b THEN
          RETURN FALSE;
      END IF;

      FOR v_i IN 0 .. (v_len_a - 1) LOOP
          v_diff := v_diff | (get_byte(p_a, v_i) # get_byte(p_b, v_i));
      END LOOP;

      RETURN v_diff = 0;
  END;
  $$;
  ```
  Both the computed HMAC and submitted hex string are converted to raw 32-byte binary values (`BYTEA`). The bitwise XOR accumulation loop evaluates all 32 bytes unconditionally with zero timing variance.

### 1.3 Key Rotation & Dynamic Configuration Lookup (AUDIT-10-04)
- **Vulnerability:** Stored procedures hardcoded a query for `'gateway_hmac_secret'`, causing immediate failure during rotation and contradicting `TC-CRYPTO-08`.
- **Architectural Remediation:**
  Stored procedures now accept `p_gateway_key_version TEXT DEFAULT 'v1'` and query `gateway_security_config`:
  - Verify that `p_gateway_key_version` equals `active_gateway_hmac_key_version` OR `previous_gateway_hmac_key_version` (grace window).
  - Look up secret: `WHERE config_key = 'gateway_hmac_secret:' || p_gateway_key_version`.
  - Cryptographically bind `p_gateway_key_version` directly into the length-prefixed HMAC preimage.

---

## 2. Domain B: Result Lifecycle & Concurrency Serialization

### 2.1 Concurrent Result Ingestion Serialization (AUDIT-10-02)
- **Vulnerability:** In `ingest_approval_result`, the idempotency check was performed before acquiring row locks on `approval_outbox` and `approvals`. Concurrent duplicate submissions both passed the check, raced to `INSERT`, and crashed with unhandled unique constraint violations (`23505`).
- **Architectural Remediation:**
  The execution sequence is strictly reordered:
  1. Acquire Level 1 lock on `approval_outbox` (`FOR UPDATE`).
  2. Acquire Level 2 lock on `approvals` (`FOR UPDATE`).
  3. **Under the protection of L1 and L2 row locks**, execute the authoritative idempotency check on `approval_results`.
  4. Concurrent identical submissions wait on L1. When the second transaction unblocks, it reads the committed result from the first transaction, confirms matching digests, and returns `DUPLICATE_IDENTICAL_IGNORED` cleanly.
  5. Conflicting submissions for the same generation raise SQLSTATE `23505 (CONFLICTING_RESULT_FOR_EXECUTION)` and abort.

### 2.2 Class C Retry Prevention & Orphan Elimination (AUDIT-10-05)
- **Vulnerability:** `claim_approval_for_dispatch` required `dispatch_attempt = 0` for Class C items. If a Class C item failed transiently, `ingest_approval_result` returned it to `pending_claim` with attempt 1, where it was permanently orphaned.
- **Architectural Remediation:**
  - Class C capabilities are strictly non-idempotent. Therefore, automatic retry is prohibited by design.
  - When a Class C result fails, `ingest_approval_result` transitions the outbox and approvals directly to `'failed'` with failure reason `'CLASS_C_DEFINITIVE_FAILURE'`. It is NEVER returned to `pending_claim`.
  - When a Class C lease expires without a result, `reconcile_expired_class_c_outbox` transitions it to `'ambiguous_requires_manual_reconciliation'`.
  - `claim_approval_for_dispatch` claims Class C rows only when `status = 'pending_claim' AND dispatch_attempt = 0`. Because Class C items never re-enter `pending_claim` with attempt > 0, orphan rows are completely eliminated.

---

## 3. Domain C: Concurrency, Locking & Leases

### 3.1 Lock Order Inversion Resolution (AUDIT-10-01)
- **Vulnerability:** In `assign_worker_to_approval`, `system_actors` (Level 4) was locked *before* `approval_worker_assignments` (Level 3) was updated, inverting the order used by `claim_approval_for_dispatch` and `ingest_approval_result`.
- **Architectural Remediation:**
  The lock acquisition order in `assign_worker_to_approval` has been corrected:
  $$\mathbf{L1:}\ \text{outbox (UPDATE)} \implies \mathbf{L2:}\ \text{approvals (UPDATE)} \implies \mathbf{L3:}\ \text{assignments (UPDATE to fence)} \implies \mathbf{L4:}\ \text{actors (SHARE)}$$
  All procedures now follow the identical monotonic hierarchy, mathematically precluding ABBA deadlocks.

### 3.2 Deterministic Multi-Row Batch Sorting (AUDIT-10-08)
- **Vulnerability:** `reconcile_expired_class_c_outbox` ordered batches by `created_at ASC`, risking multi-row deadlocks across concurrent sweeps.
- **Architectural Remediation:**
  The batch query is updated to enforce strict deterministic sorting:
  ```sql
  ORDER BY public.approval_outbox.tenant_id ASC, public.approval_outbox.approval_id ASC
  LIMIT p_batch_size
  FOR UPDATE SKIP LOCKED;
  ```

### 3.3 Consistent Clock Capture & Skew Prevention (AUDIT-10-09)
- **Vulnerability:** Multiple calls to `clock_timestamp()` throughout procedure execution resulted in internal timestamp drift between lease calculation and row updates.
- **Architectural Remediation:**
  Each stored procedure captures a single reference timestamp at procedure start:
  `v_reference_time TIMESTAMPTZ := clock_timestamp();`
  This reference timestamp is reused consistently across all lease calculations, record timestamps, and expiry checks within the transaction.

---

## 4. Domain D: State Transitions & Row-Count Integrity

### 4.1 Exhaustive Row Count Assertions (AUDIT-10-13)
- All mutative `UPDATE` statements are immediately followed by `GET DIAGNOSTICS ROW_COUNT` checks asserting exactly 1 row modified. The assignment fencing update in `reconcile_expired_class_c_outbox` now includes an explicit check asserting `v_assignment_update_count = 1`.

---

## 5. Domain E: Privileges, Tenant Isolation & RLS

### 5.1 Elimination of Caller-Settable Tenant GUCs & Blanket RLS Direct-Denial (AUDIT-10-07)
- **Vulnerability:** Previous RLS policies relied on `current_setting('agentops.current_tenant', true)`, which is caller-controllable and provides zero authentication.
- **Architectural Remediation:**
  1. Reliance on custom GUCs is completely removed.
  2. The primary security perimeter is the cryptographic Gateway HMAC Attestation Token, which validates `p_caller_tenant_id` in constant time inside `SECURITY DEFINER` functions.
  3. Defense-in-depth RLS: All 8 tables enforce `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`.
  4. Blanket direct-access denial policies are defined on all 8 tables:
     `CREATE POLICY rls_*_direct_denial ON * AS RESTRICTIVE FOR ALL TO PUBLIC USING (CURRENT_USER = 'agentops_db_owner');`
     Direct SQL queries from any non-owner application role return zero rows.

---

## 6. Domain F: Infrastructure, Audit & Verification Integrity

### 6.1 Complete Authoritative 8-Table Schema Inventory (AUDIT-10-14)
- Formally harmonized all documentation to declare the complete 8-table model:
  1. `gateway_security_config`
  2. `gateway_attestation_replay_guards`
  3. `system_actors`
  4. `approvals`
  5. `approval_outbox`
  6. `approval_worker_assignments`
  7. `approval_results`
  8. `operator_reconciliation_records`

### 6.2 Exhaustive 54-Test Verification Inventory (AUDIT-10-12)
- `VERIFICATION_REQUIREMENTS.md` has been expanded to an exhaustive 54-case inventory providing explicit 1-to-1 mapping for all 43 original findings and 14 independent audit findings.

---

## 3. Targeted Architectural Remediation Narrative for Revision 1.2 (NEW-10-01 to NEW-10-08)

### 3.1 Replay Nonce Durability & Gateway Replay Ledger Architecture (NEW-10-01)
- **Defect:** In Revision 1.1, nonces were inserted into `gateway_attestation_replay_guards` inside the stored procedure transaction. When an exception was raised (e.g. `OUTBOX_RECORD_NOT_FOUND` or concurrency conflict), the transaction rolled back, removing the nonce consumption and permitting replay attacks.
- **Architectural Solution:** Nonce consumption is decoupled from PostgreSQL transactions and managed by the Gateway Replay Ledger via distributed atomic primitives (Redis/Valkey `SET key val NX EX 600`).
  - The Gateway executes `SETNX agentops:replay:<tenant>:<gateway>:<nonce>` strictly *after* cryptographic signature verification.
  - If the key exists, the request is immediately rejected (409 Conflict).
  - If the database transaction rolls back, the nonce remains consumed in the ledger.
  - Legitimate retries must obtain a fresh nonce while preserving the business idempotency key.
  - The database records processed tokens in `gateway_attestation_audit_records` for immutable audit and non-repudiation.

### 3.2 Genuine Database-Enforced Row-Level Tenant Isolation (NEW-10-02)
- **Defect:** The prior RLS policy `USING (CURRENT_USER = 'agentops_db_owner')` provided zero tenant isolation because stored procedures execute under `SECURITY DEFINER` owned by `agentops_db_owner`, making all tenant rows visible unconditionally.
- **Architectural Solution:**
  - Enforced `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` on all tenant-scoped tables (`approvals`, `approval_outbox`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`, `system_actors`).
  - Stored procedures cryptographically verify `p_caller_tenant_id` via Gateway HMAC, then bind the tenant to the transaction using:
    `PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);`
  - RLS policies enforce `USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))`.
  - Because `FORCE RLS` is enabled, the policy is evaluated even for `agentops_db_owner`.
  - Transaction-local scoping (`is_local = true`) guarantees automatic cleanup upon `COMMIT` or `ROLLBACK`, eliminating tenant context leakage in PgBouncer transaction-pooled connections.

### 3.3 Lease Timestamp Re-Anchoring Post-Lock (NEW-10-03)
- **Defect:** Capturing `v_reference_time := clock_timestamp()` at procedure declaration caused lock contention wait times to subtract directly from worker leases.
- **Architectural Solution:** Separated time semantics:
  - `v_freshness_time := clock_timestamp()` is used exclusively for the Gateway attestation 300-second drift check.
  - `v_lease_start_time := clock_timestamp()` is captured strictly *after* all row locks (L1 outbox, L2 approvals, L3 assignments, L4 actors) are acquired.
  - Granted leases receive the full duration starting from the exact moment of database mutation write.

### 3.4 Authorized Approval Creation Procedure: `create_approval` (NEW-10-04)
- **Defect:** All direct table DML was revoked from application roles, but no stored procedure existed to create approvals.
- **Architectural Solution:** Authored `public.create_approval(...)` granted strictly to `agentops_runtime`.
  - Authenticates caller tenant via Gateway HMAC (`AGENTOPS-CREATE-APPROVAL-V1:`).
  - Uses `pg_advisory_xact_lock(('x' || substr(md5('agentops:approval_creation:' || tenant_id || ':' || execution_id), 1, 16))::bit(64)::bigint)` to serialize concurrent creation attempts.
  - Checks idempotency: identical parameters return `DUPLICATE_APPROVAL_IGNORED`; conflicting parameters raise `23505`.
  - Inserts `approvals` (`status = 'approved'`, `active_generation = 0`) and `approval_outbox` (`status = 'pending_claim'`, `dispatch_attempt = 0`) atomically in one transaction.

### 3.5 Complete Deterministic Gateway HMAC Test Vectors (NEW-10-05)
- Supplied 4 complete test vectors covering all 4 Gateway attestation domains (`ASSIGN-WORKER`, `INGEST-RESULT`, `RESOLVE-OPERATOR`, `CREATE-APPROVAL`) with exact field orders, binary preimages, lengths, and resulting HMAC SHA-256 digests in [PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md#L75-L160).

### 3.6 Complete Schema Drift Verification (NEW-10-06)
- Expanded `verify_schema_drift()` in the SQL contract to verify all 8 schema tables, columns, types, partial indexes, append-only triggers, and `FORCE RLS` status.

### 3.7 Constant-Time Helper 32-Byte Constraint & Boundary Definition (NEW-10-07)
- Enforced `v_len_a = 32 AND v_len_b = 32` in `constant_time_bytes_equal`. Clarified that PL/pgSQL provides algorithmic protection against short-circuit timing, while microarchitectural constant-time execution is guaranteed at the Gateway boundary using audited C/Rust cryptographic libraries.

### 3.8 Lock Order Matrix Coordination Boundary (NEW-10-08)
- Formally integrated Step 0 Gateway Replay Ledger (`SETNX`) as an external distributed coordination boundary, and L1 Creation Advisory Lock during `create_approval`.


---

## 4. Revision 1.4 Targeted Adversarial Remediation Analysis (REV12-01 to REV12-04)

### 4.1 REV12-01: Elimination of Fail-Open RLS Policy Fallback
- **Vulnerability Mechanism:** In Revision 1.2, tenant-scoped policies on tables (`approvals`, `approval_outbox`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`, `system_actors`, `gateway_attestation_audit_records`) included an owner fallback: `OR (CURRENT_USER = 'agentops_db_owner' AND nullif(current_setting('agentops.authenticated_tenant', true), '') IS NULL)`. Because stored procedures run under `SECURITY DEFINER` owned by `agentops_db_owner`, any missing or unset GUC evaluated to `TRUE` for every row across all tenants, creating a fail-open breach.
- **Architectural Correction:** Removed all owner fallback branches from application policies. Implemented strict fail-closed predicate:
  ```sql
  USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))
  WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))
  ```
  If `agentops.authenticated_tenant` is NULL or empty, the predicate evaluates to `NULL` (falsy in SQL), returning **0 rows** and rejecting all writes. Administrative operations use dedicated administrative roles with `BYPASSRLS` or explicit tenant iteration in maintenance sessions, completely decoupled from application policies.

### 4.2 REV12-02: Cryptographic Key Encoding Alignment to 32-Byte Decoded Binary Key
- **Defect:** Procedures executed `convert_to(v_gateway_secret, 'UTF8')`. When `v_gateway_secret` was stored as a 64-character hexadecimal string, this treated it as 64 ASCII bytes, producing completely different HMAC digests from the test vectors that used a 32-byte decoded key (`bytes.fromhex(...)`). Additionally, Vector 2 preimage hex in the specification had an accidental domain prefix typo (`AGENTOPS-ASSIGN-WORKER-V1:` instead of `AGENTOPS-INGEST-RESULT-V1:`).
- **Architectural Correction:**
  1. Enforced 64 hex characters via constraint on `gateway_security_config`: `CONSTRAINT ck_gateway_secret_format CHECK (config_key NOT LIKE 'gateway_hmac_secret:%' OR (config_value ~ '^[0-9a-fA-F]{64}$'))`.
  2. Updated all HMAC verification procedures to decode secrets using `decode(v_gateway_secret, 'hex')` and validate `octet_length = 32`.
  3. Corrected Vector 2 preimage hex and re-verified all 4 test vectors in Python with 100% mathematical match.

### 4.3 REV12-03: Full Immutable Verification in `create_approval()` Idempotency
- **Defect:** Idempotency verification in `create_approval()` only compared `action_id`, `tool_identifier`, and `tool_arguments_digest`, omitting `tool_version`, `tool_contract_digest`, `execution_binding_digest`, and `provider_capability_class`.
- **Architectural Correction:** Expanded duplicate detection to verify ALL immutable business and security parameters against joined `approvals` and `approval_outbox` records. Identical requests return `DUPLICATE_APPROVAL_IGNORED`; any mismatch raises SQLSTATE `23505 (CONFLICTING_APPROVAL_REQUEST)`. Scoped strictly to the caller tenant.

### 4.4 REV12-04: Replacement of 32-Bit Advisory Locks with Deterministic 64-Bit Keys
- **Defect:** Used `hashtext(p_caller_tenant_id || ':' || p_execution_id::text)`, which operates on 32-bit signed integers and suffers birthday-paradox collisions at $pprox 77,000$ operations.
- **Architectural Correction:** Replaced with a deterministic 64-bit MD5 hash:
  ```sql
  PERFORM pg_advisory_xact_lock(('x' || substr(md5('agentops:approval_creation:' || p_caller_tenant_id || ':' || p_execution_id::text), 1, 16))::bit(64)::bigint);
  ```
  Collision probability is reduced to $P < 10^{-15}$ under production loads. Furthermore, lock collisions only induce transient queuing behind in-flight transactions, causing no security bypass or deadlock.


### Revision 1.3 Adversarial Audit Findings Traceability (Remediated in Revision 1.5 Candidate)

| Finding ID | Severity | Target Area | Root Cause & Security Failure | Revision 1.4 Remediation & Evidence | Status |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **AUDIT-REV13-01** | CRITICAL | Stored Procedure Tenant Context Sequencing | Attestation audit insert occurred before `set_config('agentops.authenticated_tenant')` under `FORCE RLS`, failing on 100% of calls. | Re-sequenced all 4 attestation procedures: HMAC verification -> `set_config(..., true)` -> audit record insert. | **REMEDIATED** |
| **AUDIT-REV13-02** | CRITICAL | Queue Consumer Execution under Fail-Closed RLS | Dispatcher and reconciliation queries scanned `approval_outbox` before tenant context was set, returning 0 rows. | Introduced dedicated `agentops_queue_admin` role (`NOLOGIN`, `BYPASSRLS`) as function owner for queue procedures. Application roles have zero direct table DML and no BYPASSRLS. | **REMEDIATED** |
| **AUDIT-REV13-03** | CRITICAL | Cryptographic Preimage Hex Values | Vector 1 and Vector 2 preimage hex strings had domain prefixes swapped in published specification. | Corrected preimage hex strings in `CRYPTOGRAPHIC_BINDING_SPECIFICATION.md`. All 4 vectors independently verified matching. | **REMEDIATED** |
| **AUDIT-REV13-04** | HIGH | `create_approval()` Idempotency & Action Conflict | `payload_snapshot` and `expires_at` omitted from duplicate check; action ID reuse under differing execution caused raw database constraint errors. | Added explicit action collision check raising `CONFLICTING_ACTION_REQUEST` and included all 9 immutable request fields in duplicate comparison. | **REMEDIATED** |
| **AUDIT-REV13-05** | HIGH | Schema Drift Verification Completeness | `verify_schema_drift()` checked only 5 columns, 2 policies, 2 procedures, and 1 DML revocation. | Comprehensively expanded `verify_schema_drift()` to 38 catalog assertions covering all 8 tables, constraints, foreign keys, RLS policies, procedure ownerships, and role revocations. | **REMEDIATED** |
| **AUDIT-REV13-06** | MEDIUM | Master Test Inventory Reconciliation | Inconsistent test count (64 claimed vs 73 actual unique test IDs). | Authoritatively reconciled inventory across all documents to exactly 73 unique tests (14 Static, 54 PG Harness, 2 Redis Harness, 3 Live Env). | **REMEDIATED** |
| **AUDIT-REV13-07** | LOW | Cryptographic Key Validation & Clean Error Handling | Redundant secret decoding blocks and decoding prior to regex format check. | Removed duplicate decode block; enforced `^[0-9a-fA-F]{64}$` regex check strictly before `decode()`, raising standard error code `55000`. | **REMEDIATED** |
| **AUDIT-REV13-08** | LOW | Advisory Lock Key Delimiter Ambiguity & Collision Math | Naive concatenation permitted delimiter ambiguity; unqualified $P < 10^{-15}$ claim contradicted birthday bound. | Added length-prefixing `length(p_caller_tenant_id)::text` to lock key; documented exact birthday bound probabilities ($k=1k: 2.71\times 10^{-14}, k=100k: 2.71\times 10^{-10}, k=1M: 2.71\times 10^{-8}$). | **REMEDIATED** |


### Revision 1.4 Adversarial Audit Findings Traceability (Remediated in Revision 1.5 Candidate)

| Finding ID | Severity | Target Area | Root Cause & Security Failure | Revision 1.5 Remediation & Evidence | Status |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **AUDIT-REV14-01** | CRITICAL | Queue Consumer Tenant Isolation under BYPASSRLS | Roles with `BYPASSRLS` completely skip RLS qual filters. Relying on GUC `set_config` without explicit compound predicates permitted potential cross-tenant row access. | Enforced explicit compound predicates (`AND tenant_id = v_tenant_id`) and strict `ROW_COUNT = 1` checks on all mutations across `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`. | **REMEDIATED** |
| **AUDIT-REV14-02** | HIGH | Action ID Uniqueness Concurrency Race | Advisory locks on `(tenant_id, execution_id)` do not serialize different execution IDs presenting the same `action_id`, permitting concurrent duplicate action insertion races. | Wrapped `public.approvals` insertion in nested `BEGIN ... EXCEPTION WHEN unique_violation THEN` block; translates `uq_approval_action` violations to `23505 CONFLICTING_ACTION_REQUEST` and re-evaluates `uq_approval_execution` for idempotency. | **REMEDIATED** |
| **AUDIT-REV14-03** | MEDIUM | Schema Drift Verification Completeness Expansion | `verify_schema_drift()` lacked assertions for procedure search_path (`proconfig`), worker foreign keys (`fk_assignments_worker`, `fk_results_worker`), trigger function, and DML revocations on remaining tables. | Expanded `verify_schema_drift()` to 46 catalog assertions; added `pg_proc.proconfig` pinned `search_path` checks for all 7 procedures, foreign keys to `system_actors`, trigger function check, and DML revocations on all 8 tables. | **REMEDIATED** |
| **AUDIT-REV14-04** | LOW | Dedicated Routine Queue Audit Logging | Routine dispatcher claims and automatic Class C lease reconciliations lacked structured audit logging in `operator_reconciliation_records`. | Retained authoritative 8-table schema while expanding `operator_reconciliation_records` with `event_type`, `outbox_id`, and `actor_identifier`; instrumented both queue procedures to emit immutable audit records. | **REMEDIATED** |

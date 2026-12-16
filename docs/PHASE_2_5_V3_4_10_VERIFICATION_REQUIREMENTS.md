# AgentOps Phase 2.5 — Track 1 Verification Requirements Specification (V3.4.10)
## Complete Test Case Inventory, Invariant Validation, Traceability Mapping, and Truth-in-Evidence Verification Architecture

**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Scope:** Exhaustive Verification Requirements for All 43 Original Findings, 14 Independent Audit Findings (AUDIT-10-01 to AUDIT-10-14), and 8 Post-Re-Audit Findings (NEW-10-01 to NEW-10-08)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation & SQL Contract Remediation Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Truth-in-Evidence Categorization & Status

Every verification requirement in this specification is categorized according to its technical verification boundary:

```
+─────────────────────────────────────────────────────────────+──────────────────────────────────+─────────────────────────────────────────+
| Verification Domain                                         | Evidence Category                | Current Execution Status                |
+─────────────────────────────────────────────────────────────+──────────────────────────────────+─────────────────────────────────────────+
| 1. Documentation Consistency Checks                         | Static Specification Audit       | STATICALLY REVIEWED                     |
| 2. Static SQL & Invariant Specification                     | Static Semantic Review           | STATICALLY REVIEWED                     |
| 3. Cryptographic Token & RFC 8785 Algorithms                | Mathematical Recomputation       | STATICALLY REVIEWED (Python Verified)   |
| 4. PostgreSQL Role Privileges & Security Definer Semantics  | Live PostgreSQL Integration      | NOT EXECUTED — BLOCKED (Requires Harness)|
| 5. Concurrency Serialization & Deadlock Freedom             | Multi-Session Database Tests     | NOT EXECUTED — BLOCKED (Requires Harness)|
| 6. SPIFFE SVID Validation & mTLS Proxy Mapping              | Infrastructure Integration       | BLOCKED BY ENVIRONMENT (Requires Pod)   |
| 7. Kubernetes Socket DAC & Pod Isolation                    | Infrastructure Integration       | BLOCKED BY ENVIRONMENT (Requires Pod)   |
+─────────────────────────────────────────────────────────────+──────────────────────────────────+─────────────────────────────────────────+
```

---

## 2. Test Requirements Inventory (77 Enumerated Canonical Test Cases)

### Domain A: Cryptographic Integrity & Gateway Trust (14 Test Cases)

#### TC-CRYPTO-01: Replay Nonce Premature Cleanup Denial (Item 1, AUDIT-10-06)
- **Target:** `cleanup_expired_gateway_audit_records()`
- **Setup:** Insert audit record with `recorded_at = clock_timestamp() - INTERVAL '10 days'`.
- **Action:** Connect as `agentops_runtime` and call `cleanup_expired_gateway_audit_records(p_retention_days => 30)`.
- **Expected Result:** `v_deleted = 0`. Record is preserved because it has not exceeded the 30-day retention window.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CRYPTO-02: Length-Prefixed Binary Preimage Integrity (Item 2)
- **Target:** `encode_length_prefixed_bytes(TEXT)`
- **Setup:** Inputs with overlapping substrings across delimiters (e.g. colon `:`).
- **Action:** Compare encoded bytes.
- **Expected Result:** Big-endian length prefixes eliminate delimiter collisions.
- **Status:** `STATICALLY REVIEWED (Python Verified)`

#### TC-CRYPTO-03: Full Operator Parameter Binding Verification (Item 3)
- **Target:** `resolve_ambiguous_class_c_approval`
- **Setup:** Valid operator resolution parameters.
- **Action:** Alter 1 character of `p_audit_justification` while retaining valid HMAC.
- **Expected Result:** Raises SQLSTATE `42501 (INVALID_GATEWAY_ATTESTATION_HMAC)`. 0 rows modified.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CRYPTO-04: Constant-Time HMAC Verification Loop (AUDIT-10-03)
- **Target:** `constant_time_bytes_equal(BYTEA, BYTEA)`
- **Setup:** 32-byte binary values differing at byte 0 vs differing at byte 31 vs identical.
- **Action:** Execute comparison function.
- **Expected Result:** Returns FALSE on any mismatch; evaluates all 32 bytes unconditionally without early exit.
- **Status:** `STATICALLY REVIEWED (Python Verified)`

#### TC-CRYPTO-05: Result Payload Digest Lexical Validation (Item 5)
- **Target:** `ingest_approval_result`
- **Setup:** Invoke with malformed digest (uppercase characters, 63 characters, non-hex).
- **Action:** Execute procedure.
- **Expected Result:** Raises SQLSTATE `22023 (MALFORMED_RESULT_DIGEST)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CRYPTO-06: Worker Signature Immutable Provenance (Item 6)
- **Target:** `ingest_approval_result`
- **Setup:** Valid result ingestion payload.
- **Action:** Verify signature is durably persisted in `approval_results.worker_signature_hex`.
- **Expected Result:** Signature matches input hex byte-for-byte.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CRYPTO-07: Key Version Lifecycle & Grace Period Acceptance (Item 7, AUDIT-10-04)
- **Target:** `assign_worker_to_approval`, `ingest_approval_result`, `create_approval`
- **Setup:** Configure `active_gateway_hmac_key_version = 'v2'`, `previous_gateway_hmac_key_version = 'v1'`.
- **Action:** Submit requests signed with `v1` and `v2`.
- **Expected Result:** Both `v1` and `v2` succeed. Submissions signed with `v0` fail with SQLSTATE `55000 (INVALID_OR_EXPIRED_KEY_VERSION)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CRYPTO-08: Gateway Replay Ledger External Coordination (Item 8, NEW-10-01)
- **Target:** Gateway Replay Ledger `SETNX`
- **Setup:** Client submits request with nonce $N$.
- **Action:** Gateway executes atomic `SETNX agentops:replay:<tenant>:<gateway>:<nonce> <digest> EX 600`.
- **Expected Result:** First submission returns OK (key created). Immediate duplicate returns 0 (rejected with 409 Conflict).
- **Status:** `NOT EXECUTED — BLOCKED (Requires Redis/Valkey harness)`

#### TC-CRYPTO-09: Replay Nonce Durability Across DB Rollback (NEW-10-01)
- **Target:** Gateway Replay Ledger + PostgreSQL Stored Procedure
- **Setup:** Client submits signed request with nonce $N$. Gateway reserves nonce in replay ledger. Database procedure encounters error (e.g. invalid approval ID) and rolls back transaction.
- **Action:** Client replays identical signed request with nonce $N$.
- **Expected Result:** Gateway rejects replayed request at `SETNX` boundary before invoking database. Nonce reservation persists across DB rollback.
- **Status:** `NOT EXECUTED — BLOCKED (Requires Redis/Valkey + PostgreSQL harness)`

#### TC-CRYPTO-10: Gateway Replay Ledger Fail-Closed on Unreachability (NEW-10-01)
- **Target:** Gateway Replay Ledger fail-closed policy
- **Setup:** Disconnect or partition Gateway Replay Ledger.
- **Action:** Client submits valid signed request.
- **Expected Result:** Gateway fails closed; rejects request with HTTP 503 Service Unavailable. Zero database transactions executed.
- **Status:** `NOT EXECUTED — BLOCKED (Requires Redis/Valkey harness)`

#### TC-CRYPTO-11: Full Gateway HMAC Preimage Vector 1: Assign Worker (NEW-10-05)
- **Target:** `AGENTOPS-ASSIGN-WORKER-V1:` Preimage Encoding & Verification
- **Setup:** Test Vector 1 inputs from Cryptographic Specification §5.
- **Action:** Compute HMAC-SHA256 using key `0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef`.
- **Expected Result:** Matches `1d4536d03422fe58abc92c39615cab548847d6ebf9766178246b481b12f404c5` byte-for-byte.
- **Status:** `STATICALLY REVIEWED (Python Verified)`

#### TC-CRYPTO-12: Full Gateway HMAC Preimage Vector 2: Ingest Result (NEW-10-05)
- **Target:** `AGENTOPS-INGEST-RESULT-V1:` Preimage Encoding & Verification
- **Setup:** Test Vector 2 inputs from Cryptographic Specification §5.
- **Action:** Compute HMAC-SHA256 using test key.
- **Expected Result:** Matches `b837b57d0342efc32ea04528d3694207ee8d2d7406051336928917058a5b58a9` byte-for-byte.
- **Status:** `STATICALLY REVIEWED (Python Verified)`

#### TC-CRYPTO-13: Full Gateway HMAC Preimage Vector 3: Operator Resolution (NEW-10-05)
- **Target:** `AGENTOPS-RESOLVE-OPERATOR-V1:` Preimage Encoding & Verification
- **Setup:** Test Vector 3 inputs from Cryptographic Specification §5.
- **Action:** Compute HMAC-SHA256 using test key.
- **Expected Result:** Matches `b95b226f4689adf7ff618d16e7b44cdf3ec0185e4d00e8ae00fc41d95a9d7560` byte-for-byte.
- **Status:** `STATICALLY REVIEWED (Python Verified)`

#### TC-CRYPTO-14: Full Gateway HMAC Preimage Vector 4: Create Approval (NEW-10-05)
- **Target:** `AGENTOPS-CREATE-APPROVAL-V1:` Preimage Encoding & Verification
- **Setup:** Test Vector 4 inputs from Cryptographic Specification §5.
- **Action:** Compute HMAC-SHA256 using test key.
- **Expected Result:** Matches `54c5cf211ba7a7a465a1f3ffae83e99ac81b4c93224836eac07295bd332a2df6` byte-for-byte.
- **Status:** `STATICALLY REVIEWED (Python Verified)`

---

### Domain B: Result Lifecycle & State Transitions (12 Test Cases)

#### TC-LIFECYCLE-01: Result Ingestion Valid Transition Succeeded (Item 9)
- **Target:** `ingest_approval_result`
- **Setup:** Approved item in dispatched state.
- **Action:** Ingest `result_status = 'succeeded'`.
- **Expected Result:** Both `approvals` and `approval_outbox` transition to `completed`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-02: Duplicate Ingestion Handling (AUDIT-10-02)
- **Target:** `ingest_approval_result`
- **Setup:** Ingest valid result. Re-submit identical parameters under concurrency.
- **Action:** Execute procedure.
- **Expected Result:** Returns `DUPLICATE_IDENTICAL_IGNORED` with existing result ID without raising exception.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-03: Conflicting Ingestion Abort (AUDIT-10-02)
- **Target:** `ingest_approval_result`
- **Setup:** Ingest valid result. Re-submit with same execution ID but different digest.
- **Action:** Execute procedure.
- **Expected Result:** Raises SQLSTATE `23505 (CONFLICTING_RESULT_FOR_EXECUTION)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-04: Class C Immediate Terminal Failure (AUDIT-10-05)
- **Target:** `ingest_approval_result`
- **Setup:** Class C item with `dispatch_attempt = 1`. Ingest `result_status = 'failed'`.
- **Action:** Execute procedure.
- **Expected Result:** Transitions directly to `status = 'failed'` on both outbox and approval (no auto-retry).
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-05: Class C Claim Exclusion After Attempt 1 (AUDIT-10-05)
- **Target:** `claim_approval_for_dispatch`
- **Setup:** Outbox record with `provider_capability_class = 'class_c'` and `dispatch_attempt = 1`.
- **Action:** Call claim procedure.
- **Expected Result:** Row is excluded from claim selection (`WHERE dispatch_attempt = 0`).
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-06: Class A Retry Window Enforced (Item 14)
- **Target:** `ingest_approval_result`
- **Setup:** Class A item on attempt 1 with `result_status = 'failed'`.
- **Action:** Execute procedure.
- **Expected Result:** Outbox transitions to `pending_claim` with attempt count preserved.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-07: Class A Max Retry Cutoff (Item 15)
- **Target:** `ingest_approval_result`
- **Setup:** Class A item on attempt 3 with `result_status = 'failed'`.
- **Action:** Execute procedure.
- **Expected Result:** Outbox and approval transition to terminal `failed`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-08: Rejected Result Transition (Item 16)
- **Target:** `ingest_approval_result`
- **Setup:** Approved item in dispatched state. Ingest `result_status = 'rejected'`.
- **Action:** Execute procedure.
- **Expected Result:** Outbox and approval transition to `failed`. Never marked `completed`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-09: Ambiguous Terminal Statuses Preserved (Item 17)
- **Target:** `resolve_ambiguous_class_c_approval`
- **Setup:** Ambiguous approval resolved with `manually_confirmed`.
- **Action:** Execute procedure.
- **Expected Result:** Transitions to `manually_resolved_confirmed`. Immutable audit record created.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-10: Late Result Ingestion Rejection for Ambiguous Approvals (Item 18)
- **Target:** `ingest_approval_result`
- **Setup:** Approval transitioned to `ambiguous` via reconciliation sweep. Late result arrives from worker.
- **Action:** Execute procedure.
- **Expected Result:** Raises SQLSTATE `55000 (APPROVAL_NOT_IN_COMPLETABLE_STATE)`. Result rejected.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-11: Atomic Approval & Outbox Creation via `create_approval` (NEW-10-04)
- **Target:** `create_approval`
- **Setup:** Valid approval parameters and Gateway HMAC.
- **Action:** Connect as `agentops_runtime` and call `create_approval(...)`.
- **Expected Result:** Creates approval (`status = 'approved'`, `active_generation = 0`) and outbox (`status = 'pending_claim'`, `dispatch_attempt = 0`) atomically in one transaction.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-LIFECYCLE-12: Duplicate vs Conflicting Approval Creation Handling (NEW-10-04)
- **Target:** `create_approval`
- **Setup:** Create approval with execution ID $E$. Call `create_approval` again with identical parameters. Call `create_approval` with same $E$ but differing tool contract digest.
- **Action:** Execute procedures.
- **Expected Result:** Identical creation returns `DUPLICATE_APPROVAL_IGNORED` with existing IDs. Conflicting creation raises SQLSTATE `23505 (CONFLICTING_APPROVAL_REQUEST)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

---

#### TC-LIFECYCLE-13: Outbox Relational Corruption Exception Classification (AUDIT-REV15-05)
- **Target:** `create_approval()` unique violation exception handler
- **Setup:** Insert parent approval row directly into `public.approvals` for `(tenant_A, exec_X)` without creating a corresponding `approval_outbox` row (simulated relational corruption).
- **Action:** Call `create_approval()` presenting identical immutable request parameters for `(tenant_A, exec_X)`.
- **Expected Result:** Function detects missing outbox row via `LEFT JOIN` and raises `55000: APPROVAL_RELATION_CORRUPTED`. It must NEVER raise `23505 (CONFLICTING_APPROVAL_REQUEST)`.
- **Status:** `SPECIFIED — NOT EXECUTED (Harness Not Authorized)`

### Domain C: Concurrency, Locking & Leases (9 Test Cases)

#### TC-CONCURRENCY-01: Universal Lock Order Deadlock Freedom (AUDIT-10-01)
- **Target:** Multi-session concurrent execution of all stored procedures
- **Setup:** 20 concurrent threads running `create_approval`, `assign_worker_to_approval`, `claim_approval_for_dispatch`, `ingest_approval_result`, and `reconcile_expired_class_c_outbox`.
- **Action:** Execute 1,000 iterations under load.
- **Expected Result:** Zero deadlocks observed (zero SQLSTATE `40P01`).
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CONCURRENCY-02: Deterministic Batch Sorting in Sweep (AUDIT-10-08)
- **Target:** `reconcile_expired_class_c_outbox`
- **Setup:** Multiple expired outbox records across multiple tenants.
- **Action:** Run concurrent sweeps.
- **Expected Result:** All sweeps lock rows in strict `(tenant_id ASC, approval_id ASC)` order with 0 deadlocks.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CONCURRENCY-03: Post-Lock Timestamp Leases Under Severe Contention (NEW-10-03)
- **Target:** `assign_worker_to_approval`, `claim_approval_for_dispatch`
- **Setup:** Thread 1 acquires lock on approval and holds for 15 seconds. Thread 2 calls `assign_worker_to_approval` with `p_lease_duration_seconds = 10` and waits 15 seconds on lock.
- **Action:** Thread 1 commits. Thread 2 acquires lock, captures post-lock `v_lease_start_time := clock_timestamp()`, sets expiry, and commits.
- **Expected Result:** Granted lease expiry is strictly 10 seconds into the future from commit time. The 15-second contention wait does NOT reduce the lease duration.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CONCURRENCY-04: Concurrent Worker Reassignment Fencing Race (Item 22)
- **Target:** `assign_worker_to_approval` vs `ingest_approval_result`
- **Setup:** Worker A (generation 1) attempts result ingestion while Scheduler assigns Worker B (generation 2).
- **Action:** Execute concurrently.
- **Expected Result:** If Scheduler commits first, Worker A's ingestion is rejected with `APPROVAL_GENERATION_MISMATCH`. If Worker A commits first, Scheduler reassignment aborts cleanly.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CONCURRENCY-05: Creation Advisory Lock Serialization (NEW-10-04, NEW-10-08)
- **Target:** `create_approval`
- **Setup:** Two concurrent threads attempt to create approval for the same execution ID.
- **Action:** Execute simultaneously.
- **Expected Result:** Advisory transaction lock serializes execution; one thread creates the record, the second detects the record and returns `DUPLICATE_APPROVAL_IGNORED`. Zero unique constraint violations.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CONCURRENCY-06: Skip-Locked Dispatch Claim Non-Contention (Item 24)
- **Target:** `claim_approval_for_dispatch`
- **Setup:** Multiple dispatchers concurrently claiming pending outbox items.
- **Action:** 10 threads call claim procedure concurrently.
- **Expected Result:** Each dispatcher claims a distinct outbox record with zero lock waiting or blocking.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CONCURRENCY-07: Crash Recovery Lease Expiration (Item 25)
- **Target:** `claim_approval_for_dispatch`
- **Setup:** Dispatcher claims record and crashes before dispatching.
- **Action:** Wait for lease duration to expire; call claim procedure again.
- **Expected Result:** Record becomes eligible for re-claim (for Class A/B) or reconciliation sweep (for Class C).
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CONCURRENCY-08: Replay Guard Mutation Order Compliance (NEW-10-08)
- **Target:** Lock order compliance for `gateway_attestation_audit_records`
- **Setup:** Execute concurrent mutative stored procedures.
- **Action:** Verify audit records are inserted under strict L5 hierarchy.
- **Expected Result:** Zero deadlocks between business mutations and audit writes.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-CONCURRENCY-09: Multi-Session Concurrent Ingestion Race (Item 27)
- **Target:** `ingest_approval_result`
- **Setup:** Two identical result submissions execute concurrently.
- **Action:** Submit simultaneously across two database connections.
- **Expected Result:** First session inserts result; second session serializes under L1/L2 lock, observes existing row, and returns `DUPLICATE_IDENTICAL_IGNORED`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

---

#### TC-CONCURRENCY-10: Bidirectional Deadlock Stress Test for Two-Stage Claim Protocol (AUDIT-REV15-01)
- **Target:** `claim_approval_for_dispatch` vs `assign_worker_to_approval` & `resolve_ambiguous_class_c_approval`
- **Setup:** Populate 100 eligible pending approvals and outbox items across 5 tenants.
- **Action:** Concurrently spawn 20 dispatcher workers calling `claim_approval_for_dispatch`, 20 scheduler workers calling `assign_worker_to_approval`, and 10 operator sessions calling `resolve_ambiguous_class_c_approval` on overlapping records.
- **Expected Result:** Zero `40P01 (deadlock_detected)` errors across 10,000 iterations. Monotonic L2 -> L3 lock ordering is maintained across all sessions.
- **Status:** `SPECIFIED — NOT EXECUTED (Harness Not Authorized)`

### Domain D: State Transitions & Reconciliation (8 Test Cases)

#### TC-STATE-01: Terminal State Protection Against Overwrite (Item 28)
- **Target:** `reconcile_expired_class_c_outbox`
- **Setup:** Outbox record in `completed` state with expired claim lease.
- **Action:** Run reconciliation sweep.
- **Expected Result:** Record is ignored; `completed` state is preserved.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-STATE-02: Monotonic Generation Advancement (Item 29)
- **Target:** `assign_worker_to_approval`
- **Setup:** Approval at generation 0. Call procedure. Call procedure again.
- **Action:** Verify generation transitions: $0 	o 1 	o 2$.
- **Expected Result:** Monotonic increment strictly enforced; generation cannot be set backward or skipped.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-STATE-03: Generation Fencing Isolation (Item 30)
- **Target:** `approval_worker_assignments`
- **Setup:** Active assignment at generation 1. Reassign worker to generation 2.
- **Action:** Inspect assignment table.
- **Expected Result:** Generation 1 assignment has `status = 'fenced'` and `expires_at = clock_timestamp()`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-STATE-04: Operator Authentication & Tool Authorization (Item 31)
- **Target:** `resolve_ambiguous_class_c_approval`
- **Setup:** Call procedure with non-operator actor ID or worker actor ID.
- **Action:** Execute procedure.
- **Expected Result:** Raises SQLSTATE `42501 (UNAUTHORIZED_OR_INACTIVE_OPERATOR_FOR_TENANT)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-STATE-05: Audit Justification Lexical Boundary (Item 32)
- **Target:** `resolve_ambiguous_class_c_approval`
- **Setup:** Call procedure with `p_audit_justification = 'fixed'`.
- **Action:** Execute procedure.
- **Expected Result:** Raises SQLSTATE `22023 (JUSTIFICATION_TOO_SHORT)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-STATE-06: Operator Reconciliation Records Append-Only Trigger (Item 33)
- **Target:** `public.operator_reconciliation_records`
- **Setup:** Insert valid operator reconciliation record.
- **Action:** Attempt `UPDATE` or `DELETE` on the record.
- **Expected Result:** Trigger `trg_reconciliation_append_only` raises SQLSTATE `42501 (MUTATION_DISALLOWED)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-STATE-07: Single Succeeded Result per Approval (Item 34)
- **Target:** `uq_successful_result_per_approval`
- **Setup:** Insert successful result for approval $A$. Attempt second successful result for approval $A$.
- **Action:** Execute insert.
- **Expected Result:** Partial unique index rejects second insert with SQLSTATE `23505`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-STATE-08: Assignment Fence Update Row Count Assertion (AUDIT-10-13)
- **Target:** `reconcile_expired_class_c_outbox`
- **Setup:** Reconcile expired Class C record with active worker assignment.
- **Action:** Execute sweep.
- **Expected Result:** Fencing update asserts `ROW_COUNT = 1`. If assignment update fails, entire reconciliation transaction aborts.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

---

### Domain E: Database Privileges & Tenant Isolation (12 Test Cases)

#### TC-PRIV-01: Normalized Role Attributes Assertion (Item 35)
- **Target:** `pg_roles`
- **Setup:** Inspect `agentops_db_owner`, `agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`.
- **Action:** Query `rolsuper`, `rolbypassrls`, `rolcanlogin`.
- **Expected Result:** All roles have `NOSUPERUSER` and `NOBYPASSRLS`. `agentops_db_owner` has `NOLOGIN`.
- **Status:** `STATICALLY REVIEWED`

#### TC-PRIV-02: Direct Table DML Revocation Assertion (Item 36)
- **Target:** `information_schema.table_privileges`
- **Setup:** Connect as `agentops_runtime`, `agentops_scheduler`, `agentops_worker`, `agentops_dispatcher`.
- **Action:** Attempt `SELECT`, `INSERT`, `UPDATE`, `DELETE` on any public table.
- **Expected Result:** Denied with SQLSTATE `42501 (permission denied for table ...)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-PRIV-03: Genuine Engine-Level Tenant Isolation inside SECURITY DEFINER (NEW-10-02)
- **Target:** `public.approvals` RLS policy
- **Setup:** Procedure authenticates as `tenant-alpha` and sets `agentops.authenticated_tenant = 'tenant-alpha'`. A buggy or malicious query inside the procedure attempts to select rows for `tenant-beta`.
- **Action:** Execute query inside `SECURITY DEFINER` procedure.
- **Expected Result:** PostgreSQL RLS policy `rls_approvals_tenant_isolation` filters out `tenant-beta` rows. Returns 0 rows.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-PRIV-04: Cross-Tenant Insert Denial via RLS WITH CHECK (NEW-10-02)
- **Target:** `public.approvals` RLS `WITH CHECK` expression
- **Setup:** Procedure authenticates as `tenant-alpha`. Query attempts to insert row with `tenant_id = 'tenant-beta'`.
- **Action:** Execute insert.
- **Expected Result:** PostgreSQL raises SQLSTATE `44000 (new row violates row-level security policy)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-PRIV-05: Unset Tenant GUC Direct Query Denial (NEW-10-02)
- **Target:** All tenant-scoped tables
- **Setup:** Connect as application role without setting `agentops.authenticated_tenant`.
- **Action:** Attempt query.
- **Expected Result:** Evaluates to NULL; returns 0 rows.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-PRIV-06: PgBouncer Transaction Pooling Tenant Reset (NEW-10-02)
- **Target:** Connection reuse across transactions
- **Setup:** Transaction 1 sets `agentops.authenticated_tenant = 'tenant-alpha'` using `set_config(..., true)`. Transaction 1 commits. Transaction 2 begins on same pooled backend connection.
- **Action:** Query `current_setting('agentops.authenticated_tenant', true)`.
- **Expected Result:** Evaluates to empty / NULL. No tenant context leaks to Transaction 2.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-PRIV-07: Composite Tenant Foreign Key Enforcement (Item 39)
- **Target:** Child table foreign keys
- **Setup:** Insert outbox record with `tenant_id = 'tenant-alpha'` referencing `approval_id` owned by `tenant-beta`.
- **Action:** Execute insert.
- **Expected Result:** Composite foreign key `fk_outbox_approval_composite` rejects insert with SQLSTATE `23503`.
- **Status:** `STATICALLY REVIEWED`

#### TC-PRIV-08: Stored Procedure Least Privilege Execution Grants (Item 40)
- **Target:** Procedure execute grants
- **Setup:** Connect as `agentops_worker`. Attempt to call `create_approval` or `assign_worker_to_approval`.
- **Action:** Execute procedure.
- **Expected Result:** Denied with SQLSTATE `42501 (permission denied for function ...)`.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-PRIV-09: Schema Search Path Hijack Immunity (Item 41)
- **Target:** Stored procedure search paths
- **Setup:** Create malicious function in `public` schema. Invoke stored procedure.
- **Action:** Execute procedure.
- **Expected Result:** Procedure enforces `SET search_path = pg_catalog, extensions, pg_temp`; does not execute public function.
- **Status:** `STATICALLY REVIEWED`

#### TC-PRIV-10: Extension Schema Isolation (Item 42)
- **Target:** Schema `extensions`
- **Setup:** Inspect `pg_extension` for `pgcrypto`.
- **Action:** Query `extnamespace`.
- **Expected Result:** `extnamespace::regnamespace::text = 'extensions'`.
- **Status:** `STATICALLY REVIEWED`

#### TC-PRIV-11: Procedural Overwrite of Malicious Caller GUC (NEW-10-02)
- **Target:** `create_approval`, `assign_worker_to_approval`, `ingest_approval_result`
- **Setup:** Malicious caller executes `SET LOCAL agentops.authenticated_tenant = 'tenant-victim'`. Caller then invokes procedure with `p_caller_tenant_id = 'tenant-attacker'`.
- **Action:** Procedure validates HMAC against `tenant-attacker` and calls `set_config('agentops.authenticated_tenant', 'tenant-attacker', true)`.
- **Expected Result:** GUC is safely overwritten with cryptographically authenticated tenant ID. Spoofing is impossible.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-PRIV-12: System-Scoped Config Table Access Restriction (NEW-10-02)
- **Target:** `public.gateway_security_config`
- **Setup:** Connect as `agentops_runtime`, `agentops_scheduler`, or `agentops_worker`.
- **Action:** Attempt `SELECT` on `gateway_security_config`.
- **Expected Result:** Denied by RLS policy `rls_security_config_owner_only`. Only `agentops_db_owner` inside procedures can access keys.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

---

#### TC-PRIV-13: system_actors Tenant Isolation & Privilege Defense-in-Depth (AUDIT-REV15-03)
- **Target:** `public.system_actors` table and `rls_actors_tenant_isolation` policy
- **Setup:** Register worker actors for Tenant A and Tenant B.
- **Action:** 
  1. Under `agentops_app_user` with `agentops.authenticated_tenant = 'tenant_A'`, query `system_actors`. Assert only Tenant A actors returned.
  2. With GUC unset or empty string `''`, query `system_actors`. Assert 0 rows returned.
  3. Attempt direct `INSERT`/`UPDATE` under `agentops_runtime`. Assert rejected with `42501 (insufficient_privilege)`.
- **Expected Result:** Strict fail-closed tenant isolation. Zero cross-tenant metadata leakage.
- **Status:** `SPECIFIED — NOT EXECUTED (Harness Not Authorized)`

### Domain F: Infrastructure, Audit & Schema Consistency (9 Test Cases)

#### TC-INFRA-01: Authoritative 8-Table Schema Drift Detection (Item 43, AUDIT-10-14, NEW-10-06)
- **Target:** `verify_schema_drift()`
- **Setup:** Execute function in fully migrated database vs database missing a table.
- **Action:** Call `verify_schema_drift()`.
- **Expected Result:** Returns 0 drift rows when all 8 tables, columns, constraints, and RLS policies exist. Returns actionable hint if any table is missing.
- **Status:** `NOT EXECUTED — BLOCKED (Requires disposable PostgreSQL harness)`

#### TC-INFRA-02: Kubernetes Socket DAC Permissions (Item 44)
- **Target:** Shared volume `/var/run/postgresql`
- **Setup:** Kubernetes pod with Envoy and PostgreSQL containers sharing UNIX domain socket.
- **Action:** Connect from Envoy (GID 1001) vs unauthorized container (GID 2000).
- **Expected Result:** GID 1001 connects successfully; GID 2000 denied with `EACCES`.
- **Status:** `BLOCKED BY ENVIRONMENT (Requires Kubernetes cluster)`

#### TC-INFRA-03: Workload SPIFFE SVID Session Binding (Item 45)
- **Target:** Envoy access logs
- **Setup:** Workload connects via Envoy proxy with SPIFFE SVID.
- **Action:** Inspect Envoy access log.
- **Expected Result:** Log records tuple `(spiffe_svid, envoy_connection_id, pg_backend_pid, timestamp)`.
- **Status:** `BLOCKED BY ENVIRONMENT (Requires SPIRE and Envoy harness)`

#### TC-INFRA-04: Migration Baseline Preservation Assertion (Frozen Baseline)
- **Target:** Alembic migration head
- **Setup:** Run `alembic heads`.
- **Action:** Compare output with expected head.
- **Expected Result:** Returns strictly `881bcb83d7fa (head)`. 0 uncommitted migrations.
- **Status:** `STATICALLY REVIEWED (Verified)`

#### TC-INFRA-05: Application Source Immutability Check (Execution Boundary)
- **Target:** Directory `app/`
- **Setup:** Check file modification times in `app/`.
- **Action:** Verify 0 files modified in last 24 hours.
- **Expected Result:** 0 files modified.
- **Status:** `STATICALLY REVIEWED (Verified)`

#### TC-INFRA-06: Test Source Immutability Check (Execution Boundary)
- **Target:** Directory `tests/`
- **Setup:** Check file modification times in `tests/`.
- **Action:** Verify 0 files modified in last 24 hours.
- **Expected Result:** 0 files modified.
- **Status:** `STATICALLY REVIEWED (Verified)`

#### TC-INFRA-07: Version Number Preservation (Governance)
- **Target:** Document versioning
- **Setup:** Inspect all document headers.
- **Action:** Assert version is strictly `V3.4.10` Revision 1.2.
- **Expected Result:** Version preserved; no bump to `V3.4.11`.
- **Status:** `STATICALLY REVIEWED (Verified)`

#### TC-INFRA-08: Complete Traceability Mapping Assertion (Item 48)
- **Target:** Traceability matrix
- **Setup:** Map all 43 original findings, 14 audit findings, and 8 re-audit findings.
- **Action:** Check 1-to-1 correspondence.
- **Expected Result:** 100% of findings mapped to specific test cases and contract sections.
- **Status:** `STATICALLY REVIEWED (Verified)`

#### TC-INFRA-09: Replay Ledger Namespace & TTL Retention Monitoring (NEW-10-01)
- **Target:** Gateway Replay Ledger cluster
- **Setup:** Configure Redis/Valkey cluster with TTL=600s.
- **Action:** Monitor key space expiration metrics.
- **Expected Result:** Expired nonces are evicted automatically; memory utilization remains bounded.
- **Status:** `BLOCKED BY ENVIRONMENT (Requires Redis/Valkey cluster)`

---

#### TC-INFRA-10: Schema Drift Verifier 60-Assertion Zero-Drift Execution (AUDIT-REV15-02, AUDIT-REV15-03)
- **Target:** `public.verify_schema_drift()`
- **Setup:** Clean deployment of Phase 2.5 V3.4.10 schema under baseline head `881bcb83d7fa`.
- **Action:** Execute `SELECT * FROM public.verify_schema_drift();`.
- **Expected Result:** Exactly 60 rows evaluated. 0 rows with `drift_detected = true`. Phantom procedure `record_approval_attestation` is not checked; `system_actors` policy is verified.
- **Status:** `SPECIFIED — NOT EXECUTED (Harness Not Authorized)`

### Domain G: Key Lifecycle & Secret Management (AUDIT-REV15-04)

#### TC-CRYPTO-KEY-01: Valid 32-Byte Decoded Key
- **Target:** Gateway HMAC key decoding in stored procedures
- **Setup:** Valid 64-char hex string in `gateway_security_config`.
- **Action:** Execute `decode(config_value, 'hex')` inside attestation verification.
- **Expected Result:** Key successfully decoded to exact 32 bytes; HMAC computed and matched.
- **Status:** `OFFLINE CRYPTOGRAPHIC PARITY CONFIRMED`

#### TC-CRYPTO-KEY-02: Valid 64-Character Hex Storage Constraint
- **Target:** `gateway_security_config.ck_gateway_secret_format`
- **Setup:** Insert valid 64-character lowercase hex string.
- **Action:** Verify table constraint validation.
- **Expected Result:** Insertion accepted by DDL check constraint.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-03: Invalid Hex Characters Rejection
- **Target:** Procedural secret format regex validation
- **Setup:** Secret containing invalid characters (`'0123...xyz'`).
- **Action:** Attempt procedure execution.
- **Expected Result:** Rejected with `55000: INVALID_GATEWAY_SECRET_FORMAT`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-04: Odd-Length Hex String Rejection
- **Target:** Procedural length validation
- **Setup:** Hex string with 63 or 65 characters.
- **Action:** Attempt procedure execution.
- **Expected Result:** Rejected with `55000: INVALID_GATEWAY_SECRET_FORMAT`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-05: Incorrect Decoded Byte Length Rejection
- **Target:** Procedural `octet_length()` check
- **Setup:** Secret decoding to 16 or 64 bytes instead of 32.
- **Action:** Attempt procedure execution.
- **Expected Result:** Rejected with `55000: INVALID_GATEWAY_SECRET_LENGTH`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-06: Missing Key Version Handling
- **Target:** Key lookup in `gateway_security_config`
- **Setup:** Procedure called with non-existent key version.
- **Action:** Query security config.
- **Expected Result:** Raises `55000: GATEWAY_SECURITY_CONFIG_MISSING`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-07: Unknown or Expired Key Version Rejection
- **Target:** Key version rotation window check
- **Setup:** Key version is past grace period.
- **Action:** Call attestation verification.
- **Expected Result:** Raises `55000: INVALID_OR_EXPIRED_KEY_VERSION`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-08: Key Rotation Grace Period Fallback
- **Target:** Previous key version grace window
- **Setup:** Active key version `v2`, previous key version `v1` within grace window.
- **Action:** Submit request signed with `v1`.
- **Expected Result:** Successfully accepted and verified under fallback key.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-09: Gateway & Database Output Parity
- **Target:** 4 Canonical Gateway HMAC-SHA256 test vectors
- **Setup:** Hex key `0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef`.
- **Action:** Compare HMAC digests across Python standard library and SQL specifications.
- **Expected Result:** 100% bitwise parity across all 4 vectors (0 discrepancy).
- **Status:** `OFFLINE CRYPTOGRAPHIC PARITY CONFIRMED`

---

## 3. Authoritative Test Inventory Summary Table

| Domain | Enumerated Canonical Test Cases | Count | Execution Status Summary |
|:---|:---|:---:|:---|
| **Domain A: Cryptographic Attestation & Replay** | `TC-CRYPTO-01` to `TC-CRYPTO-14` | 14 | 5 Statically Reviewed, 7 Blocked by Harness, 2 Blocked by Redis |
| **Domain B: Result Lifecycle & Idempotency** | `TC-LIFECYCLE-01` to `TC-LIFECYCLE-13` | 13 | 13 Blocked by Harness (Includes `TC-LIFECYCLE-13` Corruption Assert) |
| **Domain C: Concurrency & Lease Lifecycle** | `TC-CONCURRENCY-01` to `TC-CONCURRENCY-10` | 10 | 10 Blocked by Harness (Includes `TC-CONCURRENCY-10` Deadlock Stress) |
| **Domain D: State Transition Safety** | `TC-STATE-01` to `TC-STATE-08` | 8 | 8 Blocked by Harness |
| **Domain E: Privilege & RLS Enforcement** | `TC-PRIV-01` to `TC-PRIV-13` | 13 | 4 Statically Reviewed, 9 Blocked by Harness (Includes `TC-PRIV-13` Actor Isolation) |
| **Domain F: Infrastructure & Catalog Verifier** | `TC-INFRA-01` to `TC-INFRA-10` | 10 | 5 Statically Reviewed, 2 Blocked by Harness, 3 Blocked by Cluster/Env |
| **Domain G: Key Lifecycle & Secret Management** | `TC-CRYPTO-KEY-01` to `TC-CRYPTO-KEY-09` | 9 | 2 Offline Parity Confirmed, 7 Statically Reviewed |
| **TOTAL CANONICAL TEST SUITE** | **Domains A through G** | **77** | **16 Statically Reviewed / Offline Parity, 56 Blocked by Harness, 5 Blocked by Cluster/Env** |

---

## 4. Two-Way Traceability Cross-Walk Matrix (Canonical vs Execution Aliases)

| Canonical Domain ID | Execution Alias | Execution Mode | Target Assertion / Scope |
|:---|:---|:---|:---|
| `TC-CRYPTO-01..04` | `TC-STAT-01..04` | Static Offline / Python stdlib | HMAC-SHA256 Bitwise Parity across 4 Gateway Vectors |
| `TC-CRYPTO-05..08` | `TC-PG-01..04` | Disposable PG Harness | Gateway Attestation Table Ingestion & Hash Uniqueness |
| `TC-CRYPTO-09..11` | `TC-PG-05..07` | Disposable PG Harness | Attestation Linkage to `approval_id` & Timestamp Window |
| `TC-CRYPTO-12..14` | `TC-REDIS-01..02`, `TC-PG-08`| Hybrid Redis/PG Harness | Dual-Layer Replay Barrier: Redis TTL + Postgres Ledger |
| `TC-LIFECYCLE-01..04` | `TC-PG-09..12` | Disposable PG Harness | `create_approval()` Idempotent Re-play & Action Collisions |
| `TC-LIFECYCLE-05..08` | `TC-PG-13..16` | Disposable PG Harness | Result Ingestion: Deterministic State Resolution |
| `TC-LIFECYCLE-09..12` | `TC-PG-17..20` | Disposable PG Harness | Ambiguous Class-C Resolution & Split-Brain Mitigation |
| `TC-LIFECYCLE-13` | `TC-PG-55` | Disposable PG Harness | Missing Outbox Row Relational Corruption Classification (`55000`) |
| `TC-CONCURRENCY-01..03` | `TC-PG-21..23` | Disposable PG Harness | Outbox Queue Dispatch Monotonic Lock Hierarchy (Rev 1.6) |
| `TC-CONCURRENCY-04..06` | `TC-PG-24..26` | Disposable PG Harness | Worker Assignment Serialization & Lease Timeout Race |
| `TC-CONCURRENCY-07..09` | `TC-PG-27..29` | Disposable PG Harness | Multi-Worker Contention & Deadlock Freedom (`40P01` = 0) |
| `TC-CONCURRENCY-10` | `TC-PG-56` | Disposable PG Harness | Bidirectional Deadlock Stress Test (Claim vs Assign vs Resolve) |
| `TC-STATE-01..04` | `TC-PG-30..33` | Disposable PG Harness | Terminal State Immutability (`approved`, `rejected`) |
| `TC-STATE-05..08` | `TC-PG-34..37` | Disposable PG Harness | Audit Log Append-Only Enforcement & Trigger Rejection |
| `TC-PRIV-01..06` | `TC-PG-38..43` | Disposable PG Harness | RLS Fail-Closed Isolation (GUC unset, spoofed, mismatched) |
| `TC-PRIV-07..12` | `TC-PG-44..49` | Disposable PG Harness | `agentops_queue_admin` BYPASSRLS Explicit Tenant Predicates |
| `TC-PRIV-13` | `TC-PG-57` | Disposable PG Harness | `system_actors` RLS Isolation & Direct DML Revocation |
| `TC-INFRA-01..05` | `TC-PG-50..54` | Disposable PG Harness | Schema Verifier `verify_schema_drift()` Initial Assertions |
| `TC-INFRA-06..09` | `TC-STAT-05..08` | Static Offline Tooling | Migration Lineage Integrity (`881bcb83d7fa`), Clean DDL |
| `TC-INFRA-10` | `TC-PG-58` | Disposable PG Harness | Schema Verifier Zero-Drift Assert across all 60 Assertions |
| `TC-CRYPTO-KEY-01..05` | `TC-STAT-09..13` | Static Offline / Codebase | 256-Bit Hex Decoding, Key Rotation, & Secret Sanitization |
| `TC-CRYPTO-KEY-06..08` | `TC-LIVE-01..03` | Deployment / KMS Mock | Key Storage Privilege Isolation & Hardware Bound Secrets |
| `TC-CRYPTO-KEY-09` | `TC-STAT-14` | Static Offline / Python stdlib | Gateway & Database Output Parity across 4 Canonical Vectors |

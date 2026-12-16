# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# PostgreSQL 16 Post-Audit-8 Disposable Runtime Test Plan

**Document ID:** `AGENTOPS-PHASE-2.5-TRACK-1-TEST-PLAN-01`  
**Target:** V3.4.10 Revision 1.10 Canonical SQL Contract & Stored Procedures  
**Target Runtime:** PostgreSQL 16 (Debian/Bookworm, Dedicated Disposable Container)  
**Baseline Migration Head:** `881bcb83d7fa (head)`  
**Architecture Version:** `V3.4.10 — FROZEN`  
**Execution Authorization Status:** **`PREPARED — NOT YET AUTHORIZED`** (Awaiting explicit user governance commission)  
**Deliverable Path:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_RUNTIME_TEST_PLAN.md`  

---

## 1. Executive Overview & Test Execution Framework

### 1.1 Purpose and Scope
This test plan provides an exhaustive, production-grade test suite designed to validate the PostgreSQL 16 database contracts, stored procedures, Row-Level Security (RLS) policies, and concurrency semantics of AgentOps Phase 2.5 Track 1. While static analysis (Audits 1–8) has proven the internal consistency, AST paths, and catalog predicates of the canonical specification, **static analysis cannot substitute for live kernel execution under concurrent multi-connection contention**.

This specification defines **54 distinct test cases across 6 functional domains**, distinguishing between:
1. **Automated Unit / Functional Tests:** Executable via a sequential Python test suite using standard database drivers (`psycopg` or `asyncpg`).
2. **Controlled Concurrency Orchestration Tests:** Executable via multi-threaded or multi-process client pools coordinated by POSIX threading barriers (`threading.Barrier`) to force simultaneous lock acquisition, contention, and foreign-key interleaving.

### 1.2 Mandatory Governance Boundaries
- **No Automatic Execution:** This document prepares the complete test suite. **Zero containers, processes, or connections shall be created until explicit user commission is provided.**
- **Disposable Sandbox Isolation:** All tests must execute against a clean, dedicated PostgreSQL 16 instance. No shared development or production databases shall be used.
- **Strict Role Separation:** Tests must connect using the exact application roles defined in the contract (`agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`, `agentops_runtime`), never executing application logic as superuser or table owner.

---

## 2. Test Category A: Schema and Migration Validation

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-SCH-01` | Fresh Disposable Database Initialization | Automated | PostgreSQL 16 Cluster Init |
| `TEST-SCH-02` | Alembic Migration Head Application | Automated | Migration Baseline `881bcb83d7fa` |
| `TEST-SCH-03` | Complete Canonical DDL Application | Automated | All 8 Core Tables |
| `TEST-SCH-04` | Constraint & Index Validation | Automated | Constraints & Partial Indexes |
| `TEST-SCH-05` | Universal Forced RLS Verification | Automated | `relrowsecurity` & `relforcerowsecurity` |
| `TEST-SCH-06` | Routine Owner & SECURITY DEFINER Lockdown | Automated | `pg_proc` Ownership & Search Path |
| `TEST-SCH-07` | Verifier Function Self-Validation (100 Assertions) | Automated | `verify_schema_drift()` Execution |

### TEST-SCH-01: Fresh Disposable Database Initialization
- **Objective:** Verify PostgreSQL 16 engine bootstrap and extension compatibility.
- **Setup:** Launch isolated container with PostgreSQL 16; connect as bootstrap superuser.
- **Execution Steps:**
  1. Initialize cluster with `UTF-8` encoding.
  2. Create schemas `public` and `extensions`.
  3. Execute `CREATE EXTENSION IF NOT EXISTS "uuid-ossp" SCHEMA extensions;`.
  4. Execute `CREATE EXTENSION IF NOT EXISTS pgcrypto SCHEMA extensions;`.
- **Expected Result:** Database boots with zero errors; extensions installed in schema `extensions`.
- **Failure Condition:** Extension installation fails; schema errors.
- **Evidence to Capture:** `pg_extension` and `pg_namespace` catalog queries.

### TEST-SCH-02: Alembic Migration Head Application
- **Objective:** Verify migration baseline integrity up to `881bcb83d7fa (head)`.
- **Setup:** Clean database from `TEST-SCH-01`.
- **Execution Steps:**
  1. Run `alembic upgrade head`.
  2. Query `SELECT version_num FROM alembic_version;`.
- **Expected Result:** Migration completes with zero errors; version reports exactly `881bcb83d7fa`.
- **Failure Condition:** Migration script error; version mismatch.
- **Evidence to Capture:** Alembic migration logs and version table output.

### TEST-SCH-03: Complete Canonical DDL Application
- **Objective:** Apply authoritative SQL contract DDL and verify table existence.
- **Setup:** Clean database after role bootstrap (Section 2 of SQL contract).
- **Execution Steps:**
  1. Execute Sections 2 through 6 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`.
  2. Query `information_schema.tables` where `table_schema = 'public'`.
- **Expected Result:** All 8 tables created: `gateway_security_config`, `gateway_attestation_audit_records`, `system_actors`, `approvals`, `approval_outbox`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`. Table owner is `agentops_db_owner`.
- **Failure Condition:** Any table missing; owner mismatch.
- **Evidence to Capture:** Table inventory query with ownership column.

### TEST-SCH-04: Constraint & Index Validation
- **Objective:** Verify all CHECK, UNIQUE, FK constraints and partial indexes are valid and non-deferrable.
- **Setup:** DDL applied from `TEST-SCH-03`.
- **Execution Steps:**
  1. Query `pg_constraint` for all 8 tables: check `convalidated = true` and `condeferrable = false`.
  2. Query `pg_index` for `idx_approval_outbox_queue`: check `indisvalid = true` and `indisready = true`.
- **Expected Result:** All 17 core constraints report valid and immediate. Partial queue index reports valid and ready.
- **Failure Condition:** Any constraint invalid or deferrable; index invalid.
- **Evidence to Capture:** Catalog dump of `pg_constraint` and `pg_index`.

### TEST-SCH-05: Universal Forced RLS Verification
- **Objective:** Verify that Row-Level Security is enabled and FORCED on all 8 tables.
- **Setup:** DDL applied from `TEST-SCH-03`.
- **Execution Steps:**
  1. Query `SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class WHERE relnamespace = 'public'::regnamespace AND relkind = 'r';`.
- **Expected Result:** All 8 tables return `relrowsecurity = true` AND `relforcerowsecurity = true`.
- **Failure Condition:** Any table reports `false` for either flag.
- **Evidence to Capture:** Catalog output table for RLS flags.

### TEST-SCH-06: Routine Owner & SECURITY DEFINER Lockdown
- **Objective:** Verify routine ownership, `SECURITY DEFINER`, and fixed `search_path`.
- **Setup:** Execute Sections 7 through 14 of SQL contract.
- **Execution Steps:**
  1. Query `pg_proc` for all 7 canonical functions in `public`.
  2. Inspect `proowner::regrole`, `prosecdef`, and `proconfig`.
- **Expected Result:** `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` owned by `agentops_queue_admin`; remaining routines owned by `agentops_db_owner`. All report `prosecdef = true` and `proconfig = {search_path=pg_catalog,extensions,pg_temp}`.
- **Failure Condition:** Routine owner mismatch; `SECURITY DEFINER` false; `search_path` missing or contains `public`.
- **Evidence to Capture:** Query output of routine security attributes.

### TEST-SCH-07: Verifier Function Self-Validation (100 Assertions)
- **Objective:** Execute `verify_schema_drift()` against the newly deployed schema.
- **Setup:** Complete contract DDL and stored procedures applied.
- **Execution Steps:**
  1. Connect as `agentops_db_owner`.
  2. Execute `SELECT * FROM public.verify_schema_drift();`.
- **Expected Result:** Exactly 100 rows returned. Every row reports `drift_detected = false`.
- **Failure Condition:** Row count $\neq 100$; any row reports `drift_detected = true`.
- **Evidence to Capture:** Output of all 100 assertion rows.

---

## 3. Test Category B: Tenant Isolation

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-TEN-01` | Same-Tenant Row Visibility & Mutability | Automated | RLS `USING` and `WITH CHECK` |
| `TEST-TEN-02` | Cross-Tenant Row Invisibility & Rejection | Automated | Cross-Tenant Read/Write Denial |
| `TEST-TEN-03` | Missing GUC Context Isolation | Automated | Unset `agentops.authenticated_tenant` |
| `TEST-TEN-04` | Invalid / Empty String GUC Context | Automated | Blank `agentops.authenticated_tenant` |
| `TEST-TEN-05` | GUC Restoration on Handled Contention | Orchestrated | Subtransaction Contention Savepoint |
| `TEST-TEN-06` | Queue Admin Cross-Tenant Discovery Boundary | Automated | `rls_approval_outbox_queue_discovery` |

### TEST-TEN-01: Same-Tenant Row Visibility & Mutability
- **Objective:** Verify that a caller with valid tenant context can insert and query rows within its tenant.
- **Setup:** Set `SET agentops.authenticated_tenant = 'tenant-alpha'`.
- **Execution Steps:**
  1. Insert an approval record for `tenant-alpha`.
  2. Query `SELECT * FROM public.approvals WHERE tenant_id = 'tenant-alpha'`.
- **Expected Result:** Row is successfully inserted and returned.
- **Failure Condition:** Insert rejected; row invisible.
- **Evidence to Capture:** Returned row ID and execution logs.

### TEST-TEN-02: Cross-Tenant Row Invisibility & Rejection
- **Objective:** Verify that a caller in `tenant-alpha` cannot read, update, or delete rows in `tenant-beta`.
- **Setup:** Row exists in `public.approvals` with `tenant_id = 'tenant-beta'`. Set `SET agentops.authenticated_tenant = 'tenant-alpha'`.
- **Execution Steps:**
  1. Execute `SELECT * FROM public.approvals WHERE tenant_id = 'tenant-beta';`.
  2. Execute `UPDATE public.approvals SET status = 'failed' WHERE tenant_id = 'tenant-beta';`.
  3. Execute `DELETE FROM public.approvals WHERE tenant_id = 'tenant-beta';`.
- **Expected Result:** `SELECT` returns 0 rows. `UPDATE` updates 0 rows. `DELETE` deletes 0 rows. (Zero cross-tenant visibility or effect).
- **Failure Condition:** Any row returned or modified.
- **Evidence to Capture:** Statement execution results and affected row counts.

### TEST-TEN-03: Missing GUC Context Isolation
- **Objective:** Verify that when `agentops.authenticated_tenant` is unset, zero rows are visible.
- **Setup:** Clear setting: `RESET agentops.authenticated_tenant;`.
- **Execution Steps:**
  1. Query `SELECT COUNT(*) FROM public.system_actors;`.
  2. Query `SELECT COUNT(*) FROM public.approvals;`.
- **Expected Result:** Both queries return `0` (nullif evaluates to NULL; predicate evaluates to NULL/falsy).
- **Failure Condition:** Count $> 0$.
- **Evidence to Capture:** Count query results.

### TEST-TEN-04: Invalid / Empty String GUC Context
- **Objective:** Verify that setting GUC to empty string `''` results in total row invisibility.
- **Setup:** Execute `SET agentops.authenticated_tenant = '';`.
- **Execution Steps:**
  1. Query `SELECT COUNT(*) FROM public.approval_outbox;`.
- **Expected Result:** Returns `0`.
- **Failure Condition:** Count $> 0$.
- **Evidence to Capture:** Query output.

### TEST-TEN-05: GUC Restoration on Handled Contention
- **Objective:** Verify that when `claim_approval_for_dispatch` encounters `lock_not_available`, the subtransaction rollback restores the transaction-local GUC context cleanly.
- **Setup:** Two concurrent sessions. Session 1 locks approval row $A_1$. Set session 2 prior GUC to `'caller-tenant'`.
- **Execution Steps:**
  1. Session 2 calls `claim_approval_for_dispatch`.
  2. Contention on $A_1$ forces `lock_not_available` exception.
  3. Routine completes loop and returns.
  4. Session 2 checks `current_setting('agentops.authenticated_tenant', true)`.
- **Expected Result:** Setting returns `'caller-tenant'`. GUC does not leak the contested candidate tenant ID.
- **Failure Condition:** Setting returns contested candidate's tenant ID.
- **Evidence to Capture:** Pre-call and post-call GUC values.

### TEST-TEN-06: Queue Admin Cross-Tenant Discovery Boundary
- **Objective:** Verify that `agentops_queue_admin` can discover `pending_claim` outbox records across multiple tenants, but cannot perform cross-tenant mutations without setting the tenant context.
- **Setup:** Insert outbox records for `tenant-alpha`, `tenant-beta`, and `tenant-gamma`.
- **Execution Steps:**
  1. Connect as `agentops_queue_admin`.
  2. Execute `SELECT outbox_id, tenant_id FROM public.approval_outbox WHERE status = 'pending_claim';`.
- **Expected Result:** All three outbox records returned across all three tenants via `rls_approval_outbox_queue_discovery`.
- **Failure Condition:** Rows from other tenants hidden.
- **Evidence to Capture:** Result set displaying multiple tenant IDs.

---

## 4. Test Category C: Claim-Function Execution

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-CLM-01` | Successful Single Approval Claim | Automated | Full Lifecycle Happy Path |
| `TEST-CLM-02` | Empty Queue Handling | Automated | Zero Candidates Branch |
| `TEST-CLM-03` | Missing Worker Relational Failure | Automated | Level 4 Assignment Absence |
| `TEST-CLM-04` | Inactive / Revoked Worker Rejection | Automated | Level 5 Worker Status Check |
| `TEST-CLM-05` | Wrong Tenant Cross-Tenant Rejection | Automated | Tenant Context Boundary |
| `TEST-CLM-06` | Worker Capability Filtering | Automated | Capability Class Matrix |
| `TEST-CLM-07` | Parent Approval Not Approved | Automated | Parent Approval Status Check |
| `TEST-CLM-08` | Already Claimed Outbox Skip | Automated | `status != 'pending_claim'` |
| `TEST-CLM-09` | Concurrent Contention Handling (NOWAIT) | Orchestrated | Contention & Savepoint Abort |
| `TEST-CLM-10` | 10-Attempt Exhaustion Behavior | Orchestrated | Loop Budget Termination |
| `TEST-CLM-11` | Cryptographic Digest Mismatch Detection | Automated | Step 6 Payload Tamper Detection |
| `TEST-CLM-12` | Atomic State Transition Verification | Automated | Outbox, Approval, Assignment Updates |

### TEST-CLM-01: Successful Single Approval Claim
- **Objective:** Verify complete end-to-end claim for an eligible approval.
- **Setup:** Populate active approval, pending_claim outbox, active worker assignment, and active worker actor.
- **Execution Steps:**
  1. Connect as `agentops_dispatcher`.
  2. Call `SELECT * FROM public.claim_approval_for_dispatch('dispatcher-1', 60, 'class_a');`.
- **Expected Result:** Returns 1 row reporting `status = 'claimed'`. Outbox status updated to `'claimed'`, lease set to $T + 60\text{s}$, attempt incremented to 1. Assignment generation incremented.
- **Failure Condition:** Function error; outbox remains `'pending_claim'`.
- **Evidence to Capture:** Returned claim tuple and updated row states.

### TEST-CLM-02: Empty Queue Handling
- **Objective:** Verify clean return when queue has no pending candidates.
- **Setup:** Truncate outbox or ensure all rows are in `'claimed'` or `'completed'`.
- **Execution Steps:**
  1. Call `SELECT * FROM public.claim_approval_for_dispatch('dispatcher-1', 60, NULL);`.
- **Expected Result:** Returns 0 rows. Execution completes cleanly with zero errors. GUC restored.
- **Failure Condition:** Exception raised; hung connection.
- **Evidence to Capture:** Empty result set confirmation.

### TEST-CLM-03: Missing Worker Relational Failure
- **Objective:** Verify failure marking when active worker assignment is missing.
- **Setup:** Create outbox candidate with parent approval, but insert zero rows in `approval_worker_assignments`.
- **Execution Steps:**
  1. Call `claim_approval_for_dispatch`.
- **Expected Result:** Returns 1 row with `status = 'failed'`, `failure_reason = 'NO_ACTIVE_WORKER_ASSIGNMENT'`. Outbox and Approval marked `'failed'`.
- **Failure Condition:** Unhandled exception; failure state not recorded.
- **Evidence to Capture:** Returned row and database failure records.

### TEST-CLM-04: Inactive / Revoked Worker Rejection
- **Objective:** Verify Level 5 worker verification rejects suspended or revoked workers.
- **Setup:** Set assigned worker actor status in `system_actors` to `'suspended'`.
- **Execution Steps:**
  1. Call `claim_approval_for_dispatch`.
- **Expected Result:** Returns row with `failure_reason = 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED'`. Outbox and Approval marked `'failed'`.
- **Failure Condition:** Suspended worker claimed; unhandled exception.
- **Evidence to Capture:** Failure status in approval and outbox records.

### TEST-CLM-05: Wrong Tenant Cross-Tenant Rejection
- **Objective:** Verify worker belonging to a different tenant cannot satisfy Step 3.5.
- **Setup:** Worker actor belongs to `tenant-beta`, while approval belongs to `tenant-alpha`.
- **Execution Steps:**
  1. Call `claim_approval_for_dispatch`.
- **Expected Result:** Step 3.5 query returns `NOT FOUND` due to RLS filter. Outbox marked `'failed'`.
- **Failure Condition:** Cross-tenant worker claimed.
- **Evidence to Capture:** Failure record output.

### TEST-CLM-06: Worker Capability Filtering
- **Objective:** Verify capability filtering (`class_a`, `class_b`, `class_c`).
- **Setup:** Insert outbox rows with varying capability classes.
- **Execution Steps:**
  1. Call with `p_worker_capability = 'class_b'`.
- **Expected Result:** Only `class_b` candidate is selected. `class_a` and `class_c` candidates are skipped.
- **Failure Condition:** Incompatible capability candidate claimed.
- **Evidence to Capture:** Returned capability class matching parameter.

### TEST-CLM-07: Parent Approval Not Approved
- **Objective:** Verify claim is rejected if parent approval status is `'pending'` or `'rejected'`.
- **Setup:** Outbox is `'pending_claim'`, but parent approval status is `'pending_review'`.
- **Execution Steps:**
  1. Call `claim_approval_for_dispatch`.
- **Expected Result:** Outbox marked `'failed'`, failure reason contains `'PARENT_APPROVAL_NOT_APPROVED'`.
- **Failure Condition:** Unapproved parent approval claimed for dispatch.
- **Evidence to Capture:** Rejection reason in outbox.

### TEST-CLM-08: Already Claimed Outbox Skip
- **Objective:** Verify candidate with `status = 'claimed'` is not discovered.
- **Setup:** Mark all outbox rows with `status = 'claimed'`.
- **Execution Steps:**
  1. Call `claim_approval_for_dispatch`.
- **Expected Result:** Returns 0 rows (clean empty return).
- **Failure Condition:** Already claimed row re-claimed.
- **Evidence to Capture:** Empty result set.

### TEST-CLM-09: Concurrent Contention Handling (NOWAIT)
- **Objective:** Verify that when a candidate's parent approval is locked by another transaction, the subtransaction aborts cleanly, records the candidate in `v_excluded_outbox_ids`, and continues to the next candidate.
- **Setup:** Two sessions. Session 1 locks approval row $A_1$ with `SELECT ... FOR UPDATE`.
- **Execution Steps:**
  1. Session 2 calls `claim_approval_for_dispatch`.
- **Expected Result:** Session 2 encounters `lock_not_available` on $A_1$, catches `55P03`, appends $O_1$ to excluded array, and successfully claims candidate 2 ($O_2$).
- **Failure Condition:** Session 2 hangs waiting on lock; unhandled exception aborts session.
- **Evidence to Capture:** Session 2 log demonstrating claim of candidate 2.

### TEST-CLM-10: 10-Attempt Exhaustion Behavior
- **Objective:** Verify loop budget termination after 10 consecutive contended candidates.
- **Setup:** Populate 12 pending candidates. Lock parent approvals for the top 10 candidates in concurrent sessions.
- **Execution Steps:**
  1. Call `claim_approval_for_dispatch`.
- **Expected Result:** Function evaluates 10 candidates, exhausts budget, restores GUC, and returns 0 rows cleanly without blocking.
- **Failure Condition:** Function exceeds 10 attempts; hangs; unhandled error.
- **Evidence to Capture:** Return code and timing (sub-second execution).

### TEST-CLM-11: Cryptographic Digest Mismatch Detection
- **Objective:** Verify tamper detection if payload arguments digest does not match parent approval digest.
- **Setup:** Modify `payload_snapshot` in outbox record so `sha256(payload)` does not match `tool_arguments_digest`.
- **Execution Steps:**
  1. Call `claim_approval_for_dispatch`.
- **Expected Result:** Returns `failure_reason = 'PAYLOAD_ARGUMENTS_DIGEST_MISMATCH'`. Marked failed.
- **Failure Condition:** Tampered payload successfully claimed.
- **Evidence to Capture:** Tamper audit record in output.

### TEST-CLM-12: Atomic State Transition Verification
- **Objective:** Verify all three entities are updated in a single atomic database transaction.
- **Setup:** Successful claim execution.
- **Execution Steps:**
  1. Execute claim.
  2. Inspect `approval_outbox`, `approvals`, and `approval_worker_assignments`.
- **Expected Result:** All three tables show corresponding state changes with identical transaction timestamps.
- **Failure Condition:** Inconsistent state between tables.
- **Evidence to Capture:** Timestamp and status verification across all 3 tables.


## 5. Test Category D: Concurrency and Deadlock Testing

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-CON-01` | Multi-Dispatcher Concurrent Queue Drain | Orchestrated | Contention on Shared Queue |
| `TEST-CON-02` | Multi-Tenant Interleaved Dispatch | Orchestrated | Interleaved Cross-Tenant Contention |
| `TEST-CON-03` | Competing Approval Claims (Race Condition) | Orchestrated | Two Dispatchers on Single Row |
| `TEST-CON-04` | Outbox Row Contention & Skip Handling | Orchestrated | `approval_outbox` Lock Race |
| `TEST-CON-05` | Parent Approval Row Contention | Orchestrated | `approvals` Lock Race |
| `TEST-CON-06` | Foreign Key Lock Interactions | Orchestrated | Foreign-Key `FOR KEY SHARE` Interleaving |
| `TEST-CON-07` | Zero Deadlock Engine Verification | Orchestrated | Lock Order Monotonicity Validation |
| `TEST-CON-08` | High-Contention Jittered Retry Behavior | Orchestrated | Multi-Worker Jittered Contention |
| `TEST-CON-09` | Transaction Rollback & Partial Failure Cleanup | Automated | Failure Path Atomicity |
| `TEST-CON-10` | Queue Starvation Empirical Measurement | Orchestrated | Drain Rate under Sustained Load |
| `TEST-CON-11` | Cross-Tenant Queue Fairness Measurement | Orchestrated | Tenant Allocation Proportionality |

### TEST-CON-01: Multi-Dispatcher Concurrent Queue Drain
- **Objective:** Verify 10 concurrent dispatchers draining a 100-item queue without data corruption or lockouts.
- **Setup:** 10 worker threads (`dispatcher-1` to `dispatcher-10`), 100 pending outbox records across 5 tenants.
- **Execution Steps:**
  1. Synchronize all 10 threads using `threading.Barrier(10)`.
  2. Each thread executes a claim loop until the queue is exhausted.
  3. Record claimed outbox IDs per thread.
- **Expected Result:** Exactly 100 claims processed. Every outbox ID is claimed exactly once. Zero duplicate dispatches.
- **Failure Condition:** Duplicate claim on any outbox ID; deadlock detected (SQLSTATE `40P01`).
- **Evidence to Capture:** Dispatch log, unique claim set verification (`len(set(claimed)) == 100`).

### TEST-CON-02: Multi-Tenant Interleaved Dispatch
- **Objective:** Verify concurrent dispatchers processing candidates interleaved across different tenants.
- **Setup:** 20 outbox records alternating: Tenant A, Tenant B, Tenant A, Tenant B.
- **Execution Steps:**
  1. 4 concurrent dispatchers claim rows simultaneously.
- **Expected Result:** Claims complete across both tenants with zero GUC contamination between sessions.
- **Failure Condition:** Tenant A dispatcher sees Tenant B row; GUC leak.
- **Evidence to Capture:** Per-session audit log displaying tenant consistency.

### TEST-CON-03: Competing Approval Claims (Race Condition)
- **Objective:** Two dispatchers simultaneously attempt to claim the exact same single pending outbox candidate.
- **Setup:** Exactly 1 pending approval outbox candidate $O_1$.
- **Execution Steps:**
  1. Release two dispatcher threads at the exact same millisecond using hardware barrier.
- **Expected Result:** Exactly one thread claims $O_1$ successfully. The second thread catches `NOWAIT` contention or discovers 0 rows, and exits cleanly.
- **Failure Condition:** Both threads report success; unhandled crash.
- **Evidence to Capture:** Return status of both threads (1 claimed, 1 empty).

### TEST-CON-04: Outbox Row Contention & Skip Handling
- **Objective:** Test contention on the Level 3 outbox row lock when candidate discovery succeeds but outbox row is locked before Step 3.3b.
- **Setup:** Session 1 acquires lock on outbox row $O_1$ after candidate discovery.
- **Execution Steps:**
  1. Session 2 executes `claim_approval_for_dispatch`.
- **Expected Result:** Session 2 catches `lock_not_available` at Step 3.3b, appends $O_1$ to excluded array, and claims candidate $O_2$.
- **Failure Condition:** Session 2 blocks indefinitely; session 2 crashes.
- **Evidence to Capture:** Session 2 query plan and execution trace.

### TEST-CON-05: Parent Approval Row Contention
- **Objective:** Verify contention handling when Level 2 parent approval row is locked by an external reconciliation task.
- **Setup:** Session 1 holds `SELECT ... FOR UPDATE` on parent approval $A_1$.
- **Execution Steps:**
  1. Dispatcher session attempts to claim candidate for $A_1$.
- **Expected Result:** Dispatcher catches `55P03` on $A_1$, rolls back subtransaction, excludes candidate, and proceeds.
- **Failure Condition:** Dispatcher blocks on reconciliation task.
- **Evidence to Capture:** PostgreSQL server log showing non-blocking contention handling.

### TEST-CON-06: Foreign Key Lock Interactions
- **Objective:** Verify that concurrent foreign-key validation on `approval_worker_assignments` does not deadlock with `FOR SHARE` locks on `system_actors`.
- **Setup:** 5 threads inserting worker assignments while 5 threads execute `claim_approval_for_dispatch` locking `system_actors`.
- **Execution Steps:**
  1. Execute 500 concurrent operations for 30 seconds.
- **Expected Result:** Zero deadlocks (`SQLSTATE 40P01`). PostgreSQL foreign-key `FOR KEY SHARE` locks cooperate with `FOR SHARE` locks without cyclic dependency.
- **Failure Condition:** Any `40P01 deadlock detected` error.
- **Evidence to Capture:** Database deadlock log and error reports.

### TEST-CON-07: Zero Deadlock Engine Verification
- **Objective:** Empirically demonstrate zero deadlocks across all 4 internal lock order levels ($L2 \prec L3 \prec L4 \prec L5$).
- **Setup:** 20 client connections running high-frequency competing claims on 50 shared approvals.
- **Execution Steps:**
  1. Execute 2,000 claim attempts over 60 seconds with zero sleep.
- **Expected Result:** Zero deadlock exceptions. All contention is handled via non-blocking `55P03` exclusions.
- **Failure Condition:** Single occurrence of `40P01`.
- **Evidence to Capture:** `pg_stat_database` deadlock counter delta (`deadlocks == 0`).

### TEST-CON-08: High-Contention Jittered Retry Behavior
- **Objective:** Verify application-level jittered retry when dispatcher encounters queue contention.
- **Setup:** Simulate 5 dispatchers competing for a sparse queue of 3 items.
- **Execution Steps:**
  1. Run dispatchers with exponential backoff and randomized jitter (10ms–100ms).
- **Expected Result:** All 3 items claimed within 500ms; zero persistent lock-outs.
- **Failure Condition:** Livelock; threads spinning without progress.
- **Evidence to Capture:** Time-to-drain distribution curve.

### TEST-CON-09: Transaction Rollback & Partial Failure Cleanup
- **Objective:** Verify complete atomicity when an unhandled error occurs during claim.
- **Setup:** Inject a synthetic constraint failure or simulated node termination during claim.
- **Execution Steps:**
  1. Trigger abort during mutation.
  2. Inspect table state.
- **Expected Result:** Zero partial state updates. Outbox, approvals, and assignments remain in pre-claim state.
- **Failure Condition:** Orphaned updates; inconsistent table state.
- **Evidence to Capture:** Database consistency check post-rollback.

### TEST-CON-10: Queue Starvation Empirical Measurement
- **Objective:** Measure maximum latency and starvation risk under sustained high-volume load.
- **Setup:** Continuously insert 20 new candidates/second while 5 dispatchers drain the queue.
- **Execution Steps:**
  1. Run workload for 5 minutes.
  2. Measure time from outbox `created_at` to claim timestamp.
- **Expected Result:** Candidates older than 120 seconds receive age-promotion priority and are drained before newer candidates.
- **Failure Condition:** Candidate age exceeds 300 seconds without claim.
- **Evidence to Capture:** Latency histogram and maximum age at dispatch.

### TEST-CON-11: Cross-Tenant Queue Fairness Measurement
- **Objective:** Quantify candidate drain distribution across high-volume vs. low-volume tenants.
- **Setup:** Tenant Alpha submits 100 approvals; Tenant Beta submits 10 approvals.
- **Execution Steps:**
  1. 2 dispatchers process the queue.
  2. Track drain order of Tenant Beta approvals.
- **Expected Result:** Measure empirical fairness ratio. Formal confirmation that static specification does not guarantee round-robin fairness.
- **Failure Condition:** None (measurement and empirical characterization test).
- **Evidence to Capture:** Empirical drain sequence curve.

---

## 6. Test Category E: Security and Privilege Tests

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-SEC-01` | Application-Role Direct Table Access Revocation | Automated | `REVOKE ALL ON ALL TABLES` |
| `TEST-SEC-02` | PUBLIC Execute Privilege Revocation | Automated | `REVOKE ALL ON FUNCTION ... FROM PUBLIC` |
| `TEST-SEC-03` | `agentops_queue_admin` Table Access Boundary | Automated | Least-Privilege Relation Verification |
| `TEST-SEC-04` | Sensitive Column UPDATE Privilege Prohibition | Automated | `system_actors` Sensitive Columns |
| `TEST-SEC-05` | `updated_at` Column-Level Privilege Boundary | Automated | `system_actors.updated_at` Permitted |
| `TEST-SEC-06` | Non-Login Role Enforcement | Automated | `NOLOGIN` on `agentops_queue_admin` |
| `TEST-SEC-07` | Unauthorized Caller Execution Denial | Automated | `claim_approval_for_dispatch` Caller Check |
| `TEST-SEC-08` | Direct Table Mutation Prevention | Automated | Application Role Mutation Block |
| `TEST-SEC-09` | RLS Policy Bypass Prevention (`NOBYPASSRLS`) | Automated | `NOBYPASSRLS` Catalog Enforcement |
| `TEST-SEC-10` | SQL Injection & Search Path Integrity | Automated | Hardened `search_path` |

### TEST-SEC-01: Application-Role Direct Table Access Revocation
- **Objective:** Verify that `agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`, and `agentops_worker` have zero direct access to any table.
- **Setup:** Connect as `agentops_dispatcher`.
- **Execution Steps:**
  1. Attempt `SELECT * FROM public.approval_outbox;`.
  2. Attempt `INSERT INTO public.approvals DEFAULT VALUES;`.
- **Expected Result:** Both statements fail immediately with `42501 permission denied for relation`.
- **Failure Condition:** Statement succeeds; any data returned or inserted.
- **Evidence to Capture:** SQLSTATE `42501` error messages for each application role.

### TEST-SEC-02: PUBLIC Execute Privilege Revocation
- **Objective:** Verify that `PUBLIC` cannot execute any AgentOps stored procedure.
- **Setup:** Connect as an unprivileged database user without role grants.
- **Execution Steps:**
  1. Attempt `SELECT * FROM public.claim_approval_for_dispatch('test', 60, NULL);`.
  2. Attempt `SELECT public.create_approval(...);`.
- **Expected Result:** Both calls fail with `42501 permission denied for function`.
- **Failure Condition:** Function executes.
- **Evidence to Capture:** Permission denied exception log.

### TEST-SEC-03: `agentops_queue_admin` Table Access Boundary
- **Objective:** Verify that `agentops_queue_admin` cannot access unrelated security tables.
- **Setup:** Evaluate permissions of `agentops_queue_admin` on `gateway_security_config`, `gateway_attestation_audit_records`, and `approval_results`.
- **Execution Steps:**
  1. Query `has_table_privilege('agentops_queue_admin', 'public.gateway_security_config', 'SELECT')`.
  2. Query `has_table_privilege('agentops_queue_admin', 'public.approval_results', 'SELECT')`.
- **Expected Result:** All return `FALSE`.
- **Failure Condition:** Any returns `TRUE`.
- **Evidence to Capture:** Privilege evaluation query output.

### TEST-SEC-04: Sensitive Column UPDATE Privilege Prohibition
- **Objective:** Verify that `agentops_queue_admin` has zero UPDATE privilege on sensitive actor columns.
- **Setup:** Query `has_column_privilege` for `agentops_queue_admin` on `public.system_actors`.
- **Execution Steps:**
  1. Test columns: `actor_id`, `tenant_id`, `actor_type`, `status`, `public_key_hex`, `assigned_tools`, `created_at`.
- **Expected Result:** Every call returns `FALSE`.
- **Failure Condition:** Any returns `TRUE`.
- **Evidence to Capture:** Column privilege verification table.

### TEST-SEC-05: `updated_at` Column-Level Privilege Boundary
- **Objective:** Verify that `agentops_queue_admin` holds UPDATE privilege strictly on `updated_at`.
- **Setup:** Query `has_column_privilege('agentops_queue_admin', 'public.system_actors', 'updated_at', 'UPDATE')`.
- **Execution Steps:**
  1. Execute query.
- **Expected Result:** Returns `TRUE`.
- **Failure Condition:** Returns `FALSE`.
- **Evidence to Capture:** Query output.

### TEST-SEC-06: Non-Login Role Enforcement
- **Objective:** Verify that no client can authenticate directly as `agentops_queue_admin`.
- **Setup:** Attempt client connection using user `agentops_queue_admin`.
- **Execution Steps:**
  1. Connect via `psql -U agentops_queue_admin`.
- **Expected Result:** Connection rejected: `FATAL: role "agentops_queue_admin" is not permitted to log in`.
- **Failure Condition:** Connection succeeds.
- **Evidence to Capture:** PostgreSQL connection failure log.

### TEST-SEC-07: Unauthorized Caller Execution Denial
- **Objective:** Verify Step 1 caller check in `claim_approval_for_dispatch`.
- **Setup:** Connect as `agentops_worker` or `agentops_scheduler`.
- **Execution Steps:**
  1. Call `public.claim_approval_for_dispatch('inst', 60, NULL);`.
- **Expected Result:** Fails with `UNAUTHORIZED_CALLER: Session role ... is not authorized to claim dispatches` (SQLSTATE `42501`).
- **Failure Condition:** Procedure proceeds past authorization check.
- **Evidence to Capture:** Exact exception message.

### TEST-SEC-08: Direct Table Mutation Prevention
- **Objective:** Verify append-only trigger on `operator_reconciliation_records`.
- **Setup:** Connect as `agentops_db_owner`.
- **Execution Steps:**
  1. Attempt `UPDATE public.operator_reconciliation_records SET notes = 'tampered';`.
  2. Attempt `DELETE FROM public.operator_reconciliation_records;`.
- **Expected Result:** Trigger `trg_reconciliation_append_only` raises `MUTATION_DISALLOWED` (SQLSTATE `42501`).
- **Failure Condition:** Row updated or deleted.
- **Evidence to Capture:** Trigger exception output.

### TEST-SEC-09: RLS Policy Bypass Prevention (`NOBYPASSRLS`)
- **Objective:** Verify that `agentops_queue_admin` and application roles have `NOBYPASSRLS` set.
- **Setup:** Query `pg_roles` for `rolbypassrls`.
- **Execution Steps:**
  1. Check all AgentOps service and application roles.
- **Expected Result:** All roles report `rolbypassrls = false`.
- **Failure Condition:** Any role has bypass privileges.
- **Evidence to Capture:** Catalog dump of `pg_roles`.

### TEST-SEC-10: SQL Injection & Search Path Integrity
- **Objective:** Verify routines operate safely against schema hijacking attempts.
- **Setup:** Create a rogue table or operator in a user-controlled schema.
- **Execution Steps:**
  1. Execute canonical procedures.
- **Expected Result:** Procedures resolve only within `pg_catalog, extensions, pg_temp`. External schemas ignored.
- **Failure Condition:** Hijacked operator or function executed.
- **Evidence to Capture:** Routine execution trace.

---

## 7. Test Category F: Reconciliation and Recovery

| Test ID | Test Name | Execution Mode | Target Component |
|:---|:---|:---:|:---|
| `TEST-REC-01` | Expired Class C Outbox Reconciliation | Automated | `reconcile_expired_class_c_outbox` |
| `TEST-REC-02` | Reconciliation Idempotency | Automated | Repeated Execution Stability |
| `TEST-REC-03` | Active Lease Skip Verification | Automated | Unexpired Lease Protection |
| `TEST-REC-04` | Multi-Batch Reconciliation Execution | Automated | Batch Limiting & Cursor Advance |
| `TEST-REC-05` | Append-Only Audit Ledger Verification | Automated | Reconciliation Audit Record Generation |
| `TEST-REC-06` | Foreign Key Referential Stability | Automated | `ON DELETE RESTRICT` Preservation |
| `TEST-REC-07` | Recovery Post Aborted Claim Transaction | Automated | Zero Poisoning of Next Transaction |
| `TEST-REC-08` | Operator Manual Resolution Boundary | Automated | `resolve_ambiguous_class_c_approval` |

### TEST-REC-01: Expired Class C Outbox Reconciliation
- **Objective:** Verify that expired Class C outbox records are detected and transitioned to `'reconciled'` or `'pending_operator_resolution'`.
- **Setup:** Create Class C outbox record with `claim_lease_expires_at` in the past.
- **Execution Steps:**
  1. Connect as `agentops_scheduler`.
  2. Call `SELECT * FROM public.reconcile_expired_class_c_outbox(50);`.
- **Expected Result:** Outbox record transitioned; reconciliation audit record inserted in `operator_reconciliation_records`.
- **Failure Condition:** Expired record remains unprocessed; audit record missing.
- **Evidence to Capture:** Reconciled outbox and reconciliation records.

### TEST-REC-02: Reconciliation Idempotency
- **Objective:** Verify calling reconciler repeatedly produces zero unintended mutations.
- **Setup:** Execute `TEST-REC-01`.
- **Execution Steps:**
  1. Immediately call `reconcile_expired_class_c_outbox(50)` again.
- **Expected Result:** Returns 0 processed records. Zero state changes.
- **Failure Condition:** Duplicate audit records inserted; re-processing of already reconciled records.
- **Evidence to Capture:** Zero-row result set and audit table count stability.

### TEST-REC-03: Active Lease Skip Verification
- **Objective:** Verify records with active (unexpired) claim leases are never reconciled.
- **Setup:** Insert outbox record with `claim_lease_expires_at = clock_timestamp() + interval '60 seconds'`.
- **Execution Steps:**
  1. Call reconciler.
- **Expected Result:** Record is ignored and retains active claim status.
- **Failure Condition:** Active lease terminated prematurely.
- **Evidence to Capture:** Record status remaining `'claimed'`.

### TEST-REC-04: Multi-Batch Reconciliation Execution
- **Objective:** Verify batch size limiting and multi-batch completion.
- **Setup:** Insert 150 expired outbox records.
- **Execution Steps:**
  1. Call reconciler with `p_batch_size = 50` three times.
- **Expected Result:** Exactly 50 records processed per call. All 150 reconciled after 3 calls.
- **Failure Condition:** Batch size exceeded; partial batch failure.
- **Evidence to Capture:** Per-call processed count.

### TEST-REC-05: Append-Only Audit Ledger Verification
- **Objective:** Verify reconciliation audit record content integrity.
- **Setup:** Successful execution of `reconcile_expired_class_c_outbox`.
- **Execution Steps:**
  1. Query `operator_reconciliation_records`.
- **Expected Result:** Record contains valid `tenant_id`, `outbox_id`, `approval_id`, and `reconciliation_decision`.
- **Failure Condition:** Incomplete audit trail.
- **Evidence to Capture:** Record projection.

### TEST-REC-06: Foreign Key Referential Stability
- **Objective:** Verify that `ON DELETE RESTRICT` prevents accidental deletion of parent records.
- **Setup:** Populated approval with child outbox and assignments.
- **Execution Steps:**
  1. Attempt `DELETE FROM public.approvals WHERE approval_id = ...`.
- **Expected Result:** Rejected with `23503 foreign_key_violation`.
- **Failure Condition:** Cascade delete occurs.
- **Evidence to Capture:** Foreign key violation error.

### TEST-REC-07: Recovery Post Aborted Claim Transaction
- **Objective:** Verify that if client connection dies mid-transaction, PostgreSQL rolls back all locks and next transaction operates normally.
- **Setup:** Client acquires locks in Step 3.2 and suddenly closes socket.
- **Execution Steps:**
  1. Next dispatcher attempts claim on same candidate.
- **Expected Result:** Candidate claimed successfully (locks released on connection drop). Zero dangling locks.
- **Failure Condition:** Candidate permanently locked.
- **Evidence to Capture:** Successful claim by subsequent transaction.

### TEST-REC-08: Operator Manual Resolution Boundary
- **Objective:** Verify `resolve_ambiguous_class_c_approval` can transition an ambiguous outbox record.
- **Setup:** Create outbox in `'pending_operator_resolution'`.
- **Execution Steps:**
  1. Connect as `agentops_db_owner`.
  2. Execute `resolve_ambiguous_class_c_approval` with valid operator evidence.
- **Expected Result:** Outbox marked `'resolved'`; audit justification recorded.
- **Failure Condition:** Resolution fails.
- **Evidence to Capture:** Updated outbox record.

---

## 8. Test Harness Architecture & Automation Orchestration Framework

### 8.1 Isolated Disposable Container Specification
The runtime test harness requires a dedicated, ephemeral container configured as follows:

```yaml
version: '3.8'
services:
  agentops-postgres-test:
    image: postgres:16-bookworm
    container_name: agentops_pg16_disposable_test
    environment:
      POSTGRES_DB: agentops_test
      POSTGRES_USER: agentops_bootstrap
      POSTGRES_PASSWORD: TestBootstrapPassword2026!
      POSTGRES_INITDB_ARGS: "--encoding=UTF8 --lc-collate=C --lc-ctype=C"
    command: >
      postgres
      -c shared_buffers=256MB
      -c max_connections=100
      -c log_lock_waits=on
      -c deadlock_timeout=100ms
      -c log_min_messages=warning
    tmpfs:
      - /var/lib/postgresql/data:rw,noexec,nosuid,size=1024m
    ports:
      - "127.0.0.1:54329:5432"
```

### 8.2 Multi-Connection Barrier Orchestration Pattern
To execute controlled concurrency tests (e.g., `TEST-CON-01`, `TEST-CON-03`, `TEST-CON-07`), the test framework uses Python's `threading.Barrier`:

```python
import threading
import psycopg

def worker_task(barrier, worker_id, results):
    # Establish dedicated database connection
    conn = psycopg.connect("postgresql://agentops_dispatcher:pass@127.0.0.1:54329/agentops_test")
    try:
        # Wait for all worker threads to reach readiness point
        barrier.wait()
        
        # Exact simultaneous execution
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch(%s, 60, 'class_a');", (f"disp-{worker_id}",))
            results[worker_id] = cur.fetchall()
            conn.commit()
    finally:
        conn.close()

def run_concurrent_test(num_workers=10):
    barrier = threading.Barrier(num_workers)
    results = {}
    threads = []
    for i in range(num_workers):
        t = threading.Thread(target=worker_task, args=(barrier, i, results))
        threads.append(t)
        t.start()
    for t in threads:
        t.join()
    return results
```

### 8.3 Test Runner Command Matrix
When authorized by the governance authority, the test suite executes sequentially:

```bash
# 1. Boot ephemeral test container
docker compose -f tests/docker-compose.test.yml up -d

# 2. Wait for healthcheck readiness
docker compose -f tests/docker-compose.test.yml exec agentops-postgres-test pg_isready -U agentops_bootstrap

# 3. Execute Automated Schema & Security Suite (Categories A, B, E)
pytest tests/db/test_schema_and_security.py -v

# 4. Execute Functional Claim & Reconciliation Suite (Categories C, F)
pytest tests/db/test_claim_and_reconciliation.py -v

# 5. Execute Controlled Concurrency & Deadlock Stress Suite (Category D)
python tests/db/orchestrate_concurrency_stress.py --workers 10 --iterations 500

# 6. Teardown and delete disposable container
docker compose -f tests/docker-compose.test.yml down -v
```

---

## 9. Conclusion & Execution Prerequisite Gate

$$\mathbf{TEST\ SUITE\ STATUS:\ PREPARED\ —\ AWAITING\ GOVERNANCE\ COMMISSION}$$

This test plan defines the complete verification envelope for AgentOps Phase 2.5 Track 1. Execution of this suite remains strictly gated pending formal user authorization of the PostgreSQL 16 test harness.


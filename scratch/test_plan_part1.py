# test_plan_part1.py
# Header + Categories A, B, C of Post-Audit-8 Runtime Test Plan

def get_test_plan_part1():
    return r"""# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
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
"""

def main():
    print("test_plan_part1.py ready")

if __name__ == "__main__":
    main()

# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Verification Report (V3.4.8)

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Verification Evidence Classification, Static Analysis Audit, Host Environment Assessment, and 16-Point PostgreSQL Integration Plan  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Executive Summary & Verification Disclosures

### 1.1 Strict Truth-in-Evidence Disclosures
1. **Static SQL & Invariant Verification Status:**
   - **`NOT VERIFIED — STATIC REVIEW FINDINGS RESOLVED BY SPECIFICATION ONLY`**
   - The architectural specifications and SQL definitions in V3.4.8 resolve the static findings (`C45`–`C57`). However, **specifying a contract in documentation does not constitute runtime verification**. Until executed against an active PostgreSQL 14+ engine with concurrent sessions, the implementation remains unverified.
2. **Reconciliation of Historical Test Inventory (73 In-Process Tests):**
   - The reported 73 historical in-process tests (27 unit tests, 46 simulations in `scratch/`) validate baseline cryptographic algorithms and Python mocks. **THEY DO NOT CONSTITUTE VERIFICATION OF V3.4.8 PL/PGSQL PROCEDURES, RLS POLICIES, ASSIGNMENT PROVENANCE, OR CLASS C RECONCILIATION TRANSACTIONS.**
3. **PostgreSQL Database Integration Tests:**
   - **0 EXECUTED. STATUS: NOT EXECUTED — BLOCKED.**
   - No PostgreSQL database engine or Docker daemon is running on the host.
4. **Infrastructure & Network Tests:**
   - **NOT EXECUTED — BLOCKED.** Envoy identity proxy validation, local UNIX domain socket peer mapping, SPIFFE/SPIRE workload SVID issuance, and network firewall policies have not been executed on live infrastructure.
5. **Git Repository Status:**
   - **UNAVAILABLE.** The working directory is not a Git repository (`fatal: not a git repository`). No Git commits, branches, or tags are used or tracked.
6. **Alembic Migration Script Head:**
   - **`881bcb83d7fa (head)` (VERIFIED via `alembic heads`).**
7. **Database Applied Migration Revision:**
   - **UNVERIFIED / NOT CONNECTED.**
8. **Application Codebase Isolation:**
   - **0** files modified under `app/`. **0** test files modified. **0** Alembic migrations created.

---

## 2. Authoritative 16-Point PostgreSQL Integration Verification Plan (V3.4.8)

When a disposable PostgreSQL 14+ test environment with PgBouncer, Envoy, and an mTLS test harness is provisioned, the following 16 test cases must be executed:

### Test Case 1: `SESSION_USER` vs `CURRENT_USER` inside `SECURITY DEFINER`
- **Objective:** Verify that inside `claim_approval_for_dispatch`, `SESSION_USER` evaluates to `agentops_dispatcher` while `CURRENT_USER` evaluates to `agentops_db_owner`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 2: Dispatcher Login Rejection for Unauthorized Database Roles
- **Objective:** Connect as `agentops_runtime`, `agentops_migrator`, `PUBLIC`, and anonymous; call `claim_approval_for_dispatch`. Assert SQLSTATE `42501 (UNAUTHORIZED_CALLER)`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 3: PgBouncer Session Termination & Backend Revocation
- **Objective:** Connect via PgBouncer. Execute `ALTER ROLE agentops_dispatcher NOLOGIN;` and `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = 'agentops_dispatcher';`. Assert existing backend connections terminate and subsequent queries fail.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 4: UNIX Domain Socket Permissions & Peer Authentication
- **Objective:** Mount `/var/run/postgresql` with mode `0770` (group `envoy_access`). Connect as Envoy service account (succeeds) and unauthorized local user (denied `EACCES`).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 5: Failure-State Commit and Rollback Behavior
- **Objective:** In Session A, claim with invalid tenant, assert `status = 'failed'` persists after `COMMIT`. In Session B, call on duplicate item, issue `ROLLBACK`, assert reverts to `pending_claim`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 6: Claim Transaction Crash Recovery
- **Objective:** Acquire locks in claim transaction, simulate client crash (`kill -9`) before `COMMIT`. Assert locks released and row reverts to `pending_claim`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 7A: Parameter Boundary Rejection (Immediate Exception)
- **Objective:** Call `claim_approval_for_dispatch` with `p_lease_duration_seconds = NULL` or `< 10`.
- **Assertion:** Raises SQLSTATE `22023 (INVALID_LEASE_DURATION)` immediately. 0 outbox rows selected; 0 rows modified.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 7B: Row Tamper Detection (Durable Failure State)
- **Objective:** Claim an outbox row containing mismatched `tenant_id`, malformed UUID, or non-object payload.
- **Assertion:** Procedure raises 0 unhandled exceptions; durably updates outbox row to `status = 'failed'` and commits cleanly.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 8: Multi-Transaction Universal Lock Ordering (Deadlock Stress Test)
- **Objective:** Execute 20 concurrent threads running across all 9 transactions following the ascending lock order.
- **Assertion:** 0 deadlocks across 1,000 iterations (zero SQLSTATE `40P01`).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 9: Worker Assignment Provenance & Partial Unique Index
- **Objective:** Call `assign_worker_to_approval()` as `agentops_scheduler`. Attempt concurrent assignment creation for same execution.
- **Assertion:** Partial unique index `uq_active_worker_assignment` prevents duplicate active assignments; old assignment is fenced.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 10: Dynamic Lexical Binding Reconstruction & Bi-Directional Checks
- **Objective:** Test tampered payload with mismatched `tenant_id` or `assigned_worker_id`. Pre-validate relational columns against regexes.
- **Assertion:** Reconstructed bytes match Gateway RFC 8785 byte-for-byte. Tampered values rejected with specific failure reason.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 11: Binary $K_{\text{ext}}$ Idempotency, 4-Hour Retry Cutoff & Conflict
- **Objective:** Test $K_{\text{ext}}$ encoding; claim outbox row older than 4 hours (assert `RETRY_WINDOW_EXPIRED`); simulate provider HTTP 400.
- **Assertion:** Cutoff strictly enforced; duplicate transactions prevented.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 12: Class C Lease Expiration & Assignment Fencing
- **Objective:** Dispatch Class C item; simulate worker crash; allow lease to expire; call `reconcile_expired_class_c_outbox()`.
- **Assertion:** Outbox transitions to `ambiguous_requires_manual_reconciliation`, approval to `ambiguous`, and assignment to `fenced`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 13: Trusted Result Ingestion & Fencing Generation Matching
- **Objective:** Worker A (gen 1) submits result after Worker B claims (gen 2).
- **Assertion:** Worker A's submission is rejected with SQLSTATE `55000 (FENCED_GENERATION_REJECTED)`. Worker B's result succeeds.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 14: Tenant Isolation via Row-Level Security Policies
- **Objective:** Connect as `agentops_runtime` with `agentops.current_tenant = 'tenant-a'`. Attempt `SELECT` or `UPDATE` on Tenant B's rows.
- **Assertion:** 0 rows returned or modified. Cross-tenant access is physically blocked.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 15: Cross-Tenant Worker Impersonation Denial
- **Objective:** Scheduler attempts to assign Worker B (Tenant B) to an approval owned by Tenant A.
- **Assertion:** Stored procedure raises `UNAUTHORIZED_OR_INACTIVE_WORKER` (`42501`).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 16: Ambiguous Class C Manual Resolution Flow
- **Objective:** Call `resolve_ambiguous_class_c_approval` as operator.
- **Assertion:** Transitions approval and outbox to terminal state (`manually_confirmed` or `manually_aborted`); cannot re-enter claim query.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 17: Custom GUC Forgery Negative Test (C58)
- **Objective:** Malicious caller connects as unprivileged role (e.g. `agentops_runtime` or `PUBLIC`) and attempts to spoof dispatcher identity by executing `SET LOCAL agentops.workload_spiffe_id = 'spiffe://agentops.internal/ns/control-plane/sa/dispatcher';` before calling `claim_approval_for_dispatch`.
- **Assertion:** Procedure evaluates `SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'` and raises SQLSTATE `42501 (UNAUTHORIZED_CALLER)` immediately. The forged custom GUC has zero effect on authorization.
- **Status:** **`NOT EXECUTED — BLOCKED`**

---

## 3. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Next Step Requirement:** Moving from specification to a controlled, disposable PostgreSQL verification harness.

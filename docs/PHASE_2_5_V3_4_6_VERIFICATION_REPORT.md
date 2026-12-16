# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Verification Report (V3.4.6)

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Verification Evidence Classification, Static Analysis Audit, Host Environment Assessment, and 12-Point PostgreSQL Integration Plan  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Executive Summary & Verification Disclosures

This report establishes the authoritative verification status for Phase 2.5 Track 1 Security & Integrity Contract V3.4.6.

### 1.1 Strict Truth-in-Evidence Disclosures
1. **Static SQL & Invariant Verification Status:**
   - **`NOT VERIFIED — STATIC REVIEW FINDINGS OPEN`**
   - In accordance with the independent audit findings, static SQL specifications and architectural definitions are not classified as "verified" merely because they have been drafted or reviewed. Until executed against a live PostgreSQL 14+ engine with active multi-session concurrency, the SQL implementation remains unverified.
2. **Reconciliation of Historical Test Inventory (73 In-Process Tests):**
   - The reported 73 historical in-process tests consist of:
     - **27 Unit Tests Total:**
       - **15 RFC 8785 JCS Canonicalization Tests:** 9 test cases in Python (`scratch/test_rfc8785_real_canonicalizer.py`) and 6 test cases in Node.js (`scratch/test_rfc8785_real_canonicalizer.js`).
       - **12 Ed25519 Token Verification Tests:** 12 cryptographic verification and attack scenarios in Node.js (`scratch/test_ed25519_token_verification.js`).
     - **46 In-Process Simulation Tests Total:**
       - 15 PostgreSQL 10+ JSONB constraint simulations (`scratch/test_binding_constraint_check.py`).
       - 14 approval idempotency concurrency simulations (`scratch/test_idempotency_concurrency_simulation.py`).
       - 17 actor and tool lifecycle simulations (`scratch/test_actor_and_tool_concurrency.py`).
   - **CRITICAL DISCLOSURE:** These 73 historical in-process tests validate RFC 8785 algorithms and in-memory mocks. **THEY DO NOT CONSTITUTE VERIFICATION OF THE V3.4.6 DISPATCHER SQL, DYNAMIC BINDING RECOMPUTATION, SYSTEM_ACTORS WORKER AUTHORIZATION, OR DATABASE TRANSACTION SEMANTICS.**
3. **PostgreSQL Database Integration Tests:**
   - **0 EXECUTED. STATUS: NOT EXECUTED — BLOCKED.**
   - No PostgreSQL database engine or Docker daemon is running on the host. Simulated memory locks in Python are NEVER represented as database verification.
4. **Infrastructure & Network Tests:**
   - **NOT EXECUTED — BLOCKED.** Envoy identity proxy validation, local UNIX domain socket peer mapping, SPIFFE/SPIRE workload SVID issuance, and network firewall policies have not been executed on live infrastructure.
5. **Git Repository Status:**
   - **UNAVAILABLE.** The working directory is not a Git repository (`fatal: not a git repository`). No Git commits, branches, or tags are used or tracked.
6. **Alembic Migration Script Head:**
   - **`881bcb83d7fa (head)` (VERIFIED via `alembic heads`).**
7. **Database Applied Migration Revision:**
   - **UNVERIFIED / NOT CONNECTED.** `alembic current` requires an active database connection and cannot execute.
8. **Application Codebase Isolation:**
   - **0** files modified under `app/`. **0** test files modified in V3.4.6. **0** Alembic migrations created or modified.

---

## 2. Evidence Categorization by Verification Domain

```
+─────────────────────────────────────────────────────────────+──────────────────────────────────+─────────────────────────────────────────+
| Verification Domain                                         | Evidence Category                | Current Execution Status                |
+─────────────────────────────────────────────────────────────+──────────────────────────────────+─────────────────────────────────────────+
| 1. Documentation Consistency Checks                         | Static Specification Audit       | VERIFIED (Consistent)                   |
| 2. Static SQL & Invariant Specification                     | Static Semantic Review           | NOT VERIFIED — STATIC REVIEW OPEN       |
| 3. Cryptographic Token & RFC 8785 Algorithms                | In-Process Unit Tests            | HISTORICAL (73 passed; non-evidence)    |
| 4. PostgreSQL Role Privileges & Security Definer Semantics  | Live PostgreSQL Integration      | NOT EXECUTED — BLOCKED                  |
| 5. PgBouncer Pool Identity Preservation                     | Connection Pool Integration      | NOT EXECUTED — BLOCKED                  |
| 6. SPIFFE SVID Validation & mTLS Proxy Mapping              | Infrastructure Integration       | NOT EXECUTED — BLOCKED                  |
| 7. Transaction Failure Durability & Commit/Rollback         | Multi-Session Database Tests     | NOT EXECUTED — BLOCKED                  |
| 8. 12-Field Dynamic Invariant Digest Recomputation          | Stored Function SQL Tests        | NOT EXECUTED — BLOCKED                  |
| 9. Distributed Fencing & Concurrent Generation Rejection    | Multi-Process Concurrency Tests  | NOT EXECUTED — BLOCKED                  |
| 10. External Side-Effect Idempotency & Reconciliation       | Live Provider Mock Tests         | NOT EXECUTED — BLOCKED                  |
+─────────────────────────────────────────────────────────────+──────────────────────────────────+─────────────────────────────────────────+
```

---

## 3. Authoritative 12-Point PostgreSQL Integration Verification Plan (V3.4.6)

When a disposable PostgreSQL 14+ test environment with PgBouncer, Envoy, and an mTLS test harness is provisioned, the following 12 test cases must be executed:

### Test Case 1: `SESSION_USER` vs `CURRENT_USER` inside `SECURITY DEFINER`
- **Objective:** Verify that inside `claim_approval_for_dispatch`, `SESSION_USER` evaluates to the client login role (`agentops_dispatcher`) while `CURRENT_USER` evaluates to the function owner (`agentops_db_owner`).
- **Assertion:** `SESSION_USER = 'agentops_dispatcher'` and `CURRENT_USER = 'agentops_db_owner'`. Ensure `claimed_by_dispatcher_id` receives `agentops_dispatcher`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 2: Dispatcher Login Rejection for Unauthorized Database Roles
- **Objective:** Connect as `agentops_runtime`, `agentops_migrator`, `PUBLIC`, and an anonymous role; call `claim_approval_for_dispatch`.
- **Assertion:** Each unauthorized call raises SQLSTATE `42501 (insufficient_privilege / UNAUTHORIZED_CALLER)`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 3: PgBouncer Pool Identity & Session Revocation
- **Objective:** Test PgBouncer in session mode and transaction mode. Execute `ALTER ROLE agentops_dispatcher NOLOGIN;` and `SELECT pg_terminate_backend(pid);`. Issue PgBouncer `PAUSE` and `KILL`.
- **Assertion:** All active dispatcher sessions and pooled backend connections are terminated immediately. New connection attempts are rejected.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 4: UNIX Domain Socket Permissions & Peer Authentication
- **Objective:** Configure PostgreSQL on `/var/run/postgresql/.s.PGSQL.5432` with permissions `0770` (group `envoy_access`). Connect as the Envoy service account and as an unauthorized local user.
- **Assertion:** Envoy connects successfully via peer auth as `agentops_dispatcher`; unauthorized local user is denied filesystem access (`EACCES`).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 5: Failure-State Commit and Rollback Behavior
- **Objective:** Introduce an outbox record with an invalid `tenant_id`. Call `claim_approval_for_dispatch`. In Session A, issue `COMMIT`. In Session B, call on a duplicate item and issue `ROLLBACK`.
- **Assertion:** Session A durably persists `status = 'failed'` in WAL. Session B rolls back to `pending_claim`, allowing re-claim.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 6: Claim Transaction Crash and Uncertain-Commit Recovery
- **Objective:** Start a claim transaction, acquire row locks, simulate client process crash (`kill -9`), and close socket before `COMMIT`.
- **Assertion:** PostgreSQL detects socket termination, terminates backend transaction, releases row locks, and reverts row to `pending_claim`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 7: Fail-Closed Payload Validation (Edge Cases & Malformed Inputs)
- **Objective:** Call procedure with: (a) non-object JSON payload, (b) missing mandatory keys, (c) malformed UUIDs (`'not-a-uuid'`), (d) malformed SHA-256 hex strings, (e) null fields, (f) float/scientific notation edge cases.
- **Assertion:** Procedure raises 0 unhandled PL/pgSQL exceptions. Outbox is durably updated to `status = 'failed'`, and returns specific `failure_reason` for clean transaction commit.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 8: Multi-Transaction Universal Lock Ordering (Deadlock Freedom)
- **Objective:** Execute 20 concurrent threads running across Dispatch Claim, Operator Revocation, Expiration, and Result Ingestion following strict lock order: `approval_outbox` (1) $\to$ `approvals` (2) $\to$ `approval_results` (3).
- **Assertion:** 0 deadlocks occur across 1,000 iterations (zero SQLSTATE `40P01`).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 9: Multi-Tenant Worker Authorization (`system_actors`)
- **Objective:** Attempt to claim an outbox item where `assigned_worker_id` belongs to: (a) an inactive worker, (b) a worker belonging to Tenant B while approval belongs to Tenant A, (c) a worker not assigned to the requested tool.
- **Assertion:** Stored procedure detects each mismatch, rejects claim, marks outbox as `'failed'`, and logs specific reason (`WORKER_TENANT_MISMATCH`, etc.).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 10: Dynamic Binding & Arguments Digest Recomputation
- **Objective:** Verify that `v_computed_args_digest` is computed directly over `canonical_tool_arguments_utf8` and `v_computed_binding_digest` is computed over the 9-key canonical JSON string.
- **Assertion:** Mismatched arguments or tampered binding fields are rejected as `COMPUTED_ARGUMENTS_DIGEST_MISMATCH` and `COMPUTED_BINDING_DIGEST_MISMATCH`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 11: Provider Idempotency, Retention Expiry & Payload Conflict
- **Objective:** Test $K_{\text{ext}}$ against mock providers: (a) same-key/same-payload within 24h, (b) same-key/different-payload (assert HTTP 400 conflict), (c) retry after 25h (retention expired; assert application blocks retry beyond 4h limit).
- **Assertion:** Provider contracts match Class A and B specifications; duplicate transactions are prevented.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 12: Class C Lease Expiration & Manual Reconciliation Fencing
- **Objective:** Dispatch an execution to a Class C provider. Simulate worker crash before completion. Allow outbox lease to expire. Attempt to re-claim via `claim_approval_for_dispatch`.
- **Assertion:** Stored procedure filters out expired Class C items. Outbox item remains locked or transitions to `ambiguous_requires_manual_reconciliation`; 0 automated re-dispatches occur.
- **Status:** **`NOT EXECUTED — BLOCKED`**

---

## 4. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Gate Justification:** While V3.4.6 completes the technical specification and resolves all twelve review findings (`C21`–`C32`), zero tests have run against a live PostgreSQL engine. Track 1 architecture cannot be approved or transitioned to implementation until an authorized database test harness validates the 12 integration test cases.

# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Verification Report (V3.4.7)

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Verification Evidence Classification, Static Analysis Audit, Host Environment Assessment, and 12-Point PostgreSQL Integration Plan  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Executive Summary & Verification Disclosures

This report establishes the authoritative verification status for Phase 2.5 Track 1 Security & Integrity Contract V3.4.7.

### 1.1 Strict Truth-in-Evidence Disclosures
1. **Static SQL & Invariant Verification Status:**
   - **`NOT VERIFIED — STATIC REVIEW FINDINGS RESOLVED BY SPECIFICATION ONLY`**
   - The architectural specifications and SQL definitions in V3.4.7 resolve the static findings (`C33`–`C44`). However, **specifying a contract in documentation does not constitute runtime verification**. Until executed against an active PostgreSQL 14+ engine with concurrent sessions, the implementation remains unverified.
2. **Reconciliation of Historical Test Inventory (73 In-Process Tests):**
   - The reported 73 historical in-process tests consist of:
     - **27 Unit Tests Total:**
       - **15 RFC 8785 JCS Canonicalization Tests:** 9 test cases in Python (`scratch/test_rfc8785_real_canonicalizer.py`) and 6 test cases in Node.js (`scratch/test_rfc8785_real_canonicalizer.js`).
       - **12 Ed25519 Token Verification Tests:** 12 cryptographic verification and attack scenarios in Node.js (`scratch/test_ed25519_token_verification.js`).
     - **46 In-Process Simulation Tests Total:**
       - 15 PostgreSQL 10+ JSONB constraint simulations (`scratch/test_binding_constraint_check.py`).
       - 14 approval idempotency concurrency simulations (`scratch/test_idempotency_concurrency_simulation.py`).
       - 17 actor and tool lifecycle simulations (`scratch/test_actor_and_tool_concurrency.py`).
   - **CRITICAL DISCLOSURE:** These 73 historical in-process tests validate baseline cryptographic algorithms and Python/Node mocks. **THEY DO NOT CONSTITUTE VERIFICATION OF V3.4.7 DISPATCHER SQL, 5-TABLE LOCK ORDERING, SYSTEM_ACTORS ASSIGNMENT PROVENANCE, OR CLASS C RECONCILIATION TRANSACTIONS.**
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
   - **UNVERIFIED / NOT CONNECTED.** `alembic current` requires an active database connection and cannot execute without a live database service.
8. **Application Codebase Isolation:**
   - **0** files modified under `app/`. **0** test files modified in V3.4.7. **0** Alembic migrations created or modified.

---

## 2. Evidence Categorization by Verification Domain

```
+─────────────────────────────────────────────────────────────+──────────────────────────────────+─────────────────────────────────────────+
| Verification Domain                                         | Evidence Category                | Current Execution Status                |
+─────────────────────────────────────────────────────────────+──────────────────────────────────+─────────────────────────────────────────+
| 1. Documentation Consistency Checks                         | Static Specification Audit       | RESOLVED BY SPECIFICATION               |
| 2. Static SQL & Invariant Specification                     | Static Semantic Review           | RESOLVED BY SPECIFICATION               |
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

## 3. Authoritative 12-Point PostgreSQL Integration Verification Plan (V3.4.7)

When a disposable PostgreSQL 14+ test environment with PgBouncer, Envoy, and an mTLS test harness is provisioned, the following 12 test cases must be executed:

### Test Case 1: `SESSION_USER` vs `CURRENT_USER` inside `SECURITY DEFINER`
- **Objective:** Verify that inside `claim_approval_for_dispatch`, `SESSION_USER` evaluates to the client login role (`agentops_dispatcher`) while `CURRENT_USER` evaluates to the function owner (`agentops_db_owner`).
- **Assertion:** `SESSION_USER = 'agentops_dispatcher'` and `CURRENT_USER = 'agentops_db_owner'`. Ensure `claimed_by_dispatcher_id` receives `agentops_dispatcher`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 2: Dispatcher Login Rejection for Unauthorized Database Roles
- **Objective:** Connect as `agentops_runtime`, `agentops_migrator`, `PUBLIC`, and an anonymous role; call `claim_approval_for_dispatch`.
- **Assertion:** Each unauthorized call raises SQLSTATE `42501 (insufficient_privilege / UNAUTHORIZED_CALLER)`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 3: PgBouncer Pool Identity & Active Session Revocation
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
- **Objective:** Call procedure with: (a) `p_lease_duration_seconds = NULL`, (b) non-object JSON payload, (c) missing mandatory keys, (d) malformed UUIDs (`'not-a-uuid'`), (e) malformed SHA-256 hex strings, (f) characters violating lexical allowlist (`"` or `\`), (g) `v_approval.expires_at = NULL`.
- **Assertion:** Procedure raises 0 unhandled PL/pgSQL exceptions. Outbox is durably updated to `status = 'failed'`, and returns specific `failure_reason` for clean transaction commit.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 8: Multi-Transaction Universal 5-Table Lock Ordering
- **Objective:** Execute 20 concurrent threads running across Dispatch Claim, Operator Revocation, Expiration, Class C Reconciliation, and Result Ingestion following strict lock order: `approval_outbox` (1) $\to$ `approvals` (2) $\to$ `approval_worker_assignments` (3) $\to$ `system_actors` (4) $\to$ `approval_results` (5).
- **Assertion:** 0 deadlocks occur across 1,000 iterations (zero SQLSTATE `40P01`).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 9: Worker Assignment Provenance & Authorization
- **Objective:** Attempt to claim an outbox item where: (a) no active assignment exists in `approval_worker_assignments`, (b) worker belongs to Tenant B, (c) worker is inactive in `system_actors`, (d) worker is not assigned to the tool.
- **Assertion:** Stored procedure detects each condition, rejects claim, marks outbox as `'failed'`, and logs specific reason (`ACTIVE_WORKER_ASSIGNMENT_NOT_FOUND`, etc.).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 10: Dynamic Lexical Binding Reconstruction & Raw Byte Hashing
- **Objective:** Verify that `v_computed_args_digest` is computed directly over `canonical_tool_arguments_utf8` and `v_computed_binding_digest` is computed over the 9-key canonical JSON string using `extensions.digest()`.
- **Assertion:** Computed digests match Gateway RFC 8785 output byte-for-byte. Tampered fields are rejected as `COMPUTED_ARGUMENTS_DIGEST_MISMATCH` and `COMPUTED_BINDING_DIGEST_MISMATCH`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 11: Binary $K_{\text{ext}}$ Idempotency, 4-Hour Retry Cutoff & Payload Conflict
- **Objective:** Test $K_{\text{ext}}$ binary encoding: (a) verify length-prefixing prevents delimiter collisions, (b) claim outbox item older than 4 hours (assert rejected with `RETRY_WINDOW_EXPIRED`), (c) mock provider HTTP 400 on payload conflict.
- **Assertion:** Application retry window is strictly enforced; duplicate transactions are prevented.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 12: Class C Lease Expiration & Dedicated Reconciliation Transaction
- **Objective:** Dispatch an execution to a Class C provider. Simulate worker crash before completion. Allow outbox lease to expire. Call `public.reconcile_expired_class_c_outbox()`.
- **Assertion:** Stored procedure transitions expired Class C records to `ambiguous_requires_manual_reconciliation` and marks approvals as `ambiguous`. `claim_approval_for_dispatch` skips them completely; 0 automated re-dispatches occur.
- **Status:** **`NOT EXECUTED — BLOCKED`**

---

## 4. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Unresolved Findings & Infrastructure Prerequisites:**
  1. Live execution of the 12-point PostgreSQL integration test suite against an active PostgreSQL 14+ engine.
  2. Multi-session concurrency harness verifying 5-table lock ordering under load.
  3. Physical deployment of SPIFFE/SPIRE agent and Envoy UNIX domain socket proxy.
- **Next Step Requirement:** Moving from specification to a controlled, disposable PostgreSQL verification harness to provide runtime verification evidence.

# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Verification Report (V3.4.5)

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Verification Evidence Classification, Static Analysis Audit, Host Environment Assessment, and 12-Point PostgreSQL Integration Plan  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Executive Summary & Strict Verification Disclosures

This report establishes the authoritative verification status for Phase 2.5 Track 1 Security & Integrity Contract V3.4.5.

### 1.1 Strict Truth-in-Evidence Disclosures
1. **Historical In-Process Test Non-Relevance:**
   - Previous turns executed 73 in-process unit/simulation tests (15 RFC 8785 Python + Node.js, 12 Ed25519 token verification, 15 JSONB constraint check simulations, 14 approval idempotency simulations, 17 actor/tool lifecycle simulations).
   - **CRITICAL DISCLOSURE:** These in-process tests validated historical cryptographic canonicalization and in-memory mocks. **THEY DO NOT CONSTITUTE VERIFICATION OF THE V3.4.5 DISPATCHER ARCHITECTURE, PGBOUNCER IDENTITY BINDING, MTLS PROXY VALIDATION, 12-FIELD RECOMPUTED DIGEST INVARIANTS, OR TRANSACTION COMMIT SEMANTICS.**
2. **PostgreSQL Database Integration Tests:**
   - **0 EXECUTED. STATUS: BLOCKED / NOT EXECUTED.**
   - No PostgreSQL database engine or Docker daemon is running on the host. Simulated memory locks in Python are NEVER represented as database verification.
3. **Infrastructure & Network Tests:**
   - **NOT EXECUTED.** Envoy identity proxy validation, SPIFFE/SPIRE workload SVID issuance, `pg_ident.conf` mTLS mapping, and network firewall policies have not been executed on live infrastructure.
4. **Git Repository Status:**
   - **UNAVAILABLE.** The working directory is not a Git repository (`fatal: not a git repository`). No Git commits, branches, or tags are used or tracked.
5. **Alembic Migration Script Head:**
   - **`881bcb83d7fa (head)` (VERIFIED via `alembic heads`).**
6. **Database Applied Migration Revision:**
   - **UNVERIFIED / NOT CONNECTED.** `alembic current` requires an active database connection and cannot execute.
7. **Application Codebase Isolation:**
   - **0** files modified under `app/`. **0** test files modified in V3.4.5. **0** Alembic migrations created or modified.

---

## 2. Evidence Categorization by Verification Domain

```
+─────────────────────────────────────────────────────────────+──────────────────────────────────+────────────────────────────+
| Verification Domain                                         | Evidence Category                | Execution Status           |
+─────────────────────────────────────────────────────────────+──────────────────────────────────+────────────────────────────+
| 1. Documentation Consistency Checks                         | Static Specification Audit       | VERIFIED (Consistent)      |
| 2. Static SQL & Invariant Specification                     | Static Semantic Review           | VERIFIED (SQL Validated)   |
| 3. Cryptographic Token & RFC 8785 Algorithms                | In-Process Unit Tests            | HISTORICAL (73 passed)     |
| 4. PostgreSQL Role Privileges & Security Definer Semantics  | Live PostgreSQL Integration      | NOT EXECUTED — BLOCKED     |
| 5. PgBouncer Pool Identity Preservation                     | Connection Pool Integration      | NOT EXECUTED — BLOCKED     |
| 6. SPIFFE SVID Validation & mTLS Proxy Mapping              | Infrastructure Integration       | NOT EXECUTED — BLOCKED     |
| 7. Transaction Failure Durability & Commit/Rollback         | Multi-Session Database Tests     | NOT EXECUTED — BLOCKED     |
| 8. 12-Field Dynamic Invariant Digest Recomputation          | Stored Function SQL Tests        | NOT EXECUTED — BLOCKED     |
| 9. Distributed Fencing & Concurrent Generation Rejection    | Multi-Process Concurrency Tests  | NOT EXECUTED — BLOCKED     |
| 10. External Side-Effect Idempotency & Reconciliation       | Live Provider Mock Tests         | NOT EXECUTED — BLOCKED     |
+─────────────────────────────────────────────────────────────+──────────────────────────────────+────────────────────────────+
```

---

## 3. Authoritative 12-Point PostgreSQL Integration Verification Plan

When a disposable PostgreSQL 14+ test environment with PgBouncer and an mTLS test harness is provisioned, the following 12 test cases must be executed to achieve database verification:

### Test Case 1: `SESSION_USER` vs `CURRENT_USER` inside `SECURITY DEFINER`
- **Objective:** Verify that inside `claim_approval_for_dispatch`, `SESSION_USER` evaluates to the client login role (`agentops_dispatcher`) while `CURRENT_USER` evaluates to the function owner (`agentops_db_owner`).
- **Assertion:** `SESSION_USER = 'agentops_dispatcher'` and `CURRENT_USER = 'agentops_db_owner'`. Ensure `claimed_by_dispatcher_id` receives `agentops_dispatcher`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 2: Dispatcher Login Rejection for Unauthorized Database Roles
- **Objective:** Connect as `agentops_runtime`, `agentops_migrator`, `PUBLIC`, and an anonymous role; call `claim_approval_for_dispatch`.
- **Assertion:** Each unauthorized call raises SQLSTATE `42501 (insufficient_privilege / UNAUTHORIZED_CALLER)`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 3: PgBouncer Connection-Pool Identity Behavior
- **Objective:** Configure PgBouncer in Session Pooling and Transaction Pooling modes with client certificate forwarding.
- **Assertion:** Verify whether `SESSION_USER` is preserved across transactions or bound to the physical pool user. Assert application code cannot execute `SET SESSION AUTHORIZATION`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 4: Certificate Identity Validation and Role Mapping
- **Objective:** Configure `pg_hba.conf` with `cert clientcert=verify-full map=spiffe_dispatcher_map` and `pg_ident.conf`. Present certificates with matching CN, mismatched CN, and expired validity.
- **Assertion:** Matching CN establishes connection as `agentops_dispatcher`; mismatched or expired certs fail TLS handshake.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 5: Failure-State Commit and Rollback Behavior
- **Objective:** Introduce an outbox record with an invalid `tenant_id`. Call `claim_approval_for_dispatch`. In Session A, issue `COMMIT`. In Session B, call on a duplicate item and issue `ROLLBACK`.
- **Assertion:** Session A durably persists `status = 'failed'` in WAL. Session B rolls back to `pending_claim`, allowing re-claim.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 6: Claim Transaction Crash and Uncertain-Commit Recovery
- **Objective:** Start a claim transaction, acquire row locks, simulate client process crash (`kill -9`), and close socket before `COMMIT`.
- **Assertion:** PostgreSQL detects socket termination, terminates backend transaction, releases row locks, and reverts row to `pending_claim`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 7: Full 12-Field Execution-Binding Mismatch Rejection
- **Objective:** Sequentially corrupt each of the 12 fields (e.g., alter `action_id`, tamper with `tool_arguments`, alter contract digest).
- **Assertion:** Stored procedure dynamically detects each mismatch, dynamically recomputes the SHA-256 argument digest, marks outbox as `'failed'`, and returns the specific mismatch reason.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 8: Concurrent Claim and Cancellation (Lock Order Deadlock Freedom)
- **Objective:** Run 10 concurrent threads: 5 threads claiming via `claim_approval_for_dispatch` (`FOR UPDATE SKIP LOCKED`) and 5 threads revoking approvals (`outbox` $\to$ `approvals` lock order).
- **Assertion:** 0 deadlocks occur (zero SQLSTATE `40P01`). All operations either claim or cancel cleanly.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 9: Stale Assignment-Generation Rejection
- **Objective:** Claim an outbox item under Generation 1. Allow lease to expire (2s). Second worker claims under Generation 2. First worker attempts to commit results presenting Generation 1.
- **Assertion:** Result Ingestion rejects submission with `FENCED_GENERATION_REJECTED` (0 rows updated in outbox).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 10: Worker Restart and Duplicate Delivery Recovery
- **Objective:** Dispatch envelope to worker. Kill worker process immediately after tool process spawns. Simulate pod restart without persistent disk. Re-deliver envelope.
- **Assertion:** Stateless worker evaluates outbox lease / active generation, detects new lease, and executes safely with stable $K_{\text{ext}}$.
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 11: External Action Success Followed by Result-Persistence Failure
- **Objective:** Worker executes tool against mock Class A provider (HTTP 200). Result Ingestion database is temporarily unreachable. Worker re-attempts submission.
- **Assertion:** Database receives submission upon recovery; unique index `uq_approval_results_execution` accepts initial result and deduplicates subsequent retries idempotently (`HTTP 200 OK`).
- **Status:** **`NOT EXECUTED — BLOCKED`**

### Test Case 12: Provider Idempotency and Ambiguous-Outcome Reconciliation
- **Objective:** Simulate network drop during tool invocation against Class A (Stripe mock), Class B (GitHub mock), and Class C (non-idempotent mock).
- **Assertion:** Class A queries GET status API with $K_{\text{ext}}$ before retrying. Class B re-submits with identical $K_{\text{ext}}$. Class C terminates retries and marks record `AMBIGUOUS_REQUIRES_MANUAL_RECONCILIATION`.
- **Status:** **`NOT EXECUTED — BLOCKED`**

---

## 4. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Gate Justification:** While V3.4.5 provides a complete and hardened technical specification addressing all 20 review findings (`C01`–`C20`), zero tests have run against a live PostgreSQL engine. Track 1 architecture cannot be approved or transitioned to implementation until an authorized database test harness validates the 12 integration test cases.

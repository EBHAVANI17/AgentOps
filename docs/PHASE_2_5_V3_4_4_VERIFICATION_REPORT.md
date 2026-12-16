# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Verification Report (V3.4.4)

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Verification Evidence Classification, Automated Test Audit, and Host Environment Assessment for V3.4.4  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Executive Summary & Verification Classification

This verification report documents the testing and audit evidence for Phase 2.5 Track 1 Security & Integrity Contract V3.4.4.

### 1.1 Strict Truth-in-Evidence Disclosures
1. **Existing In-Process Automated Tests (73 Passing Tests):**
   - **27 Unit Tests:** 15 RFC 8785 JCS canonicalization tests (Python + Node.js) and 12 Ed25519 token verification and attack scenarios. All 27 passed.
   - **46 Simulation Tests:** 15 PostgreSQL 10+ binding check constraint simulations, 14 approval idempotency deduplication simulations, and 17 actor/tool lifecycle and external key stability simulations. All 46 passed.
   - **CRITICAL SCOPE LIMITATION:** These 73 in-process tests validate RFC 8785 canonicalization, EdDSA cryptographic parsing, and in-memory logic. **THEY DO NOT CONSTITUTE VERIFICATION OF THE V3.4.4 DISPATCHER AUTHENTICATION (`SESSION_USER`), DURABLE POISON-PILL RECORDING, THREE-TIER FENCING, OR POSTGRESQL PRIVILEGES.**
2. **PostgreSQL Database Integration Tests:**
   - **0 EXECUTED. STATUS: BLOCKED / NOT EXECUTED.**
   - No PostgreSQL database engine or Docker daemon is running on the host. Simulated memory locks in Python are NEVER represented as database verification.
3. **Infrastructure Tests:**
   - **NOT EXECUTED.** SPIFFE/SPIRE workload identity, mTLS certificate mapping (`pg_ident.conf`), and subnet firewall isolation have not been executed on live infrastructure.
4. **Git Availability & Source Tracking:**
   - **UNAVAILABLE.** The working directory is not a Git repository (`fatal: not a git repository`). Source integrity is not trackable via Git in this environment.
5. **Alembic Migration Script Head:**
   - **`881bcb83d7fa (head)` (VERIFIED via `alembic heads`).**
6. **Database Applied Migration Revision:**
   - **UNVERIFIED / NOT CONNECTED.** `alembic current` requires an active database connection and cannot execute.
7. **Application Codebase Isolation:**
   - **0** files modified under `app/`. **0** test files modified in V3.4.4. **0** Alembic migrations created or modified.

---

## 2. In-Process Test Execution Audit

```
+------------------------------------------------------+--------------+-----------+--------+--------+-------------------------+
| Test Suite File                                      | Test Type    | Functions | Passed | Failed | Execution Status        |
+------------------------------------------------------+--------------+-----------+--------+--------+-------------------------+
| scratch/test_rfc8785_real_canonicalizer.py           | Unit Test    | 1         | 9      | 0      | PASSED                  |
| scratch/test_rfc8785_real_canonicalizer.js           | Unit Test    | 1         | 6      | 0      | PASSED                  |
| scratch/test_ed25519_token_verification.js           | Unit Test    | 1         | 12     | 0      | PASSED                  |
| scratch/test_binding_constraint_check.py             | Simulation   | 1         | 15     | 0      | PASSED                  |
| scratch/test_idempotency_concurrency_simulation.py   | Simulation   | 1         | 14     | 0      | PASSED                  |
| scratch/test_actor_and_tool_concurrency.py           | Simulation   | 4         | 17     | 0      | PASSED                  |
+------------------------------------------------------+--------------+-----------+--------+--------+-------------------------+
| TOTAL IN-PROCESS VERIFICATION                        |              | 9         | 73     | 0      | ALL 73 PASSED           |
+------------------------------------------------------+--------------+-----------+--------+--------+-------------------------+
| scratch/test_track1_db_invariants.sql                | Database     | N/A       | 0      | 0      | BLOCKED (No PG Engine)  |
+------------------------------------------------------+--------------+-----------+--------+--------+-------------------------+
```

### 2.1 Detailed Breakdown of In-Process Suites
- **Python RFC 8785 JCS Suite (`test_rfc8785_real_canonicalizer.py`):** 9 test cases verifying key sorting, ECMAScript number serialization, Unicode preservation, real-world arguments, IEEE 754 boundaries, Astral character sorting, duplicate key rejection, and control character escapes. All 9 passed.
- **Node.js RFC 8785 JCS Suite (`test_rfc8785_real_canonicalizer.js`):** 6 test cases verifying normative Vectors 1-5 and Astral code-unit sorting in Node.js runtime. All 6 passed.
- **Ed25519 Token Verification Suite (`test_ed25519_token_verification.js`):** 12 test cases verifying valid EdDSA tokens, algorithm substitution rejection (`none`, `HS256`), unknown keys, revoked keys, expired tokens, invalid issuer, invalid audience, mismatched actor, mismatched binding digest, mismatched arguments digest, and corrupted signature bytes. All 12 passed.
- **Binding Check Constraint Simulation (`test_binding_constraint_check.py`):** 15 test cases simulating PostgreSQL 10+ JSONB subtraction and type checks. All 15 passed.
- **Approval Idempotency Simulation (`test_idempotency_concurrency_simulation.py`):** 14 test cases simulating thread-safe deduplication, divergent parameter conflict detection, and expiry boundaries. All 14 passed.
- **Actor Concurrency & Tool Lifecycle Suite (`test_actor_and_tool_concurrency.py`):** 4 test functions executing 17 test cases across actor deactivation serialization (2), actor shape exclusivity (4), tool deprecation and disablement (7), and stable external idempotency keys across retries (4). All 17 passed.

---

## 3. Evidence Classification by Architectural Domain

| Architectural Domain | Current Evidence Level | Status | Notes |
| :--- | :--- | :--- | :--- |
| **RFC 8785 JCS Serialization** | Automated Unit Tests (Python & Node.js) | **VERIFIED** | 15 passing tests across all boundary vectors. |
| **Ed25519 Token Verification** | Automated Unit Tests (Node.js `crypto`) | **VERIFIED** | 12 passing attack and tamper scenarios. |
| **JSONB Constraint Logic** | Python Simulation (Exact SQL simulation) | **SIMULATED** | 15 passing checks; requires real PG for syntax. |
| **Idempotency Deduplication** | Python Multi-Threaded Simulation | **SIMULATED** | 14 passing checks; requires real PG row locks. |
| **External Idempotency Key Stability** | Python Unit Test (Domain separated hash) | **VERIFIED** | 4 passing checks; attempt number excluded. |
| **Dispatcher Authentication via SESSION_USER** | Specification & Architecture Contract | **PROPOSED** | Requires Phase 2.5 migration & live PostgreSQL. |
| **Durable In-Band Failure Recording** | Specification & Architecture Contract | **PROPOSED** | Requires active PostgreSQL engine to verify commit. |
| **12-Point Relational Binding Verification** | Specification & Architecture Contract | **PROPOSED** | Requires active PostgreSQL engine to verify row locks. |
| **Three-Tier Fencing Semantics** | Specification & Architecture Contract | **PROPOSED** | Requires multi-process distributed runtime. |
| **Durable Deduplication Architecture** | Specification & Architecture Contract | **PROPOSED** | Requires multi-container integration environment. |
| **PostgreSQL Table DAC Enforcement** | Specification & Role Matrix | **BLOCKED** | Requires provisioned PostgreSQL 14+ engine. |
| **Table Owner `FORCE RLS` Bypass Denial**| Specification & SQL DDL | **BLOCKED** | Requires active PostgreSQL engine to verify. |
| **Multi-Session `SKIP LOCKED` Serialization**| Specification & Stored Procedure | **BLOCKED** | Requires concurrent TCP database clients. |

---

## 4. Future PostgreSQL Integration Verification Plan

When a disposable PostgreSQL 14+ test environment is provisioned, the following 10 integration test cases in `scratch/test_track1_db_invariants.sql` must be executed:

1. **Table DAC Denial for Workers:** Connect as unprivileged worker role and assert `SELECT * FROM public.approvals;` raises SQLSTATE `42501 (insufficient_privilege)`.
2. **Table DAC Denial for Outbox:** Assert unprivileged roles cannot `INSERT` or `UPDATE` on `public.approval_outbox`.
3. **Dispatcher Authentication (`SESSION_USER`):** Connect as `agentops_runtime` and call `claim_approval_for_dispatch`. Assert it raises `UNAUTHORIZED_CALLER` (`42501`). Connect as `agentops_dispatcher` and assert call succeeds.
4. **Relational Equality & Durable Poison-Pill Recording:** Modify `tenant_id` in `approval_outbox` to diverge from `approvals`. Call `claim_approval_for_dispatch` and assert it returns `outbox_status = 'failed'` and commits durably without transaction rollback.
5. **Dispatcher Atomic Claim (`FOR UPDATE SKIP LOCKED`):** Connect two concurrent sessions calling `claim_approval_for_dispatch`. Assert Session 1 claims the pending outbox row, and Session 2 returns empty with zero lock blocking.
6. **Claim Lease Expiration & Fencing Token:** Claim an outbox row with a 2-second lease. Sleep 3 seconds. Assert Session 2 successfully re-claims the item with `assignment_generation = 2`.
7. **Approval State Synchronization (Revocation):** Concurrently revoke an approval row. Assert `claim_approval_for_dispatch` detects `status != 'approved'`, marks outbox as `'cancelled'`, and emits no envelope.
8. **Table Owner `FORCE RLS` Enforcement:** Enable RLS and `FORCE ROW LEVEL SECURITY`. Query as table owner with a mismatched tenant context and verify that 0 rows are returned.
9. **Search Path Containment:** Create a temporary table `public.approvals` as an unprivileged user. Execute the definer procedure and assert it resolves strictly to `public.approvals`.
10. **Transaction Rollback Atomicity on Parameter Failure:** Force an unhandled error inside a claim transaction (e.g. invalid lease duration). Assert that all state modifications roll back completely.

---

## 5. Review Decision & Gate Assessment

- **Current Decision:** **`HOLD — NOT APPROVED YET`**
- **Justification:** While V3.4.4 completes the technical specification and resolves all reported findings (`C09`–`C14`), 0 PostgreSQL integration tests have been executed on a live database engine. Track 1 cannot be approved until live PostgreSQL validation is completed in an authorized environment.
- **Track 2 & Track 3 Gate:** Strictly blocked until Track 1 architecture is formally approved.

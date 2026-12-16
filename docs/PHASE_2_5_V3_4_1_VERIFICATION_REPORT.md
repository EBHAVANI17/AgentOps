# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Verification Report (V3.4.1)

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** In-Process Unit Tests, Concurrency Simulations, and Host Environment Audit for V3.4.1

---

## 1. Executive Summary & Verification Classification

This verification report documents the execution results and host audit for the Phase 2.5 Track 1 Security & Integrity Contract V3.4.1.

To maintain strict truth-in-evidence standards:
1. **In-Process Unit Tests & Simulations:** **73 test cases executed across 6 isolated suites. 73 PASSED, 0 FAILED.**
2. **PostgreSQL Integration Tests:** **0 EXECUTED. STATUS: BLOCKED / NOT EXECUTED (No live PostgreSQL engine provisioned on host).**
3. **Git Availability & Source Tracking:** **UNAVAILABLE.** The workspace directory is not initialized as a Git repository (`fatal: not a git repository`). Git-based status and file tree integrity are reported as unverified via Git.
4. **Alembic Migration Script Head:** **`881bcb83d7fa (head)` (VERIFIED via `alembic heads`).**
5. **Database-Applied Migration Revision:** **UNVERIFIED / NOT CONNECTED.** `alembic current` requires an active connection to PostgreSQL, which is not running.
6. **Application Codebase Isolation:** **0** files modified under `app/`. **0** Alembic migrations created or modified. **0** test files modified in V3.4.1.

---

## 2. Test Execution Breakdown by Suite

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

---

## 3. Detailed Results of In-Process Suites

### 3.1 Suite 1: Python RFC 8785 (JCS) Canonicalizer (`scratch/test_rfc8785_real_canonicalizer.py`)
- **Classification:** Unit Test (Pure Python Standard Library).
- **Executed Test Cases:** 9. **Passed:** 9. **Failed:** 0.
- **Detailed Assertions:**
  1. Vector 1 (Key sorting, whitespace elimination): `PASS`
  2. Vector 2 (ECMAScript number serialization, $-0 \to 0$): `PASS`
  3. Vector 3 (Unicode escaping, solidus preservation): `PASS`
  4. Vector 4 (Real-world tool argument payload): `PASS`
  5. Vector 5 (IEEE 754 exponential notation boundaries: $1\text{e-}7, 1\text{e-}6, 1\text{e}20, 1\text{e}21$): `PASS`
  6. Non-BMP UTF-16 code-unit key sorting (Astral characters): `PASS`
  7. Duplicate key rejection (RFC 8785 requirement): `PASS`
  8. Control character escapes ($\backslash\text{u0001}, \backslash\text{u0002}, \backslash\text{u001f}, \backslash\text{t}, \backslash\text{n}$): `PASS`
  9. Non-finite number rejection ($\text{NaN}, +\infty, -\infty$): `PASS`

### 3.2 Suite 2: Node.js RFC 8785 (JCS) Canonicalizer (`scratch/test_rfc8785_real_canonicalizer.js`)
- **Classification:** Unit Test (Node.js runtime).
- **Executed Test Cases:** 6. **Passed:** 6. **Failed:** 0.
- **Detailed Assertions:**
  1. Normative Vector 1: `PASS`
  2. Normative Vector 2: `PASS`
  3. Normative Vector 3: `PASS`
  4. Normative Vector 4: `PASS`
  5. Normative Vector 5: `PASS`
  6. Non-BMP UTF-16 code-unit key sorting: `PASS`

### 3.3 Suite 3: Ed25519 Token Verification & Attack Suite (`scratch/test_ed25519_token_verification.js`)
- **Classification:** Unit Test (Node.js `crypto` module).
- **Executed Test Cases:** 12. **Passed:** 12. **Failed:** 0.
- **Authoritative Configuration:**
  - Audience: `agentops-worker-runtime`
  - Header Type: `agentops-tool-auth+jwt`
  - Header Algorithm: `EdDSA` (Protected header contains no `crv` parameter)
  - Key ID: `kms-gw-key-2026-v1`
- **Detailed Assertions:**
  1. Valid Ed25519 token verification: `PASS`
  2. Algorithm substitution (`alg: none` rejected with `ALGORITHM_SUBSTITUTION_REJECTED`): `PASS`
  3. Algorithm substitution (`alg: HS256` rejected with `ALGORITHM_SUBSTITUTION_REJECTED`): `PASS`
  4. Unknown Key ID (`kms-gw-key-unknown-999` rejected with `KEY_NOT_FOUND`): `PASS`
  5. Revoked Key ID (`kms-gw-key-2026-revoked` rejected with `KEY_REVOKED`): `PASS`
  6. Expired token (`exp` in past rejected with `TOKEN_EXPIRED`): `PASS`
  7. Invalid issuer (`evil-gateway` rejected with `INVALID_ISSUER`): `PASS`
  8. Invalid audience (`other-service` rejected with `INVALID_AUDIENCE`): `PASS`
  9. Actor identity tampering (`actor_id` mismatch rejected with `ACTOR_MISMATCH`): `PASS`
  10. Tampered execution binding digest (rejected with `BINDING_DIGEST_MISMATCH`): `PASS`
  11. Tampered tool arguments digest (rejected with `ARGUMENTS_DIGEST_MISMATCH`): `PASS`
  12. Tampered cryptographic signature bytes (rejected with `INVALID_SIGNATURE`): `PASS`

### 3.4 Suite 4: PostgreSQL 10+ Binding Check Constraint Simulation (`scratch/test_binding_constraint_check.py`)
- **Classification:** Simulation (Python test harness simulating SQL check constraint logic).
- **Executed Test Cases:** 15. **Passed:** 15. **Failed:** 0.
- **Detailed Assertions:**
  1. Valid 12-key envelope matching relational columns: `PASS (Result: True)`
  2. Missing required key (`target_resource` omitted): `PASS (Result: False)`
  3. Additional key present (`extra: exploit`): `PASS (Result: False)`
  4. Non-object JSONB (array type): `PASS (Result: False)`
  5. SQL NULL binding value: `PASS (Result: False)`
  6. JSON null value (`tool_arguments_digest: null`): `PASS (Result: False)`
  7. Numeric value instead of string (`binding_version: 1`): `PASS (Result: False)`
  8. Boolean value instead of string (`binding_version: true`): `PASS (Result: False)`
  9. Relational mismatch (binding `tenant_id` $\ne$ relational `tenant_id`): `PASS (Result: False)`
  10. Relational mismatch (binding `requesting_actor_id` $\ne$ relational `requesting_agent_id`): `PASS (Result: False)`
  11. Relational mismatch (binding `execution_id` $\ne$ relational `execution_id`): `PASS (Result: False)`
  12. Relational mismatch (binding `tool_version` $\ne$ relational `tool_version`): `PASS (Result: False)`
  13. Malformed UUID in `tenant_id` (`not-a-uuid` rejected): `PASS (Result: False)`
  14. Malformed UUID in `execution_id` (`invalid-exec-uuid` rejected): `PASS (Result: False)`
  15. Malformed UUID in `action_id` (`action-uuid-123` rejected): `PASS (Result: False)`

### 3.5 Suite 5: Idempotency Concurrency & Expiry Simulation (`scratch/test_idempotency_concurrency_simulation.py`)
- **Classification:** Simulation (Python multi-threaded memory mock).
- **Executed Test Cases:** 14. **Passed:** 14. **Failed:** 0.
- **Detailed Assertions:**
  1. Initial approval creation: `PASS`
  2. Identical request deduplication: `PASS`
  3. Divergent execution ID conflict rejection: `PASS`
  4. Divergent requesting actor conflict rejection: `PASS`
  5. Divergent expiry conflict rejection: `PASS`
  6. Divergent max_retries conflict rejection: `PASS`
  7. Divergent arguments digest conflict rejection: `PASS`
  8. Divergent binding digest conflict rejection: `PASS`
  9. Unrelated unique constraint isolation (`approvals_pkey` violation): `PASS`
  10. Existing consumed approval returned without recreation: `PASS`
  11. Existing expired approval returned without resurrection: `PASS`
  12. Expiry ordering (retry with $<60\text{s}$ remaining succeeds for identical record): `PASS`
  13. New approval with $<60\text{s}$ expiry rejected with `INVALID_EXPIRY`: `PASS`
  14. NULL-safe `IS DISTINCT FROM` divergence detection: `PASS`

### 3.6 Suite 6: Actor Concurrency & Tool Lifecycle Suite (`scratch/test_actor_and_tool_concurrency.py`)
- **Classification:** Simulation (Python multi-threaded memory mock).
- **Executed Test Cases:** 17 across 4 test functions. All 17 Passed.
- **Detailed Breakdown:**
  - `test_actor_concurrency_ordering`: 2 test cases (Ordering A, Ordering B), 2 passed.
  - `test_actor_shape_invariants`: 4 test cases (system valid, system w/ agent_id, agent w/ sys_id, unknown type), 4 passed.
  - `test_tool_lifecycle_invariants`: 7 test cases (active, disabled create, disabled claim, dep null grace, dep valid grace, dep expired grace, retired), 7 passed.
  - `test_external_idempotency_key_stability`: 4 test cases (key stability across 3 attempts, diff exec id, diff call id, metadata isolation), 4 passed.

---

## 4. Host Environment & Database Audit

### 4.1 PostgreSQL Integration Tests: BLOCKED
- **Test Script:** `scratch/test_track1_db_invariants.sql` (9-point integration suite).
- **Status:** **BLOCKED / NOT EXECUTED.**
- **Reason:** No live PostgreSQL service or Docker daemon is running on the host.
- **Reporting Invariant:** Simulated behavior in Python/Node.js is NEVER represented as PostgreSQL database verification.

### 4.2 Git Repository Status: UNAVAILABLE
- **Command:** `git status`
- **Exit Code:** `1`
- **Output:** `fatal: not a git repository (or any of the parent directories): .git`
- **Disclosure:** Working directory is not a Git repository. Source-file tracking via Git is reported as unverified.

### 4.3 Alembic Migration Audit
- **Command 1 (`alembic heads`):** Exit Code `0`, Output: `881bcb83d7fa (head)`.
- **Command 2 (`alembic current`):** **UNVERIFIED / NOT CONNECTED.** Cannot execute without an active database connection.

---

## 5. Review Decision

**Overall Status:** `READY FOR INDEPENDENT REVIEW`  
**Current Review State:** `HOLD — NOT APPROVED YET`  
**Outstanding Gate:** Formal approval of V3.4.1 specification, followed by live execution of `scratch/test_track1_db_invariants.sql` against an isolated PostgreSQL 14+ engine.

# AgentOps Phase 2.5 — Track 1 V3.4.8 Finding Traceability Matrix
## Traceability Matrix for Findings C01–C57 and Attack Scenarios ATT-01–ATT-18

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Traceability Matrix for V3.4.8 Security Controls, Binding Invariants, and Isolation Guarantees  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Master Finding Traceability Matrix (C01–C57)

| Finding ID | Severity | Root Cause in Prior Specification | V3.4.8 Corrective Specification | Architecture Section | Required Evidence | Current Status | Remaining Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C01–C44** | **High/Crit** | Initial worker access, unescaped JSON, generation leaks, lease holes. | Fully resolved in V3.4.3–V3.4.7; verified and hardened in V3.4.8. | Sections 1–10 | Stored procedures & unit test suites. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires live PostgreSQL engine. |
| **C45** | **Critical** | Binding reconstruction did not compare payload vs relational `tenant_id` and `worker_id`; did not pre-validate relational columns. | Added bi-directional comparison of all 9 fields and pre-validated relational column values against allowlist regexes. | Section 2.1–2.3, 10 | Byte-for-byte cross-validation tests. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C46** | **Critical** | Worker assignment table lacked uniqueness constraint, scheduler verification procedure, and generation validation. | Added partial unique index `uq_active_worker_assignment`, authored `assign_worker_to_approval()` procedure. | Section 3.1–3.2, 10 | Assignment lifecycle integration test. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C47** | **Critical** | Ingestion fencing showed only generation comparison snippet; lacked trusted boundary, signature check, and atomic transition. | Authored complete `ingest_approval_result()` procedure verifying role, generation, worker identity, and result digest. | Section 4 | Ingestion authentication & race test. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C48** | **Critical** | Class C reconciliation updated outbox/approvals but left assignment active; batch size unvalidated. | Atomically fences assignment (`status = 'fenced'`) and validates batch size between 1 and 500. | Section 5 | Multi-row batch reconciliation test. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C49** | **Critical** | RLS policies, ownership bootstrap, and role execution privileges were described in prose without executable SQL. | Authored executable role bootstrap, non-login ownership, RLS policies, and `PUBLIC` revokes. | Section 6 | Cross-tenant negative access test suite. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C50** | **High** | Declared lock hierarchy omitted assignment creation, worker deactivation, and foreign key locks. | Formulated universal 9-transaction inventory covering all write paths in ascending order. | Section 7 | Multi-session concurrency test harness. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** | Requires active multi-session harness. |
| **C51** | **High** | Worker assignment remained active after Class C operation expired and transitioned to ambiguous. | Reconcile procedure transitions assignment to `fenced` under row lock. | Section 5 | Class C post-expiry assignment check. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C52** | **High** | $K_{\text{ext}}$ binary encoding lacked executable code and test vectors. | Provided Python 3 canonical implementation and test vectors with raw 32-byte digest representation. | Section 8.1–8.2 | Cross-language test vector execution. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Application runtime test. |
| **C53** | **High** | Retry cutoff assumed provider retention without defining conflict recovery. | Specified HTTP 400 conflict recovery and enforced strict 4-hour cutoff in SQL. | Section 8.1, 10 | Idempotency conflict boundary test. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Application runtime test. |
| **C54** | **High** | Envoy SPIFFE SVID was not securely bound to individual database sessions. | Defined Envoy proxy injecting `SET LOCAL agentops.workload_spiffe_id` per authenticated session. | Section 9 | Envoy SPIFFE audit log verification. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** | Requires SPIRE and Envoy deployment. |
| **C55** | **High** | UNIX socket deployment topology was ambiguous across container/Pod boundaries. | Clarified co-located container topology inside PostgreSQL Server Pod sharing emptyDir with mode `0770`. | Section 9 | Container filesystem permission check. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** | Host environment infrastructure test. |
| **C56** | **High** | Test Case 3 claimed NOLOGIN immediately terminates active sessions without backend termination. | Corrected test assertion to include explicit `pg_terminate_backend` and PgBouncer pool draining. | Verification Report | PgBouncer session termination test. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** | Requires live PgBouncer harness. |
| **C57** | **High** | Test Case 7 conflated argument exception with durable failure persistence. | Split into Test 7A (argument validation raises immediate exception) and Test 7B (tampered payload persists failure). | Verification Report | Boundary and null-value fuzzing tests. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C58** | **Critical** | Custom GUC (`agentops.workload_spiffe_id`) is caller-settable and cannot serve as trusted cryptographic identity. | Eliminated all reliance on custom GUCs for authorization. Authorization anchored strictly to `SESSION_USER` via socket peer authentication; added negative forgery test (Test 17). | Architecture Section 9, Verification Test 17 | GUC forgery negative test suite. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |

---

## 2. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Application Modifications:** `0` files modified under `app/`.
- **Database Modifications:** `0` Alembic migrations created/executed.
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until independent review accepts V3.4.8 architecture and authorizes disposable harness integration testing.

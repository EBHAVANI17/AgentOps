# AgentOps Phase 2.5 — Track 1 Revision 1.10 Test Matrix (V3.4.10)
## Unified 77-Test Canonical Inventory, Execution Alias Cross-Walk, and Evidence Status

**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Canonical Domain Catalog (Domains A through G), Two-Way Execution Alias Traceability, Arithmetic Reconciliation, and Static vs. Dynamic Execution Status  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Truth-in-Evidence Governance

In **Revision 1.10**, the test matrix maintains complete truth-in-evidence governance across all 77 test cases, updating domain descriptions and acceptance criteria to match the Revision 1.10 architectural remediations:
- **Outbox-First Subtransaction Queue Claim:** `TC-CONCURRENCY-01` and `TC-CONCURRENCY-02` assert the Outbox-First claim protocol, `SAVEPOINT sv_dispatch_claim`, parent `NOWAIT`, and immediate release of the outbox lock on `55P03` contention.
- **Four-Band Queue Priority & Anti-Starvation:** `TC-CONCURRENCY-03` asserts the four-band priority ordering and 120s aging promotion.
- **Deep Schema Verifier Assertions:** `TC-INFRA-01` through `TC-INFRA-10` assert the 60 synchronized assertions matching Section 5 DDL (`fk_outbox_composite`, `uq_execution_generation`, `uq_results_execution`), canonical decompiled check constraints (13 approval states, 11 outbox states), ordered index key columns array, and negative drift scenarios `TC-DRIFT-01..06`.

### Strict Execution Governance
- **Canonical Test Suite:** Exactly **77 tests**:
  $$\mathbf{77\text{ Total Tests}} = 58\text{ PostgreSQL (TC-PG-01..58)} + 14\text{ Static (TC-STAT-01..14)} + 2\text{ Redis (TC-REDIS-01..02)} + 3\text{ Live KMS (TC-LIVE-01..03)}$$
- **Executed & Confirmed:** All 14 static tests (`TC-STAT-01` through `TC-STAT-14`) have been executed offline via Python reference tools and codebase analysis. All 14 pass.
- **Specified & Blocked:** All 58 PostgreSQL tests (`TC-PG-01` through `TC-PG-58`), 2 Redis tests (`TC-REDIS-01..02`), and 3 Live tests (`TC-LIVE-01..03`) are formally specified with inputs, actions, expected SQLSTATEs, and acceptance criteria. However, because PostgreSQL, Redis, and live environments remain **NOT AUTHORIZED**, they are strictly marked **NOT EXECUTED — BLOCKED PENDING HARNESS AUTHORIZATION**. Zero runtime test passes are claimed.

---

## 2. Canonical Domain Inventory Summary (77 Tests)

| Domain ID | Domain Description | Test Count | Canonical Range | Primary Focus |
|:---|:---|:---:|:---|:---|
| **Domain A** | Cryptographic Attestation & Replay | 14 | `TC-CRYPTO-01` to `TC-CRYPTO-14` | Gateway HMAC, Nonce Replay Barrier, Preimage Encoding |
| **Domain B** | Result Lifecycle & Idempotency | 13 | `TC-LIFECYCLE-01` to `TC-LIFECYCLE-13` | Result Ingestion, Idempotent Creation, Generation Invalidation |
| **Domain C** | Concurrency & Lease Lifecycle | 10 | `TC-CONCURRENCY-01` to `TC-CONCURRENCY-10` | Outbox-First Subtransaction Claim, Monotonic Locking, Four-Band Priority |
| **Domain D** | State Transition Safety | 8 | `TC-STATE-01` to `TC-STATE-08` | Terminal State Immutability, Append-Only Trigger Enforcers |
| **Domain E** | Privilege & Multi-Tenant RLS | 13 | `TC-PRIV-01` to `TC-PRIV-13` | Fail-Closed RLS, BYPASSRLS Explicit Tenant Predicates |
| **Domain F** | Infrastructure & Catalog Verifier | 10 | `TC-INFRA-01` to `TC-INFRA-10` | 60 Deep Drift Assertions, Canonical Checks, Ordered Index Keys, Baseline Integrity |
| **Domain G** | Key Lifecycle & Secret Management | 9 | `TC-CRYPTO-KEY-01` to `TC-CRYPTO-KEY-09` | 32-Byte Secret Hex Validation, Constant-Time Comparison |
| **TOTAL** | **Canonical Test Suite** | **77** | **Domains A through G** | **Comprehensive Full-Spectrum Contract Coverage** |

---

## 3. Master Two-Way Traceability Cross-Walk Matrix (77 Tests)

| # | Canonical Domain ID | Execution Alias | Target Component / Stored Procedure | Execution Harness / Environment | Status |
|:---:|:---|:---|:---|:---|:---:|
| 1 | `TC-CRYPTO-01` | `TC-STAT-01` | Gateway HMAC-SHA256 Vector 1 (Standard) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 2 | `TC-CRYPTO-02` | `TC-STAT-02` | Gateway HMAC-SHA256 Vector 2 (Empty Args) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 3 | `TC-CRYPTO-03` | `TC-STAT-03` | Gateway HMAC-SHA256 Vector 3 (Unicode Payload) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 4 | `TC-CRYPTO-04` | `TC-STAT-04` | Gateway HMAC-SHA256 Vector 4 (Special Chars) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 5 | `TC-CRYPTO-05` | `TC-PG-01` | `gateway_attestation_audit_records` Ingestion | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 6 | `TC-CRYPTO-06` | `TC-PG-02` | Attestation Nonce Uniqueness (`uq_gateway_audit_tenant_nonce`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 7 | `TC-CRYPTO-07` | `TC-PG-03` | Delimiter-Safe Preimage Framing (`encode_length_prefixed_bytes`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 8 | `TC-CRYPTO-08` | `TC-PG-04` | Gateway Attestation HMAC Verification (`42501`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 9 | `TC-CRYPTO-09` | `TC-PG-05` | Attestation Linkage to `approval_id` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 10 | `TC-CRYPTO-10` | `TC-PG-06` | Replay Timestamp Expiration (`clock_timestamp() - 300s`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 11 | `TC-CRYPTO-11` | `TC-PG-07` | Inactive Gateway Key Rejection (`KEY_STATUS_REVOKED`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 12 | `TC-CRYPTO-12` | `TC-REDIS-01` | External Redis/Valkey Atomic Nonce Barrier (`SETNX`) | Hybrid Redis/Valkey Harness | SPECIFIED — BLOCKED |
| 13 | `TC-CRYPTO-13` | `TC-REDIS-02` | Redis Failover Replay Quarantine Window | Hybrid Redis/Valkey Harness | SPECIFIED — BLOCKED |
| 14 | `TC-CRYPTO-14` | `TC-PG-08` | Dual-Layer Replay Barrier Fallback Ledger | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 15 | `TC-LIFECYCLE-01` | `TC-PG-09` | `create_approval()` Idempotent Re-play (Exact Match) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 16 | `TC-LIFECYCLE-02` | `TC-PG-10` | `create_approval()` Digest Mismatch Conflict (`40901`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 17 | `TC-LIFECYCLE-03` | `TC-PG-11` | Inactive Requester Actor Rejection (`42501`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 18 | `TC-LIFECYCLE-04` | `TC-PG-12` | Unauthorized Actor Role Rejection (`42501`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 19 | `TC-LIFECYCLE-05` | `TC-PG-13` | Payload Size Limit Check (`1048576` bytes / `54000`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 20 | `TC-LIFECYCLE-06` | `TC-PG-14` | Worker Execution Idempotent Result Replay | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 21 | `TC-LIFECYCLE-07` | `TC-PG-15` | Worker Execution Result Payload Conflict (`40902`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 22 | `TC-LIFECYCLE-08` | `TC-PG-16` | Missing Worker Assignment Result Rejection (`40401`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 23 | `TC-LIFECYCLE-09` | `TC-PG-17` | Superseded Worker Generation Result Invalidation (`40903`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 24 | `TC-LIFECYCLE-10` | `TC-PG-18` | Worker Identity Mismatch Result Rejection (`42502`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 25 | `TC-LIFECYCLE-11` | `TC-PG-19` | Append-Only Enforcement on `approval_results` Mutation | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 26 | `TC-LIFECYCLE-12` | `TC-PG-20` | Dual Outbox Creation Idempotency | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 27 | `TC-LIFECYCLE-13` | `TC-PG-57` | Reconciliation Audit Append-Only Immutability | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 28 | `TC-CONCURRENCY-01` | `TC-PG-21` | Outbox-First Claim Protocol: Outbox L3 `SKIP LOCKED` then Approvals L2 `NOWAIT` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 29 | `TC-CONCURRENCY-02` | `TC-PG-22` | Subtransaction Savepoint Rollback (`55P03` on parent releases outbox lock; 0 leaked locks) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 30 | `TC-CONCURRENCY-03` | `TC-PG-23` | Four-Band Priority Ordering & 120s Aging Anti-Starvation Promotion | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 31 | `TC-CONCURRENCY-04` | `TC-PG-24` | `assign_worker_to_approval()` Worker Serialization | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 32 | `TC-CONCURRENCY-05` | `TC-PG-25` | Worker Lease Expiration & Re-Assignment Race | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 33 | `TC-CONCURRENCY-06` | `TC-PG-26` | Inactive Worker Assignment Rejection (`status = 'suspended'`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 34 | `TC-CONCURRENCY-07` | `TC-PG-27` | Multi-Worker Outbox Contention (10 Concurrent Claimants) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 35 | `TC-CONCURRENCY-08` | `TC-PG-28` | Zero Deadlock (`40P01`) Under Concurrent Claim & Assign | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 36 | `TC-CONCURRENCY-09` | `TC-PG-29` | Missing Worker Dual-State Transition to Failed (`AUDIT-REV16-06`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 37 | `TC-CONCURRENCY-10` | `TC-PG-56` | Bidirectional Deadlock Stress Test (Claim vs Assign vs Reconcile) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 38 | `TC-STATE-01` | `TC-PG-30` | Terminal State Immutability: Approved Cannot Transition to Pending | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 39 | `TC-STATE-02` | `TC-PG-31` | Terminal State Immutability: Rejected Cannot Transition to Claimed | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 40 | `TC-STATE-03` | `TC-PG-32` | Terminal State Immutability: Completed Outbox Cannot Be Re-Claimed | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 41 | `TC-STATE-04` | `TC-PG-33` | Terminal State Immutability: Failed Outbox Requires Operator Override | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 42 | `TC-STATE-05` | `TC-PG-34` | Audit Log Append-Only: Direct `UPDATE` Blocked on `gateway_attestation_audit_records` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 43 | `TC-STATE-06` | `TC-PG-35` | Audit Log Append-Only: Direct `DELETE` Blocked on `gateway_attestation_audit_records` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 44 | `TC-STATE-07` | `TC-PG-36` | Reconciliation Log Append-Only: Direct `UPDATE` Blocked | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 45 | `TC-STATE-08` | `TC-PG-37` | Reconciliation Log Append-Only: Direct `DELETE` Blocked | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 46 | `TC-PRIV-01` | `TC-PG-38` | Cross-Tenant Read Isolation on `approvals` (Tenant A vs Tenant B) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 47 | `TC-PRIV-02` | `TC-PG-39` | Cross-Tenant Write Isolation on `approvals` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 48 | `TC-PRIV-03` | `TC-PG-40` | Cross-Tenant Read Isolation on `approval_outbox` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 49 | `TC-PRIV-04` | `TC-PG-41` | Cross-Tenant Write Isolation on `approval_outbox` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 50 | `TC-PRIV-05` | `TC-PG-42` | Cross-Tenant Isolation on `approval_worker_assignments` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 51 | `TC-PRIV-06` | `TC-PG-43` | Cross-Tenant Isolation on `approval_results` | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 52 | `TC-PRIV-07` | `TC-PG-44` | Fail-Closed RLS: Empty Tenant Context Denies All Access (`42501`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 53 | `TC-PRIV-08` | `TC-PG-45` | Missing Tenant Context Denies All Access (`42501`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 54 | `TC-PRIV-09` | `TC-PG-46` | Malformed Tenant UUID Rejection (`22P02`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 55 | `TC-PRIV-10` | `TC-PG-47` | `FORCE ROW LEVEL SECURITY` Prevents Table Owner Bypass | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 56 | `TC-PRIV-11` | `TC-PG-48` | `agentops_scheduler` Role Cannot Bypass RLS Without Context | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 57 | `TC-PRIV-12` | `TC-PG-49` | BypassRLS Role Explicit Tenant Predicate Enforcement (`AUDIT-REV15-02`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 58 | `TC-PRIV-13` | `TC-PG-50` | `agentops_worker` Least Privilege (Cannot Access `system_actors`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 59 | `TC-INFRA-01` | `TC-STAT-11` | Schema Verifier: 60 Deterministic Catalog Assertions Validation | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 60 | `TC-INFRA-02` | `TC-STAT-12` | Composite Foreign Key Verification (`fk_outbox_composite`, etc.) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 61 | `TC-INFRA-03` | `TC-STAT-13` | Canonical Decompiled Check Constraint Expression Verification | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 62 | `TC-INFRA-04` | `TC-STAT-14` | Partial Index Ordered Key Column Array Verification (`idx.indkey`) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 63 | `TC-INFRA-05` | `TC-PG-51` | Schema Verifier Drift Detection: Dropped Critical Column (`70001`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 64 | `TC-INFRA-06` | `TC-PG-52` | Schema Verifier Drift Detection: Invalid Column Datatype (`70001`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 65 | `TC-INFRA-07` | `TC-PG-53` | Schema Verifier Drift Detection: Missing Composite FK (`70001`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 66 | `TC-INFRA-08` | `TC-PG-54` | Schema Verifier Drift Detection: Missing Unique Constraint (`70001`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 67 | `TC-INFRA-09` | `TC-PG-55` | Schema Verifier Drift Detection: Permissive Check Constraint (`70001`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 68 | `TC-INFRA-10` | `TC-PG-58` | Schema Verifier Drift Detection: Disabled RLS Policy (`70001`) | Disposable PostgreSQL Harness | SPECIFIED — BLOCKED |
| 69 | `TC-CRYPTO-KEY-01` | `TC-STAT-05` | Gateway Secret 32-Byte Raw / 64-Hex Length Validation | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 70 | `TC-CRYPTO-KEY-02` | `TC-STAT-06` | Gateway Secret Character Set Validation (Valid Hex) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 71 | `TC-CRYPTO-KEY-03` | `TC-STAT-07` | Gateway Secret Entropy Quality Validation (Min 3.5 bits/byte) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 72 | `TC-CRYPTO-KEY-04` | `TC-STAT-08` | Key Status Enum Validation (`active`, `rotated`, `revoked`) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 73 | `TC-CRYPTO-KEY-05` | `TC-STAT-09` | Constant-Time HMAC Signature Comparison (`compare_digest`) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 74 | `TC-CRYPTO-KEY-06` | `TC-STAT-10` | Key Version Increment Validation (`version >= 1`) | Static Offline / Python stdlib | **EXECUTED — PASS** |
| 75 | `TC-CRYPTO-KEY-07` | `TC-LIVE-01` | Cloud KMS Dynamic Key Fetching & Decryption | Live Cloud KMS Environment | SPECIFIED — BLOCKED |
| 76 | `TC-CRYPTO-KEY-08` | `TC-LIVE-02` | Cloud KMS In-Flight Key Rotation | Live Cloud KMS Environment | SPECIFIED — BLOCKED |
| 77 | `TC-CRYPTO-KEY-09` | `TC-LIVE-03` | Cloud KMS Immediate Revocation Barrier | Live Cloud KMS Environment | SPECIFIED — BLOCKED |

---

## 4. Arithmetic Reconciliation Summary

- **Total Canonical Tests:** Exactly **77**.
- **PostgreSQL Specification Tests:** Exactly **58** (`TC-PG-01` through `TC-PG-58`).
- **Static Executed Tests:** Exactly **14** (`TC-STAT-01` through `TC-STAT-14`).
- **Redis External Tests:** Exactly **2** (`TC-REDIS-01` through `TC-REDIS-02`).
- **Live Cloud KMS Tests:** Exactly **3** (`TC-LIVE-01` through `TC-LIVE-03`).
- **Sum Verification:**
  $$58 + 14 + 2 + 3 = 77 \quad \text{[EXACT MATCH]}$$
- **Execution Status Breakdown:**
  - **Executed & Passed:** 14 (100% of static offline tests)
  - **Specified & Blocked:** 63 (100% of PostgreSQL, Redis, and Live harness tests)

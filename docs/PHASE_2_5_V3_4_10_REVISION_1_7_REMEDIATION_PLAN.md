# AgentOps Phase 2.5 — Track 1 Revision 1.7 Remediation Plan (V3.4.10)
## Architectural, Cryptographic, Concurrency, and Schema Alignment Remediation Plan

**Document Version:** 1.7 (Remediation Candidate — Pending Independent Static Re-Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.7 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)`  
**Scope:** Remediation of Audit Findings `AUDIT-REV16-01` through `AUDIT-REV16-06`  
**Execution Boundary:** Static Specification Only (0 modifications under `app/`, `tests/`, `migrations/`; 0 live DDL/DML; 0 containers; 0 Git modifications)  

---

## 1. Executive Summary & Governance Baseline

Following the independent adversarial audit of **AgentOps Phase 2.5 V3.4.10 Revision 1.6**, Track 1 was placed on **HOLD — REMEDIATION REQUIRED** due to six identified specification and concurrency defects. 

This document defines the formal engineering remediation plan to advance the specification to **Revision 1.7 Candidate**.

### Strict Governance Rules
1. **Architecture Freeze:** Architecture version remains strictly `V3.4.10 — FROZEN`. Any modification to architecture version numbers is prohibited.
2. **Track Status:** Track 1 remains `HOLD — PENDING INDEPENDENT RE-AUDIT`. Tracks 2 and 3 remain `BLOCKED`.
3. **Execution Gate:** PostgreSQL, Redis, and Valkey runtime test harnesses remain `NOT AUTHORIZED`. All verifications in this phase are static specification analyses and offline cryptographic evaluations.
4. **Migration Baseline:** The migration lineage remains strictly anchored at Phase 2.4 head `881bcb83d7fa (head)`.

---

## 2. Root Cause Analysis & Remediation Strategy (Findings 01–06)

### 2.1 AUDIT-REV16-01: Lock Inversion, Invalid Column, and Missing Grant in `reconcile_expired_class_c_outbox`

#### A. Root Cause Analysis
1. **Lock Inversion ($\mathbf{L3} \to \mathbf{L2}$):** In Revision 1.6, `reconcile_expired_class_c_outbox` executed a cursor query on `public.approval_outbox` with `FOR UPDATE SKIP LOCKED` (acquiring Level 3 locks), and subsequently inside the loop executed an `UPDATE public.approvals` (acquiring Level 2 locks). This inverted the universal monotonic locking hierarchy ($\mathbf{L2} \to \mathbf{L3}$), forming an immediate circular wait-for dependency (`40P01`) against `assign_worker_to_approval` and `ingest_approval_result`.
2. **Invalid Column Reference:** Line 1396 of the SQL contract queried `WHERE is_active = true` on `public.approval_worker_assignments`. The schema for `approval_worker_assignments` defines `status TEXT NOT NULL CHECK (status IN ('active', 'fenced', 'expired', 'completed', 'failed'))` and contains no `is_active` column, resulting in runtime fatal error `ERROR: 42703: column "is_active" does not exist`.
3. **Permission Bricking:** Procedure header enforced `SESSION_USER = 'agentops_scheduler'`, but the DDL granted `EXECUTE` solely to `agentops_dispatcher, agentops_runtime`. Consequently, `agentops_scheduler` received `42501 (permission denied for function)`, while authorized execution grantees failed the internal `SESSION_USER` check.

#### B. Proposed Remediation
1. **Monotonic Locking ($\mathbf{L2} \to \mathbf{L3} \to \mathbf{L4}$):**
   - Stage 1: Non-locking candidate discovery cursor reads candidate identifiers `(outbox_id, approval_id, tenant_id)` with standard MVCC snapshot isolation (`LIMIT p_batch_size`).
   - Stage 2: Within an explicit subtransaction savepoint per candidate, acquire the parent `approvals` row lock FIRST via `SELECT * FROM public.approvals WHERE approval_id = r.approval_id AND tenant_id = r.tenant_id FOR UPDATE SKIP LOCKED`. If busy or absent, raise `70001 (CANDIDATE_SKIPPED)` and roll back savepoint.
   - Secure child `approval_outbox` row lock SECOND via `SELECT * FROM public.approval_outbox WHERE outbox_id = r.outbox_id AND tenant_id = r.tenant_id AND status IN ('claimed', 'dispatched') AND claim_lease_expires_at < clock_timestamp() FOR UPDATE SKIP LOCKED`.
   - Secure child `approval_worker_assignments` row lock THIRD via `SELECT * FROM public.approval_worker_assignments WHERE approval_id = r.approval_id AND tenant_id = r.tenant_id AND status = 'active' FOR UPDATE`.
2. **Column Reference Correction:** Query `WHERE status = 'active'` and update expired assignment to `status = 'expired'`.
3. **Grant Correction:** Add explicit grant: `GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler, agentops_dispatcher, agentops_runtime;`.

---

### 2.2 AUDIT-REV16-02: DDL Constraint Naming and Schema Verifier Synchronization

#### A. Root Cause Analysis
1. In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, enumeration check constraints on `approvals`, `approval_outbox`, and `operator_reconciliation_records` were declared inline without explicit constraint names. PostgreSQL assigned default system identifiers (e.g. `approvals_status_check`).
2. The schema verifier `verify_schema_drift()` checked `information_schema.check_constraints` for explicit constraint names (`chk_approval_status`, `chk_outbox_status`, `chk_reconciliation_event_type`, `chk_resolution_decision`).
3. Discrepancies existed between unique/foreign key constraint names in table DDL and the verifier assertions:
   - DDL: `fk_outbox_approval_composite`, `uq_outbox_tenant_approval`, `uq_approval_results_execution`.
   - Verifier: `fk_outbox_composite`, `uq_outbox_approval`, `uq_results_execution`.
4. As a result, running `verify_schema_drift()` on a pristine schema reported false positive schema drift across 7 checks.

#### B. Proposed Remediation
1. Explicitly declare named constraints in table DDL:
   - `CONSTRAINT chk_approval_status CHECK (status IN ('pending', 'approved', 'claimed', 'executing', 'completed', 'failed', 'rejected', 'expired', 'revoked', 'ambiguous', 'ambiguous_reconciliation_required', 'manually_resolved_confirmed', 'manually_resolved_aborted'))`
   - `CONSTRAINT chk_outbox_status CHECK (status IN ('pending_claim', 'claimed', 'dispatched', 'completed', 'failed', 'cancelled', 'expired', 'ambiguous_timeout_hold', 'ambiguous_requires_manual_reconciliation', 'manually_resolved_confirmed', 'manually_resolved_aborted'))`
   - `CONSTRAINT chk_reconciliation_event_type CHECK (event_type IN ('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation'))`
   - `CONSTRAINT chk_resolution_decision CHECK (resolution_decision IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired'))`
   - `CONSTRAINT chk_actor_type CHECK (actor_type IN ('scheduler', 'worker', 'operator'))`
   - `CONSTRAINT chk_actor_status CHECK (status IN ('active', 'suspended', 'revoked'))`
   - `CONSTRAINT chk_assignment_status CHECK (status IN ('active', 'fenced', 'expired', 'completed', 'failed'))`
   - `CONSTRAINT chk_result_status CHECK (result_status IN ('succeeded', 'failed', 'rejected'))`
2. Harmonize unique and foreign key identifiers across DDL and `verify_schema_drift()`:
   - Standardize on `uq_outbox_approval`, `uq_results_execution`, and `fk_outbox_composite`.
3. Verify that all 60 verifier assertions have 100% exact character-for-character alignment with the DDL.

---

### 2.3 AUDIT-REV16-03: Head-of-Line Queue Starvation in `claim_approval_for_dispatch`

#### A. Root Cause Analysis
In Revision 1.6, Stage 1 discovery used a snapshot query bounded by `LIMIT 5`:
```sql
SELECT o.outbox_id, o.tenant_id, o.approval_id, o.execution_id
FROM public.approval_outbox o
...
ORDER BY o.tenant_id ASC, o.approval_id ASC
LIMIT 5
```
Under concurrent dispatcher execution ($\ge 5$ workers), all workers snapshot the same 5 head-of-line candidate records. When Worker 1 acquires candidate 1, Workers 2..5 encounter subtransaction skips (`70001`) on candidate 1. If the top 5 candidates are being processed or locked by workers, subsequent dispatchers exhaust all 5 candidates in their snapshot and return empty (`0 rows`), starving pending work items 6+ even when completely idle and eligible.

#### B. Proposed Remediation
1. Expand the candidate discovery window from `LIMIT 5` to `LIMIT 100`.
2. Candidates are ordered deterministically by `o.tenant_id ASC, o.approval_id ASC`.
3. In Stage 2, workers attempt monotonic lock acquisition under subtransaction savepoints (`BEGIN ... EXCEPTION WHEN SQLSTATE '70001' ... END`).
4. On acquiring a successful claim, the worker immediately executes `EXIT;` and returns the claimed row, keeping transaction duration minimal ($\approx 1\text{ms}$).
5. Under high concurrency, concurrent workers smoothly scan past busy head items within the 100-item discovery pool and claim subsequent available items without starving the queue.

---

### 2.4 AUDIT-REV16-04: False Dispatch Audit Trail Claim Correction

#### A. Root Cause Analysis
Section 4.5 of `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` and the Revision 1.6 remediation report stated:
> *"The audit record in public.gateway_attestation_audit_records (or approval_audit_log) is inserted in the exact same transaction as the approval_outbox status update."*
In reality, the 8-table schema contains no `approval_audit_log`, and `gateway_attestation_audit_records` is strictly populated during gateway approval creation for nonce replay tracking. No audit insert occurs during `claim_approval_for_dispatch`.

#### B. Proposed Remediation
1. Explicitly document operational state mutation semantics: `claim_approval_for_dispatch` updates `public.approval_outbox` and `public.approvals` in-place within an atomic transaction.
2. Remove all false claims regarding dispatch audit row insertion from specifications and delivery reports.
3. Clarify that audit trails for dispatch lifecycle are tracked via the outbox state machine (`claimed_by_dispatcher_id`, `claim_lease_expires_at`, `dispatch_attempt`) and recorded in `operator_reconciliation_records` only when an operator override or Class C timeout occurs.

---

### 2.5 AUDIT-REV16-05: Test Inventory Arithmetic Reconciliation

#### A. Root Cause Analysis
1. Narrative in the Revision 1.6 report stated `"56 tests (TC-PG-01..58)"`. The numeric range `01..58` contains 58 tests.
2. Section 2 of `PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md` retained the obsolete header `(73 Enumerated Test Cases)` from Revision 1.4, while Section 3 enumerated 77 canonical tests across Domains A through G.

#### B. Proposed Remediation
1. Reconcile all documents to the authoritative 77-test suite:
   $$\text{Total Test Suite} = 58\text{ PostgreSQL (TC-PG-01..58)} + 14\text{ Static (TC-STAT-01..14)} + 2\text{ Redis (TC-REDIS-01..02)} + 3\text{ Live (TC-LIVE-01..03)} = 77\text{ Tests}$$
2. Standardize Domain and Alias cross-walks so that canonical IDs (`TC-CRYPTO-*`, `TC-LIFECYCLE-*`, etc.) map 1-to-1 to execution aliases.
3. Clearly classify test execution status: 14 static tests executed and confirmed; 63 runtime tests specified and blocked pending authorized test harnesses.

---

### 2.6 AUDIT-REV16-06: Dual-Entity State Synchronization on Missing Worker Assignment

#### A. Root Cause Analysis
In `claim_approval_for_dispatch`, if an active worker assignment was missing for an approved outbox row, line 1848 transitioned `approval_outbox.status = 'failed'`, but left `approvals.status` untouched as `'approved'`. This created an inconsistent split-brain state where the parent approval remained approved while its child outbox was marked permanently failed.

#### B. Proposed Remediation
Ensure atomic dual-entity failure transitions:
```sql
IF NOT FOUND THEN
    -- Atomic corruption transition across parent and child
    UPDATE public.approval_outbox
    SET status = 'failed',
        failure_reason = 'ACTIVE_WORKER_ASSIGNMENT_MISSING',
        updated_at = clock_timestamp()
    WHERE outbox_id = v_outbox.outbox_id
      AND tenant_id = v_tenant_id;

    UPDATE public.approvals
    SET status = 'failed',
        updated_at = clock_timestamp()
    WHERE approval_id = v_outbox.approval_id
      AND tenant_id = v_tenant_id;

    ...
END IF;
```

---

## 3. Implementation Schedule & Deliverable Mapping

| Deliverable File | Primary Content & Purpose | Status |
|:---|:---|:---:|
| `PHASE_2_5_V3_4_10_REVISION_1_7_REMEDIATION_PLAN.md` | Strategic root-cause analysis and remediation design | Complete |
| `PHASE_2_5_V3_4_10_REVISION_1_7_CORRECTED_SQL_CONTRACT.md` | Authoritative DDL and stored procedures with fixes 01–03, 06 | Complete |
| `PHASE_2_5_V3_4_10_REVISION_1_7_SCHEMA_VERIFIER_CONTRACT.md` | Authoritative 60-assertion schema verifier function | Complete |
| `PHASE_2_5_V3_4_10_REVISION_1_7_TEST_MATRIX.md` | Unified 77-test catalog and execution status | Complete |
| `PHASE_2_5_V3_4_10_REVISION_1_7_REMEDIATION_REPORT.md` | Final delivery report, closure matrix, and SHA-256 manifest | Complete |

---

## 4. Verification Protocol (Static Review Only)

1. **SQL Syntax & Parser Verification:** All modified DDL and PL/pgSQL procedures are statically checked against PostgreSQL 16 grammar.
2. **Lock Order Static Tracing:** Every procedure path is traced to ensure monotonic progression $\mathbf{L0} \to \mathbf{L1} \to \mathbf{L2} \to \mathbf{L3} \to \mathbf{L4} \to \mathbf{L5} \to \mathbf{L6}$.
3. **Catalog Assertion Cross-Check:** Every assertion in `verify_schema_drift()` is evaluated against the table DDL to guarantee zero false positives.
4. **Cryptographic Parity Check:** Python reference implementations re-verify HMAC-SHA256 test vectors.
5. **No Runtime Execution:** PostgreSQL, Redis, and Valkey containers remain completely uninvoked.

# build_part5.py
# Sections 13 - 15 of Audit 7 Report

def get_part5():
    return r"""## 13. Forensic Findings with Exact Evidence

### 13.1 Finding AUDIT7-01 (CRITICAL)
- **Finding ID:** `AUDIT7-01`
- **Finding Title:** Missing Base Table `SELECT` Privilege on `public.system_actors` for Routine Owner `agentops_queue_admin`
- **Severity Classification:** **CRITICAL** (Runtime Dispatch Blocker / Unhandled SQLSTATE 42501)
- **Target Files & Line Numbers:**
  - `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`: Lines 93–99 and Lines 2050–2056
  - `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`: Lines 93–99 and Lines 2050–2056
  - `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md`: Section 2

#### Exact Code Evidence
In Section 4 (lines 93–99):
```sql
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;

-- Narrow table grants for agentops_queue_admin (AUDIT-REV13-02: queue operations only)
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;
```

In Section 13 (lines 2050–2056 and 2202):
```sql
            -- Step 3.5: Non-Blocking System Worker Verification (Level 5 FOR SHARE NOWAIT) (FINDING-02)
            SELECT * INTO v_worker
            FROM public.system_actors
            WHERE actor_id = v_assignment.assigned_worker_id
              AND tenant_id = v_tenant_id
              AND actor_type = 'worker'
              AND status = 'active'
            FOR SHARE NOWAIT;
...
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;
```

#### Forensic Reconstruction & Impact
1. `claim_approval_for_dispatch` is declared with `SECURITY DEFINER` and owned by `agentops_queue_admin`.
2. Under PostgreSQL kernel execution rules, base table permissions for all relation access within a `SECURITY DEFINER` routine are evaluated against the routine's **owner** (`agentops_queue_admin`), not the caller (`agentops_dispatcher`).
3. While `agentops_queue_admin` was granted `SELECT, UPDATE` on `approval_outbox`, `approvals`, and `approval_worker_assignments`, it was **never granted `SELECT` on `public.system_actors`**.
4. In Step 3.5, the routine executes `SELECT * INTO v_worker FROM public.system_actors ...`.
5. PostgreSQL's executor evaluates table permissions prior to Row-Level Security policy evaluation. Because `agentops_queue_admin` lacks `SELECT` on `system_actors`, PostgreSQL immediately halts execution with:
   $$\mathbf{ERROR:\ permission\ denied\ for\ relation\ system\_actors\ (SQLSTATE\ 42501)}$$
6. Because the exception handler at line 2086 is strictly narrowed:
   `EXCEPTION WHEN lock_not_available THEN`
   The `42501` exception is **unhandled**. It immediately rolls back the subtransaction and the entire transaction.
7. **Result:** Every single candidate claim that successfully passes Steps 3.1–3.4 will crash at Step 3.5. Zero approvals can ever be dispatched.

#### Static Sufficiency & Required Remediation
- **Static Sufficiency:** Static whole-contract privilege analysis is 100% sufficient to prove this defect.
- **Required Remediation:** Add `GRANT SELECT ON public.system_actors TO agentops_queue_admin;` to Section 4 of the canonical SQL contract and all mirror files.

---

### 13.2 Finding AUDIT7-02 (MEDIUM)
- **Finding ID:** `AUDIT7-02`
- **Finding Title:** Cross-Document Verifier Suite Desynchronization in Architecture Specification
- **Severity Classification:** **MEDIUM** (Specification Baseline Inconsistency)
- **Target Files & Line Numbers:**
  - `docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md`: Section 14 (Lines 3195–3470)

#### Exact Code Evidence
Section 14 of `PHASE_2_5_V3_4_10_ARCHITECTURE.md` defines `verify_schema_drift()` with only 90 assertions:
```sql
SELECT 90 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'claim_approval_for_dispatch.restrict_unauth'::TEXT AS aobj,
```
It omits Category 12 singleton assertions 60–65 (`ROUTINE_SINGLETON` checks for `create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`, `reconcile_expired_class_c_outbox`, `claim_approval_for_dispatch`), retaining the obsolete pre-Remediation 5 numbering.

In contrast, `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` both define the canonical 95-assertion suite.

#### Impact & Required Remediation
- **Impact:** Divergence between architecture specification and canonical SQL contract creates confusion regarding the authoritative verifier implementation.
- **Required Remediation:** Update Section 14 of `PHASE_2_5_V3_4_10_ARCHITECTURE.md` to incorporate the canonical 95-assertion `verify_schema_drift()` routine.

---

### 13.3 Finding AUDIT7-03 (LOW)
- **Finding ID:** `AUDIT7-03`
- **Finding Title:** Stale Assertion Count Metadata in Companion Document Headers
- **Severity Classification:** **LOW** (Documentation Metadata Inaccuracy)
- **Target Files & Line Numbers:**
  - `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md`: Line 10

#### Exact Code Evidence
Line 10 of `PRIVILEGE_AND_RLS_MATRIX.md` states:
`**Scope:** ... and Deep Catalog Verifier Enforcement (90 Assertions)`
The verifier suite was expanded to 95 assertions in Revision 1.10.

#### Impact & Required Remediation
- **Impact:** Minor metadata discrepancy.
- **Required Remediation:** Update header metadata in `PRIVILEGE_AND_RLS_MATRIX.md` to reference 95 assertions.

---

## 14. Residual Assumptions & Runtime-Only Questions

While static adversarial analysis is sufficient to verify variable lifecycles, array predicates, schema constraints, and role permissions, the following properties **cannot be proven by static contract review** and are formally classified as **`UNPROVEN`** pending authorized runtime validation:

1. **Global Deadlock Freedom under Multi-Tuple Batch Concurrency:**
   Static inspection proves that single-tuple lock acquisitions obey $L2 \prec L3 \prec L4 \prec L5$. However, when multiple transactions execute multi-row queries or when foreign key constraint validation acquires implicit `FOR KEY SHARE` locks concurrently with explicit `FOR UPDATE` locks on intersecting tuples, cyclic wait-for dependencies can emerge.
2. **Queue Starvation & Contention Limits under 10-Attempt Cap:**
   If more than 10 eligible candidates in the queue are concurrently locked by peer workers, a dispatcher will exhaust its attempt budget and return an empty result. Whether exponential backoff and jitter prevent worker starvation under heavy load cannot be proven without runtime benchmark data.
3. **Cross-Tenant Queue Fairness:**
   The candidate selection query sorts by priority band, created_at, and tenant_id. A high-throughput tenant generating thousands of requests in Priority Band 1 can monopolize dispatch bandwidth. Validating cross-tenant fairness requires dynamic runtime instrumentation.
4. **Redis / Valkey Ledger Coordination:**
   Level 0 locks in the external Redis ledger and token bucket rate limits interact with PostgreSQL transactions outside the database engine. End-to-end lease consistency requires multi-system integration testing.

---

## 15. Final Track 1 Recommendation & Targeted Remediation 7 Roadmap

### 15.1 Final Governance Determination
$$\mathbf{TRACK\ 1\ VERDICT:\ HOLD\ —\ REMEDIATION\ 7\ REQUIRED}$$

This audit **formally maintains Track 1 on HOLD** and strictly prohibits progression to Track 2, Track 3, or live database testing until Targeted Remediation 7 resolves finding `AUDIT7-01`.

### 15.2 Targeted Remediation 7 Action Plan
Remediation 7 must remain strictly confined to static specifications and companion documents under the frozen baseline:

1. **Resolve AUDIT7-01 (Critical):**
   In Section 4 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`, add:
   ```sql
   GRANT SELECT ON public.system_actors TO agentops_queue_admin;
   ```
   Update `PRIVILEGE_AND_RLS_MATRIX.md` Section 2 to reflect this grant.
2. **Resolve AUDIT7-02 (Medium):**
   In `PHASE_2_5_V3_4_10_ARCHITECTURE.md`, update Section 14 to include the canonical 95-assertion `verify_schema_drift()` routine, fully synchronizing it with `CORRECTED_SQL_CONTRACT.md` and `SCHEMA_VERIFIER_CONTRACT.md`.
3. **Resolve AUDIT7-03 (Low):**
   Update header metadata in `PRIVILEGE_AND_RLS_MATRIX.md` to reference 95 assertions.
4. **Preserve Baseline Invariants:**
   - Architecture Version: Strictly `V3.4.10 — FROZEN`.
   - Alembic Head: Strictly `881bcb83d7fa (head)`.
   - 0 code changes in `app/`, `tests/`, `migrations/`, `alembic/`; 0 Git operations.
   - Maintain historical records of Audits 3–7 and Remediations 2–6 as immutable historical documents.
"""

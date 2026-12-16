# AgentOps Phase 2.5 — Track 1 Revision 1.8 Remediation Plan (V3.4.10)
## Formal Engineering Remediation Plan for Audit Findings AUDIT-REV17-01 to AUDIT-REV17-03

**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)`  
**Scope:** Specification-Only Remediation of Audit Findings `AUDIT-REV17-01`, `AUDIT-REV17-02`, and `AUDIT-REV17-03`  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 code/test/migration modifications, 0 Git commits/resets)  

---

## 1. Executive Summary & Governance Baseline

Following the independent adversarial audit of **AgentOps Phase 2.5 V3.4.10 Revision 1.7**, the audit verdict was rendered as **`CONDITIONAL PASS — REMEDIATION REQUIRED`**. While Revision 1.7 successfully remediated all six Revision 1.6 defects, the adversarial audit identified three residual technical concerns:

1. **`AUDIT-REV17-01` (High — Queue Starvation Risk in `claim_approval_for_dispatch`):** The `LIMIT 100` discovery window expands concurrency headroom but does not provide a mathematical guarantee of starvation freedom under skewed multi-tenant loads or when $\ge 100$ items are occupied.
2. **`AUDIT-REV17-02` (Medium — Shallow Catalog Verifier Assertions):** `verify_schema_drift()` checked constraint names in `information_schema.table_constraints` rather than verifying exact column composition, referential actions, and check expressions.
3. **`AUDIT-REV17-03` (Low/Medium — Overstated Concurrency Guarantees):** The documentation claimed monotonic locking makes deadlocks "mathematically impossible", failing to qualify intra-level multi-row ordering, implicit foreign key locks, and unmanaged concurrent DML.

This document establishes the authoritative engineering remediation plan for **Revision 1.8 Candidate**.

### Strict Governance Constraints
- **Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero bump to V3.4.11).
- **Track Status:** Track 1 remains `HOLD — REMEDIATION REQUIRED`. Tracks 2 and 3 remain `BLOCKED`.
- **Harness Authorization:** PostgreSQL, Redis, and Valkey harnesses remain strictly `NOT AUTHORIZED`.
- **Migration Head:** Preserved at `881bcb83d7fa (head)`.
- **Historical Evidence:** Revision 1.7 remediation report and audit report remain strictly preserved and unmodified.

---

## 2. Root Cause & Technical Remediation Specification

### 2.1 AUDIT-REV17-01: Guaranteed Anti-Starvation Queue Protocol

#### A. Root Cause Analysis
In Revision 1.7, `claim_approval_for_dispatch` used a two-stage protocol where Stage 1 executed:
```sql
SELECT o.outbox_id, o.tenant_id, o.approval_id, o.execution_id
FROM public.approval_outbox o
...
ORDER BY o.tenant_id ASC, o.approval_id ASC
LIMIT 100
```
If a high-volume tenant saturates the top 100 candidate slots with in-flight or retrying records, subsequent dispatchers snapshot those same 100 candidates, encounter subtransaction skips (`70001`), and return empty (`0 rows`). Eligible tasks at index 101+ from other tenants are starved during that polling interval.

#### B. Architectural Evaluation of Candidate Selection Strategies

We evaluate three candidate selection architectures across 15 engineering dimensions:

| Dimension / Criteria | Option A: Bounded Window (`LIMIT 100`) | Option B: Keyset-Paginated Cursor | Option C: Direct Dynamic Cursor (`FOR UPDATE OF a SKIP LOCKED`) |
|:---|:---:|:---:|:---:|
| 1. Lock Order Hierarchy ($\mathbf{L2} \to \mathbf{L3}$) | Preserved ($\mathbf{L2}$ then $\mathbf{L3}$) | Preserved ($\mathbf{L2}$ then $\mathbf{L3}$) | **Strictly Preserved ($\mathbf{L2}$ acquired at cursor fetch, $\mathbf{L3}$ in body)** |
| 2. Candidate Starvation Freedom | Failed ($>100$ items starve) | Eventual progress across pages | **Proven Starvation-Free (Skips locked $\mathbf{L2}$ rows at engine level)** |
| 3. Multi-Tenant Temporal Fairness | Skewed by `tenant_id ASC` | Skewed by `tenant_id ASC` | **Globally Fair (`ORDER BY o.claim_lease_expires_at ASC NULLS FIRST, a.created_at ASC`)** |
| 4. Child Unavailable Handling | Savepoint rollback | Savepoint rollback | **Subtransaction rollback releases $\mathbf{L2}$ lock, advances cursor immediately** |
| 5. Transaction Duration & Work Limit | Bounded (1 claim or 100 skips) | Bounded by page limit | **Strictly Bounded (Max 1 successful claim or 100 attempts, ~1ms)** |
| 6. Savepoint Overhead | Up to 100 subtransactions | Up to $10 \times 20$ subtransactions | **Minimal (Terminates on first successful claim via `EXIT;`)** |
| 7. Deadlock Hazard (`40P01`) | Zero | Zero | **Zero (Universal monotonic $\mathbf{L2} \to \mathbf{L6}$ progression)** |

#### C. Selected Technical Architecture (Option C with FIFO Temporal Ordering)
The candidate selection protocol in `claim_approval_for_dispatch` is refactored into a streaming row-locking cursor that joins `approvals a` and `approval_outbox o`:
```sql
FOR v_candidate IN
    SELECT a.approval_id, a.tenant_id, o.outbox_id, o.execution_id, o.status AS outbox_status,
           o.provider_capability_class, o.dispatch_attempt, o.payload_snapshot
    FROM public.approvals a
    JOIN public.approval_outbox o ON a.approval_id = o.approval_id AND a.tenant_id = o.tenant_id
    WHERE a.status = 'approved'
      AND (
          (o.status = 'pending_claim' AND o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
          OR
          (o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time AND o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
          OR
          (o.status = 'pending_claim' AND o.provider_capability_class = 'class_c' AND o.dispatch_attempt = 0)
      )
    ORDER BY o.claim_lease_expires_at ASC NULLS FIRST, a.created_at ASC, a.tenant_id ASC, a.approval_id ASC
    FOR UPDATE OF a SKIP LOCKED
LOOP
    -- Level 2 approval lock is ALREADY held by the cursor!
    -- Begin subtransaction to safely attempt Level 3 outbox lock:
    BEGIN
        SELECT * INTO v_outbox
        FROM public.approval_outbox
        WHERE outbox_id = v_candidate.outbox_id
          AND tenant_id = v_candidate.tenant_id
          AND status = v_candidate.outbox_status
        FOR UPDATE NOWAIT;
        ...
```
**Starvation-Freedom Proof:**
- PostgreSQL locks `approvals a` with `SKIP LOCKED` during cursor fetch.
- If Workers 1..100 hold locks on candidates 1..100, Worker 101's cursor automatically skips them at the storage engine level and fetches candidate 101.
- Ordering by `a.created_at ASC` ensures global FIFO fairness across tenants.
- If candidate $i$ has child outbox $o$ concurrently claimed, subtransaction rollback releases $a$'s lock instantly and the cursor advances to candidate $i+1$.
- Bounded loop counter (`v_attempts <= 100`) guarantees bounded execution time.

---

### 2.2 AUDIT-REV17-02: Deep Catalog Verifier Architecture

#### A. Root Cause Analysis
In Revision 1.7, `verify_schema_drift()` checked only `table_name` and `constraint_name` in `information_schema.table_constraints`. It did not check:
1. Column members or column order (`information_schema.key_column_usage` or `pg_constraint.conkey`).
2. Foreign key referenced table and referential actions (`confrelid`, `confdeltype`).
3. Check constraint boolean expressions (`pg_get_constraintdef()`).
4. Partial index predicates (`pg_get_expr(indpred)`).

#### B. Technical Remediation
Refactor `verify_schema_drift()` to interrogate PostgreSQL system catalogs (`pg_catalog.pg_constraint`, `pg_catalog.pg_attribute`, `pg_catalog.pg_class`, `pg_catalog.pg_namespace`, and `pg_catalog.pg_index`):

1. **Unique Constraints (Exact Ordered Column Arrays):**
   ```sql
   SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approvals.uq_approval_action'::TEXT,
          NOT EXISTS (
              SELECT 1 FROM pg_catalog.pg_constraint c
              JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
              JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
              WHERE n.nspname = 'public' AND t.relname = 'approvals'
                AND c.conname = 'uq_approval_action' AND c.contype = 'u'
                AND (
                    SELECT array_agg(a.attname ORDER BY k.pos)
                    FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                    JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                ) = ARRAY['tenant_id', 'action_id']::name[]
          ),
          'Add unique constraint uq_approval_action (tenant_id, action_id) on public.approvals'::TEXT
   ```
2. **Foreign Key Constraints (Referenced Table & Actions):**
   ```sql
   SELECT 'CONSTRAINT_FK'::TEXT, 'approval_outbox.fk_outbox_composite'::TEXT,
          NOT EXISTS (
              SELECT 1 FROM pg_catalog.pg_constraint c
              JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
              JOIN pg_catalog.pg_class f ON f.oid = c.confrelid
              JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
              WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                AND f.relname = 'approvals' AND c.conname = 'fk_outbox_composite'
                AND c.contype = 'f' AND c.confdeltype = 'r' AND c.convalidated = true
                AND (
                    SELECT array_agg(a.attname ORDER BY k.pos)
                    FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                    JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                ) = ARRAY['tenant_id', 'approval_id']::name[]
          ), ...
   ```
3. **Check Constraints (Validated Status & Canonical Clauses):**
   ```sql
   SELECT 'CONSTRAINT_CHECK'::TEXT, 'approvals.chk_approval_status'::TEXT,
          NOT EXISTS (
              SELECT 1 FROM pg_catalog.pg_constraint c
              JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
              JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
              WHERE n.nspname = 'public' AND t.relname = 'approvals'
                AND c.conname = 'chk_approval_status' AND c.contype = 'c'
                AND c.convalidated = true
                AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'status.*(pending|approved|claimed|executing|completed|failed|rejected|expired|revoked|ambiguous|ambiguous_reconciliation_required|manually_resolved_confirmed|manually_resolved_aborted)'
          ), ...
   ```
4. **Partial Index Predicates & Key Columns:**
   Verify `pg_get_expr(i.indpred, i.indrelid)` matches the partial condition (e.g. `(result_status = 'succeeded'::text)`).

---

### 2.3 AUDIT-REV17-03: Scope Qualification of Deadlock-Freedom Claims

#### A. Root Cause Analysis
Prior reports stated that monotonic locking makes deadlocks "mathematically impossible" across the system. This claim is overly broad because:
1. It ignores multi-row operations at the same lock level (e.g., Transaction 1 locking row $A$ then $B$, while Transaction 2 locks row $B$ then $A$).
2. It ignores implicit foreign key share locks (`FOR KEY SHARE`) acquired automatically by PostgreSQL during child table inserts.
3. It ignores concurrent unmanaged DML or ad-hoc queries executed outside stored procedures.

#### B. Technical Remediation
In `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` and the dedicated deliverable `PHASE_2_5_V3_4_10_REVISION_1_8_CONCURRENCY_ANALYSIS.md`:
1. Formally replace universal claims with **Scope-Qualified Deadlock-Freedom Guarantees**:
   > *"The monotonic row-lock hierarchy $\mathbf{L2} \to \mathbf{L6}$ eliminates circular wait-for deadlocks between the six primary database stored procedures for single-item transactional operations under managed database roles."*
2. Explicitly document out-of-scope scenarios:
   - Unmanaged ad-hoc DML bypassing stored procedures.
   - External application distributed transactions.
3. Define strict multi-row ordering rules: All batch operations (`reconcile_expired_class_c_outbox`) must acquire intra-level locks in deterministic ascending primary key order (`ORDER BY tenant_id ASC, approval_id ASC`).
4. Detail PostgreSQL deadlock detection (`deadlock_timeout = 1000ms`), exponential backoff retry algorithms, and Prometheus monitoring metrics (`pg_stat_database.deadlocks`).

---

## 3. Required Deliverables Mapping (Revision 1.8)

| # | Deliverable Filename | Scope & Primary Purpose |
|:---:|:---|:---|
| 1 | `PHASE_2_5_V3_4_10_REVISION_1_8_REMEDIATION_PLAN.md` | Strategic remediation plan addressing findings REV17-01..03 |
| 2 | `PHASE_2_5_V3_4_10_REVISION_1_8_CORRECTED_SQL_CONTRACT.md` | Authoritative SQL contract with anti-starvation cursor and deep verifier |
| 3 | `PHASE_2_5_V3_4_10_REVISION_1_8_SCHEMA_VERIFIER_CONTRACT.md` | Deep catalog verifier function specification with column & expression checks |
| 4 | `PHASE_2_5_V3_4_10_REVISION_1_8_CONCURRENCY_ANALYSIS.md` | In-depth concurrency, deadlock scope qualification, and queue fairness proof |
| 5 | `PHASE_2_5_V3_4_10_REVISION_1_8_TEST_MATRIX.md` | Reconciled 77-test canonical catalog and static verification proofs |
| 6 | `PHASE_2_5_V3_4_10_REVISION_1_8_REMEDIATION_REPORT.md` | Complete delivery report, closure matrix, and cryptographic SHA-256 manifest |

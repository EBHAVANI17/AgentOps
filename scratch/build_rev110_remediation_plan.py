plan_content = """# AgentOps Phase 2.5 — Track 1 Revision 1.10 Remediation Plan (V3.4.10)
## Comprehensive Architecture Remediation Design for Queue Claim Locking, Priority Inversion Elimination, DDL/Verifier Synchronization, Exact Constraint Semantics, and Concurrency Scope Boundaries

**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Re-Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT ADVERSARIAL RE-AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Track 1 Gate Status:** `HOLD — REMEDIATION REQUIRED`  
**Track 2 & Track 3 Gate Status:** `BLOCKED` (Strictly blocked on Track 1 formal approval)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Remediation Design for Revision 1.9 Audit Findings `AUDIT-REV19-01` through `AUDIT-REV19-06`  
**Execution Boundary:** Static Specification & Offline Cryptographic Verification Only (0 modifications under `app/`, `tests/`, `migrations/`; 0 live DDL/DML; 0 containers; 0 Git modifications)  

---

## 1. Executive Summary & Defect Traceability Matrix

Following the independent adversarial audit of **AgentOps Phase 2.5 Architecture V3.4.10 Revision 1.9**, the candidate was **REJECTED** due to six substantive technical and architectural findings:

| Finding ID | Severity | Target Area | Root Cause in Revision 1.9 | Revision 1.10 Remediation Strategy | Affected Documents |
|:---:|:---:|:---|:---|:---|:---|
| **AUDIT-REV19-01** | CRITICAL | Queue Claim Locking & Parent Lock Accumulation | `FOR UPDATE OF a, o SKIP LOCKED` processes rowmarks sequentially in `nodeLockRows.c`. Skipping candidate outbox $o$ leaves parent approval $a$ locked until transaction commit. | Redesign claim protocol to use **Single-Table Outbox Locking with Subtransaction-Enclosed Non-Blocking Parent Verification (`NOWAIT`)**, guaranteeing zero parent lock accumulation and instant lock release on contention. | `CORRECTED_SQL_CONTRACT.md` (§13), `CONCURRENCY_ANALYSIS.md` (§2–3), `LOCK_ORDER_MATRIX.md` |
| **AUDIT-REV19-02** | CRITICAL | Queue Priority Inversion & Recovery Starvation | `ORDER BY o.claim_lease_expires_at ASC NULLS FIRST` placed `NULL` values (new pending tasks) ahead of expired leases (past timestamps), completely starving lease recoveries under continuous load. | Replace nullable sort with explicit **Multi-Tier Priority Class Expression with Aging Promotion**, prioritizing urgent lease recoveries while aging long-pending work to prevent starvation. | `CORRECTED_SQL_CONTRACT.md` (§13), `CONCURRENCY_ANALYSIS.md` (§4) |
| **AUDIT-REV19-03** | HIGH | DDL and Schema Verifier Desynchronization | Verifier asserted synthetic constraint names (`fk_approval_outbox_approval`, etc.) and truncated outbox status values (6 states) that conflicted directly with Section 5 DDL (which defines `fk_outbox_composite` and 11 status values). | Synchronize 100% of constraint identifiers, unique keys, and check expressions between Section 5 DDL and Section 14 `verify_schema_drift()`. Produce exhaustive DDL-to-verifier matrix. | `CORRECTED_SQL_CONTRACT.md` (§5, §14), `SCHEMA_VERIFIER_CONTRACT.md` (§2–4) |
| **AUDIT-REV19-04** | HIGH | Check Constraint Verifier Semantic Inadequacy | Used loose positive regex matching with negative exclusion keywords (`!~* 'unknown|draft'`), failing to verify closed-set semantics or reject arbitrary unlisted states. | Implement **Exact Canonical Expression Verification** comparing decompiled text from `pg_catalog.pg_get_constraintdef(c.oid)` against the exact canonical PostgreSQL 16 AST representation with `convalidated = true`. | `CORRECTED_SQL_CONTRACT.md` (§14), `SCHEMA_VERIFIER_CONTRACT.md` (§3.2) |
| **AUDIT-REV19-05** | MEDIUM | Overstated Concurrency & Eventual Progress Guarantees | Claimed eventual progress from aggregate $\mu > \lambda$ alone; claimed global deadlock freedom while ignoring multi-row scans, implicit FK locks, and unmanaged DML. | Qualify progress as **Conditional Eventual Progress** under explicitly bounded operational assumptions. Provide complete pairwise procedure-lock matrix and concrete Wait-For Graphs. | `CONCURRENCY_ANALYSIS.md` (§5), `LOCK_ORDER_MATRIX.md` |
| **AUDIT-REV19-06** | MEDIUM | Incomplete Partial Index Key Verification | Verifier checked index name, access method, and predicate string, but omitted matching the ordered index key columns (`indkey`). | Add exact ordered index key column array matching (`indkey` mapped to `attname`) to index verifier assertions. | `CORRECTED_SQL_CONTRACT.md` (§14), `SCHEMA_VERIFIER_CONTRACT.md` (§3.3) |

---

## 2. Remediation 01 Architecture: Queue Claim Protocol (AUDIT-REV19-01)

### 2.1 The Core Concurrency Failure in Revision 1.9
In PostgreSQL 16, multi-table row locking (`FOR UPDATE OF a, o SKIP LOCKED`) is executed by the `LockRows` plan node (`nodeLockRows.c`). Rowmarks are evaluated sequentially in plan order:
1. Tuple $a_1$ from `approvals` is locked exclusively via `table_tuple_lock(..., LockWaitSkip)`.
2. Tuple $o_1$ from `approval_outbox` is evaluated. If $o_1$ is currently locked by a concurrent worker (e.g. updating assignment or ingesting result), `table_tuple_lock` returns `TM_WouldBlock`.
3. In `SKIP LOCKED` mode, `nodeLockRows.c` jumps to `lnext`, skipping the candidate tuple pair $(a_1, o_1)$ and advancing to $(a_2, o_2)$ to satisfy `LIMIT 1`.
4. **The Critical Defect:** PostgreSQL MVCC and lock manager architecture provides **no mechanism to unlock individual tuples within an active transaction**. The exclusive row lock on $a_1$ remains held until transaction commit or abort.
5. As the query continues scanning, it acquires and retains locks on $a_2, a_3, \dots, a_k$, accumulating parent locks across all skipped outbox rows. This blocks concurrent processes requiring locks on `approvals` and violates the claimed single-row lock footprint.

### 2.2 Evaluation of Architectural Alternatives

| Design Alternative | Lock Acquisition Sequence | Parent Lock Accumulation | Deadlock Risk with $L2 \to L3$ Procs | Stranded Outbox Risk | Audit Verdict |
|:---|:---|:---:|:---:|:---:|:---:|
| **Alternative A: Outbox-First with Blocking Parent Lock** | 1. Lock $L3$ Outbox (`SKIP LOCKED`)<br>2. Lock $L2$ Approvals (`FOR UPDATE`) | Zero parent accumulation | **CRITICAL DEADLOCK (40P01):** Circular wait with `assign_worker` ($L2 \to L3$) | High if worker blocks | **REJECTED** |
| **Alternative B: Outbox-First with Non-Blocking Parent Lock & Subtransaction Savepoint** | 1. Set Savepoint `sv_claim`<br>2. Lock $L3$ Outbox (`SKIP LOCKED LIMIT 1`)<br>3. Lock $L2$ Approvals (`FOR UPDATE NOWAIT`)<br>4. On conflict: rollback to `sv_claim` | **ZERO:** Both $L3$ and $L2$ are rolled back immediately on conflict | **ZERO:** Non-blocking `NOWAIT` prevents circular wait; savepoint rollback releases $L3$ lock | Zero: Savepoint releases outbox lock instantly | **ADOPTED AS CANONICAL REVISION 1.10 PROTOCOL** |
| **Alternative C: CTE-Based Claim** | `WITH c AS (UPDATE approval_outbox ... RETURNING ...)` | Unknown executor rowmark guarantees across CTE boundaries | Uncertain under concurrent in-flight updates | High if CTE modifies row before approval check | **REJECTED (Unproven)** |

### 2.3 The Selected Revision 1.10 Protocol: Outbox-First with Subtransaction Savepoint & Non-Blocking Parent Lock
The canonical claim procedure in Revision 1.10 implements the following step-by-step transaction protocol:
1. **Savepoint Establishment:** An explicit subtransaction savepoint is created *before* any row lock is acquired:
   ```sql
   SAVEPOINT sv_dispatch_claim;
   ```
2. **Lock Order Step 1 (Child Outbox Row Lock - Level 3):**
   ```sql
   SELECT outbox_id, tenant_id, approval_id, execution_id, provider_capability_class, dispatch_attempt, payload_snapshot
   INTO v_outbox
   FROM public.approval_outbox
   WHERE (
       -- Class A & B: Unclaimed or expired claim leases eligible for retry up to 3 attempts
       (status = 'pending_claim' AND provider_capability_class IN ('class_a', 'class_b') AND dispatch_attempt < 3)
       OR (status IN ('claimed', 'dispatched') AND claim_lease_expires_at < v_selection_time AND provider_capability_class IN ('class_a', 'class_b') AND dispatch_attempt < 3)
       OR (status = 'pending_claim' AND provider_capability_class = 'class_c' AND dispatch_attempt = 0)
   )
   ORDER BY
       -- Bounded-Burst Priority Ordering (AUDIT-REV19-02)
       CASE
           WHEN status IN ('claimed', 'dispatched') AND claim_lease_expires_at < v_selection_time - INTERVAL '60 seconds' THEN 1
           WHEN status = 'pending_claim' AND created_at < v_selection_time - INTERVAL '120 seconds' THEN 1
           WHEN status IN ('claimed', 'dispatched') AND claim_lease_expires_at < v_selection_time THEN 2
           WHEN status = 'pending_claim' THEN 3
           ELSE 4
       END ASC,
       COALESCE(claim_lease_expires_at, created_at) ASC,
       created_at ASC,
       tenant_id ASC,
       approval_id ASC
   FOR UPDATE SKIP LOCKED
   LIMIT 1;
   ```
   - *Behavior:* Only relation `approval_outbox` is locked. Exactly one outbox row is locked, or `NOT FOUND` is returned. Zero parent approval locks are held.
3. **Lock Order Step 2 (Parent Approval Lock - Level 2 with NOWAIT):**
   ```sql
   BEGIN
       SELECT * INTO v_approval
       FROM public.approvals
       WHERE approval_id = v_outbox.approval_id
         AND tenant_id = v_outbox.tenant_id
       FOR UPDATE NOWAIT;
   EXCEPTION
       WHEN lock_not_available THEN
           -- Parent approval is currently locked by a concurrent transaction (e.g. assign_worker).
           -- Roll back to savepoint: THIS IMMEDIATELY RELEASES THE LEVEL 3 OUTBOX LOCK!
           ROLLBACK TO SAVEPOINT sv_dispatch_claim;
           RETURN; -- Return cleanly; outbox row is completely unlocked and unstranded!
   END;
   ```
   - *Behavior:* Because `sv_dispatch_claim` was established *before* locking `approval_outbox`, `ROLLBACK TO SAVEPOINT sv_dispatch_claim` rolls back *all* changes and row locks acquired since that savepoint—specifically releasing the Level 3 outbox lock!
   - *Deadlock Prevention Proof:* If another transaction $T_2$ holds the approval row and is waiting for the outbox row, $T_1$'s `NOWAIT` immediately raises `55P03` instead of waiting. The savepoint rollback releases $T_1$'s outbox lock, allowing $T_2$ to proceed without deadlock!
4. **Lock Order Step 3 (Parent State Validation):**
   If `v_approval.status IS DISTINCT FROM 'approved'`, the approval is no longer claimable (e.g. cancelled or rejected). The procedure marks outbox as `failed` (or rolls back to savepoint) and exits.
5. **Lock Order Step 4 (Worker Assignment Lock - Level 4):**
   Lock `approval_worker_assignments` FOR UPDATE, verify active worker, update outbox to `claimed` with lease expiry, and commit.

---

## 3. Remediation 02 Architecture: Queue Priority & Anti-Starvation (AUDIT-REV19-02)

### 3.1 Root Cause of Priority Inversion in Revision 1.9
The clause `ORDER BY o.claim_lease_expires_at ASC NULLS FIRST` placed `NULL` values before past timestamps. For new tasks (`status = 'pending_claim'`), `claim_lease_expires_at` is `NULL`. Therefore, new tasks were sorted before expired leases, starving lease recoveries under load.

### 3.2 The Revision 1.10 Bounded-Burst Priority Policy
Revision 1.10 defines an explicit **Four-Band Priority Class with Aging Promotion**:

```sql
ORDER BY
    CASE
        -- Band 1A: Critical Expired Leases (expired > 60s ago)
        WHEN status IN ('claimed', 'dispatched') AND claim_lease_expires_at < v_selection_time - INTERVAL '60 seconds' THEN 1
        -- Band 1B: Starvation Prevention (pending tasks waiting > 120s)
        WHEN status = 'pending_claim' AND created_at < v_selection_time - INTERVAL '120 seconds' THEN 1
        -- Band 2: Standard Expired Leases (expired <= 60s ago)
        WHEN status IN ('claimed', 'dispatched') AND claim_lease_expires_at < v_selection_time THEN 2
        -- Band 3: Standard Pending Tasks (waiting <= 120s)
        WHEN status = 'pending_claim' THEN 3
        ELSE 4
    END ASC,
    COALESCE(claim_lease_expires_at, created_at) ASC,
    created_at ASC,
    tenant_id ASC,
    approval_id ASC
```

### 3.3 Fairness and Progress Guarantees
- **Urgent Reclamation:** Expired leases are processed in Band 1 or Band 2 ahead of new tasks.
- **Anti-Starvation via Aging:** If a high volume of expired leases floods the queue, new pending tasks that wait longer than 120 seconds are automatically promoted to Band 1, ensuring bounded waiting.
- **Deterministic Collation:** Within each band, tasks are ordered by chronological submission/expiry time, with tie-breaking on `(tenant_id, approval_id)`.

---

## 4. Remediation 03 Architecture: DDL & Verifier Synchronization (AUDIT-REV19-03)

### 4.1 Master Reconciliation Matrix (Section 5 DDL vs Section 14 Verifier)

| Schema Object | Constraint Type | Section 5 DDL Name & Specification | Section 14 Verifier Asserted Name | Status in Rev 1.9 | Action in Rev 1.10 |
|:---|:---:|:---|:---|:---:|:---:|
| `approval_outbox` | FK | `fk_outbox_composite` `(tenant_id, approval_id) -> approvals(tenant_id, approval_id) ON DELETE RESTRICT` | `fk_approval_outbox_approval` | DESYNCHRONIZED | Synchronize verifier to `fk_outbox_composite` |
| `approval_worker_assignments` | FK | `fk_assignments_composite` `(tenant_id, approval_id) -> approvals(...) ON DELETE RESTRICT` | `fk_worker_assignment_approval` | DESYNCHRONIZED | Synchronize verifier to `fk_assignments_composite` |
| `approval_results` | FK | `fk_results_composite` `(tenant_id, approval_id) -> approvals(...) ON DELETE RESTRICT` | `fk_approval_results_approval` | DESYNCHRONIZED | Synchronize verifier to `fk_results_composite` |
| `operator_reconciliation_records` | FK | `fk_reconciliation_composite` `(tenant_id, approval_id) -> approvals(...) ON DELETE RESTRICT` | `fk_reconciliation_records_approval` | DESYNCHRONIZED | Synchronize verifier to `fk_reconciliation_composite` |
| `approval_worker_assignments` | UNIQUE | `uq_execution_generation` `(tenant_id, execution_id, assignment_generation)` | `uq_worker_assignment_active` | DESYNCHRONIZED | Synchronize verifier to `uq_execution_generation` |
| `approval_results` | UNIQUE | `uq_results_execution` `(tenant_id, execution_id)` | `uq_approval_result` | DESYNCHRONIZED | Synchronize verifier to `uq_results_execution` |
| `approval_outbox` | CHECK | `chk_outbox_status` with 11 states: `pending_claim`, `claimed`, `dispatched`, `completed`, `failed`, `cancelled`, `expired`, `ambiguous_timeout_hold`, `ambiguous_requires_manual_reconciliation`, `manually_resolved_confirmed`, `manually_resolved_aborted` | Regex with 6 states (`dead_letter`, etc.) | CRITICAL MISMATCH | Synchronize verifier to exact 11 DDL states |
| `approvals` | CHECK | `chk_approval_status` with 13 states | Regex with 7 states | CRITICAL MISMATCH | Synchronize verifier to exact 13 DDL states |
| `operator_reconciliation_records` | CHECK | `chk_reconciliation_event_type` with 3 states (`operator_resolution`, `routine_dispatch_claim`, `automatic_class_c_reconciliation`) | Regex with 6 states (`heartbeat_timeout`, etc.) | CRITICAL MISMATCH | Synchronize verifier to exact 3 DDL states |
| `operator_reconciliation_records` | CHECK | `chk_resolution_decision` with 4 states (`manually_confirmed`, `manually_aborted`, `claimed`, `reconciled_expired`) | Regex with 4 states (`force_completed`, etc.) | CRITICAL MISMATCH | Synchronize verifier to exact 4 DDL states |

---

## 5. Remediation 04 Architecture: Exact Check-Constraint Verification (AUDIT-REV19-04)

### 5.1 Exact Semantic AST Verification
Rather than heuristic regex matching, `verify_schema_drift()` in Revision 1.10 compares the canonical decompiled constraint definition from `pg_catalog.pg_get_constraintdef(c.oid)` against the exact canonical string representation produced by PostgreSQL 16:
```sql
SELECT 'CONSTRAINT_CHECK'::TEXT, 'approval_outbox.chk_outbox_status'::TEXT,
       NOT EXISTS (
           SELECT 1 FROM pg_catalog.pg_constraint c
           JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
           JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
           WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
             AND c.conname = 'chk_outbox_status'
             AND c.contype = 'c'
             AND c.convalidated = true
             AND pg_catalog.pg_get_constraintdef(c.oid) = 'CHECK (((status)::text = ANY ((ARRAY[''pending_claim''::character varying, ''claimed''::character varying, ''dispatched''::character varying, ''completed''::character varying, ''failed''::character varying, ''cancelled''::character varying, ''expired''::character varying, ''ambiguous_timeout_hold''::character varying, ''ambiguous_requires_manual_reconciliation''::character varying, ''manually_resolved_confirmed''::character varying, ''manually_resolved_aborted''::character varying])::text[])))'
       ),
       'ALTER TABLE public.approval_outbox ADD CONSTRAINT chk_outbox_status CHECK (...);'::TEXT
```
- **Guarantees:**
  - *Extra Allowed Values:* Any injected unlisted state changes the decompiled string and triggers immediate drift detection.
  - *Missing Values:* Any missing state triggers immediate drift detection.
  - *Altered Boolean Branches:* Any `OR` or `AND` condition changes the AST representation and fails equality.
  - *Version Compatibility:* Explicitly documented for PostgreSQL 16 canonical deparser formatting.

---

## 6. Remediation 05 Architecture: Partial Index Key Verification (AUDIT-REV19-06)

### 6.1 Exhaustive Catalog Attribute Resolution
The index assertions are expanded to unroll `idx.indkey` and verify exact ordered index columns:
```sql
SELECT 'INDEX'::TEXT, 'approval_outbox.idx_approval_outbox_queue'::TEXT,
       NOT EXISTS (
           SELECT 1 FROM (
               SELECT idx.indexrelid, idx.indrelid, idx.indisvalid, idx.indisready, idx.indisunique, idx.indisconstraint, idx.indpred,
                      array_agg(a.attname ORDER BY k.pos) AS cols
               FROM pg_catalog.pg_index idx
               CROSS JOIN LATERAL generate_subscripts(idx.indkey, 1) WITH ORDINALITY AS k(sub, pos)
               JOIN pg_catalog.pg_attribute a ON a.attrelid = idx.indrelid AND a.attnum = idx.indkey[k.sub]
               GROUP BY idx.indexrelid, idx.indrelid, idx.indisvalid, idx.indisready, idx.indisunique, idx.indisconstraint, idx.indpred
           ) sub
           JOIN pg_catalog.pg_class i ON i.oid = sub.indexrelid
           JOIN pg_catalog.pg_class t ON t.oid = sub.indrelid
           JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
           JOIN pg_catalog.pg_am am ON am.oid = i.relam
           WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
             AND i.relname = 'idx_approval_outbox_queue'
             AND am.amname = 'btree'
             AND sub.indisvalid = true AND sub.indisready = true
             AND sub.indisunique = false AND sub.indisconstraint = false
             AND sub.cols = ARRAY['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']::name[]
             AND pg_catalog.pg_get_expr(sub.indpred, sub.indrelid) = '((status = ANY (ARRAY[''pending_claim''::text, ''claimed''::text, ''dispatched''::text])))'
       ),
       'CREATE INDEX idx_approval_outbox_queue ...'::TEXT
```
- **Guarantees:**
  - Verifies exact 4 ordered index key columns.
  - Verifies B-tree access method, valid/ready status, non-unique secondary index, and partial filter predicate.

---

## 7. Deliverables & Implementation Schedule

| Deliverable ID | Document Name | Target Content |
|:---:|:---|:---|
| **DELIV-1** | `PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_PLAN.md` | Strategic remediation plan and defect traceability |
| **DELIV-2** | `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | Corrected claim procedure, synchronized DDL & verifier SQL |
| **DELIV-3** | `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | Exact canonical check expressions, deep composite FK & index assertions |
| **DELIV-4** | `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | Savepoint + NOWAIT lock proof, priority policy, WFG analysis |
| **DELIV-5** | `PHASE_2_5_V3_4_10_REVISION_1_10_TEST_MATRIX.md` | Unified 77-test suite with outbox-first claim and exact verifier tests |
| **DELIV-6** | `PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_REPORT.md` | Comprehensive delivery report with SHA-256 checksums |
"""

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_PLAN.md', 'w', encoding='utf-8') as f:
    f.write(plan_content)

print("Generated PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_PLAN.md successfully!")

plan_content = """# AgentOps Phase 2.5 — Track 1 Revision 1.9 Remediation Plan (V3.4.10)
## Formal Architecture Remediation for PostgreSQL Savepoint Semantics, Queue Starvation & Fairness, Deep Catalog Verification, and Scope-Bounded Deadlock Proofs

**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Track 1 Gate Status:** `HOLD — PENDING INDEPENDENT RE-AUDIT`  
**Track 2 & Track 3 Gate Status:** `BLOCKED` (Blocked on Track 1 formal approval)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Remediation of Revision 1.8 Review Findings (Findings 1 through 6, Concurrency Scope, and Catalog Depth)  
**Execution Boundary:** Static Specification & Offline Cryptographic Verification Only (0 modifications under `app/`, `tests/`, `migrations/`; 0 live DDL/DML; 0 containers; 0 Git modifications)  

---

## 1. Executive Summary & Defect Remediation Scope

Following the adversarial technical review of the **Revision 1.8 Remediation Candidate**, six substantive technical and conceptual defects were identified across the queue claim protocol, concurrency claims, catalog verifier depth, and deadlock proofs:

1. **Finding 1 — Invalid Savepoint Rollback Semantics (Critical Technical Defect):**  
   Revision 1.8 claimed that rolling back to `SAVEPOINT sv_claim_outbox` immediately released Level 2 `approvals` locks acquired by the streaming cursor fetch. In PostgreSQL, rolling back to a savepoint releases *only* locks acquired *after* the savepoint was established. Locks acquired before the savepoint (including the cursor fetch lock `FOR UPDATE OF a SKIP LOCKED`) remain held until transaction commit/abort, causing parent-row lock accumulation across skipped candidates.
2. **Finding 2 — Unbounded Cursor vs. Attempt Limit Contradiction (Critical Logical Defect):**  
   The report claimed an unbounded streaming cursor with guaranteed starvation freedom while simultaneously retaining a 100-attempt loop cap (`v_attempts <= 100`), capping queue discovery at index 100. Furthermore, `SKIP LOCKED` skips locked parent rows but does not skip candidates where the parent is unlocked and the child outbox row is locked.
3. **Finding 3 — Conflation of Deterministic Sorting with Multi-Tenant Fairness:**  
   The ordering `ORDER BY o.claim_lease_expires_at ASC NULLS FIRST, a.created_at ASC, a.tenant_id ASC, a.approval_id ASC` was described as guaranteeing "multi-tenant fairness", when it is actually a global FIFO queue with lease recovery priority and tenant tie-breaking. A tenant backlog with earlier timestamps can dominate the queue.
4. **Finding 4 — Incomplete Foreign Key System Catalog Verifier:**  
   The foreign key assertion in `verify_schema_drift()` verified only source columns (`conkey`) and referenced table name, omitting referenced column mappings (`confkey`), schema qualification (`confrelid` namespace), referential update action (`confupdtype`), match type (`confmatchtype`), deferrability (`condeferrable`), and deferred status (`condeferred`).
5. **Finding 5 — Check-Expression Regex Vulnerability to Semantic Drift:**  
   The check constraint verifier used permissive regex matching (`~* 'status.*(...)'`), which matches expressions allowing additional invalid states or altered boolean logic. It lacked expression normalization, canonical PostgreSQL decompilation handling, and closed-set validation.
6. **Finding 6 — Partial-Index Catalog Verifier Incompleteness:**  
   The index assertion checked only index existence and partial predicate presence, omitting schema qualification, index uniqueness, exact ordered index key columns, access method (`amname = 'btree'`), validity and readiness (`indisvalid`, `indisready`), and standalone vs constraint-backed status.
7. **Deadlock Analysis Scope & Intra-Level Query Ordering:**  
   The claim that `ORDER BY` mathematically guarantees intra-level cycle freedom was overly broad, ignoring implicit foreign key share locks (`FOR KEY SHARE`), multi-row iteration order, trigger effects, and execution boundaries.

---

## 2. Technical Remediation Strategy & Workstreams

### Workstream 1: Redesign of Queue Claim Protocol (`claim_approval_for_dispatch`)
- **Eliminate Parent Lock Accumulation:** Replace the streaming multi-row cursor and internal savepoint with a **single-candidate atomic claim query**:
  ```sql
  SELECT a.approval_id, a.tenant_id, o.outbox_id, ...
  INTO v_candidate
  FROM public.approvals a
  JOIN public.approval_outbox o
    ON a.approval_id = o.approval_id AND a.tenant_id = o.tenant_id
  WHERE a.status = 'approved'
    AND (
        (o.status = 'pending_claim' AND o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
        OR
        (o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time AND o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
        OR
        (o.status = 'pending_claim' AND o.provider_capability_class = 'class_c' AND o.dispatch_attempt = 0)
    )
  ORDER BY o.claim_lease_expires_at ASC NULLS FIRST,
           a.created_at ASC,
           a.tenant_id ASC,
           a.approval_id ASC
  FOR UPDATE OF a, o SKIP LOCKED
  LIMIT 1;
  ```
- **Operational Guarantees of Single-Candidate Claim:**
  1. *Atomicity & No Lock Accumulation:* Exactly one candidate pair $(a, o)$ is locked atomically. If no candidate is available, 0 rows are returned and 0 locks are held.
  2. *True Skip Semantics:* In PostgreSQL, `FOR UPDATE OF a, o SKIP LOCKED` requires locks on *both* relations. If either $a$ or $o$ is locked by another transaction, PostgreSQL skips the pair without acquiring locks on either table.
  3. *Elimination of Arbitrary Loop Limits:* No 100-attempt loop cap. The database query engine scans the index in priority order, skipping locked rows and returning the first unlocked qualifying candidate.
  4. *Clean Execution Semantics:* Once the single candidate is locked, Level 4 (`approval_worker_assignments`) is locked and verified. If valid, outbox is updated to `'claimed'` with lease expiry, and the single job is returned.

### Workstream 2: Formal Queue Policy Definition & Eventual Progress Model
- **Explicit Policy Declaration:** Formally define the queue policy as **Global FIFO with Lease-Expiry Priority**, retracting claims of multi-tenant fair queueing (DRR/WFQ).
- **Two-Tier Priority Structure:**
  - *Tier 1 (Lease-Expiry Urgent Recovery):* `o.claim_lease_expires_at ASC NULLS FIRST` prioritizes timed-out in-flight dispatches for reclamation.
  - *Tier 2 (Global FIFO Arrival Order):* `a.created_at ASC` schedules tasks strictly in chronological submission order.
  - *Tie-Breaking:* Deterministic collation on `a.tenant_id ASC, a.approval_id ASC`.
- **Eventual Progress Model (Assumptions vs Guarantees):**
  - Distinguish *reduced contention* (`SKIP LOCKED`) from *eventual progress*.
  - Formally document the operational assumptions required for eventual progress:
    1. Finite dispatch lease duration ($T_{\\text{lease}} \\le 300\\text{s}$).
    2. Non-zero worker pool processing capacity ($\\mu > \\lambda$ over rolling window).
    3. Finite tenant submission bursts.

### Workstream 3: Deep System Catalog Verifier Strengthening
- **Deep Foreign Key Verifier (`CONSTRAINT_FK`):**
  - Join `pg_constraint c` with source `pg_class t`, source `pg_namespace n`, referenced `pg_class ft`, referenced `pg_namespace fn`.
  - Validate exact ordered source column array (`conkey` mapped to `attname`).
  - Validate exact ordered referenced column array (`confkey` mapped to referenced `attname`).
  - Validate referential actions: `confdeltype = 'r'` (RESTRICT), `confupdtype = 'r'` (RESTRICT/NO ACTION).
  - Validate matching and deferrability: `confmatchtype = 's'` (SIMPLE), `condeferrable = false`, `condeferred = false`, `convalidated = true`.
- **Semantic Check Constraint Verifier (`CONSTRAINT_CHECK`):**
  - Decompile canonical expression via `pg_catalog.pg_get_constraintdef(c.oid)`.
  - Enforce closed-set validation matching exact canonical decompilation syntax:
    `CHECK (((status)::text = ANY ((ARRAY['pending'::character varying, ...])::text[])))`
  - Verify `convalidated = true`.
- **Exhaustive Index Verifier (`INDEX`):**
  - Interrogate `pg_index idx`, `pg_class i`, `pg_class t`, `pg_namespace n`, `pg_am am`.
  - Validate index uniqueness (`indisunique`), ordered key columns (`indkey` mapped to `attname`), access method (`amname = 'btree'`), validity and readiness (`indisvalid = true`, `indisready = true`), standalone status (`indisconstraint = false`), and exact decompiled partial predicate via `pg_catalog.pg_get_expr(idx.indpred, idx.indrelid)`.
- **Authoritative 60-Assertion Reconciliation:**
  - Produce an exhaustive assertion inventory where every assertion has a unique ID, category, target object, exact SQL query, failure mode, and remediation directive.

### Workstream 4: Scope-Bounded Deadlock Analysis
- **Per-Procedure Lock Sequence Matrix:** Map every lock acquired across all six managed procedures, including direct row locks, lock modes, implicit FK `KEY SHARE` locks, triggers, and multi-row loops.
- **Two Concrete Wait-For Graph (WFG) Scenarios:**
  - *Scenario 1 (Prevented Cycle):* Prove acyclicity between concurrent `claim_approval_for_dispatch` and `assign_worker_to_approval` under managed $L2 \\to L3 \\to L4$ monotonic locking.
  - *Scenario 2 (Potential Cycle Outside Scope):* Detail how unmanaged ad-hoc SQL or reverse-order migrations cause $40P01$, establishing the exact boundary of the proof.
- **Clarify Detection vs Prevention:** Formally designate `deadlock_timeout` and backoff retries as operational detection/recovery mechanisms, not mathematical prevention proofs.

---

## 3. Implementation Schedule & Deliverables

| Deliverable ID | Target File Name | Primary Focus & Remediations | Status |
|:---:|:---|:---|:---:|
| **DELIV-1** | `PHASE_2_5_V3_4_10_REVISION_1_9_REMEDIATION_PLAN.md` | Strategic remediation plan and defect mapping | **DRAFTED** |
| **DELIV-2** | `PHASE_2_5_V3_4_10_REVISION_1_9_CORRECTED_SQL_CONTRACT.md` | Single-candidate atomic claim query, deep catalog verifier SQL | **PLANNED** |
| **DELIV-3** | `PHASE_2_5_V3_4_10_REVISION_1_9_SCHEMA_VERIFIER_CONTRACT.md` | Authoritative 60-assertion deep catalog verifier specification | **PLANNED** |
| **DELIV-4** | `PHASE_2_5_V3_4_10_REVISION_1_9_CONCURRENCY_ANALYSIS.md` | Savepoint analysis, queue policy, per-procedure WFG analysis | **PLANNED** |
| **DELIV-5** | `PHASE_2_5_V3_4_10_REVISION_1_9_TEST_MATRIX.md` | Unified 77-test suite with deep catalog and single-row claim tests | **PLANNED** |
| **DELIV-6** | `PHASE_2_5_V3_4_10_REVISION_1_9_REMEDIATION_REPORT.md` | Comprehensive delivery report with closure matrix and SHA-256 | **PLANNED** |

---

## 4. Governance Constraints & Verification Protocol

- **Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted).
- **Track Gate Status:** Track 1: `HOLD — PENDING INDEPENDENT RE-AUDIT`; Tracks 2 & 3: `BLOCKED`.
- **Runtime Execution:** PostgreSQL, Redis, and Valkey harnesses remain strictly `NOT AUTHORIZED`.
- **Filesystem Boundaries:** Zero modifications in `app/`, `tests/`, or `migrations/`; zero git commits or branch switches.
- **Historical Evidence:** Preserved intact in Revision 1.7 and Revision 1.8 documentation.
"""

plan_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_9_REMEDIATION_PLAN.md'
with open(plan_path, 'w', encoding='utf-8') as f:
    f.write(plan_content)
print(f"Generated {plan_path} successfully!")

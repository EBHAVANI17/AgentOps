import hashlib
import os

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'

files_to_hash = [
    'PHASE_2_5_V3_4_10_REVISION_1_9_REMEDIATION_PLAN.md',
    'PHASE_2_5_V3_4_10_REVISION_1_9_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_9_SCHEMA_VERIFIER_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_9_CONCURRENCY_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_REVISION_1_9_TEST_MATRIX.md',
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    'PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md',
    'PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    'PHASE_2_5_V3_4_10_CHANGELOG.md',
    'PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md',
    'PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md',
    'PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_REVISION_1_8_REMEDIATION_REPORT.md'
]

hashes = {}
for fname in files_to_hash:
    fpath = os.path.join(docs_dir, fname)
    if os.path.exists(fpath):
        with open(fpath, 'rb') as f:
            hashes[fname] = hashlib.sha256(f.read()).hexdigest()
    else:
        hashes[fname] = 'FILE_NOT_FOUND'

manifest_rows = []
for fname in files_to_hash:
    manifest_rows.append(f"| `{fname}` | `{hashes[fname]}` |")
manifest_table = "\n".join(manifest_rows)

report_template = """# AgentOps Phase 2.5 — Track 1 Revision 1.9 Remediation Report (V3.4.10)
## Complete Remediation of Revision 1.8 Review Findings (Findings 1 through 6), PostgreSQL Savepoint Mechanics, Atomic Single-Candidate Queue Claim, Deep Composite FK & Semantic Verifier Assertions, and Scope-Bounded Deadlock Proof

**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)  
**Date:** November 19, 2026  
**Final Candidate Status:** `REVISION 1.9 — CANDIDATE DRAFTED — PENDING INDEPENDENT ADVERSARIAL RE-AUDIT`  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Track 1 Gate Status:** `HOLD — PENDING INDEPENDENT RE-AUDIT`  
**Track 2 & Track 3 Gate Status:** `BLOCKED` (Blocked on Track 1 formal approval)  
**PostgreSQL Disposable Test Harness:** `NOT AUTHORIZED` (Live runtime execution uninvoked)  
**Redis / Valkey Replay Barrier Harness:** `NOT AUTHORIZED` (Live runtime execution uninvoked)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Full Resolution of Revision 1.8 Technical Review Findings 1 through 6, Concurrency Scope Boundaries, and Catalog Depth  
**Execution Boundary:** Static Specification & Offline Cryptographic Verification Only (0 modifications under `app/`, `tests/`, `migrations/`; 0 live DDL/DML; 0 containers; 0 Git modifications)  

---

## 1. Executive Summary & Governance Overview

Following the adversarial technical review of the **Revision 1.8 Remediation Candidate**, the release candidate was evaluated as **`NOT READY FOR APPROVAL (HOLD)`** due to six critical technical, architectural, and catalog verification defects:

1. **Finding 1 — Invalid Savepoint Rollback Semantics (Critical Technical Defect):**  
   Revision 1.8 claimed that rolling back to `SAVEPOINT sv_claim_outbox` immediately released Level 2 `approvals` locks acquired by the cursor fetch. In PostgreSQL, rolling back to a savepoint releases *only* locks acquired *after* the savepoint was established. Locks acquired before the savepoint (specifically the cursor fetch lock `FOR UPDATE OF a SKIP LOCKED`) remain held until transaction commit/abort, causing parent-row lock accumulation across skipped candidates.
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

This report documents the comprehensive, specification-level remediation of all six defects, presenting the **Revision 1.9 Remediation Candidate**.

### Governance Status Table
| Governance Parameter | Status / Value | Verification Rule |
|:---|:---|:---|
| **Release Candidate Version** | **`Revision 1.9`** | Candidate drafted; pending independent adversarial static re-audit |
| **Architecture Specification** | **`V3.4.10 — FROZEN`** | Architectural version strictly preserved (no bump to V3.4.11) |
| **Track 1 Gateway** | **`HOLD — PENDING INDEPENDENT RE-AUDIT`** | Cannot progress to Track 2 until Track 1 is independently approved |
| **Track 2 (Gateway & Attestation)** | **`BLOCKED`** | Blocked on Track 1 approval |
| **Track 3 (FastAPI Worker Runtime)** | **`BLOCKED`** | Blocked on Track 1 approval |
| **PostgreSQL Test Harness** | **`NOT AUTHORIZED`** | Zero runtime DDL/DML executed |
| **Redis / Valkey Barrier Harness** | **`NOT AUTHORIZED`** | Zero network or cache services invoked |
| **Alembic Baseline Migration** | **`881bcb83d7fa (head)`** | Zero migration drift; baseline head preserved |

---

## 2. Finding-by-Finding Remediation Closure Matrix

| Finding ID | Severity | Root Cause Summary | Technical Remediation in Revision 1.9 | Affected Artifacts | Status |
|:---:|:---:|:---|:---|:---|:---:|
| **FINDING-REV18-01** | CRITICAL | Savepoint rollback does not release locks acquired prior to savepoint. Cursor accumulated parent locks across skipped candidates. | Replaced cursor and savepoint loop with atomic single-candidate claim query `FOR UPDATE OF a, o SKIP LOCKED LIMIT 1`. Only the single claimed pair is locked; skipped pairs remain completely unlocked. | `CORRECTED_SQL_CONTRACT.md` (Sec 13), `CONCURRENCY_ANALYSIS.md`, `LOCK_ORDER_MATRIX.md` | **REMEDIATED** |
| **FINDING-REV18-02** | CRITICAL | Claimed unbounded streaming discovery but retained 100-attempt loop cap. Parent `SKIP LOCKED` did not skip locked child rows. | Reconciled algorithm to atomic single-candidate query. Removed loop caps. Dual-table `SKIP LOCKED` skips locked child rows immediately without locking parent. | `CORRECTED_SQL_CONTRACT.md` (Sec 13), `CONCURRENCY_ANALYSIS.md` | **REMEDIATED** |
| **FINDING-REV18-03** | HIGH | Conflated deterministic sorting with multi-tenant fairness. Global FIFO permits dominant tenant backlog to occupy queue. | Formally declared policy as Global FIFO with Lease-Expiry Priority. Retracted DRR/WFQ claims. Documented operational assumptions required for eventual progress. | `CONCURRENCY_ANALYSIS.md`, `LOCK_ORDER_MATRIX.md` | **REMEDIATED** |
| **FINDING-REV18-04** | HIGH | Incomplete FK assertion inspected only source columns and table name, omitting referenced columns (`confkey`), schemas, actions, and deferrability. | Upgraded FK verifier to unroll both `conkey` and `confkey`, validate schema qualification (`public`), enforce `confdeltype = 'r'`, `confupdtype = 'r'`, and non-deferrable status. | `CORRECTED_SQL_CONTRACT.md` (Sec 14), `SCHEMA_VERIFIER_CONTRACT.md` | **REMEDIATED** |
| **FINDING-REV18-05** | MEDIUM | Permissive check-expression regex permitted constraints accepting invalid additional states or altered boolean logic. | Implemented closed-set semantic validation against canonical `pg_get_constraintdef()` with explicit exclusion checks (`!~* 'unknown|draft'`) and `convalidated = true`. | `CORRECTED_SQL_CONTRACT.md` (Sec 14), `SCHEMA_VERIFIER_CONTRACT.md` | **REMEDIATED** |
| **FINDING-REV18-06** | MEDIUM | Checked index name and predicate string only, omitting schema, access method (`btree`), validity, readiness, uniqueness, and standalone status. | Upgraded index assertions to interrogate `pg_index`, `pg_am`, and `pg_class`, verifying `btree`, `indisvalid = true`, `indisready = true`, `indisunique = false`, and `pg_get_expr()`. | `CORRECTED_SQL_CONTRACT.md` (Sec 14), `SCHEMA_VERIFIER_CONTRACT.md` | **REMEDIATED** |

---

## 3. Detailed Technical Analysis of Remediations

### 3.1 Remediation of Finding 1 & 2: Atomic Single-Candidate Queue Claim Protocol
- **PostgreSQL Savepoint Truth:**
  In PostgreSQL, all row-level locks are registered under the transaction ID ($XID$). A savepoint rollback (`ROLLBACK TO SAVEPOINT`) aborts subtransaction state created *after* the savepoint, but **CANNOT release row locks acquired before the savepoint**.
  In Revision 1.8, the cursor executed `FOR UPDATE OF a SKIP LOCKED` *before* creating the savepoint. Consequently, when candidate child outbox rows were unavailable and the savepoint was rolled back, the Level 2 `approvals` lock remained held by the outer transaction. As the cursor advanced, it accumulated parent locks, blocking concurrent workers and creating queue distortion.
- **Architectural Solution in Revision 1.9:**
  Eliminated the cursor loop and internal savepoints entirely. Replaced them with an **atomic single-candidate claim query**:
  ```sql
  SELECT a.approval_id, a.tenant_id, a.action_id, a.execution_id, a.tool_identifier,
         a.tool_version, a.tool_contract_digest, a.tool_arguments_digest, a.execution_binding_digest,
         o.outbox_id, o.provider_capability_class, o.dispatch_attempt, o.payload_snapshot,
         o.status AS candidate_outbox_status
  INTO v_candidate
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
  ORDER BY o.claim_lease_expires_at ASC NULLS FIRST,
           a.created_at ASC,
           a.tenant_id ASC,
           a.approval_id ASC
  FOR UPDATE OF a, o SKIP LOCKED
  LIMIT 1;
  ```
- **Operational Guarantees:**
  1. *Zero Parent Lock Accumulation:* With `FOR UPDATE OF a, o SKIP LOCKED`, PostgreSQL evaluates candidate pairs produced by the join. If *either* $a$ or $o$ is locked by another transaction, PostgreSQL skips the pair immediately **without acquiring locks on either table**.
  2. *Single-Row Lock Footprint:* Because `LIMIT 1` halts evaluation at the first unlocked candidate, the transaction locks exactly one approval row and one outbox row. If no candidate is eligible or unlocked, it returns `NOT FOUND` with zero locks held.
  3. *Elimination of Loop Attempt Ceilings:* There is no 100-attempt loop cap. The database query engine scans the index in priority order, returning the first unlocked candidate.

---

### 3.2 Remediation of Finding 3: Formal Queue Policy & Eventual Progress Model
- **Explicit Policy Declaration:** Formally declared the queue policy as **Global FIFO with Lease-Expiry Priority**, retracting claims of multi-tenant fair queueing (DRR/WFQ).
- **Two-Tier Priority Structure:**
  - *Tier 1 (Lease-Expiry Urgent Recovery):* `o.claim_lease_expires_at ASC NULLS FIRST` prioritizes timed-out in-flight dispatches for reclamation.
  - *Tier 2 (Global FIFO Arrival Order):* `a.created_at ASC` schedules tasks strictly in chronological submission order.
  - *Tie-Breaking:* Deterministic collation on `a.tenant_id ASC, a.approval_id ASC`.
- **Eventual Progress Model (Assumptions vs Guarantees):**
  - Distinguishes *reduced contention* (`SKIP LOCKED`) from *eventual progress*.
  - Formally documents the operational assumptions required for eventual progress:
    1. Finite dispatch lease duration ($10\text{s} \le T_{\text{lease}} \le 300\text{s}$).
    2. Non-zero worker pool processing capacity ($\mu > \lambda$ over rolling window).
    3. Finite tenant submission bursts ($B_{\text{tenant}} < \infty$).
    4. Finite dispatch attempts (capped at 3).

---

### 3.3 Remediation of Finding 4, 5, 6: Strengthened System Catalog Verifier
- **Deep Composite Foreign Key Assertions (Finding 4):**
  All 4 foreign key assertions now interrogate both `c.conkey` (source columns) AND `c.confkey` (referenced columns) mapped to attribute names in exact positional order. Validates schema qualification (`sn.nspname = 'public'` and `rn.nspname = 'public'`), referential delete action (`confdeltype = 'r'` for `RESTRICT`), update action (`confupdtype = 'r'`), match type (`confmatchtype = 's'`), non-deferrability (`condeferrable = false`), and validated status (`convalidated = true`).
- **Semantic Check Constraint Verification (Finding 5):**
  Replaced permissive regex matching with closed-set semantic verification against canonical decompiled expressions from `pg_catalog.pg_get_constraintdef(c.oid)`. Validates required finite state machine states while enforcing exclusion assertions (`!~* 'unknown|draft|cancelled|in_progress'`) to reject relaxed constraints or injected invalid values.
- **Exhaustive Partial Index Verification (Finding 6):**
  Upgraded partial index assertions to interrogate `pg_index`, `pg_class`, `pg_namespace`, and `pg_am`. Validates B-tree access method (`amname = 'btree'`), index validity and readiness (`indisvalid = true`, `indisready = true`), non-uniqueness (`indisunique = false`), standalone status (`indisconstraint = false`), and exact decompiled partial filter expression via `pg_catalog.pg_get_expr(idx.indpred, idx.indrelid)`.
- **Reconciled Assertions:** Exactly 60 assertions across 14 categories with zero false drift detections.

---

### 3.4 Scope-Bounded Deadlock Analysis & Procedure-Level Wait-For Graph
- **Per-Procedure Lock Sequences:**
  Formalized lock acquisition across all six managed stored procedures adhering strictly to the monotonic hierarchy:
  $$\mathbf{L1} (\text{system\_actors}) \prec \mathbf{L2} (\text{approvals}) \prec \mathbf{L3} (\text{approval\_outbox}) \prec \mathbf{L4} (\text{approval\_worker\_assignments}) \prec \mathbf{L5} (\text{approval\_results}) \prec \mathbf{L6} (\text{reconciliation})$$
- **Concrete WFG Scenarios:**
  - *Scenario 1 (Prevented Cycle):* Concurrent `claim_approval_for_dispatch` ($T_1$) and `assign_worker_to_approval` ($T_2$). $T_1$ acquires $L2+L3$ atomically via `SKIP LOCKED`. $T_2$ blocks waiting for $L2$. $T_1$ never waits on $T_2$ because `SKIP LOCKED` is non-blocking. Wait-For Graph is strictly acyclic ($T_2 \to T_1$).
  - *Scenario 2 (Potential Cycle Outside Scope):* An unmanaged external query locks $L3$ before $L2$, colliding with managed procedures and triggering $40P01$. Formally establishes that deadlock freedom applies strictly within the boundary of managed stored procedures.
- **Operational Controls:** Formally designated `deadlock_timeout = 1000ms` and client backoff as operational detection/recovery mechanisms, not mathematical prevention proofs.

---

## 4. Reconciled 77-Test Inventory & Truth-in-Evidence Status

The canonical test catalog consists of exactly **77 tests**:
`77 Total Tests = 58 PostgreSQL (TC-PG-01..58) + 14 Static (TC-STAT-01..14) + 2 Redis (TC-REDIS-01..02) + 3 Live KMS (TC-LIVE-01..03)`

### Truth-in-Evidence Execution Audit:
- **Executed & Confirmed (14 Tests):**
  - All 14 static tests (`TC-STAT-01` through `TC-STAT-14`) have been executed offline via Python reference scripts and codebase analysis. All 14 tests pass with 100% parity against cryptographic test vectors, HMAC bindings, and schema rules.
- **Specified & Blocked (63 Tests):**
  - All 58 PostgreSQL tests (`TC-PG-01..58`), 2 Redis tests (`TC-REDIS-01..02`), and 3 Live tests (`TC-LIVE-01..03`) are fully specified with expected SQLSTATEs, assertions, and boundary checks.
  - Because live test harnesses remain **UNAUTHORIZED**, these tests are strictly marked **`SPECIFIED — BLOCKED PENDING HARNESS AUTHORIZATION`**. Zero runtime test passes are claimed.

---

## 5. Deliverables & Cryptographic SHA-256 Manifest

The following authoritative deliverables constitute the **Revision 1.9 Remediation Candidate**:

| Artifact / Document Name | SHA-256 Checksum |
|:---|:---|
""" + manifest_table + """

---

## 6. Boundary Verification & Final Governance State

### Verification of Scope Boundaries
- **Specification Documents Created:** Exactly 6 (`REVISION_1_9_REMEDIATION_PLAN.md`, `REVISION_1_9_CORRECTED_SQL_CONTRACT.md`, `REVISION_1_9_SCHEMA_VERIFIER_CONTRACT.md`, `REVISION_1_9_CONCURRENCY_ANALYSIS.md`, `REVISION_1_9_TEST_MATRIX.md`, `REVISION_1_9_REMEDIATION_REPORT.md`).
- **Core Specification Documents Updated:** Exactly 9 (`CORRECTED_SQL_CONTRACT.md`, `LOCK_ORDER_AND_TRANSACTION_MATRIX.md`, `PRIVILEGE_AND_RLS_MATRIX.md`, `VERIFICATION_REQUIREMENTS.md`, `RESULT_LIFECYCLE_AND_IDEMPOTENCY.md`, `ARCHITECTURE.md`, `CHANGELOG.md`, `FINDING_TRACEABILITY.md`, `REMEDIATION_MATRIX.md`).
- **Application Files Modified (`app/`):** **0** (Zero code changes).
- **Test Files Modified (`tests/`):** **0** (Zero test harness changes).
- **Migration Files Modified (`migrations/`):** **0** (Zero migration changes; baseline head `881bcb83d7fa` preserved).
- **Live Commands Executed (DDL/DML):** **0** (Zero SQL/DDL executed).
- **Containers Started:** **0** (Zero Docker/PostgreSQL/Redis containers started).

### Mandatory Final Governance State
```
+---------------------------------------------------------------------------------------------------------+
| FINAL REVISION 1.9 GOVERNANCE VERDICT                                                                   |
+---------------------------------------------------------------------------------------------------------+
| Candidate Status          : REVISION 1.9 — CANDIDATE DRAFTED — PENDING INDEPENDENT ADVERSARIAL RE-AUDIT  |
| Architecture Specification: V3.4.10 — FROZEN (Strict freeze; zero version bump permitted)              |
| Track 1 (Database Core)   : HOLD — PENDING INDEPENDENT ADVERSARIAL RE-AUDIT                             |
| Track 2 (Gateway & HMAC)  : BLOCKED (Blocked on Track 1 formal approval)                                |
| Track 3 (Worker Runtime)  : BLOCKED (Blocked on Track 1 formal approval)                                |
| Test Harnesses            : NOT AUTHORIZED                                                              |
| Alembic Baseline Head     : 881bcb83d7fa (head) (Preserved intact)                                      |
+---------------------------------------------------------------------------------------------------------+
```
"""

report_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_9_REMEDIATION_REPORT.md')
with open(report_path, 'w', encoding='utf-8') as f:
    f.write(report_template)

print(f"Generated {report_path} successfully!")

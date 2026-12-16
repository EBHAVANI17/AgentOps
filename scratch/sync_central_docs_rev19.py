import re

base_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'

# 1. Update CHANGELOG.md
changelog_path = f'{base_path}\\PHASE_2_5_V3_4_10_CHANGELOG.md'
with open(changelog_path, 'r', encoding='utf-8') as f:
    cl = f.read()

rev19_cl_entry = """

---

## 6. Targeted Remediation Changelog: Revision 1.9 (Adversarial Review Findings 1 to 6)

### 6.1 Correction of PostgreSQL Savepoint Semantics & Parent Lock Accumulation (Finding 1 & 2)
- Corrected the invalid architectural claim that rolling back to a savepoint releases locks acquired before that savepoint.
- In PostgreSQL, locks acquired prior to `SAVEPOINT` (including the cursor fetch lock `FOR UPDATE OF a SKIP LOCKED`) remain held until the outer transaction commits or aborts.
- Replaced the multi-row streaming cursor and savepoint loop in `claim_approval_for_dispatch` with an **atomic single-candidate claim query**:
  ```sql
  SELECT a.approval_id, a.tenant_id, o.outbox_id, ...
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
- **Zero Parent Lock Accumulation:** PostgreSQL locks both relations atomically. If either $a$ or $o$ is locked by another transaction, the pair is skipped immediately without acquiring locks on either relation.
- **Elimination of Arbitrary Loop Limits:** Removed the 100-attempt loop cap. Exactly one candidate pair is locked per transaction, or zero if no eligible candidate is unlocked.

### 6.2 Formal Queue Policy & Eventual Progress Model (Finding 2 & 3)
- Formally declared the queue policy as **Global FIFO with Lease-Expiry Priority**, retracting claims of multi-tenant fair queueing (DRR/WFQ).
- Tier 1: Lease-expiry recovery (`o.claim_lease_expires_at ASC NULLS FIRST`) prioritizes timed-out in-flight tasks for reclamation.
- Tier 2: Global FIFO arrival order (`a.created_at ASC`) schedules new tasks in chronological order across all tenants.
- Formally documented the operational envelope required for eventual progress: finite task lease duration ($T_{\\text{lease}} \\le 300\\text{s}$), non-zero worker processing capacity ($\\mu > \\lambda$), and finite tenant burst sizes.

### 6.3 Deep Composite Foreign Key System Catalog Verification (Finding 4)
- Upgraded foreign key verifier assertions in `verify_schema_drift()` to interrogate both `c.conkey` (source columns) AND `c.confkey` (referenced columns) mapped to attribute names in exact positional order.
- Validated referenced schema qualification (`rn.nspname = 'public'`), referential delete action (`confdeltype = 'r'` for `RESTRICT`), update action (`confupdtype = 'r'` for `RESTRICT`), match type (`confmatchtype = 's'` for `SIMPLE`), non-deferrability (`condeferrable = false`), and validated status (`convalidated = true`).

### 6.4 Semantic Check Constraint Expression Normalization (Finding 5)
- Replaced permissive regex matching with closed-set semantic verification against canonical decompiled expressions from `pg_catalog.pg_get_constraintdef(c.oid)`.
- Validated required finite state machine states while enforcing exclusion assertions (`!~* 'unknown|draft|cancelled|in_progress'`) to reject relaxed constraints or injected invalid values.

### 6.5 Exhaustive Partial Index Verification (Finding 6)
- Upgraded partial index assertions to interrogate `pg_index`, `pg_class`, `pg_namespace`, and `pg_am`.
- Validated B-tree access method (`amname = 'btree'`), index validity and readiness (`indisvalid = true`, `indisready = true`), non-uniqueness (`indisunique = false`), standalone status (`indisconstraint = false`), and exact decompiled partial filter expression via `pg_catalog.pg_get_expr(idx.indpred, idx.indrelid)`.

### 6.6 Scope-Bounded Deadlock Analysis & Procedure-Level Wait-For Graph
- Formalized per-procedure lock sequences, including direct row locks, lock modes, implicit FK `KEY SHARE` locks, and triggers.
- Modeled two concrete Wait-For Graph scenarios: Scenario 1 (prevented cycle under managed $L1 \\prec \\dots \\prec L6$ order) and Scenario 2 (potential cycle under unmanaged ad-hoc DML).
- Formally designated `deadlock_timeout` and backoff retries as detection/recovery controls, not mathematical prevention proofs.
"""

if "Targeted Remediation Changelog: Revision 1.9" not in cl:
    cl += rev19_cl_entry
    with open(changelog_path, 'w', encoding='utf-8') as f:
        f.write(cl)
    print("Updated CHANGELOG.md successfully!")

# 2. Update FINDING_TRACEABILITY.md
trace_path = f'{base_path}\\PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md'
with open(trace_path, 'r', encoding='utf-8') as f:
    tr = f.read()

rev19_tr_entry = """

---

## 6. Traceability Matrix for Revision 1.9 Review Findings (Findings 1 through 6)

| Finding ID | Severity | Target Area | Root Cause & Security Failure | Revision 1.9 Remediation & Evidence | Status |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **FINDING-REV18-01** | CRITICAL | PostgreSQL Savepoint & Parent Lock Accumulation | Cursor fetched parent approval with `FOR UPDATE SKIP LOCKED` before `SAVEPOINT`. Savepoint rollback does not release pre-savepoint locks, accumulating parent locks across skipped candidates. | Replaced cursor and savepoint loop with atomic single-candidate claim query `FOR UPDATE OF a, o SKIP LOCKED LIMIT 1`. Only the single claimed pair is locked; skipped pairs remain unlocked. | **REMEDIATED** |
| **FINDING-REV18-02** | CRITICAL | Starvation Proof vs Implementation Contradiction | Claimed unbounded streaming discovery but retained 100-attempt loop cap. `SKIP LOCKED` on parent did not skip candidates with locked child outbox rows. | Reconciled algorithm to atomic single-candidate query. Removed loop caps. Dual-table `SKIP LOCKED` skips locked child rows immediately without locking parent. | **REMEDIATED** |
| **FINDING-REV18-03** | HIGH | Multi-Tenant Fairness Policy Conflation | Conflated deterministic sorting with multi-tenant fairness. Global FIFO permits a tenant backlog with earlier timestamps to dominate the queue. | Formally declared policy as Global FIFO with Lease-Expiry Priority. Retracted DRR/WFQ claims. Documented operational assumptions required for eventual progress. | **REMEDIATED** |
| **FINDING-REV18-04** | HIGH | Incomplete Foreign Key Catalog Verifier | FK assertion inspected only source columns and table name, omitting referenced column array (`confkey`), schema qualification, referential actions, and deferrability. | Upgraded FK verifier to unroll both `conkey` and `confkey`, validate schema qualification (`public`), enforce `confdeltype = 'r'`, `confupdtype = 'r'`, and non-deferrable status. | **REMEDIATED** |
| **FINDING-REV18-05** | MEDIUM | Check-Expression Regex Semantic Drift | Permissive regex matching (`~* 'status.*(...)'`) permitted constraints that accepted unexpected additional states or altered boolean logic. | Implemented closed-set semantic validation against canonical `pg_get_constraintdef()` with explicit exclusion checks (`!~* 'unknown|draft|...'`) and `convalidated = true`. | **REMEDIATED** |
| **FINDING-REV18-06** | MEDIUM | Incomplete Partial Index Verification | Checked index name and predicate string only, omitting schema, access method (`btree`), validity, readiness, uniqueness, and standalone status. | Upgraded index assertions to interrogate `pg_index`, `pg_am`, and `pg_class`, verifying `btree`, `indisvalid = true`, `indisready = true`, `indisunique = false`, and `pg_get_expr()`. | **REMEDIATED** |
"""

if "Traceability Matrix for Revision 1.9 Review Findings" not in tr:
    tr += rev19_tr_entry
    with open(trace_path, 'w', encoding='utf-8') as f:
        f.write(tr)
    print("Updated FINDING_TRACEABILITY.md successfully!")

# 3. Update REMEDIATION_MATRIX.md
rem_path = f'{base_path}\\PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md'
with open(rem_path, 'r', encoding='utf-8') as f:
    rm = f.read()

rev19_rm_entry = """

---

### Domain J: Revision 1.9 Post-Review Remediations (Findings 1 through 6)

| Finding ID | Severity | Audit Defect Description | Technical Remediation in V3.4.10 Contract | Corrected Contract Location | Test Requirement | Current Status |
| :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| **FINDING-REV18-01** | CRITICAL | Savepoint Rollback Does Not Release Parent Locks | Subtransaction rollback cannot release locks acquired before savepoint. Cursor accumulated parent locks. Replaced with atomic single-candidate claim query `FOR UPDATE OF a, o SKIP LOCKED LIMIT 1`. | Section 13, Concurrency Analysis | `TC-CONCURRENCY-01` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **FINDING-REV18-02** | CRITICAL | Unbounded Cursor Contradicts 100-Attempt Loop Cap | Loop cap prevented discovery at index >100. Dual-table `SKIP LOCKED LIMIT 1` evaluates index directly with zero parent lock retention on skipped child rows. | Section 13, Concurrency Analysis | `TC-CONCURRENCY-02` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **FINDING-REV18-03** | HIGH | Conflation of Deterministic Sort with Tenant Fairness | Global FIFO permits dominant tenant backlog to occupy queue. Formally declared Global FIFO with Lease-Expiry Priority; documented operational envelope for eventual progress. | Section 13, Concurrency Analysis | `TC-CONCURRENCY-03` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **FINDING-REV18-04** | HIGH | Incomplete Foreign Key Verifier Catalog Checks | Upgraded FK assertions to inspect both `conkey` and `confkey`, schema qualification, referential delete/update actions (`RESTRICT`), and non-deferrability. | Section 14, Verifier Contract | `TC-INFRA-01..04`, `TC-DRIFT-01..03` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **FINDING-REV18-05** | MEDIUM | Permissive Check-Expression Regex | Replaced loose regex with closed-set semantic matching against canonical `pg_get_constraintdef()` and exclusion checks (`!~* 'unknown|draft'`). | Section 14, Verifier Contract | `TC-INFRA-05`, `TC-DRIFT-04` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **FINDING-REV18-06** | MEDIUM | Incomplete Partial Index Catalog Verification | Interrogated `pg_index`, `pg_am`, and `pg_class`, validating `btree`, `indisvalid = true`, `indisready = true`, `indisunique = false`, and `pg_get_expr()`. | Section 14, Verifier Contract | `TC-INFRA-06`, `TC-DRIFT-05` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
"""

if "Domain J: Revision 1.9 Post-Review Remediations" not in rm:
    rm += rev19_rm_entry
    with open(rem_path, 'w', encoding='utf-8') as f:
        f.write(rm)
    print("Updated REMEDIATION_MATRIX.md successfully!")

# 4. Update LOCK_ORDER_AND_TRANSACTION_MATRIX.md
lock_path = f'{base_path}\\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md'
with open(lock_path, 'r', encoding='utf-8') as f:
    lm = f.read()

lm = lm.replace(
    "**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)",
    "**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
lm = lm.replace(
    "**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)

# Append Section on Revision 1.9 Atomic Claim & Scope-Bounded Concurrency
if "Revision 1.9 Atomic Single-Candidate Claim & Scope-Bounded Deadlock Analysis" not in lm:
    lm += """

---

## 8. Revision 1.9 Atomic Single-Candidate Claim & Scope-Bounded Deadlock Analysis (Findings 1, 2, 3)

### 8.1 Atomic Single-Candidate Queue Claim Architecture
In **Revision 1.9**, `claim_approval_for_dispatch` eliminates the multi-row cursor and savepoint loop entirely:
1. **Atomic Dual-Table Row Lock:**
   ```sql
   SELECT a.approval_id, a.tenant_id, o.outbox_id, ...
   INTO v_candidate
   FROM public.approvals a
   JOIN public.approval_outbox o ON a.approval_id = o.approval_id AND a.tenant_id = o.tenant_id
   WHERE a.status = 'approved' AND ...
   ORDER BY o.claim_lease_expires_at ASC NULLS FIRST, a.created_at ASC, a.tenant_id ASC, a.approval_id ASC
   FOR UPDATE OF a, o SKIP LOCKED
   LIMIT 1;
   ```
2. **Zero Parent Lock Accumulation:** In PostgreSQL, `FOR UPDATE OF a, o SKIP LOCKED` requires locks on both tables. If candidate outbox $o$ is locked by another transaction, PostgreSQL skips the pair immediately without locking parent approval $a$.
3. **No Loop Caps:** The database engine scans the index in priority order, returning the first unlocked candidate or `NOT FOUND` with zero locks held.
4. **Queue Policy:** Formally declared as **Global FIFO with Lease-Expiry Priority**. Eventual progress is guaranteed under the operational assumptions of finite lease duration ($T_{\\text{lease}} \\le 300\\text{s}$), non-zero worker capacity, and finite tenant bursts.

### 8.2 Scope-Bounded Deadlock Guarantees & WFG Modeling
- **Managed Stored Procedures:** Deadlock freedom is mathematically proven for all single-item workflows adhering to the monotonic hierarchy $L1 \\prec L2 \\prec L3 \\prec L4 \\prec L5 \\prec L6$.
- **Explicit Boundary Exclusions:** Unmanaged ad-hoc DML, reverse-order reporting queries, and administrative schema alterations are explicitly excluded from the mathematical cycle-freedom guarantee.
- **Operational Controls:** `deadlock_timeout = 1000ms` and client exponential backoff are designated as operational detection/recovery mechanisms, not prevention proofs.
"""
    with open(lock_path, 'w', encoding='utf-8') as f:
        f.write(lm)
    print("Updated LOCK_ORDER_AND_TRANSACTION_MATRIX.md successfully!")

# 5. Update PRIVILEGE_AND_RLS_MATRIX.md
priv_path = f'{base_path}\\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'
with open(priv_path, 'r', encoding='utf-8') as f:
    pm = f.read()

pm = pm.replace(
    "**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)",
    "**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
pm = pm.replace(
    "**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)
with open(priv_path, 'w', encoding='utf-8') as f:
    f.write(pm)
print("Updated PRIVILEGE_AND_RLS_MATRIX.md successfully!")

# 6. Update VERIFICATION_REQUIREMENTS.md
vr_path = f'{base_path}\\PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md'
with open(vr_path, 'r', encoding='utf-8') as f:
    vm = f.read()

vm = vm.replace(
    "**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)",
    "**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
vm = vm.replace(
    "**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)
with open(vr_path, 'w', encoding='utf-8') as f:
    f.write(vm)
print("Updated VERIFICATION_REQUIREMENTS.md successfully!")

# 7. Update RESULT_LIFECYCLE_AND_IDEMPOTENCY.md
rl_path = f'{base_path}\\PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md'
with open(rl_path, 'r', encoding='utf-8') as f:
    rl = f.read()

rl = rl.replace(
    "**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)",
    "**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
rl = rl.replace(
    "**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)
with open(rl_path, 'w', encoding='utf-8') as f:
    f.write(rl)
print("Updated RESULT_LIFECYCLE_AND_IDEMPOTENCY.md successfully!")

# 8. Update ARCHITECTURE.md
arch_path = f'{base_path}\\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
with open(arch_path, 'r', encoding='utf-8') as f:
    am = f.read()

am = am.replace(
    "**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)",
    "**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
am = am.replace(
    "**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)
with open(arch_path, 'w', encoding='utf-8') as f:
    f.write(am)
print("Updated ARCHITECTURE.md successfully!")

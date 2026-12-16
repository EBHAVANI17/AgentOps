# Update central matrices for Revision 1.10
import os

docs_dir = os.path.join('agentops-platform', 'docs')

# 1. Update PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md
p1 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md')
with open(p1, 'r', encoding='utf-8') as f:
    t1 = f.read()
t1 = t1.replace('**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)', '**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)')
t1 = t1.replace('**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)', '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)')
t1 = t1.replace('SELECT ... FOR UPDATE SKIP LOCKED (L2)', 'SELECT ... FOR UPDATE NOWAIT (L2 after Outbox L3)')
t1 = t1.replace('SELECT ... FOR UPDATE SKIP LOCKED (L3)', 'SELECT ... FOR UPDATE SKIP LOCKED (L3 Outbox-First)')
with open(p1, 'w', encoding='utf-8') as f:
    f.write(t1)
print('Updated LOCK_ORDER_AND_TRANSACTION_MATRIX')

# 2. Update PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md
p2 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md')
with open(p2, 'r', encoding='utf-8') as f:
    t2 = f.read()
t2 = t2.replace('**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)', '**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)')
t2 = t2.replace('**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)', '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)')
with open(p2, 'w', encoding='utf-8') as f:
    f.write(t2)
print('Updated PRIVILEGE_AND_RLS_MATRIX')

# 3. Update PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md
p3 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md')
with open(p3, 'r', encoding='utf-8') as f:
    t3 = f.read()
t3 = t3.replace('**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)', '**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)')
t3 = t3.replace('**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)', '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)')
with open(p3, 'w', encoding='utf-8') as f:
    f.write(t3)
print('Updated VERIFICATION_REQUIREMENTS')

# 4. Update PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md
p4 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md')
with open(p4, 'r', encoding='utf-8') as f:
    t4 = f.read()
t4 = t4.replace('**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)', '**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)')
t4 = t4.replace('**Status:** REVISION 1.6 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)', '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)')
with open(p4, 'w', encoding='utf-8') as f:
    f.write(t4)
print('Updated RESULT_LIFECYCLE_AND_IDEMPOTENCY')

# 5. Update PHASE_2_5_V3_4_10_ARCHITECTURE.md
p5 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_ARCHITECTURE.md')
with open(p5, 'r', encoding='utf-8') as f:
    t5 = f.read()
t5 = t5.replace('**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)', '**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)')
t5 = t5.replace('**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)', '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)')
with open(p5, 'w', encoding='utf-8') as f:
    f.write(t5)
print('Updated ARCHITECTURE')

# 6. Update PHASE_2_5_V3_4_10_CHANGELOG.md
p6 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_CHANGELOG.md')
with open(p6, 'r', encoding='utf-8') as f:
    t6 = f.read()

rev110_changelog = """## [V3.4.10 — Revision 1.10 Candidate] — 2026-11-19

### Remediated
- **AUDIT-REV19-01 (Critical):** Corrected dual-table `SKIP LOCKED` sequential locking defect in PostgreSQL `nodeLockRows.c`. Replaced with Outbox-First Subtransaction Claim Protocol using explicit `SAVEPOINT sv_dispatch_claim`, Outbox L3 `SKIP LOCKED`, and Approvals L2 `NOWAIT`. If parent is locked (`55P03`), procedure catches exception and executes `ROLLBACK TO SAVEPOINT sv_dispatch_claim`, immediately releasing outbox lock with strictly zero lock retention.
- **AUDIT-REV19-02 (Critical):** Replaced `ORDER BY claim_lease_expires_at ASC NULLS FIRST` with a Four-Band Bounded-Burst Priority Policy with 120s Aging Anti-Starvation Promotion, eliminating priority inversion where NULL timestamps jumped ahead of expired leases.
- **AUDIT-REV19-03 (High):** Synchronized 100% of constraint names and state values in `verify_schema_drift()` with Section 5 DDL: verified `fk_outbox_composite`, `fk_assignments_composite`, `fk_results_composite`, `fk_reconciliation_composite`, `uq_outbox_approval`, `uq_execution_generation`, `uq_results_execution`, and all 11 outbox states.
- **AUDIT-REV19-04 (High):** Replaced heuristic check-constraint regex with exact canonical decompiled text comparisons against `pg_catalog.pg_get_constraintdef(c.oid)` with `convalidated = true` for all 13 approval states, 11 outbox states, 3 reconciliation event types, and 4 resolution decisions.
- **AUDIT-REV19-05 (Medium):** Reframed deadlock-freedom and progress claims as Conditional Eventual Progress bounded by a well-defined operational envelope (\u03bc > \u03bb, \u03c4_lease < 300s, max 5 retries). Provided complete pairwise procedure interaction matrix and concrete WFG models.
- **AUDIT-REV19-06 (Medium):** Upgraded schema verifier partial index assertions to unroll `idx.indkey` array against `pg_attribute`, asserting exact ordered key column array `ARRAY['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']::name[]`.

"""
if '## [V3.4.10 — Revision 1.10 Candidate]' not in t6:
    header_idx = t6.find('## [V3.4.10 — Revision 1.7 Candidate]')
    if header_idx != -1:
        t6 = t6[:header_idx] + rev110_changelog + t6[header_idx:]
    else:
        t6 = t6 + '\n\n' + rev110_changelog
    with open(p6, 'w', encoding='utf-8') as f:
        f.write(t6)
print('Updated CHANGELOG')

# 7. Update PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md
p7 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md')
with open(p7, 'r', encoding='utf-8') as f:
    t7 = f.read()

t7 = t7.replace('**Document Version:** 1.7 (Remediation Candidate — Pending Independent Re-Audit)', '**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)')
t7 = t7.replace('**Status:** READY FOR INDEPENDENT RE-AUDIT (`HOLD — REVISION 1.7 CANDIDATE PENDING INDEPENDENT RE-AUDIT`)', '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)')

rev110_trace = """
## 5. Traceability Matrix for Revision 1.9 Audit Remediations (AUDIT-REV19-01 to AUDIT-REV19-06)

| Finding ID | Severity | Audit Defect Description | V3.4.10 Rev 1.10 Corrective Specification | Architecture Section | Required Evidence | Current Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **AUDIT-REV19-01** | **Critical** | Dual-table `FOR UPDATE OF a, o SKIP LOCKED` accumulates parent locks on skipped child outbox rows due to sequential locking in `nodeLockRows.c`. | Replaced with Outbox-First Subtransaction Claim Protocol: `SAVEPOINT sv_dispatch_claim`, Outbox L3 `SKIP LOCKED`, Approvals L2 `NOWAIT`, and subtransaction rollback releasing outbox lock on contention. | Section 13, Concurrency Analysis | Formal lock lifecycle proof & `TC-CONCURRENCY-01..02` | **REMEDIATED BY SPECIFICATION** |
| **AUDIT-REV19-02** | **Critical** | `NULLS FIRST` in `ORDER BY claim_lease_expires_at ASC NULLS FIRST` placed new tasks ahead of expired leases, inverting queue priority. | Implemented Four-Band Bounded-Burst Priority Policy with 120s Aging Promotion, placing expired leases in Band 1/2 and standard pending tasks in Band 3. | Section 13, Concurrency Analysis | Priority band expression & `TC-CONCURRENCY-03` | **REMEDIATED BY SPECIFICATION** |
| **AUDIT-REV19-03** | **High** | Schema verifier asserted synthetic constraint names and 6 outbox states, contradicting Section 5 DDL names and 11 outbox states. | Synchronized verifier 100% with Section 5 DDL: verified `fk_outbox_composite`, `uq_execution_generation`, `uq_results_execution`, and all 11 outbox states. | Section 14, Verifier Contract | Exact DDL-to-verifier mapping matrix | **REMEDIATED BY SPECIFICATION** |
| **AUDIT-REV19-04** | **High** | Heuristic regex matching with negative exclusions permitted unlisted states or altered check logic. | Replaced with exact canonical decompiled text comparisons against `pg_catalog.pg_get_constraintdef(c.oid)` with `convalidated = true`. | Section 14, Verifier Contract | Canonical AST string comparisons | **REMEDIATED BY SPECIFICATION** |
| **AUDIT-REV19-05** | **Medium** | Overly broad progress claims omitted pairwise procedure-lock interaction matrix and relied on invalid atomic lock assumptions. | Reframed as Conditional Eventual Progress bounded by operational envelope (\u03bc > \u03bb, \u03c4_lease < 300s, max 5 retries); provided pairwise matrix and WFG models. | Section 13, Concurrency Analysis | Pairwise interaction matrix & WFG proofs | **REMEDIATED BY SPECIFICATION** |
| **AUDIT-REV19-06** | **Medium** | Partial index verifier inspected name and predicate only, omitting indexed key columns array. | Upgraded verifier to unroll `idx.indkey` array against `pg_attribute`, asserting exact ordered columns `ARRAY['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']::name[]`. | Section 14, Verifier Contract | Key column array assertions | **REMEDIATED BY SPECIFICATION** |
"""
if 'AUDIT-REV19-01' not in t7:
    t7 = t7 + '\n' + rev110_trace
    with open(p7, 'w', encoding='utf-8') as f:
        f.write(t7)
print('Updated FINDING_TRACEABILITY')

# 8. Update PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md
p8 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md')
with open(p8, 'r', encoding='utf-8') as f:
    t8 = f.read()

t8 = t8.replace('**Document Version:** 1.7 (Remediation Candidate — Pending Independent Re-Audit)', '**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)')
t8 = t8.replace('**Status:** READY FOR INDEPENDENT RE-AUDIT (`HOLD — REVISION 1.7 CANDIDATE PENDING INDEPENDENT RE-AUDIT`)', '**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)')

rev110_rem = """
## 7. Revision 1.10 Post-Audit Remediations (AUDIT-REV19-01 through AUDIT-REV19-06)

| Finding ID | Severity | Audit Defect Description | Technical Remediation in V3.4.10 Contract | Corrected Contract Location | Test Requirement | Current Status |
| :---: | :---: | :--- | :--- | :--- | :--- | :---: |
| **AUDIT-REV19-01** | **Critical** | Dual-table `SKIP LOCKED` accumulates parent locks on skipped child outbox rows in `nodeLockRows.c`. | Outbox-First Subtransaction Claim Protocol: `SAVEPOINT sv_dispatch_claim`, Outbox L3 `SKIP LOCKED`, Approvals L2 `NOWAIT`, and subtransaction rollback releasing outbox lock on contention. | Section 13, Concurrency Analysis | `TC-CONCURRENCY-01..02` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **AUDIT-REV19-02** | **Critical** | `NULLS FIRST` in `claim_lease_expires_at` caused priority inversion where new tasks starved expired leases. | Four-Band Bounded-Burst Priority Policy with 120s Aging Promotion, placing expired leases in Band 1/2 and standard pending work in Band 3. | Section 13, Concurrency Analysis | `TC-CONCURRENCY-03` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **AUDIT-REV19-03** | **High** | Schema verifier asserted synthetic constraint names and 6 outbox states instead of Section 5 DDL names and 11 states. | Synchronized verifier 100% with Section 5 DDL: verified `fk_outbox_composite`, `uq_execution_generation`, `uq_results_execution`, and all 11 outbox states. | Section 14, Verifier Contract | `TC-INFRA-01..04`, `TC-DRIFT-01..04` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **AUDIT-REV19-04** | **High** | Heuristic regex matching with negative exclusions permitted unlisted states or altered check logic. | Replaced with exact canonical decompiled text comparisons against `pg_catalog.pg_get_constraintdef(c.oid)` with `convalidated = true`. | Section 14, Verifier Contract | `TC-INFRA-05`, `TC-DRIFT-05` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **AUDIT-REV19-05** | **Medium** | Overly broad progress claims omitted pairwise procedure-lock interaction matrix and relied on invalid atomic lock assumptions. | Reframed as Conditional Eventual Progress bounded by operational envelope (\u03bc > \u03bb, \u03c4_lease < 300s, max 5 retries); provided pairwise matrix and WFG models. | Section 13, Concurrency Analysis | `TC-CONCURRENCY-08`, `TC-CONCURRENCY-10` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
| **AUDIT-REV19-06** | **Medium** | Partial index verifier inspected name and predicate only, omitting indexed key columns array. | Upgraded verifier to unroll `idx.indkey` array against `pg_attribute`, asserting exact ordered columns `ARRAY['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']::name[]`. | Section 14, Verifier Contract | `TC-INFRA-06`, `TC-DRIFT-06` | **REMEDIATED AT SPECIFICATION LEVEL — AWAITING RE-AUDIT** |
"""
if 'AUDIT-REV19-01' not in t8:
    t8 = t8 + '\n' + rev110_rem
    with open(p8, 'w', encoding='utf-8') as f:
        f.write(t8)
print('Updated REMEDIATION_MATRIX')

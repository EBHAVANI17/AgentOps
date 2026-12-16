with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md', 'r', encoding='utf-8') as f:
    text = f.read()

text = text.replace("**Document Version:** 1.3", "**Document Version:** 1.7")
text = text.replace("HOLD — AWAITING INDEPENDENT RE-AUDIT", "HOLD — REVISION 1.7 CANDIDATE PENDING INDEPENDENT RE-AUDIT")

new_table = """
---

## 4. Traceability Matrix for Revision 1.6 and 1.7 Audit Findings (AUDIT-REV15-01, AUDIT-REV16-01..06)

| Finding ID | Severity | Audit Defect Description | V3.4.10 Corrective Specification | Architecture Section | Current Status |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **AUDIT-REV15-01** | CRITICAL | Lock Order Inversion in `claim_approval_for_dispatch` | Outbox lock (L3) was acquired before approvals lock (L2). Implemented two-stage claim protocol with subtransaction rollback on skip. | Section 13, Lock Order Matrix | **REMEDIATED** |
| **AUDIT-REV16-01** | CRITICAL | Lock Inversion, Invalid Column, and Missing Grant in `reconcile_expired_class_c_outbox` | Inverted L3->L2 lock sequence created deadlock 40P01; queried non-existent `is_active`; lacked `GRANT EXECUTE` to `agentops_scheduler`. Enforced monotonic L2->L3->L4 order, corrected to `status = 'active'`, and added scheduler grant. | Section 11, Lock Order Matrix | **REMEDIATED** |
| **AUDIT-REV16-02** | CRITICAL | DDL Check Constraints Naming and Verifier Desynchronization | Anonymous inline check constraints generated default system names causing 7 false positive drift detections in `verify_schema_drift()`. Explicitly named all check constraints and harmonized unique/FK identifiers across DDL and verifier. | Section 5 & 14, Verifier Contract | **REMEDIATED** |
| **AUDIT-REV16-03** | HIGH | Head-of-Line Queue Starvation in Two-Stage Claim Protocol | Stage 1 candidate discovery with `LIMIT 5` caused concurrent dispatchers to collide on busy head items and starve queue. Expanded candidate discovery pool to `LIMIT 100` with subtransaction savepoints. | Section 13, Lock Order Matrix | **REMEDIATED** |
| **AUDIT-REV16-04** | MEDIUM | Inaccurate Dispatch Audit Row Insert Documentation Drift | Report narrative claimed `claim_approval_for_dispatch` wrote audit records; no dispatch audit table exists. Retracted claim and formally documented in-place operational state mutations. | Section 13, Lock Order Matrix | **REMEDIATED** |
| **AUDIT-REV16-05** | MEDIUM | Test Inventory Arithmetic Contradiction | Report claimed 56 tests for range 01..58; header claimed 73 tests. Unified canonical test catalog to exactly 77 tests (58 PG + 14 STAT + 2 REDIS + 3 LIVE = 77) across all documents. | Section 2 & 4, Test Matrix | **REMEDIATED** |
| **AUDIT-REV16-06** | LOW/MED | Missing Worker Dual-Entity State Desynchronization | When active worker assignment was missing, outbox transitioned to failed but approvals remained approved. Enforced atomic dual-entity failure transitions across both parent and child. | Section 13, State Lifecycle | **REMEDIATED** |
"""

text = text + new_table

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md', 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md successfully!")

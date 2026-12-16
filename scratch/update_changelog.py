with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CHANGELOG.md', 'r', encoding='utf-8') as f:
    text = f.read()

rev17_entry = """
## [V3.4.10 — Revision 1.7 Candidate] — 2026-11-19

### Remediated
- **AUDIT-REV16-01 (Critical):** Enforced strict monotonic lock acquisition ($\mathbf{L2} \to \mathbf{L3} \to \mathbf{L4}$) in `reconcile_expired_class_c_outbox`, eliminating circular wait-for deadlock (`40P01`) against `assign_worker_to_approval` and `ingest_approval_result`. Corrected column query from non-existent `is_active = true` to `status = 'active'` on `approval_worker_assignments`. Added missing `GRANT EXECUTE` to `agentops_scheduler`.
- **AUDIT-REV16-02 (Critical):** Explicitly declared constraint names in table DDL for check constraints (`chk_approval_status`, `chk_outbox_status`, `chk_reconciliation_event_type`, `chk_resolution_decision`, etc.) and synchronized unique and foreign key identifiers (`uq_outbox_approval`, `uq_results_execution`, `fk_outbox_composite`) with `verify_schema_drift()`, eliminating all 7 false-positive drift detections.
- **AUDIT-REV16-03 (High):** Redesigned candidate discovery in `claim_approval_for_dispatch` by expanding the discovery window from `LIMIT 5` to `LIMIT 100`, eliminating head-of-line queue starvation under concurrent worker executions.
- **AUDIT-REV16-04 (Medium):** Corrected documentation drift regarding dispatch audit logging. Formally documented that `claim_approval_for_dispatch` executes in-place operational state mutations on `public.approval_outbox` and `public.approvals` within an atomic transaction without inserting into `gateway_attestation_audit_records`.
- **AUDIT-REV16-05 (Medium):** Reconciled the canonical test inventory to exactly 77 tests ($58\text{ PostgreSQL} + 14\text{ Static} + 2\text{ Redis} + 3\text{ Live KMS} = 77\text{ Tests}$). Corrected report narrative arithmetic and obsolete specification headers.
- **AUDIT-REV16-06 (Low/Medium):** Enforced atomic dual-entity failure transitions in `claim_approval_for_dispatch` when an active worker assignment is missing, ensuring both `approval_outbox` and `approvals` transition to `'failed'` synchronously.
"""

# Insert rev17_entry right after the main header
insert_pos = text.find("## Chronological Record of Targeted Security & Integrity Corrections") + len("## Chronological Record of Targeted Security & Integrity Corrections\n")
text = text[:insert_pos] + rev17_entry + text[insert_pos:]

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CHANGELOG.md', 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated CHANGELOG.md with Revision 1.7 entry successfully!")

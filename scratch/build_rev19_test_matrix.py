with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_8_TEST_MATRIX.md', 'r', encoding='utf-8') as f:
    text = f.read()

# Update Header & Meta
text = text.replace("Track 1 Revision 1.8 Test Matrix (V3.4.10)", "Track 1 Revision 1.9 Test Matrix (V3.4.10)")
text = text.replace("**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)", "**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)")
text = text.replace("**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)", "**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)")
text = text.replace(
    "**Scope:** Reconciled 77-Test Suite, Deep Catalog Verification, Anti-Starvation Streaming Queue Tests, and Truth-in-Evidence Matrix",
    "**Scope:** Reconciled 77-Test Suite, Deep Composite FK & Semantic Verifier Assertions, Atomic Single-Candidate Queue Claim Tests, and Truth-in-Evidence Matrix"
)

# Replace narrative regarding Revision 1.8 and 1.9
old_rev_narrative = """In **Revision 1.8**, the 77-test suite is updated to incorporate the specific verification criteria mandated by the Revision 1.7 audit:
1. **Dynamic Streaming Queue Claim (`AUDIT-REV17-01`):** `TC-CONCURRENCY-01` and `TC-CONCURRENCY-02` now explicitly verify streaming candidate traversal, anti-starvation across deep queues (depth > 100), and subtransaction rollback hygiene when candidate outbox rows are locked.
2. **Deep Catalog Verifier Invariants (`AUDIT-REV17-02`):** `TC-INFRA-01` through `TC-INFRA-06` verify column array ordering (`pg_constraint.conkey`), canonical regex expression matching on check constraints (`pg_get_constraintdef`), and partial index predicates (`pg_get_expr`).
3. **Scope-Qualified Concurrency Guarantees (`AUDIT-REV17-03`):** Concurrency test specifications clearly differentiate between single-item procedural execution (guaranteed cycle-free) and intra-level multi-row reconciliation batching."""

new_rev_narrative = """In **Revision 1.9**, the 77-test suite is updated to incorporate the specific verification criteria mandated by the Revision 1.8 adversarial review:
1. **Atomic Single-Candidate Queue Claim (Finding 1 & 2):** `TC-CONCURRENCY-01` and `TC-CONCURRENCY-02` now verify atomic dual-table locking via `FOR UPDATE OF a, o SKIP LOCKED LIMIT 1`, confirming zero parent-row lock accumulation on skipped candidates, immediate non-blocking skip semantics, and no loop attempt ceilings.
2. **Deep Composite FK & Semantic Verifier Assertions (Finding 4, 5, 6):** `TC-INFRA-01` through `TC-INFRA-06` verify composite foreign key source AND referenced column arrays (`conkey` + `confkey`), schema qualification, referential delete/update actions (`confdeltype = 'r'`), closed-set check constraint expression validation, and index completeness (access method, validity, readiness, and partial predicates).
3. **Scope-Bounded Concurrency Verification:** Concurrency test specifications clearly differentiate between single-item procedural execution (guaranteed cycle-free) and intra-level multi-row reconciliation batching, explicitly isolating unmanaged ad-hoc DML."""

text = text.replace(old_rev_narrative, new_rev_narrative)

# Update TC-CONCURRENCY-01 and TC-CONCURRENCY-02 descriptions
text = text.replace(
    "Dynamic Streaming Queue Claim (Anti-Starvation L2 -> L3 Monotonic)",
    "Atomic Single-Candidate Queue Claim (Zero Parent Lock Accumulation, L2+L3 Non-Blocking)"
)
text = text.replace(
    "Deep Queue Traversal Past Unclaimable Candidates (Anti-Starvation)",
    "Non-Blocking Skip of Locked Child Outbox Rows Without Parent Lock Retention"
)

# Update Verifier descriptions in crosswalk
text = text.replace(
    "Deep 60-Assertion Catalog Drift Verifier (`drift_detected = false`)",
    "Deep 60-Assertion Catalog Drift Verifier with Composite FK & Closed-Set Checks (`drift_detected = false`)"
)

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_9_TEST_MATRIX.md', 'w', encoding='utf-8') as f:
    f.write(text)

print("Generated PHASE_2_5_V3_4_10_REVISION_1_9_TEST_MATRIX.md successfully!")

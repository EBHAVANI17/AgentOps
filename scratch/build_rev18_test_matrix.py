with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_7_TEST_MATRIX.md', 'r', encoding='utf-8') as f:
    text = f.read()

# Update Header & Meta
text = text.replace("Track 1 Revision 1.7 Test Matrix (V3.4.10)", "Track 1 Revision 1.8 Test Matrix (V3.4.10)")
text = text.replace("**Document Version:** 1.7 (Remediation Candidate — Pending Independent Static Re-Audit)", "**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)")
text = text.replace("**Status:** REVISION 1.7 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)", "**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)")
text = text.replace(
    "**Scope:** Reconciled 77-Test Suite, Canonical Domain Inventory, Execution Aliases, and Truth-in-Evidence Matrix",
    "**Scope:** Reconciled 77-Test Suite, Deep Catalog Verification, Anti-Starvation Streaming Queue Tests, and Truth-in-Evidence Matrix"
)

# Replace narrative regarding Revision 1.7 and 1.8
old_exec_summary = """In **Revision 1.6**, an arithmetic contradiction existed between the delivery report narrative (which claimed *"56 tests (TC-PG-01..58)"*) and the test inventory header (which retained an obsolete *"73 Enumerated Test Cases"* from Revision 1.4).

In **Revision 1.7**, the test catalog is rigorously unified across all documentation. There is exactly **one canonical test suite of 77 tests**:
$$\mathbf{77\text{ Total Tests}} = 58\text{ PostgreSQL (TC-PG-01..58)} + 14\text{ Static (TC-STAT-01..14)} + 2\text{ Redis (TC-REDIS-01..02)} + 3\text{ Live KMS (TC-LIVE-01..03)}$$"""

new_exec_summary = """In **Revision 1.7**, the test catalog was unified into exactly **one canonical test suite of 77 tests**:
$$\mathbf{77\text{ Total Tests}} = 58\text{ PostgreSQL (TC-PG-01..58)} + 14\text{ Static (TC-STAT-01..14)} + 2\text{ Redis (TC-REDIS-01..02)} + 3\text{ Live KMS (TC-LIVE-01..03)}$$

In **Revision 1.8**, the 77-test suite is updated to incorporate the specific verification criteria mandated by the Revision 1.7 audit:
1. **Dynamic Streaming Queue Claim (`AUDIT-REV17-01`):** `TC-CONCURRENCY-01` and `TC-CONCURRENCY-02` now explicitly verify streaming candidate traversal, anti-starvation across deep queues (depth > 100), and subtransaction rollback hygiene when candidate outbox rows are locked.
2. **Deep Catalog Verifier Invariants (`AUDIT-REV17-02`):** `TC-INFRA-01` through `TC-INFRA-06` verify column array ordering (`pg_constraint.conkey`), canonical regex expression matching on check constraints (`pg_get_constraintdef`), and partial index predicates (`pg_get_expr`).
3. **Scope-Qualified Concurrency Guarantees (`AUDIT-REV17-03`):** Concurrency test specifications clearly differentiate between single-item procedural execution (guaranteed cycle-free) and intra-level multi-row reconciliation batching."""

text = text.replace(old_exec_summary, new_exec_summary)

# Update TC-CONCURRENCY-01 and TC-CONCURRENCY-02 descriptions
text = text.replace(
    "Two-Stage Queue Claim Protocol (L2 -> L3 Monotonic)",
    "Dynamic Streaming Queue Claim (Anti-Starvation L2 -> L3 Monotonic)"
)
text = text.replace(
    "Candidate Discovery Rollback Isolation (`70001`)",
    "Deep Queue Traversal Past Unclaimable Candidates (Anti-Starvation)"
)

# Update Verifier descriptions in crosswalk
text = text.replace(
    "60-Assertion Catalog Verifier Execution (`drift_detected = false`)",
    "Deep 60-Assertion Catalog Drift Verifier (`drift_detected = false`)"
)

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_8_TEST_MATRIX.md', 'w', encoding='utf-8') as f:
    f.write(text)

print("Generated PHASE_2_5_V3_4_10_REVISION_1_8_TEST_MATRIX.md successfully!")

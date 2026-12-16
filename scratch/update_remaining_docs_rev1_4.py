import os, re

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"

# 1. Update ARCHITECTURE.md
arch_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_ARCHITECTURE.md")
contract_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")

with open(contract_path, "r", encoding="utf-8") as f:
    contract_text = f.read()

with open(arch_path, "r", encoding="utf-8") as f:
    arch_text = f.read()

arch_text = arch_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
arch_text = arch_text.replace("Revision 1.3", "Revision 1.4")
arch_text = arch_text.replace("64 Enumerated Verification Requirements", "73 Enumerated Verification Requirements")
arch_text = arch_text.replace("64 unique tests", "73 unique tests")
arch_text = arch_text.replace("64 Total Test Cases", "73 Total Test Cases")

# Synchronize SQL contract inside ARCHITECTURE.md
# In ARCHITECTURE.md, the SQL contract begins around Section 6/8
c_start = contract_text.find("```sql")
c_end = contract_text.rfind("```")
if c_start != -1 and c_end != -1:
    contract_sql = contract_text[c_start:c_end+3]
    # Find SQL block in ARCHITECTURE.md
    # Look for "## 8. Authoritative Production SQL Contract" or similar
    sql_header = "## 8. Authoritative Production SQL Contract"
    h_idx = arch_text.find(sql_header)
    if h_idx != -1:
        a_sql_start = arch_text.find("```sql", h_idx)
        a_sql_end = arch_text.find("## 9.", a_sql_start)
        if a_sql_end != -1:
            a_last_code = arch_text.rfind("```", a_sql_start, a_sql_end)
            if a_last_code != -1:
                arch_text = arch_text[:a_sql_start] + contract_sql + "\n\n" + arch_text[a_sql_end:]

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(arch_text)
print("ARCHITECTURE.md updated.")

# 2. Update FINDING_TRACEABILITY.md
trace_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md")
with open(trace_path, "r", encoding="utf-8") as f:
    trace_text = f.read()

trace_text = trace_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
trace_text = trace_text.replace("Revision 1.3", "Revision 1.4")

rev13_findings_trace = """
### Revision 1.3 Adversarial Audit Findings Traceability (Remediated in Revision 1.4 Candidate)

| Finding ID | Severity | Target Area | Root Cause & Security Failure | Revision 1.4 Remediation & Evidence | Status |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **AUDIT-REV13-01** | CRITICAL | Stored Procedure Tenant Context Sequencing | Attestation audit insert occurred before `set_config('agentops.authenticated_tenant')` under `FORCE RLS`, failing on 100% of calls. | Re-sequenced all 4 attestation procedures: HMAC verification -> `set_config(..., true)` -> audit record insert. | **REMEDIATED** |
| **AUDIT-REV13-02** | CRITICAL | Queue Consumer Execution under Fail-Closed RLS | Dispatcher and reconciliation queries scanned `approval_outbox` before tenant context was set, returning 0 rows. | Introduced dedicated `agentops_queue_admin` role (`NOLOGIN`, `BYPASSRLS`) as function owner for queue procedures. Application roles have zero direct table DML and no BYPASSRLS. | **REMEDIATED** |
| **AUDIT-REV13-03** | CRITICAL | Cryptographic Preimage Hex Values | Vector 1 and Vector 2 preimage hex strings had domain prefixes swapped in published specification. | Corrected preimage hex strings in `CRYPTOGRAPHIC_BINDING_SPECIFICATION.md`. All 4 vectors independently verified matching. | **REMEDIATED** |
| **AUDIT-REV13-04** | HIGH | `create_approval()` Idempotency & Action Conflict | `payload_snapshot` and `expires_at` omitted from duplicate check; action ID reuse under differing execution caused raw database constraint errors. | Added explicit action collision check raising `CONFLICTING_ACTION_REQUEST` and included all 9 immutable request fields in duplicate comparison. | **REMEDIATED** |
| **AUDIT-REV13-05** | HIGH | Schema Drift Verification Completeness | `verify_schema_drift()` checked only 5 columns, 2 policies, 2 procedures, and 1 DML revocation. | Comprehensively expanded `verify_schema_drift()` to 38 catalog assertions covering all 8 tables, constraints, foreign keys, RLS policies, procedure ownerships, and role revocations. | **REMEDIATED** |
| **AUDIT-REV13-06** | MEDIUM | Master Test Inventory Reconciliation | Inconsistent test count (64 claimed vs 73 actual unique test IDs). | Authoritatively reconciled inventory across all documents to exactly 73 unique tests (14 Static, 54 PG Harness, 2 Redis Harness, 3 Live Env). | **REMEDIATED** |
| **AUDIT-REV13-07** | LOW | Cryptographic Key Validation & Clean Error Handling | Redundant secret decoding blocks and decoding prior to regex format check. | Removed duplicate decode block; enforced `^[0-9a-fA-F]{64}$` regex check strictly before `decode()`, raising standard error code `55000`. | **REMEDIATED** |
| **AUDIT-REV13-08** | LOW | Advisory Lock Key Delimiter Ambiguity & Collision Math | Naive concatenation permitted delimiter ambiguity; unqualified $P < 10^{-15}$ claim contradicted birthday bound. | Added length-prefixing `length(p_caller_tenant_id)::text` to lock key; documented exact birthday bound probabilities ($k=1k: 2.71\\times 10^{-14}, k=100k: 2.71\\times 10^{-10}, k=1M: 2.71\\times 10^{-8}$). | **REMEDIATED** |
"""

if "AUDIT-REV13-01" not in trace_text:
    trace_text += "\n" + rev13_findings_trace

with open(trace_path, "w", encoding="utf-8") as f:
    f.write(trace_text)
print("FINDING_TRACEABILITY.md updated.")

# 3. Update REMEDIATION_MATRIX.md
rem_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md")
with open(rem_path, "r", encoding="utf-8") as f:
    rem_text = f.read()

rem_text = rem_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
rem_text = rem_text.replace("Revision 1.3", "Revision 1.4")
if "AUDIT-REV13-01" not in rem_text:
    rem_text += "\n" + rev13_findings_trace

with open(rem_path, "w", encoding="utf-8") as f:
    f.write(rem_text)
print("REMEDIATION_MATRIX.md updated.")

# 4. Update SECURITY_REMEDIATION.md
sec_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_SECURITY_REMEDIATION.md")
with open(sec_path, "r", encoding="utf-8") as f:
    sec_text = f.read()

sec_text = sec_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
sec_text = sec_text.replace("Revision 1.3", "Revision 1.4")
if "AUDIT-REV13-01" not in sec_text:
    sec_text += "\n" + rev13_findings_trace

with open(sec_path, "w", encoding="utf-8") as f:
    f.write(sec_text)
print("SECURITY_REMEDIATION.md updated.")

# 5. Update CHANGELOG.md
change_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_CHANGELOG.md")
with open(change_path, "r", encoding="utf-8") as f:
    change_text = f.read()

change_text = change_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
change_text = change_text.replace("Revision 1.3", "Revision 1.4")

changelog_entry = """
## [V3.4.10 — Revision 1.4 Candidate] — 2026-11-19

### Remediated
- **AUDIT-REV13-01 (Critical):** Corrected tenant context sequencing in all four attestation procedures (`create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`). `set_config('agentops.authenticated_tenant', ..., true)` now executes strictly after HMAC signature verification and before the audit record insertion, eliminating RLS check violation `42501`.
- **AUDIT-REV13-02 (Critical):** Introduced dedicated internal queue administrative role `agentops_queue_admin` (`NOLOGIN`, `BYPASSRLS`) as function owner for `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`. Resolves background queue consumer starvation under fail-closed RLS without weakening table isolation policies.
- **AUDIT-REV13-03 (Critical):** Repaired swapped `Preimage Hex` strings for Test Vector 1 (`AGENTOPS-ASSIGN-WORKER-V1:`) and Test Vector 2 (`AGENTOPS-INGEST-RESULT-V1:`). All 4 vectors independently verified matching expected HMAC digests.
- **AUDIT-REV13-04 (High):** Completed approval creation duplicate detection by including all 9 immutable request fields (`payload_snapshot` and `expires_at` added) and implementing explicit action collision detection raising `CONFLICTING_ACTION_REQUEST`.
- **AUDIT-REV13-05 (High):** Comprehensively expanded `verify_schema_drift()` from 12 checks to 38 catalog assertions covering all 8 tables, column types, check constraints, foreign keys, unique constraints, RLS policies, trigger functions, procedure ownerships, and DML revocations.
- **AUDIT-REV13-06 (Medium):** Reconciled test inventory arithmetic across all documents to exactly 73 unique tests (14 Static, 54 PG Harness, 2 Redis Harness, 3 Live Env).
- **AUDIT-REV13-07 (Low):** Removed redundant secret decoding blocks; enforced `^[0-9a-fA-F]{64}$` regex validation prior to `decode()` across all stored procedures.
- **AUDIT-REV13-08 (Low):** Eliminated delimiter collision ambiguity in 64-bit advisory lock key via length prefixing `length(p_caller_tenant_id)::text`; corrected birthday-bound collision documentation.
"""

if "[V3.4.10 — Revision 1.4 Candidate]" not in change_text:
    # insert at the top after header
    h_idx = change_text.find("# AgentOps Phase 2.5")
    insert_pos = change_text.find("\n\n", h_idx) + 2
    change_text = change_text[:insert_pos] + changelog_entry + "\n" + change_text[insert_pos:]

with open(change_path, "w", encoding="utf-8") as f:
    f.write(change_text)
print("CHANGELOG.md updated.")

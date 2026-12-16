# update_audit10_with_finding.py
import os
import hashlib

WORKSPACE = os.path.abspath("agentops-platform")
BRAIN = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"
DOC_PATH = os.path.join(WORKSPACE, "docs", "PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_10_INDEPENDENT_VERIFICATION_REPORT.md")
BRAIN_PATH = os.path.join(BRAIN, "PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_10_INDEPENDENT_VERIFICATION_REPORT.md")

with open(DOC_PATH, "r", encoding="utf-8") as f:
    c = f.read()

# Replace verdict
c = c.replace(
    "### **VERDICT: READY FOR RUNTIME AUTHORIZATION REVIEW**",
    "### **VERDICT: CONDITIONAL — REMEDIATION REQUIRED**"
)
c = c.replace(
    "AUDIT 10 VERDICT:                READY FOR RUNTIME AUTHORIZATION REVIEW",
    "AUDIT 10 VERDICT:                CONDITIONAL — REMEDIATION REQUIRED"
)
c = c.replace(
    "### **RECOMMENDATION: AUTHORIZE POSTGRESQL 16 RUNTIME HARNESS EXECUTION**",
    "### **RECOMMENDATION: EXECUTE TARGETED REMEDIATION FOR SCH-07 & BOOTSTRAP PHASE 6 PRIOR TO RUNTIME AUTHORIZATION**"
)

# Insert FINDING-AUDIT10-01 into Section 13 (Unresolved Findings Log)
old_sec13 = """## 13. UNRESOLVED FINDINGS LOG

| Finding ID | Severity | File | Description | Impact | Action Required | Runtime Auth Blocker? |
|---|---|---|---|---|---|---|
| `OBS-AUDIT10-01` | **INFORMATIONAL** | `tests/db/orchestrate_concurrency_stress.py` | Pytest default discovery pattern matches `test_*.py`, requiring explicit invocation or `-o python_files="test_*.py orchestrate_*.py"` to include `orchestrate_concurrency_stress.py`. | No impact on execution correctness. Test runner scripts already invoke both test suites explicitly. | None required. Standard practice for dedicated orchestration suites. | **NO** |
| `OBS-AUDIT10-02` | **INFORMATIONAL** | `tests/db/bootstrap_test_db.py` | Additive default expressions (`DEFAULT gen_random_uuid()`, `DEFAULT clock_timestamp()`) in baseline DDL for `audit_events`. | Backwards-compatible; simplifies test fixture insertion without violating schema constraints. | None. Retain defaults. | **NO** |

**Zero CRITICAL, HIGH, MEDIUM, or LOW findings remain unresolved.**"""

new_sec13 = """## 13. UNRESOLVED FINDINGS LOG

| Finding ID | Severity | File | Description | Impact | Action Required | Runtime Auth Blocker? |
|---|---|---|---|---|---|---|
| `FINDING-AUDIT10-01` | **HIGH** | `tests/db/bootstrap_test_db.py` (L401) & `tests/db/test_schema_and_security.py` (L334) | Stale return column names queried from `public.verify_schema_drift()`. Queries `assertion_name, status, observed_value` instead of canonical `assertion_id, assertion_type, object_identifier, drift_detected, remediation_hint`. | Immediate `UndefinedColumn` error upon live execution of bootstrap Phase 6 self-validation and test `SCH-07`. | Update call sites to query canonical columns and assert `drift_detected IS FALSE`. | **YES (Targeted Fix Required)** |
| `OBS-AUDIT10-01` | **INFORMATIONAL** | `tests/db/orchestrate_concurrency_stress.py` | Pytest default discovery pattern matches `test_*.py`, requiring explicit invocation or `-o python_files="test_*.py orchestrate_*.py"` to include `orchestrate_concurrency_stress.py`. | No impact on execution correctness. Test runner scripts already invoke both test suites explicitly. | None required. Standard practice for dedicated orchestration suites. | **NO** |
| `OBS-AUDIT10-02` | **INFORMATIONAL** | `tests/db/bootstrap_test_db.py` | Additive default expressions (`DEFAULT gen_random_uuid()`, `DEFAULT clock_timestamp()`) in baseline DDL for `audit_events`. | Backwards-compatible; simplifies test fixture insertion without violating schema constraints. | None. Retain defaults. | **NO** |

### **Detailed Technical Analysis of FINDING-AUDIT10-01:**
1. **Canonical Signature in V3.4.10 Revision 1.10 Contract:**
   `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` (lines 2210–2217) and `docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` (lines 179–186) define:
   ```sql
   CREATE OR REPLACE FUNCTION public.verify_schema_drift()
   RETURNS TABLE (
       assertion_id INTEGER,
       assertion_type TEXT,
       object_identifier TEXT,
       drift_detected BOOLEAN,
       remediation_hint TEXT
   )
   ```
2. **Defective Call Sites:**
   - In `tests/db/bootstrap_test_db.py` line 401:
     ```python
     cur.execute("SELECT assertion_id, assertion_name, status FROM public.verify_schema_drift();")
     rows = cur.fetchall()
     fails = [r for r in rows if r[2] != 'PASS']
     ```
   - In `tests/db/test_schema_and_security.py` line 334 (`test_sch_07`):
     ```python
     cur.execute("SELECT assertion_id, assertion_name, status, observed_value FROM public.verify_schema_drift();")
     rows = cur.fetchall()
     fails = [r for r in rows if r[2] != "PASS"]
     ```
3. **Remediation Specification:**
   Update both call sites to:
   ```python
   cur.execute("SELECT assertion_id, assertion_type, object_identifier, drift_detected, remediation_hint FROM public.verify_schema_drift();")
   rows = cur.fetchall()
   fails = [r for r in rows if r[3] is True]
   ```"""

c = c.replace(old_sec13, new_sec13)

with open(DOC_PATH, "w", encoding="utf-8") as f:
    f.write(c)

with open(BRAIN_PATH, "w", encoding="utf-8") as f:
    f.write(c)

print(f"Updated docs report: {DOC_PATH} ({len(c):,} chars)")
print(f"Updated brain report: {BRAIN_PATH} ({len(c):,} chars)")

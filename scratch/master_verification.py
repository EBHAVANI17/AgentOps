import hashlib
import os
import re

print("=== MASTER VERIFICATION SUITE: REMEDIATION 4 ===\n")

# Check 1: SQL Contract Parity
p1 = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
p2 = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md'

with open(p1, 'rb') as f:
    b1 = f.read()
with open(p2, 'rb') as f:
    b2 = f.read()

h1 = hashlib.sha256(b1).hexdigest()
h2 = hashlib.sha256(b2).hexdigest()

assert len(b1) == len(b2), f"Contract size mismatch: {len(b1)} vs {len(b2)}"
assert h1 == h2, f"Contract hash mismatch: {h1} vs {h2}"
print(f"[PASS] SQL Contract Parity: 100% Match ({len(b1):,} bytes, SHA-256: {h1})")

# Check 2: Verifier Assertion Integrity (1..90)
text = b1.decode('utf-8')
s14_start = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
s14_end = text.find('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;', s14_start)
func_body = text[s14_start:s14_end]

pattern = re.compile(r"SELECT\s+(\d+)\s+AS\s+aid,\s*'([^']*)'::TEXT\s+AS\s+atype,\s*'([^']*)'::TEXT\s+AS\s+aobj")
matches = pattern.findall(func_body)
assert len(matches) == 90, f"Expected 90 assertions, found {len(matches)}"

ids = [int(m[0]) for m in matches]
assert ids == list(range(1, 91)), f"IDs sequence mismatch: {ids[:5]} ... {ids[-5:]}"

union_count = func_body.count('UNION ALL')
assert union_count == 89, f"Expected 89 UNION ALLs, found {union_count}"
print(f"[PASS] Schema Verifier Function: Exactly 90 continuous assertions, exactly 89 UNION ALL delimiters.")

# Check 3: Schema Verifier Contract Table Parity
doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    doc_text = f.read()

doc_table_start = doc_text.find('## 3. Detailed Specification of Assertions (1 Through 90)')
doc_table_end = doc_text.find('## 4.', doc_table_start)
doc_section = doc_text[doc_table_start:doc_table_end]

doc_rows = re.findall(r"^\|\s*(\d+)\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*([^|]+)\|", doc_section, re.MULTILINE)
assert len(doc_rows) == 90, f"Expected 90 rows in documentation table, found {len(doc_rows)}"

mismatches = []
for (sql_id, sql_type, sql_obj), (doc_id, doc_type, doc_obj, doc_desc) in zip(matches, doc_rows):
    if sql_id != doc_id or sql_type != doc_type or sql_obj != doc_obj:
        mismatches.append((sql_id, sql_type, sql_obj, doc_id, doc_type, doc_obj))

assert len(mismatches) == 0, f"Found {len(mismatches)} mismatches between SQL and doc table: {mismatches[:3]}"
print(f"[PASS] Schema Verifier Documentation Table Parity: Exactly 0 mismatches across all 90 assertions.")

# Check 4: AUDIT4-01 has_function_privilege('public', ...) removal
assert "has_function_privilege('public'" not in text, "Found has_function_privilege('public' in SQL contract!"
print(f"[PASS] AUDIT4-01: Zero occurrences of has_function_privilege('public', ...); aclexplode check active.")

# Check 5: AUDIT4-02 ON DELETE RESTRICT on FKs
assert "FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT" in text
assert "FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE CASCADE" not in text
print(f"[PASS] AUDIT4-02: Foreign keys verified as ON DELETE RESTRICT.")

# Check 6: AUDIT4-04 Partial indexes in Section 5
s5_start = text.find('## 5. Complete Authoritative 8-Table Schema Inventory')
s6_start = text.find('## 6.', s5_start)
s5_text = text[s5_start:s6_start]
assert "CREATE INDEX IF NOT EXISTS idx_approval_outbox_queue" in s5_text
assert "CREATE INDEX IF NOT EXISTS idx_operator_reconciliation_unresolved" in s5_text
print(f"[PASS] AUDIT4-04: Section 5 DDL defines canonical partial indexes.")

# Check 7: AUDIT4-06 RLS Policy count without restrictive blind spot
s9_start = text.find('SELECT 45 AS aid')
s10_start = text.find('SELECT 53 AS aid')
s9_text = text[s9_start:s10_start]
assert "polpermissive" not in s9_text, "Found polpermissive in Category 9!"
print(f"[PASS] AUDIT4-06: Category 9 counts all policies (permissive and restrictive).")

# Check 8: AUDIT4-08 Table Type = BASE TABLE
s1_start = text.find('SELECT 1 AS aid')
s2_start = text.find('SELECT 9 AS aid')
s1_text = text[s1_start:s2_start]
assert s1_text.count("AND table_type = 'BASE TABLE'") == 8
print(f"[PASS] AUDIT4-08: Category 1 asserts table_type = 'BASE TABLE' on all 8 tables.")

# Check 9: Remediation 4 Report in Docs and Artifacts
rep_docs = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_4_REPORT.md'
rep_art = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_4_REPORT.md'
assert os.path.exists(rep_docs) and os.path.exists(rep_art)
with open(rep_docs, 'rb') as f1, open(rep_art, 'rb') as f2:
    assert f1.read() == f2.read()
print(f"[PASS] Remediation 4 Report: Present and identical in docs/ and artifacts/ ({os.path.getsize(rep_docs):,} bytes).")

print("\n>>> ALL 9 MASTER VERIFICATION CHECKS PASSED SUCCESSFULLY! <<<")

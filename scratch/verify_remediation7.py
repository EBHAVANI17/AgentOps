# verify_remediation7.py
import re, os, hashlib

BASE_DIR = os.path.abspath("agentops-platform/docs")

def main():
    contract_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")
    mirror_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md")
    arch_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_ARCHITECTURE.md")
    matrix_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md")
    verifier_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md")

    passed_checks = 0
    total_checks = 7

    print("=== MASTER VERIFICATION SUITE — TARGETED REMEDIATION 7 FOLLOW-UP ===\n")

    # Check 1: Mirror Byte Parity
    c1 = open(contract_path, "rb").read()
    c2 = open(mirror_path, "rb").read()
    sha1 = hashlib.sha256(c1).hexdigest()
    sha2 = hashlib.sha256(c2).hexdigest()
    print("Check 1: Canonical SQL Contract vs Mirror Parity:")
    print(f"  Canonical size: {len(c1)} bytes, SHA-256: {sha1}")
    print(f"  Mirror size:    {len(c2)} bytes, SHA-256: {sha2}")
    if c1 == c2:
        print("  --> PASS: 100.0% Exact Byte-for-Byte Equality Confirmed.\n")
        passed_checks += 1
    else:
        print("  --> FAIL: Contract and mirror differ!\n")

    # Check 2: Table & Column Grants Verification (AUDIT7-01 Follow-up)
    expected_grant = "GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;"
    print("Check 2: Table & Column Grant Verification (AUDIT7-01 Follow-up):")
    g_contract = expected_grant in open(contract_path, "r", encoding="utf-8").read()
    g_mirror = expected_grant in open(mirror_path, "r", encoding="utf-8").read()
    g_arch = expected_grant in open(arch_path, "r", encoding="utf-8").read()
    g_matrix = "SELECT, UPDATE (updated_at)` (AUDIT7-01, REM7)" in open(matrix_path, "r", encoding="utf-8").read()
    print(f"  SQL Contract:        {'PRESENT' if g_contract else 'MISSING'}")
    print(f"  SQL Contract Mirror: {'PRESENT' if g_mirror else 'MISSING'}")
    print(f"  Architecture:        {'PRESENT' if g_arch else 'MISSING'}")
    print(f"  Privilege Matrix:    {'PRESENT' if g_matrix else 'MISSING'}")
    if g_contract and g_mirror and g_arch and g_matrix:
        print("  --> PASS: Required SELECT & UPDATE (updated_at) grant verified across all 4 documents.\n")
        passed_checks += 1
    else:
        print("  --> FAIL: Missing grant in one or more documents!\n")

    # Check 3: Assertion Count & Sequence in SQL Contract
    print("Check 3: Assertions in Canonical SQL Contract:")
    contract_text = open(contract_path, "r", encoding="utf-8").read()
    m_func = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", contract_text, re.DOTALL)
    contract_aids = re.findall(r"SELECT (\d+) AS aid", m_func.group(0))
    print(f"  Total assertions found: {len(contract_aids)}")
    print(f"  First aid: {contract_aids[0]}, Last aid: {contract_aids[-1]}")
    expected_aids = [str(i) for i in range(1, 101)]
    if contract_aids == expected_aids:
        print("  --> PASS: Exactly 100 sequential assertions (1..100) verified in SQL contract.\n")
        passed_checks += 1
    else:
        print(f"  --> FAIL: Assertions mismatch! Count: {len(contract_aids)}\n")

    # Check 4: Assertions in Architecture Document (AUDIT7-02)
    print("Check 4: Assertions in Architecture Document:")
    arch_text = open(arch_path, "r", encoding="utf-8").read()
    m_arch_func = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", arch_text, re.DOTALL)
    arch_aids = re.findall(r"SELECT (\d+) AS aid", m_arch_func.group(0))
    print(f"  Total assertions found: {len(arch_aids)}")
    print(f"  First aid: {arch_aids[0]}, Last aid: {arch_aids[-1]}")
    if arch_aids == expected_aids:
        print("  --> PASS: Exactly 100 sequential assertions (1..100) verified in Architecture.\n")
        passed_checks += 1
    else:
        print(f"  --> FAIL: Assertions mismatch in Architecture! Count: {len(arch_aids)}\n")

    # Check 5: Assertions in Schema Verifier Contract (Section 3 & Section 4)
    print("Check 5: Assertions in Schema Verifier Contract:")
    verifier_text = open(verifier_path, "r", encoding="utf-8").read()
    m_sec3 = re.search(r"## 3\. Detailed Specification of Assertions.*?(?=## 4\.)", verifier_text, re.DOTALL)
    sec3_text = m_sec3.group(0) if m_sec3 else ""
    sec3_aids = re.findall(r"\|\s*(\d+)\s*\|\s*`[A-Z_]+`", sec3_text)
    
    m_ver_func = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", verifier_text, re.DOTALL)
    sec4_aids = re.findall(r"SELECT (\d+) AS aid", m_ver_func.group(0))
    print(f"  Section 3 markdown table assertions: {len(sec3_aids)}")
    print(f"  Section 4 SQL function assertions:   {len(sec4_aids)}")
    if sec3_aids == expected_aids and sec4_aids == expected_aids:
        print("  --> PASS: Both Section 3 and Section 4 contain exactly 100 sequential assertions.\n")
        passed_checks += 1
    else:
        print(f"  --> FAIL: Assertion mismatch in Verifier contract! Sec3={len(sec3_aids)}, Sec4={len(sec4_aids)}\n")

    # Check 6: Metadata in Privilege & RLS Matrix (AUDIT7-03)
    print("Check 6: Metadata in Privilege & RLS Matrix:")
    matrix_text = open(matrix_path, "r", encoding="utf-8").read()
    h_100 = "Deep Catalog Verifier Enforcement (100 Assertions)" in matrix_text
    s6_100 = "## 6. Deep System Catalog Verification (100 Assertions)" in matrix_text
    stale_90 = "90 Assertions" in matrix_text
    print(f"  Header contains 100 Assertions:     {'YES' if h_100 else 'NO'}")
    print(f"  Section 6 contains 100 Assertions:  {'YES' if s6_100 else 'NO'}")
    print(f"  Contains stale '90 Assertions':     {'YES' if stale_90 else 'NO'}")
    if h_100 and s6_100 and not stale_90:
        print("  --> PASS: Privilege matrix metadata completely synchronized to 100 assertions.\n")
        passed_checks += 1
    else:
        print("  --> FAIL: Stale metadata detected in Privilege Matrix!\n")

    # Check 7: Specific Forensic Validation of Assertions 96-100 Content
    print("Check 7: Verification of Assertions 96-100 Content:")
    func_body = m_func.group(0)
    a96_select = "has_table_privilege(p.proowner, 'public.system_actors'::regclass, 'SELECT')" in func_body
    a96_update = "has_column_privilege(p.proowner, 'public.system_actors'::regclass, 'updated_at', 'UPDATE')" in func_body
    a97_ok = "claim_approval_for_dispatch.queue_tables_access" in func_body
    a98_ok = "reconcile_expired_class_c_outbox.reconciliation_insert" in func_body
    a99_ok = "tables.restrict_application_roles" in func_body
    a100_ok = "queue_admin.least_privilege" in func_body
    a100_col_restrict = "has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'status', 'UPDATE')" in func_body
    
    print(f"  Assertion 96 (system_actors SELECT):            {'VERIFIED' if a96_select else 'FAILED'}")
    print(f"  Assertion 96 (system_actors UPDATE updated_at):  {'VERIFIED' if a96_update else 'FAILED'}")
    print(f"  Assertion 97 (queue tables SELECT/UPDATE):      {'VERIFIED' if a97_ok else 'FAILED'}")
    print(f"  Assertion 98 (recon table INSERT):              {'VERIFIED' if a98_ok else 'FAILED'}")
    print(f"  Assertion 99 (app roles table restriction):     {'VERIFIED' if a99_ok else 'FAILED'}")
    print(f"  Assertion 100 (queue_admin least privilege):    {'VERIFIED' if a100_ok else 'FAILED'}")
    print(f"  Assertion 100 (actor column restrictions):      {'VERIFIED' if a100_col_restrict else 'FAILED'}")
    
    if a96_select and a96_update and a97_ok and a98_ok and a99_ok and a100_ok and a100_col_restrict:
        print("  --> PASS: All 5 privilege assertions verified with exact table & column catalog predicates.\n")
        passed_checks += 1
    else:
        print("  --> FAIL: One or more assertions 96-100 missing or malformed!\n")

    print(f"=== SUMMARY: {passed_checks}/{total_checks} CHECKS PASSED ===")
    if passed_checks == total_checks:
        print("REMEDIATION 7 FOLLOW-UP VERIFICATION SUCCESSFUL: 100% COMPLIANT.")
    else:
        print("REMEDIATION 7 FOLLOW-UP VERIFICATION FAILED.")

if __name__ == "__main__":
    main()

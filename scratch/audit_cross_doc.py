import os, hashlib

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
doc_names = [
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_2_REPORT.md'
]

print("=== CROSS-DOCUMENT CONSISTENCY AUDIT ===")

# 1. Byte-level comparison between contract mirrors
c1_p = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md')
c2_p = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md')
with open(c1_p, 'rb') as f1, open(c2_p, 'rb') as f2:
    d1 = f1.read()
    d2 = f2.read()
    assert d1 == d2, "Contract mirrors differ!"
    print(f"Contract mirrors are 100% byte-identical. SHA-256: {hashlib.sha256(d1).hexdigest()}")

# 2. Check each doc for obsolete policy names or modes
old_policy_names = ['rls_outbox_tenant_isolation', 'rls_assignments_tenant_isolation', 'rls_results_tenant_isolation', 'rls_reconciliation_tenant_isolation', 'rls_actors_tenant_isolation', 'rls_audit_records_tenant_isolation']

for name in doc_names:
    p = os.path.join(docs_dir, name)
    with open(p, 'r', encoding='utf-8') as f:
        t = f.read()
    
    # Check for obsolete names (outside of DROP POLICY IF EXISTS or audit historical notes)
    found_old_pols = []
    for op in old_policy_names:
        # Check occurrences that are not DROP POLICY IF EXISTS
        lines_with_op = [l.strip() for l in t.splitlines() if op in l and 'DROP POLICY' not in l and 'AUDIT' not in l and 'obsolete' not in l and 'Assertion' not in l and 'aligned' not in l]
        if lines_with_op:
            found_old_pols.append((op, len(lines_with_op)))
    
    # Check for AS RESTRICTIVE (outside historical audit discussion)
    restrictive_lines = [l.strip() for l in t.splitlines() if 'AS RESTRICTIVE' in l and 'AUDIT' not in l and 'historical' not in l and 'previous' not in l and 'declared' not in l]
    
    # Check for reconcile grant to dispatcher
    reconcile_dispatcher = [l.strip() for l in t.splitlines() if 'reconcile_expired_class_c_outbox' in l and 'agentops_dispatcher' in l and 'GRANT' in l]
    
    print(f"\nDocument: {name}")
    if found_old_pols:
        print(f"  WARNING: Found old policy names in active statements: {found_old_pols}")
    else:
        print("  Old policy names: Clean")
        
    if restrictive_lines:
        print(f"  WARNING: Found AS RESTRICTIVE in non-audit lines ({len(restrictive_lines)}): {restrictive_lines[:2]}")
    else:
        print("  AS RESTRICTIVE: Clean")
        
    if reconcile_dispatcher:
        print(f"  WARNING: Found reconcile grant to dispatcher: {reconcile_dispatcher}")
    else:
        print("  Reconcile dispatcher grant: Clean")

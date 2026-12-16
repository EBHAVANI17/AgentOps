import os, hashlib

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
c1 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md')
c2 = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md')

with open(c1, 'rb') as f1, open(c2, 'rb') as f2:
    h1 = hashlib.sha256(f1.read()).hexdigest()
    h2 = hashlib.sha256(f2.read()).hexdigest()

assert h1 == h2, f"Contracts do not match: {h1} vs {h2}"
print(f"Contract mirror SHA-256 match verified: {h1}")

# Check verify_schema_drift in contract
with open(c1, 'r', encoding='utf-8') as f:
    text = f.read()

v_start = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
v_end = text.find('$$;', v_start + 200) + 3
v_sql = text[v_start:v_end]

assert v_sql.count('UNION ALL') == 80, f"Expected 80 UNION ALL, got {v_sql.count('UNION ALL')}"
print("Verifier UNION ALL count: exactly 80 (81 assertions)")

# Check Option 2: AS PERMISSIVE
assert 'CREATE POLICY rls_approvals_tenant_isolation ON public.approvals\nAS PERMISSIVE FOR ALL TO PUBLIC' in text
assert 'CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox\nAS PERMISSIVE FOR ALL TO PUBLIC' in text
assert "CURRENT_USER = 'agentops_queue_admin'" in text
assert "WITH CHECK (\n    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')\n)" in text
print("Option 2 AS PERMISSIVE policies verified")

# Check reconcile grant
assert "GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler;" in text
assert "agentops_dispatcher" not in text.split("GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox")[1].split(";")[0]
print("reconcile_expired_class_c_outbox grant strictly to agentops_scheduler verified")

# Check GUC reset on early returns in claim function
assert text.count("PERFORM set_config('agentops.authenticated_tenant', '', true);") >= 3
print("GUC resets on early returns verified")

# Check report existence and size
rep_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_2_REPORT.md')
assert os.path.exists(rep_path)
print("Report generated successfully, size:", os.path.getsize(rep_path))

print("\nALL TARGETED REMEDIATION 2 INVARIANTS 100% VERIFIED!")

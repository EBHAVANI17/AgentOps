import os, re

arch_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'

with open(contract_path, 'r', encoding='utf-8') as f:
    c_text = f.read()

with open(arch_path, 'r', encoding='utf-8') as f:
    a_text = f.read()

# 1. In Architecture, find lines with AS RESTRICTIVE in Section 6
# Let's inspect where Section 6 is in Architecture
sec6_c_start = c_text.find('-- 6.2 System-Scoped Table: gateway_security_config')
sec6_c_end = c_text.find('## 7. Cryptographic Helpers', sec6_c_start)
sec6_c_sql = c_text[sec6_c_start:sec6_c_end].strip()

sec6_a_start = a_text.find('-- 6.2 System-Scoped Table: gateway_security_config')
sec6_a_end = a_text.find('## 7. Cryptographic Helpers', sec6_a_start)

if sec6_a_start != -1 and sec6_a_end != -1:
    a_text = a_text[:sec6_a_start] + sec6_c_sql + '\n\n' + a_text[sec6_a_end:]
    print("Replaced Section 6 in Architecture with contract Section 6.")
else:
    # Look for earlier occurrences around lines 370-450
    print("Checking lines around 370-450 in Architecture...")

# Check any other occurrences of AS RESTRICTIVE in Architecture
a_text = a_text.replace('AS RESTRICTIVE FOR ALL TO PUBLIC', 'AS PERMISSIVE FOR ALL TO PUBLIC')

# Replace old policy names in Architecture
a_text = a_text.replace('rls_outbox_tenant_isolation', 'rls_approval_outbox_tenant_isolation')
a_text = a_text.replace('rls_assignments_tenant_isolation', 'rls_approval_assignments_tenant_isolation')
a_text = a_text.replace('rls_results_tenant_isolation', 'rls_approval_results_tenant_isolation')
a_text = a_text.replace('rls_reconciliation_tenant_isolation', 'rls_operator_recon_tenant_isolation')
a_text = a_text.replace('rls_actors_tenant_isolation', 'rls_system_actors_tenant_isolation')
a_text = a_text.replace('rls_audit_records_tenant_isolation', 'rls_attestation_audit_tenant_isolation')

# 2. Fix reconcile grants to dispatcher in Architecture
old_rec_grant = "GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_dispatcher, agentops_runtime;"
new_rec_grant = "REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) FROM PUBLIC;\nGRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler;"
a_text = a_text.replace(old_rec_grant, new_rec_grant)

old_rec_grant_alt = "GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler, agentops_dispatcher, agentops_runtime;"
a_text = a_text.replace(old_rec_grant_alt, new_rec_grant)

# 3. Replace claim function in Architecture with new claim function
claim_start = c_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
claim_end = c_text.find('ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;', claim_start) + len('ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;')
claim_sql = c_text[claim_start:claim_end]

arch_claim_start = a_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
if arch_claim_start != -1:
    arch_claim_end = a_text.find('ALTER FUNCTION public.claim_approval_for_dispatch', arch_claim_start)
    if arch_claim_end != -1:
        arch_claim_end = a_text.find(';', arch_claim_end) + 1
        a_text = a_text[:arch_claim_start] + claim_sql + a_text[arch_claim_end:]
        print("Replaced claim_approval_for_dispatch in Architecture.")

# 4. Replace reconcile function in Architecture with new reconcile function
rec_start = c_text.find('CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(')
rec_end = c_text.find('ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_queue_admin;', rec_start) + len('ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_queue_admin;')
rec_sql = c_text[rec_start:rec_end]

arch_rec_start = a_text.find('CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(')
if arch_rec_start != -1:
    arch_rec_end = a_text.find('ALTER FUNCTION public.reconcile_expired_class_c_outbox', arch_rec_start)
    if arch_rec_end != -1:
        arch_rec_end = a_text.find(';', arch_rec_end) + 1
        a_text = a_text[:arch_rec_start] + rec_sql + a_text[arch_rec_end:]
        print("Replaced reconcile_expired_class_c_outbox in Architecture.")

with open(arch_path, 'w', encoding='utf-8') as f:
    f.write(a_text)

print("Updated PHASE_2_5_V3_4_10_ARCHITECTURE.md successfully.")

import os, re, hashlib, shutil
from generate_81_assertions import generate_assertions_sql

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

new_verifier_sql = generate_assertions_sql()

# 1. Update PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md
contract_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md')
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Replace Section 6 RLS policies with standardized canonical names and surgical outbox policy
old_sec6_pattern = r'-- 6\.2 System-Scoped Table: gateway_security_config[\s\S]*?-- 7\. Cryptographic Helpers'
new_sec6 = """-- 6.2 System-Scoped Table: gateway_security_config
-- Accessible only by agentops_db_owner
DROP POLICY IF EXISTS rls_security_config_owner_only ON public.gateway_security_config;
CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (CURRENT_USER = 'agentops_db_owner')
WITH CHECK (CURRENT_USER = 'agentops_db_owner');

-- 6.3 Tenant-Scoped Tables: Database-Enforced Fail-Closed Tenant Isolation with Surgical Queue Exemption (AUDIT-REV110-02)
-- When agentops.authenticated_tenant is set (via set_config in authenticated procedures),
-- RLS enforces tenant_id match for EVERY role (including agentops_db_owner via FORCE RLS).
-- When agentops.authenticated_tenant is NULL or empty, application roles see 0 rows.
-- On public.approval_outbox, a surgical USING exemption is granted to CURRENT_USER = 'agentops_queue_admin'
-- (a dedicated NOLOGIN security-definer owner) solely to discover pending cross-tenant queue candidates.
-- All write operations (WITH CHECK) on approval_outbox strictly require tenant_id = current_setting('agentops.authenticated_tenant', true).
-- All other 7 tables enforce absolute tenant isolation with zero queue admin exemption.

DROP POLICY IF EXISTS rls_approvals_tenant_isolation ON public.approvals;
CREATE POLICY rls_approvals_tenant_isolation ON public.approvals
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_approval_outbox_tenant_isolation ON public.approval_outbox;
DROP POLICY IF EXISTS rls_outbox_tenant_isolation ON public.approval_outbox;
CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    CURRENT_USER = 'agentops_queue_admin'
    OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments;
DROP POLICY IF EXISTS rls_assignments_tenant_isolation ON public.approval_worker_assignments;
CREATE POLICY rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_approval_results_tenant_isolation ON public.approval_results;
DROP POLICY IF EXISTS rls_results_tenant_isolation ON public.approval_results;
CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records;
DROP POLICY IF EXISTS rls_reconciliation_tenant_isolation ON public.operator_reconciliation_records;
CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_system_actors_tenant_isolation ON public.system_actors;
DROP POLICY IF EXISTS rls_actors_tenant_isolation ON public.system_actors;
CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records;
DROP POLICY IF EXISTS rls_audit_records_tenant_isolation ON public.gateway_attestation_audit_records;
CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

---

## 7. Cryptographic Helpers"""

text = re.sub(old_sec6_pattern, lambda m: new_sec6, text)

# Replace Section 14 verify_schema_drift() with new 81-assertion implementation
old_sec14_pattern = r'## 14\. Infrastructure Schema Drift Verifier[\s\S]*?ALTER FUNCTION public\.verify_schema_drift\(\) OWNER TO agentops_db_owner;'
new_sec14 = f"""## 14. Infrastructure Schema Drift Verifier (AUDIT-10-06, AUDIT-REV13-05, AUDIT-REV14-03, AUDIT-REV15-02, AUDIT-REV15-03, AUDIT-REV110-01, AUDIT-REV110-03)
{new_verifier_sql}"""

text = re.sub(old_sec14_pattern, lambda m: new_sec14, text)

with open(contract_path, 'w', encoding='utf-8') as f:
    f.write(text)
print("Updated PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")

# Mirror exact copy to PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md
rev_contract_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md')
shutil.copyfile(contract_path, rev_contract_path)
print("Mirrored exact copy to PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md")

# Verify SHA-256 match between both copies
with open(contract_path, 'rb') as f1, open(rev_contract_path, 'rb') as f2:
    h1 = hashlib.sha256(f1.read()).hexdigest()
    h2 = hashlib.sha256(f2.read()).hexdigest()
assert h1 == h2, "Contract mirror mismatch!"
print(f"Contracts verified identical. SHA-256: {h1}")

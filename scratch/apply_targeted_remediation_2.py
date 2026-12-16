import os, re, hashlib, shutil
import sys
sys.path.append(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch')
from generate_81_assertions_v2 import generate_assertions_sql_v2

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
contract_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md')
rev_contract_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md')

new_verifier_sql = generate_assertions_sql_v2()

with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Update Section 6: All policies declared AS PERMISSIVE
old_sec6_pattern = r'-- 6\.2 System-Scoped Table: gateway_security_config[\s\S]*?## 7\. Cryptographic Helpers'
new_sec6 = """-- 6.2 System-Scoped Table: gateway_security_config
-- Accessible only by agentops_db_owner
DROP POLICY IF EXISTS rls_security_config_owner_only ON public.gateway_security_config;
CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config
AS PERMISSIVE FOR ALL TO PUBLIC
USING (CURRENT_USER = 'agentops_db_owner')
WITH CHECK (CURRENT_USER = 'agentops_db_owner');

-- 6.3 Tenant-Scoped Tables: Explicit Permissive Tenant Isolation with Surgical Queue Exemption (AUDIT-REV110-POST-01)
-- Under PostgreSQL 16.2+ kernel RLS semantics (src/backend/rewrite/rowsecurity.c), access requires at least
-- one applicable PERMISSIVE policy to evaluate to true. In the absence of a permissive policy, PostgreSQL denies all access.
-- When agentops.authenticated_tenant is set (via set_config in authenticated procedures),
-- RLS permits rows matching tenant_id for authorized roles.
-- When agentops.authenticated_tenant is NULL or empty, the policy evaluates to FALSE, rejecting all rows (strict fail-closed).
-- On public.approval_outbox, the USING clause explicitly permits CURRENT_USER = 'agentops_queue_admin'
-- (a dedicated NOLOGIN security-definer routine owner) solely to read pending candidate tasks across tenants.
-- For writes (INSERT/UPDATE), WITH CHECK strictly enforces tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '').
-- All other 7 tables enforce absolute tenant isolation with zero queue admin exemption.

DROP POLICY IF EXISTS rls_approvals_tenant_isolation ON public.approvals;
CREATE POLICY rls_approvals_tenant_isolation ON public.approvals
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_approval_outbox_tenant_isolation ON public.approval_outbox;
DROP POLICY IF EXISTS rls_outbox_tenant_isolation ON public.approval_outbox;
CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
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
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_approval_results_tenant_isolation ON public.approval_results;
DROP POLICY IF EXISTS rls_results_tenant_isolation ON public.approval_results;
CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records;
DROP POLICY IF EXISTS rls_reconciliation_tenant_isolation ON public.operator_reconciliation_records;
CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_system_actors_tenant_isolation ON public.system_actors;
DROP POLICY IF EXISTS rls_actors_tenant_isolation ON public.system_actors;
CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records;
DROP POLICY IF EXISTS rls_audit_records_tenant_isolation ON public.gateway_attestation_audit_records;
CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

---

## 7. Cryptographic Helpers"""

assert re.search(old_sec6_pattern, text) is not None, "Failed to match old_sec6_pattern!"
text = re.sub(old_sec6_pattern, lambda m: new_sec6, text)

# 2. Update Section 11 line 1519: align reconcile_expired_class_c_outbox grant
old_grant = "GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler, agentops_dispatcher, agentops_runtime;"
new_grant = "GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler;"
text = text.replace(old_grant, new_grant)

# 3. In claim_approval_for_dispatch: add GUC reset on early returns
text = text.replace(
    "IF v_candidate_attempt_count > v_max_candidate_attempts THEN\n            -- Attempt budget exhausted; return empty cleanly (strictly 0 locks retained)\n            RETURN;\n        END IF;",
    "IF v_candidate_attempt_count > v_max_candidate_attempts THEN\n            -- Attempt budget exhausted; return empty cleanly (strictly 0 locks retained)\n            PERFORM set_config('agentops.authenticated_tenant', '', true);\n            RETURN;\n        END IF;"
)

text = text.replace(
    "            -- If no eligible candidate found, return empty cleanly (0 locks held)\n            IF NOT FOUND THEN\n                RETURN;\n            END IF;",
    "            -- If no eligible candidate found, return empty cleanly (0 locks held)\n            IF NOT FOUND THEN\n                PERFORM set_config('agentops.authenticated_tenant', '', true);\n                RETURN;\n            END IF;"
)

text = text.replace(
    "    -- If no candidate was claimed without contention, exit cleanly (0 locks held)\n    IF NOT v_candidate_found THEN\n        RETURN;\n    END IF;",
    "    -- If no candidate was claimed without contention, exit cleanly (0 locks held)\n    IF NOT v_candidate_found THEN\n        PERFORM set_config('agentops.authenticated_tenant', '', true);\n        RETURN;\n    END IF;"
)

# 4. Replace Section 14 verify_schema_drift() with new_verifier_sql
old_sec14_pattern = r'## 14\. Infrastructure Schema Drift Verifier[\s\S]*?ALTER FUNCTION public\.verify_schema_drift\(\) OWNER TO agentops_db_owner;'
new_sec14 = f"""## 14. Infrastructure Schema Drift Verifier (AUDIT-10-06, AUDIT-REV13-05, AUDIT-REV14-03, AUDIT-REV15-02, AUDIT-REV15-03, AUDIT-REV110-01, AUDIT-REV110-03, AUDIT-REV110-POST-01, AUDIT-REV110-POST-02, AUDIT-REV110-POST-03)
{new_verifier_sql}"""

assert re.search(old_sec14_pattern, text) is not None, "Failed to match old_sec14_pattern!"
text = re.sub(old_sec14_pattern, lambda m: new_sec14, text)

with open(contract_path, 'w', encoding='utf-8') as f:
    f.write(text)
print("Updated PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")

# Mirror exact copy
shutil.copyfile(contract_path, rev_contract_path)
print("Mirrored exact copy to PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md")

with open(contract_path, 'rb') as f1, open(rev_contract_path, 'rb') as f2:
    h1 = hashlib.sha256(f1.read()).hexdigest()
    h2 = hashlib.sha256(f2.read()).hexdigest()
assert h1 == h2
print(f"Verified contract mirror SHA-256: {h1}")

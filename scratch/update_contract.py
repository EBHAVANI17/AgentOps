import re

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

start_fn = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
end_fn = text.find('GRANT EXECUTE ON FUNCTION public.verify_schema_drift()', start_fn)
assert start_fn != -1 and end_fn != -1

new_body = """CREATE OR REPLACE FUNCTION public.verify_schema_drift()
RETURNS TABLE (
    object_type TEXT,
    object_name TEXT,
    drift_detected BOOLEAN,
    remediation_hint TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    -- 1. Verify All 8 Authoritative Schema Tables
    RETURN QUERY
    SELECT 'TABLE'::TEXT, 'public.gateway_security_config'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'gateway_security_config'),
           'Create table public.gateway_security_config'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.gateway_attestation_audit_records'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'),
           'Create table public.gateway_attestation_audit_records'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.system_actors'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'system_actors'),
           'Create table public.system_actors'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.approvals'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approvals'),
           'Create table public.approvals'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.approval_outbox'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_outbox'),
           'Create table public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.approval_worker_assignments'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'),
           'Create table public.approval_worker_assignments'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.approval_results'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_results'),
           'Create table public.approval_results'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.operator_reconciliation_records'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'),
           'Create table public.operator_reconciliation_records'::TEXT

    -- 2. Verify Key Column Definitions, Data Types & Nullability
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'approvals.execution_id'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND column_name = 'execution_id' AND data_type = 'uuid' AND is_nullable = 'NO'
           ),
           'Add column execution_id UUID NOT NULL to public.approvals'::TEXT
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'approvals.execution_binding_digest'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND column_name = 'execution_binding_digest' AND data_type = 'text' AND is_nullable = 'NO'
           ),
           'Add column execution_binding_digest TEXT NOT NULL to public.approvals'::TEXT
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'approval_outbox.provider_capability_class'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                 AND column_name = 'provider_capability_class' AND data_type = 'text' AND is_nullable = 'NO'
           ),
           'Add column provider_capability_class TEXT NOT NULL to public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'approval_results.assignment_generation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approval_results'
                 AND column_name = 'assignment_generation' AND data_type = 'integer' AND is_nullable = 'NO'
           ),
           'Add column assignment_generation INTEGER NOT NULL CHECK (assignment_generation > 0) to public.approval_results'::TEXT
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'operator_reconciliation_records.tamper_evident_payload_snapshot'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND column_name = 'tamper_evident_payload_snapshot' AND data_type = 'jsonb' AND is_nullable = 'NO'
           ),
           'Add column tamper_evident_payload_snapshot JSONB NOT NULL to public.operator_reconciliation_records'::TEXT

    -- 3. Verify Constraints (Primary, Unique, Foreign Key, Check)
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'gateway_security_config.ck_gateway_secret_format'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conname = 'ck_gateway_secret_format' AND conrelid = 'public.gateway_security_config'::regclass
           ),
           'Add check constraint ck_gateway_secret_format enforcing 64 hex characters on gateway_security_config'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'approvals.uq_approval_execution'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conname = 'uq_approval_execution' AND conrelid = 'public.approvals'::regclass
           ),
           'Add unique constraint uq_approval_execution (tenant_id, execution_id) on public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'approval_outbox.fk_outbox_approval_composite'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conname = 'fk_outbox_approval_composite' AND conrelid = 'public.approval_outbox'::regclass
                 AND confdeltype = 'r'
           ),
           'Add foreign key fk_outbox_approval_composite (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'gateway_attestation_audit_records.uq_gateway_audit_tenant_nonce'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conname = 'uq_gateway_audit_tenant_nonce' AND conrelid = 'public.gateway_attestation_audit_records'::regclass
           ),
           'Add unique constraint uq_gateway_audit_tenant_nonce (tenant_id, nonce) on public.gateway_attestation_audit_records'::TEXT

    -- 4. Verify Partial & Ordinary Indexes
    UNION ALL
    SELECT 'INDEX'::TEXT, 'uq_successful_result_per_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_indexes
               WHERE schemaname = 'public' AND tablename = 'approval_results'
                 AND indexname = 'uq_successful_result_per_approval'
           ),
           'Create partial unique index uq_successful_result_per_approval ON approval_results(tenant_id, approval_id) WHERE result_status = ''succeeded'''::TEXT

    -- 5. Verify Append-Only Trigger
    UNION ALL
    SELECT 'TRIGGER'::TEXT, 'trg_reconciliation_append_only'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_trigger
               WHERE tgname = 'trg_reconciliation_append_only' AND tgrelid = 'public.operator_reconciliation_records'::regclass
                 AND tgenabled = 'O'
           ),
           'Create trigger trg_reconciliation_append_only on operator_reconciliation_records'::TEXT

    -- 6. Verify RLS & FORCE RLS on All Tables
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.gateway_security_config'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.gateway_security_config'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.gateway_attestation_audit_records'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.gateway_attestation_audit_records'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approvals'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'approvals' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.approvals'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_outbox'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'approval_outbox' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_worker_assignments'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.approval_worker_assignments'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_results'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'approval_results' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.approval_results'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.operator_reconciliation_records'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.system_actors'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'system_actors' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.system_actors'::TEXT

    -- 7. Verify RLS Policy Expressions: Strict Fail-Closed (REV12-01) & No Owner Fallback
    UNION ALL
    SELECT 'RLS_POLICY_PREDICATE'::TEXT, 'rls_approvals_tenant_isolation'::TEXT,
           EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.approvals'::regclass
                 AND (
                     pg_get_expr(p.polqual, p.polrelid) LIKE '%agentops_db_owner%' OR
                     pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%nullif(current_setting(%'
                 )
           ),
           'Remediate rls_approvals_tenant_isolation to strict fail-closed: eliminate agentops_db_owner fallback'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_PREDICATE'::TEXT, 'rls_outbox_tenant_isolation'::TEXT,
           EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.approval_outbox'::regclass
                 AND (
                     pg_get_expr(p.polqual, p.polrelid) LIKE '%agentops_db_owner%' OR
                     pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%nullif(current_setting(%'
                 )
           ),
           'Remediate rls_outbox_tenant_isolation to strict fail-closed: eliminate agentops_db_owner fallback'::TEXT

    -- 8. Verify SECURITY DEFINER & Ownership on API Functions
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.create_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
           ),
           'Ensure public.create_approval is SECURITY DEFINER and owned by agentops_db_owner'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.ingest_approval_result'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
           ),
           'Ensure public.ingest_approval_result is SECURITY DEFINER and owned by agentops_db_owner'::TEXT

    -- 9. Verify Privilege Revocation: Zero Direct DML for Application Roles
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approvals -> agentops_runtime'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND grantee = 'agentops_runtime'
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.approvals FROM agentops_runtime'::TEXT;
END;
$$;
"""

text = text[:start_fn] + new_body + text[end_fn:]
with open(contract_path, 'w', encoding='utf-8') as f:
    f.write(text)
print('verify_schema_drift replaced successfully in SQL contract.')

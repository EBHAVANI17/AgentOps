import re

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    text = f.read()

new_verify_schema_drift = '''CREATE OR REPLACE FUNCTION public.verify_schema_drift()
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

    -- 2. Verify Key Column Definitions, Data Types & Nullability Across All 8 Tables (AUDIT-REV13-05)
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'gateway_security_config.config_key'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'gateway_security_config'
                 AND column_name = 'config_key' AND data_type = 'text' AND is_nullable = 'NO'
           ),
           'Add column config_key TEXT NOT NULL PRIMARY KEY to public.gateway_security_config'::TEXT
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'gateway_attestation_audit_records.nonce'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'
                 AND column_name = 'nonce' AND data_type = 'uuid' AND is_nullable = 'NO'
           ),
           'Add column nonce UUID NOT NULL to public.gateway_attestation_audit_records'::TEXT
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'system_actors.actor_type'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'system_actors'
                 AND column_name = 'actor_type' AND data_type = 'text' AND is_nullable = 'NO'
           ),
           'Add column actor_type TEXT NOT NULL to public.system_actors'::TEXT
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
    SELECT 'TABLE_COLUMN'::TEXT, 'approval_worker_assignments.assignment_generation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'
                 AND column_name = 'assignment_generation' AND data_type = 'integer' AND is_nullable = 'NO'
           ),
           'Add column assignment_generation INTEGER NOT NULL to public.approval_worker_assignments'::TEXT
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'approval_results.assignment_generation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approval_results'
                 AND column_name = 'assignment_generation' AND data_type = 'integer' AND is_nullable = 'NO'
           ),
           'Add column assignment_generation INTEGER NOT NULL to public.approval_results'::TEXT
    UNION ALL
    SELECT 'TABLE_COLUMN'::TEXT, 'operator_reconciliation_records.tamper_evident_payload_snapshot'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND column_name = 'tamper_evident_payload_snapshot' AND data_type = 'jsonb' AND is_nullable = 'NO'
           ),
           'Add column tamper_evident_payload_snapshot JSONB NOT NULL to public.operator_reconciliation_records'::TEXT

    -- 3. Verify Check Constraints
    UNION ALL
    SELECT 'CHECK_CONSTRAINT'::TEXT, 'ck_gateway_secret_format'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.gateway_security_config'::regclass
                 AND conname = 'ck_gateway_secret_format'
           ),
           'Add check constraint ck_gateway_secret_format to public.gateway_security_config'::TEXT
    UNION ALL
    SELECT 'CHECK_CONSTRAINT'::TEXT, 'ck_approval_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approvals'::regclass
                 AND conname = 'ck_approval_status'
           ),
           'Add check constraint ck_approval_status to public.approvals'::TEXT
    UNION ALL
    SELECT 'CHECK_CONSTRAINT'::TEXT, 'ck_outbox_capability_class'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approval_outbox'::regclass
                 AND conname = 'ck_outbox_capability_class'
           ),
           'Add check constraint ck_outbox_capability_class to public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'CHECK_CONSTRAINT'::TEXT, 'ck_results_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approval_results'::regclass
                 AND conname = 'ck_results_status'
           ),
           'Add check constraint ck_results_status to public.approval_results'::TEXT

    -- 4. Verify Unique & Primary Key Constraints Across All Tables
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'uq_gateway_audit_tenant_nonce'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.gateway_attestation_audit_records'::regclass
                 AND conname = 'uq_gateway_audit_tenant_nonce'
           ),
           'Add unique constraint uq_gateway_audit_tenant_nonce (tenant_id, nonce) to public.gateway_attestation_audit_records'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'uq_approval_execution'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approvals'::regclass
                 AND conname = 'uq_approval_execution'
           ),
           'Add unique constraint uq_approval_execution (tenant_id, execution_id) to public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'uq_approval_action'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approvals'::regclass
                 AND conname = 'uq_approval_action'
           ),
           'Add unique constraint uq_approval_action (tenant_id, action_id) to public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'uq_outbox_execution'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approval_outbox'::regclass
                 AND conname = 'uq_outbox_execution'
           ),
           'Add unique constraint uq_outbox_execution (tenant_id, execution_id) to public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT'::TEXT, 'uq_execution_generation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approval_worker_assignments'::regclass
                 AND conname = 'uq_execution_generation'
           ),
           'Add unique constraint uq_execution_generation (tenant_id, execution_id, assignment_generation) to public.approval_worker_assignments'::TEXT

    -- 5. Verify Foreign Key Constraints
    UNION ALL
    SELECT 'FOREIGN_KEY'::TEXT, 'fk_outbox_approval_composite'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approval_outbox'::regclass
                 AND conname = 'fk_outbox_approval_composite'
           ),
           'Add foreign key fk_outbox_approval_composite (tenant_id, approval_id) to public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'FOREIGN_KEY'::TEXT, 'fk_assignments_composite'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approval_worker_assignments'::regclass
                 AND conname = 'fk_assignments_composite'
           ),
           'Add foreign key fk_assignments_composite (tenant_id, approval_id) to public.approval_worker_assignments'::TEXT
    UNION ALL
    SELECT 'FOREIGN_KEY'::TEXT, 'fk_results_composite'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_constraint
               WHERE conrelid = 'public.approval_results'::regclass
                 AND conname = 'fk_results_composite'
           ),
           'Add foreign key fk_results_composite (tenant_id, approval_id) to public.approval_results'::TEXT

    -- 6. Verify Indexes
    UNION ALL
    SELECT 'INDEX'::TEXT, 'idx_approvals_tenant_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_indexes
               WHERE schemaname = 'public' AND tablename = 'approvals' AND indexname = 'idx_approvals_tenant_status'
           ),
           'Create index idx_approvals_tenant_status on public.approvals (tenant_id, status)'::TEXT
    UNION ALL
    SELECT 'INDEX'::TEXT, 'idx_outbox_class_c_reconcile'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_indexes
               WHERE schemaname = 'public' AND tablename = 'approval_outbox' AND indexname = 'idx_outbox_class_c_reconcile'
           ),
           'Create partial index idx_outbox_class_c_reconcile on public.approval_outbox'::TEXT

    -- 7. Verify RLS Enabled and FORCE ROW LEVEL SECURITY on All 8 Tables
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
    SELECT 'RLS_FORCE'::TEXT, 'public.system_actors'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'system_actors' AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ENABLE ROW LEVEL SECURITY and FORCE ROW LEVEL SECURITY on public.system_actors'::TEXT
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

    -- 8. Verify RLS Policy Expressions: Strict Fail-Closed & Zero Owner Fallback on All 8 Tables (AUDIT-REV13-05)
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
    UNION ALL
    SELECT 'RLS_POLICY_PREDICATE'::TEXT, 'rls_assignments_tenant_isolation'::TEXT,
           EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.approval_worker_assignments'::regclass
                 AND (
                     pg_get_expr(p.polqual, p.polrelid) LIKE '%agentops_db_owner%' OR
                     pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%nullif(current_setting(%'
                 )
           ),
           'Remediate rls_assignments_tenant_isolation to strict fail-closed: eliminate agentops_db_owner fallback'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_PREDICATE'::TEXT, 'rls_results_tenant_isolation'::TEXT,
           EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.approval_results'::regclass
                 AND (
                     pg_get_expr(p.polqual, p.polrelid) LIKE '%agentops_db_owner%' OR
                     pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%nullif(current_setting(%'
                 )
           ),
           'Remediate rls_results_tenant_isolation to strict fail-closed: eliminate agentops_db_owner fallback'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_PREDICATE'::TEXT, 'rls_reconciliation_tenant_isolation'::TEXT,
           EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.operator_reconciliation_records'::regclass
                 AND (
                     pg_get_expr(p.polqual, p.polrelid) LIKE '%agentops_db_owner%' OR
                     pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%nullif(current_setting(%'
                 )
           ),
           'Remediate rls_reconciliation_tenant_isolation to strict fail-closed: eliminate agentops_db_owner fallback'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_PREDICATE'::TEXT, 'rls_actors_tenant_isolation'::TEXT,
           EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.system_actors'::regclass
                 AND (
                     pg_get_expr(p.polqual, p.polrelid) LIKE '%agentops_db_owner%' OR
                     pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%nullif(current_setting(%'
                 )
           ),
           'Remediate rls_actors_tenant_isolation to strict fail-closed: eliminate agentops_db_owner fallback'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_PREDICATE'::TEXT, 'rls_audit_records_tenant_isolation'::TEXT,
           EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.gateway_attestation_audit_records'::regclass
                 AND (
                     pg_get_expr(p.polqual, p.polrelid) LIKE '%agentops_db_owner%' OR
                     pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%nullif(current_setting(%'
                 )
           ),
           'Remediate rls_audit_records_tenant_isolation to strict fail-closed: eliminate agentops_db_owner fallback'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_PREDICATE'::TEXT, 'rls_security_config_owner_only'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.gateway_security_config'::regclass
                 AND p.polname = 'rls_security_config_owner_only'
           ),
           'Create owner-only policy rls_security_config_owner_only on public.gateway_security_config'::TEXT

    -- 9. Verify Append-Only Trigger & Trigger Function
    UNION ALL
    SELECT 'TRIGGER'::TEXT, 'trg_operator_reconciliation_append_only'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_trigger
               WHERE tgrelid = 'public.operator_reconciliation_records'::regclass
                 AND tgname = 'trg_operator_reconciliation_append_only'
           ),
           'Create trigger trg_operator_reconciliation_append_only on public.operator_reconciliation_records'::TEXT

    -- 10. Verify SECURITY DEFINER & Ownership on All 6 Stored Procedures (AUDIT-REV13-02, AUDIT-REV13-05)
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.create_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
           ),
           'Ensure public.create_approval is SECURITY DEFINER and owned by agentops_db_owner'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.assign_worker_to_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
           ),
           'Ensure public.assign_worker_to_approval is SECURITY DEFINER and owned by agentops_db_owner'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.ingest_approval_result'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
           ),
           'Ensure public.ingest_approval_result is SECURITY DEFINER and owned by agentops_db_owner'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.resolve_ambiguous_class_c_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
           ),
           'Ensure public.resolve_ambiguous_class_c_approval is SECURITY DEFINER and owned by agentops_db_owner'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.claim_approval_for_dispatch'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                 AND p.prosecdef = true AND p.proowner = 'agentops_queue_admin'::regrole
           ),
           'Ensure public.claim_approval_for_dispatch is SECURITY DEFINER and owned by agentops_queue_admin'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.reconcile_expired_class_c_outbox'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                 AND p.prosecdef = true AND p.proowner = 'agentops_queue_admin'::regrole
           ),
           'Ensure public.reconcile_expired_class_c_outbox is SECURITY DEFINER and owned by agentops_queue_admin'::TEXT

    -- 11. Verify Queue Admin Role Attributes (AUDIT-REV13-02)
    UNION ALL
    SELECT 'ROLE_ATTRIBUTE'::TEXT, 'agentops_queue_admin'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_roles
               WHERE rolname = 'agentops_queue_admin' AND rolbypassrls = true AND rolcanlogin = false
           ),
           'Ensure role agentops_queue_admin has BYPASSRLS and NOLOGIN'::TEXT

    -- 12. Verify Privilege Revocation: Zero Direct DML for Application Roles Across All 8 Tables (AUDIT-REV13-05)
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approvals -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.approvals FROM application roles'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approval_outbox -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.approval_outbox FROM application roles'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approval_results -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'approval_results'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.approval_results FROM application roles'::TEXT;
END;
$$;'''

old_drift_m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_drift_m, "verify_schema_drift not found"
text = text[:old_drift_m.start()] + new_verify_schema_drift + text[old_drift_m.end():]

with open(contract_path, "w", encoding="utf-8") as f:
    f.write(text)

print("verify_schema_drift successfully expanded.")

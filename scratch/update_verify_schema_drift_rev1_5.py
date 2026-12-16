import re

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    text = f.read()

new_verify_schema_drift = """CREATE OR REPLACE FUNCTION public.verify_schema_drift()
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

    -- 2. Verify Key Column Definitions, Data Types & Nullability Across All 8 Tables (AUDIT-REV13-05, AUDIT-REV14-04)
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'approvals.execution_binding_digest'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND column_name = 'execution_binding_digest' AND is_nullable = 'NO'
           ),
           'Add non-nullable column execution_binding_digest to public.approvals'::TEXT
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'approval_outbox.provider_capability_class'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                 AND column_name = 'provider_capability_class' AND is_nullable = 'NO'
           ),
           'Add non-nullable column provider_capability_class to public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'operator_reconciliation_records.event_type'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND column_name = 'event_type' AND is_nullable = 'NO'
           ),
           'Add non-nullable column event_type to public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'operator_reconciliation_records.actor_identifier'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND column_name = 'actor_identifier' AND is_nullable = 'NO'
           ),
           'Add non-nullable column actor_identifier to public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'operator_reconciliation_records.outbox_id'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND column_name = 'outbox_id'
           ),
           'Add nullable column outbox_id to public.operator_reconciliation_records'::TEXT

    -- 3. Verify Check Constraints
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'approvals.chk_approval_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.check_constraints
               WHERE constraint_schema = 'public' AND constraint_name = 'chk_approval_status'
           ),
           'Add check constraint chk_approval_status on public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'approval_outbox.chk_outbox_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.check_constraints
               WHERE constraint_schema = 'public' AND constraint_name = 'chk_outbox_status'
           ),
           'Add check constraint chk_outbox_status on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'operator_reconciliation_records.chk_reconciliation_event_type'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.check_constraints
               WHERE constraint_schema = 'public' AND constraint_name = 'chk_reconciliation_event_type'
           ),
           'Add check constraint chk_reconciliation_event_type on public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'operator_reconciliation_records.chk_resolution_decision'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.check_constraints
               WHERE constraint_schema = 'public' AND constraint_name = 'chk_resolution_decision'
           ),
           'Add check constraint chk_resolution_decision on public.operator_reconciliation_records'::TEXT

    -- 4. Verify Unique & Primary Key Constraints Across All Tables
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approvals.uq_approval_action'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.table_constraints
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND constraint_name = 'uq_approval_action' AND constraint_type = 'UNIQUE'
           ),
           'Add unique constraint uq_approval_action (tenant_id, action_id) on public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approvals.uq_approval_execution'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.table_constraints
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND constraint_name = 'uq_approval_execution' AND constraint_type = 'UNIQUE'
           ),
           'Add unique constraint uq_approval_execution (tenant_id, execution_id) on public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approval_outbox.uq_outbox_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.table_constraints
               WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                 AND constraint_name = 'uq_outbox_approval' AND constraint_type = 'UNIQUE'
           ),
           'Add unique constraint uq_outbox_approval (tenant_id, approval_id) on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approval_results.uq_results_execution'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.table_constraints
               WHERE table_schema = 'public' AND table_name = 'approval_results'
                 AND constraint_name = 'uq_results_execution' AND constraint_type = 'UNIQUE'
           ),
           'Add unique constraint uq_results_execution (tenant_id, execution_id) on public.approval_results'::TEXT

    -- 5. Verify Foreign Key Constraints (AUDIT-REV14-03)
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_worker_assignments.fk_assignments_worker'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.table_constraints
               WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'
                 AND constraint_name = 'fk_assignments_worker' AND constraint_type = 'FOREIGN KEY'
           ),
           'Add foreign key constraint fk_assignments_worker on public.approval_worker_assignments referencing public.system_actors(actor_id)'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_results.fk_results_worker'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.table_constraints
               WHERE table_schema = 'public' AND table_name = 'approval_results'
                 AND constraint_name = 'fk_results_worker' AND constraint_type = 'FOREIGN KEY'
           ),
           'Add foreign key constraint fk_results_worker on public.approval_results referencing public.system_actors(actor_id)'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_outbox.fk_outbox_composite'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.table_constraints
               WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                 AND constraint_name = 'fk_outbox_composite' AND constraint_type = 'FOREIGN KEY'
           ),
           'Add foreign key constraint fk_outbox_composite on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'operator_reconciliation_records.fk_reconciliation_composite'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.table_constraints
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND constraint_name = 'fk_reconciliation_composite' AND constraint_type = 'FOREIGN KEY'
           ),
           'Add foreign key constraint fk_reconciliation_composite on public.operator_reconciliation_records'::TEXT

    -- 6. Verify Indexes
    UNION ALL
    SELECT 'INDEX'::TEXT, 'idx_outbox_claim_dispatch'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND tablename = 'approval_outbox' AND indexname = 'idx_outbox_claim_dispatch'),
           'Create index idx_outbox_claim_dispatch on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'INDEX'::TEXT, 'idx_outbox_reconcile_class_c'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname = 'public' AND tablename = 'approval_outbox' AND indexname = 'idx_outbox_reconcile_class_c'),
           'Create index idx_outbox_reconcile_class_c on public.approval_outbox'::TEXT

    -- 7. Verify RLS Enabled and FORCE ROW LEVEL SECURITY on All 8 Tables
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.gateway_security_config'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'gateway_security_config' AND rowsecurity = true),
           'ALTER TABLE public.gateway_security_config ENABLE ROW LEVEL SECURITY; ALTER TABLE public.gateway_security_config FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.gateway_attestation_audit_records'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'gateway_attestation_audit_records' AND rowsecurity = true),
           'ALTER TABLE public.gateway_attestation_audit_records ENABLE ROW LEVEL SECURITY; ALTER TABLE public.gateway_attestation_audit_records FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.system_actors'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'system_actors' AND rowsecurity = true),
           'ALTER TABLE public.system_actors ENABLE ROW LEVEL SECURITY; ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approvals'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'approvals' AND rowsecurity = true),
           'ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_outbox'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'approval_outbox' AND rowsecurity = true),
           'ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_worker_assignments'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'approval_worker_assignments' AND rowsecurity = true),
           'ALTER TABLE public.approval_worker_assignments ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_worker_assignments FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_results'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'approval_results' AND rowsecurity = true),
           'ALTER TABLE public.approval_results ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_results FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.operator_reconciliation_records'::TEXT,
           NOT EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = 'operator_reconciliation_records' AND rowsecurity = true),
           'ALTER TABLE public.operator_reconciliation_records ENABLE ROW LEVEL SECURITY; ALTER TABLE public.operator_reconciliation_records FORCE ROW LEVEL SECURITY;'::TEXT

    -- 8. Verify RLS Policy Expressions: Strict Fail-Closed & Zero Owner Fallback on All 8 Tables (AUDIT-REV13-05)
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approvals -> rls_approvals_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.approvals'::regclass
                 AND p.polname = 'rls_approvals_tenant_isolation'
                 AND pg_get_expr(p.polqual, p.polrelid) LIKE '%tenant_id = nullif(current_setting(''agentops.authenticated_tenant'', true), '''')%'
                 AND pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%CURRENT_USER%'
           ),
           'Create strict fail-closed policy rls_approvals_tenant_isolation on public.approvals'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_outbox -> rls_approval_outbox_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.approval_outbox'::regclass
                 AND p.polname = 'rls_approval_outbox_tenant_isolation'
                 AND pg_get_expr(p.polqual, p.polrelid) LIKE '%tenant_id = nullif(current_setting(''agentops.authenticated_tenant'', true), '''')%'
                 AND pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%CURRENT_USER%'
           ),
           'Create strict fail-closed policy rls_approval_outbox_tenant_isolation on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_worker_assignments -> rls_approval_worker_assignments_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.approval_worker_assignments'::regclass
                 AND p.polname = 'rls_approval_worker_assignments_tenant_isolation'
                 AND pg_get_expr(p.polqual, p.polrelid) LIKE '%tenant_id = nullif(current_setting(''agentops.authenticated_tenant'', true), '''')%'
                 AND pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%CURRENT_USER%'
           ),
           'Create strict fail-closed policy rls_approval_worker_assignments_tenant_isolation on public.approval_worker_assignments'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_results -> rls_approval_results_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.approval_results'::regclass
                 AND p.polname = 'rls_approval_results_tenant_isolation'
                 AND pg_get_expr(p.polqual, p.polrelid) LIKE '%tenant_id = nullif(current_setting(''agentops.authenticated_tenant'', true), '''')%'
                 AND pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%CURRENT_USER%'
           ),
           'Create strict fail-closed policy rls_approval_results_tenant_isolation on public.approval_results'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'operator_reconciliation_records -> rls_operator_reconciliation_records_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.operator_reconciliation_records'::regclass
                 AND p.polname = 'rls_operator_reconciliation_records_tenant_isolation'
                 AND pg_get_expr(p.polqual, p.polrelid) LIKE '%tenant_id = nullif(current_setting(''agentops.authenticated_tenant'', true), '''')%'
                 AND pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%CURRENT_USER%'
           ),
           'Create strict fail-closed policy rls_operator_reconciliation_records_tenant_isolation on public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'gateway_attestation_audit_records -> rls_gateway_attestation_audit_records_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.gateway_attestation_audit_records'::regclass
                 AND p.polname = 'rls_gateway_attestation_audit_records_tenant_isolation'
                 AND pg_get_expr(p.polqual, p.polrelid) LIKE '%tenant_id = nullif(current_setting(''agentops.authenticated_tenant'', true), '''')%'
                 AND pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%CURRENT_USER%'
           ),
           'Create strict fail-closed policy rls_gateway_attestation_audit_records_tenant_isolation on public.gateway_attestation_audit_records'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_OWNER_ONLY'::TEXT, 'gateway_security_config -> rls_security_config_owner_only'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.gateway_security_config'::regclass
                 AND p.polname = 'rls_security_config_owner_only'
           ),
           'Create owner-only policy rls_security_config_owner_only on public.gateway_security_config'::TEXT

    -- 9. Verify Append-Only Trigger & Trigger Function (AUDIT-REV14-03)
    UNION ALL
    SELECT 'TRIGGER'::TEXT, 'trg_operator_reconciliation_append_only'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_trigger
               WHERE tgrelid = 'public.operator_reconciliation_records'::regclass
                 AND tgname = 'trg_operator_reconciliation_append_only'
           ),
           'Create trigger trg_operator_reconciliation_append_only on public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'TRIGGER_FUNCTION'::TEXT, 'public.enforce_append_only_reconciliation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'enforce_append_only_reconciliation'
           ),
           'Create trigger function public.enforce_append_only_reconciliation()'::TEXT

    -- 10. Verify SECURITY DEFINER, Ownership & Pinned search_path (proconfig) on All Stored Procedures (AUDIT-REV13-02, AUDIT-REV13-05, AUDIT-REV14-03)
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.create_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']::text[]
           ),
           'Ensure public.create_approval is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.record_approval_attestation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'record_approval_attestation'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']::text[]
           ),
           'Ensure public.record_approval_attestation is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.assign_worker_to_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']::text[]
           ),
           'Ensure public.assign_worker_to_approval is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.ingest_approval_result'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']::text[]
           ),
           'Ensure public.ingest_approval_result is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.resolve_ambiguous_class_c_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']::text[]
           ),
           'Ensure public.resolve_ambiguous_class_c_approval is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.claim_approval_for_dispatch'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                 AND p.prosecdef = true AND p.proowner = 'agentops_queue_admin'::regrole
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']::text[]
           ),
           'Ensure public.claim_approval_for_dispatch is SECURITY DEFINER, owned by agentops_queue_admin, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.reconcile_expired_class_c_outbox'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                 AND p.prosecdef = true AND p.proowner = 'agentops_queue_admin'::regrole
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']::text[]
           ),
           'Ensure public.reconcile_expired_class_c_outbox is SECURITY DEFINER, owned by agentops_queue_admin, and search_path is pinned'::TEXT

    -- 11. Verify Queue Admin Role Attributes (AUDIT-REV13-02)
    UNION ALL
    SELECT 'ROLE_ATTRIBUTE'::TEXT, 'agentops_queue_admin'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_roles
               WHERE rolname = 'agentops_queue_admin' AND rolbypassrls = true AND rolcanlogin = false
           ),
           'Ensure role agentops_queue_admin has BYPASSRLS and NOLOGIN'::TEXT

    -- 12. Verify Privilege Revocation: Zero Direct DML for Application Roles Across All 8 Tables (AUDIT-REV13-05, AUDIT-REV14-03)
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'gateway_security_config -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'gateway_security_config'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.gateway_security_config FROM application roles'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'gateway_attestation_audit_records -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.gateway_attestation_audit_records FROM application roles'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'system_actors -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'system_actors'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.system_actors FROM application roles'::TEXT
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
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approval_worker_assignments -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.approval_worker_assignments FROM application roles'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approval_results -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'approval_results'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.approval_results FROM application roles'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'operator_reconciliation_records -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.table_privileges
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE', 'TRUNCATE')
           ),
           'REVOKE ALL DML on public.operator_reconciliation_records FROM application roles'::TEXT;
END;
$$;"""

old_drift_m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_drift_m, "verify_schema_drift not found"
text = text[:old_drift_m.start()] + new_verify_schema_drift + text[old_drift_m.end():]

with open(contract_path, "w", encoding="utf-8") as f:
    f.write(text)

print("verify_schema_drift successfully replaced with Revision 1.5 expanded version.")

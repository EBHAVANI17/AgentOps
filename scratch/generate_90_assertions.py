import sys

def build_90_assertions():
    tables = [
        'approvals', 'approval_outbox', 'approval_worker_assignments',
        'approval_results', 'operator_reconciliation_records',
        'gateway_security_config', 'gateway_attestation_audit_records',
        'system_actors'
    ]

    parts = []

    # Category 1: Tables (1..8)
    for i, t in enumerate(tables, 1):
        clause = f"""        SELECT {i} AS aid, 'TABLE'::TEXT AS atype, '{t}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = '{t}'
               ) AS adrift,
               'CREATE TABLE public.{t} (...);'::TEXT AS arem"""
        parts.append(clause)

    # Category 2: Columns (9..13)
    cols = [
        (9, 'approvals', 'execution_binding_digest', 'text'),
        (10, 'approval_outbox', 'provider_capability_class', 'text'),
        (11, 'operator_reconciliation_records', 'event_type', 'text'),
        (12, 'operator_reconciliation_records', 'actor_identifier', 'text'),
        (13, 'operator_reconciliation_records', 'outbox_id', 'uuid')
    ]
    for aid, tbl, col, dtype in cols:
        clause = f"""        SELECT {aid} AS aid, 'COLUMN'::TEXT AS atype, '{tbl}.{col}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = '{tbl}' AND column_name = '{col}'
                     AND is_nullable = 'NO' AND udt_name = '{dtype}'
               ) AS adrift,
               'ALTER TABLE public.{tbl} ALTER COLUMN {col} SET NOT NULL;'::TEXT AS arem"""
        parts.append(clause)

    # Category 3: Check Constraints (14..17) - with convalidated = true
    chk = [
        (14, 'approvals', 'chk_approval_status', "^CHECK \\(\\(\\(status\\)::text = ANY \\(ARRAY\\[\\('pending'::character varying\\)::text, \\('approved'::character varying\\)::text, \\('rejected'::character varying\\)::text, \\('cancelled'::character varying\\)::text, \\('assigned'::character varying\\)::text, \\('in_flight'::character varying\\)::text, \\('completed'::character varying\\)::text, \\('failed'::character varying\\)::text, \\('timeout'::character varying\\)::text, \\('claimed'::character varying\\)::text, \\('dispatched'::character varying\\)::text, \\('ambiguous'::character varying\\)::text, \\('manually_resolved_confirmed'::character varying\\)::text, \\('manually_resolved_aborted'::character varying\\)::text\\]\\)\\)\\)$"),
        (15, 'approval_outbox', 'chk_outbox_status', "^CHECK \\(\\(\\(status\\)::text = ANY \\(ARRAY\\[\\('pending_claim'::character varying\\)::text, \\('claimed'::character varying\\)::text, \\('dispatched'::character varying\\)::text, \\('consumed'::character varying\\)::text, \\('failed'::character varying\\)::text, \\('dead_letter'::character varying\\)::text, \\('timeout'::character varying\\)::text, \\('ambiguous_requires_manual_reconciliation'::character varying\\)::text, \\('reconciled_retry'::character varying\\)::text, \\('manually_resolved_confirmed'::character varying\\)::text, \\('manually_resolved_aborted'::character varying\\)::text\\]\\)\\)\\)$"),
        (16, 'operator_reconciliation_records', 'chk_reconciliation_event_type', "^CHECK \\(\\(\\(event_type\\)::text = ANY \\(ARRAY\\[\\('reconciliation_sweep'::character varying\\)::text, \\('operator_resolution'::character varying\\)::text, \\('ambiguity_escalation'::character varying\\)::text\\]\\)\\)\\)$"),
        (17, 'operator_reconciliation_records', 'chk_resolution_decision', "^CHECK \\(\\(\\(resolution_decision\\)::text = ANY \\(ARRAY\\[\\('pending_manual_investigation'::character varying\\)::text, \\('marked_ambiguous'::character varying\\)::text, \\('manually_confirmed'::character varying\\)::text, \\('manually_aborted'::character varying\\)::text\\]\\)\\)\\)$")
    ]
    for aid, tbl, cname, pattern in chk:
        clause = f"""        SELECT {aid} AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, '{tbl}.{cname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = '{tbl}' AND con.conname = '{cname}'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '{pattern}'
               ) AS adrift,
               'ALTER TABLE public.{tbl} ADD CONSTRAINT {cname} ...;'::TEXT AS arem"""
        parts.append(clause)

    # Category 4: Unique Constraints (18..21) - with condeferrable = false
    uqs = [
        (18, 'approvals', 'uq_approval_action', "ARRAY['tenant_id', 'action_id']"),
        (19, 'approvals', 'uq_approval_execution', "ARRAY['tenant_id', 'execution_id']"),
        (20, 'approval_worker_assignments', 'uq_execution_generation', "ARRAY['tenant_id', 'execution_id', 'assignment_generation']"),
        (21, 'approval_results', 'uq_results_execution', "ARRAY['tenant_id', 'execution_id']")
    ]
    for aid, tbl, cname, cols_arr in uqs:
        clause = f"""        SELECT {aid} AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, '{tbl}.{cname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = '{tbl}' AND con.conname = '{cname}'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = {cols_arr}
               ) AS adrift,
               'ALTER TABLE public.{tbl} ADD CONSTRAINT {cname} UNIQUE (...);'::TEXT AS arem"""
        parts.append(clause)

    # Category 5: Foreign Key Constraints (22..25) - with convalidated = true and condeferrable = false
    fks = [
        (22, 'approval_outbox', 'fk_outbox_composite', 'approvals', 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE CASCADE'),
        (23, 'approval_worker_assignments', 'fk_assignments_composite', 'approvals', 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE CASCADE'),
        (24, 'approval_results', 'fk_results_composite', 'approvals', 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'),
        (25, 'operator_reconciliation_records', 'fk_reconciliation_composite', 'approvals', 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT')
    ]
    for aid, tbl, cname, fktbl, fkdef in fks:
        clause = f"""        SELECT {aid} AS aid, 'CONSTRAINT_FK'::TEXT AS atype, '{tbl}.{cname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = '{tbl}' AND con.conname = '{cname}'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = '{fkdef}'
               ) AS adrift,
               'ALTER TABLE public.{tbl} ADD CONSTRAINT {cname} ...;'::TEXT AS arem"""
        parts.append(clause)

    # Category 6: Indexes (26..27) - with indisvalid = true and indisready = true
    idxs = [
        (26, 'approval_outbox', 'idx_approval_outbox_queue', "idx_approval_outbox_queue ON public.approval_outbox USING btree (created_at, tenant_id, approval_id) WHERE ((status)::text = 'pending_claim'::text)"),
        (27, 'operator_reconciliation_records', 'idx_operator_reconciliation_unresolved', "idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records USING btree (tenant_id, created_at) WHERE ((resolution_decision)::text = 'pending_manual_investigation'::text)")
    ]
    for aid, tbl, iname, idef in idxs:
        clause = f"""        SELECT {aid} AS aid, 'INDEX'::TEXT AS atype, '{tbl}.{iname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_index i
                   JOIN pg_catalog.pg_class c ON c.oid = i.indexrelid
                   JOIN pg_catalog.pg_class t ON t.oid = i.indrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = t.relnamespace
                   WHERE nsp.nspname = 'public' AND t.relname = '{tbl}' AND c.relname = '{iname}'
                     AND i.indisvalid = true
                     AND i.indisready = true
                     AND pg_catalog.pg_get_indexdef(c.oid, 0, true) ~* '{idef}'
               ) AS adrift,
               'CREATE INDEX {iname} ON public.{tbl} ...;'::TEXT AS arem"""
        parts.append(clause)

    # Category 7: RLS Force (28..35)
    for i, t in enumerate(tables, 28):
        clause = f"""        SELECT {i} AS aid, 'RLS_FORCE'::TEXT AS atype, '{t}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = '{t}'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.{t} FORCE ROW LEVEL SECURITY;'::TEXT AS arem"""
        parts.append(clause)

    # Category 8: RLS Policies (36..44) - AUDIT3-01 & AUDIT3-04
    # Policy 36: gateway_security_config owner only
    parts.append("""        SELECT 36 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_security_config.rls_security_config_owner_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                     AND p.polname = 'rls_security_config_owner_only'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'CURRENT_USER\\s*=\\s*''agentops_db_owner'''
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'CURRENT_USER\\s*=\\s*''agentops_db_owner'''
               ) AS adrift,
               'CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config AS PERMISSIVE FOR ALL TO PUBLIC USING (CURRENT_USER = ''agentops_db_owner'') WITH CHECK (CURRENT_USER = ''agentops_db_owner'');'::TEXT AS arem""")

    # Policy 37: gateway_attestation_audit_records
    parts.append("""        SELECT 37 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_attestation_audit_records.rls_attestation_audit_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                     AND p.polname = 'rls_attestation_audit_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem""")

    # Policy 38: system_actors
    parts.append("""        SELECT 38 AS aid, 'RLS_POLICY'::TEXT AS atype, 'system_actors.rls_system_actors_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                     AND p.polname = 'rls_system_actors_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem""")

    # Policy 39: approvals
    parts.append("""        SELECT 39 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approvals.rls_approvals_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
                     AND p.polname = 'rls_approvals_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approvals_tenant_isolation ON public.approvals AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem""")

    # Policy 40: approval_outbox queue read (AUDIT3-01) - SELECT ONLY, TO agentops_queue_admin
    parts.append("""        SELECT 40 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_outbox.rls_approval_outbox_queue_read'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = ANY(p.polroles)
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND p.polname = 'rls_approval_outbox_queue_read'
                     AND p.polcmd = 'r'
                     AND p.polpermissive = true
                     AND r.rolname = 'agentops_queue_admin'
                     AND p.polqual IS NOT NULL
                     AND p.polwithcheck IS NULL
               ) AS adrift,
               'CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox AS PERMISSIVE FOR SELECT TO agentops_queue_admin USING (true);'::TEXT AS arem""")

    # Policy 41: approval_outbox tenant isolation (AUDIT3-01) - FOR ALL, TO PUBLIC, USING & WITH CHECK
    parts.append("""        SELECT 41 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_outbox.rls_approval_outbox_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND p.polname = 'rls_approval_outbox_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem""")

    # Policy 42: approval_worker_assignments
    parts.append("""        SELECT 42 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_worker_assignments.rls_approval_assignments_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                     AND p.polname = 'rls_approval_assignments_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem""")

    # Policy 43: approval_results
    parts.append("""        SELECT 43 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_results.rls_approval_results_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                     AND p.polname = 'rls_approval_results_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem""")

    # Policy 44: operator_reconciliation_records
    parts.append("""        SELECT 44 AS aid, 'RLS_POLICY'::TEXT AS atype, 'operator_reconciliation_records.rls_operator_recon_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND p.polname = 'rls_operator_recon_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem""")

    # Category 9: RLS Policy Count Enforcement (45..52) - AUDIT3-04 (Prevents rogue permissive bypass policies)
    # Exactly 1 policy on 7 tables; exactly 2 policies on approval_outbox
    for i, t in enumerate(tables, 45):
        expected_cnt = 2 if t == 'approval_outbox' else 1
        clause = f"""        SELECT {i} AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, '{t}.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = '{t}' AND p.polpermissive = true
               ) != {expected_cnt} AS adrift,
               'Ensure exactly {expected_cnt} permissive policy exists on public.{t}; drop any unauthorized policies.'::TEXT AS arem"""
        parts.append(clause)

    # Category 10: Triggers (53..54)
    parts.append("""        SELECT 53 AS aid, 'TRIGGER'::TEXT AS atype, 'operator_reconciliation_records.trg_reconciliation_append_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_trigger trg
                   JOIN pg_catalog.pg_class rel ON rel.oid = trg.tgrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records'
                     AND trg.tgname = 'trg_reconciliation_append_only'
                     AND trg.tgenabled = 'O'
                     AND (trg.tgtype & 2) = 2
                     AND (trg.tgtype & 16) = 16
                     AND (trg.tgtype & 8) = 8
                     AND (trg.tgtype & 32) = 32
               ) AS adrift,
               'CREATE TRIGGER trg_reconciliation_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ...;'::TEXT AS arem""")

    parts.append("""        SELECT 54 AS aid, 'TRIGGER_FUNCTION'::TEXT AS atype, 'enforce_append_only_reconciliation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'enforce_append_only_reconciliation'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\\s*extensions,\\s*pg_temp'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.enforce_append_only_reconciliation() ...;'::TEXT AS arem""")

    # Category 11: Procedure Signatures (55..60) - AUDIT3-07 with prorettype and proretset
    sig_routines = [
        (55, 'create_approval', 'text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text'),
        (56, 'assign_worker_to_approval', 'text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text'),
        (57, 'ingest_approval_result', 'text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text'),
        (58, 'resolve_ambiguous_class_c_approval', 'text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text'),
        (59, 'reconcile_expired_class_c_outbox', 'integer'),
        (60, 'claim_approval_for_dispatch', 'text, integer, text')
    ]
    for aid, rname, argtypes in sig_routines:
        clause = f"""        SELECT {aid} AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, '{rname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = '{argtypes}'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.{rname}(...) RETURNS TABLE (...) ...;'::TEXT AS arem"""
        parts.append(clause)

    # Category 12: Routine Security & Search Path (61..66)
    for aid, rname, _ in sig_routines:
        sec_aid = aid + 6  # 61..66
        clause = f"""        SELECT {sec_aid} AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, '{rname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\\s*extensions,\\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.{rname}(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem"""
        parts.append(clause)

    # Category 13: Routine Ownership & Attributes (67..72) - AUDIT3-07 with NOBYPASSRLS check
    owners = [
        (67, 'create_approval', 'agentops_db_owner'),
        (68, 'assign_worker_to_approval', 'agentops_db_owner'),
        (69, 'ingest_approval_result', 'agentops_db_owner'),
        (70, 'resolve_ambiguous_class_c_approval', 'agentops_db_owner'),
        (71, 'reconcile_expired_class_c_outbox', 'agentops_queue_admin'),
        (72, 'claim_approval_for_dispatch', 'agentops_queue_admin')
    ]
    for aid, rname, owner in owners:
        clause = f"""        SELECT {aid} AS aid, 'ROUTINE_OWNER'::TEXT AS atype, '{rname}.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND r.rolname = '{owner}'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.{rname}(...) OWNER TO {owner};'::TEXT AS arem"""
        parts.append(clause)

    # Category 14: Routine Intended Execution Grant (73..78)
    grants = [
        (73, 'create_approval', "has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (74, 'assign_worker_to_approval', "has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')"),
        (75, 'ingest_approval_result', "has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (76, 'resolve_ambiguous_class_c_approval', "has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (77, 'reconcile_expired_class_c_outbox', "has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')"),
        (78, 'claim_approval_for_dispatch', "has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')")
    ]
    for aid, rname, chk_expr in grants:
        clause = f"""        SELECT {aid} AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, '{rname}.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND {chk_expr}
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.{rname}(...) TO authorized_roles;'::TEXT AS arem"""
        parts.append(clause)

    # Category 15: Routine Revoke from PUBLIC (79..84) - AUDIT3-06
    for aid, rname, _ in sig_routines:
        pub_aid = aid + 24  # 79..84
        clause = f"""        SELECT {pub_aid} AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, '{rname}.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND has_function_privilege('public', p.oid, 'EXECUTE')
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.{rname}(...) FROM PUBLIC;'::TEXT AS arem"""
        parts.append(clause)

    # Category 16: Routine Unauthorized Role Restriction (85..90)
    restrictions = [
        (85, 'create_approval', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')"),
        (86, 'assign_worker_to_approval', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (87, 'ingest_approval_result', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')"),
        (88, 'resolve_ambiguous_class_c_approval', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')"),
        (89, 'reconcile_expired_class_c_outbox', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (90, 'claim_approval_for_dispatch', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE') OR has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')")
    ]
    for aid, rname, unauth_expr in restrictions:
        clause = f"""        SELECT {aid} AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, '{rname}.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND ({unauth_expr})
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.{rname}(...) FROM unauthorized_roles;'::TEXT AS arem"""
        parts.append(clause)

    sql = """CREATE OR REPLACE FUNCTION public.verify_schema_drift()
RETURNS TABLE (
    assertion_id INTEGER,
    assertion_type TEXT,
    object_identifier TEXT,
    drift_detected BOOLEAN,
    remediation_hint TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
BEGIN
    RETURN QUERY
    WITH assertions_suite AS (
"""
    sql += "\n        UNION ALL\n".join(parts)
    sql += """
    )
    SELECT aid, atype, aobj, adrift, arem
    FROM assertions_suite
    ORDER BY aid ASC;
END;
$$;

REVOKE ALL ON FUNCTION public.verify_schema_drift() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.verify_schema_drift() TO agentops_runtime, agentops_db_owner;
ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;"""

    return sql

if __name__ == '__main__':
    sql = build_90_assertions()
    print("Generated SQL length:", len(sql))
    assert sql.count('UNION ALL') == 89
    print("UNION ALL count verified: exactly 89 (joining exactly 90 assertions)!")

import os

def build_verify_schema_drift_sql():
    # We will assemble all 60 assertions
    sql_parts = []
    
    header = """CREATE OR REPLACE FUNCTION public.verify_schema_drift()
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
    sql_parts.append(header)
    
    # Category 1: TABLE (1-8)
    tables = [
        'approvals', 'approval_outbox', 'approval_worker_assignments', 'approval_results',
        'operator_reconciliation_records', 'gateway_security_config',
        'gateway_attestation_audit_records', 'system_actors'
    ]
    for i, t in enumerate(tables, start=1):
        sql = f"""        SELECT {i} AS aid, 'TABLE'::TEXT AS atype, '{t}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = '{t}'
               ) AS adrift,
               'CREATE TABLE public.{t} (...);'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 2: COLUMN (9-13)
    cols = [
        ('approvals', 'execution_binding_digest', 9),
        ('approval_outbox', 'provider_capability_class', 10),
        ('operator_reconciliation_records', 'event_type', 11),
        ('operator_reconciliation_records', 'actor_identifier', 12),
        ('operator_reconciliation_records', 'outbox_id', 13)
    ]
    for tbl, col, aid in cols:
        sql = f"""        UNION ALL
        SELECT {aid} AS aid, 'COLUMN'::TEXT AS atype, '{tbl}.{col}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = '{tbl}' AND column_name = '{col}'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.{tbl} ALTER COLUMN {col} SET NOT NULL;'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 3: CONSTRAINT_CHECK (14-17)
    checks = [
        ('approvals', 'chk_approval_status', 14,
         "^CHECK \\(\\(\\(status\\)::text = ANY \\(\\(ARRAY\\['pending'::character varying, 'approved'::character varying, 'claimed'::character varying, 'executing'::character varying, 'completed'::character varying, 'failed'::character varying, 'rejected'::character varying, 'expired'::character varying, 'revoked'::character varying, 'ambiguous'::character varying, 'ambiguous_reconciliation_required'::character varying, 'manually_resolved_confirmed'::character varying, 'manually_resolved_aborted'::character varying\\]\\)::text\\[\\]\\)\\)\\)$",
         "ALTER TABLE public.approvals ADD CONSTRAINT chk_approval_status CHECK (...);"),
        ('approval_outbox', 'chk_outbox_status', 15,
         "^CHECK \\(\\(\\(status\\)::text = ANY \\(\\(ARRAY\\['pending_claim'::character varying, 'claimed'::character varying, 'dispatched'::character varying, 'completed'::character varying, 'failed'::character varying, 'cancelled'::character varying, 'expired'::character varying, 'ambiguous_timeout_hold'::character varying, 'ambiguous_requires_manual_reconciliation'::character varying, 'manually_resolved_confirmed'::character varying, 'manually_resolved_aborted'::character varying\\]\\)::text\\[\\]\\)\\)\\)$",
         "ALTER TABLE public.approval_outbox ADD CONSTRAINT chk_outbox_status CHECK (...);"),
        ('operator_reconciliation_records', 'chk_reconciliation_event_type', 16,
         "^CHECK \\(\\(\\(event_type\\)::text = ANY \\(\\(ARRAY\\['operator_resolution'::character varying, 'routine_dispatch_claim'::character varying, 'automatic_class_c_reconciliation'::character varying\\]\\)::text\\[\\]\\)\\)\\)$",
         "ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_reconciliation_event_type CHECK (...);"),
        ('operator_reconciliation_records', 'chk_resolution_decision', 17,
         "^CHECK \\(\\(\\(resolution_decision\\)::text = ANY \\(\\(ARRAY\\['manually_confirmed'::character varying, 'manually_aborted'::character varying, 'claimed'::character varying, 'reconciled_expired'::character varying\\]\\)::text\\[\\]\\)\\)\\)$",
         "ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_resolution_decision CHECK (...);")
    ]
    for tbl, con, aid, pattern, rem in checks:
        sql = f"""        UNION ALL
        SELECT {aid} AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, '{tbl}.{con}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   WHERE n.nspname = 'public' AND t.relname = '{tbl}'
                     AND c.conname = '{con}'
                     AND c.contype = 'c'
                     AND c.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(c.oid) ~* '{pattern}'
               ) AS adrift,
               '{rem}'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 4: CONSTRAINT_UNIQUE (18-21)
    uniques = [
        ('approvals', 'uq_approval_action', 18, "ARRAY['tenant_id', 'action_id']::name[]", "ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_action UNIQUE (tenant_id, action_id);"),
        ('approvals', 'uq_approval_execution', 19, "ARRAY['tenant_id', 'execution_id']::name[]", "ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id);"),
        ('approval_worker_assignments', 'uq_execution_generation', 20, "ARRAY['tenant_id', 'execution_id', 'assignment_generation']::name[]", "ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT uq_execution_generation UNIQUE (tenant_id, execution_id, assignment_generation);"),
        ('approval_results', 'uq_results_execution', 21, "ARRAY['tenant_id', 'execution_id']::name[]", "ALTER TABLE public.approval_results ADD CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id);")
    ]
    for tbl, con, aid, cols_arr, rem in uniques:
        sql = f"""        UNION ALL
        SELECT {aid} AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, '{tbl}.{con}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT c.conname,
                              array_agg(a.attname ORDER BY k.pos) AS key_cols
                       FROM pg_catalog.pg_constraint c
                       JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                       JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                       CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                       JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                       WHERE n.nspname = 'public' AND t.relname = '{tbl}'
                         AND c.conname = '{con}'
                         AND c.contype = 'u'
                         AND c.convalidated = true
                       GROUP BY c.conname
                   ) sub
                   WHERE sub.key_cols = {cols_arr}
               ) AS adrift,
               '{rem}'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 5: CONSTRAINT_FK (22-25)
    fks = [
        ('approval_outbox', 'fk_outbox_composite', 22, 'approvals', "ALTER TABLE public.approval_outbox ADD CONSTRAINT fk_outbox_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;"),
        ('approval_worker_assignments', 'fk_assignments_composite', 23, 'approvals', "ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT fk_assignments_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;"),
        ('approval_results', 'fk_results_composite', 24, 'approvals', "ALTER TABLE public.approval_results ADD CONSTRAINT fk_results_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;"),
        ('operator_reconciliation_records', 'fk_reconciliation_composite', 25, 'approvals', "ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT fk_reconciliation_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;")
    ]
    for tbl, con, aid, ref_tbl, rem in fks:
        sql = f"""        UNION ALL
        SELECT {aid} AS aid, 'CONSTRAINT_FK'::TEXT AS atype, '{tbl}.{con}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT c.conname, c.confdeltype, c.confupdtype, c.confmatchtype, c.condeferrable, c.condeferred,
                              array_agg(sa.attname ORDER BY sk.pos) AS src_cols,
                              array_agg(ra.attname ORDER BY rk.pos) AS ref_cols
                       FROM pg_catalog.pg_constraint c
                       JOIN pg_catalog.pg_class st ON st.oid = c.conrelid
                       JOIN pg_catalog.pg_namespace sn ON sn.oid = st.relnamespace
                       JOIN pg_catalog.pg_class rt ON rt.oid = c.confrelid
                       JOIN pg_catalog.pg_namespace rn ON rn.oid = rt.relnamespace
                       CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS sk(sub, pos)
                       JOIN pg_catalog.pg_attribute sa ON sa.attrelid = c.conrelid AND sa.attnum = c.conkey[sk.sub]
                       CROSS JOIN LATERAL generate_subscripts(c.confkey, 1) WITH ORDINALITY AS rk(sub, pos)
                       JOIN pg_catalog.pg_attribute ra ON ra.attrelid = c.confrelid AND ra.attnum = c.confkey[rk.sub] AND sk.pos = rk.pos
                       WHERE sn.nspname = 'public' AND st.relname = '{tbl}'
                         AND rn.nspname = 'public' AND rt.relname = '{ref_tbl}'
                         AND c.conname = '{con}'
                         AND c.contype = 'f'
                         AND c.convalidated = true
                       GROUP BY c.conname, c.confdeltype, c.confupdtype, c.confmatchtype, c.condeferrable, c.condeferred
                   ) sub
                   WHERE sub.src_cols = ARRAY['tenant_id', 'approval_id']::name[]
                     AND sub.ref_cols = ARRAY['tenant_id', 'approval_id']::name[]
                     AND sub.confdeltype = 'r'
                     AND sub.confupdtype IN ('a', 'r')
                     AND sub.confmatchtype = 's'
                     AND sub.condeferrable = false AND sub.condeferred = false
               ) AS adrift,
               '{rem}'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 6: INDEX (26-27)
    sql_26 = """        UNION ALL
        SELECT 26 AS aid, 'INDEX'::TEXT AS atype, 'approval_outbox.idx_approval_outbox_queue'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT idx.indexrelid, idx.indrelid, idx.indisvalid, idx.indisready, idx.indisunique, idx.indisconstraint,
                              idx.indpred, idx.indexprs, idx.indnkeyatts, idx.indnatts,
                              array_agg(a.attname ORDER BY k.pos) FILTER (WHERE k.pos <= idx.indnkeyatts) AS key_cols,
                              array_agg(a.attname ORDER BY k.pos) FILTER (WHERE k.pos > idx.indnkeyatts) AS include_cols
                       FROM pg_catalog.pg_index idx
                       CROSS JOIN LATERAL generate_subscripts(idx.indkey, 1) WITH ORDINALITY AS k(sub, pos)
                       JOIN pg_catalog.pg_attribute a ON a.attrelid = idx.indrelid AND a.attnum = idx.indkey[k.sub]
                       GROUP BY idx.indexrelid, idx.indrelid, idx.indisvalid, idx.indisready, idx.indisunique, idx.indisconstraint,
                                idx.indpred, idx.indexprs, idx.indnkeyatts, idx.indnatts
                   ) sub
                   JOIN pg_catalog.pg_class i ON i.oid = sub.indexrelid
                   JOIN pg_catalog.pg_class t ON t.oid = sub.indrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   JOIN pg_catalog.pg_am am ON am.oid = i.relam
                   WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                     AND i.relname = 'idx_approval_outbox_queue'
                     AND am.amname = 'btree'
                     AND sub.indisvalid = true AND sub.indisready = true
                     AND sub.indisunique = false AND sub.indisconstraint = false
                     AND sub.indnkeyatts = 4
                     AND sub.indnatts = 4
                     AND sub.indexprs IS NULL
                     AND sub.include_cols IS NULL
                     AND sub.key_cols = ARRAY['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']::name[]
                     AND pg_catalog.pg_get_expr(sub.indpred, sub.indrelid) ~* 'status.*(pending_claim|claimed|dispatched)'
               ) AS adrift,
               'CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox (claim_lease_expires_at, status, provider_capability_class, dispatch_attempt) WHERE status IN (''pending_claim'', ''claimed'', ''dispatched'');'::TEXT AS arem"""
    sql_parts.append(sql_26)

    sql_27 = """        UNION ALL
        SELECT 27 AS aid, 'INDEX'::TEXT AS atype, 'operator_reconciliation_records.idx_operator_reconciliation_unresolved'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT idx.indexrelid, idx.indrelid, idx.indisvalid, idx.indisready, idx.indisunique, idx.indisconstraint,
                              idx.indpred, idx.indexprs, idx.indnkeyatts, idx.indnatts,
                              array_agg(a.attname ORDER BY k.pos) FILTER (WHERE k.pos <= idx.indnkeyatts) AS key_cols,
                              array_agg(a.attname ORDER BY k.pos) FILTER (WHERE k.pos > idx.indnkeyatts) AS include_cols
                       FROM pg_catalog.pg_index idx
                       CROSS JOIN LATERAL generate_subscripts(idx.indkey, 1) WITH ORDINALITY AS k(sub, pos)
                       JOIN pg_catalog.pg_attribute a ON a.attrelid = idx.indrelid AND a.attnum = idx.indkey[k.sub]
                       GROUP BY idx.indexrelid, idx.indrelid, idx.indisvalid, idx.indisready, idx.indisunique, idx.indisconstraint,
                                idx.indpred, idx.indexprs, idx.indnkeyatts, idx.indnatts
                   ) sub
                   JOIN pg_catalog.pg_class i ON i.oid = sub.indexrelid
                   JOIN pg_catalog.pg_class t ON t.oid = sub.indrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   JOIN pg_catalog.pg_am am ON am.oid = i.relam
                   WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                     AND i.relname = 'idx_operator_reconciliation_unresolved'
                     AND am.amname = 'btree'
                     AND sub.indisvalid = true AND sub.indisready = true
                     AND sub.indisunique = false AND sub.indisconstraint = false
                     AND sub.indnkeyatts = 2
                     AND sub.indnatts = 2
                     AND sub.indexprs IS NULL
                     AND sub.include_cols IS NULL
                     AND sub.key_cols = ARRAY['tenant_id', 'approval_id']::name[]
                     AND pg_catalog.pg_get_expr(sub.indpred, sub.indrelid) ~* 'resolved_at IS NULL'
               ) AS adrift,
               'CREATE INDEX idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records (tenant_id, approval_id) WHERE resolved_at IS NULL;'::TEXT AS arem"""
    sql_parts.append(sql_27)

    # Category 7: RLS_FORCE (28-35)
    rls_tables = [
        ('gateway_security_config', 28),
        ('gateway_attestation_audit_records', 29),
        ('system_actors', 30),
        ('approvals', 31),
        ('approval_outbox', 32),
        ('approval_worker_assignments', 33),
        ('approval_results', 34),
        ('operator_reconciliation_records', 35)
    ]
    for tbl, aid in rls_tables:
        sql = f"""        UNION ALL
        SELECT {aid} AS aid, 'RLS_FORCE'::TEXT AS atype, '{tbl}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = '{tbl}'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.{tbl} ENABLE ROW LEVEL SECURITY; ALTER TABLE public.{tbl} FORCE ROW LEVEL SECURITY;'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 8: RLS_POLICY (36-43)
    rls_policies = [
        ('gateway_security_config', 'rls_security_config_owner_only', 36, "c.relname = 'gateway_security_config' AND p.polname = 'rls_security_config_owner_only' AND p.polpermissive = false", "CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config AS RESTRICTIVE FOR ALL TO PUBLIC USING (CURRENT_USER = 'agentops_db_owner') WITH CHECK (CURRENT_USER = 'agentops_db_owner');"),
        ('gateway_attestation_audit_records', 'rls_attestation_audit_tenant_isolation', 37, "c.relname = 'gateway_attestation_audit_records' AND p.polname = 'rls_attestation_audit_tenant_isolation' AND p.polpermissive = false", "CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));"),
        ('system_actors', 'rls_system_actors_tenant_isolation', 38, "c.relname = 'system_actors' AND p.polname = 'rls_system_actors_tenant_isolation' AND p.polpermissive = false", "CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));"),
        ('approvals', 'rls_approvals_tenant_isolation', 39, "c.relname = 'approvals' AND p.polname = 'rls_approvals_tenant_isolation' AND p.polpermissive = false", "CREATE POLICY rls_approvals_tenant_isolation ON public.approvals AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));"),
        ('approval_outbox', 'rls_approval_outbox_tenant_isolation', 40, "c.relname = 'approval_outbox' AND p.polname = 'rls_approval_outbox_tenant_isolation' AND p.polpermissive = false", "CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));"),
        ('approval_worker_assignments', 'rls_approval_assignments_tenant_isolation', 41, "c.relname = 'approval_worker_assignments' AND p.polname = 'rls_approval_assignments_tenant_isolation' AND p.polpermissive = false", "CREATE POLICY rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));"),
        ('approval_results', 'rls_approval_results_tenant_isolation', 42, "c.relname = 'approval_results' AND p.polname = 'rls_approval_results_tenant_isolation' AND p.polpermissive = false", "CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));"),
        ('operator_reconciliation_records', 'rls_operator_recon_tenant_isolation', 43, "c.relname = 'operator_reconciliation_records' AND p.polname = 'rls_operator_recon_tenant_isolation' AND p.polpermissive = false", "CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));")
    ]
    for tbl, pol, aid, cond, rem in rls_policies:
        sql = f"""        UNION ALL
        SELECT {aid} AS aid, 'RLS_POLICY'::TEXT AS atype, '{tbl}.{pol}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND {cond}
               ) AS adrift,
               '{rem}'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 9: TRIGGER & TRIGGER_FUNCTION (44-45)
    sql_44 = """        UNION ALL
        SELECT 44 AS aid, 'TRIGGER'::TEXT AS atype, 'operator_reconciliation_records.trg_reconciliation_append_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_trigger tr
                   JOIN pg_catalog.pg_class c ON c.oid = tr.tgrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND tr.tgname = 'trg_reconciliation_append_only'
                     AND NOT tr.tgisinternal
               ) AS adrift,
               'CREATE TRIGGER trg_reconciliation_append_only BEFORE UPDATE OR DELETE ON public.operator_reconciliation_records FOR EACH ROW EXECUTE FUNCTION public.enforce_append_only_reconciliation();'::TEXT AS arem"""
    sql_parts.append(sql_44)

    sql_45 = """        UNION ALL
        SELECT 45 AS aid, 'TRIGGER_FUNCTION'::TEXT AS atype, 'enforce_append_only_reconciliation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'enforce_append_only_reconciliation'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.enforce_append_only_reconciliation() RETURNS TRIGGER LANGUAGE plpgsql ...;'::TEXT AS arem"""
    sql_parts.append(sql_45)

    # Category 10: PROCEDURE_SIGNATURE (46-51)
    procs = [
        ('create_approval', 46, 'text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text', 'CREATE OR REPLACE FUNCTION public.create_approval(...)'),
        ('assign_worker_to_approval', 47, 'text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text', 'CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(...)'),
        ('ingest_approval_result', 48, 'text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text', 'CREATE OR REPLACE FUNCTION public.ingest_approval_result(...)'),
        ('resolve_ambiguous_class_c_approval', 49, 'text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text', 'CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(...)'),
        ('reconcile_expired_class_c_outbox', 50, 'integer', 'CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(INTEGER)'),
        ('claim_approval_for_dispatch', 51, 'text, integer, text', 'CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT)')
    ]
    for pname, aid, sig, rem in procs:
        sql = f"""        UNION ALL
        SELECT {aid} AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, '{pname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{pname}'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = '{sig}'
               ) AS adrift,
               '{rem}'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 11: ROUTINE_SECURITY (52-57)
    sec_procs = [
        ('create_approval', 52),
        ('assign_worker_to_approval', 53),
        ('ingest_approval_result', 54),
        ('resolve_ambiguous_class_c_approval', 55),
        ('reconcile_expired_class_c_outbox', 56),
        ('claim_approval_for_dispatch', 57)
    ]
    for pname, aid in sec_procs:
        sql = f"""        UNION ALL
        SELECT {aid} AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, '{pname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{pname}'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\\s*extensions,\\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.{pname}(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem"""
        sql_parts.append(sql)

    # Category 12: ROUTINE_OWNER_AND_GRANT (58-60)
    sql_58 = """        UNION ALL
        SELECT 58 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'claim_approval_for_dispatch.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, integer, text'
                     AND r.rolname = 'agentops_queue_admin'
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;'::TEXT AS arem"""
    sql_parts.append(sql_58)

    sql_59 = """        UNION ALL
        SELECT 59 AS aid, 'ROUTINE_GRANT'::TEXT AS atype, 'claim_approval_for_dispatch.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, integer, text'
                     AND has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) TO agentops_dispatcher;'::TEXT AS arem"""
    sql_parts.append(sql_59)

    sql_60 = """        UNION ALL
        SELECT 60 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'create_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND r.rolname = 'agentops_db_owner'
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem"""
    sql_parts.append(sql_60)

    footer = """
    )
    SELECT aid, atype, aobj, adrift, arem
    FROM assertions_suite
    ORDER BY aid ASC;
END;
$$;
"""
    sql_parts.append(footer)
    
    return "\n".join(sql_parts)

if __name__ == '__main__':
    code = build_verify_schema_drift_sql()
    print("Generated SQL length:", len(code))
    # Count occurrences of 'AS aid'
    aid_count = code.count("AS aid")
    print("Total assertions in SQL:", aid_count)
    with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generated_verify_schema_drift.sql', 'w', encoding='utf-8') as f:
        f.write(code)
    print("Saved to scratch/generated_verify_schema_drift.sql")

# Script to generate the updated 81 assertions for verify_schema_drift() under Option 2 (AS PERMISSIVE)

def generate_assertions_sql_v2():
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
        (9, 'approvals', 'execution_binding_digest'),
        (10, 'approval_outbox', 'provider_capability_class'),
        (11, 'operator_reconciliation_records', 'event_type'),
        (12, 'operator_reconciliation_records', 'actor_identifier'),
        (13, 'operator_reconciliation_records', 'outbox_id')
    ]
    for aid, tbl, col in cols:
        clause = f"""        SELECT {aid} AS aid, 'COLUMN'::TEXT AS atype, '{tbl}.{col}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = '{tbl}' AND column_name = '{col}'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.{tbl} ALTER COLUMN {col} SET NOT NULL;'::TEXT AS arem"""
        parts.append(clause)

    # Category 3: Check Constraints (14..17)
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
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '{pattern}'
               ) AS adrift,
               'ALTER TABLE public.{tbl} ADD CONSTRAINT {cname} ...;'::TEXT AS arem"""
        parts.append(clause)

    # Category 4: Unique Constraints (18..21)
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
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = {cols_arr}
               ) AS adrift,
               'ALTER TABLE public.{tbl} ADD CONSTRAINT {cname} UNIQUE (...);'::TEXT AS arem"""
        parts.append(clause)

    # Category 5: Foreign Key Constraints (22..25)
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
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = '{fkdef}'
               ) AS adrift,
               'ALTER TABLE public.{tbl} ADD CONSTRAINT {cname} ...;'::TEXT AS arem"""
        parts.append(clause)

    # Category 6: Indexes (26..27)
    idxs = [
        (26, 'approval_outbox', 'idx_approval_outbox_queue', "idx_approval_outbox_queue ON public.approval_outbox USING btree (created_at, tenant_id, approval_id) WHERE ((status)::text = 'pending_claim'::text)"),
        (27, 'operator_reconciliation_records', 'idx_operator_reconciliation_unresolved', "idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records USING btree (tenant_id, created_at) WHERE ((resolution_decision)::text = 'pending_manual_investigation'::text)")
    ]
    for aid, tbl, iname, idef in idxs:
        clause = f"""        SELECT {aid} AS aid, 'INDEX'::TEXT AS atype, '{tbl}.{iname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_indexes
                   WHERE schemaname = 'public' AND tablename = '{tbl}' AND indexname = '{iname}'
                     AND indexdef ~* '{idef}'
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

    # Category 8: RLS Policies (36..43) - Option 2 (AS PERMISSIVE)
    # Checked against canonical names and p.polpermissive = true
    pols = [
        (36, 'gateway_security_config', 'rls_security_config_owner_only', "agentops_db_owner"),
        (37, 'gateway_attestation_audit_records', 'rls_attestation_audit_tenant_isolation', "agentops\\.authenticated_tenant"),
        (38, 'system_actors', 'rls_system_actors_tenant_isolation', "agentops\\.authenticated_tenant"),
        (39, 'approvals', 'rls_approvals_tenant_isolation', "agentops\\.authenticated_tenant"),
        (40, 'approval_outbox', 'rls_approval_outbox_tenant_isolation', "agentops_queue_admin"),
        (41, 'approval_worker_assignments', 'rls_approval_assignments_tenant_isolation', "agentops\\.authenticated_tenant"),
        (42, 'approval_results', 'rls_approval_results_tenant_isolation', "agentops\\.authenticated_tenant"),
        (43, 'operator_reconciliation_records', 'rls_operator_recon_tenant_isolation', "agentops\\.authenticated_tenant")
    ]
    for aid, tbl, polname, polregex in pols:
        extra_chk = ""
        if aid == 40:
            extra_chk = "\n                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\\.authenticated_tenant'"
        clause = f"""        SELECT {aid} AS aid, 'RLS_POLICY'::TEXT AS atype, '{tbl}.{polname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = '{tbl}'
                     AND p.polname = '{polname}'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* '{polregex}'{extra_chk}
               ) AS adrift,
               'CREATE POLICY {polname} ON public.{tbl} AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem"""
        parts.append(clause)

    # Category 9: Triggers (44..45)
    parts.append("""        SELECT 44 AS aid, 'TRIGGER'::TEXT AS atype, 'operator_reconciliation_records.trg_reconciliation_append_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_trigger trg
                   JOIN pg_catalog.pg_class rel ON rel.oid = trg.tgrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records'
                     AND trg.tgname = 'trg_reconciliation_append_only'
                     AND trg.tgenabled = 'O'
               ) AS adrift,
               'CREATE TRIGGER trg_reconciliation_append_only ...;'::TEXT AS arem""")

    parts.append("""        SELECT 45 AS aid, 'TRIGGER_FUNCTION'::TEXT AS atype, 'enforce_append_only_reconciliation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'enforce_append_only_reconciliation'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\\s*extensions,\\s*pg_temp'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.enforce_append_only_reconciliation() ...;'::TEXT AS arem""")

    # Category 10: Procedure Signatures (46..51)
    sig_routines = [
        (46, 'create_approval', 'text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text'),
        (47, 'assign_worker_to_approval', 'text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text'),
        (48, 'ingest_approval_result', 'text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text'),
        (49, 'resolve_ambiguous_class_c_approval', 'text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text'),
        (50, 'reconcile_expired_class_c_outbox', 'integer'),
        (51, 'claim_approval_for_dispatch', 'text, integer, text')
    ]
    for aid, rname, argtypes in sig_routines:
        clause = f"""        SELECT {aid} AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, '{rname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = '{argtypes}'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.{rname}(...) ...;'::TEXT AS arem"""
        parts.append(clause)

    # Category 11: Routine Security & Search Path (52..57)
    for aid, rname, _ in sig_routines:
        sec_aid = aid + 6  # 52..57
        clause = f"""        SELECT {sec_aid} AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, '{rname}'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\\s*extensions,\\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.{rname}(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem"""
        parts.append(clause)

    # Category 12: Routine Ownership (58..63)
    owners = [
        (58, 'create_approval', 'agentops_db_owner'),
        (59, 'assign_worker_to_approval', 'agentops_db_owner'),
        (60, 'ingest_approval_result', 'agentops_db_owner'),
        (61, 'resolve_ambiguous_class_c_approval', 'agentops_db_owner'),
        (62, 'reconcile_expired_class_c_outbox', 'agentops_queue_admin'),
        (63, 'claim_approval_for_dispatch', 'agentops_queue_admin')
    ]
    for aid, rname, owner in owners:
        clause = f"""        SELECT {aid} AS aid, 'ROUTINE_OWNER'::TEXT AS atype, '{rname}.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND r.rolname = '{owner}'
               ) AS adrift,
               'ALTER FUNCTION public.{rname}(...) OWNER TO {owner};'::TEXT AS arem"""
        parts.append(clause)

    # Category 13: Routine Intended Execution Grant (64..69)
    # Assertion 68: strictly agentops_scheduler (AUDIT-REV110-POST-04)
    grants = [
        (64, 'create_approval', "has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (65, 'assign_worker_to_approval', "has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')"),
        (66, 'ingest_approval_result', "has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (67, 'resolve_ambiguous_class_c_approval', "has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (68, 'reconcile_expired_class_c_outbox', "has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')"),
        (69, 'claim_approval_for_dispatch', "has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')")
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

    # Category 14: Routine Revoke from PUBLIC (70..75)
    for aid, rname, _ in sig_routines:
        pub_aid = aid + 24  # 70..75
        clause = f"""        SELECT {pub_aid} AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, '{rname}.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = '{rname}'
                     AND has_function_privilege('public', p.oid, 'EXECUTE')
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.{rname}(...) FROM PUBLIC;'::TEXT AS arem"""
        parts.append(clause)

    # Category 15: Routine Unauthorized Role Restriction (76..81)
    # Assertion 80: blocks worker, dispatcher, and runtime from reconcile_expired_class_c_outbox
    restrictions = [
        (76, 'create_approval', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')"),
        (77, 'assign_worker_to_approval', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (78, 'ingest_approval_result', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')"),
        (79, 'resolve_ambiguous_class_c_approval', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')"),
        (80, 'reconcile_expired_class_c_outbox', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')"),
        (81, 'claim_approval_for_dispatch', "has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE') OR has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')")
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

    sql += "\n        UNION ALL\n".join(parts)
    sql += """
    )
    SELECT aid, atype, aobj, adrift, arem
    FROM assertions_suite
    ORDER BY aid ASC;
END;
$$;

GRANT EXECUTE ON FUNCTION public.verify_schema_drift() TO agentops_runtime, agentops_db_owner;
ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;"""

    return sql

if __name__ == '__main__':
    sql = generate_assertions_sql_v2()
    print("Generated SQL length:", len(sql))
    assert sql.count('UNION ALL') == 80
    print("UNION ALL count verified: exactly 80!")

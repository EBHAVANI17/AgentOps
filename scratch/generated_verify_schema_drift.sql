CREATE OR REPLACE FUNCTION public.verify_schema_drift()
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

        SELECT 1 AS aid, 'TABLE'::TEXT AS atype, 'approvals'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approvals'
               ) AS adrift,
               'CREATE TABLE public.approvals (...);'::TEXT AS arem
        SELECT 2 AS aid, 'TABLE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_outbox'
               ) AS adrift,
               'CREATE TABLE public.approval_outbox (...);'::TEXT AS arem
        SELECT 3 AS aid, 'TABLE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'
               ) AS adrift,
               'CREATE TABLE public.approval_worker_assignments (...);'::TEXT AS arem
        SELECT 4 AS aid, 'TABLE'::TEXT AS atype, 'approval_results'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_results'
               ) AS adrift,
               'CREATE TABLE public.approval_results (...);'::TEXT AS arem
        SELECT 5 AS aid, 'TABLE'::TEXT AS atype, 'operator_reconciliation_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
               ) AS adrift,
               'CREATE TABLE public.operator_reconciliation_records (...);'::TEXT AS arem
        SELECT 6 AS aid, 'TABLE'::TEXT AS atype, 'gateway_security_config'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'gateway_security_config'
               ) AS adrift,
               'CREATE TABLE public.gateway_security_config (...);'::TEXT AS arem
        SELECT 7 AS aid, 'TABLE'::TEXT AS atype, 'gateway_attestation_audit_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'
               ) AS adrift,
               'CREATE TABLE public.gateway_attestation_audit_records (...);'::TEXT AS arem
        SELECT 8 AS aid, 'TABLE'::TEXT AS atype, 'system_actors'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'system_actors'
               ) AS adrift,
               'CREATE TABLE public.system_actors (...);'::TEXT AS arem
        UNION ALL
        SELECT 9 AS aid, 'COLUMN'::TEXT AS atype, 'approvals.execution_binding_digest'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'approvals' AND column_name = 'execution_binding_digest'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.approvals ALTER COLUMN execution_binding_digest SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 10 AS aid, 'COLUMN'::TEXT AS atype, 'approval_outbox.provider_capability_class'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'approval_outbox' AND column_name = 'provider_capability_class'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ALTER COLUMN provider_capability_class SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 11 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.event_type'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'event_type'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN event_type SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 12 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.actor_identifier'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'actor_identifier'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN actor_identifier SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 13 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.outbox_id'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'outbox_id'
                     AND is_nullable = 'NO'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN outbox_id SET NOT NULL;'::TEXT AS arem
        UNION ALL
        SELECT 14 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'approvals.chk_approval_status'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   WHERE n.nspname = 'public' AND t.relname = 'approvals'
                     AND c.conname = 'chk_approval_status'
                     AND c.contype = 'c'
                     AND c.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK \(\(\(status\)::text = ANY \(\(ARRAY\['pending'::character varying, 'approved'::character varying, 'claimed'::character varying, 'executing'::character varying, 'completed'::character varying, 'failed'::character varying, 'rejected'::character varying, 'expired'::character varying, 'revoked'::character varying, 'ambiguous'::character varying, 'ambiguous_reconciliation_required'::character varying, 'manually_resolved_confirmed'::character varying, 'manually_resolved_aborted'::character varying\]\)::text\[\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT chk_approval_status CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 15 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'approval_outbox.chk_outbox_status'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                     AND c.conname = 'chk_outbox_status'
                     AND c.contype = 'c'
                     AND c.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK \(\(\(status\)::text = ANY \(\(ARRAY\['pending_claim'::character varying, 'claimed'::character varying, 'dispatched'::character varying, 'completed'::character varying, 'failed'::character varying, 'cancelled'::character varying, 'expired'::character varying, 'ambiguous_timeout_hold'::character varying, 'ambiguous_requires_manual_reconciliation'::character varying, 'manually_resolved_confirmed'::character varying, 'manually_resolved_aborted'::character varying\]\)::text\[\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ADD CONSTRAINT chk_outbox_status CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 16 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'operator_reconciliation_records.chk_reconciliation_event_type'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                     AND c.conname = 'chk_reconciliation_event_type'
                     AND c.contype = 'c'
                     AND c.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK \(\(\(event_type\)::text = ANY \(\(ARRAY\['operator_resolution'::character varying, 'routine_dispatch_claim'::character varying, 'automatic_class_c_reconciliation'::character varying\]\)::text\[\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_reconciliation_event_type CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 17 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'operator_reconciliation_records.chk_resolution_decision'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                     AND c.conname = 'chk_resolution_decision'
                     AND c.contype = 'c'
                     AND c.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(c.oid) ~* '^CHECK \(\(\(resolution_decision\)::text = ANY \(\(ARRAY\['manually_confirmed'::character varying, 'manually_aborted'::character varying, 'claimed'::character varying, 'reconciled_expired'::character varying\]\)::text\[\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_resolution_decision CHECK (...);'::TEXT AS arem
        UNION ALL
        SELECT 18 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approvals.uq_approval_action'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT c.conname,
                              array_agg(a.attname ORDER BY k.pos) AS key_cols
                       FROM pg_catalog.pg_constraint c
                       JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                       JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                       CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                       JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                       WHERE n.nspname = 'public' AND t.relname = 'approvals'
                         AND c.conname = 'uq_approval_action'
                         AND c.contype = 'u'
                         AND c.convalidated = true
                       GROUP BY c.conname
                   ) sub
                   WHERE sub.key_cols = ARRAY['tenant_id', 'action_id']::name[]
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_action UNIQUE (tenant_id, action_id);'::TEXT AS arem
        UNION ALL
        SELECT 19 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approvals.uq_approval_execution'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT c.conname,
                              array_agg(a.attname ORDER BY k.pos) AS key_cols
                       FROM pg_catalog.pg_constraint c
                       JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                       JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                       CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                       JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                       WHERE n.nspname = 'public' AND t.relname = 'approvals'
                         AND c.conname = 'uq_approval_execution'
                         AND c.contype = 'u'
                         AND c.convalidated = true
                       GROUP BY c.conname
                   ) sub
                   WHERE sub.key_cols = ARRAY['tenant_id', 'execution_id']::name[]
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id);'::TEXT AS arem
        UNION ALL
        SELECT 20 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approval_worker_assignments.uq_execution_generation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT c.conname,
                              array_agg(a.attname ORDER BY k.pos) AS key_cols
                       FROM pg_catalog.pg_constraint c
                       JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                       JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                       CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                       JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                       WHERE n.nspname = 'public' AND t.relname = 'approval_worker_assignments'
                         AND c.conname = 'uq_execution_generation'
                         AND c.contype = 'u'
                         AND c.convalidated = true
                       GROUP BY c.conname
                   ) sub
                   WHERE sub.key_cols = ARRAY['tenant_id', 'execution_id', 'assignment_generation']::name[]
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT uq_execution_generation UNIQUE (tenant_id, execution_id, assignment_generation);'::TEXT AS arem
        UNION ALL
        SELECT 21 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approval_results.uq_results_execution'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM (
                       SELECT c.conname,
                              array_agg(a.attname ORDER BY k.pos) AS key_cols
                       FROM pg_catalog.pg_constraint c
                       JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                       JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                       CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                       JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                       WHERE n.nspname = 'public' AND t.relname = 'approval_results'
                         AND c.conname = 'uq_results_execution'
                         AND c.contype = 'u'
                         AND c.convalidated = true
                       GROUP BY c.conname
                   ) sub
                   WHERE sub.key_cols = ARRAY['tenant_id', 'execution_id']::name[]
               ) AS adrift,
               'ALTER TABLE public.approval_results ADD CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id);'::TEXT AS arem
        UNION ALL
        SELECT 22 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_outbox.fk_outbox_composite'::TEXT AS aobj,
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
                       WHERE sn.nspname = 'public' AND st.relname = 'approval_outbox'
                         AND rn.nspname = 'public' AND rt.relname = 'approvals'
                         AND c.conname = 'fk_outbox_composite'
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
               'ALTER TABLE public.approval_outbox ADD CONSTRAINT fk_outbox_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;'::TEXT AS arem
        UNION ALL
        SELECT 23 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_worker_assignments.fk_assignments_composite'::TEXT AS aobj,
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
                       WHERE sn.nspname = 'public' AND st.relname = 'approval_worker_assignments'
                         AND rn.nspname = 'public' AND rt.relname = 'approvals'
                         AND c.conname = 'fk_assignments_composite'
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
               'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT fk_assignments_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;'::TEXT AS arem
        UNION ALL
        SELECT 24 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_results.fk_results_composite'::TEXT AS aobj,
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
                       WHERE sn.nspname = 'public' AND st.relname = 'approval_results'
                         AND rn.nspname = 'public' AND rt.relname = 'approvals'
                         AND c.conname = 'fk_results_composite'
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
               'ALTER TABLE public.approval_results ADD CONSTRAINT fk_results_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;'::TEXT AS arem
        UNION ALL
        SELECT 25 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'operator_reconciliation_records.fk_reconciliation_composite'::TEXT AS aobj,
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
                       WHERE sn.nspname = 'public' AND st.relname = 'operator_reconciliation_records'
                         AND rn.nspname = 'public' AND rt.relname = 'approvals'
                         AND c.conname = 'fk_reconciliation_composite'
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
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT fk_reconciliation_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;'::TEXT AS arem
        UNION ALL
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
               'CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox (claim_lease_expires_at, status, provider_capability_class, dispatch_attempt) WHERE status IN (''pending_claim'', ''claimed'', ''dispatched'');'::TEXT AS arem
        UNION ALL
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
               'CREATE INDEX idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records (tenant_id, approval_id) WHERE resolved_at IS NULL;'::TEXT AS arem
        UNION ALL
        SELECT 28 AS aid, 'RLS_FORCE'::TEXT AS atype, 'gateway_security_config'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.gateway_security_config ENABLE ROW LEVEL SECURITY; ALTER TABLE public.gateway_security_config FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 29 AS aid, 'RLS_FORCE'::TEXT AS atype, 'gateway_attestation_audit_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.gateway_attestation_audit_records ENABLE ROW LEVEL SECURITY; ALTER TABLE public.gateway_attestation_audit_records FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 30 AS aid, 'RLS_FORCE'::TEXT AS atype, 'system_actors'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.system_actors ENABLE ROW LEVEL SECURITY; ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 31 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approvals'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 32 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 33 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_worker_assignments FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 34 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_results'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_results ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_results FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 35 AS aid, 'RLS_FORCE'::TEXT AS atype, 'operator_reconciliation_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ENABLE ROW LEVEL SECURITY; ALTER TABLE public.operator_reconciliation_records FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
        SELECT 36 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_security_config.rls_security_config_owner_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config' AND p.polname = 'rls_security_config_owner_only' AND p.polpermissive = false
               ) AS adrift,
               'CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config AS RESTRICTIVE FOR ALL TO PUBLIC USING (CURRENT_USER = 'agentops_db_owner') WITH CHECK (CURRENT_USER = 'agentops_db_owner');'::TEXT AS arem
        UNION ALL
        SELECT 37 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_attestation_audit_records.rls_attestation_audit_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records' AND p.polname = 'rls_attestation_audit_tenant_isolation' AND p.polpermissive = false
               ) AS adrift,
               'CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));'::TEXT AS arem
        UNION ALL
        SELECT 38 AS aid, 'RLS_POLICY'::TEXT AS atype, 'system_actors.rls_system_actors_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors' AND p.polname = 'rls_system_actors_tenant_isolation' AND p.polpermissive = false
               ) AS adrift,
               'CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));'::TEXT AS arem
        UNION ALL
        SELECT 39 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approvals.rls_approvals_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals' AND p.polname = 'rls_approvals_tenant_isolation' AND p.polpermissive = false
               ) AS adrift,
               'CREATE POLICY rls_approvals_tenant_isolation ON public.approvals AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));'::TEXT AS arem
        UNION ALL
        SELECT 40 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_outbox.rls_approval_outbox_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox' AND p.polname = 'rls_approval_outbox_tenant_isolation' AND p.polpermissive = false
               ) AS adrift,
               'CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));'::TEXT AS arem
        UNION ALL
        SELECT 41 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_worker_assignments.rls_approval_assignments_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments' AND p.polname = 'rls_approval_assignments_tenant_isolation' AND p.polpermissive = false
               ) AS adrift,
               'CREATE POLICY rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));'::TEXT AS arem
        UNION ALL
        SELECT 42 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_results.rls_approval_results_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results' AND p.polname = 'rls_approval_results_tenant_isolation' AND p.polpermissive = false
               ) AS adrift,
               'CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));'::TEXT AS arem
        UNION ALL
        SELECT 43 AS aid, 'RLS_POLICY'::TEXT AS atype, 'operator_reconciliation_records.rls_operator_recon_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records' AND p.polname = 'rls_operator_recon_tenant_isolation' AND p.polpermissive = false
               ) AS adrift,
               'CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true)) WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));'::TEXT AS arem
        UNION ALL
        SELECT 44 AS aid, 'TRIGGER'::TEXT AS atype, 'operator_reconciliation_records.trg_reconciliation_append_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_trigger tr
                   JOIN pg_catalog.pg_class c ON c.oid = tr.tgrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND tr.tgname = 'trg_reconciliation_append_only'
                     AND NOT tr.tgisinternal
               ) AS adrift,
               'CREATE TRIGGER trg_reconciliation_append_only BEFORE UPDATE OR DELETE ON public.operator_reconciliation_records FOR EACH ROW EXECUTE FUNCTION public.enforce_append_only_reconciliation();'::TEXT AS arem
        UNION ALL
        SELECT 45 AS aid, 'TRIGGER_FUNCTION'::TEXT AS atype, 'enforce_append_only_reconciliation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'enforce_append_only_reconciliation'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.enforce_append_only_reconciliation() RETURNS TRIGGER LANGUAGE plpgsql ...;'::TEXT AS arem
        UNION ALL
        SELECT 46 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'create_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.create_approval(...)'::TEXT AS arem
        UNION ALL
        SELECT 47 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'assign_worker_to_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(...)'::TEXT AS arem
        UNION ALL
        SELECT 48 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'ingest_approval_result'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.ingest_approval_result(...)'::TEXT AS arem
        UNION ALL
        SELECT 49 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'resolve_ambiguous_class_c_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(...)'::TEXT AS arem
        UNION ALL
        SELECT 50 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'reconcile_expired_class_c_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'integer'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(INTEGER)'::TEXT AS arem
        UNION ALL
        SELECT 51 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'claim_approval_for_dispatch'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, integer, text'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT)'::TEXT AS arem
        UNION ALL
        SELECT 52 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'create_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 53 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'assign_worker_to_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.assign_worker_to_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 54 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'ingest_approval_result'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.ingest_approval_result(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 55 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'resolve_ambiguous_class_c_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.resolve_ambiguous_class_c_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 56 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'reconcile_expired_class_c_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.reconcile_expired_class_c_outbox(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 57 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'claim_approval_for_dispatch'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
        SELECT 58 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'claim_approval_for_dispatch.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, integer, text'
                     AND r.rolname = 'agentops_queue_admin'
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;'::TEXT AS arem
        UNION ALL
        SELECT 59 AS aid, 'ROUTINE_GRANT'::TEXT AS atype, 'claim_approval_for_dispatch.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, integer, text'
                     AND has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) TO agentops_dispatcher;'::TEXT AS arem
        UNION ALL
        SELECT 60 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'create_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND r.rolname = 'agentops_db_owner'
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem

    )
    SELECT aid, atype, aobj, adrift, arem
    FROM assertions_suite
    ORDER BY aid ASC;
END;
$$;

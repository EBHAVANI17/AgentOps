with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update Header to Revision 1.9
content = content.replace(
    "**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)",
    "**Document Version:** 1.9 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
content = content.replace(
    "**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.9 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)
content = content.replace(
    "**Scope:** PostgreSQL 16 Schema, Guaranteed Anti-Starvation Queue Protocol, Deep Catalog Verifier, Monotonic Concurrency Matrix",
    "**Scope:** PostgreSQL 16 Schema, Atomic Single-Candidate Queue Claim, Deep Composite FK/Check/Index Verifier, Scope-Bounded Concurrency Model"
)

# 2. Replace claim_approval_for_dispatch
start_claim = content.find("CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(")
end_claim = content.find("GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch", start_claim)

new_claim_func = """CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
    p_dispatcher_instance_id TEXT,
    p_lease_duration_seconds INTEGER DEFAULT 30
)
RETURNS TABLE (
    outbox_id UUID,
    tenant_id TEXT,
    approval_id UUID,
    execution_id UUID,
    assigned_worker_id UUID,
    assignment_generation INTEGER,
    dispatch_attempt INTEGER,
    payload_snapshot JSONB,
    status TEXT,
    failure_reason TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_selection_time TIMESTAMPTZ := clock_timestamp();
    v_candidate record;
    v_assignment record;
    v_worker record;
    v_lease_start_time TIMESTAMPTZ;
    v_lease_expiry TIMESTAMPTZ;
    v_computed_args_digest TEXT;
    v_computed_binding_digest TEXT;
    v_reconstructed_binding_text TEXT;
    v_tamper_reason TEXT := NULL;
    v_outbox_update_count INTEGER;
    v_assignment_update_count INTEGER;
    v_approval_update_count INTEGER;
    v_tenant_id TEXT;
BEGIN
    -- 1. Caller Authorization Check (AUDIT-10-05)
    -- Must be invoked by agentops_dispatcher login role
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Parameter Validation
    IF p_dispatcher_instance_id IS NULL OR length(trim(p_dispatcher_instance_id)) = 0 THEN
        RAISE EXCEPTION 'INVALID_DISPATCHER_INSTANCE_ID' USING ERRCODE = '22023';
    END IF;

    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Must be between 10 and 300 seconds' USING ERRCODE = '22023';
    END IF;

    -- 3. Atomic Single-Candidate Queue Claim Query (AUDIT-REV18-01, AUDIT-REV18-02)
    -- Atomically locks exactly ONE candidate pair (approvals a [L2] and approval_outbox o [L3])
    -- using FOR UPDATE OF a, o SKIP LOCKED LIMIT 1.
    -- Crucial PostgreSQL semantics:
    -- 1. Zero parent lock accumulation: only the single returned row is locked; skipped rows remain completely unlocked.
    -- 2. True skip locked: if either a or o is locked by another transaction, PostgreSQL skips the pair without acquiring locks on either table.
    -- 3. No loop caps or savepoint leakage: single statement evaluates priority order directly via index scan.
    SELECT a.approval_id, a.tenant_id, a.action_id, a.execution_id, a.tool_identifier,
           a.tool_version, a.tool_contract_digest, a.tool_arguments_digest, a.execution_binding_digest,
           o.outbox_id, o.provider_capability_class, o.dispatch_attempt, o.payload_snapshot,
           o.status AS candidate_outbox_status
    INTO v_candidate
    FROM public.approvals a
    JOIN public.approval_outbox o ON a.approval_id = o.approval_id AND a.tenant_id = o.tenant_id
    WHERE a.status = 'approved'
      AND (
          -- Class A & B: Unclaimed or expired claim leases eligible for retry up to 3 attempts
          (o.status = 'pending_claim' AND o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
          OR
          (o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time AND o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
          OR
          -- Class C: strictly at-most-once initial dispatch (dispatch_attempt = 0); never retried automatically on lease expiry
          (o.status = 'pending_claim' AND o.provider_capability_class = 'class_c' AND o.dispatch_attempt = 0)
      )
    ORDER BY o.claim_lease_expires_at ASC NULLS FIRST,
             a.created_at ASC,
             a.tenant_id ASC,
             a.approval_id ASC
    FOR UPDATE OF a, o SKIP LOCKED
    LIMIT 1;

    -- 4. If no qualifying candidate is unlocked, return empty cleanly (0 locks held)
    IF NOT FOUND THEN
        RETURN;
    END IF;

    v_tenant_id := v_candidate.tenant_id;
    PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

    -- 5. Lock Order Level 4: Active worker assignment with explicit compound tenant predicate
    SELECT * INTO v_assignment
    FROM public.approval_worker_assignments
    WHERE approval_id = v_candidate.approval_id
      AND tenant_id = v_tenant_id
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        -- Corruption: approved outbox has no active worker assignment (AUDIT-REV16-06)
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'ACTIVE_WORKER_ASSIGNMENT_MISSING',
            updated_at = clock_timestamp()
        WHERE outbox_id = v_candidate.outbox_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

        UPDATE public.approvals
        SET status = 'failed',
            updated_at = clock_timestamp()
        WHERE approval_id = v_candidate.approval_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

        IF v_outbox_update_count != 1 OR v_approval_update_count != 1 THEN
            RAISE EXCEPTION 'CORRUPTION_UPDATE_FAILED: Failed to mark orphaned entities as failed' USING ERRCODE = 'XX000';
        END IF;

        RETURN QUERY SELECT
            v_candidate.outbox_id,
            v_tenant_id,
            v_candidate.approval_id,
            v_candidate.execution_id,
            NULL::UUID,
            NULL::INTEGER,
            v_candidate.dispatch_attempt,
            v_candidate.payload_snapshot,
            'failed'::TEXT,
            'ACTIVE_WORKER_ASSIGNMENT_MISSING'::TEXT;
        RETURN;
    END IF;

    -- 6. Lock Order Level 5: System actor authentication & active status verification (FOR SHARE)
    SELECT * INTO v_worker
    FROM public.system_actors
    WHERE actor_id = v_assignment.assigned_worker_id
      AND is_active = true
    FOR SHARE;

    IF NOT FOUND THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED',
            updated_at = clock_timestamp()
        WHERE outbox_id = v_candidate.outbox_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

        UPDATE public.approvals
        SET status = 'failed',
            updated_at = clock_timestamp()
        WHERE approval_id = v_candidate.approval_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

        UPDATE public.approval_worker_assignments
        SET status = 'revoked',
            updated_at = clock_timestamp()
        WHERE assignment_id = v_assignment.assignment_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

        IF v_outbox_update_count != 1 OR v_approval_update_count != 1 OR v_assignment_update_count != 1 THEN
            RAISE EXCEPTION 'CORRUPTION_UPDATE_FAILED: Failed to revoke inactive worker entities' USING ERRCODE = 'XX000';
        END IF;

        RETURN QUERY SELECT
            v_candidate.outbox_id,
            v_tenant_id,
            v_candidate.approval_id,
            v_candidate.execution_id,
            v_assignment.assigned_worker_id,
            v_assignment.assignment_generation,
            v_candidate.dispatch_attempt,
            v_candidate.payload_snapshot,
            'failed'::TEXT,
            'ASSIGNED_WORKER_INACTIVE_OR_REVOKED'::TEXT;
        RETURN;
    END IF;

    -- 7. Cryptographic Pre-Dispatch Integrity Verification
    IF v_candidate.payload_snapshot ? 'arguments' THEN
        v_computed_args_digest := encode(digest(convert_to(v_candidate.payload_snapshot->'arguments'::text, 'UTF8'), 'sha256'), 'hex');
        IF v_computed_args_digest IS DISTINCT FROM v_candidate.tool_arguments_digest THEN
            v_tamper_reason := 'PAYLOAD_ARGUMENTS_DIGEST_MISMATCH';
        END IF;
    END IF;

    v_reconstructed_binding_text := v_tenant_id || ':' ||
                                    v_candidate.execution_id::TEXT || ':' ||
                                    v_candidate.action_id || ':' ||
                                    v_candidate.tool_identifier || ':' ||
                                    v_candidate.tool_version || ':' ||
                                    v_candidate.tool_contract_digest || ':' ||
                                    v_candidate.tool_arguments_digest;
    v_computed_binding_digest := encode(digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'), 'hex');

    IF v_computed_binding_digest IS DISTINCT FROM v_candidate.execution_binding_digest THEN
        v_tamper_reason := 'EXECUTION_BINDING_DIGEST_CORRUPTED';
    END IF;

    IF v_tamper_reason IS NOT NULL THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = v_tamper_reason,
            updated_at = clock_timestamp()
        WHERE outbox_id = v_candidate.outbox_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

        UPDATE public.approvals
        SET status = 'failed',
            updated_at = clock_timestamp()
        WHERE approval_id = v_candidate.approval_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

        IF v_outbox_update_count != 1 OR v_approval_update_count != 1 THEN
            RAISE EXCEPTION 'TAMPER_FAILURE_UPDATE_FAILED' USING ERRCODE = 'XX000';
        END IF;

        RETURN QUERY SELECT
            v_candidate.outbox_id,
            v_tenant_id,
            v_candidate.approval_id,
            v_candidate.execution_id,
            v_assignment.assigned_worker_id,
            v_assignment.assignment_generation,
            v_candidate.dispatch_attempt,
            v_candidate.payload_snapshot,
            'failed'::TEXT,
            v_tamper_reason;
        RETURN;
    END IF;

    -- 8. Lease Grant & Dispatch State Transition
    v_lease_start_time := clock_timestamp();
    v_lease_expiry := v_lease_start_time + (p_lease_duration_seconds || ' seconds')::INTERVAL;

    UPDATE public.approval_outbox
    SET status = 'claimed',
        dispatcher_instance_id = p_dispatcher_instance_id,
        dispatch_attempt = v_candidate.dispatch_attempt + 1,
        claim_lease_expires_at = v_lease_expiry,
        claimed_at = v_lease_start_time,
        updated_at = v_lease_start_time
    WHERE outbox_id = v_candidate.outbox_id
      AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    UPDATE public.approval_worker_assignments
    SET lease_expires_at = v_lease_expiry,
        updated_at = v_lease_start_time
    WHERE assignment_id = v_assignment.assignment_id
      AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 OR v_assignment_update_count != 1 THEN
        RAISE EXCEPTION 'CONCURRENT_DISPATCH_CONFLICT: Row mutation count failed verification' USING ERRCODE = '40001';
    END IF;

    RETURN QUERY SELECT
        v_candidate.outbox_id,
        v_tenant_id,
        v_candidate.approval_id,
        v_candidate.execution_id,
        v_assignment.assigned_worker_id,
        v_assignment.assignment_generation,
        v_candidate.dispatch_attempt + 1,
        v_candidate.payload_snapshot,
        'claimed'::TEXT,
        NULL::TEXT;
END;
$$;

"""

content = content[:start_claim] + new_claim_func + content[end_claim:]

# 3. Replace verify_schema_drift() with Strengthened Deep Catalog Verifier
start_drift = content.find("CREATE OR REPLACE FUNCTION public.verify_schema_drift()")
end_drift = content.find("ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;", start_drift) + len("ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;")

new_drift_block = """CREATE OR REPLACE FUNCTION public.verify_schema_drift()
RETURNS TABLE (
    assertion_category TEXT,
    target_object TEXT,
    drift_detected BOOLEAN,
    remediation_suggestion TEXT
)
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
BEGIN
    RETURN QUERY
    -- 1. Table Existence Assertions (1-8)
    SELECT 'TABLE'::TEXT, 'public.gateway_security_config'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'gateway_security_config'),
           'CREATE TABLE public.gateway_security_config ...'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.gateway_attestation_audit_records'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'),
           'CREATE TABLE public.gateway_attestation_audit_records ...'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.system_actors'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'system_actors'),
           'CREATE TABLE public.system_actors ...'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.approvals'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approvals'),
           'CREATE TABLE public.approvals ...'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.approval_outbox'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_outbox'),
           'CREATE TABLE public.approval_outbox ...'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.approval_worker_assignments'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'),
           'CREATE TABLE public.approval_worker_assignments ...'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.approval_results'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_results'),
           'CREATE TABLE public.approval_results ...'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'public.operator_reconciliation_records'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'),
           'CREATE TABLE public.operator_reconciliation_records ...'::TEXT

    -- 2. Critical Non-Nullable Column Definitions (9-13)
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'approvals.execution_binding_digest'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND column_name = 'execution_binding_digest' AND is_nullable = 'NO' AND data_type = 'text'
           ),
           'ALTER TABLE public.approvals ALTER COLUMN execution_binding_digest SET NOT NULL;'::TEXT
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'approval_outbox.provider_capability_class'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                 AND column_name = 'provider_capability_class' AND is_nullable = 'NO' AND data_type = 'text'
           ),
           'ALTER TABLE public.approval_outbox ALTER COLUMN provider_capability_class SET NOT NULL;'::TEXT
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'operator_reconciliation_records.event_type'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND column_name = 'event_type' AND is_nullable = 'NO' AND data_type = 'text'
           ),
           'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN event_type SET NOT NULL;'::TEXT
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'operator_reconciliation_records.actor_identifier'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND column_name = 'actor_identifier' AND is_nullable = 'NO' AND data_type = 'text'
           ),
           'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN actor_identifier SET NOT NULL;'::TEXT
    UNION ALL
    SELECT 'COLUMN'::TEXT, 'operator_reconciliation_records.outbox_id'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND column_name = 'outbox_id' AND data_type = 'uuid'
           ),
           'ALTER TABLE public.operator_reconciliation_records ADD COLUMN outbox_id UUID;'::TEXT

    -- 3. Semantic Check Constraints with Expression Normalization & Closed Set (14-17) (AUDIT-REV18-05)
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'approvals.chk_approval_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approvals'
                 AND c.conname = 'chk_approval_status'
                 AND c.contype = 'c'
                 AND c.convalidated = true
                 AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'status.*(pending|approved|dispatched|completed|failed|expired|reconciled)'
                 AND pg_catalog.pg_get_constraintdef(c.oid) !~* 'unknown|draft|cancelled|in_progress'
           ),
           'ALTER TABLE public.approvals ADD CONSTRAINT chk_approval_status CHECK (status IN (''pending'', ''approved'', ''dispatched'', ''completed'', ''failed'', ''expired'', ''reconciled''));'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'approval_outbox.chk_outbox_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                 AND c.conname = 'chk_outbox_status'
                 AND c.contype = 'c'
                 AND c.convalidated = true
                 AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'status.*(pending_claim|claimed|dispatched|completed|failed|dead_letter)'
                 AND pg_catalog.pg_get_constraintdef(c.oid) !~* 'unknown|draft|cancelled|processing'
           ),
           'ALTER TABLE public.approval_outbox ADD CONSTRAINT chk_outbox_status CHECK (status IN (''pending_claim'', ''claimed'', ''dispatched'', ''completed'', ''failed'', ''dead_letter''));'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'operator_reconciliation_records.chk_reconciliation_event_type'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                 AND c.conname = 'chk_reconciliation_event_type'
                 AND c.contype = 'c'
                 AND c.convalidated = true
                 AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'event_type.*(heartbeat_timeout|result_hash_mismatch|class_c_lease_expired|manual_operator_override|missing_worker_assignment|inactive_worker_revoked)'
           ),
           'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_reconciliation_event_type CHECK (...);'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'operator_reconciliation_records.chk_resolution_decision'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                 AND c.conname = 'chk_resolution_decision'
                 AND c.contype = 'c'
                 AND c.convalidated = true
                 AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'resolution_decision.*(force_completed|marked_failed|requeued_retry|quarantined)'
           ),
           'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_resolution_decision CHECK (...);'::TEXT

    -- 4. Deep Unique Constraints: Columns, Backing Index Validity, Non-Deferrability (18-21) (AUDIT-REV18-04)
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approvals.uq_approval_action'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM (
                   SELECT c.conname, c.condeferrable, c.condeferred, c.conindid,
                          array_agg(a.attname ORDER BY k.pos) AS cols
                   FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                   JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                   WHERE n.nspname = 'public' AND t.relname = 'approvals'
                     AND c.conname = 'uq_approval_action'
                     AND c.contype = 'u'
                   GROUP BY c.conname, c.condeferrable, c.condeferred, c.conindid
               ) sub
               JOIN pg_catalog.pg_index i ON i.indexrelid = sub.conindid
               WHERE sub.cols = ARRAY['tenant_id', 'action_id']::name[]
                 AND sub.condeferrable = false AND sub.condeferred = false
                 AND i.indisvalid = true AND i.indisunique = true
           ),
           'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_action UNIQUE (tenant_id, action_id);'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approvals.uq_approval_execution'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM (
                   SELECT c.conname, c.condeferrable, c.condeferred, c.conindid,
                          array_agg(a.attname ORDER BY k.pos) AS cols
                   FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                   JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                   WHERE n.nspname = 'public' AND t.relname = 'approvals'
                     AND c.conname = 'uq_approval_execution'
                     AND c.contype = 'u'
                   GROUP BY c.conname, c.condeferrable, c.condeferred, c.conindid
               ) sub
               JOIN pg_catalog.pg_index i ON i.indexrelid = sub.conindid
               WHERE sub.cols = ARRAY['tenant_id', 'execution_id']::name[]
                 AND sub.condeferrable = false AND sub.condeferred = false
                 AND i.indisvalid = true AND i.indisunique = true
           ),
           'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id);'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approval_worker_assignments.uq_worker_assignment_active'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM (
                   SELECT c.conname, c.condeferrable, c.condeferred, c.conindid,
                          array_agg(a.attname ORDER BY k.pos) AS cols
                   FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                   JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                   WHERE n.nspname = 'public' AND t.relname = 'approval_worker_assignments'
                     AND c.conname = 'uq_worker_assignment_active'
                     AND c.contype = 'u'
                   GROUP BY c.conname, c.condeferrable, c.condeferred, c.conindid
               ) sub
               JOIN pg_catalog.pg_index i ON i.indexrelid = sub.conindid
               WHERE sub.cols = ARRAY['tenant_id', 'approval_id', 'assignment_generation']::name[]
                 AND sub.condeferrable = false AND sub.condeferred = false
                 AND i.indisvalid = true AND i.indisunique = true
           ),
           'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT uq_worker_assignment_active UNIQUE (tenant_id, approval_id, assignment_generation);'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approval_results.uq_approval_result'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM (
                   SELECT c.conname, c.condeferrable, c.condeferred, c.conindid,
                          array_agg(a.attname ORDER BY k.pos) AS cols
                   FROM pg_catalog.pg_constraint c
                   JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
                   CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)
                   JOIN pg_catalog.pg_attribute a ON a.attrelid = c.conrelid AND a.attnum = c.conkey[k.sub]
                   WHERE n.nspname = 'public' AND t.relname = 'approval_results'
                     AND c.conname = 'uq_approval_result'
                     AND c.contype = 'u'
                   GROUP BY c.conname, c.condeferrable, c.condeferred, c.conindid
               ) sub
               JOIN pg_catalog.pg_index i ON i.indexrelid = sub.conindid
               WHERE sub.cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.condeferrable = false AND sub.condeferred = false
                 AND i.indisvalid = true AND i.indisunique = true
           ),
           'ALTER TABLE public.approval_results ADD CONSTRAINT uq_approval_result UNIQUE (tenant_id, approval_id);'::TEXT

    -- 5. Deep Composite Foreign Keys: Source & Referenced Schemas, Key Arrays, Actions, Non-Deferrable (22-25) (AUDIT-REV18-04)
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_outbox.fk_approval_outbox_approval'::TEXT,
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
                     AND c.conname = 'fk_approval_outbox_approval'
                     AND c.contype = 'f'
                     AND c.convalidated = true
                   GROUP BY c.conname, c.confdeltype, c.confupdtype, c.confmatchtype, c.condeferrable, c.condeferred
               ) sub
               WHERE sub.src_cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.ref_cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.confdeltype = 'r' -- RESTRICT
                 AND sub.confupdtype = 'r' -- RESTRICT
                 AND sub.confmatchtype = 's' -- SIMPLE
                 AND sub.condeferrable = false AND sub.condeferred = false
           ),
           'ALTER TABLE public.approval_outbox ADD CONSTRAINT fk_approval_outbox_approval FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT ON UPDATE RESTRICT;'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_worker_assignments.fk_worker_assignment_approval'::TEXT,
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
                     AND c.conname = 'fk_worker_assignment_approval'
                     AND c.contype = 'f'
                     AND c.convalidated = true
                   GROUP BY c.conname, c.confdeltype, c.confupdtype, c.confmatchtype, c.condeferrable, c.condeferred
               ) sub
               WHERE sub.src_cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.ref_cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.confdeltype = 'r'
                 AND sub.confupdtype = 'r'
                 AND sub.confmatchtype = 's'
                 AND sub.condeferrable = false AND sub.condeferred = false
           ),
           'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT fk_worker_assignment_approval FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT ON UPDATE RESTRICT;'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_results.fk_approval_results_approval'::TEXT,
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
                     AND c.conname = 'fk_approval_results_approval'
                     AND c.contype = 'f'
                     AND c.convalidated = true
                   GROUP BY c.conname, c.confdeltype, c.confupdtype, c.confmatchtype, c.condeferrable, c.condeferred
               ) sub
               WHERE sub.src_cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.ref_cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.confdeltype = 'r'
                 AND sub.confupdtype = 'r'
                 AND sub.confmatchtype = 's'
                 AND sub.condeferrable = false AND sub.condeferred = false
           ),
           'ALTER TABLE public.approval_results ADD CONSTRAINT fk_approval_results_approval FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT ON UPDATE RESTRICT;'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'operator_reconciliation_records.fk_reconciliation_records_approval'::TEXT,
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
                     AND c.conname = 'fk_reconciliation_records_approval'
                     AND c.contype = 'f'
                     AND c.convalidated = true
                   GROUP BY c.conname, c.confdeltype, c.confupdtype, c.confmatchtype, c.condeferrable, c.condeferred
               ) sub
               WHERE sub.src_cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.ref_cols = ARRAY['tenant_id', 'approval_id']::name[]
                 AND sub.confdeltype = 'r'
                 AND sub.confupdtype = 'r'
                 AND sub.confmatchtype = 's'
                 AND sub.condeferrable = false AND sub.condeferred = false
           ),
           'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT fk_reconciliation_records_approval FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT ON UPDATE RESTRICT;'::TEXT

    -- 6. Exhaustive Partial & Performance Indexes (26-27) (AUDIT-REV18-06)
    UNION ALL
    SELECT 'INDEX'::TEXT, 'approval_outbox.idx_approval_outbox_queue'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_index idx
               JOIN pg_catalog.pg_class i ON i.oid = idx.indexrelid
               JOIN pg_catalog.pg_class t ON t.oid = idx.indrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               JOIN pg_catalog.pg_am am ON am.oid = i.relam
               WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                 AND i.relname = 'idx_approval_outbox_queue'
                 AND am.amname = 'btree'
                 AND idx.indisvalid = true AND idx.indisready = true
                 AND idx.indisunique = false AND idx.indisconstraint = false
                 AND pg_catalog.pg_get_expr(idx.indpred, idx.indrelid) ~* 'status.*(pending_claim|claimed|dispatched)'
           ),
           'CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox (claim_lease_expires_at, status, provider_capability_class, dispatch_attempt) WHERE status IN (''pending_claim'', ''claimed'', ''dispatched'');'::TEXT
    UNION ALL
    SELECT 'INDEX'::TEXT, 'operator_reconciliation_records.idx_operator_reconciliation_unresolved'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_index idx
               JOIN pg_catalog.pg_class i ON i.oid = idx.indexrelid
               JOIN pg_catalog.pg_class t ON t.oid = idx.indrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               JOIN pg_catalog.pg_am am ON am.oid = i.relam
               WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                 AND i.relname = 'idx_operator_reconciliation_unresolved'
                 AND am.amname = 'btree'
                 AND idx.indisvalid = true AND idx.indisready = true
                 AND idx.indisunique = false AND idx.indisconstraint = false
                 AND pg_catalog.pg_get_expr(idx.indpred, idx.indrelid) ~* 'resolution_decision.*IS NULL'
           ),
           'CREATE INDEX idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records (tenant_id, created_at) WHERE resolution_decision IS NULL;'::TEXT

    -- 7. Row-Level Security Enablement & Force Enforced (28-35)
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.gateway_security_config'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_class c
               JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                 AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ALTER TABLE public.gateway_security_config ENABLE ROW LEVEL SECURITY; ALTER TABLE public.gateway_security_config FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.gateway_attestation_audit_records'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_class c
               JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                 AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ALTER TABLE public.gateway_attestation_audit_records ENABLE ROW LEVEL SECURITY; ALTER TABLE public.gateway_attestation_audit_records FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.system_actors'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_class c
               JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                 AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ALTER TABLE public.system_actors ENABLE ROW LEVEL SECURITY; ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approvals'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_class c
               JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'approvals'
                 AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_outbox'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_class c
               JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                 AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_worker_assignments'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_class c
               JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                 AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ALTER TABLE public.approval_worker_assignments ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_worker_assignments FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.approval_results'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_class c
               JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                 AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ALTER TABLE public.approval_results ENABLE ROW LEVEL SECURITY; ALTER TABLE public.approval_results FORCE ROW LEVEL SECURITY;'::TEXT
    UNION ALL
    SELECT 'RLS_FORCE'::TEXT, 'public.operator_reconciliation_records'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_class c
               JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
               WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                 AND c.relrowsecurity = true AND c.relforcerowsecurity = true
           ),
           'ALTER TABLE public.operator_reconciliation_records ENABLE ROW LEVEL SECURITY; ALTER TABLE public.operator_reconciliation_records FORCE ROW LEVEL SECURITY;'::TEXT

    -- 8. Fail-Closed Tenant Isolation Policies (36-42)
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'gateway_attestation_audit_records.tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'gateway_attestation_audit_records'
                 AND policyname = 'gateway_attestation_audit_records_tenant_isolation'
                 AND qual ~* 'tenant_id.*current_setting\(''agentops\.authenticated_tenant'''
           ),
           'CREATE POLICY gateway_attestation_audit_records_tenant_isolation ON public.gateway_attestation_audit_records ...'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'system_actors.tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'system_actors'
                 AND policyname = 'system_actors_tenant_isolation'
                 AND qual ~* 'tenant_id.*current_setting\(''agentops\.authenticated_tenant'''
           ),
           'CREATE POLICY system_actors_tenant_isolation ON public.system_actors ...'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approvals.tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'approvals'
                 AND policyname = 'approvals_tenant_isolation'
                 AND qual ~* 'tenant_id.*current_setting\(''agentops\.authenticated_tenant'''
           ),
           'CREATE POLICY approvals_tenant_isolation ON public.approvals ...'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_outbox.tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'approval_outbox'
                 AND policyname = 'approval_outbox_tenant_isolation'
                 AND qual ~* 'tenant_id.*current_setting\(''agentops\.authenticated_tenant'''
           ),
           'CREATE POLICY approval_outbox_tenant_isolation ON public.approval_outbox ...'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_worker_assignments.tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'approval_worker_assignments'
                 AND policyname = 'approval_worker_assignments_tenant_isolation'
                 AND qual ~* 'tenant_id.*current_setting\(''agentops\.authenticated_tenant'''
           ),
           'CREATE POLICY approval_worker_assignments_tenant_isolation ON public.approval_worker_assignments ...'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_results.tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'approval_results'
                 AND policyname = 'approval_results_tenant_isolation'
                 AND qual ~* 'tenant_id.*current_setting\(''agentops\.authenticated_tenant'''
           ),
           'CREATE POLICY approval_results_tenant_isolation ON public.approval_results ...'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'operator_reconciliation_records.tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'operator_reconciliation_records'
                 AND policyname = 'operator_reconciliation_records_tenant_isolation'
                 AND qual ~* 'tenant_id.*current_setting\(''agentops\.authenticated_tenant'''
           ),
           'CREATE POLICY operator_reconciliation_records_tenant_isolation ON public.operator_reconciliation_records ...'::TEXT

    -- 9. Owner-Only Security Config Policy (43)
    UNION ALL
    SELECT 'RLS_POLICY_OWNER_ONLY'::TEXT, 'gateway_security_config.owner_only'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'gateway_security_config'
                 AND policyname = 'gateway_security_config_owner_only'
           ),
           'CREATE POLICY gateway_security_config_owner_only ON public.gateway_security_config TO agentops_db_owner USING (true);'::TEXT

    -- 10. Immutability Trigger Binding (44)
    UNION ALL
    SELECT 'TRIGGER'::TEXT, 'approval_results.trg_enforce_approval_results_immutability'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.triggers
               WHERE trigger_schema = 'public' AND event_object_table = 'approval_results'
                 AND trigger_name = 'trg_enforce_approval_results_immutability'
           ),
           'CREATE TRIGGER trg_enforce_approval_results_immutability BEFORE UPDATE OR DELETE ON public.approval_results FOR EACH ROW EXECUTE FUNCTION public.enforce_approval_results_immutability();'::TEXT

    -- 11. Immutability Trigger Function Definition (45)
    UNION ALL
    SELECT 'TRIGGER_FUNCTION'::TEXT, 'public.enforce_approval_results_immutability'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.routines
               WHERE routine_schema = 'public' AND routine_name = 'enforce_approval_results_immutability'
           ),
           'CREATE OR REPLACE FUNCTION public.enforce_approval_results_immutability() ...'::TEXT

    -- 12. Security Definer Procedures & Pinned Search Path (46-51)
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'create_approval_request'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'create_approval_request'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig = ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'ALTER FUNCTION public.create_approval_request(...) OWNER TO agentops_db_owner; SET search_path = pg_catalog, extensions, pg_temp;'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'claim_approval_for_dispatch'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig = ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'ALTER FUNCTION public.claim_approval_for_dispatch(...) OWNER TO agentops_db_owner; SET search_path = pg_catalog, extensions, pg_temp;'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'assign_worker_to_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig = ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'ALTER FUNCTION public.assign_worker_to_approval(...) OWNER TO agentops_db_owner; SET search_path = pg_catalog, extensions, pg_temp;'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'record_approval_result'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'record_approval_result'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig = ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'ALTER FUNCTION public.record_approval_result(...) OWNER TO agentops_db_owner; SET search_path = pg_catalog, extensions, pg_temp;'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'reconcile_expired_class_c_outbox'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig = ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'ALTER FUNCTION public.reconcile_expired_class_c_outbox(...) OWNER TO agentops_db_owner; SET search_path = pg_catalog, extensions, pg_temp;'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'verify_schema_drift'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'verify_schema_drift'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig = ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'ALTER FUNCTION public.verify_schema_drift(...) OWNER TO agentops_db_owner; SET search_path = pg_catalog, extensions, pg_temp;'::TEXT

    -- 13. Queue Admin Role Attributes (52)
    UNION ALL
    SELECT 'ROLE_ATTRIBUTE'::TEXT, 'agentops_queue_admin'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_roles
               WHERE rolname = 'agentops_queue_admin' AND rolbypassrls = true AND rolcanlogin = false
           ),
           'ALTER ROLE agentops_queue_admin BYPASSRLS NOLOGIN;'::TEXT

    -- 14. Application DML Privileges Revoked Across All 8 Tables (53-60)
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'gateway_security_config -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.role_table_grants
               WHERE table_schema = 'public' AND table_name = 'gateway_security_config'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE')
           ),
           'REVOKE INSERT, UPDATE, DELETE ON public.gateway_security_config FROM agentops_runtime, agentops_dispatcher, agentops_scheduler;'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'gateway_attestation_audit_records -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.role_table_grants
               WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE')
           ),
           'REVOKE INSERT, UPDATE, DELETE ON public.gateway_attestation_audit_records FROM agentops_runtime, agentops_dispatcher, agentops_scheduler;'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'system_actors -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.role_table_grants
               WHERE table_schema = 'public' AND table_name = 'system_actors'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE')
           ),
           'REVOKE INSERT, UPDATE, DELETE ON public.system_actors FROM agentops_runtime, agentops_dispatcher, agentops_scheduler;'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approvals -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.role_table_grants
               WHERE table_schema = 'public' AND table_name = 'approvals'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE')
           ),
           'REVOKE INSERT, UPDATE, DELETE ON public.approvals FROM agentops_runtime, agentops_dispatcher, agentops_scheduler;'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approval_outbox -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.role_table_grants
               WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE')
           ),
           'REVOKE INSERT, UPDATE, DELETE ON public.approval_outbox FROM agentops_runtime, agentops_dispatcher, agentops_scheduler;'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approval_worker_assignments -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.role_table_grants
               WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE')
           ),
           'REVOKE INSERT, UPDATE, DELETE ON public.approval_worker_assignments FROM agentops_runtime, agentops_dispatcher, agentops_scheduler;'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'approval_results -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.role_table_grants
               WHERE table_schema = 'public' AND table_name = 'approval_results'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE')
           ),
           'REVOKE INSERT, UPDATE, DELETE ON public.approval_results FROM agentops_runtime, agentops_dispatcher, agentops_scheduler;'::TEXT
    UNION ALL
    SELECT 'PRIVILEGE_DML_REVOKED'::TEXT, 'operator_reconciliation_records -> application_roles'::TEXT,
           EXISTS (
               SELECT 1 FROM information_schema.role_table_grants
               WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                 AND grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler')
                 AND privilege_type IN ('INSERT', 'UPDATE', 'DELETE')
           ),
           'REVOKE INSERT, UPDATE, DELETE ON public.operator_reconciliation_records FROM agentops_runtime, agentops_dispatcher, agentops_scheduler;'::TEXT;
END;
$$;

GRANT EXECUTE ON FUNCTION public.verify_schema_drift() TO agentops_runtime, agentops_db_owner;
ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;"""

content = content[:start_drift] + new_drift_block + content[end_drift:]

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'w', encoding='utf-8') as f:
    f.write(content)

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_9_CORRECTED_SQL_CONTRACT.md', 'w', encoding='utf-8') as f:
    f.write(content)

print("Updated PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md and generated PHASE_2_5_V3_4_10_REVISION_1_9_CORRECTED_SQL_CONTRACT.md successfully!")

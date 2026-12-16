with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update Header to Revision 1.8
content = content.replace(
    "**Document Version:** 1.7 (Remediation Candidate — Pending Independent Static Re-Audit)",
    "**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
content = content.replace(
    "**Status:** REVISION 1.7 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.8 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)
content = content.replace(
    "**Scope:** PostgreSQL 16 Schema, Monotonic L2->L3 Reconcile Protocol, Anti-Starvation Queue Claim, DDL Constraint Alignment",
    "**Scope:** PostgreSQL 16 Schema, Guaranteed Anti-Starvation Queue Protocol, Deep Catalog Verifier, Monotonic Concurrency Matrix"
)

# 2. Replace claim_approval_for_dispatch
start_claim = content.find("CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(")
end_claim = content.find("$$;\n\nGRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch", start_claim) + 3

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
    v_outbox record;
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
    v_claimed BOOLEAN := false;
    v_eval_attempts INTEGER := 0;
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

    -- =========================================================================
    -- DYNAMIC ANTI-STARVATION STREAMING CLAIM PROTOCOL (AUDIT-REV17-01)
    -- Joins public.approvals (Parent) and public.approval_outbox (Queue) directly.
    -- Acquires Level 2 row lock ON APPROVALS at cursor fetch time using SKIP LOCKED.
    -- Bounded by FIFO creation order (a.created_at ASC) to guarantee global cross-tenant fairness.
    -- Eliminates the bounded LIMIT 100 starvation vulnerability while strictly adhering
    -- to universal monotonic lock progression (L2 -> L3 -> L4 -> L5 -> L6).
    -- =========================================================================
    FOR v_candidate IN
        SELECT a.approval_id, a.tenant_id, a.action_id, a.execution_id, a.tool_identifier,
               a.tool_version, a.tool_contract_digest, a.tool_arguments_digest, a.execution_binding_digest,
               o.outbox_id, o.provider_capability_class, o.dispatch_attempt, o.payload_snapshot,
               o.status AS candidate_outbox_status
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
        ORDER BY o.claim_lease_expires_at ASC NULLS FIRST, a.created_at ASC, a.tenant_id ASC, a.approval_id ASC
        FOR UPDATE OF a SKIP LOCKED
    LOOP
        v_eval_attempts := v_eval_attempts + 1;

        -- Level 2 approval lock is ALREADY acquired by the cursor!
        -- Process candidate inside subtransaction savepoint to guarantee that if Level 3 outbox
        -- lock or validation fails, the savepoint rollback immediately releases the Level 2 approval lock.
        BEGIN
            v_tenant_id := v_candidate.tenant_id;
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

            -- =====================================================================
            -- UNIVERSAL LOCK ORDER COMPLIANCE: L2 (Held) -> L3 -> L4 -> L5 (AUDIT-REV17-01)
            -- =====================================================================

            -- Lock Order Level 3: Acquire child Outbox row lock SECOND with NOWAIT
            SELECT * INTO v_outbox
            FROM public.approval_outbox
            WHERE outbox_id = v_candidate.outbox_id
              AND tenant_id = v_tenant_id
              AND (
                  (status = 'pending_claim' AND provider_capability_class IN ('class_a', 'class_b') AND dispatch_attempt < 3)
                  OR
                  (status IN ('claimed', 'dispatched') AND claim_lease_expires_at < v_selection_time AND provider_capability_class IN ('class_a', 'class_b') AND dispatch_attempt < 3)
                  OR
                  (status = 'pending_claim' AND provider_capability_class = 'class_c' AND dispatch_attempt = 0)
              )
            FOR UPDATE NOWAIT;

            IF NOT FOUND THEN
                -- Outbox claimed concurrently by another worker or lease extended;
                -- Roll back savepoint to instantly release the Level 2 approval row lock!
                RAISE EXCEPTION 'CANDIDATE_SKIPPED' USING ERRCODE = '70001';
            END IF;

            -- Lock Order Level 4: Active worker assignment with explicit compound tenant predicate
            SELECT * INTO v_assignment
            FROM public.approval_worker_assignments
            WHERE approval_id = v_outbox.approval_id
              AND tenant_id = v_tenant_id
              AND status = 'active'
            FOR UPDATE;

            IF NOT FOUND THEN
                -- Corruption: approved outbox has no active worker assignment (AUDIT-REV16-06)
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = 'ACTIVE_WORKER_ASSIGNMENT_MISSING',
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id
                  AND tenant_id = v_tenant_id;
                GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

                UPDATE public.approvals
                SET status = 'failed',
                    updated_at = clock_timestamp()
                WHERE approval_id = v_outbox.approval_id
                  AND tenant_id = v_tenant_id;
                GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

                IF v_outbox_update_count != 1 OR v_approval_update_count != 1 THEN
                    RAISE EXCEPTION 'CORRUPTION_TRANSITION_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
                END IF;

                outbox_id := v_outbox.outbox_id;
                tenant_id := v_tenant_id;
                approval_id := v_outbox.approval_id;
                execution_id := v_outbox.execution_id;
                assigned_worker_id := NULL::UUID;
                assignment_generation := 0;
                dispatch_attempt := v_outbox.dispatch_attempt;
                payload_snapshot := v_outbox.payload_snapshot;
                status := 'failed';
                failure_reason := 'ACTIVE_WORKER_ASSIGNMENT_MISSING';
                RETURN NEXT;
                v_claimed := true;
                EXIT;
            END IF;

            -- Lock Order Level 5: Assigned system worker verification (FOR SHARE)
            SELECT * INTO v_worker
            FROM public.system_actors
            WHERE actor_id = v_assignment.worker_actor_id
              AND tenant_id = v_tenant_id
              AND actor_type = 'worker'
              AND status = 'active'
            FOR SHARE;

            IF NOT FOUND THEN
                v_tamper_reason := 'ASSIGNED_WORKER_INACTIVE_OR_INVALID';
            END IF;

            -- Tamper Verification: Payload SHA-256 Digest Re-computation
            IF v_tamper_reason IS NULL THEN
                v_computed_args_digest := encode(digest(convert_to(v_outbox.payload_snapshot->>'arguments', 'UTF8'), 'sha256'), 'hex');
                IF v_computed_args_digest IS DISTINCT FROM v_candidate.tool_arguments_digest THEN
                    v_tamper_reason := 'PAYLOAD_ARGUMENTS_DIGEST_MISMATCH';
                END IF;
            END IF;

            IF v_tamper_reason IS NULL THEN
                v_reconstructed_binding_text := v_candidate.tool_identifier || ':' ||
                                                v_candidate.tool_version || ':' ||
                                                v_candidate.tool_contract_digest || ':' ||
                                                v_computed_args_digest || ':' ||
                                                v_candidate.execution_id::text;
                v_computed_binding_digest := encode(digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'), 'hex');
                IF v_computed_binding_digest IS DISTINCT FROM v_candidate.execution_binding_digest THEN
                    v_tamper_reason := 'EXECUTION_BINDING_DIGEST_MISMATCH';
                END IF;
            END IF;

            IF v_tamper_reason IS NOT NULL THEN
                -- Poison pill / tamper detected
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = v_tamper_reason,
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id
                  AND tenant_id = v_tenant_id;
                GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

                UPDATE public.approval_worker_assignments
                SET status = 'failed',
                    updated_at = clock_timestamp()
                WHERE assignment_id = v_assignment.assignment_id
                  AND tenant_id = v_tenant_id;
                GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

                UPDATE public.approvals
                SET status = 'failed',
                    updated_at = clock_timestamp()
                WHERE approval_id = v_outbox.approval_id
                  AND tenant_id = v_tenant_id;
                GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

                IF v_outbox_update_count != 1 OR v_approval_update_count != 1 OR v_assignment_update_count != 1 THEN
                    RAISE EXCEPTION 'TAMPER_TRANSITION_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
                END IF;

                outbox_id := v_outbox.outbox_id;
                tenant_id := v_tenant_id;
                approval_id := v_outbox.approval_id;
                execution_id := v_outbox.execution_id;
                assigned_worker_id := v_assignment.worker_actor_id;
                assignment_generation := v_assignment.assignment_generation;
                dispatch_attempt := v_outbox.dispatch_attempt;
                payload_snapshot := v_outbox.payload_snapshot;
                status := 'failed';
                failure_reason := v_tamper_reason;
                RETURN NEXT;
                v_claimed := true;
                EXIT;
            END IF;

            -- Successful claim transition
            v_lease_start_time := clock_timestamp();
            v_lease_expiry := v_lease_start_time + (p_lease_duration_seconds || ' seconds')::INTERVAL;

            UPDATE public.approval_outbox
            SET status = 'claimed',
                claimed_by_dispatcher_id = p_dispatcher_instance_id,
                claim_lease_expires_at = v_lease_expiry,
                dispatch_attempt = dispatch_attempt + 1,
                updated_at = v_lease_start_time
            WHERE outbox_id = v_outbox.outbox_id
              AND tenant_id = v_tenant_id;
            GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

            UPDATE public.approvals
            SET status = 'claimed',
                active_lease_expires_at = v_lease_expiry,
                updated_at = v_lease_start_time
            WHERE approval_id = v_outbox.approval_id
              AND tenant_id = v_tenant_id;
            GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

            IF v_outbox_update_count != 1 OR v_approval_update_count != 1 THEN
                RAISE EXCEPTION 'CLAIM_DISPATCH_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
            END IF;

            outbox_id := v_outbox.outbox_id;
            tenant_id := v_tenant_id;
            approval_id := v_outbox.approval_id;
            execution_id := v_outbox.execution_id;
            assigned_worker_id := v_assignment.worker_actor_id;
            assignment_generation := v_assignment.assignment_generation;
            dispatch_attempt := v_outbox.dispatch_attempt + 1;
            payload_snapshot := v_outbox.payload_snapshot;
            status := 'claimed';
            failure_reason := NULL;
            RETURN NEXT;
            v_claimed := true;
            EXIT; -- Claim succeeded, exit loop

        EXCEPTION WHEN SQLSTATE '70001' OR SQLSTATE '55P03' THEN
            -- Candidate skipped; savepoint rollback has released the Level 2 approval lock!
            NULL;
        END;

        -- Safeguard: bound maximum iterations per call to 100 to prevent runaway transactions
        IF v_eval_attempts >= 100 THEN
            EXIT;
        END IF;
    END LOOP;
END;
$$;"""

content = content[:start_claim] + new_claim_func + content[end_claim:]

# 3. Replace verify_schema_drift with Deep Catalog Assertions (AUDIT-REV17-02)
start_drift = content.find("CREATE OR REPLACE FUNCTION public.verify_schema_drift()")
end_drift = content.find("ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;", start_drift) + len("ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;")

new_drift_block = """CREATE OR REPLACE FUNCTION public.verify_schema_drift()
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
                 AND column_name = 'outbox_id' AND is_nullable = 'YES'
           ),
           'Add nullable column outbox_id to public.operator_reconciliation_records'::TEXT

    -- 3. Verify Deep Check Constraints via pg_constraint & pg_get_constraintdef (AUDIT-REV17-02)
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'approvals.chk_approval_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approvals'
                 AND c.conname = 'chk_approval_status' AND c.contype = 'c'
                 AND c.convalidated = true
                 AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'status.*(pending|approved|claimed|executing|completed|failed|rejected|expired|revoked|ambiguous|ambiguous_reconciliation_required|manually_resolved_confirmed|manually_resolved_aborted)'
           ),
           'Add valid check constraint chk_approval_status on public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'approval_outbox.chk_outbox_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                 AND c.conname = 'chk_outbox_status' AND c.contype = 'c'
                 AND c.convalidated = true
                 AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'status.*(pending_claim|claimed|dispatched|completed|failed|cancelled|expired|ambiguous_timeout_hold|ambiguous_requires_manual_reconciliation|manually_resolved_confirmed|manually_resolved_aborted)'
           ),
           'Add valid check constraint chk_outbox_status on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'operator_reconciliation_records.chk_reconciliation_event_type'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                 AND c.conname = 'chk_reconciliation_event_type' AND c.contype = 'c'
                 AND c.convalidated = true
                 AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'event_type.*(operator_resolution|routine_dispatch_claim|automatic_class_c_reconciliation)'
           ),
           'Add valid check constraint chk_reconciliation_event_type on public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'operator_reconciliation_records.chk_resolution_decision'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                 AND c.conname = 'chk_resolution_decision' AND c.contype = 'c'
                 AND c.convalidated = true
                 AND pg_catalog.pg_get_constraintdef(c.oid) ~* 'resolution_decision.*(manually_confirmed|manually_aborted|claimed|reconciled_expired)'
           ),
           'Add valid check constraint chk_resolution_decision on public.operator_reconciliation_records'::TEXT

    -- 4. Verify Deep Unique Constraints (Exact Column Array Composition) (AUDIT-REV17-02)
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approvals.uq_approval_action'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approvals'
                 AND c.conname = 'uq_approval_action' AND c.contype = 'u'
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'action_id']::name[]
           ),
           'Add unique constraint uq_approval_action (tenant_id, action_id) on public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approvals.uq_approval_execution'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approvals'
                 AND c.conname = 'uq_approval_execution' AND c.contype = 'u'
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'execution_id']::name[]
           ),
           'Add unique constraint uq_approval_execution (tenant_id, execution_id) on public.approvals'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approval_outbox.uq_outbox_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                 AND c.conname = 'uq_outbox_approval' AND c.contype = 'u'
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'approval_id']::name[]
           ),
           'Add unique constraint uq_outbox_approval (tenant_id, approval_id) on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approval_results.uq_results_execution'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approval_results'
                 AND c.conname = 'uq_results_execution' AND c.contype = 'u'
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'execution_id']::name[]
           ),
           'Add unique constraint uq_results_execution (tenant_id, execution_id) on public.approval_results'::TEXT

    -- 5. Verify Deep Foreign Keys (Source/Referenced Tables, Columns, & ON DELETE RESTRICT) (AUDIT-REV17-02)
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_worker_assignments.fk_assignments_worker'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_class f ON f.oid = c.confrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approval_worker_assignments'
                 AND f.relname = 'system_actors' AND c.conname = 'fk_assignments_worker'
                 AND c.contype = 'f' AND c.confdeltype = 'r' AND c.convalidated = true
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'worker_actor_id']::name[]
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.confkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = f.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'actor_id']::name[]
           ),
           'Add foreign key fk_assignments_worker referencing system_actors(tenant_id, actor_id) ON DELETE RESTRICT'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_results.fk_results_worker'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_class f ON f.oid = c.confrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approval_results'
                 AND f.relname = 'system_actors' AND c.conname = 'fk_results_worker'
                 AND c.contype = 'f' AND c.confdeltype = 'r' AND c.convalidated = true
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'worker_actor_id']::name[]
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.confkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = f.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'actor_id']::name[]
           ),
           'Add foreign key fk_results_worker referencing system_actors(tenant_id, actor_id) ON DELETE RESTRICT'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_outbox.fk_outbox_composite'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_class f ON f.oid = c.confrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                 AND f.relname = 'approvals' AND c.conname = 'fk_outbox_composite'
                 AND c.contype = 'f' AND c.confdeltype = 'r' AND c.convalidated = true
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'approval_id']::name[]
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.confkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = f.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'approval_id']::name[]
           ),
           'Add foreign key fk_outbox_composite referencing approvals(tenant_id, approval_id) ON DELETE RESTRICT'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'operator_reconciliation_records.fk_reconciliation_composite'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_class f ON f.oid = c.confrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                 AND f.relname = 'approvals' AND c.conname = 'fk_reconciliation_composite'
                 AND c.contype = 'f' AND c.confdeltype = 'r' AND c.convalidated = true
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.conkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = t.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'approval_id']::name[]
                 AND (
                     SELECT array_agg(a.attname ORDER BY k.pos)
                     FROM unnest(c.confkey) WITH ORDINALITY AS k(attnum, pos)
                     JOIN pg_catalog.pg_attribute a ON a.attrelid = f.oid AND a.attnum = k.attnum
                 ) = ARRAY['tenant_id', 'approval_id']::name[]
           ),
           'Add foreign key fk_reconciliation_composite referencing approvals(tenant_id, approval_id) ON DELETE RESTRICT'::TEXT

    -- 6. Verify Critical Partial and Unique Indexes (AUDIT-REV13-05, AUDIT-REV17-02)
    UNION ALL
    SELECT 'INDEX'::TEXT, 'idx_outbox_claim_dispatch'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_indexes
               WHERE schemaname = 'public' AND tablename = 'approval_outbox' AND indexname = 'idx_outbox_claim_dispatch'
           ),
           'Create index idx_outbox_claim_dispatch on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'INDEX'::TEXT, 'idx_outbox_reconcile_class_c'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_indexes
               WHERE schemaname = 'public' AND tablename = 'approval_outbox' AND indexname = 'idx_outbox_reconcile_class_c'
           ),
           'Create index idx_outbox_reconcile_class_c on public.approval_outbox'::TEXT

    -- 7. Verify RLS and FORCE RLS Enabled on ALL 8 Tables (AUDIT-REV13-01, AUDIT-REV13-05)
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

    -- 8. Verify Strict Fail-Closed Tenant Isolation Policies on 7 Tenant-Scoped Tables (AUDIT-REV13-01)
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approvals -> rls_approvals_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'approvals'
                 AND policyname = 'rls_approvals_tenant_isolation'
                 AND qual = '(tenant_id = NULLIF(current_setting(''agentops.authenticated_tenant''::text, true), ''''::text))'
           ),
           'Create strict fail-closed policy rls_approvals_tenant_isolation on public.approvals'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_outbox -> rls_approval_outbox_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'approval_outbox'
                 AND policyname = 'rls_approval_outbox_tenant_isolation'
                 AND qual = '(tenant_id = NULLIF(current_setting(''agentops.authenticated_tenant''::text, true), ''''::text))'
           ),
           'Create strict fail-closed policy rls_approval_outbox_tenant_isolation on public.approval_outbox'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_worker_assignments -> rls_approval_worker_assignments_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'approval_worker_assignments'
                 AND policyname = 'rls_approval_worker_assignments_tenant_isolation'
                 AND qual = '(tenant_id = NULLIF(current_setting(''agentops.authenticated_tenant''::text, true), ''''::text))'
           ),
           'Create strict fail-closed policy rls_approval_worker_assignments_tenant_isolation on public.approval_worker_assignments'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'approval_results -> rls_approval_results_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'approval_results'
                 AND policyname = 'rls_approval_results_tenant_isolation'
                 AND qual = '(tenant_id = NULLIF(current_setting(''agentops.authenticated_tenant''::text, true), ''''::text))'
           ),
           'Create strict fail-closed policy rls_approval_results_tenant_isolation on public.approval_results'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'operator_reconciliation_records -> rls_operator_reconciliation_records_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'operator_reconciliation_records'
                 AND policyname = 'rls_operator_reconciliation_records_tenant_isolation'
                 AND qual = '(tenant_id = NULLIF(current_setting(''agentops.authenticated_tenant''::text, true), ''''::text))'
           ),
           'Create strict fail-closed policy rls_operator_reconciliation_records_tenant_isolation on public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'gateway_attestation_audit_records -> rls_gateway_attestation_audit_records_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'gateway_attestation_audit_records'
                 AND policyname = 'rls_gateway_attestation_audit_records_tenant_isolation'
                 AND qual = '(tenant_id = NULLIF(current_setting(''agentops.authenticated_tenant''::text, true), ''''::text))'
           ),
           'Create strict fail-closed policy rls_gateway_attestation_audit_records_tenant_isolation on public.gateway_attestation_audit_records'::TEXT
    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'system_actors -> rls_actors_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'system_actors'
                 AND policyname = 'rls_actors_tenant_isolation'
                 AND qual = '(tenant_id = NULLIF(current_setting(''agentops.authenticated_tenant''::text, true), ''''::text))'
           ),
           'Create strict fail-closed policy rls_actors_tenant_isolation on public.system_actors'::TEXT

    -- 9. Verify Owner-Only Policy on Global gateway_security_config Table (AUDIT-REV13-01)
    UNION ALL
    SELECT 'RLS_POLICY_OWNER_ONLY'::TEXT, 'gateway_security_config -> rls_security_config_owner_only'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_policies
               WHERE schemaname = 'public' AND tablename = 'gateway_security_config'
                 AND policyname = 'rls_security_config_owner_only'
                 AND qual = '(CURRENT_USER = ''agentops_db_owner''::name)'
           ),
           'Create owner-only policy rls_security_config_owner_only on public.gateway_security_config'::TEXT

    -- 10. Verify Append-Only Trigger on operator_reconciliation_records (AUDIT-REV13-05)
    UNION ALL
    SELECT 'TRIGGER'::TEXT, 'trg_operator_reconciliation_append_only'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.triggers
               WHERE trigger_schema = 'public' AND event_object_table = 'operator_reconciliation_records'
                 AND trigger_name = 'trg_operator_reconciliation_append_only'
           ),
           'Create trigger trg_operator_reconciliation_append_only on public.operator_reconciliation_records'::TEXT
    UNION ALL
    SELECT 'TRIGGER_FUNCTION'::TEXT, 'public.enforce_append_only_reconciliation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM information_schema.routines
               WHERE routine_schema = 'public' AND routine_name = 'enforce_append_only_reconciliation'
           ),
           'Create trigger function public.enforce_append_only_reconciliation()'::TEXT

    -- 11. Verify SECURITY DEFINER & Ownership on Stored Procedures (AUDIT-REV13-02, AUDIT-REV13-05, AUDIT-REV16-01)
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.create_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'Ensure public.create_approval is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.assign_worker_to_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'Ensure public.assign_worker_to_approval is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.ingest_approval_result'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'Ensure public.ingest_approval_result is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.resolve_ambiguous_class_c_approval'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                 AND p.prosecdef = true AND r.rolname = 'agentops_db_owner'
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'Ensure public.resolve_ambiguous_class_c_approval is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.claim_approval_for_dispatch'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                 AND p.prosecdef = true AND r.rolname = 'agentops_queue_admin'
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'Ensure public.claim_approval_for_dispatch is SECURITY DEFINER, owned by agentops_queue_admin, and search_path is pinned'::TEXT
    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.reconcile_expired_class_c_outbox'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_proc p
               JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
               JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
               WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                 AND p.prosecdef = true AND r.rolname = 'agentops_queue_admin'
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']
           ),
           'Ensure public.reconcile_expired_class_c_outbox is SECURITY DEFINER, owned by agentops_queue_admin, and search_path is pinned'::TEXT

    -- 12. Verify Dedicated Queue Administration Role Attributes (AUDIT-REV13-02, AUDIT-REV14-01)
    UNION ALL
    SELECT 'ROLE_ATTRIBUTE'::TEXT, 'agentops_queue_admin'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_roles
               WHERE rolname = 'agentops_queue_admin'
                 AND rolbypassrls = true AND rolcanlogin = false
           ),
           'ALTER ROLE agentops_queue_admin WITH BYPASSRLS NOLOGIN;'::TEXT

    -- 13. Verify Zero Direct DML Privileges for Application Roles on All 8 Tables (AUDIT-REV13-05)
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

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_8_CORRECTED_SQL_CONTRACT.md', 'w', encoding='utf-8') as f:
    f.write(content)

print("Updated PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md and generated PHASE_2_5_V3_4_10_REVISION_1_8_CORRECTED_SQL_CONTRACT.md successfully!")

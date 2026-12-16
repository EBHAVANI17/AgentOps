import re, os

sql_path = r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(sql_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Verify initial hash
import hashlib
h_before = hashlib.sha256(text.encode('utf-8')).hexdigest()
print("Initial SQL Contract SHA-256:", h_before)

# 1. Update create_approval:
# Replace pre-lock check and unique_violation check to use LEFT JOIN and check for outbox_id IS NULL -> 55000, NOT FOUND -> 40001
old_ca_pre = """    -- 10. Idempotency Check with Complete Immutable Request Parameter Verification (REV12-03, AUDIT-REV13-04)
    SELECT a.*, o.outbox_id, o.provider_capability_class, o.payload_snapshot
    INTO v_existing_approval
    FROM public.approvals a
    JOIN public.approval_outbox o ON o.tenant_id = a.tenant_id AND o.approval_id = a.approval_id
    WHERE a.tenant_id = p_caller_tenant_id AND a.execution_id = p_execution_id;

    IF FOUND THEN
        IF v_existing_approval.action_id = p_action_id AND
           v_existing_approval.tool_identifier = p_tool_identifier AND
           v_existing_approval.tool_version = p_tool_version AND
           v_existing_approval.tool_contract_digest = p_tool_contract_digest AND
           v_existing_approval.tool_arguments_digest = p_tool_arguments_digest AND
           v_existing_approval.execution_binding_digest = p_execution_binding_digest AND
           v_existing_approval.provider_capability_class = p_provider_capability_class AND
           v_existing_approval.expires_at = p_expires_at AND
           v_existing_approval.payload_snapshot = p_payload_snapshot THEN

            RETURN QUERY SELECT v_existing_approval.approval_id, v_existing_approval.outbox_id, p_caller_tenant_id, 'DUPLICATE_APPROVAL_IGNORED';
            RETURN;
        ELSE
            RAISE EXCEPTION 'CONFLICTING_APPROVAL_REQUEST: Execution % already exists with differing immutable parameters', p_execution_id
                USING ERRCODE = '23505';
        END IF;
    END IF;"""

new_ca_pre = """    -- 10. Idempotency Check with Complete Immutable Request Parameter Verification (REV12-03, AUDIT-REV13-04, AUDIT-REV15-05)
    SELECT a.*, o.outbox_id, o.provider_capability_class AS outbox_provider_capability_class, o.payload_snapshot AS outbox_payload_snapshot
    INTO v_existing_approval
    FROM public.approvals a
    LEFT JOIN public.approval_outbox o ON o.tenant_id = a.tenant_id AND o.approval_id = a.approval_id
    WHERE a.tenant_id = p_caller_tenant_id AND a.execution_id = p_execution_id;

    IF FOUND THEN
        IF v_existing_approval.outbox_id IS NULL THEN
            RAISE EXCEPTION 'APPROVAL_RELATION_CORRUPTED: Approval % exists for execution % but outbox row is missing',
                v_existing_approval.approval_id, p_execution_id
                USING ERRCODE = '55000';
        END IF;

        IF v_existing_approval.action_id = p_action_id AND
           v_existing_approval.tool_identifier = p_tool_identifier AND
           v_existing_approval.tool_version = p_tool_version AND
           v_existing_approval.tool_contract_digest = p_tool_contract_digest AND
           v_existing_approval.tool_arguments_digest = p_tool_arguments_digest AND
           v_existing_approval.execution_binding_digest = p_execution_binding_digest AND
           v_existing_approval.outbox_provider_capability_class = p_provider_capability_class AND
           v_existing_approval.expires_at = p_expires_at AND
           v_existing_approval.outbox_payload_snapshot = p_payload_snapshot THEN

            RETURN QUERY SELECT v_existing_approval.approval_id, v_existing_approval.outbox_id, p_caller_tenant_id, 'DUPLICATE_APPROVAL_IGNORED';
            RETURN;
        ELSE
            RAISE EXCEPTION 'CONFLICTING_APPROVAL_REQUEST: Execution % already exists with differing immutable parameters', p_execution_id
                USING ERRCODE = '23505';
        END IF;
    END IF;"""

assert old_ca_pre in text, "old_ca_pre not found"
text = text.replace(old_ca_pre, new_ca_pre)

old_ca_exc = """        ELSIF v_diag_constraint = 'uq_approval_execution' THEN
            -- Concurrent duplicate submission: re-query and return idempotent result if immutable parameters match
            SELECT a.*, o.outbox_id, o.provider_capability_class, o.payload_snapshot
            INTO v_existing_approval
            FROM public.approvals a
            JOIN public.approval_outbox o ON o.tenant_id = a.tenant_id AND o.approval_id = a.approval_id
            WHERE a.tenant_id = p_caller_tenant_id AND a.execution_id = p_execution_id;

            IF FOUND AND
               v_existing_approval.action_id = p_action_id AND
               v_existing_approval.tool_identifier = p_tool_identifier AND
               v_existing_approval.tool_version = p_tool_version AND
               v_existing_approval.tool_contract_digest = p_tool_contract_digest AND
               v_existing_approval.tool_arguments_digest = p_tool_arguments_digest AND
               v_existing_approval.execution_binding_digest = p_execution_binding_digest AND
               v_existing_approval.provider_capability_class = p_provider_capability_class AND
               v_existing_approval.expires_at = p_expires_at AND
               v_existing_approval.payload_snapshot = p_payload_snapshot THEN
                RETURN QUERY SELECT v_existing_approval.approval_id, v_existing_approval.outbox_id, p_caller_tenant_id, 'DUPLICATE_APPROVAL_IGNORED';
                RETURN;
            ELSE
                RAISE EXCEPTION 'CONFLICTING_APPROVAL_REQUEST: Execution % already exists with differing immutable parameters', p_execution_id
                    USING ERRCODE = '23505';
            END IF;"""

new_ca_exc = """        ELSIF v_diag_constraint = 'uq_approval_execution' THEN
            -- Concurrent duplicate submission: re-query and return idempotent result if immutable parameters match (AUDIT-REV15-05)
            SELECT a.*, o.outbox_id, o.provider_capability_class AS outbox_provider_capability_class, o.payload_snapshot AS outbox_payload_snapshot
            INTO v_existing_approval
            FROM public.approvals a
            LEFT JOIN public.approval_outbox o ON o.tenant_id = a.tenant_id AND o.approval_id = a.approval_id
            WHERE a.tenant_id = p_caller_tenant_id AND a.execution_id = p_execution_id;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'CONCURRENT_EXECUTION_CONFLICT: Execution % encountered concurrent collision; retry transaction', p_execution_id
                    USING ERRCODE = '40001';
            END IF;

            IF v_existing_approval.outbox_id IS NULL THEN
                RAISE EXCEPTION 'APPROVAL_RELATION_CORRUPTED: Approval % exists for execution % but outbox row is missing',
                    v_existing_approval.approval_id, p_execution_id
                    USING ERRCODE = '55000';
            END IF;

            IF v_existing_approval.action_id = p_action_id AND
               v_existing_approval.tool_identifier = p_tool_identifier AND
               v_existing_approval.tool_version = p_tool_version AND
               v_existing_approval.tool_contract_digest = p_tool_contract_digest AND
               v_existing_approval.tool_arguments_digest = p_tool_arguments_digest AND
               v_existing_approval.execution_binding_digest = p_execution_binding_digest AND
               v_existing_approval.outbox_provider_capability_class = p_provider_capability_class AND
               v_existing_approval.expires_at = p_expires_at AND
               v_existing_approval.outbox_payload_snapshot = p_payload_snapshot THEN
                RETURN QUERY SELECT v_existing_approval.approval_id, v_existing_approval.outbox_id, p_caller_tenant_id, 'DUPLICATE_APPROVAL_IGNORED';
                RETURN;
            ELSE
                RAISE EXCEPTION 'CONFLICTING_APPROVAL_REQUEST: Execution % already exists with differing immutable parameters', p_execution_id
                    USING ERRCODE = '23505';
            END IF;"""

assert old_ca_exc in text, "old_ca_exc not found"
text = text.replace(old_ca_exc, new_ca_exc)
print("Updated create_approval successfully")

# 2. Update assign_worker_to_approval:
old_awa = """    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L1 -> L2 -> L3 -> L4 -> L5 (AUDIT-10-01)
    -- =========================================================================

    -- 8. Lock Order Level 1: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_OUTBOX_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_outbox.status NOT IN ('pending_claim', 'claimed', 'dispatched') THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_ASSIGNABLE_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    END IF;

    -- 9. Lock Order Level 2: Approval row (FOR UPDATE)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_APPROVAL_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_APPROVED_STATE: Current status %', v_approval.status USING ERRCODE = '55000';
    ELSIF v_approval.active_generation IS NULL OR v_approval.active_generation < 0 THEN
        RAISE EXCEPTION 'CORRUPTED_ACTIVE_GENERATION: Invalid generation value' USING ERRCODE = '22023';
    END IF;"""

new_awa = """    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L2 -> L3 -> L4 -> L5 -> L6 (AUDIT-REV15-01)
    -- =========================================================================

    -- 8. Lock Order Level 2: Approval row (FOR UPDATE)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_APPROVAL_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_APPROVED_STATE: Current status %', v_approval.status USING ERRCODE = '55000';
    ELSIF v_approval.active_generation IS NULL OR v_approval.active_generation < 0 THEN
        RAISE EXCEPTION 'CORRUPTED_ACTIVE_GENERATION: Invalid generation value' USING ERRCODE = '22023';
    END IF;

    -- 9. Lock Order Level 3: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_OUTBOX_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_outbox.status NOT IN ('pending_claim', 'claimed', 'dispatched') THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_ASSIGNABLE_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    END IF;"""

assert old_awa in text, "old_awa not found"
text = text.replace(old_awa, new_awa)
print("Updated assign_worker_to_approval successfully")

# 3. Update ingest_approval_result:
old_iar = """    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L1 -> L2 -> L3 -> L4 -> L5 (AUDIT-10-01)
    -- =========================================================================

    -- 8. Lock Order Level 1: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_OUTBOX_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_outbox.status NOT IN ('claimed', 'dispatched') THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_COMPLETABLE_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    ELSIF v_outbox.assignment_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'OUTBOX_GENERATION_MISMATCH: Submitted % does not match active %',
            p_submitted_generation, v_outbox.assignment_generation USING ERRCODE = '55000';
    END IF;

    -- 9. Lock Order Level 2: Approval row (FOR UPDATE)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_APPROVAL_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_COMPLETABLE_STATE: Current status %', v_approval.status USING ERRCODE = '55000';
    ELSIF v_approval.active_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'APPROVAL_GENERATION_MISMATCH: Submitted % does not match active %',
            p_submitted_generation, v_approval.active_generation USING ERRCODE = '55000';
    END IF;"""

new_iar = """    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L2 -> L3 -> L4 -> L5 -> L6 (AUDIT-REV15-01)
    -- =========================================================================

    -- 8. Lock Order Level 2: Approval row (FOR UPDATE)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_APPROVAL_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_COMPLETABLE_STATE: Current status %', v_approval.status USING ERRCODE = '55000';
    ELSIF v_approval.active_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'APPROVAL_GENERATION_MISMATCH: Submitted % does not match active %',
            p_submitted_generation, v_approval.active_generation USING ERRCODE = '55000';
    END IF;

    -- 9. Lock Order Level 3: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_OUTBOX_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_outbox.status NOT IN ('claimed', 'dispatched') THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_COMPLETABLE_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    ELSIF v_outbox.assignment_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'OUTBOX_GENERATION_MISMATCH: Submitted % does not match active %',
            p_submitted_generation, v_outbox.assignment_generation USING ERRCODE = '55000';
    END IF;"""

assert old_iar in text, "old_iar not found"
text = text.replace(old_iar, new_iar)
print("Updated ingest_approval_result successfully")

# 4. Update resolve_ambiguous_class_c_approval:
old_rac = """    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L1 -> L2 -> L3 -> L4 -> L5 (AUDIT-10-01)
    -- =========================================================================

    -- 8. Lock Order Level 1: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.status IS DISTINCT FROM 'ambiguous_requires_manual_reconciliation' THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_AMBIGUOUS_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    END IF;
    v_prior_outbox_status := v_outbox.status;

    -- 9. Lock Order Level 2: Approval row (FOR UPDATE)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.status IS DISTINCT FROM 'ambiguous' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_AMBIGUOUS_STATE: Current status %', v_approval.status USING ERRCODE = '55000';
    END IF;"""

new_rac = """    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L2 -> L3 -> L4 -> L5 -> L6 (AUDIT-REV15-01)
    -- =========================================================================

    -- 8. Lock Order Level 2: Approval row (FOR UPDATE)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.status IS DISTINCT FROM 'ambiguous' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_AMBIGUOUS_STATE: Current status %', v_approval.status USING ERRCODE = '55000';
    END IF;

    -- 9. Lock Order Level 3: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.status IS DISTINCT FROM 'ambiguous_requires_manual_reconciliation' THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_AMBIGUOUS_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    END IF;
    v_prior_outbox_status := v_outbox.status;"""

assert old_rac in text, "old_rac not found"
text = text.replace(old_rac, new_rac)
print("Updated resolve_ambiguous_class_c_approval successfully")

# 5. Update claim_approval_for_dispatch:
start_cad = text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
end_cad = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')

# Let's see the current claim_approval_for_dispatch definition
old_cad = text[start_cad:end_cad]

new_cad = """CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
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
    v_approval record;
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
    -- TWO-STAGE QUEUE CLAIM PROTOCOL (AUDIT-REV15-01)
    -- Stage 1: Non-locking candidate discovery cursor (Snapshot read of candidate identifiers).
    -- Scans across tenants to find candidate work items without holding row locks.
    -- Bounded to 5 candidates to prevent starvation while maintaining low contention.
    -- Strict deterministic ordering: tenant_id ASC, approval_id ASC.
    -- =========================================================================
    FOR v_candidate IN
        SELECT o.outbox_id, o.tenant_id, o.approval_id, o.execution_id
        FROM public.approval_outbox o
        WHERE (
            -- Class A & B: Unclaimed or expired claim leases eligible for retry up to 3 attempts
            (o.status = 'pending_claim' AND o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
            OR
            (o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time AND o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
            OR
            -- Class C: strictly at-most-once initial dispatch (dispatch_attempt = 0); never retried automatically on lease expiry
            (o.status = 'pending_claim' AND o.provider_capability_class = 'class_c' AND o.dispatch_attempt = 0)
        )
        ORDER BY o.tenant_id ASC, o.approval_id ASC
        LIMIT 5
    LOOP
        -- Process candidate inside subtransaction savepoint to guarantee that if outbox locking
        -- or validation fails, the approval row lock is immediately released upon rollback.
        BEGIN
            v_tenant_id := v_candidate.tenant_id;
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

            -- =====================================================================
            -- UNIVERSAL LOCK ORDER COMPLIANCE: L2 -> L3 -> L4 -> L5 (AUDIT-REV15-01)
            -- =====================================================================

            -- Lock Order Level 2: Acquire parent Approval row lock FIRST with SKIP LOCKED
            SELECT * INTO v_approval
            FROM public.approvals
            WHERE approval_id = v_candidate.approval_id
              AND tenant_id = v_tenant_id
              AND status = 'approved'
            FOR UPDATE SKIP LOCKED;

            IF NOT FOUND THEN
                -- Approval is busy under concurrent transaction or not in 'approved' status; skip candidate
                RAISE EXCEPTION 'CANDIDATE_SKIPPED' USING ERRCODE = '70001';
            END IF;

            -- Lock Order Level 3: Acquire child Outbox row lock SECOND with SKIP LOCKED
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
            FOR UPDATE SKIP LOCKED;

            IF NOT FOUND THEN
                -- Outbox claimed concurrently by another dispatcher or no longer eligible;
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
                -- Corruption: approved outbox has no active worker assignment
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = 'ACTIVE_WORKER_ASSIGNMENT_MISSING',
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id
                  AND tenant_id = v_tenant_id;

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
                IF v_computed_args_digest IS DISTINCT FROM v_approval.tool_arguments_digest THEN
                    v_tamper_reason := 'PAYLOAD_ARGUMENTS_DIGEST_MISMATCH';
                END IF;
            END IF;

            IF v_tamper_reason IS NULL THEN
                v_reconstructed_binding_text := v_approval.tool_identifier || ':' ||
                                                v_approval.tool_version || ':' ||
                                                v_approval.tool_contract_digest || ':' ||
                                                v_computed_args_digest || ':' ||
                                                v_approval.execution_id::text;
                v_computed_binding_digest := encode(digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'), 'hex');
                IF v_computed_binding_digest IS DISTINCT FROM v_approval.execution_binding_digest THEN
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

                UPDATE public.approval_worker_assignments
                SET status = 'failed',
                    updated_at = clock_timestamp()
                WHERE assignment_id = v_assignment.assignment_id
                  AND tenant_id = v_tenant_id;

                UPDATE public.approvals
                SET status = 'failed',
                    updated_at = clock_timestamp()
                WHERE approval_id = v_outbox.approval_id
                  AND tenant_id = v_tenant_id;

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

        EXCEPTION WHEN SQLSTATE '70001' THEN
            -- Candidate skipped; savepoint rollback has released the Level 2 approval lock!
            -- Continue loop to next candidate
            NULL;
        END;
    END LOOP;

    RETURN;
END;
$$;

GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) TO agentops_dispatcher;
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_queue_admin;
```

---

## 14. Infrastructure Schema Drift Verifier (AUDIT-10-06, AUDIT-REV13-05, AUDIT-REV14-03, AUDIT-REV15-02, AUDIT-REV15-03)
"""

text = text[:start_cad] + new_cad + text[end_cad:]
print("Updated claim_approval_for_dispatch successfully")

# 6. Update verify_schema_drift:
# Remove phantom record_approval_attestation assertion
# Add system_actors -> rls_actors_tenant_isolation assertion
phantom_block = """    UNION ALL
    SELECT 'PROCEDURE_SECURITY'::TEXT, 'public.record_approval_attestation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace
               WHERE n.nspname = 'public' AND p.proname = 'record_approval_attestation'
                 AND p.prosecdef = true AND p.proowner = 'agentops_db_owner'::regrole
                 AND p.proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']::text[]
           ),
           'Ensure public.record_approval_attestation is SECURITY DEFINER, owned by agentops_db_owner, and search_path is pinned'::TEXT"""

assert phantom_block in text, "phantom_block not found"
text = text.replace(phantom_block, "")
print("Removed phantom record_approval_attestation assertion successfully")

# Now add system_actors policy assertion in Section 8
old_section8_end = """    UNION ALL
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'gateway_attestation_audit_records -> rls_gateway_attestation_audit_records_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.gateway_attestation_audit_records'::regclass
                 AND p.polname = 'rls_gateway_attestation_audit_records_tenant_isolation'
                 AND pg_get_expr(p.polqual, p.polrelid) LIKE '%tenant_id = nullif(current_setting(''agentops.authenticated_tenant'', true), '''')%'
                 AND pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%CURRENT_USER%'
           ),
           'Create strict fail-closed policy rls_gateway_attestation_audit_records_tenant_isolation on public.gateway_attestation_audit_records'::TEXT"""

new_section8_end = """    UNION ALL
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
    SELECT 'RLS_POLICY_FAIL_CLOSED'::TEXT, 'system_actors -> rls_actors_tenant_isolation'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_policy p
               WHERE p.polrelid = 'public.system_actors'::regclass
                 AND p.polname = 'rls_actors_tenant_isolation'
                 AND pg_get_expr(p.polqual, p.polrelid) LIKE '%tenant_id = nullif(current_setting(''agentops.authenticated_tenant'', true), '''')%'
                 AND pg_get_expr(p.polqual, p.polrelid) NOT LIKE '%CURRENT_USER%'
           ),
           'Create strict fail-closed policy rls_actors_tenant_isolation on public.system_actors'::TEXT"""

assert old_section8_end in text, "old_section8_end not found"
text = text.replace(old_section8_end, new_section8_end)
print("Added system_actors policy assertion to verify_schema_drift successfully")

# Save updated contract in docs and artifact
with open(sql_path, 'w', encoding='utf-8') as f:
    f.write(text)

art_sql_path = r'C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(art_sql_path, 'w', encoding='utf-8') as f:
    f.write(text)

h_after = hashlib.sha256(text.encode('utf-8')).hexdigest()
print("Updated SQL Contract SHA-256:", h_after)

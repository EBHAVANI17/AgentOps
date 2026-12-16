import re

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update claim_approval_for_dispatch
old_claim_m = re.search(r'CREATE OR REPLACE FUNCTION public\.claim_approval_for_dispatch\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_claim_m, "claim_approval_for_dispatch not found"

new_claim_body = '''CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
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
    -- PRIVILEGED QUEUE SELECTION UNDER agentops_queue_admin (BYPASSRLS) (AUDIT-REV13-02, AUDIT-REV14-01)
    -- This initial query scans across tenants to find the next eligible pending/expired work item.
    -- Strict deterministic ordering: tenant_id ASC, approval_id ASC.
    -- =========================================================================
    SELECT * INTO v_outbox
    FROM public.approval_outbox
    WHERE (
        -- Class A & B: Unclaimed or expired claim leases eligible for retry up to 3 attempts
        (status = 'pending_claim' AND provider_capability_class IN ('class_a', 'class_b') AND dispatch_attempt < 3)
        OR
        (status IN ('claimed', 'dispatched') AND claim_lease_expires_at < v_selection_time AND provider_capability_class IN ('class_a', 'class_b') AND dispatch_attempt < 3)
        OR
        -- Class C: strictly at-most-once initial dispatch (dispatch_attempt = 0); never retried automatically on lease expiry
        (status = 'pending_claim' AND provider_capability_class = 'class_c' AND dispatch_attempt = 0)
    )
    ORDER BY public.approval_outbox.tenant_id ASC, public.approval_outbox.approval_id ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    -- Capture trusted tenant identity from the selected outbox row
    v_tenant_id := v_outbox.tenant_id;
    PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

    -- =========================================================================
    -- EXPLICIT COMPOUND TENANT PREDICATE ENFORCEMENT (AUDIT-REV14-01)
    -- Under BYPASSRLS, every subsequent SELECT, UPDATE, and INSERT MUST explicitly
    -- bind tenant_id to v_tenant_id. Do NOT rely on GUC or RLS for this role.
    -- =========================================================================

    -- Lock Order Level 2: Approval row with explicit compound tenant predicate
    SELECT * INTO v_approval
    FROM public.approvals
    WHERE approval_id = v_outbox.approval_id
      AND tenant_id = v_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'APPROVAL_RELATION_CORRUPTED',
            updated_at = clock_timestamp()
        WHERE outbox_id = v_outbox.outbox_id
          AND tenant_id = v_tenant_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, v_outbox.assignment_generation, v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot, 'failed'::text, 'APPROVAL_RELATION_CORRUPTED'::text;
        RETURN;
    END IF;

    -- Lock Order Level 3: Active Worker Assignment with explicit compound tenant predicate
    SELECT * INTO v_assignment
    FROM public.approval_worker_assignments
    WHERE approval_id = v_outbox.approval_id
      AND tenant_id = v_tenant_id
      AND execution_id = v_outbox.execution_id
      AND assignment_generation = v_outbox.assignment_generation
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        v_tamper_reason := 'NO_ACTIVE_ASSIGNMENT_FOR_OUTBOX_GENERATION';
    ELSIF v_outbox.assigned_worker_id IS DISTINCT FROM v_assignment.worker_actor_id THEN
        v_tamper_reason := 'ASSIGNED_WORKER_MISMATCH';
    ELSIF v_approval.active_generation IS DISTINCT FROM v_outbox.assignment_generation OR
          v_assignment.assignment_generation IS DISTINCT FROM v_outbox.assignment_generation THEN
        v_tamper_reason := 'GENERATION_INVARIANT_VIOLATION';
    END IF;

    -- Lock Order Level 4: Worker Actor Verification with explicit compound tenant predicate
    IF v_tamper_reason IS NULL THEN
        SELECT * INTO v_worker
        FROM public.system_actors
        WHERE actor_id = v_assignment.worker_actor_id
          AND tenant_id = v_tenant_id
          AND status = 'active'
        FOR SHARE;

        IF NOT FOUND THEN
            v_tamper_reason := 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED';
        ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
            v_tamper_reason := 'WORKER_TOOL_UNAUTHORIZED_AT_DISPATCH';
        END IF;
    END IF;

    -- Lexical & Cryptographic Payload Validation
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.payload_snapshot IS NULL OR jsonb_typeof(v_outbox.payload_snapshot) <> 'object' THEN
            v_tamper_reason := 'MALFORMED_PAYLOAD_SNAPSHOT';
        ELSIF NOT (v_outbox.payload_snapshot ? 'arguments') THEN
            v_tamper_reason := 'MISSING_PAYLOAD_ARGUMENTS';
        ELSE
            v_computed_args_digest := encode(extensions.digest(convert_to((v_outbox.payload_snapshot->>'arguments'), 'UTF8'), 'sha256'), 'hex');
            IF v_computed_args_digest IS DISTINCT FROM v_approval.tool_arguments_digest THEN
                v_tamper_reason := 'ARGUMENTS_DIGEST_MISMATCH';
            END IF;
        END IF;
    END IF;

    -- Dynamic Execution Binding Verification
    IF v_tamper_reason IS NULL THEN
        v_reconstructed_binding_text := 'EXECUTION-V1:' ||
            v_tenant_id || ':' ||
            v_outbox.approval_id::text || ':' ||
            v_outbox.execution_id::text || ':' ||
            v_approval.tool_identifier || ':' ||
            v_approval.tool_version || ':' ||
            v_approval.tool_contract_digest || ':' ||
            v_approval.tool_arguments_digest;

        v_computed_binding_digest := encode(extensions.digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'), 'hex');
        IF v_computed_binding_digest IS DISTINCT FROM v_approval.execution_binding_digest THEN
            v_tamper_reason := 'EXECUTION_BINDING_DIGEST_MISMATCH';
        END IF;
    END IF;

    -- Check Approval Expiration with explicit compound tenant predicate & rowcount check
    IF v_tamper_reason IS NULL AND v_approval.expires_at <= clock_timestamp() THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = clock_timestamp()
        WHERE approval_id = v_approval.approval_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;
        IF v_approval_update_count <> 1 THEN
            RAISE EXCEPTION 'APPROVAL_EXPIRE_UPDATE_FAILED' USING ERRCODE = '55000';
        END IF;

        UPDATE public.approval_outbox
        SET status = 'expired',
            failure_reason = 'APPROVAL_LIFETIME_EXPIRED',
            updated_at = clock_timestamp()
        WHERE outbox_id = v_outbox.outbox_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;
        IF v_outbox_update_count <> 1 THEN
            RAISE EXCEPTION 'OUTBOX_EXPIRE_UPDATE_FAILED' USING ERRCODE = '55000';
        END IF;

        -- Audit entry for expired approval outbox transition (AUDIT-REV14-04)
        INSERT INTO public.operator_reconciliation_records (
            tenant_id, event_type, approval_id, execution_id, outbox_id,
            reconciliation_generation, operator_actor_id, actor_identifier,
            resolution_decision, prior_outbox_status, resulting_terminal_status,
            external_evidence_reference, audit_justification, request_id
        ) VALUES (
            v_tenant_id, 'routine_dispatch_claim', v_outbox.approval_id, v_outbox.execution_id, v_outbox.outbox_id,
            v_outbox.assignment_generation, NULL, p_dispatcher_instance_id,
            'claimed', v_outbox.status, 'expired',
            NULL, 'Approval lifetime expired during dispatch claim', gen_random_uuid()
        );

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, v_outbox.assignment_generation, v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot, 'expired'::text, 'APPROVAL_LIFETIME_EXPIRED'::text;
        RETURN;
    END IF;

    -- Handle Tamper Rejection with explicit compound tenant predicates
    IF v_tamper_reason IS NOT NULL THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'DISPATCH_INTEGRITY_TAMPER_DETECTED: ' || v_tamper_reason,
            updated_at = clock_timestamp()
        WHERE outbox_id = v_outbox.outbox_id
          AND tenant_id = v_tenant_id;
        GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;
        IF v_outbox_update_count <> 1 THEN
            RAISE EXCEPTION 'OUTBOX_FAIL_UPDATE_FAILED' USING ERRCODE = '55000';
        END IF;

        IF v_assignment.assignment_id IS NOT NULL THEN
            UPDATE public.approval_worker_assignments
            SET status = 'failed', updated_at = clock_timestamp()
            WHERE assignment_id = v_assignment.assignment_id
              AND tenant_id = v_tenant_id;
        END IF;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, v_outbox.assignment_generation, v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot, 'failed'::text, v_tamper_reason;
        RETURN;
    END IF;

    -- POST-LOCK LEASE START & CLAIM TRANSITION (NEW-10-03, AUDIT-REV14-01)
    v_lease_start_time := clock_timestamp();
    v_lease_expiry := v_lease_start_time + (p_lease_duration_seconds || ' seconds')::interval;

    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = p_dispatcher_instance_id,
        claim_lease_expires_at = v_lease_expiry,
        dispatch_attempt = v_outbox.dispatch_attempt + 1,
        failure_reason = NULL,
        updated_at = v_lease_start_time
    WHERE outbox_id = v_outbox.outbox_id
      AND tenant_id = v_tenant_id
      AND status = v_outbox.status;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_CLAIM_UPDATE_LOST' USING ERRCODE = '55000';
    END IF;

    UPDATE public.approval_worker_assignments
    SET expires_at = v_lease_expiry,
        updated_at = v_lease_start_time
    WHERE assignment_id = v_assignment.assignment_id
      AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

    IF v_assignment_update_count != 1 THEN
        RAISE EXCEPTION 'ASSIGNMENT_CLAIM_LEASE_UPDATE_LOST' USING ERRCODE = '55000';
    END IF;

    -- Atomic routine dispatch claim audit record (AUDIT-REV14-04)
    INSERT INTO public.operator_reconciliation_records (
        tenant_id, event_type, approval_id, execution_id, outbox_id,
        reconciliation_generation, operator_actor_id, actor_identifier,
        resolution_decision, prior_outbox_status, resulting_terminal_status,
        external_evidence_reference, audit_justification, request_id
    ) VALUES (
        v_tenant_id, 'routine_dispatch_claim', v_outbox.approval_id, v_outbox.execution_id, v_outbox.outbox_id,
        v_outbox.assignment_generation, NULL, p_dispatcher_instance_id,
        'claimed', v_outbox.status, 'claimed',
        NULL, 'Routine outbox claim by dispatcher ' || p_dispatcher_instance_id, gen_random_uuid()
    );

    RETURN QUERY SELECT
        v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
        v_outbox.assigned_worker_id, v_outbox.assignment_generation, (v_outbox.dispatch_attempt + 1),
        v_outbox.payload_snapshot, 'claimed'::text, NULL::text;
END;
$$;'''

text = text[:old_claim_m.start()] + new_claim_body + text[old_claim_m.end():]
print("claim_approval_for_dispatch updated with explicit tenant predicates and routine audit logging.")

# 2. Update reconcile_expired_class_c_outbox
old_reconcile_m = re.search(r'CREATE OR REPLACE FUNCTION public\.reconcile_expired_class_c_outbox\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_reconcile_m, "reconcile_expired_class_c_outbox not found"

new_reconcile_body = '''CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(
    p_batch_size INTEGER DEFAULT 100
)
RETURNS TABLE (
    reconciled_outbox_id UUID,
    approval_id UUID,
    tenant_id TEXT,
    execution_id UUID,
    status TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    r record;
    v_approval record;
    v_assignment record;
    v_outbox_update_count INTEGER;
    v_approval_update_count INTEGER;
    v_assignment_update_count INTEGER;
BEGIN
    -- 1. Caller Authorization Check (AUDIT-10-08)
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' AND SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot reconcile outbox', SESSION_USER USING ERRCODE = '42501';
    END IF;

    -- 2. Parameter Validation
    IF p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 500 THEN
        RAISE EXCEPTION 'INVALID_BATCH_SIZE: Must be between 1 and 500' USING ERRCODE = '22023';
    END IF;

    -- =========================================================================
    -- PRIVILEGED CROSS-TENANT SCAN UNDER agentops_queue_admin (BYPASSRLS) (AUDIT-REV13-02, AUDIT-REV14-01)
    -- Deterministic Multi-Row Sorting: tenant_id ASC, approval_id ASC (AUDIT-10-08)
    -- =========================================================================
    FOR r IN
        SELECT outbox_id, approval_id, public.approval_outbox.tenant_id, public.approval_outbox.execution_id,
               status, assignment_generation, dispatch_attempt
        FROM public.approval_outbox
        WHERE status IN ('claimed', 'dispatched')
          AND provider_capability_class = 'class_c'
          AND claim_lease_expires_at < clock_timestamp()
        ORDER BY public.approval_outbox.tenant_id ASC, public.approval_outbox.approval_id ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        PERFORM set_config('agentops.authenticated_tenant', r.tenant_id, true);

        -- Lock Order Level 2: Approval row with explicit compound tenant predicate
        SELECT * INTO v_approval FROM public.approvals
        WHERE approval_id = r.approval_id AND tenant_id = r.tenant_id
        FOR UPDATE;

        IF NOT FOUND THEN
            -- Approval record corrupted: mark outbox as failed with explicit tenant predicate
            UPDATE public.approval_outbox
            SET status = 'failed',
                failure_reason = 'APPROVAL_RECORD_MISSING_DURING_RECONCILIATION',
                updated_at = clock_timestamp()
            WHERE outbox_id = r.outbox_id
              AND tenant_id = r.tenant_id;
            CONTINUE;
        END IF;

        -- Lock Order Level 3: Active worker assignment with explicit compound tenant predicate
        SELECT * INTO v_assignment FROM public.approval_worker_assignments
        WHERE approval_id = r.approval_id
          AND tenant_id = r.tenant_id
          AND execution_id = r.execution_id
          AND assignment_generation = r.assignment_generation
          AND status = 'active'
        FOR UPDATE;

        -- Atomic state transition: Transition outbox to ambiguous_timeout_hold with explicit tenant predicate
        UPDATE public.approval_outbox
        SET status = 'ambiguous_timeout_hold',
            failure_reason = 'CLASS_C_DISPATCH_TIMEOUT_PENDING_OPERATOR_RECONCILIATION',
            updated_at = clock_timestamp()
        WHERE outbox_id = r.outbox_id
          AND tenant_id = r.tenant_id
          AND status = r.status;
        GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

        -- Transition approval to ambiguous_reconciliation_required with explicit tenant predicate
        UPDATE public.approvals
        SET status = 'ambiguous_reconciliation_required',
            updated_at = clock_timestamp()
        WHERE approval_id = r.approval_id
          AND tenant_id = r.tenant_id;
        GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

        IF v_outbox_update_count != 1 OR v_approval_update_count != 1 THEN
            RAISE EXCEPTION 'RECONCILIATION_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
        END IF;

        -- Fencing: mark worker assignment as lease_expired with explicit tenant predicate
        IF v_assignment.assignment_id IS NOT NULL THEN
            UPDATE public.approval_worker_assignments
            SET status = 'lease_expired',
                updated_at = clock_timestamp()
            WHERE assignment_id = v_assignment.assignment_id
              AND tenant_id = r.tenant_id;
            GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

            IF v_assignment_update_count != 1 THEN
                RAISE EXCEPTION 'ASSIGNMENT_FENCE_UPDATE_FAILED' USING ERRCODE = '55000';
            END IF;
        END IF;

        -- Audit record for automatic class C expiration reconciliation (AUDIT-REV14-04)
        INSERT INTO public.operator_reconciliation_records (
            tenant_id, event_type, approval_id, execution_id, outbox_id,
            reconciliation_generation, operator_actor_id, actor_identifier,
            resolution_decision, prior_outbox_status, resulting_terminal_status,
            external_evidence_reference, audit_justification, request_id
        ) VALUES (
            r.tenant_id, 'automatic_class_c_reconciliation', r.approval_id, r.execution_id, r.outbox_id,
            r.assignment_generation, NULL, 'system:queue_admin',
            'reconciled_expired', r.status, 'ambiguous_timeout_hold',
            NULL, 'Automatic Class C outbox expiration reconciliation', gen_random_uuid()
        );

        reconciled_outbox_id := r.outbox_id;
        approval_id := r.approval_id;
        tenant_id := r.tenant_id;
        execution_id := r.execution_id;
        status := 'ambiguous_timeout_hold';
        RETURN NEXT;
    END LOOP;
END;
$$;'''

text = text[:old_reconcile_m.start()] + new_reconcile_body + text[old_reconcile_m.end():]
print("reconcile_expired_class_c_outbox updated with explicit tenant predicates and routine audit logging.")

# 3. Update resolve_ambiguous_class_c_approval insert to match new operator_reconciliation_records schema
old_resolve_insert = """    -- 12. Insert Operator Reconciliation Record (NEW-10-06)
    INSERT INTO public.operator_reconciliation_records (
        tenant_id, approval_id, execution_id, reconciliation_generation,
        operator_actor_id, resolution_decision, prior_outbox_status,
        resulting_terminal_status, external_evidence_reference,
        audit_justification, request_id
    ) VALUES (
        p_caller_tenant_id, p_approval_id, v_approval.execution_id, v_approval.active_generation,
        p_operator_actor_id, p_resolution, v_outbox.status,
        v_terminal_approval_status, p_external_evidence_ref,
        p_audit_justification, p_request_id
    );"""

new_resolve_insert = """    -- 12. Insert Operator Reconciliation Record (NEW-10-06, AUDIT-REV14-04)
    INSERT INTO public.operator_reconciliation_records (
        tenant_id, event_type, approval_id, execution_id, outbox_id,
        reconciliation_generation, operator_actor_id, actor_identifier,
        resolution_decision, prior_outbox_status, resulting_terminal_status,
        external_evidence_reference, audit_justification, request_id
    ) VALUES (
        p_caller_tenant_id, 'operator_resolution', p_approval_id, v_approval.execution_id, v_outbox.outbox_id,
        v_approval.active_generation, p_operator_actor_id, 'operator:' || p_operator_actor_id::text,
        p_resolution, v_outbox.status, v_terminal_approval_status,
        p_external_evidence_ref, p_audit_justification, p_request_id
    );"""

assert old_resolve_insert in text, "resolve_ambiguous_class_c_approval insert not found"
text = text.replace(old_resolve_insert, new_resolve_insert)
print("resolve_ambiguous_class_c_approval insert updated.")

with open(contract_path, "w", encoding="utf-8") as f:
    f.write(text)

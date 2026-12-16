import os, re, shutil
import sys
sys.path.append(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch')
from generate_90_assertions import build_90_assertions

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Update Section 6: Outbox policy separation
sec6_old_start = text.find('DROP POLICY IF EXISTS rls_approval_outbox_tenant_isolation ON public.approval_outbox;')
sec6_old_end = text.find('DROP POLICY IF EXISTS rls_approval_assignments_tenant_isolation', sec6_old_start)

sec6_new = """-- Policy 1: Dedicated cross-tenant candidate discovery strictly for SELECT, scoped to agentops_queue_admin (AUDIT3-01)
DROP POLICY IF EXISTS rls_approval_outbox_queue_read ON public.approval_outbox;
CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox
AS PERMISSIVE FOR SELECT TO agentops_queue_admin
USING (true);

-- Policy 2: Universal fail-closed tenant isolation for all commands (SELECT, INSERT, UPDATE, DELETE) across all roles (AUDIT3-01)
DROP POLICY IF EXISTS rls_approval_outbox_tenant_isolation ON public.approval_outbox;
DROP POLICY IF EXISTS rls_outbox_tenant_isolation ON public.approval_outbox;
CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

"""

assert sec6_old_start != -1 and sec6_old_end != -1, "Failed to find old outbox policy section!"
text = text[:sec6_old_start] + sec6_new + text[sec6_old_end:]
print("Updated Section 6 outbox policies.")

# 2. Update claim_approval_for_dispatch with complete GUC lifecycle
claim_start = text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
claim_end = text.find('$$;', claim_start + 200) + 3
claim_post_end = text.find('```', claim_end)

new_claim_sql = """CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
    p_dispatcher_instance_id TEXT,
    p_lease_duration_seconds INTEGER DEFAULT 30,
    p_worker_capability TEXT DEFAULT NULL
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
    v_tenant_id TEXT;
    v_prior_tenant TEXT := current_setting('agentops.authenticated_tenant', true);
    v_excluded_outbox_ids UUID[] := '{}';
    v_candidate_found BOOLEAN := FALSE;
    v_candidate_attempt_count INTEGER := 0;
    v_max_candidate_attempts CONSTANT INTEGER := 10;
    v_computed_args_digest TEXT;
    v_reconstructed_binding_text TEXT;
    v_computed_binding_digest TEXT;
    v_tamper_reason TEXT;
    v_lease_start_time TIMESTAMPTZ;
    v_lease_expiry TIMESTAMPTZ;
    v_outbox_update_count INTEGER;
    v_assignment_update_count INTEGER;
    v_approval_update_count INTEGER;
BEGIN
    -- 1. Authorization check: caller must be agentops_dispatcher (NEW-10-04, AUDIT-REV13-03)
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Input validation
    IF p_dispatcher_instance_id IS NULL OR length(trim(p_dispatcher_instance_id)) = 0 THEN
        RAISE EXCEPTION 'INVALID_DISPATCHER_INSTANCE_ID' USING ERRCODE = '22023';
    END IF;

    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Must be between 10 and 300 seconds' USING ERRCODE = '22023';
    END IF;

    IF p_worker_capability IS NOT NULL AND p_worker_capability NOT IN ('class_a', 'class_b', 'class_c') THEN
        RAISE EXCEPTION 'INVALID_WORKER_CAPABILITY: Must be class_a, class_b, class_c, or NULL'
            USING ERRCODE = '22023';
    END IF;

    -- =========================================================================
    -- TWO-STAGE QUEUE CLAIM PROTOCOL WITH PL/pgSQL SUBTRANSACTION (AUDIT-REV18-01, FINDING-01)
    -- =========================================================================
    LOOP
        v_candidate_attempt_count := v_candidate_attempt_count + 1;
        IF v_candidate_attempt_count > v_max_candidate_attempts THEN
            -- Attempt budget exhausted; restore prior GUC and return empty cleanly (0 locks retained)
            IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                PERFORM set_config('agentops.authenticated_tenant', '', true);
            ELSE
                PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
            END IF;
            RETURN;
        END IF;

        BEGIN
            -- Step 3.1: Candidate Selection with SKIP LOCKED (Level 3 Outbox)
            -- Evaluates under rls_approval_outbox_queue_read (SELECT only, scoped to agentops_queue_admin)
            SELECT * INTO v_outbox
            FROM public.approval_outbox o
            WHERE o.status = 'pending_claim'
              AND (p_worker_capability IS NULL OR o.provider_capability_class = p_worker_capability)
              AND (
                  (o.provider_capability_class = 'class_c' AND o.dispatch_attempt = 0)
                  OR
                  (o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
              )
              AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))
            ORDER BY
                CASE
                    WHEN o.provider_capability_class = 'class_c' AND o.created_at < (v_selection_time - INTERVAL '120 seconds') THEN 1
                    WHEN o.provider_capability_class = 'class_c' THEN 2
                    WHEN o.provider_capability_class IN ('class_a', 'class_b') AND o.created_at < (v_selection_time - INTERVAL '120 seconds') THEN 3
                    ELSE 4
                END ASC,
                COALESCE(o.claim_lease_expires_at, o.created_at) ASC,
                o.created_at ASC,
                o.tenant_id ASC,
                o.approval_id ASC
            LIMIT 1
            FOR UPDATE SKIP LOCKED;

            -- If no eligible candidate found, restore prior GUC and return empty cleanly (0 locks held)
            IF NOT FOUND THEN
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            v_tenant_id := v_outbox.tenant_id;
            -- Step 3.1b: Bind transaction-local tenant context for downstream queries (AUDIT-REV110-02)
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

            -- Step 3.2: Non-Blocking Parent Approval Lock (Level 2 with NOWAIT)
            SELECT * INTO v_approval
            FROM public.approvals
            WHERE approval_id = v_outbox.approval_id
              AND tenant_id = v_tenant_id
            FOR UPDATE NOWAIT;

            -- Step 3.3: Verify Parent Approval Relational Eligibility
            IF NOT FOUND THEN
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = 'PARENT_APPROVAL_NOT_FOUND',
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id
                  AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
                    NULL::UUID, NULL::INTEGER, v_outbox.dispatch_attempt, v_outbox.payload_snapshot,
                    'failed'::TEXT, 'PARENT_APPROVAL_NOT_FOUND'::TEXT;
                
                -- Restore prior GUC before exit (AUDIT3-02)
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = 'PARENT_APPROVAL_NOT_APPROVED: Status is ' || v_approval.status,
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id
                  AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
                    NULL::UUID, NULL::INTEGER, v_outbox.dispatch_attempt, v_outbox.payload_snapshot,
                    'failed'::TEXT, ('PARENT_APPROVAL_NOT_APPROVED: Status is ' || v_approval.status)::TEXT;
                
                -- Restore prior GUC before exit (AUDIT3-02)
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            -- Step 3.4: Non-Blocking Worker Assignment Lock (Level 4 with NOWAIT) (FINDING-02)
            SELECT * INTO v_assignment
            FROM public.approval_worker_assignments
            WHERE approval_id = v_outbox.approval_id
              AND tenant_id = v_tenant_id
              AND status = 'active'
            ORDER BY assignment_generation DESC
            FOR UPDATE NOWAIT LIMIT 1;

            IF NOT FOUND THEN
                UPDATE public.approval_outbox
                SET status = 'failed', failure_reason = 'NO_ACTIVE_WORKER_ASSIGNMENT', updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;

                UPDATE public.approvals
                SET status = 'failed', rejection_reason = 'NO_ACTIVE_WORKER_ASSIGNMENT', updated_at = clock_timestamp()
                WHERE approval_id = v_outbox.approval_id AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
                    NULL::UUID, NULL::INTEGER, v_outbox.dispatch_attempt, v_outbox.payload_snapshot,
                    'failed'::TEXT, 'NO_ACTIVE_WORKER_ASSIGNMENT'::TEXT;
                
                -- Restore prior GUC before exit (AUDIT3-02)
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            -- Step 3.5: Non-Blocking System Worker Verification (Level 5 FOR SHARE NOWAIT) (FINDING-02)
            SELECT * INTO v_worker
            FROM public.system_actors
            WHERE actor_id = v_assignment.assigned_worker_id
              AND tenant_id = v_tenant_id
              AND actor_type = 'worker'
              AND status = 'active'
            FOR SHARE NOWAIT;

            IF NOT FOUND THEN
                UPDATE public.approval_outbox
                SET status = 'failed', failure_reason = 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED', updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;

                UPDATE public.approvals
                SET status = 'failed', rejection_reason = 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED', updated_at = clock_timestamp()
                WHERE approval_id = v_outbox.approval_id AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
                    v_assignment.assigned_worker_id, v_assignment.assignment_generation, v_outbox.dispatch_attempt,
                    v_outbox.payload_snapshot, 'failed'::TEXT, 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED'::TEXT;
                
                -- Restore prior GUC before exit (AUDIT3-02)
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            -- All entity row locks (Outbox, Approvals, Assignments, Worker) successfully acquired!
            v_candidate_found := TRUE;
            EXIT; -- Break evaluation loop to execute cryptographic validation and claim mutations

        EXCEPTION
            WHEN lock_not_available THEN -- SQLSTATE 55P03 (Narrowed specifically to lock contention)
                -- Contention encountered during non-blocking lock acquisition.
                -- Subtransaction aborts automatically, RELEASING OUTBOX LOCK on v_outbox.outbox_id!
                -- In-memory variable assignment survives rollback (PostgreSQL 16 Chapter 43.6.8.1).
                v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_outbox.outbox_id);
                -- Loop advances immediately to evaluate next eligible candidate
        END;
    END LOOP;

    -- If no candidate was claimed without contention, exit cleanly (0 locks held)
    IF NOT v_candidate_found THEN
        IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
            PERFORM set_config('agentops.authenticated_tenant', '', true);
        ELSE
            PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
        END IF;
        RETURN;
    END IF;

    -- Step 6: Cryptographic Payload Integrity Verification (NEW-10-02)
    v_computed_args_digest := encode(digest(convert_to(v_outbox.payload_snapshot->>'tool_arguments', 'UTF8'), 'sha256'), 'hex');
    IF v_computed_args_digest IS DISTINCT FROM v_approval.tool_arguments_digest THEN
        v_tamper_reason := 'PAYLOAD_ARGUMENTS_DIGEST_MISMATCH';
    END IF;

    v_reconstructed_binding_text := v_approval.tool_contract_digest || ':' ||
                                    v_approval.tool_arguments_digest || ':' ||
                                    v_assignment.execution_binding_digest || ':' ||
                                    v_assignment.assignment_generation::text;
    v_computed_binding_digest := encode(digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'), 'hex');

    IF v_computed_binding_digest IS DISTINCT FROM v_approval.execution_binding_digest THEN
        v_tamper_reason := 'EXECUTION_BINDING_DIGEST_MISMATCH';
    END IF;

    IF v_tamper_reason IS NOT NULL THEN
        UPDATE public.approval_outbox
        SET status = 'failed', failure_reason = 'CRYPTOGRAPHIC_TAMPER_DETECTED: ' || v_tamper_reason, updated_at = clock_timestamp()
        WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;

        UPDATE public.approvals
        SET status = 'failed', rejection_reason = 'CRYPTOGRAPHIC_TAMPER_DETECTED: ' || v_tamper_reason, updated_at = clock_timestamp()
        WHERE approval_id = v_outbox.approval_id AND tenant_id = v_tenant_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_assignment.assigned_worker_id, v_assignment.assignment_generation, v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot, 'failed'::TEXT, ('CRYPTOGRAPHIC_TAMPER_DETECTED: ' || v_tamper_reason)::TEXT;
        
        -- Restore prior GUC before exit (AUDIT3-02)
        IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
            PERFORM set_config('agentops.authenticated_tenant', '', true);
        ELSE
            PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
        END IF;
        RETURN;
    END IF;

    -- Step 7: Atomic Lease State Transitions
    v_lease_start_time := clock_timestamp();
    v_lease_expiry := v_lease_start_time + (p_lease_duration_seconds || ' seconds')::INTERVAL;

    UPDATE public.approval_outbox
    SET status = 'claimed',
        claim_lease_expires_at = v_lease_expiry,
        dispatch_attempt = dispatch_attempt + 1,
        last_dispatched_at = v_lease_start_time,
        updated_at = v_lease_start_time
    WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    UPDATE public.approval_worker_assignments
    SET claim_expires_at = v_lease_expiry,
        last_heartbeat_at = v_lease_start_time,
        updated_at = v_lease_start_time
    WHERE assignment_id = v_assignment.assignment_id AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

    UPDATE public.approvals
    SET status = 'claimed', updated_at = v_lease_start_time
    WHERE approval_id = v_outbox.approval_id AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 OR v_assignment_update_count != 1 OR v_approval_update_count != 1 THEN
        -- Restore prior GUC before raising exception
        IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
            PERFORM set_config('agentops.authenticated_tenant', '', true);
        ELSE
            PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
        END IF;
        RAISE EXCEPTION 'ATOMIC_STATE_TRANSITION_FAILED: outbox=%, assignment=%, approval=%',
            v_outbox_update_count, v_assignment_update_count, v_approval_update_count
            USING ERRCODE = 'P0001';
    END IF;

    -- Return successfully claimed dispatch record reporting post-increment dispatch_attempt
    RETURN QUERY SELECT
        v_outbox.outbox_id, v_tenant_id, v_outbox.approval_id, v_outbox.execution_id,
        v_assignment.assigned_worker_id, v_assignment.assignment_generation, v_outbox.dispatch_attempt + 1,
        v_outbox.payload_snapshot, 'claimed'::TEXT, NULL::TEXT;

    -- Cleanly restore prior GUC context upon successful completion (AUDIT3-02)
    IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
        PERFORM set_config('agentops.authenticated_tenant', '', true);
    ELSE
        PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
    END IF;
END;
$$;

-- Explicit Privilege Revocation & Grants (AUDIT3-06)
REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) TO agentops_dispatcher;
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;"""

text = text[:claim_start] + new_claim_sql + text[claim_post_end:]
print("Updated claim_approval_for_dispatch with full GUC restoration and explicit revoke.")

# 3. Update reconcile_expired_class_c_outbox with GUC restoration and explicit revoke (AUDIT3-02, AUDIT3-06)
rec_start = text.find('CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(')
rec_end = text.find('$$;', rec_start + 100) + 3
rec_post_end = text.find('```', rec_end)

new_rec_sql = """CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(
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
    v_outbox record;
    v_assignment record;
    v_outbox_update_count INTEGER;
    v_approval_update_count INTEGER;
    v_assignment_update_count INTEGER;
    v_prior_tenant TEXT := current_setting('agentops.authenticated_tenant', true);
BEGIN
    -- 1. Authorization check: must be invoked by agentops_scheduler (AUDIT-REV16-01, AUDIT3-03)
    IF SESSION_USER IS DISTINCT FROM 'agentops_scheduler' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to reconcile class C outbox', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Input validation
    IF p_batch_size IS NULL OR p_batch_size <= 0 OR p_batch_size > 1000 THEN
        RAISE EXCEPTION 'INVALID_BATCH_SIZE: Batch size must be between 1 and 1000' USING ERRCODE = '22023';
    END IF;

    -- =========================================================================
    -- TWO-STAGE QUEUE RECONCILIATION PROTOCOL (AUDIT-REV16-01)
    -- Stage 1: Non-locking candidate discovery cursor (Snapshot read of candidate identifiers).
    -- Scans expired Class C outbox items across tenants without holding row locks.
    -- Strict deterministic ordering: tenant_id ASC, approval_id ASC.
    -- =========================================================================
    FOR r IN
        SELECT o.outbox_id, o.tenant_id, o.approval_id, o.execution_id, o.assignment_generation, o.status
        FROM public.approval_outbox o
        WHERE o.provider_capability_class = 'class_c'
          AND o.status IN ('claimed', 'dispatched')
          AND o.claim_lease_expires_at < clock_timestamp()
        ORDER BY o.tenant_id ASC, o.approval_id ASC
        LIMIT p_batch_size
    LOOP
        -- Process candidate inside subtransaction savepoint to guarantee that if lock
        -- acquisition or validation fails, all acquired locks are immediately released upon rollback.
        BEGIN
            -- Establish candidate tenant GUC for transaction context
            PERFORM set_config('agentops.authenticated_tenant', r.tenant_id, true);

            -- =====================================================================
            -- UNIVERSAL LOCK ORDER COMPLIANCE: L2 -> L3 -> L4 (AUDIT-REV16-01)
            -- =====================================================================

            -- Lock Order Level 2: Acquire parent Approval row lock FIRST with SKIP LOCKED
            SELECT * INTO v_approval
            FROM public.approvals
            WHERE approval_id = r.approval_id
              AND tenant_id = r.tenant_id
            FOR UPDATE SKIP LOCKED;

            IF NOT FOUND THEN
                -- Approval is busy or locked concurrently; skip to avoid blocking
                RAISE EXCEPTION 'CANDIDATE_SKIPPED' USING ERRCODE = '70001';
            END IF;

            -- Lock Order Level 3: Acquire child Outbox row lock SECOND with SKIP LOCKED
            SELECT * INTO v_outbox
            FROM public.approval_outbox
            WHERE outbox_id = r.outbox_id
              AND tenant_id = r.tenant_id
              AND provider_capability_class = 'class_c'
              AND status IN ('claimed', 'dispatched')
              AND claim_lease_expires_at < clock_timestamp()
            FOR UPDATE SKIP LOCKED;

            IF NOT FOUND THEN
                -- Outbox claimed concurrently by another worker or lease extended;
                -- Roll back savepoint to instantly release the Level 2 approval row lock!
                RAISE EXCEPTION 'CANDIDATE_SKIPPED' USING ERRCODE = '70001';
            END IF;

            -- Lock Order Level 4: Active worker assignment with status = 'active' (AUDIT-REV16-01)
            SELECT * INTO v_assignment
            FROM public.approval_worker_assignments
            WHERE approval_id = r.approval_id
              AND tenant_id = r.tenant_id
              AND status = 'active'
            FOR UPDATE;

            -- Atomic state transition: Transition outbox to ambiguous_timeout_hold with explicit tenant predicate
            UPDATE public.approval_outbox
            SET status = 'ambiguous_timeout_hold',
                failure_reason = 'CLASS_C_DISPATCH_TIMEOUT_PENDING_OPERATOR_RECONCILIATION',
                updated_at = clock_timestamp()
            WHERE outbox_id = r.outbox_id
              AND tenant_id = r.tenant_id
              AND status = v_outbox.status;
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

            -- Fencing: mark worker assignment as expired with explicit tenant predicate
            IF v_assignment.assignment_id IS NOT NULL THEN
                UPDATE public.approval_worker_assignments
                SET status = 'expired',
                    updated_at = clock_timestamp()
                WHERE assignment_id = v_assignment.assignment_id
                  AND tenant_id = r.tenant_id;
                GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

                IF v_assignment_update_count != 1 THEN
                    RAISE EXCEPTION 'ASSIGNMENT_FENCE_UPDATE_FAILED' USING ERRCODE = '55000';
                END IF;
            END IF;

            -- Audit record for automatic class C expiration reconciliation (Level 6 append)
            INSERT INTO public.operator_reconciliation_records (
                reconciliation_id, tenant_id, event_type, approval_id, execution_id, outbox_id,
                reconciliation_generation, operator_actor_id, actor_identifier,
                resolution_decision, prior_outbox_status, resulting_terminal_status,
                external_evidence_reference, audit_justification, request_id, resolved_at, created_at
            ) VALUES (
                gen_random_uuid(), r.tenant_id, 'automatic_class_c_reconciliation', r.approval_id, r.execution_id, r.outbox_id,
                r.assignment_generation, NULL, 'system:queue_admin',
                'reconciled_expired', v_outbox.status, 'ambiguous_timeout_hold',
                NULL, 'Automatic Class C outbox expiration reconciliation', gen_random_uuid(), clock_timestamp(), clock_timestamp()
            );

            reconciled_outbox_id := r.outbox_id;
            approval_id := r.approval_id;
            tenant_id := r.tenant_id;
            execution_id := r.execution_id;
            status := 'ambiguous_timeout_hold';
            RETURN NEXT;

        EXCEPTION WHEN SQLSTATE '70001' THEN
            -- Candidate skipped; subtransaction rollback has released the Level 2 approval lock!
            NULL;
        END;
    END LOOP;

    -- Cleanly restore prior GUC context upon completion of reconciliation loop (AUDIT3-02)
    IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
        PERFORM set_config('agentops.authenticated_tenant', '', true);
    ELSE
        PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
    END IF;
END;
$$;

-- Explicit Privilege Revocation & Grants (AUDIT3-06)
REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler;
ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_queue_admin;"""

text = text[:rec_start] + new_rec_sql + text[rec_post_end:]
print("Updated reconcile_expired_class_c_outbox with full GUC restoration and explicit revoke.")

# 4. Add explicit REVOKE ALL FROM PUBLIC to Routines 1, 2, 3, 4 (AUDIT3-06)
routines_to_revoke = [
    ('create_approval', 'public.create_approval(TEXT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, JSONB, TIMESTAMPTZ, UUID, TIMESTAMPTZ, TEXT, TEXT)'),
    ('assign_worker_to_approval', 'public.assign_worker_to_approval(TEXT, UUID, UUID, UUID, UUID, UUID, TIMESTAMPTZ, TEXT, INTEGER, TEXT)'),
    ('ingest_approval_result', 'public.ingest_approval_result(TEXT, UUID, UUID, UUID, INTEGER, TEXT, TEXT, TEXT, INTEGER, UUID, TIMESTAMPTZ, TEXT, TEXT)'),
    ('resolve_ambiguous_class_c_approval', 'public.resolve_ambiguous_class_c_approval(TEXT, UUID, UUID, TEXT, UUID, TEXT, TEXT, UUID, TIMESTAMPTZ, TEXT, TEXT)')
]

for rname, sig in routines_to_revoke:
    old_grant_line = f"GRANT EXECUTE ON FUNCTION {sig}"
    new_revoke_and_grant = f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC;\n{old_grant_line}"
    if old_grant_line in text and f"REVOKE ALL ON FUNCTION {sig} FROM PUBLIC;" not in text:
        text = text.replace(old_grant_line, new_revoke_and_grant)
        print(f"Added explicit REVOKE ALL FROM PUBLIC for {rname}.")

# 5. Replace Section 14 verify_schema_drift() with 90-assertion hardened suite (AUDIT3-04, AUDIT3-07)
new_verifier_sql = build_90_assertions()
old_sec14_start = text.find('## 14. Infrastructure Schema Drift Verifier')
old_sec14_end = text.find('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;', old_sec14_start) + len('ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;')

new_sec14 = f"""## 14. Infrastructure Schema Drift Verifier (AUDIT-10-06, AUDIT-REV13-05, AUDIT-REV14-03, AUDIT-REV15-02, AUDIT-REV15-03, AUDIT-REV110-01, AUDIT-REV110-03, AUDIT-REV110-POST-01, AUDIT-REV110-POST-02, AUDIT-REV110-POST-03, AUDIT3-01, AUDIT3-04, AUDIT3-06, AUDIT3-07)

```sql
{new_verifier_sql}
```"""

assert old_sec14_start != -1 and old_sec14_end != -1, "Failed to find old verifier section!"
text = text[:old_sec14_start] + new_sec14 + text[old_sec14_end:]
print("Updated Section 14 verify_schema_drift() with 90 assertions.")

# Write to contract_path and mirror to rev_contract_path
with open(contract_path, 'w', encoding='utf-8') as f:
    f.write(text)
print("Saved PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")

rev_contract_path = os.path.join(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs', 'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md')
shutil.copyfile(contract_path, rev_contract_path)
print("Mirrored to PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md")

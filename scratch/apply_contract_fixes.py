import re

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Update Header
content = content.replace(
    "**Document Version:** 1.6 (Remediation Candidate — Pending Independent Static Re-Audit)",
    "**Document Version:** 1.7 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
content = content.replace(
    "**Status:** REVISION 1.6 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.7 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)
content = content.replace(
    "**Scope:** PostgreSQL 16 Schema, Two-Stage Queue Claim Protocol, Subtransaction Savepoint Deadlock Elimination",
    "**Scope:** PostgreSQL 16 Schema, Monotonic L2->L3 Reconcile Protocol, Anti-Starvation Queue Claim, DDL Constraint Alignment"
)

# 2. Update Table DDL
# 2.1 system_actors
old_actors_ddl = """CREATE TABLE IF NOT EXISTS public.system_actors (
    actor_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    actor_type TEXT NOT NULL CHECK (actor_type IN ('scheduler', 'worker', 'operator')),
    status TEXT NOT NULL CHECK (status IN ('active', 'suspended', 'revoked')),
    public_key_hex TEXT,
    assigned_tools TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT uq_actor_tenant_id UNIQUE (tenant_id, actor_id)
);"""

new_actors_ddl = """CREATE TABLE IF NOT EXISTS public.system_actors (
    actor_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    status TEXT NOT NULL,
    public_key_hex TEXT,
    assigned_tools TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT chk_actor_type CHECK (actor_type IN ('scheduler', 'worker', 'operator')),
    CONSTRAINT chk_actor_status CHECK (status IN ('active', 'suspended', 'revoked')),
    CONSTRAINT uq_actor_tenant_id UNIQUE (tenant_id, actor_id)
);"""

assert old_actors_ddl in content, "old_actors_ddl not found!"
content = content.replace(old_actors_ddl, new_actors_ddl)

# 2.2 approvals
old_approvals_ddl = """CREATE TABLE IF NOT EXISTS public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    action_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    tool_contract_digest TEXT NOT NULL,
    tool_arguments_digest TEXT NOT NULL,
    execution_binding_digest TEXT NOT NULL,
    active_generation INTEGER NOT NULL DEFAULT 0 CHECK (active_generation >= 0),
    active_lease_expires_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'claimed', 'executing', 'completed', 'failed', 'rejected', 'expired', 'revoked', 'ambiguous', 'manually_resolved_confirmed', 'manually_resolved_aborted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT uq_approval_tenant_approval UNIQUE (tenant_id, approval_id),
    CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id),
    CONSTRAINT uq_approval_action UNIQUE (tenant_id, action_id)
);"""

new_approvals_ddl = """CREATE TABLE IF NOT EXISTS public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    action_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    tool_contract_digest TEXT NOT NULL,
    tool_arguments_digest TEXT NOT NULL,
    execution_binding_digest TEXT NOT NULL,
    active_generation INTEGER NOT NULL DEFAULT 0,
    active_lease_expires_at TIMESTAMPTZ,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT chk_approval_generation CHECK (active_generation >= 0),
    CONSTRAINT chk_approval_status CHECK (status IN ('pending', 'approved', 'claimed', 'executing', 'completed', 'failed', 'rejected', 'expired', 'revoked', 'ambiguous', 'ambiguous_reconciliation_required', 'manually_resolved_confirmed', 'manually_resolved_aborted')),
    CONSTRAINT uq_approval_tenant_approval UNIQUE (tenant_id, approval_id),
    CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id),
    CONSTRAINT uq_approval_action UNIQUE (tenant_id, action_id)
);"""

assert old_approvals_ddl in content, "old_approvals_ddl not found!"
content = content.replace(old_approvals_ddl, new_approvals_ddl)

# 2.3 approval_outbox
old_outbox_ddl = """CREATE TABLE IF NOT EXISTS public.approval_outbox (
    outbox_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    provider_capability_class TEXT NOT NULL CHECK (provider_capability_class IN ('class_a', 'class_b', 'class_c')),
    assigned_worker_id UUID,
    assignment_generation INTEGER NOT NULL DEFAULT 0 CHECK (assignment_generation >= 0),
    dispatch_attempt INTEGER NOT NULL DEFAULT 0 CHECK (dispatch_attempt >= 0),
    claimed_by_dispatcher_id TEXT,
    claim_lease_expires_at TIMESTAMPTZ,
    payload_snapshot JSONB NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending_claim', 'claimed', 'dispatched', 'completed', 'failed', 'cancelled', 'expired', 'ambiguous_requires_manual_reconciliation', 'manually_resolved_confirmed', 'manually_resolved_aborted')),
    failure_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT fk_outbox_approval_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT uq_outbox_tenant_approval UNIQUE (tenant_id, approval_id),
    CONSTRAINT uq_outbox_execution UNIQUE (tenant_id, execution_id)
);"""

new_outbox_ddl = """CREATE TABLE IF NOT EXISTS public.approval_outbox (
    outbox_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    provider_capability_class TEXT NOT NULL,
    assigned_worker_id UUID,
    assignment_generation INTEGER NOT NULL DEFAULT 0,
    dispatch_attempt INTEGER NOT NULL DEFAULT 0,
    claimed_by_dispatcher_id TEXT,
    claim_lease_expires_at TIMESTAMPTZ,
    payload_snapshot JSONB NOT NULL,
    status TEXT NOT NULL,
    failure_reason TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT chk_outbox_provider_class CHECK (provider_capability_class IN ('class_a', 'class_b', 'class_c')),
    CONSTRAINT chk_outbox_assignment_generation CHECK (assignment_generation >= 0),
    CONSTRAINT chk_outbox_dispatch_attempt CHECK (dispatch_attempt >= 0),
    CONSTRAINT chk_outbox_status CHECK (status IN ('pending_claim', 'claimed', 'dispatched', 'completed', 'failed', 'cancelled', 'expired', 'ambiguous_timeout_hold', 'ambiguous_requires_manual_reconciliation', 'manually_resolved_confirmed', 'manually_resolved_aborted')),
    CONSTRAINT fk_outbox_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT uq_outbox_approval UNIQUE (tenant_id, approval_id),
    CONSTRAINT uq_outbox_execution UNIQUE (tenant_id, execution_id)
);"""

assert old_outbox_ddl in content, "old_outbox_ddl not found!"
content = content.replace(old_outbox_ddl, new_outbox_ddl)

# 2.4 approval_worker_assignments
old_assignments_ddl = """CREATE TABLE IF NOT EXISTS public.approval_worker_assignments (
    assignment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    worker_actor_id UUID NOT NULL,
    assignment_generation INTEGER NOT NULL CHECK (assignment_generation >= 0),
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'fenced', 'expired', 'completed', 'failed')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT fk_assignments_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_assignments_worker FOREIGN KEY (tenant_id, worker_actor_id)
        REFERENCES public.system_actors(tenant_id, actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_assignment_tenant_id UNIQUE (tenant_id, assignment_id),
    CONSTRAINT uq_execution_generation UNIQUE (tenant_id, execution_id, assignment_generation)
);"""

new_assignments_ddl = """CREATE TABLE IF NOT EXISTS public.approval_worker_assignments (
    assignment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    worker_actor_id UUID NOT NULL,
    assignment_generation INTEGER NOT NULL,
    assigned_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    status TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT chk_assignment_generation CHECK (assignment_generation >= 0),
    CONSTRAINT chk_assignment_status CHECK (status IN ('active', 'fenced', 'expired', 'completed', 'failed')),
    CONSTRAINT fk_assignments_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_assignments_worker FOREIGN KEY (tenant_id, worker_actor_id)
        REFERENCES public.system_actors(tenant_id, actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_assignment_tenant_id UNIQUE (tenant_id, assignment_id),
    CONSTRAINT uq_execution_generation UNIQUE (tenant_id, execution_id, assignment_generation)
);"""

assert old_assignments_ddl in content, "old_assignments_ddl not found!"
content = content.replace(old_assignments_ddl, new_assignments_ddl)

# 2.5 approval_results
old_results_ddl = """CREATE TABLE IF NOT EXISTS public.approval_results (
    result_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    worker_actor_id UUID NOT NULL,
    assignment_generation INTEGER NOT NULL CHECK (assignment_generation > 0),
    result_status TEXT NOT NULL CHECK (result_status IN ('succeeded', 'failed', 'rejected')),
    result_payload_digest TEXT NOT NULL CHECK (result_payload_digest ~ '^[0-9a-f]{64}$'),
    worker_signature_hex TEXT NOT NULL CHECK (worker_signature_hex ~ '^[0-9a-f]{128}$'),
    worker_key_version INTEGER NOT NULL CHECK (worker_key_version > 0),
    gateway_attestation_nonce UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT fk_results_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_results_worker FOREIGN KEY (tenant_id, worker_actor_id)
        REFERENCES public.system_actors(tenant_id, actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_approval_results_execution UNIQUE (tenant_id, execution_id)
);"""

new_results_ddl = """CREATE TABLE IF NOT EXISTS public.approval_results (
    result_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    worker_actor_id UUID NOT NULL,
    assignment_generation INTEGER NOT NULL,
    result_status TEXT NOT NULL,
    result_payload_digest TEXT NOT NULL,
    worker_signature_hex TEXT NOT NULL,
    worker_key_version INTEGER NOT NULL,
    gateway_attestation_nonce UUID NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT chk_results_generation CHECK (assignment_generation > 0),
    CONSTRAINT chk_result_status CHECK (result_status IN ('succeeded', 'failed', 'rejected')),
    CONSTRAINT chk_result_payload_digest CHECK (result_payload_digest ~ '^[0-9a-f]{64}$'),
    CONSTRAINT chk_worker_signature_hex CHECK (worker_signature_hex ~ '^[0-9a-f]{128}$'),
    CONSTRAINT chk_worker_key_version CHECK (worker_key_version > 0),
    CONSTRAINT fk_results_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_results_worker FOREIGN KEY (tenant_id, worker_actor_id)
        REFERENCES public.system_actors(tenant_id, actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id)
);"""

assert old_results_ddl in content, "old_results_ddl not found!"
content = content.replace(old_results_ddl, new_results_ddl)

# 2.6 operator_reconciliation_records
old_rec_ddl = """CREATE TABLE IF NOT EXISTS public.operator_reconciliation_records (
    reconciliation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'operator_resolution' CHECK (event_type IN ('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation')),
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    outbox_id UUID,
    reconciliation_generation INTEGER NOT NULL DEFAULT 0 CHECK (reconciliation_generation >= 0),
    operator_actor_id UUID,
    actor_identifier TEXT NOT NULL,
    resolution_decision TEXT NOT NULL CHECK (resolution_decision IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired')),
    prior_outbox_status TEXT NOT NULL,
    resulting_terminal_status TEXT NOT NULL,
    external_evidence_reference TEXT,
    audit_justification TEXT NOT NULL CHECK (length(trim(audit_justification)) >= 5),
    request_id UUID NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT fk_reconciliation_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_operator FOREIGN KEY (tenant_id, operator_actor_id)
        REFERENCES public.system_actors(tenant_id, actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_reconciliation_request_id UNIQUE (tenant_id, request_id)
);"""

new_rec_ddl = """CREATE TABLE IF NOT EXISTS public.operator_reconciliation_records (
    reconciliation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'operator_resolution',
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    outbox_id UUID,
    reconciliation_generation INTEGER NOT NULL DEFAULT 0,
    operator_actor_id UUID,
    actor_identifier TEXT NOT NULL,
    resolution_decision TEXT NOT NULL,
    prior_outbox_status TEXT NOT NULL,
    resulting_terminal_status TEXT NOT NULL,
    external_evidence_reference TEXT,
    audit_justification TEXT NOT NULL,
    request_id UUID NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT chk_reconciliation_event_type CHECK (event_type IN ('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation')),
    CONSTRAINT chk_reconciliation_generation CHECK (reconciliation_generation >= 0),
    CONSTRAINT chk_resolution_decision CHECK (resolution_decision IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired')),
    CONSTRAINT chk_reconciliation_justification CHECK (length(trim(audit_justification)) >= 5),
    CONSTRAINT fk_reconciliation_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_operator FOREIGN KEY (tenant_id, operator_actor_id)
        REFERENCES public.system_actors(tenant_id, actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_reconciliation_request_id UNIQUE (tenant_id, request_id)
);"""

assert old_rec_ddl in content, "old_rec_ddl not found!"
content = content.replace(old_rec_ddl, new_rec_ddl)

# 3. Update reconcile_expired_class_c_outbox
old_reconcile = """CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(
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
    v_assignment record;
    v_outbox_update_count INTEGER;
    v_approval_update_count INTEGER;
    v_assignment_update_count INTEGER;
BEGIN
    -- 1. Authorization check: must be invoked by agentops_scheduler
    IF SESSION_USER IS DISTINCT FROM 'agentops_scheduler' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to reconcile class C outbox', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Input validation
    IF p_batch_size IS NULL OR p_batch_size <= 0 OR p_batch_size > 1000 THEN
        RAISE EXCEPTION 'INVALID_BATCH_SIZE: Batch size must be between 1 and 1000' USING ERRCODE = '22023';
    END IF;

    -- =========================================================================
    -- PRIVILEGED CROSS-TENANT SCAN UNDER agentops_queue_admin (BYPASSRLS) (AUDIT-REV13-02, AUDIT-REV14-01)
    -- Selects expired Class C outbox items across all tenants.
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
        FOR UPDATE SKIP LOCKED
    LOOP
        -- Re-establish tenant GUC for session context
        PERFORM set_config('agentops.authenticated_tenant', r.tenant_id, true);

        -- =====================================================================
        -- EXPLICIT COMPOUND TENANT PREDICATE ENFORCEMENT (AUDIT-REV14-01)
        -- Under BYPASSRLS, every mutation MUST explicitly filter by tenant_id.
        -- =====================================================================

        -- Lock Order Level 3: Active worker assignment with explicit tenant predicate
        SELECT * INTO v_assignment
        FROM public.approval_worker_assignments
        WHERE approval_id = r.approval_id
          AND tenant_id = r.tenant_id
          AND is_active = true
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
            reconciliation_id, tenant_id, event_type, approval_id, execution_id, outbox_id,
            reconciliation_generation, operator_actor_id, actor_identifier,
            resolution_decision, prior_outbox_status, resulting_terminal_status,
            external_evidence_reference, audit_justification, request_id, resolved_at, created_at
        ) VALUES (
            gen_random_uuid(), r.tenant_id, 'automatic_class_c_reconciliation', r.approval_id, r.execution_id, r.outbox_id,
            r.assignment_generation, NULL, 'system:queue_admin',
            'reconciled_expired', r.status, 'ambiguous_timeout_hold',
            NULL, 'Automatic Class C outbox expiration reconciliation', gen_random_uuid(), clock_timestamp(), clock_timestamp()
        );

        reconciled_outbox_id := r.outbox_id;
        approval_id := r.approval_id;
        tenant_id := r.tenant_id;
        execution_id := r.execution_id;
        status := 'ambiguous_timeout_hold';
        RETURN NEXT;
    END LOOP;
END;
$$;

GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_dispatcher, agentops_runtime;
ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_queue_admin;"""

new_reconcile = """CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(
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
BEGIN
    -- 1. Authorization check: must be invoked by agentops_scheduler (AUDIT-REV16-01)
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
            -- Re-establish tenant GUC for session context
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
END;
$$;

GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler, agentops_dispatcher, agentops_runtime;
ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_queue_admin;"""

assert old_reconcile in content, "old_reconcile not found!"
content = content.replace(old_reconcile, new_reconcile)

# 4. Update claim_approval_for_dispatch
# 4.1 Expand Stage 1 candidate discovery limit from 5 to 100 to prevent starvation
old_claim_discovery = """        ORDER BY o.tenant_id ASC, o.approval_id ASC
        LIMIT 5
    LOOP"""

new_claim_discovery = """        ORDER BY o.tenant_id ASC, o.approval_id ASC
        LIMIT 100
    LOOP"""

assert old_claim_discovery in content, "old_claim_discovery not found!"
content = content.replace(old_claim_discovery, new_claim_discovery, 1)

# 4.2 Fix missing worker assignment state synchronization (AUDIT-REV16-06)
old_missing_assignment = """            IF NOT FOUND THEN
                -- Corruption: approved outbox has no active worker assignment
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = 'ACTIVE_WORKER_ASSIGNMENT_MISSING',
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id
                  AND tenant_id = v_tenant_id;

                outbox_id := v_outbox.outbox_id;"""

new_missing_assignment = """            IF NOT FOUND THEN
                -- Corruption: approved outbox has no active worker assignment (AUDIT-REV16-06)
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = 'ACTIVE_WORKER_ASSIGNMENT_MISSING',
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id
                  AND tenant_id = v_tenant_id;

                UPDATE public.approvals
                SET status = 'failed',
                    updated_at = clock_timestamp()
                WHERE approval_id = v_outbox.approval_id
                  AND tenant_id = v_tenant_id;

                outbox_id := v_outbox.outbox_id;"""

assert old_missing_assignment in content, "old_missing_assignment not found!"
content = content.replace(old_missing_assignment, new_missing_assignment)

# Write output to files
with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'w', encoding='utf-8') as f:
    f.write(content)

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_7_CORRECTED_SQL_CONTRACT.md', 'w', encoding='utf-8') as f:
    f.write(content)

print("Updated PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md and created PHASE_2_5_V3_4_10_REVISION_1_7_CORRECTED_SQL_CONTRACT.md successfully!")

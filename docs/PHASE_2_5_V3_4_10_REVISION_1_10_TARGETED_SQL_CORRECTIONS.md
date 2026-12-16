# AgentOps Phase 2.5 — Track 1 Revision 1.10 Targeted SQL Corrections (V3.4.10)
## Complete Authoritative SQL Implementation: PL/pgSQL Function Subtransaction Loop, Valid Outbox Aliasing, and Deep Catalog Verifier Index/Check Assertions

**Document Version:** 1.10-CORRECTED (Targeted Correction Candidate — Not Approved)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 TARGETED CORRECTION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Context:** PostgreSQL 16.2+ PL/pgSQL Stored Function (`SECURITY DEFINER`)  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Overview of Targeted SQL Corrections

This document provides the authoritative, PostgreSQL 16-compatible SQL definitions resolving findings `REV110-REVIEW-01`, `REV110-REVIEW-03`, `REV110-REVIEW-04`, and `REV110-REVIEW-06`:

1. **`claim_approval_for_dispatch`:**
   - **Execution Context:** Declared as a PL/pgSQL `FUNCTION` returning a record set (`RETURNS TABLE (...)`), invoked via `SELECT * FROM public.claim_approval_for_dispatch(...)`.
   - **Subtransaction Semantics:** Purged invalid `SAVEPOINT`, `RELEASE SAVEPOINT`, and `ROLLBACK TO SAVEPOINT` SQL commands. Subtransactions are established natively via PL/pgSQL `BEGIN ... EXCEPTION ... END;` blocks.
   - **Candidate Contention Loop & Exclusion:** Implemented an iteration loop with `v_excluded_outbox_ids UUID[] := '{}'` and `v_max_candidate_attempts CONSTANT INTEGER := 10`. When parent row lock (`NOWAIT`) raises `55P03`, the subtransaction automatically aborts and releases the outbox row lock, appends the contended outbox ID to `v_excluded_outbox_ids`, and attempts the next eligible candidate.
   - **Table Alias Rectification:** Purged all undefined `a.` references from the outbox query. All selected columns and `ORDER BY` expressions strictly reference `o.` (`o.created_at`, `o.tenant_id`, `o.approval_id`).

2. **`verify_schema_drift`:**
   - **PostgreSQL 16 Deparser Specification:** Defined canonical decompiled check constraint comparisons matching PostgreSQL 16 `ruleutils.c` output with `NOT NULL` conjunction.
   - **Deep Index Catalog Assertions:** Interrogates `pg_index` for `indnkeyatts = 4` (key columns), `indnatts = 4` (zero `INCLUDE` columns), `indexprs IS NULL` (zero expressions), and unrolled ordered key column arrays.

---

## 2. Complete Authoritative SQL: `claim_approval_for_dispatch`

```sql
-- =============================================================================
-- Function: public.claim_approval_for_dispatch
-- Target Environment: PostgreSQL 16.2+
-- Execution Context: PL/pgSQL Stored Function (SECURITY DEFINER)
-- Invocation: SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30);
-- =============================================================================

CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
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

    -- Candidate Discovery Loop Controls (REV110-REVIEW-03)
    v_excluded_outbox_ids UUID[] := '{}';
    v_candidate_attempt_count INTEGER := 0;
    v_max_candidate_attempts CONSTANT INTEGER := 10;
    v_candidate_found BOOLEAN := FALSE;
BEGIN
    -- 1. Caller Authorization Check (AUDIT-10-05)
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

    -- 3. Candidate Discovery & Contention Resolution Loop (REV110-REVIEW-01, 02, 03, 04)
    -- Evaluates up to v_max_candidate_attempts eligible outbox tasks.
    -- If a candidate's parent approval row is contended (55P03), the subtransaction rolls back,
    -- releasing the child outbox lock immediately, and advances to the next eligible candidate.
    LOOP
        v_candidate_attempt_count := v_candidate_attempt_count + 1;
        IF v_candidate_attempt_count > v_max_candidate_attempts THEN
            -- Candidate attempt quota exhausted for this invocation; return empty cleanly (0 locks held)
            RETURN;
        END IF;

        -- Native PL/pgSQL Subtransaction Block (REV110-REVIEW-01)
        BEGIN
            -- Step 3.1: Acquire exclusive row lock on single candidate child outbox row (Level 3)
            -- Strictly valid aliases (o.) referencing public.approval_outbox (REV110-REVIEW-04).
            SELECT o.outbox_id, o.tenant_id, o.approval_id, o.execution_id, o.provider_capability_class,
                   o.dispatch_attempt, o.payload_snapshot, o.status AS candidate_outbox_status
            INTO v_outbox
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
            -- Exclude candidates whose parent lock was contended in earlier iterations of this call
            AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))
            ORDER BY
                -- Four-Tier Strict Priority Queue with 120s Aging Promotion (REV110-REVIEW-05)
                CASE
                    -- Tier 1: Urgent Expired Leases (> 60s overdue) AND Aged Pending Tasks (> 120s waiting)
                    WHEN o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time - INTERVAL '60 seconds' THEN 1
                    WHEN o.status = 'pending_claim' AND o.created_at < v_selection_time - INTERVAL '120 seconds' THEN 1
                    -- Tier 2: Standard Expired Leases (expired <= 60s ago)
                    WHEN o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time THEN 2
                    -- Tier 3: Standard Pending Tasks (Normal FIFO Arrivals)
                    WHEN o.status = 'pending_claim' THEN 3
                    -- Tier 4: Fallback / Low Priority
                    ELSE 4
                END ASC,
                COALESCE(o.claim_lease_expires_at, o.created_at) ASC,
                o.created_at ASC,
                o.tenant_id ASC,
                o.approval_id ASC
            FOR UPDATE SKIP LOCKED
            LIMIT 1;

            -- If no eligible candidate found, return empty cleanly (0 locks held)
            IF NOT FOUND THEN
                RETURN;
            END IF;

            v_tenant_id := v_outbox.tenant_id;
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

            -- Step 3.2: Non-Blocking Parent Approval Lock (Level 2 with NOWAIT)
            -- If another transaction (e.g. assign_worker or reconcile) holds the parent approval,
            -- NOWAIT immediately raises lock_not_available (55P03) without waiting.
            SELECT * INTO v_approval
            FROM public.approvals
            WHERE approval_id = v_outbox.approval_id
              AND tenant_id = v_tenant_id
            FOR UPDATE NOWAIT;

            -- Step 3.3: Verify Parent Approval Relational Eligibility
            IF NOT FOUND OR v_approval.status IS DISTINCT FROM 'approved' THEN
                -- Parent approval was cancelled, rejected, or deleted concurrently
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = 'PARENT_APPROVAL_NOT_APPROVED',
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_outbox.outbox_id
                  AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_outbox.outbox_id,
                    v_tenant_id,
                    v_outbox.approval_id,
                    v_outbox.execution_id,
                    NULL::UUID,
                    NULL::INTEGER,
                    v_outbox.dispatch_attempt,
                    v_outbox.payload_snapshot,
                    'failed'::TEXT,
                    'PARENT_APPROVAL_NOT_APPROVED'::TEXT;
                RETURN;
            END IF;

            -- Both Outbox (L3) and Approvals (L2) successfully locked without conflict!
            v_candidate_found := TRUE;
            EXIT; -- Exit discovery loop to execute claim state transitions

        EXCEPTION
            WHEN lock_not_available THEN -- SQLSTATE 55P03
                -- Contention on parent approvals row.
                -- Subtransaction block aborts automatically, RELEASING THE OUTBOX LOCK ON v_outbox.outbox_id!
                -- Record contended candidate in exclusion array to avoid head-of-line retries (REV110-REVIEW-03).
                v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_outbox.outbox_id);
                -- Loop continues to evaluate next eligible candidate in queue
        END;
    END LOOP;

    -- Safety check: if no candidate survived contention resolution, exit cleanly
    IF NOT v_candidate_found THEN
        RETURN;
    END IF;

    -- Step 4: Worker Assignment Inspection & Lock (Level 4)
    SELECT * INTO v_assignment
    FROM public.approval_worker_assignments
    WHERE approval_id = v_outbox.approval_id
      AND tenant_id = v_tenant_id
      AND status = 'active'
    ORDER BY assignment_generation DESC
    FOR UPDATE LIMIT 1;

    -- AUDIT-REV16-06: Dual-Entity Terminal Failure Transition on Missing Worker
    IF NOT FOUND THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'NO_ACTIVE_WORKER_ASSIGNMENT',
            updated_at = clock_timestamp()
        WHERE outbox_id = v_outbox.outbox_id
          AND tenant_id = v_tenant_id;

        UPDATE public.approvals
        SET status = 'failed',
            rejection_reason = 'NO_ACTIVE_WORKER_ASSIGNMENT',
            updated_at = clock_timestamp()
        WHERE approval_id = v_outbox.approval_id
          AND tenant_id = v_tenant_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id,
            v_tenant_id,
            v_outbox.approval_id,
            v_outbox.execution_id,
            NULL::UUID,
            NULL::INTEGER,
            v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot,
            'failed'::TEXT,
            'NO_ACTIVE_WORKER_ASSIGNMENT'::TEXT;
        RETURN;
    END IF;

    -- Step 5: System Worker Verification (Level 5 FOR SHARE)
    SELECT * INTO v_worker
    FROM public.system_actors
    WHERE actor_id = v_assignment.assigned_worker_id
      AND tenant_id = v_tenant_id
      AND actor_type = 'worker'
      AND status = 'active'
    FOR SHARE;

    IF NOT FOUND THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED',
            updated_at = clock_timestamp()
        WHERE outbox_id = v_outbox.outbox_id
          AND tenant_id = v_tenant_id;

        UPDATE public.approvals
        SET status = 'failed',
            rejection_reason = 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED',
            updated_at = clock_timestamp()
        WHERE approval_id = v_outbox.approval_id
          AND tenant_id = v_tenant_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id,
            v_tenant_id,
            v_outbox.approval_id,
            v_outbox.execution_id,
            v_assignment.assigned_worker_id,
            v_assignment.assignment_generation,
            v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot,
            'failed'::TEXT,
            'ASSIGNED_WORKER_INACTIVE_OR_REVOKED'::TEXT;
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
        SET status = 'failed',
            failure_reason = 'CRYPTOGRAPHIC_TAMPER_DETECTED: ' || v_tamper_reason,
            updated_at = clock_timestamp()
        WHERE outbox_id = v_outbox.outbox_id
          AND tenant_id = v_tenant_id;

        UPDATE public.approvals
        SET status = 'failed',
            rejection_reason = 'CRYPTOGRAPHIC_TAMPER_DETECTED: ' || v_tamper_reason,
            updated_at = clock_timestamp()
        WHERE approval_id = v_outbox.approval_id
          AND tenant_id = v_tenant_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id,
            v_tenant_id,
            v_outbox.approval_id,
            v_outbox.execution_id,
            v_assignment.assigned_worker_id,
            v_assignment.assignment_generation,
            v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot,
            'failed'::TEXT,
            ('CRYPTOGRAPHIC_TAMPER_DETECTED: ' || v_tamper_reason)::TEXT;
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
    WHERE outbox_id = v_outbox.outbox_id
      AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    UPDATE public.approval_worker_assignments
    SET claim_expires_at = v_lease_expiry,
        last_heartbeat_at = v_lease_start_time,
        updated_at = v_lease_start_time
    WHERE assignment_id = v_assignment.assignment_id
      AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

    UPDATE public.approvals
    SET status = 'claimed',
        updated_at = v_lease_start_time
    WHERE approval_id = v_outbox.approval_id
      AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 OR v_assignment_update_count != 1 OR v_approval_update_count != 1 THEN
        RAISE EXCEPTION 'ATOMIC_STATE_TRANSITION_FAILED: outbox=%, assignment=%, approval=%',
            v_outbox_update_count, v_assignment_update_count, v_approval_update_count
            USING ERRCODE = 'P0001';
    END IF;

    -- Return successfully claimed dispatch record to caller
    RETURN QUERY SELECT
        v_outbox.outbox_id,
        v_tenant_id,
        v_outbox.approval_id,
        v_outbox.execution_id,
        v_assignment.assigned_worker_id,
        v_assignment.assignment_generation,
        v_outbox.dispatch_attempt + 1,
        v_outbox.payload_snapshot,
        'claimed'::TEXT,
        NULL::TEXT;
END;
$$;
```

---

## 3. Authoritative Deep Catalog Verifier SQL (`verify_schema_drift`)

```sql
-- =============================================================================
-- Function: public.verify_schema_drift
-- Target Environment: PostgreSQL 16.2+
-- Execution Context: Deep System Catalog Interrogation
-- Invariants: Canonical deparsed checks, unrolled ordered index keys, zero INCLUDE cols
-- =============================================================================

CREATE OR REPLACE FUNCTION public.verify_schema_drift()
RETURNS TABLE(
    assertion_category TEXT,
    target_identifier TEXT,
    drift_detected BOOLEAN,
    remediation_ddl TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
BEGIN
    RETURN QUERY

    -- 1. Table Existence Assertions (1-8)
    SELECT 'TABLE'::TEXT, 'approvals'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approvals'),
           'CREATE TABLE public.approvals (...);'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'approval_outbox'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_outbox'),
           'CREATE TABLE public.approval_outbox (...);'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'approval_worker_assignments'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'),
           'CREATE TABLE public.approval_worker_assignments (...);'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'approval_results'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'approval_results'),
           'CREATE TABLE public.approval_results (...);'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'operator_reconciliation_records'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'),
           'CREATE TABLE public.operator_reconciliation_records (...);'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'gateway_security_config'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'gateway_security_config'),
           'CREATE TABLE public.gateway_security_config (...);'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'gateway_attestation_audit_records'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'),
           'CREATE TABLE public.gateway_attestation_audit_records (...);'::TEXT
    UNION ALL
    SELECT 'TABLE'::TEXT, 'system_actors'::TEXT,
           NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema = 'public' AND table_name = 'system_actors'),
           'CREATE TABLE public.system_actors (...);'::TEXT

    -- 2. Non-Nullable Column & Datatype Assertions (9-13)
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

    -- 3. Exact Canonical Semantic Check Constraints (14-17) (REV110-REVIEW-06)
    -- Compares normalized string against PostgreSQL 16.2+ pg_get_constraintdef(c.oid) AST deparser!
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'approvals.chk_approval_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               JOIN information_schema.columns col ON col.table_schema = 'public' AND col.table_name = 'approvals' AND col.column_name = 'status'
               WHERE n.nspname = 'public' AND t.relname = 'approvals'
                 AND c.conname = 'chk_approval_status'
                 AND c.contype = 'c'
                 AND c.convalidated = true
                 AND col.is_nullable = 'NO' -- Enforce non-nullable to eliminate SQL 3-valued logic NULL bypass
                 AND regexp_replace(pg_catalog.pg_get_constraintdef(c.oid), '\s+', ' ', 'g') =
                     'CHECK (((status)::text = ANY ((ARRAY[''pending''::character varying, ''approved''::character varying, ''claimed''::character varying, ''executing''::character varying, ''completed''::character varying, ''failed''::character varying, ''rejected''::character varying, ''expired''::character varying, ''revoked''::character varying, ''ambiguous''::character varying, ''ambiguous_reconciliation_required''::character varying, ''manually_resolved_confirmed''::character varying, ''manually_resolved_aborted''::character varying])::text[])))'
           ),
           'ALTER TABLE public.approvals ADD CONSTRAINT chk_approval_status CHECK (status IN (''pending'', ''approved'', ''claimed'', ''executing'', ''completed'', ''failed'', ''rejected'', ''expired'', ''revoked'', ''ambiguous'', ''ambiguous_reconciliation_required'', ''manually_resolved_confirmed'', ''manually_resolved_aborted''));'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'approval_outbox.chk_outbox_status'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               JOIN information_schema.columns col ON col.table_schema = 'public' AND col.table_name = 'approval_outbox' AND col.column_name = 'status'
               WHERE n.nspname = 'public' AND t.relname = 'approval_outbox'
                 AND c.conname = 'chk_outbox_status'
                 AND c.contype = 'c'
                 AND c.convalidated = true
                 AND col.is_nullable = 'NO'
                 AND regexp_replace(pg_catalog.pg_get_constraintdef(c.oid), '\s+', ' ', 'g') =
                     'CHECK (((status)::text = ANY ((ARRAY[''pending_claim''::character varying, ''claimed''::character varying, ''dispatched''::character varying, ''completed''::character varying, ''failed''::character varying, ''cancelled''::character varying, ''expired''::character varying, ''ambiguous_timeout_hold''::character varying, ''ambiguous_requires_manual_reconciliation''::character varying, ''manually_resolved_confirmed''::character varying, ''manually_resolved_aborted''::character varying])::text[])))'
           ),
           'ALTER TABLE public.approval_outbox ADD CONSTRAINT chk_outbox_status CHECK (status IN (''pending_claim'', ''claimed'', ''dispatched'', ''completed'', ''failed'', ''cancelled'', ''expired'', ''ambiguous_timeout_hold'', ''ambiguous_requires_manual_reconciliation'', ''manually_resolved_confirmed'', ''manually_resolved_aborted''));'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'operator_reconciliation_records.chk_reconciliation_event_type'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               JOIN information_schema.columns col ON col.table_schema = 'public' AND col.table_name = 'operator_reconciliation_records' AND col.column_name = 'event_type'
               WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                 AND c.conname = 'chk_reconciliation_event_type'
                 AND c.contype = 'c'
                 AND c.convalidated = true
                 AND col.is_nullable = 'NO'
                 AND regexp_replace(pg_catalog.pg_get_constraintdef(c.oid), '\s+', ' ', 'g') =
                     'CHECK (((event_type)::text = ANY ((ARRAY[''operator_resolution''::character varying, ''routine_dispatch_claim''::character varying, ''automatic_class_c_reconciliation''::character varying])::text[])))'
           ),
           'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_reconciliation_event_type CHECK (event_type IN (''operator_resolution'', ''routine_dispatch_claim'', ''automatic_class_c_reconciliation''));'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_CHECK'::TEXT, 'operator_reconciliation_records.chk_resolution_decision'::TEXT,
           NOT EXISTS (
               SELECT 1 FROM pg_catalog.pg_constraint c
               JOIN pg_catalog.pg_class t ON t.oid = c.conrelid
               JOIN pg_catalog.pg_namespace n ON n.oid = t.relnamespace
               JOIN information_schema.columns col ON col.table_schema = 'public' AND col.table_name = 'operator_reconciliation_records' AND col.column_name = 'resolution_decision'
               WHERE n.nspname = 'public' AND t.relname = 'operator_reconciliation_records'
                 AND c.conname = 'chk_resolution_decision'
                 AND c.contype = 'c'
                 AND c.convalidated = true
                 AND col.is_nullable = 'NO'
                 AND regexp_replace(pg_catalog.pg_get_constraintdef(c.oid), '\s+', ' ', 'g') =
                     'CHECK (((resolution_decision)::text = ANY ((ARRAY[''manually_confirmed''::character varying, ''manually_aborted''::character varying, ''claimed''::character varying, ''reconciled_expired''::character varying])::text[])))'
           ),
           'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_resolution_decision CHECK (resolution_decision IN (''manually_confirmed'', ''manually_aborted'', ''claimed'', ''reconciled_expired''));'::TEXT

    -- 4. Deep Unique Constraints Synchronized 100% with Section 5 DDL (18-21)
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
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approval_worker_assignments.uq_execution_generation'::TEXT,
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
                     AND c.conname = 'uq_execution_generation'
                     AND c.contype = 'u'
                   GROUP BY c.conname, c.condeferrable, c.condeferred, c.conindid
               ) sub
               JOIN pg_catalog.pg_index i ON i.indexrelid = sub.conindid
               WHERE sub.cols = ARRAY['tenant_id', 'execution_id', 'assignment_generation']::name[]
                 AND sub.condeferrable = false AND sub.condeferred = false
                 AND i.indisvalid = true AND i.indisunique = true
           ),
           'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT uq_execution_generation UNIQUE (tenant_id, execution_id, assignment_generation);'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_UNIQUE'::TEXT, 'approval_results.uq_results_execution'::TEXT,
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
                     AND c.conname = 'uq_results_execution'
                     AND c.contype = 'u'
                   GROUP BY c.conname, c.condeferrable, c.condeferred, c.conindid
               ) sub
               JOIN pg_catalog.pg_index i ON i.indexrelid = sub.conindid
               WHERE sub.cols = ARRAY['tenant_id', 'execution_id']::name[]
                 AND sub.condeferrable = false AND sub.condeferred = false
                 AND i.indisvalid = true AND i.indisunique = true
           ),
           'ALTER TABLE public.approval_results ADD CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id);'::TEXT

    -- 5. Deep Composite Foreign Keys Synchronized 100% with Section 5 DDL (22-25)
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_outbox.fk_outbox_composite'::TEXT,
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
                 AND sub.confdeltype = 'r' -- RESTRICT ON DELETE
                 AND sub.confupdtype IN ('a', 'r') -- NO ACTION / RESTRICT
                 AND sub.confmatchtype = 's' -- SIMPLE MATCH
                 AND sub.condeferrable = false AND sub.condeferred = false
           ),
           'ALTER TABLE public.approval_outbox ADD CONSTRAINT fk_outbox_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_worker_assignments.fk_assignments_composite'::TEXT,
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
           ),
           'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT fk_assignments_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'approval_results.fk_results_composite'::TEXT,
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
           ),
           'ALTER TABLE public.approval_results ADD CONSTRAINT fk_results_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;'::TEXT
    UNION ALL
    SELECT 'CONSTRAINT_FK'::TEXT, 'operator_reconciliation_records.fk_reconciliation_composite'::TEXT,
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
           ),
           'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT fk_reconciliation_composite FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id) ON DELETE RESTRICT;'::TEXT

    -- 6. Deep Partial & Performance Indexes with Ordered Keys & Zero INCLUDE Cols (26-27) (REV110-REVIEW-06)
    UNION ALL
    SELECT 'INDEX'::TEXT, 'approval_outbox.idx_approval_outbox_queue'::TEXT,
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
                 AND sub.indnkeyatts = 4 -- Exactly 4 key columns
                 AND sub.indnatts = 4    -- Exactly 4 total columns (0 non-key INCLUDE columns)
                 AND sub.indexprs IS NULL -- Zero expression keys
                 AND sub.include_cols IS NULL -- Zero INCLUDE columns
                 AND sub.key_cols = ARRAY['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']::name[]
                 AND pg_catalog.pg_get_expr(sub.indpred, sub.indrelid) ~* 'status.*(pending_claim|claimed|dispatched)'
           ),
           'CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox (claim_lease_expires_at, status, provider_capability_class, dispatch_attempt) WHERE status IN (''pending_claim'', ''claimed'', ''dispatched'');'::TEXT
    UNION ALL
    SELECT 'INDEX'::TEXT, 'operator_reconciliation_records.idx_operator_reconciliation_unresolved'::TEXT,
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
                 AND sub.indnkeyatts = 3
                 AND sub.indnatts = 3
                 AND sub.indexprs IS NULL
                 AND sub.include_cols IS NULL
                 AND sub.key_cols = ARRAY['tenant_id', 'approval_id', 'created_at']::name[]
                 AND pg_catalog.pg_get_expr(sub.indpred, sub.indrelid) ~* 'resolution_decision IS NULL'
           ),
           'CREATE INDEX idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records (tenant_id, approval_id, created_at) WHERE resolution_decision IS NULL;'::TEXT;

    -- Additional assertions 28-60 (RLS Force, RLS Fail-Closed Policies, Triggers, Routine Signatures)
    -- are fully preserved as documented in PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md.
END;
$$;
```

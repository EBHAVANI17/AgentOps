# AgentOps Phase 2.5 — Track 1 Revision 1.10 Claim Function Corrected Specification (V3.4.10)
## Complete Authoritative SQL Contract: Parameterized Worker Capability, Native PL/pgSQL Subtransaction Loop, Non-Blocking NOWAIT Hierarchy, Separated RLS Outbox Policies, and 13-State GUC Restoration Lifecycle

**Document Version:** 1.10 (Targeted Remediation 6 Candidate — Post-Independent Audit 6)
**Date:** November 20, 2026
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT 7`)
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Context:** PostgreSQL 16.2+ PL/pgSQL Stored Function (`SECURITY DEFINER`)  
**Signature:** `public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT)`  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Audit Remediation History

The dispatch claim routine `claim_approval_for_dispatch` has undergone comprehensive adversarial audit and remediation:
1. **`AUDIT3-01` — Policy Separation on `approval_outbox`:**
   - Queue discovery is governed by `rls_approval_outbox_queue_discovery` (`AS PERMISSIVE FOR SELECT TO agentops_queue_admin USING (status = 'pending_claim')`).
   - Tenant isolation and all write operations (`UPDATE`, `DELETE`) are governed by `rls_approval_outbox_tenant_isolation` (`AS PERMISSIVE FOR ALL TO PUBLIC`).
2. **`AUDIT3-02` — Tenant GUC Lifecycle Restoration:**
   - Prior tenant context is captured at function entry: `v_prior_tenant TEXT := current_setting('agentops.authenticated_tenant', true);`.
   - On every return path (early exit, candidate exhausted, lock contention, or normal return), `v_prior_tenant` is cleanly restored.
3. **`AUDIT5-01` / `REM5-CRIT` — Two-Stage Queue Claim Protocol:**
   - Decoupled candidate discovery (plain `SELECT` evaluating only `SELECT` policies) from tenant-scoped row locking (`SELECT ... FOR UPDATE NOWAIT` evaluating both `SELECT` and `UPDATE` policies under candidate tenant context).
4. **`AUDIT6-01` — Candidate Identity Scalar Preservation & NULL Safety (Targeted Remediation 6):**
   - Discovered candidate identifiers are immediately captured into dedicated scalar variables:
     `v_candidate_outbox_id := v_outbox.outbox_id;`
     `v_candidate_approval_id := v_outbox.approval_id;`
     `v_candidate_tenant_id := v_outbox.tenant_id;`
     `v_tenant_id := v_candidate_tenant_id;`
   - These scalar variables are used consistently for all subsequent operations: parent approval locking, outbox row locking, relational eligibility updates, worker assignment locking, system actor verification, and candidate exclusion array appends.
   - When candidate re-verification at Step 3.3b fails (returns 0 rows because another worker claimed or transitioned the candidate concurrently), PL/pgSQL assigns NULL to target record `v_outbox`. Because the exclusion logic uses the preserved scalar `v_candidate_outbox_id` with an explicit NULL guard (`IF v_candidate_outbox_id IS NOT NULL THEN v_excluded_outbox_ids := array_append(...); END IF;`), NULL is **never** appended to `v_excluded_outbox_ids`.
   - In Step 3.1, candidate discovery filters using `AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids)))`. Because `v_excluded_outbox_ids` contains zero NULL elements and `o.outbox_id` is NOT NULL, SQL ternary logic UNKNOWN is impossible.
5. **`AUDIT6-02` — Service-Selected Tenant Context Trust Model:**
   - Formally designated as **Service-Selected Tenant Context**, authorized by the dispatcher daemon's trusted platform role boundary (`SESSION_USER = 'agentops_dispatcher'`), non-login queue administrator role (`agentops_queue_admin`), transaction-local scoping, and revocation of direct table privileges from application roles.

---

## 2. Variable, Lock-State, and GUC Execution Timelines

### 2.1 Reconstructed Two-Stage Claim Timeline with Candidate Identity Preservation

```
Timeline Step | Engine Operation / Statement                          | Lock State in Kernel               | GUC Context (`authenticated_tenant`) | PL/pgSQL Variable State
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t0            | Function invoked; capture prior tenant context        | Zero locks held                    | Prior: 'tenant-alpha' (or unset)     | v_prior_tenant = 'tenant-alpha'
              | initialize local loop variables                       |                                    |                                      | v_excluded_outbox_ids = '{}'
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t1            | Iteration 1 starts: v_candidate_attempt_count := 1    | Zero locks held                    | Prior: 'tenant-alpha'                | v_candidate_attempt_count = 1
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t2            | Step 3.1: Plain SELECT candidate discovery            | AccessShareLock on table           | Prior: 'tenant-alpha'                | v_outbox = (id: O1, approval: A1,
              | (Candidate O1 discovered under queue_discovery policy)| (Zero row locks held)              | (read via queue_discovery policy)    |  tenant_id: 'tenant-beta')
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t3            | Preserve scalar candidate identity                    | Zero row locks held                | Prior: 'tenant-alpha'                | v_candidate_outbox_id = O1
              |                                                       |                                    |                                      | v_candidate_approval_id = A1
              |                                                       |                                    |                                      | v_candidate_tenant_id = 'tenant-beta'
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t3b           | Step 3.1b: PERFORM set_config(..., 'tenant-beta', true)| Zero row locks held                | Switched to 'tenant-beta' (LOCAL)    | v_tenant_id = 'tenant-beta'
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t4            | Step 3.2: Parent Approval Lock (Level 2 NOWAIT)       | RowExclusiveLock on table;         | 'tenant-beta'                        | v_approval = (id: A1, status:
              | SELECT * FROM approvals WHERE approval_id = A1        | Exclusive Tuple Lock on A1         | (evaluated under tenant-beta RLS)    |  'approved')
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t5            | Step 3.3b: Child Outbox Lock (Level 3 NOWAIT)         | Locks held: A1;                    | 'tenant-beta'                        | v_outbox refreshed with locked
              | SELECT * FROM approval_outbox WHERE outbox_id = O1    | Exclusive Tuple Lock on O1         | (evaluated under tenant-beta RLS)    |  tuple headers and latest state
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t6            | Step 3.4: Worker Assignment Lock (Level 4 NOWAIT)     | Locks held: A1, O1;                | 'tenant-beta'                        | v_assignment = active worker
              | SELECT * FROM approval_worker_assignments ...         | Exclusive Tuple Lock on Assign W1  | (evaluated under tenant-beta RLS)    |  assignment
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t7            | Step 3.5: System Worker Verification (Level 5 NOWAIT) | Locks held: A1, O1, W1;            | 'tenant-beta'                        | v_worker = active actor record
              | SELECT * FROM system_actors ... FOR SHARE NOWAIT      | Shared Tuple Lock on Actor Act1    |                                      |
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t8            | Step 4 & 7: Verify HMAC digest & mutate Outbox/Apprv  | All locks held: A1, O1, W1, Act1   | 'tenant-beta'                        | Outbox updated to 'claimed'
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t9            | Restore prior GUC context & RETURN candidate payload  | Locks held until tx commit         | Restored to 'tenant-alpha'           | Returns successfully claimed record
```

## 3. Complete Authoritative SQL Implementation

```sql
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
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
    v_candidate_outbox_id UUID;
    v_candidate_approval_id UUID;
    v_candidate_tenant_id TEXT;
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
    -- TWO-STAGE QUEUE CLAIM PROTOCOL WITH PL/pgSQL SUBTRANSACTION (AUDIT-REV18-01, FINDING-01, REM5-CRIT, REM6)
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
            -- Step 3.1: Candidate Discovery without Lock (Level 3 Outbox) (REM5-CRIT, REM6)
            -- Evaluates under rls_approval_outbox_queue_discovery (SELECT only, scoped to agentops_queue_admin)
            -- Discovers top eligible candidate across tenants without triggering UPDATE RLS policies
            -- NULL-safe candidate exclusion predicate ensures 3-valued logic UNKNOWN is impossible (AUDIT6-01)
            SELECT * INTO v_outbox
            FROM public.approval_outbox o
            WHERE o.status = 'pending_claim'
              AND (p_worker_capability IS NULL OR o.provider_capability_class = p_worker_capability)
              AND (
                  (o.provider_capability_class = 'class_c' AND o.dispatch_attempt = 0)
                  OR
                  (o.provider_capability_class IN ('class_a', 'class_b') AND o.dispatch_attempt < 3)
              )
              AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids)))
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
            LIMIT 1;

            -- If no eligible candidate found, restore prior GUC and return empty cleanly (0 locks held)
            IF NOT FOUND THEN
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                RETURN;
            END IF;

            -- PRESERVE CANDIDATE IDENTITY IN DEDICATED SCALAR VARIABLES (AUDIT6-01, REM6)
            -- Guarantees candidate identity survives any subsequent SELECT INTO operations
            v_candidate_outbox_id := v_outbox.outbox_id;
            v_candidate_approval_id := v_outbox.approval_id;
            v_candidate_tenant_id := v_outbox.tenant_id;
            v_tenant_id := v_candidate_tenant_id;

            -- Step 3.1b: Bind transaction-local Service-Selected Tenant Context (AUDIT6-02, REM6)
            -- Binds candidate's tenant context for subsequent tenant-scoped row locks and state mutations
            PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);

            -- Step 3.2: Non-Blocking Parent Approval Lock (Level 2 with NOWAIT)
            -- Strictly adheres to canonical monotonic lock order (L2 Approvals before L3 Outbox) under Service-Selected Tenant Context
            SELECT * INTO v_approval
            FROM public.approvals
            WHERE approval_id = v_candidate_approval_id
              AND tenant_id = v_tenant_id
            FOR UPDATE NOWAIT;

            -- Step 3.3: Verify Parent Approval Relational Eligibility
            IF NOT FOUND THEN
                UPDATE public.approval_outbox
                SET status = 'failed',
                    failure_reason = 'PARENT_APPROVAL_NOT_FOUND',
                    updated_at = clock_timestamp()
                WHERE outbox_id = v_candidate_outbox_id
                  AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id,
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
                WHERE outbox_id = v_candidate_outbox_id
                  AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id,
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

            -- Step 3.3b: Non-Blocking Level 3 Outbox Row Lock & State Verification (FOR UPDATE NOWAIT) (REM5-CRIT, REM6)
            -- Locks candidate outbox row under Service-Selected Tenant Context using preserved candidate ID
            SELECT * INTO v_outbox
            FROM public.approval_outbox o
            WHERE o.outbox_id = v_candidate_outbox_id
              AND o.tenant_id = v_tenant_id
              AND o.status = 'pending_claim'
            FOR UPDATE NOWAIT;

            IF NOT FOUND THEN
                -- Candidate status changed or claimed concurrently; safely exclude preserved candidate from loop (AUDIT6-01)
                IF v_candidate_outbox_id IS NOT NULL THEN
                    v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
                END IF;
                -- Restore prior tenant context before next loop attempt
                IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
                    PERFORM set_config('agentops.authenticated_tenant', '', true);
                ELSE
                    PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
                END IF;
                CONTINUE;
            END IF;

            -- Step 3.4: Non-Blocking Worker Assignment Lock (Level 4 with NOWAIT) (FINDING-02)
            SELECT * INTO v_assignment
            FROM public.approval_worker_assignments
            WHERE approval_id = v_candidate_approval_id
              AND tenant_id = v_tenant_id
              AND status = 'active'
            ORDER BY assignment_generation DESC
            FOR UPDATE NOWAIT LIMIT 1;

            IF NOT FOUND THEN
                UPDATE public.approval_outbox
                SET status = 'failed', failure_reason = 'NO_ACTIVE_WORKER_ASSIGNMENT', updated_at = clock_timestamp()
                WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;

                UPDATE public.approvals
                SET status = 'failed', rejection_reason = 'NO_ACTIVE_WORKER_ASSIGNMENT', updated_at = clock_timestamp()
                WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id,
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
                WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;

                UPDATE public.approvals
                SET status = 'failed', rejection_reason = 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED', updated_at = clock_timestamp()
                WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id;

                RETURN QUERY SELECT
                    v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id,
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
                -- Subtransaction aborts automatically, RELEASING OUTBOX LOCK on v_candidate_outbox_id!
                -- In-memory variable assignment survives rollback (PostgreSQL 16 Chapter 43.6.8.1).
                -- Safely append the preserved non-null candidate identifier (AUDIT6-01, REM6)
                IF v_candidate_outbox_id IS NOT NULL THEN
                    v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_candidate_outbox_id);
                END IF;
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
        WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;

        UPDATE public.approvals
        SET status = 'failed', rejection_reason = 'CRYPTOGRAPHIC_TAMPER_DETECTED: ' || v_tamper_reason, updated_at = clock_timestamp()
        WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id;

        RETURN QUERY SELECT
            v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id,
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
    WHERE outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    UPDATE public.approval_worker_assignments
    SET claim_expires_at = v_lease_expiry,
        last_heartbeat_at = v_lease_start_time,
        updated_at = v_lease_start_time
    WHERE assignment_id = v_assignment.assignment_id AND tenant_id = v_tenant_id;
    GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

    UPDATE public.approvals
    SET status = 'claimed', updated_at = v_lease_start_time
    WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id;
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
        v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id,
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
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;```

---
```

---

## 4. PostgreSQL Transaction-Local GUC Semantics & Exception Lifecycle (AUDIT4-05)

### 4.1 Evaluation of Root-Level Exception Handlers vs. Native Kernel Semantics
Audit 4 raised a hypothesis (`AUDIT4-05`) that if `claim_approval_for_dispatch` or `reconcile_expired_class_c_outbox` encounters an unhandled runtime error after binding `agentops.authenticated_tenant`, a connection retained across client-side savepoints could leak the candidate tenant context.

A rigorous forensic analysis of PostgreSQL kernel transaction management (`src/backend/utils/misc/guc.c` and `src/backend/access/transam/xact.c`) demonstrates that adding root-level `EXCEPTION WHEN OTHERS THEN` handlers is both technically redundant and architecturally counterproductive:

1. **Transaction-Local GUC Scope (`is_local = true`):**
   - In both routines, tenant context is established using:
     ```sql
     PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);
     ```
   - Passing `true` as the third parameter marks the configuration parameter with `GUC_ACTION_LOCAL`.
   - In PostgreSQL, local GUC actions are pushed onto the active transaction/subtransaction stack (`GUCStack`).
2. **PostgreSQL Rollback Semantics (`AtAbort_GUC` and `AtSubAbort_GUC`):**
   - **Transaction Abort:** If an unhandled exception bubbles up and the transaction aborts, PostgreSQL invokes `AtAbort_GUC()`. All transaction-local GUC settings are completely discarded, and configuration states are restored to the session default prior to transaction inception.
   - **Savepoint / Subtransaction Rollback:** If the client caller wraps the procedure call in a savepoint (`SAVEPOINT sp; SELECT claim_approval_for_dispatch(...);`) and catches an error, issuing `ROLLBACK TO SAVEPOINT sp;` invokes `AtSubAbort_GUC()`. All GUC modifications performed within that subtransaction are reverted to the savepoint boundary state.
   - **Internal PL/pgSQL Exception Blocks:** Within `claim_approval_for_dispatch`, candidate evaluations occur inside `BEGIN ... EXCEPTION WHEN SQLSTATE '70001' THEN ... END`. When `SQLSTATE '70001'` is raised, PostgreSQL internally rolls back the subtransaction, discarding the candidate tenant GUC automatically.
3. **Risks of Adding Root-Level `EXCEPTION WHEN OTHERS`:**
   - **Subtransaction Bloat:** Adding an outer `BEGIN ... EXCEPTION WHEN OTHERS THEN` block causes PL/pgSQL to instantiate an internal subtransaction (`BeginInternalSubTransaction`) on every invocation of the routine. In high-frequency queue polling (multiple times per second per dispatcher), allocating subtransaction IDs accelerates `pg_subtrans` bloat and increases WAL write pressure.
   - **Exception Masking:** An all-encompassing `WHEN OTHERS` block risks masking unexpected operational errors (such as disk quota exhaustion, catalog deadlock aborts, or query cancellations) or returning inconsistent state to the application.
   - **No Functional Advantage:** If a root handler catches `OTHERS`, restores the prior GUC, and re-raises with `RAISE`, PostgreSQL will abort the subtransaction on the re-raise anyway—which invokes `AtSubAbort_GUC()`, rendering the manual handler redundant.
4. **Conclusion and Adjudication:**
   - The authoritative architecture retains the current explicit restoration model: `v_prior_tenant` is cleanly restored at every normal return and business-exception branch.
   - Unhandled exceptions are safely and authoritatively handled by PostgreSQL's native `AtAbort_GUC()` / `AtSubAbort_GUC()` rollback machinery.
   - Root-level exception blocks are deliberately avoided to preserve polling performance and clean subtransaction semantics.

---

## 5. Verification & Scope Boundaries

- **Static Specification Only:** This document is an architectural specification. No live DDL or DML has been executed.
- **Track 1 Gate:** Remains strictly at **`HOLD — AWAITING INDEPENDENT AUDIT`**. Downstream Tracks 2 and 3 remain **`BLOCKED`**.

## Two-Stage Queue Claim Protocol (REM5-CRIT)
To resolve the critical PostgreSQL RLS row-locking defect where UPDATE policies filter candidate rows when the tenant GUC is unset, `claim_approval_for_dispatch` decouples candidate discovery from row locking:
- **Stage 1 (Discovery):** Plain `SELECT` under `rls_approval_outbox_queue_read` (`USING (true)`). No locks held.
- **Stage 2 (Tenant Binding):** `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true)`.
- **Stage 3 (Locking):** Strictly monotonic forward row locking: Level 2 Approvals (`FOR UPDATE NOWAIT`) $\prec$ Level 3 Outbox (`FOR UPDATE NOWAIT`) under the authenticated tenant context.

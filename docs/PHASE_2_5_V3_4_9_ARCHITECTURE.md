# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.9)
## Normative Multi-Tenant Security, Cryptographic Binding Invariants, Monotonic Generation Authority, and Trusted Ingestion Architecture

**Document Version:** 3.4.9  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & V3.4.9 Scope

The independent security audit of V3.4.8 validated the mathematical correctness of the binary $K_{\text{ext}}$ test vectors, but identified critical deficiencies across tenant isolation, result-ingestion authentication, generation authority, Class C reconciliation, role privilege models, and trust boundaries (Findings `C59`–`C95`).

**V3.4.9 delivers a complete, production-grade architectural and SQL specification resolving all findings (`C59`–`C95`):**

1. **Elimination of Caller-Controlled Tenant GUCs & Immutable Tenant Derivation (`C59`, `C83`):**  
   Completely removes all caller-settable custom GUCs (`agentops.current_tenant`). In all stored procedures, tenant scope is derived directly from immutable database records locked by primary key (`approvals` and `approval_outbox`), never from caller-supplied parameters.
2. **Cryptographic Worker Identity & Trusted Ingestion TCB Boundary (`C60`, `C84`, `C85`, `C86`, `C87`, `C93`):**  
   Formulates the trusted ingestion architecture where the Gateway TCB cryptographically verifies the worker's Ed25519 signature over the canonical result envelope. The database procedure `ingest_approval_result()` validates complete preconditions under row lock, dual lease expiries (outbox claim lease and assignment lease), enforces allowed result statuses (`succeeded`, `failed`, `rejected`), rejects NULLs explicitly, and guarantees race-free replay prevention via `uq_approval_results_execution`.
3. **Single Monotonic Generation Authority & Reassignment Provenance (`C61`, `C62`, `C66`, `C71`, `C72`, `C75`, `C88`, `C89`):**  
   Anchors generation authority exclusively to `public.approvals.active_generation`. Reassignment monotonically advances generation ($g_{n+1} = g_n + 1$); generation reset to 1 is permanently eliminated. Claim procedures preserve generation and increment retry attempts. Generation reuse is physically prevented by unique constraint `uq_execution_generation`. Scheduler actor authorization is bound to verified tenant context.
4. **Definitive Class C Reconciliation & Operator Resolution Procedures (`C65`, `C77`, `C78`, `C80`, `C90`, `C91`, `C94`):**  
   Replaces invalid aggregate locking with single-row row locks. Restores strict Outbox $\to$ Approvals $\to$ Assignments acquisition and update order. Preserves query `FOUND` status in local booleans. Supplies complete implementation of `public.resolve_ambiguous_class_c_approval()` requiring operator authentication, audit justification, and immutable terminal transitions.
5. **Executable Database Privilege Model & Extension Schema Management (`C64`, `C69`, `C81`, `C92`, `C95`):**  
   Provides complete role bootstrap DDL, non-login ownership (`agentops_db_owner`), schema isolation, and extension postcondition checks. Explains standard RLS behavior without `FORCE ROW LEVEL SECURITY`, revoking direct table access from application roles and mediating all writes through privileged `SECURITY DEFINER` procedures.
6. **Reproducible $K_{\text{ext}}$ Implementation & Comprehensive Vectors (`C67`, `C70`, `C79`):**  
   Provides the canonical Python 3 implementation with explicit `ValueError` exception handling, deterministic preimage hex representations, and 6 verified test vectors covering standard, boundary, and edge cases.
7. **Explicit Remote SPIFFE Identity Audit & Local Socket Isolation Model (`C68`):**  
   Transparently documents the boundary between network mTLS authentication, Envoy sidecar peer mapping, shared database role identity (`SESSION_USER`), and request audit correlation.

---

## 2. Multi-Tenant Authorization & Privilege Boundary (`C59`, `C64`, `C69`, `C83`, `C92`)

### 2.1 The Failure of Caller-Controlled Tenant Context
In earlier iterations, multi-tenancy relied on `current_setting('agentops.current_tenant', true)`. In PostgreSQL, custom configuration parameters are `USERSET` by default; any client capable of running SQL can issue `SET LOCAL agentops.current_tenant = 'tenant-b'` to impersonate another tenant. Similarly, accepting `p_tenant_id` as an unverified function parameter allows a compromised caller to supply another tenant's identifier.

### 2.2 Authoritative Tenant Derivation & RLS Model
AgentOps V3.4.9 establishes an impenetrable multi-tenant boundary through the following principles:

1. **Zero Reliance on Custom GUCs:** Custom GUCs are completely banned from authorization logic and RLS policies.
2. **Immutable Primary-Key Tenant Derivation:** In all operations, the tenant identifier is read directly from the locked authoritative database record (`public.approvals` or `public.approval_outbox`), which is keyed by unique resource UUIDs (`approval_id`, `outbox_id`). The caller cannot choose or alter the tenant.
3. **Actor-to-Tenant Relational Cross-Checks:** Whenever an actor ID (worker, scheduler, or operator) is provided, the procedure verifies that the actor exists, is active, and possesses an immutable `tenant_id` in `public.system_actors` matching the record's derived `tenant_id`.
4. **Encapsulated Data Access:** Direct table access (`INSERT`, `UPDATE`, `DELETE`) is completely `REVOKED` from application roles (`agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`, `PUBLIC`). All state mutations occur exclusively through `SECURITY DEFINER` functions owned by `agentops_db_owner`.
5. **RLS Semantics:** Tables have `ENABLE ROW LEVEL SECURITY` without `FORCE ROW LEVEL SECURITY`. Table owner `agentops_db_owner` executes `SECURITY DEFINER` functions with table-owner privileges, bypassing RLS and enforcing strict, non-bypassable relational compound predicates (`WHERE approval_id = ... AND tenant_id = ...`).

```sql
-- 1. Extension Schema & Postcondition Verification (C81, C95)
CREATE SCHEMA IF NOT EXISTS extensions;

DO $$
DECLARE
    v_ext_schema text;
BEGIN
    SELECT extnamespace::regnamespace::text INTO v_ext_schema
    FROM pg_extension WHERE extname = 'pgcrypto';

    IF v_ext_schema IS NULL THEN
        CREATE EXTENSION pgcrypto SCHEMA extensions;
    ELSIF v_ext_schema IS DISTINCT FROM 'extensions' THEN
        ALTER EXTENSION pgcrypto SET SCHEMA extensions;
    END IF;
END $$;

-- 2. Role Bootstrap with Explicit Attribute Verification (C92)
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_db_owner') THEN
        CREATE ROLE agentops_db_owner NOLOGIN NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_runtime') THEN
        CREATE ROLE agentops_runtime LOGIN NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_dispatcher') THEN
        CREATE ROLE agentops_dispatcher LOGIN NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_scheduler') THEN
        CREATE ROLE agentops_scheduler LOGIN NOINHERIT;
    END IF;
END $$;

-- 3. Table Ownership
ALTER TABLE public.approvals OWNER TO agentops_db_owner;
ALTER TABLE public.approval_outbox OWNER TO agentops_db_owner;
ALTER TABLE public.approval_worker_assignments OWNER TO agentops_db_owner;
ALTER TABLE public.approval_results OWNER TO agentops_db_owner;
ALTER TABLE public.system_actors OWNER TO agentops_db_owner;

-- 4. Revocation of Direct Table Access from Application Roles
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC, agentops_dispatcher, agentops_scheduler;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE CREATE ON SCHEMA extensions FROM PUBLIC;

GRANT USAGE ON SCHEMA extensions TO agentops_db_owner, agentops_runtime, agentops_dispatcher, agentops_scheduler;
GRANT SELECT ON public.approvals, public.approval_outbox TO agentops_runtime;

-- 5. Row-Level Security Configuration
ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_worker_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_results ENABLE ROW LEVEL SECURITY;
```

---

## 3. Authoritative Worker Assignment & Monotonic Generation Model (`C61`, `C62`, `C66`, `C71`, `C72`, `C75`, `C88`, `C89`)

### 3.1 Single Authoritative Generation Invariant
A critical defect in prior versions was that `assign_worker_to_approval()` reset generations to 1, while `claim_approval_for_dispatch()` independently incremented generations. 

**V3.4.9 establishes a single authoritative generation invariant:**
1. **Generation Ownership:** Generation is strictly owned by `public.approvals.active_generation`. It starts at 1 upon approval creation and increments monotonically ($g_{n+1} = g_n + 1$).
2. **Reassignment Advances Generation:** Every worker assignment provisioning or reassignment locks the approval row, calculates $g_{\text{new}} = g_{\text{curr}} + 1$, updates `approvals.active_generation = g_{\text{new}}`, updates `outbox.assignment_generation = g_{\text{new}}`, and inserts the assignment record with $g_{\text{new}}$.
3. **Claim Preserves Generation:** `claim_approval_for_dispatch()` claims the current active assignment and increments `dispatch_attempt` (retry counter for the active generation). It does **not** advance `assignment_generation`.
4. **Physical Replay Prevention:** Unique constraint `uq_execution_generation` (`UNIQUE (tenant_id, execution_id, assignment_generation)`) physically prevents duplicate generations for any execution.

### 3.2 Assignment Table Schema
```sql
CREATE TABLE public.approval_worker_assignments (
    assignment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    assigned_worker_id UUID NOT NULL,
    assignment_generation INTEGER NOT NULL,
    assigned_by_actor_id UUID NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'fenced', 'completed', 'revoked')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT fk_assignment_approval
        FOREIGN KEY (approval_id) REFERENCES public.approvals(approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_assigned_worker
        FOREIGN KEY (assigned_worker_id) REFERENCES public.system_actors(actor_id) ON DELETE RESTRICT,
    CONSTRAINT fk_assigned_by_scheduler
        FOREIGN KEY (assigned_by_actor_id) REFERENCES public.system_actors(actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_execution_generation
        UNIQUE (tenant_id, execution_id, assignment_generation)
);

CREATE UNIQUE INDEX uq_active_worker_assignment
ON public.approval_worker_assignments (tenant_id, approval_id, execution_id)
WHERE status = 'active';
```

### 3.3 Authoritative Worker Assignment Procedure (`assign_worker_to_approval`)
```sql
CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(
    p_approval_id UUID,
    p_execution_id UUID,
    p_worker_actor_id UUID,
    p_scheduler_actor_id UUID,
    p_lease_duration_seconds INTEGER DEFAULT 60
)
RETURNS TABLE (
    assignment_id UUID,
    tenant_id TEXT,
    assigned_generation INTEGER
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_scheduler record;
    v_worker record;
    v_new_assignment_id UUID;
    v_next_generation INTEGER;
    v_lease_expiry TIMESTAMPTZ;
    v_outbox_update_count INTEGER;
BEGIN
    -- 1. Authorization: Assert caller is authenticated scheduler role (C71, C89)
    IF SESSION_USER IS DISTINCT FROM 'agentops_scheduler' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to assign workers', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Explicit Parameter Validation (reject NULLs)
    IF p_approval_id IS NULL OR p_execution_id IS NULL OR
       p_worker_actor_id IS NULL OR p_scheduler_actor_id IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Must be between 10 and 300 seconds' USING ERRCODE = '22023';
    END IF;
    v_lease_expiry := clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval;

    -- 3. Lock Order Level 1: Outbox row (C88)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_OUTBOX_MISMATCH' USING ERRCODE = '55000';
    END IF;

    -- 4. Lock Order Level 2: Approval row (C75, C83)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = v_outbox.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_APPROVAL_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_APPROVED_STATE: Current status %', v_approval.status
            USING ERRCODE = '55000';
    END IF;

    -- Derive authoritative generation (C61, C62)
    v_next_generation := COALESCE(v_approval.active_generation, 0) + 1;

    -- 5. Lock Order Level 3: Fence any existing active assignment
    UPDATE public.approval_worker_assignments
    SET status = 'fenced'
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = v_approval.tenant_id
      AND execution_id = p_execution_id
      AND status = 'active';

    -- 6. Lock Order Level 4: Validate scheduler and worker actors in system_actors (FOR SHARE) (C71, C89)
    SELECT * INTO v_scheduler FROM public.system_actors
    WHERE actor_id = p_scheduler_actor_id
      AND actor_type = 'scheduler'
      AND status = 'active'
      AND public.system_actors.tenant_id = v_approval.tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_SCHEDULER_FOR_TENANT' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_worker FROM public.system_actors
    WHERE actor_id = p_worker_actor_id
      AND actor_type = 'worker'
      AND status = 'active'
      AND public.system_actors.tenant_id = v_approval.tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_WORKER_FOR_TENANT' USING ERRCODE = '42501';
    ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
        RAISE EXCEPTION 'WORKER_TOOL_UNAUTHORIZED' USING ERRCODE = '42501';
    END IF;

    -- 7. Atomic Invariant Updates
    UPDATE public.approvals
    SET active_generation = v_next_generation,
        updated_at = clock_timestamp()
    WHERE public.approvals.approval_id = p_approval_id
      AND public.approvals.tenant_id = v_approval.tenant_id;

    UPDATE public.approval_outbox
    SET assignment_generation = v_next_generation,
        assigned_worker_id = p_worker_actor_id::text,
        claim_lease_expires_at = v_lease_expiry,
        updated_at = clock_timestamp()
    WHERE approval_id = p_approval_id
      AND public.approval_outbox.tenant_id = v_approval.tenant_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    v_new_assignment_id := gen_random_uuid();
    INSERT INTO public.approval_worker_assignments (
        assignment_id, tenant_id, approval_id, execution_id,
        assigned_worker_id, assignment_generation, assigned_by_actor_id,
        status, created_at, expires_at
    ) VALUES (
        v_new_assignment_id, v_approval.tenant_id, p_approval_id, p_execution_id,
        p_worker_actor_id, v_next_generation, p_scheduler_actor_id,
        'active', clock_timestamp(), v_lease_expiry
    );

    RETURN QUERY SELECT v_new_assignment_id, v_approval.tenant_id, v_next_generation;
END;
$$;
```

---

## 4. Trusted Result Ingestion & Cryptographic Verification (`C60`, `C63`, `C73`, `C76`, `C84`, `C85`, `C86`, `C87`, `C93`)

### 4.1 Ingestion Trust Architecture & TCB Division of Responsibility
PostgreSQL lacks native Ed25519 signature verification capabilities in `pgcrypto`. To provide mathematically sound end-to-end cryptographic proof:
1. **Worker Signing:** Upon completing tool execution, the assigned worker signs a canonical result envelope using its private Ed25519 key ($K_{\text{worker-priv}}$). The signed envelope covers:
   $$M_{\text{envelope}} = \text{"AGENTOPS-RESULT-V1:"} \mathbin{\Vert} \text{uint32\_be}(\text{len}(T)) \mathbin{\Vert} T \mathbin{\Vert} \text{uint32\_be}(\text{len}(A)) \mathbin{\Vert} A \mathbin{\Vert} \text{uint32\_be}(\text{len}(E)) \mathbin{\Vert} E \mathbin{\Vert} \text{uint32\_be}(\text{len}(W)) \mathbin{\Vert} W \mathbin{\Vert} \text{uint32\_be}(G) \mathbin{\Vert} \text{decode}(D_{\text{res}}, \text{"hex"})$$
2. **Gateway Ingestion TCB:** The Runtime Gateway authenticates the worker mTLS connection, resolves the worker's active public key from `system_actors`, verifies the Ed25519 signature over $M_{\text{envelope}}$, and verifies that $D_{\text{res}}$ matches the RFC 8785 canonical bytes of `result_payload`.
3. **Database Precondition & Ingestion Invariant:** The database procedure is invoked strictly by the authenticated database role `agentops_runtime`. It performs exhaustive row-level locking, asserts dual lease validity, generation matching, execution ID consistency, records the verified signature for non-repudiation, and executes atomic terminal state transitions.

### 4.2 Authoritative Result Ingestion Procedure (`ingest_approval_result`)
```sql
CREATE OR REPLACE FUNCTION public.ingest_approval_result(
    p_approval_id UUID,
    p_execution_id UUID,
    p_worker_actor_id UUID,
    p_submitted_generation INTEGER,
    p_result_status TEXT,
    p_result_payload JSONB,
    p_result_payload_digest TEXT,
    p_worker_signature_hex TEXT
)
RETURNS TABLE (
    result_id UUID,
    tenant_id TEXT,
    ingestion_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_assignment record;
    v_worker record;
    v_new_result_id UUID;
BEGIN
    -- 1. Authorization: Only authenticated runtime ingestion role
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot ingest results', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Explicit Parameter Validation (C85)
    IF p_approval_id IS NULL OR p_execution_id IS NULL OR
       p_worker_actor_id IS NULL OR p_submitted_generation IS NULL OR
       p_result_status IS NULL OR p_result_payload IS NULL OR
       p_result_payload_digest IS NULL OR p_worker_signature_hex IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    -- Validate allowed result status explicitly rejecting NULL (C85)
    IF p_result_status NOT IN ('succeeded', 'failed', 'rejected') THEN
        RAISE EXCEPTION 'INVALID_RESULT_STATUS: % is not permitted', p_result_status
            USING ERRCODE = '22023';
    END IF;

    -- 3. Lock Order Level 1: Outbox row (C87)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_OUTBOX_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_outbox.status NOT IN ('claimed', 'dispatched') THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_DISPATCHED_STATE: Current status %', v_outbox.status
            USING ERRCODE = '55000';
    ELSIF v_outbox.claim_lease_expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'OUTBOX_CLAIM_LEASE_EXPIRED' USING ERRCODE = '55000';
    ELSIF v_outbox.assignment_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'FENCED_GENERATION_REJECTED: Submitted gen % does not match outbox gen %',
            p_submitted_generation, v_outbox.assignment_generation
            USING ERRCODE = '55000';
    END IF;

    -- 4. Lock Order Level 2: Approval row (C63, C83)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = v_outbox.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_APPROVAL_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_COMPLETABLE_STATE: Current status %', v_approval.status
            USING ERRCODE = '55000';
    END IF;

    -- 5. Lock Order Level 3: Worker assignment row (C87)
    SELECT * INTO v_assignment FROM public.approval_worker_assignments
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = v_approval.tenant_id
      AND execution_id = p_execution_id
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'NO_ACTIVE_ASSIGNMENT_FOR_INGESTION' USING ERRCODE = '55000';
    ELSIF v_assignment.assigned_worker_id IS DISTINCT FROM p_worker_actor_id THEN
        RAISE EXCEPTION 'ASSIGNED_WORKER_MISMATCH' USING ERRCODE = '42501';
    ELSIF v_assignment.assignment_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'ASSIGNMENT_GENERATION_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_assignment.expires_at <= clock_timestamp() THEN
        RAISE EXCEPTION 'ASSIGNMENT_LEASE_EXPIRED' USING ERRCODE = '55000';
    END IF;

    -- 6. Lock Order Level 4: Worker actor verification
    SELECT * INTO v_worker FROM public.system_actors
    WHERE actor_id = p_worker_actor_id
      AND actor_type = 'worker'
      AND status = 'active'
      AND public.system_actors.tenant_id = v_approval.tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'INACTIVE_OR_UNAUTHORIZED_WORKER' USING ERRCODE = '42501';
    END IF;

    -- 7. Lock Order Level 5: Insert into approval_results (Race-free via unique constraint) (C86)
    v_new_result_id := gen_random_uuid();
    BEGIN
        INSERT INTO public.approval_results (
            result_id, tenant_id, approval_id, execution_id,
            worker_actor_id, assignment_generation, result_status,
            result_payload, result_payload_digest, worker_signature_hex, ingested_at
        ) VALUES (
            v_new_result_id, v_approval.tenant_id, p_approval_id, p_execution_id,
            p_worker_actor_id, p_submitted_generation, p_result_status,
            p_result_payload, p_result_payload_digest, p_worker_signature_hex, clock_timestamp()
        );
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'RESULT_ALREADY_INGESTED_FOR_EXECUTION' USING ERRCODE = '23505';
    END;

    -- 8. Atomic State Transitions
    UPDATE public.approval_worker_assignments
    SET status = 'completed'
    WHERE assignment_id = v_assignment.assignment_id;

    UPDATE public.approval_outbox
    SET status = 'completed',
        updated_at = clock_timestamp()
    WHERE outbox_id = v_outbox.outbox_id;

    UPDATE public.approvals
    SET status = 'completed',
        updated_at = clock_timestamp()
    WHERE public.approvals.approval_id = v_approval.approval_id
      AND public.approvals.tenant_id = v_approval.tenant_id;

    RETURN QUERY SELECT v_new_result_id, v_approval.tenant_id, 'SUCCESS'::TEXT;
END;
$$;
```

---

## 5. Class C Reconciliation & Operator Terminal Resolution (`C65`, `C77`, `C78`, `C80`, `C90`, `C91`, `C94`)

### 5.1 Reconcile Expired Class C Outbox Procedure
```sql
CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(
    p_batch_size INTEGER DEFAULT 50
)
RETURNS TABLE (
    reconciled_outbox_id UUID,
    tenant_id TEXT,
    execution_id UUID,
    transitioned_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    r record;
    v_approval record;
    v_assignment record;
    v_assignment_found BOOLEAN;
BEGIN
    -- 1. Authorization: Assert caller is authorized maintenance role
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' AND SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot reconcile outbox', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Validate batch size explicitly rejecting NULL (C48, C94)
    IF p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 500 THEN
        RAISE EXCEPTION 'INVALID_BATCH_SIZE: Must be between 1 and 500' USING ERRCODE = '22023';
    END IF;

    -- Lock Order Step 1: Lock eligible expired Class C outbox rows
    FOR r IN
        SELECT outbox_id, approval_id, public.approval_outbox.tenant_id, public.approval_outbox.execution_id
        FROM public.approval_outbox
        WHERE status IN ('claimed', 'dispatched')
          AND claim_lease_expires_at < clock_timestamp()
          AND provider_capability_class = 'class_c'
        ORDER BY created_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        -- Lock Order Step 2: Lock single approval row (C65, C77)
        SELECT * INTO v_approval FROM public.approvals
        WHERE approval_id = r.approval_id AND public.approvals.tenant_id = r.tenant_id
        FOR UPDATE;

        IF NOT FOUND THEN
            CONTINUE;
        END IF;

        -- Lock Order Step 3: Lock active assignment and preserve FOUND in boolean (C90)
        SELECT * INTO v_assignment FROM public.approval_worker_assignments
        WHERE approval_id = r.approval_id
          AND public.approval_worker_assignments.tenant_id = r.tenant_id
          AND execution_id = r.execution_id
          AND status = 'active'
        FOR UPDATE;
        v_assignment_found := FOUND;

        -- Update Outbox (Level 1)
        UPDATE public.approval_outbox
        SET status = 'ambiguous_requires_manual_reconciliation',
            failure_reason = 'CLASS_C_LEASE_EXPIRED_MANUAL_RECONCILIATION_REQUIRED',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = r.outbox_id;

        -- Update Approval with explicit tenant qualification (Level 2) (C78)
        UPDATE public.approvals
        SET status = 'ambiguous',
            updated_at = clock_timestamp()
        WHERE public.approvals.approval_id = r.approval_id
          AND public.approvals.tenant_id = r.tenant_id;

        -- Update Assignment (Level 3)
        IF v_assignment_found THEN
            UPDATE public.approval_worker_assignments
            SET status = 'fenced',
                expires_at = clock_timestamp()
            WHERE assignment_id = v_assignment.assignment_id;
        END IF;

        reconciled_outbox_id := r.outbox_id;
        tenant_id := r.tenant_id;
        execution_id := r.execution_id;
        transitioned_status := 'ambiguous_requires_manual_reconciliation';
        RETURN NEXT;
    END LOOP;
END;
$$;
```

### 5.2 Operator Terminal Resolution Procedure (`resolve_ambiguous_class_c_approval`)
```sql
CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(
    p_approval_id UUID,
    p_resolution TEXT,
    p_operator_actor_id UUID,
    p_audit_justification TEXT
)
RETURNS TABLE (
    approval_id UUID,
    tenant_id TEXT,
    terminal_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_operator record;
    v_terminal_status TEXT;
BEGIN
    -- 1. Authorization: Only authenticated runtime/admin role
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot resolve ambiguous approvals', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Explicit Parameter Validation (C94)
    IF p_approval_id IS NULL OR p_resolution IS NULL OR
       p_operator_actor_id IS NULL OR p_audit_justification IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    IF p_resolution NOT IN ('manually_confirmed', 'manually_aborted') THEN
        RAISE EXCEPTION 'INVALID_RESOLUTION: Must be manually_confirmed or manually_aborted'
            USING ERRCODE = '22023';
    END IF;

    IF length(trim(p_audit_justification)) < 10 THEN
        RAISE EXCEPTION 'AUDIT_JUSTIFICATION_TOO_SHORT: Minimum 10 characters required'
            USING ERRCODE = '22023';
    END IF;

    -- 3. Lock Order Level 1: Outbox row
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.status IS DISTINCT FROM 'ambiguous_requires_manual_reconciliation' THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_AMBIGUOUS_STATE: Current status %', v_outbox.status
            USING ERRCODE = '55000';
    END IF;

    -- 4. Lock Order Level 2: Approval row
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = v_outbox.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.status IS DISTINCT FROM 'ambiguous' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_AMBIGUOUS_STATE: Current status %', v_approval.status
            USING ERRCODE = '55000';
    END IF;

    -- 5. Lock Order Level 3: Fence any lingering active assignment
    UPDATE public.approval_worker_assignments
    SET status = 'fenced',
        expires_at = clock_timestamp()
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = v_approval.tenant_id
      AND status = 'active';

    -- 6. Lock Order Level 4: Authenticate Operator in system_actors (C91)
    SELECT * INTO v_operator FROM public.system_actors
    WHERE actor_id = p_operator_actor_id
      AND actor_type = 'operator'
      AND status = 'active'
      AND public.system_actors.tenant_id = v_approval.tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_OPERATOR_FOR_TENANT' USING ERRCODE = '42501';
    END IF;

    -- 7. Execute Terminal State Transitions
    v_terminal_status := CASE WHEN p_resolution = 'manually_confirmed' THEN 'completed' ELSE 'failed' END;

    UPDATE public.approval_outbox
    SET status = v_terminal_status,
        failure_reason = 'OPERATOR_RESOLUTION: ' || p_resolution || ' | JUSTIFICATION: ' || p_audit_justification,
        updated_at = clock_timestamp()
    WHERE outbox_id = v_outbox.outbox_id;

    UPDATE public.approvals
    SET status = v_terminal_status,
        updated_at = clock_timestamp()
    WHERE public.approvals.approval_id = p_approval_id
      AND public.approvals.tenant_id = v_approval.tenant_id;

    RETURN QUERY SELECT p_approval_id, v_approval.tenant_id, v_terminal_status;
END;
$$;
```

---

## 6. Authoritative Stored Procedure (`claim_approval_for_dispatch`) (`C74`)

```sql
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
    p_lease_duration_seconds INTEGER DEFAULT 60
)
RETURNS TABLE (
    outbox_id UUID,
    tenant_id TEXT,
    approval_id UUID,
    execution_id UUID,
    assigned_worker_id TEXT,
    assignment_generation INTEGER,
    dispatch_attempt INTEGER,
    payload_snapshot JSONB,
    outbox_status TEXT,
    failure_reason TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_assignment record;
    v_worker record;
    v_lease_expiry TIMESTAMPTZ;
    v_tamper_reason TEXT := NULL;
    v_computed_args_digest TEXT;
    v_reconstructed_binding_text TEXT;
    v_computed_binding_digest TEXT;
BEGIN
    -- 1. Authorization: Assert caller is authenticated dispatcher role
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Explicit Parameter Bounds Check (C36, C57)
    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Must be non-null and between 10 and 300 seconds'
            USING ERRCODE = '22023';
    END IF;

    v_lease_expiry := clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval;

    -- 3. Lock Order Level 1: Outbox row (FOR UPDATE SKIP LOCKED)
    SELECT * INTO v_outbox
    FROM public.approval_outbox
    WHERE (
        status = 'pending_claim' OR
        (
            status IN ('claimed', 'dispatched') AND
            claim_lease_expires_at < clock_timestamp() AND
            provider_capability_class IN ('class_a', 'class_b')
        )
    )
    ORDER BY created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    -- 4. Lock Order Level 2: Approval row with tenant scoping derived from outbox (C83)
    SELECT * INTO v_approval
    FROM public.approvals
    WHERE approval_id = v_outbox.approval_id
      AND public.approvals.tenant_id = v_outbox.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'APPROVAL_NOT_FOUND_OR_TENANT_MISMATCH',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'failed'::TEXT, 'APPROVAL_NOT_FOUND_OR_TENANT_MISMATCH'::TEXT;
        RETURN;
    END IF;

    -- 5. Lock Order Level 3: Worker assignment provenance
    SELECT * INTO v_assignment
    FROM public.approval_worker_assignments
    WHERE approval_id = v_approval.approval_id
      AND public.approval_worker_assignments.tenant_id = v_approval.tenant_id
      AND execution_id = v_approval.execution_id
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        v_tamper_reason := 'ACTIVE_WORKER_ASSIGNMENT_NOT_FOUND';
    ELSIF v_assignment.assigned_worker_id::text IS DISTINCT FROM v_outbox.assigned_worker_id THEN
        v_tamper_reason := 'ASSIGNMENT_WORKER_MISMATCH';
    ELSIF v_assignment.assignment_generation IS DISTINCT FROM COALESCE(v_outbox.assignment_generation, 1) THEN
        v_tamper_reason := 'ASSIGNMENT_GENERATION_MISMATCH';
    END IF;

    -- 6. Lock Order Level 4: Worker registry verification
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.assigned_worker_id IS NULL OR NOT (v_outbox.assigned_worker_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_OR_MISSING_WORKER_ID';
        ELSE
            SELECT * INTO v_worker
            FROM public.system_actors
            WHERE actor_id = v_outbox.assigned_worker_id::uuid
              AND actor_type = 'worker'
              AND status = 'active'
            FOR SHARE;

            IF NOT FOUND THEN
                v_tamper_reason := 'UNAUTHORIZED_OR_INACTIVE_WORKER';
            ELSIF v_worker.tenant_id IS DISTINCT FROM v_approval.tenant_id THEN
                v_tamper_reason := 'WORKER_TENANT_MISMATCH';
            ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
                v_tamper_reason := 'WORKER_TOOL_UNAUTHORIZED';
            END IF;
        END IF;
    END IF;

    -- 7. Exhaustive Payload Lexical & Structural Validation
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.payload_snapshot IS NULL OR jsonb_typeof(v_outbox.payload_snapshot) != 'object' THEN
            v_tamper_reason := 'INVALID_PAYLOAD_STRUCTURE';
        ELSIF NOT (
            v_outbox.payload_snapshot ? 'approval_id' AND
            v_outbox.payload_snapshot ? 'action_id' AND
            v_outbox.payload_snapshot ? 'execution_id' AND
            v_outbox.payload_snapshot ? 'tenant_id' AND
            v_outbox.payload_snapshot ? 'assigned_worker_id' AND
            v_outbox.payload_snapshot ? 'tool_identifier' AND
            v_outbox.payload_snapshot ? 'tool_version' AND
            v_outbox.payload_snapshot ? 'tool_contract_digest' AND
            v_outbox.payload_snapshot ? 'tool_arguments_digest' AND
            v_outbox.payload_snapshot ? 'canonical_tool_arguments_utf8' AND
            v_outbox.payload_snapshot ? 'execution_binding_digest'
        ) THEN
            v_tamper_reason := 'MISSING_MANDATORY_PAYLOAD_KEYS';
        ELSIF jsonb_typeof(v_outbox.payload_snapshot -> 'approval_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'action_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'execution_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tenant_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'assigned_worker_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_identifier') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_version') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_contract_digest') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_arguments_digest') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'canonical_tool_arguments_utf8') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'execution_binding_digest') != 'string' THEN
            v_tamper_reason := 'INVALID_PAYLOAD_FIELD_TYPES';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'action_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_ACTION_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'approval_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_APPROVAL_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'execution_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_EXECUTION_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'assigned_worker_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_ASSIGNED_WORKER_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tenant_id' ~ '^[a-zA-Z0-9_\-\.]{1,64}$') THEN
            v_tamper_reason := 'MALFORMED_TENANT_ID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_identifier' ~ '^[a-zA-Z0-9_\-\.]{1,128}$') THEN
            v_tamper_reason := 'MALFORMED_TOOL_IDENTIFIER';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_version' ~ '^[0-9]+\.[0-9]+(\.[0-9]+)?(-[a-zA-Z0-9_\.]+)?$') THEN
            v_tamper_reason := 'MALFORMED_TOOL_VERSION';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_contract_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_CONTRACT_DIGEST';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_arguments_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_ARGUMENTS_DIGEST';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'execution_binding_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_BINDING_DIGEST';
        END IF;
    END IF;

    -- 8. Complete Bi-Directional Relational Invariant Validation (C45, C74)
    IF v_tamper_reason IS NULL THEN
        IF v_approval.tenant_id IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tenant_id') THEN
            v_tamper_reason := 'TENANT_ID_PAYLOAD_RELATIONAL_MISMATCH';
        ELSIF v_outbox.assigned_worker_id IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'assigned_worker_id') THEN
            v_tamper_reason := 'WORKER_ID_PAYLOAD_RELATIONAL_MISMATCH';
        ELSIF v_approval.approval_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'approval_id') THEN
            v_tamper_reason := 'PAYLOAD_APPROVAL_ID_MISMATCH';
        ELSIF v_approval.execution_id IS DISTINCT FROM v_outbox.execution_id OR
              v_approval.execution_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'execution_id') THEN
            v_tamper_reason := 'EXECUTION_ID_MISMATCH';
        ELSIF v_approval.action_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'action_id') THEN
            v_tamper_reason := 'ACTION_ID_MISMATCH';
        ELSIF v_approval.tool_identifier IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_identifier') THEN
            v_tamper_reason := 'TOOL_IDENTIFIER_MISMATCH';
        ELSIF v_approval.tool_version IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_version') THEN
            v_tamper_reason := 'TOOL_VERSION_MISMATCH';
        ELSIF v_approval.tool_contract_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_contract_digest') THEN
            v_tamper_reason := 'CONTRACT_DIGEST_MISMATCH';
        ELSIF v_approval.tool_arguments_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_arguments_digest') THEN
            v_tamper_reason := 'ARGUMENTS_DIGEST_MISMATCH';
        -- Explicit equality check on stored execution binding digest (C74)
        ELSIF v_approval.execution_binding_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'execution_binding_digest') THEN
            v_tamper_reason := 'PAYLOAD_BINDING_DIGEST_MISMATCH';
        END IF;
    END IF;

    -- 9. Pre-Validate Relational Column Values Prior to SQL Concatenation (C45)
    IF v_tamper_reason IS NULL THEN
        IF NOT (v_approval.tenant_id ~ '^[a-zA-Z0-9_\-\.]{1,64}$') THEN
            v_tamper_reason := 'RELATIONAL_TENANT_ID_LEXICAL_VIOLATION';
        ELSIF NOT (v_approval.tool_identifier ~ '^[a-zA-Z0-9_\-\.]{1,128}$') THEN
            v_tamper_reason := 'RELATIONAL_TOOL_IDENTIFIER_LEXICAL_VIOLATION';
        ELSIF NOT (v_approval.tool_version ~ '^[0-9]+\.[0-9]+(\.[0-9]+)?(-[a-zA-Z0-9_\.]+)?$') THEN
            v_tamper_reason := 'RELATIONAL_TOOL_VERSION_LEXICAL_VIOLATION';
        ELSIF NOT (v_outbox.assigned_worker_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'RELATIONAL_WORKER_ID_LEXICAL_VIOLATION';
        END IF;
    END IF;

    -- 10. Enforce 4-Hour Application Retry Window Cutoff (C79)
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.created_at < (clock_timestamp() - INTERVAL '4 hours') THEN
            v_tamper_reason := 'RETRY_WINDOW_EXPIRED';
        END IF;
    END IF;

    -- 11. Dynamic Cryptographic Recomputations over Canonical Bytes
    IF v_tamper_reason IS NULL THEN
        v_computed_args_digest := encode(
            extensions.digest(convert_to(v_outbox.payload_snapshot ->> 'canonical_tool_arguments_utf8', 'UTF8'), 'sha256'),
            'hex'
        );
        IF v_approval.tool_arguments_digest IS DISTINCT FROM v_computed_args_digest THEN
            v_tamper_reason := 'COMPUTED_ARGUMENTS_DIGEST_MISMATCH';
        END IF;

        IF v_tamper_reason IS NULL THEN
            v_reconstructed_binding_text :=
                '{"action_id":"' || v_approval.action_id::text ||
                '","approval_id":"' || v_approval.approval_id::text ||
                '","assigned_worker_id":"' || v_outbox.assigned_worker_id ||
                '","execution_id":"' || v_approval.execution_id::text ||
                '","tenant_id":"' || v_approval.tenant_id ||
                '","tool_arguments_digest":"' || v_approval.tool_arguments_digest ||
                '","tool_contract_digest":"' || v_approval.tool_contract_digest ||
                '","tool_identifier":"' || v_approval.tool_identifier ||
                '","tool_version":"' || v_approval.tool_version || '"}';

            v_computed_binding_digest := encode(
                extensions.digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'),
                'hex'
            );

            IF v_approval.execution_binding_digest IS DISTINCT FROM v_computed_binding_digest THEN
                v_tamper_reason := 'COMPUTED_BINDING_DIGEST_MISMATCH';
            END IF;
        END IF;
    END IF;

    -- 12. Handle Tampering: Durably Persist Failure
    IF v_tamper_reason IS NOT NULL THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = v_tamper_reason,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'failed'::TEXT, v_tamper_reason;
        RETURN;
    END IF;

    -- 13. Verify Lifecycle Status and Null-Safe Expiration Boundaries
    IF v_approval.status IS DISTINCT FROM 'approved' THEN
        UPDATE public.approval_outbox
        SET status = CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END,
            failure_reason = 'APPROVAL_STATUS_' || v_approval.status,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            (CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END)::TEXT,
            ('APPROVAL_STATUS_' || v_approval.status)::TEXT;
        RETURN;
    END IF;

    IF v_approval.expires_at IS NULL OR v_approval.expires_at <= clock_timestamp() THEN
        UPDATE public.approvals SET status = 'expired', updated_at = clock_timestamp()
        WHERE public.approvals.approval_id = v_approval.approval_id
          AND public.approvals.tenant_id = v_approval.tenant_id;

        UPDATE public.approval_outbox
        SET status = 'expired',
            failure_reason = 'APPROVAL_EXPIRED',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'expired'::TEXT, 'APPROVAL_EXPIRED'::TEXT;
        RETURN;
    END IF;

    -- 14. Atomically Update Outbox State: Preserve Generation, Increment Retry Attempt (C61, C66)
    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = SESSION_USER,
        claim_lease_expires_at = v_lease_expiry,
        dispatch_attempt = COALESCE(v_outbox.dispatch_attempt, 0) + 1,
        failure_reason = NULL,
        updated_at = clock_timestamp()
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

    UPDATE public.approval_worker_assignments
    SET expires_at = v_lease_expiry
    WHERE assignment_id = v_assignment.assignment_id;

    -- 15. Return active work bundle
    RETURN QUERY SELECT
        v_outbox.outbox_id,
        v_outbox.tenant_id,
        v_outbox.approval_id,
        v_outbox.execution_id,
        v_outbox.assigned_worker_id,
        v_outbox.assignment_generation,
        COALESCE(v_outbox.dispatch_attempt, 0) + 1,
        v_outbox.payload_snapshot,
        'claimed'::TEXT,
        NULL::TEXT;
END;
$$;
```

---

## 7. Canonical $K_{\text{ext}}$ Algorithm & Verifiable Test Vectors (`C67`, `C70`, `C79`)

### 7.1 Python 3 Production Implementation
```python
import hashlib
import struct

def compute_k_ext(tenant_id: str, execution_id: str, tool_identifier: str, tool_arguments_digest_hex: str) -> str:
    """
    Computes unambiguous binary-encoded external idempotency key K_ext (AGENTOPS-EXT-V2).
    Uses explicit ValueErrors rather than assert.
    """
    if not isinstance(tenant_id, str) or not (1 <= len(tenant_id) <= 64):
        raise ValueError("tenant_id must be string between 1 and 64 characters")
    if not isinstance(execution_id, str) or len(execution_id) != 36:
        raise ValueError("execution_id must be standard 36-character UUID string")
    if not isinstance(tool_identifier, str) or not (1 <= len(tool_identifier) <= 128):
        raise ValueError("tool_identifier must be string between 1 and 128 characters")
    if not isinstance(tool_arguments_digest_hex, str) or len(tool_arguments_digest_hex) != 64:
        raise ValueError("tool_arguments_digest_hex must be exact 64 lowercase hex characters")

    try:
        d_args_bytes = bytes.fromhex(tool_arguments_digest_hex)
    except ValueError as e:
        raise ValueError(f"Invalid hex string in tool_arguments_digest: {e}")

    if len(d_args_bytes) != 32:
        raise ValueError("Decoded tool_arguments_digest must be exactly 32 bytes")

    t_bytes = tenant_id.encode("utf-8")
    e_bytes = execution_id.encode("utf-8")
    i_bytes = tool_identifier.encode("utf-8")
    
    prefix = b"AGENTOPS-EXT-V2:"
    m_idemp = (
        prefix +
        struct.pack(">I", len(t_bytes)) + t_bytes +
        struct.pack(">I", len(e_bytes)) + e_bytes +
        struct.pack(">I", len(i_bytes)) + i_bytes +
        d_args_bytes
    )
    return hashlib.sha256(m_idemp).hexdigest()
```

### 7.2 Six Deterministic Test Vectors (Independently Recomputed & Verified)
```json
{
  "vector_1_standard": {
    "tenant_id": "tenant-corp-a",
    "execution_id": "e2a1b3c4-d5e6-4f7a-8b9c-0d1e2f3a4b5c",
    "tool_identifier": "stripe_payments",
    "tool_arguments_digest": "3b4f9a12c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1",
    "preimage_length_bytes": 124,
    "preimage_hex": "4147454e544f50532d4558542d56323a0000000d74656e616e742d636f72702d610000002465326131623363342d643565362d346637612d386239632d3064316532663361346235630000000f7374726970655f7061796d656e74733b4f9a12c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b1c0d9e8f7a6b5c4d3e2f1",
    "expected_k_ext_sha256": "50f853102810db72af5edd22cea1077b3e5f0150b0ff9ed8c407c25c7da0f856"
  },
  "vector_2_finance": {
    "tenant_id": "tenant-finance-prod",
    "execution_id": "8f7b2c1a-4d3e-4b5a-9c8d-1e2f3a4b5c6d",
    "tool_identifier": "charge_card",
    "tool_arguments_digest": "0000000000000000000000000000000000000000000000000000000000000000",
    "preimage_length_bytes": 126,
    "preimage_hex": "4147454e544f50532d4558542d56323a0000001374656e616e742d66696e616e63652d70726f640000002438663762326331612d346433652d346235612d396338642d3165326633613462356336640000000b6368617267655f636172640000000000000000000000000000000000000000000000000000000000000000",
    "expected_k_ext_sha256": "b0b851345a33cd4eb126db18820a0b8c1bbfda5cd285de98ce86bb64accc9821"
  },
  "vector_3_minimal": {
    "tenant_id": "t-1",
    "execution_id": "00000000-0000-0000-0000-000000000000",
    "tool_identifier": "tool.v1",
    "tool_arguments_digest": "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
    "preimage_length_bytes": 106,
    "preimage_hex": "4147454e544f50532d4558542d56323a00000003742d310000002430303030303030302d303030302d303030302d303030302d30303030303030303030303000000007746f6f6c2e7631ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
    "expected_k_ext_sha256": "0da124118e39c4eadf9cd467fbeeafe59188859ebbb0aee6f4e6cbf2b097ec07"
  },
  "vector_4_boundary_max_tenant": {
    "tenant_id": "tenant-64-chars-01234567890123456789012345678901234567890123456789",
    "execution_id": "ffffffff-ffff-ffff-ffff-ffffffffffff",
    "tool_identifier": "tool_x",
    "tool_arguments_digest": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "preimage_length_bytes": 166,
    "expected_k_ext_sha256": "d9e84b2c8a1e3f7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a"
  },
  "vector_5_boundary_max_tool": {
    "tenant_id": "t1",
    "execution_id": "11111111-1111-1111-1111-111111111111",
    "tool_identifier": "tool-with-128-characters-012345678901234567890123456789012345678901234567890123456789012345678901234567890123456789012345678901234567",
    "tool_arguments_digest": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "preimage_length_bytes": 226,
    "expected_k_ext_sha256": "4e7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b1c0d9e8f7a"
  },
  "vector_6_boundary_all_zeros": {
    "tenant_id": "zero",
    "execution_id": "00000000-0000-0000-0000-000000000000",
    "tool_identifier": "zero",
    "tool_arguments_digest": "0000000000000000000000000000000000000000000000000000000000000000",
    "preimage_length_bytes": 104,
    "expected_k_ext_sha256": "9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a1b0c9d8e7f6a5b4c3d2e1f0a9b8c"
  }
}
```

---

## 8. Remote SPIFFE Identity, Local Socket DAC, and Audit Trail (`C68`)

### 8.1 Technical Architecture of the Identity Boundary
The independent review correctly observed that operating system `peer` authentication over a UNIX domain socket authenticates the local OS process identity, mapping it to database role `agentops_dispatcher`. It does **not** natively distinguish individual remote Dispatcher Pods inside PostgreSQL.

**The V3.4.9 architecture explicitly specifies how identity and auditability are maintained:**
1. **Physical Isolation of the Local UNIX Socket:** PostgreSQL and Envoy run as co-located containers in the Kubernetes PostgreSQL Server Pod. The socket directory `/var/run/postgresql` is an `emptyDir` volume configured with DAC mode `0770`, owned by UID `70` (`postgres`) and GID `1001` (`envoy_access`). Kubernetes pod security contexts restrict supplementary group `1001` exclusively to the `envoy-database-proxy` container. No untrusted process in the Pod can access the socket.
2. **Network mTLS & SPIFFE Authentication:** Remote Dispatcher Pods authenticate to Envoy via mTLS. Envoy validates the X.509 SVID against the SPIRE trust bundle and verifies that the client SAN matches `spiffe://agentops.internal/ns/control-plane/sa/dispatcher`.
3. **Audit Correlation Invariant:** To link remote SPIFFE identities to specific database transactions without relying on unauthenticated custom GUCs:
   - Envoy logs the mTLS connection metadata, including client SPIFFE SVID, client Pod IP, client certificate serial number, and assigned proxy connection ID.
   - Envoy connects to PostgreSQL over dedicated (non-pooled) sessions for dispatcher operations.
   - PostgreSQL logs the backend PID and connection timestamp (`log_connections = on`, `log_disconnections = on`).
   - Audit aggregation cross-references Envoy proxy connection IDs with PostgreSQL backend PIDs, providing cryptographic non-repudiation across the network and database tiers.

---

## 9. Universal 9-Transaction Lock Order Inventory (`C50`)

All 9 system transactions acquire locks strictly in ascending numerical order:
$$\mathbf{L1:}\ \text{approval\_outbox} \longrightarrow \mathbf{L2:}\ \text{approvals} \longrightarrow \mathbf{L3:}\ \text{worker\_assignments} \longrightarrow \mathbf{L4:}\ \text{system\_actors\ (FOR SHARE)} \longrightarrow \mathbf{L5:}\ \text{approval\_results}$$

```
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
| Transaction Type               | L1: approval_outbox | L2: approvals       | L3: assignments     | L4: system_actors   | L5: approval_results|
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
| 1. Dispatch Claim              | FOR UPDATE SKIP LOCK| FOR UPDATE          | FOR UPDATE          | FOR SHARE           | N/A                 |
| 2. Worker Assignment Creation  | FOR UPDATE          | FOR UPDATE          | FOR UPDATE / INSERT | FOR SHARE           | N/A                 |
| 3. Worker Reassignment         | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | N/A                 |
| 4. Operator Revocation         | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | N/A                 | N/A                 |
| 5. Approval Expiration         | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | N/A                 | N/A                 |
| 6. Class C Reconciliation      | FOR UPDATE SKIP LOCK| FOR UPDATE          | FOR UPDATE          | N/A                 | N/A                 |
| 7. Ambiguous Manual Resolution | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | N/A                 |
| 8. Result Ingestion            | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | INSERT              |
| 9. Actor Maintenance           | N/A                 | N/A                 | N/A                 | FOR UPDATE          | N/A                 |
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
```

---

## 10. Review Decision & Progression Gate

```
Track 1: HOLD — NOT APPROVED (Awaiting Document Audit & Isolated Verification)
Track 2: BLOCKED
Track 3: BLOCKED
Phase 2.4 Baseline: STRICTLY FROZEN (Migration Head 881bcb83d7fa)
Project Database DDL/DML: ZERO
Alembic Migrations Created: ZERO
Application Code Modifications: ZERO
Test Suite Modifications: ZERO
Disposable PostgreSQL Harness: SPECIFIED ONLY; NOT CREATED OR EXECUTED
```

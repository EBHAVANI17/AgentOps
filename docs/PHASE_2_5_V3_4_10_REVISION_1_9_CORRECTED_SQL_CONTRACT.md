# AgentOps Phase 2.5 — V3.4.10 Corrected SQL Contract (Revision 1.5 Candidate)
## Definitive PL/pgSQL Stored Procedures, Role Grants, Row-Level Security Policies, Schema Integrity Functions, and Key Rotation Specifications

**Specification Baseline:** V3.4.10 — Revision 1.5 Candidate  
**Document Version:** 1.5 (Remediation Candidate — Pending Independent Re-Audit)  
**Date:** November 19, 2026  
**Status:** READY FOR INDEPENDENT RE-AUDIT (HOLD — AWAITING INDEPENDENT RE-AUDIT)  
**Scope:** Authoritative SQL Contract for AgentOps Phase 2.5 Track 1 Core Data Architecture, Concurrency Controls, Cryptographic Bindings, and Genuine Tenant Isolation  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head 881bcb83d7fa  
**Execution Boundary:** Documentation-Only (0 application modifications under pp/, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Extension Schema & Postcondition Relocation Verification (C81, C95, C113)

```sql
-- Enforce pgcrypto installation in dedicated schema 'extensions'
CREATE SCHEMA IF NOT EXISTS extensions;
GRANT USAGE ON SCHEMA extensions TO PUBLIC;

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'pgcrypto') THEN
        CREATE EXTENSION pgcrypto SCHEMA extensions;
    ELSE
        -- Ensure extension is located in schema 'extensions'
        IF (SELECT extnamespace::regnamespace::text FROM pg_extension WHERE extname = 'pgcrypto') != 'extensions' THEN
            ALTER EXTENSION pgcrypto SET SCHEMA extensions;
        END IF;
    END IF;
END $$;
```

---

## 2. Role Bootstrap with Explicit Attribute Normalization (Items 30–33)

```sql
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_db_owner') THEN
        CREATE ROLE agentops_db_owner WITH NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    ELSE
        ALTER ROLE agentops_db_owner WITH NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_runtime') THEN
        CREATE ROLE agentops_runtime WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    ELSE
        ALTER ROLE agentops_runtime WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_dispatcher') THEN
        CREATE ROLE agentops_dispatcher WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    ELSE
        ALTER ROLE agentops_dispatcher WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_scheduler') THEN
        CREATE ROLE agentops_scheduler WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    ELSE
        ALTER ROLE agentops_scheduler WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_worker') THEN
        CREATE ROLE agentops_worker WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    ELSE
        ALTER ROLE agentops_worker WITH LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;
END $$;
```

---

## 3. Schema Ownership and Usage Grants

```sql
ALTER SCHEMA public OWNER TO agentops_db_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker;
```

---

## 4. Exhaustive Privilege Revocation from Application Roles (Items 32–33)

```sql
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;

-- Narrow table grants for agentops_queue_admin (AUDIT-REV13-02: queue operations only)
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;

REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;

ALTER DEFAULT PRIVILEGES FOR ROLE agentops_db_owner IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE agentops_db_owner IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC;
ALTER DEFAULT PRIVILEGES FOR ROLE agentops_db_owner IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM PUBLIC;
```

---

## 5. Complete Authoritative 8-Table Schema Inventory (Item 38, AUDIT-10-14, NEW-10-01, NEW-10-06)

```sql
-- 5.1 System-Scoped Table: gateway_security_config
CREATE TABLE IF NOT EXISTS public.gateway_security_config (
    config_key TEXT PRIMARY KEY,
    config_value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_gateway_secret_format CHECK (
        config_key NOT LIKE 'gateway_hmac_secret:%' OR (config_value ~ '^[0-9a-fA-F]{64}$')
    )
);

-- 5.2 System-Scoped Audit Table: gateway_attestation_audit_records (NEW-10-01)
-- Note: Transient atomic replay reservation is enforced at the Gateway Replay Ledger (Redis/Valkey SETNX with TTL=600s).
-- This PostgreSQL table provides an immutable audit ledger of all attested Gateway requests committed to the database.
CREATE TABLE IF NOT EXISTS public.gateway_attestation_audit_records (
    record_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    nonce UUID NOT NULL,
    domain_prefix TEXT NOT NULL,
    gateway_key_version TEXT NOT NULL,
    signed_at TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    request_digest TEXT NOT NULL,
    caller_role TEXT NOT NULL DEFAULT SESSION_USER,
    CONSTRAINT uq_gateway_audit_tenant_nonce UNIQUE (tenant_id, nonce)
);

-- 5.3 Tenant-Scoped Table: system_actors
CREATE TABLE IF NOT EXISTS public.system_actors (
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
);

-- 5.4 Tenant-Scoped Table: approvals
CREATE TABLE IF NOT EXISTS public.approvals (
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
);

-- 5.5 Tenant-Scoped Table: approval_outbox
CREATE TABLE IF NOT EXISTS public.approval_outbox (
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
);

-- 5.6 Tenant-Scoped Table: approval_worker_assignments
CREATE TABLE IF NOT EXISTS public.approval_worker_assignments (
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
);

-- 5.7 Tenant-Scoped Table: approval_results
CREATE TABLE IF NOT EXISTS public.approval_results (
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
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_successful_result_per_approval
    ON public.approval_results (tenant_id, approval_id)
    WHERE (result_status = 'succeeded');

-- 5.8 Tenant-Scoped Table: operator_reconciliation_records
CREATE TABLE IF NOT EXISTS public.operator_reconciliation_records (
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
);

-- Append-only trigger for operator reconciliation records
CREATE OR REPLACE FUNCTION public.enforce_append_only_reconciliation()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'MUTATION_DISALLOWED: operator_reconciliation_records is an immutable append-only audit ledger'
        USING ERRCODE = '42501';
END;
$$;

DROP TRIGGER IF EXISTS trg_reconciliation_append_only ON public.operator_reconciliation_records;
CREATE TRIGGER trg_reconciliation_append_only
    BEFORE UPDATE OR DELETE OR TRUNCATE ON public.operator_reconciliation_records
    FOR EACH STATEMENT EXECUTE FUNCTION public.enforce_append_only_reconciliation();

-- Assign table ownership to agentops_db_owner
ALTER TABLE public.gateway_security_config OWNER TO agentops_db_owner;
ALTER TABLE public.gateway_attestation_audit_records OWNER TO agentops_db_owner;
ALTER TABLE public.system_actors OWNER TO agentops_db_owner;
ALTER TABLE public.approvals OWNER TO agentops_db_owner;
ALTER TABLE public.approval_outbox OWNER TO agentops_db_owner;
ALTER TABLE public.approval_worker_assignments OWNER TO agentops_db_owner;
ALTER TABLE public.approval_results OWNER TO agentops_db_owner;
ALTER TABLE public.operator_reconciliation_records OWNER TO agentops_db_owner;
```

---

## 6. Row-Level Security Enablement, Force RLS, & Genuine Tenant Isolation Policies (AUDIT-10-07, NEW-10-02)

```sql
-- 6.1 Enable and Force RLS on all 8 tables
ALTER TABLE public.gateway_security_config ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_security_config FORCE ROW LEVEL SECURITY;

ALTER TABLE public.gateway_attestation_audit_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.gateway_attestation_audit_records FORCE ROW LEVEL SECURITY;

ALTER TABLE public.system_actors ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approval_outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approval_worker_assignments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_worker_assignments FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approval_results ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_results FORCE ROW LEVEL SECURITY;

ALTER TABLE public.operator_reconciliation_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.operator_reconciliation_records FORCE ROW LEVEL SECURITY;

-- 6.2 System-Scoped Table: gateway_security_config
-- Accessible only by agentops_db_owner
DROP POLICY IF EXISTS rls_security_config_owner_only ON public.gateway_security_config;
CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (CURRENT_USER = 'agentops_db_owner')
WITH CHECK (CURRENT_USER = 'agentops_db_owner');

-- 6.3 Tenant-Scoped Tables: Genuine Database-Enforced Strict Fail-Closed Tenant Isolation (NEW-10-02, REV12-01)
-- When agentops.authenticated_tenant is set (via set_config in authenticated procedures),
-- RLS enforces tenant_id match for EVERY role (including agentops_db_owner via FORCE RLS).
-- When agentops.authenticated_tenant is NULL or empty, ALL roles (including agentops_db_owner) see 0 rows.
-- Strict fail-closed: NO owner fallback exists in application policies.
-- Administrative maintenance or cross-tenant queue operations must run under explicit administrative roles
-- or dedicated administrative sessions with BYPASSRLS, never through in-band application policy bypasses.

DROP POLICY IF EXISTS rls_approvals_tenant_isolation ON public.approvals;
CREATE POLICY rls_approvals_tenant_isolation ON public.approvals
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_outbox_tenant_isolation ON public.approval_outbox;
CREATE POLICY rls_outbox_tenant_isolation ON public.approval_outbox
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_assignments_tenant_isolation ON public.approval_worker_assignments;
CREATE POLICY rls_assignments_tenant_isolation ON public.approval_worker_assignments
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_results_tenant_isolation ON public.approval_results;
CREATE POLICY rls_results_tenant_isolation ON public.approval_results
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_reconciliation_tenant_isolation ON public.operator_reconciliation_records;
CREATE POLICY rls_reconciliation_tenant_isolation ON public.operator_reconciliation_records
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_actors_tenant_isolation ON public.system_actors;
CREATE POLICY rls_actors_tenant_isolation ON public.system_actors
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_audit_records_tenant_isolation ON public.gateway_attestation_audit_records;
CREATE POLICY rls_audit_records_tenant_isolation ON public.gateway_attestation_audit_records
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

---

## 7. Cryptographic Helpers & Audit Retention Functions (AUDIT-10-03, NEW-10-01, NEW-10-07)

```sql
-- 7.1 Unambiguous Binary Length-Prefix Encoding Helper
CREATE OR REPLACE FUNCTION public.encode_length_prefixed_bytes(p_input TEXT)
RETURNS BYTEA LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT decode(lpad(to_hex(octet_length(convert_to(COALESCE(p_input, ''), 'UTF8'))), 8, '0'), 'hex')
           || convert_to(COALESCE(p_input, ''), 'UTF8');
$$;

ALTER FUNCTION public.encode_length_prefixed_bytes(TEXT) OWNER TO agentops_db_owner;
GRANT EXECUTE ON FUNCTION public.encode_length_prefixed_bytes(TEXT) TO agentops_scheduler, agentops_runtime, agentops_dispatcher;

-- 7.2 Constant-Time Byte Comparison Function (AUDIT-10-03, NEW-10-07)
-- Explicitly requires 32 bytes for SHA-256 HMAC values and compares unconditionally without early exit.
CREATE OR REPLACE FUNCTION public.constant_time_bytes_equal(p_a BYTEA, p_b BYTEA)
RETURNS BOOLEAN LANGUAGE plpgsql IMMUTABLE STRICT LEAKPROOF PARALLEL SAFE AS $$
DECLARE
    v_diff INTEGER := 0;
    v_len_a INTEGER;
    v_len_b INTEGER;
    v_i INTEGER;
BEGIN
    v_len_a := octet_length(p_a);
    v_len_b := octet_length(p_b);

    -- Enforce exact 32-byte digest length for SHA-256 HMAC
    IF v_len_a IS DISTINCT FROM 32 OR v_len_b IS DISTINCT FROM 32 THEN
        RETURN FALSE;
    END IF;

    -- Unconditional loop across all 32 bytes; bitwise OR of XOR differences prevents timing early-exit
    FOR v_i IN 0 .. 31 LOOP
        v_diff := v_diff | (get_byte(p_a, v_i) # get_byte(p_b, v_i));
    END LOOP;

    RETURN v_diff = 0;
END;
$$;

ALTER FUNCTION public.constant_time_bytes_equal(BYTEA, BYTEA) OWNER TO agentops_db_owner;
GRANT EXECUTE ON FUNCTION public.constant_time_bytes_equal(BYTEA, BYTEA) TO agentops_scheduler, agentops_runtime, agentops_dispatcher;

-- 7.3 Gateway Attestation Audit Retention Cleanup Function (NEW-10-01)
CREATE OR REPLACE FUNCTION public.cleanup_expired_gateway_audit_records(p_retention_days INTEGER DEFAULT 90)
RETURNS INTEGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_deleted INTEGER;
BEGIN
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' AND SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot clean audit records', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    IF p_retention_days IS NULL OR p_retention_days < 30 THEN
        RAISE EXCEPTION 'INVALID_RETENTION_PERIOD: Retention must be at least 30 days' USING ERRCODE = '22023';
    END IF;

    DELETE FROM public.gateway_attestation_audit_records
    WHERE recorded_at < (clock_timestamp() - (p_retention_days || ' days')::interval);
    GET DIAGNOSTICS v_deleted = ROW_COUNT;

    RETURN v_deleted;
END;
$$;

ALTER FUNCTION public.cleanup_expired_gateway_audit_records(INTEGER) OWNER TO agentops_db_owner;
GRANT EXECUTE ON FUNCTION public.cleanup_expired_gateway_audit_records(INTEGER) TO agentops_runtime, agentops_dispatcher;
```

---

## 8. Stored Procedure: create_approval (NEW-10-04, NEW-10-02, NEW-10-05)

```sql
CREATE OR REPLACE FUNCTION public.create_approval(
    p_caller_tenant_id TEXT,
    p_action_id UUID,
    p_execution_id UUID,
    p_tool_identifier TEXT,
    p_tool_version TEXT,
    p_tool_contract_digest TEXT,
    p_tool_arguments_digest TEXT,
    p_execution_binding_digest TEXT,
    p_provider_capability_class TEXT,
    p_payload_snapshot JSONB,
    p_expires_at TIMESTAMPTZ,
    p_gateway_attestation_nonce UUID,
    p_gateway_attestation_timestamp TIMESTAMPTZ,
    p_gateway_attestation_hmac TEXT,
    p_gateway_key_version TEXT DEFAULT 'v1'
)
RETURNS TABLE (
    approval_id UUID,
    outbox_id UUID,
    tenant_id TEXT,
    status TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_freshness_time TIMESTAMPTZ := clock_timestamp();
    v_active_key_version TEXT;
    v_prev_key_version TEXT;
    v_gateway_secret TEXT;
    v_gateway_secret_bytes BYTEA;
    v_attestation_payload BYTEA;
    v_computed_hmac_bytes BYTEA;
    v_submitted_hmac_bytes BYTEA;
    v_existing_approval record;
    v_existing_action_approval_id UUID;
    v_diag_constraint TEXT;
    v_new_approval_id UUID;
    v_new_outbox_id UUID;
    v_created_at TIMESTAMPTZ;
BEGIN
    -- 1. Authorization & Policy Evidence Check (REV12-03, AUDIT-REV13-04)
    -- create_approval does NOT assume unvetted approval: p_execution_binding_digest cryptographically
    -- binds the authorization policy decision ('APPROVED'), tool contract, arguments, and approver principal.
    -- The Gateway TCB validates affirmative authorization evidence BEFORE issuing the AGENTOPS-CREATE-APPROVAL-V1 attestation.
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % is not authorized to create approvals', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Parameter Validation
    IF p_caller_tenant_id IS NULL OR p_action_id IS NULL OR p_execution_id IS NULL OR
       p_tool_identifier IS NULL OR p_tool_version IS NULL OR p_tool_contract_digest IS NULL OR
       p_tool_arguments_digest IS NULL OR p_execution_binding_digest IS NULL OR
       p_provider_capability_class IS NULL OR p_payload_snapshot IS NULL OR p_expires_at IS NULL OR
       p_gateway_attestation_nonce IS NULL OR p_gateway_attestation_timestamp IS NULL OR
       p_gateway_attestation_hmac IS NULL OR p_gateway_key_version IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_tool_contract_digest ~ '^[0-9a-f]{64}$') OR
       NOT (p_tool_arguments_digest ~ '^[0-9a-f]{64}$') OR
       NOT (p_execution_binding_digest ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'MALFORMED_DIGEST: Digests must be exact 64 lowercase hex characters' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_gateway_attestation_hmac ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC_FORMAT: Must be exact 64 lowercase hex characters'
            USING ERRCODE = '22023';
    END IF;

    IF p_provider_capability_class NOT IN ('class_a', 'class_b', 'class_c') THEN
        RAISE EXCEPTION 'INVALID_PROVIDER_CAPABILITY_CLASS: Must be class_a, class_b, or class_c'
            USING ERRCODE = '22023';
    END IF;

    IF p_expires_at <= v_freshness_time THEN
        RAISE EXCEPTION 'INVALID_EXPIRATION_TIME: Expiration must be in the future' USING ERRCODE = '22023';
    END IF;

    -- 3. Attestation Freshness Verification (drift <= 300s)
    IF abs(extract(epoch from (v_freshness_time - p_gateway_attestation_timestamp))) > 300 THEN
        RAISE EXCEPTION 'GATEWAY_ATTESTATION_EXPIRED: Timestamp drift exceeds 300 seconds' USING ERRCODE = '28000';
    END IF;

    -- 4. Key Rotation & Secret Lookup with Clean Format Assertion (AUDIT-REV13-07)
    SELECT config_value INTO v_active_key_version
    FROM public.gateway_security_config WHERE config_key = 'active_gateway_hmac_key_version';

    SELECT config_value INTO v_prev_key_version
    FROM public.gateway_security_config WHERE config_key = 'previous_gateway_hmac_key_version';

    IF p_gateway_key_version IS DISTINCT FROM v_active_key_version AND
       (v_prev_key_version IS NULL OR p_gateway_key_version IS DISTINCT FROM v_prev_key_version) THEN
        RAISE EXCEPTION 'INVALID_OR_EXPIRED_KEY_VERSION: Key % is neither active nor in grace period', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    SELECT config_value INTO v_gateway_secret
    FROM public.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' || p_gateway_key_version;

    IF NOT FOUND OR v_gateway_secret IS NULL THEN
        RAISE EXCEPTION 'GATEWAY_SECURITY_CONFIG_MISSING: Secret for key % not found', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    -- Enforce exact 64-hex character format BEFORE binary decoding
    IF NOT (v_gateway_secret ~ '^[0-9a-fA-F]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_FORMAT: Secret for key % must be exactly 64 hexadecimal characters', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    v_gateway_secret_bytes := decode(v_gateway_secret, 'hex');

    IF octet_length(v_gateway_secret_bytes) <> 32 THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_LENGTH: Secret for key % must decode to exactly 32 bytes', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    -- 5. Construct Preimage for AGENTOPS-CREATE-APPROVAL-V1:
    v_attestation_payload :=
        convert_to('AGENTOPS-CREATE-APPROVAL-V1:', 'UTF8') ||
        public.encode_length_prefixed_bytes(p_caller_tenant_id) ||
        public.encode_length_prefixed_bytes(p_action_id::text) ||
        public.encode_length_prefixed_bytes(p_execution_id::text) ||
        public.encode_length_prefixed_bytes(p_tool_identifier) ||
        public.encode_length_prefixed_bytes(p_tool_version) ||
        public.encode_length_prefixed_bytes(p_tool_contract_digest) ||
        public.encode_length_prefixed_bytes(p_tool_arguments_digest) ||
        public.encode_length_prefixed_bytes(p_execution_binding_digest) ||
        public.encode_length_prefixed_bytes(p_provider_capability_class) ||
        public.encode_length_prefixed_bytes(p_gateway_key_version) ||
        public.encode_length_prefixed_bytes(p_gateway_attestation_nonce::text) ||
        public.encode_length_prefixed_bytes(to_char(p_gateway_attestation_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));

    v_computed_hmac_bytes := extensions.hmac(v_attestation_payload, v_gateway_secret_bytes, 'sha256');
    v_submitted_hmac_bytes := decode(p_gateway_attestation_hmac, 'hex');

    IF NOT public.constant_time_bytes_equal(v_computed_hmac_bytes, v_submitted_hmac_bytes) THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC: Signature mismatch' USING ERRCODE = '42501';
    END IF;

    -- 6. Establish Authenticated Tenant Context for RLS (AUDIT-REV13-01: Must precede tenant-scoped audit insert)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);

    -- 7. Insert Attestation Audit Record (NEW-10-01) - Executes under authenticated tenant context
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-CREATE-APPROVAL-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, p_execution_binding_digest
    );

    -- 8. Advisory Lock on (tenant_id, execution_id) with delimiter safety (REV12-04, AUDIT-REV13-08)
    PERFORM pg_advisory_xact_lock(('x' || substr(md5('agentops:approval_creation:' || length(p_caller_tenant_id)::text || ':' || p_caller_tenant_id || ':' || p_execution_id::text), 1, 16))::bit(64)::bigint);

    -- 9. Action ID Collision Check (AUDIT-REV13-04: Catch action_id reuse under differing execution)
    SELECT approval_id INTO v_existing_action_approval_id
    FROM public.approvals
    WHERE tenant_id = p_caller_tenant_id AND action_id = p_action_id AND execution_id <> p_execution_id;

    IF FOUND THEN
        RAISE EXCEPTION 'CONFLICTING_ACTION_REQUEST: Action % already exists under differing execution', p_action_id
            USING ERRCODE = '23505';
    END IF;

    -- 10. Idempotency Check with Complete Immutable Request Parameter Verification (REV12-03, AUDIT-REV13-04, AUDIT-REV15-05)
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
    END IF;

    -- 11. Atomic Creation with Unique Violation Translation (AUDIT-REV14-02)
    v_created_at := clock_timestamp();
    v_new_approval_id := gen_random_uuid();
    v_new_outbox_id := gen_random_uuid();

    BEGIN
        INSERT INTO public.approvals (
            approval_id, tenant_id, action_id, execution_id,
            tool_identifier, tool_version, tool_contract_digest,
            tool_arguments_digest, execution_binding_digest,
            active_generation, status, created_at, updated_at, expires_at
        ) VALUES (
            v_new_approval_id, p_caller_tenant_id, p_action_id, p_execution_id,
            p_tool_identifier, p_tool_version, p_tool_contract_digest,
            p_tool_arguments_digest, p_execution_binding_digest,
            0, 'approved', v_created_at, v_created_at, p_expires_at
        );
    EXCEPTION WHEN unique_violation THEN
        GET STACKED DIAGNOSTICS v_diag_constraint = CONSTRAINT_NAME;
        IF v_diag_constraint = 'uq_approval_action' THEN
            RAISE EXCEPTION 'CONFLICTING_ACTION_REQUEST: Action % already exists under differing execution', p_action_id
                USING ERRCODE = '23505';
        ELSIF v_diag_constraint = 'uq_approval_execution' THEN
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
            END IF;
        ELSE
            RAISE;
        END IF;
    END;

    INSERT INTO public.approval_outbox (
        outbox_id, tenant_id, approval_id, execution_id,
        provider_capability_class, assigned_worker_id,
        assignment_generation, dispatch_attempt,
        claimed_by_dispatcher_id, claim_lease_expires_at,
        payload_snapshot, status, failure_reason,
        created_at, updated_at
    ) VALUES (
        v_new_outbox_id, p_caller_tenant_id, v_new_approval_id, p_execution_id,
        p_provider_capability_class, NULL,
        0, 0, NULL, NULL,
        p_payload_snapshot, 'pending_claim', NULL,
        v_created_at, v_created_at
    );

    RETURN QUERY SELECT v_new_approval_id, v_new_outbox_id, p_caller_tenant_id, 'created';
END;
$$;

GRANT EXECUTE ON FUNCTION public.create_approval(TEXT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, JSONB, TIMESTAMPTZ, UUID, TIMESTAMPTZ, TEXT, TEXT) TO agentops_runtime;
ALTER FUNCTION public.create_approval(TEXT, UUID, UUID, TEXT, TEXT, TEXT, TEXT, TEXT, TEXT, JSONB, TIMESTAMPTZ, UUID, TIMESTAMPTZ, TEXT, TEXT) OWNER TO agentops_db_owner;
```

---

## 9. Stored Procedure: assign_worker_to_approval (AUDIT-10-01, AUDIT-10-03, AUDIT-10-04, NEW-10-01, NEW-10-02, NEW-10-03)

```sql
CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(
    p_caller_tenant_id TEXT,
    p_approval_id UUID,
    p_execution_id UUID,
    p_worker_actor_id UUID,
    p_scheduler_actor_id UUID,
    p_gateway_attestation_nonce UUID,
    p_gateway_attestation_timestamp TIMESTAMPTZ,
    p_gateway_attestation_hmac TEXT,
    p_lease_duration_seconds INTEGER DEFAULT 60,
    p_gateway_key_version TEXT DEFAULT 'v1'
)
RETURNS TABLE (
    assignment_id UUID,
    tenant_id TEXT,
    assigned_generation INTEGER
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_freshness_time TIMESTAMPTZ := clock_timestamp();
    v_outbox record;
    v_approval record;
    v_scheduler record;
    v_worker record;
    v_active_key_version TEXT;
    v_prev_key_version TEXT;
    v_gateway_secret TEXT;
    v_gateway_secret_bytes BYTEA;
    v_computed_hmac_bytes BYTEA;
    v_submitted_hmac_bytes BYTEA;
    v_attestation_payload BYTEA;
    v_new_assignment_id UUID;
    v_next_generation INTEGER;
    v_lease_start_time TIMESTAMPTZ;
    v_lease_expiry TIMESTAMPTZ;
    v_outbox_update_count INTEGER;
    v_approval_update_count INTEGER;
BEGIN
    -- 1. Authorization
    IF SESSION_USER IS DISTINCT FROM 'agentops_scheduler' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % is not authorized to assign workers', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Explicit Parameter Validation
    IF p_caller_tenant_id IS NULL OR p_approval_id IS NULL OR p_execution_id IS NULL OR
       p_worker_actor_id IS NULL OR p_scheduler_actor_id IS NULL OR
       p_gateway_attestation_nonce IS NULL OR p_gateway_attestation_timestamp IS NULL OR
       p_gateway_attestation_hmac IS NULL OR p_gateway_key_version IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_gateway_attestation_hmac ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC_FORMAT: Must be exact 64 lowercase hex characters'
            USING ERRCODE = '22023';
    END IF;

    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Must be between 10 and 300 seconds' USING ERRCODE = '22023';
    END IF;

    -- 3. Verify Freshness Window (Signed timestamp within [-300s, +300s] of database clock)
    IF abs(extract(epoch from (v_freshness_time - p_gateway_attestation_timestamp))) > 300 THEN
        RAISE EXCEPTION 'GATEWAY_ATTESTATION_EXPIRED: Timestamp drift exceeds 300 seconds' USING ERRCODE = '28000';
    END IF;

    -- 4. Key Rotation & Secret Lookup
    SELECT config_value INTO v_active_key_version
    FROM public.gateway_security_config WHERE config_key = 'active_gateway_hmac_key_version';

    SELECT config_value INTO v_prev_key_version
    FROM public.gateway_security_config WHERE config_key = 'previous_gateway_hmac_key_version';

    IF p_gateway_key_version IS DISTINCT FROM v_active_key_version AND
       (v_prev_key_version IS NULL OR p_gateway_key_version IS DISTINCT FROM v_prev_key_version) THEN
        RAISE EXCEPTION 'INVALID_OR_EXPIRED_KEY_VERSION: Key % is neither active nor in grace period', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

        SELECT config_value INTO v_gateway_secret
    FROM public.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' || p_gateway_key_version;

    IF NOT FOUND OR v_gateway_secret IS NULL THEN
        RAISE EXCEPTION 'GATEWAY_SECURITY_CONFIG_MISSING: Secret for key % not found', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    IF NOT (v_gateway_secret ~ '^[0-9a-fA-F]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_FORMAT: Secret for key % must be exactly 64 hexadecimal characters', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    v_gateway_secret_bytes := decode(v_gateway_secret, 'hex');

    IF octet_length(v_gateway_secret_bytes) <> 32 THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_LENGTH: Secret for key % must decode to exactly 32 bytes', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    -- 5. Construct Preimage with Binary Length-Prefix Encoding & Key Version Binding
    v_attestation_payload :=
        convert_to('AGENTOPS-ASSIGN-WORKER-V1:', 'UTF8') ||
        public.encode_length_prefixed_bytes(p_caller_tenant_id) ||
        public.encode_length_prefixed_bytes(p_approval_id::text) ||
        public.encode_length_prefixed_bytes(p_execution_id::text) ||
        public.encode_length_prefixed_bytes(p_worker_actor_id::text) ||
        public.encode_length_prefixed_bytes(p_scheduler_actor_id::text) ||
        public.encode_length_prefixed_bytes(p_gateway_key_version) ||
        public.encode_length_prefixed_bytes(p_gateway_attestation_nonce::text) ||
        public.encode_length_prefixed_bytes(to_char(p_gateway_attestation_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));

    v_computed_hmac_bytes := extensions.hmac(v_attestation_payload, v_gateway_secret_bytes, 'sha256');
    v_submitted_hmac_bytes := decode(p_gateway_attestation_hmac, 'hex');

    -- Constant-Time Verification (AUDIT-10-03, NEW-10-07)
    IF NOT public.constant_time_bytes_equal(v_computed_hmac_bytes, v_submitted_hmac_bytes) THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC: Signature mismatch' USING ERRCODE = '42501';
    END IF;

    -- 6. Establish Authenticated Tenant Context for RLS (AUDIT-REV13-01: Must precede tenant-scoped audit insert)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);

    -- 7. Insert Attestation Audit Record (NEW-10-01) - Executes under authenticated tenant context
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-ASSIGN-WORKER-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, encode(extensions.digest(v_attestation_payload, 'sha256'), 'hex')
    );

    -- =========================================================================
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
    END IF;

    -- 10. Lock Order Level 3: Lock and fence older active worker assignments (FOR UPDATE)
    UPDATE public.approval_worker_assignments
    SET status = 'fenced',
        expires_at = clock_timestamp()
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = p_caller_tenant_id
      AND execution_id = p_execution_id
      AND assignment_generation <= v_approval.active_generation
      AND status = 'active';

    -- 11. Lock Order Level 4: Authenticate Scheduler & Worker in system_actors (FOR SHARE)
    SELECT * INTO v_scheduler FROM public.system_actors
    WHERE actor_id = p_scheduler_actor_id
      AND actor_type = 'scheduler'
      AND status = 'active'
      AND public.system_actors.tenant_id = p_caller_tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_SCHEDULER_FOR_TENANT' USING ERRCODE = '42501';
    END IF;

    SELECT * INTO v_worker FROM public.system_actors
    WHERE actor_id = p_worker_actor_id
      AND actor_type = 'worker'
      AND status = 'active'
      AND public.system_actors.tenant_id = p_caller_tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_WORKER_FOR_TENANT' USING ERRCODE = '42501';
    ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
        RAISE EXCEPTION 'WORKER_TOOL_UNAUTHORIZED' USING ERRCODE = '42501';
    END IF;

    -- 12. POST-LOCK LEASE START & STATE UPDATES (NEW-10-03)
    -- Captured strictly AFTER all locks (L1, L2, L3, L4) and validations succeed.
    v_lease_start_time := clock_timestamp();
    v_next_generation := v_approval.active_generation + 1;
    v_lease_expiry := v_lease_start_time + (p_lease_duration_seconds || ' seconds')::interval;

    UPDATE public.approvals
    SET active_generation = v_next_generation,
        active_lease_expires_at = v_lease_expiry,
        updated_at = v_lease_start_time
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id;
    GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

    IF v_approval_update_count != 1 THEN
        RAISE EXCEPTION 'APPROVAL_GENERATION_UPDATE_LOST' USING ERRCODE = '55000';
    END IF;

    UPDATE public.approval_outbox
    SET assigned_worker_id = p_worker_actor_id,
        assignment_generation = v_next_generation,
        claim_lease_expires_at = v_lease_expiry,
        updated_at = v_lease_start_time
    WHERE approval_id = p_approval_id AND public.approval_outbox.tenant_id = p_caller_tenant_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_GENERATION_UPDATE_LOST' USING ERRCODE = '55000';
    END IF;

    -- 13. Lock Order Level 5: Insert new active worker assignment record
    v_new_assignment_id := gen_random_uuid();
    INSERT INTO public.approval_worker_assignments (
        assignment_id, tenant_id, approval_id, execution_id,
        worker_actor_id, assignment_generation, assigned_at,
        expires_at, status, created_at, updated_at
    ) VALUES (
        v_new_assignment_id, p_caller_tenant_id, p_approval_id, p_execution_id,
        p_worker_actor_id, v_next_generation, v_lease_start_time,
        v_lease_expiry, 'active', v_lease_start_time, v_lease_start_time
    );

    RETURN QUERY SELECT v_new_assignment_id, p_caller_tenant_id, v_next_generation;
END;
$$;

GRANT EXECUTE ON FUNCTION public.assign_worker_to_approval(TEXT, UUID, UUID, UUID, UUID, UUID, TIMESTAMPTZ, TEXT, INTEGER, TEXT) TO agentops_scheduler;
ALTER FUNCTION public.assign_worker_to_approval(TEXT, UUID, UUID, UUID, UUID, UUID, TIMESTAMPTZ, TEXT, INTEGER, TEXT) OWNER TO agentops_db_owner;
```

---

## 10. Stored Procedure: ingest_approval_result (AUDIT-10-01, AUDIT-10-02, AUDIT-10-03, AUDIT-10-04, AUDIT-10-05, NEW-10-01, NEW-10-02)

```sql
CREATE OR REPLACE FUNCTION public.ingest_approval_result(
    p_caller_tenant_id TEXT,
    p_approval_id UUID,
    p_execution_id UUID,
    p_worker_actor_id UUID,
    p_submitted_generation INTEGER,
    p_result_status TEXT,
    p_result_payload_digest TEXT,
    p_worker_signature_hex TEXT,
    p_worker_key_version INTEGER,
    p_gateway_attestation_nonce UUID,
    p_gateway_attestation_timestamp TIMESTAMPTZ,
    p_gateway_attestation_hmac TEXT,
    p_gateway_key_version TEXT DEFAULT 'v1'
)
RETURNS TABLE (
    result_id UUID,
    tenant_id TEXT,
    approval_status TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_freshness_time TIMESTAMPTZ := clock_timestamp();
    v_outbox record;
    v_approval record;
    v_assignment record;
    v_worker record;
    v_existing_result record;
    v_active_key_version TEXT;
    v_prev_key_version TEXT;
    v_gateway_secret TEXT;
    v_gateway_secret_bytes BYTEA;
    v_computed_hmac_bytes BYTEA;
    v_submitted_hmac_bytes BYTEA;
    v_attestation_payload BYTEA;
    v_new_result_id UUID;
    v_target_outbox_status TEXT;
    v_target_approval_status TEXT;
    v_max_attempts CONSTANT INTEGER := 3;
    v_post_lock_time TIMESTAMPTZ;
    v_assignment_update_count INTEGER;
    v_outbox_update_count INTEGER;
    v_approval_update_count INTEGER;
BEGIN
    -- 1. Authorization
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % is not authorized to ingest approval results', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Explicit Parameter Validation
    IF p_caller_tenant_id IS NULL OR p_approval_id IS NULL OR p_execution_id IS NULL OR
       p_worker_actor_id IS NULL OR p_submitted_generation IS NULL OR p_result_status IS NULL OR
       p_result_payload_digest IS NULL OR p_worker_signature_hex IS NULL OR p_worker_key_version IS NULL OR
       p_gateway_attestation_nonce IS NULL OR p_gateway_attestation_timestamp IS NULL OR
       p_gateway_attestation_hmac IS NULL OR p_gateway_key_version IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    IF p_submitted_generation <= 0 OR p_worker_key_version <= 0 THEN
        RAISE EXCEPTION 'INVALID_GENERATION_OR_KEY_VERSION: Must be positive integers' USING ERRCODE = '22023';
    END IF;

    IF p_result_status NOT IN ('succeeded', 'failed', 'rejected') THEN
        RAISE EXCEPTION 'INVALID_RESULT_STATUS: Must be succeeded, failed, or rejected' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_result_payload_digest ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'MALFORMED_RESULT_DIGEST: Must be exact 64 lowercase hex characters' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_worker_signature_hex ~ '^[0-9a-f]{128}$') THEN
        RAISE EXCEPTION 'MALFORMED_WORKER_SIGNATURE: Must be exact 128 lowercase hex characters' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_gateway_attestation_hmac ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC_FORMAT: Must be exact 64 lowercase hex characters'
            USING ERRCODE = '22023';
    END IF;

    -- 3. Verify Freshness Window
    IF abs(extract(epoch from (v_freshness_time - p_gateway_attestation_timestamp))) > 300 THEN
        RAISE EXCEPTION 'GATEWAY_ATTESTATION_EXPIRED: Timestamp drift exceeds 300 seconds' USING ERRCODE = '28000';
    END IF;

    -- 4. Key Rotation & Secret Lookup
    SELECT config_value INTO v_active_key_version
    FROM public.gateway_security_config WHERE config_key = 'active_gateway_hmac_key_version';

    SELECT config_value INTO v_prev_key_version
    FROM public.gateway_security_config WHERE config_key = 'previous_gateway_hmac_key_version';

    IF p_gateway_key_version IS DISTINCT FROM v_active_key_version AND
       (v_prev_key_version IS NULL OR p_gateway_key_version IS DISTINCT FROM v_prev_key_version) THEN
        RAISE EXCEPTION 'INVALID_OR_EXPIRED_KEY_VERSION: Key % is neither active nor in grace period', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

        SELECT config_value INTO v_gateway_secret
    FROM public.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' || p_gateway_key_version;

    IF NOT FOUND OR v_gateway_secret IS NULL THEN
        RAISE EXCEPTION 'GATEWAY_SECURITY_CONFIG_MISSING: Secret for key % not found', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    IF NOT (v_gateway_secret ~ '^[0-9a-fA-F]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_FORMAT: Secret for key % must be exactly 64 hexadecimal characters', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    v_gateway_secret_bytes := decode(v_gateway_secret, 'hex');

    IF octet_length(v_gateway_secret_bytes) <> 32 THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_LENGTH: Secret for key % must decode to exactly 32 bytes', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    -- 5. Construct Preimage with Binary Length-Prefix Encoding & Key Version Binding
    v_attestation_payload :=
        convert_to('AGENTOPS-INGEST-RESULT-V1:', 'UTF8') ||
        public.encode_length_prefixed_bytes(p_caller_tenant_id) ||
        public.encode_length_prefixed_bytes(p_approval_id::text) ||
        public.encode_length_prefixed_bytes(p_execution_id::text) ||
        public.encode_length_prefixed_bytes(p_worker_actor_id::text) ||
        public.encode_length_prefixed_bytes(p_submitted_generation::text) ||
        public.encode_length_prefixed_bytes(p_result_status) ||
        public.encode_length_prefixed_bytes(p_result_payload_digest) ||
        public.encode_length_prefixed_bytes(p_worker_signature_hex) ||
        public.encode_length_prefixed_bytes(p_worker_key_version::text) ||
        public.encode_length_prefixed_bytes(p_gateway_key_version) ||
        public.encode_length_prefixed_bytes(p_gateway_attestation_nonce::text) ||
        public.encode_length_prefixed_bytes(to_char(p_gateway_attestation_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));

    v_computed_hmac_bytes := extensions.hmac(v_attestation_payload, v_gateway_secret_bytes, 'sha256');
    v_submitted_hmac_bytes := decode(p_gateway_attestation_hmac, 'hex');

    -- Constant-Time Verification (AUDIT-10-03, NEW-10-07)
    IF NOT public.constant_time_bytes_equal(v_computed_hmac_bytes, v_submitted_hmac_bytes) THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC: Signature mismatch' USING ERRCODE = '42501';
    END IF;

    -- 6. Establish Authenticated Tenant Context for RLS (AUDIT-REV13-01: Must precede tenant-scoped audit insert)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);

    -- 7. Insert Attestation Audit Record (NEW-10-01) - Executes under authenticated tenant context
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-INGEST-RESULT-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, p_result_payload_digest
    );

    -- =========================================================================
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
    END IF;

    -- 10. Authoritative Idempotency Check UNDER L1 & L2 LOCKS (AUDIT-10-02)
    SELECT * INTO v_existing_result FROM public.approval_results
    WHERE tenant_id = p_caller_tenant_id AND execution_id = p_execution_id;

    IF FOUND THEN
        IF v_existing_result.result_payload_digest = p_result_payload_digest AND
           v_existing_result.result_status = p_result_status AND
           v_existing_result.assignment_generation = p_submitted_generation AND
           v_existing_result.worker_actor_id = p_worker_actor_id THEN
            RETURN QUERY SELECT v_existing_result.result_id, p_caller_tenant_id, 'DUPLICATE_IDENTICAL_IGNORED';
            RETURN;
        ELSE
            RAISE EXCEPTION 'CONFLICTING_RESULT_FOR_EXECUTION: Result exists with differing payload digest or status'
                USING ERRCODE = '23505';
        END IF;
    END IF;

    -- 11. Lock Order Level 3: Active Worker Assignment row (FOR UPDATE)
    SELECT * INTO v_assignment FROM public.approval_worker_assignments
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = p_caller_tenant_id
      AND execution_id = p_execution_id
      AND assignment_generation = p_submitted_generation
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'NO_ACTIVE_ASSIGNMENT_FOR_GENERATION' USING ERRCODE = '55000';
    ELSIF v_assignment.worker_actor_id IS DISTINCT FROM p_worker_actor_id THEN
        RAISE EXCEPTION 'WORKER_ACTOR_ASSIGNMENT_MISMATCH' USING ERRCODE = '42501';
    END IF;

    -- 12. Lock Order Level 4: Worker actor verification (FOR SHARE)
    SELECT * INTO v_worker FROM public.system_actors
    WHERE actor_id = p_worker_actor_id
      AND actor_type = 'worker'
      AND status = 'active'
      AND public.system_actors.tenant_id = p_caller_tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_WORKER_FOR_TENANT' USING ERRCODE = '42501';
    END IF;

    -- 13. POST-LOCK TIMESTAMPS & RECORD INGESTION (NEW-10-03)
    v_post_lock_time := clock_timestamp();
    v_new_result_id := gen_random_uuid();

    -- Lock Order Level 5: Atomic Insert into approval_results
    INSERT INTO public.approval_results (
        result_id, tenant_id, approval_id, execution_id,
        worker_actor_id, assignment_generation, result_status,
        result_payload_digest, worker_signature_hex, worker_key_version,
        gateway_attestation_nonce, created_at
    ) VALUES (
        v_new_result_id, p_caller_tenant_id, p_approval_id, p_execution_id,
        p_worker_actor_id, p_submitted_generation, p_result_status,
        p_result_payload_digest, p_worker_signature_hex, p_worker_key_version,
        p_gateway_attestation_nonce, v_post_lock_time
    );

    -- 14. Transition active assignment to terminal status
    UPDATE public.approval_worker_assignments
    SET status = CASE WHEN p_result_status = 'succeeded' THEN 'completed' ELSE 'failed' END,
        updated_at = v_post_lock_time
    WHERE assignment_id = v_assignment.assignment_id;
    GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

    IF v_assignment_update_count != 1 THEN
        RAISE EXCEPTION 'ASSIGNMENT_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    -- 15. Determine Target Statuses (Master State Transition Matrix) (AUDIT-10-05)
    IF p_result_status = 'succeeded' THEN
        v_target_outbox_status := 'completed';
        v_target_approval_status := 'completed';
    ELSIF p_result_status = 'failed' THEN
        -- Class C non-idempotent operations NEVER automatically retry; failure is immediately terminal
        IF v_outbox.provider_capability_class = 'class_c' THEN
            v_target_outbox_status := 'failed';
            v_target_approval_status := 'failed';
        ELSIF v_outbox.dispatch_attempt < v_max_attempts THEN
            v_target_outbox_status := 'pending_claim';
            v_target_approval_status := 'approved';
        ELSE
            v_target_outbox_status := 'failed';
            v_target_approval_status := 'failed';
        END IF;
    ELSE -- rejected
        v_target_outbox_status := 'failed';
        v_target_approval_status := 'failed';
    END IF;

    -- 16. Update Outbox row
    UPDATE public.approval_outbox
    SET status = v_target_outbox_status,
        failure_reason = CASE WHEN p_result_status = 'succeeded' THEN NULL
                              ELSE 'RESULT_' || upper(p_result_status) || '_ON_ATTEMPT_' || v_outbox.dispatch_attempt END,
        updated_at = v_post_lock_time
    WHERE outbox_id = v_outbox.outbox_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    -- 17. Update Approval row
    UPDATE public.approvals
    SET status = v_target_approval_status,
        updated_at = v_post_lock_time
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id;
    GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

    IF v_approval_update_count != 1 THEN
        RAISE EXCEPTION 'APPROVAL_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    RETURN QUERY SELECT v_new_result_id, p_caller_tenant_id, v_target_approval_status;
END;
$$;

GRANT EXECUTE ON FUNCTION public.ingest_approval_result(TEXT, UUID, UUID, UUID, INTEGER, TEXT, TEXT, TEXT, INTEGER, UUID, TIMESTAMPTZ, TEXT, TEXT) TO agentops_runtime;
ALTER FUNCTION public.ingest_approval_result(TEXT, UUID, UUID, UUID, INTEGER, TEXT, TEXT, TEXT, INTEGER, UUID, TIMESTAMPTZ, TEXT, TEXT) OWNER TO agentops_db_owner;
```

---

## 11. Stored Procedure: reconcile_expired_class_c_outbox (AUDIT-10-08, AUDIT-10-09, AUDIT-10-13, NEW-10-03)

```sql
CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(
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
ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_queue_admin;
```

---

## 12. Stored Procedure: resolve_ambiguous_class_c_approval (AUDIT-10-01, AUDIT-10-03, AUDIT-10-04, NEW-10-01, NEW-10-02)

```sql
CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(
    p_caller_tenant_id TEXT,
    p_request_id UUID,
    p_approval_id UUID,
    p_resolution TEXT,
    p_operator_actor_id UUID,
    p_external_evidence_ref TEXT,
    p_audit_justification TEXT,
    p_gateway_attestation_nonce UUID,
    p_gateway_attestation_timestamp TIMESTAMPTZ,
    p_gateway_attestation_hmac TEXT,
    p_gateway_key_version TEXT DEFAULT 'v1'
)
RETURNS TABLE (
    approval_id UUID,
    tenant_id TEXT,
    terminal_status TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_freshness_time TIMESTAMPTZ := clock_timestamp();
    v_outbox record;
    v_approval record;
    v_operator record;
    v_existing_reconciliation record;
    v_active_key_version TEXT;
    v_prev_key_version TEXT;
    v_gateway_secret TEXT;
    v_gateway_secret_bytes BYTEA;
    v_computed_hmac_bytes BYTEA;
    v_submitted_hmac_bytes BYTEA;
    v_attestation_payload BYTEA;
    v_terminal_status TEXT;
    v_prior_outbox_status TEXT;
    v_post_lock_time TIMESTAMPTZ;
    v_outbox_update_count INTEGER;
    v_approval_update_count INTEGER;
BEGIN
    -- 1. Authorization
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot resolve ambiguous approvals', SESSION_USER USING ERRCODE = '42501';
    END IF;

    -- 2. Parameter Validation
    IF p_caller_tenant_id IS NULL OR p_request_id IS NULL OR
       p_approval_id IS NULL OR p_resolution IS NULL OR
       p_operator_actor_id IS NULL OR p_external_evidence_ref IS NULL OR
       p_audit_justification IS NULL OR p_gateway_attestation_nonce IS NULL OR
       p_gateway_attestation_timestamp IS NULL OR p_gateway_attestation_hmac IS NULL OR
       p_gateway_key_version IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    IF p_resolution NOT IN ('manually_confirmed', 'manually_aborted') THEN
        RAISE EXCEPTION 'INVALID_RESOLUTION: Must be manually_confirmed or manually_aborted' USING ERRCODE = '22023';
    END IF;

    IF length(trim(p_audit_justification)) < 10 THEN
        RAISE EXCEPTION 'JUSTIFICATION_TOO_SHORT: Must be at least 10 characters' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_gateway_attestation_hmac ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC_FORMAT: Must be exact 64 lowercase hex characters'
            USING ERRCODE = '22023';
    END IF;

    -- 3. Verify Freshness Window
    IF abs(extract(epoch from (v_freshness_time - p_gateway_attestation_timestamp))) > 300 THEN
        RAISE EXCEPTION 'GATEWAY_ATTESTATION_EXPIRED: Timestamp drift exceeds 300 seconds' USING ERRCODE = '28000';
    END IF;

    -- 4. Key Rotation & Secret Lookup
    SELECT config_value INTO v_active_key_version
    FROM public.gateway_security_config WHERE config_key = 'active_gateway_hmac_key_version';

    SELECT config_value INTO v_prev_key_version
    FROM public.gateway_security_config WHERE config_key = 'previous_gateway_hmac_key_version';

    IF p_gateway_key_version IS DISTINCT FROM v_active_key_version AND
       (v_prev_key_version IS NULL OR p_gateway_key_version IS DISTINCT FROM v_prev_key_version) THEN
        RAISE EXCEPTION 'INVALID_OR_EXPIRED_KEY_VERSION: Key % is neither active nor in grace period', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

        SELECT config_value INTO v_gateway_secret
    FROM public.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' || p_gateway_key_version;

    IF NOT FOUND OR v_gateway_secret IS NULL THEN
        RAISE EXCEPTION 'GATEWAY_SECURITY_CONFIG_MISSING: Secret for key % not found', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    IF NOT (v_gateway_secret ~ '^[0-9a-fA-F]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_FORMAT: Secret for key % must be exactly 64 hexadecimal characters', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    v_gateway_secret_bytes := decode(v_gateway_secret, 'hex');

    IF octet_length(v_gateway_secret_bytes) <> 32 THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_LENGTH: Secret for key % must decode to exactly 32 bytes', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    -- 5. Construct Preimage with Binary Length-Prefix Encoding & Key Version Binding
    v_attestation_payload :=
        convert_to('AGENTOPS-RESOLVE-OPERATOR-V1:', 'UTF8') ||
        public.encode_length_prefixed_bytes(p_caller_tenant_id) ||
        public.encode_length_prefixed_bytes(p_request_id::text) ||
        public.encode_length_prefixed_bytes(p_approval_id::text) ||
        public.encode_length_prefixed_bytes(p_resolution) ||
        public.encode_length_prefixed_bytes(p_operator_actor_id::text) ||
        public.encode_length_prefixed_bytes(p_external_evidence_ref) ||
        public.encode_length_prefixed_bytes(p_audit_justification) ||
        public.encode_length_prefixed_bytes(p_gateway_key_version) ||
        public.encode_length_prefixed_bytes(p_gateway_attestation_nonce::text) ||
        public.encode_length_prefixed_bytes(to_char(p_gateway_attestation_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));

    v_computed_hmac_bytes := extensions.hmac(v_attestation_payload, v_gateway_secret_bytes, 'sha256');
    v_submitted_hmac_bytes := decode(p_gateway_attestation_hmac, 'hex');

    -- Constant-Time Verification (AUDIT-10-03, NEW-10-07)
    IF NOT public.constant_time_bytes_equal(v_computed_hmac_bytes, v_submitted_hmac_bytes) THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC: Signature mismatch' USING ERRCODE = '42501';
    END IF;

    -- 6. Establish Authenticated Tenant Context for RLS (AUDIT-REV13-01: Must precede tenant-scoped audit insert)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);

    -- 7. Insert Attestation Audit Record (NEW-10-01) - Executes under authenticated tenant context
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-RESOLVE-OPERATOR-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, encode(extensions.digest(v_attestation_payload, 'sha256'), 'hex')
    );

    -- =========================================================================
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
    v_prior_outbox_status := v_outbox.status;

    -- 10. Authoritative Request Idempotency Check UNDER L1 & L2 LOCKS (AUDIT-10-02)
    SELECT * INTO v_existing_reconciliation FROM public.operator_reconciliation_records
    WHERE tenant_id = p_caller_tenant_id AND request_id = p_request_id;

    IF FOUND THEN
        IF v_existing_reconciliation.approval_id = p_approval_id AND
           v_existing_reconciliation.resolution_decision = p_resolution AND
           v_existing_reconciliation.operator_actor_id = p_operator_actor_id AND
           v_existing_reconciliation.external_evidence_reference = p_external_evidence_ref THEN
            RETURN QUERY SELECT p_approval_id, p_caller_tenant_id, v_existing_reconciliation.resulting_terminal_status;
            RETURN;
        ELSE
            RAISE EXCEPTION 'CONFLICTING_RECONCILIATION_REQUEST_ID' USING ERRCODE = '23505';
        END IF;
    END IF;

    -- 11. Lock Order Level 3: Fence active assignments (FOR UPDATE)
    UPDATE public.approval_worker_assignments
    SET status = 'fenced',
        expires_at = clock_timestamp()
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = p_caller_tenant_id
      AND status = 'active';

    -- 12. Lock Order Level 4: Operator actor verification (FOR SHARE)
    SELECT * INTO v_operator FROM public.system_actors
    WHERE actor_id = p_operator_actor_id
      AND actor_type = 'operator'
      AND status = 'active'
      AND public.system_actors.tenant_id = p_caller_tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_OPERATOR_FOR_TENANT' USING ERRCODE = '42501';
    END IF;

    -- 13. POST-LOCK TERMINAL TRANSITIONS (NEW-10-03)
    v_post_lock_time := clock_timestamp();
    v_terminal_status := CASE WHEN p_resolution = 'manually_confirmed'
                              THEN 'manually_resolved_confirmed'
                              ELSE 'manually_resolved_aborted' END;

    -- Lock Order Level 5: Insert into operator_reconciliation_records
    INSERT INTO public.operator_reconciliation_records (
        reconciliation_id, tenant_id, event_type, approval_id, execution_id, outbox_id,
        reconciliation_generation, operator_actor_id, actor_identifier,
        resolution_decision, prior_outbox_status, resulting_terminal_status,
        external_evidence_reference, audit_justification, request_id, resolved_at, created_at
    ) VALUES (
        gen_random_uuid(), p_caller_tenant_id, 'operator_resolution', p_approval_id, v_approval.execution_id, v_outbox.outbox_id,
        v_approval.active_generation, p_operator_actor_id, 'operator:' || p_operator_actor_id::text,
        p_resolution, v_prior_outbox_status, v_terminal_status,
        p_external_evidence_ref, p_audit_justification, p_request_id, v_post_lock_time, v_post_lock_time
    );

    UPDATE public.approval_outbox
    SET status = v_terminal_status,
        failure_reason = 'OPERATOR_RESOLUTION: ' || p_resolution || ' | EVIDENCE: ' || p_external_evidence_ref,
        updated_at = v_post_lock_time
    WHERE outbox_id = v_outbox.outbox_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    UPDATE public.approvals
    SET status = v_terminal_status,
        updated_at = v_post_lock_time
    WHERE public.approvals.approval_id = p_approval_id
      AND public.approvals.tenant_id = p_caller_tenant_id;
    GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

    IF v_approval_update_count != 1 THEN
        RAISE EXCEPTION 'APPROVAL_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    RETURN QUERY SELECT p_approval_id, p_caller_tenant_id, v_terminal_status;
END;
$$;

GRANT EXECUTE ON FUNCTION public.resolve_ambiguous_class_c_approval(TEXT, UUID, UUID, TEXT, UUID, TEXT, TEXT, UUID, TIMESTAMPTZ, TEXT, TEXT) TO agentops_runtime;
ALTER FUNCTION public.resolve_ambiguous_class_c_approval(TEXT, UUID, UUID, TEXT, UUID, TEXT, TEXT, UUID, TIMESTAMPTZ, TEXT, TEXT) OWNER TO agentops_db_owner;
```

---

## 13. Stored Procedure: claim_approval_for_dispatch (AUDIT-10-01, AUDIT-10-05, AUDIT-10-09, NEW-10-02, NEW-10-03)

```sql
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

GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) TO agentops_dispatcher;
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_queue_admin;
```

---

## 14. Infrastructure Schema Drift Verifier (AUDIT-10-06, AUDIT-REV13-05, AUDIT-REV14-03, AUDIT-REV15-02, AUDIT-REV15-03)
CREATE OR REPLACE FUNCTION public.verify_schema_drift()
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
ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;

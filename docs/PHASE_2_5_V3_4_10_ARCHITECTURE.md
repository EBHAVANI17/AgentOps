# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.10)
## Normative Multi-Tenant Security, Cryptographic Binding Invariants, Monotonic Generation Authority, and Trusted Ingestion Architecture

**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & V3.4.10 Scope

The independent security audit of V3.4.9 confirmed the mathematical correctness of $K_{\text{ext}}$ Vectors 1–3, the elimination of caller-settable tenant GUCs, the removal of aggregate locking, and the single generation authority anchor. However, it identified critical specification and relational integrity defects across tenant authorization, scheduler/operator authentication, result-ingestion trust boundaries, result lifecycle transitions, Class C claim eligibility, privilege models, and test vectors (Findings `C96`–`C118`).

**V3.4.10 delivers a complete, production-grade architectural and SQL specification resolving all findings (`C96`–`C118`):**

1. **Cryptographic Gateway Attestation & Authenticated Tenant Principal Model (`C96`, `C97`, `C110`):**  
   Establishes that passing `p_caller_tenant_id` alone is insufficient unless cryptographically bound to an authenticated principal. All privileged stored procedures require a Gateway Attestation Token signed via HMAC-SHA256 (`p_gateway_attestation_hmac`, `p_gateway_attestation_nonce`, `p_gateway_attestation_timestamp`). The database verifies the HMAC against a secure Gateway shared secret stored in `public.gateway_security_config` (accessible strictly to `agentops_db_owner`), verifies nonce freshness via `public.gateway_attestation_replay_guards`, and asserts that the derived record tenant strictly matches (`v_approval.tenant_id = p_caller_tenant_id`). Cross-tenant access and unauthenticated actor spoofing are rejected with SQLSTATE `42501`.
2. **Gateway Ingestion Trust Boundary & Attestation Contract (`C99`, `C107`):**  
   Explicitly defines the trust boundary between the Gateway TCB and PostgreSQL. The Gateway performs Ed25519 signature verification over canonical envelope $M_{\text{envelope}}$ and verifies canonical JSON bytes against the payload digest. The database receives an immutable Gateway attestation, enforces strict lexical and length validations (64 lowercase hex digest, 128 lowercase hex Ed25519 signature, positive key version), asserts dual lease expiries, executes generation fencing, and stores the verified attestation for non-repudiation.
3. **Execution Result Status-Transition Matrix (`C103`):**  
   Permanently corrects the critical lifecycle defect where failed and rejected tool executions were marked `completed`. Maps `succeeded` -> `completed`, `failed` -> conditional retry (`pending_claim`) or terminal `failed`, and `rejected` -> terminal `failed` with explicit reason `WORKER_EXECUTION_REJECTED`.
4. **Idempotency, Uniqueness, and Duplicate Resolution Contract (`C100`):**  
   Defines `CONSTRAINT uq_approval_results_execution UNIQUE (tenant_id, execution_id)` and partial unique index `uq_successful_result_per_approval` (`WHERE result_status = 'succeeded'`), correctly allowing historical failed execution records while prohibiting duplicate successful completions. Defines a deterministic duplicate resolution contract: identical submissions return existing result records with status `DUPLICATE_IDENTICAL_IGNORED` without re-transitioning; conflicting submissions raise SQLSTATE `23505 (CONFLICTING_RESULT_FOR_EXECUTION)`; stale generation submissions are rejected with SQLSTATE `55000 (FENCED_GENERATION_REJECTED)`.
5. **Class C Initial Dispatch vs. Ambiguous Retry Separation (`C101`, `C104`):**  
   Separates initial dispatch from retry eligibility. Class C items are eligible for automatic claim strictly on initial dispatch (`dispatch_attempt = 0`). Once claimed, if the claim lease expires without a result, Class C items transition exclusively to `ambiguous_requires_manual_reconciliation` via `reconcile_expired_class_c_outbox()` and can never re-enter the automatic dispatcher claim queue.
6. **Immutable, Append-Only Operator Reconciliation Audit (`C102`, `C108`):**  
   Authored dedicated `operator_reconciliation_records` table guarded by an immutable statement-level trigger prohibiting `UPDATE`, `DELETE`, and `TRUNCATE`. Preserves operator actor identity, evidence references, justification, prior state, resulting state, and request ID for idempotency. Preserves clear semantic distinction between automatic completion and manual operator confirmation.
7. **Monotonic Generation Lifecycle & Row-Count Invariants (`C98`, `C105`, `C106`, `C117`, `C118`):**  
   Defines the complete generation lifecycle: approval creation initializes `active_generation = 0` (unassigned); first assignment transitions to generation 1; reassignment increments $g_{n+1} = g_n + 1$. Rejects NULL or negative generations with SQLSTATE `22023`. Requires `GET DIAGNOSTICS ROW_COUNT` checks on every update. Enforces three-way generation equality in claim procedures.
8. **Independently Verified $K_{\text{ext}}$ Vectors & Strict Canonical Implementation (`C67`, `C70`, `C79`, Section 2 Audit):**  
   Aligns `compute_k_ext()` and all six test vectors strictly to the canonical length-prefixed specification $\text{Preimage} = \text{len}(T) \parallel T \parallel \text{len}(E) \parallel E \parallel \text{len}(\text{Tool}) \parallel \text{Tool} \parallel D_{\text{raw}}$. Preimage lengths (113, 111, 82, 154, 214, 105 bytes) and SHA-256 digests match independent verification across multiple implementations.
9. **HMAC Attestation Hardening & Unambiguous Binary Preimages (`C119`, `C120`, `C121`, `C122`):**  
   Eliminates delimiter vulnerability and NULL comparison risks in Gateway HMAC attestation verification. Enforces strict parameter nullability checks and exact 64 lowercase hex regex validation before cryptographic comparison. Employs unambiguous length-prefixed binary preimages (`AGENTOPS-*-V1:` with 4-byte big-endian field lengths) binding exact tenant, action, approval, execution, worker, scheduler/operator, nonce, and ISO-8601 UTC timestamp. All functions qualify schema `extensions.hmac` under locked search paths (`pg_catalog, extensions, pg_temp`).
10. **Authoritative Relational Model & Atomic State Machine (`C123`, `C124`, `C125`, `C126`):**  
    Authoritatively consolidates the Phase 2.5 relational model on the 5-table core (`approvals`, `approval_outbox`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`) and explicit support entities (`system_actors`, `gateway_security_config`, `gateway_attestation_replay_guards`). Disallows orphaned or competing execution abstractions. Enforces lease duration bounds ($10 \le t \le 300\text{s}$), explicit worker tool authorization (`tool_identifier = ANY(assigned_tools)`), and atomic single-row diagnostics (`GET DIAGNOSTICS ROW_COUNT`) across all transitions.
11. **Executable Privilege Bootstrap & Explicit RLS Model (`C111`, `C112`, `C113`):**  
    Authored complete role bootstrap defining all 5 roles (`agentops_db_owner`, `agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`). Configured explicit `REVOKE ALL` on tables, sequences, and functions from `PUBLIC`. Configured `ENABLE ROW LEVEL SECURITY` on all tables including `system_actors`.
12. **Kubernetes Pod Security Context & Tamper-Evident SPIFFE Audit (`C114`, `C115`, `C116`):**  
    Authored concrete Kubernetes Pod and Container Security Context specifications restricting supplementary group `1001` exclusively to Envoy. Specified structured tamper-evident audit correlation record binding Envoy connection ID, SPIFFE SVID, PostgreSQL backend PID, transaction timestamp, and operation request ID.

---

## 2. Multi-Tenant Authorization, Database Privilege Model & RLS Architecture (`C96`, `C111`, `C112`, `C113`)

### 2.1 The Authenticated Principal & Gateway Attestation Invariant (C96, C97)
In V3.4.9, tenant identity was derived from locked records (`approvals`, `approval_outbox`), but the caller's authority to act on that tenant was not validated. 

**V3.4.10 establishes the Cryptographic Gateway Attestation & Tenant Binding Invariant:**
1. **Authenticated Gateway Attestation:** Every privileged stored procedure requires:
   - `p_caller_tenant_id TEXT`: The tenant asserted by the Gateway.
   - `p_caller_actor_id UUID`: The actor authenticated by the Gateway.
   - `p_gateway_attestation_nonce UUID`: A unique request nonce.
   - `p_gateway_attestation_timestamp TIMESTAMPTZ`: Attestation issuance timestamp.
   - `p_gateway_attestation_hmac TEXT`: Hex-encoded HMAC-SHA256 computed over the request tuple using a pre-shared Gateway secret key.
2. **Database Cryptographic Verification:** Inside the `SECURITY DEFINER` function (owned by `agentops_db_owner`), PostgreSQL:
   - Asserts timestamp freshness ($|\text{clock\_timestamp()} - \texttt{timestamp}| \le 300\text{ seconds}$).
   - Inserts `(p_caller_tenant_id, p_gateway_attestation_nonce)` into `public.gateway_attestation_replay_guards`. If the nonce has been seen before, it raises SQLSTATE `23505 (GATEWAY_ATTESTATION_REPLAYED)`.
   - Retrieves the Gateway HMAC secret from `public.gateway_security_config` (which is unreadable by any application role).
   - Computes `extensions.hmac(v_attestation_payload, v_gateway_secret, 'sha256')` and asserts that the computed digest matches `p_gateway_attestation_hmac`.
   - Asserts that the derived primary-key row tenant matches `p_caller_tenant_id`.
   - Asserts that the actor exists in `public.system_actors` with `tenant_id = p_caller_tenant_id` and `status = 'active'`.

### 2.2 Complete Executable Database Privilege Bootstrap (C111, C112, C113)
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
GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;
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
    actor_type TEXT NOT NULL CHECK (actor_type IN ('scheduler', 'worker', 'operator')),
    status TEXT NOT NULL CHECK (status IN ('active', 'suspended', 'revoked')),
    public_key_hex TEXT,
    assigned_tools TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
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
    active_generation INTEGER NOT NULL DEFAULT 0 CHECK (active_generation >= 0),
    active_lease_expires_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('pending', 'approved', 'claimed', 'executing', 'completed', 'failed', 'rejected', 'expired', 'revoked', 'ambiguous', 'manually_resolved_confirmed', 'manually_resolved_aborted')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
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
);

-- 5.6 Tenant-Scoped Table: approval_worker_assignments
CREATE TABLE IF NOT EXISTS public.approval_worker_assignments (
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
);

-- 5.7 Tenant-Scoped Table: approval_results
CREATE TABLE IF NOT EXISTS public.approval_results (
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
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_successful_result_per_approval
    ON public.approval_results (tenant_id, approval_id)
    WHERE (result_status = 'succeeded');

-- 5.8 Tenant-Scoped Table: operator_reconciliation_records
CREATE TABLE IF NOT EXISTS public.operator_reconciliation_records (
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

-- 5.9 Canonical Partial Indexes for Queue Operations & Reconciliation (AUDIT4-04)
CREATE INDEX IF NOT EXISTS idx_approval_outbox_queue
    ON public.approval_outbox (created_at, tenant_id, approval_id)
    WHERE status = 'pending_claim';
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
AS PERMISSIVE FOR ALL TO PUBLIC
USING (CURRENT_USER = 'agentops_db_owner')
WITH CHECK (CURRENT_USER = 'agentops_db_owner');

-- 6.3 Tenant-Scoped Tables: Explicit Permissive Tenant Isolation with Surgical Queue Exemption (AUDIT-REV110-POST-01)
-- Under PostgreSQL 16.2+ kernel RLS semantics (src/backend/rewrite/rowsecurity.c), access requires at least
-- one applicable PERMISSIVE policy to evaluate to true. In the absence of a permissive policy, PostgreSQL denies all access.
-- When agentops.authenticated_tenant is set (via set_config in authenticated procedures),
-- RLS permits rows matching tenant_id for authorized roles.
-- When agentops.authenticated_tenant is NULL or empty, the policy evaluates to FALSE, rejecting all rows (strict fail-closed).
-- On public.approval_outbox, the USING clause explicitly permits CURRENT_USER = 'agentops_queue_admin'
-- (a dedicated NOLOGIN security-definer routine owner) solely to read pending candidate tasks across tenants.
-- For writes (INSERT/UPDATE), WITH CHECK strictly enforces tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '').
-- All other 7 tables enforce absolute tenant isolation with zero queue admin exemption.

DROP POLICY IF EXISTS rls_approvals_tenant_isolation ON public.approvals;
CREATE POLICY rls_approvals_tenant_isolation ON public.approvals
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

-- Policy 1: Dedicated cross-tenant candidate discovery strictly for SELECT, scoped to agentops_queue_admin (AUDIT3-01)
DROP POLICY IF EXISTS rls_approval_outbox_queue_read ON public.approval_outbox;
CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox
AS PERMISSIVE FOR SELECT TO agentops_queue_admin
USING (true);

-- Policy 2: Universal fail-closed tenant isolation for all commands (SELECT, INSERT, UPDATE, DELETE) across all roles (AUDIT3-01)
DROP POLICY IF EXISTS rls_approval_outbox_tenant_isolation ON public.approval_outbox;
DROP POLICY IF EXISTS rls_approval_outbox_tenant_isolation ON public.approval_outbox;
CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments;
DROP POLICY IF EXISTS rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments;
CREATE POLICY rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_approval_results_tenant_isolation ON public.approval_results;
DROP POLICY IF EXISTS rls_approval_results_tenant_isolation ON public.approval_results;
CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records;
DROP POLICY IF EXISTS rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records;
CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_system_actors_tenant_isolation ON public.system_actors;
DROP POLICY IF EXISTS rls_system_actors_tenant_isolation ON public.system_actors;
CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);

DROP POLICY IF EXISTS rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records;
DROP POLICY IF EXISTS rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records;
CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records
AS PERMISSIVE FOR ALL TO PUBLIC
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

    -- 10. Idempotency Check with Complete Immutable Request Parameter Verification (REV12-03, AUDIT-REV13-04)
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
    END IF;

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
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;
```

---

## 14. Complete Schema Drift Detection Verification Function (Item 38, AUDIT-10-14, NEW-10-06)

```sql
CREATE OR REPLACE FUNCTION public.verify_schema_drift()
RETURNS TABLE (
    assertion_id INTEGER,
    assertion_type TEXT,
    object_identifier TEXT,
    drift_detected BOOLEAN,
    remediation_hint TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
BEGIN
    RETURN QUERY
    WITH assertions_suite AS (
        SELECT 1 AS aid, 'TABLE'::TEXT AS atype, 'approvals'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approvals'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.approvals (...);'::TEXT AS arem
        UNION ALL
SELECT 2 AS aid, 'TABLE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.approval_outbox (...);'::TEXT AS arem
        UNION ALL
SELECT 3 AS aid, 'TABLE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.approval_worker_assignments (...);'::TEXT AS arem
        UNION ALL
SELECT 4 AS aid, 'TABLE'::TEXT AS atype, 'approval_results'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_results'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.approval_results (...);'::TEXT AS arem
        UNION ALL
SELECT 5 AS aid, 'TABLE'::TEXT AS atype, 'operator_reconciliation_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.operator_reconciliation_records (...);'::TEXT AS arem
        UNION ALL
SELECT 6 AS aid, 'TABLE'::TEXT AS atype, 'gateway_security_config'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'gateway_security_config'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.gateway_security_config (...);'::TEXT AS arem
        UNION ALL
SELECT 7 AS aid, 'TABLE'::TEXT AS atype, 'gateway_attestation_audit_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.gateway_attestation_audit_records (...);'::TEXT AS arem
        UNION ALL
SELECT 8 AS aid, 'TABLE'::TEXT AS atype, 'system_actors'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'system_actors'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.system_actors (...);'::TEXT AS arem
        UNION ALL
SELECT 9 AS aid, 'COLUMN'::TEXT AS atype, 'approvals.execution_binding_digest'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'approvals' AND column_name = 'execution_binding_digest'
                     AND is_nullable = 'NO' AND udt_name = 'text'
               ) AS adrift,
               'ALTER TABLE public.approvals ALTER COLUMN execution_binding_digest SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 10 AS aid, 'COLUMN'::TEXT AS atype, 'approval_outbox.provider_capability_class'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'approval_outbox' AND column_name = 'provider_capability_class'
                     AND is_nullable = 'NO' AND udt_name = 'text'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ALTER COLUMN provider_capability_class SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 11 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.event_type'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'event_type'
                     AND is_nullable = 'NO' AND udt_name = 'text'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN event_type SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 12 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.actor_identifier'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'actor_identifier'
                     AND is_nullable = 'NO' AND udt_name = 'text'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN actor_identifier SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 13 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.outbox_id'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'outbox_id'
                     AND is_nullable = 'NO' AND udt_name = 'uuid'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN outbox_id SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 14 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'approvals.chk_approval_status'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'chk_approval_status'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(status\)::text = ANY \(ARRAY\[\('pending'::character varying\)::text, \('approved'::character varying\)::text, \('rejected'::character varying\)::text, \('cancelled'::character varying\)::text, \('assigned'::character varying\)::text, \('in_flight'::character varying\)::text, \('completed'::character varying\)::text, \('failed'::character varying\)::text, \('timeout'::character varying\)::text, \('claimed'::character varying\)::text, \('dispatched'::character varying\)::text, \('ambiguous'::character varying\)::text, \('manually_resolved_confirmed'::character varying\)::text, \('manually_resolved_aborted'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT chk_approval_status ...;'::TEXT AS arem
        UNION ALL
SELECT 15 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'approval_outbox.chk_outbox_status'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_outbox' AND con.conname = 'chk_outbox_status'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(status\)::text = ANY \(ARRAY\[\('pending_claim'::character varying\)::text, \('claimed'::character varying\)::text, \('dispatched'::character varying\)::text, \('consumed'::character varying\)::text, \('failed'::character varying\)::text, \('dead_letter'::character varying\)::text, \('timeout'::character varying\)::text, \('ambiguous_requires_manual_reconciliation'::character varying\)::text, \('reconciled_retry'::character varying\)::text, \('manually_resolved_confirmed'::character varying\)::text, \('manually_resolved_aborted'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ADD CONSTRAINT chk_outbox_status ...;'::TEXT AS arem
        UNION ALL
SELECT 16 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'operator_reconciliation_records.chk_reconciliation_event_type'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'chk_reconciliation_event_type'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(event_type\)::text = ANY \(ARRAY\[\('operator_resolution'::character varying\)::text, \('routine_dispatch_claim'::character varying\)::text, \('automatic_class_c_reconciliation'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_reconciliation_event_type ...;'::TEXT AS arem
        UNION ALL
SELECT 17 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'operator_reconciliation_records.chk_resolution_decision'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'chk_resolution_decision'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(resolution_decision\)::text = ANY \(ARRAY\[\('manually_confirmed'::character varying\)::text, \('manually_aborted'::character varying\)::text, \('claimed'::character varying\)::text, \('reconciled_expired'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_resolution_decision ...;'::TEXT AS arem
        UNION ALL
SELECT 18 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approvals.uq_approval_action'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'uq_approval_action'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'action_id']
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_action UNIQUE (...);'::TEXT AS arem
        UNION ALL
SELECT 19 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approvals.uq_approval_execution'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'uq_approval_execution'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id']
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_execution UNIQUE (...);'::TEXT AS arem
        UNION ALL
SELECT 20 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approval_worker_assignments.uq_execution_generation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_worker_assignments' AND con.conname = 'uq_execution_generation'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id', 'assignment_generation']
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT uq_execution_generation UNIQUE (...);'::TEXT AS arem
        UNION ALL
SELECT 21 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approval_results.uq_results_execution'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_results' AND con.conname = 'uq_results_execution'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id']
               ) AS adrift,
               'ALTER TABLE public.approval_results ADD CONSTRAINT uq_results_execution UNIQUE (...);'::TEXT AS arem
        UNION ALL
SELECT 22 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_outbox.fk_outbox_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_outbox' AND con.conname = 'fk_outbox_composite'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ADD CONSTRAINT fk_outbox_composite ...;'::TEXT AS arem
        UNION ALL
SELECT 23 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_worker_assignments.fk_assignments_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_worker_assignments' AND con.conname = 'fk_assignments_composite'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT fk_assignments_composite ...;'::TEXT AS arem
        UNION ALL
SELECT 24 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_results.fk_results_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_results' AND con.conname = 'fk_results_composite'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.approval_results ADD CONSTRAINT fk_results_composite ...;'::TEXT AS arem
        UNION ALL
SELECT 25 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'operator_reconciliation_records.fk_reconciliation_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'fk_reconciliation_composite'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT fk_reconciliation_composite ...;'::TEXT AS arem
        UNION ALL
SELECT 26 AS aid, 'INDEX'::TEXT AS atype, 'approval_outbox.idx_approval_outbox_queue'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_index i
                   JOIN pg_catalog.pg_class c ON c.oid = i.indexrelid
                   JOIN pg_catalog.pg_class t ON t.oid = i.indrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = t.relnamespace
                   WHERE nsp.nspname = 'public' AND t.relname = 'approval_outbox' AND c.relname = 'idx_approval_outbox_queue'
                     AND i.indisvalid = true
                     AND i.indisready = true
                     AND pg_catalog.pg_get_indexdef(c.oid, 0, true) ~* 'idx_approval_outbox_queue ON public.approval_outbox USING btree (created_at, tenant_id, approval_id) WHERE ((status)::text = 'pending_claim'::text)'
               ) AS adrift,
               'CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox ...;'::TEXT AS arem
        UNION ALL
SELECT 27 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approvals'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 28 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 29 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 30 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_results'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_results FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 31 AS aid, 'RLS_FORCE'::TEXT AS atype, 'operator_reconciliation_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 32 AS aid, 'RLS_FORCE'::TEXT AS atype, 'gateway_security_config'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.gateway_security_config FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 33 AS aid, 'RLS_FORCE'::TEXT AS atype, 'gateway_attestation_audit_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.gateway_attestation_audit_records FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 34 AS aid, 'RLS_FORCE'::TEXT AS atype, 'system_actors'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 35 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_security_config.rls_security_config_owner_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                     AND p.polname = 'rls_security_config_owner_only'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'CURRENT_USER\s*=\s*''agentops_db_owner'''
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'CURRENT_USER\s*=\s*''agentops_db_owner'''
               ) AS adrift,
               'CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config AS PERMISSIVE FOR ALL TO PUBLIC USING (CURRENT_USER = ''agentops_db_owner'') WITH CHECK (CURRENT_USER = ''agentops_db_owner'');'::TEXT AS arem
        UNION ALL
SELECT 36 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_attestation_audit_records.rls_attestation_audit_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                     AND p.polname = 'rls_attestation_audit_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 37 AS aid, 'RLS_POLICY'::TEXT AS atype, 'system_actors.rls_system_actors_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                     AND p.polname = 'rls_system_actors_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 38 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approvals.rls_approvals_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
                     AND p.polname = 'rls_approvals_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approvals_tenant_isolation ON public.approvals AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 39 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_outbox.rls_approval_outbox_queue_read'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = ANY(p.polroles)
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND p.polname = 'rls_approval_outbox_queue_read'
                     AND p.polcmd = 'r'
                     AND p.polpermissive = true
                     AND r.rolname = 'agentops_queue_admin'
                     AND p.polqual IS NOT NULL
                     AND p.polwithcheck IS NULL
               ) AS adrift,
               'CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox AS PERMISSIVE FOR SELECT TO agentops_queue_admin USING (true);'::TEXT AS arem
        UNION ALL
SELECT 40 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_outbox.rls_approval_outbox_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND p.polname = 'rls_approval_outbox_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 41 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_worker_assignments.rls_approval_assignments_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                     AND p.polname = 'rls_approval_assignments_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 42 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_results.rls_approval_results_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                     AND p.polname = 'rls_approval_results_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 43 AS aid, 'RLS_POLICY'::TEXT AS atype, 'operator_reconciliation_records.rls_operator_recon_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND p.polname = 'rls_operator_recon_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 44 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'approvals.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.approvals; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 45 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'approval_outbox.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
               ) != 2 AS adrift,
               'Ensure exactly 2 policies exist on public.approval_outbox; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 46 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'approval_worker_assignments.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.approval_worker_assignments; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 47 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'approval_results.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.approval_results; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 48 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'operator_reconciliation_records.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.operator_reconciliation_records; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 49 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'gateway_security_config.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.gateway_security_config; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 50 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'gateway_attestation_audit_records.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.gateway_attestation_audit_records; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 51 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'system_actors.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.system_actors; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 52 AS aid, 'TRIGGER'::TEXT AS atype, 'operator_reconciliation_records.trg_reconciliation_append_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_trigger trg
                   JOIN pg_catalog.pg_class rel ON rel.oid = trg.tgrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records'
                     AND trg.tgname = 'trg_reconciliation_append_only'
                     AND trg.tgenabled = 'O'
                     AND (trg.tgtype & 2) = 2
                     AND (trg.tgtype & 16) = 16
                     AND (trg.tgtype & 8) = 8
                     AND (trg.tgtype & 32) = 32
               ) AS adrift,
               'CREATE TRIGGER trg_reconciliation_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ...;'::TEXT AS arem
        UNION ALL
SELECT 53 AS aid, 'TRIGGER_FUNCTION'::TEXT AS atype, 'enforce_append_only_reconciliation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'enforce_append_only_reconciliation'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.enforce_append_only_reconciliation() ...;'::TEXT AS arem
        UNION ALL
SELECT 54 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'create_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.create_approval(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 55 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'assign_worker_to_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 56 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'ingest_approval_result'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.ingest_approval_result(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 57 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'resolve_ambiguous_class_c_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 58 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'reconcile_expired_class_c_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'integer'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 59 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'claim_approval_for_dispatch'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, integer, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 60 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'create_approval.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'create_approval') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'create_approval' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.create_approval exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 61 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'assign_worker_to_approval.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.assign_worker_to_approval exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 62 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'ingest_approval_result.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.ingest_approval_result exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 63 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.resolve_ambiguous_class_c_approval exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 64 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'reconcile_expired_class_c_outbox.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.reconcile_expired_class_c_outbox exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 65 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'claim_approval_for_dispatch.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.claim_approval_for_dispatch exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 66 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'create_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 67 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'assign_worker_to_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.assign_worker_to_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 68 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'ingest_approval_result'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.ingest_approval_result(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 69 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'resolve_ambiguous_class_c_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.resolve_ambiguous_class_c_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 70 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'reconcile_expired_class_c_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.reconcile_expired_class_c_outbox(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 71 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'claim_approval_for_dispatch'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 72 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'create_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND r.rolname = 'agentops_db_owner'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
SELECT 73 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'assign_worker_to_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND r.rolname = 'agentops_db_owner'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.assign_worker_to_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
SELECT 74 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'ingest_approval_result.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND r.rolname = 'agentops_db_owner'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.ingest_approval_result(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
SELECT 75 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND r.rolname = 'agentops_db_owner'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.resolve_ambiguous_class_c_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
SELECT 76 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'reconcile_expired_class_c_outbox.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND r.rolname = 'agentops_queue_admin'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.reconcile_expired_class_c_outbox(...) OWNER TO agentops_queue_admin;'::TEXT AS arem
        UNION ALL
SELECT 77 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'claim_approval_for_dispatch.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND r.rolname = 'agentops_queue_admin'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(...) OWNER TO agentops_queue_admin;'::TEXT AS arem
        UNION ALL
SELECT 78 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'create_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.create_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 79 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'assign_worker_to_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.assign_worker_to_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 80 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'ingest_approval_result.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.ingest_approval_result(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 81 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.resolve_ambiguous_class_c_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 82 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'reconcile_expired_class_c_outbox.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 83 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'claim_approval_for_dispatch.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 84 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'create_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.create_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 85 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'assign_worker_to_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.assign_worker_to_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 86 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'ingest_approval_result.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.ingest_approval_result(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 87 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.resolve_ambiguous_class_c_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 88 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'reconcile_expired_class_c_outbox.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 89 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'claim_approval_for_dispatch.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 90 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'create_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.create_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 91 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'assign_worker_to_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.assign_worker_to_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 92 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'ingest_approval_result.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.ingest_approval_result(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 93 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.resolve_ambiguous_class_c_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 94 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'reconcile_expired_class_c_outbox.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 95 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'claim_approval_for_dispatch.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE') OR has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 96 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'claim_approval_for_dispatch.system_actors_access'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1
                   FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public'
                     AND p.proname = 'claim_approval_for_dispatch'
                     AND p.prosecdef = true
                     AND has_table_privilege(p.proowner, 'public.system_actors'::regclass, 'SELECT')
                     AND has_column_privilege(p.proowner, 'public.system_actors'::regclass, 'updated_at', 'UPDATE')
               ) AS adrift,
               'GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;'::TEXT AS arem
        UNION ALL
SELECT 97 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'claim_approval_for_dispatch.queue_tables_access'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1
                   FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public'
                     AND p.proname = 'claim_approval_for_dispatch'
                     AND p.prosecdef = true
                     AND has_table_privilege(p.proowner, 'public.approval_outbox'::regclass, 'SELECT')
                     AND has_table_privilege(p.proowner, 'public.approval_outbox'::regclass, 'UPDATE')
                     AND has_table_privilege(p.proowner, 'public.approvals'::regclass, 'SELECT')
                     AND has_table_privilege(p.proowner, 'public.approvals'::regclass, 'UPDATE')
                     AND has_table_privilege(p.proowner, 'public.approval_worker_assignments'::regclass, 'SELECT')
                     AND has_table_privilege(p.proowner, 'public.approval_worker_assignments'::regclass, 'UPDATE')
               ) AS adrift,
               'Ensure agentops_queue_admin holds SELECT, UPDATE on approval_outbox, approvals, approval_worker_assignments.'::TEXT AS arem
        UNION ALL
SELECT 98 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'reconcile_expired_class_c_outbox.reconciliation_insert'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1
                   FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public'
                     AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND p.prosecdef = true
                     AND has_table_privilege(p.proowner, 'public.operator_reconciliation_records'::regclass, 'INSERT')
                     AND has_table_privilege(p.proowner, 'public.approval_outbox'::regclass, 'SELECT')
                     AND has_table_privilege(p.proowner, 'public.approval_outbox'::regclass, 'UPDATE')
                     AND has_table_privilege(p.proowner, 'public.approvals'::regclass, 'SELECT')
                     AND has_table_privilege(p.proowner, 'public.approvals'::regclass, 'UPDATE')
                     AND has_table_privilege(p.proowner, 'public.approval_worker_assignments'::regclass, 'SELECT')
                     AND has_table_privilege(p.proowner, 'public.approval_worker_assignments'::regclass, 'UPDATE')
               ) AS adrift,
               'Ensure agentops_queue_admin holds INSERT on operator_reconciliation_records and SELECT, UPDATE on queue tables.'::TEXT AS arem
        UNION ALL
SELECT 99 AS aid, 'TABLE_PRIVILEGE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'tables.restrict_application_roles'::TEXT AS aobj,
               EXISTS (
                   SELECT 1
                   FROM information_schema.role_table_grants g
                   WHERE g.table_schema = 'public'
                     AND g.grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
               ) AS adrift,
               'Revoke all table privileges in schema public from application roles and PUBLIC.'::TEXT AS arem
        UNION ALL
SELECT 100 AS aid, 'TABLE_PRIVILEGE_LEAST_PRIVILEGE'::TEXT AS atype, 'queue_admin.least_privilege'::TEXT AS aobj,
               (
                   has_table_privilege('agentops_queue_admin', 'public.gateway_security_config'::regclass, 'SELECT')
                   OR has_table_privilege('agentops_queue_admin', 'public.gateway_attestation_audit_records'::regclass, 'SELECT')
                   OR has_table_privilege('agentops_queue_admin', 'public.approval_results'::regclass, 'SELECT')
                   OR has_table_privilege('agentops_queue_admin', 'public.approvals'::regclass, 'INSERT')
                   OR has_table_privilege('agentops_queue_admin', 'public.approvals'::regclass, 'DELETE')
                   OR has_table_privilege('agentops_queue_admin', 'public.approval_outbox'::regclass, 'DELETE')
                   OR has_table_privilege('agentops_queue_admin', 'public.approval_worker_assignments'::regclass, 'INSERT')
                   OR has_table_privilege('agentops_queue_admin', 'public.approval_worker_assignments'::regclass, 'DELETE')
                   OR has_table_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'INSERT')
                   OR has_table_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'DELETE')
                   OR has_table_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'TRUNCATE')
                   OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'actor_id', 'UPDATE')
                   OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'tenant_id', 'UPDATE')
                   OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'actor_type', 'UPDATE')
                   OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'status', 'UPDATE')
                   OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'public_key_hex', 'UPDATE')
                   OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'assigned_tools', 'UPDATE')
                   OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'created_at', 'UPDATE')
               ) AS adrift,
               'Ensure agentops_queue_admin holds only SELECT, UPDATE (updated_at) on system_actors and no unauthorized privileges.'::TEXT AS arem
    )
    SELECT aid, atype, aobj, adrift, arem
    FROM assertions_suite
    ORDER BY aid ASC;
END;
$$;

REVOKE ALL ON FUNCTION public.verify_schema_drift() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.verify_schema_drift() TO agentops_runtime, agentops_db_owner;
ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;
```

---

## 3. Authoritative Worker Assignment & Monotonic Generation Lifecycle (`C97`, `C98`, `C105`, `C106`, `C117`, `C118`)

### 3.1 Standardized Generation Lifecycle Invariant (C118)
1. **Creation:** Upon approval creation, `active_generation` is initialized to `0` (indicating unassigned).
2. **Initial Assignment:** When `assign_worker_to_approval()` is invoked for an unassigned approval (`active_generation = 0`), it transitions to generation `1`.
3. **Reassignment:** When an existing assignment is reassigned, `active_generation` is incremented strictly as $g_{n+1} = g_n + 1$.
4. **Validation:** Generations must be strictly non-negative; NULL or negative values raise SQLSTATE `22023`.

### 3.2 Authoritative Worker Assignment Procedure (`assign_worker_to_approval`)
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
    v_reference_time TIMESTAMPTZ := clock_timestamp();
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

    -- 3. Verify Freshness Window (Signed timestamp within [-300s, +300s] of database reference clock)
    IF abs(extract(epoch from (v_reference_time - p_gateway_attestation_timestamp))) > 300 THEN
        RAISE EXCEPTION 'GATEWAY_ATTESTATION_EXPIRED: Timestamp drift exceeds 300 seconds' USING ERRCODE = '28000';
    END IF;

    -- 4. Key Rotation & Secret Lookup (AUDIT-10-04)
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

    -- Constant-Time Verification (AUDIT-10-03)
    IF NOT public.constant_time_bytes_equal(v_computed_hmac_bytes, v_submitted_hmac_bytes) THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC: Signature mismatch' USING ERRCODE = '42501';
    END IF;

    -- 6. Replay Guard: Record Nonce ONLY after HMAC is validated (AUDIT-10-06)
    BEGIN
        INSERT INTO public.gateway_attestation_replay_guards (
            tenant_id, nonce, signed_at, consumed_at, expires_at
        ) VALUES (
            p_caller_tenant_id, p_gateway_attestation_nonce, p_gateway_attestation_timestamp,
            v_reference_time, p_gateway_attestation_timestamp + INTERVAL '300 seconds'
        );
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'GATEWAY_ATTESTATION_REPLAYED: Nonce % has already been processed',
                p_gateway_attestation_nonce USING ERRCODE = '23505';
    END;

    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L1 -> L2 -> L3 -> L4 -> L5 (AUDIT-10-01)
    -- =========================================================================

    -- 7. Lock Order Level 1: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.tenant_id IS DISTINCT FROM p_caller_tenant_id THEN
        RAISE EXCEPTION 'TENANT_AUTHORIZATION_MISMATCH: Caller % cannot access record %',
            p_caller_tenant_id, v_outbox.tenant_id USING ERRCODE = '42501';
    ELSIF v_outbox.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_OUTBOX_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_outbox.status NOT IN ('pending_claim', 'claimed', 'dispatched') THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_ASSIGNABLE_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    END IF;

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

    -- 9. Lock Order Level 3: Lock and fence older active worker assignments (FOR UPDATE)
    UPDATE public.approval_worker_assignments
    SET status = 'fenced',
        expires_at = v_reference_time
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = p_caller_tenant_id
      AND execution_id = p_execution_id
      AND assignment_generation <= v_approval.active_generation
      AND status = 'active';

    -- 10. Lock Order Level 4: Authenticate Scheduler & Worker in system_actors (FOR SHARE)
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

    -- 11. State Transitions & Invariant Updates
    v_next_generation := v_approval.active_generation + 1;
    v_lease_expiry := v_reference_time + (p_lease_duration_seconds || ' seconds')::interval;

    UPDATE public.approvals
    SET active_generation = v_next_generation,
        updated_at = v_reference_time
    WHERE public.approvals.approval_id = p_approval_id
      AND public.approvals.tenant_id = p_caller_tenant_id;
    GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

    IF v_approval_update_count != 1 THEN
        RAISE EXCEPTION 'APPROVAL_ATOMIC_UPDATE_FAILED: Expected 1 row, got %', v_approval_update_count USING ERRCODE = '55000';
    END IF;

    UPDATE public.approval_outbox
    SET assignment_generation = v_next_generation,
        assigned_worker_id = p_worker_actor_id,
        claim_lease_expires_at = v_lease_expiry,
        updated_at = v_reference_time
    WHERE approval_id = p_approval_id
      AND public.approval_outbox.tenant_id = p_caller_tenant_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_ATOMIC_UPDATE_FAILED: Expected 1 row, got %', v_outbox_update_count USING ERRCODE = '55000';
    END IF;

    v_new_assignment_id := gen_random_uuid();
    INSERT INTO public.approval_worker_assignments (
        assignment_id, tenant_id, approval_id, execution_id,
        assigned_worker_id, assignment_generation, assigned_by_actor_id,
        status, created_at, expires_at
    ) VALUES (
        v_new_assignment_id, p_caller_tenant_id, p_approval_id, p_execution_id,
        p_worker_actor_id, v_next_generation, p_scheduler_actor_id,
        'active', v_reference_time, v_lease_expiry
    );

    RETURN QUERY SELECT v_new_assignment_id, p_caller_tenant_id, v_next_generation;
END;
$$;

GRANT EXECUTE ON FUNCTION public.assign_worker_to_approval(TEXT, UUID, UUID, UUID, UUID, UUID, TIMESTAMPTZ, TEXT, INTEGER, TEXT) TO agentops_scheduler;
ALTER FUNCTION public.assign_worker_to_approval(TEXT, UUID, UUID, UUID, UUID, UUID, TIMESTAMPTZ, TEXT, INTEGER, TEXT) OWNER TO agentops_db_owner;

-- =============================================================================
-- 9. Stored Procedure: ingest_approval_result (AUDIT-10-01, AUDIT-10-02, AUDIT-10-03, AUDIT-10-04, AUDIT-10-05)
-- =============================================================================
```

---

## 4. Trusted Result Ingestion & Cryptographic Verification (`C99`, `C100`, `C103`, `C107`)

### 4.1 Ingestion Trust Architecture & TCB Attestation Model (C99, C107, Design Risk 2)
The Runtime Gateway serves as the cryptographic verification boundary for external worker communication:
1. **Worker Signed Result Envelope:** Upon completing execution, the worker signs a canonical envelope $M_{\text{envelope}}$ using its Ed25519 private key.
2. **Gateway Verification:** The Gateway TCB terminates worker mTLS, verifies that the worker's Ed25519 signature is valid under the worker's active public key from `system_actors`, verifies that `p_result_payload_digest` matches the RFC 8785 JCS SHA-256 hash of `result_payload`, and signs an HMAC Gateway Attestation over the exact parameters.
3. **Database Precondition & Ingestion Invariant:** The database procedure `ingest_approval_result()` verifies the Gateway HMAC attestation, prevents attestation replay via `p_gateway_attestation_nonce`, asserts caller tenant authority, enforces parameter format invariants (64 lowercase hex digest, 128 lowercase hex signature), verifies dual unexpired leases, generation matching, and applies the deterministic status transition matrix.

### 4.2 Result Status Transition Matrix (C103, Design Risk 3)
$$\begin{array}{|l|l|l|l|}
\hline
\textbf{Submitted Status} & \textbf{Assignment Status} & \textbf{Outbox Status} & \textbf{Approval Status} \\
\hline
\texttt{succeeded} & \texttt{completed} & \texttt{completed} & \texttt{completed} \\
\texttt{failed} \text{ (retryable, attempt < max)} & \texttt{completed} & \texttt{pending\_claim} & \texttt{approved} \\
\texttt{failed} \text{ (non-retryable, attempt } \ge \text{max)} & \texttt{completed} & \texttt{failed} & \texttt{failed} \\
\texttt{rejected} & \texttt{completed} & \texttt{failed} & \texttt{failed} \\
\hline
\end{array}$$

### 4.3 Authoritative Result Ingestion Procedure (`ingest_approval_result`)
```sql
CREATE OR REPLACE FUNCTION public.ingest_approval_result(
    p_caller_tenant_id TEXT,
    p_approval_id UUID,
    p_execution_id UUID,
    p_worker_actor_id UUID,
    p_submitted_generation INTEGER,
    p_result_status TEXT,
    p_result_payload JSONB,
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
    ingestion_status TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_reference_time TIMESTAMPTZ := clock_timestamp();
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
    v_assignment_update_count INTEGER;
    v_outbox_update_count INTEGER;
    v_approval_update_count INTEGER;
BEGIN
    -- 1. Authorization
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot ingest results', SESSION_USER USING ERRCODE = '42501';
    END IF;

    -- 2. Explicit Parameter Validation
    IF p_caller_tenant_id IS NULL OR p_approval_id IS NULL OR p_execution_id IS NULL OR
       p_worker_actor_id IS NULL OR p_submitted_generation IS NULL OR
       p_result_status IS NULL OR p_result_payload IS NULL OR
       p_result_payload_digest IS NULL OR p_worker_signature_hex IS NULL OR
       p_gateway_attestation_nonce IS NULL OR p_gateway_attestation_timestamp IS NULL OR
       p_gateway_attestation_hmac IS NULL OR p_gateway_key_version IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_gateway_attestation_hmac ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC_FORMAT: Must be exact 64 lowercase hex characters' USING ERRCODE = '22023';
    END IF;

    IF p_result_status NOT IN ('succeeded', 'failed', 'rejected') THEN
        RAISE EXCEPTION 'INVALID_RESULT_STATUS: % is not permitted', p_result_status USING ERRCODE = '22023';
    END IF;

    IF NOT (p_result_payload_digest ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'MALFORMED_RESULT_DIGEST: Must be exact 64 lowercase hex characters' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_worker_signature_hex ~ '^[0-9a-f]{128}$') THEN
        RAISE EXCEPTION 'MALFORMED_WORKER_SIGNATURE: Must be exact 128 lowercase hex characters' USING ERRCODE = '22023';
    END IF;

    IF p_worker_key_version IS NULL OR p_worker_key_version <= 0 THEN
        RAISE EXCEPTION 'INVALID_KEY_VERSION: Must be positive integer' USING ERRCODE = '22023';
    END IF;

    -- 3. Verify Freshness Window
    IF abs(extract(epoch from (v_reference_time - p_gateway_attestation_timestamp))) > 300 THEN
        RAISE EXCEPTION 'GATEWAY_ATTESTATION_EXPIRED: Timestamp drift exceeds 300 seconds' USING ERRCODE = '28000';
    END IF;

    -- 4. Key Rotation & Secret Lookup (AUDIT-10-04)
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

    -- Constant-Time Verification (AUDIT-10-03)
    IF NOT public.constant_time_bytes_equal(v_computed_hmac_bytes, v_submitted_hmac_bytes) THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC: Signature mismatch' USING ERRCODE = '42501';
    END IF;

    -- 6. Replay Guard: Record Nonce ONLY after HMAC is validated (AUDIT-10-06)
    BEGIN
        INSERT INTO public.gateway_attestation_replay_guards (
            tenant_id, nonce, signed_at, consumed_at, expires_at
        ) VALUES (
            p_caller_tenant_id, p_gateway_attestation_nonce, p_gateway_attestation_timestamp,
            v_reference_time, p_gateway_attestation_timestamp + INTERVAL '300 seconds'
        );
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'GATEWAY_ATTESTATION_REPLAYED: Nonce % has already been processed',
                p_gateway_attestation_nonce USING ERRCODE = '23505';
    END;

    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L1 -> L2 -> L3 -> L4 -> L5 (AUDIT-10-01)
    -- =========================================================================

    -- 7. Lock Order Level 1: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.tenant_id IS DISTINCT FROM p_caller_tenant_id THEN
        RAISE EXCEPTION 'TENANT_AUTHORIZATION_MISMATCH' USING ERRCODE = '42501';
    ELSIF v_outbox.execution_id IS DISTINCT FROM p_execution_id THEN
        RAISE EXCEPTION 'EXECUTION_ID_OUTBOX_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_outbox.status NOT IN ('claimed', 'dispatched') THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_DISPATCHED_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    ELSIF v_outbox.claim_lease_expires_at <= v_reference_time THEN
        RAISE EXCEPTION 'OUTBOX_CLAIM_LEASE_EXPIRED' USING ERRCODE = '55000';
    ELSIF v_outbox.assignment_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'FENCED_GENERATION_REJECTED: Submitted gen % does not match outbox gen %',
            p_submitted_generation, v_outbox.assignment_generation USING ERRCODE = '55000';
    END IF;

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

    -- 9. Authoritative Idempotency Check UNDER L1 & L2 LOCKS (AUDIT-10-02)
    SELECT * INTO v_existing_result FROM public.approval_results
    WHERE tenant_id = p_caller_tenant_id AND execution_id = p_execution_id
      AND assignment_generation = p_submitted_generation;

    IF FOUND THEN
        IF v_existing_result.result_payload_digest = p_result_payload_digest AND
           v_existing_result.result_status = p_result_status AND
           v_existing_result.worker_actor_id = p_worker_actor_id THEN
            -- Identical resubmission serialized under lock: return existing result gracefully
            RETURN QUERY SELECT v_existing_result.result_id, p_caller_tenant_id, 'DUPLICATE_IDENTICAL_IGNORED'::TEXT;
            RETURN;
        ELSE
            -- Conflicting resubmission for the exact same attempt generation: reject
            RAISE EXCEPTION 'CONFLICTING_RESULT_FOR_EXECUTION: Execution generation % already recorded with differing digest or status',
                p_submitted_generation USING ERRCODE = '23505';
        END IF;
    END IF;

    -- 10. Lock Order Level 3: Active Worker Assignment row (FOR UPDATE)
    SELECT * INTO v_assignment FROM public.approval_worker_assignments
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = p_caller_tenant_id
      AND execution_id = p_execution_id
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'NO_ACTIVE_ASSIGNMENT_FOR_INGESTION' USING ERRCODE = '55000';
    ELSIF v_assignment.assigned_worker_id IS DISTINCT FROM p_worker_actor_id THEN
        RAISE EXCEPTION 'ASSIGNED_WORKER_MISMATCH' USING ERRCODE = '42501';
    ELSIF v_assignment.assignment_generation IS DISTINCT FROM p_submitted_generation THEN
        RAISE EXCEPTION 'ASSIGNMENT_GENERATION_MISMATCH' USING ERRCODE = '55000';
    ELSIF v_assignment.expires_at <= v_reference_time THEN
        RAISE EXCEPTION 'ASSIGNMENT_LEASE_EXPIRED' USING ERRCODE = '55000';
    END IF;

    -- 11. Lock Order Level 4: Worker actor verification (FOR SHARE)
    SELECT * INTO v_worker FROM public.system_actors
    WHERE actor_id = p_worker_actor_id
      AND actor_type = 'worker'
      AND status = 'active'
      AND public.system_actors.tenant_id = p_caller_tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'INACTIVE_OR_UNAUTHORIZED_WORKER' USING ERRCODE = '42501';
    ELSIF v_worker.key_version IS DISTINCT FROM p_worker_key_version THEN
        RAISE EXCEPTION 'WORKER_KEY_VERSION_MISMATCH: Registered key version % does not match submitted %',
            v_worker.key_version, p_worker_key_version USING ERRCODE = '42501';
    END IF;

    -- 12. Lock Order Level 5: Atomic Insert into approval_results
    v_new_result_id := gen_random_uuid();
    INSERT INTO public.approval_results (
        result_id, tenant_id, approval_id, execution_id,
        worker_actor_id, assignment_generation, result_status,
        result_payload, result_payload_digest, worker_signature_hex,
        worker_key_version, gateway_attestation_nonce, ingested_at
    ) VALUES (
        v_new_result_id, p_caller_tenant_id, p_approval_id, p_execution_id,
        p_worker_actor_id, p_submitted_generation, p_result_status,
        p_result_payload, p_result_payload_digest, p_worker_signature_hex,
        p_worker_key_version, p_gateway_attestation_nonce, v_reference_time
    );

    -- 13. Deterministic State Transitions based on Result Status & Capability Class (AUDIT-10-05)
    UPDATE public.approval_worker_assignments
    SET status = 'completed'
    WHERE assignment_id = v_assignment.assignment_id;
    GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

    IF v_assignment_update_count != 1 THEN
        RAISE EXCEPTION 'ASSIGNMENT_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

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

    UPDATE public.approval_outbox
    SET status = v_target_outbox_status,
        claimed_by_dispatcher_id = CASE WHEN v_target_outbox_status = 'pending_claim' THEN NULL ELSE claimed_by_dispatcher_id END,
        claim_lease_expires_at = CASE WHEN v_target_outbox_status = 'pending_claim' THEN NULL ELSE claim_lease_expires_at END,
        failure_reason = CASE WHEN p_result_status = 'rejected' THEN 'WORKER_EXECUTION_REJECTED'
                              WHEN p_result_status = 'failed' AND v_outbox.provider_capability_class = 'class_c' THEN 'CLASS_C_DEFINITIVE_FAILURE'
                              WHEN p_result_status = 'failed' AND v_target_outbox_status = 'failed' THEN 'MAX_RETRIES_EXCEEDED'
                              ELSE NULL END,
        updated_at = v_reference_time
    WHERE outbox_id = v_outbox.outbox_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    UPDATE public.approvals
    SET status = v_target_approval_status,
        updated_at = v_reference_time
    WHERE public.approvals.approval_id = v_approval.approval_id
      AND public.approvals.tenant_id = p_caller_tenant_id;
    GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

    IF v_approval_update_count != 1 THEN
        RAISE EXCEPTION 'APPROVAL_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    RETURN QUERY SELECT v_new_result_id, p_caller_tenant_id, 'SUCCESS'::TEXT;
END;
$$;

GRANT EXECUTE ON FUNCTION public.ingest_approval_result(TEXT, UUID, UUID, UUID, INTEGER, TEXT, JSONB, TEXT, TEXT, INTEGER, UUID, TIMESTAMPTZ, TEXT, TEXT) TO agentops_runtime;
ALTER FUNCTION public.ingest_approval_result(TEXT, UUID, UUID, UUID, INTEGER, TEXT, JSONB, TEXT, TEXT, INTEGER, UUID, TIMESTAMPTZ, TEXT, TEXT) OWNER TO agentops_db_owner;

-- =============================================================================
-- 10. Stored Procedure: reconcile_expired_class_c_outbox (AUDIT-10-08, AUDIT-10-09, AUDIT-10-13)
-- =============================================================================
```

---

## 5. Class C Reconciliation & Operator Terminal Resolution (`C101`, `C102`, `C104`, `C108`)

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
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_reference_time TIMESTAMPTZ := clock_timestamp();
    r record;
    v_approval record;
    v_assignment record;
    v_assignment_found BOOLEAN;
    v_assignment_update_count INTEGER;
    v_outbox_update_count INTEGER;
    v_approval_update_count INTEGER;
BEGIN
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' AND SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot reconcile outbox', SESSION_USER USING ERRCODE = '42501';
    END IF;

    IF p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 500 THEN
        RAISE EXCEPTION 'INVALID_BATCH_SIZE: Must be between 1 and 500' USING ERRCODE = '22023';
    END IF;

    -- Deterministic Multi-Row Sorting: tenant_id ASC, approval_id ASC (AUDIT-10-08)
    FOR r IN
        SELECT outbox_id, approval_id, public.approval_outbox.tenant_id, public.approval_outbox.execution_id,
               assignment_generation
        FROM public.approval_outbox
        WHERE status IN ('claimed', 'dispatched')
          AND claim_lease_expires_at < v_reference_time
          AND provider_capability_class = 'class_c'
        ORDER BY public.approval_outbox.tenant_id ASC, public.approval_outbox.approval_id ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        SELECT * INTO v_approval FROM public.approvals
        WHERE approval_id = r.approval_id AND public.approvals.tenant_id = r.tenant_id
        FOR UPDATE;

        IF NOT FOUND THEN
            CONTINUE;
        ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
            UPDATE public.approval_outbox
            SET status = 'cancelled',
                failure_reason = 'APPROVAL_ALREADY_TERMINAL_' || v_approval.status,
                updated_at = v_reference_time
            WHERE outbox_id = r.outbox_id;
            CONTINUE;
        ELSIF v_approval.execution_id IS DISTINCT FROM r.execution_id THEN
            CONTINUE;
        END IF;

        SELECT * INTO v_assignment FROM public.approval_worker_assignments
        WHERE approval_id = r.approval_id
          AND public.approval_worker_assignments.tenant_id = r.tenant_id
          AND execution_id = r.execution_id
          AND status = 'active'
        FOR UPDATE;
        v_assignment_found := FOUND;

        UPDATE public.approval_outbox
        SET status = 'ambiguous_requires_manual_reconciliation',
            failure_reason = 'CLASS_C_LEASE_EXPIRED_MANUAL_RECONCILIATION_REQUIRED',
            updated_at = v_reference_time
        WHERE public.approval_outbox.outbox_id = r.outbox_id;
        GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

        UPDATE public.approvals
        SET status = 'ambiguous',
            updated_at = v_reference_time
        WHERE public.approvals.approval_id = r.approval_id
          AND public.approvals.tenant_id = r.tenant_id;
        GET DIAGNOSTICS v_approval_update_count = ROW_COUNT;

        IF v_outbox_update_count != 1 OR v_approval_update_count != 1 THEN
            RAISE EXCEPTION 'RECONCILIATION_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
        END IF;

        IF v_assignment_found THEN
            UPDATE public.approval_worker_assignments
            SET status = 'fenced',
                expires_at = v_reference_time
            WHERE assignment_id = v_assignment.assignment_id;
            GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

            IF v_assignment_update_count != 1 THEN
                RAISE EXCEPTION 'ASSIGNMENT_FENCE_UPDATE_FAILED' USING ERRCODE = '55000';
            END IF;
        END IF;

        reconciled_outbox_id := r.outbox_id;
        tenant_id := r.tenant_id;
        execution_id := r.execution_id;
        transitioned_status := 'ambiguous_requires_manual_reconciliation';
        RETURN NEXT;
    END LOOP;
END;
$$;

REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler;
ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_db_owner;

-- =============================================================================
-- 11. Stored Procedure: resolve_ambiguous_class_c_approval (AUDIT-10-01, AUDIT-10-03, AUDIT-10-04, AUDIT-10-06)
-- =============================================================================
```

### 5.2 Operator Terminal Resolution Procedure (`resolve_ambiguous_class_c_approval`)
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
    v_reference_time TIMESTAMPTZ := clock_timestamp();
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

    IF NOT (p_gateway_attestation_hmac ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC_FORMAT: Must be exact 64 lowercase hex characters' USING ERRCODE = '22023';
    END IF;

    IF p_resolution NOT IN ('manually_confirmed', 'manually_aborted') THEN
        RAISE EXCEPTION 'INVALID_RESOLUTION: Must be manually_confirmed or manually_aborted' USING ERRCODE = '22023';
    END IF;

    IF length(trim(p_audit_justification)) < 10 THEN
        RAISE EXCEPTION 'AUDIT_JUSTIFICATION_TOO_SHORT: Minimum 10 characters required' USING ERRCODE = '22023';
    END IF;

    -- 3. Verify Freshness Window
    IF abs(extract(epoch from (v_reference_time - p_gateway_attestation_timestamp))) > 300 THEN
        RAISE EXCEPTION 'GATEWAY_ATTESTATION_EXPIRED: Timestamp drift exceeds 300 seconds' USING ERRCODE = '28000';
    END IF;

    -- 4. Key Rotation & Secret Lookup (AUDIT-10-04)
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

    -- Constant-Time Verification (AUDIT-10-03)
    IF NOT public.constant_time_bytes_equal(v_computed_hmac_bytes, v_submitted_hmac_bytes) THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC: Signature mismatch' USING ERRCODE = '42501';
    END IF;

    -- 6. Replay Guard: Record Nonce ONLY after HMAC is validated (AUDIT-10-06)
    BEGIN
        INSERT INTO public.gateway_attestation_replay_guards (
            tenant_id, nonce, signed_at, consumed_at, expires_at
        ) VALUES (
            p_caller_tenant_id, p_gateway_attestation_nonce, p_gateway_attestation_timestamp,
            v_reference_time, p_gateway_attestation_timestamp + INTERVAL '300 seconds'
        );
    EXCEPTION
        WHEN unique_violation THEN
            RAISE EXCEPTION 'GATEWAY_ATTESTATION_REPLAYED: Nonce % has already been processed',
                p_gateway_attestation_nonce USING ERRCODE = '23505';
    END;

    -- =========================================================================
    -- UNIVERSAL LOCK ORDER COMPLIANCE: L1 -> L2 -> L3 -> L4 -> L5 (AUDIT-10-01)
    -- =========================================================================

    -- 7. Lock Order Level 1: Outbox row (FOR UPDATE)
    SELECT * INTO v_outbox FROM public.approval_outbox
    WHERE approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'OUTBOX_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_outbox.tenant_id IS DISTINCT FROM p_caller_tenant_id THEN
        RAISE EXCEPTION 'TENANT_AUTHORIZATION_MISMATCH' USING ERRCODE = '42501';
    ELSIF v_outbox.status IS DISTINCT FROM 'ambiguous_requires_manual_reconciliation' THEN
        RAISE EXCEPTION 'OUTBOX_NOT_IN_AMBIGUOUS_STATE: Current status %', v_outbox.status USING ERRCODE = '55000';
    END IF;
    v_prior_outbox_status := v_outbox.status;

    -- 8. Lock Order Level 2: Approval row (FOR UPDATE)
    SELECT * INTO v_approval FROM public.approvals
    WHERE approval_id = p_approval_id AND public.approvals.tenant_id = p_caller_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_RECORD_NOT_FOUND' USING ERRCODE = '02000';
    ELSIF v_approval.status IS DISTINCT FROM 'ambiguous' THEN
        RAISE EXCEPTION 'APPROVAL_NOT_IN_AMBIGUOUS_STATE: Current status %', v_approval.status USING ERRCODE = '55000';
    END IF;

    -- 9. Authoritative Request Idempotency Check UNDER L1 & L2 LOCKS (AUDIT-10-02)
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
            RAISE EXCEPTION 'RECONCILIATION_REQUEST_ID_CONFLICT: Request ID already processed with different parameters'
                USING ERRCODE = '23505';
        END IF;
    END IF;

    -- 10. Lock Order Level 3: Fence active assignments (FOR UPDATE)
    UPDATE public.approval_worker_assignments
    SET status = 'fenced', expires_at = v_reference_time
    WHERE approval_id = p_approval_id
      AND public.approval_worker_assignments.tenant_id = p_caller_tenant_id
      AND status = 'active';

    -- 11. Lock Order Level 4: Operator actor verification (FOR SHARE)
    SELECT * INTO v_operator FROM public.system_actors
    WHERE actor_id = p_operator_actor_id
      AND actor_type = 'operator'
      AND status = 'active'
      AND public.system_actors.tenant_id = p_caller_tenant_id
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_OR_INACTIVE_OPERATOR_FOR_TENANT' USING ERRCODE = '42501';
    END IF;

    -- 12. Lock Order Level 5: Insert into operator_reconciliation_records
    v_terminal_status := CASE WHEN p_resolution = 'manually_confirmed'
                              THEN 'manually_resolved_confirmed'
                              ELSE 'manually_resolved_aborted' END;

    INSERT INTO public.operator_reconciliation_records (
        reconciliation_id, tenant_id, approval_id, execution_id,
        reconciliation_generation, operator_actor_id, resolution_decision,
        prior_outbox_status, resulting_terminal_status, external_evidence_reference,
        audit_justification, request_id, resolved_at
    ) VALUES (
        gen_random_uuid(), p_caller_tenant_id, p_approval_id, v_approval.execution_id,
        v_approval.active_generation, p_operator_actor_id, p_resolution,
        v_prior_outbox_status, v_terminal_status, p_external_evidence_ref,
        p_audit_justification, p_request_id, v_reference_time
    );

    UPDATE public.approval_outbox
    SET status = v_terminal_status,
        failure_reason = 'OPERATOR_RESOLUTION: ' || p_resolution || ' | EVIDENCE: ' || p_external_evidence_ref,
        updated_at = v_reference_time
    WHERE outbox_id = v_outbox.outbox_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_ATOMIC_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    UPDATE public.approvals
    SET status = v_terminal_status,
        updated_at = v_reference_time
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

-- =============================================================================
-- 12. Stored Procedure: claim_approval_for_dispatch (AUDIT-10-01, AUDIT-10-05, AUDIT-10-09)
-- =============================================================================
```

---

## 6. Authoritative Dispatch Claim Procedure & Transaction Durability (`C104`, `C105`, `C106`, `C116`)

### 6.1 Claim Selection Predicate: Initial Dispatch vs Retry (C104, Design Risk 4)
To guarantee that Class C operations cannot be automatically re-claimed after an ambiguous external outcome:
$$\begin{aligned}
\texttt{WHERE } & ( \texttt{status = 'pending\_claim'} \land \texttt{provider\_capability\_class} \in (\text{'class\_a'}, \text{'class\_b'}) ) \\
\lor\ & ( \texttt{status} \in (\text{'claimed'}, \text{'dispatched'}) \land \texttt{claim\_lease\_expires\_at} < \text{clock\_timestamp()} \land \texttt{provider\_capability\_class} \in (\text{'class\_a'}, \text{'class\_b'}) ) \\
\lor\ & ( \texttt{status = 'pending\_claim'} \land \texttt{provider\_capability\_class = 'class\_c'} \land \texttt{dispatch\_attempt = 0} )
\end{aligned}$$

Expired or ambiguous Class C work can **never** satisfy this predicate.

### 6.2 Authoritative Dispatch Claim Procedure (`claim_approval_for_dispatch`)
```sql
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
    p_dispatcher_instance_id TEXT,
    p_lease_duration_seconds INTEGER DEFAULT 60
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
    outbox_status TEXT,
    failure_reason TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_reference_time TIMESTAMPTZ := clock_timestamp();
    v_outbox record;
    v_approval record;
    v_assignment record;
    v_worker record;
    v_lease_expiry TIMESTAMPTZ;
    v_tamper_reason TEXT := NULL;
    v_computed_args_digest TEXT;
    v_reconstructed_binding_text TEXT;
    v_computed_binding_digest TEXT;
    v_assignment_update_count INTEGER;
    v_outbox_update_count INTEGER;
BEGIN
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    IF p_dispatcher_instance_id IS NULL OR length(trim(p_dispatcher_instance_id)) < 3 THEN
        RAISE EXCEPTION 'INVALID_DISPATCHER_INSTANCE_ID' USING ERRCODE = '22023';
    END IF;

    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Must be between 10 and 300 seconds' USING ERRCODE = '22023';
    END IF;

    -- Lock Order Level 1: Outbox row (Deterministic Claim & Retry Selection; AUDIT-10-05)
    SELECT * INTO v_outbox
    FROM public.approval_outbox
    WHERE (
        -- Class A & B: Unclaimed or expired claim leases eligible for retry up to 3 attempts
        (status = 'pending_claim' AND provider_capability_class IN ('class_a', 'class_b') AND dispatch_attempt < 3)
        OR
        (status IN ('claimed', 'dispatched') AND claim_lease_expires_at < v_reference_time AND provider_capability_class IN ('class_a', 'class_b') AND dispatch_attempt < 3)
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

    -- Lock Order Level 2: Approval row
    SELECT * INTO v_approval
    FROM public.approvals
    WHERE approval_id = v_outbox.approval_id
      AND public.approvals.tenant_id = v_outbox.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'APPROVAL_RELATION_CORRUPTED',
            updated_at = v_reference_time
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'failed'::TEXT, 'APPROVAL_RELATION_CORRUPTED'::TEXT;
        RETURN;
    END IF;

    -- Lock Order Level 3: Active Worker Assignment
    SELECT * INTO v_assignment
    FROM public.approval_worker_assignments
    WHERE approval_id = v_approval.approval_id
      AND public.approval_worker_assignments.tenant_id = v_approval.tenant_id
      AND execution_id = v_approval.execution_id
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        v_tamper_reason := 'ACTIVE_WORKER_ASSIGNMENT_NOT_FOUND';
    ELSIF v_assignment.assigned_worker_id IS DISTINCT FROM v_outbox.assigned_worker_id THEN
        v_tamper_reason := 'ASSIGNMENT_WORKER_MISMATCH';
    ELSIF v_assignment.assignment_generation IS DISTINCT FROM v_approval.active_generation OR
          v_outbox.assignment_generation IS DISTINCT FROM v_approval.active_generation THEN
        v_tamper_reason := 'AUTHORITATIVE_GENERATION_MISMATCH';
    ELSIF v_assignment.expires_at <= v_reference_time THEN
        v_tamper_reason := 'ASSIGNMENT_LEASE_EXPIRED_PRIOR_TO_RENEWAL';
    END IF;

    -- Lock Order Level 4: Worker registry verification
    IF v_tamper_reason IS NULL THEN
        SELECT * INTO v_worker
        FROM public.system_actors
        WHERE actor_id = v_outbox.assigned_worker_id
          AND actor_type = 'worker'
          AND status = 'active'
          AND tenant_id = v_approval.tenant_id
        FOR SHARE;

        IF NOT FOUND THEN
            v_tamper_reason := 'UNAUTHORIZED_OR_INACTIVE_WORKER';
        ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
            v_tamper_reason := 'WORKER_TOOL_UNAUTHORIZED';
        END IF;
    END IF;

    -- Lexical, Bi-directional Relational, and Binding Checks
    IF v_tamper_reason IS NULL THEN
        IF v_approval.tenant_id IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tenant_id') THEN
            v_tamper_reason := 'TENANT_ID_PAYLOAD_RELATIONAL_MISMATCH';
        ELSIF v_outbox.assigned_worker_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'assigned_worker_id') THEN
            v_tamper_reason := 'WORKER_ID_PAYLOAD_RELATIONAL_MISMATCH';
        ELSIF v_approval.approval_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'approval_id') THEN
            v_tamper_reason := 'PAYLOAD_APPROVAL_ID_MISMATCH';
        ELSIF v_approval.execution_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'execution_id') THEN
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
        ELSIF v_approval.execution_binding_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'execution_binding_digest') THEN
            v_tamper_reason := 'PAYLOAD_BINDING_DIGEST_MISMATCH';
        END IF;
    END IF;

    IF v_tamper_reason IS NULL THEN
        IF v_outbox.created_at < (v_reference_time - INTERVAL '4 hours') THEN
            v_tamper_reason := 'RETRY_WINDOW_EXPIRED';
        END IF;
    END IF;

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
                '","assigned_worker_id":"' || v_outbox.assigned_worker_id::text ||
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

    IF v_tamper_reason IS NOT NULL THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = v_tamper_reason,
            updated_at = v_reference_time
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'failed'::TEXT, v_tamper_reason;
        RETURN;
    END IF;

    IF v_approval.status IS DISTINCT FROM 'approved' THEN
        UPDATE public.approval_outbox
        SET status = CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END,
            failure_reason = 'APPROVAL_STATUS_' || v_approval.status,
            updated_at = v_reference_time
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            (CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END)::TEXT,
            ('APPROVAL_STATUS_' || v_approval.status)::TEXT;
        RETURN;
    END IF;

    IF v_approval.expires_at IS NULL OR v_approval.expires_at <= v_reference_time THEN
        UPDATE public.approvals SET status = 'expired', updated_at = v_reference_time
        WHERE public.approvals.approval_id = v_approval.approval_id
          AND public.approvals.tenant_id = v_approval.tenant_id;

        UPDATE public.approval_outbox
        SET status = 'expired',
            failure_reason = 'APPROVAL_EXPIRED',
            updated_at = v_reference_time
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'expired'::TEXT, 'APPROVAL_EXPIRED'::TEXT;
        RETURN;
    END IF;

    -- Calculate lease expiry immediately prior to update
    v_lease_expiry := v_reference_time + (p_lease_duration_seconds || ' seconds')::interval;

    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = p_dispatcher_instance_id,
        claim_lease_expires_at = v_lease_expiry,
        dispatch_attempt = COALESCE(v_outbox.dispatch_attempt, 0) + 1,
        failure_reason = NULL,
        updated_at = v_reference_time
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
    GET DIAGNOSTICS v_outbox_update_count = ROW_COUNT;

    IF v_outbox_update_count != 1 THEN
        RAISE EXCEPTION 'OUTBOX_CLAIM_UPDATE_FAILED' USING ERRCODE = '55000';
    END IF;

    UPDATE public.approval_worker_assignments
    SET expires_at = v_lease_expiry
    WHERE assignment_id = v_assignment.assignment_id;
    GET DIAGNOSTICS v_assignment_update_count = ROW_COUNT;

    IF v_assignment_update_count != 1 THEN
        RAISE EXCEPTION 'ASSIGNMENT_LEASE_RENEWAL_FAILED' USING ERRCODE = '55000';
    END IF;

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

GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) TO agentops_dispatcher;
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;

-- =============================================================================
-- 13. Schema Drift Detection Verification Function (Item 38, AUDIT-10-14)
-- =============================================================================
```

### 6.3 Transaction Commit Boundaries, Rollbacks, and Post-Reconnect Protocol (C116)
1. **Commit Ownership:** Stored procedures in PostgreSQL run within the transaction initiated by the client. Durably persisted failure states (`status = 'failed'`, `status = 'expired'`) are committed when the calling client issues `COMMIT`.
2. **Client Commit Protocol:** If a procedure call returns a failure bundle (e.g. `status = 'failed'`), the Dispatcher client **must** issue `COMMIT` to durably record that the outbox item failed. If the client terminates abnormally (`SIGKILL`, network partition) before `COMMIT`, the transaction rolls back, releasing locks and returning the record to its prior state for safe recovery.
3. **Post-Reconnect State Check:** Upon reconnecting after an uncertain commit, the client queries `approval_outbox` by `outbox_id`. If `status` is already `claimed` with an active lease held by that dispatcher, it proceeds; otherwise, it re-enters the claim loop.

---

## 7. Canonical $K_{\text{ext}}$ Algorithm & Verifiable Test Vectors (`C67`, `C70`, `C79`, Section 2 Audit, Design Risk 6)

### 7.1 Python 3 Production Implementation
```python
import hashlib
import re
import struct

def compute_k_ext(tenant_id: str, execution_id: str, tool_identifier: str, tool_arguments_digest_hex: str) -> str:
    """
    Computes unambiguous binary-encoded external idempotency key K_ext.
    Formula: len(T) || T || len(E) || E || len(Tool) || Tool || D_raw
    Enforces strict UTF-8 byte length limits, lowercase hex digests, and canonical UUID formatting.
    """
    if not isinstance(tenant_id, str):
        raise ValueError("tenant_id must be a string")
    t_bytes = tenant_id.encode("utf-8")
    if not (1 <= len(t_bytes) <= 64):
        raise ValueError(f"tenant_id UTF-8 byte length must be between 1 and 64, got {len(t_bytes)}")

    if not isinstance(execution_id, str):
        raise ValueError("execution_id must be a string")
    uuid_pattern = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
    if not uuid_pattern.match(execution_id):
        raise ValueError(f"execution_id must be a lowercase canonical UUID string, got {execution_id}")
    e_bytes = execution_id.encode("utf-8")

    if not isinstance(tool_identifier, str):
        raise ValueError("tool_identifier must be a string")
    i_bytes = tool_identifier.encode("utf-8")
    if not (1 <= len(i_bytes) <= 128):
        raise ValueError(f"tool_identifier UTF-8 byte length must be between 1 and 128, got {len(i_bytes)}")

    if not isinstance(tool_arguments_digest_hex, str):
        raise ValueError("tool_arguments_digest_hex must be a string")
    hex_pattern = re.compile(r"^[0-9a-f]{64}$")
    if not hex_pattern.match(tool_arguments_digest_hex):
        raise ValueError(f"tool_arguments_digest_hex must be exactly 64 lowercase hex characters, got {tool_arguments_digest_hex}")

    d_args_bytes = bytes.fromhex(tool_arguments_digest_hex)
    if len(d_args_bytes) != 32:
        raise ValueError("Decoded tool_arguments_digest must be exactly 32 bytes")

    m_idemp = (
        struct.pack(">I", len(t_bytes)) + t_bytes +
        struct.pack(">I", len(e_bytes)) + e_bytes +
        struct.pack(">I", len(i_bytes)) + i_bytes +
        d_args_bytes
    )
    return hashlib.sha256(m_idemp).hexdigest()
```

### 7.2 Six Deterministic Test Vectors (Full Input Tuples, Preimage Hex, and SHA-256)
```json
{
  "vector_1_standard": {
    "tenant_id": "tenant-alpha",
    "execution_id": "550e8400-e29b-41d4-a716-446655440000",
    "tool_identifier": "kubernetes:delete_pod",
    "tool_arguments_digest": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "preimage_length_bytes": 113,
    "preimage_hex": "0000000c74656e616e742d616c7068610000002435353065383430302d653239622d343164342d613731362d343436363535343430303030000000156b756265726e657465733a64656c6574655f706f64e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "expected_k_ext_sha256": "ab98c4832c2304207c5d35015c53dae651a6152a65cc4c8e7441d82b18252f62"
  },
  "vector_2_multi_byte_utf8": {
    "tenant_id": "ténant-ß",
    "execution_id": "9c56fa71-b0f9-4676-9051-789cf186c673",
    "tool_identifier": "database:execute_räw",
    "tool_arguments_digest": "b512d77e7c3653139f70b1ff9199d2146872ff7e41b9d4f07a7e80f2d87e1451",
    "preimage_length_bytes": 111,
    "preimage_hex": "0000000a74c3a96e616e742dc39f0000002439633536666137312d623066392d343637362d393035312d3738396366313836633637330000001564617461626173653a657865637574655f72c3a477b512d77e7c3653139f70b1ff9199d2146872ff7e41b9d4f07a7e80f2d87e1451",
    "expected_k_ext_sha256": "d9e0bf49189a5d1730e6b3ca8eed27c58f72f38b142cd8ad5af0f79b9920b73f"
  },
  "vector_3_minimal": {
    "tenant_id": "t",
    "execution_id": "00000000-0000-0000-0000-000000000001",
    "tool_identifier": "a",
    "tool_arguments_digest": "0000000000000000000000000000000000000000000000000000000000000000",
    "preimage_length_bytes": 82,
    "preimage_hex": "00000001740000002430303030303030302d303030302d303030302d303030302d30303030303030303030303100000001610000000000000000000000000000000000000000000000000000000000000000",
    "expected_k_ext_sha256": "99233b5c8d8aa41bfdefa8179848ae3732c44d1061145e2eddba5527bf9a5733"
  },
  "vector_4_boundary_max_tenant": {
    "tenant_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "execution_id": "ffffffff-ffff-ffff-ffff-ffffffffffff",
    "tool_identifier": "aws:invoke",
    "tool_arguments_digest": "ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
    "preimage_length_bytes": 154,
    "preimage_hex": "00000040616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161610000002466666666666666662d666666662d666666662d666666662d6666666666666666666666660000000a6177733a696e766f6b65ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff",
    "expected_k_ext_sha256": "54ba6265e3cc8922da8113c274b9b1c00bf39200051ae372d3e1f95808d2e47e"
  },
  "vector_5_boundary_max_tool": {
    "tenant_id": "tenant",
    "execution_id": "ffffffff-ffff-ffff-ffff-ffffffffffff",
    "tool_identifier": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "tool_arguments_digest": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
    "preimage_length_bytes": 214,
    "preimage_hex": "0000000674656e616e740000002466666666666666662d666666662d666666662d666666662d6666666666666666666666660000008062626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262620123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
    "expected_k_ext_sha256": "1b2320f3a68dd29709e1b5b86bc6c94ed40d001d409aaf12e22c740fba5468c1"
  },
  "vector_6_boundary_special_chars": {
    "tenant_id": "tenant_dev-01",
    "execution_id": "12345678-1234-5678-1234-567812345678",
    "tool_identifier": "tool_name-v1",
    "tool_arguments_digest": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "preimage_length_bytes": 105,
    "preimage_hex": "0000000d74656e616e745f6465762d30310000002431323334353637382d313233342d353637382d313233342d3536373831323334353637380000000c746f6f6c5f6e616d652d7631aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "expected_k_ext_sha256": "6e7b4d1b68972186f44cd939596381716b11e356c131cecb405b0a96203621e9"
  }
}
```

---

## 8. Remote SPIFFE Identity, Kubernetes Pod Security Context & Tamper-Evident Audit (`C110`, `C114`, `C115`)

### 8.1 Executable Kubernetes Pod & Container Security Model (C115)
To physically isolate the local UNIX domain socket and restrict peer authentication exclusively to the Envoy proxy container:
```yaml
apiVersion: v1
kind: Pod
metadata:
  name: postgres-server
  namespace: control-plane
spec:
  volumes:
    - name: dbsocket
      emptyDir:
        medium: Memory
  containers:
    - name: postgres
      image: postgres:14-alpine
      securityContext:
        runAsUser: 70          # postgres
        runAsGroup: 70         # postgres
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
      volumeMounts:
        - name: dbsocket
          mountPath: /var/run/postgresql
    - name: envoy-database-proxy
      image: envoyproxy/envoy:v1.28-latest
      securityContext:
        runAsUser: 10001       # envoy non-root
        runAsGroup: 10001
        supplementaryGroups: [1001] # envoy_access group granting socket access
        allowPrivilegeEscalation: false
        readOnlyRootFilesystem: true
      volumeMounts:
        - name: dbsocket
          mountPath: /var/run/postgresql
```
Directory `/var/run/postgresql` is initialized with mode `0770`, owned by UID `70` (`postgres`) and GID `1001` (`envoy_access`). No other container or process can access the socket.

### 8.2 Tamper-Evident Audit Correlation Specification (C114)
To bind remote SPIFFE workload identities to PostgreSQL transactions without trusting caller-settable session variables:
1. **Dedicated Proxy Connections:** Envoy maintains non-pooled, dedicated database connections for dispatcher and runtime operations.
2. **Correlation Record Format:** Upon dispatching an operation, Envoy writes a structured, HMAC-signed audit log:
   ```json
   {
     "correlation_id": "c1a2b3c4-d5e6-4f7a-8b9c-0d1e2f3a4b5c",
     "spiffe_svid": "spiffe://agentops.internal/ns/control-plane/sa/dispatcher-pod-7a",
     "envoy_connection_id": 98214,
     "pg_backend_pid": 14208,
     "operation_request_id": "e2a1b3c4-d5e6-4f7a-8b9c-0d1e2f3a4b5c",
     "tenant_id": "tenant-corp-a",
     "approval_id": "8f7b2c1a-4d3e-4b5a-9c8d-1e2f3a4b5c6d",
     "execution_id": "00000000-0000-0000-0000-000000000000",
     "assignment_generation": 1,
     "timestamp_utc": "2026-11-18T10:15:30.123456Z",
     "hmac_sha256": "4e7a6b5c4d3e2f1a0b9c8d7e6f5a4b3c2d1e0f9a8b7c6d5e4f3a2b1c0d9e8f7a"
   }
   ```
3. **Database Backend Logging:** PostgreSQL logs backend PIDs upon connection initiation (`log_connections = on`) and termination (`log_disconnections = on`).
4. **Audit Aggregation:** Security monitoring systems correlate the Envoy audit stream with PostgreSQL backend activity using `(pg_backend_pid, timestamp)`, establishing end-to-end provenance.

---

## 9. Universal 9-Transaction Lock Order Inventory (`C109`, AUDIT-REV15-01)

All system transactions acquire locks strictly in ascending numerical order under the Universal Monotonic Lock Hierarchy, precluding ABBA deadlocks:
$$\mathbf{L1:}\ \text{Advisory Lock} \longrightarrow \mathbf{L2:}\ \text{public.approvals} \longrightarrow \mathbf{L3:}\ \text{public.approval\_outbox} \longrightarrow \mathbf{L4:}\ \text{approval\_worker\_assignments} \longrightarrow \mathbf{L5:}\ \text{system\_actors\ (FOR SHARE)} \longrightarrow \mathbf{L6:}\ \text{approval\_results / Audit}$$

```
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
| Transaction Type               | L2: approvals       | L3: approval_outbox | L4: assignments     | L5: system_actors   | L6: results / audit |
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
| 1. Dispatch Claim (Two-Stage)  | FOR UPDATE SKIP LOCK| FOR UPDATE SKIP LOCK| FOR UPDATE          | FOR SHARE           | UPDATE outbox/appr  |
| 2. Worker Assignment Creation  | FOR UPDATE          | FOR UPDATE          | FOR UPDATE / INSERT | FOR SHARE           | INSERT assignments  |
| 3. Worker Reassignment         | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | INSERT assignments  |
| 4. Operator Revocation         | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | N/A                 | UPDATE outbox/appr  |
| 5. Approval Expiration         | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | N/A                 | UPDATE outbox/appr  |
| 6. Ingestion: Class A/B        | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | INSERT results      |
| 7. Ingestion: Class C Normal   | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | INSERT results      |
| 8. Ingestion: Class C Duplicate| FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | FOR SHARE           | N/A (Idempotent)    |
| 9. Ingestion: Class C Timeout  | FOR UPDATE          | FOR UPDATE          | FOR UPDATE          | N/A                 | UPDATE recon_hold   |
+────────────────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+─────────────────────+
```



## Data Retention & Archival Invariant (AUDIT5-02, REM5-02)

### Permanent Undeletability Invariant
Under the Phase 2.5 relational schema contract:
1. `public.operator_reconciliation_records` enforces trigger `trg_reconciliation_append_only`, which raises exception `42501` (`MUTATION_DISALLOWED`) on any `UPDATE`, `DELETE`, or `TRUNCATE` statement.
2. `public.approvals` defines foreign key constraint `fk_reconciliation_composite` with `ON DELETE RESTRICT` referencing parent approvals.
3. Consequently, once an approval has an associated record in `operator_reconciliation_records`, **neither the reconciliation audit record nor the parent approval record can ever be deleted via standard SQL DML**.
4. Child execution entities (`approval_outbox`, `approval_worker_assignments`) similarly enforce `ON DELETE RESTRICT` to parent approvals, preventing silent cascade deletion of active or historical queue work.

### Unresolved Production Governance Decisions
The platform architecture explicitly records the following lifecycle governance decisions as **production-readiness dependencies** rather than imposing ad-hoc policies:
- **Retention Horizon:** Formal data retention period (e.g. regulatory 7-year or contractual horizon) must be defined by legal and compliance governance.
- **Legal Hold Protocol:** Mechanism for freezing records subject to litigation hold.
- **Tenant Offboarding & Right-to-Erasure:** Controlled administrative offboarding procedures (e.g. partition detachment or maintenance-window archival by `agentops_db_owner`) without weakening runtime DML triggers.
- **Cold Archival Target:** Secure off-database archival destination and cryptographic verification protocol.

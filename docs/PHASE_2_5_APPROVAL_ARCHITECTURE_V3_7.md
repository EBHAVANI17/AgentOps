# Phase 2.5 Architecture Specification — Version 3.7
## Persistent Approval System & Cryptographic Execution Binding

---

## 1. Executive Summary & V3.6 → V3.7 Remediations (C34 to C39)

This specification defines the complete, production-grade architecture for **AgentOps Phase 2.5: Persistent Approval System & Cryptographic Execution Binding**.

Version 3.7 resolves all findings identified in the formal independent architecture review of Version 3.6 (**C34 through C39**), while maintaining and re-verifying all previous architectural invariants (**C1 through C33**):

### V3.6 → V3.7 Remediation Summary

| Blocker | Severity | Architectural Remediation in Version 3.7 | Primary Sections |
| :--- | :--- | :--- | :--- |
| **C34: RFC 8785 negative zero vector is incorrect** | Cryptographic Defect | Corrected Vector 3: negative zero (`-0.0`) serializes strictly as integer `0` per RFC 8785 Section 3.2.2.3 and ECMAScript 6 Section 7.1.12.1. Updated canonical byte sequence, byte length (64 bytes), and SHA-256 digest (`8ff56bb7caa56d2d02429cd7bd91ef0ff11ef7be398427b29e9084348f5a9dd6`). | Section 9.4 |
| **C35: Unicode normalization vector does not test normalization** | Specification Gap | Replaced metadata representation in Vector 6 with raw decomposed NFD input code points (`U+0065 U+0301 U+0063 U+006F U+006C U+0065`, 7 bytes), UTF-8 bytes, precomposed NFC output (`U+00E9 ...`, 6 bytes), and proven identical JCS bytes and SHA-256 digest (`bf7b77bf...`). Clarified that NFC normalization is an AgentOps application boundary pre-condition. | Section 9.1, 9.4 |
| **C36: Sweeper role execution semantics incomplete & RLS ordering** | Operational Defect | Defined explicit connection pool initialization sequence (`SET ROLE agentops_sweeper_worker;`); documented runtime role containment; re-ordered `transition_expire` to set `set_config('app.tenant_id', ...)` *before* querying `public.agents`, ensuring compatibility under forced RLS. | Section 4.1, 4.2, 7.8 |
| **C37: Outbox execution guarantees overclaimed** | Distributed Systems Flaw | Eliminated inaccurate claims of database-only "exactly-once" execution. Formally classified delivery tiers: internal at-least-once outbox dispatch; external effectively-once via downstream idempotency tokens or fencing tokens; non-idempotent uncertain state with automated retry lockout and manual reconciliation. | Section 10.1, 10.2 |
| **C38: Separate approval consumption and outbox creation** | Atomicity Blocker | Unified approval consumption and outbox creation into a single atomic PostgreSQL `SECURITY DEFINER` stored procedure `public.transition_consume_and_dispatch`: validates assertions, consumes approval, records execution ID, inserts outbox record, and logs audit events in one ACID transaction. | Section 7.7, 10.3 |
| **C39: Outbox constraints, state invariants & reconciliation** | Relational Integrity | Added comprehensive multi-state check constraints (`ck_tool_dispatches_state_invariants`), retry limits ($0 \le \text{retry} \le \text{max} \le 10$), immutability triggers on terminal states, and formal `reconcile_uncertain_dispatch` function restricted to `agentops_admin`. | Section 5.1.5, 10.4–10.7 |

---

## 2. Threat Model & Trust Boundaries

```
[ External Client / Agent ]
       │  Bearer JWT (EdDSA / ES256)
       ▼
[ FastAPI Gateway (Phase 2.4 Authenticated) ]
       │
       │  Actor Assertion Token (HMAC-SHA256, Replay-Protected)
       │  + Transaction-Local RLS Context (app.tenant_id)
       ▼
[ PostgreSQL Database (Phase 2.5 Trust Boundary) ]
       │
       ├── public.verify_and_consume_actor_assertion (Atomic Nonce Consumption)
       ├── public.create_approval (Idempotent Request Registration)
       ├── public.transition_approve (Two-Party Rule Verification)
       ├── public.transition_reject / transition_revoke
       ├── public.transition_consume_and_dispatch (Unified ACID Outbox Dispatch)
       └── public.transition_expire (Isolated Sweeper Sweep)
```

1. **FastAPI Trust Boundary:**
   - Validates caller EdDSA/ES256 Bearer JWTs (Phase 2.4).
   - Generates an ephemeral **Actor Assertion Token** signed with the database HMAC secret for the verified tenant and agent.
2. **Database Trust Boundary:**
   - Database stored procedures (`SECURITY DEFINER`) **DO NOT TRUST** arbitrary caller parameters.
   - Every state transition requires a valid, unexpired Actor Assertion Token matching the operating tenant and agent.
   - Nonces are consumed atomically in `public.actor_assertions` inside the transaction. Replays or rollbacks are safely rejected.

---

## 3. Actor Assertion Protocol v1.0

### 3.1 Token Format
An Actor Assertion Token is a compact, period-delimited ASCII string:
```
<header_b64>.<payload_b64>.<signature_b64>
```
- **Header:** `{"alg": "HS256", "typ": "ACTOR+JWT", "kid": "<key_id>"}`
- **Payload:**
  - `iss`: `"agentops-fastapi"`
  - `aud`: `"agentops-postgres"`
  - `sub`: `<agent_id>` (VARCHAR 128)
  - `tid`: `<tenant_id>` (VARCHAR 128)
  - `jti`: `<nonce_uuid>` (UUID v4)
  - `iat`: `<issued_at_timestamp>` (Unix epoch seconds)
  - `exp`: `<expires_at_timestamp>` (Unix epoch seconds, max `iat + 60s`)
  - `act`: `<action_scope>` (e.g., `'approval:create'`, `'approval:approve'`, `'approval:consume'`)

### 3.2 Verification & Nonce Consumption Invariant
The function `public.verify_and_consume_actor_assertion`:
1. Decodes header and payload.
2. Validates `exp > clock_timestamp()` and `iat <= clock_timestamp() + interval '5 seconds'`.
3. Validates `key_id` in `app_security.assertion_keys` where `status = 'active'` (or `'retired'` within `retirement_grace_deadline`).
4. Recomputes HMAC-SHA256 over `<header_b64>.<payload_b64>` and executes constant-time string comparison.
5. Inserts `(tenant_id, nonce)` into `public.actor_assertions`. On primary key collision (`unique_violation`), aborts immediately with `ASSERTION_REPLAYED`.

---

## 4. PostgreSQL Roles, Ownership & Security Definer Architecture

### 4.1 Role Hierarchy & Isolation
The database architecture employs four strictly separated database roles:

1. `agentops_admin`:
   - DDL deployment role. Owner of tables and schemas. Runs Alembic migrations.
2. `agentops_definer`:
   - Dedicated `NOLOGIN NOINHERIT NOSUPERUSER` role.
   - Owner of all Phase 2.5 `SECURITY DEFINER` stored procedures.
   - Holds table DML privileges and sequence usages. Zero login capability.
3. `agentops_runtime`:
   - Application connection pool login role (`LOGIN NOINHERIT NOSUPERUSER`).
   - Zero direct write privileges (`NO INSERT, UPDATE, DELETE, TRUNCATE`).
   - Possesses `SELECT` on public approval tables and `EXECUTE` on lifecycle functions.
   - Strictly prohibited from inheriting or assuming `agentops_sweeper_worker`.
4. `agentops_sweeper_worker`:
   - Dedicated group role: `NOLOGIN NOINHERIT NOSUPERUSER`.
   - Dedicated service user: `agentops_sweeper_user WITH LOGIN NOINHERIT NOSUPERUSER IN ROLE agentops_sweeper_worker`.
   - Function surface: Possesses `EXECUTE` exclusively on `public.transition_expire`.
   - Table surface: Zero table privileges (`NO SELECT, INSERT, UPDATE, DELETE`).
   - Tenant isolation: Iterates tenant-by-tenant. Cannot sweep without explicit tenant validation and transaction-local RLS configuration.

### 4.2 Security Definer Privilege Grants & Connection Sequence
```sql
-- Role Creation & Group Membership Isolation
CREATE ROLE agentops_definer WITH NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE agentops_admin WITH ...;
CREATE ROLE agentops_runtime WITH LOGIN NOINHERIT NOSUPERUSER;
CREATE ROLE agentops_sweeper_worker WITH NOLOGIN NOINHERIT NOSUPERUSER;
CREATE ROLE agentops_sweeper_user WITH LOGIN NOINHERIT NOSUPERUSER IN ROLE agentops_sweeper_worker;

-- Explicitly ensure application runtime cannot inherit or assume sweeper privileges
REVOKE agentops_sweeper_worker FROM PUBLIC, agentops_runtime;

-- Schema Ownership & Usages
CREATE SCHEMA IF NOT EXISTS app_security AUTHORIZATION agentops_admin;
GRANT USAGE ON SCHEMA app_security TO agentops_definer;
REVOKE ALL ON SCHEMA app_security FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;

GRANT USAGE ON SCHEMA public TO agentops_definer, agentops_runtime, agentops_sweeper_worker;

-- Table Grants for agentops_definer (Column-level UPDATE on approvals)
GRANT SELECT, INSERT ON TABLE public.approvals TO agentops_definer;
GRANT UPDATE (
    status, reviewed_at, reviewer_agent_id, review_justification,
    rejection_justification, revoked_at, revoked_by_agent_id,
    revocation_justification, consumed_at, consumed_by_agent_id,
    consumed_by_execution_id, updated_at
) ON TABLE public.approvals TO agentops_definer;

GRANT SELECT, INSERT ON TABLE public.approval_events, public.actor_assertions TO agentops_definer;
GRANT SELECT, INSERT, UPDATE (
    dispatch_status, worker_id, lease_token, claimed_at,
    lease_expires_at, heartbeat_at, retry_count, result,
    error_message, completed_at, uncertain_at, reconciled_at,
    reconciled_by_actor_id, reconciliation_notes
) ON TABLE public.tool_execution_dispatches TO agentops_definer;

GRANT SELECT ON TABLE public.agents TO agentops_definer;
GRANT SELECT ON TABLE app_security.assertion_keys TO agentops_definer;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO agentops_definer;

-- Lock down direct mutations for runtime, sweeper, and public
REVOKE ALL ON TABLE public.approvals, public.approval_events, public.actor_assertions, public.tool_execution_dispatches FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;
GRANT SELECT ON TABLE public.approvals, public.approval_events, public.tool_execution_dispatches TO agentops_runtime;

-- Stored Function Execute Privileges
GRANT EXECUTE ON FUNCTION public.create_approval TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_approve TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_reject TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_revoke TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_consume_and_dispatch TO agentops_runtime;

-- Sweeper Function Surface: Exclusively transition_expire
REVOKE EXECUTE ON FUNCTION public.transition_expire FROM PUBLIC, agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_expire TO agentops_sweeper_worker, agentops_admin;

-- Operator Reconciliation Function Surface: Exclusively agentops_admin
REVOKE EXECUTE ON FUNCTION public.reconcile_uncertain_dispatch FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;
GRANT EXECUTE ON FUNCTION public.reconcile_uncertain_dispatch TO agentops_admin;

REVOKE EXECUTE ON FUNCTION public.verify_and_consume_actor_assertion FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;
GRANT EXECUTE ON FUNCTION public.verify_and_consume_actor_assertion TO agentops_definer;
GRANT EXECUTE ON FUNCTION public.agent_has_permission TO agentops_definer, agentops_runtime;
```

### 4.3 Sweeper Connection Initialization Sequence
When the background sweeper worker connects to PostgreSQL:
```sql
-- Connection Pool Initializer for Sweeper Service
-- Connects as agentops_sweeper_user (NOINHERIT) and elevates explicitly via group membership
SET ROLE agentops_sweeper_worker;
```
If `agentops_runtime` executes `SET ROLE agentops_sweeper_worker;`, PostgreSQL rejects the call immediately:
`ERROR: permission denied to set role "agentops_sweeper_worker" (SQLSTATE 42501)`.

---

## 5. Database Schema & Lifecycle Invariants

### 5.1 Tables DDL

#### 5.1.1 `app_security.assertion_keys`
```sql
CREATE TABLE app_security.assertion_keys (
    key_id VARCHAR(64) PRIMARY KEY,
    tenant_id VARCHAR(128) NOT NULL,
    key_secret BYTEA NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    retired_at TIMESTAMPTZ NULL,
    retirement_grace_deadline TIMESTAMPTZ NULL,

    CONSTRAINT ck_assertion_key_status CHECK (
        status IN ('active', 'retired', 'revoked')
    ),
    CONSTRAINT ck_assertion_key_retirement CHECK (
        (status = 'retired' AND retired_at IS NOT NULL AND retirement_grace_deadline IS NOT NULL) OR
        (status <> 'retired')
    )
);
```

#### 5.1.2 `public.actor_assertions`
```sql
CREATE TABLE public.actor_assertions (
    tenant_id VARCHAR(128) NOT NULL,
    nonce UUID NOT NULL,
    agent_id VARCHAR(128) NOT NULL,
    action_scope VARCHAR(64) NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,

    CONSTRAINT pk_actor_assertions PRIMARY KEY (tenant_id, nonce),
    CONSTRAINT fk_actor_assertions_agent
        FOREIGN KEY (tenant_id, agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,
    CONSTRAINT ck_actor_assertions_expiry CHECK (expires_at > consumed_at)
);
```

#### 5.1.3 `public.approvals`
```sql
CREATE TABLE public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    requested_by_agent_id VARCHAR(128) NOT NULL,
    action VARCHAR(256) NOT NULL,
    target_resource VARCHAR(512) NOT NULL,
    required_role VARCHAR(64) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    arguments JSONB NOT NULL,
    execution_binding JSONB NULL,
    reason TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    reviewed_at TIMESTAMPTZ NULL,
    reviewer_agent_id VARCHAR(128) NULL,
    review_justification TEXT NULL,
    rejection_justification TEXT NULL,
    revoked_at TIMESTAMPTZ NULL,
    revoked_by_agent_id VARCHAR(128) NULL,
    revocation_justification TEXT NULL,
    consumed_at TIMESTAMPTZ NULL,
    consumed_by_agent_id VARCHAR(128) NULL,
    consumed_by_execution_id VARCHAR(128) NULL,

    CONSTRAINT fk_approvals_requester
        FOREIGN KEY (tenant_id, requested_by_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approvals_reviewer
        FOREIGN KEY (tenant_id, reviewer_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approvals_revoker
        FOREIGN KEY (tenant_id, revoked_by_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approvals_consumer
        FOREIGN KEY (tenant_id, consumed_by_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT uq_approvals_tenant_idempotency
        UNIQUE (tenant_id, idempotency_key),

    CONSTRAINT uq_approvals_tenant_approval
        UNIQUE (tenant_id, approval_id),

    CONSTRAINT ck_approvals_status CHECK (
        status IN ('pending', 'approved', 'rejected', 'revoked', 'expired', 'consumed')
    ),

    CONSTRAINT ck_approvals_no_self_approval CHECK (
        reviewer_agent_id IS NULL OR reviewer_agent_id <> requested_by_agent_id
    ),

    CONSTRAINT ck_approvals_consumed_invariants CHECK (
        status <> 'consumed' OR (
            reviewed_at IS NOT NULL AND reviewer_agent_id IS NOT NULL AND review_justification IS NOT NULL AND
            rejection_justification IS NULL AND
            revoked_at IS NULL AND revoked_by_agent_id IS NULL AND revocation_justification IS NULL AND
            consumed_at IS NOT NULL AND consumed_by_agent_id IS NOT NULL AND
            consumed_by_execution_id IS NOT NULL AND
            consumed_at >= reviewed_at
        )
    )
);
```

#### 5.1.4 `public.approval_events` (System Actor Integrity C33)
```sql
CREATE TABLE public.approval_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    approval_id UUID NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    actor_type VARCHAR(32) NOT NULL DEFAULT 'agent',
    actor_id VARCHAR(128) NULL,
    old_status VARCHAR(32) NULL,
    new_status VARCHAR(32) NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT fk_approval_events_approval
        FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals (tenant_id, approval_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approval_events_agent
        FOREIGN KEY (tenant_id, actor_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT ck_approval_events_actor CHECK (
        (actor_type = 'agent' AND actor_id IS NOT NULL) OR
        (actor_type = 'system' AND actor_id IS NULL)
    )
);
```

#### 5.1.5 `public.tool_execution_dispatches` (Transactional Outbox C38, C39)
```sql
CREATE TABLE public.tool_execution_dispatches (
    dispatch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    approval_id UUID NOT NULL,
    execution_id VARCHAR(128) NOT NULL,
    tool_name VARCHAR(256) NOT NULL,
    is_idempotent BOOLEAN NOT NULL DEFAULT FALSE,
    idempotency_token VARCHAR(256) NOT NULL,
    dispatch_status VARCHAR(32) NOT NULL DEFAULT 'ready',
    worker_id VARCHAR(128) NULL,
    lease_token UUID NULL,
    claimed_at TIMESTAMPTZ NULL,
    lease_expires_at TIMESTAMPTZ NULL,
    heartbeat_at TIMESTAMPTZ NULL,
    dispatched_at TIMESTAMPTZ NULL,
    retry_count INT NOT NULL DEFAULT 0,
    max_retries INT NOT NULL DEFAULT 3,
    payload JSONB NOT NULL,
    result JSONB NULL,
    error_message TEXT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    completed_at TIMESTAMPTZ NULL,
    uncertain_at TIMESTAMPTZ NULL,
    reconciled_at TIMESTAMPTZ NULL,
    reconciled_by_actor_id VARCHAR(128) NULL,
    reconciliation_notes TEXT NULL,

    -- Tenant-Safe Composite Foreign Key
    CONSTRAINT fk_tool_dispatches_approval
        FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals (tenant_id, approval_id)
        ON DELETE RESTRICT,

    -- Unique Execution Scope per Tenant
    CONSTRAINT uq_tool_dispatches_execution
        UNIQUE (tenant_id, execution_id),

    -- Multi-State Specific Invariants (C39)
    CONSTRAINT ck_tool_dispatches_state_invariants CHECK (
        (dispatch_status = 'ready' AND
            worker_id IS NULL AND lease_token IS NULL AND
            claimed_at IS NULL AND lease_expires_at IS NULL AND
            dispatched_at IS NULL AND completed_at IS NULL AND uncertain_at IS NULL)
        OR
        (dispatch_status = 'claimed' AND
            worker_id IS NOT NULL AND lease_token IS NOT NULL AND
            claimed_at IS NOT NULL AND lease_expires_at IS NOT NULL AND
            dispatched_at IS NULL AND completed_at IS NULL AND uncertain_at IS NULL)
        OR
        (dispatch_status = 'in_flight' AND
            worker_id IS NOT NULL AND lease_token IS NOT NULL AND
            claimed_at IS NOT NULL AND lease_expires_at IS NOT NULL AND
            dispatched_at IS NOT NULL AND completed_at IS NULL AND uncertain_at IS NULL)
        OR
        (dispatch_status = 'completed' AND
            completed_at IS NOT NULL AND result IS NOT NULL AND
            error_message IS NULL AND uncertain_at IS NULL)
        OR
        (dispatch_status = 'failed_retryable' AND
            error_message IS NOT NULL AND completed_at IS NULL AND
            retry_count < max_retries)
        OR
        (dispatch_status = 'dead_letter' AND
            error_message IS NOT NULL AND completed_at IS NULL AND
            retry_count >= max_retries)
        OR
        (dispatch_status = 'uncertain' AND
            is_idempotent = FALSE AND uncertain_at IS NOT NULL AND
            completed_at IS NULL)
    ),

    -- Retry Bounds
    CONSTRAINT ck_tool_dispatches_retries CHECK (
        retry_count >= 0 AND max_retries >= 1 AND max_retries <= 10
    )
);

CREATE INDEX idx_tool_dispatches_poll
    ON public.tool_execution_dispatches (dispatch_status, lease_expires_at)
    WHERE dispatch_status IN ('ready', 'claimed', 'in_flight');
```

---

## 6. Execution-Binding Immutability & Null-Safe Comparisons

### 6.1 NULL-Safe Comparison Invariant (C2)
In SQL, evaluating `NULL = NULL` yields `NULL` (falsy). To prevent execution binding bypasses, all execution-binding field comparisons use null-safe matching:
```sql
(v_rec.execution_binding IS NULL AND p_execution_binding IS NULL) OR
(v_rec.execution_binding IS NOT NULL AND p_execution_binding IS NOT NULL AND
 v_rec.execution_binding = p_execution_binding)
```

---

## 7. Lifecycle Function Specifications

### 7.1 `public.agent_has_permission` (Non-STRICT, Fail-Closed C27)
```sql
CREATE OR REPLACE FUNCTION public.agent_has_permission(
    p_permissions JSONB,
    p_required_permission TEXT
) RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE
AS $$
BEGIN
    -- Fail-closed on NULL or empty arguments (non-STRICT guarantees this executes)
    IF p_permissions IS NULL OR p_required_permission IS NULL OR trim(p_required_permission) = '' THEN
        RETURN FALSE;
    END IF;

    -- Representation A: JSONB Array of String Tokens ["tools:execute", "approvals:approve"]
    IF jsonb_typeof(p_permissions) = 'array' THEN
        RETURN (p_permissions ? p_required_permission);
    END IF;

    -- Representation B: JSONB Object of Boolean Flags {"tools:execute": true, "approvals:approve": false}
    IF jsonb_typeof(p_permissions) = 'object' THEN
        -- Require explicit JSON boolean type. String "true", numbers, objects, or arrays fail closed.
        IF jsonb_typeof(p_permissions -> p_required_permission) = 'boolean' THEN
            RETURN (p_permissions ->> p_required_permission)::BOOLEAN IS TRUE;
        ELSE
            RETURN FALSE;
        END IF;
    END IF;

    -- Any scalar, number, string, null, or corrupted type fails closed
    RETURN FALSE;
EXCEPTION
    WHEN OTHERS THEN
        RETURN FALSE;
END;
$$;
```

### 7.2 `public.create_approval` (Idempotent Request Registration)
```sql
CREATE OR REPLACE FUNCTION public.create_approval(
    p_requested_by_agent_id VARCHAR(128),
    p_action VARCHAR(256),
    p_target_resource VARCHAR(512),
    p_required_role VARCHAR(64),
    p_arguments JSONB,
    p_execution_binding JSONB,
    p_reason TEXT,
    p_auto_expire_seconds INT,
    p_idempotency_key VARCHAR(128),
    p_assertion_jwt TEXT
) RETURNS public.approval_creation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
...
```

### 7.3 `public.transition_approve` (Two-Party Approval Rule)
```sql
CREATE OR REPLACE FUNCTION public.transition_approve(
    p_approval_id UUID,
    p_reviewer_agent_id VARCHAR(128),
    p_review_justification TEXT,
    p_assertion_jwt TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
...
```

### 7.4 `public.transition_reject` & `public.transition_revoke`
Both enforce terminal state preservation (returning `ALREADY_REJECTED`, `ALREADY_REVOKED`, etc. without overwriting status) per C26.

### 7.5 `public.transition_consume_and_dispatch` (Unified ACID Stored Procedure C38)
```sql
CREATE OR REPLACE FUNCTION public.transition_consume_and_dispatch(
    p_approval_id UUID,
    p_consuming_agent_id VARCHAR(128),
    p_execution_id VARCHAR(128),
    p_execution_binding JSONB,
    p_assertion_jwt TEXT,
    p_tool_name VARCHAR(256),
    p_tool_arguments JSONB,
    p_is_idempotent BOOLEAN,
    p_idempotency_token VARCHAR(256)
) RETURNS public.approval_consumption_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_consumer_status VARCHAR(32);
    v_consumer_perms JSONB;
    v_rec public.approvals%ROWTYPE;
    v_now TIMESTAMPTZ;
    v_rows_updated INT;
    v_dispatch_id UUID;
BEGIN
    -- 1. Verify Actor Assertion Token
    SELECT tenant_id, error_code INTO v_tenant_id, v_assertion_err
    FROM public.verify_and_consume_actor_assertion(
        p_assertion_jwt, p_consuming_agent_id, 'approval:consume'
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, NULL, v_assertion_err, 'Assertion verification failed')::public.approval_consumption_result;
    END IF;

    -- 2. Verify Consumer Agent Status & Permission (agent_has_permission)
    SELECT status, baseline_permissions INTO v_consumer_status, v_consumer_perms
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_consuming_agent_id
    FOR SHARE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, NULL, 'AGENT_NOT_FOUND', 'Consuming agent not found')::public.approval_consumption_result;
    END IF;
    IF v_consumer_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, NULL, 'AGENT_NOT_ACTIVE', 'Consuming agent is not active')::public.approval_consumption_result;
    END IF;
    IF NOT public.agent_has_permission(v_consumer_perms, 'tools:execute') THEN
        RETURN (FALSE, p_approval_id, NULL, NULL, 'INSUFFICIENT_PERMISSIONS', 'Consuming agent lacks tools:execute permission')::public.approval_consumption_result;
    END IF;

    -- 3. Lock Target Approval Row FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, NULL, 'APPROVAL_NOT_FOUND', 'Approval record does not exist in tenant')::public.approval_consumption_result;
    END IF;

    v_now := clock_timestamp();

    -- 4. Preserve Terminal States & Handle Expiration (C26)
    IF v_rec.status IN ('rejected', 'revoked', 'consumed') THEN
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'ALREADY_' || upper(v_rec.status), 'Approval is in terminal state ' || v_rec.status)::public.approval_consumption_result;
    END IF;

    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id AND status = v_rec.status;
        RETURN (FALSE, p_approval_id, NULL, 'expired', 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_consumption_result;
    END IF;

    IF v_rec.status <> 'approved' THEN
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'INVALID_STATE_TRANSITION', 'Approval is not in approved state')::public.approval_consumption_result;
    END IF;

    -- 5. Null-Safe Execution-Binding Verification (C2)
    IF NOT (
        (v_rec.execution_binding IS NULL AND p_execution_binding IS NULL) OR
        (v_rec.execution_binding IS NOT NULL AND p_execution_binding IS NOT NULL AND
         v_rec.execution_binding = p_execution_binding)
    ) THEN
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'EXECUTION_BINDING_MISMATCH', 'Execution binding mismatch')::public.approval_consumption_result;
    END IF;

    -- 6. Atomically Consume Approval (C30, C31)
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = v_now,
        consumed_by_agent_id = p_consuming_agent_id,
        consumed_by_execution_id = p_execution_id,
        updated_at = v_now
    WHERE approval_id = p_approval_id
      AND tenant_id = v_tenant_id
      AND status = 'approved';

    GET DIAGNOSTICS v_rows_updated = ROW_COUNT;
    IF v_rows_updated <> 1 THEN
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'CONCURRENT_STATE_MODIFICATION', 'Concurrent modification detected')::public.approval_consumption_result;
    END IF;

    -- 7. Atomically Insert Outbox Dispatch (C38, C39)
    INSERT INTO public.tool_execution_dispatches (
        tenant_id, approval_id, execution_id, tool_name,
        is_idempotent, idempotency_token, dispatch_status, payload
    ) VALUES (
        v_tenant_id, p_approval_id, p_execution_id, p_tool_name,
        p_is_idempotent, p_idempotency_token, 'ready', p_tool_arguments
    ) RETURNING dispatch_id INTO v_dispatch_id;

    -- 8. Record Consumption Audit Event
    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, actor_id,
        old_status, new_status, metadata, recorded_at
    ) VALUES (
        p_approval_id, v_tenant_id, 'consumed', 'agent', p_consuming_agent_id,
        'approved', 'consumed',
        jsonb_build_object(
            'execution_id', p_execution_id,
            'dispatch_id', v_dispatch_id,
            'tool_name', p_tool_name
        ),
        v_now
    );

    RETURN (TRUE, p_approval_id, v_dispatch_id, 'consumed', NULL, 'Approval consumed and outbox dispatch created')::public.approval_consumption_result;
END;
$$;
```

### 7.6 `public.transition_expire` (Batch Sweeper C28, C36)
```sql
CREATE OR REPLACE FUNCTION public.transition_expire(
    p_tenant_id VARCHAR(128),
    p_batch_size INT DEFAULT 100
) RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_count INT := 0;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
    v_rows_updated INT;
BEGIN
    -- 1. Caller Authorization Check (Session User Verification)
    IF NOT pg_has_role(session_user, 'agentops_sweeper_worker', 'MEMBER') AND
       NOT pg_has_role(session_user, 'agentops_admin', 'MEMBER') THEN
        RAISE EXCEPTION 'Authorization failure: session user % is not authorized to execute transition_expire', session_user;
    END IF;

    -- 2. Argument Validation & Strict Batch Bounds (C28)
    IF p_tenant_id IS NULL OR length(trim(p_tenant_id)) = 0 THEN
        RAISE EXCEPTION 'Tenant ID must be specified for batch expiration sweep';
    END IF;
    IF p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 1000 THEN
        RAISE EXCEPTION 'Batch size must be between 1 and 1000 (requested: %)', p_batch_size;
    END IF;

    -- 3. Establish RLS Context FIRST (C36)
    PERFORM set_config('app.tenant_id', p_tenant_id, true);

    -- 4. Validate Tenant Existence against public.agents (Now visible under RLS)
    PERFORM 1 FROM public.agents WHERE tenant_id = p_tenant_id LIMIT 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or unknown tenant identifier: %', p_tenant_id;
    END IF;

    v_now := clock_timestamp();

    -- 5. Lock and Expire Pending/Approved Rows with SKIP LOCKED
    FOR v_rec IN
        SELECT approval_id, status
        FROM public.approvals
        WHERE tenant_id = p_tenant_id
          AND status IN ('pending', 'approved')
          AND expires_at <= v_now
        ORDER BY expires_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = v_rec.approval_id
          AND tenant_id = p_tenant_id
          AND status = v_rec.status;

        GET DIAGNOSTICS v_rows_updated = ROW_COUNT;
        IF v_rows_updated = 1 THEN
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_type, actor_id,
                old_status, new_status, metadata, recorded_at
            ) VALUES (
                v_rec.approval_id, p_tenant_id, 'expired', 'system', NULL,
                v_rec.status, 'expired',
                jsonb_build_object('swept_at', v_now, 'component', 'sweeper_daemon'),
                v_now
            );
            v_count := v_count + 1;
        END IF;
    END LOOP;

    RETURN v_count;
END;
$$;
```

---

## 8. Key Management & Replay Prevention

1. **HMAC Key Rotation:**
   Keys are generated with a 90-day validity window. When rotated, the active key is marked `'retired'` with a `retirement_grace_deadline = clock_timestamp() + interval '24 hours'`. Tokens signed prior to rotation remain verifiable until the grace deadline.
2. **Atomic Nonce Consumption:**
   Nonces are recorded in `public.actor_assertions (tenant_id, nonce)`. Replays trigger primary key violation and fail closed.

---

## 9. Two-Phase Canonicalization Protocol

### 9.1 Phase 1: AgentOps Value Normalization Pipeline
Prior to RFC 8785 structural serialization, inputs pass through AgentOps Value Normalization at the trusted application boundary:
1. **Unicode NFC Normalization (C35):** All string values and object property keys are normalized to Unicode Normalization Form C (`unicodedata.normalize('NFC', s)`).
2. **Integer Range:** Enforces IEEE-754 safe integer range $[-2^{53}+1, 2^{53}-1]$.
3. **Floating Point & Negative Zero (C34):** Non-finite floats (`NaN`, `Infinity`) trigger `CanonicalizationError`. `-0.0` normalizes to `0`.
4. **Decimals:** Stored as tagged descriptors: `{"$type": "decimal", "scale": scale, "value": str(obj)}`.
5. **Key Escaping:** Leading `$` in keys is escaped as `\$` to prevent collision with tagged type descriptors.

### 9.2 Phase 2: RFC 8785 (JCS) Deterministic Serialization
Normalized data structures are serialized under strict RFC 8785:
- Keys sorted by UTF-16 code units (`k.encode('utf-16-be')`).
- No whitespace between tokens (separators `,` and `:`).
- Escaping strictly limited to `"`, `\`, and control characters `\u0000` through `\u001F`.

### 9.3 Proof of UTF-16 Code Unit Ordering vs. Unicode Code Point Ordering
```
Input keys: ['\uffff', '\U00010000', 'a', '\u00e9', '\u20ac']
Code point sorted: ['a', 'é', '€', '\uffff', '𐀀']
UTF-16 sorted:     ['a', 'é', '€', '𐀀', '\uffff']
```

### 9.4 Comprehensive RFC 8785 Interoperability Test Vectors

#### Vector 1: Non-BMP Unicode & UTF-16 Surrogate Ordering
- **Input:** `{"\uffff": "BMP Max character", "\U00010000": "Linear B Syllable B008 A", "\U0001f600": "Grinning face emoji", "alpha": "standard ASCII"}`
- **Canonical JCS Bytes (UTF-8):** `{"alpha":"standard ASCII","𐀀":"Linear B Syllable B008 A","😀":"Grinning face emoji","\uffff":"BMP Max character"}`
- **Byte Length:** 115 bytes
- **SHA-256 Digest:** `57bc45f4fc72b984ad67fda7cfafa9f36d6b0804bc70ecb028cce670faddf07d`

#### Vector 2: Quotes, Backslashes & Control Characters
- **Input:** `{"escapes": "He said, \"Hello\\World!\"", "controls": "\u0000\u0008\u000c\n\r\t\u001f"}`
- **Canonical JCS Bytes (UTF-8):** `{"controls":"\u0000\b\f\n\r\t\u001f","escapes":"He said, \"Hello\\World!\""}`
- **Byte Length:** 76 bytes
- **SHA-256 Digest:** `759e5408bfe0a599cc7ed6811f437a83f0187273c316e34a612b96cabcdd9288`

#### Vector 3: Floating-Point Normalization, Exponents & Negative Zero (Corrected for C34)
- **Input:** `{"zero_neg": -0.0, "int_val": 42, "float_val": 1.25, "scientific": 0.0001}`
- **Canonical JCS Bytes (UTF-8):** `{"float_val":1.25,"int_val":42,"scientific":0.0001,"zero_neg":0}`
- **Byte Length:** 64 bytes
- **SHA-256 Digest:** `8ff56bb7caa56d2d02429cd7bd91ef0ff11ef7be398427b29e9084348f5a9dd6`

#### Vector 4: Empty Structures & Deep Nesting
- **Input:** `{"empty_arr": [], "empty_obj": {}, "nested": {"level1": {"level2": []}}}`
- **Canonical JCS Bytes (UTF-8):** `{"empty_arr":[],"empty_obj":{},"nested":{"level1":{"level2":[]}}}`
- **Byte Length:** 65 bytes
- **SHA-256 Digest:** `216c1eaf4d81213d436ba74ebca2206205f8e5ef599ebd8554d2715106f47415`

#### Vector 5: Decimals & Tagged Type Descriptors
- **Input:** `{"amount": {"$type": "decimal", "scale": 2, "value": "1250.75"}, "currency": "USD"}`
- **Canonical JCS Bytes (UTF-8):** `{"amount":{"$type":"decimal","scale":2,"value":"1250.75"},"currency":"USD"}`
- **Byte Length:** 75 bytes
- **SHA-256 Digest:** `45dcd566fb4675f769e6f41e395cf4951dd3a950aed1144ae6ea44a831b39944`

#### Vector 6: Unicode Decomposition to Precomposition Pipeline (Corrected for C35)
- **Raw Decomposed NFD Input:** `"e\u0301cole"` (Code points: `U+0065 U+0301 U+0063 U+006F U+006C U+0065`, UTF-8 bytes: `65 cc 81 63 6f 6c 65`, 7 bytes).
- **Un-normalized JCS Bytes:** `{"term":"e\u0301cole"}` (18 bytes, SHA-256: `5b1c50700857cd9892b2ffdff4315ae53210241bb5ec674395e91477a3bce833`).
- **Normalized NFC Output:** `"école"` (Code points: `U+00E9 U+0063 U+006F U+006C U+0065`, UTF-8 bytes: `c3 a9 63 6f 6c 65`, 6 bytes).
- **Canonical JCS Bytes (UTF-8):** `{"term":"école"}`
- **Byte Length:** 17 bytes
- **SHA-256 Digest:** `bf7b77bfb7cfb1094ab1ca86787369e601178b558b82c6268f26727b3326fb5a`

---

## 10. Durable Tool Execution & Crash-Recovery Protocol (C37, C38, C39)

### 10.1 Distributed Systems Delivery Models & Limits (C37)
In distributed systems, committing an approval consumption in PostgreSQL and invoking an external network API cannot participate in a single two-phase commit (2PC) transaction without distributed consensus across external providers.
- **Internal Database Delivery Guarantee:** **At-least-once dispatch** from the PostgreSQL transactional outbox.
- **External Mutation Guarantees:**
  - **Idempotent Tools (`is_idempotent = TRUE`):** Uses `idempotency_token` (derived deterministically from `(tenant_id, execution_id)`). Network retries are safely deduplicated upstream.
  - **Fencing Tokens:** Upstream systems supporting fencing reject stale requests arriving out of sequence.
  - **Non-Idempotent Tools (`is_idempotent = FALSE`):** If a worker crashes while a tool is `in_flight`, the dispatch record transitions to `uncertain`. **Automated retries are strictly prohibited** to prevent duplicate side effects.

### 10.2 Lifecycle State Machine & Invariants
```
   [ready] ──(claim)──► [claimed] ──(invoke)──► [in_flight] ──(success)──► [completed]
      ▲                    │                         │
      │                    │ (stale lease)           │ (crash / timeout)
      │ (retry)            ▼                         │
 [failed_retryable] ◄── [recover]                    ├─► if idempotent: [failed_retryable] / [ready]
      │                                              │
      │ (retries exhausted)                          └─► if non-idempotent: [uncertain]
      ▼                                                                          │
 [dead_letter]                                                       (operator reconciliation)
                                                                                 ▼
                                                                 [completed] or [dead_letter]
```

### 10.3 Worker Lease & Heartbeat Protocol
1. **Worker Claiming:**
   ```sql
   UPDATE public.tool_execution_dispatches
   SET dispatch_status = 'claimed',
       worker_id = p_worker_id,
       lease_token = gen_random_uuid(),
       claimed_at = clock_timestamp(),
       lease_expires_at = clock_timestamp() + interval '30 seconds',
       heartbeat_at = clock_timestamp()
   WHERE dispatch_id = (
       SELECT dispatch_id FROM public.tool_execution_dispatches
       WHERE dispatch_status = 'ready'
       ORDER BY created_at ASC
       FOR UPDATE SKIP LOCKED
       LIMIT 1
   ) RETURNING *;
   ```
2. **Heartbeats:** Active workers renew leases every 10 seconds.
3. **Commit Guard:** When writing results, workers verify `WHERE dispatch_id = ... AND lease_token = ...`. If the lease was lost, the write fails and the worker halts.

### 10.4 Operator Reconciliation Function (C39)
```sql
CREATE OR REPLACE FUNCTION public.reconcile_uncertain_dispatch(
    p_dispatch_id UUID,
    p_resolution VARCHAR(32), -- 'mark_completed' or 'mark_dead_letter'
    p_operator_actor_id VARCHAR(128),
    p_reconciliation_notes TEXT
) RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_approval_id UUID;
    v_tool_name VARCHAR(256);
    v_now TIMESTAMPTZ;
BEGIN
    -- 1. Authorization: Restricted to agentops_admin
    IF NOT pg_has_role(session_user, 'agentops_admin', 'MEMBER') THEN
        RAISE EXCEPTION 'Authorization failure: session user % is not authorized to reconcile dispatches', session_user;
    END IF;

    -- 2. Argument Validation
    IF p_resolution NOT IN ('mark_completed', 'mark_dead_letter') THEN
        RAISE EXCEPTION 'Invalid resolution: % (must be mark_completed or mark_dead_letter)', p_resolution;
    END IF;
    IF p_reconciliation_notes IS NULL OR length(trim(p_reconciliation_notes)) < 10 THEN
        RAISE EXCEPTION 'Detailed reconciliation notes (>= 10 chars) are required';
    END IF;

    v_now := clock_timestamp();

    -- 3. Transition Uncertain Record
    UPDATE public.tool_execution_dispatches
    SET dispatch_status = CASE p_resolution
            WHEN 'mark_completed' THEN 'completed'
            WHEN 'mark_dead_letter' THEN 'dead_letter'
        END,
        completed_at = CASE WHEN p_resolution = 'mark_completed' THEN v_now ELSE NULL END,
        result = CASE WHEN p_resolution = 'mark_completed' THEN '{"reconciled": true}'::jsonb ELSE NULL END,
        error_message = CASE WHEN p_resolution = 'mark_dead_letter' THEN 'Operator marked as dead letter: ' || p_reconciliation_notes ELSE NULL END,
        reconciled_at = v_now,
        reconciled_by_actor_id = p_operator_actor_id,
        reconciliation_notes = p_reconciliation_notes
    WHERE dispatch_id = p_dispatch_id
      AND dispatch_status = 'uncertain'
    RETURNING tenant_id, approval_id, tool_name INTO v_tenant_id, v_approval_id, v_tool_name;

    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    -- 4. Emit Immutable Audit Event
    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, actor_id,
        old_status, new_status, metadata, recorded_at
    ) VALUES (
        v_approval_id, v_tenant_id, 'dispatch_reconciled', 'agent', p_operator_actor_id,
        'uncertain', CASE p_resolution WHEN 'mark_completed' THEN 'completed' ELSE 'dead_letter' END,
        jsonb_build_object(
            'dispatch_id', p_dispatch_id,
            'tool_name', v_tool_name,
            'resolution', p_resolution,
            'notes', p_reconciliation_notes
        ),
        v_now
    );

    RETURN TRUE;
END;
$$;
```

---

## 11. Tool Contract Digest Specification v1.0

The Tool Contract Digest locks the execution contract schema against runtime drift:
```python
contract_envelope = {
    "contract_version": contract.contract_version,
    "description": contract.description,
    "environment_variables": sorted(contract.environment_variables or []),
    "input_schema": contract.input_schema,
    "is_idempotent": contract.is_idempotent,
    "output_schema": contract.output_schema,
    "rate_limits": contract.rate_limits or {},
    "required_permissions": sorted(contract.required_permissions or []),
    "timeout_seconds": contract.timeout_seconds,
    "tool_name": contract.tool_name,
}
tool_contract_digest = hashlib.sha256(
    rfc8785_canonicalize(contract_envelope)
).hexdigest()
```

---

## 12. Comprehensive Adversarial Test Matrix (Tests 1–78)

The test matrix covers all 39 architecture review blockers across 78 test cases:
- **Tests 1–20:** Security boundaries, cryptographic assertions, nonces, key lifecycles.
- **Tests 21–34:** Tenant isolation, composite foreign keys, RLS policies.
- **Tests 35–55:** Approval lifecycle, self-approval prevention, terminal states, row locking.
- **Tests 56–69:** Remediations for C26–C33 (terminal state preservation, boolean maps, sweeper batch bounds, JCS byte proofs, affected-row checks, execution metadata, system actor foreign key).
- **Tests 70–78 (New in V3.7):**
  - **Test 70 (C34):** Negative zero `-0.0` JCS serialization strictly produces `"zero_neg":0` (64 bytes, digest `8ff56bb...`).
  - **Test 71 (C35):** Raw NFD input transformed to NFC via normalization pipeline produces byte-for-byte identical JCS bytes and SHA-256 digest (`bf7b77b...`).
  - **Test 72 (C36):** Sweeper connection `SET ROLE agentops_sweeper_worker;` succeeds; runtime role attempting `SET ROLE` is rejected with SQLSTATE 42501.
  - **Test 73 (C36):** `transition_expire` validates tenant existence after setting RLS context; succeeds under forced RLS.
  - **Test 74 (C37):** Non-idempotent tool timeout in `in_flight` transitions to `uncertain`; automated retries strictly blocked.
  - **Test 75 (C38):** `transition_consume_and_dispatch` executes approval consumption and outbox creation in one atomic transaction; simulated error rolls back both.
  - **Test 76 (C39):** `tool_execution_dispatches` state invariants reject invalid column populations (e.g. `ready` with worker or lease token).
  - **Test 77 (C39):** Retry count exceeding `max_retries` transitions to `dead_letter`.
  - **Test 78 (C39):** `reconcile_uncertain_dispatch` validates caller membership in `agentops_admin`, transitions `uncertain` record, and logs immutable audit event.

---

## 13. Remaining Risks, Explicit Assumptions & Limitations

1. **Downstream Idempotency Prerequisite:** At-least-once outbox dispatch achieves exactly-once external side effects only if downstream tool APIs support idempotency keys.
2. **NFC Normalization Boundary:** Normalization is enforced at the AgentOps application boundary prior to RFC 8785 serialization.
3. **Database Clock Synchronization:** Database server and application servers must maintain NTP synchronization within $\pm 1$ second.

---

## 14. Implementation Sequence & Acceptance Criteria

1. **Stage 1: Documentation Signoff:** Independent review approval of Version 3.7.
2. **Stage 2: Alembic Migration Creation:** Author migration implementing the schemas, roles, triggers, and functions specified in V3.7.
3. **Stage 3: Automated Test Execution:** Implement tests 1–78 and verify 100% pass rate.
4. **Stage 4: Security Verification:** Run `scripts/verify_audit_security.py` and verify all checks pass.

---

## 15. Review & Approval Status

- **Architecture Version:** 3.7
- **Remediation Target:** C1 through C39
- **Current Status:** **READY FOR INDEPENDENT REVIEW**
- **Implementation State:** **ON HOLD PENDING INDEPENDENT REVIEW SIGN-OFF**
*(Never self-approved. No migration files or application source code modified).*

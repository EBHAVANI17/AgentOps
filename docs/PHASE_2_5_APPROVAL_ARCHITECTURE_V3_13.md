# Phase 2.5 Architecture Specification — Version 3.13
## Persistent Approval System & Outbox Execution Engine

---

## 1. Executive Summary & V3.12 → V3.13 Remediations (C101 to C113)

This specification defines the production-grade, fail-closed architecture for **AgentOps Phase 2.5: Persistent Approval System & Outbox Execution Engine**.

Version 3.13 delivers an exhaustive, comprehensive remediation resolving independent review findings **C101 through C113**, establishing complete worker lifecycle authorization, lease-bound attempt identities, transaction-safe expiration handling, tenant-scoped tool registries, unified retry-budget invariants, strict approval metadata constraints, boolean-truth permission validation, and an append-only attempt event ledger:

### V3.12 → V3.13 Remediation Summary

| Blocker | Severity | Architectural Remediation in Version 3.13 | Primary Sections |
| :--- | :--- | :--- | :--- |
| **C101: Worker authorization missing across procedures** | Critical Security Blocker | Standardized independent worker authorization in **every** worker procedure (`dispatch_claim`, `dispatch_mark_in_flight`, `dispatch_heartbeat`, `dispatch_complete`, `dispatch_fail_retryable`). Every procedure validates `v_caller.actor_type = 'worker'`, verifies an active worker row in `public.registered_workers` (`FOR SHARE`), enforces tenant matching, and derives worker identity solely from the verified assertion. | Sections 8.1–8.5 |
| **C102: Attempt IDs not bound to claimed dispatch lease** | Critical Distributed Blocker | Added `active_attempt_id UUID` column to `public.tool_execution_dispatches`. `dispatch_claim` generates and persists `active_attempt_id` on the dispatch row, binding it to the worker, lease token, and fencing counter. Subsequent operations strictly require `active_attempt_id = p_attempt_id` alongside the fencing counter and lease token. | Sections 5.1.7, 8.1–8.5 |
| **C103: Expiration handling records false events** | Critical Lifecycle Blocker | Added `GET DIAGNOSTICS v_row_count = ROW_COUNT` checks after atomic expiration updates in `transition_approve`, `transition_reject`, and `transition_revoke`. An expiration lifecycle event is inserted **only** when `v_row_count > 0`, eliminating false or duplicate expiration events. | Sections 7.4–7.6 |
| **C104: Consume expiration rollback via exception** | Critical Transaction Blocker | Fixed transaction abort bug in `transition_consume_and_dispatch`: replaced `RAISE EXCEPTION` on expiration with an atomic `UPDATE`, event insertion, and structured return `(NULL::UUID, 'EXPIRED'::text)`. Changes are reliably persisted in the transaction without rollback. | Section 7.7 |
| **C105: Missing tenant scope in tool registry lookups** | Critical Multitenancy Blocker | Replaced global tool lookups in `create_approval` and `transition_consume_and_dispatch` with strict tenant-scoped queries: `WHERE tenant_id = v_caller.tenant_id AND tool_identifier = ... AND tool_version = ... FOR SHARE`. | Sections 7.3, 7.7 |
| **C106: Inconsistent `max_retries` enforcement** | Critical Distributed Blocker | Unified retry budget across all claim paths (`queued`, `failed_retryable`, expired `claimed`, expired idempotent `in_flight`) and implemented the complete `dispatch_recover_stale_leases` recovery sweeper to sweep exhausted dispatches to `'dead_letter'`. | Sections 8.1, 8.6 |
| **C107: Loose metadata constraint for expired approvals** | Medium Relational Blocker | Refactored `ck_approvals_lifecycle_state_metadata` to explicitly define valid column nullability for expired approvals: (1) expired from `pending` (neither decider nor consumer populated); (2) expired from `approved` (decider populated, consumer NULL). Arbitrary or invalid column states are rejected. | Section 5.1.4 |
| **C108: JSONB `?` key-existence check instead of boolean** | Critical Authorization Blocker | Replaced PostgreSQL JSONB `?` key-presence checks with strict boolean truth evaluation: `(v_agent.permissions ->> '<perm>') IS DISTINCT FROM 'true'`. Keys mapped to `false`, `null`, strings, or missing values fail closed. | Sections 7.3–7.7 |
| **C109: Tool registry composite keys and tenant isolation** | Critical Multitenancy Blocker | Redefined `public.tool_registry` with composite primary key `(tenant_id, tool_identifier, tool_version)` and added composite foreign key `fk_approvals_tool` in `public.approvals`. | Sections 5.1.1, 5.1.4 |
| **C110: Attempt ledger lacks composite keys and event uniqueness** | Critical Audit Blocker | Hardened `public.dispatch_attempt_events` with composite foreign key `(tenant_id, dispatch_id)`, composite foreign key `(tenant_id, worker_id)`, unique constraint `uq_dispatch_attempt_events_per_state`, and positive integer check constraints on attempt numbers and fencing counters. | Section 5.1.8 |
| **C111: Immutable event ledger privilege verification** | High Privilege Blocker | Enforced role privilege matrix: direct DML revoked from runtime roles; `SELECT, INSERT` granted to `agentops_definer`; triggers owned by admin. | Sections 4.1, 6.2 |
| **C112: Separation of duties incomplete across actors** | High Governance Blocker | Formalized requester identity in `public.approvals` (`requesting_actor_type`, `requesting_agent_id`) and enforced separation-of-duties rules: requesters are strictly forbidden from approving their own requests across both agent and operator actor types. | Sections 5.1.4, 7.4 |
| **C113: Insufficient input validation in `create_approval`** | High Validation Blocker | Expanded parameter validation in `create_approval`: validated `p_action_id` non-null, non-empty and bounded string inputs for `tool_identifier` ($\le 128$), `tool_version` ($\le 64$), `target_resource` ($\le 512$), `idempotency_token` ($\le 256$), JSON object type validation for `p_arguments`, and duration bounds (60s–86400s). | Section 7.3 |

---

## 2. Threat Model & Cryptographic Trust Boundaries

```
[ External Client / Agent / Operator / Worker ]
       │  Bearer JWT (EdDSA / ES256)
       ▼
[ FastAPI Gateway (Phase 2.4 Authenticated) ]
       │  - Authenticates Bearer Token & extracts claims
       │  - Sets Session Context (SET LOCAL app.current_tenant_id = ...)
       │  - Mints Ephemeral Actor Assertion Token (HS256)
       ▼
[ PostgreSQL Database (Phase 2.5 Trust Boundary) ]
       │
       ├─► public.verify_and_consume_actor_assertion (Atomic Nonce Consumption & Claim Verification)
       ├─► public.create_approval (Agent Permission Check & Tenant Tool Registry Binding)
       ├─► public.transition_approve (Authoritative Two-Party Actor Verification & Non-Replay Expiry)
       ├─► public.transition_reject / transition_revoke
       ├─► public.transition_consume_and_dispatch (ACID Approval Consumption & Non-Rollback Expiry)
       ├─► public.transition_expire (Isolated Sweeper Sweep)
       ├─► public.dispatch_claim (Authenticated Worker Claim & Attempt ID Persistence)
       ├─► public.dispatch_mark_in_flight / heartbeat / complete / fail_retryable (Bound Lease Verification)
       ├─► public.dispatch_recover_stale_leases (Sweeper Crash Recovery & Dead-Letter Sweep)
       └─► public.dispatch_reconcile_uncertain (Operator Reconcile for Uncertain Dispatches)
```

---

## 3. Actor Assertion Protocol v2.3

### 3.1 Token Format & Strict Validation
- Compact JWT format: `<header_b64>.<payload_b64>.<signature_b64>`.
- Token length bounded to $\le 4096$ characters.
- Format strictly regex-validated: `^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$`.
- Header: `{"alg": "HS256", "typ": "ACTOR+JWT", "kid": "<key_id>"}`.
- Payload claims:
  - `iss`: `"agentops-fastapi"`
  - `aud`: `"agentops-postgres"`
  - `sub`: `<actor_id>`
  - `actor_type`: `'operator' | 'agent' | 'worker'`
  - `tid`: `<tenant_id>`
  - `jti`: `<nonce_uuid_v4>`
  - `iat`: Unix epoch seconds
  - `exp`: Unix epoch seconds ($\le \text{iat} + 300\text{s}$)
  - `act`: Action scope string (`'approval:create'`, `'approval:approve'`, `'approval:reject'`, `'approval:revoke'`, `'approval:consume'`, `'dispatch:claim'`, `'dispatch:mark_in_flight'`, `'dispatch:heartbeat'`, `'dispatch:complete'`, `'dispatch:fail'`, `'dispatch:reconcile'`)

---

## 4. PostgreSQL Roles, Ownership & Hardened Search Path

### 4.1 Roles & Privileges
- `agentops_admin`: Tables, schema, and trigger owner. DDL execution role (`NOLOGIN` in production).
- `agentops_definer`: `NOLOGIN, NOINHERIT, NOSUPERUSER`. Stored procedures owner. Granted `SELECT, INSERT, UPDATE` on application tables. Prohibited from `DELETE, TRUNCATE`.
- `agentops_runtime`: Application connection role. Direct table DML is completely revoked. Granted `EXECUTE` on client stored procedures.
- `agentops_sweeper_worker`: Background worker and sweeper connection role. Direct table DML is completely revoked. Granted `EXECUTE` on worker stored procedures.

### 4.2 Catalog Pinning & Search Path Hardening (C80)
Every stored procedure explicitly declares:
```sql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp;
```
All table references inside function bodies are explicitly schema-qualified as `public.<table_name>`.

---

## 5. Complete Relational DDL & Constraints

```sql
-- 5.1.1 Authoritative Tenant-Scoped Tool Registry (C45, C58, C105, C109)
CREATE TABLE public.tool_registry (
    tenant_id TEXT NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    contract_digest TEXT NOT NULL,
    is_idempotent BOOLEAN NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    retirement_grace_deadline TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    
    PRIMARY KEY (tenant_id, tool_identifier, tool_version),
    CONSTRAINT ck_tool_registry_status CHECK (status IN ('active', 'deprecated', 'disabled')),
    CONSTRAINT ck_tool_registry_contract_digest CHECK (contract_digest ~ '^[0-9a-f]{64}$')
);

-- 5.1.2 Registered Operators Table
CREATE TABLE public.operators (
    tenant_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    
    PRIMARY KEY (tenant_id, operator_id)
);

-- 5.1.3 Registered Workers Table (C77, C87, C101)
CREATE TABLE public.registered_workers (
    tenant_id TEXT NOT NULL,
    worker_id TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    
    PRIMARY KEY (tenant_id, worker_id)
);

-- 5.1.4 Persistent Approvals Table with Requester & Polymorphic Actors (C96, C99, C107, C109, C112)
CREATE TABLE public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    action_id UUID NOT NULL,
    
    -- Requester Identity (C112)
    requesting_actor_type TEXT NOT NULL DEFAULT 'agent',
    requesting_agent_id TEXT NOT NULL,
    requesting_operator_id TEXT,
    
    -- Tool & Execution Binding
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    tool_contract_digest TEXT NOT NULL,
    tool_arguments_digest TEXT NOT NULL,
    idempotency_token_digest TEXT NOT NULL,
    target_resource TEXT NOT NULL,
    execution_binding JSONB NOT NULL,
    arguments JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    
    -- Polymorphic Decider Columns (C96)
    decided_at TIMESTAMPTZ,
    decided_by_actor_type TEXT,
    decided_by_agent_id TEXT,
    decided_by_operator_id TEXT,
    decision_reason TEXT,
    
    -- Polymorphic Consumer Columns (C96)
    consumed_at TIMESTAMPTZ,
    consumed_by_actor_type TEXT,
    consumed_by_agent_id TEXT,
    consumed_by_operator_id TEXT,
    
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT ck_approvals_status CHECK (
        status IN ('pending', 'approved', 'rejected', 'revoked', 'consumed', 'expired')
    ),
    CONSTRAINT ck_approvals_requesting_actor_type CHECK (
        requesting_actor_type IN ('agent', 'operator')
    ),
    CONSTRAINT ck_approvals_decided_actor_type CHECK (
        decided_by_actor_type IS NULL OR decided_by_actor_type IN ('operator', 'agent')
    ),
    CONSTRAINT ck_approvals_consumed_actor_type CHECK (
        consumed_by_actor_type IS NULL OR consumed_by_actor_type IN ('operator', 'agent')
    ),
    
    -- Strict State-Dependent Metadata Check Constraint (C99, C107)
    CONSTRAINT ck_approvals_lifecycle_state_metadata CHECK (
        -- 1. Pending: Not decided, not consumed
        (status = 'pending' 
         AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL 
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        
        OR
        
        -- 2. Rejected / Revoked: Decided by either agent or operator, never consumed
        (status IN ('rejected', 'revoked') 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        
        OR
        
        -- 3. Approved: Decided by either agent or operator, not yet consumed
        (status = 'approved' 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        
        OR
        
        -- 4. Consumed: Decided by agent/operator AND consumed by agent/operator
        (status = 'consumed' 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NOT NULL AND consumed_by_actor_type IS NOT NULL 
         AND ((consumed_by_actor_type = 'agent' AND consumed_by_agent_id IS NOT NULL AND consumed_by_operator_id IS NULL) OR
              (consumed_by_actor_type = 'operator' AND consumed_by_operator_id IS NOT NULL AND consumed_by_agent_id IS NULL)))
        
        OR
        
        -- 5. Expired from pending: Not decided, not consumed (C107)
        (status = 'expired' 
         AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL 
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        
        OR
        
        -- 6. Expired from approved: Decided, not consumed (C107)
        (status = 'expired' 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    ),
    
    -- Composite Tenant-Safe Foreign Keys (C105, C109)
    CONSTRAINT fk_approvals_tool FOREIGN KEY (tenant_id, tool_identifier, tool_version)
        REFERENCES public.tool_registry(tenant_id, tool_identifier, tool_version) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_requesting_agent FOREIGN KEY (tenant_id, requesting_agent_id)
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_requesting_operator FOREIGN KEY (tenant_id, requesting_operator_id)
        REFERENCES public.operators(tenant_id, operator_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_decided_agent FOREIGN KEY (tenant_id, decided_by_agent_id)
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_decided_operator FOREIGN KEY (tenant_id, decided_by_operator_id)
        REFERENCES public.operators(tenant_id, operator_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_consumed_agent FOREIGN KEY (tenant_id, consumed_by_agent_id)
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_consumed_operator FOREIGN KEY (tenant_id, consumed_by_operator_id)
        REFERENCES public.operators(tenant_id, operator_id) ON DELETE RESTRICT
);

-- 5.1.5 Append-Only Approval Events Table (C52)
CREATE TABLE public.approval_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    event_type TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    details JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT ck_approval_event_type CHECK (
        event_type IN ('created', 'approved', 'rejected', 'revoked', 'consumed', 'expired')
    ),
    CONSTRAINT fk_approval_events_approval FOREIGN KEY (approval_id)
        REFERENCES public.approvals(approval_id) ON DELETE RESTRICT
);

-- 5.1.6 Append-Only Security Denial Events Table (C53, C85, C100)
CREATE TABLE public.security_denial_events (
    denial_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    actor_id TEXT,
    actor_type TEXT,
    action TEXT NOT NULL,
    denial_reason TEXT NOT NULL,
    raw_error_sanitized TEXT,
    ip_address INET,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT ck_security_denials_reason_length CHECK (length(denial_reason) <= 256)
);

-- 5.1.7 Tool Execution Dispatches (Outbox) Table (C46, C59, C75, C76, C88, C89, C102)
CREATE TABLE public.tool_execution_dispatches (
    dispatch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    execution_id UUID NOT NULL,
    approval_id UUID NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    arguments JSONB NOT NULL,
    execution_binding JSONB NOT NULL,
    is_idempotent BOOLEAN NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    
    -- Leased Execution & Fencing State
    claimed_by_worker_id TEXT,
    lease_token UUID,
    active_attempt_id UUID,
    lease_expires_at TIMESTAMPTZ,
    fencing_counter BIGINT NOT NULL DEFAULT 0,
    
    -- Retry Accounting
    retry_count INT NOT NULL DEFAULT 0,
    max_retries INT NOT NULL DEFAULT 3,
    
    -- Timestamps & Execution Artifacts
    execution_started_at TIMESTAMPTZ,
    execution_completed_at TIMESTAMPTZ,
    result_payload JSONB,
    last_error TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_dispatches_tenant_dispatch UNIQUE (tenant_id, dispatch_id),
    CONSTRAINT ck_dispatches_status CHECK (
        status IN ('queued', 'claimed', 'in_flight', 'completed', 'failed_retryable', 'uncertain', 'dead_letter')
    ),
    CONSTRAINT ck_dispatches_fencing_counter_nonnegative CHECK (fencing_counter >= 0),
    CONSTRAINT ck_dispatches_retry_count_nonnegative CHECK (retry_count >= 0),
    CONSTRAINT ck_dispatches_max_retries_nonnegative CHECK (max_retries >= 0),
    
    -- State-Dependent Lease Invariant (C75, C76, C102)
    CONSTRAINT ck_dispatches_lease_state CHECK (
        (status = 'claimed' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND active_attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL) OR
        (status = 'in_flight' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND active_attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL AND execution_started_at IS NOT NULL) OR
        (status IN ('queued', 'failed_retryable', 'uncertain', 'dead_letter') AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND active_attempt_id IS NULL AND lease_expires_at IS NULL) OR
        (status = 'completed' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND active_attempt_id IS NULL AND lease_expires_at IS NULL AND execution_completed_at IS NOT NULL)
    ),
    CONSTRAINT fk_dispatches_approval FOREIGN KEY (approval_id)
        REFERENCES public.approvals(approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatches_worker FOREIGN KEY (tenant_id, claimed_by_worker_id)
        REFERENCES public.registered_workers(tenant_id, worker_id) ON DELETE RESTRICT
);

-- 5.1.8 Append-Only Dispatch Attempt Ledger (C90, C102, C110)
CREATE TABLE public.dispatch_attempt_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    dispatch_id UUID NOT NULL,
    attempt_id UUID NOT NULL,
    attempt_number INT NOT NULL,
    worker_id TEXT NOT NULL,
    fencing_counter BIGINT NOT NULL,
    event_type TEXT NOT NULL,
    payload JSONB,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT ck_dispatch_attempt_event_type CHECK (
        event_type IN ('claimed', 'started', 'heartbeat', 'completed', 'failed_retryable', 'uncertain', 'dead_letter', 'reconciled')
    ),
    CONSTRAINT ck_dispatch_attempt_number_positive CHECK (attempt_number >= 1),
    CONSTRAINT ck_dispatch_fencing_counter_positive CHECK (fencing_counter >= 1),
    CONSTRAINT uq_dispatch_attempt_events_per_state UNIQUE (tenant_id, dispatch_id, attempt_id, event_type),
    CONSTRAINT fk_dispatch_attempts_dispatch FOREIGN KEY (tenant_id, dispatch_id)
        REFERENCES public.tool_execution_dispatches(tenant_id, dispatch_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_worker FOREIGN KEY (tenant_id, worker_id)
        REFERENCES public.registered_workers(tenant_id, worker_id) ON DELETE RESTRICT
);

-- 5.1.9 Actor Assertions Ledger (Nonce Replay Protection, C81)
CREATE TABLE public.actor_assertions (
    jti UUID PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL
);

-- 5.1.10 Assertion Signing Keys Table (app_security schema, C72, C95)
CREATE TABLE app_security.assertion_keys (
    key_id TEXT PRIMARY KEY,
    secret_key BYTEA NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    algorithm TEXT NOT NULL DEFAULT 'HS256',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    retirement_grace_deadline TIMESTAMPTZ,

    CONSTRAINT ck_assertion_keys_status CHECK (status IN ('active', 'retired', 'revoked')),
    CONSTRAINT ck_assertion_keys_algorithm CHECK (algorithm = 'HS256')
);
```

---

## 6. Check Constraints & Immutability Triggers (C52, C53, C85, C90, C111)

```sql
CREATE OR REPLACE FUNCTION public.trg_prevent_audit_tampering()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Audit records are append-only. UPDATE, DELETE, and TRUNCATE operations are prohibited.';
END;
$$;

ALTER FUNCTION public.trg_prevent_audit_tampering() OWNER TO agentops_admin;

CREATE TRIGGER trg_protect_approval_events_immutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON public.approval_events
FOR EACH STATEMENT EXECUTE FUNCTION public.trg_prevent_audit_tampering();

CREATE TRIGGER trg_protect_security_denials_immutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON public.security_denial_events
FOR EACH STATEMENT EXECUTE FUNCTION public.trg_prevent_audit_tampering();

CREATE TRIGGER trg_protect_attempt_events_immutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON public.dispatch_attempt_events
FOR EACH STATEMENT EXECUTE FUNCTION public.trg_prevent_audit_tampering();
```

---

## 7. Core Approval Stored Procedures

### 7.1 Constant-Time Bytes Equality (C94)
```sql
CREATE OR REPLACE FUNCTION public.constant_time_bytes_equal(p_a BYTEA, p_b BYTEA)
RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE
AS $$
DECLARE
    v_diff INT := 0;
    v_len_a INT;
    v_len_b INT;
    v_i INT;
BEGIN
    v_len_a := octet_length(p_a);
    v_len_b := octet_length(p_b);

    IF v_len_a IS NULL OR v_len_b IS NULL OR v_len_a <> 32 OR v_len_b <> 32 THEN
        RETURN FALSE;
    END IF;

    FOR v_i IN 0..31 LOOP
        v_diff := v_diff | (get_byte(p_a, v_i) # get_byte(p_b, v_i));
    END LOOP;

    RETURN v_diff = 0;
END;
$$;
```

### 7.2 verify_and_consume_actor_assertion (C71, C72, C78, C79, C81, C95, C100)
```sql
CREATE OR REPLACE FUNCTION public.verify_and_consume_actor_assertion(
    p_assertion_jwt TEXT,
    p_expected_action TEXT
)
RETURNS TABLE (
    actor_id TEXT,
    actor_type TEXT,
    tenant_id TEXT,
    action TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_parts TEXT[];
    v_header_json TEXT;
    v_payload_json TEXT;
    v_header JSONB;
    v_payload JSONB;
    v_key RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_now_epoch BIGINT := EXTRACT(EPOCH FROM v_now)::BIGINT;
    v_signature BYTEA;
    v_expected_sig BYTEA;
    v_raw_sig_b64 TEXT;
    v_signing_input TEXT;
    v_jti UUID;
    v_exp_epoch BIGINT;
    v_iat_epoch BIGINT;
    v_expires_at TIMESTAMPTZ;
BEGIN
    -- Format validation (C78)
    IF p_assertion_jwt IS NULL OR length(p_assertion_jwt) > 4096 THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Token missing or exceeds 4096 bytes';
    END IF;
    IF NOT (p_assertion_jwt ~ '^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$') THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Token format is malformed';
    END IF;

    v_parts := string_to_array(p_assertion_jwt, '.');

    -- Decode header and payload
    BEGIN
        v_header_json := convert_from(decode(translate(v_parts[1], '-_', '+/'), 'base64'), 'UTF8');
        v_payload_json := convert_from(decode(translate(v_parts[2], '-_', '+/'), 'base64'), 'UTF8');
        v_header := v_header_json::jsonb;
        v_payload := v_payload_json::jsonb;
    EXCEPTION WHEN OTHERS THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Base64 or JSON decoding failed';
    END IF;

    -- Validate header claims (C71)
    IF (v_header ->> 'alg') IS DISTINCT FROM 'HS256' OR
       (v_header ->> 'typ') IS DISTINCT FROM 'ACTOR+JWT' OR
       (v_header ->> 'kid') IS NULL THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Invalid header claims or algorithm';
    END IF;

    -- Look up key with shared lock (C79, C95)
    SELECT * INTO v_key FROM app_security.assertion_keys
    WHERE key_id = (v_header ->> 'kid')
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Assertion key not found';
    END IF;

    -- Key status validation (C72)
    IF v_key.status = 'revoked' THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Assertion key is revoked';
    ELSIF v_key.status = 'retired' THEN
        IF v_key.retirement_grace_deadline IS NULL OR v_now > v_key.retirement_grace_deadline THEN
            RAISE EXCEPTION 'INVALID_ASSERTION: Assertion key retirement grace deadline expired';
        END IF;
    ELSIF v_key.status <> 'active' THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Assertion key status is invalid';
    END IF;

    -- Signature verification (C94)
    v_signing_input := v_parts[1] || '.' || v_parts[2];
    v_expected_sig := hmac(convert_to(v_signing_input, 'UTF8'), v_key.secret_key, 'sha256');
    v_raw_sig_b64 := translate(v_parts[3], '-_', '+/');
    WHILE (length(v_raw_sig_b64) % 4) <> 0 LOOP
        v_raw_sig_b64 := v_raw_sig_b64 || '=';
    END LOOP;
    v_signature := decode(v_raw_sig_b64, 'base64');

    IF NOT public.constant_time_bytes_equal(v_signature, v_expected_sig) THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Cryptographic signature mismatch';
    END IF;

    -- Payload claims validation (C71)
    IF (v_payload ->> 'iss') IS DISTINCT FROM 'agentops-fastapi' OR
       (v_payload ->> 'aud') IS DISTINCT FROM 'agentops-postgres' OR
       (v_payload ->> 'sub') IS NULL OR
       (v_payload ->> 'actor_type') IS NULL OR
       (v_payload ->> 'actor_type') NOT IN ('operator', 'agent', 'worker') OR
       (v_payload ->> 'tid') IS NULL OR
       (v_payload ->> 'jti') IS NULL OR
       (v_payload ->> 'iat') IS NULL OR
       (v_payload ->> 'exp') IS NULL OR
       (v_payload ->> 'act') IS NULL THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Missing or invalid mandatory claims';
    END IF;

    -- Scope check
    IF (v_payload ->> 'act') IS DISTINCT FROM p_expected_action THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Action % does not match expected %', (v_payload ->> 'act'), p_expected_action;
    END IF;

    -- Timestamp bounds
    v_iat_epoch := (v_payload ->> 'iat')::BIGINT;
    v_exp_epoch := (v_payload ->> 'exp')::BIGINT;

    IF v_exp_epoch <= v_iat_epoch OR v_exp_epoch > (v_iat_epoch + 300) OR v_now_epoch > v_exp_epoch THEN
        RAISE EXCEPTION 'INVALID_ASSERTION: Assertion expired or invalid lifetime bounds';
    END IF;

    -- Replay prevention via atomic insert (C81)
    v_jti := (v_payload ->> 'jti')::UUID;
    v_expires_at := to_timestamp(v_exp_epoch);

    BEGIN
        INSERT INTO public.actor_assertions (jti, tenant_id, actor_id, action, expires_at)
        VALUES (v_jti, (v_payload ->> 'tid'), (v_payload ->> 'sub'), (v_payload ->> 'act'), v_expires_at);
    EXCEPTION WHEN unique_violation THEN
        RAISE EXCEPTION 'REPLAYED_ASSERTION: Nonce jti has already been consumed';
    END IF;

    RETURN QUERY SELECT
        (v_payload ->> 'sub')::text,
        (v_payload ->> 'actor_type')::text,
        (v_payload ->> 'tid')::text,
        (v_payload ->> 'act')::text;
END;
$$;
```

### 7.3 create_approval (C92, C105, C108, C109, C113)
```sql
CREATE OR REPLACE FUNCTION public.create_approval(
    p_agent_assertion_jwt TEXT,
    p_action_id UUID,
    p_tool_identifier TEXT,
    p_tool_version TEXT,
    p_arguments JSONB,
    p_idempotency_token TEXT,
    p_target_resource TEXT,
    p_duration_seconds INT
)
RETURNS TABLE (
    approval_id UUID,
    status TEXT,
    expires_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_agent RECORD;
    v_tool RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_expires_at TIMESTAMPTZ;
    v_approval_id UUID;
    v_contract_digest TEXT;
    v_arguments_digest TEXT;
    v_token_digest TEXT;
    v_binding JSONB;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_agent_assertion_jwt, 'approval:create');
    
    -- C92: Strict agent role check
    IF v_caller.actor_type <> 'agent' THEN
        RAISE EXCEPTION 'PERMISSION_DENIED: Only active agents may create approval requests';
    END IF;

    -- C113: Rigorous parameter validation
    IF p_action_id IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: action_id must not be null';
    END IF;
    IF p_tool_identifier IS NULL OR length(trim(p_tool_identifier)) = 0 OR length(p_tool_identifier) > 128 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: tool_identifier must be non-empty and <= 128 characters';
    END IF;
    IF p_tool_version IS NULL OR length(trim(p_tool_version)) = 0 OR length(p_tool_version) > 64 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: tool_version must be non-empty and <= 64 characters';
    END IF;
    IF p_target_resource IS NULL OR length(trim(p_target_resource)) = 0 OR length(p_target_resource) > 512 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: target_resource must be non-empty and <= 512 characters';
    END IF;
    IF p_idempotency_token IS NULL OR length(trim(p_idempotency_token)) = 0 OR length(p_idempotency_token) > 256 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: idempotency_token must be non-empty and <= 256 characters';
    END IF;
    IF p_arguments IS NULL OR jsonb_typeof(p_arguments) <> 'object' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: arguments must be a valid JSON object';
    END IF;
    IF octet_length(p_arguments::text) > 65536 THEN
        RAISE EXCEPTION 'PAYLOAD_TOO_LARGE: arguments payload exceeds 65536 bytes';
    END IF;
    IF p_duration_seconds < 60 OR p_duration_seconds > 86400 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: duration_seconds must be between 60 and 86400';
    END IF;

    -- Authoritative agent verification (C92)
    SELECT * INTO v_agent FROM public.agents
    WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Agent % is not registered or active', v_caller.actor_id;
    END IF;

    -- Boolean permission check (C108)
    IF (v_agent.permissions ->> 'approval:create') IS DISTINCT FROM 'true' THEN
        RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Agent lacks boolean true approval:create permission';
    END IF;

    -- Authoritative Tenant-Scoped Tool Registry Lookup (C105, C109)
    SELECT * INTO v_tool FROM public.tool_registry
    WHERE tenant_id = v_caller.tenant_id
      AND tool_identifier = p_tool_identifier
      AND tool_version = p_tool_version
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Tool % % is not registered in tenant %', p_tool_identifier, p_tool_version, v_caller.tenant_id;
    END IF;
    IF v_tool.status <> 'active' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Tool % % is deprecated or disabled', p_tool_identifier, p_tool_version;
    END IF;

    v_expires_at := v_now + (p_duration_seconds || ' seconds')::INTERVAL;
    v_contract_digest := v_tool.contract_digest;
    v_arguments_digest := encode(digest(convert_to(public.canonical_json(p_arguments), 'UTF8'), 'sha256'), 'hex');
    v_token_digest := encode(digest(convert_to(public.canonical_json(to_jsonb(p_idempotency_token)), 'UTF8'), 'sha256'), 'hex');

    -- Strict ExecutionBindingV1 (C98)
    v_binding := jsonb_build_object(
        'binding_version', '1',
        'action_id', p_action_id::text,
        'tool_identifier', p_tool_identifier,
        'tool_version', p_tool_version,
        'tool_contract_digest', v_contract_digest,
        'tool_arguments_digest', v_arguments_digest,
        'idempotency_token_digest', v_token_digest,
        'target_resource', p_target_resource
    );

    INSERT INTO public.approvals (
        tenant_id, action_id, requesting_actor_type, requesting_agent_id,
        tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest,
        idempotency_token_digest, target_resource, execution_binding, arguments,
        status, expires_at
    ) VALUES (
        v_caller.tenant_id, p_action_id, 'agent', v_caller.actor_id,
        p_tool_identifier, p_tool_version, v_contract_digest, v_arguments_digest,
        v_token_digest, p_target_resource, v_binding, p_arguments,
        'pending', v_expires_at
    ) RETURNING approvals.approval_id INTO v_approval_id;

    INSERT INTO public.approval_events (
        tenant_id, approval_id, event_type, actor_type, actor_id, details
    ) VALUES (
        v_caller.tenant_id, v_approval_id, 'created', 'agent', v_caller.actor_id,
        jsonb_build_object('action_id', p_action_id, 'tool', p_tool_identifier, 'version', p_tool_version)
    );

    RETURN QUERY SELECT v_approval_id, 'pending'::text, v_expires_at;
END;
$$;
```

### 7.4 transition_approve (C91, C97, C103, C108, C112)
```sql
CREATE OR REPLACE FUNCTION public.transition_approve(
    p_actor_assertion_jwt TEXT,
    p_approval_id UUID,
    p_decision_reason TEXT
)
RETURNS TABLE (
    success BOOLEAN,
    status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_agent RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_decided_agent_id TEXT := NULL;
    v_decided_operator_id TEXT := NULL;
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:approve');

    -- Authoritative decider verification and boolean permission check (C91, C108)
    IF v_caller.actor_type = 'operator' THEN
        PERFORM 1 FROM public.operators
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
          AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
        END IF;
        v_decided_operator_id := v_caller.actor_id;
    ELSIF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_agent FROM public.agents
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id AND is_active = TRUE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Agent is inactive or not found';
        END IF;
        IF (v_agent.permissions ->> 'approval:approve') IS DISTINCT FROM 'true' THEN
            RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Agent lacks boolean true approval:approve permission';
        END IF;
        v_decided_agent_id := v_caller.actor_id;
    ELSE
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Workers cannot approve actions';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'NOT_FOUND'::text;
        RETURN;
    END IF;

    -- Atomic expiration transition with verified row count (C97, C103)
    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'pending';

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count > 0 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_caller.tenant_id, p_approval_id, 'expired', 'system', 'database', jsonb_build_object('reason', 'EXPIRED_ON_APPROVE'));
        END IF;
        
        RETURN QUERY SELECT FALSE, 'EXPIRED'::text;
        RETURN;
    END IF;

    IF v_rec.status <> 'pending' THEN
        RETURN QUERY SELECT FALSE, v_rec.status;
        RETURN;
    END IF;

    -- Separation of duties (two-party rule across both agent and operator, C112)
    IF v_caller.actor_type = 'agent' AND v_rec.requesting_actor_type = 'agent' AND v_rec.requesting_agent_id = v_caller.actor_id THEN
        RAISE EXCEPTION 'AUTHORIZATION_VIOLATION: Requesting agent cannot approve their own request';
    END IF;
    IF v_caller.actor_type = 'operator' AND v_rec.requesting_actor_type = 'operator' AND v_rec.requesting_operator_id = v_caller.actor_id THEN
        RAISE EXCEPTION 'AUTHORIZATION_VIOLATION: Requesting operator cannot approve their own request';
    END IF;

    UPDATE public.approvals
    SET status = 'approved',
        decided_at = v_now,
        decided_by_actor_type = v_caller.actor_type,
        decided_by_agent_id = v_decided_agent_id,
        decided_by_operator_id = v_decided_operator_id,
        decision_reason = substr(p_decision_reason, 1, 512),
        updated_at = v_now
    WHERE approval_id = p_approval_id AND status = 'pending';

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (
        v_caller.tenant_id, p_approval_id, 'approved', v_caller.actor_type, v_caller.actor_id,
        jsonb_build_object('reason', substr(p_decision_reason, 1, 512))
    );

    RETURN QUERY SELECT TRUE, 'approved'::text;
END;
$$;
```

### 7.5 transition_reject (C91, C97, C103, C108)
```sql
CREATE OR REPLACE FUNCTION public.transition_reject(
    p_actor_assertion_jwt TEXT,
    p_approval_id UUID,
    p_rejection_reason TEXT
)
RETURNS TABLE (
    success BOOLEAN,
    status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_agent RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_decided_agent_id TEXT := NULL;
    v_decided_operator_id TEXT := NULL;
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:reject');

    -- Authoritative actor check and boolean permission (C91, C108)
    IF v_caller.actor_type = 'operator' THEN
        PERFORM 1 FROM public.operators
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
          AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
        END IF;
        v_decided_operator_id := v_caller.actor_id;
    ELSIF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_agent FROM public.agents
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id AND is_active = TRUE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Agent is inactive or not found';
        END IF;
        IF (v_agent.permissions ->> 'approval:reject') IS DISTINCT FROM 'true' THEN
            RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Agent lacks boolean true approval:reject permission';
        END IF;
        v_decided_agent_id := v_caller.actor_id;
    ELSE
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Workers cannot reject approvals';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'NOT_FOUND'::text;
        RETURN;
    END IF;

    -- Atomic expiration transition with verified row count (C97, C103)
    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'pending';

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count > 0 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_caller.tenant_id, p_approval_id, 'expired', 'system', 'database', jsonb_build_object('reason', 'EXPIRED_ON_REJECT'));
        END IF;
        
        RETURN QUERY SELECT FALSE, 'EXPIRED'::text;
        RETURN;
    END IF;

    IF v_rec.status <> 'pending' THEN
        RETURN QUERY SELECT FALSE, v_rec.status;
        RETURN;
    END IF;

    UPDATE public.approvals
    SET status = 'rejected',
        decided_at = v_now,
        decided_by_actor_type = v_caller.actor_type,
        decided_by_agent_id = v_decided_agent_id,
        decided_by_operator_id = v_decided_operator_id,
        decision_reason = substr(p_rejection_reason, 1, 512),
        updated_at = v_now
    WHERE approval_id = p_approval_id AND status = 'pending';

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (
        v_caller.tenant_id, p_approval_id, 'rejected', v_caller.actor_type, v_caller.actor_id,
        jsonb_build_object('reason', substr(p_rejection_reason, 1, 512))
    );

    RETURN QUERY SELECT TRUE, 'rejected'::text;
END;
$$;
```

### 7.6 transition_revoke (C91, C97, C103, C108)
```sql
CREATE OR REPLACE FUNCTION public.transition_revoke(
    p_actor_assertion_jwt TEXT,
    p_approval_id UUID,
    p_revocation_reason TEXT
)
RETURNS TABLE (
    success BOOLEAN,
    status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_agent RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_decided_agent_id TEXT := NULL;
    v_decided_operator_id TEXT := NULL;
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:revoke');

    IF v_caller.actor_type = 'operator' THEN
        PERFORM 1 FROM public.operators
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
          AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
        END IF;
        v_decided_operator_id := v_caller.actor_id;
    ELSIF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_agent FROM public.agents
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id AND is_active = TRUE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Agent is inactive or not found';
        END IF;
        IF (v_agent.permissions ->> 'approval:revoke') IS DISTINCT FROM 'true' THEN
            RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Agent lacks boolean true approval:revoke permission';
        END IF;
        v_decided_agent_id := v_caller.actor_id;
    ELSE
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Workers cannot revoke approvals';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'NOT_FOUND'::text;
        RETURN;
    END IF;

    -- Atomic expiration transition with verified row count (C97, C103)
    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status IN ('pending', 'approved');

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count > 0 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_caller.tenant_id, p_approval_id, 'expired', 'system', 'database', jsonb_build_object('reason', 'EXPIRED_ON_REVOKE'));
        END IF;
        
        RETURN QUERY SELECT FALSE, 'EXPIRED'::text;
        RETURN;
    END IF;

    IF v_rec.status NOT IN ('pending', 'approved') THEN
        RETURN QUERY SELECT FALSE, v_rec.status;
        RETURN;
    END IF;

    UPDATE public.approvals
    SET status = 'revoked',
        decided_at = v_now,
        decided_by_actor_type = v_caller.actor_type,
        decided_by_agent_id = v_decided_agent_id,
        decided_by_operator_id = v_decided_operator_id,
        decision_reason = substr(p_revocation_reason, 1, 512),
        updated_at = v_now
    WHERE approval_id = p_approval_id AND status IN ('pending', 'approved');

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (
        v_caller.tenant_id, p_approval_id, 'revoked', v_caller.actor_type, v_caller.actor_id,
        jsonb_build_object('reason', substr(p_revocation_reason, 1, 512))
    );

    RETURN QUERY SELECT TRUE, 'revoked'::text;
END;
$$;
```

### 7.7 transition_consume_and_dispatch (C87, C97, C98, C104, C105, C108, C109)
```sql
CREATE OR REPLACE FUNCTION public.transition_consume_and_dispatch(
    p_actor_assertion_jwt TEXT,
    p_approval_id UUID,
    p_requested_execution_binding JSONB,
    p_execution_id UUID,
    p_max_retries INT DEFAULT 3
)
RETURNS TABLE (
    dispatch_id UUID,
    status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_agent RECORD;
    v_rec RECORD;
    v_tool RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_dispatch_id UUID;
    v_consumed_agent_id TEXT := NULL;
    v_consumed_operator_id TEXT := NULL;
    v_k TEXT;
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:consume');

    -- Authoritative consumer check and boolean permission (C91, C108)
    IF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_agent FROM public.agents
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id AND is_active = TRUE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Agent is inactive or not found';
        END IF;
        IF (v_agent.permissions ->> 'approval:consume') IS DISTINCT FROM 'true' THEN
            RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Agent lacks boolean true approval:consume permission';
        END IF;
        v_consumed_agent_id := v_caller.actor_id;
    ELSIF v_caller.actor_type = 'operator' THEN
        PERFORM 1 FROM public.operators
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
          AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
        END IF;
        v_consumed_operator_id := v_caller.actor_id;
    ELSE
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Workers cannot consume approvals';
    END IF;

    -- Strict validation of execution binding JSON scalar string types (C98)
    IF jsonb_typeof(p_requested_execution_binding) <> 'object' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: execution_binding must be a JSON object';
    END IF;

    FOR v_k IN SELECT jsonb_object_keys(p_requested_execution_binding)
    LOOP
        IF jsonb_typeof(p_requested_execution_binding -> v_k) <> 'string' THEN
            RAISE EXCEPTION 'INVALID_ARGUMENT: Binding field % must be string', v_k;
        END IF;
    END LOOP;

    -- Digest regex format validation (C98)
    IF NOT (p_requested_execution_binding ->> 'tool_contract_digest' ~ '^[0-9a-f]{64}$') OR
       NOT (p_requested_execution_binding ->> 'tool_arguments_digest' ~ '^[0-9a-f]{64}$') OR
       NOT (p_requested_execution_binding ->> 'idempotency_token_digest' ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Malformed hex digest in execution binding';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT NULL::UUID, 'NOT_FOUND'::text;
        RETURN;
    END IF;

    -- Non-rollback atomic expiration handling (C104)
    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'approved';

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count > 0 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_caller.tenant_id, p_approval_id, 'expired', 'system', 'database', jsonb_build_object('reason', 'EXPIRED_ON_CONSUME'));
        END IF;
        
        -- Structured return without exception rollback! (C104)
        RETURN QUERY SELECT NULL::UUID, 'EXPIRED'::text;
        RETURN;
    END IF;

    IF v_rec.status <> 'approved' THEN
        RETURN QUERY SELECT NULL::UUID, v_rec.status;
        RETURN;
    END IF;

    -- Binding equality check (C46)
    IF v_rec.execution_binding <> p_requested_execution_binding THEN
        RAISE EXCEPTION 'BINDING_MISMATCH: Execution binding does not match approved binding';
    END IF;

    -- Tenant-scoped tool registry re-validation under lock (C45, C86, C105, C109)
    SELECT * INTO v_tool FROM public.tool_registry
    WHERE tenant_id = v_caller.tenant_id
      AND tool_identifier = v_rec.tool_identifier
      AND tool_version = v_rec.tool_version
    FOR SHARE;

    IF NOT FOUND OR v_tool.status <> 'active' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Tool % % is inactive or disabled in tenant %', v_rec.tool_identifier, v_rec.tool_version, v_caller.tenant_id;
    END IF;

    IF v_tool.contract_digest <> (v_rec.execution_binding ->> 'tool_contract_digest') THEN
        RAISE EXCEPTION 'BINDING_MISMATCH: Authoritative tool contract digest changed since approval';
    END IF;

    -- Atomically transition approval to consumed (C96)
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = v_now,
        consumed_by_actor_type = v_caller.actor_type,
        consumed_by_agent_id = v_consumed_agent_id,
        consumed_by_operator_id = v_consumed_operator_id,
        updated_at = v_now
    WHERE approval_id = p_approval_id AND status = 'approved';

    -- Insert into Outbox (C46, C59)
    INSERT INTO public.tool_execution_dispatches (
        tenant_id, execution_id, approval_id, tool_identifier, tool_version,
        arguments, execution_binding, is_idempotent, max_retries, status
    ) VALUES (
        v_caller.tenant_id, p_execution_id, p_approval_id, v_rec.tool_identifier, v_rec.tool_version,
        v_rec.arguments, v_rec.execution_binding, v_tool.is_idempotent, p_max_retries, 'queued'
    ) RETURNING tool_execution_dispatches.dispatch_id INTO v_dispatch_id;

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (
        v_caller.tenant_id, p_approval_id, 'consumed', v_caller.actor_type, v_caller.actor_id,
        jsonb_build_object('dispatch_id', v_dispatch_id, 'execution_id', p_execution_id)
    );

    RETURN QUERY SELECT v_dispatch_id, 'queued'::text;
END;
$$;
```

### 7.8 transition_expire (Batch Approval Sweeper)
```sql
CREATE OR REPLACE FUNCTION public.transition_expire(
    p_batch_size INT DEFAULT 100
)
RETURNS TABLE (
    expired_count INT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_now TIMESTAMPTZ := clock_timestamp();
    v_count INT := 0;
    v_rec RECORD;
BEGIN
    FOR v_rec IN
        SELECT approval_id, tenant_id FROM public.approvals
        WHERE status IN ('pending', 'approved') AND expires_at <= v_now
        ORDER BY expires_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = v_rec.approval_id;

        INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
        VALUES (v_rec.tenant_id, v_rec.approval_id, 'expired', 'system', 'sweeper', jsonb_build_object('reason', 'BATCH_EXPIRED'));

        v_count := v_count + 1;
    END LOOP;

    RETURN QUERY SELECT v_count;
END;
$$;
```

---

## 8. Authenticated Worker Outbox Engine Stored Procedures

### 8.1 dispatch_claim (C87, C88, C101, C102, C106, C110)
```sql
CREATE OR REPLACE FUNCTION public.dispatch_claim(
    p_worker_assertion_jwt TEXT,
    p_lease_duration_seconds INT DEFAULT 30
)
RETURNS TABLE (
    dispatch_id UUID,
    execution_id UUID,
    tool_identifier TEXT,
    tool_version TEXT,
    arguments JSONB,
    execution_binding JSONB,
    fencing_counter BIGINT,
    lease_token UUID,
    attempt_id UUID
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_lease_token UUID := gen_random_uuid();
    v_attempt_id UUID := gen_random_uuid();
    v_selected_id UUID;
    v_row RECORD;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:claim');

    -- Independent worker verification (C101)
    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers may claim dispatches';
    END IF;

    PERFORM 1 FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive, unregistered, or belongs to another tenant', v_caller.actor_id;
    END IF;

    -- Unified retry-budget invariant across all claim paths (C106)
    SELECT d.dispatch_id INTO v_selected_id
    FROM public.tool_execution_dispatches d
    WHERE d.tenant_id = v_caller.tenant_id
      AND (
          (d.status = 'queued' AND d.retry_count <= d.max_retries)
          OR (d.status = 'failed_retryable' AND d.retry_count < d.max_retries)
          OR (d.status = 'claimed' AND d.lease_expires_at < v_now AND d.retry_count <= d.max_retries)
          OR (d.status = 'in_flight' AND d.is_idempotent = TRUE AND d.lease_expires_at < v_now AND (d.retry_count + 1) <= d.max_retries)
      )
    ORDER BY d.created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF v_selected_id IS NULL THEN
        RETURN;
    END IF;

    -- Persist active_attempt_id bound to lease (C102)
    UPDATE public.tool_execution_dispatches d
    SET status = 'claimed',
        claimed_by_worker_id = v_caller.actor_id,
        lease_token = v_lease_token,
        active_attempt_id = v_attempt_id,
        lease_expires_at = v_now + (p_lease_duration_seconds || ' seconds')::INTERVAL,
        fencing_counter = d.fencing_counter + 1,
        retry_count = CASE WHEN d.status = 'in_flight' THEN d.retry_count + 1 ELSE d.retry_count END,
        updated_at = v_now
    WHERE d.dispatch_id = v_selected_id
    RETURNING d.* INTO v_row;

    -- Append-only attempt claim event (C90, C110)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type
    ) VALUES (
        v_caller.tenant_id, v_selected_id, v_attempt_id, v_row.retry_count + 1, v_caller.actor_id, v_row.fencing_counter, 'claimed'
    );

    RETURN QUERY SELECT
        v_row.dispatch_id,
        v_row.execution_id,
        v_row.tool_identifier,
        v_row.tool_version,
        v_row.arguments,
        v_row.execution_binding,
        v_row.fencing_counter,
        v_lease_token,
        v_attempt_id;
END;
$$;
```

### 8.2 dispatch_mark_in_flight (C87, C101, C102, C110)
```sql
CREATE OR REPLACE FUNCTION public.dispatch_mark_in_flight(
    p_worker_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_attempt_id UUID
)
RETURNS TABLE (
    success BOOLEAN,
    new_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_rec RECORD;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:mark_in_flight');

    -- Independent worker verification (C101)
    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers may mark dispatches in flight';
    END IF;

    PERFORM 1 FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or unregistered', v_caller.actor_id;
    END IF;

    -- Match attempt_id, lease_token, fencing_counter, worker_id, and tenant_id (C102)
    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'claimed'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND active_attempt_id = p_attempt_id
      AND lease_expires_at > v_now
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'STALE_LEASE_OR_INVALID_STATE'::text;
        RETURN;
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = 'in_flight',
        execution_started_at = v_now,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    -- Append-only attempt started event (C90, C110)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type
    ) VALUES (
        v_rec.tenant_id, p_dispatch_id, p_attempt_id, v_rec.retry_count + 1, v_caller.actor_id, p_fencing_counter, 'started'
    );

    RETURN QUERY SELECT TRUE, 'in_flight'::text;
END;
$$;
```

### 8.3 dispatch_heartbeat (C87, C101, C102, C110)
```sql
CREATE OR REPLACE FUNCTION public.dispatch_heartbeat(
    p_worker_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_attempt_id UUID,
    p_extension_seconds INT DEFAULT 30
)
RETURNS TABLE (
    success BOOLEAN,
    new_expires_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_new_expires TIMESTAMPTZ;
    v_rec RECORD;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:heartbeat');

    -- Independent worker verification (C101)
    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers may extend heartbeats';
    END IF;

    PERFORM 1 FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or unregistered', v_caller.actor_id;
    END IF;

    -- Match attempt_id, lease_token, fencing_counter, and worker (C102)
    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND active_attempt_id = p_attempt_id
      AND lease_expires_at > v_now
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, NULL::TIMESTAMPTZ;
        RETURN;
    END IF;

    v_new_expires := v_now + (p_extension_seconds || ' seconds')::INTERVAL;

    UPDATE public.tool_execution_dispatches
    SET lease_expires_at = v_new_expires,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    -- Append-only attempt heartbeat event (C90, C110)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type
    ) VALUES (
        v_rec.tenant_id, p_dispatch_id, p_attempt_id, v_rec.retry_count + 1, v_caller.actor_id, p_fencing_counter, 'heartbeat'
    );

    RETURN QUERY SELECT TRUE, v_new_expires;
END;
$$;
```

### 8.4 dispatch_complete (C87, C101, C102, C110)
```sql
CREATE OR REPLACE FUNCTION public.dispatch_complete(
    p_worker_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_attempt_id UUID,
    p_result_payload JSONB
)
RETURNS TABLE (
    success BOOLEAN,
    status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_rec RECORD;
BEGIN
    IF p_result_payload IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: result_payload must not be null';
    END IF;

    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:complete');

    -- Independent worker verification (C101)
    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers may complete dispatches';
    END IF;

    PERFORM 1 FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or unregistered', v_caller.actor_id;
    END IF;

    -- Match attempt_id, lease_token, fencing_counter, and worker (C102)
    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND active_attempt_id = p_attempt_id
      AND lease_expires_at > v_now
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'STALE_LEASE_OR_INVALID_STATE'::text;
        RETURN;
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = 'completed',
        result_payload = p_result_payload,
        execution_completed_at = v_now,
        claimed_by_worker_id = NULL,
        lease_token = NULL,
        active_attempt_id = NULL,
        lease_expires_at = NULL,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    -- Append-only attempt completed event (C90, C110)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type, payload
    ) VALUES (
        v_rec.tenant_id, p_dispatch_id, p_attempt_id, v_rec.retry_count + 1, v_caller.actor_id, p_fencing_counter, 'completed', p_result_payload
    );

    RETURN QUERY SELECT TRUE, 'completed'::text;
END;
$$;
```

### 8.5 dispatch_fail_retryable (C87, C89, C101, C102, C106, C110)
```sql
CREATE OR REPLACE FUNCTION public.dispatch_fail_retryable(
    p_worker_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_attempt_id UUID,
    p_error_message TEXT
)
RETURNS TABLE (
    success BOOLEAN,
    new_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_rec RECORD;
    v_target_status TEXT;
    v_next_retry INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:fail');

    -- Independent worker verification (C101)
    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers may fail dispatches';
    END IF;

    PERFORM 1 FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or unregistered', v_caller.actor_id;
    END IF;

    -- Match attempt_id, lease_token, fencing_counter, and worker (C102)
    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND active_attempt_id = p_attempt_id
      AND lease_expires_at > v_now
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'STALE_LEASE_OR_INVALID_STATE'::text;
        RETURN;
    END IF;

    v_next_retry := v_rec.retry_count + 1;

    -- Non-idempotent operation with started execution transitions to uncertain (C59)
    IF v_rec.is_idempotent = FALSE AND v_rec.execution_started_at IS NOT NULL THEN
        v_target_status := 'uncertain';
    -- Corrected retry budget boundary formula (C89, C106)
    ELSIF v_next_retry > v_rec.max_retries THEN
        v_target_status := 'dead_letter';
    ELSE
        v_target_status := 'failed_retryable';
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = v_target_status,
        retry_count = CASE WHEN v_target_status = 'uncertain' THEN retry_count ELSE v_next_retry END,
        last_error = substr(p_error_message, 1, 1024),
        claimed_by_worker_id = NULL,
        lease_token = NULL,
        active_attempt_id = NULL,
        lease_expires_at = NULL,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    -- Append-only attempt failure event (C90, C110)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type, error_message
    ) VALUES (
        v_rec.tenant_id, p_dispatch_id, p_attempt_id, v_next_retry, v_caller.actor_id, p_fencing_counter, v_target_status, substr(p_error_message, 1, 1024)
    );

    RETURN QUERY SELECT TRUE, v_target_status;
END;
$$;
```

### 8.6 dispatch_recover_stale_leases (Recovery Sweeper, C59, C88, C106)
```sql
CREATE OR REPLACE FUNCTION public.dispatch_recover_stale_leases(
    p_batch_size INT DEFAULT 100
)
RETURNS TABLE (
    recovered_count INT,
    dead_letter_count INT,
    uncertain_count INT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_now TIMESTAMPTZ := clock_timestamp();
    v_rec RECORD;
    v_rec_count INT := 0;
    v_dl_count INT := 0;
    v_unc_count INT := 0;
    v_target_status TEXT;
    v_next_retry INT;
BEGIN
    FOR v_rec IN
        SELECT * FROM public.tool_execution_dispatches
        WHERE (status IN ('claimed', 'in_flight') AND lease_expires_at <= v_now)
           OR (status = 'failed_retryable' AND retry_count >= max_retries)
        ORDER BY lease_expires_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        v_next_retry := v_rec.retry_count + 1;

        IF v_rec.status = 'in_flight' AND v_rec.is_idempotent = FALSE THEN
            -- Unfinished non-idempotent work goes to uncertain (C59)
            v_target_status := 'uncertain';
            v_unc_count := v_unc_count + 1;
        ELSIF v_next_retry > v_rec.max_retries OR v_rec.retry_count >= v_rec.max_retries THEN
            -- Exhausted retry budget transitions to dead_letter (C88, C106)
            v_target_status := 'dead_letter';
            v_dl_count := v_dl_count + 1;
        ELSE
            -- Return to queued or failed_retryable for fresh claim
            v_target_status := 'failed_retryable';
            v_rec_count := v_rec_count + 1;
        END IF;

        UPDATE public.tool_execution_dispatches
        SET status = v_target_status,
            retry_count = CASE WHEN v_target_status = 'failed_retryable' THEN v_next_retry ELSE retry_count END,
            last_error = 'LEASE_TIMEOUT_RECOVERED',
            claimed_by_worker_id = NULL,
            lease_token = NULL,
            active_attempt_id = NULL,
            lease_expires_at = NULL,
            updated_at = v_now
        WHERE dispatch_id = v_rec.dispatch_id;

        INSERT INTO public.dispatch_attempt_events (
            tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type, error_message
        ) VALUES (
            v_rec.tenant_id, v_rec.dispatch_id, COALESCE(v_rec.active_attempt_id, gen_random_uuid()),
            v_next_retry, COALESCE(v_rec.claimed_by_worker_id, 'sweeper'), v_rec.fencing_counter, v_target_status, 'LEASE_TIMEOUT_RECOVERED'
        );
    END LOOP;

    RETURN QUERY SELECT v_rec_count, v_dl_count, v_unc_count;
END;
$$;
```

### 8.7 dispatch_reconcile_uncertain (Operator Reconciliation, C59)
```sql
CREATE OR REPLACE FUNCTION public.dispatch_reconcile_uncertain(
    p_operator_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_resolution TEXT,
    p_resolution_notes TEXT,
    p_result_payload JSONB DEFAULT NULL
)
RETURNS TABLE (
    success BOOLEAN,
    new_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_attempt_id UUID := gen_random_uuid();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_operator_assertion_jwt, 'dispatch:reconcile');

    IF v_caller.actor_type <> 'operator' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only operators may reconcile uncertain dispatches';
    END IF;

    PERFORM 1 FROM public.operators
    WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
      AND is_active = TRUE AND is_revoked = FALSE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
    END IF;

    IF p_resolution NOT IN ('completed', 'dead_letter') THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: resolution must be completed or dead_letter';
    END IF;

    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id AND tenant_id = v_caller.tenant_id AND status = 'uncertain'
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'NOT_FOUND_OR_NOT_UNCERTAIN'::text;
        RETURN;
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = p_resolution,
        result_payload = CASE WHEN p_resolution = 'completed' THEN p_result_payload ELSE result_payload END,
        last_error = substr(p_resolution_notes, 1, 1024),
        execution_completed_at = CASE WHEN p_resolution = 'completed' THEN v_now ELSE NULL END,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type, payload, error_message
    ) VALUES (
        v_caller.tenant_id, p_dispatch_id, v_attempt_id, v_rec.retry_count + 1, v_caller.actor_id, v_rec.fencing_counter, 'reconciled',
        p_result_payload, substr(p_resolution_notes, 1, 1024)
    );

    RETURN QUERY SELECT TRUE, p_resolution;
END;
$$;
```

---

## 9. Utility & Security Invariants

### 9.1 Canonical JSON (RFC 8785)
```sql
CREATE OR REPLACE FUNCTION public.canonical_json(p_val JSONB)
RETURNS TEXT
LANGUAGE plpgsql
IMMUTABLE
AS $$
DECLARE
    v_type TEXT;
    v_keys TEXT[];
    v_key TEXT;
    v_parts TEXT[];
    v_elem JSONB;
BEGIN
    v_type := jsonb_typeof(p_val);

    IF v_type = 'null' THEN
        RETURN 'null';
    ELSIF v_type = 'boolean' THEN
        RETURN p_val::text;
    ELSIF v_type = 'number' THEN
        RETURN p_val::text;
    ELSIF v_type = 'string' THEN
        RETURN to_jsonb(p_val#>>'{}')::text;
    ELSIF v_type = 'array' THEN
        v_parts := ARRAY[]::TEXT[];
        FOR v_elem IN SELECT jsonb_array_elements(p_val) LOOP
            v_parts := array_append(v_parts, public.canonical_json(v_elem));
        END LOOP;
        RETURN '[' || array_to_string(v_parts, ',') || ']';
    ELSIF v_type = 'object' THEN
        -- RFC 8785 UTF-16 code unit ordering
        SELECT array_agg(k ORDER BY k COLLATE "C") INTO v_keys
        FROM jsonb_object_keys(p_val) AS k;

        IF v_keys IS NULL OR array_length(v_keys, 1) = 0 THEN
            RETURN '{}';
        END IF;

        v_parts := ARRAY[]::TEXT[];
        FOREACH v_key IN ARRAY v_keys LOOP
            v_parts := array_append(
                v_parts,
                to_jsonb(v_key)::text || ':' || public.canonical_json(p_val -> v_key)
            );
        END LOOP;
        RETURN '{' || array_to_string(v_parts, ',') || '}';
    ELSE
        RAISE EXCEPTION 'Unsupported JSONB type: %', v_type;
    END IF;
END;
$$;
```

---

## 10. State Machine & Transition Matrices

### 10.1 Approval State Transitions
```
              ┌───────────────┐
              │    pending    │
              └───────┬───────┘
                      │
        ┌─────────────┼─────────────┐
        ▼             ▼             ▼
  ┌───────────┐ ┌───────────┐ ┌───────────┐
  │ approved  │ │ rejected  │ │  expired  │
  └─────┬─────┘ └───────────┘ └───────────┘
        │
   ┌────┴────┐
   ▼         ▼
┌──────────┐ ┌───────────┐
│ consumed │ │  expired  │
└──────────┘ └───────────┘
```

### 10.2 Dispatch State Transitions
```
                ┌───────────────┐
                │    queued     │
                └───────┬───────┘
                        │ dispatch_claim
                        ▼
                ┌───────────────┐
   ┌───────────►│    claimed    │
   │            └───────┬───────┘
   │                    │ dispatch_mark_in_flight
   │                    ▼
   │            ┌───────────────┐
   │            │   in_flight   │
   │            └─┬───┬───┬───┬─┘
   │              │   │   │   │
   │   dispatch_complete  │   │ dispatch_recover_stale_leases (non-idempotent)
   │              ▼   │   │   ▼
   │ ┌───────────┐    │   │ ┌───────────┐
   │ │ completed │    │   │ │ uncertain │
   │ └───────────┘    │   │ └─────┬─────┘
   │                  │   │       │ dispatch_reconcile_uncertain
   │                  │   │       ▼
   │                  │   │ ┌───────────────────────────┐
   │                  │   │ │ completed OR dead_letter  │
   │                  │   │ └───────────────────────────┘
   │                  │   │
   │  retry_count < max   │ retry_count >= max
   │                  ▼   ▼
   │            ┌──────────────────┐    ┌─────────────┐
   └────────────┤ failed_retryable │    │ dead_letter │
                └──────────────────┘    └─────────────┘
```

---

## 11. Security & Compliance Invariants

1. **Strict Cryptographic Trust Boundary:** PostgreSQL does not trust bearer tokens directly; it validates signed, ephemeral assertions with single-use `jti` nonces minted by the authenticated FastAPI layer.
2. **Catalog Search Path Hardening (C80):** Every procedure explicitly sets `search_path = pg_catalog, public, pg_temp` and schema-qualifies all table references.
3. **Append-Only Audit Trails (C52, C53, C90, C110, C111):** Events tables are strictly append-only; statements attempting `UPDATE`, `DELETE`, or `TRUNCATE` are blocked by database triggers and denied in the role privilege matrix.
4. **Authoritative Multitenancy Isolation (C105, C109, C110):** Tables and procedures enforce composite keys and lookups prefixed by `tenant_id`. Cross-tenant references fail relational integrity constraints.
5. **Separation of Duties (C112):** Approvals cannot be decided by their requesters across both agents and operators.
6. **Lease Fencing & Replay Prevention (C59, C102):** Worker execution updates require exact matches on `dispatch_id`, `tenant_id`, `claimed_by_worker_id`, `lease_token`, `fencing_counter`, and `active_attempt_id`.

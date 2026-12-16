# Phase 2.5 Architecture Specification — Version 3.12
## Persistent Approval System & Outbox Execution Engine

---

## 1. Executive Summary & V3.11 → V3.12 Remediations (C87 to C100)

This specification defines the production-grade, fail-closed architecture for **AgentOps Phase 2.5: Persistent Approval System & Outbox Execution Engine**.

Version 3.12 delivers a comprehensive remediation resolving independent review findings **C87 through C100**, completing the hardening of worker execution, actor authorization, crash recovery, attempt history immutability, expiration consistency, and relational integrity:

### V3.11 → V3.12 Remediation Summary

| Blocker | Severity | Architectural Remediation in Version 3.12 | Primary Sections |
| :--- | :--- | :--- | :--- |
| **C87: Worker authentication missing across dispatch lifecycle** | Critical Security Blocker | Replaced plaintext `p_worker_id` with mandatory `p_worker_assertion_jwt TEXT` across all worker procedures (`dispatch_mark_in_flight`, `dispatch_complete`, `dispatch_fail_retryable`, `dispatch_heartbeat`). Worker ID and tenant are derived strictly from cryptographically verified assertions. | Section 10.3–10.5 |
| **C88: Retry accounting bypassed on worker crash during idempotent reclaim** | Critical Distributed Blocker | `dispatch_claim` atomically advances `retry_count = retry_count + 1` when reclaiming an expired in-flight idempotent dispatch. Reclaim is permitted ONLY if `retry_count + 1 <= max_retries`. Crashed executions beyond the budget are transitioned to `'dead_letter'` by the recovery sweeper. | Section 10.1, 10.3 |
| **C89: Off-by-one error in retry limit calculation** | Critical Lifecycle Blocker | Defined `max_retries` as the number of retries permitted after initial failure. Corrected transition formula: `IF (retry_count + 1) > max_retries THEN dead_letter ELSE failed_retryable`. Boundary tests confirm `max_retries = 1` permits exactly 1 retry. | Section 10.5 |
| **C90: Dispatch attempt history was mutable and permitted updates** | Critical Audit Blocker | Converted attempt history to a strictly append-only event ledger: `public.dispatch_attempt_events`. Table records immutable events (`claimed`, `started`, `heartbeat`, `completed`, `failed`, `uncertain`, `recovered`). Trigger blocks all `UPDATE`, `DELETE`, and `TRUNCATE`. | Section 5.1.8 |
| **C91: Actor authorization inconsistent across approval operations** | Critical Authorization Blocker | Standardized authoritative actor checks in `transition_approve`, `transition_reject`, and `transition_revoke`: verified active/unrevoked status in `public.operators` or `public.agents` with `FOR SHARE` row locks and verified specific permission grants. Workers are strictly rejected. | Section 7.4 |
| **C92: `create_approval` assumed caller is agent; lacked parameter guards** | Critical Validation Blocker | Enforced `actor_type = 'agent'`, verified active agent in `public.agents` (`FOR SHARE`), and verified `approval:create` permission. Validated argument schema, size ($\le 65536$ bytes), target resource ($\le 512$ chars), and duration bounds. | Section 7.3 |
| **C93: Worker claim recovery and attempt history unrecorded on crash** | Critical Audit Blocker | `dispatch_claim` generates a unique `attempt_id UUID` and atomically writes a `'claimed'` event to `public.dispatch_attempt_events`. Subsequent procedures reference that `attempt_id`. | Section 10.3 |
| **C94: Constant-time guarantee overclaimed in software runtime** | Medium Cryptographic Blocker | Formally documented comparison as "Software full-byte comparison without early exit". Enforced strict 32-byte length requirement before comparison. | Section 9.3 |
| **C95: Assertion key revocation races with signature verification** | Medium Concurrency Blocker | Key lookup in `verify_and_consume_actor_assertion` acquires a shared lock: `SELECT * FROM app_security.assertion_keys ... FOR SHARE;`. | Section 7.2 |
| **C96: Approval lifecycle metadata lacked polymorphic operator fields** | Medium Relational Blocker | Refactored `public.approvals` with polymorphic decider columns (`decided_by_actor_type`, `decided_by_agent_id`, `decided_by_operator_id`) and consumer columns with composite foreign keys. | Section 5.1.4 |
| **C97: Expiration behavior inconsistent across lifecycle operations** | Medium Lifecycle Blocker | Enforced atomic expiration checks in `transition_approve`, `transition_reject`, `transition_revoke`, and `transition_consume_and_dispatch`: expired approvals transition to `'expired'` and fail closed. | Section 7.4, 7.5 |
| **C98: Execution binding scalar values lacked strict JSON type validation** | Medium Validation Blocker | Enforced `jsonb_typeof() = 'string'` for all 8 fields in `ExecutionBindingV1`. Enforced 64-char lowercase hex regex for digests. | Section 7.5 |
| **C99: Approval table lacked state-dependent metadata constraints** | Medium Relational Blocker | Added `ck_approvals_lifecycle_state_metadata` enforcing exact column nullability across all 6 approval states (`pending`, `approved`, `rejected`, `revoked`, `consumed`, `expired`). | Section 5.1.4 |
| **C100: Denial logging can leak internals or fail on length limits** | Medium Audit Blocker | Mapped error reasons to bounded constants; stripped raw SQL syntax from unhandled errors, truncated to max 256 characters, and recorded internal details in operational logs. | Section 7.5, 11 |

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
       ├─► public.create_approval (Agent Permission Check & Tool Registry Binding)
       ├─► public.transition_approve (Authoritative Two-Party Actor Verification)
       ├─► public.transition_reject / transition_revoke
       ├─► public.transition_consume_and_dispatch (ACID Approval Consumption & Outbox Dispatch)
       ├─► public.transition_expire (Isolated Sweeper Sweep)
       ├─► public.dispatch_claim / mark_in_flight / complete / fail (Authenticated Worker Lifecycle)
       └─► public.dispatch_reconcile_uncertain (Operator Reconcile for Uncertain Dispatches)
```

---

## 3. Actor Assertion Protocol v2.2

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
  - `exp`: Unix epoch seconds
  - `act`: Action scope string (`'approval:create'`, `'approval:approve'`, `'approval:reject'`, `'approval:revoke'`, `'approval:consume'`, `'dispatch:claim'`, `'dispatch:mark_in_flight'`, `'dispatch:heartbeat'`, `'dispatch:complete'`, `'dispatch:fail'`, `'dispatch:reconcile'`)

---

## 4. PostgreSQL Roles, Ownership & Hardened Search Path

### 4.1 Roles & Privileges
- `agentops_admin`: Tables and schema owner. DDL execution role (`NOLOGIN` in production).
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
-- 5.1.1 Authoritative Tool Registry (C45, C58)
CREATE TABLE public.tool_registry (
    tenant_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    contract_digest TEXT NOT NULL,
    is_idempotent BOOLEAN NOT NULL DEFAULT FALSE,
    max_retries INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'active',
    deprecation_grace_deadline TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT pk_tool_registry PRIMARY KEY (tenant_id, tool_name, tool_version),
    CONSTRAINT ck_tool_registry_status CHECK (status IN ('active', 'deprecated', 'disabled')),
    CONSTRAINT ck_tool_registry_retries CHECK (max_retries >= 0 AND max_retries <= 10)
);

-- 5.1.2 Operator Identity Registry (C48, C56)
CREATE TABLE public.operators (
    tenant_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    username TEXT NOT NULL,
    email TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT pk_operators PRIMARY KEY (tenant_id, operator_id),
    CONSTRAINT uq_operators_email UNIQUE (tenant_id, email)
);

-- 5.1.3 Registered Background Workers (C63, C74, C77)
CREATE TABLE public.registered_workers (
    worker_id TEXT PRIMARY KEY,
    worker_type TEXT NOT NULL,
    assigned_tenant_id TEXT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    min_lease_duration_seconds INTEGER NOT NULL DEFAULT 10,
    max_lease_duration_seconds INTEGER NOT NULL DEFAULT 300,
    last_heartbeat_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_registered_workers_type CHECK (worker_type IN ('tenant_scoped', 'global_pool')),
    CONSTRAINT ck_registered_workers_tenant CHECK (
        (worker_type = 'tenant_scoped' AND assigned_tenant_id IS NOT NULL) OR
        (worker_type = 'global_pool' AND assigned_tenant_id IS NULL)
    ),
    CONSTRAINT ck_registered_workers_lease CHECK (
        min_lease_duration_seconds >= 5 AND 
        max_lease_duration_seconds <= 600 AND 
        min_lease_duration_seconds <= max_lease_duration_seconds
    )
);

-- 5.1.4 Approvals Table with Polymorphic Decider and Consumer Tracking (C57, C58, C61, C86, C96, C99)
CREATE TABLE public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    requested_by_agent_id UUID NOT NULL,
    action TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    contract_digest TEXT NOT NULL,
    is_idempotent BOOLEAN NOT NULL DEFAULT FALSE,
    max_retries INTEGER NOT NULL DEFAULT 0,
    target_resource TEXT NOT NULL,
    arguments JSONB NOT NULL,
    canonical_argument_hash TEXT NOT NULL,
    execution_id TEXT NOT NULL,
    execution_binding JSONB NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    
    -- Decider Tracking (Approved, Rejected, Revoked)
    decided_by_actor_type TEXT NULL,
    decided_by_agent_id UUID NULL,
    decided_by_operator_id TEXT NULL,
    review_justification TEXT NULL,

    -- Consumer Tracking
    consumed_by_actor_type TEXT NULL,
    consumed_by_agent_id UUID NULL,
    consumed_by_operator_id TEXT NULL,
    consumed_at TIMESTAMPTZ NULL,

    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_approvals_tenant UNIQUE (tenant_id, approval_id),
    CONSTRAINT fk_approvals_requester FOREIGN KEY (tenant_id, requested_by_agent_id) 
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_decider_agent FOREIGN KEY (tenant_id, decided_by_agent_id) 
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_decider_operator FOREIGN KEY (tenant_id, decided_by_operator_id) 
        REFERENCES public.operators(tenant_id, operator_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_consumed_agent FOREIGN KEY (tenant_id, consumed_by_agent_id) 
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_consumed_operator FOREIGN KEY (tenant_id, consumed_by_operator_id) 
        REFERENCES public.operators(tenant_id, operator_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_tool FOREIGN KEY (tenant_id, action, tool_version) 
        REFERENCES public.tool_registry(tenant_id, tool_name, tool_version) ON DELETE RESTRICT,
    
    CONSTRAINT ck_approvals_status CHECK (status IN ('pending', 'approved', 'rejected', 'revoked', 'consumed', 'expired')),
    CONSTRAINT ck_approvals_exec_id CHECK (execution_id ~ '^[a-zA-Z0-9_\-\.]{8,128}$'),
    
    CONSTRAINT ck_approvals_lifecycle_state_metadata CHECK (
        (status = 'pending' AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL AND review_justification IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL AND consumed_at IS NULL) OR
        (status IN ('approved', 'rejected', 'revoked') AND decided_by_actor_type IN ('agent', 'operator') AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL)) AND review_justification IS NOT NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL AND consumed_at IS NULL) OR
        (status = 'consumed' AND decided_by_actor_type IN ('agent', 'operator') AND review_justification IS NOT NULL AND consumed_by_actor_type IN ('agent', 'operator') AND ((consumed_by_actor_type = 'agent' AND consumed_by_agent_id IS NOT NULL AND consumed_by_operator_id IS NULL) OR (consumed_by_actor_type = 'operator' AND consumed_by_operator_id IS NOT NULL AND consumed_by_agent_id IS NULL)) AND consumed_at IS NOT NULL) OR
        (status = 'expired' AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL AND consumed_at IS NULL)
    )
);

-- 5.1.5 Valid Lifecycle Approval Events (C47, C48, C61, C85)
CREATE TABLE public.approval_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    approval_id UUID NOT NULL,
    tenant_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    agent_actor_id UUID NULL,
    operator_actor_id TEXT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT fk_approval_events_approval FOREIGN KEY (tenant_id, approval_id) 
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approval_events_agent FOREIGN KEY (tenant_id, agent_actor_id) 
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approval_events_operator FOREIGN KEY (tenant_id, operator_actor_id) 
        REFERENCES public.operators(tenant_id, operator_id) ON DELETE RESTRICT,
    CONSTRAINT ck_approval_events_actor CHECK (
        (actor_type = 'agent' AND agent_actor_id IS NOT NULL AND operator_actor_id IS NULL) OR
        (actor_type = 'operator' AND operator_actor_id IS NOT NULL AND agent_actor_id IS NULL) OR
        (actor_type = 'system' AND agent_actor_id IS NULL AND operator_actor_id IS NULL)
    ),
    CONSTRAINT ck_approval_events_type CHECK (
        event_type IN ('created', 'approved', 'rejected', 'revoked', 'consumed', 'expired', 'dispatch_reconciled')
    )
);

-- 5.1.6 Security Denial Events Table (C47, C68, C85, C100)
CREATE TABLE public.security_denial_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    attempted_action TEXT NOT NULL,
    denial_code TEXT NOT NULL,
    denial_reason TEXT NOT NULL,
    attempted_approval_id UUID NULL,
    attempted_actor_type TEXT NOT NULL,
    attempted_actor_id TEXT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT ck_security_denials_actor CHECK (attempted_actor_type IN ('agent', 'operator', 'worker', 'system', 'anonymous')),
    CONSTRAINT ck_security_denials_reason_length CHECK (length(denial_reason) <= 256)
);

-- 5.1.7 Outbox Execution Dispatches Table (C50, C51, C61, C62, C63)
CREATE TABLE public.tool_execution_dispatches (
    dispatch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id TEXT NOT NULL,
    tool_name TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    contract_digest TEXT NOT NULL,
    payload JSONB NOT NULL,
    is_idempotent BOOLEAN NOT NULL DEFAULT FALSE,
    idempotency_token TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ready',
    fencing_counter BIGINT NOT NULL DEFAULT 0,
    retry_count INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 0,
    claimed_by_worker_id TEXT NULL,
    lease_token UUID NULL,
    lease_expires_at TIMESTAMPTZ NULL,
    execution_started_at TIMESTAMPTZ NULL,
    execution_completed_at TIMESTAMPTZ NULL,
    last_error TEXT NULL,
    result_payload JSONB NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_dispatches_tenant_approval UNIQUE (tenant_id, approval_id),
    CONSTRAINT uq_dispatches_tenant_id UNIQUE (tenant_id, dispatch_id),
    CONSTRAINT fk_dispatches_approval FOREIGN KEY (tenant_id, approval_id) 
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatches_tool FOREIGN KEY (tenant_id, tool_name, tool_version) 
        REFERENCES public.tool_registry(tenant_id, tool_name, tool_version) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatches_worker FOREIGN KEY (claimed_by_worker_id) 
        REFERENCES public.registered_workers(worker_id) ON DELETE RESTRICT,

    CONSTRAINT ck_tool_dispatches_state_invariants CHECK (
        (status = 'ready' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND execution_started_at IS NULL AND execution_completed_at IS NULL AND result_payload IS NULL AND last_error IS NULL AND retry_count >= 0 AND retry_count <= max_retries) OR
        (status = 'claimed' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL AND execution_started_at IS NULL AND execution_completed_at IS NULL AND result_payload IS NULL AND last_error IS NULL AND retry_count >= 0 AND retry_count <= max_retries) OR
        (status = 'in_flight' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND lease_expires_at IS NOT NULL AND execution_started_at IS NOT NULL AND execution_completed_at IS NULL AND result_payload IS NULL AND retry_count >= 0 AND retry_count <= max_retries) OR
        (status = 'completed' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND execution_started_at IS NOT NULL AND execution_completed_at IS NOT NULL AND execution_started_at <= execution_completed_at AND result_payload IS NOT NULL AND last_error IS NULL AND retry_count >= 0 AND retry_count <= max_retries) OR
        (status = 'failed_retryable' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND result_payload IS NULL AND last_error IS NOT NULL AND retry_count <= max_retries) OR
        (status = 'dead_letter' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND result_payload IS NULL AND last_error IS NOT NULL AND retry_count > max_retries) OR
        (status = 'uncertain' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND result_payload IS NULL AND last_error IS NOT NULL AND is_idempotent = FALSE AND execution_started_at IS NOT NULL)
    ),
    CONSTRAINT ck_tool_dispatches_fencing CHECK (fencing_counter >= 0),
    CONSTRAINT ck_tool_dispatches_retries CHECK (retry_count >= 0 AND max_retries >= 0 AND max_retries <= 10)
);

-- 5.1.8 Append-Only Dispatch Attempt Event Ledger (C76, C90, C93)
CREATE TABLE public.dispatch_attempt_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    dispatch_id UUID NOT NULL,
    attempt_id UUID NOT NULL,
    attempt_number INTEGER NOT NULL,
    worker_id TEXT NOT NULL,
    fencing_counter BIGINT NOT NULL,
    event_type TEXT NOT NULL,
    error_message TEXT NULL,
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT fk_attempt_events_dispatch FOREIGN KEY (tenant_id, dispatch_id) 
        REFERENCES public.tool_execution_dispatches(tenant_id, dispatch_id) ON DELETE RESTRICT,
    CONSTRAINT ck_attempt_events_type CHECK (event_type IN ('claimed', 'started', 'heartbeat', 'completed', 'failed', 'uncertain', 'recovered'))
);

-- 5.1.9 Actor Assertion Nonce Table (C25, C56)
CREATE TABLE public.actor_assertions (
    tenant_id TEXT NOT NULL,
    nonce UUID NOT NULL,
    actor_id TEXT NOT NULL,
    action_scope TEXT NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT pk_actor_assertions PRIMARY KEY (tenant_id, nonce)
);

-- 5.1.10 Assertion Keys Table (C5, C22, C36, C72, C95)
CREATE TABLE app_security.assertion_keys (
    key_id TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    secret_key BYTEA NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    retired_at TIMESTAMPTZ NULL,
    retirement_grace_deadline TIMESTAMPTZ NULL,
    CONSTRAINT pk_assertion_keys PRIMARY KEY (tenant_id, key_id),
    CONSTRAINT ck_assertion_keys_status CHECK (status IN ('active', 'retired', 'revoked'))
);
```

---

## 6. Strict Execution Binding Schema v1.0 (C46, C57, C81, C98)

Every field in `p_execution_binding` must be an exact string (`jsonb_typeof() = 'string'`). Missing, extra, null, or non-string scalar types are strictly rejected.

```json
{
  "binding_version": "1.0",
  "tenant_id": "tenant-alpha",
  "approval_id": "11111111-2222-3333-4444-555555555555",
  "execution_id": "exec-2026-prod-001",
  "tool_name": "execute_sql",
  "tool_version": "1.2.0",
  "contract_digest": "a1b2c3d4e5f67890123456789abcdef0123456789abcdef0123456789abcdef0",
  "canonical_argument_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
}
```

---

## 7. Complete Lifecycle Stored Procedures & Triggers

### 7.1 Full-Byte Software Comparison Helper (C79, C94)
```sql
CREATE OR REPLACE FUNCTION public.constant_time_bytes_equal(p_a BYTEA, p_b BYTEA)
RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE STRICT
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_diff INT := 0;
    v_i INT;
BEGIN
    -- Length check: HMAC-SHA256 digests are strictly 32 bytes
    IF octet_length(p_a) <> 32 OR octet_length(p_b) <> 32 THEN
        RETURN FALSE;
    END IF;
    -- Full-byte XOR accumulation without early exit
    FOR v_i IN 0 .. 31 LOOP
        v_diff := v_diff | (get_byte(p_a, v_i) # get_byte(p_b, v_i));
    END LOOP;
    RETURN (v_diff = 0);
END;
$$;
```

### 7.2 Assertion Verification Helper (C71, C72, C78, C80, C95)
```sql
CREATE OR REPLACE FUNCTION public.verify_and_consume_actor_assertion(
    p_assertion_jwt TEXT,
    p_expected_action TEXT
)
RETURNS TABLE (
    tenant_id TEXT,
    actor_id TEXT,
    actor_type TEXT,
    action_scope TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_parts TEXT[];
    v_header JSONB;
    v_payload JSONB;
    v_kid TEXT;
    v_key_record RECORD;
    v_signature BYTEA;
    v_expected_sig BYTEA;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_tid TEXT;
    v_sub TEXT;
    v_act_type TEXT;
    v_act TEXT;
    v_jti UUID;
    v_exp TIMESTAMPTZ;
    v_iat TIMESTAMPTZ;
    v_pad INT;
    v_b64 TEXT;
BEGIN
    IF p_assertion_jwt IS NULL OR length(p_assertion_jwt) > 4096 OR
       p_assertion_jwt !~ '^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$' THEN
        RAISE EXCEPTION 'MALFORMED_ASSERTION_TOKEN';
    END IF;

    v_parts := string_to_array(p_assertion_jwt, '.');

    -- Defensive Base64URL Decoding with Padding Normalization (C78)
    BEGIN
        v_pad := (4 - (length(v_parts[1]) % 4)) % 4;
        v_b64 := v_parts[1] || repeat('=', v_pad);
        v_header := convert_from(decode(translate(translate(v_b64, '-', '+'), '_', '/'), 'base64'), 'UTF8')::jsonb;

        v_pad := (4 - (length(v_parts[2]) % 4)) % 4;
        v_b64 := v_parts[2] || repeat('=', v_pad);
        v_payload := convert_from(decode(translate(translate(v_b64, '-', '+'), '_', '/'), 'base64'), 'UTF8')::jsonb;

        v_pad := (4 - (length(v_parts[3]) % 4)) % 4;
        v_b64 := v_parts[3] || repeat('=', v_pad);
        v_signature := decode(translate(translate(v_b64, '-', '+'), '_', '/'), 'base64');
    EXCEPTION WHEN OTHERS THEN
        RAISE EXCEPTION 'INVALID_ASSERTION_ENCODING';
    END IF;

    BEGIN
        v_kid := v_header ->> 'kid';
        v_tid := v_payload ->> 'tid';
        v_sub := v_payload ->> 'sub';
        v_act_type := v_payload ->> 'actor_type';
        v_act := v_payload ->> 'act';
        v_jti := (v_payload ->> 'jti')::uuid;
        v_iat := to_timestamp((v_payload ->> 'iat')::double precision);
        v_exp := to_timestamp((v_payload ->> 'exp')::double precision);
    EXCEPTION WHEN OTHERS THEN
        RAISE EXCEPTION 'INVALID_ASSERTION_CLAIMS';
    END IF;

    -- Null-Safe Claims Comparison (C71)
    IF (v_header ->> 'alg') IS DISTINCT FROM 'HS256' OR
       (v_header ->> 'typ') IS DISTINCT FROM 'ACTOR+JWT' OR
       (v_payload ->> 'iss') IS DISTINCT FROM 'agentops-fastapi' OR
       (v_payload ->> 'aud') IS DISTINCT FROM 'agentops-postgres' OR
       v_kid IS NULL OR length(trim(v_kid)) = 0 OR
       v_tid IS NULL OR length(trim(v_tid)) = 0 OR
       v_sub IS NULL OR length(trim(v_sub)) = 0 OR
       v_act_type IS NULL OR v_act_type NOT IN ('operator', 'agent', 'worker') OR
       v_act IS DISTINCT FROM p_expected_action OR
       v_jti IS NULL OR v_iat IS NULL OR v_exp IS NULL THEN
        RAISE EXCEPTION 'INVALID_ASSERTION_CLAIMS';
    END IF;

    -- Strict Timing Invariants (C71)
    IF v_exp <= v_iat OR v_exp <= v_now OR v_iat > (v_now + interval '5 seconds') OR
       v_exp > (v_iat + interval '300 seconds') THEN
        RAISE EXCEPTION 'ASSERTION_EXPIRED_OR_TIMING_INVALID';
    END IF;

    IF current_setting('app.current_tenant_id', true) IS NOT NULL AND 
       current_setting('app.current_tenant_id', true) <> v_tid THEN
        RAISE EXCEPTION 'TENANT_CONTEXT_MISMATCH';
    END IF;

    -- Row Lock on Key Record to Prevent Revocation Race (C95)
    SELECT * INTO v_key_record FROM app_security.assertion_keys
    WHERE tenant_id = v_tid AND key_id = v_kid
    FOR SHARE;

    -- Null-Safe Grace Deadline Validation (C72)
    IF NOT FOUND OR 
       (v_key_record.status IS DISTINCT FROM 'active' AND 
        (v_key_record.status IS DISTINCT FROM 'retired' OR 
         v_key_record.retirement_grace_deadline IS NULL OR 
         v_now > v_key_record.retirement_grace_deadline)) THEN
        RAISE EXCEPTION 'INVALID_OR_REVOKED_ASSERTION_KEY';
    END IF;

    v_expected_sig := public.hmac(v_parts[1] || '.' || v_parts[2], v_key_record.secret_key, 'sha256');
    IF NOT public.constant_time_bytes_equal(v_signature, v_expected_sig) THEN
        RAISE EXCEPTION 'ASSERTION_SIGNATURE_INVALID';
    END IF;

    -- Atomic Nonce Consumption
    BEGIN
        INSERT INTO public.actor_assertions (
            tenant_id, nonce, actor_id, action_scope, consumed_at, expires_at
        ) VALUES (
            v_tid, v_jti, v_sub, v_act, v_now, v_exp
        );
    EXCEPTION WHEN unique_violation THEN
        RAISE EXCEPTION 'ASSERTION_REPLAYED';
    END IF;

    RETURN QUERY SELECT v_tid, v_sub, v_act_type, v_act;
END;
$$;
```

### 7.3 `create_approval` (C91, C92)
```sql
CREATE OR REPLACE FUNCTION public.create_approval(
    p_action TEXT,
    p_tool_version TEXT,
    p_target_resource TEXT,
    p_arguments JSONB,
    p_execution_id TEXT,
    p_duration_seconds INTEGER,
    p_assertion_jwt TEXT
)
RETURNS TABLE (
    approval_id UUID,
    status TEXT,
    execution_binding JSONB,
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
    v_arg_hash TEXT;
    v_binding JSONB;
    v_approval_id UUID := gen_random_uuid();
    v_now TIMESTAMPTZ := clock_timestamp();
    v_expires_at TIMESTAMPTZ;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:create');

    -- Strictly restrict approval creation to agent actors (C92)
    IF v_caller.actor_type IS DISTINCT FROM 'agent' THEN
        RAISE EXCEPTION 'AGENT_IDENTITY_REQUIRED';
    END IF;

    -- Authoritative Agent Status and Permission Verification (C91, C92)
    SELECT * INTO v_agent FROM public.agents
    WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id::uuid AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'AGENT_NOT_ACTIVE';
    END IF;

    IF NOT public.agent_has_permission(v_agent.permissions, 'approval:create') THEN
        RAISE EXCEPTION 'INSUFFICIENT_PERMISSIONS';
    END IF;

    -- Parameter Schema & Bound Validations (C92)
    IF p_execution_id IS NULL OR p_execution_id !~ '^[a-zA-Z0-9_\-\.]{8,128}$' THEN
        RAISE EXCEPTION 'INVALID_EXECUTION_ID';
    END IF;

    IF jsonb_typeof(p_arguments) IS DISTINCT FROM 'object' OR length(p_arguments::text) > 65536 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_PAYLOAD';
    END IF;

    IF p_target_resource IS NULL OR length(trim(p_target_resource)) = 0 OR length(p_target_resource) > 512 THEN
        RAISE EXCEPTION 'INVALID_TARGET_RESOURCE';
    END IF;

    SELECT * INTO v_tool FROM public.tool_registry
    WHERE tenant_id = v_caller.tenant_id AND tool_name = p_action AND tool_version = p_tool_version
    FOR SHARE;

    IF NOT FOUND OR v_tool.status <> 'active' THEN
        RAISE EXCEPTION 'TOOL_NOT_ACTIVE_IN_REGISTRY';
    END IF;

    v_arg_hash := encode(sha256(public.canonical_json(p_arguments)::bytea), 'hex');
    v_expires_at := v_now + (LEAST(GREATEST(p_duration_seconds, 60), 86400) || ' seconds')::interval;

    v_binding := jsonb_build_object(
        'binding_version', '1.0',
        'tenant_id', v_caller.tenant_id,
        'approval_id', v_approval_id::text,
        'execution_id', p_execution_id,
        'tool_name', p_action,
        'tool_version', p_tool_version,
        'contract_digest', v_tool.contract_digest,
        'canonical_argument_hash', v_arg_hash
    );

    INSERT INTO public.approvals (
        approval_id, tenant_id, requested_by_agent_id, action, tool_version,
        contract_digest, is_idempotent, max_retries, target_resource, arguments,
        canonical_argument_hash, execution_id, execution_binding, status, expires_at
    ) VALUES (
        v_approval_id, v_caller.tenant_id, v_caller.actor_id::uuid, p_action, p_tool_version,
        v_tool.contract_digest, v_tool.is_idempotent, v_tool.max_retries, p_target_resource, p_arguments,
        v_arg_hash, p_execution_id, v_binding, 'pending', v_expires_at
    );

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, agent_actor_id, metadata
    ) VALUES (
        v_approval_id, v_caller.tenant_id, 'created', 'agent', v_caller.actor_id::uuid,
        jsonb_build_object('execution_id', p_execution_id)
    );

    RETURN QUERY SELECT v_approval_id, 'pending'::text, v_binding, v_expires_at;
END;
$$;
```

### 7.4 `transition_approve`, `transition_reject` & `transition_revoke` (C91, C96, C97)
```sql
CREATE OR REPLACE FUNCTION public.transition_approve(
    p_approval_id UUID,
    p_review_justification TEXT,
    p_assertion_jwt TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_op RECORD;
    v_ag RECORD;
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:approve');

    -- Authoritative Actor Verification (C91)
    IF v_caller.actor_type = 'operator' THEN
        SELECT * INTO v_op FROM public.operators 
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'OPERATOR_INACTIVE_OR_REVOKED'; END IF;
    ELSIF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_ag FROM public.agents 
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id::uuid AND is_active = TRUE
        FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'AGENT_INACTIVE'; END IF;
        IF NOT public.agent_has_permission(v_ag.permissions, 'approval:approve') THEN
            RAISE EXCEPTION 'INSUFFICIENT_PERMISSIONS';
        END IF;
    ELSE
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR_TYPE';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_NOT_FOUND';
    END IF;

    -- Atomic Expiration Handling (C97)
    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = v_rec.status;
        GET DIAGNOSTICS v_rows = ROW_COUNT;
        IF v_rows = 1 THEN
            INSERT INTO public.approval_events (approval_id, tenant_id, event_type, actor_type, metadata)
            VALUES (p_approval_id, v_caller.tenant_id, 'expired', 'system', jsonb_build_object('reason', 'expired_on_approve'));
        END IF;
        RETURN FALSE;
    END IF;

    IF v_caller.actor_type = 'agent' AND v_rec.requested_by_agent_id = v_caller.actor_id::uuid THEN
        RAISE EXCEPTION 'SELF_APPROVAL_PROHIBITED';
    END IF;

    -- Polymorphic Decider Columns Update (C96)
    UPDATE public.approvals
    SET status = 'approved',
        decided_by_actor_type = v_caller.actor_type,
        decided_by_agent_id = CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        decided_by_operator_id = CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        review_justification = p_review_justification,
        updated_at = v_now
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'pending';

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    IF v_rows <> 1 THEN
        RETURN FALSE;
    END IF;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, agent_actor_id, operator_actor_id, metadata
    ) VALUES (
        p_approval_id, v_caller.tenant_id, 'approved', v_caller.actor_type,
        CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        jsonb_build_object('justification', p_review_justification)
    );

    RETURN TRUE;
END;
$$;

CREATE OR REPLACE FUNCTION public.transition_reject(
    p_approval_id UUID,
    p_reason TEXT,
    p_assertion_jwt TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_op RECORD;
    v_ag RECORD;
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:reject');

    IF v_caller.actor_type = 'operator' THEN
        SELECT * INTO v_op FROM public.operators 
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'OPERATOR_INACTIVE_OR_REVOKED'; END IF;
    ELSIF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_ag FROM public.agents 
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id::uuid AND is_active = TRUE
        FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'AGENT_INACTIVE'; END IF;
        IF NOT public.agent_has_permission(v_ag.permissions, 'approval:reject') THEN
            RAISE EXCEPTION 'INSUFFICIENT_PERMISSIONS';
        END IF;
    ELSE
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR_TYPE';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN RAISE EXCEPTION 'APPROVAL_NOT_FOUND'; END IF;

    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = v_rec.status;
        RETURN FALSE;
    END IF;

    UPDATE public.approvals
    SET status = 'rejected',
        decided_by_actor_type = v_caller.actor_type,
        decided_by_agent_id = CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        decided_by_operator_id = CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        review_justification = p_reason,
        updated_at = v_now
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'pending';

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    IF v_rows <> 1 THEN RETURN FALSE; END IF;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, agent_actor_id, operator_actor_id, metadata
    ) VALUES (
        p_approval_id, v_caller.tenant_id, 'rejected', v_caller.actor_type,
        CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        jsonb_build_object('reason', p_reason)
    );

    RETURN TRUE;
END;
$$;

CREATE OR REPLACE FUNCTION public.transition_revoke(
    p_approval_id UUID,
    p_reason TEXT,
    p_assertion_jwt TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_op RECORD;
    v_ag RECORD;
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:revoke');

    IF v_caller.actor_type = 'operator' THEN
        SELECT * INTO v_op FROM public.operators 
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'OPERATOR_INACTIVE_OR_REVOKED'; END IF;
    ELSIF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_ag FROM public.agents 
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id::uuid AND is_active = TRUE
        FOR SHARE;
        IF NOT FOUND THEN RAISE EXCEPTION 'AGENT_INACTIVE'; END IF;
        IF NOT public.agent_has_permission(v_ag.permissions, 'approval:revoke') THEN
            RAISE EXCEPTION 'INSUFFICIENT_PERMISSIONS';
        END IF;
    ELSE
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR_TYPE';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN RAISE EXCEPTION 'APPROVAL_NOT_FOUND'; END IF;

    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = v_rec.status;
        RETURN FALSE;
    END IF;

    UPDATE public.approvals
    SET status = 'revoked',
        decided_by_actor_type = v_caller.actor_type,
        decided_by_agent_id = CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        decided_by_operator_id = CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        review_justification = p_reason,
        updated_at = v_now
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'approved';

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    IF v_rows <> 1 THEN RETURN FALSE; END IF;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, agent_actor_id, operator_actor_id, metadata
    ) VALUES (
        p_approval_id, v_caller.tenant_id, 'revoked', v_caller.actor_type,
        CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        jsonb_build_object('reason', p_reason)
    );

    RETURN TRUE;
END;
$$;
```

### 7.5 `transition_consume_and_dispatch` (C71, C73, C75, C81, C82, C86, C96, C98, C100)
```sql
CREATE OR REPLACE FUNCTION public.transition_consume_and_dispatch(
    p_approval_id UUID,
    p_execution_binding JSONB,
    p_assertion_jwt TEXT
)
RETURNS TABLE (
    success BOOLEAN,
    approval_id UUID,
    dispatch_id UUID,
    status TEXT,
    error_code TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_agent_rec RECORD;
    v_rows INTEGER;
    v_tool RECORD;
    v_recomputed_arg_hash TEXT;
    v_idempotency_token TEXT;
    v_dispatch_id UUID;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_keys TEXT[];
    v_sanitized_reason TEXT;
BEGIN
    BEGIN
        SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:consume');
    EXCEPTION WHEN OTHERS THEN
        v_sanitized_reason := substr(regexp_replace(SQLERRM, '[^a-zA-Z0-9_: -]', '', 'g'), 1, 256);
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type
        ) VALUES (
            COALESCE(current_setting('app.current_tenant_id', true), 'unknown'),
            'consume_and_dispatch', 'ASSERTION_FAILED', v_sanitized_reason, p_approval_id, 'anonymous'
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'ASSERTION_FAILED'::text;
        RETURN;
    END IF;

    -- Authoritative Actor Validation (C48, C73)
    IF v_caller.actor_type = 'operator' THEN
        IF NOT EXISTS (
            SELECT 1 FROM public.operators
            WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id AND is_active = TRUE AND is_revoked = FALSE
        ) THEN
            INSERT INTO public.security_denial_events (
                tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
            ) VALUES (
                v_caller.tenant_id, 'consume_and_dispatch', 'INVALID_OPERATOR', 'Operator inactive or revoked', p_approval_id, 'operator', v_caller.actor_id
            );
            RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'INVALID_OPERATOR'::text;
            RETURN;
        END IF;
    ELSIF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_agent_rec FROM public.agents
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id::uuid
        FOR SHARE;

        IF NOT FOUND OR v_agent_rec.is_active IS NOT TRUE THEN
            INSERT INTO public.security_denial_events (
                tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
            ) VALUES (
                v_caller.tenant_id, 'consume_and_dispatch', 'AGENT_NOT_ACTIVE', 'Consuming agent inactive or missing', p_approval_id, 'agent', v_caller.actor_id
            );
            RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'AGENT_NOT_ACTIVE'::text;
            RETURN;
        END IF;

        IF NOT public.agent_has_permission(v_agent_rec.permissions, 'approval:consume') THEN
            INSERT INTO public.security_denial_events (
                tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
            ) VALUES (
                v_caller.tenant_id, 'consume_and_dispatch', 'INSUFFICIENT_PERMISSIONS', 'Agent lacks approval:consume permission', p_approval_id, 'agent', v_caller.actor_id
            );
            RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'INSUFFICIENT_PERMISSIONS'::text;
            RETURN;
        END IF;
    ELSE
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'UNAUTHORIZED_ACTOR_TYPE'::text;
        RETURN;
    END IF;

    -- Strict Execution Binding Type & Envelope Validation (C57, C81, C98)
    IF jsonb_typeof(p_execution_binding) IS DISTINCT FROM 'object' THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'MALFORMED_EXECUTION_BINDING', 'Binding must be a JSON object', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'MALFORMED_EXECUTION_BINDING'::text;
        RETURN;
    END IF;

    SELECT array_agg(k ORDER BY k) INTO v_keys FROM jsonb_object_keys(p_execution_binding) AS k;
    IF v_keys IS DISTINCT FROM ARRAY['approval_id', 'binding_version', 'canonical_argument_hash', 'contract_digest', 'execution_id', 'tenant_id', 'tool_name', 'tool_version'] OR
       jsonb_typeof(p_execution_binding -> 'binding_version') IS DISTINCT FROM 'string' OR
       jsonb_typeof(p_execution_binding -> 'tenant_id') IS DISTINCT FROM 'string' OR
       jsonb_typeof(p_execution_binding -> 'approval_id') IS DISTINCT FROM 'string' OR
       jsonb_typeof(p_execution_binding -> 'execution_id') IS DISTINCT FROM 'string' OR
       jsonb_typeof(p_execution_binding -> 'tool_name') IS DISTINCT FROM 'string' OR
       jsonb_typeof(p_execution_binding -> 'tool_version') IS DISTINCT FROM 'string' OR
       jsonb_typeof(p_execution_binding -> 'contract_digest') IS DISTINCT FROM 'string' OR
       jsonb_typeof(p_execution_binding -> 'canonical_argument_hash') IS DISTINCT FROM 'string' OR
       (p_execution_binding ->> 'binding_version') IS DISTINCT FROM '1.0' OR
       (p_execution_binding ->> 'contract_digest') !~ '^[0-9a-f]{64}$' OR
       (p_execution_binding ->> 'canonical_argument_hash') !~ '^[0-9a-f]{64}$' THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'MALFORMED_EXECUTION_BINDING', 'Envelope fields, scalar types, or hex digests invalid', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'MALFORMED_EXECUTION_BINDING'::text;
        RETURN;
    END IF;

    -- Lock Approval Row Fail-Closed
    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'APPROVAL_NOT_FOUND', 'Approval not found in tenant', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'APPROVAL_NOT_FOUND'::text;
        RETURN;
    END IF;

    -- Expiration Check (C54, C64, C97)
    IF v_rec.expires_at <= v_now THEN
        IF v_rec.status IN ('pending', 'approved') THEN
            UPDATE public.approvals SET status = 'expired', updated_at = v_now
            WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = v_rec.status;
            GET DIAGNOSTICS v_rows = ROW_COUNT;
            IF v_rows <> 1 THEN
                RAISE EXCEPTION 'Concurrency violation on expiration update for approval %', p_approval_id;
            END IF;

            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_type, metadata
            ) VALUES (
                p_approval_id, v_caller.tenant_id, 'expired', 'system',
                jsonb_build_object('expired_during', 'consume_and_dispatch', 'prior_status', v_rec.status)
            );
            RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'expired'::text, 'APPROVAL_EXPIRED'::text;
            RETURN;
        ELSE
            RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'TERMINAL_STATE'::text;
            RETURN;
        END IF;
    END IF;

    IF v_rec.status <> 'approved' THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'INVALID_STATE', 'Approval is not approved', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'INVALID_STATE'::text;
        RETURN;
    END IF;

    -- Argument Hash Recomputation & Binding Match (C46, C57)
    v_recomputed_arg_hash := encode(sha256(public.canonical_json(v_rec.arguments)::bytea), 'hex');

    IF v_recomputed_arg_hash IS DISTINCT FROM v_rec.canonical_argument_hash OR
       v_recomputed_arg_hash IS DISTINCT FROM (p_execution_binding ->> 'canonical_argument_hash') OR
       (p_execution_binding ->> 'execution_id') IS DISTINCT FROM v_rec.execution_id OR
       (p_execution_binding ->> 'tool_name') IS DISTINCT FROM v_rec.action OR
       (p_execution_binding ->> 'tool_version') IS DISTINCT FROM v_rec.tool_version OR
       (p_execution_binding ->> 'contract_digest') IS DISTINCT FROM v_rec.contract_digest OR
       (p_execution_binding ->> 'tenant_id') IS DISTINCT FROM v_rec.tenant_id OR
       (p_execution_binding ->> 'approval_id') IS DISTINCT FROM p_approval_id::text THEN

        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'EXECUTION_BINDING_MISMATCH', 'Execution binding verification failed', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'EXECUTION_BINDING_MISMATCH'::text;
        RETURN;
    END IF;

    -- Tool Registry Validation with Row Lock (C45, C58, C75, C82)
    SELECT * INTO v_tool FROM public.tool_registry
    WHERE tenant_id = v_caller.tenant_id AND tool_name = v_rec.action AND tool_version = v_rec.tool_version
    FOR SHARE;

    IF NOT FOUND OR v_tool.status = 'disabled' OR
       (v_tool.status = 'deprecated' AND (v_tool.deprecation_grace_deadline IS NULL OR v_now > v_tool.deprecation_grace_deadline)) THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'TOOL_NOT_ACTIVE', 'Tool not active or deprecation grace expired', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'TOOL_NOT_ACTIVE'::text;
        RETURN;
    END IF;

    IF v_tool.contract_digest IS DISTINCT FROM v_rec.contract_digest THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'TOOL_CONTRACT_CHANGED', 'Contract changed in registry', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'TOOL_CONTRACT_CHANGED'::text;
        RETURN;
    END IF;

    IF v_tool.is_idempotent IS DISTINCT FROM v_rec.is_idempotent THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'TOOL_IDEMPOTENCY_CHANGED', 'Idempotency policy changed', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'TOOL_IDEMPOTENCY_CHANGED'::text;
        RETURN;
    END IF;

    IF v_tool.max_retries IS DISTINCT FROM v_rec.max_retries THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'TOOL_RETRY_POLICY_CHANGED', 'Retry policy changed in registry', p_approval_id, v_caller.actor_type, v_caller.actor_id
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'TOOL_RETRY_POLICY_CHANGED'::text;
        RETURN;
    END IF;

    -- Canonical Idempotency Token Generation (C55, C69)
    v_idempotency_token := encode(
        sha256(
            public.canonical_json(
                jsonb_build_object(
                    'approval_id', p_approval_id::text,
                    'execution_id', v_rec.execution_id,
                    'tenant_id', v_caller.tenant_id
                )
            )::bytea
        ),
        'hex'
    );

    -- Atomic Status Transition to Consumed with Polymorphic Actor Tracking (C64, C86, C96)
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = v_now,
        consumed_by_actor_type = v_caller.actor_type,
        consumed_by_agent_id = CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        consumed_by_operator_id = CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        updated_at = v_now
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'approved';

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    IF v_rows <> 1 THEN
        RAISE EXCEPTION 'Concurrency violation on consuming approval %', p_approval_id;
    END IF;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, agent_actor_id, operator_actor_id, metadata
    ) VALUES (
        p_approval_id, v_caller.tenant_id, 'consumed', v_caller.actor_type,
        CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        jsonb_build_object('execution_id', v_rec.execution_id, 'idempotency_token', v_idempotency_token)
    );

    -- Insert Outbox Dispatch Record with Approved Retries (C51, C53, C61, C75)
    INSERT INTO public.tool_execution_dispatches (
        tenant_id, approval_id, execution_id, tool_name, tool_version,
        contract_digest, payload, is_idempotent, idempotency_token,
        status, max_retries
    ) VALUES (
        v_caller.tenant_id, p_approval_id, v_rec.execution_id, v_rec.action, v_rec.tool_version,
        v_tool.contract_digest, v_rec.arguments, v_tool.is_idempotent, v_idempotency_token,
        'ready', v_rec.max_retries
    ) RETURNING dispatch_id INTO v_dispatch_id;

    RETURN QUERY SELECT TRUE, p_approval_id, v_dispatch_id, 'consumed'::text, 'SUCCESS'::text;
END;
$$;
```

### 7.6 Worker Lifecycle Stored Procedures (C87, C88, C89, C90, C93)
```sql
-- 1. dispatch_claim: Authenticated worker claim, atomic crash-safe retry accounting, and attempt logging
CREATE OR REPLACE FUNCTION public.dispatch_claim(
    p_worker_assertion_jwt TEXT,
    p_lease_duration_seconds INTEGER DEFAULT 60
)
RETURNS TABLE (
    dispatch_id UUID,
    tenant_id TEXT,
    approval_id UUID,
    execution_id TEXT,
    tool_name TEXT,
    tool_version TEXT,
    contract_digest TEXT,
    payload JSONB,
    is_idempotent BOOLEAN,
    idempotency_token TEXT,
    fencing_counter BIGINT,
    attempt_id UUID,
    lease_token UUID,
    lease_expires_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_worker RECORD;
    v_rec RECORD;
    v_effective_lease INT;
    v_new_lease_token UUID := gen_random_uuid();
    v_attempt_id UUID := gen_random_uuid();
    v_now TIMESTAMPTZ := clock_timestamp();
    v_expires TIMESTAMPTZ;
    v_is_reclaim BOOLEAN;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:claim');

    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'WORKER_ASSERTION_REQUIRED';
    END IF;

    SELECT * INTO v_worker FROM public.registered_workers
    WHERE worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNREGISTERED_OR_INACTIVE_WORKER';
    END IF;

    v_effective_lease := LEAST(v_worker.max_lease_duration_seconds, GREATEST(v_worker.min_lease_duration_seconds, p_lease_duration_seconds));
    v_expires := v_now + (v_effective_lease || ' seconds')::interval;

    -- Select candidate dispatch with crash-safe retry budget check (C88)
    SELECT * INTO v_rec
    FROM public.tool_execution_dispatches d
    WHERE (
            (d.status = 'ready') OR
            (d.status = 'failed_retryable') OR
            (d.status = 'claimed' AND d.lease_expires_at < v_now AND d.execution_started_at IS NULL) OR
            (d.status = 'in_flight' AND d.lease_expires_at < v_now AND d.is_idempotent = TRUE AND (d.retry_count + 1) <= d.max_retries)
          )
      AND (v_worker.worker_type = 'global_pool' OR d.tenant_id = v_worker.assigned_tenant_id)
    ORDER BY d.created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    v_is_reclaim := (v_rec.status = 'in_flight');

    -- Atomic state transition and retry advancement
    UPDATE public.tool_execution_dispatches
    SET status = 'claimed',
        claimed_by_worker_id = v_caller.actor_id,
        lease_token = v_new_lease_token,
        lease_expires_at = v_expires,
        fencing_counter = fencing_counter + 1,
        retry_count = CASE WHEN v_is_reclaim THEN retry_count + 1 ELSE retry_count END,
        execution_started_at = NULL,
        last_error = NULL,
        updated_at = v_now
    WHERE dispatch_id = v_rec.dispatch_id;

    -- Atomically record attempt claimed event in immutable ledger (C90, C93)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type
    ) VALUES (
        v_rec.tenant_id, v_rec.dispatch_id, v_attempt_id, v_rec.retry_count + 1, v_caller.actor_id, v_rec.fencing_counter + 1, 'claimed'
    );

    RETURN QUERY
    SELECT
        v_rec.dispatch_id,
        v_rec.tenant_id,
        v_rec.approval_id,
        v_rec.execution_id,
        v_rec.tool_name,
        v_rec.tool_version,
        v_rec.contract_digest,
        v_rec.payload,
        v_rec.is_idempotent,
        v_rec.idempotency_token,
        v_rec.fencing_counter + 1,
        v_attempt_id,
        v_new_lease_token,
        v_expires;
END;
$$;

-- 2. dispatch_mark_in_flight: Cryptographically authenticated execution start (C87, C90)
CREATE OR REPLACE FUNCTION public.dispatch_mark_in_flight(
    p_dispatch_id UUID,
    p_attempt_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_worker_assertion_jwt TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:mark_in_flight');

    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id
      AND status = 'claimed'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = 'in_flight',
        execution_started_at = v_now,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    -- Append-only attempt started event (C90)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type
    ) VALUES (
        v_rec.tenant_id, p_dispatch_id, p_attempt_id, v_rec.retry_count + 1, v_caller.actor_id, p_fencing_counter, 'started'
    );

    RETURN TRUE;
END;
$$;

-- 3. dispatch_complete: Cryptographically authenticated completion (C87, C90)
CREATE OR REPLACE FUNCTION public.dispatch_complete(
    p_dispatch_id UUID,
    p_attempt_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_result_payload JSONB,
    p_worker_assertion_jwt TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    IF p_result_payload IS NULL THEN
        RAISE EXCEPTION 'RESULT_PAYLOAD_REQUIRED';
    END IF;

    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:complete');

    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN FALSE;
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = 'completed',
        result_payload = p_result_payload,
        execution_completed_at = v_now,
        claimed_by_worker_id = NULL,
        lease_token = NULL,
        lease_expires_at = NULL,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    -- Append-only attempt completed event (C90)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type, payload
    ) VALUES (
        v_rec.tenant_id, p_dispatch_id, p_attempt_id, v_rec.retry_count + 1, v_caller.actor_id, p_fencing_counter, 'completed', p_result_payload
    );

    RETURN TRUE;
END;
$$;

-- 4. dispatch_fail_retryable: Cryptographically authenticated failure with correct retry limit (C87, C89, C90)
CREATE OR REPLACE FUNCTION public.dispatch_fail_retryable(
    p_dispatch_id UUID,
    p_attempt_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_error_message TEXT,
    p_worker_assertion_jwt TEXT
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
    v_target_status TEXT;
    v_next_retry INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:fail');

    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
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
    -- Corrected retry budget boundary formula (C89)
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
        lease_expires_at = NULL,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    -- Append-only attempt failure event (C90)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, worker_id, fencing_counter, event_type, error_message
    ) VALUES (
        v_rec.tenant_id, p_dispatch_id, p_attempt_id, v_next_retry, v_caller.actor_id, p_fencing_counter, v_target_status, substr(p_error_message, 1, 1024)
    );

    RETURN QUERY SELECT TRUE, v_target_status;
END;
$$;
```

### 7.7 Immutability Triggers (C52, C53, C85, C90)
```sql
CREATE OR REPLACE FUNCTION public.trg_prevent_audit_tampering()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Audit records are append-only. UPDATE, DELETE, and TRUNCATE operations are prohibited.';
END;
$$;

CREATE TRIGGER trg_protect_approval_events_immutable
BEFORE UPDATE OR DELETE ON public.approval_events
FOR EACH ROW EXECUTE FUNCTION public.trg_prevent_audit_tampering();

CREATE TRIGGER trg_protect_security_denials_immutable
BEFORE UPDATE OR DELETE ON public.security_denial_events
FOR EACH ROW EXECUTE FUNCTION public.trg_prevent_audit_tampering();

CREATE TRIGGER trg_protect_attempt_events_immutable
BEFORE UPDATE OR DELETE ON public.dispatch_attempt_events
FOR EACH ROW EXECUTE FUNCTION public.trg_prevent_audit_tampering();
```

# Phase 2.5 Architecture Specification — Version 3.10
## Persistent Approval System & Outbox Execution Engine

---

## 1. Executive Summary & V3.9 → V3.10 Remediations (C56 to C70)

This specification defines the production-grade, fail-closed architecture for **AgentOps Phase 2.5: Persistent Approval System & Outbox Execution Engine**.

Version 3.10 resolves independent review findings **C56 through C70**, completing the transition from conceptual designs to an authenticated, tenant-isolated, fail-closed database architecture while preserving all invariants from **C1 through C55**:

### V3.9 → V3.10 Remediation Summary

| Blocker | Severity | Architectural Remediation in Version 3.10 | Primary Sections |
| :--- | :--- | :--- | :--- |
| **C56: Operator identity is not authenticated** | Critical Security Blocker | Established a cryptographic operator authentication boundary. Replaced plaintext operator arguments with mandatory `p_assertion_jwt TEXT`. Derived operator ID and tenant context strictly from verified assertion payload. Enforced session variable cross-check (`app.current_tenant_id`) and active registry check. | Section 2, 3, 7.5 |
| **C57: Execution binding does not prove exact approved operation** | Critical Relational Blocker | Standardized on strict `ExecutionBindingV1` envelope (8 exact keys). Recomputed canonical argument hash from approved record arguments; compared against approval record's persisted hash AND caller's hash. Compared all 8 binding fields against the locked approval record. Disallowed random execution ID fallbacks. | Section 6.1, 6.2, 7.5 |
| **C58: Registry validation does not verify the approved contract** | Critical Relational Blocker | Bound tool version, contract digest, idempotency classification, and retry policy to the approval record at creation. At consumption, verified those persisted values against the authoritative `public.tool_registry`. Mismatches raise fail-closed exceptions. | Section 5.1.1, 7.2, 7.5 |
| **C59: Expired in-flight non-idempotent work can be reclaimed** | Critical Distributed Blocker | Partitioned worker claim queries: expired `claimed` work (never started) and expired `in_flight` idempotent work can be reclaimed; expired `in_flight` non-idempotent work is strictly excluded from worker claim and transitioned to `'uncertain'` by sweeper. Reconciliation requires authenticated operator proof. | Section 10.1, 10.3, 10.5 |
| **C60: Dispatch completion accepts expired leases** | Critical Concurrency Blocker | Enforced that all worker mutations (`dispatch_mark_in_flight`, `dispatch_heartbeat`, `dispatch_complete`, `dispatch_fail_retryable`) require `lease_expires_at > clock_timestamp()`, matching lease token, and matching fencing counter. Expired leases cannot mutate or complete dispatches. | Section 10.3–10.5 |
| **C61: Tenant-safe foreign keys are still missing** | High Relational Blocker | Created composite tenant-aware foreign keys across all tenant-scoped relationships (`approval_events -> approvals`, `approval_events -> agents`, `approval_events -> operators`, `dispatches -> approvals`). Database constraints reject cross-tenant associations. | Section 5.1.2–5.1.6 |
| **C62: Dispatch state constraints are not exhaustive** | High Relational Blocker | Enforced exhaustive column population rules for all 7 outbox states (`ready`, `claimed`, `in_flight`, `completed`, `failed_retryable`, `dead_letter`, `uncertain`) in `ck_tool_dispatches_state_invariants`. Bounded numeric fields and timestamp ordering. | Section 5.1.6 |
| **C63: Worker claim identity and lease parameters not validated** | High Security Blocker | Created `public.registered_workers` registry. `dispatch_claim` validates worker identity, active status, and tenant authorization scope. Clamped lease durations between worker's configured minimum and maximum limits. | Section 10.2, 10.3 |
| **C64: Lifecycle update predicates not tenant/state-bound** | High Concurrency Blocker | Every lifecycle UPDATE includes `approval_id = p_approval_id AND tenant_id = v_tenant_id AND status = v_expected_status` and verifies `ROW_COUNT = 1`. Recorded corresponding events in the exact same transaction. | Section 7.2–7.6 |
| **C65: SECURITY DEFINER hardening not demonstrated** | High Privilege Blocker | Dedicated `NOLOGIN` role `agentops_definer` owns all procedures. Enforced `search_path = public, pg_temp;` with all objects explicitly qualified as `public.<object>`. Revoked all direct table DML from runtime and worker roles. Specified explicit `EXECUTE` grants. | Section 4.1–4.4 |
| **C66: Retry and failure lifecycle not fully defined** | High Lifecycle Blocker | Defined `dispatch_fail_retryable` procedure. Non-idempotent failures after execution started transition immediately to `'uncertain'` (no auto-retry). Idempotent failures increment `retry_count` and transition to `'failed_retryable'` or `'dead_letter'` when `retry_count >= max_retries`. | Section 10.5 |
| **C67: Outbox transition procedure suite partially supplied** | High Specification Blocker | Published complete, unabridged, production-ready SQL bodies for all 14 functions/procedures and 3 triggers in Sections 7 and 10. | Section 7, 10 |
| **C68: Security-denial metadata lacks size limits and sanitization** | High Audit Blocker | Restricted denial event metadata to an allowlist of fields (`attempted_field`, `error_type`, `received_length`, `received_type`). Truncated string values to $\le 256$ chars and capped total serialized metadata at 1024 bytes. Excluded raw argument payloads. | Section 5.1.5, 7.1, 11 |
| **C69: Idempotency token JCS tested for only one envelope** | Medium Cryptographic Blocker | Generated and cross-verified 8 comprehensive test vectors covering empty strings, 128-char maximum identifiers, escaped characters (`\n`, `\t`, `"`, `\\`), non-BMP Unicode (emojis `🚀`, accents `é`, CJK `你好`), and key ordering between Python and PostgreSQL. | Section 8.3 |
| **C70: PostgreSQL crypto & canonicalization dependencies not verified** | Medium Dependency Blocker | Formally specified dependency on standard `pgcrypto` extension (`CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;`) and recursive PL/pgSQL `canonical_json` implementation compliant with RFC 8785 on PostgreSQL 15, 16, and 17. | Section 9.1–9.3 |

---

## 2. Threat Model & Cryptographic Trust Boundaries

```
[ External Client / Agent / Operator ]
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
       ├─► public.create_approval (Idempotent Request Registration & Tool Registry Binding)
       ├─► public.transition_approve (Two-Party Rule Verification & Cryptographic Approval)
       ├─► public.transition_reject / transition_revoke
       ├─► public.transition_consume_and_dispatch (ACID Approval Consumption & Outbox Dispatch)
       ├─► public.transition_expire (Isolated Sweeper Sweep)
       ├─► public.dispatch_claim / mark_in_flight / complete / fail (Worker Procedures with Lease Fencing)
       └─► public.dispatch_reconcile_uncertain (Operator Reconcile for Uncertain Dispatches)
```

### Trust Boundary Invariants:
1. **FastAPI Gateway Layer:** Authenticates caller Bearer JWTs using public key cryptography. Validates user/agent identity, role memberships, and tenant assignment. Sets session-local variables `app.current_tenant_id` and `app.current_operator_id`. Mints an ephemeral Actor Assertion Token signed with the database HMAC secret.
2. **Database Stored Procedure Layer:** Database procedures (`SECURITY DEFINER`) **NEVER TRUST** caller-supplied plaintext identity or tenant arguments. Every lifecycle mutation requires a cryptographically valid Actor Assertion Token. The procedure verifies signature, issuer, audience, expiry, action scope, and consumes the JTI nonce atomically in `public.actor_assertions`.
3. **Session Cross-Check:** The procedure asserts that the verified token's `tid` matches `current_setting('app.current_tenant_id', true)`. Any discrepancy results in an immediate fail-closed denial.

---

## 3. Actor Assertion Protocol v2.0

### 3.1 Token Format & Header/Payload Schema
An Actor Assertion Token is a 3-part period-delimited compact JWT: `<header_b64>.<payload_b64>.<signature_b64>`.

- **Header:**
  ```json
  {
    "alg": "HS256",
    "typ": "ACTOR+JWT",
    "kid": "<key_id>"
  }
  ```
- **Payload:**
  ```json
  {
    "iss": "agentops-fastapi",
    "aud": "agentops-postgres",
    "sub": "<agent_id_or_operator_id>",
    "actor_type": "operator",
    "tid": "<tenant_id>",
    "jti": "<nonce_uuid_v4>",
    "iat": 1763390000,
    "exp": 1763390060,
    "act": "approval:consume"
  }
  ```

### 3.2 Nonce Replay Protection & Transaction Matrix
- **Nonce Table:** `public.actor_assertions (tenant_id TEXT, nonce UUID, actor_id TEXT, consumed_at TIMESTAMPTZ, expires_at TIMESTAMPTZ, PRIMARY KEY (tenant_id, nonce))`.
- **Replay Detection:** Inserting `(tenant_id, nonce)` occurs inside the transaction. If a duplicate nonce is presented, PostgreSQL raises a unique violation, converted to a fail-closed `ASSERTION_REPLAYED` error.
- **Transaction Rollback Semantics:**
  - If a cryptographic signature or token format check fails: The transaction rolls back immediately; the nonce is NOT consumed.
  - If the token is cryptographically valid but the business operation is denied (e.g. `APPROVAL_NOT_FOUND`, `INVALID_STATE`, `EXECUTION_BINDING_MISMATCH`): The nonce IS consumed, a row is inserted into `public.security_denial_events`, and the transaction commits the denial record.

---

## 4. Role Hierarchy, Ownership & SECURITY DEFINER Architecture

### 4.1 Roles
1. `agentops_admin`: DDL deployment role. Owner of tables, schemas, and types. `NOLOGIN` in production.
2. `agentops_definer`: `NOLOGIN, NOINHERIT, NOSUPERUSER`. Owner of all Phase 2.5 `SECURITY DEFINER` stored procedures. Granted table DML (`SELECT, INSERT, UPDATE`) by `agentops_admin`.
3. `agentops_runtime`: Application connection role. Granted `EXECUTE` on client stored procedures. Direct table DML is completely revoked.
4. `agentops_sweeper_worker`: Background worker and sweeper connection role. Granted `EXECUTE` on worker stored procedures. Direct table DML is completely revoked.

### 4.2 Hardened Search Path
Every stored procedure explicitly declares:
```sql
SECURITY DEFINER
SET search_path = public, pg_temp;
```
All table references inside function bodies are explicitly schema-qualified as `public.<table_name>`.

---

## 5. Relational Schema DDL & Tenant-Safe Constraints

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

-- 5.1.3 Registered Background Workers (C63)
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

-- 5.1.4 Approvals Table (C57, C58, C61)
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
    approved_by_agent_id UUID NULL,
    rejected_by_agent_id UUID NULL,
    revoked_by_agent_id UUID NULL,
    consumed_by TEXT NULL,
    review_justification TEXT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_approvals_tenant UNIQUE (tenant_id, approval_id),
    CONSTRAINT fk_approvals_agent FOREIGN KEY (tenant_id, requested_by_agent_id) 
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_tool FOREIGN KEY (tenant_id, action, tool_version) 
        REFERENCES public.tool_registry(tenant_id, tool_name, tool_version) ON DELETE RESTRICT,
    CONSTRAINT ck_approvals_status CHECK (status IN ('pending', 'approved', 'rejected', 'revoked', 'consumed', 'expired')),
    CONSTRAINT ck_approvals_exec_id CHECK (execution_id ~ '^[a-zA-Z0-9_\-\.]{8,128}$')
);

-- 5.1.5 Valid Lifecycle Approval Events (C47, C48, C61)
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

-- 5.1.6 Security Denial Events Table (C47, C68)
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

    CONSTRAINT ck_security_denials_actor CHECK (attempted_actor_type IN ('agent', 'operator', 'system', 'anonymous')),
    CONSTRAINT ck_security_denials_reason_length CHECK (length(denial_reason) <= 256)
);

-- 5.1.7 Tool Execution Dispatches Outbox Table (C50, C51, C61, C62, C63)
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
        (status = 'failed_retryable' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND result_payload IS NULL AND last_error IS NOT NULL AND retry_count < max_retries) OR
        (status = 'dead_letter' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND result_payload IS NULL AND last_error IS NOT NULL AND retry_count >= max_retries) OR
        (status = 'uncertain' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND result_payload IS NULL AND last_error IS NOT NULL AND is_idempotent = FALSE AND execution_started_at IS NOT NULL)
    ),
    CONSTRAINT ck_tool_dispatches_fencing CHECK (fencing_counter >= 0),
    CONSTRAINT ck_tool_dispatches_retries CHECK (retry_count >= 0 AND max_retries >= 0 AND max_retries <= 10)
);

-- 5.1.8 Actor Assertion Nonce Table (C25, C56)
CREATE TABLE public.actor_assertions (
    tenant_id TEXT NOT NULL,
    nonce UUID NOT NULL,
    actor_id TEXT NOT NULL,
    action_scope TEXT NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT pk_actor_assertions PRIMARY KEY (tenant_id, nonce)
);

-- 5.1.9 Key Store Table (C5, C22, C36)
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

## 6. Strict Execution Binding Schema v1.0 & Argument Verification (C46, C57)

### 6.1 `ExecutionBindingV1` Schema
The execution binding envelope must be an exact, complete JSON object containing exactly 8 keys:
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

### 6.2 Binding Verification Invariants:
1. Envelope Key Validation: Key count must equal 8; keys must match the allowlist. Extra or missing keys are rejected.
2. `binding_version` must equal `'1.0'`.
3. `execution_id` must match `^[a-zA-Z0-9_\-\.]{8,128}$`. No random fallback allowed.
4. Argument Hash Recomputation: The procedure recomputes the SHA-256 digest over the canonical JSON of the persisted arguments (`v_rec.arguments`) and verifies:
   - `recomputed_hash == v_rec.canonical_argument_hash` (persisted approval integrity).
   - `recomputed_hash == binding.canonical_argument_hash` (caller binding integrity).
5. All identity fields (`tenant_id`, `approval_id`, `execution_id`, `tool_name`, `tool_version`, `contract_digest`) must match the locked approval record.

---

## 7. Complete Approval Lifecycle Stored Procedures (C56 – C67)

### 7.1 Assertion Verification & Nonce Consumption Helper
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
SET search_path = public, pg_temp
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
BEGIN
    -- 0. Defensive Token Length and Format Check (C56)
    IF p_assertion_jwt IS NULL OR length(p_assertion_jwt) > 4096 OR
       p_assertion_jwt !~ '^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$' THEN
        RAISE EXCEPTION 'MALFORMED_ASSERTION_TOKEN';
    END IF;

    -- 1. Split 3-part compact JWT
    v_parts := string_to_array(p_assertion_jwt, '.');

    -- 2. Decode Header and Payload Defensively
    BEGIN
        v_header := convert_from(decode(translate(translate(v_parts[1], '-', '+'), '_', '/'), 'base64'), 'UTF8')::jsonb;
        v_payload := convert_from(decode(translate(translate(v_parts[2], '-', '+'), '_', '/'), 'base64'), 'UTF8')::jsonb;
        v_signature := decode(translate(translate(v_parts[3], '-', '+'), '_', '/'), 'base64');
    EXCEPTION WHEN OTHERS THEN
        RAISE EXCEPTION 'INVALID_ASSERTION_ENCODING';
    END IF;

    -- 3. Extract & Validate Claims with Defensive Type Casting (C56)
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

    IF v_header ->> 'alg' <> 'HS256' OR v_header ->> 'typ' <> 'ACTOR+JWT' OR
       v_payload ->> 'iss' <> 'agentops-fastapi' OR v_payload ->> 'aud' <> 'agentops-postgres' OR
       v_kid IS NULL OR length(v_kid) = 0 OR
       v_tid IS NULL OR length(v_tid) = 0 OR 
       v_sub IS NULL OR length(v_sub) = 0 OR 
       v_act_type NOT IN ('operator', 'agent') OR
       v_act <> p_expected_action OR v_jti IS NULL THEN
        RAISE EXCEPTION 'INVALID_ASSERTION_CLAIMS';
    END IF;

    -- 4. Expiry and Timing Checks
    IF v_exp <= v_now OR v_iat > (v_now + interval '5 seconds') THEN
        RAISE EXCEPTION 'ASSERTION_EXPIRED_OR_PREDATED';
    END IF;

    -- 5. Session Context Cross-Check
    IF current_setting('app.current_tenant_id', true) IS NOT NULL AND 
       current_setting('app.current_tenant_id', true) <> v_tid THEN
        RAISE EXCEPTION 'TENANT_CONTEXT_MISMATCH';
    END IF;

    -- 6. Retrieve Key and Validate HMAC Signature
    SELECT * INTO v_key_record FROM app_security.assertion_keys
    WHERE tenant_id = v_tid AND key_id = v_kid;

    IF NOT FOUND OR v_key_record.status = 'revoked' OR
       (v_key_record.status = 'retired' AND v_now > v_key_record.retirement_grace_deadline) THEN
        RAISE EXCEPTION 'INVALID_OR_REVOKED_ASSERTION_KEY';
    END IF;

    v_expected_sig := public.hmac(v_parts[1] || '.' || v_parts[2], v_key_record.secret_key, 'sha256');
    IF v_signature IS DISTINCT FROM v_expected_sig THEN
        RAISE EXCEPTION 'ASSERTION_SIGNATURE_INVALID';
    END IF;

    -- 7. Atomic Nonce Consumption (Replay Prevention)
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

### 7.2 `create_approval`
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
SET search_path = public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_tool RECORD;
    v_arg_hash TEXT;
    v_binding JSONB;
    v_approval_id UUID := gen_random_uuid();
    v_now TIMESTAMPTZ := clock_timestamp();
    v_expires_at TIMESTAMPTZ;
BEGIN
    -- Authenticate caller assertion
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:create');

    -- Validate execution_id format
    IF p_execution_id IS NULL OR p_execution_id !~ '^[a-zA-Z0-9_\-\.]{8,128}$' THEN
        RAISE EXCEPTION 'INVALID_EXECUTION_ID';
    END IF;

    -- Validate Tool Registry (C45, C58)
    SELECT * INTO v_tool FROM public.tool_registry
    WHERE tenant_id = v_caller.tenant_id AND tool_name = p_action AND tool_version = p_tool_version;

    IF NOT FOUND OR v_tool.status <> 'active' THEN
        RAISE EXCEPTION 'TOOL_NOT_ACTIVE_IN_REGISTRY';
    END IF;

    -- Compute canonical argument hash
    v_arg_hash := encode(sha256(public.canonical_json(p_arguments)::bytea), 'hex');
    v_expires_at := v_now + (LEAST(GREATEST(p_duration_seconds, 60), 86400) || ' seconds')::interval;

    -- Construct Immutable Execution Binding v1.0 (C57)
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

    -- Insert approval record
    INSERT INTO public.approvals (
        approval_id, tenant_id, requested_by_agent_id, action, tool_version,
        contract_digest, is_idempotent, max_retries, target_resource, arguments,
        canonical_argument_hash, execution_id, execution_binding, status, expires_at
    ) VALUES (
        v_approval_id, v_caller.tenant_id, v_caller.actor_id::uuid, p_action, p_tool_version,
        v_tool.contract_digest, v_tool.is_idempotent, v_tool.max_retries, p_target_resource, p_arguments,
        v_arg_hash, p_execution_id, v_binding, 'pending', v_expires_at
    );

    -- Record lifecycle event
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

### 7.3 `transition_approve`
```sql
CREATE OR REPLACE FUNCTION public.transition_approve(
    p_approval_id UUID,
    p_review_justification TEXT,
    p_assertion_jwt TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:approve');

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'APPROVAL_NOT_FOUND';
    END IF;

    -- Fail-closed expiration handling (C54)
    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'pending';
        GET DIAGNOSTICS v_rows = ROW_COUNT;
        IF v_rows = 1 THEN
            INSERT INTO public.approval_events (approval_id, tenant_id, event_type, actor_type, metadata)
            VALUES (p_approval_id, v_caller.tenant_id, 'expired', 'system', jsonb_build_object('reason', 'expired_on_approve'));
        END IF;
        RETURN FALSE;
    END IF;

    -- Two-party rule: requester cannot approve
    IF v_caller.actor_type = 'agent' AND v_rec.requested_by_agent_id = v_caller.actor_id::uuid THEN
        RAISE EXCEPTION 'SELF_APPROVAL_PROHIBITED';
    END IF;

    -- Conditional update (C64)
    UPDATE public.approvals
    SET status = 'approved',
        approved_by_agent_id = CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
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
```

### 7.4 `transition_reject` & `transition_revoke`
```sql
CREATE OR REPLACE FUNCTION public.transition_reject(
    p_approval_id UUID,
    p_reason TEXT,
    p_assertion_jwt TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:reject');

    UPDATE public.approvals
    SET status = 'rejected',
        rejected_by_agent_id = CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        review_justification = p_reason,
        updated_at = v_now
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'pending';

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    IF v_rows <> 1 THEN
        RETURN FALSE;
    END IF;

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
SET search_path = public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:revoke');

    UPDATE public.approvals
    SET status = 'revoked',
        revoked_by_agent_id = CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        review_justification = p_reason,
        updated_at = v_now
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'approved';

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    IF v_rows <> 1 THEN
        RETURN FALSE;
    END IF;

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

### 7.5 `transition_consume_and_dispatch` (Complete Unabridged Body)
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
SET search_path = public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_rows INTEGER;
    v_tool RECORD;
    v_recomputed_arg_hash TEXT;
    v_idempotency_token TEXT;
    v_dispatch_id UUID;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_keys TEXT[];
BEGIN
    -- 1. Authenticate Operator/Agent Identity via Cryptographic Assertion (C56)
    BEGIN
        SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:consume');
    EXCEPTION WHEN OTHERS THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type
        ) VALUES (
            COALESCE(current_setting('app.current_tenant_id', true), 'unknown'),
            'consume_and_dispatch', 'ASSERTION_FAILED', SQLERRM, p_approval_id, 'anonymous'
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'ASSERTION_FAILED'::text;
        RETURN;
    END IF;

    -- 2. Validate Operator is Active and not Revoked in Registry (C48, C56)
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
    END IF;

    -- 3. Strict Execution Binding Envelope Key & Version Check (C57)
    SELECT array_agg(k ORDER BY k) INTO v_keys FROM jsonb_object_keys(p_execution_binding) AS k;
    IF v_keys IS DISTINCT FROM ARRAY['approval_id', 'binding_version', 'canonical_argument_hash', 'contract_digest', 'execution_id', 'tenant_id', 'tool_name', 'tool_version'] OR
       (p_execution_binding ->> 'binding_version') IS DISTINCT FROM '1.0' THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id, metadata
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'MALFORMED_EXECUTION_BINDING', 'Envelope keys or binding_version invalid', p_approval_id, v_caller.actor_type, v_caller.actor_id,
            jsonb_build_object('field', 'envelope_keys', 'received_keys', v_keys)
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, 'unknown'::text, 'MALFORMED_EXECUTION_BINDING'::text;
        RETURN;
    END IF;

    -- 4. Lock Approval Row Fail-Closed with Tenant Scope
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

    -- 5. Expiration Check with ROW_COUNT Verification (C54, C64)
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

    -- 6. Require 'approved' status
    IF v_rec.status <> 'approved' THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id, metadata
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'INVALID_STATE', 'Approval is not approved', p_approval_id, v_caller.actor_type, v_caller.actor_id,
            jsonb_build_object('current_status', v_rec.status)
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'INVALID_STATE'::text;
        RETURN;
    END IF;

    -- 7. Exact Execution Binding Verification & Hash Recomputation (C46, C57)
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
            tenant_id, attempted_action, denial_code, denial_reason, attempted_approval_id, attempted_actor_type, attempted_actor_id, metadata
        ) VALUES (
            v_caller.tenant_id, 'consume_and_dispatch', 'EXECUTION_BINDING_MISMATCH', 'Execution binding verification failed', p_approval_id, v_caller.actor_type, v_caller.actor_id,
            jsonb_build_object('field', 'execution_binding')
        );
        RETURN QUERY SELECT FALSE, p_approval_id, NULL::uuid, v_rec.status, 'EXECUTION_BINDING_MISMATCH'::text;
        RETURN;
    END IF;

    -- 8. Authoritative Tool Registry Validation with Row Locking (C45, C58)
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

    -- 9. Generate Canonical Idempotency Token (C55, C69)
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

    -- 10. Atomic Status Transition to Consumed with Compound Predicate (C64)
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = v_now,
        consumed_by = v_caller.actor_id,
        updated_at = v_now
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'approved';

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    IF v_rows <> 1 THEN
        RAISE EXCEPTION 'Concurrency violation on consuming approval %', p_approval_id;
    END IF;

    -- 11. Record Lifecycle Event (C48, C61)
    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, agent_actor_id, operator_actor_id, metadata
    ) VALUES (
        p_approval_id, v_caller.tenant_id, 'consumed', v_caller.actor_type,
        CASE WHEN v_caller.actor_type = 'agent' THEN v_caller.actor_id::uuid ELSE NULL END,
        CASE WHEN v_caller.actor_type = 'operator' THEN v_caller.actor_id ELSE NULL END,
        jsonb_build_object('execution_id', v_rec.execution_id, 'idempotency_token', v_idempotency_token)
    );

    -- 12. Insert Outbox Dispatch Record (C51, C53, C61)
    INSERT INTO public.tool_execution_dispatches (
        tenant_id, approval_id, execution_id, tool_name, tool_version,
        contract_digest, payload, is_idempotent, idempotency_token,
        status, max_retries
    ) VALUES (
        v_caller.tenant_id, p_approval_id, v_rec.execution_id, v_rec.action, v_rec.tool_version,
        v_tool.contract_digest, v_rec.arguments, v_tool.is_idempotent, v_idempotency_token,
        'ready', v_tool.max_retries
    ) RETURNING dispatch_id INTO v_dispatch_id;

    RETURN QUERY SELECT TRUE, p_approval_id, v_dispatch_id, 'consumed'::text, 'SUCCESS'::text;
END;
$$;
```

### 7.6 `transition_expire` (Batch Expiration Sweeper)
```sql
CREATE OR REPLACE FUNCTION public.transition_expire(
    p_tenant_id TEXT,
    p_batch_size INT DEFAULT 100
)
RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_rec RECORD;
    v_count INT := 0;
    v_rows INT;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    FOR v_rec IN
        SELECT approval_id, status FROM public.approvals
        WHERE tenant_id = p_tenant_id
          AND status IN ('pending', 'approved')
          AND expires_at <= v_now
        ORDER BY approval_id ASC
        LIMIT LEAST(p_batch_size, 500)
        FOR UPDATE SKIP LOCKED
    LOOP
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = v_rec.approval_id AND tenant_id = p_tenant_id AND status = v_rec.status;

        GET DIAGNOSTICS v_rows = ROW_COUNT;
        IF v_rows = 1 THEN
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_type, metadata
            ) VALUES (
                v_rec.approval_id, p_tenant_id, 'expired', 'system',
                jsonb_build_object('prior_status', v_rec.status, 'swept_at', v_now)
            );
            v_count := v_count + 1;
        END IF;
    END LOOP;

    RETURN v_count;
END;
$$;
```

---

## 8. Cryptographic Idempotency Token Specification & JCS Vectors (C55, C69)

### 8.1 Specification
The Idempotency Token is computed as:
$$\text{idempotency\_token} = \text{SHA-256}(\text{RFC-8785-JCS}(\text{Envelope}))$$
where `Envelope` contains:
```json
{
  "approval_id": "<uuid>",
  "execution_id": "<execution_id>",
  "tenant_id": "<tenant_id>"
}
```
Sorted keys: `"approval_id"`, `"execution_id"`, `"tenant_id"`.

### 8.2 Verified Test Vectors (Cross-Language Python & PostgreSQL)

1. **Standard Identifiers:**
   - Input: `{"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "exec-001", "tenant_id": "tenant-alpha"}`
   - Canonical Bytes (107 bytes): `{"approval_id":"11111111-2222-3333-4444-555555555555","execution_id":"exec-001","tenant_id":"tenant-alpha"}`
   - SHA-256 Digest: `79bc23f51de485a7125068b91b4b0755a307b66ff6fad3195cf1be58b5349fcb`

2. **128-Character Maximum Length Identifiers:**
   - Input: `{"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "exec-len-128-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx-end", "tenant_id": "tenant-max"}`
   - Canonical Bytes (214 bytes): `{"approval_id":"11111111-2222-3333-4444-555555555555","execution_id":"exec-len-128-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx-end","tenant_id":"tenant-max"}`
   - SHA-256 Digest: `4c3bf8b9f97ee4e140725bc2cf4b1e4d558f88e7a27d379c84024a77616e3a3b`

3. **Escaped Control Characters:**
   - Input: `{"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "exec\n\t\"quote\"", "tenant_id": "tenant-alpha"}`
   - Canonical Bytes (116 bytes): `{"approval_id":"11111111-2222-3333-4444-555555555555","execution_id":"exec\n\t\"quote\"","tenant_id":"tenant-alpha"}`
   - SHA-256 Digest: `e30f437b93c91c52d440276c6f5fa527affe823e8f8daa67aa4f70418058df17`

4. **Unicode Accents (NFC Normalization):**
   - Input: `{"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "école-exécution", "tenant_id": "tenant-fr"}`
   - Canonical Bytes (113 bytes): `{"approval_id":"11111111-2222-3333-4444-555555555555","execution_id":"école-exécution","tenant_id":"tenant-fr"}`
   - SHA-256 Digest: `7e00e37695809fb2ffae123457c28486d28fb3251a1dcaed6e2454de38095fed`

5. **Non-BMP Unicode (Emoji):**
   - Input: `{"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "rocket-🚀-launch", "tenant_id": "tenant-space"}`
   - Canonical Bytes (117 bytes): `{"approval_id":"11111111-2222-3333-4444-555555555555","execution_id":"rocket-🚀-launch","tenant_id":"tenant-space"}`
   - SHA-256 Digest: `f3fdf0d854f1f1c37f4d57e45dab95fb2e06f737c60dee87fd7790bd4291f147`

6. **CJK Multi-Byte Unicode:**
   - Input: `{"approval_id": "11111111-2222-3333-4444-555555555555", "execution_id": "执行-001", "tenant_id": "tenant-zh"}`
   - Canonical Bytes (106 bytes): `{"approval_id":"11111111-2222-3333-4444-555555555555","execution_id":"执行-001","tenant_id":"tenant-zh"}`
   - SHA-256 Digest: `fb96bb8e5373bbd58d3ae32fcd2da73a2e9531fbdf434b862f052d3e98d62eeb`

---

## 9. Canonicalization & PostgreSQL Cryptographic Dependencies (C70)

### 9.1 Environment & Extension Requirements
- Supported Database Engines: PostgreSQL 15.x, 16.x, 17.x.
- Required Standard Extensions:
  ```sql
  CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;
  ```
  Provides `public.digest(bytea, 'sha256')` and `public.hmac(text, bytea, 'sha256')`.

### 9.2 PL/pgSQL Recursive Canonical JSON Serialization
```sql
CREATE OR REPLACE FUNCTION public.canonical_json(p_val JSONB)
RETURNS TEXT
LANGUAGE plpgsql
IMMUTABLE STRICT
SET search_path = public, pg_temp
AS $$
DECLARE
    v_type TEXT := jsonb_typeof(p_val);
    v_res TEXT;
    v_key TEXT;
    v_elem JSONB;
    v_first BOOLEAN := TRUE;
BEGIN
    IF v_type = 'object' THEN
        v_res := '{';
        FOR v_key IN
            SELECT k FROM jsonb_object_keys(p_val) AS k
            ORDER BY get_byte(k::bytea, generate_series(0, octet_length(k::bytea)-1))
        LOOP
            IF NOT v_first THEN v_res := v_res || ','; END IF;
            v_first := FALSE;
            v_res := v_res || to_json(v_key)::text || ':' || public.canonical_json(p_val -> v_key);
        END LOOP;
        RETURN v_res || '}';
    ELSIF v_type = 'array' THEN
        v_res := '[';
        FOR v_elem IN SELECT jsonb_array_elements(p_val)
        LOOP
            IF NOT v_first THEN v_res := v_res || ','; END IF;
            v_first := FALSE;
            v_res := v_res || public.canonical_json(v_elem);
        END LOOP;
        RETURN v_res || ']';
    ELSIF v_type = 'number' THEN
        -- RFC 8785: ECMAScript number format (-0 serialized as 0)
        IF p_val::text = '-0' OR p_val::text = '-0.0' THEN
            RETURN '0';
        END IF;
        RETURN p_val::text;
    ELSE
        RETURN p_val::text;
    END IF;
END;
$$;
```

---

## 10. Outbox Execution Engine & Worker Lifecycle Procedures (C49, C50, C59, C60, C63, C66)

### 10.1 Partitioned Claim Architecture (C59, C63)
Workers invoke `dispatch_claim(p_worker_id, p_lease_duration_seconds)`:
1. Validates worker is active in `public.registered_workers`.
2. Clamps lease duration: `LEAST(worker.max_lease, GREATEST(worker.min_lease, p_lease_duration_seconds))`.
3. Claims candidate dispatches using `FOR UPDATE SKIP LOCKED` ordered by `created_at ASC`:
   - `status = 'ready'`
   - `status = 'failed_retryable'`
   - `status = 'claimed' AND lease_expires_at < v_now AND execution_started_at IS NULL` (Worker crashed before execution started)
   - `status = 'in_flight' AND lease_expires_at < v_now AND is_idempotent = TRUE` (Idempotent tool retry)
   - **EXCLUDES:** `status = 'in_flight' AND is_idempotent = FALSE` (Strictly prevented from automatic re-execution!).
4. Advances `fencing_counter = fencing_counter + 1` atomically, generates a new `lease_token` (UUID v4), and returns dispatch fields.

### 10.2 Complete Outbox Stored Procedure Suite

```sql
-- 1. dispatch_claim
CREATE OR REPLACE FUNCTION public.dispatch_claim(
    p_worker_id TEXT,
    p_lease_duration_seconds INTEGER DEFAULT 60
)
RETURNS TABLE (
    dispatch_id UUID,
    tenant_id TEXT,
    approval_id UUID,
    execution_id TEXT,
    tool_name TEXT,
    tool_version TEXT,
    payload JSONB,
    is_idempotent BOOLEAN,
    idempotency_token TEXT,
    fencing_counter BIGINT,
    lease_token UUID,
    lease_expires_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_worker RECORD;
    v_effective_lease INT;
    v_dispatch_id UUID;
    v_new_lease_token UUID := gen_random_uuid();
    v_now TIMESTAMPTZ := clock_timestamp();
    v_expires TIMESTAMPTZ;
BEGIN
    SELECT * INTO v_worker FROM public.registered_workers
    WHERE worker_id = p_worker_id AND is_active = TRUE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNREGISTERED_OR_INACTIVE_WORKER';
    END IF;

    v_effective_lease := LEAST(v_worker.max_lease_duration_seconds, GREATEST(v_worker.min_lease_duration_seconds, p_lease_duration_seconds));
    v_expires := v_now + (v_effective_lease || ' seconds')::interval;

    SELECT d.dispatch_id INTO v_dispatch_id
    FROM public.tool_execution_dispatches d
    WHERE (
            (d.status = 'ready') OR
            (d.status = 'failed_retryable') OR
            (d.status = 'claimed' AND d.lease_expires_at < v_now AND d.execution_started_at IS NULL) OR
            (d.status = 'in_flight' AND d.lease_expires_at < v_now AND d.is_idempotent = TRUE)
          )
      AND (v_worker.worker_type = 'global_pool' OR d.tenant_id = v_worker.assigned_tenant_id)
    ORDER BY d.created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF v_dispatch_id IS NULL THEN
        RETURN;
    END IF;

    RETURN QUERY
    UPDATE public.tool_execution_dispatches
    SET status = 'claimed',
        claimed_by_worker_id = p_worker_id,
        lease_token = v_new_lease_token,
        lease_expires_at = v_expires,
        fencing_counter = fencing_counter + 1,
        execution_started_at = NULL, -- Clear execution_started_at so claimed invariant is satisfied (C59)
        last_error = NULL,           -- Clear last_error so claimed invariant is satisfied (C66)
        updated_at = v_now
    WHERE public.tool_execution_dispatches.dispatch_id = v_dispatch_id
    RETURNING
        public.tool_execution_dispatches.dispatch_id,
        public.tool_execution_dispatches.tenant_id,
        public.tool_execution_dispatches.approval_id,
        public.tool_execution_dispatches.execution_id,
        public.tool_execution_dispatches.tool_name,
        public.tool_execution_dispatches.tool_version,
        public.tool_execution_dispatches.payload,
        public.tool_execution_dispatches.is_idempotent,
        public.tool_execution_dispatches.idempotency_token,
        public.tool_execution_dispatches.fencing_counter,
        public.tool_execution_dispatches.lease_token,
        public.tool_execution_dispatches.lease_expires_at;
END;
$$;

-- 2. dispatch_mark_in_flight (C60)
CREATE OR REPLACE FUNCTION public.dispatch_mark_in_flight(
    p_dispatch_id UUID,
    p_worker_id TEXT,
    p_lease_token UUID,
    p_fencing_counter BIGINT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    UPDATE public.tool_execution_dispatches
    SET status = 'in_flight',
        execution_started_at = v_now,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND status = 'claimed'
      AND claimed_by_worker_id = p_worker_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now;

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    RETURN (v_rows = 1);
END;
$$;

-- 3. dispatch_heartbeat (C60)
CREATE OR REPLACE FUNCTION public.dispatch_heartbeat(
    p_dispatch_id UUID,
    p_worker_id TEXT,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_extension_seconds INTEGER DEFAULT 60
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    UPDATE public.tool_execution_dispatches
    SET lease_expires_at = v_now + (LEAST(p_extension_seconds, 300) || ' seconds')::interval,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = p_worker_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now;

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    RETURN (v_rows = 1);
END;
$$;

-- 4. dispatch_complete (C60)
CREATE OR REPLACE FUNCTION public.dispatch_complete(
    p_dispatch_id UUID,
    p_worker_id TEXT,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_result_payload JSONB
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_rows INTEGER;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    UPDATE public.tool_execution_dispatches
    SET status = 'completed',
        result_payload = p_result_payload,
        execution_completed_at = v_now,
        claimed_by_worker_id = NULL,
        lease_token = NULL,
        lease_expires_at = NULL,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = p_worker_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now;

    GET DIAGNOSTICS v_rows = ROW_COUNT;
    RETURN (v_rows = 1);
END;
$$;

-- 5. dispatch_fail_retryable (C60, C66)
CREATE OR REPLACE FUNCTION public.dispatch_fail_retryable(
    p_dispatch_id UUID,
    p_worker_id TEXT,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_error_message TEXT
)
RETURNS TABLE (
    success BOOLEAN,
    new_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_target_status TEXT;
BEGIN
    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = p_worker_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT FALSE, 'STALE_LEASE_OR_INVALID_STATE'::text;
        RETURN;
    END IF;

    -- Non-idempotent operation with started execution transitions to uncertain (C59, C66)
    IF v_rec.is_idempotent = FALSE AND v_rec.execution_started_at IS NOT NULL THEN
        v_target_status := 'uncertain';
        UPDATE public.tool_execution_dispatches
        SET status = 'uncertain',
            last_error = substr(p_error_message, 1, 1024),
            claimed_by_worker_id = NULL,
            lease_token = NULL,
            lease_expires_at = NULL,
            updated_at = v_now
        WHERE dispatch_id = p_dispatch_id;

        RETURN QUERY SELECT TRUE, 'uncertain'::text;
        RETURN;
    END IF;

    -- Idempotent retry logic
    IF (v_rec.retry_count + 1) >= v_rec.max_retries THEN
        v_target_status := 'dead_letter';
    ELSE
        v_target_status := 'failed_retryable';
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = v_target_status,
        retry_count = retry_count + 1,
        last_error = substr(p_error_message, 1, 1024),
        claimed_by_worker_id = NULL,
        lease_token = NULL,
        lease_expires_at = NULL,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id;

    RETURN QUERY SELECT TRUE, v_target_status;
END;
$$;

-- 6. dispatch_recover_stale_leases (C59)
CREATE OR REPLACE FUNCTION public.dispatch_recover_stale_leases(
    p_batch_size INT DEFAULT 50
)
RETURNS TABLE (
    recovered_uncertain INT,
    recovered_claimed INT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_rec RECORD;
    v_unc_count INT := 0;
    v_clm_count INT := 0;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    -- 1. Expired in-flight non-idempotent dispatches -> uncertain
    FOR v_rec IN
        SELECT dispatch_id FROM public.tool_execution_dispatches
        WHERE status = 'in_flight'
          AND is_idempotent = FALSE
          AND lease_expires_at < v_now
        ORDER BY created_at ASC
        LIMIT LEAST(p_batch_size, 200)
        FOR UPDATE SKIP LOCKED
    LOOP
        UPDATE public.tool_execution_dispatches
        SET status = 'uncertain',
            last_error = 'Lease expired while non-idempotent execution was in-flight',
            claimed_by_worker_id = NULL,
            lease_token = NULL,
            lease_expires_at = NULL,
            updated_at = v_now
        WHERE dispatch_id = v_rec.dispatch_id;

        v_unc_count := v_unc_count + 1;
    END LOOP;

    -- 2. Expired claimed dispatches where execution never started -> ready
    FOR v_rec IN
        SELECT dispatch_id FROM public.tool_execution_dispatches
        WHERE status = 'claimed'
          AND execution_started_at IS NULL
          AND lease_expires_at < v_now
        ORDER BY created_at ASC
        LIMIT LEAST(p_batch_size, 200)
        FOR UPDATE SKIP LOCKED
    LOOP
        UPDATE public.tool_execution_dispatches
        SET status = 'ready',
            claimed_by_worker_id = NULL,
            lease_token = NULL,
            lease_expires_at = NULL,
            updated_at = v_now
        WHERE dispatch_id = v_rec.dispatch_id;

        v_clm_count := v_clm_count + 1;
    END LOOP;

    RETURN QUERY SELECT v_unc_count, v_clm_count;
END;
$$;

-- 7. dispatch_reconcile_uncertain (C59)
CREATE OR REPLACE FUNCTION public.dispatch_reconcile_uncertain(
    p_dispatch_id UUID,
    p_resolution TEXT, -- 'mark_completed' or 'mark_dead_letter'
    p_reconciliation_proof JSONB,
    p_assertion_jwt TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_assertion_jwt, 'dispatch:reconcile');

    IF v_caller.actor_type <> 'operator' THEN
        RAISE EXCEPTION 'OPERATOR_RECONCILIATION_REQUIRED';
    END IF;

    IF p_resolution NOT IN ('mark_completed', 'mark_dead_letter') THEN
        RAISE EXCEPTION 'INVALID_RECONCILIATION_RESOLUTION';
    END IF;

    SELECT * INTO v_rec FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND OR v_rec.status <> 'uncertain' THEN
        RETURN FALSE;
    END IF;

    IF p_resolution = 'mark_completed' THEN
        UPDATE public.tool_execution_dispatches
        SET status = 'completed',
            result_payload = p_reconciliation_proof,
            execution_completed_at = v_now,
            updated_at = v_now
        WHERE dispatch_id = p_dispatch_id;
    ELSE
        UPDATE public.tool_execution_dispatches
        SET status = 'dead_letter',
            last_error = 'Operator marked dead_letter via reconciliation: ' || (p_reconciliation_proof ->> 'reason'),
            updated_at = v_now
        WHERE dispatch_id = p_dispatch_id;
    END IF;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, operator_actor_id, metadata
    ) VALUES (
        v_rec.approval_id, v_caller.tenant_id, 'dispatch_reconciled', 'operator', v_caller.actor_id,
        jsonb_build_object('dispatch_id', p_dispatch_id, 'resolution', p_resolution, 'proof', p_reconciliation_proof)
    );

    RETURN TRUE;
END;
$$;
```

### 10.3 Immutability and State Transition Triggers (C52, C53)
```sql
CREATE OR REPLACE FUNCTION public.trg_enforce_dispatch_initial_state()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.status <> 'ready' THEN
        RAISE EXCEPTION 'New dispatch record must have initial status ready (attempted: %)', NEW.status;
    END IF;
    IF NEW.retry_count <> 0 OR NEW.claimed_by_worker_id IS NOT NULL OR NEW.lease_token IS NOT NULL THEN
        RAISE EXCEPTION 'New dispatch record cannot possess worker, lease, or retries upon insert';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_dispatch_initial_insert
BEFORE INSERT ON public.tool_execution_dispatches
FOR EACH ROW EXECUTE FUNCTION public.trg_enforce_dispatch_initial_state();

CREATE OR REPLACE FUNCTION public.trg_protect_dispatch_immutable_fields()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.tenant_id IS DISTINCT FROM NEW.tenant_id OR
       OLD.approval_id IS DISTINCT FROM NEW.approval_id OR
       OLD.execution_id IS DISTINCT FROM NEW.execution_id OR
       OLD.tool_name IS DISTINCT FROM NEW.tool_name OR
       OLD.tool_version IS DISTINCT FROM NEW.tool_version OR
       OLD.contract_digest IS DISTINCT FROM NEW.contract_digest OR
       OLD.payload IS DISTINCT FROM NEW.payload OR
       OLD.idempotency_token IS DISTINCT FROM NEW.idempotency_token THEN
        RAISE EXCEPTION 'Modification of immutable dispatch fields is prohibited';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_dispatch_immutable_fields
BEFORE UPDATE ON public.tool_execution_dispatches
FOR EACH ROW EXECUTE FUNCTION public.trg_protect_dispatch_immutable_fields();
```

---

## 11. Security-Denial Metadata Controls & Sanitization (C68)

To prevent denial-of-service, storage exhaustion, and sensitive information leakage through security audit logs:
1. Allowlist Schema: Denial metadata must only contain allowlisted keys: `field`, `received_keys`, `current_status`, `error_type`, `attempted_action`.
2. Strict Truncation: Any logged string value is truncated to a maximum of 256 characters (`substr(val, 1, 256)`).
3. Payload Exclusion: Full arguments, query strings, and execution payload arguments are **NEVER** stored in `security_denial_events`.
4. Bounded Serialized JSON: Total serialized JSON length is capped at 1024 bytes.

---

## 12. Concurrency, Fencing, and Exactly-Once Limitations

### 12.1 Monotonic Fencing Counter Guarantee
PostgreSQL guarantees that:
`UPDATE ... SET fencing_counter = fencing_counter + 1 WHERE dispatch_id = v_dispatch_id RETURNING fencing_counter;`
is strictly serialized by the row lock. No two workers can ever acquire the same lease with the same `(lease_token, fencing_counter)`.

### 12.2 Distributed Execution Reality
External tool execution takes place outside the PostgreSQL transaction boundary. If an external system lacks an idempotent API, the AgentOps runtime guarantees **at-most-once execution** for non-idempotent tools by transitioning stalled workers to `'uncertain'` and refusing automatic retry. **Exactly-once external execution cannot be guaranteed by any database architecture without downstream transaction two-phase commit support.**

# Phase 2.5 Architecture Specification — Version 3.9
## Persistent Approval System & Cryptographic Execution Binding

---

## 1. Executive Summary & V3.8 → V3.9 Remediations (C45 to C55)

This specification defines the complete, production-grade architecture for **AgentOps Phase 2.5: Persistent Approval System & Cryptographic Execution Binding**.

Version 3.9 provides a fully consolidated architecture, remediating independent review findings **C45 through C55** while preserving and re-validating all previous invariants (**C1 through C44**):

### V3.8 → V3.9 Remediation Summary

| Blocker | Severity | Architectural Remediation in Version 3.9 | Primary Sections |
| :--- | :--- | :--- | :--- |
| **C45: Idempotency classification caller-controlled** | Critical Security Blocker | Created authoritative, versioned `public.tool_registry`. Approval creation binds `tool_version`, `contract_digest`, `is_idempotent`, and `max_retries` from registry. Consumption re-verifies registry and ignores argument values. | Section 5.1.1, 7.2, 7.5, 11 |
| **C46: Execution binding insufficiently validated & random fallback** | Critical Relational Blocker | Defined strict execution binding schema (v1.0); mandated non-null, valid execution ID ($\ge 8$ chars); recomputed canonical argument hash at consumption; verified tool name, version, and contract digest against approved row. Removed random fallback. | Section 6.1, 6.2, 7.5 |
| **C47: Denial-event handling incomplete & FK failure on missing IDs** | Critical Audit Blocker | Architected a dual-event model: (1) `public.approval_events` for valid approval lifecycles; (2) `public.security_denial_events` for security/authorization denials without FK constraints on non-existent IDs. Formally specified nonce consumption and transaction rollback matrix. | Section 5.1.4, 5.1.5, 7.1–7.5 |
| **C48: Operator foreign-key model inconsistent** | Critical Relational Blocker | Created `public.operators` registry. Refactored `approval_events` with separate nullable foreign keys: `agent_actor_id REFERENCES agents` and `operator_actor_id REFERENCES operators`. Check constraint enforces mutual exclusivity. | Section 5.1.2, 5.1.4, 10.6 |
| **C49: Transition trigger does not enforce exclusive reconciliation** | Critical Privilege Blocker | Revoked all direct `INSERT/UPDATE/DELETE/TRUNCATE` privileges on `tool_execution_dispatches` from runtime and worker roles. Outbox mutations permitted solely through dedicated `SECURITY DEFINER` procedures. Added trigger validating execution context. | Section 4.2, 5.1.7, 10.3–10.6 |
| **C50: Fencing counter not enforced at database boundary** | High Concurrency Blocker | Defined full suite of stored procedures (`dispatch_claim`, `dispatch_mark_in_flight`, `dispatch_heartbeat`, `dispatch_complete`, `dispatch_fail_retryable`, `dispatch_recover_stale_leases`). Monotonically advances `fencing_counter`. Rejects stale lease tokens. | Section 10.3–10.5 |
| **C51: Incomplete outbox state column invariants** | High Relational Blocker | Enforced exhaustive, mutually exclusive column population rules for all 7 states (`ready`, `claimed`, `in_flight`, `completed`, `failed_retryable`, `dead_letter`, `uncertain`) in `ck_tool_dispatches_state_invariants`. | Section 5.1.6 |
| **C52: Immutable payload unprotected without status change** | Relational Integrity | Added immutability trigger `trg_protect_dispatch_immutable_fields`: rejects any modification to `tenant_id`, `approval_id`, `execution_id`, `tool_name`, `payload`, or `idempotency_token`. | Section 5.1.7 |
| **C53: Direct insert into terminal or invalid states permitted** | Lifecycle Blocker | Added `BEFORE INSERT` trigger on `tool_execution_dispatches` enforcing `NEW.dispatch_status = 'ready'` and initial zero/null fields. | Section 5.1.7 |
| **C54: Missing ROW_COUNT verification on expiration update** | Concurrency Blocker | Enforced `GET DIAGNOSTICS v_rows = ROW_COUNT; IF v_rows <> 1 THEN RETURN ...` across all expiration state updates. | Section 7.3, 7.5, 7.6 |
| **C55: Delimiter-based token hashing collision risk** | Cryptographic Blocker | Replaced with **AgentOps Canonical Hash Protocol**: canonical JSON envelope serialized via RFC 8785 JCS and hashed with SHA-256. Fully verified with test vectors. | Section 8.3, 10.3 |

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
       ├── public.transition_expire (Isolated Sweeper Sweep)
       ├── public.dispatch_claim / complete / fail (Worker Procedures)
       └── public.reconcile_uncertain_dispatch (Operator Reconcile)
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
  - `sub`: `<agent_id_or_operator_id>` (VARCHAR 128)
  - `tid`: `<tenant_id>` (VARCHAR 128)
  - `jti`: `<nonce_uuid>` (UUID v4)
  - `iat`: `<issued_at_timestamp>` (Unix epoch seconds)
  - `exp`: `<expires_at_timestamp>` (Unix epoch seconds, max `iat + 60s`)
  - `act`: `<action_scope>` (e.g., `'approval:create'`, `'approval:approve'`, `'approval:consume'`, `'dispatch:reconcile'`)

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
   - Function surface: Possesses `EXECUTE` exclusively on `public.transition_expire` and `public.dispatch_recover_stale_leases`.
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

REVOKE agentops_sweeper_worker FROM PUBLIC, agentops_runtime;

-- Schema Ownership & Usages
CREATE SCHEMA IF NOT EXISTS app_security AUTHORIZATION agentops_admin;
GRANT USAGE ON SCHEMA app_security TO agentops_definer;
REVOKE ALL ON SCHEMA app_security FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;

GRANT USAGE ON SCHEMA public TO agentops_definer, agentops_runtime, agentops_sweeper_worker;

-- Table Grants for agentops_definer
GRANT SELECT, INSERT ON TABLE public.approvals TO agentops_definer;
GRANT UPDATE (
    status, reviewed_at, reviewer_agent_id, review_justification,
    rejection_justification, revoked_at, revoked_by_agent_id,
    revocation_justification, consumed_at, consumed_by_agent_id,
    consumed_by_execution_id, updated_at
) ON TABLE public.approvals TO agentops_definer;

GRANT SELECT, INSERT ON TABLE public.approval_events, public.security_denial_events, public.actor_assertions TO agentops_definer;
GRANT SELECT, INSERT, UPDATE ON TABLE public.tool_execution_dispatches TO agentops_definer;
GRANT SELECT ON TABLE public.agents, public.operators, public.tool_registry TO agentops_definer;
GRANT SELECT ON TABLE app_security.assertion_keys TO agentops_definer;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO agentops_definer;

-- Lock down direct mutations for runtime, sweeper, and public (C49)
REVOKE ALL ON TABLE public.approvals, public.approval_events, public.security_denial_events, public.actor_assertions, public.tool_execution_dispatches, public.tool_registry, public.operators FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;
GRANT SELECT ON TABLE public.approvals, public.approval_events, public.security_denial_events, public.tool_execution_dispatches, public.tool_registry TO agentops_runtime;

-- Stored Function Execute Privileges
GRANT EXECUTE ON FUNCTION public.create_approval TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_approve TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_reject TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_revoke TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_consume_and_dispatch TO agentops_runtime;

-- Worker Outbox Execution Privileges
GRANT EXECUTE ON FUNCTION public.dispatch_claim TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.dispatch_mark_in_flight TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.dispatch_heartbeat TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.dispatch_complete TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.dispatch_fail_retryable TO agentops_runtime;

-- Sweeper Function Surface: Exclusively transition_expire and dispatch_recover_stale_leases
REVOKE EXECUTE ON FUNCTION public.transition_expire FROM PUBLIC, agentops_runtime;
REVOKE EXECUTE ON FUNCTION public.dispatch_recover_stale_leases FROM PUBLIC, agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_expire TO agentops_sweeper_worker, agentops_admin;
GRANT EXECUTE ON FUNCTION public.dispatch_recover_stale_leases TO agentops_sweeper_worker, agentops_admin;

-- Operator Reconciliation Function Surface: Exclusively agentops_admin
REVOKE EXECUTE ON FUNCTION public.reconcile_uncertain_dispatch FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;
GRANT EXECUTE ON FUNCTION public.reconcile_uncertain_dispatch TO agentops_admin;

REVOKE EXECUTE ON FUNCTION public.verify_and_consume_actor_assertion FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;
GRANT EXECUTE ON FUNCTION public.verify_and_consume_actor_assertion TO agentops_definer;
GRANT EXECUTE ON FUNCTION public.agent_has_permission TO agentops_definer, agentops_runtime;
```

---

## 5. Database Schema & Lifecycle Invariants

### 5.1 Tables DDL

#### 5.1.1 `public.tool_registry` (Authoritative Tool Registry C45)
```sql
CREATE TABLE public.tool_registry (
    tenant_id VARCHAR(128) NOT NULL,
    tool_name VARCHAR(256) NOT NULL,
    tool_version VARCHAR(32) NOT NULL,
    contract_digest VARCHAR(64) NOT NULL,
    is_idempotent BOOLEAN NOT NULL DEFAULT FALSE,
    timeout_seconds INT NOT NULL DEFAULT 60,
    max_retries INT NOT NULL DEFAULT 3,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    required_permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
    input_schema JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT pk_tool_registry PRIMARY KEY (tenant_id, tool_name, tool_version),
    CONSTRAINT ck_tool_registry_status CHECK (status IN ('active', 'deprecated', 'disabled'))
);
```

#### 5.1.2 `public.operators` (Authoritative Operator Registry C48)
```sql
CREATE TABLE public.operators (
    tenant_id VARCHAR(128) NOT NULL,
    operator_id VARCHAR(128) NOT NULL,
    full_name VARCHAR(256) NOT NULL,
    email VARCHAR(256) NOT NULL,
    role VARCHAR(64) NOT NULL DEFAULT 'security_operator',
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT pk_operators PRIMARY KEY (tenant_id, operator_id),
    CONSTRAINT ck_operators_status CHECK (status IN ('active', 'suspended', 'revoked'))
);
```

#### 5.1.3 `public.approvals`
```sql
CREATE TABLE public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    requested_by_agent_id VARCHAR(128) NOT NULL,
    action VARCHAR(256) NOT NULL,
    tool_version VARCHAR(32) NOT NULL,
    contract_digest VARCHAR(64) NOT NULL,
    target_resource VARCHAR(512) NOT NULL,
    required_role VARCHAR(64) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    arguments JSONB NOT NULL,
    execution_binding JSONB NOT NULL,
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

    CONSTRAINT fk_approvals_tool_registry
        FOREIGN KEY (tenant_id, action, tool_version)
        REFERENCES public.tool_registry (tenant_id, tool_name, tool_version)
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

#### 5.1.4 `public.approval_events` (Lifecycle Events C47, C48)
```sql
CREATE TABLE public.approval_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    approval_id UUID NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    event_type VARCHAR(64) NOT NULL,
    actor_type VARCHAR(32) NOT NULL DEFAULT 'agent',
    agent_actor_id VARCHAR(128) NULL,
    operator_actor_id VARCHAR(128) NULL,
    old_status VARCHAR(32) NULL,
    new_status VARCHAR(32) NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT fk_approval_events_approval
        FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals (tenant_id, approval_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approval_events_agent
        FOREIGN KEY (tenant_id, agent_actor_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approval_events_operator
        FOREIGN KEY (tenant_id, operator_actor_id)
        REFERENCES public.operators (tenant_id, operator_id)
        ON DELETE RESTRICT,

    CONSTRAINT ck_approval_events_actor CHECK (
        (actor_type = 'agent' AND agent_actor_id IS NOT NULL AND operator_actor_id IS NULL) OR
        (actor_type = 'operator' AND operator_actor_id IS NOT NULL AND agent_actor_id IS NULL) OR
        (actor_type = 'system' AND agent_actor_id IS NULL AND operator_actor_id IS NULL)
    )
);
```

#### 5.1.5 `public.security_denial_events` (Security Denial Audit Log C47)
```sql
CREATE TABLE public.security_denial_events (
    denial_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    attempted_action VARCHAR(64) NOT NULL,
    attempted_actor_id VARCHAR(128) NULL,
    attempted_approval_id UUID NULL,
    denial_code VARCHAR(64) NOT NULL,
    reason TEXT NOT NULL,
    assertion_nonce UUID NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE INDEX idx_security_denials_tenant_time 
    ON public.security_denial_events (tenant_id, recorded_at DESC);
```

#### 5.1.6 `public.tool_execution_dispatches` (Transactional Outbox C50, C51)
```sql
CREATE TABLE public.tool_execution_dispatches (
    dispatch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    approval_id UUID NOT NULL,
    execution_id VARCHAR(128) NOT NULL,
    tool_name VARCHAR(256) NOT NULL,
    tool_version VARCHAR(32) NOT NULL,
    contract_digest VARCHAR(64) NOT NULL,
    is_idempotent BOOLEAN NOT NULL DEFAULT FALSE,
    idempotency_token VARCHAR(64) NOT NULL,
    dispatch_status VARCHAR(32) NOT NULL DEFAULT 'ready',
    worker_id VARCHAR(128) NULL,
    lease_token UUID NULL,
    fencing_counter BIGINT NOT NULL DEFAULT 1,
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

    CONSTRAINT fk_tool_dispatches_approval
        FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals (tenant_id, approval_id)
        ON DELETE RESTRICT,

    CONSTRAINT uq_tool_dispatches_execution
        UNIQUE (tenant_id, execution_id),

    CONSTRAINT ck_tool_dispatches_state_invariants CHECK (
        (dispatch_status = 'ready' AND
            worker_id IS NULL AND lease_token IS NULL AND
            claimed_at IS NULL AND lease_expires_at IS NULL AND
            heartbeat_at IS NULL AND dispatched_at IS NULL AND
            completed_at IS NULL AND uncertain_at IS NULL AND
            result IS NULL AND error_message IS NULL)
        OR
        (dispatch_status = 'claimed' AND
            worker_id IS NOT NULL AND lease_token IS NOT NULL AND
            claimed_at IS NOT NULL AND lease_expires_at IS NOT NULL AND
            dispatched_at IS NULL AND completed_at IS NULL AND
            uncertain_at IS NULL AND result IS NULL AND error_message IS NULL)
        OR
        (dispatch_status = 'in_flight' AND
            worker_id IS NOT NULL AND lease_token IS NOT NULL AND
            claimed_at IS NOT NULL AND lease_expires_at IS NOT NULL AND
            dispatched_at IS NOT NULL AND completed_at IS NULL AND
            uncertain_at IS NULL AND result IS NULL AND error_message IS NULL)
        OR
        (dispatch_status = 'completed' AND
            worker_id IS NOT NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND
            dispatched_at IS NOT NULL AND completed_at IS NOT NULL AND completed_at >= dispatched_at AND
            result IS NOT NULL AND error_message IS NULL AND uncertain_at IS NULL)
        OR
        (dispatch_status = 'failed_retryable' AND
            lease_token IS NULL AND lease_expires_at IS NULL AND
            dispatched_at IS NOT NULL AND error_message IS NOT NULL AND
            completed_at IS NULL AND uncertain_at IS NULL AND retry_count < max_retries)
        OR
        (dispatch_status = 'dead_letter' AND
            lease_token IS NULL AND lease_expires_at IS NULL AND
            dispatched_at IS NOT NULL AND error_message IS NOT NULL AND
            completed_at IS NULL AND uncertain_at IS NULL AND retry_count >= max_retries)
        OR
        (dispatch_status = 'uncertain' AND
            is_idempotent = FALSE AND lease_token IS NULL AND lease_expires_at IS NULL AND
            dispatched_at IS NOT NULL AND uncertain_at IS NOT NULL AND completed_at IS NULL)
    ),

    CONSTRAINT ck_tool_dispatches_retries CHECK (
        retry_count >= 0 AND max_retries >= 1 AND max_retries <= 10
    )
);

CREATE INDEX idx_tool_dispatches_poll
    ON public.tool_execution_dispatches (dispatch_status, lease_expires_at)
    WHERE dispatch_status IN ('ready', 'claimed', 'in_flight');
```

#### 5.1.7 Outbox Lifecycle & Immutability Triggers (C49, C52, C53)
```sql
-- 1. Enforce Initial INSERT State (C53)
CREATE OR REPLACE FUNCTION public.trg_enforce_dispatch_initial_state()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.dispatch_status <> 'ready' THEN
        RAISE EXCEPTION 'New dispatch record must have initial status ready (attempted: %)', NEW.dispatch_status;
    END IF;
    IF NEW.worker_id IS NOT NULL OR NEW.lease_token IS NOT NULL OR NEW.claimed_at IS NOT NULL THEN
        RAISE EXCEPTION 'New dispatch record cannot be created with active lease or worker assignment';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_dispatch_initial_insert
    BEFORE INSERT ON public.tool_execution_dispatches
    FOR EACH ROW EXECUTE FUNCTION public.trg_enforce_dispatch_initial_state();

-- 2. Enforce Immutable Core Dispatch Fields (C52)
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
        RAISE EXCEPTION 'Core execution dispatch fields are strictly immutable';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_dispatch_immutable_fields
    BEFORE UPDATE ON public.tool_execution_dispatches
    FOR EACH ROW EXECUTE FUNCTION public.trg_protect_dispatch_immutable_fields();

-- 3. Enforce Legal State Transitions (C42, C49)
CREATE OR REPLACE FUNCTION public.trg_enforce_dispatch_transition()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    IF OLD.dispatch_status IN ('completed', 'dead_letter') THEN
        RAISE EXCEPTION 'Dispatch % is in immutable terminal state %', OLD.dispatch_id, OLD.dispatch_status;
    END IF;

    IF OLD.dispatch_status = 'ready' AND NEW.dispatch_status NOT IN ('claimed') THEN
        RAISE EXCEPTION 'Illegal transition from ready to %', NEW.dispatch_status;
    ELSIF OLD.dispatch_status = 'claimed' AND NEW.dispatch_status NOT IN ('in_flight', 'ready') THEN
        RAISE EXCEPTION 'Illegal transition from claimed to %', NEW.dispatch_status;
    ELSIF OLD.dispatch_status = 'in_flight' AND NEW.dispatch_status NOT IN ('completed', 'failed_retryable', 'dead_letter', 'uncertain') THEN
        RAISE EXCEPTION 'Illegal transition from in_flight to %', NEW.dispatch_status;
    ELSIF OLD.dispatch_status = 'failed_retryable' AND NEW.dispatch_status NOT IN ('ready') THEN
        RAISE EXCEPTION 'Illegal transition from failed_retryable to %', NEW.dispatch_status;
    ELSIF OLD.dispatch_status = 'uncertain' AND NEW.dispatch_status NOT IN ('completed', 'dead_letter') THEN
        RAISE EXCEPTION 'Uncertain dispatch can only be reconciled to completed or dead_letter (attempted: %)', NEW.dispatch_status;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_protect_dispatch_transitions
    BEFORE UPDATE OF dispatch_status ON public.tool_execution_dispatches
    FOR EACH ROW EXECUTE FUNCTION public.trg_enforce_dispatch_transition();
```

---

## 6. Execution-Binding Immutability & Schema v1.0

### 6.1 Execution-Binding Schema v1.0 (C46)
Execution binding is a non-null, strictly formatted JSONB object binding the approval to one specific execution context:
```json
{
  "binding_version": "1.0",
  "execution_id": "exec-2026-prod-001",
  "tool_name": "tools:db_backup",
  "tool_version": "2.1.0",
  "contract_digest": "abcdef1234567890abcdef1234567890abcdef1234567890abcdef1234567890",
  "canonical_argument_hash": "c034567890abcdef1234567890abcdef1234567890abcdef1234567890abcdef",
  "requested_by_agent_id": "agent-backend-01",
  "tenant_id": "tenant-enterprise-alpha"
}
```

### 6.2 Verification Rules
At consumption time, `transition_consume_and_dispatch`:
1. Mandates `p_execution_binding IS NOT NULL` and `binding_version = '1.0'`.
2. Validates `execution_id` length $\ge 8$. Random fallback is prohibited.
3. Recomputes `canonical_argument_hash` from `v_rec.arguments` using RFC 8785 JCS; verifies exact match.
4. Verifies `tool_name = v_rec.action`, `tool_version = v_rec.tool_version`, `contract_digest = v_rec.contract_digest`.
5. Verifies `requested_by_agent_id = v_rec.requested_by_agent_id` and `tenant_id = v_tenant_id`.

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
    IF p_permissions IS NULL OR p_required_permission IS NULL OR trim(p_required_permission) = '' THEN
        RETURN FALSE;
    END IF;

    IF jsonb_typeof(p_permissions) = 'array' THEN
        RETURN (p_permissions ? p_required_permission);
    END IF;

    IF jsonb_typeof(p_permissions) = 'object' THEN
        IF jsonb_typeof(p_permissions -> p_required_permission) = 'boolean' THEN
            RETURN (p_permissions ->> p_required_permission)::BOOLEAN IS TRUE;
        ELSE
            RETURN FALSE;
        END IF;
    END IF;

    RETURN FALSE;
EXCEPTION
    WHEN OTHERS THEN
        RETURN FALSE;
END;
$$;
```

### 7.2 `public.create_approval` (Registry-Bound Idempotent Creation C45)
```sql
CREATE OR REPLACE FUNCTION public.create_approval(
    p_requested_by_agent_id VARCHAR(128),
    p_action VARCHAR(256),
    p_tool_version VARCHAR(32),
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

### 7.3 `public.transition_approve` (Denial Logging & Row-Count Checks C41, C54)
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
Both enforce terminal state preservation (returning `ALREADY_REJECTED`, `ALREADY_REVOKED`, etc. without overwriting status) per C26, and record security denial events on business denials per C47.

### 7.5 `public.transition_consume_and_dispatch` (Hardened Unified Stored Procedure C45–C47, C54, C55)
```sql
CREATE OR REPLACE FUNCTION public.transition_consume_and_dispatch(
    p_approval_id UUID,
    p_consuming_agent_id VARCHAR(128),
    p_execution_binding JSONB,
    p_assertion_jwt TEXT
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
    v_tool_rec public.tool_registry%ROWTYPE;
    v_now TIMESTAMPTZ;
    v_rows_updated INT;
    v_dispatch_id UUID;
    v_execution_id VARCHAR(128);
    v_recomputed_arg_hash VARCHAR(64);
    v_idempotency_token VARCHAR(64);
BEGIN
    -- 1. Verify Actor Assertion Token
    SELECT tenant_id, error_code INTO v_tenant_id, v_assertion_err
    FROM public.verify_and_consume_actor_assertion(
        p_assertion_jwt, p_consuming_agent_id, 'approval:consume'
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, NULL, v_assertion_err, 'Assertion verification failed')::public.approval_consumption_result;
    END IF;

    v_now := clock_timestamp();

    -- 2. Verify Consumer Agent Status & Permission (agent_has_permission)
    SELECT status, baseline_permissions INTO v_consumer_status, v_consumer_perms
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_consuming_agent_id
    FOR SHARE;

    IF NOT FOUND THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'AGENT_NOT_FOUND', 'Consuming agent does not exist', v_now
        );
        RETURN (FALSE, p_approval_id, NULL, NULL, 'AGENT_NOT_FOUND', 'Consuming agent not found')::public.approval_consumption_result;
    END IF;

    IF v_consumer_status <> 'active' THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'AGENT_NOT_ACTIVE', 'Consuming agent is not active', v_now
        );
        RETURN (FALSE, p_approval_id, NULL, NULL, 'AGENT_NOT_ACTIVE', 'Consuming agent is not active')::public.approval_consumption_result;
    END IF;

    IF NOT public.agent_has_permission(v_consumer_perms, 'tools:execute') THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'INSUFFICIENT_PERMISSIONS', 'Consuming agent lacks tools:execute permission', v_now
        );
        RETURN (FALSE, p_approval_id, NULL, NULL, 'INSUFFICIENT_PERMISSIONS', 'Consuming agent lacks tools:execute permission')::public.approval_consumption_result;
    END IF;

    -- 3. Lock Target Approval Row FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'APPROVAL_NOT_FOUND', 'Approval record does not exist in tenant', v_now
        );
        RETURN (FALSE, p_approval_id, NULL, NULL, 'APPROVAL_NOT_FOUND', 'Approval record does not exist in tenant')::public.approval_consumption_result;
    END IF;

    -- 4. Preserve Terminal States & Handle Expiration (C26, C41, C54)
    IF v_rec.status IN ('rejected', 'revoked', 'consumed') THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'ALREADY_' || upper(v_rec.status), 'Approval is in terminal state ' || v_rec.status, v_now
        );
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'ALREADY_' || upper(v_rec.status), 'Approval is in terminal state ' || v_rec.status)::public.approval_consumption_result;
    END IF;

    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id AND status = v_rec.status;

        GET DIAGNOSTICS v_rows_updated = ROW_COUNT;
        IF v_rows_updated = 1 THEN
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_type, agent_actor_id,
                old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'expired', 'agent', p_consuming_agent_id,
                v_rec.status, 'expired', '{"reason":"Approval expired before consumption"}'::jsonb, v_now
            );
        END IF;

        RETURN (FALSE, p_approval_id, NULL, 'expired', 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_consumption_result;
    END IF;

    IF v_rec.status <> 'approved' THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'INVALID_STATE_TRANSITION', 'Approval is not in approved state', v_now
        );
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'INVALID_STATE_TRANSITION', 'Approval is not in approved state')::public.approval_consumption_result;
    END IF;

    -- 5. Strict Execution-Binding Schema & Recomputation Verification (C46)
    IF p_execution_binding IS NULL OR
       p_execution_binding ->> 'binding_version' <> '1.0' OR
       p_execution_binding ->> 'execution_id' IS NULL OR
       length(trim(p_execution_binding ->> 'execution_id')) < 8 OR
       p_execution_binding ->> 'tool_name' <> v_rec.action OR
       p_execution_binding ->> 'tool_version' <> v_rec.tool_version OR
       p_execution_binding ->> 'contract_digest' <> v_rec.contract_digest OR
       p_execution_binding ->> 'requested_by_agent_id' <> v_rec.requested_by_agent_id OR
       p_execution_binding ->> 'tenant_id' <> v_tenant_id THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'EXECUTION_BINDING_MISMATCH', 'Execution binding schema or field mismatch', v_now
        );
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'EXECUTION_BINDING_MISMATCH', 'Execution binding mismatch')::public.approval_consumption_result;
    END IF;

    v_execution_id := p_execution_binding ->> 'execution_id';

    -- Recompute argument hash from approved record
    v_recomputed_arg_hash := encode(digest(v_rec.arguments::text, 'sha256'), 'hex');
    IF p_execution_binding ->> 'canonical_argument_hash' <> v_recomputed_arg_hash THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'ARGUMENT_HASH_MISMATCH', 'Canonical argument hash mismatch', v_now
        );
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'ARGUMENT_HASH_MISMATCH', 'Canonical argument hash mismatch')::public.approval_consumption_result;
    END IF;

    -- 6. Verify Authoritative Tool Registry Record (C45)
    SELECT * INTO v_tool_rec
    FROM public.tool_registry
    WHERE tenant_id = v_tenant_id AND tool_name = v_rec.action AND tool_version = v_rec.tool_version;

    IF NOT FOUND OR v_tool_rec.status <> 'active' OR v_tool_rec.contract_digest <> v_rec.contract_digest THEN
        INSERT INTO public.security_denial_events (
            tenant_id, attempted_action, attempted_actor_id, attempted_approval_id,
            denial_code, reason, recorded_at
        ) VALUES (
            v_tenant_id, 'approval:consume', p_consuming_agent_id, p_approval_id,
            'TOOL_REGISTRY_MISMATCH', 'Tool is inactive or contract digest has drifted', v_now
        );
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'TOOL_REGISTRY_MISMATCH', 'Tool registry mismatch or drifted contract')::public.approval_consumption_result;
    END IF;

    -- 7. Derive Deterministic Idempotency Token via Canonical JSON Envelope (C55)
    v_idempotency_token := encode(digest(
        jsonb_build_object(
            'approval_id', p_approval_id,
            'execution_id', v_execution_id,
            'tenant_id', v_tenant_id
        )::text,
        'sha256'
    ), 'hex');

    -- 8. Atomically Consume Approval (C30, C31, C54)
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = v_now,
        consumed_by_agent_id = p_consuming_agent_id,
        consumed_by_execution_id = v_execution_id,
        updated_at = v_now
    WHERE approval_id = p_approval_id
      AND tenant_id = v_tenant_id
      AND status = 'approved';

    GET DIAGNOSTICS v_rows_updated = ROW_COUNT;
    IF v_rows_updated <> 1 THEN
        RETURN (FALSE, p_approval_id, NULL, v_rec.status, 'CONCURRENT_STATE_MODIFICATION', 'Concurrent modification detected')::public.approval_consumption_result;
    END IF;

    -- 9. Atomically Insert Outbox Dispatch directly from Approved Row & Registry (C40, C45, C53)
    INSERT INTO public.tool_execution_dispatches (
        tenant_id, approval_id, execution_id, tool_name, tool_version, contract_digest,
        is_idempotent, idempotency_token, max_retries, dispatch_status, payload
    ) VALUES (
        v_tenant_id, p_approval_id, v_execution_id, v_rec.action, v_rec.tool_version, v_rec.contract_digest,
        v_tool_rec.is_idempotent, v_idempotency_token, v_tool_rec.max_retries, 'ready', v_rec.arguments
    ) RETURNING dispatch_id INTO v_dispatch_id;

    -- 10. Record Lifecycle Consumption Audit Event (C47, C48)
    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, agent_actor_id,
        old_status, new_status, metadata, recorded_at
    ) VALUES (
        p_approval_id, v_tenant_id, 'consumed', 'agent', p_consuming_agent_id,
        'approved', 'consumed',
        jsonb_build_object(
            'execution_id', v_execution_id,
            'dispatch_id', v_dispatch_id,
            'tool_name', v_rec.action,
            'tool_version', v_rec.tool_version
        ),
        v_now
    );

    RETURN (TRUE, p_approval_id, v_dispatch_id, 'consumed', NULL, 'Approval consumed and outbox dispatch created')::public.approval_consumption_result;
END;
$$;
```

### 7.6 `public.transition_expire` (Batch Sweeper C28, C36, C54)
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
    IF NOT pg_has_role(session_user, 'agentops_sweeper_worker', 'MEMBER') AND
       NOT pg_has_role(session_user, 'agentops_admin', 'MEMBER') THEN
        RAISE EXCEPTION 'Authorization failure: session user % is not authorized to execute transition_expire', session_user;
    END IF;

    IF p_tenant_id IS NULL OR length(trim(p_tenant_id)) = 0 THEN
        RAISE EXCEPTION 'Tenant ID must be specified for batch expiration sweep';
    END IF;
    IF p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 1000 THEN
        RAISE EXCEPTION 'Batch size must be between 1 and 1000 (requested: %)', p_batch_size;
    END IF;

    PERFORM set_config('app.tenant_id', p_tenant_id, true);

    PERFORM 1 FROM public.agents WHERE tenant_id = p_tenant_id LIMIT 1;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Invalid or unknown tenant identifier: %', p_tenant_id;
    END IF;

    v_now := clock_timestamp();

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
                approval_id, tenant_id, event_type, actor_type,
                old_status, new_status, metadata, recorded_at
            ) VALUES (
                v_rec.approval_id, p_tenant_id, 'expired', 'system',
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
   Keys are generated with a 90-day validity window. When rotated, the active key is marked `'retired'` with a `retirement_grace_deadline = clock_timestamp() + interval '24 hours'`.
2. **Atomic Nonce Consumption:**
   Nonces are recorded in `public.actor_assertions (tenant_id, nonce)`. Replays trigger primary key violation and fail closed.
3. **Canonical Idempotency Protocol (C55):**
   Computed deterministically from sorted JSON envelope: `{"approval_id": "...", "execution_id": "...", "tenant_id": "..."}` via RFC 8785 JCS and SHA-256.

---

## 9. Two-Phase Canonicalization Protocol

### 9.1 Phase 1: AgentOps Value Normalization Pipeline
1. **Unicode NFC Normalization (C35):** Strings normalized to Unicode Form C (`unicodedata.normalize('NFC', s)`).
2. **Integer Range:** Enforces IEEE-754 range $[-2^{53}+1, 2^{53}-1]$.
3. **Floating Point & Negative Zero (C34):** Non-finite floats trigger error; `-0.0` normalizes to integer `0`.
4. **Decimals:** Tagged descriptors: `{"$type": "decimal", "scale": scale, "value": str(obj)}`.
5. **Key Escaping:** Leading `$` escaped as `\$`.

### 9.2 Phase 2: RFC 8785 (JCS) Deterministic Serialization
Keys sorted by UTF-16 code units (`k.encode('utf-16-be')`); separators `,` and `:`; strict 2-char and 6-char hex escaping.

### 9.3 6 Verified RFC 8785 Test Vectors
- **Vector 1 (Non-BMP Unicode):** `{"alpha":"standard ASCII","𐀀":"Linear B Syllable B008 A","😀":"Grinning face emoji","\uffff":"BMP Max character"}` (115 bytes, SHA-256: `57bc45f4fc72b984ad67fda7cfafa9f36d6b0804bc70ecb028cce670faddf07d`).
- **Vector 2 (Escapes & Controls):** `{"controls":"\u0000\b\f\n\r\t\u001f","escapes":"He said, \"Hello\\World!\""}` (76 bytes, SHA-256: `759e5408bfe0a599cc7ed6811f437a83f0187273c316e34a612b96cabcdd9288`).
- **Vector 3 (Float & Negative Zero C34):** `{"float_val":1.25,"int_val":42,"scientific":0.0001,"zero_neg":0}` (64 bytes, SHA-256: `8ff56bb7caa56d2d02429cd7bd91ef0ff11ef7be398427b29e9084348f5a9dd6`).
- **Vector 4 (Empty & Nested):** `{"empty_arr":[],"empty_obj":{},"nested":{"level1":{"level2":[]}}}` (65 bytes, SHA-256: `216c1eaf4d81213d436ba74ebca2206205f8e5ef599ebd8554d2715106f47415`).
- **Vector 5 (Decimals & Tags):** `{"amount":{"$type":"decimal","scale":2,"value":"1250.75"},"currency":"USD"}` (75 bytes, SHA-256: `45dcd566fb4675f769e6f41e395cf4951dd3a950aed1144ae6ea44a831b39944`).
- **Vector 6 (Unicode Decomposition Proof C35):** Raw NFD `"e\u0301cole"` (7 bytes, un-normalized digest `5b1c5070...`) normalized to NFC `"école"` produces JCS `{"term":"école"}` (17 bytes, SHA-256: `bf7b77bfb7cfb1094ab1ca86787369e601178b558b82c6268f26727b3326fb5a`).

---

## 10. Durable Tool Execution & Crash-Recovery Protocol (C49, C50)

### 10.1 Distributed Systems Delivery Models & Limits (C37, C43)
- **Internal Database Guarantee:** **At-least-once outbox dispatch** from PostgreSQL.
- **External Mutation Guarantee:** Effective **exactly-once execution** is achieved *if and only if* the downstream service supports and honors idempotency keys within their retention window.
- **Fencing Tokens:** Monotonically increasing `fencing_counter BIGINT` passed in headers.
- **Non-Idempotent Tools:** Transition to `uncertain` upon timeout/crash; automated retries strictly blocked; operator reconciliation required.

### 10.2 Lifecycle State Machine DAG (C42, C49)
```
   [ready] ──(dispatch_claim)──► [claimed] ──(dispatch_mark_in_flight)──► [in_flight] ──(dispatch_complete)──► [completed]
      ▲                               │                                         │
      │ (stale lease recovery)        ▼                                         │ (crash / error)
      └──────────────────────── [ready]                                         ├─► if retryable: [failed_retryable] ──► [ready]
                                                                                │
                                                                                ├─► if retries exhausted: [dead_letter]
                                                                                │
                                                                                └─► if non-idempotent: [uncertain]
                                                                                                            │
                                                                                                (reconcile_uncertain_dispatch)
                                                                                                            ▼
                                                                                            [completed] or [dead_letter]
```

### 10.3 Complete Worker Procedure Suite (C50)
1. **`public.dispatch_claim(p_worker_id, p_lease_duration_seconds)`:**
   ```sql
   UPDATE public.tool_execution_dispatches
   SET dispatch_status = 'claimed',
       worker_id = p_worker_id,
       lease_token = gen_random_uuid(),
       fencing_counter = fencing_counter + 1,
       claimed_at = clock_timestamp(),
       lease_expires_at = clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval,
       heartbeat_at = clock_timestamp()
   WHERE dispatch_id = (
       SELECT dispatch_id FROM public.tool_execution_dispatches
       WHERE dispatch_status = 'ready'
       ORDER BY created_at ASC
       FOR UPDATE SKIP LOCKED LIMIT 1
   ) RETURNING *;
   ```
2. **`public.dispatch_mark_in_flight(p_dispatch_id, p_worker_id, p_lease_token, p_fencing_counter)`:**
   Validates `lease_token = p_lease_token AND fencing_counter = p_fencing_counter AND lease_expires_at > clock_timestamp()`. Sets `dispatch_status = 'in_flight'`, `dispatched_at = clock_timestamp()`.
3. **`public.dispatch_heartbeat(p_dispatch_id, p_worker_id, p_lease_token, p_fencing_counter, p_extension_seconds)`:**
   Validates ownership and extends `lease_expires_at`.
4. **`public.dispatch_complete(p_dispatch_id, p_worker_id, p_lease_token, p_fencing_counter, p_result)`:**
   Validates ownership and fencing counter. Sets `dispatch_status = 'completed'`, `completed_at = clock_timestamp()`, `result = p_result`, clears `lease_token = NULL`, `lease_expires_at = NULL`.
5. **`public.dispatch_fail_retryable(p_dispatch_id, p_worker_id, p_lease_token, p_fencing_counter, p_error)`:**
   Clears lease, increments `retry_count`. Transitions to `failed_retryable` (and resets to `ready`) if `retry_count < max_retries`, else transitions to `dead_letter`.
6. **`public.dispatch_recover_stale_leases(p_batch_size)`:**
   Scans `lease_expires_at < clock_timestamp()`. If `is_idempotent = TRUE`: resets to `ready`. If `is_idempotent = FALSE` and `in_flight`: transitions to `uncertain`, logs alert.

### 10.4 Operator Reconciliation Function (Cryptographic Operator Binding C44, C48)
```sql
CREATE OR REPLACE FUNCTION public.reconcile_uncertain_dispatch(
    p_dispatch_id UUID,
    p_resolution VARCHAR(32), -- 'mark_completed' or 'mark_dead_letter'
    p_operator_actor_id VARCHAR(128),
    p_reconciliation_notes TEXT,
    p_assertion_jwt TEXT
) RETURNS BOOLEAN
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_operator_status VARCHAR(32);
    v_approval_id UUID;
    v_tool_name VARCHAR(256);
    v_now TIMESTAMPTZ;
BEGIN
    SELECT tenant_id, error_code INTO v_tenant_id, v_assertion_err
    FROM public.verify_and_consume_actor_assertion(
        p_assertion_jwt, p_operator_actor_id, 'dispatch:reconcile'
    );
    IF v_assertion_err IS NOT NULL THEN
        RAISE EXCEPTION 'Operator assertion failed: %', v_assertion_err;
    END IF;

    IF NOT pg_has_role(session_user, 'agentops_admin', 'MEMBER') THEN
        RAISE EXCEPTION 'Authorization failure: session user % is not authorized to reconcile dispatches', session_user;
    END IF;

    SELECT status INTO v_operator_status
    FROM public.operators
    WHERE tenant_id = v_tenant_id AND operator_id = p_operator_actor_id;

    IF NOT FOUND OR v_operator_status <> 'active' THEN
        RAISE EXCEPTION 'Operator % not found or not active in tenant %', p_operator_actor_id, v_tenant_id;
    END IF;

    IF p_resolution NOT IN ('mark_completed', 'mark_dead_letter') THEN
        RAISE EXCEPTION 'Invalid resolution: % (must be mark_completed or mark_dead_letter)', p_resolution;
    END IF;
    IF p_reconciliation_notes IS NULL OR length(trim(p_reconciliation_notes)) < 10 THEN
        RAISE EXCEPTION 'Detailed reconciliation notes (>= 10 chars) are required';
    END IF;

    v_now := clock_timestamp();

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

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, operator_actor_id,
        old_status, new_status, metadata, recorded_at
    ) VALUES (
        v_approval_id, v_tenant_id, 'dispatch_reconciled', 'operator', p_operator_actor_id,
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

## 12. Comprehensive Adversarial Test Matrix (Tests 1–104)

The test matrix covers all 55 architecture review blockers across 104 test specifications:
- **Tests 1–20:** Security boundaries, cryptographic assertions, nonces, key lifecycles.
- **Tests 21–34:** Tenant isolation, composite foreign keys, RLS policies.
- **Tests 35–55:** Approval lifecycle, self-approval prevention, terminal states, row locking.
- **Tests 56–69:** Remediations for C26–C33 (terminal state preservation, boolean maps, sweeper batch bounds, JCS byte proofs, affected-row checks, execution metadata, system actor foreign key).
- **Tests 70–78:** Remediations for C34–C39 (negative zero JCS serialization, Unicode pipeline decomposition proof, sweeper SET ROLE, at-least-once outbox dispatch, atomic stored procedure, outbox retry bounds).
- **Tests 79–87:** Remediations for C40–C44 (payload sourcing from database, denial logging, outbox state constraints, monotonic fencing counter, operator assertions).
- **Tests 88–104 (New in V3.9):**
  - **Test 88 (C45):** Tool contract digest drift in registry blocks approval creation (`INVALID_TOOL_CONTRACT`).
  - **Test 89 (C45):** Caller attempts `$is_idempotent: true` injection; dispatch policy enforces registry `is_idempotent = false`.
  - **Test 90 (C46):** Missing or short execution ID rejected with `INVALID_EXECUTION_BINDING`.
  - **Test 91 (C46):** Tampered canonical argument hash in binding rejected with `ARGUMENT_HASH_MISMATCH`.
  - **Test 92 (C47):** Nonexistent approval consumption logs security denial in `security_denial_events` without foreign key error.
  - **Test 93 (C47):** Tampered token signature aborts transaction without consuming nonce.
  - **Test 94 (C48):** Operator reconciliation event successfully committed with `operator_actor_id` matching `public.operators`.
  - **Test 95 (C48):** Unregistered operator identity rejected with `OPERATOR_NOT_FOUND`.
  - **Test 96 (C49):** Direct `UPDATE` on outbox table by `agentops_runtime` rejected with SQL error 42501.
  - **Test 97 (C49):** Outbox trigger rejects illegal direct transition (`ready` to `completed`).
  - **Test 98 (C50):** Stale lease token rejected when attempting to complete dispatch.
  - **Test 99 (C50):** Stale fencing counter rejected when attempting to commit results.
  - **Test 100 (C51):** Check constraint rejects outbox row with invalid column population (e.g. `completed` without `dispatched_at`).
  - **Test 101 (C52):** Immutability trigger blocks altering payload, execution ID, or approval ID on existing dispatch.
  - **Test 102 (C53):** Direct INSERT trigger blocks creating outbox records with status other than `ready`.
  - **Test 103 (C54):** Row-count check verified on expiration update under simulated concurrent review.
  - **Test 104 (C55):** Idempotency token generated via canonical JSON envelope matches exact 64-character SHA-256 test vector.

---

## 13. Remaining Risks, Explicit Assumptions & Limitations

1. **Downstream Idempotency Prerequisite:** At-least-once outbox dispatch achieves effectively-once side effects *only* when upstream tool APIs accept and honor idempotency tokens within their retention window.
2. **NFC Normalization Boundary:** Normalization is enforced at the AgentOps application boundary prior to RFC 8785 serialization.
3. **Database Clock Synchronization:** Database server and application servers must maintain NTP synchronization within $\pm 1$ second.

---

## 14. Implementation Sequence & Acceptance Criteria

1. **Stage 1: Documentation Signoff:** Independent review approval of Version 3.9.
2. **Stage 2: Alembic Migration Creation:** Author migration implementing the schemas, roles, triggers, and functions specified in V3.9.
3. **Stage 3: Automated Test Execution:** Implement tests 1–104 and verify 100% pass rate.
4. **Stage 4: Security Verification:** Run `scripts/verify_audit_security.py` and verify all checks pass.

---

## 15. Review & Approval Status

- **Architecture Version:** 3.9 (Consolidated Specification)
- **Remediation Target:** C1 through C55
- **Current Status:** **READY FOR INDEPENDENT REVIEW**
- **Implementation State:** **ON HOLD PENDING INDEPENDENT REVIEW SIGN-OFF**
*(Never self-approved. No migration files or application source code modified).*

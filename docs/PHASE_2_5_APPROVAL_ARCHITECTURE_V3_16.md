# Phase 2.5 Architecture Specification — Version 3.16
## Persistent Approval System & Outbox Execution Engine

---

## 1. Executive Summary & V3.15 → V3.16 Remediations (C140 to C152)

This specification defines the production-grade, fail-closed architecture for **AgentOps Phase 2.5: Persistent Approval System & Outbox Execution Engine**.

Version 3.16 provides an exhaustive, production-grade remediation resolving independent review findings **C140 through C152**. It eliminates all relational identity collisions in the attempt ledger, enforces end-to-end cryptographic and structural execution binding verification against approved records, introduces an atomic monotonic attempt counter that guarantees uniqueness across unstarted claim timeouts and execution retries, specifies an unambiguous and strictly enforced retry accounting model, applies complete conditional mutation predicates with `ROW_COUNT = 1` assertions across all lifecycle state transitions, validates execution binding JSON types and exact 8-key envelopes, stores immutable execution binding digests on dispatches, hardens security-definer search paths with `pg_catalog` pinning, and supplies unabridged SQL for all stored procedures.

### V3.15 → V3.16 Remediation Summary

| Blocker | Severity | Architectural Remediation in Version 3.16 | Primary Sections |
| :--- | :--- | :--- | :--- |
| **C140: System actor foreign key blocks normal events** | Critical Relational Blocker | Replaced single `actor_id` with polymorphic columns (`worker_id`, `operator_id`, `agent_id`, `system_actor_id`), enforced mutual exclusivity via `ck_dispatch_attempt_actor_identity`, and established separate foreign keys to `registered_workers`, `operators`, `agents`, and `system_actors`. | Section 5.1.9 |
| **C141: Execution binding validated structurally, not cryptographically** | Critical Security Blocker | Implemented authoritative binding verification in `transition_consume_and_dispatch`: recomputed arguments digest from canonical arguments, compared requested binding against approved immutable `v_approval.execution_binding`, verified tool parameters against locked `tool_registry`, and computed immutable `execution_binding_digest`. | Section 7.7 |
| **C142: Claim timeout recovery conflicts with attempt ledger uniqueness** | Critical Concurrency Blocker | Added `attempt_counter INT NOT NULL DEFAULT 0` on `tool_execution_dispatches`. Advanced atomically on every claim (initial, timeout recovery, or retry). Generates distinct `attempt_id` and `attempt_number` per claim, eliminating collision in `uq_dispatch_attempt_lifecycle_event`. | Sections 5.1.8, 8.1 |
| **C143: Retry accounting is not implemented consistently** | Critical Lifecycle Blocker | Formalized unified retry model: `attempt_counter` advances on every claim; `claim_timeout_count` bounds unstarted timeouts ($\le 3$); `retry_count` strictly advances on in-flight worker failure or in-flight lease expiration ($\le \text{max\_retries}$). Tested boundary conditions ($0, 1, \text{max}$). | Sections 5.1.8, 8.1, 8.4, 8.6 |
| **C144: Dispatch claim returns token without full mutation contract** | High Concurrency Blocker | Provided complete, unabridged worker procedures (`dispatch_mark_in_flight`, `dispatch_complete`, `dispatch_fail_retryable`, `dispatch_fail_terminal`, `dispatch_heartbeat`, `dispatch_cancel`). Every `UPDATE` checks tenant, status, worker identity, fencing counter, unexpired lease, and asserts `ROW_COUNT = 1`. | Sections 8.2–8.7 |
| **C145: Approval expiration update lacks conditional mutation guards** | High Lifecycle Blocker | Added tenant, status, and expiry predicates directly in `UPDATE public.approvals` WHERE clauses across `transition_approve`, `transition_reject`, `transition_revoke`, `transition_expire`, and `transition_consume_and_dispatch`, asserting `ROW_COUNT = 1`. | Sections 7.4–7.8 |
| **C146: Execution binding required-field validation is incomplete** | High Validation Blocker | Enforced strict `jsonb_typeof` checks for every field in `p_requested_execution_binding`. Enforced exact key count of 8, rejecting unexpected keys, non-string JSON primitives, empty strings, and malformed hex formats. | Section 7.7 |
| **C147: Dispatch heartbeat lacks full conditional mutation guards** | High Concurrency Blocker | Restated full tenancy, active worker, fencing counter, in-flight/claimed status, and lease validity in `dispatch_heartbeat` `UPDATE` predicate with `ROW_COUNT = 1` assertion. | Section 8.3 |
| **C148: Stale lease recovery lacks conditional mutation guards** | High Concurrency Blocker | Added full tenancy, current status, stale lease timestamp, and fencing counter predicates in `dispatch_recover_stale_leases` `UPDATE` statements with `ROW_COUNT = 1` assertions. | Section 8.6 |
| **C149: Stale lease recovery records invalid attempt number** | High Integrity Blocker | In `dispatch_recover_stale_leases`, recorded attempt event using `attempt_id = v_rec.active_attempt_id` and `attempt_number = v_rec.attempt_counter`, reflecting the exact active attempt that timed out. | Section 8.6 |
| **C150: Dispatch schema lacks immutable execution-binding digest** | High Integrity Blocker | Added `execution_binding JSONB NOT NULL` and `execution_binding_digest TEXT NOT NULL` to `public.tool_execution_dispatches`, storing canonical binding digest upon consumption. | Section 5.1.8, 7.7 |
| **C151: Approval idempotency conflict handling incomplete** | Medium Concurrency Blocker | Provided unabridged `create_approval` procedure demonstrating atomic `FOR SHARE` deduplication, canonical parameter equality checks, `ON CONFLICT` handling, and `IDEMPOTENCY_CONFLICT` exceptions. | Section 7.3 |
| **C152: Search path not hardened for security-definer functions** | High Security Blocker | Set `SET search_path = pg_catalog, public, pg_temp;` with `pg_catalog` pinned first across all 17 functions, stored procedures, and triggers, completely preventing search path poisoning. | Sections 4.2, 6, 7, 8 |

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
       ├──► public.verify_and_consume_actor_assertion (Atomic Nonce Consumption & Claim Verification)
       ├──► public.create_approval (Atomic Idempotency Lookup & Authoritative Tool Registry Binding)
       ├──► public.transition_approve (Operator Permissions, Two-Party Rule, Ordered Expiry)
       ├──► public.transition_reject / transition_revoke
       ├──► public.transition_consume_and_dispatch (Strict Binding Verification, Digestion & Dispatch Outbox)
       ├──► public.transition_expire (Isolated Batch Sweeper)
       ├──► public.dispatch_claim (Null-Safe Lease Bounds, Monotonic Counter & Guarded Update)
       ├──► public.dispatch_mark_in_flight / heartbeat / complete / fail_retryable (Guarded Lease Verification)
       ├──► public.dispatch_recover_stale_leases (Claim Timeout Cap, Retry Increment & Relational Actors)
       └──► public.dispatch_reconcile_uncertain (Operator Reconcile with Operator Permissions)
```

---

## 3. Actor Assertion Protocol v2.5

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
  - `act`: Action scope string (`'approval:create'`, `'approval:approve'`, `'approval:reject'`, `'approval:revoke'`, `'approval:consume'`, `'dispatch:claim'`, `'dispatch:mark_in_flight'`, `'dispatch:heartbeat'`, `'dispatch:complete'`, `'dispatch:fail'`, `'dispatch:reconcile'`, `'dispatch:cancel'`)

---

## 4. PostgreSQL Roles, Ownership & Hardened Search Path

### 4.1 Roles & Privileges
- `agentops_admin`: Tables, schema, and trigger owner. DDL execution role (`NOLOGIN` in production).
- `agentops_definer`: `NOLOGIN, NOINHERIT, NOSUPERUSER`. Stored procedures owner. Granted `SELECT, INSERT, UPDATE` on application tables. Prohibited from `DELETE, TRUNCATE`.
- `agentops_runtime`: Application connection role. Direct table DML is completely revoked. Granted `EXECUTE` on client stored procedures.
- `agentops_sweeper_worker`: Background worker and sweeper connection role. Direct table DML is completely revoked. Granted `EXECUTE` on worker stored procedures.

### 4.2 Catalog Pinning & Search Path Hardening (C80, C152)
Every stored procedure explicitly declares:
```sql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp;
```
All table references inside function bodies are explicitly schema-qualified as `public.<table_name>`.

---

## 5. Complete Relational DDL & Constraints

```sql
-- 5.1.1 Authoritative Tenant-Scoped Tool Registry (C45, C58, C105, C109, C117)
CREATE TABLE public.tool_registry (
    tenant_id TEXT NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    contract_digest TEXT NOT NULL,
    is_idempotent BOOLEAN NOT NULL,
    max_retries INT NOT NULL DEFAULT 3,
    status TEXT NOT NULL DEFAULT 'active',
    retirement_grace_deadline TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    
    PRIMARY KEY (tenant_id, tool_identifier, tool_version),
    CONSTRAINT ck_tool_registry_status CHECK (status IN ('active', 'deprecated', 'disabled')),
    CONSTRAINT ck_tool_registry_max_retries CHECK (max_retries >= 0 AND max_retries <= 10),
    CONSTRAINT ck_tool_registry_contract_digest CHECK (contract_digest ~ '^[0-9a-f]{64}$')
);

-- 5.1.2 Registered Operators Table with Explicit Permissions (C139)
CREATE TABLE public.operators (
    tenant_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    permissions JSONB NOT NULL DEFAULT '{"approval:approve": true, "approval:reject": true, "approval:revoke": true, "approval:consume": true, "dispatch:reconcile": true, "dispatch:cancel": true}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    
    PRIMARY KEY (tenant_id, operator_id)
);

-- 5.1.3 Registered System Actors Table for Relational Audit Integrity (C130)
CREATE TABLE public.system_actors (
    system_actor_id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

-- Seed authoritative database system principals (C130)
INSERT INTO public.system_actors (system_actor_id, description)
VALUES 
    ('system:sweeper', 'Automated background lease recovery and timeout sweeper'),
    ('system:database', 'PostgreSQL database stored procedure or inline lifecycle trigger'),
    ('system:reconciler', 'Automated reconciliation engine for uncertain non-idempotent dispatches')
ON CONFLICT (system_actor_id) DO NOTHING;

-- 5.1.4 Registered Workers Table with Strict 5-300s Limit (C77, C87, C101, C120, C133)
CREATE TABLE public.registered_workers (
    tenant_id TEXT NOT NULL,
    worker_id TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    max_lease_duration_seconds INT NOT NULL DEFAULT 300,
    registered_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    
    PRIMARY KEY (tenant_id, worker_id),
    CONSTRAINT ck_registered_workers_max_lease CHECK (max_lease_duration_seconds >= 5 AND max_lease_duration_seconds <= 300)
);

-- 5.1.5 Persistent Approvals Table with Requester & Idempotency Invariants (C114, C115, C116, C134)
CREATE TABLE public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    action_id UUID NOT NULL,
    
    -- Requester Identity with Mutual Exclusivity (C114)
    requesting_actor_type TEXT NOT NULL DEFAULT 'agent',
    requesting_agent_id TEXT,
    requesting_operator_id TEXT,
    
    -- Tool, Policy & Execution Binding (C117)
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    tool_contract_digest TEXT NOT NULL,
    tool_arguments_digest TEXT NOT NULL,
    idempotency_token_digest TEXT NOT NULL,
    target_resource TEXT NOT NULL,
    max_retries INT NOT NULL DEFAULT 3,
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

    CONSTRAINT uq_approvals_tenant_approval UNIQUE (tenant_id, approval_id),
    CONSTRAINT uq_approvals_tenant_idempotency UNIQUE (tenant_id, idempotency_token_digest),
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
    
    -- Requester Mutual Exclusivity Constraint (C114)
    CONSTRAINT ck_approvals_requester_identity CHECK (
        (requesting_actor_type = 'agent' AND requesting_agent_id IS NOT NULL AND requesting_operator_id IS NULL) OR
        (requesting_actor_type = 'operator' AND requesting_operator_id IS NOT NULL AND requesting_agent_id IS NULL)
    ),
    
    -- Strict State-Dependent Metadata Check Constraint with Corrected Consumer Column (C99, C107, C115)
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
        
        -- 4. Consumed: Decided by agent/operator AND consumed by agent/operator (C115 column check correction)
        (status = 'consumed' 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NOT NULL AND consumed_by_actor_type IS NOT NULL 
         AND ((consumed_by_actor_type = 'agent' AND consumed_by_agent_id IS NOT NULL AND consumed_by_operator_id IS NULL) OR
              (consumed_by_actor_type = 'operator' AND consumed_by_operator_id IS NOT NULL AND consumed_by_agent_id IS NULL)))
        
        OR
        
        -- 5. Expired from pending: Not decided, not consumed
        (status = 'expired' 
         AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL 
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        
        OR
        
        -- 6. Expired from approved: Decided, not consumed
        (status = 'expired' 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    ),
    
    -- Composite Tenant-Safe Foreign Keys (C105, C109, C114)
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

-- 5.1.6 Append-Only Approval Events Table with Unified System Actor (C52, C126)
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
    CONSTRAINT ck_approval_event_actor_type CHECK (
        actor_type IN ('agent', 'operator', 'system')
    ),
    CONSTRAINT fk_approval_events_approval FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT
);

-- 5.1.7 Append-Only Security Denial Events Table (C53, C85, C100, C126)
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

    CONSTRAINT ck_security_denials_reason_length CHECK (length(denial_reason) <= 256),
    CONSTRAINT ck_security_denials_actor_type CHECK (
        actor_type IS NULL OR actor_type IN ('agent', 'operator', 'worker', 'system')
    )
);

-- 5.1.8 Tool Execution Dispatches with Composite Approval FK, Counters & Binding Digest (C116, C121, C135, C137, C138, C142, C150)
CREATE TABLE public.tool_execution_dispatches (
    dispatch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    execution_id UUID NOT NULL,
    approval_id UUID NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    arguments JSONB NOT NULL,
    execution_binding JSONB NOT NULL,
    execution_binding_digest TEXT NOT NULL,
    is_idempotent BOOLEAN NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    
    -- Leased Execution & Monotonic Counters (C102, C121, C135, C138, C142)
    claimed_by_worker_id TEXT,
    lease_token UUID,
    active_attempt_id UUID,
    lease_expires_at TIMESTAMPTZ,
    fencing_counter BIGINT NOT NULL DEFAULT 0,
    attempt_counter INT NOT NULL DEFAULT 0,
    claim_timeout_count INT NOT NULL DEFAULT 0,
    heartbeat_counter INT NOT NULL DEFAULT 0,
    
    -- Retry Accounting (C117, C124, C143)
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
    CONSTRAINT uq_dispatches_tenant_execution UNIQUE (tenant_id, execution_id),
    CONSTRAINT ck_dispatches_status CHECK (
        status IN ('queued', 'claimed', 'in_flight', 'completed', 'failed_retryable', 'uncertain', 'dead_letter')
    ),
    CONSTRAINT ck_dispatches_fencing_counter_nonnegative CHECK (fencing_counter >= 0),
    CONSTRAINT ck_dispatches_attempt_counter_nonnegative CHECK (attempt_counter >= 0),
    CONSTRAINT ck_dispatches_claim_timeout_count_nonnegative CHECK (claim_timeout_count >= 0),
    CONSTRAINT ck_dispatches_heartbeat_counter_nonnegative CHECK (heartbeat_counter >= 0),
    CONSTRAINT ck_dispatches_retry_count_nonnegative CHECK (retry_count >= 0),
    CONSTRAINT ck_dispatches_max_retries_nonnegative CHECK (max_retries >= 0),
    
    -- State-Dependent Lease Invariant (C75, C76, C102)
    CONSTRAINT ck_dispatches_lease_state CHECK (
        (status = 'claimed' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND active_attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL) OR
        (status = 'in_flight' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND active_attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL AND execution_started_at IS NOT NULL) OR
        (status IN ('queued', 'failed_retryable', 'uncertain', 'dead_letter') AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND active_attempt_id IS NULL AND lease_expires_at IS NULL) OR
        (status = 'completed' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND active_attempt_id IS NULL AND lease_expires_at IS NULL AND execution_completed_at IS NOT NULL)
    ),
    -- Composite Tenant-Safe Approval FK (C116)
    CONSTRAINT fk_dispatches_approval FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatches_worker FOREIGN KEY (tenant_id, claimed_by_worker_id)
        REFERENCES public.registered_workers(tenant_id, worker_id) ON DELETE RESTRICT
);

-- 5.1.9 Append-Only Dispatch Attempt Ledger with Polymorphic FKs & Relational System Actors (C118, C126, C129, C140, C142)
CREATE TABLE public.dispatch_attempt_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    dispatch_id UUID NOT NULL,
    attempt_id UUID NOT NULL,
    attempt_number INT NOT NULL,
    fencing_counter BIGINT NOT NULL,
    event_type TEXT NOT NULL,
    
    -- Explicit Polymorphic Actor Identity with Separate Columns (C140)
    actor_type TEXT NOT NULL,
    worker_id TEXT,
    operator_id TEXT,
    agent_id TEXT,
    system_actor_id TEXT,
    
    -- Heartbeat Sequencing to Allow Repeated Events (C119, C138)
    heartbeat_sequence INT,
    
    payload JSONB,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT ck_dispatch_attempt_event_type CHECK (
        event_type IN ('claimed', 'started', 'heartbeat', 'completed', 'failed_retryable', 'uncertain', 'dead_letter', 'reconciled')
    ),
    CONSTRAINT ck_dispatch_attempt_actor_type CHECK (
        actor_type IN ('worker', 'operator', 'agent', 'system')
    ),
    -- Mutual Exclusivity for Attempt Actor Columns (C140)
    CONSTRAINT ck_dispatch_attempt_actor_identity CHECK (
        (actor_type = 'worker' AND worker_id IS NOT NULL AND operator_id IS NULL AND agent_id IS NULL AND system_actor_id IS NULL) OR
        (actor_type = 'operator' AND operator_id IS NOT NULL AND worker_id IS NULL AND agent_id IS NULL AND system_actor_id IS NULL) OR
        (actor_type = 'agent' AND agent_id IS NOT NULL AND worker_id IS NULL AND operator_id IS NULL AND system_actor_id IS NULL) OR
        (actor_type = 'system' AND system_actor_id IS NOT NULL AND worker_id IS NULL AND operator_id IS NULL AND agent_id IS NULL)
    ),
    CONSTRAINT ck_dispatch_attempt_heartbeat_sequence CHECK (
        (event_type = 'heartbeat' AND heartbeat_sequence IS NOT NULL AND heartbeat_sequence >= 1) OR
        (event_type <> 'heartbeat' AND heartbeat_sequence IS NULL)
    ),
    CONSTRAINT ck_dispatch_attempt_number_positive CHECK (attempt_number >= 1),
    CONSTRAINT ck_dispatch_fencing_counter_positive CHECK (fencing_counter >= 1),
    
    -- Distinct Relational Foreign Keys per Actor Type (C140)
    CONSTRAINT fk_dispatch_attempts_dispatch FOREIGN KEY (tenant_id, dispatch_id)
        REFERENCES public.tool_execution_dispatches(tenant_id, dispatch_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_worker FOREIGN KEY (tenant_id, worker_id)
        REFERENCES public.registered_workers(tenant_id, worker_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_operator FOREIGN KEY (tenant_id, operator_id)
        REFERENCES public.operators(tenant_id, operator_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_agent FOREIGN KEY (tenant_id, agent_id)
        REFERENCES public.agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_system_actor FOREIGN KEY (system_actor_id)
        REFERENCES public.system_actors(system_actor_id) ON DELETE RESTRICT
);

-- 5.1.10 Partial Unique Indexes for Attempt Events (C129, C142)
-- Exactly one lifecycle event per attempt for terminal/state transitions
CREATE UNIQUE INDEX uq_dispatch_attempt_lifecycle_event
ON public.dispatch_attempt_events (tenant_id, dispatch_id, attempt_id, event_type)
WHERE event_type <> 'heartbeat';

-- Arbitrary sequential heartbeats per attempt without collision
CREATE UNIQUE INDEX uq_dispatch_attempt_heartbeat_sequence
ON public.dispatch_attempt_events (tenant_id, dispatch_id, attempt_id, heartbeat_sequence)
WHERE event_type = 'heartbeat';

-- 5.1.11 Actor Assertions Ledger (Nonce Replay Protection, C81)
CREATE TABLE public.actor_assertions (
    jti UUID PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL
);

-- 5.1.12 Assertion Signing Keys Table (app_security schema, C72, C95)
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

## 6. Helper & Audit Trigger Functions

```sql
-- 6.1 Audit Ledger Anti-Tampering Trigger
CREATE OR REPLACE FUNCTION public.trg_prevent_audit_tampering()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
BEGIN
    RAISE EXCEPTION 'SECURITY_VIOLATION: Audit event and attempt ledger records are immutable and append-only.';
END;
$$;

DROP TRIGGER IF EXISTS trg_audit_immutable_events ON public.approval_events;
CREATE TRIGGER trg_audit_immutable_events
BEFORE UPDATE OR DELETE ON public.approval_events
FOR EACH ROW EXECUTE FUNCTION public.trg_prevent_audit_tampering();

DROP TRIGGER IF EXISTS trg_audit_immutable_attempts ON public.dispatch_attempt_events;
CREATE TRIGGER trg_audit_immutable_attempts
BEFORE UPDATE OR DELETE ON public.dispatch_attempt_events
FOR EACH ROW EXECUTE FUNCTION public.trg_prevent_audit_tampering();

-- 6.2 Constant-Time Byte Comparison Helper
CREATE OR REPLACE FUNCTION public.constant_time_bytes_equal(p_a BYTEA, p_b BYTEA)
RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_diff INT := 0;
    v_len INT;
    v_i INT;
BEGIN
    IF p_a IS NULL OR p_b IS NULL THEN
        RETURN FALSE;
    END IF;
    IF octet_length(p_a) <> octet_length(p_b) THEN
        RETURN FALSE;
    END IF;
    v_len := octet_length(p_a);
    FOR v_i IN 0..(v_len - 1) LOOP
        v_diff := v_diff | (get_byte(p_a, v_i) # get_byte(p_b, v_i));
    END LOOP;
    RETURN v_diff = 0;
END;
$$;

-- 6.3 Canonical JSON Serializer for Cryptographic Digests
CREATE OR REPLACE FUNCTION public.canonical_json(p_val JSONB)
RETURNS TEXT
LANGUAGE plpgsql
IMMUTABLE
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_type TEXT;
    v_k TEXT;
    v_parts TEXT[] := ARRAY[]::TEXT[];
    v_elem JSONB;
BEGIN
    IF p_val IS NULL THEN
        RETURN 'null';
    END IF;
    v_type := jsonb_typeof(p_val);
    IF v_type = 'null' THEN
        RETURN 'null';
    ELSIF v_type = 'boolean' THEN
        RETURN p_val::text;
    ELSIF v_type = 'number' THEN
        RETURN p_val::text;
    ELSIF v_type = 'string' THEN
        RETURN to_json(p_val#>>'{}')::text;
    ELSIF v_type = 'array' THEN
        FOR v_elem IN SELECT value FROM jsonb_array_elements(p_val) LOOP
            v_parts := array_append(v_parts, public.canonical_json(v_elem));
        END LOOP;
        RETURN '[' || array_to_string(v_parts, ',') || ']';
    ELSIF v_type = 'object' THEN
        FOR v_k IN SELECT key FROM jsonb_object_keys(p_val) ORDER BY key ASC LOOP
            v_parts := array_append(v_parts, to_json(v_k)::text || ':' || public.canonical_json(p_val -> v_k));
        END LOOP;
        RETURN '{' || array_to_string(v_parts, ',') || '}';
    ELSE
        RAISE EXCEPTION 'UNSUPPORTED_TYPE: Cannot canonicalize %', v_type;
    END IF;
END;
$$;

-- 6.4 Assertion Verification & Atomic JTI Nonce Consumption (C72, C81, C95, C101)
CREATE OR REPLACE FUNCTION public.verify_and_consume_actor_assertion(
    p_assertion_jwt TEXT,
    p_expected_action TEXT
)
RETURNS TABLE (
    tenant_id TEXT,
    actor_id TEXT,
    actor_type TEXT,
    key_id TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_parts TEXT[];
    v_header JSONB;
    v_payload JSONB;
    v_key RECORD;
    v_calc_sig BYTEA;
    v_prov_sig BYTEA;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_iat TIMESTAMPTZ;
    v_exp TIMESTAMPTZ;
    v_jti UUID;
    v_action TEXT;
    v_actor_type TEXT;
    v_tenant_id TEXT;
    v_actor_id TEXT;
    v_session_tenant TEXT;
BEGIN
    IF p_assertion_jwt IS NULL OR length(p_assertion_jwt) > 4096 THEN
        RAISE EXCEPTION 'MALFORMED_ASSERTION: Token missing or exceeds maximum size';
    END IF;

    IF NOT (p_assertion_jwt ~ '^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$') THEN
        RAISE EXCEPTION 'MALFORMED_ASSERTION: Invalid compact JWT structure';
    END IF;

    v_parts := string_to_array(p_assertion_jwt, '.');

    BEGIN
        v_header := convert_from(decode(translate(v_parts[1], '-_', '+/'), 'base64'), 'UTF8')::JSONB;
        v_payload := convert_from(decode(translate(v_parts[2], '-_', '+/'), 'base64'), 'UTF8')::JSONB;
        v_prov_sig := decode(translate(v_parts[3], '-_', '+/'), 'base64');
    EXCEPTION WHEN OTHERS THEN
        RAISE EXCEPTION 'MALFORMED_ASSERTION: Base64 decode or JSON parsing failed';
    END;

    IF (v_header ->> 'alg') IS DISTINCT FROM 'HS256' OR (v_header ->> 'typ') IS DISTINCT FROM 'ACTOR+JWT' THEN
        RAISE EXCEPTION 'INVALID_HEADER: Unsupported assertion alg or typ';
    END IF;

    SELECT * INTO v_key FROM app_security.assertion_keys
    WHERE key_id = (v_header ->> 'kid')
    FOR SHARE;

    IF NOT FOUND OR v_key.status = 'revoked' THEN
        RAISE EXCEPTION 'INVALID_KEY: Signing key unknown or revoked';
    END IF;

    IF v_key.status = 'retired' AND (v_key.retirement_grace_deadline IS NULL OR v_key.retirement_grace_deadline <= v_now) THEN
        RAISE EXCEPTION 'INVALID_KEY: Key retired and grace deadline elapsed';
    END IF;

    v_calc_sig := hmac(convert_to(v_parts[1] || '.' || v_parts[2], 'UTF8'), v_key.secret_key, 'sha256');
    IF NOT public.constant_time_bytes_equal(v_calc_sig, v_prov_sig) THEN
        RAISE EXCEPTION 'INVALID_SIGNATURE: HMAC verification failed';
    END IF;

    IF (v_payload ->> 'iss') IS DISTINCT FROM 'agentops-fastapi' OR (v_payload ->> 'aud') IS DISTINCT FROM 'agentops-postgres' THEN
        RAISE EXCEPTION 'INVALID_CLAIMS: Issuer or audience mismatch';
    END IF;

    v_iat := to_timestamp((v_payload ->> 'iat')::double precision);
    v_exp := to_timestamp((v_payload ->> 'exp')::double precision);
    v_action := v_payload ->> 'act';
    v_actor_type := v_payload ->> 'actor_type';
    v_tenant_id := v_payload ->> 'tid';
    v_actor_id := v_payload ->> 'sub';

    IF v_exp <= v_now OR v_iat > v_now + interval '5 seconds' OR v_exp > v_iat + interval '300 seconds' THEN
        RAISE EXCEPTION 'TOKEN_EXPIRED: Token expired or lifetime exceeds 300 seconds';
    END IF;

    IF v_action IS DISTINCT FROM p_expected_action THEN
        RAISE EXCEPTION 'ACTION_MISMATCH: Required action % but token grants %', p_expected_action, v_action;
    END IF;

    IF v_actor_type NOT IN ('operator', 'agent', 'worker') THEN
        RAISE EXCEPTION 'INVALID_ACTOR_TYPE: Unknown actor type in assertion';
    END IF;

    v_session_tenant := current_setting('app.current_tenant_id', true);
    IF v_session_tenant IS NOT NULL AND v_session_tenant <> '' AND v_session_tenant IS DISTINCT FROM v_tenant_id THEN
        RAISE EXCEPTION 'TENANT_MISMATCH: Token tenant % differs from session tenant %', v_tenant_id, v_session_tenant;
    END IF;

    BEGIN
        v_jti := (v_payload ->> 'jti')::UUID;
    EXCEPTION WHEN OTHERS THEN
        RAISE EXCEPTION 'MALFORMED_ASSERTION: jti claim is not a valid UUID';
    END;

    INSERT INTO public.actor_assertions (jti, tenant_id, actor_id, action, expires_at)
    VALUES (v_jti, v_tenant_id, v_actor_id, v_action, v_exp);

    RETURN QUERY SELECT v_tenant_id, v_actor_id, v_actor_type, v_key.key_id;
EXCEPTION
    WHEN unique_violation THEN
        RAISE EXCEPTION 'NONCE_REPLAY: Token jti % has already been consumed', v_jti;
END;
$$;
```

---

## 7. Client & Approval Lifecycle Stored Procedures

```sql
-- 7.3 create_approval (C114, C117, C122, C134, C151)
CREATE OR REPLACE FUNCTION public.create_approval(
    p_actor_assertion_jwt TEXT,
    p_action_id UUID,
    p_tool_identifier TEXT,
    p_tool_version TEXT,
    p_arguments JSONB,
    p_idempotency_token TEXT,
    p_target_resource TEXT,
    p_expires_at TIMESTAMPTZ
)
RETURNS TABLE (
    approval_id UUID,
    status TEXT,
    is_idempotent_match BOOLEAN
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_tool RECORD;
    v_agent RECORD;
    v_operator RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_arg_digest TEXT;
    v_idem_digest TEXT;
    v_binding JSONB;
    v_req_agent TEXT := NULL;
    v_req_operator TEXT := NULL;
    v_new_approval_id UUID;
    v_existing RECORD;
BEGIN
    IF p_action_id IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_action_id cannot be null';
    END IF;
    IF p_tool_identifier IS NULL OR length(trim(p_tool_identifier)) = 0 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_tool_identifier cannot be empty';
    END IF;
    IF p_tool_version IS NULL OR length(trim(p_tool_version)) = 0 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_tool_version cannot be empty';
    END IF;
    IF p_arguments IS NULL OR jsonb_typeof(p_arguments) IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_arguments must be a non-null JSON object';
    END IF;
    IF p_idempotency_token IS NULL OR length(trim(p_idempotency_token)) = 0 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_idempotency_token cannot be empty';
    END IF;
    IF p_target_resource IS NULL OR length(trim(p_target_resource)) = 0 THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_target_resource cannot be empty';
    END IF;
    IF p_expires_at IS NULL OR p_expires_at <= v_now + interval '30 seconds' OR p_expires_at > v_now + interval '30 days' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_expires_at must be between 30s and 30 days in future';
    END IF;

    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:create');

    IF v_caller.actor_type = 'agent' THEN
        SELECT * INTO v_agent FROM public.agents
        WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id AND is_active = TRUE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Requesting agent is inactive or not found';
        END IF;
        v_req_agent := v_caller.actor_id;
    ELSIF v_caller.actor_type = 'operator' THEN
        SELECT * INTO v_operator FROM public.operators
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
          AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Requesting operator is inactive or revoked';
        END IF;
        v_req_operator := v_caller.actor_id;
    ELSE
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Workers cannot create approvals';
    END IF;

    v_arg_digest := encode(digest(convert_to(public.canonical_json(p_arguments), 'UTF8'), 'sha256'), 'hex');
    v_idem_digest := encode(digest(convert_to(p_idempotency_token, 'UTF8'), 'sha256'), 'hex');

    -- Atomic Idempotency Lookup (C134, C151)
    SELECT * INTO v_existing FROM public.approvals
    WHERE tenant_id = v_caller.tenant_id AND idempotency_token_digest = v_idem_digest
    FOR SHARE;

    IF FOUND THEN
        -- Compare all canonical parameters
        IF v_existing.tool_identifier = p_tool_identifier AND
           v_existing.tool_version = p_tool_version AND
           v_existing.tool_arguments_digest = v_arg_digest AND
           v_existing.action_id = p_action_id AND
           v_existing.target_resource = p_target_resource THEN
            RETURN QUERY SELECT v_existing.approval_id, v_existing.status, TRUE;
            RETURN;
        ELSE
            RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT: Token % already registered with divergent parameters', p_idempotency_token;
        END IF;
    END IF;

    -- Authoritative Registry Lookup (C45, C58, C105, C109, C117)
    SELECT * INTO v_tool FROM public.tool_registry
    WHERE tenant_id = v_caller.tenant_id
      AND tool_identifier = p_tool_identifier
      AND tool_version = p_tool_version
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Tool % % does not exist in tenant %', p_tool_identifier, p_tool_version, v_caller.tenant_id;
    END IF;

    IF v_tool.status = 'disabled' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Tool % % is disabled in tenant %', p_tool_identifier, p_tool_version, v_caller.tenant_id;
    END IF;

    IF v_tool.status = 'deprecated' AND (v_tool.retirement_grace_deadline IS NULL OR v_tool.retirement_grace_deadline <= v_now) THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Tool % % is deprecated and grace deadline elapsed', p_tool_identifier, p_tool_version;
    END IF;

    v_binding := jsonb_build_object(
        'binding_version', '1',
        'action_id', p_action_id::text,
        'tool_identifier', p_tool_identifier,
        'tool_version', p_tool_version,
        'tool_contract_digest', v_tool.contract_digest,
        'tool_arguments_digest', v_arg_digest,
        'idempotency_token_digest', v_idem_digest,
        'target_resource', p_target_resource
    );

    v_new_approval_id := gen_random_uuid();

    INSERT INTO public.approvals (
        approval_id, tenant_id, action_id,
        requesting_actor_type, requesting_agent_id, requesting_operator_id,
        tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest,
        idempotency_token_digest, target_resource, max_retries,
        execution_binding, arguments, status, expires_at
    ) VALUES (
        v_new_approval_id, v_caller.tenant_id, p_action_id,
        v_caller.actor_type, v_req_agent, v_req_operator,
        p_tool_identifier, p_tool_version, v_tool.contract_digest, v_arg_digest,
        v_idem_digest, p_target_resource, v_tool.max_retries,
        v_binding, p_arguments, 'pending', p_expires_at
    );

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (v_caller.tenant_id, v_new_approval_id, 'created', v_caller.actor_type, v_caller.actor_id, jsonb_build_object('action_id', p_action_id));

    RETURN QUERY SELECT v_new_approval_id, 'pending'::text, FALSE;
END;
$$;

-- 7.4 transition_approve (C103, C114, C125, C131, C139, C145)
CREATE OR REPLACE FUNCTION public.transition_approve(
    p_actor_assertion_jwt TEXT,
    p_approval_id UUID,
    p_decision_reason TEXT
)
RETURNS TABLE (
    approval_id UUID,
    status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_operator RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:approve');

    IF v_caller.actor_type <> 'operator' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only operators can approve requests';
    END IF;

    SELECT * INTO v_operator FROM public.operators
    WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
      AND is_active = TRUE AND is_revoked = FALSE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
    END IF;

    IF (v_operator.permissions ->> 'approval:approve') IS DISTINCT FROM 'true' THEN
        RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Operator lacks boolean true approval:approve permission';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT NULL::UUID, 'NOT_FOUND'::text;
        RETURN;
    END IF;

    -- Evaluate current status FIRST before checking expiration (C131)
    IF v_rec.status <> 'pending' THEN
        RETURN QUERY SELECT NULL::UUID, v_rec.status;
        RETURN;
    END IF;

    -- Evaluate Expiration with Guarded Update (C145)
    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'pending' AND expires_at <= v_now;

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count = 1 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_caller.tenant_id, p_approval_id, 'expired', 'system', 'system:database', jsonb_build_object('reason', 'EXPIRED_ON_APPROVE'));
        END IF;

        RETURN QUERY SELECT NULL::UUID, 'EXPIRED'::text;
        RETURN;
    END IF;

    -- Two-Party Rule Enforcement
    IF v_rec.requesting_actor_type = 'operator' AND v_rec.requesting_operator_id = v_caller.actor_id THEN
        RAISE EXCEPTION 'TWO_PARTY_VIOLATION: Operators cannot approve their own requests';
    END IF;

    -- Guarded Approval Transition (C145)
    UPDATE public.approvals
    SET status = 'approved',
        decided_at = v_now,
        decided_by_actor_type = 'operator',
        decided_by_operator_id = v_caller.actor_id,
        decided_by_agent_id = NULL,
        decision_reason = p_decision_reason,
        updated_at = v_now
    WHERE approval_id = p_approval_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'pending'
      AND expires_at > v_now;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional approval mutation guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (v_caller.tenant_id, p_approval_id, 'approved', 'operator', v_caller.actor_id, jsonb_build_object('reason', p_decision_reason));

    RETURN QUERY SELECT p_approval_id, 'approved'::text;
END;
$$;

-- 7.5 transition_reject (C125, C131, C139, C145)
CREATE OR REPLACE FUNCTION public.transition_reject(
    p_actor_assertion_jwt TEXT,
    p_approval_id UUID,
    p_decision_reason TEXT
)
RETURNS TABLE (
    approval_id UUID,
    status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_operator RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:reject');

    IF v_caller.actor_type <> 'operator' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only operators can reject requests';
    END IF;

    SELECT * INTO v_operator FROM public.operators
    WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
      AND is_active = TRUE AND is_revoked = FALSE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
    END IF;

    IF (v_operator.permissions ->> 'approval:reject') IS DISTINCT FROM 'true' THEN
        RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Operator lacks boolean true approval:reject permission';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT NULL::UUID, 'NOT_FOUND'::text;
        RETURN;
    END IF;

    IF v_rec.status <> 'pending' THEN
        RETURN QUERY SELECT NULL::UUID, v_rec.status;
        RETURN;
    END IF;

    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'pending' AND expires_at <= v_now;

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count = 1 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_caller.tenant_id, p_approval_id, 'expired', 'system', 'system:database', jsonb_build_object('reason', 'EXPIRED_ON_REJECT'));
        END IF;

        RETURN QUERY SELECT NULL::UUID, 'EXPIRED'::text;
        RETURN;
    END IF;

    UPDATE public.approvals
    SET status = 'rejected',
        decided_at = v_now,
        decided_by_actor_type = 'operator',
        decided_by_operator_id = v_caller.actor_id,
        decided_by_agent_id = NULL,
        decision_reason = p_decision_reason,
        updated_at = v_now
    WHERE approval_id = p_approval_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'pending'
      AND expires_at > v_now;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional rejection mutation guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (v_caller.tenant_id, p_approval_id, 'rejected', 'operator', v_caller.actor_id, jsonb_build_object('reason', p_decision_reason));

    RETURN QUERY SELECT p_approval_id, 'rejected'::text;
END;
$$;

-- 7.6 transition_revoke (C125, C131, C139, C145)
CREATE OR REPLACE FUNCTION public.transition_revoke(
    p_actor_assertion_jwt TEXT,
    p_approval_id UUID,
    p_decision_reason TEXT
)
RETURNS TABLE (
    approval_id UUID,
    status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_operator RECORD;
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:revoke');

    IF v_caller.actor_type <> 'operator' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only operators can revoke approvals';
    END IF;

    SELECT * INTO v_operator FROM public.operators
    WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
      AND is_active = TRUE AND is_revoked = FALSE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
    END IF;

    IF (v_operator.permissions ->> 'approval:revoke') IS DISTINCT FROM 'true' THEN
        RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Operator lacks boolean true approval:revoke permission';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT NULL::UUID, 'NOT_FOUND'::text;
        RETURN;
    END IF;

    IF v_rec.status NOT IN ('pending', 'approved') THEN
        RETURN QUERY SELECT NULL::UUID, v_rec.status;
        RETURN;
    END IF;

    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status IN ('pending', 'approved') AND expires_at <= v_now;

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count = 1 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_caller.tenant_id, p_approval_id, 'expired', 'system', 'system:database', jsonb_build_object('reason', 'EXPIRED_ON_REVOKE'));
        END IF;

        RETURN QUERY SELECT NULL::UUID, 'EXPIRED'::text;
        RETURN;
    END IF;

    UPDATE public.approvals
    SET status = 'revoked',
        decided_at = v_now,
        decided_by_actor_type = 'operator',
        decided_by_operator_id = v_caller.actor_id,
        decided_by_agent_id = NULL,
        decision_reason = p_decision_reason,
        updated_at = v_now
    WHERE approval_id = p_approval_id
      AND tenant_id = v_caller.tenant_id
      AND status IN ('pending', 'approved')
      AND expires_at > v_now;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional revocation mutation guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (v_caller.tenant_id, p_approval_id, 'revoked', 'operator', v_caller.actor_id, jsonb_build_object('reason', p_decision_reason));

    RETURN QUERY SELECT p_approval_id, 'revoked'::text;
END;
$$;

-- 7.7 transition_consume_and_dispatch (C87, C97, C98, C104, C105, C108, C109, C117, C122, C127, C136, C137, C141, C145, C146, C150)
CREATE OR REPLACE FUNCTION public.transition_consume_and_dispatch(
    p_actor_assertion_jwt TEXT,
    p_approval_id UUID,
    p_requested_execution_binding JSONB,
    p_execution_id UUID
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
    v_operator RECORD;
    v_rec RECORD;
    v_tool RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_dispatch_id UUID;
    v_consumed_agent_id TEXT := NULL;
    v_consumed_operator_id TEXT := NULL;
    v_k TEXT;
    v_recomputed_arg_digest TEXT;
    v_binding_digest TEXT;
    v_row_count INT;
BEGIN
    IF p_execution_id IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: execution_id must not be null';
    END IF;

    -- Strict NULL-safe JSONB validation (C127, C146)
    IF p_requested_execution_binding IS NULL OR jsonb_typeof(p_requested_execution_binding) IS DISTINCT FROM 'object' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: execution_binding must be a non-null JSON object';
    END IF;

    -- Reject unexpected extra keys: exactly 8 envelope keys permitted (C146)
    IF (SELECT count(*) FROM jsonb_object_keys(p_requested_execution_binding)) <> 8 THEN
        RAISE EXCEPTION 'INVALID_BINDING: Execution binding must contain exactly 8 envelope keys';
    END IF;

    -- Explicit binding_version check (C136, C146)
    IF (p_requested_execution_binding ->> 'binding_version') IS DISTINCT FROM '1' THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Unsupported binding_version, expected 1';
    END IF;

    -- Validate all 8 required keys are non-null strings (C127, C146)
    FOR v_k IN SELECT * FROM unnest(ARRAY[
        'binding_version', 'action_id', 'tool_identifier', 'tool_version',
        'tool_contract_digest', 'tool_arguments_digest', 'idempotency_token_digest', 'target_resource'
    ])
    LOOP
        IF (p_requested_execution_binding -> v_k) IS NULL OR jsonb_typeof(p_requested_execution_binding -> v_k) IS DISTINCT FROM 'string' THEN
            RAISE EXCEPTION 'INVALID_ARGUMENT: Binding field % must be a non-null string', v_k;
        END IF;
        IF length(trim(p_requested_execution_binding ->> v_k)) = 0 THEN
            RAISE EXCEPTION 'INVALID_ARGUMENT: Binding field % cannot be empty', v_k;
        END IF;
    END LOOP;

    IF NOT (p_requested_execution_binding ->> 'tool_contract_digest' ~ '^[0-9a-f]{64}$') OR
       NOT (p_requested_execution_binding ->> 'tool_arguments_digest' ~ '^[0-9a-f]{64}$') OR
       NOT (p_requested_execution_binding ->> 'idempotency_token_digest' ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Malformed hex digest in execution binding';
    END IF;

    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_actor_assertion_jwt, 'approval:consume');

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
        SELECT * INTO v_operator FROM public.operators
        WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
          AND is_active = TRUE AND is_revoked = FALSE
        FOR SHARE;
        IF NOT FOUND THEN
            RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
        END IF;
        IF (v_operator.permissions ->> 'approval:consume') IS DISTINCT FROM 'true' THEN
            RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Operator lacks boolean true approval:consume permission';
        END IF;
        v_consumed_operator_id := v_caller.actor_id;
    ELSE
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Workers cannot consume approvals';
    END IF;

    SELECT * INTO v_rec FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN QUERY SELECT NULL::UUID, 'NOT_FOUND'::text;
        RETURN;
    END IF;

    -- Evaluate current status FIRST before checking expiration (C131)
    IF v_rec.status <> 'approved' THEN
        RETURN QUERY SELECT NULL::UUID, v_rec.status;
        RETURN;
    END IF;

    IF v_rec.expires_at <= v_now THEN
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = p_approval_id AND tenant_id = v_caller.tenant_id AND status = 'approved' AND expires_at <= v_now;

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count = 1 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_caller.tenant_id, p_approval_id, 'expired', 'system', 'system:database', jsonb_build_object('reason', 'EXPIRED_ON_CONSUME'));
        END IF;
        
        RETURN QUERY SELECT NULL::UUID, 'EXPIRED'::text;
        RETURN;
    END IF;

    -- Authoritative Binding Equality Check against Stored Approval (C141)
    IF v_rec.execution_binding IS DISTINCT FROM p_requested_execution_binding THEN
        RAISE EXCEPTION 'BINDING_MISMATCH: Requested execution binding does not match approved binding';
    END IF;

    IF (p_requested_execution_binding ->> 'action_id')::UUID <> v_rec.action_id THEN
        RAISE EXCEPTION 'BINDING_MISMATCH: Action ID in binding does not match approval';
    END IF;

    -- Recompute argument digest from stored canonical arguments (C122, C141)
    v_recomputed_arg_digest := encode(digest(convert_to(public.canonical_json(v_rec.arguments), 'UTF8'), 'sha256'), 'hex');
    IF v_recomputed_arg_digest <> v_rec.tool_arguments_digest THEN
        RAISE EXCEPTION 'INTEGRITY_VIOLATION: Recomputed arguments digest does not match approval record';
    END IF;

    -- Authoritative tenant-scoped tool registry re-validation under lock (C45, C86, C105, C109, C117)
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

    IF v_tool.max_retries <> v_rec.max_retries THEN
        RAISE EXCEPTION 'POLICY_MISMATCH: Tool max_retries has changed since approval creation';
    END IF;

    -- Calculate immutable execution binding digest (C150)
    v_binding_digest := encode(digest(convert_to(public.canonical_json(p_requested_execution_binding), 'UTF8'), 'sha256'), 'hex');

    -- Guarded Consumption Transition (C145)
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = v_now,
        consumed_by_actor_type = v_caller.actor_type,
        consumed_by_agent_id = v_consumed_agent_id,
        consumed_by_operator_id = v_consumed_operator_id,
        updated_at = v_now
    WHERE approval_id = p_approval_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'approved'
      AND expires_at > v_now;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional consume mutation guard failed (affected rows: %)', v_row_count;
    END IF;

    v_dispatch_id := gen_random_uuid();

    -- Insert Dispatch into Transactional Outbox with Execution ID, Counters & Binding Digest (C135, C137, C142, C150)
    INSERT INTO public.tool_execution_dispatches (
        dispatch_id, tenant_id, execution_id, approval_id,
        tool_identifier, tool_version, arguments, execution_binding, execution_binding_digest,
        is_idempotent, status, fencing_counter, attempt_counter, claim_timeout_count, heartbeat_counter,
        retry_count, max_retries
    ) VALUES (
        v_dispatch_id, v_caller.tenant_id, p_execution_id, p_approval_id,
        v_rec.tool_identifier, v_rec.tool_version, v_rec.arguments, p_requested_execution_binding, v_binding_digest,
        v_tool.is_idempotent, 'queued', 0, 0, 0, 0,
        0, v_tool.max_retries
    );

    INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
    VALUES (v_caller.tenant_id, p_approval_id, 'consumed', v_caller.actor_type, v_caller.actor_id, jsonb_build_object('dispatch_id', v_dispatch_id, 'execution_id', p_execution_id));

    RETURN QUERY SELECT v_dispatch_id, 'consumed'::text;
END;
$$;

-- 7.8 transition_expire (Isolated Batch Sweeper, C112, C145)
CREATE OR REPLACE FUNCTION public.transition_expire(
    p_batch_size INT DEFAULT 50
)
RETURNS TABLE (
    expired_count INT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_count INT := 0;
    v_row_count INT;
BEGIN
    FOR v_rec IN
        SELECT approval_id, tenant_id, status
        FROM public.approvals
        WHERE status IN ('pending', 'approved')
          AND expires_at <= v_now
        ORDER BY expires_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        UPDATE public.approvals
        SET status = 'expired', updated_at = v_now
        WHERE approval_id = v_rec.approval_id
          AND tenant_id = v_rec.tenant_id
          AND status = v_rec.status
          AND expires_at <= v_now;

        GET DIAGNOSTICS v_row_count = ROW_COUNT;
        IF v_row_count = 1 THEN
            INSERT INTO public.approval_events (tenant_id, approval_id, event_type, actor_type, actor_id, details)
            VALUES (v_rec.tenant_id, v_rec.approval_id, 'expired', 'system', 'system:sweeper', jsonb_build_object('prior_status', v_rec.status));
            v_count := v_count + 1;
        END IF;
    END LOOP;

    RETURN QUERY SELECT v_count;
END;
$$;
```

---

## 8. Outbox Worker & Sweeper Lifecycle Stored Procedures

```sql
-- 8.1 dispatch_claim (C77, C87, C101, C120, C121, C128, C132, C133, C140, C142, C143, C144)
CREATE OR REPLACE FUNCTION public.dispatch_claim(
    p_worker_assertion_jwt TEXT,
    p_lease_duration_seconds INT
)
RETURNS TABLE (
    dispatch_id UUID,
    execution_id UUID,
    tool_identifier TEXT,
    tool_version TEXT,
    arguments JSONB,
    lease_token UUID,
    active_attempt_id UUID,
    attempt_number INT,
    fencing_counter BIGINT,
    lease_expires_at TIMESTAMPTZ
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_worker RECORD;
    v_dispatch RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_lease_token UUID;
    v_attempt_id UUID;
    v_new_attempt_number INT;
    v_new_fencing BIGINT;
    v_expiry TIMESTAMPTZ;
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:claim');

    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers can claim dispatches';
    END IF;

    SELECT * INTO v_worker FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or not found', v_caller.actor_id;
    END IF;

    -- Strict NULL-safe lease bounds check (C132, C133)
    IF p_lease_duration_seconds IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_lease_duration_seconds cannot be null';
    END IF;

    IF p_lease_duration_seconds < 5 OR p_lease_duration_seconds > v_worker.max_lease_duration_seconds THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Requested lease % must be between 5 and % seconds', p_lease_duration_seconds, v_worker.max_lease_duration_seconds;
    END IF;

    -- Select next dispatch with SKIP LOCKED
    SELECT * INTO v_dispatch
    FROM public.tool_execution_dispatches
    WHERE tenant_id = v_caller.tenant_id
      AND status IN ('queued', 'failed_retryable')
      AND retry_count <= max_retries
      AND claim_timeout_count < 3
    ORDER BY created_at ASC
    FOR UPDATE SKIP LOCKED
    LIMIT 1;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    v_lease_token := gen_random_uuid();
    v_attempt_id := gen_random_uuid();
    -- Advance Monotonic Attempt Counter (C142)
    v_new_attempt_number := v_dispatch.attempt_counter + 1;
    v_new_fencing := v_dispatch.fencing_counter + 1;
    v_expiry := v_now + (p_lease_duration_seconds || ' seconds')::interval;

    -- Conditional Mutation Guarded Update (C128, C144)
    UPDATE public.tool_execution_dispatches
    SET status = 'claimed',
        claimed_by_worker_id = v_caller.actor_id,
        lease_token = v_lease_token,
        active_attempt_id = v_attempt_id,
        attempt_counter = v_new_attempt_number,
        fencing_counter = v_new_fencing,
        heartbeat_counter = 0,
        lease_expires_at = v_expiry,
        execution_started_at = NULL,
        execution_completed_at = NULL,
        updated_at = v_now
    WHERE dispatch_id = v_dispatch.dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status IN ('queued', 'failed_retryable')
      AND retry_count <= max_retries
      AND claim_timeout_count < 3;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional claim update guard failed (affected rows: %)', v_row_count;
    END IF;

    UPDATE public.registered_workers
    SET last_seen_at = v_now
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id;

    -- Record Attempt Event with Polymorphic Worker Identity (C140, C142)
    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, payload
    ) VALUES (
        v_caller.tenant_id, v_dispatch.dispatch_id, v_attempt_id, v_new_attempt_number, v_new_fencing, 'claimed',
        'worker', v_caller.actor_id, NULL, NULL, NULL, NULL, jsonb_build_object('lease_duration', p_lease_duration_seconds)
    );

    RETURN QUERY SELECT 
        v_dispatch.dispatch_id, v_dispatch.execution_id, v_dispatch.tool_identifier, v_dispatch.tool_version,
        v_dispatch.arguments, v_lease_token, v_attempt_id, v_new_attempt_number, v_new_fencing, v_expiry;
END;
$$;

-- 8.2 dispatch_mark_in_flight (C101, C123, C140, C144)
CREATE OR REPLACE FUNCTION public.dispatch_mark_in_flight(
    p_worker_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT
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
    v_worker RECORD;
    v_dispatch RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:mark_in_flight');

    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers can mark dispatches in flight';
    END IF;

    SELECT * INTO v_worker FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or not found', v_caller.actor_id;
    END IF;

    SELECT * INTO v_dispatch FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'DISPATCH_NOT_FOUND: Dispatch does not exist in tenant';
    END IF;

    IF v_dispatch.claimed_by_worker_id IS DISTINCT FROM v_caller.actor_id OR
       v_dispatch.lease_token IS DISTINCT FROM p_lease_token OR
       v_dispatch.fencing_counter IS DISTINCT FROM p_fencing_counter THEN
        RAISE EXCEPTION 'FENCING_VIOLATION: Stale lease or fencing token mismatch';
    END IF;

    IF v_dispatch.status <> 'claimed' THEN
        RAISE EXCEPTION 'INVALID_TRANSITION: Dispatch must be in claimed state (current: %)', v_dispatch.status;
    END IF;

    IF v_dispatch.lease_expires_at <= v_now THEN
        RAISE EXCEPTION 'LEASE_EXPIRED: Worker lease expired at %', v_dispatch.lease_expires_at;
    END IF;

    -- Full Conditional Mutation Guard (C144)
    UPDATE public.tool_execution_dispatches
    SET status = 'in_flight',
        execution_started_at = v_now,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'claimed'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional mark in flight update guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, payload
    ) VALUES (
        v_caller.tenant_id, p_dispatch_id, v_dispatch.active_attempt_id, v_dispatch.attempt_counter, v_dispatch.fencing_counter, 'started',
        'worker', v_caller.actor_id, NULL, NULL, NULL, NULL, jsonb_build_object('started_at', v_now)
    );

    RETURN QUERY SELECT p_dispatch_id, 'in_flight'::text;
END;
$$;

-- 8.3 dispatch_heartbeat (C119, C120, C132, C138, C140, C144, C147)
CREATE OR REPLACE FUNCTION public.dispatch_heartbeat(
    p_worker_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_extension_seconds INT
)
RETURNS TABLE (
    dispatch_id UUID,
    lease_expires_at TIMESTAMPTZ,
    heartbeat_seq INT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_worker RECORD;
    v_dispatch RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_new_expiry TIMESTAMPTZ;
    v_next_hb_seq INT;
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:heartbeat');

    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers can send heartbeats';
    END IF;

    SELECT * INTO v_worker FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or not found', v_caller.actor_id;
    END IF;

    IF p_extension_seconds IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: p_extension_seconds cannot be null';
    END IF;

    IF p_extension_seconds < 5 OR p_extension_seconds > v_worker.max_lease_duration_seconds THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Extension % must be between 5 and % seconds', p_extension_seconds, v_worker.max_lease_duration_seconds;
    END IF;

    SELECT * INTO v_dispatch FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'DISPATCH_NOT_FOUND: Dispatch does not exist in tenant';
    END IF;

    IF v_dispatch.claimed_by_worker_id IS DISTINCT FROM v_caller.actor_id OR
       v_dispatch.lease_token IS DISTINCT FROM p_lease_token OR
       v_dispatch.fencing_counter IS DISTINCT FROM p_fencing_counter THEN
        RAISE EXCEPTION 'FENCING_VIOLATION: Stale lease or fencing token mismatch';
    END IF;

    IF v_dispatch.status NOT IN ('claimed', 'in_flight') THEN
        RAISE EXCEPTION 'INVALID_TRANSITION: Heartbeat only allowed for claimed or in_flight status';
    END IF;

    IF v_dispatch.lease_expires_at <= v_now THEN
        RAISE EXCEPTION 'LEASE_EXPIRED: Worker lease expired at %', v_dispatch.lease_expires_at;
    END IF;

    v_new_expiry := v_now + (p_extension_seconds || ' seconds')::interval;
    v_next_hb_seq := v_dispatch.heartbeat_counter + 1;

    -- Conditional Mutation Guard with ROW_COUNT assertion (C144, C147)
    UPDATE public.tool_execution_dispatches
    SET lease_expires_at = v_new_expiry,
        heartbeat_counter = v_next_hb_seq,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status IN ('claimed', 'in_flight')
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional heartbeat update guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, payload
    ) VALUES (
        v_caller.tenant_id, p_dispatch_id, v_dispatch.active_attempt_id, v_dispatch.attempt_counter, v_dispatch.fencing_counter, 'heartbeat',
        'worker', v_caller.actor_id, NULL, NULL, NULL, v_next_hb_seq, jsonb_build_object('extension_seconds', p_extension_seconds, 'new_expiry', v_new_expiry)
    );

    RETURN QUERY SELECT p_dispatch_id, v_new_expiry, v_next_hb_seq;
END;
$$;

-- 8.4 dispatch_complete (C101, C123, C140, C144)
CREATE OR REPLACE FUNCTION public.dispatch_complete(
    p_worker_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_result_payload JSONB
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
    v_worker RECORD;
    v_dispatch RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:complete');

    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers can complete dispatches';
    END IF;

    SELECT * INTO v_worker FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or not found', v_caller.actor_id;
    END IF;

    SELECT * INTO v_dispatch FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'DISPATCH_NOT_FOUND: Dispatch does not exist in tenant';
    END IF;

    IF v_dispatch.claimed_by_worker_id IS DISTINCT FROM v_caller.actor_id OR
       v_dispatch.lease_token IS DISTINCT FROM p_lease_token OR
       v_dispatch.fencing_counter IS DISTINCT FROM p_fencing_counter THEN
        RAISE EXCEPTION 'FENCING_VIOLATION: Stale lease or fencing token mismatch';
    END IF;

    IF v_dispatch.status <> 'in_flight' THEN
        RAISE EXCEPTION 'INVALID_TRANSITION: Dispatch must be in_flight to complete (current: %)', v_dispatch.status;
    END IF;

    IF v_dispatch.lease_expires_at <= v_now THEN
        RAISE EXCEPTION 'LEASE_EXPIRED: Worker lease expired at %', v_dispatch.lease_expires_at;
    END IF;

    -- Conditional Complete Guard (C144)
    UPDATE public.tool_execution_dispatches
    SET status = 'completed',
        claimed_by_worker_id = NULL,
        lease_token = NULL,
        active_attempt_id = NULL,
        lease_expires_at = NULL,
        execution_completed_at = v_now,
        result_payload = p_result_payload,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'in_flight'
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional complete update guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, payload
    ) VALUES (
        v_caller.tenant_id, p_dispatch_id, v_dispatch.active_attempt_id, v_dispatch.attempt_counter, v_dispatch.fencing_counter, 'completed',
        'worker', v_caller.actor_id, NULL, NULL, NULL, NULL, jsonb_build_object('completed_at', v_now)
    );

    RETURN QUERY SELECT p_dispatch_id, 'completed'::text;
END;
$$;

-- 8.5 dispatch_fail_retryable (C101, C123, C124, C140, C143, C144)
CREATE OR REPLACE FUNCTION public.dispatch_fail_retryable(
    p_worker_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_lease_token UUID,
    p_fencing_counter BIGINT,
    p_error_message TEXT
)
RETURNS TABLE (
    dispatch_id UUID,
    status TEXT,
    consumed_retries INT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_caller RECORD;
    v_worker RECORD;
    v_dispatch RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_new_status TEXT;
    v_event_type TEXT;
    v_new_retries INT;
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:fail');

    IF v_caller.actor_type <> 'worker' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only registered workers can report dispatch failures';
    END IF;

    SELECT * INTO v_worker FROM public.registered_workers
    WHERE tenant_id = v_caller.tenant_id AND worker_id = v_caller.actor_id AND is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Worker % is inactive or not found', v_caller.actor_id;
    END IF;

    SELECT * INTO v_dispatch FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'DISPATCH_NOT_FOUND: Dispatch does not exist in tenant';
    END IF;

    IF v_dispatch.claimed_by_worker_id IS DISTINCT FROM v_caller.actor_id OR
       v_dispatch.lease_token IS DISTINCT FROM p_lease_token OR
       v_dispatch.fencing_counter IS DISTINCT FROM p_fencing_counter THEN
        RAISE EXCEPTION 'FENCING_VIOLATION: Stale lease or fencing token mismatch';
    END IF;

    IF v_dispatch.status NOT IN ('claimed', 'in_flight') THEN
        RAISE EXCEPTION 'INVALID_TRANSITION: Dispatch must be claimed or in_flight to report failure';
    END IF;

    IF v_dispatch.lease_expires_at <= v_now THEN
        RAISE EXCEPTION 'LEASE_EXPIRED: Worker lease expired at %', v_dispatch.lease_expires_at;
    END IF;

    -- Strict Retry Accounting Model (C143):
    -- Increment consumed retries upon worker failure
    v_new_retries := v_dispatch.retry_count + 1;
    IF v_new_retries <= v_dispatch.max_retries THEN
        v_new_status := 'failed_retryable';
        v_event_type := 'failed_retryable';
    ELSE
        v_new_status := 'dead_letter';
        v_event_type := 'dead_letter';
    END IF;

    -- Conditional Failure Mutation Guard (C144)
    UPDATE public.tool_execution_dispatches
    SET status = v_new_status,
        claimed_by_worker_id = NULL,
        lease_token = NULL,
        active_attempt_id = NULL,
        lease_expires_at = NULL,
        retry_count = v_new_retries,
        last_error = p_error_message,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status IN ('claimed', 'in_flight')
      AND claimed_by_worker_id = v_caller.actor_id
      AND lease_token = p_lease_token
      AND fencing_counter = p_fencing_counter
      AND lease_expires_at > v_now;

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional failure update guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, error_message, payload
    ) VALUES (
        v_caller.tenant_id, p_dispatch_id, v_dispatch.active_attempt_id, v_dispatch.attempt_counter, v_dispatch.fencing_counter, v_event_type,
        'worker', v_caller.actor_id, NULL, NULL, NULL, NULL, p_error_message, jsonb_build_object('retry_count', v_new_retries)
    );

    RETURN QUERY SELECT p_dispatch_id, v_new_status, v_new_retries;
END;
$$;

-- 8.6 dispatch_recover_stale_leases (C118, C124, C126, C130, C135, C140, C142, C143, C148, C149)
CREATE OR REPLACE FUNCTION public.dispatch_recover_stale_leases(
    p_batch_size INT DEFAULT 50
)
RETURNS TABLE (
    recovered_dispatches INT,
    dead_lettered_dispatches INT,
    uncertain_dispatches INT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_rec RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_recovered INT := 0;
    v_dead_lettered INT := 0;
    v_uncertain INT := 0;
    v_new_status TEXT;
    v_event_type TEXT;
    v_new_retries INT;
    v_new_claim_timeouts INT;
    v_row_count INT;
BEGIN
    FOR v_rec IN
        SELECT *
        FROM public.tool_execution_dispatches
        WHERE status IN ('claimed', 'in_flight')
          AND lease_expires_at <= v_now
        ORDER BY lease_expires_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        IF v_rec.status = 'claimed' THEN
            -- Unstarted Claim Timeout (C135):
            -- Does NOT consume execution retry quota, but increments claim_timeout_count.
            -- If claim_timeout_count reaches 3, transition to dead_letter.
            v_new_claim_timeouts := v_rec.claim_timeout_count + 1;
            IF v_new_claim_timeouts >= 3 THEN
                v_new_status := 'dead_letter';
                v_event_type := 'dead_letter';
                v_dead_lettered := v_dead_lettered + 1;
            ELSE
                v_new_status := 'queued';
                v_event_type := 'timed_out';
                v_recovered := v_recovered + 1;
            END IF;

            -- Conditional Guarded Sweeper Update (C148)
            UPDATE public.tool_execution_dispatches
            SET status = v_new_status,
                claimed_by_worker_id = NULL,
                lease_token = NULL,
                active_attempt_id = NULL,
                lease_expires_at = NULL,
                claim_timeout_count = v_new_claim_timeouts,
                fencing_counter = fencing_counter + 1,
                last_error = 'UNSTARTED_CLAIM_LEASE_EXPIRED',
                updated_at = v_now
            WHERE dispatch_id = v_rec.dispatch_id
              AND tenant_id = v_rec.tenant_id
              AND status = 'claimed'
              AND lease_expires_at <= v_now
              AND fencing_counter = v_rec.fencing_counter;

            GET DIAGNOSTICS v_row_count = ROW_COUNT;
            IF v_row_count = 1 THEN
                -- Polymorphic System Actor Attempt Event with Exact Attempt Identity (C140, C149)
                INSERT INTO public.dispatch_attempt_events (
                    tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
                    actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, error_message, payload
                ) VALUES (
                    v_rec.tenant_id, v_rec.dispatch_id, v_rec.active_attempt_id, v_rec.attempt_counter, v_rec.fencing_counter, v_event_type,
                    'system', NULL, NULL, NULL, 'system:sweeper', NULL, 'UNSTARTED_CLAIM_LEASE_EXPIRED', jsonb_build_object('claim_timeouts', v_new_claim_timeouts)
                );
            END IF;

        ELSIF v_rec.status = 'in_flight' THEN
            -- In-Flight Started Execution Lease Expired (C124, C143)
            IF NOT v_rec.is_idempotent THEN
                -- Non-idempotent tool in flight cannot be safely retried automatically
                v_new_status := 'uncertain';
                v_event_type := 'uncertain';
                v_uncertain := v_uncertain + 1;

                UPDATE public.tool_execution_dispatches
                SET status = 'uncertain',
                    claimed_by_worker_id = NULL,
                    lease_token = NULL,
                    active_attempt_id = NULL,
                    lease_expires_at = NULL,
                    fencing_counter = fencing_counter + 1,
                    last_error = 'NON_IDEMPOTENT_EXECUTION_TIMED_OUT_UNCERTAIN',
                    updated_at = v_now
                WHERE dispatch_id = v_rec.dispatch_id
                  AND tenant_id = v_rec.tenant_id
                  AND status = 'in_flight'
                  AND lease_expires_at <= v_now
                  AND fencing_counter = v_rec.fencing_counter;

                GET DIAGNOSTICS v_row_count = ROW_COUNT;
                IF v_row_count = 1 THEN
                    INSERT INTO public.dispatch_attempt_events (
                        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
                        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, error_message
                    ) VALUES (
                        v_rec.tenant_id, v_rec.dispatch_id, v_rec.active_attempt_id, v_rec.attempt_counter, v_rec.fencing_counter, 'uncertain',
                        'system', NULL, NULL, NULL, 'system:sweeper', NULL, 'NON_IDEMPOTENT_EXECUTION_TIMED_OUT_UNCERTAIN'
                    );
                END IF;
            ELSE
                -- Idempotent execution: apply strict retry accounting (C143)
                v_new_retries := v_rec.retry_count + 1;
                IF v_new_retries <= v_rec.max_retries THEN
                    v_new_status := 'failed_retryable';
                    v_event_type := 'failed_retryable';
                    v_recovered := v_recovered + 1;
                ELSE
                    v_new_status := 'dead_letter';
                    v_event_type := 'dead_letter';
                    v_dead_lettered := v_dead_lettered + 1;
                END IF;

                UPDATE public.tool_execution_dispatches
                SET status = v_new_status,
                    claimed_by_worker_id = NULL,
                    lease_token = NULL,
                    active_attempt_id = NULL,
                    lease_expires_at = NULL,
                    retry_count = v_new_retries,
                    fencing_counter = fencing_counter + 1,
                    last_error = 'IDEMPOTENT_EXECUTION_LEASE_EXPIRED',
                    updated_at = v_now
                WHERE dispatch_id = v_rec.dispatch_id
                  AND tenant_id = v_rec.tenant_id
                  AND status = 'in_flight'
                  AND lease_expires_at <= v_now
                  AND fencing_counter = v_rec.fencing_counter;

                GET DIAGNOSTICS v_row_count = ROW_COUNT;
                IF v_row_count = 1 THEN
                    INSERT INTO public.dispatch_attempt_events (
                        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
                        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, error_message, payload
                    ) VALUES (
                        v_rec.tenant_id, v_rec.dispatch_id, v_rec.active_attempt_id, v_rec.attempt_counter, v_rec.fencing_counter, v_event_type,
                        'system', NULL, NULL, NULL, 'system:sweeper', NULL, 'IDEMPOTENT_EXECUTION_LEASE_EXPIRED', jsonb_build_object('retry_count', v_new_retries)
                    );
                END IF;
            END IF;
        END IF;
    END LOOP;

    RETURN QUERY SELECT v_recovered, v_dead_lettered, v_uncertain;
END;
$$;

-- 8.7 dispatch_reconcile_uncertain (C139, C140, C144)
CREATE OR REPLACE FUNCTION public.dispatch_reconcile_uncertain(
    p_operator_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_resolution_action TEXT, -- 'retry' or 'terminate'
    p_resolution_reason TEXT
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
    v_operator RECORD;
    v_dispatch RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_new_status TEXT;
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_operator_assertion_jwt, 'dispatch:reconcile');

    IF v_caller.actor_type <> 'operator' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only operators can reconcile uncertain dispatches';
    END IF;

    SELECT * INTO v_operator FROM public.operators
    WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
      AND is_active = TRUE AND is_revoked = FALSE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
    END IF;

    IF (v_operator.permissions ->> 'dispatch:reconcile') IS DISTINCT FROM 'true' THEN
        RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Operator lacks boolean true dispatch:reconcile permission';
    END IF;

    IF p_resolution_action NOT IN ('retry', 'terminate') THEN
        RAISE EXCEPTION 'INVALID_ARGUMENT: Resolution action must be retry or terminate';
    END IF;

    SELECT * INTO v_dispatch FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'DISPATCH_NOT_FOUND: Dispatch does not exist in tenant';
    END IF;

    IF v_dispatch.status <> 'uncertain' THEN
        RAISE EXCEPTION 'INVALID_TRANSITION: Only uncertain dispatches can be reconciled (current: %)', v_dispatch.status;
    END IF;

    IF p_resolution_action = 'retry' THEN
        v_new_status := 'failed_retryable';
    ELSE
        v_new_status := 'dead_letter';
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = v_new_status,
        fencing_counter = fencing_counter + 1,
        last_error = 'RECONCILED: ' || p_resolution_reason,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status = 'uncertain';

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional reconcile update guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, payload
    ) VALUES (
        v_caller.tenant_id, p_dispatch_id, gen_random_uuid(), v_dispatch.attempt_counter, v_dispatch.fencing_counter + 1, 'reconciled',
        'operator', NULL, v_caller.actor_id, NULL, NULL, NULL, jsonb_build_object('action', p_resolution_action, 'reason', p_resolution_reason)
    );

    RETURN QUERY SELECT p_dispatch_id, v_new_status;
END;
$$;

-- 8.8 dispatch_cancel (C139, C140, C144)
CREATE OR REPLACE FUNCTION public.dispatch_cancel(
    p_operator_assertion_jwt TEXT,
    p_dispatch_id UUID,
    p_cancellation_reason TEXT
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
    v_operator RECORD;
    v_dispatch RECORD;
    v_now TIMESTAMPTZ := clock_timestamp();
    v_row_count INT;
BEGIN
    SELECT * INTO v_caller FROM public.verify_and_consume_actor_assertion(p_operator_assertion_jwt, 'dispatch:cancel');

    IF v_caller.actor_type <> 'operator' THEN
        RAISE EXCEPTION 'FORBIDDEN_ACTOR_TYPE: Only operators can cancel dispatches';
    END IF;

    SELECT * INTO v_operator FROM public.operators
    WHERE tenant_id = v_caller.tenant_id AND operator_id = v_caller.actor_id
      AND is_active = TRUE AND is_revoked = FALSE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_ACTOR: Operator is inactive or revoked';
    END IF;

    IF (v_operator.permissions ->> 'dispatch:cancel') IS DISTINCT FROM 'true' THEN
        RAISE EXCEPTION 'FORBIDDEN_PERMISSION: Operator lacks boolean true dispatch:cancel permission';
    END IF;

    SELECT * INTO v_dispatch FROM public.tool_execution_dispatches
    WHERE dispatch_id = p_dispatch_id AND tenant_id = v_caller.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'DISPATCH_NOT_FOUND: Dispatch does not exist in tenant';
    END IF;

    IF v_dispatch.status NOT IN ('queued', 'failed_retryable', 'claimed', 'in_flight') THEN
        RAISE EXCEPTION 'INVALID_TRANSITION: Dispatch in state % cannot be cancelled', v_dispatch.status;
    END IF;

    UPDATE public.tool_execution_dispatches
    SET status = 'dead_letter',
        claimed_by_worker_id = NULL,
        lease_token = NULL,
        active_attempt_id = NULL,
        lease_expires_at = NULL,
        fencing_counter = fencing_counter + 1,
        last_error = 'CANCELLED: ' || p_cancellation_reason,
        updated_at = v_now
    WHERE dispatch_id = p_dispatch_id
      AND tenant_id = v_caller.tenant_id
      AND status IN ('queued', 'failed_retryable', 'claimed', 'in_flight');

    GET DIAGNOSTICS v_row_count = ROW_COUNT;
    IF v_row_count <> 1 THEN
        RAISE EXCEPTION 'CONCURRENCY_CONFLICT: Conditional cancel update guard failed (affected rows: %)', v_row_count;
    END IF;

    INSERT INTO public.dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type,
        actor_type, worker_id, operator_id, agent_id, system_actor_id, heartbeat_sequence, payload
    ) VALUES (
        v_caller.tenant_id, p_dispatch_id, gen_random_uuid(), v_dispatch.attempt_counter, v_dispatch.fencing_counter + 1, 'dead_letter',
        'operator', NULL, v_caller.actor_id, NULL, NULL, NULL, jsonb_build_object('cancellation_reason', p_cancellation_reason)
    );

    RETURN QUERY SELECT p_dispatch_id, 'dead_letter'::text;
END;
$$;
```

---

## 9. Row-Level Security (RLS) & Tenant Isolation

```sql
-- 9.1 Enable RLS on All Tables
ALTER TABLE public.tool_registry ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.operators ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.registered_workers ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.security_denial_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.tool_execution_dispatches ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dispatch_attempt_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.actor_assertions ENABLE ROW LEVEL SECURITY;

-- 9.2 Strict Tenant Isolation Policy Definitions
CREATE POLICY rls_tool_registry_tenant ON public.tool_registry
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY rls_operators_tenant ON public.operators
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY rls_registered_workers_tenant ON public.registered_workers
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY rls_approvals_tenant ON public.approvals
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY rls_approval_events_tenant ON public.approval_events
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY rls_security_denials_tenant ON public.security_denial_events
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY rls_dispatches_tenant ON public.tool_execution_dispatches
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY rls_dispatch_attempts_tenant ON public.dispatch_attempt_events
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));

CREATE POLICY rls_actor_assertions_tenant ON public.actor_assertions
    FOR ALL USING (tenant_id = current_setting('app.current_tenant_id', true));
```

---

## 10. Unified Retry Accounting Model, Boundary Proofs & Failure Recovery

### 10.1 Monotonic Counters and Definitions
1. `attempt_counter INT NOT NULL DEFAULT 0`:
   - Increments on **every** claim (initial pickup, retry after execution failure, or reclaim after unstarted claim timeout).
   - Generates a distinct `attempt_id UUID` and distinct `attempt_number` per claim.
   - Guarantees that attempt lifecycle events never collide in `uq_dispatch_attempt_lifecycle_event`.
2. `claim_timeout_count INT NOT NULL DEFAULT 0`:
   - Tracks consecutive timeouts occurring while in `claimed` state (before `in_flight`).
   - Does **not** consume execution retry quota (since no worker actually ran the code).
   - If `claim_timeout_count >= 3`, dispatch transitions directly to `dead_letter` to protect the queue from poison claim loops.
3. `retry_count INT NOT NULL DEFAULT 0`:
   - Tracks retries consumed after actual execution attempts (`in_flight`) fail or time out.
   - Initial claim: `retry_count = 0`.
   - On explicit retryable failure (`dispatch_fail_retryable`) or in-flight lease timeout (`dispatch_recover_stale_leases`):
     - If `retry_count + 1 <= max_retries`: increments `retry_count = retry_count + 1`, transitions to `failed_retryable`.
     - If `retry_count + 1 > max_retries`: transitions to `dead_letter` (or `uncertain` for non-idempotent tools).

### 10.2 Retry Boundary Scenario Matrix

| Scenario | Initial State | `retry_count` | `max_retries` | Transition Event | New State | Final `retry_count` | Re-claimable? |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **B1: Normal 1st Attempt Failure** | `in_flight` | 0 | 3 | Worker calls `dispatch_fail_retryable` | `failed_retryable` | 1 | Yes (Attempt 2) |
| **B2: Zero-Retry Tool Failure** | `in_flight` | 0 | 0 | Worker calls `dispatch_fail_retryable` | `dead_letter` | 1 | No (Terminal) |
| **B3: Final Permitted Retry Failure** | `in_flight` | 3 | 3 | Worker calls `dispatch_fail_retryable` | `dead_letter` | 4 | No (Terminal) |
| **B4: In-Flight Idempotent Timeout** | `in_flight` | 1 | 3 | Sweeper detects lease expiration | `failed_retryable` | 2 | Yes (Attempt 3) |
| **B5: In-Flight Non-Idempotent Timeout** | `in_flight` | 1 | 3 | Sweeper detects lease expiration | `uncertain` | 1 | Only by Operator Reconcile |
| **B6: Unstarted Claim Timeout (1st)** | `claimed` | 0 | 3 | Sweeper detects lease expiration | `queued` | 0 (`claim_timeout_count = 1`) | Yes (Attempt 2) |
| **B7: Unstarted Claim Timeout (3rd)** | `claimed` | 0 | 3 | Sweeper detects 3rd timeout | `dead_letter` | 0 (`claim_timeout_count = 3`) | No (Poison Task) |

---

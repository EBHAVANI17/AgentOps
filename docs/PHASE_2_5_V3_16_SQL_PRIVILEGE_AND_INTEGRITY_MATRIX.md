# Phase 2.5 SQL Privilege, Grant, RLS & Schema Integrity Matrix — Version 3.16

---

### 1. 4-Tier PostgreSQL Role Hierarchy & Privilege Separation

The runtime security model enforces absolute separation between administrative schema management, stored procedure definition, API transaction execution, and background worker operations.

```
+---------------------------------------------------------------------------------------+
| agentops_admin (NOLOGIN in prod)                                                      |
|   - Owns schemas: public, app_security                                                |
|   - Owns all tables, constraints, partial unique indexes, and triggers                |
|   - Executes Alembic migrations                                                       |
+---------------------------------------------------------------------------------------+
                                           |
                                           v
+---------------------------------------------------------------------------------------+
| agentops_definer (NOLOGIN, NOINHERIT, NOSUPERUSER)                                    |
|   - Owns all SECURITY DEFINER functions, procedures, and assertion validators        |
|   - Pinned search path: SET search_path = pg_catalog, public, pg_temp;                |
|   - Granted: SELECT, INSERT, UPDATE on application tables                             |
|   - Explicitly Revoked: DELETE, TRUNCATE on all tables                                |
+---------------------------------------------------------------------------------------+
                      |                                       |
                      v                                       v
+-----------------------------------+   +-----------------------------------------------+
| agentops_runtime (LOGIN)           |   | agentops_sweeper_worker (LOGIN)               |
|   - Used by FastAPI Gateway       |   |   - Used by Background Worker / Sweeper Nodes |
|   - DIRECT TABLE ACCESS REVOKED   |   |   - DIRECT TABLE ACCESS REVOKED               |
|   - Granted EXECUTE on:           |   |   - Granted EXECUTE on:                       |
|     * create_approval             |   |     * dispatch_claim                          |
|     * transition_approve          |   |     * dispatch_mark_in_flight                 |
|     * transition_reject           |   |     * dispatch_heartbeat                      |
|     * transition_revoke           |   |     * dispatch_complete                       |
|     * transition_consume_and_disp |   |     * dispatch_fail_retryable                 |
|     * dispatch_reconcile_uncertain|   |     * dispatch_fail_terminal                  |
|     * dispatch_cancel             |   |     * dispatch_recover_stale_leases           |
+-----------------------------------+   +-----------------------------------------------+
```

---

### 2. Comprehensive Schema Integrity, Keys & Constraints

#### 2.1 Relational System Actors Table (C130)
```sql
CREATE TABLE public.system_actors (
    system_actor_id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

INSERT INTO public.system_actors (system_actor_id, description) VALUES
    ('system:sweeper', 'Automated background lease recovery and timeout sweeper'),
    ('system:database', 'PostgreSQL database stored procedure or inline lifecycle trigger'),
    ('system:reconciler', 'Automated reconciliation engine for uncertain non-idempotent dispatches')
ON CONFLICT (system_actor_id) DO NOTHING;
```

#### 2.2 Operators with Explicit Boolean Permissions (C139)
```sql
CREATE TABLE public.operators (
    tenant_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    permissions JSONB NOT NULL DEFAULT '{"approval:approve": true, "approval:reject": true, "approval:revoke": true, "dispatch:reconcile": true, "dispatch:cancel": true}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    PRIMARY KEY (tenant_id, operator_id)
);
```

#### 2.3 Registered Workers with Strict 5-300s Bounds (C133)
```sql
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
```

#### 2.4 Approvals with Idempotency, Mutual Exclusivity & Tenant FKs (C114, C115, C134)
```sql
CREATE TABLE public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    action_id UUID NOT NULL,
    requesting_actor_type TEXT NOT NULL DEFAULT 'agent',
    requesting_agent_id TEXT,
    requesting_operator_id TEXT,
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
    decided_at TIMESTAMPTZ,
    decided_by_actor_type TEXT,
    decided_by_agent_id TEXT,
    decided_by_operator_id TEXT,
    decision_reason TEXT,
    consumed_at TIMESTAMPTZ,
    consumed_by_actor_type TEXT,
    consumed_by_agent_id TEXT,
    consumed_by_operator_id TEXT,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_approvals_tenant_approval UNIQUE (tenant_id, approval_id),
    CONSTRAINT uq_approvals_tenant_idempotency UNIQUE (tenant_id, idempotency_token_digest),
    CONSTRAINT ck_approvals_status CHECK (status IN ('pending', 'approved', 'rejected', 'revoked', 'consumed', 'expired')),
    CONSTRAINT ck_approvals_requester_identity CHECK (
        (requesting_actor_type = 'agent' AND requesting_agent_id IS NOT NULL AND requesting_operator_id IS NULL) OR
        (requesting_actor_type = 'operator' AND requesting_operator_id IS NOT NULL AND requesting_agent_id IS NULL)
    ),
    CONSTRAINT ck_approvals_lifecycle_state_metadata CHECK (
        (status = 'pending' 
         AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL 
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        OR
        (status IN ('rejected', 'revoked') 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        OR
        (status = 'approved' 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        OR
        (status = 'consumed' 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NOT NULL AND consumed_by_actor_type IS NOT NULL 
         AND ((consumed_by_actor_type = 'agent' AND consumed_by_agent_id IS NOT NULL AND consumed_by_operator_id IS NULL) OR
              (consumed_by_actor_type = 'operator' AND consumed_by_operator_id IS NOT NULL AND consumed_by_agent_id IS NULL)))
        OR
        (status = 'expired' 
         AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL 
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
        OR
        (status = 'expired' 
         AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
         AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
              (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
         AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    ),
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
```

#### 2.5 Dispatches with Monotonic Counter, Execution ID & Binding Digest (C135, C137, C142, C150)
```sql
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
    CONSTRAINT ck_dispatches_lease_state CHECK (
        (status = 'claimed' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND active_attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL) OR
        (status = 'in_flight' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND active_attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL AND execution_started_at IS NOT NULL) OR
        (status IN ('queued', 'failed_retryable', 'uncertain', 'dead_letter') AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND active_attempt_id IS NULL AND lease_expires_at IS NULL) OR
        (status = 'completed' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND active_attempt_id IS NULL AND lease_expires_at IS NULL AND execution_completed_at IS NOT NULL)
    ),
    CONSTRAINT fk_dispatches_approval FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatches_worker FOREIGN KEY (tenant_id, claimed_by_worker_id)
        REFERENCES public.registered_workers(tenant_id, worker_id) ON DELETE RESTRICT
);
```

#### 2.6 Attempt Ledger with Polymorphic FKs & Partial Unique Indexes (C140, C142)
```sql
CREATE TABLE public.dispatch_attempt_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    dispatch_id UUID NOT NULL,
    attempt_id UUID NOT NULL,
    attempt_number INT NOT NULL,
    fencing_counter BIGINT NOT NULL,
    event_type TEXT NOT NULL,
    
    -- Polymorphic Identity Columns (C140)
    actor_type TEXT NOT NULL,
    worker_id TEXT,
    operator_id TEXT,
    agent_id TEXT,
    system_actor_id TEXT,
    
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
    -- Mutual Exclusivity Constraint across all 4 actor types (C140)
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
    
    -- Separate Tenant-Scoped and System Foreign Keys (C140)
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

-- Partial Unique Index 1: Exactly one lifecycle event per attempt (C129, C142)
CREATE UNIQUE INDEX uq_dispatch_attempt_lifecycle_event
ON public.dispatch_attempt_events (tenant_id, dispatch_id, attempt_id, event_type)
WHERE event_type <> 'heartbeat';

-- Partial Unique Index 2: Sequential heartbeats per attempt (C129)
CREATE UNIQUE INDEX uq_dispatch_attempt_heartbeat_sequence
ON public.dispatch_attempt_events (tenant_id, dispatch_id, attempt_id, heartbeat_sequence)
WHERE event_type = 'heartbeat';
```

---

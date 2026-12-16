-- test_v3_16_pg_suite.sql
-- PostgreSQL Automated Integration Test Harness for Phase 2.5 V3.16 Architecture
-- Designed for execution on a disposable, isolated PostgreSQL instance.
-- NEVER execute on production or existing shared database!

\set ON_ERROR_STOP on

BEGIN;

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Clean temporary test schema
DROP SCHEMA IF EXISTS test_v3_16 CASCADE;
CREATE SCHEMA test_v3_16;
SET search_path = test_v3_16, public, pg_temp;

-- 1. Setup Roles (simulated for test session)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_admin') THEN
        CREATE ROLE agentops_admin;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_definer') THEN
        CREATE ROLE agentops_definer;
    END IF;
END $$;

-- 2. System Actors Table (C130)
CREATE TABLE system_actors (
    system_actor_id TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

INSERT INTO system_actors (system_actor_id, description, is_active) VALUES
    ('system:sweeper', 'Automated lease sweeper and timeout reconciler', TRUE),
    ('system:database', 'Internal database engine maintenance procedures', TRUE),
    ('system:reconciler', 'Transactional outbox state reconciler', TRUE);

-- 3. Base Entities
CREATE TABLE agents (
    tenant_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    name TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    permissions JSONB NOT NULL DEFAULT '{}'::jsonb,
    PRIMARY KEY (tenant_id, agent_id)
);

CREATE TABLE operators (
    tenant_id TEXT NOT NULL,
    operator_id TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_revoked BOOLEAN NOT NULL DEFAULT FALSE,
    permissions JSONB NOT NULL DEFAULT '{"approval:approve": true, "approval:reject": true, "approval:revoke": true, "dispatch:cancel": true, "dispatch:reconcile": true}'::jsonb,
    PRIMARY KEY (tenant_id, operator_id)
);

-- C133: Worker max lease duration strictly 5 to 300 seconds
CREATE TABLE registered_workers (
    tenant_id TEXT NOT NULL,
    worker_id TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    max_lease_duration_seconds INT NOT NULL DEFAULT 300,
    PRIMARY KEY (tenant_id, worker_id),
    CONSTRAINT ck_registered_workers_max_lease CHECK (max_lease_duration_seconds >= 5 AND max_lease_duration_seconds <= 300)
);

CREATE TABLE tool_registry (
    tenant_id TEXT NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    contract_digest TEXT NOT NULL,
    is_idempotent BOOLEAN NOT NULL,
    max_retries INT NOT NULL DEFAULT 3,
    status TEXT NOT NULL DEFAULT 'active',
    retirement_grace_deadline TIMESTAMPTZ,
    PRIMARY KEY (tenant_id, tool_identifier, tool_version),
    CONSTRAINT ck_tool_registry_status CHECK (status IN ('active', 'deprecated', 'disabled')),
    CONSTRAINT ck_tool_registry_max_retries CHECK (max_retries >= 0 AND max_retries <= 10)
);

-- C134: Unique constraint on (tenant_id, idempotency_token_digest)
CREATE TABLE approvals (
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
    CONSTRAINT ck_approvals_status CHECK (status IN ('pending', 'approved', 'rejected', 'revoked', 'expired', 'consumed')),
    CONSTRAINT ck_approvals_requester_actor CHECK (
        (requesting_actor_type = 'agent' AND requesting_agent_id IS NOT NULL AND requesting_operator_id IS NULL) OR
        (requesting_actor_type = 'operator' AND requesting_operator_id IS NOT NULL AND requesting_agent_id IS NULL)
    ),
    CONSTRAINT ck_approvals_decider_actor CHECK (
        (status NOT IN ('approved', 'rejected', 'revoked', 'consumed')) OR
        (decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
        (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL)
    ),
    CONSTRAINT ck_approvals_consumer_actor CHECK (
        (status <> 'consumed') OR
        (consumed_by_actor_type = 'agent' AND consumed_by_agent_id IS NOT NULL AND consumed_by_operator_id IS NULL) OR
        (consumed_by_actor_type = 'operator' AND consumed_by_operator_id IS NOT NULL AND consumed_by_agent_id IS NULL)
    )
);

-- C135, C137, C138, C142, C150: Dispatches with execution_binding_digest, attempt_counter
CREATE TABLE tool_execution_dispatches (
    dispatch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id TEXT NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    arguments JSONB NOT NULL,
    execution_binding JSONB NOT NULL,
    execution_binding_digest TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    fencing_counter BIGINT NOT NULL DEFAULT 1,
    attempt_counter INT NOT NULL DEFAULT 0,
    retry_count INT NOT NULL DEFAULT 0,
    max_retries INT NOT NULL DEFAULT 3,
    claim_timeout_count INT NOT NULL DEFAULT 0,
    heartbeat_counter INT NOT NULL DEFAULT 0,
    claimed_by_worker_id TEXT,
    active_attempt_id UUID,
    lease_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_dispatches_tenant_dispatch UNIQUE (tenant_id, dispatch_id),
    CONSTRAINT uq_dispatches_tenant_execution UNIQUE (tenant_id, execution_id),
    CONSTRAINT fk_dispatches_approval FOREIGN KEY (tenant_id, approval_id)
        REFERENCES approvals (tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT ck_dispatches_status CHECK (
        status IN ('queued', 'claimed', 'in_flight', 'completed', 'failed_retryable', 'failed_terminal', 'cancelled', 'dead_letter', 'uncertain')
    )
);

-- C140: Attempt Events with Polymorphic Actor Columns & Separate Foreign Keys
CREATE TABLE dispatch_attempt_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    dispatch_id UUID NOT NULL,
    attempt_id UUID NOT NULL,
    attempt_number INT NOT NULL,
    event_type TEXT NOT NULL,
    
    actor_type TEXT NOT NULL,
    worker_id TEXT,
    operator_id TEXT,
    agent_id TEXT,
    system_actor_id TEXT,
    
    heartbeat_sequence INT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT fk_dispatch_attempts_dispatch FOREIGN KEY (tenant_id, dispatch_id)
        REFERENCES tool_execution_dispatches (tenant_id, dispatch_id) ON DELETE RESTRICT,
    CONSTRAINT ck_dispatch_attempts_actor_type CHECK (actor_type IN ('worker', 'operator', 'agent', 'system')),
    CONSTRAINT ck_dispatch_attempts_event_type CHECK (
        event_type IN ('claimed', 'started', 'heartbeat', 'completed', 'failed_retryable', 'failed_terminal', 'timed_out', 'cancelled', 'uncertain', 'dead_letter', 'reconciled')
    ),
    -- C140: Mutual Exclusivity across all 4 actor columns
    CONSTRAINT ck_dispatch_attempts_actor_identity CHECK (
        (actor_type = 'worker' AND worker_id IS NOT NULL AND operator_id IS NULL AND agent_id IS NULL AND system_actor_id IS NULL) OR
        (actor_type = 'operator' AND operator_id IS NOT NULL AND worker_id IS NULL AND agent_id IS NULL AND system_actor_id IS NULL) OR
        (actor_type = 'agent' AND agent_id IS NOT NULL AND worker_id IS NULL AND operator_id IS NULL AND system_actor_id IS NULL) OR
        (actor_type = 'system' AND system_actor_id IS NOT NULL AND worker_id IS NULL AND operator_id IS NULL AND agent_id IS NULL)
    ),
    CONSTRAINT ck_dispatch_attempts_heartbeat_seq CHECK (
        (event_type = 'heartbeat' AND heartbeat_sequence IS NOT NULL AND heartbeat_sequence > 0) OR
        (event_type <> 'heartbeat' AND heartbeat_sequence IS NULL)
    ),
    -- C140: Separate Relational Foreign Keys
    CONSTRAINT fk_dispatch_attempts_worker FOREIGN KEY (tenant_id, worker_id)
        REFERENCES registered_workers (tenant_id, worker_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_operator FOREIGN KEY (tenant_id, operator_id)
        REFERENCES operators (tenant_id, operator_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_agent FOREIGN KEY (tenant_id, agent_id)
        REFERENCES agents (tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_system_actor FOREIGN KEY (system_actor_id)
        REFERENCES system_actors (system_actor_id) ON DELETE RESTRICT
);

-- C129, C142: Partial Unique Index 1 (Lifecycle non-heartbeat events: exactly 1 per attempt)
CREATE UNIQUE INDEX uq_dispatch_attempt_lifecycle_event
    ON dispatch_attempt_events (tenant_id, dispatch_id, attempt_id, event_type)
    WHERE event_type <> 'heartbeat';

-- C129: Partial Unique Index 2 (Heartbeat events: exactly 1 per sequence per attempt)
CREATE UNIQUE INDEX uq_dispatch_attempt_heartbeat_sequence
    ON dispatch_attempt_events (tenant_id, dispatch_id, attempt_id, heartbeat_sequence)
    WHERE event_type = 'heartbeat';

-- 4. Sample Integration Verification Blocks
DO $$
DECLARE
    v_app_id UUID;
    v_disp_id UUID;
    v_attempt_1 UUID := gen_random_uuid();
    v_attempt_2 UUID := gen_random_uuid();
BEGIN
    RAISE NOTICE 'Starting V3.16 PostgreSQL Schema & Constraint Verification...';

    INSERT INTO agents (tenant_id, agent_id, name) VALUES ('t1', 'ag1', 'Agent 1');
    INSERT INTO operators (tenant_id, operator_id) VALUES ('t1', 'op1');
    INSERT INTO registered_workers (tenant_id, worker_id, max_lease_duration_seconds) VALUES ('t1', 'w1', 120);

    -- Insert approval
    INSERT INTO approvals (
        tenant_id, action_id, requesting_actor_type, requesting_agent_id,
        tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest,
        idempotency_token_digest, target_resource, execution_binding, arguments, expires_at
    ) VALUES (
        't1', gen_random_uuid(), 'agent', 'ag1',
        'run_backup', '1.0.0', 'c_digest', 'a_digest',
        'idem_digest_1', 'res1', '{"binding_version": "1"}'::jsonb, '{}'::jsonb, clock_timestamp() + interval '1 hour'
    ) RETURNING approval_id INTO v_app_id;

    -- Insert dispatch with binding digest (C150)
    INSERT INTO tool_execution_dispatches (
        tenant_id, approval_id, execution_id, tool_identifier, tool_version,
        arguments, execution_binding, execution_binding_digest
    ) VALUES (
        't1', v_app_id, 'exec-12345', 'run_backup', '1.0.0',
        '{}'::jsonb, '{"binding_version": "1"}'::jsonb, 'binding_digest_1'
    ) RETURNING dispatch_id INTO v_disp_id;

    -- Test C140: Worker attempt event references registered_workers (NOT system_actors)
    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, event_type, actor_type, worker_id
    ) VALUES (
        't1', v_disp_id, v_attempt_1, 1, 'claimed', 'worker', 'w1'
    );

    -- Test C140: System attempt event references system_actors
    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, event_type, actor_type, system_actor_id
    ) VALUES (
        't1', v_disp_id, v_attempt_1, 1, 'timed_out', 'system', 'system:sweeper'
    );

    -- Test C142: Attempt 2 has distinct attempt_id, so its 'claimed' event does NOT collide!
    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, event_type, actor_type, worker_id
    ) VALUES (
        't1', v_disp_id, v_attempt_2, 2, 'claimed', 'worker', 'w1'
    );

    -- Verify that duplicate lifecycle event on the SAME attempt_id IS rejected
    BEGIN
        INSERT INTO dispatch_attempt_events (
            tenant_id, dispatch_id, attempt_id, attempt_number, event_type, actor_type, worker_id
        ) VALUES (
            't1', v_disp_id, v_attempt_2, 2, 'claimed', 'worker', 'w1'
        );
        RAISE EXCEPTION 'TEST_FAILED: Duplicate event on same attempt should have been rejected by uq_dispatch_attempt_lifecycle_event';
    EXCEPTION
        WHEN unique_violation THEN
            RAISE NOTICE 'PASSED: Duplicate lifecycle event rejected as expected by partial unique index';
    END;

    -- Verify C140: Worker event referencing unknown worker fails FK
    BEGIN
        INSERT INTO dispatch_attempt_events (
            tenant_id, dispatch_id, attempt_id, attempt_number, event_type, actor_type, worker_id
        ) VALUES (
            't1', v_disp_id, gen_random_uuid(), 3, 'claimed', 'worker', 'unknown_worker'
        );
        RAISE EXCEPTION 'TEST_FAILED: Unknown worker should have failed FK fk_dispatch_attempts_worker';
    EXCEPTION
        WHEN foreign_key_violation THEN
            RAISE NOTICE 'PASSED: Unknown worker rejected as expected by foreign key';
    END;

    RAISE NOTICE 'All PostgreSQL V3.16 Schema Assertions Passed Successfully!';
END $$;

ROLLBACK;

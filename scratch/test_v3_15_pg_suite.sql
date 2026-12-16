-- test_v3_15_pg_suite.sql
-- PostgreSQL Automated Integration Test Harness for Phase 2.5 V3.15 Architecture
-- Designed for execution on a disposable, isolated PostgreSQL instance.
-- NEVER execute on production or existing shared database!

\set ON_ERROR_STOP on

BEGIN;

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Clean temporary test schema
DROP SCHEMA IF EXISTS test_v3_15 CASCADE;
CREATE SCHEMA test_v3_15;
SET search_path = test_v3_15, public, pg_temp;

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
    permissions JSONB NOT NULL DEFAULT '{"approval:approve": true, "approval:reject": true, "approval:revoke": true, "dispatch:cancel": true}'::jsonb,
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

-- C135, C137, C138: Dispatches with execution_id unique, claim_timeout_count, heartbeat_counter
CREATE TABLE tool_execution_dispatches (
    dispatch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id TEXT NOT NULL,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    fencing_token BIGINT NOT NULL DEFAULT 1,
    retry_count INT NOT NULL DEFAULT 0,
    max_retries INT NOT NULL DEFAULT 3,
    claim_timeout_count INT NOT NULL DEFAULT 0,
    heartbeat_counter INT NOT NULL DEFAULT 0,
    claimed_by_worker_id TEXT,
    lease_expires_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_dispatches_tenant_dispatch UNIQUE (tenant_id, dispatch_id),
    CONSTRAINT uq_dispatches_tenant_execution UNIQUE (tenant_id, execution_id),
    CONSTRAINT fk_dispatches_approval FOREIGN KEY (tenant_id, approval_id)
        REFERENCES approvals (tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT ck_dispatches_status CHECK (
        status IN ('queued', 'claimed', 'in_flight', 'completed', 'failed_retryable', 'failed_terminal', 'cancelled', 'dead_letter')
    )
);

-- C129, C130: Attempt Events with Relational System Actor FK and Partial Unique Indexes
CREATE TABLE dispatch_attempt_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    dispatch_id UUID NOT NULL,
    attempt_number INT NOT NULL,
    event_type TEXT NOT NULL,
    heartbeat_sequence INT,
    actor_type TEXT NOT NULL,
    actor_id TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT fk_dispatch_attempts_dispatch FOREIGN KEY (tenant_id, dispatch_id)
        REFERENCES tool_execution_dispatches (tenant_id, dispatch_id) ON DELETE RESTRICT,
    CONSTRAINT ck_dispatch_attempts_actor_type CHECK (actor_type IN ('worker', 'operator', 'agent', 'system')),
    CONSTRAINT ck_dispatch_attempts_event_type CHECK (
        event_type IN ('claimed', 'in_flight', 'heartbeat', 'completed', 'failed_retryable', 'failed_terminal', 'timed_out', 'cancelled')
    ),
    CONSTRAINT ck_dispatch_attempts_heartbeat_seq CHECK (
        (event_type = 'heartbeat' AND heartbeat_sequence IS NOT NULL AND heartbeat_sequence > 0) OR
        (event_type <> 'heartbeat' AND heartbeat_sequence IS NULL)
    )
);

-- C129: Partial Unique Index 1 (Lifecycle non-heartbeat events: exactly 1 per attempt)
CREATE UNIQUE INDEX uq_dispatch_attempt_lifecycle_event
    ON dispatch_attempt_events (tenant_id, dispatch_id, attempt_number, event_type)
    WHERE event_type <> 'heartbeat';

-- C129: Partial Unique Index 2 (Heartbeat events: exactly 1 per sequence per attempt)
CREATE UNIQUE INDEX uq_dispatch_attempt_heartbeat_sequence
    ON dispatch_attempt_events (tenant_id, dispatch_id, attempt_number, heartbeat_sequence)
    WHERE event_type = 'heartbeat';

-- C130: Foreign Key to system_actors
ALTER TABLE dispatch_attempt_events
    ADD CONSTRAINT fk_dispatch_attempts_system_actor
    FOREIGN KEY (actor_id) REFERENCES system_actors (system_actor_id)
    ON DELETE RESTRICT;

-- 4. Sample Integration Verification Blocks
DO $$
DECLARE
    v_app_id UUID;
    v_disp_id UUID;
BEGIN
    RAISE NOTICE 'Starting V3.15 PostgreSQL Schema Verification...';

    -- Test C130: System actors exist and can be referenced
    INSERT INTO agents (tenant_id, agent_id, name) VALUES ('t1', 'ag1', 'Agent 1');
    INSERT INTO operators (tenant_id, operator_id) VALUES ('t1', 'op1');
    INSERT INTO registered_workers (tenant_id, worker_id, max_lease_duration_seconds) VALUES ('t1', 'w1', 120);

    -- Test C134: Approval insertion & uniqueness
    INSERT INTO approvals (
        tenant_id, action_id, requesting_actor_type, requesting_agent_id,
        tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest,
        idempotency_token_digest, target_resource, execution_binding, arguments, expires_at
    ) VALUES (
        't1', gen_random_uuid(), 'agent', 'ag1',
        'run_backup', '1.0.0', 'c_digest', 'a_digest',
        'idem_digest_1', 'res1', '{"binding_version": "1"}'::jsonb, '{}'::jsonb, clock_timestamp() + interval '1 hour'
    ) RETURNING approval_id INTO v_app_id;

    -- Test C137: Dispatch with execution_id
    INSERT INTO tool_execution_dispatches (
        tenant_id, approval_id, execution_id, tool_identifier, tool_version
    ) VALUES (
        't1', v_app_id, 'exec-12345', 'run_backup', '1.0.0'
    ) RETURNING dispatch_id INTO v_disp_id;

    -- Test C129 & C130: Insert lifecycle event with system actor
    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_number, event_type, actor_type, actor_id
    ) VALUES (
        't1', v_disp_id, 1, 'claimed', 'system', 'system:sweeper'
    );

    -- Verify duplicate lifecycle event is rejected
    BEGIN
        INSERT INTO dispatch_attempt_events (
            tenant_id, dispatch_id, attempt_number, event_type, actor_type, actor_id
        ) VALUES (
            't1', v_disp_id, 1, 'claimed', 'system', 'system:sweeper'
        );
        RAISE EXCEPTION 'TEST_FAILED: Duplicate lifecycle event should have been rejected by uq_dispatch_attempt_lifecycle_event';
    EXCEPTION
        WHEN unique_violation THEN
            RAISE NOTICE 'PASSED: Duplicate lifecycle event rejected as expected';
    END;

    -- Test C129: Insert heartbeats
    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_number, event_type, heartbeat_sequence, actor_type, actor_id
    ) VALUES (
        't1', v_disp_id, 1, 'heartbeat', 1, 'system', 'system:sweeper'
    );
    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_number, event_type, heartbeat_sequence, actor_type, actor_id
    ) VALUES (
        't1', v_disp_id, 1, 'heartbeat', 2, 'system', 'system:sweeper'
    );

    -- Verify duplicate heartbeat sequence is rejected
    BEGIN
        INSERT INTO dispatch_attempt_events (
            tenant_id, dispatch_id, attempt_number, event_type, heartbeat_sequence, actor_type, actor_id
        ) VALUES (
            't1', v_disp_id, 1, 'heartbeat', 1, 'system', 'system:sweeper'
        );
        RAISE EXCEPTION 'TEST_FAILED: Duplicate heartbeat sequence should have been rejected by uq_dispatch_attempt_heartbeat_sequence';
    EXCEPTION
        WHEN unique_violation THEN
            RAISE NOTICE 'PASSED: Duplicate heartbeat sequence rejected as expected';
    END;

    -- Test C130: Unknown system actor rejected by FK
    BEGIN
        INSERT INTO dispatch_attempt_events (
            tenant_id, dispatch_id, attempt_number, event_type, actor_type, actor_id
        ) VALUES (
            't1', v_disp_id, 1, 'timed_out', 'system', 'system:unregistered_actor'
        );
        RAISE EXCEPTION 'TEST_FAILED: Unregistered system actor should have been rejected by foreign key';
    EXCEPTION
        WHEN foreign_key_violation THEN
            RAISE NOTICE 'PASSED: Unregistered system actor rejected as expected';
    END;

    RAISE NOTICE 'All PostgreSQL V3.15 Schema Assertions Passed Successfully!';
END $$;

ROLLBACK;

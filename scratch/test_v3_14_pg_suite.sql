-- test_v3_14_pg_suite.sql
-- PostgreSQL Automated Integration Test Harness for Phase 2.5 V3.14 Architecture
-- Designed for execution on a disposable, isolated PostgreSQL instance.
-- NEVER execute on production or existing shared database!

\set ON_ERROR_STOP on

BEGIN;

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

-- Clean temporary test schema
DROP SCHEMA IF EXISTS test_v3_14 CASCADE;
CREATE SCHEMA test_v3_14;
SET search_path = test_v3_14, public, pg_temp;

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

-- 2. Create Base Tables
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
    PRIMARY KEY (tenant_id, operator_id)
);

CREATE TABLE registered_workers (
    tenant_id TEXT NOT NULL,
    worker_id TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    max_lease_duration_seconds INT NOT NULL DEFAULT 300,
    PRIMARY KEY (tenant_id, worker_id),
    CONSTRAINT ck_registered_workers_max_lease CHECK (max_lease_duration_seconds >= 5 AND max_lease_duration_seconds <= 3600)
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
    CONSTRAINT ck_approvals_status CHECK (
        status IN ('pending', 'approved', 'rejected', 'revoked', 'consumed', 'expired')
    ),
    CONSTRAINT ck_approvals_requester_identity CHECK (
        (requesting_actor_type = 'agent' AND requesting_agent_id IS NOT NULL AND requesting_operator_id IS NULL) OR
        (requesting_actor_type = 'operator' AND requesting_operator_id IS NOT NULL AND requesting_agent_id IS NULL)
    ),
    CONSTRAINT ck_approvals_lifecycle_state_metadata CHECK (
        (status = 'pending' AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL) OR
        (status IN ('rejected', 'revoked') AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL AND 
            ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
             (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL)) AND
            consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL) OR
        (status = 'approved' AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL AND 
            ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
             (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL)) AND
            consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL) OR
        (status = 'consumed' AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL AND 
            ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
             (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL)) AND
            consumed_at IS NOT NULL AND consumed_by_actor_type IS NOT NULL AND
            ((consumed_by_actor_type = 'agent' AND consumed_by_agent_id IS NOT NULL AND consumed_by_operator_id IS NULL) OR
             (consumed_by_actor_type = 'operator' AND consumed_by_operator_id IS NOT NULL AND consumed_by_agent_id IS NULL))) OR
        (status = 'expired' AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL) OR
        (status = 'expired' AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL AND 
            ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
             (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL)) AND
            consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    ),
    CONSTRAINT fk_approvals_tool FOREIGN KEY (tenant_id, tool_identifier, tool_version)
        REFERENCES tool_registry(tenant_id, tool_identifier, tool_version) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_requesting_agent FOREIGN KEY (tenant_id, requesting_agent_id)
        REFERENCES agents(tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_requesting_operator FOREIGN KEY (tenant_id, requesting_operator_id)
        REFERENCES operators(tenant_id, operator_id) ON DELETE RESTRICT
);

CREATE TABLE tool_execution_dispatches (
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
    claimed_by_worker_id TEXT,
    lease_token UUID,
    active_attempt_id UUID,
    lease_expires_at TIMESTAMPTZ,
    fencing_counter BIGINT NOT NULL DEFAULT 0,
    attempt_counter INT NOT NULL DEFAULT 0,
    retry_count INT NOT NULL DEFAULT 0,
    max_retries INT NOT NULL DEFAULT 3,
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
    CONSTRAINT ck_dispatches_lease_state CHECK (
        (status = 'claimed' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND active_attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL) OR
        (status = 'in_flight' AND claimed_by_worker_id IS NOT NULL AND lease_token IS NOT NULL AND active_attempt_id IS NOT NULL AND lease_expires_at IS NOT NULL AND execution_started_at IS NOT NULL) OR
        (status IN ('queued', 'failed_retryable', 'uncertain', 'dead_letter') AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND active_attempt_id IS NULL AND lease_expires_at IS NULL) OR
        (status = 'completed' AND claimed_by_worker_id IS NULL AND lease_token IS NULL AND active_attempt_id IS NULL AND lease_expires_at IS NULL AND execution_completed_at IS NOT NULL)
    ),
    CONSTRAINT fk_dispatches_approval FOREIGN KEY (tenant_id, approval_id)
        REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatches_worker FOREIGN KEY (tenant_id, claimed_by_worker_id)
        REFERENCES registered_workers(tenant_id, worker_id) ON DELETE RESTRICT
);

CREATE TABLE dispatch_attempt_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    dispatch_id UUID NOT NULL,
    attempt_id UUID NOT NULL,
    attempt_number INT NOT NULL,
    fencing_counter BIGINT NOT NULL,
    event_type TEXT NOT NULL,
    actor_type TEXT NOT NULL,
    worker_id TEXT,
    operator_id TEXT,
    system_actor_id TEXT,
    heartbeat_sequence INT,
    payload JSONB,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT ck_dispatch_attempt_event_type CHECK (
        event_type IN ('claimed', 'started', 'heartbeat', 'completed', 'failed_retryable', 'uncertain', 'dead_letter', 'reconciled')
    ),
    CONSTRAINT ck_dispatch_attempt_actor_identity CHECK (
        (actor_type = 'worker' AND worker_id IS NOT NULL AND operator_id IS NULL AND system_actor_id IS NULL) OR
        (actor_type = 'operator' AND operator_id IS NOT NULL AND worker_id IS NULL AND system_actor_id IS NULL) OR
        (actor_type = 'system' AND system_actor_id IS NOT NULL AND worker_id IS NULL AND operator_id IS NULL)
    ),
    CONSTRAINT ck_dispatch_attempt_heartbeat_sequence CHECK (
        (event_type = 'heartbeat' AND heartbeat_sequence IS NOT NULL AND heartbeat_sequence >= 1) OR
        (event_type <> 'heartbeat' AND heartbeat_sequence IS NULL)
    ),
    CONSTRAINT uq_dispatch_attempt_events_state UNIQUE (tenant_id, dispatch_id, attempt_id, event_type, heartbeat_sequence),
    CONSTRAINT fk_dispatch_attempts_dispatch FOREIGN KEY (tenant_id, dispatch_id)
        REFERENCES tool_execution_dispatches(tenant_id, dispatch_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_worker FOREIGN KEY (tenant_id, worker_id)
        REFERENCES registered_workers(tenant_id, worker_id) ON DELETE RESTRICT,
    CONSTRAINT fk_dispatch_attempts_operator FOREIGN KEY (tenant_id, operator_id)
        REFERENCES operators(tenant_id, operator_id) ON DELETE RESTRICT
);

-- 3. Immutability Trigger
CREATE OR REPLACE FUNCTION trg_prevent_audit_tampering()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Audit records are append-only. UPDATE, DELETE, and TRUNCATE operations are prohibited.';
END;
$$;

CREATE TRIGGER trg_protect_attempt_events_immutable
BEFORE UPDATE OR DELETE ON dispatch_attempt_events
FOR EACH ROW EXECUTE FUNCTION trg_prevent_audit_tampering();

-- 4. Invariant Seed Data
INSERT INTO agents (tenant_id, agent_id, name, permissions)
VALUES ('tenant-a', 'agent-1', 'Agent One', '{"approval:create": true, "approval:approve": false}'::jsonb);

INSERT INTO operators (tenant_id, operator_id)
VALUES ('tenant-a', 'op-1');

INSERT INTO registered_workers (tenant_id, worker_id, max_lease_duration_seconds)
VALUES ('tenant-a', 'worker-1', 120);

INSERT INTO tool_registry (tenant_id, tool_identifier, tool_version, contract_digest, is_idempotent, max_retries)
VALUES ('tenant-a', 'tool-bash', '1.0', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', true, 2);

-- Test 1: Validate Requester Mutual Exclusivity (C114)
-- Agent requester valid
INSERT INTO approvals (
    tenant_id, action_id, requesting_actor_type, requesting_agent_id, requesting_operator_id,
    tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest, idempotency_token_digest,
    target_resource, max_retries, execution_binding, arguments, status, expires_at
) VALUES (
    'tenant-a', gen_random_uuid(), 'agent', 'agent-1', NULL,
    'tool-bash', '1.0', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'res-1', 2, '{"binding_version": "1"}'::jsonb, '{}'::jsonb, 'pending', clock_timestamp() + interval '1 hour'
);

-- Operator requester valid
INSERT INTO approvals (
    tenant_id, action_id, requesting_actor_type, requesting_agent_id, requesting_operator_id,
    tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest, idempotency_token_digest,
    target_resource, max_retries, execution_binding, arguments, status, expires_at
) VALUES (
    'tenant-a', gen_random_uuid(), 'operator', NULL, 'op-1',
    'tool-bash', '1.0', 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855',
    'res-1', 2, '{"binding_version": "1"}'::jsonb, '{}'::jsonb, 'pending', clock_timestamp() + interval '1 hour'
);

-- Test 2: Composite Tenant FK from Dispatches to Approvals (C116)
INSERT INTO tool_execution_dispatches (
    dispatch_id, tenant_id, execution_id, approval_id, tool_identifier, tool_version,
    arguments, execution_binding, is_idempotent, max_retries, status
) VALUES (
    gen_random_uuid(), 'tenant-a', gen_random_uuid(), (SELECT approval_id FROM approvals LIMIT 1),
    'tool-bash', '1.0', '{}'::jsonb, '{"binding_version": "1"}'::jsonb, true, 2, 'queued'
);

-- Test 3: Multiple Heartbeats Per Attempt (C119)
DO $$
DECLARE
    v_disp_id UUID := (SELECT dispatch_id FROM tool_execution_dispatches LIMIT 1);
    v_att_id UUID := gen_random_uuid();
BEGIN
    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type, actor_type, worker_id, heartbeat_sequence
    ) VALUES (
        'tenant-a', v_disp_id, v_att_id, 1, 1, 'heartbeat', 'worker', 'worker-1', 1
    );

    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type, actor_type, worker_id, heartbeat_sequence
    ) VALUES (
        'tenant-a', v_disp_id, v_att_id, 1, 1, 'heartbeat', 'worker', 'worker-1', 2
    );
END $$;

-- Test 4: Sweeper System Actor Event (C118, C126)
DO $$
DECLARE
    v_disp_id UUID := (SELECT dispatch_id FROM tool_execution_dispatches LIMIT 1);
BEGIN
    INSERT INTO dispatch_attempt_events (
        tenant_id, dispatch_id, attempt_id, attempt_number, fencing_counter, event_type, actor_type, system_actor_id
    ) VALUES (
        'tenant-a', v_disp_id, gen_random_uuid(), 1, 1, 'dead_letter', 'system', 'system:sweeper'
    );
END $$;

ROLLBACK;

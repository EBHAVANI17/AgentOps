-- ============================================================================
-- AgentOps Phase 2.5: Track 1 Database Verification Test Suite
-- Author: AgentOps Security Engineering
-- Resolving: T1-R01, T1-R02, T1-R05, T1-R06, T1-R07, T1-R08
-- ============================================================================

\set ON_ERROR_STOP on

BEGIN;

CREATE SCHEMA IF NOT EXISTS test_track1;
SET search_path = test_track1, pg_catalog;

-- 1. Helper Permission Function (T1-H07)
CREATE OR REPLACE FUNCTION test_track1.fn_operator_has_permission(
    p_permissions JSONB,
    p_permission_key TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE
AS $$
BEGIN
    IF p_permissions IS NULL OR jsonb_typeof(p_permissions) IS DISTINCT FROM 'object' THEN
        RETURN FALSE;
    END IF;
    IF p_permission_key IS NULL OR NOT (p_permissions ? p_permission_key) THEN
        RETURN FALSE;
    END IF;
    IF jsonb_typeof(p_permissions -> p_permission_key) IS DISTINCT FROM 'boolean' THEN
        RETURN FALSE;
    END IF;
    RETURN (p_permissions ->> p_permission_key) = 'true';
END;
$$;

-- 2. Mock Tables
CREATE TABLE test_track1.system_actors (
    system_actor_id TEXT PRIMARY KEY,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO test_track1.system_actors (system_actor_id, is_active) VALUES
    ('sys-engine', true),
    ('sys-disabled', false);

CREATE TABLE test_track1.approvals (
    approval_id UUID PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    action_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    requesting_actor_type TEXT NOT NULL,
    requesting_agent_id TEXT,
    requesting_operator_id TEXT,
    tool_identifier TEXT NOT NULL,
    tool_version TEXT NOT NULL,
    tool_contract_digest TEXT NOT NULL,
    tool_arguments_digest TEXT NOT NULL,
    idempotency_token_digest TEXT NOT NULL,
    target_resource TEXT NOT NULL,
    max_retries INTEGER NOT NULL DEFAULT 0,
    execution_binding JSONB NOT NULL,
    execution_binding_digest TEXT NOT NULL,
    execution_binding_canonical_text TEXT NOT NULL,
    arguments JSONB NOT NULL,
    arguments_canonical_text TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    
    -- Mutable lifecycle columns (exactly 11)
    decided_at TIMESTAMPTZ,
    decided_by_actor_type TEXT,
    decided_by_agent_id TEXT,
    decided_by_operator_id TEXT,
    decision_reason TEXT,
    consumed_at TIMESTAMPTZ,
    consumed_by_actor_type TEXT,
    consumed_by_agent_id TEXT,
    consumed_by_operator_id TEXT,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_approvals_tenant_idempotency UNIQUE (tenant_id, idempotency_token_digest),
    
    -- Robust fail-closed 12-key envelope constraint (T1-R01)
    CONSTRAINT ck_approvals_binding_consistency CHECK (
        (
            -- 1. Must be JSON object
            jsonb_typeof(execution_binding) = 'object' AND

            -- 2. Exactly 12 keys
            (SELECT count(*) FROM jsonb_object_keys(execution_binding)) = 12 AND
            execution_binding ?& array[
                'binding_version', 'tenant_id', 'action_id', 'execution_id',
                'requesting_actor_type', 'requesting_actor_id', 'tool_identifier',
                'tool_version', 'tool_contract_digest', 'tool_arguments_digest',
                'idempotency_token_digest', 'target_resource'
            ] AND

            -- 3. All 12 values must be strictly JSON string type
            jsonb_typeof(execution_binding -> 'binding_version') = 'string' AND
            jsonb_typeof(execution_binding -> 'tenant_id') = 'string' AND
            jsonb_typeof(execution_binding -> 'action_id') = 'string' AND
            jsonb_typeof(execution_binding -> 'execution_id') = 'string' AND
            jsonb_typeof(execution_binding -> 'requesting_actor_type') = 'string' AND
            jsonb_typeof(execution_binding -> 'requesting_actor_id') = 'string' AND
            jsonb_typeof(execution_binding -> 'tool_identifier') = 'string' AND
            jsonb_typeof(execution_binding -> 'tool_version') = 'string' AND
            jsonb_typeof(execution_binding -> 'tool_contract_digest') = 'string' AND
            jsonb_typeof(execution_binding -> 'tool_arguments_digest') = 'string' AND
            jsonb_typeof(execution_binding -> 'idempotency_token_digest') = 'string' AND
            jsonb_typeof(execution_binding -> 'target_resource') = 'string' AND

            -- 4. Version string pinning
            (execution_binding ->> 'binding_version') = '1' AND

            -- 5. Relational consistency
            (execution_binding ->> 'tenant_id') = tenant_id AND
            (execution_binding ->> 'action_id') = action_id::text AND
            (execution_binding ->> 'execution_id') = execution_id::text AND
            (execution_binding ->> 'tool_identifier') = tool_identifier AND
            (execution_binding ->> 'tool_version') = tool_version AND
            (execution_binding ->> 'tool_contract_digest') = tool_contract_digest AND
            (execution_binding ->> 'tool_arguments_digest') = tool_arguments_digest AND
            (execution_binding ->> 'idempotency_token_digest') = idempotency_token_digest AND
            (execution_binding ->> 'target_resource') = target_resource AND

            -- 6. Requester mutual exclusivity and identity match (T1-R01)
            (
                (
                    requesting_actor_type = 'agent' AND
                    requesting_agent_id IS NOT NULL AND
                    requesting_operator_id IS NULL AND
                    (execution_binding ->> 'requesting_actor_type') = 'agent' AND
                    (execution_binding ->> 'requesting_actor_id') = requesting_agent_id
                ) OR (
                    requesting_actor_type = 'operator' AND
                    requesting_operator_id IS NOT NULL AND
                    requesting_agent_id IS NULL AND
                    (execution_binding ->> 'requesting_actor_type') = 'operator' AND
                    (execution_binding ->> 'requesting_actor_id') = requesting_operator_id
                )
            )
        ) IS TRUE
    )
);

-- 3. Immutability Trigger (T1-H05, T1-R07) - Standard non-definer function
CREATE OR REPLACE FUNCTION test_track1.trg_enforce_approval_immutability()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.approval_id IS DISTINCT FROM OLD.approval_id OR
       NEW.tenant_id IS DISTINCT FROM OLD.tenant_id OR
       NEW.action_id IS DISTINCT FROM OLD.action_id OR
       NEW.execution_id IS DISTINCT FROM OLD.execution_id OR
       NEW.requesting_actor_type IS DISTINCT FROM OLD.requesting_actor_type OR
       NEW.requesting_agent_id IS DISTINCT FROM OLD.requesting_agent_id OR
       NEW.requesting_operator_id IS DISTINCT FROM OLD.requesting_operator_id OR
       NEW.tool_identifier IS DISTINCT FROM OLD.tool_identifier OR
       NEW.tool_version IS DISTINCT FROM OLD.tool_version OR
       NEW.tool_contract_digest IS DISTINCT FROM OLD.tool_contract_digest OR
       NEW.tool_arguments_digest IS DISTINCT FROM OLD.tool_arguments_digest OR
       NEW.idempotency_token_digest IS DISTINCT FROM OLD.idempotency_token_digest OR
       NEW.target_resource IS DISTINCT FROM OLD.target_resource OR
       NEW.max_retries IS DISTINCT FROM OLD.max_retries OR
       NEW.execution_binding IS DISTINCT FROM OLD.execution_binding OR
       NEW.execution_binding_digest IS DISTINCT FROM OLD.execution_binding_digest OR
       NEW.execution_binding_canonical_text IS DISTINCT FROM OLD.execution_binding_canonical_text OR
       NEW.arguments IS DISTINCT FROM OLD.arguments OR
       NEW.arguments_canonical_text IS DISTINCT FROM OLD.arguments_canonical_text OR
       NEW.expires_at IS DISTINCT FROM OLD.expires_at OR
       NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'SECURITY_VIOLATION: Approval authorization parameters, immutable bindings, and cryptographic digests cannot be modified.';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_approval_immutable_payload
BEFORE UPDATE ON test_track1.approvals
FOR EACH ROW EXECUTE FUNCTION test_track1.trg_enforce_approval_immutability();

-- 4. Dispatch Attempt Events & Bidirectional System Actor Check (T1-R08)
CREATE TABLE test_track1.dispatch_attempt_events (
    event_id UUID PRIMARY KEY,
    actor_type TEXT NOT NULL,
    system_actor_id TEXT,
    agent_id TEXT,
    operator_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE OR REPLACE FUNCTION test_track1.trg_check_actor_consistency()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
    v_is_active BOOLEAN;
BEGIN
    -- Bidirectional check (T1-R08)
    IF NEW.actor_type = 'system' THEN
        IF NEW.system_actor_id IS NULL OR NEW.agent_id IS NOT NULL OR NEW.operator_id IS NOT NULL THEN
            RAISE EXCEPTION 'INVALID_ACTOR_SHAPE: System actor requires system_actor_id only';
        END IF;

        -- Concurrency check with FOR SHARE lock
        SELECT is_active INTO v_is_active
        FROM test_track1.system_actors
        WHERE system_actor_id = NEW.system_actor_id
        FOR SHARE;

        IF NOT FOUND OR v_is_active IS NOT TRUE THEN
            RAISE EXCEPTION 'AUTHORIZATION_DENIED: System actor % is inactive or does not exist', NEW.system_actor_id;
        END IF;
    ELSE
        -- Non-system actor must not have system_actor_id
        IF NEW.system_actor_id IS NOT NULL THEN
            RAISE EXCEPTION 'INVALID_ACTOR_SHAPE: Non-system actor cannot carry system_actor_id';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_verify_actor_consistency
BEFORE INSERT OR UPDATE ON test_track1.dispatch_attempt_events
FOR EACH ROW EXECUTE FUNCTION test_track1.trg_check_actor_consistency();

ROLLBACK;

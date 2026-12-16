# Phase 2.5 — Architecture Version 3.8 to Version 3.9 Change Log

This document records the exact architectural changes between Version 3.8 and Version 3.9 of the Phase 2.5 Architecture Specification, remediating independent review findings **C45 through C55**.

---

## 1. Executive Summary of Remediations (C45–C55)

| Finding | Severity | Root Cause in V3.8 | Architectural Remediation in Version 3.9 | Primary Sections |
| :--- | :--- | :--- | :--- | :--- |
| **C45: Idempotency classification caller-controlled** | Critical Security Blocker | Derived `is_idempotent` from caller-controlled argument property `v_rec.arguments ->> '$is_idempotent'`. | Created authoritative, versioned `public.tool_registry`. Approval creation binds `tool_version`, `contract_digest`, `is_idempotent`, and `max_retries` from registry. Consumption re-verifies registry and ignores argument values. | Section 5.1.1, 7.2, 7.5, 11 |
| **C46: Execution binding insufficiently validated & random fallback** | Critical Relational Blocker | Allowed null execution binding, used `COALESCE(..., gen_random_uuid())` fallback, and did not recompute argument hash at consumption. | Defined strict execution binding schema (v1.0); mandated non-null, valid execution ID ($\ge 8$ chars); recomputed canonical argument hash at consumption; verified tool name, version, and contract digest against approved row. Removed random fallback. | Section 6.1, 6.2, 7.5 |
| **C47: Denial-event handling incomplete & FK failure on missing IDs** | Critical Audit Blocker | Attempted to log denials in `public.approval_events`, which caused FK violations when approval or agent was non-existent. Expiration update omitted row-count check. | Architected a dual-event model: (1) `public.approval_events` for valid approval lifecycles; (2) `public.security_denial_events` for security/authorization denials without FK constraints on non-existent IDs. Formally specified nonce consumption and transaction rollback matrix. | Section 5.1.4, 5.1.5, 7.1–7.5 |
| **C48: Operator foreign-key model inconsistent** | Critical Relational Blocker | Added `actor_type = 'operator'` to `approval_events` while `actor_id` referenced `public.agents`, causing FK violations for human operators. | Created `public.operators` registry. Refactored `approval_events` with separate nullable foreign keys: `agent_actor_id REFERENCES agents` and `operator_actor_id REFERENCES operators`. Check constraint enforces mutual exclusivity. | Section 5.1.2, 5.1.4, 10.6 |
| **C49: Transition trigger does not enforce exclusive reconciliation** | Critical Privilege Blocker | Triggers allowed status transitions without verifying caller role or procedure origin. Direct `UPDATE` could be called by runtime/workers. | Revoked all direct `INSERT/UPDATE/DELETE/TRUNCATE` privileges on `tool_execution_dispatches` from runtime and worker roles. Outbox mutations permitted solely through dedicated `SECURITY DEFINER` procedures. Added trigger validating execution context. | Section 4.2, 5.1.7, 10.3–10.6 |
| **C50: Fencing counter not enforced at database boundary** | High Concurrency Blocker | Fencing counter increment was not enforced in trigger; worker procedures lacked lease token ownership and fencing validation. | Defined full suite of stored procedures (`dispatch_claim`, `dispatch_mark_in_flight`, `dispatch_heartbeat`, `dispatch_complete`, `dispatch_fail_retryable`, `dispatch_recover_stale_leases`). Monotonically advances `fencing_counter`. Rejects stale lease tokens. | Section 10.3–10.5 |
| **C51: Incomplete outbox state column invariants** | High Relational Blocker | Outbox check constraints lacked complete column nullability and timestamp constraints across all states. | Enforced exhaustive, mutually exclusive column population rules for all 7 states (`ready`, `claimed`, `in_flight`, `completed`, `failed_retryable`, `dead_letter`, `uncertain`) in `ck_tool_dispatches_state_invariants`. | Section 5.1.6 |
| **C52: Immutable payload unprotected without status change** | Relational Integrity | Triggers permitted updating payload, execution ID, or approval binding if status did not change. | Added immutability trigger `trg_protect_dispatch_immutable_fields`: rejects any modification to `tenant_id`, `approval_id`, `execution_id`, `tool_name`, `payload`, or `idempotency_token`. | Section 5.1.7 |
| **C53: Direct insert into terminal or invalid states permitted** | Lifecycle Blocker | Triggers did not prevent direct insertion of rows with status other than `ready`. | Added `BEFORE INSERT` trigger on `tool_execution_dispatches` enforcing `NEW.dispatch_status = 'ready'` and initial zero/null fields. | Section 5.1.7 |
| **C54: Missing ROW_COUNT verification on expiration update** | Concurrency Blocker | In `transition_approve` and `transition_consume_and_dispatch`, expiration updates did not check `ROW_COUNT = 1` before event insertion. | Enforced `GET DIAGNOSTICS v_rows = ROW_COUNT; IF v_rows <> 1 THEN RETURN ...` across all expiration state updates. | Section 7.3, 7.5, 7.6 |
| **C55: Delimiter-based token hashing collision risk** | Cryptographic Blocker | Used colon concatenation for idempotency tokens (`v_tenant_id || ':' || ...`). | Replaced with **AgentOps Canonical Hash Protocol**: canonical JSON envelope serialized via RFC 8785 JCS and hashed with SHA-256. Fully verified with test vectors. | Section 8.3, 10.3 |

---

## 2. Table-by-Table Schema DDL Updates in Version 3.9

### 2.1 `public.tool_registry` (New Authoritative Registry C45)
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

### 2.2 `public.operators` (New Operator Registry C48)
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

### 2.3 `public.security_denial_events` (New Dedicated Denial Audit Table C47)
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

### 2.4 `public.approval_events` (Refactored Dual FK Model C47, C48)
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

### 2.5 `public.tool_execution_dispatches` (Hardened with Monotonic Fencing C50–C53)
- Added `fencing_counter BIGINT NOT NULL DEFAULT 1`.
- Multi-state column invariants in `ck_tool_dispatches_state_invariants`.
- Immutability trigger `trg_protect_dispatch_immutable_fields`.
- Initial insertion trigger `trg_enforce_dispatch_initial_state`.
- Transition trigger `trg_protect_dispatch_transitions`.

---

## 3. Stored Procedure Hardening

1. **`transition_consume_and_dispatch` (C45, C46, C47, C54, C55):**
   - Validates execution binding against schema v1.0.
   - Recomputes canonical argument hash and compares with binding and approval record.
   - Verifies tool active in `public.tool_registry`.
   - Derives idempotency token via RFC 8785 canonical envelope.
   - Verifies `ROW_COUNT = 1` on updates.
   - Records security denial events on business failures.
2. **Dedicated Outbox Lifecycle Procedures (C49, C50):**
   - `public.dispatch_claim`: atomically advances `fencing_counter = fencing_counter + 1` and issues lease.
   - `public.dispatch_mark_in_flight`: requires valid lease and matching fencing counter.
   - `public.dispatch_heartbeat`: validates lease ownership and extends deadline.
   - `public.dispatch_complete`: validates lease and fencing counter, writes results, clears lease.
   - `public.dispatch_fail_retryable`: handles retry limits and dead-letter transitions.
   - `public.dispatch_recover_stale_leases`: scans expired leases and recovers or transitions to `uncertain`.
   - `public.reconcile_uncertain_dispatch`: requires verified operator assertion JWT and `agentops_admin` role.

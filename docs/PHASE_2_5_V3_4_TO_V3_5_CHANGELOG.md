# Phase 2.5 — V3.4 to V3.5 Architecture Change Log

This document provides a detailed section-by-section record of changes between Architecture Version 3.4 and Version 3.5.

---

## 1. Executive Summary & Review Findings
- **C15 (Actor Assertions Missing Column):** Added `created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()` to `public.actor_assertions`. Validated table DDL dependency order.
- **C16 (Definer Privilege Gaps):** Added explicit table, schema, and sequence grants for `agentops_definer` on `public.approvals`, `public.approval_events`, `public.actor_assertions`, `public.agents`, and `app_security.assertion_keys`.
- **C17 (Nullable JSONB Permissions):** Refactored all permission checks across all stored functions from `IF NOT (v_perms ? '...')` to `IF COALESCE(v_perms ? '...', FALSE) IS NOT TRUE`. Guarantees 100% fail-closed execution on NULL or missing permission arrays.
- **C18 (Canonical Idempotency Hash):** Replaced delimiter string concatenation with a structured Canonical JSON request object. Bound `tenant_id`, `requesting_agent_id`, `execution_id`, `tool_name`, `tool_version`, `contract_digest`, `canonicalization_version`, `arguments_hash`, `ttl_seconds`, and `request_justification`.
- **C19 (Sweeper Authorization & Context):** Replaced ambiguous role checks with `pg_has_role(session_user, 'agentops_sweeper_worker', 'MEMBER')`. Added internal `PERFORM set_config('app.tenant_id', p_tenant_id, true)` inside `transition_expire` so PostgreSQL RLS policies correctly scope row updates.
- **C20 (Lifecycle State Consistency):** Formally specified the complete 6-state by 5-operation state transition matrix. Enforced strict expiration precedence on active states while guaranteeing that terminal states (`consumed`, `rejected`, `revoked`, `expired`) are never overwritten.
- **C21 (Self-Rejection & Metadata Invariants):** Decided and enforced that self-rejection is strictly forbidden (requester must use `transition_revoke`). Defined complete, mutually exclusive column check constraints covering all 9 metadata columns across all 6 states.
- **C22 (Tenant-Scoped Assertion Keys):** Added `tenant_id VARCHAR(128) NOT NULL` to `app_security.assertion_keys`. The verifier validates `WHERE key_id = v_key_id AND tenant_id = p_tenant_id`, enforcing strict tenant-level cryptographic isolation.
- **C23 (Token Encoding Ambiguity):** Restricted `key_id` format to `^[a-zA-Z0-9_\-]{1,64}$` (strictly prohibiting periods). Guaranteed unambiguous 4-part splitting on dot delimiters.
- **C24 (JCS & Numeric Contract):** Defined integer range bounds ($[-2^{53}+1, 2^{53}-1]$), float rejection/normalization, UTF-16 code unit ordering, and surrogate pair validation.
- **C25 (Nonce & Transaction Semantics):** Explicitly categorized the four transaction outcomes: Success, Business Denial (nonce consumed, event committed), Cryptographic Failure (nonce unconsumed), and Hard Crash (full rollback).

---

## 2. Table-by-Table DDL Updates

### `app_security.assertion_keys`
- Added column: `tenant_id VARCHAR(128) NOT NULL`.
- Added composite constraint: `CONSTRAINT uq_assertion_keys_tenant_key UNIQUE (tenant_id, key_id)`.
- Added check constraint on retirement: `CONSTRAINT ck_assertion_key_retired CHECK (status <> 'retired' OR retired_at IS NOT NULL)`.

### `public.actor_assertions`
- Added column: `created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()`.
- Added constraint: `CONSTRAINT ck_actor_assertions_expiry CHECK (expires_at > created_at)`.
- Added foreign key: `CONSTRAINT fk_actor_assertions_agent FOREIGN KEY (tenant_id, actor_id) REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT`.

### `public.approvals`
- Added column: `request_hash VARCHAR(64) NOT NULL`.
- Added unique index: `CREATE UNIQUE INDEX uq_approvals_idempotency ON public.approvals (tenant_id, requesting_agent_id, idempotency_key) WHERE idempotency_key IS NOT NULL;`.
- Refactored status constraints into exhaustive check constraints covering all metadata fields.

### `public.approval_events`
- Added `BEFORE TRUNCATE` trigger executing `trg_prevent_approval_events_mutation()`.

---

## 3. Stored Procedure Updates
- `verify_and_consume_actor_assertion`:
  - Token parsing checks: regex format validation for `key_id`, `nonce`, `expires_at`, and `signature` before type conversion.
  - Key lookup filters by both `key_id` and `p_tenant_id`.
  - Replaced `=` with `constant_time_bytea_eq`.
  - Enforced 300-second retirement deadline against `retired_at`.
- `create_approval`:
  - Assertion verification executed *before* idempotency evaluation.
  - Request hash computed using structured JSON serialization.
  - Fail-closed permission check: `COALESCE(v_agent_permissions ? 'tools:execute', FALSE) IS NOT TRUE`.
  - Race conditions handled with `EXCEPTION WHEN unique_violation`.
- `transition_approve`:
  - Fail-closed permission check on `approvals:approve`.
  - Self-approval check uses `IS NOT DISTINCT FROM`.
  - Expiration precedence enforced before status validation.
- `transition_reject`:
  - Fail-closed permission check on `approvals:reject`.
  - Self-rejection check uses `IS NOT DISTINCT FROM` and returns `SELF_REJECTION_FORBIDDEN`.
  - Expiration precedence enforced before status validation.
- `transition_revoke`:
  - Expiration precedence enforced: expired approvals transition to `expired` rather than `revoked`.
  - Fail-closed permission check: `COALESCE(v_agent_permissions ? 'approvals:revoke', FALSE) IS NOT TRUE`.
- `transition_consume`:
  - Mandatory entry validation rejecting NULL or empty arguments.
  - Fail-closed permission check on `tools:execute`.
  - All binding comparisons execute with `IS DISTINCT FROM`.
- `transition_expire`:
  - Requires `p_tenant_id` parameter.
  - Caller verified via `pg_has_role(session_user, 'agentops_sweeper_worker', 'MEMBER')`.
  - Transaction-local RLS context set via `PERFORM set_config('app.tenant_id', p_tenant_id, true)`.

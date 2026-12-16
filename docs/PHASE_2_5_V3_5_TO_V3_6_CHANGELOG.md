# Phase 2.5 — V3.5 to V3.6 Architecture Change Log

This document provides a detailed section-by-section record of changes between Architecture Version 3.5 and Version 3.6, addressing all findings from the formal independent review (C26 through C33).

---

## 1. Executive Summary of Remediations (C26–C33)

| Finding | Severity | Root Cause in V3.5 | Architectural Remediation in V3.6 | Primary Sections |
| :--- | :--- | :--- | :--- | :--- |
| **C26: Expiration return-state contradiction** | Functional Defect | Lifecycle functions returned `status = 'expired'` even when an existing terminal state (`consumed`, `rejected`, `revoked`) was preserved in the database. | Refactored all lifecycle functions (`transition_approve`, `transition_reject`, `transition_revoke`, `transition_consume`) to return the actual persisted status (`v_rec.status`) and distinct error codes (`ALREADY_CONSUMED`, `ALREADY_REJECTED`, `ALREADY_REVOKED`, `APPROVAL_EXPIRED`). | Section 5.2, 7.3–7.6 |
| **C27: Permission semantics & boolean map bypass** | Critical Security Blocker | Using `v_perms ? 'perm'` returned `TRUE` for `{"perm": false}` or `{"perm": null}` because `?` only checks top-level key existence. | Introduced `public.agent_has_permission(JSONB, TEXT)`: handles both JSONB string arrays and boolean maps; requires boolean `TRUE` for object properties; fails closed on `false`, `null`, scalars, or type mismatches. | Section 7.1, 7.2–7.6 |
| **C28: Sweeper tenant authorization & batch bounds** | Operational Security Blocker | Sweeper checked global role membership but lacked explicit operational model for multi-tenancy; batch size lacked upper bounds. | Formalized the Global Maintenance Worker operational security model; added strict batch size validation ($1 \le \text{batch\_size} \le 1000$); added tenant existence validation; documented credentials and audit boundary. | Section 4.2, 7.8 |
| **C29: Canonical request hashing cross-language proof** | Cryptographic Blocker | Used Python `json.dumps(sort_keys=True)` and PostgreSQL `jsonb_build_object()::text`, which diverge on non-ASCII escaping, numbers, and key sorting. | Formally specified **AgentOps Request Hash Protocol v1.0 (RH-v1.0)** using strict RFC 8785 JCS (UTF-16 code unit key sorting, deterministic number serialization, UTF-8 bytes) with proven 100% byte-for-byte identity. | Section 8.2, 9.4 |
| **C30: Missing conditional predicates on updates** | Defense-in-Depth Blocker | Approval updates omitted tenant and expected status predicates, and did not verify affected-row counts. | Added strict predicates (`AND tenant_id = v_tenant_id AND status = <expected>`) on all state updates across all functions; enforced `GET DIAGNOSTICS v_rows = ROW_COUNT; IF v_rows <> 1 THEN ...`; audit events inserted only on verified updates. | Section 7.2–7.8 |
| **C31: Consumption metadata schema reconciliation** | Relational Consistency | `transition_consume` accepted `p_execution_id` but the `approvals` table did not store `consumed_by_execution_id`, creating state-ledger divergence. | Added `consumed_by_execution_id VARCHAR(128) NULL` to `public.approvals`; updated `transition_consume` to write it atomically; enforced `ck_approvals_consumed_invariants` checking execution ID. | Section 5.1.3, 7.7 |
| **C32: Distributed execution crash & recovery** | Distributed Systems Blocker | V3.5 claimed database transaction guarantees external tool execution, leaving orphaned consumptions if runtime crashed mid-dispatch. | Specified **AgentOps Durable Tool Execution Protocol**: defined two-phase execution ledger (`public.tool_execution_dispatches`), transactional outbox pattern, idempotent vs. non-idempotent tool retry semantics, and crash recovery workers. | Section 10.1–10.5 |
| **C33: System actor foreign key violation** | Relational Blocker | `transition_expire` recorded audit events with `actor_id = 'system:sweeper'`, which violated foreign key `fk_approval_events_agent` because the literal did not exist in `public.agents`. | Refactored `public.approval_events`: added `actor_type VARCHAR(32) NOT NULL DEFAULT 'agent'`, made `actor_id` nullable for `actor_type = 'system'`, and added check constraint. Under PostgreSQL foreign key rules, NULL `actor_id` safely bypasses agent FK. | Section 5.1.4, 7.8 |

---

## 2. Table-by-Table Schema DDL Updates in V3.6

### `public.approvals`
- Added column: `consumed_by_execution_id VARCHAR(128) NULL`.
- Updated constraint `ck_approvals_consumed_invariants`:
  ```sql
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
  ```
- Updated immutability trigger `trg_protect_approval_invariants`:
  Added `OLD.consumed_by_execution_id IS DISTINCT FROM NEW.consumed_by_execution_id` (once written on consumption, cannot be changed).

### `public.approval_events`
- Added column: `actor_type VARCHAR(32) NOT NULL DEFAULT 'agent'`.
- Made column `actor_id` nullable (`VARCHAR(128) NULL`).
- Added check constraint:
  ```sql
  CONSTRAINT ck_approval_events_actor CHECK (
      (actor_type = 'agent' AND actor_id IS NOT NULL) OR
      (actor_type = 'system' AND actor_id IS NULL)
  )
  ```
- Validated composite foreign key behavior:
  `CONSTRAINT fk_approval_events_agent FOREIGN KEY (tenant_id, actor_id) REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT`
  In PostgreSQL, if `actor_id` is NULL, foreign key evaluation succeeds (SIMPLE match), allowing system-level audit logging without fake agent records.

### `public.tool_execution_dispatches` (New Table for C32)
- Created transactional outbox table for crash-resilient tool dispatch:
  ```sql
  CREATE TABLE IF NOT EXISTS public.tool_execution_dispatches (
      dispatch_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
      tenant_id VARCHAR(128) NOT NULL,
      approval_id UUID NOT NULL,
      execution_id VARCHAR(128) NOT NULL,
      tool_name VARCHAR(256) NOT NULL,
      is_idempotent BOOLEAN NOT NULL DEFAULT FALSE,
      idempotency_token VARCHAR(256) NOT NULL,
      dispatch_status VARCHAR(32) NOT NULL DEFAULT 'ready',
      worker_id VARCHAR(128) NULL,
      lease_token UUID NULL,
      claimed_at TIMESTAMPTZ NULL,
      lease_expires_at TIMESTAMPTZ NULL,
      heartbeat_at TIMESTAMPTZ NULL,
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

      CONSTRAINT ck_tool_dispatches_status CHECK (
          dispatch_status IN (
              'ready', 'claimed', 'in_flight', 'completed',
              'failed_retryable', 'dead_letter', 'uncertain'
          )
      ),

      CONSTRAINT uq_tool_dispatches_execution
          UNIQUE (tenant_id, execution_id)
  );
  ```

---

## 3. Stored Procedure & Helper Updates

1. **`public.agent_has_permission(p_permissions JSONB, p_required_permission TEXT)` (New):**
   - Declared `IMMUTABLE` (without `STRICT`), ensuring NULL arguments execute the body and fail closed returning `FALSE`.
   - Strictly validates permission semantics:
     - Array `["tools:execute"]`: returns `p_permissions ? 'tools:execute'`.
     - Object `{"tools:execute": true}`: checks `jsonb_typeof(...) = 'boolean'` and requires `(p_permissions ->> 'tools:execute')::BOOLEAN IS TRUE`.
     - Fails closed (`FALSE`) on string `"true"`, `{...: false}`, `{...: null}`, numbers, strings, or unhandled exceptions.
2. **`public.create_approval`:**
   - Evaluates requesting agent permissions via `agent_has_permission(v_agent_permissions, 'tools:execute')`.
   - Computes request hash strictly using `Request Hash Protocol v1.0 (RH-v1.0)`.
3. **`public.transition_approve`:**
   - Validates reviewer permissions via `agent_has_permission(v_reviewer_perms, 'approvals:approve')`.
   - If approval is already terminal, returns `(FALSE, p_approval_id, v_rec.status, 'ALREADY_' || upper(v_rec.status), ...)` preserving true state.
   - If approval expired, updates conditionally with `AND status = 'pending'`, checks row count, and returns `(FALSE, p_approval_id, 'expired', 'APPROVAL_EXPIRED', ...)`.
   - On transition, executes conditional update `WHERE approval_id = ... AND tenant_id = ... AND status = 'pending'`, verifies row count = 1 before inserting event.
4. **`public.transition_reject`:**
   - Evaluates permissions via `agent_has_permission(v_reviewer_perms, 'approvals:reject')`.
   - Preserves terminal status on return tuple.
   - Updates conditionally with `AND status = 'pending'`, verifies row count = 1.
5. **`public.transition_revoke`:**
   - Evaluates permissions via `agent_has_permission(v_agent_perms, 'approvals:revoke')`.
   - Preserves terminal status on return tuple.
   - Updates conditionally with `AND status IN ('pending', 'approved')`, verifies row count = 1.
6. **`public.transition_consume`:**
   - Evaluates consumer permissions via `agent_has_permission(v_consumer_perms, 'tools:execute')`.
   - Reconciles schema: writes `consumed_by_execution_id = p_execution_id`.
   - Preserves terminal status on return tuple (`'consumed'`, `'rejected'`, etc.).
   - Updates conditionally with `AND status = 'approved'`, verifies row count = 1.
7. **`public.transition_expire`:**
   - Validates `p_batch_size >= 1 AND p_batch_size <= 1000`.
   - Validates `p_tenant_id` presence and existence in `public.agents`.
   - Updates conditionally with `AND status IN ('pending', 'approved')`.
   - Inserts audit event with `actor_type = 'system'`, `actor_id = NULL`, and metadata detailing `sweeper_daemon`.

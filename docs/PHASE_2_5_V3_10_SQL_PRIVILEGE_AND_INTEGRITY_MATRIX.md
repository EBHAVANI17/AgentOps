# Phase 2.5 — V3.10 SQL Privilege, Security Definer & Relational Integrity Matrix

---

## 1. Role Hierarchy and Trust Boundaries

The AgentOps runtime operates under a four-tier principle of least privilege:

```
+-----------------------------------------------------------------------------------+
| agentops_admin (NOLOGIN in prod / Migrations Only)                                |
| - Owner of public schema, tables, types, sequences, and extensions               |
| - Full DDL privileges (CREATE, ALTER, DROP)                                       |
+-----------------------------------------------------------------------------------+
                                         │ (Grants table DML)
                                         ▼
+-----------------------------------------------------------------------------------+
| agentops_definer (NOLOGIN, NOINHERIT, NOSUPERUSER)                                |
| - Owner of all Phase 2.5 SECURITY DEFINER stored procedures                       |
| - Table DML: SELECT, INSERT, UPDATE on application tables                          |
| - Prohibited: DELETE, TRUNCATE, ALTER, DROP                                       |
+-----------------------------------------------------------------------------------+
                                         │ (Grants EXECUTE on specific procedures)
                 ┌───────────────────────┴───────────────────────┐
                 ▼                                               ▼
+------------------------------------+   +------------------------------------+
| agentops_runtime                   |   | agentops_sweeper_worker            |
| (FastAPI Application Service)      |   | (Background Worker Pool)           |
| - NO DIRECT TABLE DML              |   | - NO DIRECT TABLE DML              |
| - Prohibited: INSERT/UPDATE/DELETE |   | - Prohibited: INSERT/UPDATE/DELETE |
| - Allowed: EXECUTE on client procs |   | - Allowed: EXECUTE on worker procs |
+------------------------------------+   +------------------------------------+
```

---

## 2. Table Ownership and Direct DML Grants

| Table Name | Schema | Owner Role | `agentops_definer` | `agentops_runtime` | `agentops_sweeper_worker` | `PUBLIC` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `public.approvals` | `public` | `agentops_admin` | `SELECT, INSERT, UPDATE` | `NONE` | `NONE` | `NONE` |
| `public.approval_events` | `public` | `agentops_admin` | `SELECT, INSERT` | `NONE` | `NONE` | `NONE` |
| `public.security_denial_events` | `public` | `agentops_admin` | `INSERT` | `NONE` | `NONE` | `NONE` |
| `public.tool_execution_dispatches` | `public` | `agentops_admin` | `SELECT, INSERT, UPDATE` | `NONE` | `NONE` | `NONE` |
| `public.tool_registry` | `public` | `agentops_admin` | `SELECT` | `NONE` | `NONE` | `NONE` |
| `public.operators` | `public` | `agentops_admin` | `SELECT` | `NONE` | `NONE` | `NONE` |
| `public.registered_workers` | `public` | `agentops_admin` | `SELECT, UPDATE` | `NONE` | `NONE` | `NONE` |
| `public.actor_assertions` | `public` | `agentops_admin` | `SELECT, INSERT` | `NONE` | `NONE` | `NONE` |
| `app_security.assertion_keys` | `app_security` | `agentops_admin` | `SELECT` | `NONE` | `NONE` | `NONE` |

> [!IMPORTANT]
> Neither `agentops_runtime` nor `agentops_sweeper_worker` possesses direct `INSERT`, `UPDATE`, `DELETE`, or `TRUNCATE` privileges on any operational table. All mutations must occur via `SECURITY DEFINER` stored procedures owned by `agentops_definer`.

---

## 3. Stored Procedure Ownership and Execution ACLs

All procedures are owned by `agentops_definer`, declare `SECURITY DEFINER`, and set `search_path = public, pg_temp`.

| Stored Function / Procedure | Owner | `agentops_runtime` | `agentops_sweeper_worker` | `agentops_admin` | `PUBLIC` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `public.canonical_json(JSONB)` | `agentops_definer` | `EXECUTE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.verify_and_consume_actor_assertion(TEXT, TEXT)` | `agentops_definer` | `EXECUTE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.create_approval(...)` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_approve(...)` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_reject(...)` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_revoke(...)` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_consume_and_dispatch(...)` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_expire(...)` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_claim(...)` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_mark_in_flight(...)` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_heartbeat(...)` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_complete(...)` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_fail_retryable(...)` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_recover_stale_leases(...)` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_reconcile_uncertain(...)` | `agentops_definer` | `NONE` | `NONE` | `EXECUTE` | `NONE` |

---

## 4. Tenant-Safe Relational Integrity Matrix (C61)

To mathematically eliminate cross-tenant associations, all foreign keys require composite tenant-aware constraints:

| Child Table | Child Columns | Referenced Table | Referenced Columns | Enforcement Level |
| :--- | :--- | :--- | :--- | :--- |
| `public.approvals` | `(tenant_id, requested_by_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | `ON DELETE RESTRICT` |
| `public.approval_events` | `(tenant_id, approval_id)` | `public.approvals` | `(tenant_id, approval_id)` | `ON DELETE RESTRICT` |
| `public.approval_events` | `(tenant_id, agent_actor_id)` | `public.agents` | `(tenant_id, agent_id)` | `ON DELETE RESTRICT` |
| `public.approval_events` | `(tenant_id, operator_actor_id)` | `public.operators` | `(tenant_id, operator_id)` | `ON DELETE RESTRICT` |
| `public.tool_execution_dispatches`| `(tenant_id, approval_id)` | `public.approvals` | `(tenant_id, approval_id)` | `ON DELETE RESTRICT` |
| `public.tool_execution_dispatches`| `(tenant_id, tool_name, tool_version)` | `public.tool_registry` | `(tenant_id, tool_name, tool_version)` | `ON DELETE RESTRICT` |

> [!NOTE]
> `public.security_denial_events` intentionally does NOT define foreign keys on attempted approval IDs or actor IDs. This ensures security events are reliably logged even when an attacker attempts to reference non-existent or foreign entities, without failing relational integrity checks or leaking cross-tenant existence.

---

## 5. Exhaustive Outbox State & Column Invariant Matrix (C62)

The 7-state outbox state machine enforces the following column population invariants via `ck_tool_dispatches_state_invariants`:

| State | `claimed_by_worker_id` | `lease_token` | `lease_expires_at` | `execution_started_at` | `execution_completed_at` | `result_payload` | `last_error` | `retry_count` | `is_idempotent` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **`ready`** | `NULL` | `NULL` | `NULL` | `NULL` | `NULL` | `NULL` | `NULL` | `retry <= max` | Any |
| **`claimed`** | **NOT NULL** | **NOT NULL** | **NOT NULL** | `NULL` | `NULL` | `NULL` | `NULL` | `retry <= max` | Any |
| **`in_flight`** | **NOT NULL** | **NOT NULL** | **NOT NULL** | **NOT NULL** | `NULL` | `NULL` | Any | `retry <= max` | Any |
| **`completed`** | `NULL` | `NULL` | `NULL` | **NOT NULL** | **NOT NULL** | **NOT NULL** | `NULL` | `retry <= max` | Any |
| **`failed_retryable`**| `NULL` | `NULL` | `NULL` | Any | `NULL` | `NULL` | **NOT NULL** | `retry < max` | Any |
| **`dead_letter`** | `NULL` | `NULL` | `NULL` | Any | `NULL` | `NULL` | **NOT NULL** | `retry >= max` | Any |
| **`uncertain`** | `NULL` | `NULL` | `NULL` | **NOT NULL** | `NULL` | `NULL` | **NOT NULL** | Any | **FALSE** |

### Additional Numeric & Temporal Invariants:
1. `fencing_counter >= 0`
2. `retry_count >= 0`
3. `max_retries >= 0 AND max_retries <= 10`
4. When `execution_started_at` and `execution_completed_at` are non-null: `execution_started_at <= execution_completed_at`.

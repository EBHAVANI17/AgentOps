# Phase 2.5 — V3.12 SQL Privilege, Security Definer & Relational Integrity Matrix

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
| `public.dispatch_attempt_events` | `public` | `agentops_admin` | `SELECT, INSERT` | `NONE` | `NONE` | `NONE` |
| `public.tool_registry` | `public` | `agentops_admin` | `SELECT` | `NONE` | `NONE` | `NONE` |
| `public.operators` | `public` | `agentops_admin` | `SELECT` | `NONE` | `NONE` | `NONE` |
| `public.registered_workers` | `public` | `agentops_admin` | `SELECT, UPDATE` | `NONE` | `NONE` | `NONE` |
| `public.actor_assertions` | `public` | `agentops_admin` | `SELECT, INSERT` | `NONE` | `NONE` | `NONE` |
| `app_security.assertion_keys` | `app_security` | `agentops_admin` | `SELECT` | `NONE` | `NONE` | `NONE` |

---

## 3. Stored Procedure Ownership and Execution ACLs

All procedures are owned by `agentops_definer`, declare `SECURITY DEFINER`, and set `search_path = pg_catalog, public, pg_temp;`.

| Stored Function / Procedure | Security Mode | Owner Role | `agentops_runtime` | `agentops_sweeper_worker` | `agentops_admin` | `PUBLIC` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `public.canonical_json(JSONB)` | `IMMUTABLE` | `agentops_definer` | `EXECUTE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.constant_time_bytes_equal(BYTEA, BYTEA)`| `IMMUTABLE` | `agentops_definer` | `EXECUTE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.verify_and_consume_actor_assertion(TEXT, TEXT)` | `SECURITY DEFINER` | `agentops_definer` | `EXECUTE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.create_approval(...)` | `SECURITY DEFINER` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_approve(...)` | `SECURITY DEFINER` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_reject(...)` | `SECURITY DEFINER` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_revoke(...)` | `SECURITY DEFINER` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_consume_and_dispatch(...)` | `SECURITY DEFINER` | `agentops_definer` | `EXECUTE` | `NONE` | `EXECUTE` | `NONE` |
| `public.transition_expire(...)` | `SECURITY DEFINER` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_claim(...)` | `SECURITY DEFINER` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_mark_in_flight(...)` | `SECURITY DEFINER` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_heartbeat(...)` | `SECURITY DEFINER` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_complete(...)` | `SECURITY DEFINER` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_fail_retryable(...)` | `SECURITY DEFINER` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_recover_stale_leases(...)` | `SECURITY DEFINER` | `agentops_definer` | `NONE` | `EXECUTE` | `EXECUTE` | `NONE` |
| `public.dispatch_reconcile_uncertain(...)` | `SECURITY DEFINER` | `agentops_definer` | `NONE` | `NONE` | `EXECUTE` | `NONE` |

---

## 4. Tenant-Safe Relational Integrity Matrix (C61, C86, C96)

| Child Table | Child Columns | Referenced Table | Referenced Columns | Enforcement Level |
| :--- | :--- | :--- | :--- | :--- |
| `public.approvals` | `(tenant_id, requested_by_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | `ON DELETE RESTRICT` |
| `public.approvals` | `(tenant_id, decided_by_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | `ON DELETE RESTRICT` |
| `public.approvals` | `(tenant_id, decided_by_operator_id)`| `public.operators` | `(tenant_id, operator_id)` | `ON DELETE RESTRICT` |
| `public.approvals` | `(tenant_id, consumed_by_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | `ON DELETE RESTRICT` |
| `public.approvals` | `(tenant_id, consumed_by_operator_id)`| `public.operators` | `(tenant_id, operator_id)` | `ON DELETE RESTRICT` |
| `public.approval_events` | `(tenant_id, approval_id)` | `public.approvals` | `(tenant_id, approval_id)` | `ON DELETE RESTRICT` |
| `public.approval_events` | `(tenant_id, agent_actor_id)` | `public.agents` | `(tenant_id, agent_id)` | `ON DELETE RESTRICT` |
| `public.approval_events` | `(tenant_id, operator_actor_id)` | `public.operators` | `(tenant_id, operator_id)` | `ON DELETE RESTRICT` |
| `public.tool_execution_dispatches`| `(tenant_id, approval_id)` | `public.approvals` | `(tenant_id, approval_id)` | `ON DELETE RESTRICT` |
| `public.tool_execution_dispatches`| `(tenant_id, tool_name, tool_version)` | `public.tool_registry` | `(tenant_id, tool_name, tool_version)` | `ON DELETE RESTRICT` |
| `public.tool_execution_dispatches`| `claimed_by_worker_id` | `public.registered_workers` | `worker_id` | `ON DELETE RESTRICT` |
| `public.dispatch_attempt_events` | `(tenant_id, dispatch_id)` | `public.tool_execution_dispatches` | `(tenant_id, dispatch_id)` | `ON DELETE RESTRICT` |

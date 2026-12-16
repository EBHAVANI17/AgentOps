# Phase 2.5 Architecture — SQL Dependency & Privilege Matrix (Version 3.5)

This document provides the definitive specification of object dependencies, DDL execution order, PostgreSQL role privileges, search paths, and Row-Level Security (RLS) policies for **Phase 2.5: Persistent Approval System & Cryptographic Execution Binding**.

---

## 1. DDL Execution Dependency Order

To ensure clean migration without relational or permission deadlocks, database objects must be created strictly in the following topological order:

```
1. Schemas & Roles
   ├── CREATE SCHEMA app_security
   ├── CREATE ROLE agentops_definer (NOLOGIN, NOINHERIT)
   ├── CREATE ROLE agentops_runtime
   └── CREATE ROLE agentops_sweeper_worker

2. Schema Usages & Base Revocations
   ├── GRANT USAGE ON SCHEMA public TO agentops_definer, agentops_runtime, agentops_sweeper_worker
   ├── GRANT USAGE ON SCHEMA app_security TO agentops_definer
   └── REVOKE ALL ON SCHEMA app_security FROM PUBLIC, agentops_runtime, agentops_sweeper_worker

3. Custom Types
   └── CREATE TYPE public.approval_operation_result (success, approval_id, status, error_code, message)

4. Cryptographic Key Storage Table
   └── CREATE TABLE app_security.assertion_keys (key_id PK, tenant_id, secret_bytes, status, expires_at, retired_at)

5. Core Application Tables
   ├── CREATE TABLE public.actor_assertions (nonce_hash PK, tenant_id, actor_id FK, operation, expires_at, created_at)
   ├── CREATE TABLE public.approvals (approval_id PK, tenant_id, requesting_agent_id FK, status, timestamps, etc.)
   └── CREATE TABLE public.approval_events (event_id BIGSERIAL PK, approval_id FK, tenant_id, actor_id FK, status, metadata)

6. Indexes & Unique Constraints
   ├── CREATE UNIQUE INDEX uq_approvals_idempotency ON public.approvals (tenant_id, requesting_agent_id, idempotency_key)
   ├── CREATE INDEX idx_approvals_tenant_status ON public.approvals (tenant_id, status)
   ├── CREATE INDEX idx_approvals_expiry_pending ON public.approvals (tenant_id, expires_at)
   ├── CREATE INDEX idx_approval_events_approval ON public.approval_events (approval_id, recorded_at)
   └── CREATE INDEX idx_actor_assertions_cleanup ON public.actor_assertions (expires_at)

7. Row-Level Security (RLS) Enablement & Policies
   ├── ENABLE & FORCE ROW LEVEL SECURITY ON public.approvals
   ├── ENABLE & FORCE ROW LEVEL SECURITY ON public.approval_events
   ├── ENABLE & FORCE ROW LEVEL SECURITY ON public.actor_assertions
   ├── CREATE POLICY rls_approvals_tenant_isolation ON public.approvals
   ├── CREATE POLICY rls_approval_events_tenant_isolation ON public.approval_events
   └── CREATE POLICY rls_actor_assertions_tenant_isolation ON public.actor_assertions

8. Immutability & Audit Triggers
   ├── CREATE FUNCTION public.trg_prevent_approval_events_mutation()
   ├── CREATE TRIGGER trg_no_update_delete_approval_events ON public.approval_events
   ├── CREATE TRIGGER trg_no_truncate_approval_events ON public.approval_events
   ├── CREATE FUNCTION public.trg_protect_approval_invariants()
   ├── CREATE TRIGGER trg_protect_approvals ON public.approvals
   └── CREATE TRIGGER trg_no_truncate_approvals ON public.approvals

9. Cryptographic Helper Functions
   └── CREATE FUNCTION public.constant_time_bytea_eq(BYTEA, BYTEA) RETURNS BOOLEAN

10. Lifecycle Stored Procedures (SECURITY DEFINER, OWNER agentops_definer)
    ├── CREATE FUNCTION public.verify_and_consume_actor_assertion(...)
    ├── CREATE FUNCTION public.create_approval(...)
    ├── CREATE FUNCTION public.transition_approve(...)
    ├── CREATE FUNCTION public.transition_reject(...)
    ├── CREATE FUNCTION public.transition_revoke(...)
    ├── CREATE FUNCTION public.transition_consume(...)
    └── CREATE FUNCTION public.transition_expire(...)

11. Role Privilege Grants & Default Privileges
    ├── GRANT Table Privileges to agentops_definer
    ├── GRANT Table Privileges to agentops_runtime
    ├── GRANT Function EXECUTE Privileges to agentops_runtime
    └── GRANT Function EXECUTE Privileges to agentops_sweeper_worker
```

---

## 2. Comprehensive Role Privilege Matrix

| Database Object | `agentops_admin` | `agentops_definer` | `agentops_runtime` | `agentops_sweeper_worker` | `PUBLIC` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Schema: `public`** | `ALL` | `USAGE` | `USAGE` | `USAGE` | `USAGE` |
| **Schema: `app_security`** | `ALL` (Owner) | `USAGE` | **NONE** | **NONE** | **NONE** |
| **Table: `app_security.assertion_keys`** | `ALL` | `SELECT` | **NONE** | **NONE** | **NONE** |
| **Table: `public.actor_assertions`** | `ALL` | `SELECT, INSERT` | **NONE** | **NONE** | **NONE** |
| **Table: `public.approvals`** | `ALL` | `SELECT, INSERT, UPDATE` | `SELECT` | **NONE** | **NONE** |
| **Table: `public.approval_events`** | `ALL` | `SELECT, INSERT` | `SELECT` | **NONE** | **NONE** |
| **Table: `public.agents` (Phase 2.3)** | `ALL` | `SELECT` | `SELECT` | **NONE** | **NONE** |
| **Sequence: `approval_events_event_id_seq`**| `ALL` | `USAGE` | **NONE** | **NONE** | **NONE** |
| **Type: `approval_operation_result`** | `USAGE` | `USAGE` | `USAGE` | `USAGE` | `USAGE` |
| **Function: `constant_time_bytea_eq`** | `EXECUTE` | `EXECUTE` | `EXECUTE` | `EXECUTE` | `EXECUTE` |
| **Function: `verify_and_consume_actor_assertion`** | `EXECUTE` | `EXECUTE` (Owner) | **REVOKED** | **REVOKED** | **REVOKED** |
| **Function: `create_approval`** | `EXECUTE` | `EXECUTE` (Owner) | `EXECUTE` | **REVOKED** | **REVOKED** |
| **Function: `transition_approve`** | `EXECUTE` | `EXECUTE` (Owner) | `EXECUTE` | **REVOKED** | **REVOKED** |
| **Function: `transition_reject`** | `EXECUTE` | `EXECUTE` (Owner) | `EXECUTE` | **REVOKED** | **REVOKED** |
| **Function: `transition_revoke`** | `EXECUTE` | `EXECUTE` (Owner) | `EXECUTE` | **REVOKED** | **REVOKED** |
| **Function: `transition_consume`** | `EXECUTE` | `EXECUTE` (Owner) | `EXECUTE` | **REVOKED** | **REVOKED** |
| **Function: `transition_expire`** | `EXECUTE` | `EXECUTE` (Owner) | **REVOKED** | `EXECUTE` | **REVOKED** |

---

## 3. Function Execution Context & Search Paths

To eliminate search-path hijacking attacks, every `SECURITY DEFINER` function is created with an explicit, frozen `search_path`:

```sql
ALTER FUNCTION public.verify_and_consume_actor_assertion(...)
    SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp;

ALTER FUNCTION public.create_approval(...)
    SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp;

ALTER FUNCTION public.transition_approve(...)
    SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp;

ALTER FUNCTION public.transition_reject(...)
    SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp;

ALTER FUNCTION public.transition_revoke(...)
    SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp;

ALTER FUNCTION public.transition_consume(...)
    SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp;

ALTER FUNCTION public.transition_expire(...)
    SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp;
```

### Search Path Guarantees
1. `pg_catalog` appears first: Core PostgreSQL built-in functions (e.g. `clock_timestamp`, `length`, `string_to_array`) cannot be shadowed by user-defined functions.
2. `app_security` appears second: Allows direct access to `assertion_keys` without schema qualification, only within definer context.
3. `public` appears third: Resolves application tables and custom types.
4. `pgcrypto` appears fourth: Resolves `digest` and `hmac` functions.
5. `pg_temp` appears last: Guarantees temporary tables created by unprivileged callers cannot shadow standard objects.

---

## 4. Row-Level Security (RLS) Behavior

1. **`agentops_runtime` Direct Queries:**
   - When `agentops_runtime` issues `SELECT` on `public.approvals` or `public.approval_events`, PostgreSQL evaluates `rls_approvals_tenant_isolation`.
   - If `app.tenant_id` is unset or empty, `NULLIF(current_setting('app.tenant_id', true), '')` returns `NULL`, and the policy matches zero rows (`tenant_id = NULL` evaluates to `NULL` / false).
   - If `app.tenant_id` is set to `'tenant-alpha'`, only rows where `tenant_id = 'tenant-alpha'` are visible.
2. **`SECURITY DEFINER` Execution Context:**
   - Under `SECURITY DEFINER`, functions run with the privileges of `agentops_definer`.
   - Because `agentops_definer` is **NOT** a superuser and does not possess `BYPASSRLS`, RLS policies remain in effect unless explicitly bypassed.
   - All lifecycle functions explicitly retrieve `v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '')` and filter queries with `WHERE tenant_id = v_tenant_id`.
   - In `transition_expire`, the sweeper explicitly executes `PERFORM set_config('app.tenant_id', p_tenant_id, true)` at function entry, ensuring all background updates are correctly scoped by the RLS policy.

---

## 5. Teardown / Rollback Dependency Order

In the event of migration rollback, objects must be dropped in exact reverse dependency order:

```sql
1. DROP FUNCTION public.transition_expire(VARCHAR, INT);
2. DROP FUNCTION public.transition_consume(UUID, VARCHAR, VARCHAR, VARCHAR, VARCHAR, VARCHAR, VARCHAR, TEXT);
3. DROP FUNCTION public.transition_revoke(UUID, VARCHAR, TEXT, TEXT);
4. DROP FUNCTION public.transition_reject(UUID, VARCHAR, TEXT, TEXT);
5. DROP FUNCTION public.transition_approve(UUID, VARCHAR, TEXT, TEXT);
6. DROP FUNCTION public.create_approval(VARCHAR, VARCHAR, VARCHAR, VARCHAR, VARCHAR, VARCHAR, VARCHAR, INT, TEXT, VARCHAR, TEXT);
7. DROP FUNCTION public.verify_and_consume_actor_assertion(VARCHAR, VARCHAR, TEXT, UUID, TEXT);
8. DROP FUNCTION public.constant_time_bytea_eq(BYTEA, BYTEA);
9. DROP TRIGGER trg_no_truncate_approvals ON public.approvals;
10. DROP TRIGGER trg_protect_approvals ON public.approvals;
11. DROP FUNCTION public.trg_protect_approval_invariants();
12. DROP TRIGGER trg_no_truncate_approval_events ON public.approval_events;
13. DROP TRIGGER trg_no_update_delete_approval_events ON public.approval_events;
14. DROP FUNCTION public.trg_prevent_approval_events_mutation();
15. DROP TABLE public.approval_events;
16. DROP TABLE public.approvals;
17. DROP TABLE public.actor_assertions;
18. DROP TABLE app_security.assertion_keys;
19. DROP TYPE public.approval_operation_result;
20. DROP SCHEMA app_security CASCADE;
```

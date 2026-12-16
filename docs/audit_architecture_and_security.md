# AgentOps Audit Architecture & Security Limitations

## 1. Executive Summary

This document describes the persistent audit architecture implemented in Phase 1 of the AgentOps platform. The architecture replaces ephemeral in-memory audit logs with durable, tamper-resistant, multi-tenant PostgreSQL audit event persistence while preserving fail-closed security guarantees and handling tool side-effect recovery.

---

## 2. Architecture Overview

### 2.1 The Execution & Audit Flow

```
Agent Request (ToolInvocationRequest)
       |
       v
ToolExecutor.execute()
       |
       +---> [Audit] EXECUTION_REQUESTED  (PostgreSQL RLS with local tenant_id)
       |       \-- (If DB write fails: abort, fail-closed before any side effects)
       v
Tool Resolution & Argument Validation
       |
       +---> (If invalid/missing: [Audit] EXECUTION_DENIED -> abort)
       v
AuthorizationPolicy.authorize()
       |
       +---> (If unauthorized/unapproved: [Audit] EXECUTION_DENIED -> abort)
       v
Pre-Execution Intent Record
       |
       +---> [Audit] EXECUTION_STARTED    (Durable intent logged before handler)
       |       \-- (If DB write fails: abort, fail-closed; handler never executes)
       v
Tool Handler Execution (External Side Effects)
       |
       +---> (If Handler crashes: [Audit] EXECUTION_FAILED -> raise ToolExecutionFailed)
       v
Output Contract Validation
       |
       +---> (If Output invalid: [Audit] EXECUTION_FAILED -> raise ToolOutputValidationError)
       v
Post-Execution Completion
       |
       +---> [Audit] EXECUTION_SUCCEEDED
               \-- (If DB write fails: raise AuditPersistenceFailureAfterExecution
                    with ToolExecutionResult preserved to prevent dangerous retries)
```

### 2.2 Key Components

1. **`app/db/session.py`**:
   - Manages connection lifecycle and provides `tenant_session(tenant_id)`.
   - Uses `SELECT set_config('app.tenant_id', :tenant_id, true)` with `is_local=true` to bind tenant context strictly to the current database transaction.
   - Automatically resets tenant context upon transaction `COMMIT` or `ROLLBACK`, eliminating pool contamination across checked-out connections.

2. **`app/db/repository.py` (`AuditRepository`)**:
   - Manages tenant-scoped database operations on `AuditEventRecord`.
   - Maps between domain `AuditEvent` and database model `AuditEventRecord`.
   - Enforces metadata sanitization (`sanitize_audit_metadata`):
     - Blocks sensitive keys (`password`, `token`, `secret`, `arguments`, `output`, `raw_args`, etc.).
     - Rejects non-primitive types (nested dictionaries, objects) to prevent payload leakage.

3. **`app/tools/postgres_audit.py` (`PostgresAuditSink`)**:
   - Implements the `AuditSink` protocol (`append(event: AuditEvent) -> None`).
   - Executes each persistence operation within a dedicated tenant-isolated transaction.
   - Translates database and constraint errors into `AuditPersistenceError` without swallowing failures.
   - Provides tenant-isolated read APIs (`find_by_execution`, `list_events`, `get_by_id`).

4. **`app/tools/executor.py` (`ToolExecutor`) Integration**:
   - Integrates with any `AuditSink`, including `PostgresAuditSink`.
   - Implements fail-closed behavior for pre-execution audit events (`EXECUTION_REQUESTED`, `EXECUTION_STARTED`).
   - Introduces `AuditPersistenceFailureAfterExecution`: if external tool side effects have already taken place and `EXECUTION_SUCCEEDED` fails to persist, the result is captured rather than discarded, preventing duplicate executions of non-idempotent operations while alerting upstream reconciliation systems.

---

## 3. Database-Level Security Controls

The underlying PostgreSQL table `public.audit_events` is governed by migration `820852a2184e`:

| Control | Mechanism | Guarantee |
|---|---|---|
| **Tenant Isolation (Read)** | PostgreSQL RLS `audit_events_tenant_select` | Queries without `app.tenant_id` return 0 rows. Tenant A cannot see Tenant B's rows. |
| **Tenant Isolation (Write)** | PostgreSQL RLS `audit_events_tenant_insert` with `WITH CHECK` | Prevents cross-tenant injection; a transaction cannot insert an event with a different `tenant_id`. |
| **Append-Only Immutability** | Database Trigger `trg_audit_events_no_update_delete` | Rejects any `UPDATE` or `DELETE` with SQLSTATE `55000`. |
| **Truncate Protection** | Database Trigger `trg_audit_events_no_truncate` + Role Privileges | Rejects `TRUNCATE` operations. |
| **Least Privilege Role** | `agentops_runtime` user | Granted only `SELECT` and `INSERT`. Lacks `UPDATE`, `DELETE`, `TRUNCATE`, and schema mutation rights. |

---

## 4. Verified Acceptance Criteria

All 10 criteria for Phase 1 are tested and verified:

1. **TRUNCATE Denial**: Verified by `scripts/verify_audit_security.py` and `tests/test_postgres_audit_integration.py`.
2. **Connection-Pool Isolation**: Verified across repeated checkouts and rollbacks; no tenant leakage across pooled connections.
3. **Session & Transaction Management**: Unit tested in `tests/test_audit_session.py`.
4. **AuditRepository**: Implemented and tested in `tests/test_audit_repository.py`.
5. **PostgresAuditSink**: Conforms to `AuditSink` protocol and tested in `tests/test_postgres_audit_integration.py`.
6. **ToolExecutor Integration**: Verified with live PostgreSQL persistence.
7. **Process Restart Durability**: Verified by disposing engine connections and verifying records with a fresh engine.
8. **Failure Handling & Lifecycle Consistency**: Tested in `tests/test_audit_failure_handling.py` (pre-execution fail-closed, post-execution reconciliation error).
9. **Automated Test Suite**: 106 automated tests passing in `pytest`, plus 10/10 security verification checks in `verify_audit_security.py`.
10. **Architecture & Threat Documentation**: Detailed below.

---

## 5. Security Limitations & Threat Model

While database-level audit security is verified, several platform-level limitations remain for subsequent phases:

1. **Runtime Database Identity vs. Tenant Identity**:
   - PostgreSQL RLS relies on `current_setting('app.tenant_id', true)` set by the runtime connection.
   - The application process connects as `agentops_runtime`, which has permission to invoke `set_config('app.tenant_id', ...)`.
   - **Limitation**: If application code is compromised, it could theoretically call `set_config` with another tenant's ID. In Phase 2/12, identity token authentication (JWT / SPIFFE) and tenant claim binding must authenticate the caller before the database session is created.

2. **External Side-Effect Rollback**:
   - A database transaction cannot roll back external side effects (e.g., third-party API calls, VM provisioning, database migrations on external systems).
   - If the database goes down immediately after the handler executes, `AuditPersistenceFailureAfterExecution` alerts the system, but external reconciliation / outbox patterns are required for automated recovery.

3. **In-Memory Approvals**:
   - While audit logs are persistent in PostgreSQL, approval grants currently reside in-process. In Phase 2, approval grants and replay tracking will be persisted in PostgreSQL.

4. **Synchronous Execution Environment**:
   - Tool handlers currently execute within the application worker process without containerized isolation or hard CPU/memory limits. Phase 5 will introduce isolated worker runtimes for high-risk tools.

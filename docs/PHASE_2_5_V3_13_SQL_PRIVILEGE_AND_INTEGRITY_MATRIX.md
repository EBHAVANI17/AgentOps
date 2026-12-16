# Phase 2.5 V3.13 SQL Privilege, Role Hierarchy & Integrity Matrix

---

## 1. PostgreSQL Four-Tier Role Hierarchy & Hardened Boundaries (C111)

To guarantee fail-closed security and audit immutability, database operations are segregated across four distinct database roles with non-overlapping privileges:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        agentops_admin                                  │
│  - Object & Schema Owner                                               │
│  - Executes DDL during migrations (NOLOGIN in production)              │
│  - Owns all tables, triggers, and immutable functions                  │
└──────────────────────────────────┬─────────────────────────────────────┘
                                   │ grants DML / EXECUTE
                                   ▼
┌────────────────────────────────────────────────────────────────────────┐
│                        agentops_definer                                │
│  - Owner of all SECURITY DEFINER stored procedures                     │
│  - NOLOGIN, NOINHERIT, NOSUPERUSER                                     │
│  - Granted table-level SELECT, INSERT, UPDATE as needed                │
│  - Prohibited from DELETE, TRUNCATE on all application tables          │
└───────────────────┬────────────────────────────────┬───────────────────┘
                    │ EXECUTE (client procs)         │ EXECUTE (worker procs)
                    ▼                                ▼
┌───────────────────────────────────┐    ┌───────────────────────────────────┐
│        agentops_runtime           │    │     agentops_sweeper_worker       │
│  - FastAPI backend connection     │    │  - Background worker connection   │
│  - Zero direct table DML          │    │  - Zero direct table DML          │
│  - EXECUTE on client procedures   │    │  - EXECUTE on worker procedures   │
└───────────────────────────────────┘    └───────────────────────────────────┘
```

### Role DDL
```sql
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_admin') THEN
        CREATE ROLE agentops_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_definer') THEN
        CREATE ROLE agentops_definer WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_runtime') THEN
        CREATE ROLE agentops_runtime WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_sweeper_worker') THEN
        CREATE ROLE agentops_sweeper_worker WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
    END IF;
END $$;
```

---

## 2. Table-Level Privilege Grants & Audit Protection (C110, C111)

All application tables reject direct DML from application connections (`agentops_runtime` and `agentops_sweeper_worker`). DML operations are mediated strictly through stored procedures running under the security context of `agentops_definer`.

| Table Name | `agentops_definer` Privileges | `agentops_runtime` Privileges | `agentops_sweeper_worker` Privileges | Trigger Invariants |
| :--- | :--- | :--- | :--- | :--- |
| `public.tool_registry` | `SELECT` | `NONE` | `NONE` | Read-only to runtime; updated only via admin migrations. |
| `public.operators` | `SELECT` | `NONE` | `NONE` | Read-only to definer (`FOR SHARE`). |
| `public.registered_workers` | `SELECT` | `NONE` | `NONE` | Read-only to definer (`FOR SHARE`). |
| `public.agents` | `SELECT` | `NONE` | `NONE` | Read-only to definer (`FOR SHARE`). |
| `public.approvals` | `SELECT, INSERT, UPDATE` | `NONE` | `NONE` | `DELETE, TRUNCATE` prohibited. RLS tenant-isolated. |
| `public.approval_events` | `SELECT, INSERT` | `NONE` | `NONE` | `BEFORE UPDATE OR DELETE OR TRUNCATE` raises exception (immutable). |
| `public.security_denial_events` | `SELECT, INSERT` | `NONE` | `NONE` | `BEFORE UPDATE OR DELETE OR TRUNCATE` raises exception (immutable). |
| `public.tool_execution_dispatches`| `SELECT, INSERT, UPDATE` | `NONE` | `NONE` | `DELETE, TRUNCATE` prohibited. State-machine checks enforced. |
| `public.dispatch_attempt_events` | `SELECT, INSERT` | `NONE` | `NONE` | `BEFORE UPDATE OR DELETE OR TRUNCATE` raises exception (immutable). |
| `public.actor_assertions` | `SELECT, INSERT` | `NONE` | `NONE` | Replay prevention ledger (immutable nonce log). |
| `app_security.assertion_keys` | `SELECT` | `NONE` | `NONE` | Managed by security admin; locked `FOR SHARE`. |

### Immutable Trigger Definition (C90, C111)
```sql
CREATE OR REPLACE FUNCTION public.trg_prevent_audit_tampering()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Audit records are append-only. UPDATE, DELETE, and TRUNCATE operations are prohibited.';
END;
$$;

ALTER FUNCTION public.trg_prevent_audit_tampering() OWNER TO agentops_admin;

CREATE TRIGGER trg_protect_approval_events_immutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON public.approval_events
FOR EACH STATEMENT EXECUTE FUNCTION public.trg_prevent_audit_tampering();

CREATE TRIGGER trg_protect_security_denials_immutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON public.security_denial_events
FOR EACH STATEMENT EXECUTE FUNCTION public.trg_prevent_audit_tampering();

CREATE TRIGGER trg_protect_attempt_events_immutable
BEFORE UPDATE OR DELETE OR TRUNCATE ON public.dispatch_attempt_events
FOR EACH STATEMENT EXECUTE FUNCTION public.trg_prevent_audit_tampering();
```

---

## 3. Composite Foreign Keys & Tenant Isolation Matrix (C105, C109, C110)

Cross-tenant data pollution or foreign key spoofing is mathematically prevented by enforcing composite keys prefixed by `tenant_id` across all tables:

| Referencing Table | Referencing Columns | Target Table | Target Columns | Invariant / Enforcement |
| :--- | :--- | :--- | :--- | :--- |
| `public.approvals` | `(tenant_id, tool_identifier, tool_version)` | `public.tool_registry` | `(tenant_id, tool_identifier, tool_version)` | Strict tenant-bound tool catalog validation. |
| `public.approvals` | `(tenant_id, requesting_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | Requester must exist within same tenant. |
| `public.approvals` | `(tenant_id, decided_by_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | Deciding agent must exist within same tenant. |
| `public.approvals` | `(tenant_id, decided_by_operator_id)` | `public.operators` | `(tenant_id, operator_id)` | Deciding operator must exist within same tenant. |
| `public.approvals` | `(tenant_id, consumed_by_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | Consuming agent must exist within same tenant. |
| `public.approvals` | `(tenant_id, consumed_by_operator_id)`| `public.operators` | `(tenant_id, operator_id)` | Consuming operator must exist within same tenant. |
| `public.tool_execution_dispatches` | `(tenant_id, claimed_by_worker_id)` | `public.registered_workers` | `(tenant_id, worker_id)` | Claiming worker must belong to same tenant. |
| `public.dispatch_attempt_events` | `(tenant_id, dispatch_id)` | `public.tool_execution_dispatches` | `(tenant_id, dispatch_id)` | Attempt must belong to same tenant dispatch. |
| `public.dispatch_attempt_events` | `(tenant_id, worker_id)` | `public.registered_workers` | `(tenant_id, worker_id)` | Attempting worker must belong to same tenant. |

---

## 4. Lifecycle State Metadata Check Constraint (C107)

The `public.approvals` table enforces `ck_approvals_lifecycle_state_metadata` to guarantee that column nullability is strictly consistent across every phase of the approval lifecycle, including expiration:

```sql
CONSTRAINT ck_approvals_lifecycle_state_metadata CHECK (
    -- 1. Pending: Not decided, not consumed
    (status = 'pending' 
     AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL 
     AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    
    OR
    
    -- 2. Rejected / Revoked: Decided by either agent or operator, never consumed
    (status IN ('rejected', 'revoked') 
     AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
     AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
          (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
     AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    
    OR
    
    -- 3. Approved: Decided by either agent or operator, not yet consumed
    (status = 'approved' 
     AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
     AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
          (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
     AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    
    OR
    
    -- 4. Consumed: Decided by agent/operator AND consumed by agent/operator
    (status = 'consumed' 
     AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
     AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
          (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
     AND consumed_at IS NOT NULL AND consumed_by_actor_type IS NOT NULL 
     AND ((consumed_by_actor_type = 'agent' AND consumed_by_agent_id IS NOT NULL AND consumed_by_operator_id IS NULL) OR
          (consumed_by_actor_type = 'operator' AND consumed_by_operator_id IS NOT NULL AND consumed_by_agent_id IS NULL)))
    
    OR
    
    -- 5. Expired from pending: Not decided, not consumed (C107)
    (status = 'expired' 
     AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL 
     AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    
    OR
    
    -- 6. Expired from approved: Decided, not consumed (C107)
    (status = 'expired' 
     AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
     AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
          (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
     AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
)
```

---

## 5. Separation of Duties Policy (C112)

1. **Requester Identity Model:**
   - Approvals are created strictly by agents (`actor_type = 'agent'`) with the `approval:create` permission.
   - The requesting agent's identity is recorded immutably in `public.approvals.requesting_agent_id`.
2. **Two-Party Rule:**
   - When an approval is decided by an agent (`decided_by_actor_type = 'agent'`), the deciding agent must **not** match `requesting_agent_id`:
     `IF v_caller.actor_id = v_rec.requesting_agent_id THEN RAISE EXCEPTION 'AUTHORIZATION_VIOLATION: Requesting agent cannot approve their own request'; END IF;`
   - When an approval is decided by an operator (`decided_by_actor_type = 'operator'`), the system validates that the operator is active, unrevoked, and tenant-scoped. If the schema is ever extended to support operator-initiated approvals, the procedure strictly enforces `requesting_operator_id <> v_caller.actor_id`.

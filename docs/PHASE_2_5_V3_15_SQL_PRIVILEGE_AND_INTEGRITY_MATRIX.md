# Phase 2.5 V3.15 SQL Privilege, Role Hierarchy & Integrity Matrix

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

---

## 2. Table-Level Privilege Grants & Audit Protection (C110, C111, C130)

All application tables reject direct DML from application connections (`agentops_runtime` and `agentops_sweeper_worker`). DML operations are mediated strictly through stored procedures running under the security context of `agentops_definer`.

| Table Name | `agentops_definer` Privileges | `agentops_runtime` Privileges | `agentops_sweeper_worker` Privileges | Trigger Invariants |
| :--- | :--- | :--- | :--- | :--- |
| `public.tool_registry` | `SELECT` | `NONE` | `NONE` | Read-only to runtime; updated only via admin migrations. |
| `public.operators` | `SELECT` | `NONE` | `NONE` | Read-only to definer (`FOR SHARE`). |
| `public.system_actors` | `SELECT` | `NONE` | `NONE` | Seeded database principals; read-only to definer (`FOR SHARE`). |
| `public.registered_workers` | `SELECT` | `NONE` | `NONE` | Read-only to definer (`FOR SHARE`). |
| `public.agents` | `SELECT` | `NONE` | `NONE` | Read-only to definer (`FOR SHARE`). |
| `public.approvals` | `SELECT, INSERT, UPDATE` | `NONE` | `NONE` | `DELETE, TRUNCATE` prohibited. RLS tenant-isolated. |
| `public.approval_events` | `SELECT, INSERT` | `NONE` | `NONE` | `BEFORE UPDATE OR DELETE OR TRUNCATE` raises exception (immutable). |
| `public.security_denial_events` | `SELECT, INSERT` | `NONE` | `NONE` | `BEFORE UPDATE OR DELETE OR TRUNCATE` raises exception (immutable). |
| `public.tool_execution_dispatches`| `SELECT, INSERT, UPDATE` | `NONE` | `NONE` | `DELETE, TRUNCATE` prohibited. State-machine checks enforced. |
| `public.dispatch_attempt_events` | `SELECT, INSERT` | `NONE` | `NONE` | `BEFORE UPDATE OR DELETE OR TRUNCATE` raises exception (immutable). |
| `public.actor_assertions` | `SELECT, INSERT` | `NONE` | `NONE` | Replay prevention ledger (immutable nonce log). |
| `app_security.assertion_keys` | `SELECT` | `NONE` | `NONE` | Managed by security admin; locked `FOR SHARE`. |

---

## 3. Relational Foreign Keys & Multitenant Isolation Matrix (C116, C130)

Cross-tenant data pollution or foreign key spoofing is mathematically prevented by enforcing composite keys prefixed by `tenant_id` across all relational boundaries, and strict primary keys for system principals:

| Referencing Table | Referencing Columns | Target Table | Target Columns | Invariant / Enforcement |
| :--- | :--- | :--- | :--- | :--- |
| `public.approvals` | `(tenant_id, tool_identifier, tool_version)` | `public.tool_registry` | `(tenant_id, tool_identifier, tool_version)` | Strict tenant-bound tool catalog validation. |
| `public.approvals` | `(tenant_id, requesting_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | Requester must exist within same tenant. |
| `public.approvals` | `(tenant_id, requesting_operator_id)` | `public.operators` | `(tenant_id, operator_id)` | Operator requester must exist within same tenant. |
| `public.approvals` | `(tenant_id, decided_by_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | Deciding agent must exist within same tenant. |
| `public.approvals` | `(tenant_id, decided_by_operator_id)` | `public.operators` | `(tenant_id, operator_id)` | Deciding operator must exist within same tenant. |
| `public.approvals` | `(tenant_id, consumed_by_agent_id)` | `public.agents` | `(tenant_id, agent_id)` | Consuming agent must exist within same tenant. |
| `public.approvals` | `(tenant_id, consumed_by_operator_id)`| `public.operators` | `(tenant_id, operator_id)` | Consuming operator must exist within same tenant. |
| `public.tool_execution_dispatches` | `(tenant_id, approval_id)` | `public.approvals` | `(tenant_id, approval_id)` | **C116:** Outbox dispatch strictly tenant-bound to approved approval. |
| `public.tool_execution_dispatches` | `(tenant_id, claimed_by_worker_id)` | `public.registered_workers` | `(tenant_id, worker_id)` | Claiming worker must belong to same tenant. |
| `public.dispatch_attempt_events` | `(tenant_id, dispatch_id)` | `public.tool_execution_dispatches` | `(tenant_id, dispatch_id)` | Attempt must belong to same tenant dispatch. |
| `public.dispatch_attempt_events` | `(tenant_id, worker_id)` | `public.registered_workers` | `(tenant_id, worker_id)` | Attempting worker must belong to same tenant (when worker_id set). |
| `public.dispatch_attempt_events` | `(tenant_id, operator_id)` | `public.operators` | `(tenant_id, operator_id)` | Reconciling operator must belong to same tenant (when operator_id set). |
| `public.dispatch_attempt_events` | `(system_actor_id)` | `public.system_actors` | `(system_actor_id)` | **C130:** Relational foreign key ensuring system actors are registered principals. |

---

## 4. Partial Unique Indexes & Uniqueness Invariants (C129, C134, C137)

1. **Approval Idempotency Uniqueness (C134):**
   ```sql
   CONSTRAINT uq_approvals_tenant_idempotency UNIQUE (tenant_id, idempotency_token_digest)
   ```
2. **Dispatch Execution Uniqueness (C137):**
   ```sql
   CONSTRAINT uq_dispatches_tenant_execution UNIQUE (tenant_id, execution_id)
   ```
3. **Attempt Ledger Partial Unique Indexes (C129):**
   ```sql
   -- Exactly one lifecycle event per attempt for terminal/state transitions
   CREATE UNIQUE INDEX uq_dispatch_attempt_lifecycle_event
   ON public.dispatch_attempt_events (tenant_id, dispatch_id, attempt_id, event_type)
   WHERE event_type <> 'heartbeat';

   -- Arbitrary sequential heartbeats per attempt without collision
   CREATE UNIQUE INDEX uq_dispatch_attempt_heartbeat_sequence
   ON public.dispatch_attempt_events (tenant_id, dispatch_id, attempt_id, heartbeat_sequence)
   WHERE event_type = 'heartbeat';
   ```

---

## 5. Lifecycle State & Requester Check Constraints (C114, C115)

### 5.1 Requester Identity Constraint (C114)
```sql
CONSTRAINT ck_approvals_requester_identity CHECK (
    (requesting_actor_type = 'agent' AND requesting_agent_id IS NOT NULL AND requesting_operator_id IS NULL) OR
    (requesting_actor_type = 'operator' AND requesting_operator_id IS NOT NULL AND requesting_agent_id IS NULL)
)
```

### 5.2 Consumed and Lifecycle Metadata Constraint (C115)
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
    
    -- 5. Expired from pending: Not decided, not consumed
    (status = 'expired' 
     AND decided_at IS NULL AND decided_by_actor_type IS NULL AND decided_by_agent_id IS NULL AND decided_by_operator_id IS NULL 
     AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
    
    OR
    
    -- 6. Expired from approved: Decided, not consumed
    (status = 'expired' 
     AND decided_at IS NOT NULL AND decided_by_actor_type IS NOT NULL 
     AND ((decided_by_actor_type = 'agent' AND decided_by_agent_id IS NOT NULL AND decided_by_operator_id IS NULL) OR
          (decided_by_actor_type = 'operator' AND decided_by_operator_id IS NOT NULL AND decided_by_agent_id IS NULL))
     AND consumed_at IS NULL AND consumed_by_actor_type IS NULL AND consumed_by_agent_id IS NULL AND consumed_by_operator_id IS NULL)
)
```

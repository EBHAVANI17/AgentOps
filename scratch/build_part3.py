# build_part3.py
# Sections 8 - 10 of Audit 7 Report

def get_part3():
    return r"""## 8. Privilege & RLS Analysis Across All Eight Protected Tables

### 8.1 Base Table Privilege Gating & The Discovery of AUDIT7-01
PostgreSQL kernel execution architecture enforces a strict two-stage security evaluation for every SQL query:

```
                  ┌──────────────────────────────────────────────┐
                  │ 1. Base Relation Privilege Check (pg_class)  │
                  │    - Checks has_table_privilege(user, table) │
                  └──────────────────────┬───────────────────────┘
                                         │
                         ┌───────────────┴───────────────┐
                         │                               │
                      [DENIED]                       [GRANTED]
                         │                               │
                         ▼                               ▼
        ┌──────────────────────────────────┐ ┌──────────────────────────────────┐
        │ SQLSTATE 42501 Permission Denied │ │ 2. Row-Level Security Evaluation │
        │ Transaction immediately aborts.  │ │    - Consults pg_policy          │
        │ RLS is NEVER reached.            │ │    - Appends USING / WITH CHECK  │
        └──────────────────────────────────┘ └──────────────────────────────────┘
```

In `claim_approval_for_dispatch`, line 2202 assigns routine ownership:
`ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;`

Under `SECURITY DEFINER` semantics, queries inside the routine execute with the identity and table privileges of `agentops_queue_admin`. In Section 4 lines 95–99, the canonical SQL contract specifies:
```sql
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;
```

Now examine Step 3.5 of `claim_approval_for_dispatch` (lines 2050–2056):
```sql
-- Step 3.5: Non-Blocking System Worker Verification (Level 5 FOR SHARE NOWAIT) (FINDING-02)
SELECT * INTO v_worker
FROM public.system_actors
WHERE actor_id = v_assignment.assigned_worker_id
  AND tenant_id = v_tenant_id
  AND actor_type = 'worker'
  AND status = 'active'
FOR SHARE NOWAIT;
```

**Adversarial Finding:**
`agentops_queue_admin` holds `SELECT` and `UPDATE` on outbox, approvals, and assignments, and `INSERT` on reconciliation records. **It was NEVER granted `SELECT` on `public.system_actors`!**

When `claim_approval_for_dispatch` executes Step 3.5, PostgreSQL's query planner evaluates table permissions for `agentops_queue_admin` on `public.system_actors`. Because Section 4 line 93 revoked all privileges on all tables from all non-owner roles (`REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ... PUBLIC;`), `agentops_queue_admin` has zero privileges on `system_actors`.

PostgreSQL immediately raises:
$$\mathbf{ERROR:\ permission\ denied\ for\ relation\ system\_actors\ (SQLSTATE\ 42501)}$$

Because the subtransaction exception block at line 2086 is strictly narrowed:
`EXCEPTION WHEN lock_not_available THEN`
The `42501` exception is **unhandled**. It immediately rolls back the subtransaction and the entire database transaction, returning a fatal SQL error to the dispatcher.

**Operational Impact:** Every dispatch attempt that discovers an eligible candidate and successfully locks its parent approval, outbox row, and assignment row will **unconditionally crash at Step 3.5**. No work can ever be dispatched. This is a critical finding (`AUDIT7-01`).

### 8.2 Comprehensive Eight-Table Direct Privilege & RLS Policy Matrix

The following matrix reconstructs the effective table privileges, RLS policies, and ownership across all 8 canonical relations:

| Table Name | Owner Role | Direct Application Role Grants | Queue Admin Grants (`agentops_queue_admin`) | RLS Enabled & Forced | Active RLS Policies | Security & Privilege Status |
|:---|:---:|:---:|:---:|:---:|:---|:---|
| `public.gateway_security_config` | `agentops_db_owner` | NONE | NONE | YES / YES | `rls_security_config_owner_only` (`USING (CURRENT_USER = 'agentops_db_owner')`) | **SECURE.** System-scoped table, accessible only to owner. |
| `public.gateway_attestation_audit_records` | `agentops_db_owner` | NONE | NONE | YES / YES | `rls_attestation_audit_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Append-only audit table, tenant-isolated. |
| `public.system_actors` | `agentops_db_owner` | NONE | **NONE (MISSING!)** | YES / YES | `rls_system_actors_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **CRITICAL DEFECT (`AUDIT7-01`).** Missing `GRANT SELECT` to `agentops_queue_admin`. |
| `public.approvals` | `agentops_db_owner` | NONE | `SELECT, UPDATE` | YES / YES | `rls_approvals_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Correctly granted; tenant-isolated. |
| `public.approval_outbox` | `agentops_db_owner` | NONE | `SELECT, UPDATE` | YES / YES | 1. `rls_approval_outbox_queue_discovery` (`FOR SELECT TO agentops_queue_admin USING (status = 'pending_claim')`)<br>2. `rls_approval_outbox_tenant_isolation` (`FOR ALL TO PUBLIC USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Separated queue discovery and tenant isolation policies verified. |
| `public.approval_worker_assignments` | `agentops_db_owner` | NONE | `SELECT, UPDATE` | YES / YES | `rls_assignments_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Correctly granted; tenant-isolated. |
| `public.approval_results` | `agentops_db_owner` | NONE | NONE | YES / YES | `rls_results_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Tenant-isolated result storage. |
| `public.operator_reconciliation_records` | `agentops_db_owner` | NONE | `INSERT` | YES / YES | `rls_operator_recon_tenant_isolation` (`USING/WITH CHECK (tenant_id = nullif(current_setting(...), ''))`) | **SECURE.** Append-only audit table; queue admin holds INSERT. |

### 8.3 Role Attribute Normalization Verification
Section 2 explicitly normalizes all 6 database roles:
```sql
ALTER ROLE agentops_db_owner   NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_runtime    LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_dispatcher LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_scheduler  LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_worker     LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_queue_admin NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
```
- **Zero Superuser / Zero BypassRLS:** No role possesses `SUPERUSER` or `BYPASSRLS`. Table-level RLS policies are strictly enforced across all sessions.
- **Zero Role Inheritance:** All roles are `NOINHERIT`, preventing transitive privilege inheritance.
- **Dedicated Non-Login Administrative Roles:** `agentops_db_owner` and `agentops_queue_admin` are `NOLOGIN`, preventing interactive password-based or external connections.

---

## 9. Global Lock-Order Matrix & Concurrency Boundary

### 9.1 Authoritative Universal Monotonic Lock Hierarchy
The canonical global hierarchy defines strict monotonic row locking across all platform workflows:

$$\mathbf{L0:} \text{Redis/Valkey Ledger} \prec \mathbf{L1:} \text{gateway\_security\_config} \prec \mathbf{L2:} \text{approvals} \prec \mathbf{L3:} \text{approval\_outbox} \prec \mathbf{L4:} \text{assignments} \prec \mathbf{L5:} \text{system\_actors} \prec \mathbf{L6:} \text{Append Targets}$$

| Level | Target Resource | Lock Mode | Acquisition Mechanism in `claim_approval_for_dispatch` | Acquisition Mechanism in `reconcile_expired_class_c_outbox` | Monotonic Compliance |
|:---:|:---|:---:|:---:|:---:|:---:|
| **L0** | External Ledger (Redis) | Key Lock | Outside DB Transaction | Outside DB Transaction | Verified ($L0 \prec L1$) |
| **L1** | `gateway_security_config` | FOR SHARE | Not acquired | Not acquired | N/A |
| **L2** | `public.approvals` | FOR UPDATE | Step 3.2: `FOR UPDATE NOWAIT` | Step 3.2: `FOR UPDATE NOWAIT` | Verified ($L2$) |
| **L3** | `public.approval_outbox` | FOR UPDATE | Step 3.3b: `FOR UPDATE NOWAIT` | Step 3.3b: `FOR UPDATE NOWAIT` | Verified ($L2 \prec L3$) |
| **L4** | `public.approval_worker_assignments` | FOR UPDATE | Step 3.4: `FOR UPDATE NOWAIT` | Step 3.4: `FOR UPDATE` (Blocking) | Verified ($L3 \prec L4$) |
| **L5** | `public.system_actors` | FOR SHARE | Step 3.5: `FOR SHARE NOWAIT` | Not acquired | Verified ($L4 \prec L5$) |
| **L6** | Append Targets (`results`, `recon`) | INSERT | Step 7: Updates only | Step 4: `INSERT INTO operator_reconciliation_records` | Verified ($L5 \prec L6$) |

### 9.2 Analysis of Blocking vs. NOWAIT Concurrency Behavior
Audit 6 noted that `reconcile_expired_class_c_outbox` uses a blocking `FOR UPDATE` at Level 4 (`approval_worker_assignments`), whereas `claim_approval_for_dispatch` uses `FOR UPDATE NOWAIT`.

Our adversarial inspection confirms that this asymmetry is intentional and architecturally justified:
1. `claim_approval_for_dispatch` is invoked by real-time worker dispatchers on tight scheduling loops (sub-second cadence). Blocking on locks would introduce cascading dispatcher stalls and head-of-line blocking. `NOWAIT` allows the dispatcher to skip contested rows and evaluate alternative candidates immediately.
2. `reconcile_expired_class_c_outbox` is an administrative reconciliation daemon running on a coarse schedule (periodic batch). Blocking locks ensure guaranteed lease reclamation without premature retry aborts.
3. Because both routines acquire locks strictly in forward order ($L2 \rightarrow L3 \rightarrow L4$), an inverse-order circular wait between the two routines is impossible on any single tuple.

### 9.3 Deadlock Freedom: Static Monotonicity vs. Runtime Concurrency Boundary
In accordance with finding `AUDIT6-03`, we formally distinguish between:
1. **Single-Tuple Forward Monotonicity:** Statically proven across all procedures. Every procedure locks $L2$ before $L3$, $L3$ before $L4$, and $L4$ before $L5$. Pairwise single-tuple deadlock is impossible.
2. **Global Deadlock Freedom:** **UNPROVEN.** Statically unprovable because:
   - Multi-tuple batch operations (e.g. concurrent reconciler batch scanning multiple outbox rows while multiple dispatchers claim intersecting candidates) can experience interleaving row lock acquisitions across different tuples.
   - Foreign key constraint checks implicitly acquire `FOR KEY SHARE` row locks on referenced parent rows (`system_actors`, `approvals`). In complex concurrent transaction schedules, foreign key share locks can interact with explicit row locks to cause deadlocks.
3. **Starvation & Fairness:** **UNPROVEN.** Under high contention, the 10-attempt cap in `claim_approval_for_dispatch` can exhaust before a candidate is secured. Queue candidate selection is ordered by priority band, created_at, and tenant_id, but does not implement dynamic deficit round-robin fairness.

---

## 10. Routine Namespace & Overload Verification

### 10.1 Schema Qualification and Public Namespace Defense
The canonical schema for all platform routines is strictly `public`.

```sql
CREATE OR REPLACE FUNCTION public.create_approval(...) ...
CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(...) ...
CREATE OR REPLACE FUNCTION public.ingest_approval_result(...) ...
CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(...) ...
CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(...) ...
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(...) ...
CREATE OR REPLACE FUNCTION public.verify_schema_drift() ...
```

In accordance with finding `AUDIT6-04`, we evaluated whether unprivileged users could create rogue overloads or shadow functions in other schemas to hijack execution:

1. **Schema Ownership & Privileges:**
   Section 3 lines 83–85 specifies:
   ```sql
   ALTER SCHEMA public OWNER TO agentops_db_owner;
   REVOKE ALL ON SCHEMA public FROM PUBLIC;
   GRANT USAGE ON SCHEMA public TO agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker;
   ```
   No application role holds `CREATE` privilege on schema `public`. Only `agentops_db_owner` can create functions in `public`.
2. **Immutable Function Search Paths:**
   Every managed routine specifies:
   `LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp`
   Because `search_path` is explicitly fixed at function definition time, internal SQL resolution is completely immune to session-level `search_path` manipulation.
3. **Application Schema Qualification:**
   All client-side and daemon callers are required to execute calls using explicit schema qualification:
   `SELECT * FROM public.claim_approval_for_dispatch(...);`

### 10.2 Evaluation of Category 12 Singleton Assertions (Assertions 60–65)
In Remediation 5 and 6, Category 12 was introduced into `verify_schema_drift()` to detect rogue overloads:
```sql
SELECT 65 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'claim_approval_for_dispatch.singleton'::TEXT AS aobj,
       NOT EXISTS (
           SELECT 1
           FROM pg_catalog.pg_proc p
           JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
           WHERE n.nspname = 'public'
             AND p.proname = 'claim_approval_for_dispatch'
             AND p.prokind = 'f'
           HAVING COUNT(*) = 1
       ) AS adrift,
       'Ensure exactly 1 public.claim_approval_for_dispatch function exists; drop unauthorized overloads.'::TEXT AS arem
```

**Verification Finding:**
Assertions 60–65 correctly verify that exactly one function with each canonical name exists in `public`. Combined with the revocation of `CREATE` on `public` and explicit schema qualification by callers, the Category 12 singleton assertions provide complete static coverage against unauthorized overload insertion in the canonical namespace.
"""

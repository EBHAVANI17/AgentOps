p2 = """---

## 5. Audit A — Eight-Table RLS Correctness & Policy Composition

### 5.1 Deep Inspection of All Eight RLS Policies
The contract specifies eight RLS-protected tables in schema `public`. In accordance with Option 2, all eight policies are declared `AS PERMISSIVE FOR ALL TO PUBLIC`:

| Table Name | Policy Identifier | Mode | Cmd Scope | Target Role | USING Expression | WITH CHECK Expression | FORCE RLS |
|:---|:---|:---:|:---:|:---:|:---|:---|:---:|
| `public.gateway_security_config` | `rls_security_config_owner_only` | `PERMISSIVE` | `ALL` | `PUBLIC` | `CURRENT_USER = 'agentops_db_owner'` | `CURRENT_USER = 'agentops_db_owner'` | `YES` |
| `public.approvals` | `rls_approvals_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.approval_outbox` | `rls_approval_outbox_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `CURRENT_USER = 'agentops_queue_admin' OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.approval_worker_assignments` | `rls_approval_assignments_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.approval_results` | `rls_approval_results_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.operator_reconciliation_records` | `rls_operator_recon_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.system_actors` | `rls_system_actors_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.gateway_attestation_audit_records` | `rls_attestation_audit_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |

### 5.2 Complete Role-by-Table-by-Command Access Matrix

The table below reconstructs the effective capabilities of each database role, accounting for table grants (Section 4 DDL), table ownership, forced RLS, role attributes (`NOBYPASSRLS`), and RLS policy evaluation:

```
Role / Principal        | gateway_sec_config | approvals          | approval_outbox    | worker_assignments | approval_results   | operator_recon     | system_actors      | gateway_audit      
────────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────
agentops_runtime        | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
agentops_dispatcher     | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
agentops_scheduler      | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
agentops_worker         | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
agentops_queue_admin    | DENIED (0 grant)   | SELECT, UPDATE     | SELECT (Cross-Tnt) | SELECT, UPDATE     | DENIED (0 grant)   | INSERT             | DENIED (0 grant)   | DENIED (0 grant)   
                        |                    | (Tnt-scoped only)  | UPDATE (Tnt-target)| (Tnt-scoped only)  |                    | (Append trigger)   |                    |                    
agentops_db_owner       | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   
                        | (Self-only)        | (Tnt-scoped only)  | (Tnt-scoped only)  | (Tnt-scoped only)  | (Tnt-scoped only)  | (Append trigger)   | (Tnt-scoped only)  | (Tnt-scoped only)  
Unauthorized App Role   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
Superuser / BYPASSRLS   | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    
```

#### Detailed Access Mechanics:
1. **Application Roles (`runtime`, `dispatcher`, `scheduler`, `worker`):** In Section 4, `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;` strips all direct table privileges. Even if RLS policies evaluate to `TRUE`, direct `SELECT`, `INSERT`, `UPDATE`, or `DELETE` attempts by these roles fail with PostgreSQL SQLSTATE `42501` (`insufficient_privilege`). All application interactions *must* traverse the six authorized `SECURITY DEFINER` routines.
2. **Dedicated Routine Owner `agentops_queue_admin`:** Possesses `NOLOGIN`, `NOINHERIT`, and `NOBYPASSRLS`. Possesses explicit table grants for `SELECT, UPDATE` on `approval_outbox`, `approvals`, `approval_worker_assignments`, and `INSERT` on `operator_reconciliation_records`. Because RLS is forced (`FORCE ROW LEVEL SECURITY`), all queries executed as `agentops_queue_admin` are strictly evaluated through RLS quals.
3. **Table Owner `agentops_db_owner`:** Owns all 8 tables. However, because `FORCE ROW LEVEL SECURITY` is applied to all 8 tables, `agentops_db_owner` cannot bypass RLS when executing DML statements unless it is granted `BYPASSRLS` (which Section 2 explicitly normalizes to `NOBYPASSRLS`). When executing `create_approval`, `agentops_db_owner` is bound by `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')`.

### 5.3 Risk of Multi-Policy Permissive Composition
In PostgreSQL, permissive policies combine via **logical OR**:

$$\\text{Qual}_{\\text{permissive}} = \\text{qual}(p_1) \\lor \\text{qual}(p_2) \\lor \\dots \\lor \\text{qual}(p_k)$$

- If any rogue, legacy, or extension-created permissive policy exists on a table (e.g. `CREATE POLICY rls_open ON public.approvals AS PERMISSIVE USING (true);`), that single policy will grant access to all rows regardless of the strict tenant clause in `rls_approvals_tenant_isolation`.
- **Audit Verification:** We inspected the entire DDL in Section 6. Exactly eight `CREATE POLICY` statements exist in schema `public`—exactly one per table. Zero additional permissive policies exist in the contract.
- **Verifier Vulnerability:** However, the schema drift verifier (`verify_schema_drift()`, Category 8) only checks that each expected canonical policy *exists*; **it does not assert that the total number of policies on each table is exactly 1.** A mutated database containing an extra bypass policy would pass all 81 assertions undetected.

---

## 6. Audit B — Queue-Admin Exception Threat Model

### 6.1 Policy Analysis on `public.approval_outbox`
The canonical policy on `approval_outbox` is:

```sql
CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    CURRENT_USER = 'agentops_queue_admin'
    OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

### 6.2 Detailed Command Scope & Privilege Matrix for `agentops_queue_admin`

| Command | Applicable RLS Qual Clause | Effective Evaluation for `agentops_queue_admin` | Granted in DDL? | Operational Risk / Threat Assessment |
|:---|:---:|:---|:---:|:---|
| **`SELECT`** | `USING` | `TRUE` (Evaluates `CURRENT_USER = 'agentops_queue_admin'`) | **YES** | **Authorized:** Allows candidate discovery (`SELECT ... FROM approval_outbox FOR UPDATE SKIP LOCKED`) across all tenants before tenant GUC is known. |
| **`UPDATE`** | `USING` (Existing Row) + `WITH CHECK` (New Row) | `USING`: **`TRUE`** (Targets any tenant row!)<br>`WITH CHECK`: Enforces `tenant_id = authenticated_tenant` | **YES** | **HIGH RISK (Finding AUDIT3-01):** When updating, `USING` determines which existing rows are visible for modification. Because `USING` evaluates to `TRUE`, `agentops_queue_admin` can target *any* tenant's outbox row. If `authenticated_tenant` is set to Tenant A, it can target a Tenant B outbox row! |
| **`INSERT`** | `WITH CHECK` (New Row) | Enforces `tenant_id = authenticated_tenant` | **NO** | Zero direct table grant in Section 4. If granted, inserts would still be restricted to the authenticated tenant. |
| **`DELETE`** | `USING` (Existing Row) | **`TRUE`** (Targets any tenant row!) | **NO** | Zero direct table grant in Section 4. However, PostgreSQL does NOT apply `WITH CHECK` to `DELETE`. If `DELETE` were granted in the future, `agentops_queue_admin` could delete any tenant's rows. |

### 6.3 Trace of SQL Statements in `claim_approval_for_dispatch`
We traced every SQL statement in `claim_approval_for_dispatch` that touches `approval_outbox`:
1. **Statement 1 (Step 3.1, Candidate Discovery):**
   ```sql
   SELECT * INTO v_outbox
   FROM public.approval_outbox o
   WHERE o.status = 'pending_claim' ...
   ORDER BY ... LIMIT 1 FOR UPDATE SKIP LOCKED;
   ```
   *RLS Evaluation:* Uses `USING`. Evaluates to `TRUE` via `CURRENT_USER = 'agentops_queue_admin'`. Selects top candidate across all tenants. **Valid and intended.**
2. **Statement 2 (Step 3.3, Parent Failure Update):**
   ```sql
   UPDATE public.approval_outbox
   SET status = 'failed', failure_reason = 'PARENT_APPROVAL_NOT_FOUND', ...
   WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
   ```
   *RLS Evaluation:* Uses `USING` and `WITH CHECK`. Notice that `v_tenant_id` is explicitly in the `WHERE` clause AND `agentops.authenticated_tenant` was set to `v_tenant_id` in Step 3.1b.
3. **Statement 3 (Step 3.4 & 3.5, Worker Failure Updates):**
   ```sql
   UPDATE public.approval_outbox SET status = 'failed' ... WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
   ```
   *RLS Evaluation:* Explicit `WHERE tenant_id = v_tenant_id` matches GUC.
4. **Statement 4 (Step 6, Cryptographic Tamper Failure Update):**
   ```sql
   UPDATE public.approval_outbox SET status = 'failed' ... WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
   ```
   *RLS Evaluation:* Explicit `WHERE tenant_id = v_tenant_id` matches GUC.
5. **Statement 5 (Step 7, Claim Lease State Transition):**
   ```sql
   UPDATE public.approval_outbox
   SET status = 'claimed', claim_lease_expires_at = v_lease_expiry, ...
   WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
   ```
   *RLS Evaluation:* Explicit `WHERE tenant_id = v_tenant_id` matches GUC.

### 6.4 Threat Model Verdict on Finding `AUDIT3-01`
While all five `UPDATE` statements inside `claim_approval_for_dispatch` explicitly filter by `AND tenant_id = v_tenant_id`, **the policy itself provides no defense-in-depth on the write path.**
- Because the policy is declared `FOR ALL`, any rogue query, extension, or auxiliary procedure executed by `agentops_queue_admin` can target any tenant's existing rows for an `UPDATE`.
- Furthermore, because `approval_outbox` references `approvals(tenant_id, approval_id)` via a composite foreign key, an attempt to alter `tenant_id` from Tenant B to Tenant A would fail FK validation unless a matching `approval_id` exists in Tenant A. However, in-place corruption of other fields (e.g. marking Tenant B's outbox row as `failed` while running in Tenant A context) is permitted by the policy.
- **Remediation Mandate:** Split the policy into two distinct permissive policies:
  1. `rls_approval_outbox_queue_read`: `AS PERMISSIVE FOR SELECT TO PUBLIC USING (CURRENT_USER = 'agentops_queue_admin')`
  2. `rls_approval_outbox_tenant_isolation`: `AS PERMISSIVE FOR ALL TO PUBLIC USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')) WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))`
  Under this split, `agentops_queue_admin` enjoys cross-tenant read privileges *strictly* for `SELECT`, while all write operations (`UPDATE`, `DELETE`) are strictly constrained to the authenticated tenant at the policy layer.

---

## 7. Audit C — SECURITY DEFINER Identity Matrix

### 7.1 Authoritative Managed Routine Identity Inventory

| Routine Name | Invoking Role (`SESSION_USER`) | Routine Owner | Effective Execution User (`CURRENT_USER`) | Function Identity Guard | Fixed `search_path` | Public Execute Status | Authorized Execute Role |
|:---|:---:|:---:|:---:|:---|:---:|:---:|:---:|
| `create_approval` | `agentops_runtime` | `agentops_db_owner` | `agentops_db_owner` | `SESSION_USER = 'agentops_runtime'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_runtime` |
| `assign_worker_to_approval` | `agentops_scheduler` | `agentops_db_owner` | `agentops_db_owner` | `SESSION_USER = 'agentops_scheduler'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_scheduler` |
| `ingest_approval_result` | `agentops_runtime` | `agentops_db_owner` | `agentops_db_owner` | `SESSION_USER = 'agentops_runtime'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_runtime` |
| `resolve_ambiguous_class_c_approval`| `agentops_runtime` | `agentops_db_owner` | `agentops_db_owner` | `SESSION_USER = 'agentops_runtime'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_runtime` |
| `reconcile_expired_class_c_outbox` | `agentops_scheduler` | `agentops_queue_admin` | `agentops_queue_admin` | `SESSION_USER = 'agentops_scheduler'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_scheduler` |
| `claim_approval_for_dispatch` | `agentops_dispatcher` | `agentops_queue_admin` | `agentops_queue_admin` | `SESSION_USER = 'agentops_dispatcher'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_dispatcher` |

### 7.2 Identity Guard vs. Grant Consistency
1. **Verification of Routine Identity Guards:**
   Every one of the six routines enforces an explicit assertion at Step 1:
   ```sql
   IF SESSION_USER IS DISTINCT FROM '<authorized_role>' THEN
       RAISE EXCEPTION 'UNAUTHORIZED_CALLER: ...', SESSION_USER USING ERRCODE = '42501';
   END IF;
   ```
   This ensures that even if a role acquires `EXECUTE` privilege through an accidental grant, the routine fails closed immediately upon execution.
2. **Scheduler Authorization on `reconcile_expired_class_c_outbox`:**
   - In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` line 1519, the grant is strictly `TO agentops_scheduler;`.
   - In `verify_schema_drift()`, Assertion 68 verifies `has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')`, and Assertion 80 verifies that `agentops_worker`, `agentops_dispatcher`, and `agentops_runtime` are denied execute.
   - **Contradiction (Finding AUDIT3-03):** In `PHASE_2_5_V3_4_10_ARCHITECTURE.md` lines 1492 and 2796, the text still states `GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_dispatcher, agentops_runtime;`. This documentation drift must be resolved.

### 7.3 Indirect Privilege Escalation & Call Chaining Analysis
We examined the PL/pgSQL body of all six routines for indirect execution risks:
- None of the six routines invoke another managed routine.
- None of the six routines invoke dynamic SQL (`EXECUTE format(...)`).
- All cryptographic functions (`digest()`, `convert_to()`, `encode()`) and utility functions (`clock_timestamp()`, `gen_random_uuid()`) resolve to `pg_catalog` or `extensions` via fixed `search_path = pg_catalog, extensions, pg_temp`.
- A caller executing `claim_approval_for_dispatch` cannot indirectly trigger `create_approval` or `assign_worker_to_approval`.
"""

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\audit_part2.md', 'w', encoding='utf-8') as f:
    f.write(p2)
print("Wrote Part 2")

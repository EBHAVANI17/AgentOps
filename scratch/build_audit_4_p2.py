# scratch/build_audit_4_p2.py

part2 = """
---

## 4. Audit A — Row-Level Security & Cross-Tenant Access (`AUDIT4-A01`)

### 4.1 Inspection of Outbox RLS Policy Definitions
In Section 6 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, the outbox policies are declared as:
```sql
CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox
AS PERMISSIVE FOR SELECT TO agentops_queue_admin
USING (true);

CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

#### Policy Structure Analysis:
1. **Queue-Read Policy (`rls_approval_outbox_queue_read`):**
   - **Mode:** `AS PERMISSIVE`.
   - **Command:** Strictly `FOR SELECT` (`polcmd = 'r'`).
   - **Target Role:** Strictly `agentops_queue_admin` (`polroles = {agentops_queue_admin}`).
   - **Expression:** `USING (true)`, `WITH CHECK` is `NULL`.
   - **Audit Assessment:** Correct. Because it is scoped `FOR SELECT`, PostgreSQL kernel row security never evaluates this policy during `UPDATE` or `DELETE` row-qualification stages.
2. **Tenant-Isolation Policy (`rls_approval_outbox_tenant_isolation`):**
   - **Mode:** `AS PERMISSIVE`.
   - **Command:** `FOR ALL` (`polcmd = '*'`).
   - **Target Role:** `TO PUBLIC`.
   - **Expressions:** Both `USING` and `WITH CHECK` enforce `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')`.
   - **Audit Assessment:** Correct. When `agentops_queue_admin` executes an `UPDATE`, `rls_approval_outbox_queue_read` is ignored, and only this policy applies.

### 4.2 Effective Policy Composition across All Eight Tables
All 8 tables enforce `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`. Under PostgreSQL RLS composition rules:
$$\text{Access} = (\bigvee \text{Permissive Policies}) \land (\bigwedge \text{Restrictive Policies})$$
- For `approvals`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`, `system_actors`, `gateway_attestation_audit_records`: Exactly 1 `AS PERMISSIVE FOR ALL TO PUBLIC` policy exists. If `agentops.authenticated_tenant` is unset or empty, the predicate evaluates to `NULL` (falsy), returning 0 visible rows and rejecting all writes (strict fail-closed).
- For `gateway_security_config`: Exactly 1 `AS PERMISSIVE FOR ALL TO PUBLIC` policy exists, enforcing `CURRENT_USER = 'agentops_db_owner'`.
- For `approval_outbox`: For `SELECT`, `agentops_queue_admin` matches both policies ($(\text{true}) \lor (\text{tenant match}) \equiv \text{true}$), allowing cross-tenant discovery. For `UPDATE` / `DELETE`, only the tenant-isolation policy applies, requiring tenant matching.

### 4.3 Adversarial Access Scenario Analysis

| Scenario ID | Actor / Operation | Context / GUC | Applicable Policy & Clause | Result | Formal Determination |
|:---:|:---|:---|:---|:---:|:---|
| **SCN-01** | Tenant A attempts `SELECT` on Tenant B's outbox row | `agentops.authenticated_tenant = 'tenant-A'` | `rls_approval_outbox_tenant_isolation` (`USING`) | 0 rows returned | **PASS (Proven by Static Logic)** |
| **SCN-02** | Tenant A attempts `UPDATE` on Tenant B's outbox row | `agentops.authenticated_tenant = 'tenant-A'` | `rls_approval_outbox_tenant_isolation` (`USING`) | 0 rows updated | **PASS (Proven by Static Logic)** |
| **SCN-03** | Tenant A attempts `DELETE` on Tenant B's outbox row | `agentops.authenticated_tenant = 'tenant-A'` | `rls_approval_outbox_tenant_isolation` (`USING`) | 0 rows deleted | **PASS (Proven by Static Logic)** |
| **SCN-04** | `agentops_queue_admin` `SELECT` candidates across all tenants | Unset or any tenant | `rls_approval_outbox_queue_read` (`USING (true)`) | Candidates visible | **PASS (Proven by Static Logic)** |
| **SCN-05** | `agentops_queue_admin` attempts `UPDATE` on Tenant B's row | `agentops.authenticated_tenant = 'tenant-A'` | `rls_approval_outbox_tenant_isolation` (`USING`) | 0 rows updated | **PASS (Proven by Static Logic)** |
| **SCN-06** | `agentops_queue_admin` attempts `DELETE` on Tenant B's row | `agentops.authenticated_tenant = 'tenant-A'` | Direct `DELETE` privilege revoked; RLS denies | Execution error (42501) | **PASS (Proven by Static Logic)** |
| **SCN-07** | `agentops_queue_admin` attempts `INSERT` for Tenant B | `agentops.authenticated_tenant = 'tenant-A'` | Direct `INSERT` revoked; `WITH CHECK` denies | Execution error (42501) | **PASS (Proven by Static Logic)** |
| **SCN-08** | Unauthorized role attempts access with unset GUC | GUC is `NULL` | Tenant isolation policy (`USING`) evaluates to `NULL` | 0 rows returned | **PASS (Proven by Static Logic)** |
| **SCN-09** | Unauthorized role attempts access with empty GUC `''` | GUC is `''` | `nullif('', '')` returns `NULL` | 0 rows returned | **PASS (Proven by Static Logic)** |
| **SCN-10** | Role attempts access with malformed tenant string | GUC is `'attacker'' OR ''1''=''1'` | Parameterized GUC string comparison; not evaluated as SQL | 0 rows returned | **PASS (Proven by Static Logic)** |
| **SCN-11** | Application role attempts to assume `agentops_queue_admin` | Any context | `agentops_queue_admin` has `NOLOGIN`, `NOINHERIT`, zero grants | Execution error (42501) | **PASS (Proven by Static Logic)** |
| **SCN-12** | `SECURITY DEFINER` routine owned by `agentops_db_owner` | Any context | Governed by `FORCE ROW LEVEL SECURITY`; owner has `NOBYPASSRLS` | Strictly bound by RLS | **PASS (Proven by Static Logic)** |

### 4.4 Role Privilege & Execution Boundary Audit
1. `agentops_queue_admin` is created with:
   `NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`.
2. Direct table grants in Section 4 are strictly minimal:
   - `GRANT USAGE ON SCHEMA public TO agentops_queue_admin;`
   - `GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;`
   - `GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;`
3. Direct `DELETE` and `TRUNCATE` are revoked across all relations.
4. `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` execute with `SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp` and are owned by `agentops_queue_admin`.
5. **Conclusion on Audit A:** The policy separation on `approval_outbox` correctly restricts cross-tenant reads to `SELECT` for `agentops_queue_admin`, and prevents cross-tenant writes.

---

## 5. Audit B — Tenant GUC Lifecycle & Exception Safety (`AUDIT4-A02`)

### 5.1 Control Flow Analysis of Managed Routines
We reconstructed the complete control flow of `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`:
1. **Routine Entry:** Captures `v_prior_tenant := current_setting('agentops.authenticated_tenant', true);`.
2. **Early Parameter Validation Failures:** In `claim_approval_for_dispatch`, parameter assertions (e.g. `p_dispatcher_instance_id IS NULL`, invalid lease duration) execute:
   ```sql
   RAISE EXCEPTION ... USING ERRCODE = '22023';
   ```
   **Finding:** These early validation checks execute *before* any tenant GUC mutation occurs. Therefore, if they fail, `v_prior_tenant` has not been altered.
3. **Candidate Not Found Branch:** Restores `v_prior_tenant` before executing `RETURN;`.
4. **Candidate Claim & Lock Attempt:** Once `v_outbox` is locked, the function mutates the GUC:
   ```sql
   PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);
   ```
5. **Nested Subtransaction Contention Handling:**
   When `SELECT ... FROM public.approvals FOR UPDATE NOWAIT` encounters lock contention, PostgreSQL raises SQLSTATE `55P03`. The `EXCEPTION WHEN lock_not_available THEN` block traps the error, appends `v_outbox.outbox_id` to `v_excluded_outbox_ids`, and restores `v_prior_tenant`:
   ```sql
   IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
       PERFORM set_config('agentops.authenticated_tenant', '', true);
   ELSE
       PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
   END IF;
   ```
6. **Attempt Cap Branch:** When `v_candidate_attempt_count >= 10`, `v_prior_tenant` is restored before returning empty.
7. **Clean Successful Return:** `v_prior_tenant` is restored immediately prior to `END;`.

### 5.2 Critical Vulnerability: Missing Root-Level Exception Handler (`AUDIT4-05`, High)
While normal exits and inner subtransaction rollbacks execute restoration code, **neither routine contains a top-level `EXCEPTION WHEN OTHERS THEN` handler at the root function block**:
- **Execution Path:** Suppose an unexpected exception occurs after Step 4 (e.g., dynamic constraint violation, memory allocation failure, serialization failure `40001`, or connection glitch).
- **Control Flow:** The exception aborts the routine body and propagates outward immediately. The clean restoration block at the bottom of the function **is completely bypassed**.
- **Transaction Interaction Threat:**
  - If the outer client transaction aborts completely, PostgreSQL's `AtAbort_GUC()` discards `is_local = true` settings.
  - **HOWEVER**, if an application client (e.g., Python/Go background dispatcher worker) wraps the stored procedure call inside a client-side subtransaction (e.g., `SAVEPOINT sv_dispatch; SELECT * FROM claim_approval_for_dispatch(...); ROLLBACK TO SAVEPOINT sv_dispatch;`), the subtransaction rollback restores the transaction-level GUC state to what it was *before* the savepoint.
  - **BUT** if the client catches the PL/pgSQL exception *without* a savepoint (or if the client connection pooler reuses the transaction block), the GUC remains bound to `v_tenant_id`!
- **Required Remediation:** Both routines must wrap their entire executable bodies in a root `BEGIN ... EXCEPTION WHEN OTHERS THEN` block that restores `v_prior_tenant` before re-raising (`RAISE;`).

### 5.3 Context Preservation vs. Cryptographic Authentication
- Preserving `v_prior_tenant` is purely an operational hygiene mechanism for connection poolers.
- Stored procedures that mutate tenant state (`create_approval`, `assign_worker_to_approval`, etc.) authenticate callers strictly via HMAC signatures over canonical payloads. A pre-existing custom GUC is **never** accepted as an authentication token.

---

## 6. Audit C — PUBLIC Routine Privilege Revocation (`AUDIT4-A03`)

### 6.1 Fatal Verifier Crash in Assertions 79–84 (`AUDIT4-01`, Critical)
In Section 14 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Assertions 79 through 84 verify PUBLIC revocation using:
```sql
SELECT 79 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'create_approval.revoke_public'::TEXT AS aobj,
       EXISTS (
           SELECT 1 FROM pg_catalog.pg_proc p
           JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
           WHERE n.nspname = 'public' AND p.proname = 'create_approval'
             AND has_function_privilege('public', p.oid, 'EXECUTE')
       ) AS adrift, ...
```

#### Forensic PostgreSQL Kernel Analysis:
1. In PostgreSQL (`src/backend/utils/adt/acl.c`), the first argument of `has_function_privilege(role, function, privilege)` takes a role identifier. When passed text literal `'public'`, PostgreSQL calls `get_role_oid("public", false)`.
2. `get_role_oid()` scans `pg_authid` for a role matching the name `"public"`.
3. In PostgreSQL's security architecture, `PUBLIC` is a special pseudo-role representing all users. It is **not** an entry in `pg_authid`. Its internal identifier is `ACL_ID_PUBLIC` (`0::oid` / `InvalidOid`).
4. Because no role named `"public"` exists in `pg_authid`, `get_role_oid()` unconditionally throws:
   ```
   ERROR: role "public" does not exist
   ```
5. **Impact:** Any invocation of `verify_schema_drift()` encounters this statement in its CTE and **crashes immediately with a fatal runtime error**. The verifier is completely inoperable in PostgreSQL.

### 6.2 Authoritative Catalog Inspection via `aclexplode`
To verify that `PUBLIC` possesses zero `EXECUTE` privileges without crashing, the catalog inspection must examine `pg_proc.proacl`:
1. When a function is newly created in PostgreSQL, `p.proacl` is `NULL`. Under PostgreSQL default privileges (SQL standard), a `NULL` `proacl` grants `EXECUTE` to `PUBLIC`!
2. When `REVOKE ALL ON FUNCTION ... FROM PUBLIC;` is executed, `p.proacl` becomes a non-null array of `aclitem`.
3. If an explicit grant to `PUBLIC` exists, `aclexplode(p.proacl)` outputs a tuple with `grantee = 0` and `privilege_type = 'EXECUTE'`.
4. Therefore, the mathematically sound catalog assertion is:
   ```sql
   EXISTS (
       SELECT 1 FROM pg_catalog.pg_proc p
       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
       WHERE n.nspname = 'public' AND p.proname = 'create_approval'
         AND (
             p.proacl IS NULL
             OR EXISTS (
                 SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                 WHERE grantee = 0 AND privilege_type = 'EXECUTE'
             )
         )
   ) AS adrift
   ```

### 6.3 Audit of Explicit Revocation Statements
In Sections 8–13 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, every routine is followed by:
```sql
REVOKE ALL ON FUNCTION public.<routine>(...) FROM PUBLIC;
```
This is present on all 6 routines. The defect lies strictly within the verifier query in Section 14.

---

## 7. Audit D — Effective Function Privileges & Role Membership (`AUDIT4-A04`)

### 7.1 Effective Privilege Matrix
We evaluated direct ACLs, role inheritance, and `SECURITY DEFINER` contexts across all roles:

| Stored Procedure | Owner Role | `PUBLIC` | `agentops_runtime` | `agentops_dispatcher` | `agentops_scheduler` | `agentops_worker` | `agentops_queue_admin` |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `create_approval` | `agentops_db_owner` | DENIED | **EXECUTE (Direct)** | DENIED | DENIED | DENIED | DENIED |
| `assign_worker_to_approval` | `agentops_db_owner` | DENIED | DENIED | DENIED | **EXECUTE (Direct)** | DENIED | DENIED |
| `ingest_approval_result` | `agentops_db_owner` | DENIED | **EXECUTE (Direct)** | DENIED | DENIED | DENIED | DENIED |
| `resolve_ambiguous_class_c_approval`| `agentops_db_owner` | DENIED | **EXECUTE (Direct)** | DENIED | DENIED | DENIED | DENIED |
| `reconcile_expired_class_c_outbox` | `agentops_queue_admin`| DENIED | DENIED | DENIED | **EXECUTE (Direct)** | DENIED | Owner Context |
| `claim_approval_for_dispatch` | `agentops_queue_admin`| DENIED | DENIED | **EXECUTE (Direct)** | DENIED | DENIED | Owner Context |

### 7.2 Privilege Isolation Determination
1. All application login roles are created with `NOINHERIT`. No role can inherit privileges from another role.
2. Direct table DML is completely revoked from all application login roles.
3. Every routine executes with `SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp`, preventing search_path hijacking.
4. Unauthorized roles cannot acquire execution privileges through group membership or routine chaining.
"""

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\audit4_part2.md', 'w', encoding='utf-8') as f:
    f.write(part2)
print('Wrote audit4_part2.md')

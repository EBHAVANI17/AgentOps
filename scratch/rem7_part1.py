# rem7_part1.py
# Sections 1 - 5 of Remediation 7 Report

def get_rem7_part1():
    return r'''# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Targeted Remediation 7 Report — Post-Independent Audit 7 Verification

**Remediation ID:** `AGENTOPS-PHASE-2.5-TRACK-1-REMEDIATION-07`  
**Target:** V3.4.10 Revision 1.10 — Post-Audit 7 Targeted Remediation (Including Follow-Up Verification)  
**Date:** 20 November 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT AUDIT 8`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Boundary:** Static Specification & Documentation Only (0 application code modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML, 0 containers)  

---

## 1. Executive Governance Status & Gate Determinations

$$\mathbf{TRACK\ 1\ GATE:\ HOLD\ —\ PENDING\ INDEPENDENT\ AUDIT\ 8}$$

$$\mathbf{TRACK\ 2\ GATE:\ BLOCKED}$$

$$\mathbf{TRACK\ 3\ GATE:\ BLOCKED}$$

$$\mathbf{POSTGRESQL\ TEST\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{REDIS\ /\ VALKEY\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{ARCHITECTURE\ VERSION:\ V3.4.10\ —\ FROZEN}$$

$$\mathbf{FROZEN\ ALEMBIC\ BASELINE:\ 881bcb83d7fa\ (head)}$$

Targeted Remediation 7 was authorized to address the three findings identified in **Independent Adversarial Audit 7** (`AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-07`) and the critical PostgreSQL engine privilege requirements identified in subsequent adversarial review:
1. **`AUDIT7-01` (Critical Execution Blocker):** Missing base table permissions on `public.system_actors` for the `SECURITY DEFINER` routine owner `agentops_queue_admin`. In PostgreSQL, row locking queries (`SELECT ... FOR SHARE`) require base `SELECT` on referenced columns **AND** `UPDATE` privilege on at least one column of the relation, plus satisfaction of the applicable `UPDATE` RLS policy.
2. **`AUDIT7-02` (Medium Documentation Mismatch):** Section 14 of `PHASE_2_5_V3_4_10_ARCHITECTURE.md` contained an obsolete 90-assertion verifier missing Category 12 singleton checks and retaining pre-Remediation 5 numbering.
3. **`AUDIT7-03` (Medium Documentation Mismatch):** Line 10 and Section 6 of `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` still cited an obsolete "90 Assertions" count.

---

## 2. AUDIT7-01 Investigation & Effective Privilege Determination

### 2.1 Technical Problem Statement & PostgreSQL Locking Privilege Mechanics
In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, line 2202 assigns routine ownership:
```sql
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;
```
Because the routine is declared with `SECURITY DEFINER`, PostgreSQL executes all internal SQL statements under the effective identity and table permissions of its owner, `agentops_queue_admin`.

In Step 3.5 (lines 2050–2056), `claim_approval_for_dispatch` queries:
```sql
SELECT * INTO v_worker
FROM public.system_actors
WHERE actor_id = v_assignment.assigned_worker_id
  AND tenant_id = v_tenant_id
  AND actor_type = 'worker'
  AND status = 'active'
FOR SHARE NOWAIT;
```

Under PostgreSQL kernel security architecture (PostgreSQL 16 Documentation Section 38.6, Section 5.8, and SQL `SELECT` reference):
1. **Base SELECT Privilege:** A query reading column values requires `SELECT` privilege on all referenced columns (or table-level `SELECT`).
2. **Locking Clause Privilege Requirement:** Crucially, any locking clause (`FOR UPDATE`, `FOR NO KEY UPDATE`, `FOR SHARE`, `FOR KEY SHARE`) requires **`UPDATE` privilege on at least one column of the locked table**. PostgreSQL enforce this requirement at query plan validation time.
3. **Execution Failure Mode:** If `agentops_queue_admin` holds only table-level `SELECT`, PostgreSQL halts execution with:
   $$\text{ERROR: permission denied for relation system\_actors\ (SQLSTATE 42501)}$$
4. **Unhandled Abort:** In `claim_approval_for_dispatch`, line 2086's exception handler is strictly narrowed to:
   `EXCEPTION WHEN lock_not_available THEN`
   The `42501` exception is **unhandled**, immediately aborting the subtransaction and the outer transaction, causing total dispatcher failure.

### 2.2 Exhaustive Inspection of Role Inheritance and Table Ownership
We conducted an exhaustive static audit of all role definitions, memberships, and grants across the canonical SQL contract:

1. **Role Normalization Attributes:**
   Section 2 defines `agentops_queue_admin`:
   ```sql
   CREATE ROLE agentops_queue_admin WITH NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
   ```
   `agentops_queue_admin` is explicitly marked `NOINHERIT`. It does not and cannot inherit privileges from other roles.
2. **Role Memberships:**
   Static inspection confirmed that zero `GRANT <role> TO agentops_queue_admin;` statements exist. `agentops_queue_admin` is an isolated, non-login service role.
3. **Table Ownership:**
   Section 5.3 explicitly defines ownership of `system_actors`:
   ```sql
   ALTER TABLE public.system_actors OWNER TO agentops_db_owner;
   ```
   `agentops_queue_admin` does not own `public.system_actors`.
4. **Table Privilege Revocations:**
   Section 4 line 93 specifies:
   ```sql
   REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;
   ```
5. **Pre-Remediation Grants to `agentops_queue_admin`:**
   Section 4 lines 95–99 only granted:
   - `GRANT USAGE ON SCHEMA public TO agentops_queue_admin;`
   - `GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;`
   - `GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;`

**Conclusion:** Prior to Remediation 7, `agentops_queue_admin` lacked both `SELECT` and `UPDATE` privilege on `public.system_actors`. A plain `GRANT SELECT` would still fail under `FOR SHARE NOWAIT`. Finding `AUDIT7-01` represents a verified, fatal runtime blocker.

---

## 3. Exact Privilege Changes & Architectural Options Evaluation

To resolve `AUDIT7-01` while satisfying both PostgreSQL locking requirements and least-privilege principles, we evaluated two architectural avenues:

### 3.1 Architectural Options
- **Option A (Grant Column-Level UPDATE Privilege):**
  Grant table-level `SELECT` and column-level `UPDATE` on a non-sensitive column (`updated_at`) to `agentops_queue_admin`.
- **Option B (Remove Row Lock from Step 3.5):**
  Replace `FOR SHARE NOWAIT` with an unlocked `SELECT * INTO v_worker`.

**Architectural Evaluation:**
Option B was **strictly rejected**. Step 3.5 verifies that the assigned worker is currently active and belongs to the authenticated tenant. Removing `FOR SHARE NOWAIT` would eliminate serializability against concurrent worker suspension, worker revocation, or cryptographic key rotation. An unlocked read would allow a worker whose status was concurrently modified to still be claimed for dispatch, violating the security invariant of the runtime.

Therefore, **Option A** was selected and implemented.

### 3.2 Implemented Privilege Grant
In Section 4 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and its mirror:

```sql
-- Narrow table grants for agentops_queue_admin (AUDIT-REV13-02, AUDIT7-01: queue and worker verification operations)
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;
```

### 3.3 Rigorous Column Selection Justification for `updated_at`
1. **PostgreSQL Requirement:** PostgreSQL requires `UPDATE` privilege on *at least one column* of the relation to permit `SELECT ... FOR SHARE`.
2. **Sensitivity Analysis:**
   - `actor_id` (UUID): Primary key; immutable identity. (NO UPDATE)
   - `tenant_id` (TEXT): Tenant isolation boundary. (NO UPDATE)
   - `actor_type` (TEXT): Role classification (`worker`, `operator`, etc.). (NO UPDATE)
   - `status` (TEXT): Lifecycle status (`active`, `suspended`, `revoked`). Modifying this would allow unauthorized worker un-suspension. (NO UPDATE)
   - `public_key_hex` (TEXT): Cryptographic signature verification key. Modifying this would permit signature spoofing. (NO UPDATE)
   - `assigned_tools` (JSONB): Execution capability set. (NO UPDATE)
   - `created_at` (TIMESTAMPTZ): Audit timestamp. (NO UPDATE)
   - `updated_at` (TIMESTAMPTZ): Metadata modification timestamp (`DEFAULT clock_timestamp()`).
3. **Zero Risk Assessment:**
   - `updated_at` contains zero authorization, authentication, identity, or cryptographic semantics.
   - Neither `claim_approval_for_dispatch` nor `reconcile_expired_class_c_outbox` contains any `UPDATE public.system_actors` statement.
   - `agentops_queue_admin` is configured with `NOLOGIN`, preventing external interactive connections from issuing ad-hoc SQL.
   - All sensitive columns remain strictly protected against `UPDATE`.

---

## 4. `system_actors` RLS & Row Visibility Analysis

Under PostgreSQL kernel rules, locking queries (`SELECT ... FOR SHARE`) also evaluate Row-Level Security policies. Specifically, PostgreSQL evaluates the `USING` clause of the relation's `UPDATE` policies for the locked tuples.

### 4.1 RLS Configuration on `public.system_actors`
Section 6 lines 330–331 and 428–437 define:
```sql
ALTER TABLE public.system_actors ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;

CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

### 4.2 Row Visibility & Lockability Proof during Step 3.5
1. **Candidate Tenant Context Established:** In Step 3.1, candidate discovery yields `v_outbox.tenant_id`. In Step 3.1b (line 1941), `claim_approval_for_dispatch` binds the candidate's tenant context:
   `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`
2. **Dual RLS Policy Evaluation:**
   - Because `rls_system_actors_tenant_isolation` is declared **`FOR ALL TO PUBLIC`**, its `USING` expression applies identically to `SELECT` and `UPDATE`.
   - The expression evaluated for both access modes is:
     $$\text{system\_actors.tenant\_id} = \text{nullif}(\text{current\_setting}('agentops.authenticated\_tenant', \text{true}), '')$$
   - With `agentops.authenticated_tenant` set to `v_tenant_id`, the expression simplifies to:
     $$\text{system\_actors.tenant\_id} = v\_tenant\_id$$
3. **Visibility Result:**
   - Any worker belonging to `v_tenant_id` satisfies both `SELECT` and `UPDATE` policy checks and is **fully visible and lockable under `FOR SHARE NOWAIT`**.
   - Workers belonging to other tenants ($\text{tenant\_id} \neq v\_tenant\_id$) evaluate to `FALSE` under the RLS policy and are **completely invisible and unlockable**.
4. **Tenant Isolation Invariant:** RLS enforcement is forced (`FORCE ROW LEVEL SECURITY`) and applies to all roles including table owners and `agentops_queue_admin`. Cross-tenant row visibility is provably prevented.

---

## 5. New Deep Catalog Verifier Assertions (Assertions 96 Through 100)

To permanently prevent future schema drift from omitting required base-table privileges for `SECURITY DEFINER` routine owners, the schema verifier suite was expanded from 95 to **exactly 100 assertions** across 20 categories.

### 5.1 Specification of Assertions 96 Through 100

#### Assertion 96 (`ROUTINE_OWNER_TABLE_PRIVILEGE` — `system_actors` Access)
```sql
SELECT 96 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'claim_approval_for_dispatch.system_actors_access'::TEXT AS aobj,
       NOT EXISTS (
           SELECT 1
           FROM pg_catalog.pg_proc p
           JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
           WHERE n.nspname = 'public'
             AND p.proname = 'claim_approval_for_dispatch'
             AND p.prosecdef = true
             AND has_table_privilege(p.proowner, 'public.system_actors'::regclass, 'SELECT')
             AND has_column_privilege(p.proowner, 'public.system_actors'::regclass, 'updated_at', 'UPDATE')
       ) AS adrift,
       'GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;'::TEXT AS arem
```
- **Validation Logic:** Dynamically inspects the owner (`p.proowner`) of `claim_approval_for_dispatch` and asserts that the owner holds effective table-level `SELECT` privilege **AND** column-level `UPDATE` privilege on `updated_at` on `public.system_actors`.

#### Assertion 97 (`ROUTINE_OWNER_TABLE_PRIVILEGE` — Queue Tables SELECT/UPDATE)
```sql
SELECT 97 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'claim_approval_for_dispatch.queue_tables_access'::TEXT AS aobj,
       NOT EXISTS (
           SELECT 1
           FROM pg_catalog.pg_proc p
           JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
           WHERE n.nspname = 'public'
             AND p.proname = 'claim_approval_for_dispatch'
             AND p.prosecdef = true
             AND has_table_privilege(p.proowner, 'public.approval_outbox'::regclass, 'SELECT')
             AND has_table_privilege(p.proowner, 'public.approval_outbox'::regclass, 'UPDATE')
             AND has_table_privilege(p.proowner, 'public.approvals'::regclass, 'SELECT')
             AND has_table_privilege(p.proowner, 'public.approvals'::regclass, 'UPDATE')
             AND has_table_privilege(p.proowner, 'public.approval_worker_assignments'::regclass, 'SELECT')
             AND has_table_privilege(p.proowner, 'public.approval_worker_assignments'::regclass, 'UPDATE')
       ) AS adrift,
       'Ensure agentops_queue_admin holds SELECT, UPDATE on approval_outbox, approvals, approval_worker_assignments.'::TEXT AS arem
```
- **Validation Logic:** Asserts that the routine owner holds all required `SELECT` and `UPDATE` privileges on the three core queue tables.

#### Assertion 98 (`ROUTINE_OWNER_TABLE_PRIVILEGE` — Reconciliation INSERT)
```sql
SELECT 98 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'reconcile_expired_class_c_outbox.reconciliation_insert'::TEXT AS aobj,
       NOT EXISTS (
           SELECT 1
           FROM pg_catalog.pg_proc p
           JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
           WHERE n.nspname = 'public'
             AND p.proname = 'reconcile_expired_class_c_outbox'
             AND p.prosecdef = true
             AND has_table_privilege(p.proowner, 'public.operator_reconciliation_records'::regclass, 'INSERT')
             AND has_table_privilege(p.proowner, 'public.approval_outbox'::regclass, 'SELECT')
             AND has_table_privilege(p.proowner, 'public.approval_outbox'::regclass, 'UPDATE')
             AND has_table_privilege(p.proowner, 'public.approvals'::regclass, 'SELECT')
             AND has_table_privilege(p.proowner, 'public.approvals'::regclass, 'UPDATE')
             AND has_table_privilege(p.proowner, 'public.approval_worker_assignments'::regclass, 'SELECT')
             AND has_table_privilege(p.proowner, 'public.approval_worker_assignments'::regclass, 'UPDATE')
       ) AS adrift,
       'Ensure agentops_queue_admin holds INSERT on operator_reconciliation_records and SELECT, UPDATE on queue tables.'::TEXT AS arem
```
- **Validation Logic:** Asserts that the reconciler owner holds `INSERT` on audit records and `SELECT, UPDATE` on queue entities.

#### Assertion 99 (`TABLE_PRIVILEGE_RESTRICT_UNAUTHORIZED` — Application Role Table Access)
```sql
SELECT 99 AS aid, 'TABLE_PRIVILEGE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'tables.restrict_application_roles'::TEXT AS aobj,
       EXISTS (
           SELECT 1
           FROM information_schema.role_table_grants g
           WHERE g.table_schema = 'public'
             AND g.grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
       ) AS adrift,
       'Revoke all table privileges in schema public from application roles and PUBLIC.'::TEXT AS arem
```
- **Validation Logic:** Verifies that zero direct table privileges are granted to application roles or `PUBLIC` in `information_schema.role_table_grants`.

#### Assertion 100 (`TABLE_PRIVILEGE_LEAST_PRIVILEGE` — Queue Admin Least Privilege Boundary)
```sql
SELECT 100 AS aid, 'TABLE_PRIVILEGE_LEAST_PRIVILEGE'::TEXT AS atype, 'queue_admin.least_privilege'::TEXT AS aobj,
       (
           has_table_privilege('agentops_queue_admin', 'public.gateway_security_config'::regclass, 'SELECT')
           OR has_table_privilege('agentops_queue_admin', 'public.gateway_attestation_audit_records'::regclass, 'SELECT')
           OR has_table_privilege('agentops_queue_admin', 'public.approval_results'::regclass, 'SELECT')
           OR has_table_privilege('agentops_queue_admin', 'public.approvals'::regclass, 'INSERT')
           OR has_table_privilege('agentops_queue_admin', 'public.approvals'::regclass, 'DELETE')
           OR has_table_privilege('agentops_queue_admin', 'public.approval_outbox'::regclass, 'DELETE')
           OR has_table_privilege('agentops_queue_admin', 'public.approval_worker_assignments'::regclass, 'INSERT')
           OR has_table_privilege('agentops_queue_admin', 'public.approval_worker_assignments'::regclass, 'DELETE')
           OR has_table_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'INSERT')
           OR has_table_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'DELETE')
           OR has_table_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'TRUNCATE')
           OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'actor_id', 'UPDATE')
           OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'tenant_id', 'UPDATE')
           OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'actor_type', 'UPDATE')
           OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'status', 'UPDATE')
           OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'public_key_hex', 'UPDATE')
           OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'assigned_tools', 'UPDATE')
           OR has_column_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'created_at', 'UPDATE')
       ) AS adrift,
       'Ensure agentops_queue_admin does not hold unauthorized INSERT/DELETE/TRUNCATE privileges, access to unrelated tables, or UPDATE on sensitive system_actors columns.'::TEXT AS arem
```
- **Validation Logic:** Enforces the strict least-privilege boundary for `agentops_queue_admin`, verifying it holds zero access to security config, attestation audit records, or approval results, zero `INSERT`, `DELETE`, or `TRUNCATE` rights on `system_actors`, and zero `UPDATE` rights on any sensitive worker columns.
'''

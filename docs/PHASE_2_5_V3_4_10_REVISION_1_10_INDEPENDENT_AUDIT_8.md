# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Independent Adversarial Audit 8 — Master Audit Report

**Audit ID:** `AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-08`  
**Target:** V3.4.10 Revision 1.10 — Post-Remediation 7 & Remediation 7 Follow-Up Candidate  
**Audit Date:** 20 November 2026  
**Auditor Classification:** Independent Adversarial Specification & SQL Contract Auditor  
**Primary Focus:** Independent verification of PostgreSQL locking privilege mechanics (`SELECT ... FOR SHARE`), RLS policy evaluation, containment of the `updated_at` write capability, Deep Catalog Verifier Assertions 96–100, and cross-document specification consistency.  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Deliverable Path:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_8.md`  

---

## 1. Executive Summary & Master Governance Verdict

$$\mathbf{STATIC\ SPECIFICATION\ VERDICT:\ PASS}$$

$$\mathbf{TRACK\ 1\ GOVERNANCE\ GATE:\ HOLD\ —\ AWAITING\ USER\ HARNESS\ COMMISSIONING}$$

$$\mathbf{TRACK\ 2\ GATE:\ BLOCKED}$$

$$\mathbf{TRACK\ 3\ GATE:\ BLOCKED}$$

$$\mathbf{POSTGRESQL\ TEST\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{REDIS\ /\ VALKEY\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{ARCHITECTURE\ VERSION:\ V3.4.10\ —\ FROZEN}$$

$$\mathbf{FROZEN\ ALEMBIC\ BASELINE:\ 881bcb83d7fa\ (head)}$$

### 1.1 Audit Determination Overview
Independent Adversarial Audit 8 conducted a rigorous, read-only static source inspection of the completed **V3.4.10 Revision 1.10 Remediation 7 and Remediation 7 Follow-Up** specifications. The audit independently analyzed the PostgreSQL kernel privilege and Row-Level Security (RLS) execution models, traced the Abstract Syntax Tree (AST) of all `SECURITY DEFINER` routines, audited the effective privileges of the service roles, evaluated the 100-assertion verifier catalog logic, and cross-examined all 8 companion architectural specifications.

The findings of Audit 8 are summarized as follows:
1. **Locking Read Privilege Mechanics Confirmed:** In PostgreSQL, locking clauses (`FOR SHARE`, `FOR UPDATE`) require base `SELECT` privilege on referenced columns plus `UPDATE` privilege on at least one column of the relation. The grant `GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;` strictly and accurately satisfies this engine-level check while preventing table-wide mutation rights.
2. **`updated_at` Write Capability Statically Contained:** An exhaustive audit of all routines in the schema established that `agentops_queue_admin` owns exactly two routines: `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`. Neither routine contains any `UPDATE public.system_actors` statement, neither routine contains dynamic SQL (`EXECUTE`), neither role has `LOGIN` permissions, and direct table access is revoked from all application roles and `PUBLIC`. The write capability is completely dormant and cannot be influenced by callers.
3. **RLS Policy Composition & Row Visibility Proven:** `public.system_actors` defines exactly one policy (`rls_system_actors_tenant_isolation`), declared `AS PERMISSIVE FOR ALL TO PUBLIC`. Because it is declared `FOR ALL`, its `USING` expression governs both `SELECT` and `UPDATE` (evaluating locking reads). Because `agentops.authenticated_tenant` is bound to the candidate tenant ID at Step 3.1b prior to Step 3.5, the candidate worker tuple is visible and lockable, while foreign-tenant worker tuples evaluate to `FALSE` and remain strictly invisible and unlockable.
4. **Deep Catalog Verifier Suite (100 Assertions) Verified:** Assertions 96 through 100 in `verify_schema_drift()` correctly validate the routine owner's effective table and column privileges, queue table access, reconciliation audit insert permissions, application-role revocations, and least-privilege boundaries (rejecting table-wide UPDATE and UPDATE on all 7 sensitive actor columns).
5. **Specification Consistency & Parity:** The canonical SQL contract and its distribution mirror exhibit 100.0% exact byte-for-byte parity (191,973 bytes, SHA-256: `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1`). All companion documents (`ARCHITECTURE.md`, `PRIVILEGE_AND_RLS_MATRIX.md`, `SCHEMA_VERIFIER_CONTRACT.md`) are completely synchronized.

Two minor informational observations (`AUDIT8-01` and `AUDIT8-02`, Low Severity) were identified regarding catalog query surface area in Assertions 99 and 100, which do not impair static correctness.

---

## 2. Governance Constraints & Adversarial Methodology

### 2.1 Mandatory Governance Boundaries
This audit was conducted strictly within the authorized governance boundaries:
- **Zero Version Bump:** Architecture version remains strictly `V3.4.10 — FROZEN`.
- **Zero Migration Drift:** Alembic migration baseline remains strictly `881bcb83d7fa (head)`.
- **Zero Code Modifications:** No files under `app/`, `agentops/`, `tests/`, `migrations/`, or `alembic/` were modified.
- **Zero Database Operations:** No live SQL, DDL, DML, database connections, Docker containers, or Redis/Valkey instances were executed.
- **Zero Git Operations:** Zero git commits, branch changes, rebases, or pushes were performed.
- **Independent Adversarial Posture:** The findings, conclusions, and static verification results of the remediation reports were not accepted as proof; every assertion, routine, privilege grant, and RLS predicate was independently reconstructed from canonical sources.

### 2.2 Audit Evidence Base
The audit examined the following canonical documents:
- `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` (Canonical SQL Contract)
- `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` (Distribution SQL Mirror)
- `docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md` (Comprehensive Architecture Specification)
- `docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` (Schema Drift Verifier Contract)
- `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` (Privilege and RLS Matrix)
- `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` (Claim Routine Specification)
- `docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` (Monotonic Lock Order Hierarchy)
- `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` (Concurrency and Deadlock Epistemology)

---

## 3. Verification of `SELECT ... FOR SHARE` Privilege Requirements

### 3.1 PostgreSQL Kernel Locking Privilege Mechanics
We reconstructed the exact privilege checking rules enforced by the PostgreSQL query planner and executor (PostgreSQL 16 Documentation Section 38.6, Section 5.8, and SQL `SELECT` reference):
1. **Projection and Filter Privileges:** Any query reading data requires `SELECT` privilege on every column evaluated in the `SELECT` list, `WHERE` clause, `JOIN` condition, and `ORDER BY` clause. If table-level `SELECT` is held, this requirement is trivially satisfied.
2. **Row Locking Privileges:** PostgreSQL's locking clauses (`FOR UPDATE`, `FOR NO KEY UPDATE`, `FOR SHARE`, `FOR KEY SHARE`) place explicit tuple-level locks in shared memory. Under PostgreSQL kernel rules:
   $$\text{Locking a relation requires } \mathbf{UPDATE} \text{ privilege on at least one column of that relation.}$$
3. **Execution Failure Without UPDATE Privilege:** If a role holds table-level `SELECT` on relation $R$, but holds zero `UPDATE` privilege on any column of $R$, the query planner aborts during parse analysis / privilege validation with:
   $$\text{ERROR: permission denied for relation } R \quad (\text{SQLSTATE } 42501)$$

### 3.2 Evaluation of `claim_approval_for_dispatch` Step 3.5
In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, lines 2050–2056 define Step 3.5:
```sql
SELECT * INTO v_worker
FROM public.system_actors
WHERE actor_id = v_assignment.assigned_worker_id
  AND tenant_id = v_tenant_id
  AND actor_type = 'worker'
  AND status = 'active'
FOR SHARE NOWAIT;
```

Line 2202 establishes routine ownership:
```sql
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;
```
Because the function is declared `SECURITY DEFINER` (line 1823), PostgreSQL executes all internal SQL statements under the authority of `agentops_queue_admin`.

We evaluated the table definition of `public.system_actors` (lines 141–152):
- Columns: `actor_id` (UUID), `tenant_id` (TEXT), `actor_type` (TEXT), `status` (TEXT), `public_key_hex` (TEXT), `assigned_tools` (TEXT[]), `created_at` (TIMESTAMPTZ), `updated_at` (TIMESTAMPTZ).
- `SELECT *` projects all 8 columns.

In Section 4 lines 95–99, the effective grants for `agentops_queue_admin` are:
```sql
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;
```

### 3.3 Effective Privilege Determination
1. **SELECT Privileges:** `GRANT SELECT ON public.system_actors TO agentops_queue_admin` grants table-level `SELECT`, permitting projection of all 8 columns (`actor_id`, `tenant_id`, `actor_type`, `status`, `public_key_hex`, `assigned_tools`, `created_at`, `updated_at`).
2. **Locking Privileges:** `GRANT UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin` grants column-level `UPDATE` on `updated_at`. This satisfies the mandatory PostgreSQL requirement that `UPDATE` privilege exist on at least one column of the relation.
3. **No Table-Level UPDATE:** Table-level `UPDATE` on `public.system_actors` is **NOT** granted.
4. **No Other Column UPDATE:** Columns `actor_id`, `tenant_id`, `actor_type`, `status`, `public_key_hex`, `assigned_tools`, and `created_at` have **ZERO** `UPDATE` privilege.
5. **No Role Inheritance:** `agentops_queue_admin` is defined with `NOINHERIT`. Zero `GRANT <role> TO agentops_queue_admin;` statements exist in the schema.
6. **No PUBLIC Privileges:** Line 93 executes `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM ..., PUBLIC;`.

**Conclusion on Area 1:** The privilege configuration for `agentops_queue_admin` on `public.system_actors` is strictly compliant with PostgreSQL 16 kernel security requirements, successfully authorizing `SELECT ... FOR SHARE NOWAIT` while strictly denying unauthorized write permissions.

---

## 4. Audit of the `updated_at` Write Capability & Attack Surface

The grant of `UPDATE (updated_at)` on `public.system_actors` establishes an effective column-level write privilege in the PostgreSQL catalogs. Audit 8 conducted an adversarial investigation to determine whether this creates an exploitable capability.

### 4.1 Exhaustive Inventory of Routines Owned by `agentops_queue_admin`
We performed a full AST scan across the entire canonical SQL contract to identify every function or procedure owned by `agentops_queue_admin`. Exactly two routines exist:

| Routine Signature | Owner Role | Security Model | Target Relations Touched |
|:---|:---:|:---:|:---|
| `public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT)` | `agentops_queue_admin` | `SECURITY DEFINER` | `approval_outbox`, `approvals`, `approval_worker_assignments`, `system_actors` (read-only) |
| `public.reconcile_expired_class_c_outbox(INTEGER)` | `agentops_queue_admin` | `SECURITY DEFINER` | `approval_outbox`, `approvals`, `approval_worker_assignments`, `operator_reconciliation_records` |

No other routines, trigger functions, or overloads are owned by `agentops_queue_admin`.

### 4.2 AST Analysis of SQL Statements in Owned Routines
We analyzed all SQL statements within both routines:

1. **`reconcile_expired_class_c_outbox` (lines 1388–1558):**
   - Touches `approval_outbox` (`SELECT ... FOR UPDATE`, `UPDATE`).
   - Touches `approvals` (`SELECT ... FOR UPDATE`, `UPDATE`).
   - Touches `approval_worker_assignments` (`SELECT ... FOR UPDATE`, `UPDATE`).
   - Touches `operator_reconciliation_records` (`INSERT`).
   - **Zero references to `public.system_actors` exist in this routine.**
2. **`claim_approval_for_dispatch` (lines 1817–2206):**
   - Step 3.1: `SELECT * FROM public.approval_outbox ...` (Level 3 read).
   - Step 3.2: `SELECT * FROM public.approvals ... FOR UPDATE NOWAIT` (Level 2 lock).
   - Step 3.3b: `SELECT * FROM public.approval_outbox ... FOR UPDATE NOWAIT` (Level 3 lock).
   - Step 3.4: `SELECT * FROM public.approval_worker_assignments ... FOR UPDATE NOWAIT` (Level 4 lock).
   - Step 3.5: `SELECT * FROM public.system_actors ... FOR SHARE NOWAIT` (Level 5 locking read).
   - Mutations (lines 1948, 1970, 2026, 2058, 2150–2175):
     - `UPDATE public.approval_outbox SET ...`
     - `UPDATE public.approvals SET ...`
     - `UPDATE public.approval_worker_assignments SET ...`
   - **Zero `UPDATE public.system_actors` statements exist in this routine.**

### 4.3 Indirect Mutation and Untrusted Caller Analysis
1. **Dynamic SQL Injection:** Neither routine contains any dynamic SQL (`EXECUTE ... USING`). All statements are static, compiled PL/pgSQL expressions. Untrusted callers cannot inject table names, column lists, or clauses.
2. **Input Parameter Influence:**
   - `claim_approval_for_dispatch` accepts `p_dispatcher_instance_id TEXT`, `p_lease_duration_seconds INTEGER`, and `p_worker_capability TEXT`. None of these parameters are used in any `UPDATE` statement targeting `system_actors`.
   - `reconcile_expired_class_c_outbox` accepts `p_batch_size INTEGER`. It does not interact with `system_actors`.
3. **Interactive Session Prohibition:** `agentops_queue_admin` is created with `NOLOGIN`. No external connection can establish a session as `agentops_queue_admin`.
4. **Application Role Revocations:** The caller roles (`agentops_dispatcher`, `agentops_scheduler`, `agentops_runtime`, `agentops_worker`) have all table permissions on `public.system_actors` revoked.
5. **Sensitive Column Protection:** All sensitive columns (`actor_id`, `tenant_id`, `actor_type`, `status`, `public_key_hex`, `assigned_tools`, `created_at`) have zero `UPDATE` privilege. `INSERT`, `DELETE`, and `TRUNCATE` privileges on `system_actors` remain completely absent.

**Conclusion on Area 2:** The `UPDATE (updated_at)` grant is strictly contained. It does not introduce an unintended mutation path, cannot be triggered by untrusted callers, and does not compromise tenant or actor integrity.

---

## 5. Independent Verification of RLS Policy Composition & Row Visibility

Audit 8 independently analyzed the Row-Level Security policy definitions and kernel evaluation semantics for `public.system_actors`.

### 5.1 RLS Configuration and Policy Inventory
In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`:
- Lines 331–332 enable and force RLS:
  ```sql
  ALTER TABLE public.system_actors ENABLE ROW LEVEL SECURITY;
  ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;
  ```
- Lines 429–437 define the policy:
  ```sql
  DROP POLICY IF EXISTS rls_system_actors_tenant_isolation ON public.system_actors;
  DROP POLICY IF EXISTS rls_actors_tenant_isolation ON public.system_actors;
  CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors
  AS PERMISSIVE FOR ALL TO PUBLIC
  USING (
      tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
  )
  WITH CHECK (
      tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
  );
  ```

An automated scan of all policies on `public.system_actors` confirmed that:
- Exactly **1 policy** exists on `public.system_actors`.
- The policy applies to command **`ALL`**.
- The policy applies **`TO PUBLIC`** (binding all database users and roles).
- The policy mode is **`AS PERMISSIVE`**.
- Zero restrictive policies exist on `public.system_actors`.

### 5.2 RLS Evaluation Semantics for `SELECT ... FOR SHARE`
Under PostgreSQL kernel rules (PostgreSQL 16 Documentation Section 5.8):
1. **Applicability:** When a query performs row locking (`FOR SHARE`, `FOR UPDATE`), PostgreSQL checks both the `SELECT` policy (to determine initial tuple visibility) **and** the `UPDATE` policy (to determine whether the tuple may be locked).
2. **Policy Unification:** Because `rls_system_actors_tenant_isolation` is declared **`FOR ALL`**, PostgreSQL applies the same policy definition to both the `SELECT` check and the `UPDATE` locking check.
3. **Predicate Evaluation:**
   The `USING` expression evaluated for both checks is:
   $$\text{system\_actors.tenant\_id} = \text{nullif}(\text{current\_setting}('agentops.authenticated\_tenant', \text{true}), '')$$

### 5.3 Proof of Visibility & Lockability for Candidate Worker
1. **Candidate Discovery:** In Step 3.1, candidate discovery discovers an eligible outbox tuple and assigns its tenant ID to scalar `v_candidate_tenant_id`.
2. **Tenant Context Binding (Step 3.1b, line 1942):**
   `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`
   Here, `v_tenant_id := v_candidate_tenant_id`.
3. **Step 3.5 Execution:**
   When Step 3.5 executes:
   ```sql
   SELECT * INTO v_worker FROM public.system_actors
   WHERE actor_id = v_assignment.assigned_worker_id
     AND tenant_id = v_tenant_id
     AND actor_type = 'worker'
     AND status = 'active'
   FOR SHARE NOWAIT;
   ```
   - For a worker row belonging to the candidate tenant ($\text{system\_actors.tenant\_id} = v\_tenant\_id$):
     $$\text{USING clause: } v\_tenant\_id = \text{nullif}(v\_tenant\_id, '') \implies v\_tenant\_id = v\_tenant\_id \implies \mathbf{TRUE}$$
     The row is visible under `SELECT` and lockable under `UPDATE (FOR SHARE)`.
   - For a worker row belonging to a foreign tenant ($\text{system\_actors.tenant\_id} \neq v\_tenant\_id$):
     $$\text{USING clause: } \text{system\_actors.tenant\_id} = v\_tenant\_id \implies \mathbf{FALSE}$$
     The foreign-tenant row evaluates to `FALSE`. PostgreSQL treats the row as non-existent. It is neither visible nor lockable.
   - If `agentops.authenticated_tenant` is unset or empty:
     $$\text{USING clause: } \text{system\_actors.tenant\_id} = \text{nullif}('', '') \implies \text{system\_actors.tenant\_id} = \text{NULL} \implies \mathbf{NULL} \text{ (Falsy)}$$
     Zero rows are visible or lockable.

### 5.4 GUC Lifecycle & Trust-Boundary Verification
We traced every exit, retry, and exception path in `claim_approval_for_dispatch` to verify GUC containment:

1. **Initialization:** Line 1845 captures the caller's pre-existing tenant context:
   `v_prior_tenant TEXT := current_setting('agentops.authenticated_tenant', true);`
2. **Service-Selected Tenant Context (Step 3.1b):** The GUC is set using transaction-local scope (`is_local = true`). This establishes a Service-Selected Tenant Context solely for internal row locking and mutations. It is not an end-user authentication mechanism.
3. **Contention Exception Handling (lines 2085–2096):**
   When `lock_not_available` occurs:
   - The PL/pgSQL subtransaction (`BEGIN ... EXCEPTION ... END`) aborts automatically.
   - Under PostgreSQL transaction semantics, local GUC assignments within an aborted subtransaction are rolled back to the savepoint.
   - The loop appends `v_candidate_outbox_id` to `v_excluded_outbox_ids` and continues to the next candidate.
4. **Explicit Clean Restoration:**
   Every `RETURN` path (lines 1888, 1926, 1968, 1988, 2011, 2043, 2075, 2102, 2141, 2176, 2193) executes:
   ```sql
   IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
       PERFORM set_config('agentops.authenticated_tenant', '', true);
   ELSE
       PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
   END IF;
   ```
5. **Unhandled Aborts:** If an unexpected exception occurs, the outer transaction rolls back, automatically resetting all session GUCs to pre-transaction values.

**Conclusion on Area 3:** RLS policy composition on `public.system_actors` is provably secure. Step 3.5 satisfies both `SELECT` and `UPDATE` RLS checks for the candidate tenant, strictly prevents foreign-tenant worker row visibility, and guarantees leak-free GUC lifecycle management.


## 6. Audit of Deep Catalog Verifier Assertions 96 Through 100

Audit 8 conducted an adversarial inspection of the actual SQL implementation of Assertions 96 through 100 in `verify_schema_drift()` (lines 3275–3355 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and Section 4 of `SCHEMA_VERIFIER_CONTRACT.md`).

### 6.1 Assertion 96 (`claim_approval_for_dispatch.system_actors_access`)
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
- **Auditor Evaluation:**
  - Validates that `claim_approval_for_dispatch` is in schema `public` and is `SECURITY DEFINER` (`prosecdef = true`).
  - Checks dynamic routine ownership via `p.proowner`.
  - Asserts that `p.proowner` holds table-level `SELECT` privilege on `public.system_actors`.
  - Asserts that `p.proowner` holds column-level `UPDATE` privilege on `updated_at`.
  - If either grant is missing, `NOT EXISTS (...)` returns `TRUE`, correctly flagging drift (`adrift = true`).
  - **Verdict on Assertion 96:** Fully compliant with PostgreSQL 16 privilege checking rules.

### 6.2 Assertion 97 (`claim_approval_for_dispatch.queue_tables_access`)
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
- **Auditor Evaluation:** Validates that the routine owner holds both `SELECT` and `UPDATE` on the three core queue tables (`approval_outbox`, `approvals`, `approval_worker_assignments`).
- **Verdict on Assertion 97:** Fully compliant.

### 6.3 Assertion 98 (`reconcile_expired_class_c_outbox.reconciliation_insert`)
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
- **Auditor Evaluation:** Validates that the reconciler owner holds `INSERT` on reconciliation records and `SELECT, UPDATE` on queue tables.
- **Verdict on Assertion 98:** Fully compliant.

### 6.4 Assertion 99 (`tables.restrict_application_roles`)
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
- **Auditor Evaluation:**
  - Queries `information_schema.role_table_grants` to verify that zero table-level privileges are granted to application roles or `PUBLIC`.
  - Because `verify_schema_drift()` is `SECURITY DEFINER` owned by `agentops_db_owner`, `information_schema.role_table_grants` displays all grants across schema `public`.
  - **Adversarial Observation (`AUDIT8-01`, Low):** `role_table_grants` checks table-level grants only; column-level grants reside in `information_schema.column_privileges` or `role_column_grants`. Because Section 4 line 93 issues a blanket `REVOKE ALL ON ALL TABLES`, no direct table or column grants exist. In a future defense-in-depth expansion, querying `information_schema.role_column_grants` alongside `role_table_grants` would provide double protection against stray column grants.
  - **Verdict on Assertion 99:** Statically sound and compliant with existing table privilege revocation requirements.

### 6.5 Assertion 100 (`queue_admin.least_privilege`)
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
       'Ensure agentops_queue_admin holds only SELECT, UPDATE (updated_at) on system_actors and no unauthorized privileges.'::TEXT AS arem
```
- **Auditor Evaluation:**
  - Verifies zero access to sensitive configurations, audit ledgers, or approval results.
  - Verifies zero `INSERT` or `DELETE` on queue tables.
  - Verifies zero `INSERT`, `DELETE`, or `TRUNCATE` on `system_actors`.
  - Verifies zero `UPDATE` privilege on the 7 sensitive columns: `actor_id`, `tenant_id`, `actor_type`, `status`, `public_key_hex`, `assigned_tools`, `created_at`.
  - **Adversarial Observation (`AUDIT8-02`, Low):** Table-level `UPDATE` on `system_actors` is prevented because PostgreSQL evaluates table-level `UPDATE` as conferring `UPDATE` privilege on all columns; if table-level `UPDATE` were granted, all 7 `has_column_privilege` checks would immediately return `TRUE` and flag `adrift = true`. Thus, the assertion successfully detects and rejects both table-wide UPDATE and unauthorized column grants.
  - **Verdict on Assertion 100:** Statically sound and robust.

---

## 7. End-to-End AST Trace of `claim_approval_for_dispatch`

Audit 8 traced the full execution flow of `claim_approval_for_dispatch` (lines 1817–2206):

```mermaid
flowchart TD
    Start["Caller Invocation (agentops_dispatcher)"] --> Step1["Step 1: Check SESSION_USER == 'agentops_dispatcher'"]
    Step1 -->|Unauthorized| Err1["RAISE EXCEPTION 42501"]
    Step1 -->|Authorized| Step2["Step 2: Input Validation (Instance ID, Lease, Capability)"]
    Step2 --> LoopStart["Loop: Candidate Claim Loop (Attempt 1..10)"]
    LoopStart -->|Attempts > 10| RestoreEmpty["Restore Prior GUC & Return Empty"]
    LoopStart --> Step31["Step 3.1: Candidate Discovery (rls_approval_outbox_queue_discovery)"]
    Step31 -->|NOT FOUND| RestoreEmpty
    Step31 --> PresScalars["Preserve Candidate Scalars (outbox_id, approval_id, tenant_id)"]
    PresScalars --> Step31b["Step 3.1b: Set GUC agentops.authenticated_tenant = v_tenant_id (local)"]
    Step31b --> Step32["Step 3.2: Level 2 Lock (approvals FOR UPDATE NOWAIT)"]
    Step32 --> Step33["Step 3.3: Verify Parent Approval Relational Eligibility"]
    Step33 -->|Not Found / Not Approved| FailOutbox["Mark Outbox FAILED, Restore GUC, Return"]
    Step33 --> Step33b["Step 3.3b: Level 3 Lock (approval_outbox FOR UPDATE NOWAIT)"]
    Step33b -->|NOT FOUND| AppendExcl["Append outbox_id to v_excluded_outbox_ids, Restore GUC, CONTINUE"]
    Step33b --> Step34["Step 3.4: Level 4 Lock (approval_worker_assignments FOR UPDATE NOWAIT)"]
    Step34 -->|NOT FOUND| FailAssign["Mark FAILED, Restore GUC, Return"]
    Step34 --> Step35["Step 3.5: Level 5 Lock (system_actors FOR SHARE NOWAIT)"]
    Step35 -->|NOT FOUND / Inactive| FailWorker["Mark FAILED, Restore GUC, Return"]
    Step35 --> Crypto["Step 6: Cryptographic Verification (tool_arguments_digest, execution_binding_digest)"]
    Crypto --> Mutate["Step 7: State Mutations (Outbox claim, Assignment active, Approval dispatched)"]
    Mutate --> Success["Return Claimed Dispatch Record, Restore Prior GUC, Exit"]
    Step32 -.->|lock_not_available| ExcContention["Subtransaction Abort, Append Scalar to Excluded, Rollback GUC, Next Candidate"]
    Step33b -.->|lock_not_available| ExcContention
    Step34 -.->|lock_not_available| ExcContention
    Step35 -.->|lock_not_available| ExcContention
```

### 7.1 Key Invariant Verification across Trace
1. **Scalar Preservation:** At line 1935, `v_candidate_outbox_id`, `v_candidate_approval_id`, and `v_candidate_tenant_id` are captured immediately following candidate discovery. All subsequent failure marks, array appends, and entity updates reference these preserved scalar variables.
2. **Monotonic Forward Lock Hierarchy:** Entity locks are acquired in strict monotonic order:
   $$L2\ (\text{approvals}) \prec L3\ (\text{outbox}) \prec L4\ (\text{assignments}) \prec L5\ (\text{system\_actors})$$
3. **Subtransaction Contention Isolation:** All locks are acquired with `NOWAIT`. The exception handler specifically traps `lock_not_available` (SQLSTATE `55P03`). When contention occurs, the PL/pgSQL subtransaction aborts cleanly, releasing any acquired locks and resetting transaction-local state without aborting the dispatcher session.
4. **Clean Exit Invariant:** Every exit path (successful claim, relational failure, contention exhaustion, empty queue) restores `agentops.authenticated_tenant` to `v_prior_tenant`.

---

## 8. Effective Privilege and RLS Policy Matrices

### 8.1 Effective Table and Column Privilege Matrix
The following matrix represents the authoritative, statically verified privilege boundaries for all roles in schema `public`:

| Relation Name | Owner Role | `agentops_queue_admin` | `agentops_dispatcher` | `agentops_scheduler` | `agentops_worker` | `agentops_runtime` | `PUBLIC` |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `gateway_security_config` | `agentops_db_owner` | NONE | NONE | NONE | NONE | NONE | NONE |
| `gateway_attestation_audit_records` | `agentops_db_owner` | NONE | NONE | NONE | NONE | NONE | NONE |
| `system_actors` | `agentops_db_owner` | `SELECT`, `UPDATE (updated_at)` | NONE | NONE | NONE | NONE | NONE |
| `approvals` | `agentops_db_owner` | `SELECT`, `UPDATE` | NONE | NONE | NONE | NONE | NONE |
| `approval_outbox` | `agentops_db_owner` | `SELECT`, `UPDATE` | NONE | NONE | NONE | NONE | NONE |
| `approval_worker_assignments` | `agentops_db_owner` | `SELECT`, `UPDATE` | NONE | NONE | NONE | NONE | NONE |
| `approval_results` | `agentops_db_owner` | NONE | NONE | NONE | NONE | NONE | NONE |
| `operator_reconciliation_records` | `agentops_db_owner` | `INSERT` | NONE | NONE | NONE | NONE | NONE |

### 8.2 Effective Row-Level Security Policy Matrix
The following matrix documents the complete set of RLS policies across all relations:

| Relation Name | RLS Status | Policy Name | Command | Role Target | Mode | `USING` Expression | `WITH CHECK` Expression |
|:---|:---:|:---|:---:|:---:|:---:|:---|:---|
| `gateway_security_config` | `FORCE` | `rls_gateway_security_config_tenant_isolation` | `ALL` | `PUBLIC` | `PERMISSIVE` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` |
| `gateway_attestation_audit_records` | `FORCE` | `rls_gateway_attestation_audit_records_tenant_isolation` | `ALL` | `PUBLIC` | `PERMISSIVE` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` |
| `system_actors` | `FORCE` | `rls_system_actors_tenant_isolation` | `ALL` | `PUBLIC` | `PERMISSIVE` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` |
| `approvals` | `FORCE` | `rls_approvals_tenant_isolation` | `ALL` | `PUBLIC` | `PERMISSIVE` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` |
| `approval_outbox` | `FORCE` | `rls_approval_outbox_queue_discovery` | `SELECT` | `agentops_queue_admin` | `PERMISSIVE` | `status = 'pending_claim'` | *None* |
| `approval_outbox` | `FORCE` | `rls_approval_outbox_tenant_isolation` | `ALL` | `PUBLIC` | `PERMISSIVE` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` |
| `approval_worker_assignments` | `FORCE` | `rls_approval_worker_assignments_tenant_isolation` | `ALL` | `PUBLIC` | `PERMISSIVE` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` |
| `approval_results` | `FORCE` | `rls_approval_results_tenant_isolation` | `ALL` | `PUBLIC` | `PERMISSIVE` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` |
| `operator_reconciliation_records` | `FORCE` | `rls_operator_reconciliation_records_tenant_isolation` | `ALL` | `PUBLIC` | `PERMISSIVE` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` |

---

## 9. Cross-Document Consistency & Hash Verification

Audit 8 independently computed binary file sizes and SHA-256 cryptographic digests across all canonical specifications:

| Canonical Specification File | Role / Purpose | Exact Size (Bytes) | Authoritative SHA-256 Checksum | Parity Status |
|:---|:---|:---:|:---:|:---:|
| `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | Primary Authoritative Contract | 191,973 B | `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1` | **CANONICAL** |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | Distribution Release Mirror | 191,973 B | `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1` | **100.0% EXACT MATCH** |
| `docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md` | Master System Architecture | 277,102 B | `32b56cc3ffeb6acd890000d5b3a9fd23bc18b1bc78934cc0ea408faa1120f34a` | **SYNCHRONIZED** |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | Drift Verifier Specification | 110,889 B | `551a405042144124230f7090fe259060c877a4ceed27c04e4436d49f013e31a9` | **SYNCHRONIZED** |
| `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | Privilege & RLS Documentation | 14,038 B | `895c3922b7b47aee0612e1b53b1a97fdc9e12cb434c0dbee5be55cdf063abfca` | **SYNCHRONIZED** |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | Claim Specification | 38,678 B | `18f529fa4db8ff2f06a2337c027b667c5c1db1921662f8116f507e0f9d94ba94` | **UNMODIFIED INVARIANT** |
| `docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | Lock Order Matrix | 15,977 B | `871bf0872fe43aef34caeec507dd7bf50a5438d8cb7f1ed38270e3e4b36cf0ed` | **UNMODIFIED INVARIANT** |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | Concurrency Epistemology | 37,502 B | `5ca43b3c386d620a49457919fde2ac28e7c32b9150393eef2bd2137d9580f4fc` | **UNMODIFIED INVARIANT** |

---

## 10. Separation of Epistemological Claims

Audit 8 mandates a rigorous epistemological boundary separating what is statically proven from what remains unproven or dependent on live runtime execution:

### 10.1 Statically Proven Properties
1. **Catalog Privilege Sufficiency:** `agentops_queue_admin` holds table `SELECT` and column `UPDATE (updated_at)` on `public.system_actors`. This satisfies PostgreSQL's query planning privilege checks for `SELECT * ... FOR SHARE NOWAIT`.
2. **Write Capability Containment:** No routine owned by `agentops_queue_admin` contains any `UPDATE public.system_actors` statement. No dynamic SQL exists. The role has `NOLOGIN`. Direct table privileges for application roles are revoked.
3. **RLS Row Visibility:** For candidate worker rows where $\text{tenant\_id} = v\_tenant\_id$, both `SELECT` and `UPDATE` policy checks evaluate to `TRUE`. For foreign-tenant rows, both checks evaluate to `FALSE`.
4. **Scalar Preservation:** Candidate identity is preserved in dedicated scalar variables, preventing zero-row lookups from clearing candidate keys.
5. **Array NULL-Safety:** `v_excluded_outbox_ids` is initialized to `'{}'`, and only non-null IDs are appended, ensuring the exclusion predicate cannot evaluate to three-valued logic `UNKNOWN`.
6. **Single-Transaction Monotonic Locking:** Entity locks follow monotonic order $L2 \prec L3 \prec L4 \prec L5$.

### 10.2 Unproven Claims & Operational Assumptions
1. **Global Deadlock Freedom:** While forward monotonic locking prevents single-tuple AB-BA deadlocks between cooperating procedures, static analysis **cannot prove global deadlock freedom** under concurrent multi-tuple updates or implicit `FOR KEY SHARE` locks acquired by foreign-key enforcement triggers. Deadlock freedom remains formally **`UNPROVEN`**.
2. **Queue Starvation Freedom:** In high-contention environments where peer dispatchers claim more than 10 consecutive candidates, a dispatcher loop exhausts its budget and returns empty. Starvation freedom remains **`UNPROVEN`**.
3. **Cross-Tenant Fairness:** Candidate discovery prioritizes capability class and age promotion (120s), but does not implement weighted fair queuing or deficit round-robin across tenants. Tenant fairness remains **`UNPROVEN`**.

### 10.3 Runtime-Only Verification Requirements
1. **Engine Concurrency Under High Load:** Multi-session row lock contention under 100+ concurrent workers.
2. **Foreign-Key Interleaving:** Runtime verification that `FOR SHARE` locks on `system_actors` do not block concurrent foreign-key validation on `approvals` or `approval_worker_assignments`.
3. **Redis/Valkey L0 Distributed Locks:** Coordination between PostgreSQL transactions and Redis distributed locks.

---

## 11. Findings Register & Master Governance Recommendation

### 11.1 Findings Register

| Finding ID | Severity | Category | Description | Status / Impact |
|:---:|:---:|:---|:---|:---:|
| `AUDIT8-01` | **Low** (Informational) | Verifier Coverage | Assertion 99 inspects `information_schema.role_table_grants` for application roles, but does not inspect `role_column_grants`. Because all table privileges are revoked, this has zero practical impact, but column-level checks offer defense-in-depth. | **Closed / Acceptable** (Informational observation; no drift detected) |
| `AUDIT8-02` | **Low** (Informational) | Verifier Coverage | Assertion 100 relies on testing all 7 sensitive columns to detect unauthorized UPDATE rights. This accurately catches table-wide UPDATE and unauthorized column grants, but requires maintenance if new columns are added to `system_actors`. | **Closed / Acceptable** (Informational observation; 100% effective for current schema) |

Zero Critical, High, or Medium severity defects were identified.

### 11.2 Master Governance Recommendation for Track 1
$$\mathbf{TRACK\ 1\ STATUS:\ HOLD\ —\ SPECIFICATION\ APPROVED;\ READY\ FOR\ HARNESS\ COMMISSIONING}$$

Independent Adversarial Audit 8 determines that **V3.4.10 Revision 1.10** is technically and architecturally sound at the static specification level. All historical audit findings (`AUDIT3` through `AUDIT7`) are closed with rigorous static evidence.

However, pursuant to mandatory governance rules:
1. **Track 1 remains on `HOLD`** until the project authority issues explicit commission for PostgreSQL Test Harness execution.
2. **Tracks 2 and 3 remain strictly `BLOCKED`**.
3. **No live database, container, or network execution is authorized** at this stage.

We recommend that the user review this audit report and, if satisfied, authorize the next phase: commissioning a dedicated, containerized PostgreSQL 16 test harness to execute runtime concurrency, lock contention, and foreign-key stress tests.


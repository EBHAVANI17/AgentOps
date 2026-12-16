# update_rem7_parts.py
import os, sys

def get_p1():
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

def get_p2():
    return r'''## 6. AUDIT7-02 — Architecture Verifier Synchronization

### 6.1 Issue Identification
In Independent Adversarial Audit 7, finding `AUDIT7-02` identified that Section 14 of `PHASE_2_5_V3_4_10_ARCHITECTURE.md` contained an obsolete 90-assertion version of `verify_schema_drift()`. It omitted Category 12 singleton assertions 60–65 (`ROUTINE_SINGLETON` checks introduced in Remediation 5 to detect rogue routine overloads in `public`), retaining the obsolete pre-Remediation 5 assertion numbering where `ROUTINE_SECURITY` began at assertion 61 instead of assertion 66.

### 6.2 Remediation Execution
1. **Grant Synchronization (Section 4):**
   In `PHASE_2_5_V3_4_10_ARCHITECTURE.md` Section 4 lines 140–144, the updated grant was added:
   ```sql
   -- Narrow table grants for agentops_queue_admin (AUDIT-REV13-02, AUDIT7-01: queue and worker verification operations)
   GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
   GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
   GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;
   GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;
   ```
2. **Complete Verifier Replacement (Section 14):**
   The obsolete 90-assertion `verify_schema_drift()` implementation in Section 14 was replaced with the canonical **100-assertion** routine body, perfectly synchronized with Section 14 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and Section 4 of `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md`.
3. **Assertion Parity:**
   Static verification confirms that all 100 assertions match between Architecture Section 14 and the canonical contract in numbering, types, target identifiers, and SQL expressions.

---

## 7. AUDIT7-03 — Privilege/RLS Matrix Metadata Synchronization

### 7.1 Issue Identification
In Independent Audit 7, finding `AUDIT7-03` identified that line 10 and Section 6 of `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` still documented "90 Assertions", omitting the expansions introduced in Revision 1.10.

### 7.2 Remediation Execution
1. **Header Metadata:**
   Line 10 was updated to:
   `**Scope:** ... and Deep Catalog Verifier Enforcement (100 Assertions)`
2. **Section 2 Table Matrix:**
   The table in Section 2 was updated to document the precise permissions granted to `agentops_queue_admin`, including `UPDATE (updated_at)` on `public.system_actors`:
   ```markdown
   | Table Name | Scope Classification | Owner Role | Application Roles Direct Access | Queue Admin (`agentops_queue_admin`) Direct Access |
   |:---|:---:|:---:|:---:|:---:|
   | `public.system_actors` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE (updated_at)` (AUDIT7-01, REM7) |
   ```
3. **Section 6 Verifier Documentation:**
   - Header updated to `## 6. Deep System Catalog Verification (100 Assertions)`.
   - Categories updated to include Categories 13–18 (Routine Governance, Assertions 60–95).
   - Categories 19–20 added to document routine owner table privilege assertions (96–98) and least-privilege boundary assertions (99–100).
4. **Stale Metadata Elimination:**
   An automated scan confirmed that zero occurrences of "90 Assertions" or "95 Assertions" remain in `PRIVILEGE_AND_RLS_MATRIX.md`.

---

## 8. Cross-Document Consistency Results

A comprehensive cross-document consistency audit was conducted across all specifications in `docs/`:

| Canonical Document | Verification Area | Target State | Parity & Consistency Status |
|:---|:---|:---:|:---:|
| `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | Primary SQL Contract | 100 Assertions; `system_actors` SELECT & UPDATE (updated_at) granted | **CANONICAL BASELINE** |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | Distribution Mirror | Exact 191,973 bytes; SHA-256 matching | **100.0% EXACT MIRROR** |
| `PHASE_2_5_V3_4_10_ARCHITECTURE.md` | Architecture Specification | Section 4 grant added; Section 14 verifier updated to 100 assertions | **FULLY SYNCHRONIZED** |
| `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | Verifier Contract | Section 2 table (20 categories, 100 assertions); Section 3 (rows 1–100); Section 4 (SQL body) | **FULLY SYNCHRONIZED** |
| `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | Privilege & RLS Matrix | Header (100 assertions); Section 2 table updated; Section 6 updated | **FULLY SYNCHRONIZED** |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | Claim Routine Specification | Byte-identical SQL routine; Step 3.5 worker verification documented | **FULLY SYNCHRONIZED** |
| `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | Lock Order Matrix | Hierarchy $L0 \prec L1 \prec L2 \prec L3 \prec L4 \prec L5 \prec L6$; UNPROVEN deadlock freedom | **FULLY SYNCHRONIZED** |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | Concurrency Analysis | Scalar preservation, array NULL-safety, UNPROVEN global deadlock freedom | **FULLY SYNCHRONIZED** |

---

## 9. Regression Review of Prior Audit Findings

Targeted Remediation 7 re-evaluated all findings from Audits 3 through 6 to ensure zero regressions:

1. **`AUDIT6-01` (Scalar Identity Preservation & Array NULL-Safety):**
   - Candidate identity is preserved in dedicated scalars `v_candidate_outbox_id UUID`, `v_candidate_approval_id UUID`, `v_candidate_tenant_id TEXT` post-discovery.
   - All references to candidate identity across all failure, retry, and mutation branches consume preserved scalars.
   - Array append operations remain strictly guarded by `IF v_candidate_outbox_id IS NOT NULL THEN`.
   - The candidate exclusion predicate `AND (v_excluded_outbox_ids = '{}' OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids)))` evaluates strictly to `TRUE` or `FALSE`; evaluation of `UNKNOWN` remains mathematically impossible.
2. **`AUDIT6-02` (Service-Selected Tenant Context Model):**
   - The separation between Authenticated Tenant Context (caller procedures) and Service-Selected Tenant Context (queue daemon procedures) remains strictly documented.
   - Caller identity authentication (`SESSION_USER = 'agentops_dispatcher'`) and non-login queue administrator role isolation (`agentops_queue_admin`) are fully maintained.
3. **`AUDIT6-03` (Lock Hierarchy Monotonicity & Deadlock Epistemology):**
   - Forward monotonic locking ($L2 \prec L3 \prec L4 \prec L5 \prec L6$) is strictly enforced.
   - Global deadlock freedom, queue starvation, and cross-tenant fairness remain explicitly and formally classified as **`UNPROVEN`** under static analysis.
4. **`AUDIT6-04` (Routine Namespace & Category 12 Singleton Assertions):**
   - Canonical `public` schema qualification is mandated for all routine calls.
   - Category 12 singleton assertions (60–65) remain fully active and enforced in `verify_schema_drift()`.

---

## 10. Static Verification Results & Limitations

The automated static verification suite (`scratch/verify_remediation7.py`) was executed to independently validate the integrity of the updated specifications:

| Check # | Verification Dimension | Target Criteria | Actual Outcome | Status |
|:---:|:---|:---|:---|:---:|
| **1** | Canonical Contract vs Mirror Parity | Exact binary byte count & SHA-256 hash | 191,973 bytes $\equiv$ 191,973 bytes; SHA-256 identical | **PASS** |
| **2** | `system_actors` Table & Column Grants (AUDIT7-01) | `GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;` present in all 4 docs | Present in SQL contract, mirror, Architecture, and Privilege Matrix | **PASS** |
| **3** | Canonical Contract Assertion Suite | Exactly 100 sequential assertions (1..100) in Section 14 | 100 assertions extracted; sequential range 1 to 100 | **PASS** |
| **4** | Architecture Assertion Suite (AUDIT7-02) | Exactly 100 sequential assertions (1..100) in Section 14 | 100 assertions extracted; sequential range 1 to 100 | **PASS** |
| **5** | Schema Verifier Contract Parity | Exactly 100 assertions in Section 3 table and Section 4 SQL function | 100 assertions in Section 3; 100 assertions in Section 4 | **PASS** |
| **6** | Privilege Matrix Metadata (AUDIT7-03) | "100 Assertions" in header & Section 6; zero stale "90 Assertions" | Header updated; Section 6 updated; 0 stale counts | **PASS** |
| **7** | Assertions 96–100 Forensic Content | Dynamic `has_table_privilege()` and column privilege checks | All 5 assertions verified with exact table & column predicates | **PASS** |

**Static Verification Result:** **7 / 7 Checks Passed (100% Success).**

### 10.1 Static Analysis Limitations
While static analysis proves the mathematical consistency of array predicates, scalar variable lifecycles, and catalog grant assertions, it **cannot prove**:
1. Runtime engine concurrency dynamics under multi-worker row lock contention.
2. Implicit `FOR KEY SHARE` lock interaction during concurrent foreign-key validation across multi-tuple batches.
3. Queue throughput and latency under high-concurrency 10-attempt exhaustion.
These properties require authorized runtime testing against a live PostgreSQL instance.
'''

def get_p3():
    return r'''## 11. Files Modified, Exact Line Ranges, Sizes, and SHA-256 Hashes

The following 5 canonical specification documents were modified in Targeted Remediation 7 (including the follow-up privilege corrections):

| File Path | Description of Modification | Prior Size | New Size | New SHA-256 Checksum |
|:---|:---|:---:|:---:|:---:|
| `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | Added `GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;` in Section 4; added Assertions 96–100 in Section 14 with column-level checks. | 181,942 B | 191,973 B | `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1` |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | Byte-for-byte exact mirror of primary SQL contract. | 181,942 B | 191,973 B | `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1` |
| `docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md` | Added `system_actors` SELECT and UPDATE (updated_at) grant in Section 4; replaced obsolete 90-assertion verifier in Section 14 with canonical 100-assertion verifier. | 261,822 B | 277,102 B | `32b56cc3ffeb6acd890000d5b3a9fd23bc18b1bc78934cc0ea408faa1120f34a` |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | Synchronized headers (100 assertions), Section 2 category table (20 categories), Section 3 detailed table (rows 96–100), and Section 4 SQL function body. | 100,122 B | 110,889 B | `551a405042144124230f7090fe259060c877a4ceed27c04e4436d49f013e31a9` |
| `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | Updated header to 100 assertions; updated Section 2 table grants to `SELECT, UPDATE (updated_at)`; updated Section 6 category breakdown. | 12,501 B | 14,038 B | `895c3922b7b47aee0612e1b53b1a97fdc9e12cb434c0dbee5be55cdf063abfca` |

### 11.1 Unmodified Baseline Invariant Documents
The following companion documents were inspected, confirmed consistent, and preserved untouched:
- `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` (38,678 bytes, SHA-256: `18f529fa4db8ff2f06a2337c027b667c5c1db1921662f8116f507e0f9d94ba94`)
- `docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` (15,977 bytes, SHA-256: `871bf0872fe43aef34caeec507dd7bf50a5438d8cb7f1ed38270e3e4b36cf0ed`)
- `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` (37,502 bytes, SHA-256: `5ca43b3c386d620a49457919fde2ac28e7c32b9150393eef2bd2137d9580f4fc`)
- All prior audit reports (Audits 3–7) and remediation reports (Remediations 2–6) are preserved as immutable historical records.

---

## 12. SQL Contract Mirror Parity Verification

A strict cryptographic comparison was conducted between the authoritative SQL contract and its distribution mirror:

- **Canonical Source:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`
- **Distribution Mirror:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`
- **Source Byte Count:** `191,973 bytes`
- **Mirror Byte Count:** `191,973 bytes`
- **Source SHA-256:** `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1`
- **Mirror SHA-256:** `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1`
- **Cryptographic Determination:** **100.0% Exact Byte-for-Byte Parity Confirmed.**

---

## 13. Residual Risks & Operational Assumptions

The following operational properties are formally acknowledged as residual assumptions that cannot be resolved through static specification review:

1. **Multi-Tuple Concurrency & Lock Interleaving:**
   While single-tuple forward monotonicity ($L2 \prec L3 \prec L4 \prec L5 \prec L6$) is statically proven, concurrent transactions modifying multiple tuples or interleaved by foreign key constraint verification (`FOR KEY SHARE`) can introduce complex wait-for schedules that require runtime stress validation.
2. **Queue Starvation & Contention Limits:**
   If more than 10 candidates are concurrently claimed by peer dispatchers, a worker exhausts its 10-attempt loop budget. Real-world queue drain rates depend on dispatcher jittered backoff policies.
3. **Cross-Tenant Queue Fairness:**
   Queue candidate selection prioritizes by capability band, age promotion (120s), and creation timestamp, but does not implement dynamic deficit round-robin fairness across tenants.
4. **External Coordination:**
   Level 0 locks in Redis/Valkey operate outside PostgreSQL transactions and require end-to-end integration testing.

---

## 14. Final Governance Recommendation for Independent Audit 8

### 14.1 Status Determination
$$\mathbf{TRACK\ 1\ STATUS:\ HOLD\ —\ READY\ FOR\ INDEPENDENT\ AUDIT\ 8}$$

Targeted Remediation 7 has successfully resolved all three findings from Independent Adversarial Audit 7 and the locking privilege requirements:
1. `AUDIT7-01` resolved by granting minimum necessary table-level `SELECT` and column-level `UPDATE (updated_at)` on `public.system_actors` to `agentops_queue_admin`, with mathematically proven row visibility under RLS.
2. Verifier false-pass limitation resolved by introducing Assertions 96–100, dynamically asserting routine owner base-table and column-level privileges, as well as strict application role privilege restrictions.
3. `AUDIT7-02` resolved by synchronizing Architecture Section 14 to the canonical 100-assertion verifier.
4. `AUDIT7-03` resolved by eliminating all stale assertion counts across `PRIVILEGE_AND_RLS_MATRIX.md`.

### 14.2 Authorization Protocol for Independent Audit 8
We recommend commissioning **Independent Adversarial Audit 8 (`AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-08`)** to independently examine:
- Effective `public.system_actors` SELECT and UPDATE (updated_at) access for `agentops_queue_admin` under PostgreSQL locking rules.
- RLS row visibility under Service-Selected Tenant Context for row locking queries.
- The 100-assertion verifier catalog logic and privilege coverage.
- Absolute integrity of the frozen baseline (`V3.4.10 — FROZEN`, Alembic `881bcb83d7fa`).

Track 1 must remain on **`HOLD`** until Independent Audit 8 delivers its verdict. Downstream Tracks 2 and 3 remain strictly **`BLOCKED`**.
'''

def main():
    p1_path = os.path.abspath("agentops-platform/scratch/rem7_part1.py")
    p2_path = os.path.abspath("agentops-platform/scratch/rem7_part2.py")
    p3_path = os.path.abspath("agentops-platform/scratch/rem7_part3.py")

    with open(p1_path, "w", encoding="utf-8") as f:
        f.write("# rem7_part1.py\n# Sections 1 - 5 of Remediation 7 Report\n\ndef get_rem7_part1():\n    return r'''" + get_p1() + "'''\n")

    with open(p2_path, "w", encoding="utf-8") as f:
        f.write("# rem7_part2.py\n# Sections 6 - 10 of Remediation 7 Report\n\ndef get_rem7_part2():\n    return r'''" + get_p2() + "'''\n")

    with open(p3_path, "w", encoding="utf-8") as f:
        f.write("# rem7_part3.py\n# Sections 11 - 14 of Remediation 7 Report\n\ndef get_rem7_part3():\n    return r'''" + get_p3() + "'''\n")

    print("Successfully updated rem7_part1.py, rem7_part2.py, and rem7_part3.py!")

if __name__ == "__main__":
    main()

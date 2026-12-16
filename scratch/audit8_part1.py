# audit8_part1.py
# Sections 1 - 5 of Independent Adversarial Audit 8

def get_audit8_part1():
    return r"""# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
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
"""

def main():
    print("audit8_part1.py ready")

if __name__ == "__main__":
    main()

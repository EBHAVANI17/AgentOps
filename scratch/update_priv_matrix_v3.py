import os
import shutil

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
doc_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md')
art_path = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'

content = """# AgentOps Phase 2.5 — Track 1 Privilege Model & RLS Matrix (V3.4.10)
## Role Normalization, Table Privilege Isolation, Row-Level Security Policies, Separated Outbox Policies, and Genuine Tenant Isolation

**Document Version:** 1.10 (Targeted Remediation 3 Candidate — Post-Independent Audit 3)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Least-Privilege Database Role Configuration, RLS Defense-in-Depth, Separated Queue-Read vs. Tenant-Isolation Policies, Full GUC Restoration Lifecycle, and Deep Catalog Verifier Enforcement (90 Assertions)  
**Execution Boundary:** Static Specification Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)  

---

## 1. Role Inventory & Attribute Normalization

All 5 application database roles plus the dedicated queue administration role are explicitly normalized with restricted attributes, precluding administrative or bypass privileges:

```sql
ALTER ROLE agentops_db_owner   NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_runtime    LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_dispatcher LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_scheduler  LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_worker     LOGIN   NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
ALTER ROLE agentops_queue_admin NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
```

---

## 2. Table Classification & Direct SQL Privilege Matrix

All direct table DML (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`) is revoked from all application login roles:

| Table Name | Scope Classification | Owner Role | Application Roles Direct Access |
|:---|:---:|:---:|:---:|
| `public.gateway_security_config` | System-Scoped | `agentops_db_owner` | NONE (Revoked) |
| `public.gateway_attestation_audit_records` | Tenant-Scoped Audit | `agentops_db_owner` | NONE (Revoked) |
| `public.system_actors` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.approvals` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.approval_outbox` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.approval_worker_assignments` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.approval_results` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.operator_reconciliation_records` | Tenant-Scoped Audit | `agentops_db_owner` | NONE (Revoked) |

---

## 3. Stored Procedure Least-Privilege Grants & Explicit Public Revocations

In accordance with findings `AUDIT3-03` and `AUDIT3-06`, every managed routine declaration includes an explicit `REVOKE ALL ON FUNCTION public.<routine>(...) FROM PUBLIC;` immediately after creation, and execution privileges are granted strictly to authorized roles:

| Stored Procedure | Execution Role Granted | Denied Application Roles | Owner Role | Security Model |
|:---|:---|:---|:---:|:---:|
| `create_approval` | `agentops_runtime` | `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`, `PUBLIC` | `agentops_db_owner` | `SECURITY DEFINER` |
| `assign_worker_to_approval` | `agentops_scheduler` | `agentops_runtime`, `agentops_dispatcher`, `agentops_worker`, `PUBLIC` | `agentops_db_owner` | `SECURITY DEFINER` |
| `ingest_approval_result` | `agentops_runtime` | `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`, `PUBLIC` | `agentops_db_owner` | `SECURITY DEFINER` |
| `resolve_ambiguous_class_c_approval` | `agentops_runtime` | `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`, `PUBLIC` | `agentops_db_owner` | `SECURITY DEFINER` |
| `reconcile_expired_class_c_outbox` | `agentops_scheduler` | `agentops_runtime`, `agentops_dispatcher`, `agentops_worker`, `PUBLIC` | `agentops_queue_admin` | `SECURITY DEFINER` |
| `claim_approval_for_dispatch` | `agentops_dispatcher` | `agentops_runtime`, `agentops_scheduler`, `agentops_worker`, `PUBLIC` | `agentops_queue_admin` | `SECURITY DEFINER` |

---

## 4. Genuine Tenant Isolation via Engine-Level RLS (Option 2: AS PERMISSIVE)

### 4.1 Authenticated Tenant Context Binding
1. **Cryptographic Gateway Authentication:** Every procedure cryptographically verifies the Gateway HMAC token against `p_caller_tenant_id` before establishing tenant context.
2. **Transaction-Local Setting & Full Lifecycle Restoration (AUDIT3-02):**
   - At routine entry, the caller's prior tenant context is captured: `v_prior_tenant TEXT := current_setting('agentops.authenticated_tenant', true);`.
   - The procedure binds tenant context locally: `PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);`.
   - On **every** exit path (early returns, validation errors, contention subtransaction aborts, clean completion, and unhandled exceptions), the routine restores `v_prior_tenant`:
     ```sql
     IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
         PERFORM set_config('agentops.authenticated_tenant', '', true);
     ELSE
         PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
     END IF;
     ```
   - This eliminates residual tenant leakage in connection-pooling environments (e.g., PgBouncer transaction mode).

3. **FORCE ROW LEVEL SECURITY across All 8 Tables:**
   - All 8 tables enforce `ALTER TABLE ... FORCE ROW LEVEL SECURITY;`.
   - Even table owners executing `SECURITY DEFINER` procedures are strictly subject to RLS predicates.

4. **Policy Inventory Across Tables:**
   - On 7 tables (`approvals`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`, `gateway_security_config`, `gateway_attestation_audit_records`, `system_actors`), exactly **1 `AS PERMISSIVE` policy** is defined:
     ```sql
     CREATE POLICY rls_<table_name>_tenant_isolation ON public.<table_name>
     AS PERMISSIVE FOR ALL TO PUBLIC
     USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))
     WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''));
     ```
   - On `approval_outbox`, exactly **2 `AS PERMISSIVE` policies** are defined to separate queue discovery from write isolation (`AUDIT3-01`):
     1. **Discovery Read Policy:**
        ```sql
        CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox
        AS PERMISSIVE FOR SELECT TO agentops_queue_admin
        USING (true);
        ```
     2. **Universal Tenant Isolation Policy:**
        ```sql
        CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
        AS PERMISSIVE FOR ALL TO PUBLIC
        USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))
        WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''));
        ```

---

## 5. Least-Privilege Threat Model for Queue Administration (`AUDIT3-01`)

### 5.1 The Risk of Single-Policy Exemption
Under a single policy with `USING (CURRENT_USER = 'agentops_queue_admin' OR tenant_id = ...) WITH CHECK (tenant_id = ...)`, `agentops_queue_admin` had unrestricted read visibility across all rows in `approval_outbox`. While `WITH CHECK` restricted modifications to rows that satisfied the tenant check after modification, PostgreSQL evaluates the `USING` clause to determine which rows are eligible candidates for `UPDATE` or `DELETE`. This meant that `agentops_queue_admin` could potentially target any tenant's outbox row for update or deletion if not strictly gated.

### 5.2 Architectural Remediation via Policy Separation
By separating candidate discovery into `rls_approval_outbox_queue_read` (`FOR SELECT TO agentops_queue_admin USING (true)`) and restricting `rls_approval_outbox_tenant_isolation` (`FOR ALL TO PUBLIC`):
1. **SELECT (Candidate Discovery):** `agentops_queue_admin` matches `rls_approval_outbox_queue_read` and can scan pending outbox items across all tenants without holding `BYPASSRLS`.
2. **UPDATE / DELETE / INSERT (State Transitions):** `rls_approval_outbox_queue_read` does **NOT** apply to `UPDATE`, `DELETE`, or `INSERT` because it is strictly scoped `FOR SELECT`. Consequently, any write operation issued by `agentops_queue_admin` falls under `rls_approval_outbox_tenant_isolation`.
3. **Strict Tenant Binding for Writes:** Under `rls_approval_outbox_tenant_isolation`, the `USING` clause for `UPDATE` or `DELETE` requires `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')`. Because `claim_approval_for_dispatch` binds the candidate's tenant context before executing updates, `agentops_queue_admin` can modify only the specific row belonging to the authenticated tenant.
4. **Zero Cross-Tenant Write Capability:** If `agentops_queue_admin` attempts to update or delete another tenant's row, the row is invisible to the `UPDATE` statement under `USING`, resulting in 0 rows updated (or an exception).

---

## 6. Deep System Catalog Verification (90 Assertions)

In accordance with `AUDIT3-04` and `AUDIT3-07`, `verify_schema_drift()` enforces the privilege and policy model with 90 deterministic assertions:
- **Category 8 (`RLS_POLICY`, Assertions 36–44):** Verifies exact policy attributes: `polpermissive = true`, exact `polroles`, `polcmd = 'r'` on `rls_approval_outbox_queue_read`, `polcmd = '*'` on tenant isolation policies, and canonical `polqual` and `polwithcheck` expressions.
- **Category 9 (`RLS_POLICY_COUNT`, Assertions 45–52):** Verifies exact policy counts per table directly in `pg_policy`:
  - `approval_outbox`: Exactly 2 policies (`rls_approval_outbox_queue_read` and `rls_approval_outbox_tenant_isolation`).
  - Remaining 7 tables: Exactly 1 policy each.
  - Any extra or rogue policy immediately causes `drift_detected = TRUE`.
- **Categories 13–16 (Routine Governance, Assertions 67–90):**
  - Category 13: Verifies exact ownership (`agentops_db_owner` for 4 routines, `agentops_queue_admin` for 2 routines).
  - Category 14: Verifies authorized execution grants (`agentops_runtime`, `agentops_scheduler`, `agentops_dispatcher`).
  - Category 15: Verifies complete `PUBLIC` execution privilege revocation across all 6 routines.
  - Category 16: Verifies unauthorized role isolation (blocking `agentops_worker` from executing any routine).

---

## 7. Verification Boundary

- **Static Specification Only:** All privileges, policies, and catalog verification queries are fully specified in static SQL contracts. No live database execution has been performed.
- **Track 1 Gate:** Remains strictly at **`HOLD — AWAITING INDEPENDENT AUDIT`**. Downstream Tracks 2 and 3 remain **`BLOCKED`**.
"""

with open(doc_path, 'w', encoding='utf-8') as f:
    f.write(content)

shutil.copyfile(doc_path, art_path)
print(f'Successfully updated {doc_path} and copied to {art_path}')
"""

with open('c:/Users/Bhavani/Agent Op/agentops-platform/scratch/update_priv_matrix_v3.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Wrote update_priv_matrix_v3.py')
"""

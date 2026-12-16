# AgentOps Phase 2.5 — Track 1 Privilege Model & RLS Matrix (V3.4.10)
## Role Normalization, Table Privilege Isolation, Row-Level Security Policies, Separated Outbox Policies, and Genuine Tenant Isolation

**Document Version:** 1.10 (Targeted Remediation 6 Candidate — Post-Independent Audit 6)
**Date:** November 20, 2026
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT 7`)
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Least-Privilege Database Role Configuration, RLS Defense-in-Depth, Separated Queue-Read vs. Tenant-Isolation Policies, Full GUC Restoration Lifecycle, and Deep Catalog Verifier Enforcement (100 Assertions)  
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

| Table Name | Scope Classification | Owner Role | Application Roles Direct Access | Queue Admin (`agentops_queue_admin`) Direct Access |
|:---|:---:|:---:|:---:|:---:|
| `public.gateway_security_config` | System-Scoped | `agentops_db_owner` | NONE (Revoked) | NONE (Revoked) |
| `public.gateway_attestation_audit_records` | Tenant-Scoped Audit | `agentops_db_owner` | NONE (Revoked) | NONE (Revoked) |
| `public.system_actors` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE (updated_at)` (AUDIT7-01, REM7) |
| `public.approvals` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE` |
| `public.approval_outbox` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE` |
| `public.approval_worker_assignments` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE` |
| `public.approval_results` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | NONE (Revoked) |
| `public.operator_reconciliation_records` | Tenant-Scoped Audit | `agentops_db_owner` | NONE (Revoked) | `INSERT` |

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

### 4.1 Tenant Context Trust Models: Authenticated Identity vs. Service-Selected Context (AUDIT6-02, REM6)
Phase 2.5 strictly differentiates between two operational tenant context models:

1. **Authenticated Tenant Context (Caller-Initiated Procedures):**
   - Applies to `create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, and `resolve_ambiguous_class_c_approval`.
   - Every procedure cryptographically verifies caller authority (Gateway HMAC token or system actor credentials) against `p_caller_tenant_id` before establishing tenant context.
   - Binds tenant context transaction-locally: `PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);`.

2. **Service-Selected Tenant Context (Queue Daemon Procedures - AUDIT6-02):**
   - Applies to `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`.
   - The queue daemon is intentionally authorized to discover work across all tenants via `rls_approval_outbox_queue_read`.
   - The tenant ID is derived from the selected queue candidate tuple, NOT authenticated from caller credentials.
   - The GUC carries this **Service-Selected Tenant Context** solely to satisfy subsequent tenant-scoped RLS policies during locking and state transitions.
   - **Privilege Perimeter Authorization:** This cross-tenant authority is strictly bounded:
     - Caller identity is verified at function entry (`IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN RAISE EXCEPTION ...`).
     - Routine executes as `agentops_queue_admin` (`SECURITY DEFINER`), which is `NOLOGIN` and ungranted to application roles.
     - Application roles possess zero direct table privileges (`REVOKE ALL ON TABLE ... FROM PUBLIC`), so setting the GUC confers zero direct access.
     - State transitions are strictly constrained to the candidate tuple (`outbox_id = v_candidate_outbox_id AND tenant_id = v_tenant_id`).
   - Prior GUC context (`v_prior_tenant`) is captured at entry and restored on **every** exit path (normal return, early exit, contention abort, or unhandled exception).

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

## 6. Deep System Catalog Verification (100 Assertions)

In accordance with `AUDIT3-04` and `AUDIT3-07`, `verify_schema_drift()` enforces the privilege and policy model with 100 deterministic assertions:
- **Category 8 (`RLS_POLICY`, Assertions 36–44):** Verifies exact policy attributes: `polpermissive = true`, exact `polroles`, `polcmd = 'r'` on `rls_approval_outbox_queue_read`, `polcmd = '*'` on tenant isolation policies, and canonical `polqual` and `polwithcheck` expressions.
- **Category 9 (`RLS_POLICY_COUNT`, Assertions 45–52, AUDIT4-06):** Verifies exact total policy counts per table directly in `pg_policy` without filtering on `polpermissive = true`. This eliminates the restrictive policy blind spot:
  - `approval_outbox`: Exactly 2 policies (`rls_approval_outbox_queue_read` and `rls_approval_outbox_tenant_isolation`).
  - Remaining 7 tables: Exactly 1 policy each.
  - Any extra, missing, or rogue policy (permissive or restrictive) immediately causes `drift_detected = TRUE`.
- **Categories 13–18 (Routine Governance, Assertions 60–95):**
  - Category 13 (`ROUTINE_SINGLETON`, Assertions 60–65): Verifies exact routine uniqueness in `public`, detecting rogue overloads.
  - Category 14 (`ROUTINE_SECURITY`, Assertions 66–71): Verifies `SECURITY DEFINER` and fixed `search_path`.
  - Category 15 (`ROUTINE_OWNER`, Assertions 72–77): Verifies exact ownership (`agentops_db_owner` for 4 routines, `agentops_queue_admin` for 2 routines).
  - Category 16 (`ROUTINE_GRANT_EXECUTE`, Assertions 78–83): Verifies authorized execution grants (`agentops_runtime`, `agentops_scheduler`, `agentops_dispatcher`).
  - Category 17 (`ROUTINE_REVOKE_PUBLIC`, Assertions 84–89): Verifies complete `PUBLIC` execution privilege revocation across all 6 routines using PostgreSQL kernel ACL analysis (`p.proacl IS NULL OR EXISTS (SELECT 1 FROM pg_catalog.aclexplode(p.proacl) WHERE grantee = 0 AND privilege_type = 'EXECUTE')`), eliminating runtime pseudo-role lookup errors.
  - Category 18 (`ROUTINE_RESTRICT_UNAUTHORIZED`, Assertions 90–95): Verifies unauthorized role isolation across all application roles.
- **Categories 19–20 (Base-Table Privilege & Least-Privilege Verification, Assertions 96–100, AUDIT7-01, REM7):**
  - Category 19 (`ROUTINE_OWNER_TABLE_PRIVILEGE`, Assertions 96–98): Verifies that `agentops_queue_admin` holds effective `SELECT` and column-level `UPDATE (updated_at)` on `public.system_actors` (Assertion 96, required for `SELECT ... FOR SHARE`), `SELECT, UPDATE` on queue tables (Assertion 97), and `INSERT` on reconciliation records (Assertion 98).
  - Category 20 (`TABLE_PRIVILEGE_BOUNDARIES`, Assertions 99–100): Verifies complete revocation of direct table privileges from application roles and `PUBLIC` (Assertion 99), and validates that `agentops_queue_admin` holds zero privileges on unrelated tables, zero `INSERT`/`DELETE`/`TRUNCATE` on core entities, and zero `UPDATE` on sensitive columns of `system_actors` (Assertion 100).

---

## 7. Verification Boundary

- **Static Specification Only:** All privileges, policies, and catalog verification queries are fully specified in static SQL contracts. No live database execution has been performed.
- **Track 1 Gate:** Remains strictly at **`HOLD — AWAITING INDEPENDENT AUDIT`**. Downstream Tracks 2 and 3 remain **`BLOCKED`**.

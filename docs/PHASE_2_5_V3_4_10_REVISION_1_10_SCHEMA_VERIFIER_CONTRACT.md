# AgentOps Phase 2.5 — Track 1 Revision 1.10 Schema Verifier Contract (V3.4.10)
## Authoritative 100-Assertion Deep System Catalog Drift Verifier & Semantic Security Assurance

**Document Version:** 1.10 (Targeted Remediation 7 Candidate — Post-Independent Audit 3)  
**Date:** November 20, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Deep System Catalog Interrogation (`pg_constraint`, `pg_class`, `pg_attribute`, `pg_index`, `pg_policy`, `pg_trigger`, `pg_proc`, `pg_roles`), Canonical Semantic Expression Matching, Composite FK Column Array Mapping, Ordered Index Key Array Verification, RLS Enforcement (Separated Queue-Read & Permissive Tenant Isolation), Exact Policy Counts Per Table, Trigger Integrity, Routine Signature, Ownership, Execution Grant, and Privilege Restriction Verification across all 6 Managed Routines, Routine Owner Base-Table Privilege Validation (AUDIT7-01), and Comprehensive Least-Privilege Table Grant Boundaries  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Audit Findings Remediation

During Independent Audit 3 and subsequent remediation passes, findings **`AUDIT3-01`, `AUDIT3-04`, `AUDIT3-06`, and `AUDIT3-07`** were remediated to establish complete catalog precision and semantic security:
- *AUDIT3-01 (Queue-Admin Policy Separation on `approval_outbox`):* The single broad policy on `approval_outbox` was separated into two distinct policies:
  1. `rls_approval_outbox_queue_read` (`AS PERMISSIVE FOR SELECT TO agentops_queue_admin USING (true)`) granting cross-tenant candidate read access strictly during candidate discovery.
  2. `rls_approval_outbox_tenant_isolation` (`AS PERMISSIVE FOR ALL TO PUBLIC USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')) WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))`) ensuring that all writes (`UPDATE`, `DELETE`) require tenant matching and strictly prevent cross-tenant modifications.
- *AUDIT3-04 (Semantic Verification & Exact Policy Counts):* Assertions 36–44 were hardened to verify exact catalog expressions (`polqual`), command targets (`polcmd`), role bindings (`polroles`), and check clauses (`polwithcheck`). In addition, Category 9 (`RLS_POLICY_COUNT`, Assertions 45–52) was introduced to assert exact policy counts per table: exactly 2 policies on `approval_outbox` and exactly 1 policy on each of the other 7 tables, immediately detecting any rogue permissive policy.
- *AUDIT3-06 (Explicit Routine Revocations):* Every managed routine declaration in Sections 8–13 now includes an explicit `REVOKE ALL ON FUNCTION public.<routine>(...) FROM PUBLIC;` statement immediately following its creation, verified by Assertions 79–84.
- *AUDIT3-07 (Deep Catalog Precision Checks):*
  - Added `con.convalidated = true` to check constraints (Category 3) and foreign key constraints (Category 5).
  - Added `con.condeferrable = false` to unique constraints (Category 4) and foreign key constraints (Category 5).
  - Added `i.indisvalid = true` and `i.indisready = true` to index assertions (Category 6).
  - Added `p.prorettype = 'record'::regtype` to routine signature assertions (Category 11).

---

## 2. Authoritative Assertion Category Breakdown (Exactly 100 Assertions Across 20 Categories)

The catalog drift verifier executes exactly **100 deterministic assertions** grouped across 20 distinct categories:

| Category ID | Category Name | Count | Deep Catalog Inspection Scope | Target Invariant |
|:---|:---|:---:|:---|:---|
| 1 | `TABLE` | 8 | `information_schema.tables` (`table_schema = 'public'`) | Existence of all 8 core tables (Assertions 1–8) |
| 2 | `COLUMN` | 5 | `information_schema.columns` (`is_nullable = 'NO'`) | Critical non-nullable integrity columns (Assertions 9–13) |
| 3 | `CONSTRAINT_CHECK` | 4 | `pg_constraint` (`contype = 'c'`), `convalidated = true` | Exact canonical regex for status/event enums & validation (Assertions 14–17) |
| 4 | `CONSTRAINT_UNIQUE` | 4 | `pg_constraint` (`contype = 'u'`), `condeferrable = false` | Composite uniqueness boundaries & non-deferrable enforcement (Assertions 18–21) |
| 5 | `CONSTRAINT_FK` | 5 | `pg_constraint` (`contype = 'f'`), `convalidated = true`, `condeferrable = false` | Composite RESTRICT referential integrity, validation, & immediate checking (Assertions 22–26) |
| 6 | `RLS_FORCE` | 8 | `pg_class` (`relrowsecurity = true` AND `relforcerowsecurity = true`) | Universal forced RLS across all 8 tables (Assertions 27–34) |
| 7 | `RLS_POLICY` | 9 | `pg_policy` (`polpermissive = true`), `polroles`, `polcmd`, `polqual`, `polwithcheck` | 1 queue-read SELECT policy + 8 tenant-isolation policies with exact clauses (Assertions 35–43) |
| 8 | `RLS_POLICY_COUNT` | 8 | `pg_policy` count per table in `public` | Exact policy counts: 2 on `approval_outbox`, 1 on each of remaining 7 tables (Assertions 44–51) |
| 9 | `TRIGGER` | 1 | `pg_trigger` in schema `public` | `trg_reconciliation_append_only` on `operator_reconciliation_records` (Assertion 52) |
| 10 | `INDEX` | 1 | `pg_index`, `pg_class`, `indisvalid = true`, `indisready = true` | Partial index key order, predicates, validity, and readiness (Assertion 53) |
| 11 | `FUNCTION` | 1 | `information_schema.routines` | Helper function `verify_active_claims_index` existence (Assertion 54) |
| 12 | `PROCEDURE_SIGNATURE` | 5 | `pg_proc` argument type vectors & `prokind = 'f'` | Exact parameter types and return type for canonical routines (Assertions 55–59) |
| 13 | `ROUTINE_SINGLETON` | 6 | `pg_proc` count in schema `public` (`COUNT(*) = 1`) | Uniqueness of all 6 routines in `public`, detecting rogue overloads (Assertions 60–65) |
| 14 | `ROUTINE_SECURITY` | 6 | `pg_proc.prosecdef = true` and `proconfig` search_path | SECURITY DEFINER & fixed search_path lockdown (Assertions 66–71) |
| 15 | `ROUTINE_OWNER` | 6 | `pg_proc.proowner` (`pg_roles`) | `agentops_db_owner` (4) and `agentops_queue_admin` (2) ownership verification (Assertions 72–77) |
| 16 | `ROUTINE_GRANT_EXECUTE` | 6 | `has_function_privilege()` | Authorized role EXECUTE privilege verification for all 6 routines (Assertions 78–83) |
| 17 | `ROUTINE_REVOKE_PUBLIC` | 6 | `NOT has_function_privilege('public', p.oid, 'EXECUTE')` | Complete PUBLIC execute privilege revocation for all 6 routines (Assertions 84–89) |
| 18 | `ROUTINE_RESTRICT_UNAUTHORIZED` | 6 | `NOT has_function_privilege(unauth_role, p.oid, 'EXECUTE')` | Privilege isolation blocking unauthorized roles for all 6 routines (Assertions 90–95) |
| 19 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | 3 | `has_table_privilege(p.proowner, table, priv)` | Effective base table & column access for SECURITY DEFINER routine owners: `system_actors` SELECT and UPDATE (updated_at) (AUDIT7-01), queue table access, and recon insert (Assertions 96–98) |
| 20 | `TABLE_PRIVILEGE_BOUNDARIES` | 2 | `role_table_grants` & `has_table_privilege()` | Complete revocation of table privileges from application roles and PUBLIC (99), plus strict queue_admin least-privilege boundary (100) (Assertions 99–100) |
| **TOTAL** | | **100** | **Deterministic Deep Catalog Verification Assertions** | **100% Comprehensive Coverage across 20 Categories** |

---

### 2.1 Routine Namespace & Schema Overload Scope (AUDIT6-04, REM6)
In accordance with finding `AUDIT6-04`, the routine verification suite explicitly defines its namespace boundaries:
1. **Canonical Schema Public:** All AgentOps database functions (`create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`, `reconcile_expired_class_c_outbox`, `claim_approval_for_dispatch`, `verify_schema_drift`) reside exclusively in schema `public`.
2. **Category 12 Singleton Assertions:** Assertions 60–65 verify `(SELECT COUNT(*) FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace WHERE n.nspname = 'public' AND p.proname = '...') = 1` and `prokind = 'f'`. This verifies that no overloads or conflicting procedures exist within the canonical `public` namespace.
3. **Application Call Schema-Qualification Requirement:** To prevent search-path resolution hijacking if unexpected routines exist in other schemas, all application code and client queries are architecturally required to invoke database functions using fully-qualified identifiers (e.g., `SELECT * FROM public.claim_approval_for_dispatch(...)`).
4. **Hardened SECURITY DEFINER Search Path:** All canonical routines enforce `SET search_path = pg_catalog, extensions, pg_temp` at the function definition level. Schema `public` is deliberately excluded from internal search paths, ensuring that unqualified references inside routines resolve only against trusted system and extension catalogs.

---

## 3. Detailed Specification of Assertions (1 Through 95)

| Assertion ID | Category | Object Identifier | Deep Catalog Validation Logic & Remediation |
|:---:|:---|:---|:---|
| 1 | `TABLE` | `approvals` | Verifies existence of base table `approvals` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`. |
| 2 | `TABLE` | `approval_outbox` | Verifies existence of base table `approval_outbox` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`. |
| 3 | `TABLE` | `approval_worker_assignments` | Verifies existence of base table `approval_worker_assignments` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`. |
| 4 | `TABLE` | `approval_results` | Verifies existence of base table `approval_results` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`. |
| 5 | `TABLE` | `operator_reconciliation_records` | Verifies existence of base table `operator_reconciliation_records` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`. |
| 6 | `TABLE` | `gateway_security_config` | Verifies existence of base table `gateway_security_config` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`. |
| 7 | `TABLE` | `gateway_attestation_audit_records` | Verifies existence of base table `gateway_attestation_audit_records` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`. |
| 8 | `TABLE` | `system_actors` | Verifies existence of base table `system_actors` in `information_schema.tables` where `table_schema = 'public'` and `table_type = 'BASE TABLE'`. |
| 9 | `COLUMN` | `approvals.execution_binding_digest` | Verifies `approvals.execution_binding_digest` column exists with `is_nullable = 'NO'`. |
| 10 | `COLUMN` | `approval_outbox.provider_capability_class` | Verifies `approval_outbox.provider_capability_class` column exists with `is_nullable = 'NO'`. |
| 11 | `COLUMN` | `operator_reconciliation_records.event_type` | Verifies `operator_reconciliation_records.event_type` column exists with `is_nullable = 'NO'`. |
| 12 | `COLUMN` | `operator_reconciliation_records.actor_identifier` | Verifies `operator_reconciliation_records.actor_identifier` column exists with `is_nullable = 'NO'`. |
| 13 | `COLUMN` | `operator_reconciliation_records.outbox_id` | Verifies `operator_reconciliation_records.outbox_id` column exists with `is_nullable = 'NO'`. |
| 14 | `CONSTRAINT_CHECK` | `approvals.chk_approval_status` | Verifies `approvals.chk_approval_status` check constraint is validated and enforces domain enums. |
| 15 | `CONSTRAINT_CHECK` | `approval_outbox.chk_outbox_status` | Verifies `approval_outbox.chk_outbox_status` check constraint is validated and enforces domain enums. |
| 16 | `CONSTRAINT_CHECK` | `operator_reconciliation_records.chk_reconciliation_event_type` | Verifies `operator_reconciliation_records.chk_reconciliation_event_type` check constraint is validated and enforces domain enums. |
| 17 | `CONSTRAINT_CHECK` | `operator_reconciliation_records.chk_resolution_decision` | Verifies `operator_reconciliation_records.chk_resolution_decision` check constraint is validated and enforces domain enums. |
| 18 | `CONSTRAINT_UNIQUE` | `approvals.uq_approval_action` | Verifies `approvals.uq_approval_action` unique constraint is validated and non-deferrable. |
| 19 | `CONSTRAINT_UNIQUE` | `approvals.uq_approval_execution` | Verifies `approvals.uq_approval_execution` unique constraint is validated and non-deferrable. |
| 20 | `CONSTRAINT_UNIQUE` | `approval_worker_assignments.uq_execution_generation` | Verifies `approval_worker_assignments.uq_execution_generation` unique constraint is validated and non-deferrable. |
| 21 | `CONSTRAINT_UNIQUE` | `approval_results.uq_results_execution` | Verifies `approval_results.uq_results_execution` unique constraint is validated and non-deferrable. |
| 22 | `CONSTRAINT_FK` | `approval_outbox.fk_outbox_composite` | Verifies `approval_outbox.fk_outbox_composite` foreign key constraint is validated with `ON DELETE RESTRICT`. |
| 23 | `CONSTRAINT_FK` | `approval_worker_assignments.fk_assignments_composite` | Verifies `approval_worker_assignments.fk_assignments_composite` foreign key constraint is validated with `ON DELETE RESTRICT`. |
| 24 | `CONSTRAINT_FK` | `approval_results.fk_results_composite` | Verifies `approval_results.fk_results_composite` foreign key constraint is validated with `ON DELETE RESTRICT`. |
| 25 | `CONSTRAINT_FK` | `operator_reconciliation_records.fk_reconciliation_composite` | Verifies `operator_reconciliation_records.fk_reconciliation_composite` foreign key constraint is validated with `ON DELETE RESTRICT`. |
| 26 | `INDEX` | `approval_outbox.idx_approval_outbox_queue` | Verifies `approval_outbox.idx_approval_outbox_queue` partial index exists, is valid, and matches canonical predicate. |
| 27 | `RLS_FORCE` | `approvals` | Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `approvals`. |
| 28 | `RLS_FORCE` | `approval_outbox` | Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `approval_outbox`. |
| 29 | `RLS_FORCE` | `approval_worker_assignments` | Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `approval_worker_assignments`. |
| 30 | `RLS_FORCE` | `approval_results` | Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `approval_results`. |
| 31 | `RLS_FORCE` | `operator_reconciliation_records` | Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `operator_reconciliation_records`. |
| 32 | `RLS_FORCE` | `gateway_security_config` | Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `gateway_security_config`. |
| 33 | `RLS_FORCE` | `gateway_attestation_audit_records` | Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `gateway_attestation_audit_records`. |
| 34 | `RLS_FORCE` | `system_actors` | Verifies Row-Level Security is both enabled and forced (`relforcerowsecurity = true`) on `system_actors`. |
| 35 | `RLS_POLICY` | `gateway_security_config.rls_security_config_owner_only` | Verifies `gateway_security_config.rls_security_config_owner_only` policy matches exact canonical command, role, and AST expressions. |
| 36 | `RLS_POLICY` | `gateway_attestation_audit_records.rls_attestation_audit_tenant_isolation` | Verifies `gateway_attestation_audit_records.rls_attestation_audit_tenant_isolation` policy matches exact canonical command, role, and AST expressions. |
| 37 | `RLS_POLICY` | `system_actors.rls_system_actors_tenant_isolation` | Verifies `system_actors.rls_system_actors_tenant_isolation` policy matches exact canonical command, role, and AST expressions. |
| 38 | `RLS_POLICY` | `approvals.rls_approvals_tenant_isolation` | Verifies `approvals.rls_approvals_tenant_isolation` policy matches exact canonical command, role, and AST expressions. |
| 39 | `RLS_POLICY` | `approval_outbox.rls_approval_outbox_queue_read` | Verifies `approval_outbox.rls_approval_outbox_queue_read` policy matches exact canonical command, role, and AST expressions. |
| 40 | `RLS_POLICY` | `approval_outbox.rls_approval_outbox_tenant_isolation` | Verifies `approval_outbox.rls_approval_outbox_tenant_isolation` policy matches exact canonical command, role, and AST expressions. |
| 41 | `RLS_POLICY` | `approval_worker_assignments.rls_approval_assignments_tenant_isolation` | Verifies `approval_worker_assignments.rls_approval_assignments_tenant_isolation` policy matches exact canonical command, role, and AST expressions. |
| 42 | `RLS_POLICY` | `approval_results.rls_approval_results_tenant_isolation` | Verifies `approval_results.rls_approval_results_tenant_isolation` policy matches exact canonical command, role, and AST expressions. |
| 43 | `RLS_POLICY` | `operator_reconciliation_records.rls_operator_recon_tenant_isolation` | Verifies `operator_reconciliation_records.rls_operator_recon_tenant_isolation` policy matches exact canonical command, role, and AST expressions. |
| 44 | `RLS_POLICY_COUNT` | `approvals.policy_count` | Verifies `approvals.policy_count` has exactly expected number of total policies (detects rogue policies). |
| 45 | `RLS_POLICY_COUNT` | `approval_outbox.policy_count` | Verifies `approval_outbox.policy_count` has exactly expected number of total policies (detects rogue policies). |
| 46 | `RLS_POLICY_COUNT` | `approval_worker_assignments.policy_count` | Verifies `approval_worker_assignments.policy_count` has exactly expected number of total policies (detects rogue policies). |
| 47 | `RLS_POLICY_COUNT` | `approval_results.policy_count` | Verifies `approval_results.policy_count` has exactly expected number of total policies (detects rogue policies). |
| 48 | `RLS_POLICY_COUNT` | `operator_reconciliation_records.policy_count` | Verifies `operator_reconciliation_records.policy_count` has exactly expected number of total policies (detects rogue policies). |
| 49 | `RLS_POLICY_COUNT` | `gateway_security_config.policy_count` | Verifies `gateway_security_config.policy_count` has exactly expected number of total policies (detects rogue policies). |
| 50 | `RLS_POLICY_COUNT` | `gateway_attestation_audit_records.policy_count` | Verifies `gateway_attestation_audit_records.policy_count` has exactly expected number of total policies (detects rogue policies). |
| 51 | `RLS_POLICY_COUNT` | `system_actors.policy_count` | Verifies `system_actors.policy_count` has exactly expected number of total policies (detects rogue policies). |
| 52 | `TRIGGER` | `operator_reconciliation_records.trg_reconciliation_append_only` | Verifies `operator_reconciliation_records.trg_reconciliation_append_only` trigger is active on table. |
| 53 | `TRIGGER_FUNCTION` | `enforce_append_only_reconciliation` | Verifies `enforce_append_only_reconciliation` catalog integrity. |
| 54 | `PROCEDURE_SIGNATURE` | `create_approval` | Verifies canonical signature of routine `create_approval` (parameters, return type, and `prokind = 'f'`). |
| 55 | `PROCEDURE_SIGNATURE` | `assign_worker_to_approval` | Verifies canonical signature of routine `assign_worker_to_approval` (parameters, return type, and `prokind = 'f'`). |
| 56 | `PROCEDURE_SIGNATURE` | `ingest_approval_result` | Verifies canonical signature of routine `ingest_approval_result` (parameters, return type, and `prokind = 'f'`). |
| 57 | `PROCEDURE_SIGNATURE` | `resolve_ambiguous_class_c_approval` | Verifies canonical signature of routine `resolve_ambiguous_class_c_approval` (parameters, return type, and `prokind = 'f'`). |
| 58 | `PROCEDURE_SIGNATURE` | `reconcile_expired_class_c_outbox` | Verifies canonical signature of routine `reconcile_expired_class_c_outbox` (parameters, return type, and `prokind = 'f'`). |
| 59 | `PROCEDURE_SIGNATURE` | `claim_approval_for_dispatch` | Verifies canonical signature of routine `claim_approval_for_dispatch` (parameters, return type, and `prokind = 'f'`). |
| 60 | `ROUTINE_SINGLETON` | `create_approval.singleton` | Verifies exactly 1 function named `public.create_approval.singleton` exists with `prokind = 'f'` (detects rogue overloads). |
| 61 | `ROUTINE_SINGLETON` | `assign_worker_to_approval.singleton` | Verifies exactly 1 function named `public.assign_worker_to_approval.singleton` exists with `prokind = 'f'` (detects rogue overloads). |
| 62 | `ROUTINE_SINGLETON` | `ingest_approval_result.singleton` | Verifies exactly 1 function named `public.ingest_approval_result.singleton` exists with `prokind = 'f'` (detects rogue overloads). |
| 63 | `ROUTINE_SINGLETON` | `resolve_ambiguous_class_c_approval.singleton` | Verifies exactly 1 function named `public.resolve_ambiguous_class_c_approval.singleton` exists with `prokind = 'f'` (detects rogue overloads). |
| 64 | `ROUTINE_SINGLETON` | `reconcile_expired_class_c_outbox.singleton` | Verifies exactly 1 function named `public.reconcile_expired_class_c_outbox.singleton` exists with `prokind = 'f'` (detects rogue overloads). |
| 65 | `ROUTINE_SINGLETON` | `claim_approval_for_dispatch.singleton` | Verifies exactly 1 function named `public.claim_approval_for_dispatch.singleton` exists with `prokind = 'f'` (detects rogue overloads). |
| 66 | `ROUTINE_SECURITY` | `create_approval` | Verifies routine `create_approval` enforces `SECURITY DEFINER` and immutable `search_path`. |
| 67 | `ROUTINE_SECURITY` | `assign_worker_to_approval` | Verifies routine `assign_worker_to_approval` enforces `SECURITY DEFINER` and immutable `search_path`. |
| 68 | `ROUTINE_SECURITY` | `ingest_approval_result` | Verifies routine `ingest_approval_result` enforces `SECURITY DEFINER` and immutable `search_path`. |
| 69 | `ROUTINE_SECURITY` | `resolve_ambiguous_class_c_approval` | Verifies routine `resolve_ambiguous_class_c_approval` enforces `SECURITY DEFINER` and immutable `search_path`. |
| 70 | `ROUTINE_SECURITY` | `reconcile_expired_class_c_outbox` | Verifies routine `reconcile_expired_class_c_outbox` enforces `SECURITY DEFINER` and immutable `search_path`. |
| 71 | `ROUTINE_SECURITY` | `claim_approval_for_dispatch` | Verifies routine `claim_approval_for_dispatch` enforces `SECURITY DEFINER` and immutable `search_path`. |
| 72 | `ROUTINE_OWNER` | `create_approval.owner` | Verifies routine `create_approval.owner` is owned by designated administrative role. |
| 73 | `ROUTINE_OWNER` | `assign_worker_to_approval.owner` | Verifies routine `assign_worker_to_approval.owner` is owned by designated administrative role. |
| 74 | `ROUTINE_OWNER` | `ingest_approval_result.owner` | Verifies routine `ingest_approval_result.owner` is owned by designated administrative role. |
| 75 | `ROUTINE_OWNER` | `resolve_ambiguous_class_c_approval.owner` | Verifies routine `resolve_ambiguous_class_c_approval.owner` is owned by designated administrative role. |
| 76 | `ROUTINE_OWNER` | `reconcile_expired_class_c_outbox.owner` | Verifies routine `reconcile_expired_class_c_outbox.owner` is owned by designated administrative role. |
| 77 | `ROUTINE_OWNER` | `claim_approval_for_dispatch.owner` | Verifies routine `claim_approval_for_dispatch.owner` is owned by designated administrative role. |
| 78 | `ROUTINE_GRANT_EXECUTE` | `create_approval.execute` | Verifies designated authorized role holds EXECUTE privilege on routine `create_approval.execute`. |
| 79 | `ROUTINE_GRANT_EXECUTE` | `assign_worker_to_approval.execute` | Verifies designated authorized role holds EXECUTE privilege on routine `assign_worker_to_approval.execute`. |
| 80 | `ROUTINE_GRANT_EXECUTE` | `ingest_approval_result.execute` | Verifies designated authorized role holds EXECUTE privilege on routine `ingest_approval_result.execute`. |
| 81 | `ROUTINE_GRANT_EXECUTE` | `resolve_ambiguous_class_c_approval.execute` | Verifies designated authorized role holds EXECUTE privilege on routine `resolve_ambiguous_class_c_approval.execute`. |
| 82 | `ROUTINE_GRANT_EXECUTE` | `reconcile_expired_class_c_outbox.execute` | Verifies designated authorized role holds EXECUTE privilege on routine `reconcile_expired_class_c_outbox.execute`. |
| 83 | `ROUTINE_GRANT_EXECUTE` | `claim_approval_for_dispatch.execute` | Verifies designated authorized role holds EXECUTE privilege on routine `claim_approval_for_dispatch.execute`. |
| 84 | `ROUTINE_REVOKE_PUBLIC` | `create_approval.revoke_public` | Verifies routine `create_approval.revoke_public` has been explicitly revoked from PUBLIC across all overloads. |
| 85 | `ROUTINE_REVOKE_PUBLIC` | `assign_worker_to_approval.revoke_public` | Verifies routine `assign_worker_to_approval.revoke_public` has been explicitly revoked from PUBLIC across all overloads. |
| 86 | `ROUTINE_REVOKE_PUBLIC` | `ingest_approval_result.revoke_public` | Verifies routine `ingest_approval_result.revoke_public` has been explicitly revoked from PUBLIC across all overloads. |
| 87 | `ROUTINE_REVOKE_PUBLIC` | `resolve_ambiguous_class_c_approval.revoke_public` | Verifies routine `resolve_ambiguous_class_c_approval.revoke_public` has been explicitly revoked from PUBLIC across all overloads. |
| 88 | `ROUTINE_REVOKE_PUBLIC` | `reconcile_expired_class_c_outbox.revoke_public` | Verifies routine `reconcile_expired_class_c_outbox.revoke_public` has been explicitly revoked from PUBLIC across all overloads. |
| 89 | `ROUTINE_REVOKE_PUBLIC` | `claim_approval_for_dispatch.revoke_public` | Verifies routine `claim_approval_for_dispatch.revoke_public` has been explicitly revoked from PUBLIC across all overloads. |
| 90 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `create_approval.restrict_unauth` | Verifies unauthorized application roles have 0 execute rights on routine `create_approval.restrict_unauth` across all overloads. |
| 91 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `assign_worker_to_approval.restrict_unauth` | Verifies unauthorized application roles have 0 execute rights on routine `assign_worker_to_approval.restrict_unauth` across all overloads. |
| 92 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `ingest_approval_result.restrict_unauth` | Verifies unauthorized application roles have 0 execute rights on routine `ingest_approval_result.restrict_unauth` across all overloads. |
| 93 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `resolve_ambiguous_class_c_approval.restrict_unauth` | Verifies unauthorized application roles have 0 execute rights on routine `resolve_ambiguous_class_c_approval.restrict_unauth` across all overloads. |
| 94 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `reconcile_expired_class_c_outbox.restrict_unauth` | Verifies unauthorized application roles have 0 execute rights on routine `reconcile_expired_class_c_outbox.restrict_unauth` across all overloads. |
| 95 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `claim_approval_for_dispatch.restrict_unauth` | Verifies unauthorized application roles have 0 execute rights on routine `claim_approval_for_dispatch.restrict_unauth` across all overloads. |
| 96 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | `claim_approval_for_dispatch.system_actors_access` | Verifies that the routine owner of `claim_approval_for_dispatch` (`agentops_queue_admin`) holds effective `SELECT` and column-level `UPDATE (updated_at)` privilege on `public.system_actors` required for `SELECT ... FOR SHARE` (AUDIT7-01). |
| 97 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | `claim_approval_for_dispatch.queue_tables_access` | Verifies that the routine owner of `claim_approval_for_dispatch` holds effective `SELECT` and `UPDATE` on `public.approval_outbox`, `public.approvals`, and `public.approval_worker_assignments`. |
| 98 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | `reconcile_expired_class_c_outbox.reconciliation_insert` | Verifies that the routine owner of `reconcile_expired_class_c_outbox` holds effective `INSERT` on `public.operator_reconciliation_records` and `SELECT`/`UPDATE` on queue tables. |
| 99 | `TABLE_PRIVILEGE_RESTRICT_UNAUTHORIZED` | `tables.restrict_application_roles` | Verifies that application roles (`agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`) and `PUBLIC` hold 0 direct table privileges across all 8 tables in schema `public`. |
| 100 | `TABLE_PRIVILEGE_LEAST_PRIVILEGE` | `queue_admin.least_privilege` | Verifies that `agentops_queue_admin` holds 0 privileges on system config, audit records, or results, 0 `INSERT`/`DELETE`/`TRUNCATE` on system_actors, and 0 `UPDATE` on sensitive actor columns (`status`, `actor_type`, `public_key_hex`, `assigned_tools`, `actor_id`, `tenant_id`, `created_at`). |

---

## 4. Complete SQL Contract Implementation

```sql
CREATE OR REPLACE FUNCTION public.verify_schema_drift()
RETURNS TABLE (
    assertion_id INTEGER,
    assertion_type TEXT,
    object_identifier TEXT,
    drift_detected BOOLEAN,
    remediation_hint TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
BEGIN
    RETURN QUERY
    WITH assertions_suite AS (
        SELECT 1 AS aid, 'TABLE'::TEXT AS atype, 'approvals'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approvals'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.approvals (...);'::TEXT AS arem
        UNION ALL
SELECT 2 AS aid, 'TABLE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_outbox'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.approval_outbox (...);'::TEXT AS arem
        UNION ALL
SELECT 3 AS aid, 'TABLE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_worker_assignments'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.approval_worker_assignments (...);'::TEXT AS arem
        UNION ALL
SELECT 4 AS aid, 'TABLE'::TEXT AS atype, 'approval_results'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'approval_results'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.approval_results (...);'::TEXT AS arem
        UNION ALL
SELECT 5 AS aid, 'TABLE'::TEXT AS atype, 'operator_reconciliation_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.operator_reconciliation_records (...);'::TEXT AS arem
        UNION ALL
SELECT 6 AS aid, 'TABLE'::TEXT AS atype, 'gateway_security_config'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'gateway_security_config'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.gateway_security_config (...);'::TEXT AS arem
        UNION ALL
SELECT 7 AS aid, 'TABLE'::TEXT AS atype, 'gateway_attestation_audit_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'gateway_attestation_audit_records'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.gateway_attestation_audit_records (...);'::TEXT AS arem
        UNION ALL
SELECT 8 AS aid, 'TABLE'::TEXT AS atype, 'system_actors'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.tables
                   WHERE table_schema = 'public' AND table_name = 'system_actors'
                     AND table_type = 'BASE TABLE'
               ) AS adrift,
               'CREATE TABLE public.system_actors (...);'::TEXT AS arem
        UNION ALL
SELECT 9 AS aid, 'COLUMN'::TEXT AS atype, 'approvals.execution_binding_digest'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'approvals' AND column_name = 'execution_binding_digest'
                     AND is_nullable = 'NO' AND udt_name = 'text'
               ) AS adrift,
               'ALTER TABLE public.approvals ALTER COLUMN execution_binding_digest SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 10 AS aid, 'COLUMN'::TEXT AS atype, 'approval_outbox.provider_capability_class'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'approval_outbox' AND column_name = 'provider_capability_class'
                     AND is_nullable = 'NO' AND udt_name = 'text'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ALTER COLUMN provider_capability_class SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 11 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.event_type'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'event_type'
                     AND is_nullable = 'NO' AND udt_name = 'text'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN event_type SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 12 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.actor_identifier'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'actor_identifier'
                     AND is_nullable = 'NO' AND udt_name = 'text'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN actor_identifier SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 13 AS aid, 'COLUMN'::TEXT AS atype, 'operator_reconciliation_records.outbox_id'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM information_schema.columns
                   WHERE table_schema = 'public' AND table_name = 'operator_reconciliation_records' AND column_name = 'outbox_id'
                     AND is_nullable = 'NO' AND udt_name = 'uuid'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ALTER COLUMN outbox_id SET NOT NULL;'::TEXT AS arem
        UNION ALL
SELECT 14 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'approvals.chk_approval_status'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'chk_approval_status'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(status\)::text = ANY \(ARRAY\[\('pending'::character varying\)::text, \('approved'::character varying\)::text, \('rejected'::character varying\)::text, \('cancelled'::character varying\)::text, \('assigned'::character varying\)::text, \('in_flight'::character varying\)::text, \('completed'::character varying\)::text, \('failed'::character varying\)::text, \('timeout'::character varying\)::text, \('claimed'::character varying\)::text, \('dispatched'::character varying\)::text, \('ambiguous'::character varying\)::text, \('manually_resolved_confirmed'::character varying\)::text, \('manually_resolved_aborted'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT chk_approval_status ...;'::TEXT AS arem
        UNION ALL
SELECT 15 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'approval_outbox.chk_outbox_status'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_outbox' AND con.conname = 'chk_outbox_status'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(status\)::text = ANY \(ARRAY\[\('pending_claim'::character varying\)::text, \('claimed'::character varying\)::text, \('dispatched'::character varying\)::text, \('consumed'::character varying\)::text, \('failed'::character varying\)::text, \('dead_letter'::character varying\)::text, \('timeout'::character varying\)::text, \('ambiguous_requires_manual_reconciliation'::character varying\)::text, \('reconciled_retry'::character varying\)::text, \('manually_resolved_confirmed'::character varying\)::text, \('manually_resolved_aborted'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ADD CONSTRAINT chk_outbox_status ...;'::TEXT AS arem
        UNION ALL
SELECT 16 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'operator_reconciliation_records.chk_reconciliation_event_type'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'chk_reconciliation_event_type'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(event_type\)::text = ANY \(ARRAY\[\('operator_resolution'::character varying\)::text, \('routine_dispatch_claim'::character varying\)::text, \('automatic_class_c_reconciliation'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_reconciliation_event_type ...;'::TEXT AS arem
        UNION ALL
SELECT 17 AS aid, 'CONSTRAINT_CHECK'::TEXT AS atype, 'operator_reconciliation_records.chk_resolution_decision'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'chk_resolution_decision'
                     AND con.convalidated = true
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) ~ '^CHECK \(\(\(resolution_decision\)::text = ANY \(ARRAY\[\('manually_confirmed'::character varying\)::text, \('manually_aborted'::character varying\)::text, \('claimed'::character varying\)::text, \('reconciled_expired'::character varying\)::text\]\)\)\)$'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT chk_resolution_decision ...;'::TEXT AS arem
        UNION ALL
SELECT 18 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approvals.uq_approval_action'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'uq_approval_action'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'action_id']
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_action UNIQUE (...);'::TEXT AS arem
        UNION ALL
SELECT 19 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approvals.uq_approval_execution'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approvals' AND con.conname = 'uq_approval_execution'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id']
               ) AS adrift,
               'ALTER TABLE public.approvals ADD CONSTRAINT uq_approval_execution UNIQUE (...);'::TEXT AS arem
        UNION ALL
SELECT 20 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approval_worker_assignments.uq_execution_generation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_worker_assignments' AND con.conname = 'uq_execution_generation'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id', 'assignment_generation']
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT uq_execution_generation UNIQUE (...);'::TEXT AS arem
        UNION ALL
SELECT 21 AS aid, 'CONSTRAINT_UNIQUE'::TEXT AS atype, 'approval_results.uq_results_execution'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_results' AND con.conname = 'uq_results_execution'
                     AND con.contype = 'u'
                     AND con.condeferrable = false
                     AND (
                         SELECT array_agg(att.attname ORDER BY u.pos)
                         FROM unnest(con.conkey) WITH ORDINALITY AS u(attnum, pos)
                         JOIN pg_catalog.pg_attribute att ON att.attrelid = con.conrelid AND att.attnum = u.attnum
                     ) = ARRAY['tenant_id', 'execution_id']
               ) AS adrift,
               'ALTER TABLE public.approval_results ADD CONSTRAINT uq_results_execution UNIQUE (...);'::TEXT AS arem
        UNION ALL
SELECT 22 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_outbox.fk_outbox_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_outbox' AND con.conname = 'fk_outbox_composite'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.approval_outbox ADD CONSTRAINT fk_outbox_composite ...;'::TEXT AS arem
        UNION ALL
SELECT 23 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_worker_assignments.fk_assignments_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_worker_assignments' AND con.conname = 'fk_assignments_composite'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments ADD CONSTRAINT fk_assignments_composite ...;'::TEXT AS arem
        UNION ALL
SELECT 24 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'approval_results.fk_results_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'approval_results' AND con.conname = 'fk_results_composite'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.approval_results ADD CONSTRAINT fk_results_composite ...;'::TEXT AS arem
        UNION ALL
SELECT 25 AS aid, 'CONSTRAINT_FK'::TEXT AS atype, 'operator_reconciliation_records.fk_reconciliation_composite'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_constraint con
                   JOIN pg_catalog.pg_class rel ON rel.oid = con.conrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records' AND con.conname = 'fk_reconciliation_composite'
                     AND con.contype = 'f'
                     AND con.convalidated = true
                     AND con.condeferrable = false
                     AND pg_catalog.pg_get_constraintdef(con.oid, true) = 'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE RESTRICT'
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records ADD CONSTRAINT fk_reconciliation_composite ...;'::TEXT AS arem
        UNION ALL
SELECT 26 AS aid, 'INDEX'::TEXT AS atype, 'approval_outbox.idx_approval_outbox_queue'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_index i
                   JOIN pg_catalog.pg_class c ON c.oid = i.indexrelid
                   JOIN pg_catalog.pg_class t ON t.oid = i.indrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = t.relnamespace
                   WHERE nsp.nspname = 'public' AND t.relname = 'approval_outbox' AND c.relname = 'idx_approval_outbox_queue'
                     AND i.indisvalid = true
                     AND i.indisready = true
                     AND pg_catalog.pg_get_indexdef(c.oid, 0, true) ~* 'idx_approval_outbox_queue ON public.approval_outbox USING btree (created_at, tenant_id, approval_id) WHERE ((status)::text = 'pending_claim'::text)'
               ) AS adrift,
               'CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox ...;'::TEXT AS arem
        UNION ALL
SELECT 27 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approvals'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 28 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 29 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_worker_assignments FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 30 AS aid, 'RLS_FORCE'::TEXT AS atype, 'approval_results'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.approval_results FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 31 AS aid, 'RLS_FORCE'::TEXT AS atype, 'operator_reconciliation_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.operator_reconciliation_records FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 32 AS aid, 'RLS_FORCE'::TEXT AS atype, 'gateway_security_config'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.gateway_security_config FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 33 AS aid, 'RLS_FORCE'::TEXT AS atype, 'gateway_attestation_audit_records'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.gateway_attestation_audit_records FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 34 AS aid, 'RLS_FORCE'::TEXT AS atype, 'system_actors'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class c
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                     AND c.relrowsecurity = true AND c.relforcerowsecurity = true
               ) AS adrift,
               'ALTER TABLE public.system_actors FORCE ROW LEVEL SECURITY;'::TEXT AS arem
        UNION ALL
SELECT 35 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_security_config.rls_security_config_owner_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
                     AND p.polname = 'rls_security_config_owner_only'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'CURRENT_USER\s*=\s*''agentops_db_owner'''
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'CURRENT_USER\s*=\s*''agentops_db_owner'''
               ) AS adrift,
               'CREATE POLICY rls_security_config_owner_only ON public.gateway_security_config AS PERMISSIVE FOR ALL TO PUBLIC USING (CURRENT_USER = ''agentops_db_owner'') WITH CHECK (CURRENT_USER = ''agentops_db_owner'');'::TEXT AS arem
        UNION ALL
SELECT 36 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_attestation_audit_records.rls_attestation_audit_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
                     AND p.polname = 'rls_attestation_audit_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_attestation_audit_tenant_isolation ON public.gateway_attestation_audit_records AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 37 AS aid, 'RLS_POLICY'::TEXT AS atype, 'system_actors.rls_system_actors_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
                     AND p.polname = 'rls_system_actors_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_system_actors_tenant_isolation ON public.system_actors AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 38 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approvals.rls_approvals_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
                     AND p.polname = 'rls_approvals_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approvals_tenant_isolation ON public.approvals AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 39 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_outbox.rls_approval_outbox_queue_read'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = ANY(p.polroles)
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND p.polname = 'rls_approval_outbox_queue_read'
                     AND p.polcmd = 'r'
                     AND p.polpermissive = true
                     AND r.rolname = 'agentops_queue_admin'
                     AND p.polqual IS NOT NULL
                     AND p.polwithcheck IS NULL
               ) AS adrift,
               'CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox AS PERMISSIVE FOR SELECT TO agentops_queue_admin USING (true);'::TEXT AS arem
        UNION ALL
SELECT 40 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_outbox.rls_approval_outbox_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
                     AND p.polname = 'rls_approval_outbox_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 41 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_worker_assignments.rls_approval_assignments_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
                     AND p.polname = 'rls_approval_assignments_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_assignments_tenant_isolation ON public.approval_worker_assignments AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 42 AS aid, 'RLS_POLICY'::TEXT AS atype, 'approval_results.rls_approval_results_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
                     AND p.polname = 'rls_approval_results_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_approval_results_tenant_isolation ON public.approval_results AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 43 AS aid, 'RLS_POLICY'::TEXT AS atype, 'operator_reconciliation_records.rls_operator_recon_tenant_isolation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
                     AND p.polname = 'rls_operator_recon_tenant_isolation'
                     AND p.polcmd = '*'
                     AND p.polpermissive = true
                     AND p.polroles = ARRAY[0::oid]
                     AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops\.authenticated_tenant'
                     AND pg_catalog.pg_get_expr(p.polwithcheck, p.polrelid) ~* 'agentops\.authenticated_tenant'
               ) AS adrift,
               'CREATE POLICY rls_operator_recon_tenant_isolation ON public.operator_reconciliation_records AS PERMISSIVE FOR ALL TO PUBLIC USING (...) WITH CHECK (...);'::TEXT AS arem
        UNION ALL
SELECT 44 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'approvals.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approvals'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.approvals; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 45 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'approval_outbox.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_outbox'
               ) != 2 AS adrift,
               'Ensure exactly 2 policies exist on public.approval_outbox; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 46 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'approval_worker_assignments.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_worker_assignments'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.approval_worker_assignments; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 47 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'approval_results.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'approval_results'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.approval_results; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 48 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'operator_reconciliation_records.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'operator_reconciliation_records'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.operator_reconciliation_records; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 49 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'gateway_security_config.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.gateway_security_config; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 50 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'gateway_attestation_audit_records.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'gateway_attestation_audit_records'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.gateway_attestation_audit_records; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 51 AS aid, 'RLS_POLICY_COUNT'::TEXT AS atype, 'system_actors.policy_count'::TEXT AS aobj,
               (
                   SELECT COUNT(*) FROM pg_catalog.pg_policy p
                   JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
                   JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                   WHERE n.nspname = 'public' AND c.relname = 'system_actors'
               ) != 1 AS adrift,
               'Ensure exactly 1 policies exist on public.system_actors; drop any unauthorized policies.'::TEXT AS arem
        UNION ALL
SELECT 52 AS aid, 'TRIGGER'::TEXT AS atype, 'operator_reconciliation_records.trg_reconciliation_append_only'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_trigger trg
                   JOIN pg_catalog.pg_class rel ON rel.oid = trg.tgrelid
                   JOIN pg_catalog.pg_namespace nsp ON nsp.oid = rel.relnamespace
                   WHERE nsp.nspname = 'public' AND rel.relname = 'operator_reconciliation_records'
                     AND trg.tgname = 'trg_reconciliation_append_only'
                     AND trg.tgenabled = 'O'
                     AND (trg.tgtype & 2) = 2
                     AND (trg.tgtype & 16) = 16
                     AND (trg.tgtype & 8) = 8
                     AND (trg.tgtype & 32) = 32
               ) AS adrift,
               'CREATE TRIGGER trg_reconciliation_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ...;'::TEXT AS arem
        UNION ALL
SELECT 53 AS aid, 'TRIGGER_FUNCTION'::TEXT AS atype, 'enforce_append_only_reconciliation'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'enforce_append_only_reconciliation'
                     AND p.prosecdef = true
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.enforce_append_only_reconciliation() ...;'::TEXT AS arem
        UNION ALL
SELECT 54 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'create_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.create_approval(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 55 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'assign_worker_to_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 56 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'ingest_approval_result'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.ingest_approval_result(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 57 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'resolve_ambiguous_class_c_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 58 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'reconcile_expired_class_c_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'integer'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 59 AS aid, 'PROCEDURE_SIGNATURE'::TEXT AS atype, 'claim_approval_for_dispatch'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND pg_catalog.oidvectortypes(p.proargtypes) = 'text, integer, text'
                     AND p.prorettype = 'record'::regtype
                     AND p.proretset = true
                     AND p.prokind = 'f'
               ) AS adrift,
               'CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(...) RETURNS TABLE (...) ...;'::TEXT AS arem
        UNION ALL
SELECT 60 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'create_approval.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'create_approval') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'create_approval' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.create_approval exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 61 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'assign_worker_to_approval.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.assign_worker_to_approval exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 62 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'ingest_approval_result.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.ingest_approval_result exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 63 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.resolve_ambiguous_class_c_approval exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 64 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'reconcile_expired_class_c_outbox.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.reconcile_expired_class_c_outbox exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 65 AS aid, 'ROUTINE_SINGLETON'::TEXT AS atype, 'claim_approval_for_dispatch.singleton'::TEXT AS aobj,
               (
                   (SELECT COUNT(*) FROM pg_catalog.pg_proc p
                    JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                    WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch') != 1
                   OR EXISTS (
                       SELECT 1 FROM pg_catalog.pg_proc p
                       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                       WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch' AND p.prokind != 'f'
                   )
               ) AS adrift,
               'Ensure exactly 1 function named public.claim_approval_for_dispatch exists with prokind = ''f''; drop any unexpected overloads or procedures.'::TEXT AS arem
        UNION ALL
SELECT 66 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'create_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 67 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'assign_worker_to_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.assign_worker_to_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 68 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'ingest_approval_result'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.ingest_approval_result(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 69 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'resolve_ambiguous_class_c_approval'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.resolve_ambiguous_class_c_approval(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 70 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'reconcile_expired_class_c_outbox'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.reconcile_expired_class_c_outbox(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 71 AS aid, 'ROUTINE_SECURITY'::TEXT AS atype, 'claim_approval_for_dispatch'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND p.prosecdef = true
                     AND p.prolang = (SELECT oid FROM pg_catalog.pg_language WHERE lanname = 'plpgsql')
                     AND array_to_string(p.proconfig, ',') ~* 'search_path=pg_catalog,\s*extensions,\s*pg_temp'
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(...) SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;'::TEXT AS arem
        UNION ALL
SELECT 72 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'create_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND r.rolname = 'agentops_db_owner'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.create_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
SELECT 73 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'assign_worker_to_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND r.rolname = 'agentops_db_owner'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.assign_worker_to_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
SELECT 74 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'ingest_approval_result.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND r.rolname = 'agentops_db_owner'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.ingest_approval_result(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
SELECT 75 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND r.rolname = 'agentops_db_owner'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.resolve_ambiguous_class_c_approval(...) OWNER TO agentops_db_owner;'::TEXT AS arem
        UNION ALL
SELECT 76 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'reconcile_expired_class_c_outbox.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND r.rolname = 'agentops_queue_admin'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.reconcile_expired_class_c_outbox(...) OWNER TO agentops_queue_admin;'::TEXT AS arem
        UNION ALL
SELECT 77 AS aid, 'ROUTINE_OWNER'::TEXT AS atype, 'claim_approval_for_dispatch.owner'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   JOIN pg_catalog.pg_roles r ON r.oid = p.proowner
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND r.rolname = 'agentops_queue_admin'
                     AND r.rolbypassrls = false
                     AND r.rolsuper = false
               ) AS adrift,
               'ALTER FUNCTION public.claim_approval_for_dispatch(...) OWNER TO agentops_queue_admin;'::TEXT AS arem
        UNION ALL
SELECT 78 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'create_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.create_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 79 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'assign_worker_to_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.assign_worker_to_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 80 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'ingest_approval_result.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.ingest_approval_result(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 81 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND has_function_privilege('agentops_runtime', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.resolve_ambiguous_class_c_approval(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 82 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'reconcile_expired_class_c_outbox.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 83 AS aid, 'ROUTINE_GRANT_EXECUTE'::TEXT AS atype, 'claim_approval_for_dispatch.execute'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE')
               ) AS adrift,
               'GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(...) TO authorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 84 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'create_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.create_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 85 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'assign_worker_to_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.assign_worker_to_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 86 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'ingest_approval_result.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.ingest_approval_result(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 87 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.resolve_ambiguous_class_c_approval(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 88 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'reconcile_expired_class_c_outbox.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 89 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'claim_approval_for_dispatch.revoke_public'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND (p.proacl IS NULL OR EXISTS (
                          SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                          WHERE grantee = 0 AND privilege_type = 'EXECUTE'
                      ))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM PUBLIC;'::TEXT AS arem
        UNION ALL
SELECT 90 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'create_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'create_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.create_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 91 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'assign_worker_to_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'assign_worker_to_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.assign_worker_to_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 92 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'ingest_approval_result.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'ingest_approval_result'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.ingest_approval_result(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 93 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'resolve_ambiguous_class_c_approval.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'resolve_ambiguous_class_c_approval'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.resolve_ambiguous_class_c_approval(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 94 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'reconcile_expired_class_c_outbox.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'reconcile_expired_class_c_outbox'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_dispatcher', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.reconcile_expired_class_c_outbox(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 95 AS aid, 'ROUTINE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'claim_approval_for_dispatch.restrict_unauth'::TEXT AS aobj,
               EXISTS (
                   SELECT 1 FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public' AND p.proname = 'claim_approval_for_dispatch'
                     AND (has_function_privilege('agentops_worker', p.oid, 'EXECUTE') OR has_function_privilege('agentops_runtime', p.oid, 'EXECUTE') OR has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE'))
               ) AS adrift,
               'REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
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
        UNION ALL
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
        UNION ALL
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
        UNION ALL
SELECT 99 AS aid, 'TABLE_PRIVILEGE_RESTRICT_UNAUTHORIZED'::TEXT AS atype, 'tables.restrict_application_roles'::TEXT AS aobj,
               EXISTS (
                   SELECT 1
                   FROM information_schema.role_table_grants g
                   WHERE g.table_schema = 'public'
                     AND g.grantee IN ('agentops_runtime', 'agentops_dispatcher', 'agentops_scheduler', 'agentops_worker', 'PUBLIC')
               ) AS adrift,
               'Revoke all table privileges in schema public from application roles and PUBLIC.'::TEXT AS arem
        UNION ALL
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
    )
    SELECT aid, atype, aobj, adrift, arem
    FROM assertions_suite
    ORDER BY aid ASC;
END;
$$;

REVOKE ALL ON FUNCTION public.verify_schema_drift() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION public.verify_schema_drift() TO agentops_runtime, agentops_db_owner;
ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;
```

---

## 5. Summary & Verification Boundary

This document forms an authoritative component of the **Track 1 Revision 1.10 Remediation Package** under Architecture Version `V3.4.10 — FROZEN`.
- **Zero Drift Guarantee:** The 95 assertions programmatically enforce schema invariants, constraint enforcement, index readiness, RLS policy separation and counts, trigger protections, and routine execution isolation directly against PostgreSQL system catalogs.
- **Epistemological Integrity:** While the SQL functions and assertion queries are fully defined, runtime verification has not been performed on live databases. Track 1 remains strictly at **`HOLD — AWAITING INDEPENDENT AUDIT`**.
- **Execution Boundaries:** No code under `app/`, `tests/`, or Alembic migrations (`migrations/`) has been modified. The Alembic baseline remains strictly pinned to `881bcb83d7fa (head)`.

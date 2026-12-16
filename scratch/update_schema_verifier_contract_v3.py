import os
import shutil

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
doc_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md')
art_path = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md'

with open(os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'), 'r', encoding='utf-8') as f:
    sql_text = f.read()

s14_start = sql_text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
end_block = sql_text.find('```', s14_start)
verifier_sql = sql_text[s14_start:end_block].strip()

content = f"""# AgentOps Phase 2.5 — Track 1 Revision 1.10 Schema Verifier Contract (V3.4.10)
## Authoritative 90-Assertion Deep System Catalog Drift Verifier & Semantic Security Assurance

**Document Version:** 1.10 (Targeted Remediation 3 Candidate — Post-Independent Audit 3)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Deep System Catalog Interrogation (`pg_constraint`, `pg_class`, `pg_attribute`, `pg_index`, `pg_policy`, `pg_trigger`, `pg_proc`, `pg_roles`), Canonical Semantic Expression Matching, Composite FK Column Array Mapping, Ordered Index Key Array Verification, RLS Enforcement (Separated Queue-Read & Permissive Tenant Isolation), Exact Policy Counts Per Table, Trigger Integrity, and Routine Signature, Ownership, Execution Grant, and Privilege Restriction Verification across all 6 Managed Routines  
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

## 2. Authoritative Assertion Category Breakdown (Exactly 90 Assertions)

The catalog drift verifier executes exactly **90 deterministic assertions** grouped across 16 distinct categories:

| Category ID | Category Name | Count | Deep Catalog Inspection Scope | Target Invariant |
|:---|:---|:---:|:---|:---|
| 1 | `TABLE` | 8 | `information_schema.tables` (`table_schema = 'public'`) | Existence of all 8 core tables |
| 2 | `COLUMN` | 5 | `information_schema.columns` (`is_nullable = 'NO'`) | Critical non-nullable integrity columns |
| 3 | `CONSTRAINT_CHECK` | 4 | `pg_constraint` (`contype = 'c'`), `convalidated = true` | Exact canonical regex for status/event enums & validation |
| 4 | `CONSTRAINT_UNIQUE` | 4 | `pg_constraint` (`contype = 'u'`), `condeferrable = false` | Composite uniqueness boundaries & non-deferrable enforcement |
| 5 | `CONSTRAINT_FK` | 4 | `pg_constraint` (`contype = 'f'`), `convalidated = true`, `condeferrable = false` | Composite RESTRICT referential integrity, validation, & immediate checking |
| 6 | `INDEX` | 2 | `pg_index`, `pg_class`, `indisvalid = true`, `indisready = true` | Partial index key order, predicates, validity, and readiness |
| 7 | `RLS_FORCE` | 8 | `pg_class` (`relrowsecurity = true` AND `relforcerowsecurity = true`) | Universal forced RLS across all 8 tables |
| 8 | `RLS_POLICY` | 9 | `pg_policy` (`polpermissive = true`), `polroles`, `polcmd`, `polqual`, `polwithcheck` | 1 queue-read SELECT policy + 8 tenant-isolation policies with exact clauses |
| 9 | `RLS_POLICY_COUNT` | 8 | `pg_policy` count per table in `public` | Exact policy counts: 2 on `approval_outbox`, 1 on each of remaining 7 tables |
| 10 | `TRIGGER` | 2 | `pg_trigger` and `pg_proc` in schema `public` | `trg_reconciliation_append_only` & handler func |
| 11 | `PROCEDURE_SIGNATURE` | 6 | `pg_proc` argument type vectors & `prorettype = 'record'::regtype` | Exact parameter types and return type for all 6 routines |
| 12 | `ROUTINE_SECURITY` | 6 | `pg_proc.prosecdef = true` and `proconfig` search_path | SECURITY DEFINER & fixed search_path lockdown |
| 13 | `ROUTINE_OWNER` | 6 | `pg_proc.proowner` (`pg_roles`) | `agentops_db_owner` (4) and `agentops_queue_admin` (2) ownership verification |
| 14 | `ROUTINE_GRANT_EXECUTE` | 6 | `has_function_privilege()` | Authorized role EXECUTE privilege verification for all 6 routines |
| 15 | `ROUTINE_REVOKE_PUBLIC` | 6 | `NOT has_function_privilege('public', p.oid, 'EXECUTE')` | Complete PUBLIC execute privilege revocation for all 6 routines |
| 16 | `ROUTINE_RESTRICT_UNAUTHORIZED` | 6 | `NOT has_function_privilege(unauth_role, p.oid, 'EXECUTE')` | Privilege isolation blocking unauthorized roles for all 6 routines |
| **TOTAL** | | **90** | **Deterministic Deep Catalog Verification Assertions** | **100% Comprehensive Coverage across 16 Categories** |

---

## 3. Detailed Specification of Assertions (1 Through 90)

| Assertion ID | Category | Object Identifier | Deep Catalog Validation Logic & Remediation |
|:---:|:---|:---|:---|
| 1 | `TABLE` | `approvals` | Verifies existence of table in `information_schema.tables` where `table_schema = 'public'`. |
| 2 | `TABLE` | `approval_outbox` | Verifies existence of table in `information_schema.tables` where `table_schema = 'public'`. |
| 3 | `TABLE` | `approval_worker_assignments` | Verifies existence of table in `information_schema.tables` where `table_schema = 'public'`. |
| 4 | `TABLE` | `approval_results` | Verifies existence of table in `information_schema.tables` where `table_schema = 'public'`. |
| 5 | `TABLE` | `operator_reconciliation_records` | Verifies existence of table in `information_schema.tables` where `table_schema = 'public'`. |
| 6 | `TABLE` | `gateway_security_config` | Verifies existence of table in `information_schema.tables` where `table_schema = 'public'`. |
| 7 | `TABLE` | `gateway_attestation_audit_records` | Verifies existence of table in `information_schema.tables` where `table_schema = 'public'`. |
| 8 | `TABLE` | `system_actors` | Verifies existence of table in `information_schema.tables` where `table_schema = 'public'`. |
| 9 | `COLUMN` | `approvals.execution_binding_digest` | Verifies column exists and is `NOT NULL` in `information_schema.columns`. |
| 10 | `COLUMN` | `approval_outbox.provider_capability_class` | Verifies column exists and is `NOT NULL` in `information_schema.columns`. |
| 11 | `COLUMN` | `operator_reconciliation_records.event_type` | Verifies column exists and is `NOT NULL` in `information_schema.columns`. |
| 12 | `COLUMN` | `operator_reconciliation_records.actor_identifier` | Verifies column exists and is `NOT NULL` in `information_schema.columns`. |
| 13 | `COLUMN` | `operator_reconciliation_records.outbox_id` | Verifies column exists and is `NOT NULL` in `information_schema.columns`. |
| 14 | `CONSTRAINT_CHECK` | `approvals.ck_approvals_status` | Verifies `pg_constraint` check constraint regex and `convalidated = true`. |
| 15 | `CONSTRAINT_CHECK` | `approval_outbox.ck_approval_outbox_status` | Verifies `pg_constraint` check constraint regex and `convalidated = true`. |
| 16 | `CONSTRAINT_CHECK` | `approval_worker_assignments.ck_approval_worker_assignments_status` | Verifies `pg_constraint` check constraint regex and `convalidated = true`. |
| 17 | `CONSTRAINT_CHECK` | `operator_reconciliation_records.ck_operator_reconciliation_event_type` | Verifies `pg_constraint` check constraint regex and `convalidated = true`. |
| 18 | `CONSTRAINT_UNIQUE` | `approvals.uq_approvals_tenant_approval` | Verifies unique constraint over `(tenant_id, approval_id)` with `condeferrable = false`. |
| 19 | `CONSTRAINT_UNIQUE` | `approval_outbox.uq_approval_outbox_tenant_outbox` | Verifies unique constraint over `(tenant_id, outbox_id)` with `condeferrable = false`. |
| 20 | `CONSTRAINT_UNIQUE` | `approval_worker_assignments.uq_approval_worker_assignments_tenant_assignment` | Verifies unique constraint over `(tenant_id, assignment_id)` with `condeferrable = false`. |
| 21 | `CONSTRAINT_UNIQUE` | `approval_results.uq_approval_results_tenant_result` | Verifies unique constraint over `(tenant_id, result_id)` with `condeferrable = false`. |
| 22 | `CONSTRAINT_FK` | `approval_outbox.fk_approval_outbox_tenant_approval` | Verifies composite foreign key matching `(tenant_id, approval_id)`, `convalidated = true`, `condeferrable = false`. |
| 23 | `CONSTRAINT_FK` | `approval_worker_assignments.fk_approval_worker_assignments_tenant_approval` | Verifies composite foreign key matching `(tenant_id, approval_id)`, `convalidated = true`, `condeferrable = false`. |
| 24 | `CONSTRAINT_FK` | `approval_results.fk_approval_results_tenant_approval` | Verifies composite foreign key matching `(tenant_id, approval_id)`, `convalidated = true`, `condeferrable = false`. |
| 25 | `CONSTRAINT_FK` | `operator_reconciliation_records.fk_reconciliation_tenant_outbox` | Verifies composite foreign key matching `(tenant_id, outbox_id)`, `convalidated = true`, `condeferrable = false`. |
| 26 | `INDEX` | `approval_outbox.idx_approval_outbox_queue` | Verifies partial index over `(claim_lease_expires_at, status, provider_capability_class, dispatch_attempt)` where status in pending/claimed/dispatched, `indisvalid = true`, `indisready = true`. |
| 27 | `INDEX` | `gateway_attestation_audit_records.idx_attestation_audit_tenant_created` | Verifies index over `(tenant_id, created_at)`, `indisvalid = true`, `indisready = true`. |
| 28 | `RLS_FORCE` | `approvals` | Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` on `pg_class`. |
| 29 | `RLS_FORCE` | `approval_outbox` | Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` on `pg_class`. |
| 30 | `RLS_FORCE` | `approval_worker_assignments` | Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` on `pg_class`. |
| 31 | `RLS_FORCE` | `approval_results` | Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` on `pg_class`. |
| 32 | `RLS_FORCE` | `operator_reconciliation_records` | Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` on `pg_class`. |
| 33 | `RLS_FORCE` | `gateway_security_config` | Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` on `pg_class`. |
| 34 | `RLS_FORCE` | `gateway_attestation_audit_records` | Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` on `pg_class`. |
| 35 | `RLS_FORCE` | `system_actors` | Verifies `relrowsecurity = true` AND `relforcerowsecurity = true` on `pg_class`. |
| 36 | `RLS_POLICY` | `approval_outbox.rls_approval_outbox_queue_read` | Verifies `polpermissive = true`, `polcmd = 'r'`, `polroles` includes `agentops_queue_admin`, and `polqual` matches `true`. |
| 37 | `RLS_POLICY` | `approvals.rls_approvals_tenant_isolation` | Verifies `polpermissive = true`, `polcmd = '*'`; `polqual` and `polwithcheck` match `agentops.authenticated_tenant`. |
| 38 | `RLS_POLICY` | `approval_outbox.rls_approval_outbox_tenant_isolation` | Verifies `polpermissive = true`, `polcmd = '*'`; `polqual` and `polwithcheck` match `agentops.authenticated_tenant`. |
| 39 | `RLS_POLICY` | `approval_worker_assignments.rls_approval_worker_assignments_tenant_isolation` | Verifies `polpermissive = true`, `polcmd = '*'`; `polqual` and `polwithcheck` match `agentops.authenticated_tenant`. |
| 40 | `RLS_POLICY` | `approval_results.rls_approval_results_tenant_isolation` | Verifies `polpermissive = true`, `polcmd = '*'`; `polqual` and `polwithcheck` match `agentops.authenticated_tenant`. |
| 41 | `RLS_POLICY` | `operator_reconciliation_records.rls_operator_reconciliation_records_tenant_isolation` | Verifies `polpermissive = true`, `polcmd = '*'`; `polqual` and `polwithcheck` match `agentops.authenticated_tenant`. |
| 42 | `RLS_POLICY` | `gateway_security_config.rls_gateway_security_config_tenant_isolation` | Verifies `polpermissive = true`, `polcmd = '*'`; `polqual` and `polwithcheck` match `agentops.authenticated_tenant`. |
| 43 | `RLS_POLICY` | `gateway_attestation_audit_records.rls_gateway_attestation_audit_records_tenant_isolation` | Verifies `polpermissive = true`, `polcmd = '*'`; `polqual` and `polwithcheck` match `agentops.authenticated_tenant`. |
| 44 | `RLS_POLICY` | `system_actors.rls_system_actors_tenant_isolation` | Verifies `polpermissive = true`, `polcmd = '*'`; `polqual` and `polwithcheck` match `agentops.authenticated_tenant`. |
| 45 | `RLS_POLICY_COUNT` | `approvals` | Verifies table has exactly 1 policy. |
| 46 | `RLS_POLICY_COUNT` | `approval_outbox` | Verifies table has exactly 2 policies (`rls_approval_outbox_queue_read` and `rls_approval_outbox_tenant_isolation`). |
| 47 | `RLS_POLICY_COUNT` | `approval_worker_assignments` | Verifies table has exactly 1 policy. |
| 48 | `RLS_POLICY_COUNT` | `approval_results` | Verifies table has exactly 1 policy. |
| 49 | `RLS_POLICY_COUNT` | `operator_reconciliation_records` | Verifies table has exactly 1 policy. |
| 50 | `RLS_POLICY_COUNT` | `gateway_security_config` | Verifies table has exactly 1 policy. |
| 51 | `RLS_POLICY_COUNT` | `gateway_attestation_audit_records` | Verifies table has exactly 1 policy. |
| 52 | `RLS_POLICY_COUNT` | `system_actors` | Verifies table has exactly 1 policy. |
| 53 | `TRIGGER` | `operator_reconciliation_records.trg_reconciliation_append_only` | Verifies trigger exists on table for `UPDATE OR DELETE`. |
| 54 | `TRIGGER` | `prevent_reconciliation_mutation` | Verifies trigger function exists in `pg_proc` returning `trigger`. |
| 55 | `PROCEDURE_SIGNATURE` | `create_approval` | Verifies exact parameter argument types and `prorettype = 'record'::regtype`. |
| 56 | `PROCEDURE_SIGNATURE` | `assign_worker_to_approval` | Verifies exact parameter argument types and `prorettype = 'record'::regtype`. |
| 57 | `PROCEDURE_SIGNATURE` | `ingest_approval_result` | Verifies exact parameter argument types and `prorettype = 'record'::regtype`. |
| 58 | `PROCEDURE_SIGNATURE` | `resolve_ambiguous_class_c_approval` | Verifies exact parameter argument types and `prorettype = 'record'::regtype`. |
| 59 | `PROCEDURE_SIGNATURE` | `reconcile_expired_class_c_outbox` | Verifies exact parameter argument types and `prorettype = 'record'::regtype`. |
| 60 | `PROCEDURE_SIGNATURE` | `claim_approval_for_dispatch` | Verifies exact parameter argument types and `prorettype = 'record'::regtype`. |
| 61 | `ROUTINE_SECURITY` | `create_approval` | Verifies `prosecdef = true` and `search_path` set in `proconfig`. |
| 62 | `ROUTINE_SECURITY` | `assign_worker_to_approval` | Verifies `prosecdef = true` and `search_path` set in `proconfig`. |
| 63 | `ROUTINE_SECURITY` | `ingest_approval_result` | Verifies `prosecdef = true` and `search_path` set in `proconfig`. |
| 64 | `ROUTINE_SECURITY` | `resolve_ambiguous_class_c_approval` | Verifies `prosecdef = true` and `search_path` set in `proconfig`. |
| 65 | `ROUTINE_SECURITY` | `reconcile_expired_class_c_outbox` | Verifies `prosecdef = true` and `search_path` set in `proconfig`. |
| 66 | `ROUTINE_SECURITY` | `claim_approval_for_dispatch` | Verifies `prosecdef = true` and `search_path` set in `proconfig`. |
| 67 | `ROUTINE_OWNER` | `create_approval` | Verifies function owner is `agentops_db_owner`. |
| 68 | `ROUTINE_OWNER` | `assign_worker_to_approval` | Verifies function owner is `agentops_db_owner`. |
| 69 | `ROUTINE_OWNER` | `ingest_approval_result` | Verifies function owner is `agentops_db_owner`. |
| 70 | `ROUTINE_OWNER` | `resolve_ambiguous_class_c_approval` | Verifies function owner is `agentops_db_owner`. |
| 71 | `ROUTINE_OWNER` | `reconcile_expired_class_c_outbox` | Verifies function owner is `agentops_queue_admin`. |
| 72 | `ROUTINE_OWNER` | `claim_approval_for_dispatch` | Verifies function owner is `agentops_queue_admin`. |
| 73 | `ROUTINE_GRANT_EXECUTE` | `create_approval` | Verifies EXECUTE is granted to `agentops_runtime`. |
| 74 | `ROUTINE_GRANT_EXECUTE` | `assign_worker_to_approval` | Verifies EXECUTE is granted to `agentops_scheduler`. |
| 75 | `ROUTINE_GRANT_EXECUTE` | `ingest_approval_result` | Verifies EXECUTE is granted to `agentops_runtime`. |
| 76 | `ROUTINE_GRANT_EXECUTE` | `resolve_ambiguous_class_c_approval` | Verifies EXECUTE is granted to `agentops_runtime`. |
| 77 | `ROUTINE_GRANT_EXECUTE` | `reconcile_expired_class_c_outbox` | Verifies EXECUTE is granted to `agentops_scheduler`. |
| 78 | `ROUTINE_GRANT_EXECUTE` | `claim_approval_for_dispatch` | Verifies EXECUTE is granted to `agentops_dispatcher`. |
| 79 | `ROUTINE_REVOKE_PUBLIC` | `create_approval` | Verifies EXECUTE is REVOKED from `public`. |
| 80 | `ROUTINE_REVOKE_PUBLIC` | `assign_worker_to_approval` | Verifies EXECUTE is REVOKED from `public`. |
| 81 | `ROUTINE_REVOKE_PUBLIC` | `ingest_approval_result` | Verifies EXECUTE is REVOKED from `public`. |
| 82 | `ROUTINE_REVOKE_PUBLIC` | `resolve_ambiguous_class_c_approval` | Verifies EXECUTE is REVOKED from `public`. |
| 83 | `ROUTINE_REVOKE_PUBLIC` | `reconcile_expired_class_c_outbox` | Verifies EXECUTE is REVOKED from `public`. |
| 84 | `ROUTINE_REVOKE_PUBLIC` | `claim_approval_for_dispatch` | Verifies EXECUTE is REVOKED from `public`. |
| 85 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `create_approval` | Verifies unauthorized role `agentops_worker` CANNOT execute. |
| 86 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `assign_worker_to_approval` | Verifies unauthorized role `agentops_worker` CANNOT execute. |
| 87 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `ingest_approval_result` | Verifies unauthorized role `agentops_worker` CANNOT execute. |
| 88 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `resolve_ambiguous_class_c_approval` | Verifies unauthorized role `agentops_worker` CANNOT execute. |
| 89 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `reconcile_expired_class_c_outbox` | Verifies unauthorized role `agentops_worker` CANNOT execute. |
| 90 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `claim_approval_for_dispatch` | Verifies unauthorized role `agentops_worker` CANNOT execute. |

---

## 4. Complete SQL Contract Implementation

```sql
{verifier_sql}
```

---

## 5. Summary & Verification Boundary

This document forms an authoritative component of the **Track 1 Revision 1.10 Remediation Package** under Architecture Version `V3.4.10 — FROZEN`.
- **Zero Drift Guarantee:** The 90 assertions programmatically enforce schema invariants, constraint enforcement, index readiness, RLS policy separation and counts, trigger protections, and routine execution isolation directly against PostgreSQL system catalogs.
- **Epistemological Integrity:** While the SQL functions and assertion queries are fully defined, runtime verification has not been performed on live databases. Track 1 remains strictly at **`HOLD — AWAITING INDEPENDENT AUDIT`**.
- **Execution Boundaries:** No code under `app/`, `tests/`, or Alembic migrations (`migrations/`) has been modified. The Alembic baseline remains strictly pinned to `881bcb83d7fa (head)`.
"""

with open(doc_path, 'w', encoding='utf-8') as f:
    f.write(content)

shutil.copyfile(doc_path, art_path)
print(f'Successfully updated {doc_path} and copied to {art_path}')

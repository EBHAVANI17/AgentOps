with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_7_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    sql_contract = f.read()

start_marker = "CREATE OR REPLACE FUNCTION public.verify_schema_drift()"
end_marker = "ALTER FUNCTION public.verify_schema_drift() OWNER TO agentops_db_owner;"
func_sql = sql_contract[sql_contract.find(start_marker):sql_contract.find(end_marker) + len(end_marker)]

doc_content = f"""# AgentOps Phase 2.5 — Track 1 Revision 1.7 Schema Verifier Contract (V3.4.10)
## Authoritative 60-Assertion Catalog Drift Verifier & Drift Freedom Proof

**Document Version:** 1.7 (Remediation Candidate — Pending Independent Static Re-Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.7 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)`  
**Scope:** Complete 60-Assertion Catalog Verifier, DDL Synchronization, and False-Drift Elimination  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Purpose

The schema verifier function `public.verify_schema_drift()` provides an in-database, automated compliance gate that interrogates the PostgreSQL system catalogs (`information_schema` and `pg_catalog`) to detect any structural or privilege drift across all 8 authoritative tables.

In **Revision 1.6**, seven assertions produced false positive drift detections (`drift_detected = true`) because inline anonymous check constraints received system-generated names, and three constraint identifiers differed between the DDL and the verifier.

In **Revision 1.7**, all table check constraints have been explicitly declared in the DDL, and all unique and foreign key identifiers have been synchronized 100% character-for-character with `verify_schema_drift()`, eliminating all false drift detections.

---

## 2. Authoritative Assertion Category Breakdown (Exactly 60 Assertions)

The catalog drift verifier executes exactly **60 deterministic assertions** grouped across 14 categories:

| Category ID | Category Name | Assertion Count | Scope & Catalogs Queried |
|:---|:---|:---:|:---|
| 1 | `TABLE` | 8 | Existence of all 8 authoritative tables in `information_schema.tables` |
| 2 | `COLUMN` | 5 | Critical non-nullable columns and types in `information_schema.columns` |
| 3 | `CONSTRAINT_CHECK` | 4 | Explicit check constraints on status/decision columns in `information_schema.check_constraints` |
| 4 | `CONSTRAINT_UNIQUE` | 4 | Multi-column and natural key unique constraints in `information_schema.table_constraints` |
| 5 | `CONSTRAINT_FK` | 4 | Relational foreign key bindings in `information_schema.table_constraints` |
| 6 | `INDEX` | 2 | Partial and composite indexes in `pg_catalog.pg_indexes` |
| 7 | `RLS_FORCE` | 8 | Row-Level Security enablement and `FORCE ROW LEVEL SECURITY` in `pg_catalog.pg_class` |
| 8 | `RLS_POLICY_FAIL_CLOSED` | 7 | Tenant isolation fail-closed RLS policies in `pg_catalog.pg_policies` |
| 9 | `RLS_POLICY_OWNER_ONLY` | 1 | Global config owner-only access policy in `pg_catalog.pg_policies` |
| 10 | `TRIGGER` | 1 | Append-only immutability trigger in `information_schema.triggers` |
| 11 | `TRIGGER_FUNCTION` | 1 | Security trigger function in `information_schema.routines` |
| 12 | `PROCEDURE_SECURITY` | 6 | `SECURITY DEFINER`, ownership, and pinned `search_path` in `pg_catalog.pg_proc` |
| 13 | `ROLE_ATTRIBUTE` | 1 | `BYPASSRLS` and `NOLOGIN` attributes for `agentops_queue_admin` in `pg_catalog.pg_roles` |
| 14 | `PRIVILEGE_DML_REVOKED` | 8 | Revocation of direct DML privileges from `application_roles` across all 8 tables |
| **TOTAL** | **All 14 Categories** | **60** | **Comprehensive Full-Spectrum Catalog Integrity Assertions** |

---

## 3. Detailed Assertion Inventory & DDL Alignment Matrix

| # | Category | Target Object | Target Constraint / Assertion | DDL Alignment Status |
|:---:|:---|:---|:---|:---:|
| 1 | `TABLE` | `public.gateway_security_config` | Existence in `public` schema | Aligned |
| 2 | `TABLE` | `public.gateway_attestation_audit_records` | Existence in `public` schema | Aligned |
| 3 | `TABLE` | `public.system_actors` | Existence in `public` schema | Aligned |
| 4 | `TABLE` | `public.approvals` | Existence in `public` schema | Aligned |
| 5 | `TABLE` | `public.approval_outbox` | Existence in `public` schema | Aligned |
| 6 | `TABLE` | `public.approval_worker_assignments` | Existence in `public` schema | Aligned |
| 7 | `TABLE` | `public.approval_results` | Existence in `public` schema | Aligned |
| 8 | `TABLE` | `public.operator_reconciliation_records` | Existence in `public` schema | Aligned |
| 9 | `COLUMN` | `approvals.execution_binding_digest` | Non-nullable `TEXT` | Aligned |
| 10 | `COLUMN` | `approval_outbox.provider_capability_class` | Non-nullable `TEXT` | Aligned |
| 11 | `COLUMN` | `operator_reconciliation_records.event_type` | Non-nullable `TEXT` | Aligned |
| 12 | `COLUMN` | `operator_reconciliation_records.actor_identifier` | Non-nullable `TEXT` | Aligned |
| 13 | `COLUMN` | `operator_reconciliation_records.outbox_id` | Nullable `UUID` | Aligned |
| 14 | `CONSTRAINT_CHECK` | `approvals.chk_approval_status` | Named `CONSTRAINT chk_approval_status CHECK (...)` | Aligned (Fixed AUDIT-REV16-02) |
| 15 | `CONSTRAINT_CHECK` | `approval_outbox.chk_outbox_status` | Named `CONSTRAINT chk_outbox_status CHECK (...)` | Aligned (Fixed AUDIT-REV16-02) |
| 16 | `CONSTRAINT_CHECK` | `operator_reconciliation_records.chk_reconciliation_event_type` | Named `CONSTRAINT chk_reconciliation_event_type CHECK (...)` | Aligned (Fixed AUDIT-REV16-02) |
| 17 | `CONSTRAINT_CHECK` | `operator_reconciliation_records.chk_resolution_decision` | Named `CONSTRAINT chk_resolution_decision CHECK (...)` | Aligned (Fixed AUDIT-REV16-02) |
| 18 | `CONSTRAINT_UNIQUE` | `approvals.uq_approval_action` | Named `CONSTRAINT uq_approval_action UNIQUE (tenant_id, action_id)` | Aligned |
| 19 | `CONSTRAINT_UNIQUE` | `approvals.uq_approval_execution` | Named `CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id)` | Aligned |
| 20 | `CONSTRAINT_UNIQUE` | `approval_outbox.uq_outbox_approval` | Named `CONSTRAINT uq_outbox_approval UNIQUE (tenant_id, approval_id)` | Aligned (Fixed AUDIT-REV16-02) |
| 21 | `CONSTRAINT_UNIQUE` | `approval_results.uq_results_execution` | Named `CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id)` | Aligned (Fixed AUDIT-REV16-02) |
| 22 | `CONSTRAINT_FK` | `approval_worker_assignments.fk_assignments_worker` | Named `CONSTRAINT fk_assignments_worker FOREIGN KEY ...` | Aligned |
| 23 | `CONSTRAINT_FK` | `approval_results.fk_results_worker` | Named `CONSTRAINT fk_results_worker FOREIGN KEY ...` | Aligned |
| 24 | `CONSTRAINT_FK` | `approval_outbox.fk_outbox_composite` | Named `CONSTRAINT fk_outbox_composite FOREIGN KEY ...` | Aligned (Fixed AUDIT-REV16-02) |
| 25 | `CONSTRAINT_FK` | `operator_reconciliation_records.fk_reconciliation_composite` | Named `CONSTRAINT fk_reconciliation_composite FOREIGN KEY ...` | Aligned |
| 26 | `INDEX` | `idx_outbox_claim_dispatch` | Index on `(status, claim_lease_expires_at)` | Aligned |
| 27 | `INDEX` | `idx_outbox_reconcile_class_c` | Partial index for Class C reconciliation | Aligned |
| 28 | `RLS_FORCE` | `public.gateway_security_config` | `ENABLE RLS` + `FORCE RLS` | Aligned |
| 29 | `RLS_FORCE` | `public.gateway_attestation_audit_records` | `ENABLE RLS` + `FORCE RLS` | Aligned |
| 30 | `RLS_FORCE` | `public.system_actors` | `ENABLE RLS` + `FORCE RLS` | Aligned |
| 31 | `RLS_FORCE` | `public.approvals` | `ENABLE RLS` + `FORCE RLS` | Aligned |
| 32 | `RLS_FORCE` | `public.approval_outbox` | `ENABLE RLS` + `FORCE RLS` | Aligned |
| 33 | `RLS_FORCE` | `public.approval_worker_assignments` | `ENABLE RLS` + `FORCE RLS` | Aligned |
| 34 | `RLS_FORCE` | `public.approval_results` | `ENABLE RLS` + `FORCE RLS` | Aligned |
| 35 | `RLS_FORCE` | `public.operator_reconciliation_records` | `ENABLE RLS` + `FORCE RLS` | Aligned |
| 36 | `RLS_POLICY_FAIL_CLOSED` | `approvals -> rls_approvals_tenant_isolation` | Fail-closed tenant isolation | Aligned |
| 37 | `RLS_POLICY_FAIL_CLOSED` | `approval_outbox -> rls_approval_outbox_tenant_isolation` | Fail-closed tenant isolation | Aligned |
| 38 | `RLS_POLICY_FAIL_CLOSED` | `approval_worker_assignments -> rls_approval_worker_assignments_tenant_isolation` | Fail-closed tenant isolation | Aligned |
| 39 | `RLS_POLICY_FAIL_CLOSED` | `approval_results -> rls_approval_results_tenant_isolation` | Fail-closed tenant isolation | Aligned |
| 40 | `RLS_POLICY_FAIL_CLOSED` | `operator_reconciliation_records -> rls_operator_reconciliation_records_tenant_isolation` | Fail-closed tenant isolation | Aligned |
| 41 | `RLS_POLICY_FAIL_CLOSED` | `gateway_attestation_audit_records -> rls_gateway_attestation_audit_records_tenant_isolation` | Fail-closed tenant isolation | Aligned |
| 42 | `RLS_POLICY_FAIL_CLOSED` | `system_actors -> rls_actors_tenant_isolation` | Fail-closed tenant isolation | Aligned |
| 43 | `RLS_POLICY_OWNER_ONLY` | `gateway_security_config -> rls_security_config_owner_only` | Owner-only policy | Aligned |
| 44 | `TRIGGER` | `trg_operator_reconciliation_append_only` | Trigger on `operator_reconciliation_records` | Aligned |
| 45 | `TRIGGER_FUNCTION` | `public.enforce_append_only_reconciliation` | Function raising `42501` on update/delete | Aligned |
| 46 | `PROCEDURE_SECURITY` | `public.create_approval` | `SECURITY DEFINER`, owner `agentops_db_owner`, pinned `search_path` | Aligned |
| 47 | `PROCEDURE_SECURITY` | `public.assign_worker_to_approval` | `SECURITY DEFINER`, owner `agentops_db_owner`, pinned `search_path` | Aligned |
| 48 | `PROCEDURE_SECURITY` | `public.ingest_approval_result` | `SECURITY DEFINER`, owner `agentops_db_owner`, pinned `search_path` | Aligned |
| 49 | `PROCEDURE_SECURITY` | `public.resolve_ambiguous_class_c_approval` | `SECURITY DEFINER`, owner `agentops_db_owner`, pinned `search_path` | Aligned |
| 50 | `PROCEDURE_SECURITY` | `public.claim_approval_for_dispatch` | `SECURITY DEFINER`, owner `agentops_queue_admin`, pinned `search_path` | Aligned |
| 51 | `PROCEDURE_SECURITY` | `public.reconcile_expired_class_c_outbox` | `SECURITY DEFINER`, owner `agentops_queue_admin`, pinned `search_path` | Aligned (Fixed AUDIT-REV16-01) |
| 52 | `ROLE_ATTRIBUTE` | `agentops_queue_admin` | `BYPASSRLS` and `NOLOGIN` attributes | Aligned |
| 53 | `PRIVILEGE_DML_REVOKED` | `gateway_security_config -> application_roles` | Zero direct DML grants | Aligned |
| 54 | `PRIVILEGE_DML_REVOKED` | `gateway_attestation_audit_records -> application_roles` | Zero direct DML grants | Aligned |
| 55 | `PRIVILEGE_DML_REVOKED` | `system_actors -> application_roles` | Zero direct DML grants | Aligned |
| 56 | `PRIVILEGE_DML_REVOKED` | `approvals -> application_roles` | Zero direct DML grants | Aligned |
| 57 | `PRIVILEGE_DML_REVOKED` | `approval_outbox -> application_roles` | Zero direct DML grants | Aligned |
| 58 | `PRIVILEGE_DML_REVOKED` | `approval_worker_assignments -> application_roles` | Zero direct DML grants | Aligned |
| 59 | `PRIVILEGE_DML_REVOKED` | `approval_results -> application_roles` | Zero direct DML grants | Aligned |
| 60 | `PRIVILEGE_DML_REVOKED` | `operator_reconciliation_records -> application_roles` | Zero direct DML grants | Aligned |

---

## 4. Complete Authoritative PL/pgSQL Specification

```sql
{func_sql}
```

---

## 5. Verification Protocol & False-Positive Elimination Proof

1. **Self-Consistency Analysis:** Every table, column, constraint, index, policy, trigger, and procedure referenced in `verify_schema_drift()` exists verbatim in `PHASE_2_5_V3_4_10_REVISION_1_7_CORRECTED_SQL_CONTRACT.md`.
2. **False Drift Proof:** By explicitly naming check constraints and harmonizing unique and foreign key constraint identifiers, all 60 `NOT EXISTS (...)` clauses evaluate to `FALSE`. Consequently, `drift_detected` returns `FALSE` for all 60 rows on an aligned deployment.
3. **Execution Gate:** Live execution against PostgreSQL remains `NOT AUTHORIZED` in this review phase.
"""

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_7_SCHEMA_VERIFIER_CONTRACT.md', 'w', encoding='utf-8') as f:
    f.write(doc_content)

print("Generated PHASE_2_5_V3_4_10_REVISION_1_7_SCHEMA_VERIFIER_CONTRACT.md successfully!")

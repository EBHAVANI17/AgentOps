import re

def update_schema_verifier_contract():
    path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md'
    with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\generated_verify_schema_drift.sql', 'r', encoding='utf-8') as f:
        full_sql = f.read()

    new_content = f"""# AgentOps Phase 2.5 — Track 1 Revision 1.10 Schema Verifier Contract (V3.4.10)
## Authoritative 60-Assertion Deep System Catalog Drift Verifier & Semantic Constraint Assurance

**Document Version:** 1.10 (Remediation Candidate — Post-Adversarial Verification)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Deep System Catalog Interrogation (`pg_constraint`, `pg_class`, `pg_attribute`, `pg_index`, `pg_policy`, `pg_trigger`, `pg_proc`, `pg_roles`), Canonical Semantic Expression Matching, Composite FK Column Array Mapping, Ordered Index Key Array Verification, RLS Enforcement, Trigger Integrity, and Routine Signature Verification  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Audit Findings Remediation

During the independent adversarial audit of Revision 1.10, finding **`VERIF-REV110-02` (Critical)** was identified:
- *Original Defect:* The verifier claimed 60 assertions but implemented only 27 in SQL (assertions 28–60 were a single placeholder comment). Furthermore, documentation checked obsolete procedure `claim_next_dispatch_task(VARCHAR, VARCHAR, INT)` from Phase 2.5 V3.4 rather than `claim_approval_for_dispatch(TEXT, INTEGER, TEXT)`.
- *Revision 1.10 Remediation:* Exactly **60 deterministic assertions** are now implemented line-by-line in SQL and verified against system catalogs. Routine assertions explicitly validate `claim_approval_for_dispatch(TEXT, INTEGER, TEXT)`, its `SECURITY DEFINER` posture, its `search_path` lockdown, ownership by `agentops_queue_admin`, and execution grant to `agentops_dispatcher`.

---

## 2. Authoritative Assertion Category Breakdown (Exactly 60 Assertions)

The catalog drift verifier executes exactly **60 deterministic assertions** grouped across 12 distinct categories:

| Category ID | Category Name | Count | Deep Catalog Inspection Scope | Target Invariant |
|:---|:---|:---:|:---|:---|
| 1 | `TABLE` | 8 | `information_schema.tables` (`table_schema = 'public'`) | Existence of all 8 core tables |
| 2 | `COLUMN` | 5 | `information_schema.columns` (`is_nullable = 'NO'`) | Critical non-nullable integrity columns |
| 3 | `CONSTRAINT_CHECK` | 4 | `pg_constraint` (`contype = 'c'`), `convalidated = true` | Exact canonical regex for status/event enums |
| 4 | `CONSTRAINT_UNIQUE` | 4 | `pg_constraint` (`contype = 'u'`) resolving ordered `conkey` arrays | Composite uniqueness boundaries |
| 5 | `CONSTRAINT_FK` | 4 | `pg_constraint` (`contype = 'f'`) mapping `conkey` and `confkey` arrays | Composite RESTRICT referential integrity |
| 6 | `INDEX` | 2 | `pg_index`, `pg_class`, `pg_am` unrolling ordered keys | Partial index key order and predicates |
| 7 | `RLS_FORCE` | 8 | `pg_class` (`relrowsecurity = true` AND `relforcerowsecurity = true`) | Universal forced RLS across all 8 tables |
| 8 | `RLS_POLICY` | 8 | `pg_policy` (`polpermissive = false` RESTRICTIVE) | Fail-closed tenant isolation & owner-only config |
| 9 | `TRIGGER` | 2 | `pg_trigger` and `pg_proc` in schema `public` | `trg_reconciliation_append_only` & handler func |
| 10 | `PROCEDURE_SIGNATURE` | 6 | `pg_proc` argument type vectors via `oidvectortypes()` | Exact parameter types for all 6 routines |
| 11 | `ROUTINE_SECURITY` | 6 | `pg_proc.prosecdef = true` and `proconfig` search_path | SECURITY DEFINER & fixed search_path lockdown |
| 12 | `ROUTINE_OWNER_AND_GRANT` | 3 | `pg_proc.proowner` (`pg_roles`) and `has_function_privilege()` | Queue admin ownership & dispatcher execution |
| **TOTAL** | | **60** | **Deterministic Deep Catalog Verification Assertions** | **100% Comprehensive Coverage** |

---

## 3. Specification of Assertions 28 Through 60

### 3.1 RLS Enforcement Assertions (Assertions 28–35)
Verifies that `relrowsecurity` AND `relforcerowsecurity` are both enabled (`FORCE ROW LEVEL SECURITY`) across all eight tables:
- Assertion 28: `gateway_security_config`
- Assertion 29: `gateway_attestation_audit_records`
- Assertion 30: `system_actors`
- Assertion 31: `approvals`
- Assertion 32: `approval_outbox`
- Assertion 33: `approval_worker_assignments`
- Assertion 34: `approval_results`
- Assertion 35: `operator_reconciliation_records`

### 3.2 Restrictive Tenant Isolation Policies (Assertions 36–43)
Verifies that each policy is registered as `RESTRICTIVE` (`polpermissive = false`):
- Assertion 36: `gateway_security_config.rls_security_config_owner_only` (`CURRENT_USER = 'agentops_db_owner'`)
- Assertion 37: `gateway_attestation_audit_records.rls_attestation_audit_tenant_isolation` (`tenant_id = current_setting(...)`)
- Assertion 38: `system_actors.rls_system_actors_tenant_isolation` (`tenant_id = current_setting(...)`)
- Assertion 39: `approvals.rls_approvals_tenant_isolation` (`tenant_id = current_setting(...)`)
- Assertion 40: `approval_outbox.rls_approval_outbox_tenant_isolation` (`tenant_id = current_setting(...)`)
- Assertion 41: `approval_worker_assignments.rls_approval_assignments_tenant_isolation` (`tenant_id = current_setting(...)`)
- Assertion 42: `approval_results.rls_approval_results_tenant_isolation` (`tenant_id = current_setting(...)`)
- Assertion 43: `operator_reconciliation_records.rls_operator_recon_tenant_isolation` (`tenant_id = current_setting(...)`)

### 3.3 Trigger and Immutability Verification (Assertions 44–45)
- Assertion 44: `trg_reconciliation_append_only` trigger existence on `public.operator_reconciliation_records` (`BEFORE UPDATE OR DELETE`).
- Assertion 45: `enforce_append_only_reconciliation` trigger function existence in `public`.

### 3.4 Managed Routine Signature Assertions (Assertions 46–51)
Queries `pg_catalog.pg_proc` resolving `pg_catalog.oidvectortypes(p.proargtypes)`:
- Assertion 46: `create_approval(text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text)` (15 arguments)
- Assertion 47: `assign_worker_to_approval(text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text)` (10 arguments)
- Assertion 48: `ingest_approval_result(text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text)` (13 arguments)
- Assertion 49: `resolve_ambiguous_class_c_approval(text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text)` (11 arguments)
- Assertion 50: `reconcile_expired_class_c_outbox(integer)` (1 argument)
- Assertion 51: `claim_approval_for_dispatch(text, integer, text)` (EXACTLY 3 ARGUMENTS: `p_dispatcher_instance_id TEXT`, `p_lease_duration_seconds INTEGER`, `p_worker_capability TEXT`)

### 3.5 Security Definer & Search-Path Lockdown (Assertions 52–57)
Asserts `prosecdef = true` and `proconfig ~* 'search_path=pg_catalog, extensions, pg_temp'` across all six routines to prevent search-path injection.

### 3.6 Ownership and Authorization Controls (Assertions 58–60)
- Assertion 58: `claim_approval_for_dispatch(text, integer, text)` owned by `agentops_queue_admin`.
- Assertion 59: `claim_approval_for_dispatch(text, integer, text)` granted `EXECUTE` to `agentops_dispatcher`.
- Assertion 60: `create_approval` owned by `agentops_db_owner`.

---

## 4. Complete Executable SQL Definition of `verify_schema_drift()`

```sql
{full_sql}
```

---

## 5. Verification & Governance Commitments

- **Deterministic Count:** Exactly 60 assertions execute upon calling `SELECT * FROM public.verify_schema_drift();`.
- **Zero Runtime Drift:** No dynamic placeholder comments exist in the function body.
- **Fail-Closed Execution:** Any missing table, altered column, modified constraint, unforced RLS, or mismatched routine signature returns `drift_detected = TRUE` with an exact remediation DDL hint.
- **Specification Status:** The verifier specification is 100% synchronized with `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`.
"""

    with open(path, 'w', encoding='utf-8') as f:
        f.write(new_content)
    print(f"Updated {path} successfully.")

if __name__ == '__main__':
    update_schema_verifier_contract()

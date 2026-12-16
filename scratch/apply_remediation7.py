# apply_remediation7.py
import re, os, hashlib

BASE_DIR = os.path.abspath("agentops-platform/docs")

def main():
    contract_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")
    mirror_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md")
    arch_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_ARCHITECTURE.md")
    matrix_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md")
    verifier_path = os.path.join(BASE_DIR, "PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md")

    # 1. Update PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md
    with open(contract_path, "r", encoding="utf-8") as f:
        contract_text = f.read()

    # Step 1a: Section 4 - Add GRANT SELECT ON public.system_actors TO agentops_queue_admin;
    old_grant = """GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;"""

    new_grant = """GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT SELECT ON public.system_actors TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;"""

    assert old_grant in contract_text, "old_grant not found in contract_text"
    contract_text = contract_text.replace(old_grant, new_grant)

    # Step 1b: Section 14 - Add Assertions 96-100 to verify_schema_drift()
    old_a95_end = """               'REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM unauthorized_roles;'::TEXT AS arem
    )"""

    new_a96_100 = """               'REVOKE ALL ON FUNCTION public.claim_approval_for_dispatch(...) FROM unauthorized_roles;'::TEXT AS arem
        UNION ALL
SELECT 96 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'claim_approval_for_dispatch.system_actors_select'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1
                   FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public'
                     AND p.proname = 'claim_approval_for_dispatch'
                     AND p.prosecdef = true
                     AND has_table_privilege(p.proowner, 'public.system_actors'::regclass, 'SELECT')
               ) AS adrift,
               'GRANT SELECT ON public.system_actors TO agentops_queue_admin;'::TEXT AS arem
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
                   OR has_table_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'UPDATE')
                   OR has_table_privilege('agentops_queue_admin', 'public.system_actors'::regclass, 'DELETE')
               ) AS adrift,
               'Ensure agentops_queue_admin does not hold unauthorized INSERT/DELETE privileges or access to unrelated tables.'::TEXT AS arem
    )"""

    assert old_a95_end in contract_text, "old_a95_end not found in contract_text"
    contract_text = contract_text.replace(old_a95_end, new_a96_100)

    # Write updated contract
    with open(contract_path, "w", encoding="utf-8") as f:
        f.write(contract_text)
    print("Updated PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md successfully.")

    # 2. Mirror byte-for-byte to PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md
    with open(mirror_path, "w", encoding="utf-8") as f:
        f.write(contract_text)
    print("Mirrored byte-for-byte to PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md.")

    # Extract the canonical 100-assertion verify_schema_drift() function from contract
    m_func100 = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", contract_text, re.DOTALL)
    assert m_func100 is not None, "verify_schema_drift() function not found in contract"
    canonical_func100 = m_func100.group(0)

    # 3. Update PHASE_2_5_V3_4_10_ARCHITECTURE.md
    with open(arch_path, "r", encoding="utf-8") as f:
        arch_text = f.read()

    # Step 3a: Section 4 grant
    assert old_grant in arch_text, "old_grant not found in arch_text"
    arch_text = arch_text.replace(old_grant, new_grant)

    # Step 3b: Section 14 verify_schema_drift() replace
    m_arch_func = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", arch_text, re.DOTALL)
    assert m_arch_func is not None, "verify_schema_drift() function not found in arch_text"
    arch_text = arch_text[:m_arch_func.start()] + canonical_func100 + arch_text[m_arch_func.end():]

    with open(arch_path, "w", encoding="utf-8") as f:
        f.write(arch_text)
    print("Updated PHASE_2_5_V3_4_10_ARCHITECTURE.md with grant and canonical 100-assertion verifier.")

    # 4. Update PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md
    with open(verifier_path, "r", encoding="utf-8") as f:
        verifier_text = f.read()

    # Step 4a: Update headers & scope
    verifier_text = verifier_text.replace("Authoritative 95-Assertion", "Authoritative 100-Assertion")
    verifier_text = verifier_text.replace("Targeted Remediation 3 Candidate", "Targeted Remediation 7 Candidate")
    verifier_text = verifier_text.replace("November 19, 2026", "November 20, 2026")
    verifier_text = verifier_text.replace(
        "and Routine Signature, Ownership, Execution Grant, and Privilege Restriction Verification across all 6 Managed Routines",
        "Routine Signature, Ownership, Execution Grant, and Privilege Restriction Verification across all 6 Managed Routines, Routine Owner Base-Table Privilege Validation (AUDIT7-01), and Comprehensive Least-Privilege Table Grant Boundaries"
    )

    # Step 4b: Update Section 2 category table
    old_sec2_cat = """## 2. Authoritative Assertion Category Breakdown (Exactly 95 Assertions Across 18 Categories)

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
| **TOTAL** | | **90** | **Deterministic Deep Catalog Verification Assertions** | **100% Comprehensive Coverage across 16 Categories** |"""

    new_sec2_cat = """## 2. Authoritative Assertion Category Breakdown (Exactly 100 Assertions Across 20 Categories)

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
| 19 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | 3 | `has_table_privilege(p.proowner, table, priv)` | Effective base table access for SECURITY DEFINER routine owners: `system_actors` SELECT (AUDIT7-01), queue table access, and recon insert (Assertions 96–98) |
| 20 | `TABLE_PRIVILEGE_BOUNDARIES` | 2 | `role_table_grants` & `has_table_privilege()` | Complete revocation of table privileges from application roles and PUBLIC (99), plus strict queue_admin least-privilege boundary (100) (Assertions 99–100) |
| **TOTAL** | | **100** | **Deterministic Deep Catalog Verification Assertions** | **100% Comprehensive Coverage across 20 Categories** |"""

    assert old_sec2_cat in verifier_text, "old_sec2_cat not found in verifier_text"
    verifier_text = verifier_text.replace(old_sec2_cat, new_sec2_cat)

    # Step 4c: Add rows 96-100 to Section 3 table
    old_sec3_end = """| 95 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `claim_approval_for_dispatch.restrict_unauth` | Verifies unauthorized application roles have 0 execute rights on routine `claim_approval_for_dispatch.restrict_unauth` across all overloads. |"""

    new_sec3_end = """| 95 | `ROUTINE_RESTRICT_UNAUTHORIZED` | `claim_approval_for_dispatch.restrict_unauth` | Verifies unauthorized application roles have 0 execute rights on routine `claim_approval_for_dispatch.restrict_unauth` across all overloads. |
| 96 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | `claim_approval_for_dispatch.system_actors_select` | Verifies that the routine owner of `claim_approval_for_dispatch` (`agentops_queue_admin`) holds effective `SELECT` privilege on `public.system_actors` (AUDIT7-01). |
| 97 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | `claim_approval_for_dispatch.queue_tables_access` | Verifies that the routine owner of `claim_approval_for_dispatch` holds effective `SELECT` and `UPDATE` on `public.approval_outbox`, `public.approvals`, and `public.approval_worker_assignments`. |
| 98 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | `reconcile_expired_class_c_outbox.reconciliation_insert` | Verifies that the routine owner of `reconcile_expired_class_c_outbox` holds effective `INSERT` on `public.operator_reconciliation_records` and `SELECT`/`UPDATE` on queue tables. |
| 99 | `TABLE_PRIVILEGE_RESTRICT_UNAUTHORIZED` | `tables.restrict_application_roles` | Verifies that application roles (`agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`) and `PUBLIC` hold 0 direct table privileges across all 8 tables in schema `public`. |
| 100 | `TABLE_PRIVILEGE_LEAST_PRIVILEGE` | `queue_admin.least_privilege` | Verifies that `agentops_queue_admin` holds 0 privileges on system config, audit records, or results, and holds 0 `INSERT` or `DELETE` on approvals, outbox, assignments, or system_actors. |"""

    assert old_sec3_end in verifier_text, "old_sec3_end not found in verifier_text"
    verifier_text = verifier_text.replace(old_sec3_end, new_sec3_end)

    # Step 4d: Replace Section 4 SQL function body with canonical 100-assertion version
    m_ver_func = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", verifier_text, re.DOTALL)
    assert m_ver_func is not None, "verify_schema_drift() function not found in verifier_text"
    verifier_text = verifier_text[:m_ver_func.start()] + canonical_func100 + verifier_text[m_ver_func.end():]

    with open(verifier_path, "w", encoding="utf-8") as f:
        f.write(verifier_text)
    print("Updated PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md with 100 assertions.")

    # 5. Update PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md
    with open(matrix_path, "r", encoding="utf-8") as f:
        matrix_text = f.read()

    # Step 5a: Header metadata (AUDIT7-03)
    matrix_text = matrix_text.replace(
        "Deep Catalog Verifier Enforcement (90 Assertions)",
        "Deep Catalog Verifier Enforcement (100 Assertions)"
    )

    # Step 5b: Section 2 Table grants
    old_sec2_table = """| Table Name | Scope Classification | Owner Role | Application Roles Direct Access |
|:---|:---:|:---:|:---:|
| `public.gateway_security_config` | System-Scoped | `agentops_db_owner` | NONE (Revoked) |
| `public.gateway_attestation_audit_records` | Tenant-Scoped Audit | `agentops_db_owner` | NONE (Revoked) |
| `public.system_actors` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.approvals` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.approval_outbox` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.approval_worker_assignments` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.approval_results` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) |
| `public.operator_reconciliation_records` | Tenant-Scoped Audit | `agentops_db_owner` | NONE (Revoked) |"""

    new_sec2_table = """| Table Name | Scope Classification | Owner Role | Application Roles Direct Access | Queue Admin (`agentops_queue_admin`) Direct Access |
|:---|:---:|:---:|:---:|:---:|
| `public.gateway_security_config` | System-Scoped | `agentops_db_owner` | NONE (Revoked) | NONE (Revoked) |
| `public.gateway_attestation_audit_records` | Tenant-Scoped Audit | `agentops_db_owner` | NONE (Revoked) | NONE (Revoked) |
| `public.system_actors` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT` (AUDIT7-01, REM7) |
| `public.approvals` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE` |
| `public.approval_outbox` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE` |
| `public.approval_worker_assignments` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE` |
| `public.approval_results` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | NONE (Revoked) |
| `public.operator_reconciliation_records` | Tenant-Scoped Audit | `agentops_db_owner` | NONE (Revoked) | `INSERT` |"""

    assert old_sec2_table in matrix_text, "old_sec2_table not found in matrix_text"
    matrix_text = matrix_text.replace(old_sec2_table, new_sec2_table)

    # Step 5c: Section 6 Verifier header
    matrix_text = matrix_text.replace(
        "## 6. Deep System Catalog Verification (90 Assertions)",
        "## 6. Deep System Catalog Verification (100 Assertions)"
    )
    matrix_text = matrix_text.replace(
        "enforces the privilege and policy model with 90 deterministic assertions:",
        "enforces the privilege and policy model with 100 deterministic assertions:"
    )

    # Step 5d: Section 6 list items
    old_sec6_list = """- **Categories 13–16 (Routine Governance, Assertions 67–90):**
  - Category 13: Verifies exact ownership (`agentops_db_owner` for 4 routines, `agentops_queue_admin` for 2 routines).
  - Category 14: Verifies authorized execution grants (`agentops_runtime`, `agentops_scheduler`, `agentops_dispatcher`).
  - Category 15 (`ROUTINE_REVOKE_PUBLIC`, Assertions 79–84, AUDIT4-01): Verifies complete `PUBLIC` execution privilege revocation across all 6 routines using PostgreSQL kernel ACL analysis (`p.proacl IS NULL OR EXISTS (SELECT 1 FROM pg_catalog.aclexplode(p.proacl) WHERE grantee = 0 AND privilege_type = 'EXECUTE')`), eliminating runtime pseudo-role lookup errors and properly catching default function privileges.
  - Category 16: Verifies unauthorized role isolation (blocking `agentops_worker` from executing any routine)."""

    new_sec6_list = """- **Categories 13–18 (Routine Governance, Assertions 60–95):**
  - Category 13 (`ROUTINE_SINGLETON`, Assertions 60–65): Verifies exact routine uniqueness in `public`, detecting rogue overloads.
  - Category 14 (`ROUTINE_SECURITY`, Assertions 66–71): Verifies `SECURITY DEFINER` and fixed `search_path`.
  - Category 15 (`ROUTINE_OWNER`, Assertions 72–77): Verifies exact ownership (`agentops_db_owner` for 4 routines, `agentops_queue_admin` for 2 routines).
  - Category 16 (`ROUTINE_GRANT_EXECUTE`, Assertions 78–83): Verifies authorized execution grants (`agentops_runtime`, `agentops_scheduler`, `agentops_dispatcher`).
  - Category 17 (`ROUTINE_REVOKE_PUBLIC`, Assertions 84–89): Verifies complete `PUBLIC` execution privilege revocation across all 6 routines using PostgreSQL kernel ACL analysis (`p.proacl IS NULL OR EXISTS (SELECT 1 FROM pg_catalog.aclexplode(p.proacl) WHERE grantee = 0 AND privilege_type = 'EXECUTE')`), eliminating runtime pseudo-role lookup errors.
  - Category 18 (`ROUTINE_RESTRICT_UNAUTHORIZED`, Assertions 90–95): Verifies unauthorized role isolation across all application roles.
- **Categories 19–20 (Base-Table Privilege & Least-Privilege Verification, Assertions 96–100, AUDIT7-01, REM7):**
  - Category 19 (`ROUTINE_OWNER_TABLE_PRIVILEGE`, Assertions 96–98): Verifies that `agentops_queue_admin` holds effective `SELECT` on `public.system_actors` (Assertion 96), `SELECT, UPDATE` on queue tables (Assertion 97), and `INSERT` on reconciliation records (Assertion 98).
  - Category 20 (`TABLE_PRIVILEGE_BOUNDARIES`, Assertions 99–100): Verifies complete revocation of direct table privileges from application roles and `PUBLIC` (Assertion 99), and validates that `agentops_queue_admin` holds zero privileges on unrelated tables and zero `INSERT`/`DELETE` on core entities (Assertion 100)."""

    assert old_sec6_list in matrix_text, "old_sec6_list not found in matrix_text"
    matrix_text = matrix_text.replace(old_sec6_list, new_sec6_list)

    with open(matrix_path, "w", encoding="utf-8") as f:
        f.write(matrix_text)
    print("Updated PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md successfully.")

    print("\n--- ALL TARGET DOCUMENTS UPDATED SUCCESSFULLY ---")

if __name__ == "__main__":
    main()

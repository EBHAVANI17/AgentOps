# apply_remediation7_followup.py
import os, re, hashlib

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

    # Step 1a: Section 4 - Update grant to include UPDATE (updated_at)
    old_grant = """GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT SELECT ON public.system_actors TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;"""

    new_grant = """GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;"""

    assert old_grant in contract_text, "old_grant not found in contract_text"
    contract_text = contract_text.replace(old_grant, new_grant)

    # Step 1b: Section 14 - Update Assertion 96 and Assertion 100
    old_a96 = """SELECT 96 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'claim_approval_for_dispatch.system_actors_select'::TEXT AS aobj,
               NOT EXISTS (
                   SELECT 1
                   FROM pg_catalog.pg_proc p
                   JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                   WHERE n.nspname = 'public'
                     AND p.proname = 'claim_approval_for_dispatch'
                     AND p.prosecdef = true
                     AND has_table_privilege(p.proowner, 'public.system_actors'::regclass, 'SELECT')
               ) AS adrift,
               'GRANT SELECT ON public.system_actors TO agentops_queue_admin;'::TEXT AS arem"""

    new_a96 = """SELECT 96 AS aid, 'ROUTINE_OWNER_TABLE_PRIVILEGE'::TEXT AS atype, 'claim_approval_for_dispatch.system_actors_access'::TEXT AS aobj,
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
               'GRANT SELECT, UPDATE (updated_at) ON public.system_actors TO agentops_queue_admin;'::TEXT AS arem"""

    assert old_a96 in contract_text, "old_a96 not found in contract_text"
    contract_text = contract_text.replace(old_a96, new_a96)

    old_a100 = """SELECT 100 AS aid, 'TABLE_PRIVILEGE_LEAST_PRIVILEGE'::TEXT AS atype, 'queue_admin.least_privilege'::TEXT AS aobj,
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
               'Ensure agentops_queue_admin does not hold unauthorized INSERT/DELETE privileges or access to unrelated tables.'::TEXT AS arem"""

    new_a100 = """SELECT 100 AS aid, 'TABLE_PRIVILEGE_LEAST_PRIVILEGE'::TEXT AS atype, 'queue_admin.least_privilege'::TEXT AS aobj,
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
               'Ensure agentops_queue_admin holds only SELECT, UPDATE (updated_at) on system_actors and no unauthorized privileges.'::TEXT AS arem"""

    assert old_a100 in contract_text, "old_a100 not found in contract_text"
    contract_text = contract_text.replace(old_a100, new_a100)

    with open(contract_path, "w", encoding="utf-8") as f:
        f.write(contract_text)
    print("Updated PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md.")

    # 2. Mirror byte-for-byte to mirror file
    with open(mirror_path, "w", encoding="utf-8") as f:
        f.write(contract_text)
    print("Mirrored byte-for-byte to PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md.")

    # Extract canonical func 100
    m_func100 = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", contract_text, re.DOTALL)
    assert m_func100 is not None, "verify_schema_drift not found in contract"
    canonical_func100 = m_func100.group(0)

    # 3. Update ARCHITECTURE.md
    with open(arch_path, "r", encoding="utf-8") as f:
        arch_text = f.read()

    assert old_grant in arch_text, "old_grant not found in arch_text"
    arch_text = arch_text.replace(old_grant, new_grant)

    m_arch_func = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", arch_text, re.DOTALL)
    assert m_arch_func is not None, "verify_schema_drift not found in arch_text"
    arch_text = arch_text[:m_arch_func.start()] + canonical_func100 + arch_text[m_arch_func.end():]

    with open(arch_path, "w", encoding="utf-8") as f:
        f.write(arch_text)
    print("Updated PHASE_2_5_V3_4_10_ARCHITECTURE.md.")

    # 4. Update SCHEMA_VERIFIER_CONTRACT.md
    with open(verifier_path, "r", encoding="utf-8") as f:
        ver_text = f.read()

    # Section 2 table description for Cat 19
    ver_text = ver_text.replace(
        "Effective base table access for SECURITY DEFINER routine owners: `system_actors` SELECT (AUDIT7-01), queue table access, and recon insert (Assertions 96–98)",
        "Effective base table & column access for SECURITY DEFINER routine owners: `system_actors` SELECT and UPDATE (updated_at) (AUDIT7-01), queue table access, and recon insert (Assertions 96–98)"
    )

    # Section 3 table row 96 and row 100
    old_row96 = "| 96 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | `claim_approval_for_dispatch.system_actors_select` | Verifies that the routine owner of `claim_approval_for_dispatch` (`agentops_queue_admin`) holds effective `SELECT` privilege on `public.system_actors` (AUDIT7-01). |"
    new_row96 = "| 96 | `ROUTINE_OWNER_TABLE_PRIVILEGE` | `claim_approval_for_dispatch.system_actors_access` | Verifies that the routine owner of `claim_approval_for_dispatch` (`agentops_queue_admin`) holds effective `SELECT` and column-level `UPDATE (updated_at)` privilege on `public.system_actors` required for `SELECT ... FOR SHARE` (AUDIT7-01). |"
    assert old_row96 in ver_text, "old_row96 not found in ver_text"
    ver_text = ver_text.replace(old_row96, new_row96)

    old_row100 = "| 100 | `TABLE_PRIVILEGE_LEAST_PRIVILEGE` | `queue_admin.least_privilege` | Verifies that `agentops_queue_admin` holds 0 privileges on system config, audit records, or results, and holds 0 `INSERT` or `DELETE` on approvals, outbox, assignments, or system_actors. |"
    new_row100 = "| 100 | `TABLE_PRIVILEGE_LEAST_PRIVILEGE` | `queue_admin.least_privilege` | Verifies that `agentops_queue_admin` holds 0 privileges on system config, audit records, or results, 0 `INSERT`/`DELETE`/`TRUNCATE` on system_actors, and 0 `UPDATE` on sensitive actor columns (`status`, `actor_type`, `public_key_hex`, `assigned_tools`, `actor_id`, `tenant_id`, `created_at`). |"
    assert old_row100 in ver_text, "old_row100 not found in ver_text"
    ver_text = ver_text.replace(old_row100, new_row100)

    # Section 4 function replacement
    m_ver_func = re.search(r"CREATE OR REPLACE FUNCTION public\.verify_schema_drift\(\).*?\$\$;", ver_text, re.DOTALL)
    assert m_ver_func is not None, "verify_schema_drift not found in ver_text"
    ver_text = ver_text[:m_ver_func.start()] + canonical_func100 + ver_text[m_ver_func.end():]

    with open(verifier_path, "w", encoding="utf-8") as f:
        f.write(ver_text)
    print("Updated PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md.")

    # 5. Update PRIVILEGE_AND_RLS_MATRIX.md
    with open(matrix_path, "r", encoding="utf-8") as f:
        mat_text = f.read()

    # Section 2 table row for system_actors
    old_mat_row = "| `public.system_actors` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT` (AUDIT7-01, REM7) |"
    new_mat_row = "| `public.system_actors` | Tenant-Scoped Core | `agentops_db_owner` | NONE (Revoked) | `SELECT, UPDATE (updated_at)` (AUDIT7-01, REM7) |"
    assert old_mat_row in mat_text, "old_mat_row not found in mat_text"
    mat_text = mat_text.replace(old_mat_row, new_mat_row)

    # Section 6 description
    old_mat_cat19 = "- Category 19 (`ROUTINE_OWNER_TABLE_PRIVILEGE`, Assertions 96–98): Verifies that `agentops_queue_admin` holds effective `SELECT` on `public.system_actors` (Assertion 96), `SELECT, UPDATE` on queue tables (Assertion 97), and `INSERT` on reconciliation records (Assertion 98)."
    new_mat_cat19 = "- Category 19 (`ROUTINE_OWNER_TABLE_PRIVILEGE`, Assertions 96–98): Verifies that `agentops_queue_admin` holds effective `SELECT` and column-level `UPDATE (updated_at)` on `public.system_actors` (Assertion 96, required for `SELECT ... FOR SHARE`), `SELECT, UPDATE` on queue tables (Assertion 97), and `INSERT` on reconciliation records (Assertion 98)."
    assert old_mat_cat19 in mat_text, "old_mat_cat19 not found in mat_text"
    mat_text = mat_text.replace(old_mat_cat19, new_mat_cat19)

    old_mat_cat20 = "and validates that `agentops_queue_admin` holds zero privileges on unrelated tables and zero `INSERT`/`DELETE` on core entities (Assertion 100)."
    new_mat_cat20 = "and validates that `agentops_queue_admin` holds zero privileges on unrelated tables, zero `INSERT`/`DELETE`/`TRUNCATE` on core entities, and zero `UPDATE` on sensitive columns of `system_actors` (Assertion 100)."
    assert old_mat_cat20 in mat_text, "old_mat_cat20 not found in mat_text"
    mat_text = mat_text.replace(old_mat_cat20, new_mat_cat20)

    with open(matrix_path, "w", encoding="utf-8") as f:
        f.write(mat_text)
    print("Updated PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md.")

    print("\nAll follow-up contract updates applied successfully!")

if __name__ == "__main__":
    main()

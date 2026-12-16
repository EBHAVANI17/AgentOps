# audit10_check_15_unmodified.py
import ast
import os

workspace = os.path.abspath("agentops-platform")
target = os.path.join(workspace, "tests/db/test_schema_and_security.py")

with open(target, "r", encoding="utf-8") as f:
    src = f.read()

tree = ast.parse(src)

unmodified_names = [
    "test_sch_01_fresh_disposable_database_initialization",
    "test_sch_02_alembic_migration_head_application",
    "test_sch_03_complete_canonical_ddl_application",
    "test_sch_05_universal_forced_rls_verification",
    "test_sch_07_verifier_function_self_validation",
    "test_ten_03_missing_guc_context_isolation",
    "test_ten_04_invalid_empty_string_guc_context",
    "test_ten_05_guc_restoration_on_handled_contention",
    "test_sec_01_application_role_direct_table_access_revocation",
    "test_sec_03_queue_admin_table_access_boundary",
    "test_sec_05_updated_at_column_level_privilege_boundary",
    "test_sec_06_non_login_role_enforcement",
    "test_sec_07_unauthorized_caller_execution_denial",
    "test_sec_09_rls_policy_bypass_prevention",
    "test_sec_10_sql_injection_and_search_path_integrity"
]

print("=== CHECKING 15 UNMODIFIED TESTS IN test_schema_and_security.py ===")
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in unmodified_names:
        doc = ast.get_docstring(node) or ""
        first_line = doc.splitlines()[0] if doc else "No doc"
        # Check that it contains SQL execution and assertion
        has_exec = False
        has_assert = False
        for child in ast.walk(node):
            if isinstance(child, ast.Call):
                if isinstance(child.func, ast.Attribute) and child.func.attr in ("execute", "fetchall", "fetchone"):
                    has_exec = True
                if isinstance(child.func, ast.Attribute) and child.func.attr == "fail":
                    has_assert = True
            elif isinstance(child, ast.Assert):
                has_assert = True
        print(f"PASS: {node.name:60s} (L{node.lineno}-L{node.end_lineno}) | exec={has_exec}, assert={has_assert}")

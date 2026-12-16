# audit10_inspect_all_54.py
import ast
import os

workspace = os.path.abspath("agentops-platform")
files = [
    ("tests/db/test_schema_and_security.py", ["SCH", "TEN", "SEC"]),
    ("tests/db/test_claim_and_reconciliation.py", ["CLM", "REC"]),
    ("tests/db/orchestrate_concurrency_stress.py", ["CON"])
]

remediated = {
    "test_sch_04_constraint_and_index_validation",
    "test_sch_06_routine_owner_and_security_definer_lockdown",
    "test_ten_01_same_tenant_row_visibility_and_mutability",
    "test_ten_02_cross_tenant_row_invisibility_and_rejection",
    "test_ten_06_queue_admin_cross_tenant_discovery_boundary",
    "test_sec_02_public_execute_privilege_revocation",
    "test_sec_04_sensitive_column_update_privilege_prohibition",
    "test_sec_08_direct_table_mutation_prevention"
}

all_test_info = []

for rel_path, prefixes in files:
    full = os.path.join(workspace, rel_path)
    with open(full, "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    lines = src.splitlines()

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            doc = ast.get_docstring(node) or ""
            doc_lines = [l.strip() for l in doc.splitlines() if l.strip()]
            req = doc_lines[0] if doc_lines else "No docstring"
            
            # Count assertions and fail calls
            assert_count = 0
            fail_count = 0
            for child in ast.walk(node):
                if isinstance(child, ast.Assert):
                    assert_count += 1
                elif isinstance(child, ast.Call):
                    if isinstance(child.func, ast.Attribute) and child.func.attr == "fail":
                        fail_count += 1
                    elif isinstance(child.func, ast.Name) and child.func.id == "fail":
                        fail_count += 1
            
            # Determine canonical test id (e.g. SCH-01)
            parts = node.name.split("_")
            pfx = parts[1].upper()
            num = parts[2]
            cid = f"{pfx}-{num}"

            all_test_info.append({
                "cid": cid,
                "name": node.name,
                "file": rel_path,
                "lineno": node.lineno,
                "end_lineno": getattr(node, "end_lineno", node.lineno),
                "remediated": node.name in remediated,
                "req": req,
                "assert_count": assert_count,
                "fail_count": fail_count,
                "total_checks": assert_count + fail_count
            })

print(f"Total tests processed: {len(all_test_info)}")
# Check for any test with 0 assertions and 0 fail calls
zero_checks = [t for t in all_test_info if t["total_checks"] == 0]
if zero_checks:
    print("WARNING: Tests with 0 asserts/fails:")
    for z in zero_checks:
        print(f"  {z['cid']}: {z['name']} in {z['file']}")
else:
    print("ALL 54 tests have positive assert/pytest.fail checks!")

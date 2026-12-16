# audit10_test_inventory.py
import ast
import os

workspace = os.path.abspath("agentops-platform")
files = [
    ("tests/db/test_schema_and_security.py", "Category A (SCH), Category B (TEN), Category E (SEC)"),
    ("tests/db/test_claim_and_reconciliation.py", "Category C (CLM), Category F (REC)"),
    ("tests/db/orchestrate_concurrency_stress.py", "Category D (CON)")
]

remediated_ids = {
    "test_sch_04_constraint_and_index_validation": "SCH-04",
    "test_sch_06_routine_owner_and_security_definer_lockdown": "SCH-06",
    "test_ten_01_same_tenant_row_visibility_and_mutability": "TEN-01",
    "test_ten_02_cross_tenant_row_invisibility_and_rejection": "TEN-02",
    "test_ten_06_queue_admin_cross_tenant_discovery_boundary": "TEN-06",
    "test_sec_02_public_execute_privilege_revocation": "SEC-02",
    "test_sec_04_sensitive_column_update_privilege_prohibition": "SEC-04",
    "test_sec_08_direct_table_mutation_prevention": "SEC-08"
}

all_tests = []

for rel_path, desc in files:
    full_path = os.path.join(workspace, rel_path)
    with open(full_path, "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src)
    
    file_tests = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name.startswith("test_"):
                is_rem = node.name in remediated_ids
                file_tests.append({
                    "file": rel_path,
                    "name": node.name,
                    "lineno": node.lineno,
                    "end_lineno": getattr(node, "end_lineno", None),
                    "remediated": is_rem,
                    "test_code": remediated_ids.get(node.name, "")
                })
    all_tests.extend(file_tests)
    print(f"File: {rel_path} -> {len(file_tests)} test functions")

print(f"\nTotal test functions found: {len(all_tests)}")

# Group by category prefix
cats = {"SCH": [], "TEN": [], "CLM": [], "CON": [], "SEC": [], "REC": []}
for t in all_tests:
    n = t["name"]
    found = False
    for p in cats.keys():
        if f"_{p.lower()}_" in n:
            cats[p].append(t)
            found = True
            break
    if not found:
        print("UNMATCHED TEST:", n)

print("\nBreakdown by category:")
for p, tlist in cats.items():
    rem_count = sum(1 for t in tlist if t["remediated"])
    unmod_count = len(tlist) - rem_count
    print(f"  Category {p}: {len(tlist)} tests (Unmodified: {unmod_count}, Remediated: {rem_count})")

total_unmodified = sum(1 for t in all_tests if not t["remediated"])
total_remediated = sum(1 for t in all_tests if t["remediated"])
print(f"\nTotal Unmodified Tests: {total_unmodified}")
print(f"Total Remediated Tests: {total_remediated}")
print(f"Grand Total:            {total_unmodified + total_remediated}")

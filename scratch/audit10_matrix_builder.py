# audit10_matrix_builder.py
import os
import re

# We will verify all 8 remediated tests in test_schema_and_security.py
test_file = os.path.abspath("agentops-platform/tests/db/test_schema_and_security.py")

with open(test_file, "r", encoding="utf-8") as f:
    lines = f.readlines()

tests = [
    "test_sch_04_constraint_and_index_validation",
    "test_sch_06_routine_owner_and_security_definer_lockdown",
    "test_ten_01_same_tenant_row_visibility_and_mutability",
    "test_ten_02_cross_tenant_row_invisibility_and_rejection",
    "test_ten_06_queue_admin_cross_tenant_discovery_boundary",
    "test_sec_02_public_execute_privilege_revocation",
    "test_sec_04_sensitive_column_update_privilege_prohibition",
    "test_sec_08_direct_table_mutation_prevention"
]

print("=== 8 REMEDIATED TESTS LINE RANGES ===")
test_ranges = {}
for t in tests:
    start = -1
    for i, line in enumerate(lines):
        if line.startswith(f"def {t}(") or line.startswith(f"async def {t}("):
            start = i + 1
            break
    if start != -1:
        # find end
        end = len(lines)
        for i in range(start, len(lines)):
            if lines[i].startswith("def ") or lines[i].startswith("async def "):
                end = i
                break
        test_ranges[t] = (start, end)
        print(f"{t}: L{start}-L{end}")
    else:
        print(f"NOT FOUND: {t}")

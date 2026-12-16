# audit10_inspect_8_tests.py
import os

test_file = os.path.abspath("agentops-platform/tests/db/test_schema_and_security.py")
with open(test_file, "r", encoding="utf-8") as f:
    lines = f.readlines()

ranges = {
    "SCH-04 (test_sch_04_constraint_and_index_validation)": (228, 257),
    "SCH-06 (test_sch_06_routine_owner_and_security_definer_lockdown)": (286, 322),
    "TEN-01 (test_ten_01_same_tenant_row_visibility_and_mutability)": (347, 379),
    "TEN-02 (test_ten_02_cross_tenant_row_invisibility_and_rejection)": (380, 416),
    "TEN-06 (test_ten_06_queue_admin_cross_tenant_discovery_boundary)": (475, 499),
    "SEC-02 (test_sec_02_public_execute_privilege_revocation)": (518, 545),
    "SEC-04 (test_sec_04_sensitive_column_update_privilege_prohibition)": (568, 590),
    "SEC-08 (test_sec_08_direct_table_mutation_prevention)": (649, 699),
}

for name, (start, end) in ranges.items():
    print("=" * 80)
    print(f"{name} (L{start}-L{end})")
    print("=" * 80)
    for idx in range(start - 1, end):
        print(f"{idx+1:4d}: {lines[idx]}", end="")
    print()

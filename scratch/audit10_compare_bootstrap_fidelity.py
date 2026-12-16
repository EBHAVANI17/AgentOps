# audit10_compare_bootstrap_fidelity.py
import os
import re

workspace = os.path.abspath("agentops-platform")
bootstrap_path = os.path.join(workspace, "tests", "db", "bootstrap_test_db.py")

with open(bootstrap_path, "r", encoding="utf-8") as fp:
    b_content = fp.read()

# Extract BOOTSTRAP_ALEMBIC_BASELINE_SQL
m = re.search(r'BOOTSTRAP_ALEMBIC_BASELINE_SQL\s*=\s*"""(.*?)"""', b_content, re.DOTALL)
if not m:
    print("FAILED TO EXTRACT BOOTSTRAP_ALEMBIC_BASELINE_SQL")
    exit(1)

bootstrap_sql = m.group(1)

print("=" * 80)
print("EXTRACTED BOOTSTRAP_ALEMBIC_BASELINE_SQL (length:", len(bootstrap_sql), ")")
print("=" * 80)
print(bootstrap_sql)

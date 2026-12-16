# check_object_overlap.py
import os
import re

migration_dir = "agentops-platform/migrations/versions"
migration_tables = set()
migration_funcs = set()
migration_roles = set()

for fname in os.listdir(migration_dir):
    if fname.endswith(".py"):
        with open(os.path.join(migration_dir, fname), "r", encoding="utf-8") as f:
            content = f.read()
        tables = re.findall(r"op\.create_table\(['\"]([^'\"]+)['\"]", content)
        for t in tables:
            migration_tables.add(t)
        funcs = re.findall(r"FUNCTION\s+([a-zA-Z0-9_\.]+)", content, re.IGNORECASE)
        for fn in funcs:
            migration_funcs.add(fn)

contract_path = "agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    sql_text = f.read()

contract_tables = set(re.findall(r"CREATE TABLE\s+(?:IF NOT EXISTS\s+)?(?:public\.)?([a-zA-Z0-9_]+)", sql_text, re.IGNORECASE))
contract_funcs = set(re.findall(r"CREATE\s+(?:OR\s+REPLACE\s+)?FUNCTION\s+(?:public\.)?([a-zA-Z0-9_]+)", sql_text, re.IGNORECASE))
contract_roles = set(re.findall(r"CREATE ROLE\s+([a-zA-Z0-9_]+)", sql_text, re.IGNORECASE))

print("Alembic Migration Tables:", sorted(list(migration_tables)))
print("Alembic Migration Functions:", sorted(list(migration_funcs)))
print("\nCanonical Contract Tables:", sorted(list(contract_tables)))
print("Canonical Contract Functions:", sorted(list(contract_funcs)))
print("Canonical Contract Roles:", sorted(list(contract_roles)))

overlap_tables = migration_tables.intersection(contract_tables)
overlap_funcs = migration_funcs.intersection(contract_funcs)

print("\nOverlap Tables:", overlap_tables)
print("Overlap Functions:", overlap_funcs)

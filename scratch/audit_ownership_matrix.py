# audit_ownership_matrix.py
import re
import sys
import os

WORKSPACE_DIR = os.path.abspath("agentops-platform")
sys.path.insert(0, WORKSPACE_DIR)

with open(os.path.join(WORKSPACE_DIR, "tests/db/bootstrap_test_db.py"), "r", encoding="utf-8") as fp:
    b_content = fp.read()

m = re.search(r'BOOTSTRAP_ALEMBIC_BASELINE_SQL = """(.*?)"""', b_content, re.DOTALL)
alembic_block = m.group(1) if m else ""

from tests.db.bootstrap_test_db import extract_canonical_ddl_and_routines
canonical_sql = extract_canonical_ddl_and_routines()

alembic_tables = set(re.findall(r'CREATE TABLE (?:IF NOT EXISTS )?public\.([a-zA-Z0-9_]+)', alembic_block, re.I))
canonical_tables = set(re.findall(r'CREATE TABLE (?:IF NOT EXISTS )?public\.([a-zA-Z0-9_]+)', canonical_sql, re.I))

alembic_funcs = set(re.findall(r'CREATE (?:OR REPLACE )?FUNCTION public\.([a-zA-Z0-9_]+)', alembic_block, re.I))
canonical_funcs = set(re.findall(r'CREATE (?:OR REPLACE )?FUNCTION public\.([a-zA-Z0-9_]+)', canonical_sql, re.I))

alembic_indexes = set(re.findall(r'CREATE (?:UNIQUE )?INDEX (?:IF NOT EXISTS )?([a-zA-Z0-9_]+)', alembic_block, re.I))
canonical_indexes = set(re.findall(r'CREATE (?:UNIQUE )?INDEX (?:IF NOT EXISTS )?([a-zA-Z0-9_]+)', canonical_sql, re.I))

print("=== OBJECT OWNERSHIP ANALYSIS ===")
print("Alembic Baseline Tables:", sorted(alembic_tables))
print("Phase 2.5 Canonical Tables:", sorted(canonical_tables))
table_inter = alembic_tables.intersection(canonical_tables)
print("Table Collision:", table_inter)

print("\nAlembic Baseline Functions:", sorted(alembic_funcs))
print("Phase 2.5 Canonical Functions:", sorted(canonical_funcs))
func_inter = alembic_funcs.intersection(canonical_funcs)
print("Function Collision:", func_inter)

print("\nAlembic Baseline Indexes:", sorted(alembic_indexes))
print("Phase 2.5 Canonical Indexes:", sorted(canonical_indexes))
index_inter = alembic_indexes.intersection(canonical_indexes)
print("Index Collision:", index_inter)

assert len(table_inter) == 0, "Table collision detected!"
assert len(func_inter) == 0, "Function collision detected!"
assert len(index_inter) == 0, "Index collision detected!"
print("\nALL OBJECT SETS ARE 100% DISJOINT — ZERO COLLISION CONFIRMED!")

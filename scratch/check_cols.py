# check_cols.py
import os
import re

workspace = os.path.abspath("agentops-platform")
boot_path = os.path.join(workspace, "tests/db/bootstrap_test_db.py")
with open(boot_path, "r", encoding="utf-8") as f:
    boot = f.read()

m = re.search(r'BOOTSTRAP_ALEMBIC_BASELINE_SQL\s*=\s*"""(.*?)"""', boot, re.DOTALL)
boot_sql = m.group(1)

m1_cols = [
    ("id", "UUID", "NOT NULL", "PK"),
    ("event_type", "VARCHAR(32)", "NOT NULL"),
    ("occurred_at", "TIMESTAMPTZ", "NOT NULL"),
    ("execution_id", "VARCHAR(128)", "NOT NULL"),
    ("correlation_id", "VARCHAR(128)", "NOT NULL"),
    ("tenant_id", "VARCHAR(128)", "NOT NULL"),
    ("agent_id", "VARCHAR(128)", "NOT NULL"),
    ("tool_name", "VARCHAR(128)", "NOT NULL"),
    ("tool_version", "VARCHAR(32)", "NULL"),
    ("duration_ms", "FLOAT", "NULL"),
    ("error_code", "VARCHAR(128)", "NULL"),
    ("metadata", "JSONB", "NOT NULL")
]

for col, typ, nullab, *extra in m1_cols:
    escaped_typ = re.escape(typ)
    pattern = rf"{col}\s+{escaped_typ}"
    found = re.search(pattern, boot_sql, re.IGNORECASE)
    status = "FOUND" if found else "MISSING"
    print(f"  {col} ({typ}): {status}")

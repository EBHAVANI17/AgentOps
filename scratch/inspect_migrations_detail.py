import os
import re

mig_dir = r"agentops-platform\migrations\versions"
files = sorted([f for f in os.listdir(mig_dir) if f.endswith('.py')])

for f in files:
    path = os.path.join(mig_dir, f)
    with open(path, "r", encoding="utf-8") as handle:
        content = handle.read()
        rev = re.search(r"revision\s*=\s*['\"]([^'\"]+)['\"]", content)
        down = re.search(r"down_revision\s*=\s*['\"]([^'\"]+)['\"]", content)
        tables = re.findall(r"op\.create_table\(\s*['\"]([^'\"]+)['\"]", content)
        print(f"File: {f}")
        print(f"  revision: {rev.group(1) if rev else None}")
        print(f"  down_revision: {down.group(1) if down else None}")
        print(f"  creates tables: {tables}")
        # Look for table names in op.execute
        raw_tables = re.findall(r"CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?\s+([a-zA-Z0-9_\.]+)", content, re.IGNORECASE)
        if raw_tables:
            print(f"  raw sql tables: {raw_tables}")

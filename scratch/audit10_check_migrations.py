# audit10_check_migrations.py
import os
import glob
import re

workspace = os.path.abspath("agentops-platform")
migrations_dir = os.path.join(workspace, "migrations", "versions")
files = sorted(glob.glob(os.path.join(migrations_dir, "*.py")))

print("=== MIGRATION CHAIN ===")
migrations = []
for f in files:
    with open(f, "r", encoding="utf-8") as fp:
        c = fp.read()
    rev = re.search(r"revision:\s*str\s*=\s*['\"]([^'\"]+)['\"]", c) or re.search(r"revision\s*=\s*['\"]([^'\"]+)['\"]", c)
    down = re.search(r"down_revision:\s*Union\[[^\]]+\]\s*=\s*(None|['\"][^'\"]+['\"])", c) or re.search(r"down_revision\s*=\s*(None|['\"][^'\"]+['\"])", c)
    rev_val = rev.group(1) if rev else None
    down_val = down.group(1).strip("'\"") if down and down.group(1) != "None" else None
    migrations.append({
        "file": os.path.basename(f),
        "rev": rev_val,
        "down": down_val,
        "content": c
    })
    print(f"File: {os.path.basename(f)}")
    print(f"  revision:      {rev_val}")
    print(f"  down_revision: {down_val}")

print("\nChain ordering:")
curr = None
chain = []
# Find root
for m in migrations:
    if m["down"] is None:
        curr = m
        chain.append(curr)
        break

while curr:
    next_m = None
    for m in migrations:
        if m["down"] == curr["rev"]:
            next_m = m
            chain.append(next_m)
            break
    curr = next_m

for i, m in enumerate(chain):
    print(f"{i+1}. {m['rev']} ({m['file']}) -> down: {m['down']}")

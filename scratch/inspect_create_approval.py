import re

p = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(p, "r", encoding="utf-8") as f:
    text = f.read()

create_m = re.search(r"CREATE OR REPLACE FUNCTION public\.create_approval\(.*?END;\s*\$\$;", text, re.DOTALL)
print(f"create_approval found: {bool(create_m)}, len: {len(create_m.group(0)) if create_m else 0}")

if create_m:
    lines = create_m.group(0).splitlines()
    print(f"Total lines in create_approval: {len(lines)}")
    for i, line in enumerate(lines):
        if any(k in line for k in ["advisory", "INSERT", "EXCEPTION", "uq_approval", "CONFLICTING"]):
            print(f"{i+1:3d}: {line}")

import re

p = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(p, "r", encoding="utf-8") as f:
    text = f.read()

create_m = re.search(r"CREATE OR REPLACE FUNCTION public\.create_approval\(.*?END;\s*\$\$;", text, re.DOTALL)

if create_m:
    lines = create_m.group(0).splitlines()
    for i, line in enumerate(lines[140:260], start=141):
        print(f"{i:3d}: {line}")

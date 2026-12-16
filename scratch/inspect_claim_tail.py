import re

p = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(p, "r", encoding="utf-8") as f:
    text = f.read()

claim_m = re.search(r"CREATE OR REPLACE FUNCTION public\.claim_approval_for_dispatch\(.*?END;\s*\$\$;", text, re.DOTALL)

if claim_m:
    print("\n--- claim_approval_for_dispatch lines 161 to end ---")
    lines = claim_m.group(0).splitlines()
    for i, line in enumerate(lines[160:], start=161):
        print(f"{i:3d}: {line}")

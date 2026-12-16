import re

p = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(p, "r", encoding="utf-8") as f:
    text = f.read()

funcs = re.findall(r"CREATE (?:OR REPLACE )?FUNCTION ([a-zA-Z0-9_\.]+)", text)
print(f"Total functions declared in CORRECTED_SQL_CONTRACT.md: {len(funcs)}")
for fn in funcs:
    print("  ", fn)

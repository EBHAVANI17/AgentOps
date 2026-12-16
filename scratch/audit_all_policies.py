import re

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

policies = re.findall(r'CREATE POLICY[\s\S]*?;', text)
print(f"Total CREATE POLICY statements found: {len(policies)}")
for idx, p in enumerate(policies, 1):
    # check if AS RESTRICTIVE or AS PERMISSIVE
    mode = "PERMISSIVE"
    if "AS RESTRICTIVE" in p:
        mode = "RESTRICTIVE"
    print(f"\n--- Policy {idx} [{mode}] ---")
    lines = [line.strip() for line in p.strip().splitlines() if line.strip()]
    for l in lines[:5]:
        print("  ", l)

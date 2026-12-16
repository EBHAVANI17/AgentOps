import os, re

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Find all REVOKE statements in the contract
revokes = re.findall(r'REVOKE\s+[\s\S]*?;', text)
print(f"Total REVOKE statements in contract: {len(revokes)}")
for r in revokes:
    print(r.strip())
    print("-" * 40)

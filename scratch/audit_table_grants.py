import os, re

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Search for GRANT ... ON TABLE / public.
grants = re.findall(r'GRANT\s+([\s\S]*?)\s+ON\s+(?:TABLE\s+)?([^\s]+)\s+TO\s+([^\s;]+);', text)
print(f"Found {len(grants)} table grants in contract:")
for privs, obj, roles in grants:
    if any(t in obj for t in ['approvals', 'outbox', 'assignments', 'results', 'recon', 'actor', 'config', 'audit']):
        print(f"GRANT {privs.strip()} ON {obj} TO {roles};")

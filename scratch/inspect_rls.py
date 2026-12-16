contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
rls_policies = re.findall(r'CREATE POLICY[\s\S]*?;', text)
print(f"Found {len(rls_policies)} policies:")
for p in rls_policies:
    print("---")
    print(p.strip())

rls_enables = re.findall(r'ALTER TABLE[^\n;]*?ENABLE ROW LEVEL SECURITY;', text)
print("\n=== ENABLE RLS ===")
for e in rls_enables:
    print(" ", e.strip())

rls_forces = re.findall(r'ALTER TABLE[^\n;]*?FORCE ROW LEVEL SECURITY;', text)
print("\n=== FORCE RLS ===")
for f in rls_forces:
    print(" ", f.strip())

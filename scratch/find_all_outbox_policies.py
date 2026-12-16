contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
matches = re.findall(r'.{0,50}(?:rls_outbox_tenant_isolation|rls_approval_outbox_tenant_isolation).{0,50}', text)
for m in matches:
    print(m)

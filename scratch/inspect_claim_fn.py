contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
m = re.search(r'CREATE OR REPLACE FUNCTION public\.claim_approval_for_dispatch[\s\S]*?\$\$ LANGUAGE plpgsql;', text)
if m:
    print(m.group(0))
else:
    print("Not found")

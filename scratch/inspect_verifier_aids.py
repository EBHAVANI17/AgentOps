contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift[\s\S]*?\$\$ LANGUAGE plpgsql;', text)
if m:
    verifier_sql = m.group(0)
    print("Found verifier_sql, length:", len(verifier_sql))
    # find all SELECT \d+ AS aid
    aids = re.findall(r'SELECT\s+(\d+)\s+AS aid', verifier_sql)
    print("Found assertion IDs:", aids)
    print("Total assertion IDs found:", len(aids))
else:
    print("verifier not found")

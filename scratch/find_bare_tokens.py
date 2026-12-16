contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
verifier_m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift[\s\S]*?\$\$;', text)
v_sql = verifier_m.group(0)

# Let's inspect all lines in verify_schema_drift
for idx, l in enumerate(v_sql.splitlines(), 1):
    # search for pattern: '...'token'...'
    m = re.search(r'\'[^\']*\'\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\'', l)
    if m:
        # Check if the token is an SQL keyword like AS, UNION, ALL, etc.
        token = m.group(1).upper()
        if token not in ('AS', 'UNION', 'ALL', 'AND', 'OR', 'IS', 'NOT', 'ON', 'TEXT'):
            print(f"Suspicious bare token on line {idx}: {m.group(1)} in {l}")

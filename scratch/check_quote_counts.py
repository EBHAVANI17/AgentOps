contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
verifier_m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift[\s\S]*?\$\$;', text)
v_sql = verifier_m.group(0)
lines = v_sql.splitlines()

for idx, l in enumerate(lines, 1):
    # check if odd number of single quotes
    # ignore comments
    code_part = l.split('--')[0]
    q_count = code_part.count("'")
    if q_count % 2 != 0:
        print(f"Odd quote count at line {idx}: {repr(l)}")

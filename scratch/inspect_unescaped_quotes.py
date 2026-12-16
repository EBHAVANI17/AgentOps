contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
verifier_m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift[\s\S]*?\$\$ LANGUAGE plpgsql;', text)
if not verifier_m:
    # try other pattern
    verifier_m = re.search(r'CREATE OR REPLACE FUNCTION public\.verify_schema_drift[\s\S]*?\$\$;', text)

v_sql = verifier_m.group(0)
lines = v_sql.splitlines()
for idx, l in enumerate(lines):
    # check for ~* '...'
    regex_matches = re.findall(r'~[*\s]*\'([^\']*)\'', l)
    for rm in regex_matches:
        pass
    # check line 2441 equivalent
    if "agentops_db_owner" in l and "~*" in l:
        print(f"Line in verifier: {repr(l)}")

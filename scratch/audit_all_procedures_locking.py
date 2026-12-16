with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_7_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

import re

# Find all functions
functions = re.findall(r'CREATE OR REPLACE FUNCTION public\.([a-zA-Z0-9_]+)\((.*?)\).*?LANGUAGE plpgsql.*?AS \$\$(.*?)\$\$;', text, re.DOTALL)
print(f'Total PL/pgSQL functions found: {len(functions)}')

for name, args, body in functions:
    print(f"\n==========================================")
    print(f"Function: {name}")
    # Search for FOR UPDATE, FOR SHARE, INSERT, UPDATE, DELETE
    lines = body.split('\n')
    for i, line in enumerate(lines):
        if any(k in line.upper() for k in ['FOR UPDATE', 'FOR SHARE', 'PG_ADVISORY', 'SET_CONFIG']):
            print(f"  Line {i+1}: {line.strip()}")
        elif any(line.strip().upper().startswith(k) for k in ['INSERT INTO', 'UPDATE ', 'DELETE FROM']):
            print(f"  Line {i+1}: {line.strip()}")

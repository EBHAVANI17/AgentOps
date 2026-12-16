with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

start = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
end = text.find('$$;', start)
func_body = text[start:end]

import re
# Find all lines inside func_body that have SELECT
lines = func_body.split('\n')
for line in lines:
    if line.strip().startswith("SELECT '"):
        print(line.strip())

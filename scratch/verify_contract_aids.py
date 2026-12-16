contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
matches = re.findall(r'SELECT\s+(\d+)\s+AS aid,\s*(\'[^\']+\')(?:::TEXT)?\s+AS atype,\s*(\'[^\']+\')(?:::TEXT)?\s+AS aobj', text)
print(f"Total assertions matched in contract: {len(matches)}")
aids = [int(m[0]) for m in matches]
assert aids == list(range(1, 82)), f"Assertion IDs mismatch: {aids}"
print(f"Assertion IDs are strictly contiguous from 1 to {len(aids)}!")

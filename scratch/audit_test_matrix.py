with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_7_TEST_MATRIX.md', 'r', encoding='utf-8') as f:
    text = f.read()

import re

# Match table rows
rows = re.findall(r'\|\s*\d+\s*\|\s*`([^`]+)`\s*\|\s*`([^`]+)`\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|\s*(.*?)\s*\|', text)
print(f"Total rows in test matrix: {len(rows)}")

canonical_ids = set()
execution_aliases = set()
executed_count = 0
blocked_count = 0

for r in rows:
    cid, alias, comp, harness, status = r
    canonical_ids.add(cid)
    execution_aliases.add(alias)
    if 'EXECUTED' in status:
        executed_count += 1
    elif 'BLOCKED' in status:
        blocked_count += 1

print(f"Unique Canonical IDs: {len(canonical_ids)}")
print(f"Unique Execution Aliases: {len(execution_aliases)}")
print(f"Executed Status Count: {executed_count}")
print(f"Blocked Status Count: {blocked_count}")

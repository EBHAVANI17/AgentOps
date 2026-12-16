doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
matches = re.findall(r'.{0,30}\text.{0,30}', text)
print(f"Matches for text in lock matrix: {len(matches)}")
for m in matches[:10]:
    print(repr(m))

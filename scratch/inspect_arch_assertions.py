doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
matches = re.findall(r'.{0,50}(?:60|assertion|verifier|drift).{0,50}', text, re.IGNORECASE)
for m in matches[:15]:
    print(repr(m))

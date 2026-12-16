doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    text = f.read()

import re
matches = re.findall(r'## .*', text)
for m in matches:
    print(m)

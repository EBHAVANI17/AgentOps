doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i in range(len(lines)):
    if '## 7. Scope-Bounded Operational Envelope for Eventual Progress' in lines[i]:
        for j in range(i, min(len(lines), i+80)):
            print(f"{j+1}: {lines[j]}", end='')
        break

doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

for idx, line in enumerate(lines):
    if line.startswith('## 7.'):
        print(f"Line {idx+1}: {line}")
        for j in range(idx, min(len(lines), idx+60)):
            print(f"{j+1}: {lines[j]}", end='')
        break

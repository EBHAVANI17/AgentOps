doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

for idx, line in enumerate(lines):
    if '## 14.' in line:
        for j in range(idx, min(len(lines), idx+40)):
            print(f"{j+1}: {lines[j]}", end='')
        break

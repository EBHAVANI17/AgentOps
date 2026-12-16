arch_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
with open(arch_path, 'r', encoding='utf-8') as f:
    text = f.read()

pos = 0
for i in range(8):
    pos = text.find('AS RESTRICTIVE FOR ALL TO PUBLIC', pos)
    print(f"Occurrence {i+1} at index {pos}:")
    print(text[max(0, pos-100):min(len(text), pos+150)])
    print("-" * 50)
    pos += 1

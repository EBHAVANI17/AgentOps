arch_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
with open(arch_path, 'r', encoding='utf-8') as f:
    text = f.read()

print("Architecture length:", len(text))
for line in text.splitlines():
    if 'RESTRICTIVE' in line or 'polpermissive' in line or 'AS PERMISSIVE' in line or 'Option 2' in line:
        print(line)

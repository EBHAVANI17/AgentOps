p = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'
with open(p, 'r', encoding='utf-8') as f:
    t = f.read()

for line in t.splitlines():
    if 'RESTRICTIVE' in line or 'policy' in line.lower() or 'rls' in line.lower():
        print(line)

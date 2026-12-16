import os

p = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'
if os.path.exists(p):
    with open(p, 'r', encoding='utf-8') as f:
        t = f.read()
    print("Found PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md, length:", len(t))
    print("Contains RESTRICTIVE:", 'RESTRICTIVE' in t)
    print("Contains PERMISSIVE:", 'PERMISSIVE' in t)
else:
    print("File does not exist")

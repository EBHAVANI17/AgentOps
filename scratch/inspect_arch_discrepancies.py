p = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
with open(p, 'r', encoding='utf-8') as f:
    text = f.read()

lines = text.splitlines()
for i, l in enumerate(lines):
    if 'AS RESTRICTIVE' in l or 'reconcile_expired_class_c_outbox' in l and 'GRANT' in l:
        print(f"Line {i+1}: {l}")

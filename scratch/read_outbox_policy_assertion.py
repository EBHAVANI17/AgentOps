contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i in range(2500, 2660):
    if 'approval_outbox' in lines[i]:
        for j in range(max(0, i-2), min(len(lines), i+12)):
            print(f"{j+1}: {lines[j]}", end='')
        break

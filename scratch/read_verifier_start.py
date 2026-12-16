contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i in range(2088, 2160):
    print(f"{i+1}: {lines[i]}", end='')

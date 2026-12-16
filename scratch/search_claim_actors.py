contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    lines = f.readlines()

for i in range(1780, 2085):
    if 'system_actors' in lines[i]:
        print(f"Line {i+1}: {lines[i]}")
print("Done checking lines 1781-2085")

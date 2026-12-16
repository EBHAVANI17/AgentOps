contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

s4_start = text.find('## 4. Exhaustive Privilege Revocation')
s5_end = text.find('## 6. Row-Level Security')
print(text[s4_start:s5_end])

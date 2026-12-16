contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

s55 = text.find('CREATE TABLE IF NOT EXISTS public.approval_outbox')
s56 = text.find('CREATE TABLE IF NOT EXISTS public.approval_worker_assignments')
print(text[s55:s56])

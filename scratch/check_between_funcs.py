contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Check lines between end of create_approval and start of assign_worker_to_approval
start = text.find('CREATE OR REPLACE FUNCTION public.create_approval(')
end = text.find('CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(')
print("Between create_approval and assign_worker_to_approval:")
print(text[start+300:end])

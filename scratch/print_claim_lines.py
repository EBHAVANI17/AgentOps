contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

start = text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
end = text.find('$$;', start + 200) + 3
claim_sql = text[start:end]

lines = claim_sql.splitlines()
for i in range(120, 275):
    if i < len(lines):
        print(f"{i+1:3d}: {lines[i]}")

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

start = text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
end = text.find('$$;', start + 200) + 3
claim_sql = text[start:end]

lines = claim_sql.splitlines()
print(f"Total lines in claim function: {len(lines)}")
for i, l in enumerate(lines):
    if any(k in l for k in ['set_config', 'RETURN', 'EXCEPTION', 'ROLLBACK', 'BEGIN', 'LOOP', 'EXIT']):
        print(f"{i+1:3d}: {l}")

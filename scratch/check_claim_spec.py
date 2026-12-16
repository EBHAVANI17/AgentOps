with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    contract_text = f.read()

start = contract_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
end = contract_text.find('$$;', start + 200) + 3
claim_sql = contract_text[start:end]

print("Claim SQL length:", len(claim_sql))
print("Occurrences of set_config in claim_sql:", claim_sql.count('set_config'))
for line in claim_sql.splitlines():
    if 'set_config' in line:
        print("   ", line.strip())

spec_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md'
with open(spec_path, 'r', encoding='utf-8') as f:
    spec_text = f.read()

spec_start = spec_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
spec_end = spec_text.find('$$;', spec_start + 200) + 3

print("Spec Claim SQL length:", spec_end - spec_start)
print("Occurrences of set_config in spec:", spec_text[spec_start:spec_end].count('set_config'))

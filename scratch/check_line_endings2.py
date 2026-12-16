with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

idx = text.find('rls_approvals_tenant_isolation')
print(repr(text[idx+50:idx+150]))

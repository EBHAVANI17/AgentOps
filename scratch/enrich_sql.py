import os

sql_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
arch_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'

comment_to_add = """    -- 1. Authorization & Policy Evidence Check (REV12-03)
    -- create_approval does NOT assume unvetted approval: p_execution_binding_digest cryptographically
    -- binds the authorization policy decision ('APPROVED'), tool contract, arguments, and approver principal.
    -- The Gateway TCB validates affirmative authorization evidence BEFORE issuing the AGENTOPS-CREATE-APPROVAL-V1 attestation."""

for path in [sql_path, arch_path]:
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()

    old_auth = """    -- 1. Authorization Check
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN"""

    new_auth = comment_to_add + "\n    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN"

    if old_auth in text:
        text = text.replace(old_auth, new_auth)
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text)
        print(f'Updated {os.path.basename(path)}')

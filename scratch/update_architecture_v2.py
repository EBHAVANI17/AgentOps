import os, re
from generate_81_assertions_v2 import generate_assertions_sql_v2

arch_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'

with open(contract_path, 'r', encoding='utf-8') as f:
    contract_text = f.read()

with open(arch_path, 'r', encoding='utf-8') as f:
    arch_text = f.read()

# 1. Extract Section 6 from contract_text
sec6_start = contract_text.find('-- 6.2 System-Scoped Table: gateway_security_config')
sec6_end = contract_text.find('## 7. Cryptographic Helpers', sec6_start)
sec6_sql = contract_text[sec6_start:sec6_end].strip()

# Find Section 6 in arch_text
arch_sec6_start = arch_text.find('-- 6.2 System-Scoped Table: gateway_security_config')
arch_sec6_end = arch_text.find('## 7. Cryptographic Helpers', arch_sec6_start)

if arch_sec6_start != -1 and arch_sec6_end != -1:
    arch_text = arch_text[:arch_sec6_start] + sec6_sql + '\n\n' + arch_text[arch_sec6_end:]
    print("Updated Section 6 in Architecture")

# 2. Extract claim_approval_for_dispatch from contract_text
claim_start = contract_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
claim_end = contract_text.find('$$;', claim_start + 200) + 3
claim_sql = contract_text[claim_start:claim_end]

arch_claim_start = arch_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
if arch_claim_start != -1:
    arch_claim_end = arch_text.find('$$;', arch_claim_start + 200) + 3
    arch_text = arch_text[:arch_claim_start] + claim_sql + arch_text[arch_claim_end:]
    print("Updated claim_approval_for_dispatch in Architecture")

# 3. Update reconcile_expired_class_c_outbox grant in Architecture
old_grant = "GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler, agentops_dispatcher, agentops_runtime;"
new_grant = "GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler;"
arch_text = arch_text.replace(old_grant, new_grant)

# 4. Extract verify_schema_drift from contract_text
verifier_sql = generate_assertions_sql_v2()
arch_v_start = arch_text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
if arch_v_start != -1:
    arch_v_end = arch_text.find('$$;', arch_v_start + 200) + 3
    arch_text = arch_text[:arch_v_start] + verifier_sql + arch_text[arch_v_end:]
    print("Updated verify_schema_drift in Architecture")

# Update any occurrences of RESTRICTIVE in architecture description
arch_text = arch_text.replace(
    "declared AS RESTRICTIVE",
    "declared AS PERMISSIVE (Option 2)"
)

with open(arch_path, 'w', encoding='utf-8') as f:
    f.write(arch_text)

print("Updated PHASE_2_5_V3_4_10_ARCHITECTURE.md successfully!")

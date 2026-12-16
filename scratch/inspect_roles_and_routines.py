import os, re

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Let's inspect the roles defined in the contract
roles_section = re.findall(r'DO \$\$[\s\S]*?BEGIN[\s\S]*?IF NOT EXISTS \(SELECT 1 FROM pg_roles[\s\S]*?\$\$ LANGUAGE plpgsql;', text)
print("=== ROLES SECTION ===")
for r in roles_section:
    print(r[:500])

# Let's inspect the 6 managed routines and their owner / grant statements
routines = [
    'create_approval',
    'assign_worker_to_approval',
    'ingest_approval_result',
    'resolve_ambiguous_class_c_approval',
    'reconcile_expired_class_c_outbox',
    'claim_approval_for_dispatch'
]

print("\n=== ROUTINE STATEMENTS ===")
for r in routines:
    matches = re.findall(rf'((?:ALTER|GRANT|REVOKE)[^\n;]*?{r}[^\n;]*?;)', text, re.IGNORECASE)
    print(f"--- Routine {r} ---")
    for m in matches:
        print(" ", m.strip())

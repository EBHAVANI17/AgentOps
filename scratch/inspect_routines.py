import os, re

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
with open(contract_path, 'r', encoding='utf-8') as f:
    text = f.read()

routines = [
    'create_approval',
    'assign_worker_to_approval',
    'ingest_approval_result',
    'resolve_ambiguous_class_c_approval',
    'reconcile_expired_class_c_outbox',
    'claim_approval_for_dispatch'
]

print("=== ROUTINE INSPECTION ===")
for r in routines:
    print(f"\n--- Routine: {r} ---")
    # Find definition
    m = re.search(rf'CREATE OR REPLACE FUNCTION public\.{r}\(([\s\S]*?)\)[\s\S]*?LANGUAGE plpgsql\s+SECURITY DEFINER\s+SET search_path = ([^\s]+)\s+AS \$\$([\s\S]*?)\$\$', text)
    if m:
        params, sp, body = m.group(1).strip(), m.group(2).strip(), m.group(3)
        print(f"Parameters: {params[:80]}...")
        print(f"search_path: {sp}")
        
        # Check guards in body
        guards = [line.strip() for line in body.splitlines() if 'SESSION_USER' in line or 'CURRENT_USER' in line]
        print(f"Identity Guards: {guards}")
        
        # Find owner and grants
        owner_m = re.search(rf'ALTER FUNCTION public\.{r}\([\s\S]*?\) OWNER TO ([^\s;]+);', text)
        owner = owner_m.group(1) if owner_m else 'UNKNOWN'
        print(f"Owner: {owner}")
        
        grant_m = re.search(rf'GRANT EXECUTE ON FUNCTION public\.{r}\([\s\S]*?\) TO ([^\s;]+);', text)
        grant = grant_m.group(1) if grant_m else 'UNKNOWN'
        print(f"Grant: {grant}")
    else:
        print("FAILED TO MATCH DEFINITION!")

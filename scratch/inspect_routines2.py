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
    start = text.find(f'CREATE OR REPLACE FUNCTION public.{r}(')
    if start != -1:
        end = text.find('$$;', start + 100) + 3
        fn_text = text[start:end]
        
        # Check SECURITY DEFINER and search_path
        secdef = 'SECURITY DEFINER' in fn_text
        sp_m = re.search(r'search_path\s*=\s*([^,\n]+(?:,\s*[^,\n]+)*)', fn_text)
        sp = sp_m.group(0) if sp_m else 'NONE'
        print(f"SECURITY DEFINER: {secdef}, {sp}")
        
        # Identity guards
        guards = [line.strip() for line in fn_text.splitlines() if 'SESSION_USER' in line or 'CURRENT_USER' in line]
        print(f"Identity Guards: {guards}")
        
        # Find following lines for owner and grants
        post_text = text[end:end+600]
        owner_m = re.search(rf'ALTER FUNCTION public\.{r}\([\s\S]*?\) OWNER TO ([^\s;]+);', post_text)
        owner = owner_m.group(1) if owner_m else 'UNKNOWN'
        print(f"Owner: {owner}")
        
        grant_m = re.search(rf'GRANT EXECUTE ON FUNCTION public\.{r}\([\s\S]*?\) TO ([^;]+);', post_text)
        grant = grant_m.group(1).strip() if grant_m else 'UNKNOWN'
        print(f"Grant: {grant}")
        
        rev_m = re.search(rf'REVOKE ALL ON FUNCTION public\.{r}\([\s\S]*?\) FROM PUBLIC;', post_text)
        print(f"Revoke from PUBLIC: {bool(rev_m)}")
    else:
        print("NOT FOUND IN CONTRACT!")

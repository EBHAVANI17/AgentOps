import re

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

routines = [
    'create_approval',
    'assign_worker_to_approval',
    'ingest_approval_result',
    'reconcile_expired_class_c_outbox',
    'resolve_ambiguous_class_c_approval',
    'claim_approval_for_dispatch'
]

print("=== ROUTINE INVENTORY & PRIVILEGES ===")
for r in routines:
    pattern = rf"CREATE OR REPLACE FUNCTION public\.{r}\(([\s\S]*?)\)\s*RETURNS\s+([\s\S]*?)\s+LANGUAGE\s+plpgsql\s+SECURITY\s+DEFINER"
    m = re.search(pattern, text)
    if m:
        args = m.group(1).strip().replace('\n', ' ')
        ret = m.group(2).strip().replace('\n', ' ')
        print(f"\nFunction: public.{r}")
        print(f"  Args: {args}")
        print(f"  Returns: {ret}")
    else:
        print(f"\nFunction public.{r} NOT MATCHED with pattern")
    
    # Check GRANT, REVOKE, ALTER OWNER
    grants = [l.strip() for l in text.splitlines() if f"FUNCTION public.{r}" in l and "GRANT" in l]
    revokes = [l.strip() for l in text.splitlines() if f"FUNCTION public.{r}" in l and "REVOKE" in l]
    owners = [l.strip() for l in text.splitlines() if f"FUNCTION public.{r}" in l and "OWNER TO" in l]
    print(f"  Grants: {grants}")
    print(f"  Revokes: {revokes}")
    print(f"  Owners: {owners}")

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

for r in routines:
    start = text.find(f'CREATE OR REPLACE FUNCTION public.{r}(')
    end = text.find('$$;', start + 100) + 3
    fn_text = text[start:end]
    has_set_config = 'set_config' in fn_text
    print(f"Routine {r}: contains 'set_config'? {has_set_config}")
    if has_set_config:
        for l in fn_text.splitlines():
            if 'set_config' in l:
                print(f"   {l.strip()}")

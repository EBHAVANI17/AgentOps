with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

def trace_routine(name):
    print(f"\n==========================================")
    print(f"TRACING ROUTINE: {name}")
    print(f"==========================================")
    start = text.find(f"CREATE OR REPLACE FUNCTION public.{name}")
    end = text.find("CREATE OR REPLACE FUNCTION", start + 50)
    if end == -1: end = text.find("## 14.", start)
    body = text[start:end]
    
    lines = body.splitlines()
    for i, l in enumerate(lines):
        if any(k in l for k in ['set_config', 'RETURN', 'EXCEPTION', 'BEGIN', 'LOOP', 'RAISE EXCEPTION']):
            print(f"L{i+1:3d}: {l}")

trace_routine('claim_approval_for_dispatch')
trace_routine('reconcile_expired_class_c_outbox')

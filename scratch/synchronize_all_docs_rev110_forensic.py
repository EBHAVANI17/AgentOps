# Synchronize all documents with forensic corrections
import os

docs_dir = os.path.join('agentops-platform', 'docs')

# Read corrected function from CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md
with open(os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md'), 'r', encoding='utf-8') as f:
    spec_text = f.read()

c_start = spec_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
c_end = spec_text.find('END;\n$$;', c_start) + len('END;\n$$;')
new_claim_sql = spec_text[c_start:c_end]

# 1. Update PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md & PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md
for fn in ['PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md', 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md']:
    p = os.path.join(docs_dir, fn)
    with open(p, 'r', encoding='utf-8') as f:
        t = f.read()

    # Replace claim_approval_for_dispatch
    old_start = t.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
    if old_start != -1:
        old_end = t.find('END;\n$$;', old_start) + len('END;\n$$;')
        t = t[:old_start] + new_claim_sql + t[old_end:]

    # Update GRANT EXECUTE signature
    t = t.replace('GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) TO agentops_dispatcher;',
                  'GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) TO agentops_dispatcher;')
    t = t.replace('ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_db_owner;',
                  'ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_db_owner;')

    with open(p, 'w', encoding='utf-8') as f:
        f.write(t)
    print(f'Synchronized {fn}')

# 2. Update PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md
p_lock = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md')
with open(p_lock, 'r', encoding='utf-8') as f:
    t_lock = f.read()

# Update hierarchy string to reflect physical reality: L1 Config < L2 Approvals < L3 Outbox < L4 Assignments < L5 Actors < L6 Audit/Recon
old_h = r'L1:} \text{Creation Advisory Lock (pg\_advisory\_xact\_lock)} \implies \mathbf{L2:} \text{public.approvals (Parent)} \implies \mathbf{L3:} \text{public.approval\_outbox (Child Queue)} \implies \mathbf{L4:} \text{public.approval\_worker\_assignments (Fencing)} \implies \mathbf{L5:} \text{public.system\_actors (FOR SHARE)} \implies \mathbf{L6:} \text{Append Targets (Results, Audit)}'
new_h = r'L1:} \text{gateway\_security\_config (L1)} \implies \mathbf{L2:} \text{public.approvals (L2)} \implies \mathbf{L3:} \text{public.approval\_outbox (L3)} \implies \mathbf{L4:} \text{public.approval\_worker\_assignments (L4)} \implies \mathbf{L5:} \text{public.system\_actors (L5 FOR SHARE)} \implies \mathbf{L6:} \text{Append Targets (Results, Recon, Audit)}'
if old_h in t_lock:
    t_lock = t_lock.replace(old_h, new_h)

with open(p_lock, 'w', encoding='utf-8') as f:
    f.write(t_lock)
print('Synchronized LOCK_ORDER_AND_TRANSACTION_MATRIX.md')

# 3. Update PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md
p_conc = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md')
with open(p_conc, 'r', encoding='utf-8') as f:
    t_conc = f.read()

# Reconcile Tier 1 ordering narrative
t_conc = t_conc.replace('COALESCE(o.claim_lease_expires_at, o.created_at) ASC,', '')
with open(p_conc, 'w', encoding='utf-8') as f:
    f.write(t_conc)
print('Synchronized CONCURRENCY_ANALYSIS.md')

print('All documents synchronized successfully!')

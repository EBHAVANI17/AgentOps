# Apply targeted corrections to existing Revision 1.10 documents
import os

docs_dir = os.path.join('agentops-platform', 'docs')

# Read corrected function and verifier SQL from TARGETED_SQL_CORRECTIONS.md
with open(os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_SQL_CORRECTIONS.md'), 'r', encoding='utf-8') as f:
    sql_corrections_text = f.read()

# Extract claim_approval_for_dispatch SQL
c_start = sql_corrections_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
c_end = sql_corrections_text.find('END;\n$$;', c_start) + len('END;\n$$;')
new_claim_sql = sql_corrections_text[c_start:c_end]

# Extract verify_schema_drift SQL
v_start = sql_corrections_text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
v_end = sql_corrections_text.find('END;\n$$;', v_start) + len('END;\n$$;')
new_verifier_sql = sql_corrections_text[v_start:v_end]

# 1. Update PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md and PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md
for fn in ['PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md', 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md']:
    p = os.path.join(docs_dir, fn)
    with open(p, 'r', encoding='utf-8') as f:
        t = f.read()

    # Replace claim_approval_for_dispatch
    old_c_start = t.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
    if old_c_start != -1:
        old_c_end = t.find('END;\n$$;', old_c_start) + len('END;\n$$;')
        t = t[:old_c_start] + new_claim_sql + t[old_c_end:]

    # Replace verify_schema_drift
    old_v_start = t.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
    if old_v_start != -1:
        old_v_end = t.find('END;\n$$;', old_v_start) + len('END;\n$$;')
        t = t[:old_v_start] + new_verifier_sql + t[old_v_end:]

    with open(p, 'w', encoding='utf-8') as f:
        f.write(t)
    print(f'Updated {fn}')

# 2. Update PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md
p_conc = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md')
with open(p_conc, 'r', encoding='utf-8') as f:
    t_conc = f.read()

# Replace invalid alias a. references
t_conc = t_conc.replace('COALESCE(o.claim_lease_expires_at, a.created_at) ASC,', 'COALESCE(o.claim_lease_expires_at, o.created_at) ASC,')
t_conc = t_conc.replace('a.created_at ASC,', 'o.created_at ASC,')
t_conc = t_conc.replace('a.tenant_id ASC,', 'o.tenant_id ASC,')
t_conc = t_conc.replace('a.approval_id ASC', 'o.approval_id ASC')
t_conc = t_conc.replace('Four-Band Bounded-Burst Priority Policy', 'Four-Tier Strict Priority Queue with 120s Aging Promotion')
t_conc = t_conc.replace('Four-Band Bounded-Burst', 'Four-Tier Strict Priority with Aging')
t_conc = t_conc.replace('Bounded-Burst', 'Strict Priority with Aging')

# Replace raw savepoint description with PL/pgSQL subtransaction block description
t_conc = t_conc.replace('SAVEPOINT sv_dispatch_claim;', '-- PL/pgSQL native exception-block subtransaction')
t_conc = t_conc.replace('ROLLBACK TO SAVEPOINT sv_dispatch_claim;', '-- PL/pgSQL subtransaction rollback on 55P03 releases outbox lock')

with open(p_conc, 'w', encoding='utf-8') as f:
    f.write(t_conc)
print('Updated PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md')

# 3. Update PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md
p_ver = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md')
with open(p_ver, 'r', encoding='utf-8') as f:
    t_ver = f.read()

# Update Section 3.3 to include indnkeyatts vs indnatts
if 'indnkeyatts' not in t_ver:
    t_ver = t_ver.replace(
        "AND sub.cols = ARRAY['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']::name[]",
        "AND sub.indnkeyatts = 4 AND sub.indnatts = 4 AND sub.indexprs IS NULL AND sub.key_cols = ARRAY['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']::name[]"
    )
    with open(p_ver, 'w', encoding='utf-8') as f:
        f.write(t_ver)
print('Updated PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md')

print('All existing docs updated successfully!')

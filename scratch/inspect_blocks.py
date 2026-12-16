with open(r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

# Let's inspect create_approval lines around 645-725
start_ca = text.find('CREATE OR REPLACE FUNCTION public.create_approval(')
end_ca = text.find('CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(')
ca_block = text[start_ca:end_ca]
print("Found create_approval block, length:", len(ca_block))

# Let's inspect assign_worker_to_approval lines
start_awa = text.find('CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(')
end_awa = text.find('CREATE OR REPLACE FUNCTION public.ingest_approval_result(')
awa_block = text[start_awa:end_awa]
print("Found assign_worker_to_approval block, length:", len(awa_block))

# Let's inspect ingest_approval_result lines
start_iar = text.find('CREATE OR REPLACE FUNCTION public.ingest_approval_result(')
end_iar = text.find('CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(')
iar_block = text[start_iar:end_iar]
print("Found ingest_approval_result block, length:", len(iar_block))

# Let's inspect resolve_ambiguous_class_c_approval lines
start_rac = text.find('CREATE OR REPLACE FUNCTION public.resolve_ambiguous_class_c_approval(')
end_rac = text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
rac_block = text[start_rac:end_rac]
print("Found resolve_ambiguous_class_c_approval block, length:", len(rac_block))

# Let's inspect claim_approval_for_dispatch lines
start_cad = text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
end_cad = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
cad_block = text[start_cad:end_cad]
print("Found claim_approval_for_dispatch block, length:", len(cad_block))

# Let's inspect verify_schema_drift lines
start_vsd = text.find('CREATE OR REPLACE FUNCTION public.verify_schema_drift()')
end_vsd = text.find('$$;', start_vsd) + 3
vsd_block = text[start_vsd:end_vsd]
print("Found verify_schema_drift block, length:", len(vsd_block))

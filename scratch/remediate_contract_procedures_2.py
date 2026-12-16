import re

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    text = f.read()

# Update assign_worker_to_approval
# We need to swap Step 6 and Step 7, and ensure clean key validation
old_assign_m = re.search(r'CREATE OR REPLACE FUNCTION public\.assign_worker_to_approval\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_assign_m, "assign_worker_to_approval not found"
assign_text = old_assign_m.group(0)

# In assign_worker_to_approval, fix key validation
old_assign_key_sec = """    SELECT config_value INTO v_gateway_secret
    FROM public.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' || p_gateway_key_version;

    IF NOT FOUND OR v_gateway_secret IS NULL THEN
        RAISE EXCEPTION 'GATEWAY_SECURITY_CONFIG_MISSING: Secret for key % not found', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    IF NOT (v_gateway_secret ~ '^[0-9a-fA-F]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_FORMAT: Secret for key % must be exactly 64 hexadecimal characters', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    v_gateway_secret_bytes := decode(v_gateway_secret, 'hex');

    IF octet_length(v_gateway_secret_bytes) <> 32 THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_LENGTH: Secret for key % must decode to exactly 32 bytes', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;"""

# Replace in assign_text:
# Find where secret lookup happens
assign_text = re.sub(
    r"SELECT config_value INTO v_gateway_secret\s+FROM public\.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' \|\| p_gateway_key_version;.*?IF octet_length\(v_gateway_secret_bytes\) <> 32 THEN.*?END IF;",
    old_assign_key_sec,
    assign_text,
    flags=re.DOTALL
)

# Fix sequence of Step 6 and Step 7 in assign_text
old_assign_steps = """    -- 6. Insert Attestation Audit Record (NEW-10-01)
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-ASSIGN-WORKER-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, encode(extensions.digest(v_attestation_payload, 'sha256'), 'hex')
    );

    -- 7. Establish Authenticated Tenant Context for RLS (NEW-10-02)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);"""

new_assign_steps = """    -- 6. Establish Authenticated Tenant Context for RLS (AUDIT-REV13-01: Must precede tenant-scoped audit insert)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);

    -- 7. Insert Attestation Audit Record (NEW-10-01) - Executes under authenticated tenant context
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-ASSIGN-WORKER-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, encode(extensions.digest(v_attestation_payload, 'sha256'), 'hex')
    );"""

assert old_assign_steps in assign_text, "assign_worker steps not found"
assign_text = assign_text.replace(old_assign_steps, new_assign_steps)
text = text[:old_assign_m.start()] + assign_text + text[old_assign_m.end():]
print("assign_worker_to_approval updated.")

# Update ingest_approval_result
old_ingest_m = re.search(r'CREATE OR REPLACE FUNCTION public\.ingest_approval_result\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_ingest_m, "ingest_approval_result not found"
ingest_text = old_ingest_m.group(0)

ingest_text = re.sub(
    r"SELECT config_value INTO v_gateway_secret\s+FROM public\.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' \|\| p_gateway_key_version;.*?IF octet_length\(v_gateway_secret_bytes\) <> 32 THEN.*?END IF;",
    old_assign_key_sec,
    ingest_text,
    flags=re.DOTALL
)

old_ingest_steps = """    -- 6. Insert Attestation Audit Record (NEW-10-01)
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-INGEST-RESULT-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, p_result_payload_digest
    );

    -- 7. Establish Authenticated Tenant Context for RLS (NEW-10-02)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);"""

new_ingest_steps = """    -- 6. Establish Authenticated Tenant Context for RLS (AUDIT-REV13-01: Must precede tenant-scoped audit insert)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);

    -- 7. Insert Attestation Audit Record (NEW-10-01) - Executes under authenticated tenant context
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-INGEST-RESULT-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, p_result_payload_digest
    );"""

assert old_ingest_steps in ingest_text, "ingest steps not found"
ingest_text = ingest_text.replace(old_ingest_steps, new_ingest_steps)
text = text[:old_ingest_m.start()] + ingest_text + text[old_ingest_m.end():]
print("ingest_approval_result updated.")

# Update resolve_ambiguous_class_c_approval
old_resolve_m = re.search(r'CREATE OR REPLACE FUNCTION public\.resolve_ambiguous_class_c_approval\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_resolve_m, "resolve_ambiguous_class_c_approval not found"
resolve_text = old_resolve_m.group(0)

resolve_text = re.sub(
    r"SELECT config_value INTO v_gateway_secret\s+FROM public\.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' \|\| p_gateway_key_version;.*?IF octet_length\(v_gateway_secret_bytes\) <> 32 THEN.*?END IF;",
    old_assign_key_sec,
    resolve_text,
    flags=re.DOTALL
)

old_resolve_steps = """    -- 6. Insert Attestation Audit Record (NEW-10-01)
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-RESOLVE-OPERATOR-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, encode(extensions.digest(v_attestation_payload, 'sha256'), 'hex')
    );

    -- 7. Establish Authenticated Tenant Context for RLS (NEW-10-02)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);"""

new_resolve_steps = """    -- 6. Establish Authenticated Tenant Context for RLS (AUDIT-REV13-01: Must precede tenant-scoped audit insert)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);

    -- 7. Insert Attestation Audit Record (NEW-10-01) - Executes under authenticated tenant context
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-RESOLVE-OPERATOR-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, encode(extensions.digest(v_attestation_payload, 'sha256'), 'hex')
    );"""

assert old_resolve_steps in resolve_text, "resolve steps not found"
resolve_text = resolve_text.replace(old_resolve_steps, new_resolve_steps)
text = text[:old_resolve_m.start()] + resolve_text + text[old_resolve_m.end():]
print("resolve_ambiguous_class_c_approval updated.")

with open(contract_path, "w", encoding="utf-8") as f:
    f.write(text)
print("Contract procedures successfully re-sequenced.")

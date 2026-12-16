import re

arch_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'
contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'

with open(arch_path, 'r', encoding='utf-8') as f:
    arch_text = f.read()

with open(contract_path, 'r', encoding='utf-8') as f:
    contract_text = f.read()

# 1. Update version header
arch_text = arch_text.replace('**Document Version:** 1.2 (Targeted Architectural Remediation — Post Re-Audit)', '**Document Version:** 1.3 (Remediation Candidate — Post Re-Audit)')
arch_text = arch_text.replace('**Date:** November 18, 2026', '**Date:** November 19, 2026')

# 2. In Section 2.2, replace Table 2 (replay_guards) with gateway_attestation_audit_records
old_table2 = """-- Table 2: gateway_attestation_replay_guards (Durable replay protection ledger)
CREATE TABLE IF NOT EXISTS public.gateway_attestation_replay_guards (
    tenant_id TEXT NOT NULL,
    nonce UUID NOT NULL,
    signed_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT pk_gateway_replay_guards PRIMARY KEY (tenant_id, nonce)
);

CREATE INDEX IF NOT EXISTS idx_gateway_replay_expires_at
ON public.gateway_attestation_replay_guards (expires_at);"""

new_table2 = """-- Table 2: gateway_attestation_audit_records (Committed Attestation Audit Ledger; NEW-10-01)
CREATE TABLE IF NOT EXISTS public.gateway_attestation_audit_records (
    record_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    nonce UUID NOT NULL,
    domain_prefix TEXT NOT NULL,
    gateway_key_version TEXT NOT NULL,
    signed_at TIMESTAMPTZ NOT NULL,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    request_digest TEXT NOT NULL,
    caller_role TEXT NOT NULL DEFAULT SESSION_USER,
    CONSTRAINT uq_gateway_audit_tenant_nonce UNIQUE (tenant_id, nonce)
);

CREATE INDEX IF NOT EXISTS idx_gateway_audit_tenant_nonce
ON public.gateway_attestation_audit_records (tenant_id, nonce);"""

assert old_table2 in arch_text, 'old_table2 not found'
arch_text = arch_text.replace(old_table2, new_table2, 1)

# 3. In Section 2.2, replace Table 1 check constraint
old_t1 = """CREATE TABLE IF NOT EXISTS public.gateway_security_config (
    config_key TEXT PRIMARY KEY,
    config_value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);"""
new_t1 = """CREATE TABLE IF NOT EXISTS public.gateway_security_config (
    config_key TEXT PRIMARY KEY,
    config_value TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT ck_gateway_secret_format CHECK (
        config_key NOT LIKE 'gateway_hmac_secret:%' OR (config_value ~ '^[0-9a-fA-F]{64}$')
    )
);"""
assert old_t1 in arch_text, 'old_t1 not found'
arch_text = arch_text.replace(old_t1, new_t1, 1)

# 4. In Section 2.2, replace old rls_*_direct_denial policies with strict fail-closed rls_*_tenant_isolation
old_policies_start = arch_text.find('-- 6. Row-Level Security Enablement')
old_policies_end = arch_text.find('-- 7. Cryptographic Helpers & Nonce Cleanup Functions', old_policies_start)
assert old_policies_start != -1 and old_policies_end != -1

# Extract Section 6 SQL code block from contract_text
c_p_start = contract_text.find('-- 6.1 Enable and Force RLS on all 8 tables')
c_p_end = contract_text.find('```\n\n---\n\n## 7. Cryptographic Helpers', c_p_start)
assert c_p_start != -1 and c_p_end != -1
new_policies = contract_text[c_p_start:c_p_end]

arch_text = arch_text[:old_policies_start] + new_policies + '\n\n' + arch_text[old_policies_end:]

# 5. In Section 2.2, update cleanup function
old_cleanup = """CREATE OR REPLACE FUNCTION public.cleanup_expired_gateway_replay_guards()
RETURNS INTEGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_deleted INTEGER;
    v_min_retention CONSTANT INTERVAL := INTERVAL '600 seconds';
BEGIN
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' AND SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot clean replay guards', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- Purge only records whose signed validity window has fully elapsed beyond the 600s safety retention boundary
    DELETE FROM public.gateway_attestation_replay_guards
    WHERE expires_at < (clock_timestamp() - v_min_retention);
    GET DIAGNOSTICS v_deleted = ROW_COUNT;

    RETURN v_deleted;
END;
$$;

ALTER FUNCTION public.cleanup_expired_gateway_replay_guards() OWNER TO agentops_db_owner;
GRANT EXECUTE ON FUNCTION public.cleanup_expired_gateway_replay_guards() TO agentops_runtime, agentops_dispatcher;"""

new_cleanup = """CREATE OR REPLACE FUNCTION public.cleanup_expired_gateway_audit_records()
RETURNS INTEGER LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE
    v_deleted INTEGER;
    v_retention CONSTANT INTERVAL := INTERVAL '90 days';
BEGIN
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' AND SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot clean gateway audit records', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    DELETE FROM public.gateway_attestation_audit_records
    WHERE recorded_at < (clock_timestamp() - v_retention);
    GET DIAGNOSTICS v_deleted = ROW_COUNT;

    RETURN v_deleted;
END;
$$;

ALTER FUNCTION public.cleanup_expired_gateway_audit_records() OWNER TO agentops_db_owner;
GRANT EXECUTE ON FUNCTION public.cleanup_expired_gateway_audit_records() TO agentops_runtime, agentops_dispatcher;"""

assert old_cleanup in arch_text, 'old_cleanup not found'
arch_text = arch_text.replace(old_cleanup, new_cleanup, 1)

# 6. Add create_approval procedure specification to Section 2
create_app_spec = """

-- =============================================================================
-- 7.4 Stored Procedure: create_approval (NEW-10-04, REV12-01, REV12-02, REV12-03, REV12-04)
-- =============================================================================
""" + contract_text[contract_text.find('CREATE OR REPLACE FUNCTION public.create_approval(') : contract_text.find('CREATE OR REPLACE FUNCTION public.assign_worker_to_approval(')]

marker = '-- 8. Stored Procedure: assign_worker_to_approval'
if marker in arch_text:
    arch_text = arch_text.replace(marker, create_app_spec.strip() + '\n\n' + marker, 1)

# 7. Update HMAC secret decode in all functions in arch_text
old_decl2 = 'v_gateway_secret TEXT;\n    v_computed_hmac_bytes BYTEA;'
new_decl2 = 'v_gateway_secret TEXT;\n    v_gateway_secret_bytes BYTEA;\n    v_computed_hmac_bytes BYTEA;'
arch_text = arch_text.replace(old_decl2, new_decl2)

old_sec = """    SELECT config_value INTO v_gateway_secret
    FROM public.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' || p_gateway_key_version;

    IF NOT FOUND OR v_gateway_secret IS NULL THEN
        RAISE EXCEPTION 'GATEWAY_SECURITY_CONFIG_MISSING: Secret for key % not found', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;"""

new_sec = """    SELECT config_value INTO v_gateway_secret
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

arch_text = arch_text.replace(old_sec, new_sec)

old_hmac = "extensions.hmac(v_attestation_payload, convert_to(v_gateway_secret, 'UTF8'), 'sha256')"
new_hmac = "extensions.hmac(v_attestation_payload, v_gateway_secret_bytes, 'sha256')"
arch_text = arch_text.replace(old_hmac, new_hmac)

# 8. Update Section 10 gate
arch_text = arch_text.replace('HOLD — SPECIFICATION DEFECTS REMAIN', 'HOLD — AWAITING INDEPENDENT RE-AUDIT')

with open(arch_path, 'w', encoding='utf-8') as f:
    f.write(arch_text)

print('Architecture document successfully synchronized.')

import re

contract_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md"
with open(contract_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update create_approval
new_create_approval = '''CREATE OR REPLACE FUNCTION public.create_approval(
    p_caller_tenant_id TEXT,
    p_action_id UUID,
    p_execution_id UUID,
    p_tool_identifier TEXT,
    p_tool_version TEXT,
    p_tool_contract_digest TEXT,
    p_tool_arguments_digest TEXT,
    p_execution_binding_digest TEXT,
    p_provider_capability_class TEXT,
    p_payload_snapshot JSONB,
    p_expires_at TIMESTAMPTZ,
    p_gateway_attestation_nonce UUID,
    p_gateway_attestation_timestamp TIMESTAMPTZ,
    p_gateway_attestation_hmac TEXT,
    p_gateway_key_version TEXT DEFAULT 'v1'
)
RETURNS TABLE (
    approval_id UUID,
    outbox_id UUID,
    tenant_id TEXT,
    status TEXT
)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp AS $$
DECLARE
    v_freshness_time TIMESTAMPTZ := clock_timestamp();
    v_active_key_version TEXT;
    v_prev_key_version TEXT;
    v_gateway_secret TEXT;
    v_gateway_secret_bytes BYTEA;
    v_attestation_payload BYTEA;
    v_computed_hmac_bytes BYTEA;
    v_submitted_hmac_bytes BYTEA;
    v_existing_approval record;
    v_existing_action_approval_id UUID;
    v_new_approval_id UUID;
    v_new_outbox_id UUID;
    v_created_at TIMESTAMPTZ;
BEGIN
    -- 1. Authorization & Policy Evidence Check (REV12-03, AUDIT-REV13-04)
    -- create_approval does NOT assume unvetted approval: p_execution_binding_digest cryptographically
    -- binds the authorization policy decision ('APPROVED'), tool contract, arguments, and approver principal.
    -- The Gateway TCB validates affirmative authorization evidence BEFORE issuing the AGENTOPS-CREATE-APPROVAL-V1 attestation.
    IF SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % is not authorized to create approvals', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Parameter Validation
    IF p_caller_tenant_id IS NULL OR p_action_id IS NULL OR p_execution_id IS NULL OR
       p_tool_identifier IS NULL OR p_tool_version IS NULL OR p_tool_contract_digest IS NULL OR
       p_tool_arguments_digest IS NULL OR p_execution_binding_digest IS NULL OR
       p_provider_capability_class IS NULL OR p_payload_snapshot IS NULL OR p_expires_at IS NULL OR
       p_gateway_attestation_nonce IS NULL OR p_gateway_attestation_timestamp IS NULL OR
       p_gateway_attestation_hmac IS NULL OR p_gateway_key_version IS NULL THEN
        RAISE EXCEPTION 'INVALID_ARGUMENTS_NULL_DISALLOWED' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_tool_contract_digest ~ '^[0-9a-f]{64}$') OR
       NOT (p_tool_arguments_digest ~ '^[0-9a-f]{64}$') OR
       NOT (p_execution_binding_digest ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'MALFORMED_DIGEST: Digests must be exact 64 lowercase hex characters' USING ERRCODE = '22023';
    END IF;

    IF NOT (p_gateway_attestation_hmac ~ '^[0-9a-f]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC_FORMAT: Must be exact 64 lowercase hex characters'
            USING ERRCODE = '22023';
    END IF;

    IF p_provider_capability_class NOT IN ('class_a', 'class_b', 'class_c') THEN
        RAISE EXCEPTION 'INVALID_PROVIDER_CAPABILITY_CLASS: Must be class_a, class_b, or class_c'
            USING ERRCODE = '22023';
    END IF;

    IF p_expires_at <= v_freshness_time THEN
        RAISE EXCEPTION 'INVALID_EXPIRATION_TIME: Expiration must be in the future' USING ERRCODE = '22023';
    END IF;

    -- 3. Attestation Freshness Verification (drift <= 300s)
    IF abs(extract(epoch from (v_freshness_time - p_gateway_attestation_timestamp))) > 300 THEN
        RAISE EXCEPTION 'GATEWAY_ATTESTATION_EXPIRED: Timestamp drift exceeds 300 seconds' USING ERRCODE = '28000';
    END IF;

    -- 4. Key Rotation & Secret Lookup with Clean Format Assertion (AUDIT-REV13-07)
    SELECT config_value INTO v_active_key_version
    FROM public.gateway_security_config WHERE config_key = 'active_gateway_hmac_key_version';

    SELECT config_value INTO v_prev_key_version
    FROM public.gateway_security_config WHERE config_key = 'previous_gateway_hmac_key_version';

    IF p_gateway_key_version IS DISTINCT FROM v_active_key_version AND
       (v_prev_key_version IS NULL OR p_gateway_key_version IS DISTINCT FROM v_prev_key_version) THEN
        RAISE EXCEPTION 'INVALID_OR_EXPIRED_KEY_VERSION: Key % is neither active nor in grace period', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    SELECT config_value INTO v_gateway_secret
    FROM public.gateway_security_config WHERE config_key = 'gateway_hmac_secret:' || p_gateway_key_version;

    IF NOT FOUND OR v_gateway_secret IS NULL THEN
        RAISE EXCEPTION 'GATEWAY_SECURITY_CONFIG_MISSING: Secret for key % not found', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    -- Enforce exact 64-hex character format BEFORE binary decoding
    IF NOT (v_gateway_secret ~ '^[0-9a-fA-F]{64}$') THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_FORMAT: Secret for key % must be exactly 64 hexadecimal characters', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    v_gateway_secret_bytes := decode(v_gateway_secret, 'hex');

    IF octet_length(v_gateway_secret_bytes) <> 32 THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_SECRET_LENGTH: Secret for key % must decode to exactly 32 bytes', p_gateway_key_version
            USING ERRCODE = '55000';
    END IF;

    -- 5. Construct Preimage for AGENTOPS-CREATE-APPROVAL-V1:
    v_attestation_payload :=
        convert_to('AGENTOPS-CREATE-APPROVAL-V1:', 'UTF8') ||
        public.encode_length_prefixed_bytes(p_caller_tenant_id) ||
        public.encode_length_prefixed_bytes(p_action_id::text) ||
        public.encode_length_prefixed_bytes(p_execution_id::text) ||
        public.encode_length_prefixed_bytes(p_tool_identifier) ||
        public.encode_length_prefixed_bytes(p_tool_version) ||
        public.encode_length_prefixed_bytes(p_tool_contract_digest) ||
        public.encode_length_prefixed_bytes(p_tool_arguments_digest) ||
        public.encode_length_prefixed_bytes(p_execution_binding_digest) ||
        public.encode_length_prefixed_bytes(p_provider_capability_class) ||
        public.encode_length_prefixed_bytes(p_gateway_key_version) ||
        public.encode_length_prefixed_bytes(p_gateway_attestation_nonce::text) ||
        public.encode_length_prefixed_bytes(to_char(p_gateway_attestation_timestamp AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'));

    v_computed_hmac_bytes := extensions.hmac(v_attestation_payload, v_gateway_secret_bytes, 'sha256');
    v_submitted_hmac_bytes := decode(p_gateway_attestation_hmac, 'hex');

    IF NOT public.constant_time_bytes_equal(v_computed_hmac_bytes, v_submitted_hmac_bytes) THEN
        RAISE EXCEPTION 'INVALID_GATEWAY_ATTESTATION_HMAC: Signature mismatch' USING ERRCODE = '42501';
    END IF;

    -- 6. Establish Authenticated Tenant Context for RLS (AUDIT-REV13-01: Must precede tenant-scoped audit insert)
    PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);

    -- 7. Insert Attestation Audit Record (NEW-10-01) - Executes under authenticated tenant context
    INSERT INTO public.gateway_attestation_audit_records (
        tenant_id, nonce, domain_prefix, gateway_key_version, signed_at, request_digest
    ) VALUES (
        p_caller_tenant_id, p_gateway_attestation_nonce, 'AGENTOPS-CREATE-APPROVAL-V1:',
        p_gateway_key_version, p_gateway_attestation_timestamp, p_execution_binding_digest
    );

    -- 8. Advisory Lock on (tenant_id, execution_id) with delimiter safety (REV12-04, AUDIT-REV13-08)
    PERFORM pg_advisory_xact_lock(('x' || substr(md5('agentops:approval_creation:' || length(p_caller_tenant_id)::text || ':' || p_caller_tenant_id || ':' || p_execution_id::text), 1, 16))::bit(64)::bigint);

    -- 9. Action ID Collision Check (AUDIT-REV13-04: Catch action_id reuse under differing execution)
    SELECT approval_id INTO v_existing_action_approval_id
    FROM public.approvals
    WHERE tenant_id = p_caller_tenant_id AND action_id = p_action_id AND execution_id <> p_execution_id;

    IF FOUND THEN
        RAISE EXCEPTION 'CONFLICTING_ACTION_REQUEST: Action % already exists under differing execution', p_action_id
            USING ERRCODE = '23505';
    END IF;

    -- 10. Idempotency Check with Complete Immutable Request Parameter Verification (REV12-03, AUDIT-REV13-04)
    SELECT a.*, o.outbox_id, o.provider_capability_class, o.payload_snapshot
    INTO v_existing_approval
    FROM public.approvals a
    JOIN public.approval_outbox o ON o.tenant_id = a.tenant_id AND o.approval_id = a.approval_id
    WHERE a.tenant_id = p_caller_tenant_id AND a.execution_id = p_execution_id;

    IF FOUND THEN
        IF v_existing_approval.action_id = p_action_id AND
           v_existing_approval.tool_identifier = p_tool_identifier AND
           v_existing_approval.tool_version = p_tool_version AND
           v_existing_approval.tool_contract_digest = p_tool_contract_digest AND
           v_existing_approval.tool_arguments_digest = p_tool_arguments_digest AND
           v_existing_approval.execution_binding_digest = p_execution_binding_digest AND
           v_existing_approval.provider_capability_class = p_provider_capability_class AND
           v_existing_approval.expires_at = p_expires_at AND
           v_existing_approval.payload_snapshot = p_payload_snapshot THEN

            RETURN QUERY SELECT v_existing_approval.approval_id, v_existing_approval.outbox_id, p_caller_tenant_id, 'DUPLICATE_APPROVAL_IGNORED';
            RETURN;
        ELSE
            RAISE EXCEPTION 'CONFLICTING_APPROVAL_REQUEST: Execution % already exists with differing immutable parameters', p_execution_id
                USING ERRCODE = '23505';
        END IF;
    END IF;

    -- 11. Atomic Creation (approvals and approval_outbox)
    v_created_at := clock_timestamp();
    v_new_approval_id := gen_random_uuid();
    v_new_outbox_id := gen_random_uuid();

    INSERT INTO public.approvals (
        approval_id, tenant_id, action_id, execution_id,
        tool_identifier, tool_version, tool_contract_digest,
        tool_arguments_digest, execution_binding_digest,
        active_generation, status, created_at, updated_at, expires_at
    ) VALUES (
        v_new_approval_id, p_caller_tenant_id, p_action_id, p_execution_id,
        p_tool_identifier, p_tool_version, p_tool_contract_digest,
        p_tool_arguments_digest, p_execution_binding_digest,
        0, 'approved', v_created_at, v_created_at, p_expires_at
    );

    INSERT INTO public.approval_outbox (
        outbox_id, tenant_id, approval_id, execution_id,
        provider_capability_class, assigned_worker_id,
        assignment_generation, dispatch_attempt,
        claimed_by_dispatcher_id, claim_lease_expires_at,
        payload_snapshot, status, failure_reason,
        created_at, updated_at
    ) VALUES (
        v_new_outbox_id, p_caller_tenant_id, v_new_approval_id, p_execution_id,
        p_provider_capability_class, NULL,
        0, 0, NULL, NULL,
        p_payload_snapshot, 'pending_claim', NULL,
        v_created_at, v_created_at
    );

    RETURN QUERY SELECT v_new_approval_id, v_new_outbox_id, p_caller_tenant_id, 'created';
END;
$$;'''

# Replace create_approval body
old_create_m = re.search(r'CREATE OR REPLACE FUNCTION public\.create_approval\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_create_m, "create_approval not found"
text = text[:old_create_m.start()] + new_create_approval + text[old_create_m.end():]

print("create_approval replaced successfully.")

# Write back
with open(contract_path, "w", encoding="utf-8") as f:
    f.write(text)

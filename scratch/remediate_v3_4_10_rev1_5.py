import os, re

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"
contract_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")

with open(contract_path, "r", encoding="utf-8") as f:
    text = f.read()

# Update header to Revision 1.5 Candidate
text = text.replace(
    "# AgentOps Phase 2.5 — V3.4.10 Corrected SQL Contract (Revision 1.4 Candidate)\n## Definitive PL/pgSQL Stored Procedures, Role Grants, Row-Level Security Policies, Schema Integrity Functions, and Key Rotation Specifications\n\n**Specification Baseline:** `V3.4.10 — Revision 1.4 Candidate`  \n**Status:** `Candidate Baseline — Pending Independent Re-Audit`",
    "# AgentOps Phase 2.5 — V3.4.10 Corrected SQL Contract (Revision 1.5 Candidate)\n## Definitive PL/pgSQL Stored Procedures, Role Grants, Row-Level Security Policies, Schema Integrity Functions, and Key Rotation Specifications\n\n**Specification Baseline:** `V3.4.10 — Revision 1.5 Candidate`  \n**Status:** `Candidate Baseline — Pending Independent Re-Audit`"
)

# 1. Update operator_reconciliation_records table definition to include event_type, outbox_id, actor_identifier (AUDIT-REV14-04)
old_table_def = """CREATE TABLE IF NOT EXISTS public.operator_reconciliation_records (
    reconciliation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    reconciliation_generation INTEGER NOT NULL CHECK (reconciliation_generation >= 0),
    operator_actor_id UUID NOT NULL,
    resolution_decision TEXT NOT NULL CHECK (resolution_decision IN ('manually_confirmed', 'manually_aborted')),
    prior_outbox_status TEXT NOT NULL,
    resulting_terminal_status TEXT NOT NULL,
    external_evidence_reference TEXT NOT NULL,
    audit_justification TEXT NOT NULL CHECK (length(trim(audit_justification)) >= 10),
    request_id UUID NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT fk_reconciliation_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_operator FOREIGN KEY (tenant_id, operator_actor_id)
        REFERENCES public.system_actors(tenant_id, actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_reconciliation_request_id UNIQUE (tenant_id, request_id)
);"""

new_table_def = """CREATE TABLE IF NOT EXISTS public.operator_reconciliation_records (
    reconciliation_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id TEXT NOT NULL,
    event_type TEXT NOT NULL DEFAULT 'operator_resolution' CHECK (event_type IN ('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation')),
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    outbox_id UUID,
    reconciliation_generation INTEGER NOT NULL DEFAULT 0 CHECK (reconciliation_generation >= 0),
    operator_actor_id UUID,
    actor_identifier TEXT NOT NULL,
    resolution_decision TEXT NOT NULL CHECK (resolution_decision IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired')),
    prior_outbox_status TEXT NOT NULL,
    resulting_terminal_status TEXT NOT NULL,
    external_evidence_reference TEXT,
    audit_justification TEXT NOT NULL CHECK (length(trim(audit_justification)) >= 5),
    request_id UUID NOT NULL,
    resolved_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT fk_reconciliation_composite FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_reconciliation_operator FOREIGN KEY (tenant_id, operator_actor_id)
        REFERENCES public.system_actors(tenant_id, actor_id) ON DELETE RESTRICT,
    CONSTRAINT uq_reconciliation_request_id UNIQUE (tenant_id, request_id)
);"""

assert old_table_def in text, "operator_reconciliation_records definition not found"
text = text.replace(old_table_def, new_table_def)
print("Updated operator_reconciliation_records schema.")

# 2. Update create_approval with nested BEGIN ... EXCEPTION block translating unique violations (AUDIT-REV14-02)
old_create_m = re.search(r'CREATE OR REPLACE FUNCTION public\.create_approval\(.*?END;\s*\$\$;', text, re.DOTALL)
assert old_create_m, "create_approval not found"
create_fn = old_create_m.group(0)

# Replace the insertion section in create_approval
old_insert_sec = """    -- 11. Atomic Creation (approvals and approval_outbox)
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

    RETURN QUERY SELECT v_new_approval_id, v_new_outbox_id, p_caller_tenant_id, 'created';"""

new_insert_sec = """    -- 11. Atomic Creation with Unique Violation Translation (AUDIT-REV14-02)
    v_created_at := clock_timestamp();
    v_new_approval_id := gen_random_uuid();
    v_new_outbox_id := gen_random_uuid();

    BEGIN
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
    EXCEPTION WHEN unique_violation THEN
        GET STACKED DIAGNOSTICS v_diag_constraint = CONSTRAINT_NAME;
        IF v_diag_constraint = 'uq_approval_action' THEN
            RAISE EXCEPTION 'CONFLICTING_ACTION_REQUEST: Action % already exists under differing execution', p_action_id
                USING ERRCODE = '23505';
        ELSIF v_diag_constraint = 'uq_approval_execution' THEN
            -- Concurrent duplicate submission: re-query and return idempotent result if immutable parameters match
            SELECT a.*, o.outbox_id, o.provider_capability_class, o.payload_snapshot
            INTO v_existing_approval
            FROM public.approvals a
            JOIN public.approval_outbox o ON o.tenant_id = a.tenant_id AND o.approval_id = a.approval_id
            WHERE a.tenant_id = p_caller_tenant_id AND a.execution_id = p_execution_id;

            IF FOUND AND
               v_existing_approval.action_id = p_action_id AND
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
        ELSE
            RAISE;
        END IF;
    END;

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

    RETURN QUERY SELECT v_new_approval_id, v_new_outbox_id, p_caller_tenant_id, 'created';"""

# Add v_diag_constraint declaration
create_fn = create_fn.replace(
    "v_existing_action_approval_id UUID;",
    "v_existing_action_approval_id UUID;\n    v_diag_constraint TEXT;"
)
assert old_insert_sec in create_fn, "create_approval insert section not found"
create_fn = create_fn.replace(old_insert_sec, new_insert_sec)
text = text[:old_create_m.start()] + create_fn + text[old_create_m.end():]
print("Updated create_approval with unique violation translation.")

with open(contract_path, "w", encoding="utf-8") as f:
    f.write(text)

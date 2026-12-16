with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', 'r', encoding='utf-8') as f:
    text = f.read()

# Let's inspect DDL definitions for constraints and tables
for c in [
    'chk_approval_status',
    'chk_outbox_status',
    'chk_reconciliation_event_type',
    'chk_resolution_decision',
    'uq_approval_action',
    'uq_approval_execution',
    'uq_outbox_approval',
    'uq_outbox_tenant_approval',
    'uq_results_execution',
    'uq_approval_results_execution',
    'fk_assignments_worker',
    'fk_results_worker',
    'fk_outbox_composite',
    'fk_outbox_approval_composite',
    'fk_reconciliation_composite',
    'idx_outbox_claim_dispatch',
    'idx_outbox_reconcile_class_c',
    'rls_approvals_tenant_isolation',
    'rls_approval_outbox_tenant_isolation',
    'rls_approval_worker_assignments_tenant_isolation',
    'rls_approval_results_tenant_isolation',
    'rls_operator_reconciliation_records_tenant_isolation',
    'rls_gateway_attestation_audit_records_tenant_isolation',
    'rls_actors_tenant_isolation',
    'rls_security_config_owner_only',
    'trg_operator_reconciliation_append_only',
    'enforce_append_only_reconciliation',
]:
    count = text.count(c)
    print(f"'{c}': found {count} times")

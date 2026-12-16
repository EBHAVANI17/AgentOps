# Design and test the 8-table RLS policy architecture under Option 2 (AS PERMISSIVE)

tables_rls_design = [
    {
        "table": "gateway_security_config",
        "policy_name": "rls_security_config_owner_only",
        "mode": "AS PERMISSIVE",
        "command": "FOR ALL",
        "roles": "TO PUBLIC",
        "using": "CURRENT_USER = 'agentops_db_owner'",
        "with_check": "CURRENT_USER = 'agentops_db_owner'",
        "rationale": "System configuration table. Strictly owner-accessible. Ordinary tenant roles, workers, dispatchers, and queue admins see 0 rows."
    },
    {
        "table": "approvals",
        "policy_name": "rls_approvals_tenant_isolation",
        "mode": "AS PERMISSIVE",
        "command": "FOR ALL",
        "roles": "TO PUBLIC",
        "using": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "with_check": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "rationale": "Core approval state entity. Bound strictly to authenticated_tenant. If tenant GUC is unset/NULL, evaluates to FALSE (0 rows visible, fail-closed)."
    },
    {
        "table": "approval_outbox",
        "policy_name": "rls_approval_outbox_tenant_isolation",
        "mode": "AS PERMISSIVE",
        "command": "FOR ALL",
        "roles": "TO PUBLIC",
        "using": "(CURRENT_USER = 'agentops_queue_admin' OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))",
        "with_check": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "rationale": "Queue lifecycle table. Permits agentops_queue_admin (NOLOGIN security definer owner) to read pending candidates across tenants in USING. Strictly enforces tenant_id = authenticated_tenant in WITH CHECK for all writes (INSERT/UPDATE)."
    },
    {
        "table": "approval_worker_assignments",
        "policy_name": "rls_approval_assignments_tenant_isolation",
        "mode": "AS PERMISSIVE",
        "command": "FOR ALL",
        "roles": "TO PUBLIC",
        "using": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "with_check": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "rationale": "Worker assignment and generation tracking. Strictly tenant-isolated. Zero cross-tenant visibility for queue admin or workers."
    },
    {
        "table": "approval_results",
        "policy_name": "rls_approval_results_tenant_isolation",
        "mode": "AS PERMISSIVE",
        "command": "FOR ALL",
        "roles": "TO PUBLIC",
        "using": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "with_check": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "rationale": "Worker submitted approval results. Strictly tenant-isolated."
    },
    {
        "table": "operator_reconciliation_records",
        "policy_name": "rls_operator_recon_tenant_isolation",
        "mode": "AS PERMISSIVE",
        "command": "FOR ALL",
        "roles": "TO PUBLIC",
        "using": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "with_check": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "rationale": "Append-only operator resolution audit log. Strictly tenant-isolated."
    },
    {
        "table": "system_actors",
        "policy_name": "rls_system_actors_tenant_isolation",
        "mode": "AS PERMISSIVE",
        "command": "FOR ALL",
        "roles": "TO PUBLIC",
        "using": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "with_check": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "rationale": "System actors registry (workers, schedulers, operators). Strictly tenant-isolated."
    },
    {
        "table": "gateway_attestation_audit_records",
        "policy_name": "rls_attestation_audit_tenant_isolation",
        "mode": "AS PERMISSIVE",
        "command": "FOR ALL",
        "roles": "TO PUBLIC",
        "using": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "with_check": "tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')",
        "rationale": "Gateway attestation nonce audit ledger. Strictly tenant-isolated."
    }
]

print("=== 8-TABLE RLS DESIGN (OPTION 2: AS PERMISSIVE) ===")
for t in tables_rls_design:
    print(f"\nTable: public.{t['table']}")
    print(f"  Policy: {t['policy_name']} [{t['mode']}]")
    print(f"  Command: {t['command']} {t['roles']}")
    print(f"  USING: {t['using']}")
    print(f"  WITH CHECK: {t['with_check']}")
    print(f"  Rationale: {t['rationale']}")

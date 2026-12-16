import os

p = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'
with open(p, 'r', encoding='utf-8') as f:
    text = f.read()

# Replace AS RESTRICTIVE with AS PERMISSIVE
text = text.replace('AS RESTRICTIVE FOR ALL TO PUBLIC', 'AS PERMISSIVE FOR ALL TO PUBLIC')

# Update role definition for agentops_queue_admin
text = text.replace(
    "ALTER ROLE agentops_queue_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;",
    "ALTER ROLE agentops_queue_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;"
)
text = text.replace(
    "CREATE ROLE agentops_queue_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;",
    "CREATE ROLE agentops_queue_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;"
)

# Update Section 7 on Queue Administration
old_sec7_lead = "### 7.1 The Threat Model of BYPASSRLS under PostgreSQL RLS"
if old_sec7_lead in text:
    new_sec7 = """### 7.1 The Non-Bypass Queue Administration Architecture (Option 2: AS PERMISSIVE) (AUDIT-REV110-02, AUDIT-REV110-POST-01)
Under Revision 1.10 Targeted Remediation 2, `agentops_queue_admin` is explicitly provisioned with `NOBYPASSRLS`. It possesses zero bypass capabilities.
Instead, multi-tenant candidate discovery is authorized strictly at the policy level via a surgical `USING` exception on `public.approval_outbox`:

```sql
CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    CURRENT_USER = 'agentops_queue_admin'
    OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

1. **Candidate Discovery (Step 3.1):** When `claim_approval_for_dispatch` is invoked by `agentops_dispatcher`, the `SECURITY DEFINER` routine executes as `CURRENT_USER = 'agentops_queue_admin'`. RLS evaluates the `USING` clause as `TRUE`, allowing the queue consumer to lock the top eligible pending candidate across any tenant without holding bypass privileges.
2. **Context Binding (Step 3.1b):** Upon acquiring the outbox row, the function immediately binds the transaction-local tenant context via `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`.
3. **Strict Downstream Isolation (Steps 3.2, 3.4, 3.5, 7):** All downstream queries on `approvals`, `approval_worker_assignments`, and `system_actors` enforce absolute tenant isolation under their respective `AS PERMISSIVE` policies (`tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')`). For writes (`UPDATE`), `WITH CHECK` on `approval_outbox` enforces that modified rows must strictly match the authenticated tenant.
4. **Early-Return Hygiene:** All early-return branches reset `agentops.authenticated_tenant` to empty string via `PERFORM set_config('agentops.authenticated_tenant', '', true);` prior to `RETURN;`.
"""
    pos = text.find(old_sec7_lead)
    end_pos = text.find("## 8. Cryptographic Defense-in-Depth", pos)
    text = text[:pos] + new_sec7 + "\n\n" + text[end_pos:]

# Update policy names
text = text.replace('rls_outbox_tenant_isolation', 'rls_approval_outbox_tenant_isolation')
text = text.replace('rls_assignments_tenant_isolation', 'rls_approval_assignments_tenant_isolation')
text = text.replace('rls_results_tenant_isolation', 'rls_approval_results_tenant_isolation')
text = text.replace('rls_reconciliation_tenant_isolation', 'rls_operator_recon_tenant_isolation')
text = text.replace('rls_actors_tenant_isolation', 'rls_system_actors_tenant_isolation')
text = text.replace('rls_audit_records_tenant_isolation', 'rls_attestation_audit_tenant_isolation')

with open(p, 'w', encoding='utf-8') as f:
    f.write(text)

print("Updated PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md")

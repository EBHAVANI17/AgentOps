import os

contract_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'
spec_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md'

with open(contract_path, 'r', encoding='utf-8') as f:
    c_text = f.read()

c_start = c_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
c_end = c_text.find('$$;', c_start + 200) + 3
claim_sql = c_text[c_start:c_end]

with open(spec_path, 'r', encoding='utf-8') as f:
    s_text = f.read()

s_start = s_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
s_end = s_text.find('$$;', s_start + 200) + 3

s_text = s_text[:s_start] + claim_sql + s_text[s_end:]

# Also update document header / version info and RLS description for Option 2
s_text = s_text.replace(
    "**Status:** REVISION 1.10 CLAIM FUNCTION FORENSIC CORRECTION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)",
    "**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING FRESH INDEPENDENT AUDIT`)"
)

# Update RLS section to explain Option 2 (AS PERMISSIVE)
old_rls_sec = """## 1.3 PostgreSQL Row-Level Security Execution Sequence (AUDIT-REV110-02)"""
if old_rls_sec in s_text:
    new_rls_sec = """## 1.3 PostgreSQL Row-Level Security Execution Sequence (Option 2: AS PERMISSIVE) (AUDIT-REV110-02, AUDIT-REV110-POST-01)

To resolve the RLS candidate-selection self-starvation defect (`AUDIT-REV110-02`) and avoid the 100% database lockout caused by RESTRICTIVE-only policies (`AUDIT-REV110-POST-01`), all policies are declared `AS PERMISSIVE` (Option 2):

Under PostgreSQL 16.2+ kernel RLS semantics (`src/backend/rewrite/rowsecurity.c`), access requires at least one PERMISSIVE policy to evaluate to TRUE. 
1. In `public.approval_outbox`, the PERMISSIVE policy clause `USING (CURRENT_USER = 'agentops_queue_admin' OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))` permits `agentops_queue_admin` to select cross-tenant candidate tasks during Step 3.1 when `agentops.authenticated_tenant` is initially NULL.
2. Once the top eligible candidate is acquired, Step 3.1b immediately sets `agentops.authenticated_tenant` to `v_outbox.tenant_id` via `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true)`.
3. In Steps 3.2, 3.4, and 3.5, parent approvals, assignments, and system actors are accessed under their respective `AS PERMISSIVE` policies matching `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')`. Because the GUC is now set to `v_tenant_id`, these queries succeed.
4. For all early-return paths (attempt budget exhausted, no eligible candidates found, or contention without unblocked candidates), `PERFORM set_config('agentops.authenticated_tenant', '', true);` is invoked prior to `RETURN;` to ensure zero residual tenant state leaks into the session.
5. In Step 7, atomic `UPDATE` operations are governed by `WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))`, strictly preventing any cross-tenant data corruption."""

    pos = s_text.find(old_rls_sec)
    end_pos = s_text.find("## 2. Definitive PL/pgSQL Function Implementation", pos)
    s_text = s_text[:pos] + new_rls_sec + "\n\n" + s_text[end_pos:]

with open(spec_path, 'w', encoding='utf-8') as f:
    f.write(s_text)

print("Updated PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md")

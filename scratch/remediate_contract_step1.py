import os, re, hmac, hashlib

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"

print("--- Step 1: Updating CORRECTED_SQL_CONTRACT.md ---")
contract_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")
with open(contract_path, "r", encoding="utf-8") as f:
    contract = f.read()

# Update header
contract = contract.replace(
    "# AgentOps Phase 2.5 — V3.4.10 Corrected SQL Contract (Revision 1.3 Candidate)\n## Definitive PL/pgSQL Stored Procedures, Role Grants, Row-Level Security Policies, Schema Integrity Functions, and Key Rotation Specifications\n\n**Specification Baseline:** `V3.4.10 — Revision 1.3 Candidate`  \n**Status:** `Candidate Baseline — Pending Independent Re-Audit`",
    "# AgentOps Phase 2.5 — V3.4.10 Corrected SQL Contract (Revision 1.4 Candidate)\n## Definitive PL/pgSQL Stored Procedures, Role Grants, Row-Level Security Policies, Schema Integrity Functions, and Key Rotation Specifications\n\n**Specification Baseline:** `V3.4.10 — Revision 1.4 Candidate`  \n**Status:** `Candidate Baseline — Pending Independent Re-Audit`"
)

# In Section 2: Add agentops_queue_admin role
queue_admin_role_sql = """-- Dedicated internal queue consumer role with BYPASSRLS (AUDIT-REV13-02)
-- NOLOGIN prevents direct client authentication; role is used exclusively as function owner for background queues.
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'agentops_queue_admin') THEN
        CREATE ROLE agentops_queue_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;
        COMMENT ON ROLE agentops_queue_admin IS 'Dedicated internal queue-consumer function owner with BYPASSRLS for cross-tenant outbox dispatch and reconciliation. NOLOGIN prevents direct client login.';
    ELSE
        ALTER ROLE agentops_queue_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;
    END IF;
END $$;
"""

if "agentops_queue_admin" not in contract:
    # Insert after role bootstrap section
    sec2_marker = "-- 2. Role Bootstrap with Explicit Attribute Normalization"
    idx = contract.find(sec2_marker)
    insert_pos = contract.find("```sql", idx) + 6
    contract = contract[:insert_pos] + "\n" + queue_admin_role_sql + contract[insert_pos:]

# In Section 4 & 7: Add table grants for agentops_queue_admin and function ownership
queue_admin_grants_sql = """
-- Narrow table grants for agentops_queue_admin (AUDIT-REV13-02: queue operations only)
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;
"""
if "GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;" not in contract:
    # insert near schema ownership grants
    grant_marker = "REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;"
    idx = contract.find(grant_marker)
    if idx != -1:
        insert_pos = idx + len(grant_marker)
        contract = contract[:insert_pos] + "\n" + queue_admin_grants_sql + contract[insert_pos:]

# Update ownership of claim_approval_for_dispatch and reconcile_expired_class_c_outbox to agentops_queue_admin
contract = contract.replace(
    "ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_db_owner;",
    "ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_queue_admin;"
)
contract = contract.replace(
    "ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_db_owner;",
    "ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_queue_admin;"
)

with open(contract_path, "w", encoding="utf-8") as f:
    f.write(contract)

print("Contract updated with role and ownership.")

import os

doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Add RLS Execution Section to Claim Function Specification
rls_section = """
---

## 1.3 PostgreSQL Row-Level Security Execution Sequence (AUDIT-REV110-02)

To resolve the RLS candidate-selection self-starvation defect (`AUDIT-REV110-02`), the claim execution context is structured as follows:

```
Step | Operation / Query                           | Effective Role  | GUC: agentops.authenticated_tenant | RLS Policy Evaluation & Visibility
─────┼─────────────────────────────────────────────┼─────────────────┼────────────────────────────────────┼──────────────────────────────────────────────────────────
s0   | Client calls claim_approval_for_dispatch()   | agentops_dispat.| NULL                               | Session caller authenticated as agentops_dispatcher.
s1   | Routine entry (SECURITY DEFINER)            | agentops_queue. | NULL                               | Effective user switches to agentops_queue_admin.
s2   | Step 3.1: Candidate SELECT FROM outbox      | agentops_queue. | NULL                               | rls_approval_outbox_tenant_isolation:
     |                                             |                 |                                    | USING (CURRENT_USER = 'agentops_queue_admin' OR ...)
     |                                             |                 |                                    | Evaluates to TRUE. Top candidate returned.
s3   | Step 3.1b: PERFORM set_config(tenant_id)    | agentops_queue. | Set to v_outbox.tenant_id          | Transaction-local GUC explicitly initialized!
s4   | Step 3.2: Parent SELECT FROM approvals      | agentops_queue. | Equal to v_outbox.tenant_id        | rls_approvals_tenant_isolation:
     |                                             |                 |                                    | tenant_id = current_setting('...'). Evaluates to TRUE!
s5   | Step 3.4: Worker SELECT FROM assignments    | agentops_queue. | Equal to v_outbox.tenant_id        | rls_approval_assignments_tenant_isolation:
     |                                             |                 |                                    | tenant_id = current_setting('...'). Evaluates to TRUE!
s6   | Step 7: Atomic UPDATE outbox / approvals    | agentops_queue. | Equal to v_outbox.tenant_id        | WITH CHECK enforces tenant_id = current_setting('...').
     |                                             |                 |                                    | Writes succeed. Complete tenant isolation preserved!
```
"""

# Insert rls_section after Section 1.2
if "## 1.3 PostgreSQL Row-Level Security Execution Sequence" not in text:
    text = text.replace("## 2. Definitive PL/pgSQL Function Implementation", rls_section + "\n## 2. Definitive PL/pgSQL Function Implementation")

with open(doc_path, 'w', encoding='utf-8') as f:
    f.write(text)
print(f"Updated {doc_path}")

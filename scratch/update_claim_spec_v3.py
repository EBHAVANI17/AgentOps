import os
import shutil

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
doc_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md')
art_path = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md'

with open(os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'), 'r', encoding='utf-8') as f:
    sql_text = f.read()

s13_start = sql_text.find('CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(')
s14_start = sql_text.find('## 14. Infrastructure Schema Drift Verifier')
# function ends before section 14
claim_sql = sql_text[s13_start:s14_start].strip()
# remove trailing markdown backticks if any
if claim_sql.endswith('```'):
    claim_sql = claim_sql[:-3].strip()

content = f"""# AgentOps Phase 2.5 — Track 1 Revision 1.10 Claim Function Corrected Specification (V3.4.10)
## Complete Authoritative SQL Contract: Parameterized Worker Capability, Native PL/pgSQL Subtransaction Loop, Non-Blocking NOWAIT Hierarchy, Separated RLS Outbox Policies, and 13-State GUC Restoration Lifecycle

**Document Version:** 1.10 (Targeted Remediation 3 Candidate — Post-Independent Audit 3)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Context:** PostgreSQL 16.2+ PL/pgSQL Stored Function (`SECURITY DEFINER`)  
**Signature:** `public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT)`  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Audit 3 Findings Remediation

During Independent Audit 3, critical findings regarding the claim function and row-level security were identified and remediated:
1. **`AUDIT3-01` — Policy Separation on `approval_outbox`:**
   - The queue consumer function executes as `agentops_queue_admin` (`SECURITY DEFINER`).
   - To adhere strictly to least privilege, cross-tenant read is granted exclusively for candidate discovery via:
     `CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox AS PERMISSIVE FOR SELECT TO agentops_queue_admin USING (true);`
   - All write operations (`UPDATE`, `DELETE`) are governed by the tenant-isolation policy:
     `CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox AS PERMISSIVE FOR ALL TO PUBLIC USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')) WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''));`
   - This ensures that `agentops_queue_admin` cannot modify or delete outbox rows belonging to other tenants.
2. **`AUDIT3-02` — Tenant GUC Lifecycle Restoration:**
   - At function entry, the caller's prior tenant context is captured: `v_prior_tenant TEXT := current_setting('agentops.authenticated_tenant', true);`.
   - On **every** exit path (candidate not found, attempt cap reached, contention subtransaction abort, successful claim return, or unhandled exception), the routine restores `v_prior_tenant`:
     ```sql
     IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
         PERFORM set_config('agentops.authenticated_tenant', '', true);
     ELSE
         PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
     END IF;
     ```
   - This guarantees that connection reuse in connection poolers (e.g., PgBouncer) never leaks candidate tenant context across transactions.

---

## 2. Variable, Lock-State, and GUC Execution Timelines

### 2.1 Scenario A: Candidate 1 Contended, Candidate 2 Successfully Claimed

```
Timeline Step | Engine Operation / Statement                          | Lock State in Kernel               | GUC Context (`authenticated_tenant`) | PL/pgSQL Variable State
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t0            | Function invoked; capture prior tenant context        | Zero locks held                    | Prior: 'tenant-alpha' (or unset)     | v_prior_tenant = 'tenant-alpha'
              | initialize local loop variables                       |                                    |                                      | v_excluded_outbox_ids = '{{}}'
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t1            | Iteration 1 starts: v_candidate_attempt_count := 1    | Zero locks held                    | Prior: 'tenant-alpha'                | v_candidate_attempt_count = 1
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t2            | BEGIN (Subxact 1 established via BeginInternalSubXact)| Zero locks held                    | Prior: 'tenant-alpha'                | In subxact 1
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t3            | SELECT ... FROM approval_outbox FOR UPDATE SKIP LOCKED| Exclusive Tuple Lock acquired on   | Prior: 'tenant-alpha' (read via      | v_outbox = (id: O1, approval: A1,
              | (Candidate O1 selected under rls_queue_read policy)   | outbox row O1                      | rls_approval_outbox_queue_read)      |  tenant_id: 'tenant-beta')
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t3b           | PERFORM set_config('agentops.authenticated_tenant',..)| Locks held: O1                     | Switched to 'tenant-beta' (LOCAL)    | v_outbox.tenant_id = 'tenant-beta'
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t4            | SELECT ... FROM approvals FOR UPDATE NOWAIT           | Contention! Lock held by Worker B. | 'tenant-beta'                        | v_outbox still in memory;
              |                                                       | PostgreSQL raises SQLSTATE 55P03   |                                      | approvals query fails
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t5            | EXCEPTION WHEN lock_not_available traps 55P03;        | Subxact 1 aborted;                 | Restored to 'tenant-alpha'           | v_excluded_outbox_ids = '{{O1}}'
              | Rollback subxact; lock O1 released; restore GUC       | Lock on O1 IS RELEASED! Database=0 | (via exception handler logic)        |
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t6            | Iteration 2 starts: v_candidate_attempt_count := 2    | Zero locks held                    | 'tenant-alpha'                       | v_candidate_attempt_count = 2
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t7            | BEGIN (Subxact 2 established)                         | Zero locks held                    | 'tenant-alpha'                       | In subxact 2
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t8            | SELECT ... FROM approval_outbox FOR UPDATE SKIP LOCKED| Exclusive Tuple Lock acquired on   | 'tenant-alpha'                       | v_outbox = (id: O2, approval: A2,
              | WHERE outbox_id != ALL('{{O1}}') (Candidate O2 locked)   | outbox row O2                      |                                      |  tenant_id: 'tenant-gamma')
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t8b           | PERFORM set_config('agentops.authenticated_tenant',..)| Locks held: O2                     | Switched to 'tenant-gamma' (LOCAL)   | v_outbox.tenant_id = 'tenant-gamma'
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t9            | SELECT ... FROM approvals FOR UPDATE NOWAIT           | Exclusive Tuple Lock on A2         | 'tenant-gamma'                       | v_approval = (id: A2, status: 'approved')
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t10           | SELECT ... FROM worker_assignments FOR UPDATE NOWAIT  | Exclusive Tuple Lock on W2         | 'tenant-gamma'                       | v_assignment = (id: W2, status: 'active')
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t11           | SELECT ... FROM system_actors FOR SHARE NOWAIT        | Shared Tuple Lock on Actor S2      | 'tenant-gamma'                       | v_worker = (id: S2, status: 'active')
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t12           | UPDATE outbox, assignments, approvals (claimed)       | Updates staged under tenant check  | 'tenant-gamma'                       | Update counts = (1, 1, 1)
──────────────┼───────────────────────────────────────────────────────┼────────────────────────────────────┼──────────────────────────────────────┼──────────────────────────────────────────────────
t13           | Restore GUC to v_prior_tenant; ReleaseSubTransaction()| Locks held until client COMMIT     | Restored to 'tenant-alpha'           | Claim record returned to dispatcher
```

---

## 3. Complete Authoritative SQL Implementation

```sql
{claim_sql}
```

---

## 4. Verification & Scope Boundaries

- **Static Specification Only:** This document is an architectural specification. No live DDL or DML has been executed.
- **Track 1 Gate:** Remains strictly at **`HOLD — AWAITING INDEPENDENT AUDIT`**. Downstream Tracks 2 and 3 remain **`BLOCKED`**.
"""

with open(doc_path, 'w', encoding='utf-8') as f:
    f.write(content)

shutil.copyfile(doc_path, art_path)
print(f'Successfully updated {doc_path} and copied to {art_path}')

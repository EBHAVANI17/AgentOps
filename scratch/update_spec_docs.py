import re

# 1. Update LOCK_ORDER_AND_TRANSACTION_MATRIX.md
path_lock = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md'
with open(path_lock, 'r', encoding='utf-8') as f:
    text_lock = f.read()

text_lock = text_lock.replace("**Document Version:** 1.6", "**Document Version:** 1.7")
text_lock = text_lock.replace("REVISION 1.6 REMEDIATION CANDIDATE", "REVISION 1.7 REMEDIATION CANDIDATE")

# Correct dispatch audit guarantees in Section 4.5
old_sec_45 = """### 4.5 Question E: Audit Event Consistency
* **Audit Guarantees:**
  - The audit record in `public.gateway_attestation_audit_records` (or `approval_audit_log`) is inserted in the exact same transaction as the `approval_outbox` status update.
  - If the candidate evaluation encounters an error, poison pill, or rollback, the entire candidate mutation rolls back, guaranteeing that no orphan audit event can exist without a corresponding successful state mutation."""

new_sec_45 = """### 4.5 Question E: Audit Event Consistency & Dispatch Mutation Semantics (AUDIT-REV16-04)
* **Operational State Mutation Guarantees:**
  - `claim_approval_for_dispatch` mutates operational state in-place on `public.approval_outbox` and `public.approvals` within an atomic transaction.
  - It does NOT insert into `gateway_attestation_audit_records` (which is reserved exclusively for gateway ingress attestation nonces) or `operator_reconciliation_records` (which is reserved for manual overrides and Class C reconciliation).
  - No separate dispatch audit table exists in the 8-table schema. Operational tracking is maintained via outbox columns (`claimed_by_dispatcher_id`, `claim_lease_expires_at`, `dispatch_attempt`).
  - If candidate evaluation encounters an error, poison pill, or rollback, the entire candidate mutation rolls back, guaranteeing that no partial state mutation persists."""

assert old_sec_45 in text_lock, "old_sec_45 not found in lock matrix!"
text_lock = text_lock.replace(old_sec_45, new_sec_45)

# Update Section 4.3 Candidate Starvation Prevention
old_sec_43 = """### 4.3 Question C: Candidate Starvation Prevention
* **Problem:** Under high contention with dozens of dispatchers, a fixed `LIMIT 5` might repeatedly see busy candidates.
* **Resolution:**
  - Candidates are ordered deterministically by `o.tenant_id ASC, o.approval_id ASC` (and priority/scheduled_for).
  - Both Level 2 and Level 3 queries use `SKIP LOCKED`. Any candidate currently being modified by another transaction is skipped immediately rather than blocked.
  - If all 5 candidates in the window are busy or claimed, the function returns 0 rows, prompting the dispatcher daemon to execute an exponential backoff (10ms–100ms) or advance its cursor."""

new_sec_43 = """### 4.3 Question C: Candidate Starvation Prevention (AUDIT-REV16-03)
* **Problem:** Under high contention with multiple concurrent dispatchers, a narrow candidate discovery window (`LIMIT 5`) causes concurrent workers to snapshot the same busy head-of-line candidates, exhaust the 5 items via subtransaction skips (`70001`), and return 0 rows, starving eligible items 6+.
* **Resolution:**
  - The candidate discovery pool is expanded to `LIMIT 100` (`ORDER BY o.tenant_id ASC, o.approval_id ASC LIMIT 100`).
  - Both Level 2 and Level 3 queries use `SKIP LOCKED` inside isolated subtransaction savepoints (`BEGIN ... EXCEPTION WHEN SQLSTATE '70001' ... END`).
  - Concurrent dispatchers scan smoothly past busy items within the 100-item discovery pool, claiming subsequent available items with zero head-of-line blocking.
  - Upon securing a claim, the function immediately terminates the scan (`EXIT;`), minimizing transaction duration (~1ms) and lock holding times."""

assert old_sec_43 in text_lock, "old_sec_43 not found in lock matrix!"
text_lock = text_lock.replace(old_sec_43, new_sec_43)

with open(path_lock, 'w', encoding='utf-8') as f:
    f.write(text_lock)
print("Updated LOCK_ORDER_AND_TRANSACTION_MATRIX.md successfully!")


# 2. Update PRIVILEGE_AND_RLS_MATRIX.md
path_priv = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'
with open(path_priv, 'r', encoding='utf-8') as f:
    text_priv = f.read()

text_priv = text_priv.replace("**Document Version:** 1.6", "**Document Version:** 1.7")
text_priv = text_priv.replace("REVISION 1.6 REMEDIATION CANDIDATE", "REVISION 1.7 REMEDIATION CANDIDATE")

# Ensure reconcile_expired_class_c_outbox grants in the table reflect scheduler
old_rec_grant = "| `reconcile_expired_class_c_outbox` | `agentops_queue_admin` | `agentops_dispatcher`, `agentops_runtime` |"
new_rec_grant = "| `reconcile_expired_class_c_outbox` | `agentops_queue_admin` | `agentops_scheduler`, `agentops_dispatcher`, `agentops_runtime` |"
if old_rec_grant in text_priv:
    text_priv = text_priv.replace(old_rec_grant, new_rec_grant)

with open(path_priv, 'w', encoding='utf-8') as f:
    f.write(text_priv)
print("Updated PRIVILEGE_AND_RLS_MATRIX.md successfully!")


# 3. Update VERIFICATION_REQUIREMENTS.md
path_ver = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md'
with open(path_ver, 'r', encoding='utf-8') as f:
    text_ver = f.read()

text_ver = text_ver.replace("**Document Version:** 1.6", "**Document Version:** 1.7")
text_ver = text_ver.replace("REVISION 1.6 REMEDIATION CANDIDATE", "REVISION 1.7 REMEDIATION CANDIDATE")
text_ver = text_ver.replace("## 2. Test Requirements Inventory (73 Enumerated Test Cases)", "## 2. Test Requirements Inventory (77 Enumerated Canonical Test Cases)")

with open(path_ver, 'w', encoding='utf-8') as f:
    f.write(text_ver)
print("Updated VERIFICATION_REQUIREMENTS.md successfully!")

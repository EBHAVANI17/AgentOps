import os, re

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"

# ---------------------------------------------------------
# 1. Update PRIVILEGE_AND_RLS_MATRIX.md
# ---------------------------------------------------------
priv_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md")
with open(priv_path, "r", encoding="utf-8") as f:
    priv_text = f.read()

priv_text = priv_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
priv_text = priv_text.replace("Revision 1.3 Candidate", "Revision 1.5 Candidate")
priv_text = priv_text.replace("Document Version:** 1.3", "Document Version:** 1.5")
priv_text = priv_text.replace("Document Version:** 1.4", "Document Version:** 1.5")

priv_rev15_section = """
---

## 7. Queue Administration and BYPASSRLS Tenant Isolation (AUDIT-REV14-01)

### 7.1 The Threat Model of BYPASSRLS under PostgreSQL RLS
In PostgreSQL, roles possessing the `BYPASSRLS` attribute bypass all row-level security policies across all tables, regardless of whether `ENABLE ROW LEVEL SECURITY` or `FORCE ROW LEVEL SECURITY` is set on those tables. Setting the GUC parameter `agentops.authenticated_tenant` via `set_config` does **not** restrict queries executed under a `BYPASSRLS` role because RLS qual filters are completely skipped by the query planner.

The dedicated queue administration role `agentops_queue_admin` requires `BYPASSRLS` because it owns the background queue processing stored procedures (`claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`), which must scan `approval_outbox` across all tenants to discover unclaimed or expired work items.

### 7.2 Strict Application Boundary and Defense-in-Depth Guarantees
1. **NOLOGIN Prevents Direct Connection:** `agentops_queue_admin` is provisioned with `NOLOGIN`, preventing any direct client, application, or network login. It is utilized exclusively as the `SECURITY DEFINER` owner of the two queue functions.
2. **Explicit Compound Tenant Predicate Rule:** Because the query engine will not apply RLS qual filters under `agentops_queue_admin`, every downstream query, update, and insert in these procedures **must** enforce an explicit compound predicate:
   $$\text{WHERE } \text{table\_pk} = v\_pk \text{ AND } \text{tenant\_id} = v\_tenant\_id$$
3. **ROW_COUNT Diagnostics Verification:** Every state transition mutation executed under `agentops_queue_admin` captures `GET DIAGNOSTICS ... = ROW_COUNT` and asserts exact parity with expected affected rows (`ROW_COUNT = 1`). Any deviation immediately raises exception `55000` and aborts the transaction.

### 7.3 Mutation Predicate and Verification Matrix
| Procedure | Target Table | Operation | Enforced Predicate | Diagnostics Check | Failure Action |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `claim_approval_for_dispatch` | `approvals` | `SELECT ... FOR UPDATE` | `approval_id = v_outbox.approval_id AND tenant_id = v_tenant_id` | `NOT FOUND` handled | Fail outbox item closed |
| `claim_approval_for_dispatch` | `approval_worker_assignments` | `SELECT ... FOR UPDATE` | `approval_id = v_outbox.approval_id AND tenant_id = v_tenant_id AND is_active = true` | `NOT FOUND` handled | Fail outbox item closed |
| `claim_approval_for_dispatch` | `approval_outbox` | `UPDATE` (claim) | `outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id AND status = v_outbox.status` | `ROW_COUNT = 1` | `RAISE EXCEPTION 'OUTBOX_CLAIM_UPDATE_LOST'` |
| `claim_approval_for_dispatch` | `approval_worker_assignments` | `UPDATE` (lease) | `assignment_id = v_assignment.assignment_id AND tenant_id = v_tenant_id` | `ROW_COUNT = 1` | `RAISE EXCEPTION 'ASSIGNMENT_CLAIM_LEASE_UPDATE_LOST'` |
| `reconcile_expired_class_c_outbox` | `approval_worker_assignments` | `SELECT ... FOR UPDATE` | `approval_id = r.approval_id AND tenant_id = r.tenant_id AND is_active = true` | `FOUND` optional | Mark `lease_expired` if found |
| `reconcile_expired_class_c_outbox` | `approval_outbox` | `UPDATE` (timeout) | `outbox_id = r.outbox_id AND tenant_id = r.tenant_id AND status = r.status` | `ROW_COUNT = 1` | `RAISE EXCEPTION 'RECONCILIATION_ATOMIC_UPDATE_FAILED'` |
| `reconcile_expired_class_c_outbox` | `approvals` | `UPDATE` (hold) | `approval_id = r.approval_id AND tenant_id = r.tenant_id` | `ROW_COUNT = 1` | `RAISE EXCEPTION 'RECONCILIATION_ATOMIC_UPDATE_FAILED'` |
| `reconcile_expired_class_c_outbox` | `approval_worker_assignments` | `UPDATE` (fence) | `assignment_id = v_assignment.assignment_id AND tenant_id = r.tenant_id` | `ROW_COUNT = 1` | `RAISE EXCEPTION 'ASSIGNMENT_FENCE_UPDATE_FAILED'` |
"""

if "## 7. Queue Administration and BYPASSRLS Tenant Isolation" not in priv_text:
    priv_text += "\n" + priv_rev15_section

with open(priv_path, "w", encoding="utf-8") as f:
    f.write(priv_text)
print("PRIVILEGE_AND_RLS_MATRIX.md updated.")

# ---------------------------------------------------------
# 2. Update LOCK_ORDER_AND_TRANSACTION_MATRIX.md
# ---------------------------------------------------------
lock_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md")
with open(lock_path, "r", encoding="utf-8") as f:
    lock_text = f.read()

lock_text = lock_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
lock_text = lock_text.replace("Revision 1.3 Candidate", "Revision 1.5 Candidate")
lock_text = lock_text.replace("Document Version:** 1.3", "Document Version:** 1.5")
lock_text = lock_text.replace("Document Version:** 1.4", "Document Version:** 1.5")

lock_rev15_section = """
---

## 8. Action-ID Concurrency and Nested Exception Isolation (AUDIT-REV14-02)

### 8.1 Concurrency Gap between Advisory Locks and Action Uniqueness
The primary transaction serialization mechanism in `create_approval()` is a 64-bit session advisory lock derived from `(tenant_id, execution_id)`:
$$\text{key} = \text{MD5}(\text{length}(tenant\_id) \mathbin{\Vert} tenant\_id \mathbin{\Vert} execution\_id)[0..15]$$

While this advisory lock completely serializes concurrent requests presenting the **same** `execution_id`, it does **not** serialize requests that present **different** `execution_id`s but share the **same** `action_id`. In distributed systems where clients may generate duplicate actions across varying execution sessions, two concurrent requests can simultaneously acquire distinct advisory locks, pass the pre-lock uniqueness SELECT check, and race on insertion into `public.approvals`.

### 8.2 The 6 Concurrency Scenarios and Conflict Translation
To guarantee deterministic idempotency and prevent unhandled transaction aborts, insertion into `approvals` is wrapped in a nested `BEGIN ... EXCEPTION WHEN unique_violation THEN` block. The exception handler inspects `CONSTRAINT_NAME`:

| Scenario | Execution ID | Action ID | Payload / Attributes | Concurrency Behavior | Handler Execution & Outcome |
| :---: | :---: | :---: | :---: | :--- | :--- |
| **1** | Same | Same | Identical 9 fields | Serialized by advisory lock. Pre-lock check detects row. | Returns `DUPLICATE_APPROVAL_IGNORED` with existing IDs. |
| **2** | Same | Same | Differing fields | Serialized by advisory lock. Pre-lock check detects mismatch. | Raises `23505 CONFLICTING_APPROVAL_REQUEST`. |
| **3** | Different | Same | Identical or Differing | Distinct advisory locks acquired. Both pass pre-lock check; 2nd hits `uq_approval_action`. | Exception caught. Stacked diagnostic confirms `uq_approval_action`. Raises `23505 CONFLICTING_ACTION_REQUEST`. |
| **4** | Different | Same (Sequential) | Any | 1st transaction commits. 2nd transaction runs pre-lock SELECT query. | Pre-lock check detects existing action ID. Raises `23505 CONFLICTING_ACTION_REQUEST` prior to insert. |
| **5** | Same | Same (Concurrent Race) | Identical 9 fields | Rare edge case where pre-lock check misses; 2nd transaction hits `uq_approval_execution`. | Exception caught. Handler re-queries row, confirms all 9 fields match, and returns `DUPLICATE_APPROVAL_IGNORED`. |
| **6** | Unrelated | Unrelated | Constraint failure | Non-action, non-execution unique violation (or corrupted foreign key). | Exception caught. Constraint name does not match; re-raises original error code and message. |
"""

if "## 8. Action-ID Concurrency and Nested Exception Isolation" not in lock_text:
    lock_text += "\n" + lock_rev15_section

with open(lock_path, "w", encoding="utf-8") as f:
    f.write(lock_text)
print("LOCK_ORDER_AND_TRANSACTION_MATRIX.md updated.")

# ---------------------------------------------------------
# 3. Update RESULT_LIFECYCLE_AND_IDEMPOTENCY.md
# ---------------------------------------------------------
res_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md")
with open(res_path, "r", encoding="utf-8") as f:
    res_text = f.read()

res_text = res_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
res_text = res_text.replace("Revision 1.3 Candidate", "Revision 1.5 Candidate")
res_text = res_text.replace("Document Version:** 1.3", "Document Version:** 1.5")
res_text = res_text.replace("Document Version:** 1.4", "Document Version:** 1.5")

res_rev15_section = """
---

## 6. Queue Audit Event Model & Authoritative Reconciliation Schema (AUDIT-REV14-04)

### 6.1 Schema Conservation Guarantee (Strict 8-Table Inventory)
Rather than introducing a separate 9th database table for background queue telemetry, AgentOps V3.4.10 Revision 1.5 conserves the authoritative 8-table schema inventory by enhancing `public.operator_reconciliation_records` to serve as the unified, append-only operational reconciliation and dispatch audit ledger.

### 6.2 Schema Definition and Event Typing
`operator_reconciliation_records` incorporates three dedicated columns for queue lifecycle traceability:
1. `event_type TEXT NOT NULL`: Classifies the provenance of the reconciliation or dispatch event. Constrained to `('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation')`.
2. `outbox_id UUID`: Directly references the associated `approval_outbox` item, enabling instantaneous bidirectional join and audit trail reconstruction.
3. `actor_identifier TEXT NOT NULL`: Captures the executing entity identity (`p_dispatcher_instance_id` for dispatchers, `'system:queue_admin'` for automatic reconcilers, or `'operator:' || p_operator_actor_id` for human operators).

### 6.3 Operational Event Dispatch Lifecycle
```mermaid
flowchart TD
    subgraph Routine Dispatch Claim
        A1[Dispatcher Claims Outbox Item] -->|claim_approval_for_dispatch| A2[Update outbox & assignment]
        A2 --> A3[Insert Record: event_type='routine_dispatch_claim']
    end
    subgraph Automatic Class C Timeout
        B1[Scheduler Detects Expired Lease] -->|reconcile_expired_class_c_outbox| B2[Update outbox to ambiguous_timeout_hold]
        B2 --> B3[Insert Record: event_type='automatic_class_c_reconciliation']
    end
    subgraph Manual Operator Resolution
        C1[Operator Reviews External Evidence] -->|resolve_ambiguous_class_c_approval| C2[Update approval & outbox to terminal status]
        C2 --> C3[Insert Record: event_type='operator_resolution']
    end
```
"""

if "## 6. Queue Audit Event Model & Authoritative Reconciliation Schema" not in res_text:
    res_text += "\n" + res_rev15_section

with open(res_path, "w", encoding="utf-8") as f:
    f.write(res_text)
print("RESULT_LIFECYCLE_AND_IDEMPOTENCY.md updated.")

# ---------------------------------------------------------
# 4. Update FINDING_TRACEABILITY.md
# ---------------------------------------------------------
trace_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md")
with open(trace_path, "r", encoding="utf-8") as f:
    trace_text = f.read()

trace_text = trace_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
trace_text = trace_text.replace("Document Version:** 1.4", "Document Version:** 1.5")

rev14_findings_trace = """
### Revision 1.4 Adversarial Audit Findings Traceability (Remediated in Revision 1.5 Candidate)

| Finding ID | Severity | Target Area | Root Cause & Security Failure | Revision 1.5 Remediation & Evidence | Status |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **AUDIT-REV14-01** | CRITICAL | Queue Consumer Tenant Isolation under BYPASSRLS | Roles with `BYPASSRLS` completely skip RLS qual filters. Relying on GUC `set_config` without explicit compound predicates permitted potential cross-tenant row access. | Enforced explicit compound predicates (`AND tenant_id = v_tenant_id`) and strict `ROW_COUNT = 1` checks on all mutations across `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`. | **REMEDIATED** |
| **AUDIT-REV14-02** | HIGH | Action ID Uniqueness Concurrency Race | Advisory locks on `(tenant_id, execution_id)` do not serialize different execution IDs presenting the same `action_id`, permitting concurrent duplicate action insertion races. | Wrapped `public.approvals` insertion in nested `BEGIN ... EXCEPTION WHEN unique_violation THEN` block; translates `uq_approval_action` violations to `23505 CONFLICTING_ACTION_REQUEST` and re-evaluates `uq_approval_execution` for idempotency. | **REMEDIATED** |
| **AUDIT-REV14-03** | MEDIUM | Schema Drift Verification Completeness Expansion | `verify_schema_drift()` lacked assertions for procedure search_path (`proconfig`), worker foreign keys (`fk_assignments_worker`, `fk_results_worker`), trigger function, and DML revocations on remaining tables. | Expanded `verify_schema_drift()` to 46 catalog assertions; added `pg_proc.proconfig` pinned `search_path` checks for all 7 procedures, foreign keys to `system_actors`, trigger function check, and DML revocations on all 8 tables. | **REMEDIATED** |
| **AUDIT-REV14-04** | LOW | Dedicated Routine Queue Audit Logging | Routine dispatcher claims and automatic Class C lease reconciliations lacked structured audit logging in `operator_reconciliation_records`. | Retained authoritative 8-table schema while expanding `operator_reconciliation_records` with `event_type`, `outbox_id`, and `actor_identifier`; instrumented both queue procedures to emit immutable audit records. | **REMEDIATED** |
"""

if "AUDIT-REV14-01" not in trace_text:
    trace_text += "\n" + rev14_findings_trace

with open(trace_path, "w", encoding="utf-8") as f:
    f.write(trace_text)
print("FINDING_TRACEABILITY.md updated.")

# ---------------------------------------------------------
# 5. Update REMEDIATION_MATRIX.md
# ---------------------------------------------------------
rem_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md")
with open(rem_path, "r", encoding="utf-8") as f:
    rem_text = f.read()

rem_text = rem_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
rem_text = rem_text.replace("Document Version:** 1.4", "Document Version:** 1.5")
if "AUDIT-REV14-01" not in rem_text:
    rem_text += "\n" + rev14_findings_trace

with open(rem_path, "w", encoding="utf-8") as f:
    f.write(rem_text)
print("REMEDIATION_MATRIX.md updated.")

# ---------------------------------------------------------
# 6. Update SECURITY_REMEDIATION.md
# ---------------------------------------------------------
sec_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_SECURITY_REMEDIATION.md")
with open(sec_path, "r", encoding="utf-8") as f:
    sec_text = f.read()

sec_text = sec_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
sec_text = sec_text.replace("Document Version:** 1.4", "Document Version:** 1.5")
if "AUDIT-REV14-01" not in sec_text:
    sec_text += "\n" + rev14_findings_trace

with open(sec_path, "w", encoding="utf-8") as f:
    f.write(sec_text)
print("SECURITY_REMEDIATION.md updated.")

# ---------------------------------------------------------
# 7. Update CHANGELOG.md
# ---------------------------------------------------------
change_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_CHANGELOG.md")
with open(change_path, "r", encoding="utf-8") as f:
    change_text = f.read()

change_text = change_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
change_text = change_text.replace("Document Version:** 1.4", "Document Version:** 1.5")

changelog_rev15_entry = """
## [V3.4.10 — Revision 1.5 Candidate] — 2026-11-19

### Remediated
- **AUDIT-REV14-01 (Critical):** Corrected queue consumer tenant isolation under `BYPASSRLS`. Because roles with `BYPASSRLS` bypass RLS qual filters, `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` now enforce explicit compound tenant predicates (`AND tenant_id = v_tenant_id`) and strict `ROW_COUNT = 1` diagnostics verification on all internal mutations.
- **AUDIT-REV14-02 (High):** Eliminated the `action_id` uniqueness concurrency race in `create_approval()`. Wrapped `public.approvals` row insertion in a nested `BEGIN ... EXCEPTION WHEN unique_violation THEN` block. If `CONSTRAINT_NAME = 'uq_approval_action'`, it is cleanly translated to `23505 CONFLICTING_ACTION_REQUEST`; if `uq_approval_execution`, it re-evaluates all 9 immutable fields to return `DUPLICATE_APPROVAL_IGNORED` or `CONFLICTING_APPROVAL_REQUEST`.
- **AUDIT-REV14-03 (Medium):** Expanded `verify_schema_drift()` from 38 to 46 authoritative catalog assertions. Added verification of pinned `search_path` (`proconfig`) across all 7 stored procedures, foreign key references to `system_actors` (`fk_assignments_worker`, `fk_results_worker`), trigger function existence, and zero-DML revocation across all 8 core tables.
- **AUDIT-REV14-04 (Low):** Implemented dedicated routine queue audit logging within the conserved 8-table schema. Extended `public.operator_reconciliation_records` with `event_type`, `outbox_id`, and `actor_identifier`. Instrumented `claim_approval_for_dispatch` (`routine_dispatch_claim`) and `reconcile_expired_class_c_outbox` (`automatic_class_c_reconciliation`) to log immutable operational audit records.
"""

if "[V3.4.10 — Revision 1.5 Candidate]" not in change_text:
    h_idx = change_text.find("# AgentOps Phase 2.5")
    insert_pos = change_text.find("\n\n", h_idx) + 2
    change_text = change_text[:insert_pos] + changelog_rev15_entry + "\n" + change_text[insert_pos:]

with open(change_path, "w", encoding="utf-8") as f:
    f.write(change_text)
print("CHANGELOG.md updated.")

# ---------------------------------------------------------
# 8. Update CRYPTOGRAPHIC_BINDING_SPECIFICATION.md
# ---------------------------------------------------------
crypto_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md")
with open(crypto_path, "r", encoding="utf-8") as f:
    crypto_text = f.read()

crypto_text = crypto_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
crypto_text = crypto_text.replace("Revision 1.3 Candidate", "Revision 1.5 Candidate")
crypto_text = crypto_text.replace("Document Version:** 1.3", "Document Version:** 1.5")
crypto_text = crypto_text.replace("Document Version:** 1.4", "Document Version:** 1.5")

with open(crypto_path, "w", encoding="utf-8") as f:
    f.write(crypto_text)
print("CRYPTOGRAPHIC_BINDING_SPECIFICATION.md updated.")

# ---------------------------------------------------------
# 9. Update VERIFICATION_REQUIREMENTS.md & VERIFICATION_REPORT.md
# ---------------------------------------------------------
for v_fn in ["PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md", "PHASE_2_5_V3_4_10_VERIFICATION_REPORT.md"]:
    v_path = os.path.join(docs_dir, v_fn)
    with open(v_path, "r", encoding="utf-8") as f:
        v_text = f.read()
    v_text = v_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
    v_text = v_text.replace("Revision 1.3 Candidate", "Revision 1.5 Candidate")
    v_text = v_text.replace("Document Version:** 1.3", "Document Version:** 1.5")
    v_text = v_text.replace("Document Version:** 1.4", "Document Version:** 1.5")
    with open(v_path, "w", encoding="utf-8") as f:
        f.write(v_text)
    print(f"{v_fn} updated.")

# ---------------------------------------------------------
# 10. Update ARCHITECTURE.md
# ---------------------------------------------------------
arch_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_ARCHITECTURE.md")
contract_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md")

with open(contract_path, "r", encoding="utf-8") as f:
    contract_text = f.read()

with open(arch_path, "r", encoding="utf-8") as f:
    arch_text = f.read()

arch_text = arch_text.replace("Revision 1.4 Candidate", "Revision 1.5 Candidate")
arch_text = arch_text.replace("Revision 1.3 Candidate", "Revision 1.5 Candidate")
arch_text = arch_text.replace("Document Version:** 1.3", "Document Version:** 1.5")
arch_text = arch_text.replace("Document Version:** 1.4", "Document Version:** 1.5")

# Synchronize SQL contract inside ARCHITECTURE.md
c_start = contract_text.find("```sql")
c_end = contract_text.rfind("```")
if c_start != -1 and c_end != -1:
    contract_sql = contract_text[c_start:c_end+3]
    # In ARCHITECTURE.md, locate the embedded SQL contract block
    # Look for Section 2.2 or Section 8
    idx = arch_text.find("### 2.2 Complete Executable Database Privilege Bootstrap")
    if idx != -1:
        sql_start = arch_text.find("```sql", idx)
        h3_idx = arch_text.find("## 3. Authoritative Worker Assignment", sql_start)
        if sql_start != -1 and h3_idx != -1:
            arch_text = arch_text[:sql_start] + contract_sql + "\n\n" + arch_text[h3_idx:]
            print("ARCHITECTURE.md SQL block in Section 2.2 updated.")
    # Also check if there is another contract block in Section 8
    sql_header = "## 8. Authoritative Production SQL Contract"
    h_idx = arch_text.find(sql_header)
    if h_idx != -1:
        a_sql_start = arch_text.find("```sql", h_idx)
        a_sql_end = arch_text.find("## 9.", a_sql_start)
        if a_sql_end != -1:
            arch_text = arch_text[:a_sql_start] + contract_sql + "\n\n" + arch_text[a_sql_end:]
            print("ARCHITECTURE.md SQL block in Section 8 updated.")

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(arch_text)
print("ARCHITECTURE.md updated successfully.")

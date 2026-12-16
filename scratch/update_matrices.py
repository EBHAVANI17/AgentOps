import os

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"

# 1. Update PRIVILEGE_AND_RLS_MATRIX.md
priv_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md")
with open(priv_path, "r", encoding="utf-8") as f:
    priv_text = f.read()

priv_text = priv_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
priv_text = priv_text.replace("Revision 1.3", "Revision 1.4")

queue_admin_section = """
### 4. Dedicated Queue-Consumer Privilege Architecture (AUDIT-REV13-02)

To enable cross-tenant background processing (`claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`) under strict fail-closed RLS without weakening table policies, Revision 1.4 establishes a dedicated queue administrative architecture:

- **Role Definition:** `CREATE ROLE agentops_queue_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;`
- **NOLOGIN Enforcement:** The role cannot authenticate directly over client connections.
- **Function Ownership:** `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` are owned by `agentops_queue_admin` and execute with `SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp`.
- **Minimal Table Privileges:** `agentops_queue_admin` is granted only `SELECT, UPDATE` on `approval_outbox`, `approvals`, `approval_worker_assignments`, and `INSERT` on `operator_reconciliation_records`. Direct DML is denied to all login roles.
- **Queue Claim Isolation:** When the queue function executes, `BYPASSRLS` permits scanning `approval_outbox` across tenants. Immediately upon claiming a row `v_outbox`, the procedure executes `PERFORM set_config('agentops.authenticated_tenant', v_outbox.tenant_id, true);`, binds all subsequent row operations to that tenant, asserts tenant consistency, and executes state updates atomically.

### 5. Strict Tenant Context Sequencing & Trust Boundary (AUDIT-REV13-01)

1. **Gateway Attestation & HMAC Verification:** Caller supplies Gateway HMAC attestation binding `p_caller_tenant_id` and request digest. Stored procedure asserts secret format (`^[0-9a-fA-F]{64}$`), decodes to 32 bytes, and verifies HMAC in constant time.
2. **Context Establishment:** `PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);` is called strictly AFTER HMAC verification succeeds.
3. **Tenant-Scoped Audit Insertion:** `INSERT INTO public.gateway_attestation_audit_records` executes under authenticated tenant context, satisfying fail-closed RLS `WITH CHECK` predicates.
4. **Trust Boundary Separation:** Authorization policy evaluation is performed in the Gateway TCB. The database does not evaluate authorization rules; it enforces cryptographic attestation, records attestation digests, and isolates tenant rows.
"""

if "agentops_queue_admin" not in priv_text:
    priv_text += "\n" + queue_admin_section

with open(priv_path, "w", encoding="utf-8") as f:
    f.write(priv_text)
print("PRIVILEGE_AND_RLS_MATRIX.md updated.")

# 2. Update LOCK_ORDER_AND_TRANSACTION_MATRIX.md
lock_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md")
with open(lock_path, "r", encoding="utf-8") as f:
    lock_text = f.read()

lock_text = lock_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
lock_text = lock_text.replace("Revision 1.3", "Revision 1.4")

advisory_update = """
### 4. Delimiter-Safe 64-Bit Advisory Lock & Birthday-Bound Collision Analysis (REV12-04, AUDIT-REV13-08)

To serialize concurrent identical approval creation without risk of delimiter ambiguity, Revision 1.4 specifies:
```sql
PERFORM pg_advisory_xact_lock(('x' || substr(md5('agentops:approval_creation:' || length(p_caller_tenant_id)::text || ':' || p_caller_tenant_id || ':' || p_execution_id::text), 1, 16))::bit(64)::bigint);
```

- **Delimiter Ambiguity Elimination:** Length-prefixing `length(p_caller_tenant_id)::text` guarantees that colons in tenant IDs cannot cause ambiguous compound keys.
- **Birthday-Bound Collision Probabilities ($N = 2^{64}$):**
  - For $k = 1,000$ distinct keys: $P \\approx \\frac{1000 \\times 999}{2 \\times 2^{64}} \\approx 2.71 \\times 10^{-14}$
  - For $k = 100,000$ distinct keys: $P \\approx \\frac{10^5 \\times (10^5-1)}{2 \\times 2^{64}} \\approx 2.71 \\times 10^{-10}$
  - For $k = 1,000,000$ distinct keys: $P \\approx \\frac{10^6 \\times (10^6-1)}{2 \\times 2^{64}} \\approx 2.71 \\times 10^{-8}$
  - The threshold $P < 10^{-15}$ holds strictly when $k \\le 192$ concurrent keys.
- **Deadlock Preclusion:** `create_approval` acquires only a single advisory lock per transaction at Level 0 before acquiring any table rows. No nested advisory locks are ever requested, eliminating deadlock cycles.
"""

if "Delimiter-Safe 64-Bit Advisory Lock" not in lock_text:
    lock_text += "\n" + advisory_update

with open(lock_path, "w", encoding="utf-8") as f:
    f.write(lock_text)
print("LOCK_ORDER_AND_TRANSACTION_MATRIX.md updated.")

# 3. Update RESULT_LIFECYCLE_AND_IDEMPOTENCY.md
res_path = os.path.join(docs_dir, "PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md")
with open(res_path, "r", encoding="utf-8") as f:
    res_text = f.read()

res_text = res_text.replace("Revision 1.3 Candidate", "Revision 1.4 Candidate")
res_text = res_text.replace("Revision 1.3", "Revision 1.4")

idempotency_update = """
### 4. Complete Approval Creation Idempotency & Action Conflict Contract (REV12-03, AUDIT-REV13-04)

Revision 1.4 enforces exhaustive duplicate detection across all immutable request identity fields:
1. **Action Conflict Detection:** Checks if `p_action_id` already exists under a differing `execution_id`. If so, immediately raises `23505 CONFLICTING_ACTION_REQUEST` rather than leaking raw database uniqueness errors.
2. **Exhaustive Immutable Comparison:** For an existing `(tenant_id, execution_id)` row, compares:
   - `action_id`
   - `tool_identifier`
   - `tool_version`
   - `tool_contract_digest`
   - `tool_arguments_digest`
   - `execution_binding_digest`
   - `provider_capability_class`
   - `expires_at`
   - `payload_snapshot` (JSONB structural equality)
   If all 9 fields match: returns existing approval record with status `'DUPLICATE_APPROVAL_IGNORED'`.
   If any field differs: raises `23505 CONFLICTING_APPROVAL_REQUEST`.
"""

if "Complete Approval Creation Idempotency" not in res_text:
    res_text += "\n" + idempotency_update

with open(res_path, "w", encoding="utf-8") as f:
    f.write(res_text)
print("RESULT_LIFECYCLE_AND_IDEMPOTENCY.md updated.")

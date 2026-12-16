import os

base_dir = "agentops-platform"
roadmap_path = os.path.join(base_dir, "docs", "AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md")

with open(roadmap_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update Outbox Administrative Redrive in Section 2.2 / Item 6 (D63-05)
old_redrive = """     -- 5. Outbox Administrative Redrive Query (SRE Operator / Outbox Manager):
     UPDATE public.transactional_outbox
     SET is_poison = FALSE,
         publish_attempts = 0,
         claimed_by = NULL,
         lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
         lease_expires_at = NULL,
         next_attempt_at = CLOCK_TIMESTAMP(),
         last_error = 'Administratively redriven by operator at ' || CLOCK_TIMESTAMP()::text
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND is_poison = TRUE;"""

new_redrive = """     -- 5. Outbox Administrative Redrive Query with Concurrency & Active-Lease Safeguards (DEF-06, D63-05):
     -- Requires: (1) is_poison = TRUE, (2) no active publisher lease (expired or null), (3) atomic CAS, (4) immutable audit record.
     UPDATE public.transactional_outbox
     SET is_poison = FALSE,
         publish_attempts = 0,
         claimed_by = NULL,
         lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
         lease_expires_at = NULL,
         next_attempt_at = CLOCK_TIMESTAMP(),
         last_error = 'Administratively redriven by operator ' || :admin_principal_id || ' at ' || CLOCK_TIMESTAMP()::text || '. Reason: ' || :redrive_reason
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND is_poison = TRUE
       AND (lease_expires_at IS NULL OR lease_expires_at < CLOCK_TIMESTAMP());"""

assert old_redrive in text, "Could not find old_redrive in roadmap"
text = text.replace(old_redrive, new_redrive)

# 2. Update Revision c03 for business_operation_key & partial unique index (D63-03, D63-02)
old_c03 = """  3. Create `public.side_effect_records` with composite FK `(tenant_id, invocation_id)`, composite unique constraint `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)`, and status check constraints."""

new_c03 = """  3. Create `public.side_effect_records` with composite FK `(tenant_id, invocation_id)`, composite unique constraint `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)`, partial unique index `CREATE UNIQUE INDEX idx_side_effects_business_op ON public.side_effect_records (tenant_id, business_operation_key) WHERE business_operation_key IS NOT NULL AND side_effect_status IN ('PENDING', 'COMMITTED');` (D63-03), and status check constraint `CHECK (side_effect_status IN ('PENDING', 'COMMITTED', 'REJECTED', 'UNKNOWN', 'COMPENSATED'))` (D63-02)."""

assert old_c03 in text, "Could not find old_c03 in roadmap"
text = text.replace(old_c03, new_c03)

# 3. Update Revision a01 / Administrative session reaper in Section 3
idx_rev_a01 = text.find('### Revision 1: `migrations/versions/a01_core_tenancy_and_identity.py`')
idx_rev_b02 = text.find('### Revision 2: `migrations/versions/b02_workflows_and_tasks.py`')
assert idx_rev_a01 != -1 and idx_rev_b02 != -1, "Could not find Revision 1 block"

# In Revision 1, add session reaper security qualification note
note_reaper = """
- **Session Reaper Security Qualification (D63-06):** Role `agentops_session_reaper` is granted `pg_signal_backend`. Because PostgreSQL does not natively filter signaling per target role, the application webhook strictly enforces target validation (`WHERE pid = :target_pid AND usename = 'agentops_catalog_admin' AND datname = current_database()`), SPIFFE mTLS authentication, and 30s nonce replay protection."""

if "- **Postconditions:**" in text[idx_rev_a01:idx_rev_b02]:
    text = text[:idx_rev_b02] + note_reaper + "\n\n" + text[idx_rev_b02:]
    print("Added session reaper qualification to Revision 1!")

with open(roadmap_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Saved updated Implementation Roadmap for Day 6.4!")

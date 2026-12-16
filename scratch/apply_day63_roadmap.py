import os

base_dir = "agentops-platform"
roadmap_path = os.path.join(base_dir, "docs", "AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md")

with open(roadmap_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update Outbox queries in Section 2.2 / Item 6
idx1 = text.find('Sentinel Zero-UUID & Lease Fencing on Completion')
idx2 = text.find('## 3. Proposed Alembic Migration Blueprint', idx1)

if idx1 != -1 and idx2 != -1:
    # We replace from idx1 - 5 (which includes "   - **") to idx2 - 6 (before "---\n\n## 3.")
    start_pos = text.rfind('   - **', 0, idx1)
    end_pos = text.rfind('---\n\n', idx1, idx2)
    
    new_outbox_block = """   - **Comprehensive Publisher Identity, Generation & Lease Ownership CAS Predicates (DAY6-CC-10, DEF-06):**
     The zero-UUID (`'00000000-0000-0000-0000-000000000000'::UUID`) is an explicit platform sentinel indicating that an outbox record is currently unclaimed/idle. Every claim query allocates a fresh `gen_random_uuid()` for `lease_generation`. Every claim-owned mutation executed by a publisher daemon must bind the complete ownership predicate:
     `created_at = :created_at AND tenant_id = :tenant_id AND id = :id AND claimed_by = :publisher_id AND lease_generation = :lease_generation AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID AND lease_expires_at > CLOCK_TIMESTAMP()`.

     ```sql
     -- 1. Fenced Heartbeat CAS (Max Batch <= 50):
     UPDATE public.transactional_outbox
     SET lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds'
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_generation = :lease_generation
       AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID
       AND lease_expires_at > CLOCK_TIMESTAMP()
       AND published = FALSE;

     -- 2. Fenced Completion CAS:
     UPDATE public.transactional_outbox
     SET published = TRUE,
         published_at = CLOCK_TIMESTAMP()
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_generation = :lease_generation
       AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID
       AND lease_expires_at > CLOCK_TIMESTAMP()
       AND published = FALSE;

     -- 3. Fenced Transient Failure & Exponential Retry Scheduling CAS:
     UPDATE public.transactional_outbox
     SET publish_attempts = publish_attempts + 1,
         next_attempt_at = CLOCK_TIMESTAMP() + (INTERVAL '1 second' * POWER(2, LEAST(publish_attempts + 1, 6))) + (random() * INTERVAL '1 second'),
         claimed_by = NULL,
         lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
         lease_expires_at = NULL,
         last_error = :error_detail
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_generation = :lease_generation
       AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID
       AND lease_expires_at > CLOCK_TIMESTAMP();

     -- 4. Fenced Poison-Message Quarantine CAS (After 5 Consecutive Failures):
     UPDATE public.transactional_outbox
     SET is_poison = TRUE,
         dead_lettered_at = CLOCK_TIMESTAMP(),
         claimed_by = NULL,
         lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
         lease_expires_at = NULL,
         last_error = 'Quarantined to dead-letter: ' || :error_detail
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_generation = :lease_generation
       AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID
       AND lease_expires_at > CLOCK_TIMESTAMP()
       AND publish_attempts >= 5;

     -- 5. Outbox Administrative Redrive Query (SRE Operator / Outbox Manager):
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
       AND is_poison = TRUE;
     ```
     If zero rows are modified on publisher queries, the lease expired, was preempted, or presented a zero-UUID sentinel; the stale publisher aborts immediately without committing false status.
   - **Contractual Guarantee — At-Least-Once Delivery with Idempotent Consumer Processing:** The platform explicitly guarantees **At-Least-Once Delivery**. If a publisher pushes to Kafka/SNS but the database update fails, duplicate dispatch may occur. Downstream consumers **MUST** implement idempotent deduplication using Table 23 `transactional_inbox` on `(tenant_id, message_id)`. The platform explicitly disclaims impossible external exactly-once delivery.\n\n"""
    text = text[:start_pos] + new_outbox_block + text[end_pos:]
    print("Replaced outbox block successfully!")
else:
    print(f"Could not find outbox block slice: idx1={idx1}, idx2={idx2}")

# 2. Update Revision e05 default privileges for DEF-01
old_priv_review = """    5. *Default Privileges:* `ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;` prevents future object privilege bleed."""

new_priv_review = """    5. *Multi-Role Default Privileges (DEF-01):* In PostgreSQL, default privileges are associated with the specific role that creates the object. To prevent future privilege bleed across all potential object-creating roles, default privileges must be revoked for every creator role:
       ```sql
       ALTER DEFAULT PRIVILEGES FOR ROLE agentops_admin IN SCHEMA public 
       REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;

       ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public 
       REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;

       ALTER DEFAULT PRIVILEGES FOR ROLE agentops_catalog_admin IN SCHEMA public 
       REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;
       ```"""

if old_priv_review in text:
    text = text.replace(old_priv_review, new_priv_review)
    print("Replaced default privileges successfully!")
else:
    print("Could not find old_priv_review")

# 3. Update Revision c03 for Table 12 unique constraint
old_c03 = """  3. Create `public.side_effect_records` with composite FK `(tenant_id, invocation_id)` and status check constraints."""
new_c03 = """  3. Create `public.side_effect_records` with composite FK `(tenant_id, invocation_id)`, composite unique constraint `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)`, and status check constraints."""

if old_c03 in text:
    text = text.replace(old_c03, new_c03)
    print("Replaced c03 successfully!")
else:
    print("Could not find old_c03")

with open(roadmap_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Saved updated Implementation Roadmap!")

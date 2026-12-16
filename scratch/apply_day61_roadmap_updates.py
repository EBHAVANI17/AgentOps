import os

base_dir = 'agentops-platform'

# ==============================================================================
# 1. UPDATE AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md
# ==============================================================================
roadmap_path = os.path.join(base_dir, 'docs', 'AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md')
with open(roadmap_path, 'r', encoding='utf-8') as f:
    roadmap = f.read()

# 1a. Update Outbox in Section 2.2.6 (DAY6-CC-10)
old_outbox_block = """   - **Lease Fencing on Completion:** When a publisher successfully dispatches an event to the external broker, it marks the record published using a CAS update validating active lease ownership:
     ```sql
     UPDATE public.transactional_outbox
     SET published = TRUE,
         published_at = CLOCK_TIMESTAMP()
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_generation = :lease_generation
       AND lease_expires_at >= CLOCK_TIMESTAMP();
     ```
     If zero rows are modified, the lease expired and another publisher reclaimed the message; the stale publisher aborts without committing false status.
   - **Contractual Guarantee — At-Least-Once Delivery with Idempotent Consumer Processing:** The platform explicitly guarantees **At-Least-Once Delivery**. If a publisher pushes to Kafka/SNS but the database update fails, duplicate dispatch may occur. Downstream consumers **MUST** implement idempotent deduplication using Table 23 `transactional_inbox` on `(tenant_id, message_id)`. The platform explicitly disclaims impossible external exactly-once delivery.
   - **Batch Sizing & Heartbeat:** Maximum batch size is capped at 50 messages (`:batch_size <= 50`). Long-running dispatch loops run a background heartbeat task executing `UPDATE public.transactional_outbox SET lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds' WHERE claimed_by = :publisher_id AND published = FALSE;` to prevent lease expiration during broker latency spikes.
   - **Retry Jitter & Poison Isolation:** On transient broker failure, workers compute `next_attempt_at = CLOCK_TIMESTAMP() + (INTERVAL '1 second' * POWER(2, LEAST(publish_attempts, 6))) + (random() * INTERVAL '1 second')`. After 5 consecutive failures, the message transitions to `is_poison = TRUE`, `dead_lettered_at = CLOCK_TIMESTAMP()`, preventing Head-of-Line blocking while preserving the full failure history in `last_error`."""

new_outbox_block = """   - **Sentinel Zero-UUID & Lease Fencing on Completion (DAY6-CC-10):** The zero-UUID (`'00000000-0000-0000-0000-000000000000'::UUID`) is an explicit platform sentinel indicating that an outbox record is currently unclaimed/idle. Every claim query generates a fresh `gen_random_uuid()` for `lease_generation`. When a publisher successfully dispatches an event to the external broker, it marks the record published using a CAS update validating active lease ownership, verifying both the claimed token and confirming that the lease generation is strictly non-sentinel:
     ```sql
     UPDATE public.transactional_outbox
     SET published = TRUE,
         published_at = CLOCK_TIMESTAMP()
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_generation = :lease_generation
       AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID
       AND lease_expires_at >= CLOCK_TIMESTAMP();
     ```
     If zero rows are modified, the lease expired, was preempted, or presented a zero-UUID sentinel; the stale publisher aborts immediately without committing false status.
   - **Contractual Guarantee — At-Least-Once Delivery with Idempotent Consumer Processing:** The platform explicitly guarantees **At-Least-Once Delivery**. If a publisher pushes to Kafka/SNS but the database update fails, duplicate dispatch may occur. Downstream consumers **MUST** implement idempotent deduplication using Table 23 `transactional_inbox` on `(tenant_id, message_id)`. The platform explicitly disclaims impossible external exactly-once delivery.
   - **Fenced Heartbeat Protocol (DAY6-CC-10):** Maximum batch size is capped at 50 messages (`:batch_size <= 50`). Long-running dispatch loops run a background heartbeat task executing a fenced CAS update that validates `claimed_by`, matching `lease_generation`, and non-sentinel status:
     ```sql
     UPDATE public.transactional_outbox
     SET lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds'
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_generation = :lease_generation
       AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID
       AND lease_expires_at >= CLOCK_TIMESTAMP()
       AND published = FALSE;
     ```
   - **Fenced Transient Failure Handling & Lease Release (DAY6-CC-10):** On transient broker dispatch failure, the publisher releases the record back to the claimable pool with exponential backoff and jitter, atomically resetting `claimed_by` to `NULL` and `lease_generation` back to the sentinel zero-UUID, guarded by active lease ownership:
     ```sql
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
       AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID;
     ```
     After 5 consecutive failures, the background reaper marks `is_poison = TRUE`, `dead_lettered_at = CLOCK_TIMESTAMP()`, preventing Head-of-Line blocking while preserving the full failure history in `last_error`."""

assert old_outbox_block in roadmap, "old_outbox_block not found in roadmap"
roadmap = roadmap.replace(old_outbox_block, new_outbox_block)

# 1b. Update e05 Existing Table Transition & Role Switching (DAY6-CC-02)
old_e05_block = """    -- 1. Rename historical unpartitioned table
    ALTER TABLE public.audit_events RENAME TO audit_events_historical_v3;

    -- 2. Revoke all modification privileges from all runtime roles and PUBLIC
    REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.audit_events_historical_v3 FROM PUBLIC, agentops_runtime, agentops_app_role;

    -- 3. Revoke default privileges in public schema to prevent inherited mutation grants
    ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM agentops_runtime, agentops_app_role;

    -- 4. Grant strictly SELECT to runtime and audit investigation roles
    GRANT SELECT ON TABLE public.audit_events_historical_v3 TO agentops_runtime, agentops_app_role;

    -- 5. Drop historical tenant insert RLS policy
    DROP POLICY IF EXISTS audit_events_tenant_insert ON public.audit_events_historical_v3;

    -- 6. Maintain and enforce SELECT RLS policy
    ALTER TABLE public.audit_events_historical_v3 ENABLE ROW LEVEL SECURITY;
    ALTER TABLE public.audit_events_historical_v3 FORCE ROW LEVEL SECURITY;

    -- 7. Add defense-in-depth trigger rejecting any INSERT statements on historical table
    CREATE TRIGGER trg_audit_events_historical_no_insert
    BEFORE INSERT ON public.audit_events_historical_v3
    FOR EACH STATEMENT
    EXECUTE FUNCTION public.reject_audit_event_mutation();
    ```
    Historical audit logs are preserved permanently read-only and queryable for forensic continuity, while new canonical Table 24 `public.audit_events` receives all new append-only events."""

new_e05_block = """    -- 1. Rename historical unpartitioned table
    ALTER TABLE public.audit_events RENAME TO audit_events_historical_v3;

    -- 2. Target Revocation Specifically to Historical Table (DAY6-CC-02)
    -- Under no circumstances is a broad schema-level REVOKE ALL ON ALL TABLES issued, which would break active runtime tables (tasks, principals, etc.)
    REVOKE ALL PRIVILEGES ON TABLE public.audit_events_historical_v3 FROM PUBLIC, agentops_runtime, agentops_app_role;

    -- 3. Grant strictly read-only SELECT to audit and runtime roles
    GRANT SELECT ON TABLE public.audit_events_historical_v3 TO agentops_auditor, agentops_runtime, agentops_app_role;

    -- 4. Drop historical tenant insert RLS policy
    DROP POLICY IF EXISTS audit_events_tenant_insert ON public.audit_events_historical_v3;

    -- 5. Maintain and enforce SELECT RLS policy
    ALTER TABLE public.audit_events_historical_v3 ENABLE ROW LEVEL SECURITY;
    ALTER TABLE public.audit_events_historical_v3 FORCE ROW LEVEL SECURITY;

    -- 6. Add defense-in-depth trigger rejecting any INSERT statements on historical table
    CREATE TRIGGER trg_audit_events_historical_no_insert
    BEFORE INSERT ON public.audit_events_historical_v3
    FOR EACH STATEMENT
    EXECUTE FUNCTION public.reject_audit_event_mutation();
    ```
    *Targeted Privilege & Role-Switching Invariants (DAY6-CC-02):*
    1. *Targeted Object Scope:* Revocations in `e05` are strictly isolated to `public.audit_events_historical_v3`. Runtime application roles (`agentops_runtime`, `agentops_app_role`) explicitly retain all required operational permissions (`SELECT, INSERT, UPDATE, DELETE`) on active production tables (`tasks`, `agent_executions`, `principals`, etc.).
    2. *NOINHERIT and SET ROLE Defense:* While `agentops_app_role` is created with `NOINHERIT`, PostgreSQL `NOINHERIT` prevents automatic privilege inheritance but does *not* prevent an explicit `SET ROLE` if membership was granted. Therefore, the security specification strictly prohibits granting `agentops_app_role` membership in `agentops_admin`, `agentops_catalog_admin`, or `postgres`. Any attempt to execute `SET ROLE agentops_admin` or `SET ROLE agentops_catalog_admin` throws `ERROR: permission denied to set role`.
    3. *Audit Log Continuity:* Historical audit logs are preserved permanently read-only and queryable for forensic continuity, while new canonical Table 24 `public.audit_events` receives all new append-only events."""

assert old_e05_block in roadmap, "old_e05_block not found in roadmap"
roadmap = roadmap.replace(old_e05_block, new_e05_block)

# 1c. Add Rollback Limitation Boundary to Section 5.1.6
old_516_block = """#### 5.1.6 Proposed Migration Sequence (from Historical Baseline `881bcb83d7fa`)
Execute Revisions `a01` through `e05` strictly in sequence in `migrations/versions/`:
1. `a01`: Core Tenancy & Identity (Tables 1, 2, 3, 16, 17, 18) - Down revision `881bcb83d7fa`. Alters existing `public.agents` adding canonical columns; deprecates `public.agent_credentials`; creates Table 16 with asymmetric RLS barring tenant global writes (DAY5-CC-02, DAY5-CC-04).
2. `b02`: Workflows & Tasks (Tables 4, 5, 6, 7, 8, 9) - Down revision `a01`. Creates Table 6 with `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'` (DAY5-CC-06).
3. `c03`: Tools, Side Effects & Approvals (Tables 10, 11, 12, 13, 14, 15) - Down revision `b02`. Creates Table 11 with canonical argument hash, effective arguments, and logical invocation ID (DAY5-CC-08).
4. `d04`: Memory & Evaluation (Tables 19, 20, 21) - Down revision `c03`. Creates Table 19 with LIST partitioning and PK `(tenant_id, id)` (DAY5-CC-03).
5. `e05`: Messaging & Audit (Tables 22, 23, 24) - Down revision `d04`. Renames existing unpartitioned `public.audit_events` to `audit_events_historical_v3`; creates Table 22 with RANGE partitioning on `created_at` (PK `(created_at, tenant_id, id)` and poison columns); creates Table 24 with RANGE partitioning on `timestamp` (PK `(timestamp, tenant_id, id)` and defense-in-depth trigger) (DAY5-CC-02, DAY5-CC-03, DAY5-CC-05, DAY5-CC-10)."""

new_516_block = """#### 5.1.6 Proposed Migration Sequence (from Historical Baseline `881bcb83d7fa`)
Execute Revisions `a01` through `e05` strictly in sequence in `migrations/versions/`:
1. `a01`: Core Tenancy & Identity (Tables 1, 2, 3, 16, 17, 18) - Down revision `881bcb83d7fa`. Alters existing `public.agents` adding canonical columns; deprecates `public.agent_credentials`; creates Table 16 with asymmetric RLS barring tenant global writes (DAY5-CC-02, DAY5-CC-04).
2. `b02`: Workflows & Tasks (Tables 4, 5, 6, 7, 8, 9) - Down revision `a01`. Creates Table 6 with `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'` (DAY5-CC-06).
3. `c03`: Tools, Side Effects & Approvals (Tables 10, 11, 12, 13, 14, 15) - Down revision `b02`. Creates Table 11 with canonical argument hash, effective arguments, and logical invocation ID (DAY5-CC-08).
4. `d04`: Memory & Evaluation (Tables 19, 20, 21) - Down revision `c03`. Creates Table 19 with LIST partitioning and PK `(tenant_id, id)` (DAY5-CC-03).
5. `e05`: Messaging & Audit (Tables 22, 23, 24) - Down revision `d04`. Renames existing unpartitioned `public.audit_events` to `audit_events_historical_v3`; creates Table 22 with RANGE partitioning on `created_at` (PK `(created_at, tenant_id, id)` and poison columns); creates Table 24 with RANGE partitioning on `timestamp` (PK `(timestamp, tenant_id, id)` and defense-in-depth trigger) (DAY5-CC-02, DAY5-CC-03, DAY5-CC-05, DAY5-CC-10).

##### 5.1.6.1 Rollback Architecture and Limitation Boundaries (Alembic Downgrade vs State Recovery)
Alembic migration scripts define symmetrical `upgrade()` and `downgrade()` routines. However, platform engineering governance formally establishes the operational limitations of schema-level rollback:
1. **Schema DDL Reversibility:** Alembic `downgrade()` reverses schema DDL structure (dropping newly created tables like `public.audit_events`, restoring `audit_events_historical_v3` to `audit_events`, removing newly added columns, and dropping triggers).
2. **External Side-Effect Irreversibility:** Schema downgrades **cannot** undo or reverse external side effects (e.g., third-party tool invocations, payment gateway charges, external webhook dispatches) that occurred while the migration was active.
3. **Destructive Application Data Transformations:** Schema downgrades **cannot** automatically reconstruct corrupted or destructively mutated business data if application code performed irreversible schema backfills.
4. **Mandatory State Recovery Architecture:**
   - External tool side effects require distributed saga compensating transactions (`COMPENSATED` in `public.side_effect_records`).
   - Database state restoration requires PostgreSQL Point-In-Time-Recovery (PITR) to pre-migration Log Sequence Numbers (LSN) or WAL archive checkpoints.
   - Pre-migration verification in staging dry-runs is mandatory before applying irreversible production DDL."""

assert old_516_block in roadmap, "old_516_block not found in roadmap"
roadmap = roadmap.replace(old_516_block, new_516_block)

with open(roadmap_path, 'w', encoding='utf-8') as f:
    f.write(roadmap)

print('Updated roadmap successfully! New size:', len(roadmap))

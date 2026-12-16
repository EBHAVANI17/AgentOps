import os

roadmap_path = r"agentops-platform\docs\AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md"
with open(roadmap_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Replace residual alembic/versions
text = text.replace("`app/db/rls.py`, `alembic/versions/`.", "`app/db/rls.py`, `migrations/versions/`.")
text = text.replace("`alembic/env.py`, `alembic/versions/001_*.py` through `005_*.py`.", "`migrations/env.py`, `migrations/versions/a01_*.py` through `e05_*.py`.")
text = text.replace("Phase 4.2 | `alembic/versions/`, `app/db/`", "Phase 4.2 | `migrations/versions/`, `app/db/`")

# 2. Update transactional_outbox class in mermaid diagram
old_outbox_class = """    class transactional_outbox {
        UUID id PK
        UUID tenant_id FK
        VARCHAR aggregate_type
        UUID aggregate_id
        VARCHAR event_type
        JSONB payload
        TIMESTAMPTZ created_at PK
        BOOLEAN published
        INT publish_attempts
        TEXT last_error
        BOOLEAN is_poison
        TIMESTAMPTZ dead_lettered_at
    }"""

new_outbox_class = """    class transactional_outbox {
        UUID id PK
        UUID tenant_id FK
        VARCHAR aggregate_type
        UUID aggregate_id
        VARCHAR event_type
        JSONB payload
        TIMESTAMPTZ created_at PK
        BOOLEAN published
        VARCHAR claimed_by
        TIMESTAMPTZ lease_expires_at
        TIMESTAMPTZ next_attempt_at
        INT publish_attempts
        TEXT last_error
        BOOLEAN is_poison
        TIMESTAMPTZ dead_lettered_at
    }"""

if old_outbox_class in text:
    text = text.replace(old_outbox_class, new_outbox_class)
    print("Updated outbox class in mermaid diagram")
else:
    print("WARNING: old_outbox_class not found")

# 3. Update task claim query to include expired running tasks and align with index
old_claim_cte = """   WITH claimable_task AS (
       SELECT t.id, t.tenant_id, t.recovery_state, t.side_effect_status
       FROM public.tasks t
       WHERE t.tenant_id = :tenant_id
         AND t.task_execution_state = 'QUEUED'
         AND (t.lease_expires_at IS NULL OR t.lease_expires_at < CLOCK_TIMESTAMP())
         AND (
             (t.recovery_state = 'CLEAN_START' AND t.side_effect_status = 'NOT_STARTED')
             OR
             (t.recovery_state = 'RESUMING_IN_FLIGHT' AND t.side_effect_status = 'COMMITTED')
         )
         AND t.cancellation_state = 'NONE'
       ORDER BY t.created_at ASC
       FOR UPDATE SKIP LOCKED
       LIMIT 1
   ),"""

new_claim_cte = """   WITH claimable_task AS (
       SELECT t.id, t.tenant_id, t.recovery_state, t.side_effect_status
       FROM public.tasks t
       WHERE t.tenant_id = :tenant_id
         AND (
             t.task_execution_state = 'QUEUED'
             OR (t.task_execution_state = 'RUNNING' AND t.lease_expires_at < CLOCK_TIMESTAMP())
         )
         AND (
             (t.recovery_state = 'CLEAN_START' AND t.side_effect_status = 'NOT_STARTED')
             OR
             (t.recovery_state = 'RESUMING_IN_FLIGHT' AND t.side_effect_status = 'COMMITTED')
         )
         AND t.cancellation_state = 'NONE'
       ORDER BY t.created_at ASC
       FOR UPDATE SKIP LOCKED
       LIMIT 1
   ),"""

if old_claim_cte in text:
    text = text.replace(old_claim_cte, new_claim_cte)
    print("Updated claimable_task CTE to include expired RUNNING tasks")
else:
    print("WARNING: old_claim_cte not found")

# 4. Add Section 2.2.6 for Outbox Lease, Retry, and Concurrency Invariants
target_sec5 = """5. **Workflow Resumption State Invariants (`AUDIT3-01`):**
   - Tasks in `recovery_state = 'AWAITING_RECONCILIATION'` (`RECONCILIATION_REQUIRED`) **FAIL TO MATCH** the claim predicate and are strictly protected against automated worker re-claims until an operator or reconciler daemon resolves the uncertain external outcome.
   - Tasks in `recovery_state = 'RESUMING_IN_FLIGHT'` are claimed only when all completed side effects are marked `COMMITTED`. The worker reloads the durable checkpoint from `task_checkpoints` and resumes execution strictly at the subsequent turn, eliminating duplicate tool execution."""

new_sec5_and_6 = """5. **Workflow Resumption State Invariants (`AUDIT3-01`):**
   - Tasks in `recovery_state = 'AWAITING_RECONCILIATION'` (`RECONCILIATION_REQUIRED`) **FAIL TO MATCH** the claim predicate and are strictly protected against automated worker re-claims until an operator or reconciler daemon resolves the uncertain external outcome.
   - Tasks in `recovery_state = 'RESUMING_IN_FLIGHT'` are claimed only when all completed side effects are marked `COMMITTED`. The worker reloads the durable checkpoint from `task_checkpoints` and resumes execution strictly at the subsequent turn, eliminating duplicate tool execution.
   - **Index & State Alignment (DAY5-CC-06):** Partial index `idx_tasks_claimable` (`WHERE task_execution_state IN ('QUEUED', 'RUNNING') AND cancellation_state = 'NONE'`) exactly covers the universe of claimable tasks (both fresh `QUEUED` tasks and expired `RUNNING` tasks awaiting re-claim), ensuring zero index drift.
6. **Transactional Outbox Lease, Retry, and Concurrency Invariants (DAY5-CC-10):**
   - **Multi-Publisher Atomic Claim CTE (with Retry Eligibility):** Outbox polling workers claim batches using `FOR UPDATE SKIP LOCKED`, strictly filtering by retry eligibility timestamp:
     ```sql
     WITH claimable AS (
         SELECT created_at, tenant_id, id
         FROM public.transactional_outbox
         WHERE published = FALSE
           AND is_poison = FALSE
           AND (next_attempt_at IS NULL OR next_attempt_at <= CLOCK_TIMESTAMP())
           AND (lease_expires_at IS NULL OR lease_expires_at < CLOCK_TIMESTAMP())
         ORDER BY created_at ASC
         FOR UPDATE SKIP LOCKED
         LIMIT :batch_size
     )
     UPDATE public.transactional_outbox o
     SET claimed_by = :publisher_id,
         lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds',
         publish_attempts = o.publish_attempts + 1
     FROM claimable c
     WHERE o.created_at = c.created_at AND o.tenant_id = c.tenant_id AND o.id = c.id
     RETURNING o.created_at, o.tenant_id, o.id, o.aggregate_type, o.aggregate_id, o.event_type, o.payload, o.publish_attempts;
     ```
   - **Lease Fencing on Completion:** When a publisher successfully dispatches an event to the external broker, it marks the record published using a CAS update validating active lease ownership:
     ```sql
     UPDATE public.transactional_outbox
     SET published = TRUE,
         published_at = CLOCK_TIMESTAMP()
     WHERE created_at = :created_at
       AND tenant_id = :tenant_id
       AND id = :id
       AND claimed_by = :publisher_id
       AND lease_expires_at >= CLOCK_TIMESTAMP();
     ```
     If zero rows are modified, the lease expired and another publisher reclaimed the message; the stale publisher aborts without committing false status.
   - **Contractual Guarantee — At-Least-Once Delivery with Idempotent Consumer Processing:** The platform explicitly guarantees **At-Least-Once Delivery**. If a publisher pushes to Kafka/SNS but the database update fails, duplicate dispatch may occur. Downstream consumers **MUST** implement idempotent deduplication using Table 23 `transactional_inbox` on `(tenant_id, message_id)`. The platform explicitly disclaims impossible external exactly-once delivery.
   - **Batch Sizing & Heartbeat:** Maximum batch size is capped at 50 messages (`:batch_size <= 50`). Long-running dispatch loops run a background heartbeat task executing `UPDATE public.transactional_outbox SET lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds' WHERE claimed_by = :publisher_id AND published = FALSE;` to prevent lease expiration during broker latency spikes.
   - **Retry Jitter & Poison Isolation:** On transient broker failure, workers compute `next_attempt_at = CLOCK_TIMESTAMP() + (INTERVAL '1 second' * POWER(2, LEAST(publish_attempts, 6))) + (random() * INTERVAL '1 second')`. After 5 consecutive failures, the message transitions to `is_poison = TRUE`, `dead_lettered_at = CLOCK_TIMESTAMP()`, preventing Head-of-Line blocking while preserving the full failure history in `last_error`."""

if target_sec5 in text:
    text = text.replace(target_sec5, new_sec5_and_6)
    print("Added Section 2.2.6 for Outbox Invariants")
else:
    print("WARNING: target_sec5 not found")

# 5. Update Section 3 Revision 5 DDL for Outbox Table 22 and Historical Table Transition
old_outbox_ddl = """     CREATE TABLE public.transactional_outbox (
         id UUID NOT NULL DEFAULT gen_random_uuid(),
         tenant_id UUID NOT NULL,
         aggregate_type VARCHAR(64) NOT NULL,
         aggregate_id UUID NOT NULL,
         event_type VARCHAR(128) NOT NULL,
         payload JSONB NOT NULL,
         created_at TIMESTAMPTZ NOT NULL DEFAULT CLOCK_TIMESTAMP(),
         published BOOLEAN NOT NULL DEFAULT FALSE,
         publish_attempts INT NOT NULL DEFAULT 0,
         last_error TEXT,
         is_poison BOOLEAN NOT NULL DEFAULT FALSE,
         dead_lettered_at TIMESTAMPTZ,
         PRIMARY KEY (created_at, tenant_id, id)
     ) PARTITION BY RANGE (created_at);"""

new_outbox_ddl = """     CREATE TABLE public.transactional_outbox (
         id UUID NOT NULL DEFAULT gen_random_uuid(),
         tenant_id UUID NOT NULL,
         aggregate_type VARCHAR(64) NOT NULL,
         aggregate_id UUID NOT NULL,
         event_type VARCHAR(128) NOT NULL,
         payload JSONB NOT NULL,
         created_at TIMESTAMPTZ NOT NULL DEFAULT CLOCK_TIMESTAMP(),
         published BOOLEAN NOT NULL DEFAULT FALSE,
         claimed_by VARCHAR(128),
         lease_expires_at TIMESTAMPTZ,
         next_attempt_at TIMESTAMPTZ,
         publish_attempts INT NOT NULL DEFAULT 0,
         last_error TEXT,
         is_poison BOOLEAN NOT NULL DEFAULT FALSE,
         dead_lettered_at TIMESTAMPTZ,
         PRIMARY KEY (created_at, tenant_id, id)
     ) PARTITION BY RANGE (created_at);"""

if old_outbox_ddl in text:
    text = text.replace(old_outbox_ddl, new_outbox_ddl)
    print("Updated outbox DDL in Revision 5")
else:
    print("WARNING: old_outbox_ddl not found")

# 6. Update Historical Table Transition Strategy in Revision 5
old_hist_transition = """  - `public.audit_events`: Pre-exists from historical migrations `6df26d689931` and `820852a2184e` as an unpartitioned table. Naive `CREATE TABLE` would fail with collision. Migration renames the historical table:
    ```sql
    ALTER TABLE public.audit_events RENAME TO audit_events_historical_v3;
    ```
    Historical audit logs are preserved read-only for forensic continuity, while canonical partitioned audit table is freshly created."""

new_hist_transition = """  - `public.audit_events`: Pre-exists from historical migrations `6df26d689931` and `820852a2184e` as an unpartitioned table. Naive `CREATE TABLE` would fail with collision. Migration renames and locks down the historical table (DAY5-CC-02):
    ```sql
    -- 1. Rename historical unpartitioned table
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

if old_hist_transition in text:
    text = text.replace(old_hist_transition, new_hist_transition)
    print("Updated historical audit transition in Revision 5")
else:
    print("WARNING: old_hist_transition not found")

with open(roadmap_path, "w", encoding="utf-8") as f:
    f.write(text)
print("Finished updating AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md")

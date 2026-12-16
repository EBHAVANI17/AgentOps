# AgentOps 4.0 — Authoritative Enterprise Implementation Roadmap & Engineering Blueprint
## Dependency-Ordered Phased Engineering Blueprint — Day 4 Roadmap Finalization

**Document ID:** `AGENTOPS-4.0-ENTERPRISE-ROADMAP`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Architecture Baseline Reference:** [AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md)  
**Finding Remediation Traceability:** [AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md)  
**Evidence and Verification Register:** [AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md)  
**Sprint Calendar:** Day 4 Implementation Roadmap Finalization (24 November 2026)  
**Target Architecture Freeze:** Sunday, 29 November 2026  
**Operational Mode:** `100% OFFLINE DOCUMENTATION-ONLY SPECIFICATION`  
**Standing Invariants:** Architecture `V3.4.10` (**FROZEN**) | SQL Contract `Revision 1.10` (**FROZEN**) | Alembic Head `881bcb83d7fa` (**FROZEN**)  
**Runtime Authorizations:** Stage 5 PostgreSQL 16 (Port 54329) `STRICTLY UNAUTHORIZED / STANDING HOLD` | Phase 4.2+ Implementation `NOT AUTHORIZED`  

---

> [!IMPORTANT]
> ### MANDATORY GOVERNANCE DIRECTIVE: DOCUMENTATION-ONLY IMPLEMENTATION BLUEPRINT
> This document is an **authoritative, implementation-ready engineering blueprint** defining the exact sequence, contracts, migration steps, test specifications, and verification criteria required to build the AgentOps 4.0 Platform.
> 
> In accordance with strict enterprise governance rules:
> 1. **Zero Implementation Authorized:** Authoring this blueprint does **not** grant authorization to execute migrations, write application source code, start Docker containers, execute tests, connect to databases, or modify git repositories.
> 2. **Independent Phase Gating:** Every implementation phase (Phases 4.2 through 4.6) is governed by an explicit, separate authorization gate. Documentation completion **never** automatically authorizes subsequent implementation phases.
> 3. **Standing Holds Preserved:** The Stage 5 PostgreSQL 16 test harness (Port 54329), frozen baselines `V3.4.10`, SQL Revision 1.10, and Alembic head `881bcb83d7fa` remain strictly frozen and unexecuted.

---

## 1. Executive Implementation Strategy & Phased Gating Model

The AgentOps 4.0 Platform implementation translates the accepted Day 3.1 architecture specification into five dependency-ordered engineering phases. Each phase builds upon the immutable contracts and invariants established by prerequisite phases.

```mermaid
flowchart TD
    subgraph SPRINT ["Architecture Acceptance Sprint (Target: 29 Nov 2026)"]
        D1["Day 1: Architecture Review"] --> D2["Day 2: Suite Consolidation"]
        D2 --> D3["Day 3: Ground-Up Acceptance"]
        D3 --> D31["Day 3.1: Acceptance Hardening"]
        D31 --> D4["Day 4: Roadmap Finalization<br/>[CURRENT MILESTONE]"]
        D4 --> D5["Day 5: Pre-Clearance & Audit"]
        D5 --> D6["Day 6: Architecture Freeze"]
    end

    D6 --> GATE_42{"Phase 4.2 Gate:<br/>Freeze Approved &<br/>Phase 4.2 Authorized?"}

    subgraph PHASE42 ["Phase 4.2: Relational Data Contracts"]
        P42["Alembic DDL Migrations 001-005<br/>Canonical 24 Physical Tables<br/>Composite FKs, RLS, Partitioning"]
    end
    GATE_42 -->|Authorized| P42
    GATE_42 -.->|Not Authorized| HOLD_42["Standing Hold"]

    P42 --> GATE_43{"Phase 4.3 Gate:<br/>Schema Verified &<br/>Phase 4.3 Authorized?"}

    subgraph PHASE43 ["Phase 4.3: Control & Orchestration"]
        P43["SPIFFE Identity Engine<br/>Embedded OPA Rego/WASM<br/>Kahn DAG & Saga Compensations<br/>Approval Quorums & Canonical JCS"]
    end
    GATE_43 -->|Authorized| P43
    GATE_43 -.->|Not Authorized| HOLD_43["Standing Hold"]

    P43 --> GATE_44{"Phase 4.4 Gate:<br/>Control Plane Verified &<br/>Phase 4.4 Authorized?"}

    subgraph PHASE44 ["Phase 4.4: Execution & Sandboxing"]
        P44["Multi-Tier Sandboxes (gVisor runsc)<br/>Bubblewrap + cgroup v2 Supervisor<br/>GPU Trust Profiles A-D<br/>Sovereignty Router & Process Watchdog"]
    end
    GATE_44 -->|Authorized| P44
    GATE_44 -.->|Not Authorized| HOLD_44["Standing Hold"]

    P44 --> GATE_45{"Phase 4.5 Gate:<br/>Sandboxes Verified &<br/>Phase 4.5 Authorized?"}

    subgraph PHASE45 ["Phase 4.5: Reliability & Reconciler"]
        P45["Transactional Outbox / Inbox<br/>Monotonic Fencing Token Leases<br/>4-Profile Downstream Capability Matrix<br/>Background SideEffectReconciler"]
    end
    GATE_45 -->|Authorized| P45
    GATE_45 -.->|Not Authorized| HOLD_45["Standing Hold"]

    P45 --> GATE_46{"Phase 4.6 Gate:<br/>Reliability Verified &<br/>Phase 4.6 Authorized?"}

    subgraph PHASE46 ["Phase 4.6: Observability & WORM Audit"]
        P46["Out-of-Process Audit Collector<br/>O_SYNC WAL & 5-Min S3 Micro-Anchors<br/>RFC 3161 TSA Signed Receipts<br/>Gap Scanner & Disaster Rehydration"]
    end
    GATE_46 -->|Authorized| P46
    GATE_46 -.->|Not Authorized| HOLD_46["Standing Hold"]
```

---

## 2. Authoritative PostgreSQL 16 Relational Data Contracts (Canonical 24 Physical Tables)

### 2.1 Complete Canonical 24-Table Catalogue & Dependency Graph

In accordance with `ADV-40-03` and `REV11-02`, the platform data model is strictly established as the **Canonical 24 Physical Tables**. The tables are organized into four functional ownership classes:

```mermaid
classDiagram
    %% Core Tenancy & Principals
    class tenants {
        UUID id PK
        VARCHAR name
        VARCHAR tier
        VARCHAR residency_zone
        TIMESTAMPTZ created_at
    }
    class principals {
        UUID id PK
        UUID tenant_id FK
        VARCHAR email
        VARCHAR role
        VARCHAR spiffe_id
    }
    class agents {
        UUID id PK
        UUID tenant_id FK
        VARCHAR name
        VARCHAR model_family
        JSONB tool_whitelist
        INT max_turns
    }
    class workflows {
        UUID id PK
        UUID tenant_id FK
        VARCHAR name
        VARCHAR status
        JSONB dag_definition
    }
    class workflow_nodes {
        UUID id PK
        UUID tenant_id FK
        UUID workflow_id FK
        VARCHAR node_type
        JSONB dependencies
    }
    class tasks {
        UUID id PK
        UUID tenant_id FK
        UUID workflow_id FK
        UUID agent_id FK
        VARCHAR task_execution_state
        VARCHAR recovery_state
        VARCHAR side_effect_status
        VARCHAR cancellation_state
        BIGINT fencing_token
        VARCHAR claimed_by
        TIMESTAMPTZ lease_expires_at
    }
    class task_attempts {
        UUID id PK
        UUID tenant_id FK
        UUID task_id FK
        INT attempt_number
        VARCHAR worker_id
        BIGINT fencing_token
    }
    class task_checkpoints {
        UUID id PK
        UUID tenant_id FK
        UUID task_id FK
        INT turn_number
        JSONB state_snapshot
        VARCHAR snapshot_hash
    }
    class task_fencing_tokens {
        UUID tenant_id PK, FK
        UUID task_id PK, FK
        BIGINT current_token
        TIMESTAMPTZ allocated_at
    }

    tenants --> principals : "1:N (tenant_id)"
    tenants --> agents : "1:N (tenant_id)"
    tenants --> workflows : "1:N (tenant_id)"
    workflows --> workflow_nodes : "1:N (tenant_id, workflow_id)"
    workflows --> tasks : "1:N (tenant_id, workflow_id)"
    agents --> tasks : "1:N (tenant_id, agent_id)"
    tasks --> task_attempts : "1:N (tenant_id, task_id)"
    tasks --> task_checkpoints : "1:N (tenant_id, task_id)"
    tasks --> task_fencing_tokens : "1:1 (tenant_id, task_id)"
```

```mermaid
classDiagram
    %% Tools, Invocations & Approvals
    class tool_registrations {
        UUID id PK
        UUID tenant_id FK
        VARCHAR name
        VARCHAR version
        VARCHAR execution_profile
        VARCHAR capability_profile
        JSONB input_schema
    }
    class tool_invocations {
        UUID id PK
        UUID tenant_id FK
        UUID task_id FK
        UUID tool_registration_id FK
        VARCHAR idempotency_key
        VARCHAR logical_invocation_id
        VARCHAR canonical_argument_hash
        JSONB effective_arguments
        VARCHAR side_effect_status
        BIGINT fencing_token
        JSONB result
    }
    class side_effect_records {
        UUID id PK
        UUID tenant_id FK
        UUID invocation_id FK
        VARCHAR downstream_target
        VARCHAR correlation_id
        VARCHAR execution_state
        TIMESTAMPTZ dispatched_at
    }
    class idempotency_records {
        UUID id PK
        UUID tenant_id FK
        VARCHAR idempotency_key UK
        VARCHAR tool_invocation_id
        VARCHAR response_digest
        JSONB cached_response
        TIMESTAMPTZ expires_at
    }
    class interactive_approvals {
        UUID id PK
        UUID tenant_id FK
        UUID task_id FK
        VARCHAR status
        INT required_quorum
        VARCHAR nonce UK
        TIMESTAMPTZ expires_at
    }
    class approval_signatures {
        UUID id PK
        UUID tenant_id FK
        UUID approval_id FK
        UUID principal_id FK
        BYTEA signature
        TIMESTAMPTZ signed_at
    }

    tasks --> tool_invocations : "1:N (tenant_id, task_id)"
    tool_registrations --> tool_invocations : "1:N (tenant_id, tool_registration_id)"
    tool_invocations --> side_effect_records : "1:1 (tenant_id, invocation_id)"
    tenants --> idempotency_records : "1:N (tenant_id)"
    tasks --> interactive_approvals : "1:N (tenant_id, task_id)"
    interactive_approvals --> approval_signatures : "1:N (tenant_id, approval_id)"
    principals --> approval_signatures : "1:N (tenant_id, principal_id)"
```

```mermaid
classDiagram
    %% Governance, Observability & Infrastructure
    class provider_deployments {
        UUID id PK
        UUID tenant_id FK
        VARCHAR provider_name
        VARCHAR model_name
        VARCHAR residency_region
        BOOLEAN active
    }
    class policies {
        UUID id PK
        UUID tenant_id FK
        VARCHAR name
        VARCHAR policy_type
    }
    class policy_versions {
        UUID id PK
        UUID tenant_id FK
        UUID policy_id FK
        INT version
        TEXT rego_source
        VARCHAR wasm_bundle_hash
    }
    class memory_records {
        UUID id PK
        UUID tenant_id PK, FK
        UUID agent_id FK
        TEXT content
        BYTEA embedding
        JSONB provenance
    }
    class evaluation_datasets {
        UUID id PK
        UUID tenant_id FK
        VARCHAR name
        JSONB schema_def
    }
    class evaluation_runs {
        UUID id PK
        UUID tenant_id FK
        UUID dataset_id FK
        UUID agent_id FK
        FLOAT score
        JSONB metrics
    }
    class transactional_outbox {
        UUID id PK
        UUID tenant_id FK
        VARCHAR aggregate_type
        UUID aggregate_id
        VARCHAR event_type
        JSONB payload
        TIMESTAMPTZ created_at PK
        BOOLEAN published
        VARCHAR claimed_by
        UUID lease_generation
        TIMESTAMPTZ lease_expires_at
        TIMESTAMPTZ next_attempt_at
        INT publish_attempts
        TEXT last_error
        BOOLEAN is_poison
        TIMESTAMPTZ dead_lettered_at
    }
    class transactional_inbox {
        UUID id PK
        UUID tenant_id FK
        VARCHAR message_id UK
        VARCHAR source_service
        JSONB payload
        TIMESTAMPTZ processed_at
    }
    class audit_events {
        UUID id PK
        UUID tenant_id FK
        BIGINT sequence_number
        VARCHAR event_type
        JSONB payload
        VARCHAR prev_record_hash
        VARCHAR record_hash
        TIMESTAMPTZ timestamp PK
    }

    tenants --> provider_deployments : "1:N (tenant_id)"
    tenants --> policies : "1:N (tenant_id)"
    policies --> policy_versions : "1:N (tenant_id, policy_id)"
    tenants --> memory_records : "1:N (tenant_id)"
    tenants --> evaluation_datasets : "1:N (tenant_id)"
    evaluation_datasets --> evaluation_runs : "1:N (tenant_id, dataset_id)"
    tenants --> transactional_outbox : "1:N (tenant_id)"
    tenants --> transactional_inbox : "1:N (tenant_id)"
    tenants --> audit_events : "1:N (tenant_id)"
```

### 2.2 Relational Invariants & Constraint Specifications

1. **Composite Foreign Keys (`ADV-40-02`, `REV11-03`):** Every child table referencing a tenant-scoped parent entity **MUST** enforce a composite foreign key including `tenant_id`:
   ```sql
   CONSTRAINT fk_workflow_nodes_workflow 
       FOREIGN KEY (tenant_id, workflow_id) 
       REFERENCES public.workflows (tenant_id, id) 
       ON DELETE CASCADE;

   CONSTRAINT fk_tasks_workflow 
       FOREIGN KEY (tenant_id, workflow_id) 
       REFERENCES public.workflows (tenant_id, id);

   CONSTRAINT fk_tool_invocations_task 
       FOREIGN KEY (tenant_id, task_id) 
       REFERENCES public.tasks (tenant_id, id);
   ```
2. **Mandatory Row-Level Security (RLS) & Non-Bypassable Policies (`REV12-03`):**
   Every table (except `public.tenants` root) must enforce RLS and `FORCE ROW LEVEL SECURITY`:
   ```sql
   ALTER TABLE public.tasks ENABLE ROW LEVEL SECURITY;
   ALTER TABLE public.tasks FORCE ROW LEVEL SECURITY;

   CREATE POLICY tenant_isolation_policy ON public.tasks
       FOR ALL
       TO agentops_app_role
       USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::UUID)
       WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::UUID);
   ```
3. **Partitioning Strategies & PostgreSQL 16 Constraint Rules (DAY5-CC-03):**
   - Under PostgreSQL 16, every unique constraint and primary key on a partitioned table **MUST** include all partition key columns. Therefore:
     - `public.memory_records`: Declarative **LIST partitioning** by `tenant_id` (Primary Key: `(tenant_id, id)`).
     - `public.transactional_outbox`: Declarative **RANGE partitioning** by `created_at` (Daily partitions; Primary Key: `(created_at, tenant_id, id)`).
     - `public.audit_events`: Declarative **RANGE partitioning** by `timestamp` (Monthly partitions; Primary Key: `(timestamp, tenant_id, id)`; Unique Index: `(timestamp, tenant_id, sequence_number)`).
   - **Non-Partitioned Operational Storage:** All other 21 tables (including `public.tasks`, `public.task_attempts`, `public.task_checkpoints`, `public.task_fencing_tokens`, `public.tool_invocations`, `public.side_effect_records`, and `public.interactive_approvals`) remain standard relational tables with composite primary keys `(tenant_id, id)`. This strictly preserves composite foreign key integrity from child tables without forcing artificial partition keys into child relationships.
4. **Atomic Worker Claim Query with Monotonic Fencing Token Advancement (`AUDIT3-01`):**
   Worker claims use a single atomic CTE that increments `task_fencing_tokens.current_token`, updates `tasks`, and enforces the dual positive recovery predicate:
   ```sql
   WITH claimable_task AS (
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
   ),
   advanced_token AS (
       INSERT INTO public.task_fencing_tokens (tenant_id, task_id, current_token, allocated_at)
       SELECT ct.tenant_id, ct.id, 1, CLOCK_TIMESTAMP()
       FROM claimable_task ct
       ON CONFLICT (tenant_id, task_id) DO UPDATE
       SET current_token = public.task_fencing_tokens.current_token + 1,
           allocated_at = CLOCK_TIMESTAMP()
       RETURNING task_id, current_token
   )
   UPDATE public.tasks t
   SET task_execution_state = 'RUNNING',
       claimed_by = :worker_id,
       fencing_token = at.current_token,
       lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds',
       updated_at = CLOCK_TIMESTAMP()
   FROM claimable_task ct
   JOIN advanced_token at ON at.task_id = ct.id
   WHERE t.id = ct.id AND t.tenant_id = ct.tenant_id
   RETURNING t.id, t.fencing_token, t.recovery_state, t.side_effect_status, t.lease_expires_at;
   ```
5. **Workflow Resumption State Invariants (`AUDIT3-01`):**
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
         lease_generation = gen_random_uuid(),
         lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds',
         publish_attempts = o.publish_attempts + 1
     FROM claimable c
     WHERE o.created_at = c.created_at AND o.tenant_id = c.tenant_id AND o.id = c.id
     RETURNING o.created_at, o.tenant_id, o.id, o.aggregate_type, o.aggregate_id, o.event_type, o.payload, o.claimed_by, o.lease_generation, o.publish_attempts;
     ```
   - **Comprehensive Publisher Identity, Generation & Lease Ownership CAS Predicates (DAY6-CC-10, DEF-06):**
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

     -- 5. Outbox Administrative Redrive Query with Concurrency & Active-Lease Safeguards (DEF-06, D63-05):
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
       AND (lease_expires_at IS NULL OR lease_expires_at < CLOCK_TIMESTAMP());
     ```
     If zero rows are modified on publisher queries, the lease expired, was preempted, or presented a zero-UUID sentinel; the stale publisher aborts immediately without committing false status.
   - **Contractual Guarantee — At-Least-Once Delivery with Idempotent Consumer Processing:** The platform explicitly guarantees **At-Least-Once Delivery**. If a publisher pushes to Kafka/SNS but the database update fails, duplicate dispatch may occur. Downstream consumers **MUST** implement idempotent deduplication using Table 23 `transactional_inbox` on `(tenant_id, message_id)`. The platform explicitly disclaims impossible external exactly-once delivery.

---

## 3. Proposed Alembic Migration Blueprint (From Frozen Head `881bcb83d7fa`)

The database evolution from historical Alembic head `881bcb83d7fa` to the Canonical 24 Physical Tables is structured into five sequential, forward-compatible migration revisions located in `migrations/versions/` (complying with `alembic.ini` setting `script_location = %(here)s/migrations` - DAY5-CC-01).

```mermaid
flowchart LR
    HEAD["Historical Alembic Head:<br/>881bcb83d7fa<br/>[FROZEN BASELINE]"] --> REV1["a01_core_tenancy_and_identity.py<br/>(Tables 1, 2, 3, 16, 17, 18)"]
    REV1 --> REV2["b02_workflows_and_tasks.py<br/>(Tables 4, 5, 6, 7, 8, 9)"]
    REV2 --> REV3["c03_tools_side_effects_and_approvals.py<br/>(Tables 10, 11, 12, 13, 14, 15)"]
    REV3 --> REV4["d04_memory_and_evaluation.py<br/>(Tables 19, 20, 21)"]
    REV4 --> REV5["e05_messaging_and_cryptographic_audit.py<br/>(Tables 22, 23, 24)"]
```

### Revision 1: `migrations/versions/a01_core_tenancy_and_identity.py`
- **Revises:** `881bcb83d7fa` (`down_revision = '881bcb83d7fa'`)
- **Tables Established:** `public.tenants`, `public.principals`, `public.agents`, `public.provider_deployments`, `public.policies`, `public.policy_versions`.
- **Preconditions:** PostgreSQL 16 `uuid-ossp` or `pgcrypto` extension active; role `agentops_app_role` created.
- **Existing-Table Transition Strategy (DAY5-CC-02):**
  - `public.agents`: Pre-exists from historical migration `f8477d88a64a`. Migration must **not** execute naive `CREATE TABLE`. Instead, applies forward-compatible schema evolution:
    ```sql
    ALTER TABLE public.agents 
        ADD COLUMN IF NOT EXISTS model_family VARCHAR(64) DEFAULT 'claude-3-5-sonnet',
        ADD COLUMN IF NOT EXISTS tool_whitelist JSONB DEFAULT '[]'::jsonb,
        ADD COLUMN IF NOT EXISTS max_turns INT DEFAULT 30;
    ```
  - `public.agent_credentials`: Pre-exists from historical migration `f8477d88a64a` and is queried by `lookup_public_credential()`. Deprecated and retained strictly for backwards compatibility; zero-trust credentials flow through Table 2 `principals` and Vault/SPIFFE SVIDs.
- **DDL Actions:**
  1. Create `public.tenants` with UUID PK and residency zone checks.
  2. Create `public.principals` with composite unique constraint `(tenant_id, email)` and `spiffe_id`.
  3. Alter existing `public.agents` adding canonical columns; ensure FK `created_by` references `public.principals`.
  4. Create `public.provider_deployments`, `public.policies`, and `public.policy_versions`.
  5. Apply `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` across all created/altered tables.
  6. Enforce asymmetric RLS policy on `public.provider_deployments` (DAY5-CC-04):
     ```sql
     CREATE POLICY provider_deployments_read ON public.provider_deployments
         FOR SELECT TO agentops_app_role
         USING (tenant_id IS NULL OR tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::UUID);

     CREATE POLICY provider_deployments_write ON public.provider_deployments
         FOR ALL TO agentops_app_role
         USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::UUID)
         WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::UUID AND tenant_id IS NOT NULL);
     ```
     *Global Catalog Administration:* Normal tenant principals cannot create, update, or delete global catalog rows (`tenant_id IS NULL`). Global catalog operations require platform admin role with `BYPASSRLS`.
- **Postconditions:** Schema catalog contains 6 tables; inserting a principal with mismatched tenant yields FK violation; tenants cannot create global provider deployments.
- **Rollback Strategy:** Drops new tables; reverts added columns on `public.agents`.


- **Session Reaper Security Qualification (D63-06):** Role `agentops_session_reaper` is granted `pg_signal_backend`. Because PostgreSQL does not natively filter signaling per target role, the application webhook strictly enforces target validation (`WHERE pid = :target_pid AND usename = 'agentops_catalog_admin' AND datname = current_database()`), SPIFFE mTLS authentication, and 30s nonce replay protection.

### Revision 2: `migrations/versions/b02_workflows_and_tasks.py`
- **Revises:** `a01_core_tenancy_and_identity` (`down_revision = 'a01_core_tenancy_and_identity'`)
- **Tables Established:** `public.workflows`, `public.workflow_nodes`, `public.tasks`, `public.task_attempts`, `public.task_checkpoints`, `public.task_fencing_tokens`.
- **Preconditions:** Revision `a01` applied cleanly.
- **DDL Actions:**
  1. Create `public.workflows` with composite unique constraint `(tenant_id, id)`.
  2. Create `public.workflow_nodes` with composite FK `(tenant_id, workflow_id)`.
  3. Create `public.tasks` with composite FKs to workflows and agents; composite unique constraint `(tenant_id, id)`; canonical column `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'` (DAY5-CC-06).
  4. Create `public.task_attempts`, `public.task_checkpoints`, and `public.task_fencing_tokens`.
  5. Apply `FORCE ROW LEVEL SECURITY` and create tenant isolation policies.
  6. Create partial index on `public.tasks` for efficient claim CTE polling:
     ```sql
     CREATE INDEX idx_tasks_claimable ON public.tasks (tenant_id, created_at)
     WHERE task_execution_state IN ('QUEUED', 'RUNNING') AND cancellation_state = 'NONE';
     ```
- **Postconditions:** Schema catalog contains 12 tables; task claim CTE compiles and executes cleanly against empty catalog.
- **Rollback Strategy:** Drops workflow and task tables in reverse dependency order.

### Revision 3: `migrations/versions/c03_tools_side_effects_and_approvals.py`
- **Revises:** `b02_workflows_and_tasks` (`down_revision = 'b02_workflows_and_tasks'`)
- **Tables Established:** `public.tool_registrations`, `public.tool_invocations`, `public.side_effect_records`, `public.idempotency_records`, `public.interactive_approvals`, `public.approval_signatures`.
- **Preconditions:** Revision `b02` applied cleanly.
- **DDL Actions:**
  1. Create `public.tool_registrations` with composite unique constraint `(tenant_id, name, version)`.
  2. Create `public.tool_invocations` (DAY5-CC-08) with composite FK to tasks; store `canonical_argument_hash VARCHAR(64) NOT NULL`, `effective_arguments JSONB NOT NULL`, `logical_invocation_id VARCHAR(128) NOT NULL`, `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED'`, and `fencing_token BIGINT NOT NULL DEFAULT 0`.
  3. Create `public.side_effect_records` with composite FK `(tenant_id, invocation_id)`, composite unique constraint `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)`, partial unique index `CREATE UNIQUE INDEX idx_side_effects_business_op ON public.side_effect_records (tenant_id, business_operation_key) WHERE business_operation_key IS NOT NULL AND side_effect_status IN ('PENDING', 'COMMITTED');` (D63-03), and status check constraint `CHECK (side_effect_status IN ('PENDING', 'COMMITTED', 'REJECTED', 'UNKNOWN', 'COMPENSATED'))` (D63-02).
  4. Create `public.idempotency_records` with composite unique constraint `(tenant_id, idempotency_key)`.
  5. Create `public.interactive_approvals` with composite unique constraint `(tenant_id, nonce)` (`ADV-40-02`).
  6. Create `public.approval_signatures` with composite FKs to approvals and principals.
  7. Apply `FORCE ROW LEVEL SECURITY` across all 6 tables.
- **Postconditions:** Schema catalog contains 18 tables; concurrent nonce reservation test passes.
- **Rollback Strategy:** Drops tool, side-effect, and approval tables.

### Revision 4: `migrations/versions/d04_memory_and_evaluation.py`
- **Revises:** `c03_tools_side_effects_and_approvals` (`down_revision = 'c03_tools_side_effects_and_approvals'`)
- **Tables Established:** `public.memory_records`, `public.evaluation_datasets`, `public.evaluation_runs`.
- **Preconditions:** Revision `c03` applied; `pgvector` extension available in target database cluster.
- **DDL Actions:**
  1. Create `public.memory_records` as a partitioned table (Primary Key `(tenant_id, id)` complying with PostgreSQL 16 partition constraints - DAY5-CC-03):
     ```sql
     CREATE TABLE public.memory_records (
         id UUID NOT NULL DEFAULT gen_random_uuid(),
         tenant_id UUID NOT NULL,
         agent_id UUID NOT NULL,
         content TEXT NOT NULL,
         embedding vector(1536),
         provenance JSONB NOT NULL DEFAULT '{}'::jsonb,
         created_at TIMESTAMPTZ NOT NULL DEFAULT CLOCK_TIMESTAMP(),
         PRIMARY KEY (tenant_id, id)
     ) PARTITION BY LIST (tenant_id);
     ```
  2. Create `public.evaluation_datasets` and `public.evaluation_runs` with composite FKs.
  3. Apply `FORCE ROW LEVEL SECURITY` across evaluation tables and memory partition root.
- **Postconditions:** Schema catalog contains 21 tables; memory partition router functions verified.
- **Rollback Strategy:** Drops evaluation tables and memory partition root.

### Revision 5: `migrations/versions/e05_messaging_and_cryptographic_audit.py`
- **Revises:** `d04_memory_and_evaluation` (`down_revision = 'd04_memory_and_evaluation'`)
- **Tables Established:** `public.transactional_outbox`, `public.transactional_inbox`, `public.audit_events`.
- **Preconditions:** Revision `d04` applied cleanly.
- **Existing-Table Transition Strategy (DAY5-CC-02):**
  - `public.audit_events`: Pre-exists from historical migrations `6df26d689931` and `820852a2184e` as an unpartitioned table. Naive `CREATE TABLE` would fail with collision. Migration renames and locks down the historical table (DAY5-CC-02):
    ```sql
    -- 1. Rename historical unpartitioned table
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
    *Complete Effective Privilege Review & Role-Switching Invariants (DAY6-CC-02, DAY6.2-CC-02):*
    1. *Targeted Object Scope:* Revocations in `e05` are strictly isolated to `public.audit_events_historical_v3`. Runtime application roles (`agentops_runtime`, `agentops_app_role`) explicitly retain all required operational permissions (`SELECT, INSERT, UPDATE, DELETE`) on active production tables (`tasks`, `agent_executions`, `principals`, etc.).
    2. *Table Ownership & Inherited Membership:* `public.audit_events_historical_v3` is owned by `agentops_admin` (or migration runner), strictly NOT `agentops_app_role`. No ownership privileges bleed to runtime.
    3. *Grants to PUBLIC:* Explicitly revoked via `REVOKE ALL ON TABLE public.audit_events_historical_v3 FROM PUBLIC;`.
    4. *Sequences, Functions & Views:* Permissions on historical sequence `audit_events_id_seq` are revoked from runtime roles. Security-definer functions (`lookup_public_credential()`, `reject_audit_event_mutation()`) enforce `SET search_path = pg_catalog, public` and perform zero mutations on `audit_events_historical_v3`. No write-capable views exist over the historical table.
    5. *Multi-Role Default Privileges (DEF-01):* In PostgreSQL, default privileges are associated with the specific role that creates the object. To prevent future privilege bleed across all potential object-creating roles, default privileges must be revoked for every creator role:
       ```sql
       ALTER DEFAULT PRIVILEGES FOR ROLE agentops_admin IN SCHEMA public 
       REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;

       ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public 
       REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;

       ALTER DEFAULT PRIVILEGES FOR ROLE agentops_catalog_admin IN SCHEMA public 
       REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;
       ```
    6. *NOINHERIT and SET ROLE Defense:* While `agentops_app_role` is created with `NOINHERIT`, PostgreSQL `NOINHERIT` prevents automatic privilege inheritance but does not prevent an explicit `SET ROLE` if membership was granted. Therefore, the security specification strictly prohibits granting `agentops_app_role` membership in `agentops_admin`, `agentops_catalog_admin`, or `postgres`. Any attempt to execute `SET ROLE agentops_admin` or `SET ROLE agentops_catalog_admin` throws `ERROR: permission denied to set role`.
    7. *Database Triggers vs External WORM:* In-database triggers are defense-in-depth against accidental application mutation; absolute regulatory WORM immutability is guaranteed exclusively by AWS S3 Object Lock (Compliance Mode).
    8. *Runtime Verification Backlog:* Physical PostgreSQL catalog introspection queries (`has_table_privilege()`, `information_schema.table_privileges`) are catalogued in the evidence backlog for live execution during Phase 4.2.
- **DDL Actions:**
  1. Create `public.transactional_outbox` partitioned by range on `created_at` (Primary Key `(created_at, tenant_id, id)` - DAY5-CC-03) with poison-message columns (DAY5-CC-10):
     ```sql
     CREATE TABLE public.transactional_outbox (
         id UUID NOT NULL DEFAULT gen_random_uuid(),
         tenant_id UUID NOT NULL,
         aggregate_type VARCHAR(64) NOT NULL,
         aggregate_id UUID NOT NULL,
         event_type VARCHAR(128) NOT NULL,
         payload JSONB NOT NULL,
         created_at TIMESTAMPTZ NOT NULL DEFAULT CLOCK_TIMESTAMP(),
         published BOOLEAN NOT NULL DEFAULT FALSE,
         claimed_by VARCHAR(128),
         lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'::UUID,
         lease_expires_at TIMESTAMPTZ,
         next_attempt_at TIMESTAMPTZ,
         publish_attempts INT NOT NULL DEFAULT 0,
         last_error TEXT,
         is_poison BOOLEAN NOT NULL DEFAULT FALSE,
         dead_lettered_at TIMESTAMPTZ,
         PRIMARY KEY (created_at, tenant_id, id)
     ) PARTITION BY RANGE (created_at);
     ```
  2. Create initial 30-day outbox range partitions.
  3. Create `public.transactional_inbox` with unique constraint `(tenant_id, message_id)`.
  4. Create `public.audit_events` partitioned by range on `timestamp` (Primary Key `(timestamp, tenant_id, id)` - DAY5-CC-03):
     ```sql
     CREATE TABLE public.audit_events (
         id UUID NOT NULL DEFAULT gen_random_uuid(),
         tenant_id UUID NOT NULL,
         sequence_number BIGINT NOT NULL,
         event_type VARCHAR(128) NOT NULL,
         payload JSONB NOT NULL,
         prev_record_hash VARCHAR(64) NOT NULL,
         record_hash VARCHAR(64) NOT NULL,
         timestamp TIMESTAMPTZ NOT NULL DEFAULT CLOCK_TIMESTAMP(),
         PRIMARY KEY (timestamp, tenant_id, id)
     ) PARTITION BY RANGE (timestamp);

     CREATE UNIQUE INDEX idx_audit_partition_sequence 
         ON public.audit_events (timestamp, tenant_id, sequence_number);
     ```
  5. Create defense-in-depth trigger preventing accidental application `UPDATE` or `DELETE` on `public.audit_events` (DAY5-CC-05):
     ```sql
     CREATE OR REPLACE FUNCTION prevent_audit_mutation()
     RETURNS TRIGGER AS $$
     BEGIN
         RAISE EXCEPTION 'Audit events are immutable and cannot be updated or deleted';
     END;
     $$ LANGUAGE plpgsql;

     CREATE TRIGGER trg_audit_immutable
     BEFORE UPDATE OR DELETE ON public.audit_events
     FOR EACH ROW EXECUTE FUNCTION prevent_audit_mutation();
     ```
     *Regulatory Immutability Boundary:* The database trigger protects against accidental mutation by application roles. Absolute regulatory WORM immutability and non-repudiation are guaranteed strictly by external AWS S3 Object Lock (Compliance Mode) with 5-minute micro-anchoring and RFC 3161 TSA signed tokens.
  6. Apply `FORCE ROW LEVEL SECURITY` across all created tables.
- **Postconditions:** Canonical 24 Physical Tables fully established; immutability trigger blocks mutations; RLS enforces tenant isolation across all 24 entities.
- **Rollback Strategy:** Drops messaging and audit tables; restores `audit_events_historical_v3` to `audit_events`.
---

## 4. Sixteen Authoritative Implementation Workstreams

The platform engineering effort is decomposed into 16 cross-functional implementation workstreams, mapping directly to the master architecture domains and operational requirements.

### Workstream 1: Relational Data Contracts (PostgreSQL 16)
- **Scope:** Author SQLAlchemy 2.0 / Alembic ORM mappings and raw SQL DDL for all Canonical 24 Physical Tables.
- **Architectural Reference:** Master Architecture Section 6; ADR-01, ADR-02, ADR-05.
- **Key Modules:** `app/db/models/`, `app/db/session.py`, `app/db/types.py`.
- **Engineering Deliverables:** Strongly-typed Pydantic V2 / SQLAlchemy models, strict schema validation, connection pooling (`asyncpg`), connection retry wrappers, and zero-downtime migration scripts.
- **Acceptance Invariants:** Exactly 24 tables; primary keys use UUIDv4; JSONB columns enforce validated schema structures.

### Workstream 2: Tenant Isolation, Partitioning & Row-Level Security
- **Scope:** Enforce non-bypassable multi-tenant boundaries at the relational and physical storage tiers.
- **Architectural Reference:** Master Architecture Section 4.2, Section 6.2; ADR-02.
- **Key Modules:** `app/db/rls.py`, `migrations/versions/`.
- **Engineering Deliverables:** `FORCE ROW LEVEL SECURITY` across 23 tenant-scoped tables; composite unique constraints `(tenant_id, ...)` on all foreign keys and nonces; session initialization setting `app.current_tenant_id`; declarative LIST partitioning on `memory_records`; RANGE partitioning on `transactional_outbox` and `audit_events`.
- **Acceptance Invariants:** Cross-tenant queries return empty result sets; tenant switching without re-authenticating is blocked by session isolation.

### Workstream 3: Migration Dependency Management & Rollback Automation
- **Scope:** Manage the 5-phase Alembic migration sequence from head `881bcb83d7fa`.
- **Architectural Reference:** Master Architecture Section 6.3; ADR-01.
- **Key Modules:** `migrations/env.py`, `migrations/versions/a01_*.py` through `e05_*.py`.
- **Engineering Deliverables:** Precondition verification checks (extension availability, role permissions), idempotent migration execution, downward migration scripts (`downgrade()`), and catalog consistency verification tests.
- **Acceptance Invariants:** Forward migration `alembic upgrade head` succeeds against a clean PostgreSQL 16 database; full rollback `alembic downgrade 881bcb83d7fa` cleanly restores baseline state without orphan objects.

### Workstream 4: Zero-Trust Identity & Service-to-Service SPIFFE/SPIRE Plane
- **Scope:** Issue, validate, and rotate cryptographic service identities and user principal credentials.
- **Architectural Reference:** Master Architecture Section 5.9; ADR-06.
- **Key Modules:** `app/identity/spiffe.py`, `app/identity/jwt.py`, `app/security/middleware.py`.
- **Engineering Deliverables:** SPIRE agent integration issuing X.509 SVIDs (`spiffe://agentops.internal/tenant/{tenant_id}/agent/{agent_id}`); JWT issuance service generating 1-hour RS256 tokens; SPIFFE workload attestation; mTLS transport encryption for inter-service communication.
- **Acceptance Invariants:** Ephemeral credentials expire strictly at 1 hour; identity tokens without verified SPIFFE claims are rejected with `401 Unauthorized`.

### Workstream 5: Dynamic Policy Engine & OPA Rego Governance
- **Scope:** Execute deterministic, sandboxed authorization checks on agent lifecycle, tool execution, and data access.
- **Architectural Reference:** Master Architecture Section 5.10; ADR-07.
- **Key Modules:** `app/policy/engine.py`, `app/policy/bundles/`, `app/policy/canonical.py`.
- **Engineering Deliverables:** Embedded Open Policy Agent (OPA) WebAssembly (WASM) / Rego evaluation engine; automated policy bundle signing and versioning in `public.policy_versions`; versioned RFC 8785 (JCS) canonical argument pre-processor.
- **Acceptance Invariants:** Authorization decisions complete in $\le 5	ext{ms}$; canonical argument snapshots evaluated by policy are byte-for-byte identical to the arguments dispatched to tools.

### Workstream 6: Durable Task Lifecycle, Leases & Monotonic Fencing Engine
- **Scope:** Manage task execution states, worker claims, distributed leases, and split-brain fencing.
- **Architectural Reference:** Master Architecture Section 5.3; ADR-10, ADR-11.
- **Key Modules:** `app/runtime/lease_engine.py`, `app/runtime/claim_service.py`, `app/runtime/checkpoints.py`.
- **Engineering Deliverables:** Single-statement atomic CTE task claim query advancing `public.task_fencing_tokens.current_token`; 30-second worker leases with 10-second heartbeat renewal; task-level recovery state machine (`CLEAN_START`, `RESUMING_IN_FLIGHT`, `RECONCILIATION_REQUIRED`); durable turn checkpointing.
- **Acceptance Invariants:** Stale workers attempting database updates after lease expiration receive `409 Conflict`; tasks in `AWAITING_RECONCILIATION` are excluded from worker claims.

### Workstream 7: Tool Registry, Capability Profiles & Secret Isolation
- **Scope:** Register, version, and manage tool execution contracts and sensitive credentials.
- **Architectural Reference:** Master Architecture Section 5.3.2, Section 5.6; ADR-04, ADR-10.
- **Key Modules:** `app/tools/registry.py`, `app/tools/credentials.py`, `app/tools/schemas.py`.
- **Engineering Deliverables:** Tool schema catalog with strict JSON Schema validation; assignment of 4 Capability Profiles (Profile 1: True Downstream Fencing; Profile 2: Idempotent Preflight; Profile 3: Blind Retries with Compensations; Profile 4: Non-Idempotent / Uncertain); HashiCorp Vault / AWS Secrets Manager integration injecting scoped, ephemeral credentials into tool proxy processes without exposing secrets to model agents.
- **Acceptance Invariants:** Agent runtime never receives raw API keys; tools without registered schemas fail registration.

### Workstream 8: Side-Effect Reconciliation & Transactional Outbox / Inbox
- **Scope:** Guarantee at-least-once internal message delivery, exactly-once downstream execution, and automated failure recovery.
- **Architectural Reference:** Master Architecture Section 5.3.3, Section 5.3.4; ADR-10, ADR-12.
- **Key Modules:** `app/reliability/outbox.py`, `app/reliability/inbox.py`, `app/daemons/reconciler.py`.
- **Engineering Deliverables:** Transactional outbox event writer within PostgreSQL transactions; background outbox dispatcher polling with backpressure and bounded retries (DAY5-CC-10); poison-message handling isolating messages failing after 5 attempts (`is_poison = TRUE`, `dead_lettered_at = CLOCK_TIMESTAMP()`) to prevent Head-of-Line blocking; administrative dead-letter queue inspection and redrive API; transactional inbox deduplicating incoming events on `(tenant_id, message_id)`; background `SideEffectReconciler` daemon querying external APIs for tasks in `UNKNOWN` state.
- **Acceptance Invariants:** Outbox events are committed atomically with task state; unpublishable broker messages are quarantined without stalling healthy outbox events; downstream calls in Profile 4 resulting in network timeouts transition to `UNKNOWN` and pause until reconciled.

### Workstream 9: Multi-Agent DAG Orchestration & Saga Compensations
- **Scope:** Execute complex multi-agent workflows with dependency scheduling, cycle detection, and backward compensation.
- **Architectural Reference:** Master Architecture Section 5.2; ADR-08.
- **Key Modules:** `app/orchestration/dag.py`, `app/orchestration/saga.py`, `app/orchestration/cancellation.py`.
- **Engineering Deliverables:** Kahn's algorithm topological sorting validating workflow DAGs at submission; concurrent node dispatcher; backward Saga execution on node failure or workflow cancellation; cooperative cancellation protocol with 5-second deadline and watchdog SIGKILL.
- **Acceptance Invariants:** Cyclic DAGs are rejected with `400 Bad Request`; cancelled workflows execute compensation steps for all completed nodes in reverse topological order.

### Workstream 10: Multi-Tier Sandboxes & GPU Isolation Infrastructure
- **Scope:** Provide hardened runtime sandboxes for arbitrary untrusted code and high-performance model execution.
- **Architectural Reference:** Master Architecture Section 5.6; ADR-03, ADR-04.
- **Key Modules:** `app/sandboxes/gvisor.py`, `app/sandboxes/bubblewrap.py`, `app/sandboxes/watchdog.py`.
- **Engineering Deliverables:** Tier 3 gVisor `runsc` sandbox for untrusted CPU code; Tier 2 Hardened Bubblewrap (`bwrap`) + external root-owned cgroup v2 supervisor for GPU execution; four Workload Trust Profiles (A: Untrusted CPU; B: Trusted GPU with static binaries, signed weights, device nodes `/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`, unshared network; C: Untrusted GPU failing closed with `403 Forbidden`; D: Unsupported Hardware failing closed with `400 Bad Request`); hardened WSL2 environment profile (`/etc/wsl.conf` with automount/interop false, unmounted `/mnt/c/`, veth filtering); `ProcessWatchdog` enforcing 30-second execution deadlines.
- **Acceptance Invariants:** Untrusted user code cannot execute on raw GPU interfaces; sandbox breakout attempts encounter hard kernel security boundaries.

### Workstream 11: Model Routing, Data Residency & Quotas
- **Scope:** Route agent LLM requests across multi-cloud model providers while strictly enforcing data residency and budget limits.
- **Architectural Reference:** Master Architecture Section 5.4, Section 5.5; ADR-05.
- **Key Modules:** `app/models/router.py`, `app/models/residency.py`, `app/models/quotas.py`.
- **Engineering Deliverables:** `MultiModelRouter` evaluating provider health, latency, and cost; domestic sovereignty filter checking tenant `residency_zone` against provider data center locations; cryptographic attestation verification; tenant token bucket rate-limiting and quota enforcement.
- **Acceptance Invariants:** Prompts originating from EU-residency tenants are physically blocked from routing to US endpoints (`403 Data Sovereignty Violation`); quota exhaustion sheds load cleanly.

### Workstream 12: Tenant-Isolated Memory & Poisoning Defenses
- **Scope:** Provide long-term semantic memory storage with strict tenant segregation, provenance tracking, and content filtering.
- **Architectural Reference:** Master Architecture Section 5.7.
- **Key Modules:** `app/memory/store.py`, `app/memory/poisoning.py`, `app/memory/retrieval.py`.
- **Engineering Deliverables:** Vector storage using `pgvector` across LIST-partitioned `public.memory_records`; cryptographic provenance tagging (source agent, timestamp, input prompt hash); two-tier memory poisoning filter (prompt injection heuristic detector, embedding anomaly detector); automated retention policy pruner.
- **Acceptance Invariants:** Semantic vector queries never search across tenant partition boundaries; poisoned or unverified memory insertions are quarantined.

### Workstream 13: Cryptographic Audit WAL & WORM Micro-Anchoring
- **Scope:** Record immutable, tamper-evident audit logs with local durability and remote WORM compliance.
- **Architectural Reference:** Master Architecture Section 5.12; ADR-09.
- **Key Modules:** `app/audit/collector.py`, `app/audit/wal.py`, `app/audit/s3_anchor.py`, `app/audit/scanner.py`.
- **Engineering Deliverables:** Out-of-process audit collector daemon; local `O_SYNC` write-ahead log buffer; 5-minute micro-anchoring to AWS S3 Object Lock in Compliance Mode; RFC 3161 Time-Stamp Authority (TSA) signed tokens; local `AnchorReceipt` surviving daemon crashes; continuous background sequence-gap and missing-anchor scanner; disaster recovery rehydration pipeline from remote S3 metadata.
- **Acceptance Invariants:** Local audit tampering triggers hash chain verification failure; S3 retention policies prevent deletion or modification for the statutory retention period (7 years); 90% WAL buffer saturation triggers `503 Service Unavailable (AUDIT_BUFFER_SATURATION)` and pauses worker claims.

### Workstream 14: OpenTelemetry Distributed Tracing & Observability
- **Scope:** Instrument end-to-end request tracing, metric collection, and sensitive data redaction.
- **Architectural Reference:** Master Architecture Section 5.11.
- **Key Modules:** `app/observability/tracing.py`, `app/observability/metrics.py`, `app/observability/scrubber.py`.
- **Engineering Deliverables:** OpenTelemetry SDK integration propagating W3C `traceparent` across API, workers, and tool sandboxes; audit log correlation IDs; Prometheus metric exporters (claim latency, lease renewals, sandbox execution times); three-layer sensitive data scrubber (Pydantic field masking, Hyperscan regex, contextual PII redactor).
- **Acceptance Invariants:** Redacted PII never reaches audit logs or telemetry backends; traces provide unified correlation between task claim, tool invocation, and S3 audit anchor.

### Workstream 15: Continuous Evaluation & Adversarial Test Harnesses
- **Scope:** Execute automated regression testing, prompt drift evaluation, and security stress tests.
- **Architectural Reference:** Master Architecture Section 5.12.3; ADR-12.
- **Key Modules:** `app/eval/runner.py`, `app/eval/benchmarks/`, `tests/adversarial/`.
- **Engineering Deliverables:** Continuous evaluation pipeline executing standardized agent benchmark datasets stored in `public.evaluation_datasets`; automated semantic score calculation; adversarial test suites simulating split-brain workers, network partitions, lease expirations, and sandbox escapes.
- **Acceptance Invariants:** Agent version promotions require passing eval score thresholds ($\ge 0.92$ accuracy, zero safety violations); adversarial test regressions fail release pipelines.

### Workstream 16: Enterprise Deployment, Secrets & Operational Runbooks
- **Scope:** Define production infrastructure topology, secrets management, automated rollouts, and disaster recovery runbooks.
- **Architectural Reference:** Master Architecture Section 7, Section 8, Section 9; ADR-03, ADR-09.
- **Key Modules:** `deploy/kubernetes/`, `deploy/terraform/`, `docs/runbooks/`.
- **Engineering Deliverables:** Multi-AZ Kubernetes Helm charts; HashiCorp Vault agent sidecars; blue/green deployment pipelines; operational runbooks for split-brain recovery, S3 WORM audit verification, database failover, and disaster recovery rehydration.
- **Acceptance Invariants:** Production secrets are never stored in plain text or environment variables; disaster recovery restores platform service within 4-hour RTO / zero-loss RPO for anchored events.
---

## 5. Deep Phase-by-Phase Engineering Specifications (Phases 4.2 through 4.6)

### 5.1 Phase 4.2: Native Relational Data Contracts (Alembic DDL for Canonical 24 Physical Tables)

#### 5.1.1 Objective and Scope
Author, validate, and verify the production-grade PostgreSQL 16 relational data contracts establishing the **Canonical 24 Physical Tables** from historical Alembic head `881bcb83d7fa`. Implement composite foreign keys, forced row-level security, declarative table partitioning, and the atomic worker claim CTE with monotonic fencing generation.

#### 5.1.2 Architecture Dependencies
- Master Architecture Section 4.2 (Tenancy), Section 5.3 (Reliability), Section 6.1-6.3 (24 Tables).
- Architecture Decision Register: ADR-01 (PostgreSQL 16), ADR-02 (Multi-Tenancy & Composite FKs), ADR-05 (Residency), ADR-10 (Capability Fencing), ADR-11 (Recovery State Separation).
- Adversarial Findings: `ADV-40-02` (Composite Nonces), `ADV-40-03` (24 Physical Tables), `REV11-02` (Schema Table Names), `REV11-03` (Composite FKs), `REV12-03` (FORCE RLS), `AUDIT3-01` (Monotonic Fencing Claim Query).

#### 5.1.3 Database Dependencies
- PostgreSQL 16.2+ server instance.
- Extensions: `uuid-ossp` or `pgcrypto` (UUID generation), `pgvector` (vector embeddings).
- Active Database Roles: `agentops_admin` (migration owner), `agentops_app_role` (application runtime user with RLS applied).

#### 5.1.4 API and Contract Dependencies
- SQLAlchemy 2.0.28+ async ORM engine (`asyncpg` driver).
- Pydantic V2 core models mapping 1-to-1 with database entities.
- Alembic 1.13.1+ migration framework.

#### 5.1.5 Required Modules and Interfaces
- `migrations/versions/a01_core_tenancy_and_identity.py`
- `migrations/versions/b02_workflows_and_tasks.py`
- `migrations/versions/c03_tools_side_effects_and_approvals.py`
- `migrations/versions/d04_memory_and_evaluation.py`
- `migrations/versions/e05_messaging_and_cryptographic_audit.py`
- `app/db/session.py`: Async sessionmaker configuring `SET LOCAL app.current_tenant_id`.
- `app/db/models/*.py`: 24 Pydantic/SQLAlchemy entity declarations.
- `app/db/rls.py`: Automated RLS policy injector.

#### 5.1.6 Proposed Migration Sequence (from Historical Baseline `881bcb83d7fa`)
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
   - Pre-migration verification in staging dry-runs is mandatory before applying irreversible production DDL.

#### 5.1.7 Security Requirements
- All tenant-scoped tables must enforce `ALTER TABLE ... FORCE ROW LEVEL SECURITY`.
- `app.current_tenant_id` must be sanitized and validated as a valid UUID before query execution.
- No direct grants to `public` role; `agentops_app_role` granted least-privilege `SELECT, INSERT, UPDATE, DELETE`.
- Table 24 (`public.audit_events`) protected by trigger disallowing `UPDATE` and `DELETE`.

#### 5.1.8 Failure and Recovery Behavior
- Migration failure triggers automatic transactional rollback of the failed revision.
- Connection pooling failures trigger exponential backoff retry (base 500ms, max 5s, jitter 100ms).
- Deadlock detection on task claims returns transient lock error, prompting immediate worker retry with random backoff.

#### 5.1.9 Unit and Integration Test Specifications
- Schema linter test: Introspects `information_schema` and confirms exactly 24 tables matching Section 6 catalogue.
- Composite foreign key test: Attempts inserting child record with mismatched `tenant_id`; verifies database raises `foreign_key_violation` (23503).
- RLS isolation test: Connects as `agentops_app_role`, sets tenant to Tenant A, inserts record; switches to Tenant B, verifies record is invisible.
- Atomic claim query test: Executes CTE against mock tasks; confirms token advances monotonically ($N \to N+1$).

#### 5.1.10 Adversarial Test Scenarios
- Concurrent claim race: 50 concurrent worker threads attempt claiming the same pending task; exactly 1 worker succeeds (200), 49 workers receive 0 rows.
- Nonce collision attempt: Tenant A and Tenant B generate identical approval nonce strings; confirms composite constraint `(tenant_id, nonce)` allows both without collision.
- SQL injection in session tenant: Injects `'; DROP TABLE tenants; --` into session variable; confirms parameter binding prevents injection.

#### 5.1.11 Observability Requirements
- OpenTelemetry metrics: `db_connection_pool_active`, `db_connection_pool_waiting`, `db_query_duration_seconds{query="claim_task"}`.
- PostgreSQL slow query logging enabled for statements executing $>100\text{ms}$.

#### 5.1.12 Acceptance Criteria
- 100% of Canonical 24 Physical Tables created with exact column names and types.
- 100% of composite foreign keys enforced.
- 23 of 23 tenant-scoped tables have `FORCE ROW LEVEL SECURITY` active.
- `task_fencing_tokens.current_token` increments atomically on every claim.
- Zero schema migration errors.

#### 5.1.13 Evidence Required for Acceptance
- Cryptographic hash audit of Alembic migration scripts.
- Schema introspection catalog dump showing table and column definitions.
- Passing test report covering schema linter, composite FKs, and RLS isolation.

#### 5.1.14 Rollback and Recovery Strategy
- Each migration script provides a verified `downgrade()` method reversing schema changes in exact reverse dependency order back to `881bcb83d7fa`.
- In production, rollback requires restoring point-in-time database snapshot if data transformations have occurred.

#### 5.1.15 Unresolved Technical Risks
- Schema migration lock acquisition on active tables during zero-downtime deployment.
- High memory usage during `pgvector` HNSW index building on large datasets.

#### 5.1.16 Explicit Authorization Gate
**PHASE 4.2 AUTHORIZATION GATE:** `STRICTLY GATED / NOT AUTHORIZED`  
Prerequisites: Formal closeout of Six-Day Architecture Acceptance Sprint and explicit user sign-off.

---

### 5.2 Phase 4.3: Enterprise Control Plane & Orchestration Engine

#### 5.2.1 Objective and Scope
Implement core application services governing agent registration, zero-trust SPIFFE/SPIRE identity, dynamic OPA Rego/WASM policy evaluation, human-in-the-loop multi-signature approvals, and multi-agent DAG workflow orchestration with Saga compensations.

#### 5.2.2 Architecture Dependencies
- Master Architecture Section 5.1 (Lifecycle), Section 5.2 (DAG), Section 5.8 (Approvals), Section 5.9 (Identity), Section 5.10 (Policy).
- ADR-06 (Identity & Quorums), ADR-07 (Policy Engine), ADR-08 (DAG & Sagas), ADR-12 (Canonical Preimage & Arguments).
- Adversarial Findings: `ADV-40-02`, `ADV-40-04` (Approval Quorums), `ADV-40-07` (DAG Deadlocks & Cancellation), `AUDIT3-02` (Canonical JCS & Normalization).

#### 5.2.3 Database Dependencies
- Phase 4.2 relational data contracts established and verified.
- Access to Tables 1-5, 10, 14, 15, 17, 18.

#### 5.2.4 API and Contract Dependencies
- RESTful HTTP/2 API contracts: `/v1/agents`, `/v1/workflows`, `/v1/approvals`.
- SPIFFE Workload API client.
- OPA WebAssembly runtime (`wasmtime` Python bindings).

#### 5.2.5 Required Modules and Interfaces
- `app/identity/spiffe.py`: SVID fetching and X.509 certificate validation.
- `app/identity/jwt.py`: 1-hour RS256 JWT minting and verification.
- `app/policy/engine.py`: Embedded OPA WASM evaluator.
- `app/policy/canonical.py`: Versioned RFC 8785 canonical argument pre-processor.
- `app/orchestration/dag.py`: Kahn's algorithm topological validator and scheduler.
- `app/orchestration/saga.py`: Compensation workflow execution engine.
- `app/approvals/quorum.py`: Atomic CAS approval quorum engine.

#### 5.2.6 Proposed Implementation Sequence
1. Implement SPIFFE/SPIRE identity client and JWT minting middleware.
2. Build canonical argument normalization and RFC 8785 hashing service.
3. Integrate embedded OPA WASM policy evaluation engine.
4. Implement Kahn's DAG workflow parser and validator.
5. Build Saga compensation state machine and cancellation coordinator.
6. Implement multi-signature approval quorum service with atomic CAS nonces.

#### 5.2.7 Security Requirements
- Ephemeral JWT tokens strictly capped at 1-hour TTL.
- OPA policy evaluation executed in deterministic, isolated WASM sandbox with zero network/disk access.
- Canonical argument snapshots must be immutable between policy authorization and tool dispatch (`AUDIT3-02`).
- Approval nonces must be atomically consumed via single-statement CAS under PostgreSQL row locks (`ADV-40-04`).

#### 5.2.8 Failure and Recovery Behavior
- Node failure during DAG execution initiates Saga compensation: executes registered compensation handlers for completed predecessor nodes in reverse topological order.
- Cooperative cancellation sends `SIGINT` to workers; if worker fails to terminate within 5 seconds, `ProcessWatchdog` issues `SIGKILL`.
- OPA policy evaluation error fails closed (denies action with `403 Forbidden`).

#### 5.2.9 Unit and Integration Test Specifications
- Kahn's algorithm test: Submits cyclic DAG `A -> B -> C -> A`; asserts validation fails with `400 Bad Request (CYCLIC_DEPENDENCY_DETECTED)`.
- Approval CAS race test: 20 concurrent threads attempt consuming the same approval nonce; asserts exactly 1 thread receives 200 OK, 19 receive 409 Conflict.
- Canonical argument immutability test: Confirms canonical argument hash evaluated by OPA matches dispatch payload byte-for-byte.
- Normalization preservation test: Verifies whitespace trimming applies only to annotated schema fields; raw prompt strings are preserved intact.

#### 5.2.10 Adversarial Test Scenarios
- JCS delimiter injection: Attacker crafts JSON arguments with embedded delimiters (`:`, `,`); asserts canonical RFC 8785 representation produces unique, collision-resistant hashes.
- IEEE 754 precision boundary test: Submits numbers outside safe integer range ($> 2^{53} - 1$); asserts validation rejects or preserves exact string representation.
- Cross-tenant approval hijack: Principal from Tenant A attempts approving Tenant B approval request; asserts request rejected with `403 Forbidden`.

#### 5.2.11 Observability Requirements
- Distributed tracing: W3C `traceparent` context propagated across DAG nodes.
- Metrics: `workflow_execution_duration_seconds`, `policy_evaluation_duration_seconds`, `approval_quorum_latency_seconds`.

#### 5.2.12 Acceptance Criteria
- Cyclic DAGs deterministically rejected at submission time.
- Single-statement CAS guarantees exactly-once approval nonce consumption.
- Canonical argument derivation complies with RFC 8785 without business data corruption.
- Saga engine reliably executes compensations upon simulated task failure.

#### 5.2.13 Evidence Required for Acceptance
- Unit test execution logs covering DAG validation, CAS nonces, and JCS canonicalization.
- Benchmark reports confirming policy evaluation latency $\le 5\text{ms}$.

#### 5.2.14 Rollback and Recovery Strategy
- Blue/green deployment: Control plane services deployed alongside previous version; ingress traffic shifted via Kubernetes Service selector.
- In-flight workflows drain or checkpoint cleanly before worker process termination.

#### 5.2.15 Unresolved Technical Risks
- Latency overhead of evaluating complex Rego policies with large context bundles.
- Saga compensation complexity when external third-party services lack native undo APIs.

#### 5.2.16 Explicit Authorization Gate
**PHASE 4.3 AUTHORIZATION GATE:** `STRICTLY GATED / NOT AUTHORIZED`  
Prerequisites: Phase 4.2 complete and verified; formal user sign-off.

---

### 5.3 Phase 4.4: Execution Engine & Multi-Tier Sandbox Infrastructure

#### 5.3.1 Objective and Scope
Build the runtime execution plane capable of dispatching tool invocations across multi-tier sandboxes with strict resource and residency controls, enforcing four explicit Workload Trust Profiles, cgroup v2 accounting, and hardened WSL2 isolation.

#### 5.3.2 Architecture Dependencies
- Master Architecture Section 5.4 (Router), Section 5.5 (Residency), Section 5.6 (Sandboxes).
- ADR-03 (Isolation Tiers), ADR-04 (GPU Trust Profiles), ADR-05 (Sovereignty).
- Adversarial Findings: `ADV-40-06` (WSL2 Secrets), `AUDIT3-04` (GPU Exposure & cgroups).

#### 5.3.3 Database Dependencies
- Tables 6, 7, 10, 11, 16.

#### 5.3.4 API and Contract Dependencies
- Tool execution contract (`ToolExecutionRequest`, `ToolExecutionResponse`).
- gVisor `runsc` runtime interface.
- Linux `bwrap` (Bubblewrap) CLI interface.
- Model provider APIs (OpenAI, Anthropic, Google Vertex AI, Azure OpenAI).

#### 5.3.5 Required Modules and Interfaces
- `app/sandboxes/gvisor.py`: Tier 3 untrusted CPU sandbox runner.
- `app/sandboxes/bubblewrap.py`: Tier 2 hardened Bubblewrap runner.
- `app/sandboxes/cgroups.py`: External root supervisor managing cgroup v2 hierarchies.
- `app/sandboxes/watchdog.py`: Process timeout watchdog.
- `app/models/router.py`: Multi-model domestic sovereignty router.
- `app/models/quotas.py`: Token rate limiter and tenant quota manager.

#### 5.3.6 Proposed Implementation Sequence
1. Build external root-owned cgroup v2 supervisor daemon.
2. Implement gVisor `runsc` container launcher with network namespace isolation.
3. Implement Bubblewrap `bwrap` launcher with static host binary allowlists.
4. Implement the 4 Workload Trust Profiles (A: CPU, B: Trusted GPU, C: Untrusted GPU, D: Unsupported).
5. Build hardened WSL2 configuration scripts and veth packet filters.
6. Implement `MultiModelRouter` with residency zone attestation.
7. Integrate `ProcessWatchdog` enforcing 30-second execution deadlines.

#### 5.3.7 Security Requirements
- Untrusted user GPU execution strictly fails closed (`Profile C: 403 Forbidden`).
- Profile B (Trusted GPU) restricted to allowlisted static binaries, signed weights, minimal device nodes (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`), and revoked network (`--unshare-net`).
- WSL2 profile must enforce `/etc/wsl.conf` with automount false, unmounted `/mnt/c/`, environment variable clearing, and RFC 1918/3927 packet dropping at veth bridge.
- Raw tool secrets injected via ephemeral file descriptors or environment files in tmpfs; never visible to agent LLMs.

#### 5.3.8 Failure and Recovery Behavior
- Sandbox timeout: `ProcessWatchdog` issues `SIGTERM`, waits 5 seconds, escalates to `SIGKILL`; records execution timeout in `tool_invocations`.
- Sandbox OOM: Linux cgroup v2 out-of-memory killer terminates sandbox; watchdog detects exit code 137 and records resource exhaustion.
- Model provider failure: Router fails over to fallback provider within the same data residency zone; if no domestic provider available, fails closed with `503 Service Unavailable`.

#### 5.3.9 Unit and Integration Test Specifications
- Sandbox breakout test: Attempts reading host `/etc/shadow` from inside gVisor container; asserts permission denied.
- Network isolation test: Attempts connecting to AWS metadata IP `169.254.169.254` from sandbox; asserts connection drops or fails immediately.
- Untrusted GPU rejection test: Requests GPU execution profile with non-whitelisted binary; asserts system returns `403 Forbidden (UNTRUSTED_GPU_EXECUTION_BLOCKED)`.
- WSL2 isolation test: Inspects filesystem inside WSL2 sandbox; asserts `/mnt/c/` is not mounted.

#### 5.3.10 Adversarial Test Scenarios
- GPU host-driver attack simulation: Probes `/dev/nvidiactl` with malformed ioctl syscalls; verifies cgroup restrictions and supervisor isolation contain worker.
- Prompt injection data exfiltration attempt: Injected prompt instructs tool to POST sensitive data to external URL; asserts network namespace blocks egress traffic.
- Fork bomb stress test: Sandbox executes recursive process spawning; asserts cgroup v2 `pids.max` limit throttles process creation cleanly.

#### 5.3.11 Observability Requirements
- Metrics: `sandbox_execution_duration_seconds`, `sandbox_memory_usage_bytes`, `sandbox_timeout_count`, `model_routing_latency_seconds`.
- Audit logs: Record every sandbox dispatch with cgroup path, container ID, and execution exit code.

#### 5.3.12 Acceptance Criteria
- Profile A runs inside gVisor `runsc` with independent virtualized kernel.
- Profile B runs under Bubblewrap with external cgroup v2 accounting and revoked network.
- Profile C deterministically rejects untrusted GPU code with 403.
- WSL2 environment completely unmounts `/mnt/c/` and sanitizes host secrets.
- Data residency router strictly prevents cross-border prompt routing.

#### 5.3.13 Evidence Required for Acceptance
- Automated test logs verifying gVisor and Bubblewrap containment.
- Penetration test report validating WSL2 host filesystem isolation.
- Egress network packet capture demonstrating metadata service blocking.

#### 5.3.14 Rollback and Recovery Strategy
- Sandbox images version-pinned; rollback shifts invocation dispatcher to previous container image tags.
- Host supervisor cgroup cleanup script cleans stranded cgroup slices on restart.

#### 5.3.15 Unresolved Technical Risks
- Performance overhead of gVisor syscall interception on I/O-intensive tools.
- Proprietary NVIDIA driver security vulnerabilities at the host kernel interface.

#### 5.3.16 Explicit Authorization Gate
**PHASE 4.4 AUTHORIZATION GATE:** `STRICTLY GATED / NOT AUTHORIZED`  
Prerequisites: Phase 4.3 complete and verified; formal user sign-off.

---

### 5.4 Phase 4.5: Reliability Infrastructure, Transactional Outbox & Reconciler

#### 5.4.1 Objective and Scope
Implement enterprise message delivery guarantees, distributed worker leases, monotonic fencing token enforcement, the 4-profile downstream execution capability matrix, and automated side-effect reconciliation.

#### 5.4.2 Architecture Dependencies
- Master Architecture Section 5.3 (Reliability & Fencing), Section 5.3.2 (Capability Profiles), Section 5.3.3 (Outbox/Inbox), Section 5.3.4 (Idempotency).
- ADR-10 (Capability Fencing), ADR-11 (Recovery State Separation), ADR-12 (Canonical Preimage & Arguments).
- Adversarial Findings: `ADV-40-01` (Fencing), `AUDIT3-01` (Workflow Resumption & Claim Query), `AUDIT3-02` (Idempotency & Fail-Closed Anti-Replay).

#### 5.4.3 Database Dependencies
- Tables 6, 7, 8, 9, 11, 12, 13, 22, 23.

#### 5.4.4 API and Contract Dependencies
- External tool HTTP clients with request timeouts and retry handlers.
- Transactional Outbox publisher loop.
- SideEffectReconciler background daemon.

#### 5.4.5 Required Modules and Interfaces
- `app/reliability/lease.py`: Worker heartbeat and lease maintenance.
- `app/reliability/fencing.py`: Downstream fencing token protocol handler.
- `app/reliability/outbox.py`: Outbox event poller and publisher.
- `app/reliability/inbox.py`: Inbox deduplication filter.
- `app/daemons/reconciler.py`: Background reconciliation worker.

#### 5.4.6 Proposed Implementation Sequence
1. Implement worker lease renewal heartbeat loop with monotonic CAS verification.
2. Build Transactional Outbox publisher polling `public.transactional_outbox` with backpressure and bounded retry logic (max 5 attempts with exponential backoff).
3. Implement outbox poison-message isolation: unpublishable messages transition to `is_poison = TRUE` with `dead_lettered_at = CLOCK_TIMESTAMP()`, preventing Head-of-Line queue blocking (DAY5-CC-10). Build administrative dead-letter queue inspection and redrive API.
4. Build Transactional Inbox deduplicator enforcing `(tenant_id, message_id)` uniqueness.
5. Implement the 4-profile tool execution dispatcher (Profiles 1 through 4).
6. Implement Profile 1 downstream atomic fencing verification enforcing the 5-step atomic protocol: monotonic check, 412 on stale token, 200 cached replay on identical payload, 409 conflict on mismatched payload, and atomic advancement on higher token (DAY5-CC-07, ADR-10).
7. Implement Profile 4 lease runway preflight check ($t_{\text{lease\_exp}} - \text{now}() \ge 5\text{s} + t_{\text{timeout}}$) and `UNKNOWN` state handler.
8. Build `SideEffectReconciler` daemon querying external APIs for `UNKNOWN` tasks.

#### 5.4.7 Security Requirements
- Monotonic fencing tokens must advance on every claim; workers with stale tokens must be rejected by database mutations (`ADV-40-01`).
- Profile 4 external calls resulting in uncertain state must **never** be automatically retried; task must pause and transition to `UNKNOWN`.
- Downstream systems in Profile 1 must enforce the complete atomic protocol: reject `token < current_token` with 412; return cached replay if `token == current_token` with matching payload; reject with 409 Conflict if `token == current_token` with conflicting payload; and advance and execute if `token > current_token` (DAY5-CC-07).

#### 5.4.8 Failure and Recovery Behavior
- Worker pause / GC freeze: Worker pauses for $>30\text{s}$; lease expires. Another worker claims task with incremented token. Stale worker resumes and attempts update; receives `409 Conflict (STALE_FENCING_TOKEN)` and aborts.
- Network partition during tool dispatch: Result is unconfirmed; system records `side_effect_status = 'UNKNOWN'` and task `recovery_state = 'AWAITING_RECONCILIATION'`. Task is excluded from worker claims until reconciler probes downstream API.
- Reconciler resolution: If reconciler confirms downstream operation succeeded, it durably records result and sets `COMMITTED`; task becomes claimable under `RESUMING_IN_FLIGHT` and skips re-execution.

#### 5.4.9 Unit and Integration Test Specifications
- Simulated GC pause test: Worker pauses via `SIGSTOP` for 45s; lease expires and task is claimed by Worker 2; Worker 1 resumes (`SIGCONT`) and attempts database write; asserts write fails with 409 Conflict.
- Profile 4 timeout test: Tool invocation times out; asserts record marked `UNKNOWN`, task marked `AWAITING_RECONCILIATION`, and no automatic retry is attempted.
- Outbox publishing test: Inserts outbox event; asserts publisher picks up event, emits to message bus, and marks `published = true`.
- Inbox deduplication test: Sends identical message ID twice; asserts second message is ignored without processing.

#### 5.4.10 Adversarial Test Scenarios
- Downstream token replay attack: Stale worker attempts calling Profile 1 downstream service with old fencing token; asserts downstream service rejects request with 412 Precondition Failed.
- Lease runway expiration race: Worker lease has 3 seconds remaining; tool requires 10 seconds timeout; asserts preflight runway check blocks dispatch ($3\text{s} < 5\text{s} + 10\text{s}$) and renews lease first.
- Reconciler crash test: Reconciler daemon killed mid-probe; restarts and resumes reconciliation without corrupting task state.

#### 5.4.11 Observability Requirements
- Metrics: `worker_lease_renewals_total`, `stale_fencing_rejections_total`, `outbox_unprocessed_events_count`, `side_effects_unknown_total`.
- Alerts: PagerDuty alert triggered if `side_effects_unknown_total > 5` for $>15\text{ minutes}$.

#### 5.4.12 Acceptance Criteria
- Atomic fencing tokens eliminate dual-writer split-brain state under simulated network partitions.
- Uncertain Profile 4 operations transition to `UNKNOWN` without blind retries.
- Reconciler daemon correctly resolves `UNKNOWN` states via idempotent probe APIs.
- Outbox publisher guarantees at-least-once message delivery without event loss.

#### 5.4.13 Evidence Required for Acceptance
- Chaos test execution logs simulating 45s worker pauses and network partitions.
- Outbox/Inbox delivery verification logs demonstrating zero message loss.

#### 5.4.14 Rollback and Recovery Strategy
- Decoupled daemon architecture: Outbox and Reconciler daemons can be stopped independently without interrupting primary API ingress.
- Tasks in `UNKNOWN` state can be manually updated by operations personnel using administrative CLI.

#### 5.4.15 Unresolved Technical Risks
- External third-party APIs lacking query/probe endpoints to resolve `UNKNOWN` states.
- High outbox table growth rate requiring aggressive daily partition truncation.

#### 5.4.16 Explicit Authorization Gate
**PHASE 4.5 AUTHORIZATION GATE:** `STRICTLY GATED / NOT AUTHORIZED`  
Prerequisites: Phase 4.4 complete and verified; formal user sign-off.

---

### 5.5 Phase 4.6: Observability, Continuous Evaluation & Cryptographic WORM Anchoring

#### 5.5.1 Objective and Scope
Deploy deep observability pipelines, sensitive data scrubbers, synthetic eval benchmark harnesses, out-of-process audit collector daemons, local `O_SYNC` WAL buffering, and external AWS S3 Object Lock micro-anchoring.

#### 5.5.2 Architecture Dependencies
- Master Architecture Section 5.11 (Observability), Section 5.12 (Audit & Evals).
- ADR-09 (Cryptographic Audit WAL & S3 Micro-Anchoring), ADR-12 (Evaluation Evals).
- Adversarial Findings: `ADV-40-05` (Audit Tampering), `AUDIT3-03` (Full-Object SHA-256 & Disaster Recovery).

#### 5.5.3 Database Dependencies
- Tables 20, 21, 24.

#### 5.5.4 API and Contract Dependencies
- AWS S3 SDK (Object Lock Compliance Mode API).
- RFC 3161 Time-Stamp Authority (TSA) HTTP client.
- OpenTelemetry Collector OTLP gRPC endpoint.
- Prometheus / Grafana metrics exporter.

#### 5.5.5 Required Modules and Interfaces
- `app/audit/collector.py`: Out-of-process audit daemon.
- `app/audit/wal.py`: Local `O_SYNC` write-ahead log buffer.
- `app/audit/s3_anchor.py`: 5-minute S3 WORM micro-anchoring engine.
- `app/audit/tsa.py`: RFC 3161 timestamping client.
- `app/audit/scanner.py`: Continuous sequence-gap and missing-anchor scanner.
- `app/audit/rehydration.py`: Disaster recovery sequence rehydration pipeline.
- `app/observability/scrubber.py`: Three-layer sensitive data scrubber.
- `app/eval/runner.py`: Continuous evaluation harness.

#### 5.5.6 Proposed Implementation Sequence
1. Build three-layer sensitive data scrubber (Pydantic, Hyperscan, contextual redactor).
2. Implement out-of-process audit collector daemon with local `O_SYNC` WAL buffering.
3. Implement 9-step Audit WAL Recycling Protocol (`AUDIT3-03`).
4. Build AWS S3 Object Lock uploader verifying full-object SHA-256 via `x-amz-checksum-sha256`.
5. Integrate RFC 3161 TSA signed token generation and local `AnchorReceipt` storage.
6. Build continuous background sequence-gap and missing-anchor scanner.
7. Build disaster recovery sequence rehydration pipeline from S3 metadata (DAY5-CC-09): traverses all remote S3 object metadata via `ListObjectsV2`, extracts `[seq_start, seq_end]` boundaries and SHA-256 checksums, and performs contiguous gap detection ($seq_{i+1}.\text{start} == seq_i.\text{end} + 1$) and duplicate detection. Taking a naive maximum sequence number is strictly barred.
8. Implement continuous evaluation harness running benchmark suites from Table 20.

#### 5.5.7 Security Requirements
- Audit WAL collector runs as dedicated unprivileged user `agentops_audit` with write-only access to local WAL.
- In-database audit trigger (`trg_audit_immutable`) provides application-level defense-in-depth against accidental modification. Absolute regulatory WORM immutability and non-repudiation are guaranteed strictly by external AWS S3 Object Lock in **Compliance Mode** with 7-year retention hold; AWS root account cannot bypass retention (DAY5-CC-05).
- Full-object SHA-256 (`x-amz-checksum-sha256`) mandatory; S3 multipart composite ETags strictly discarded (`AUDIT3-03`).
- WAL buffer saturation at 90% must shed ingress load (`503 Service Unavailable (AUDIT_BUFFER_SATURATION)`) and pause worker task claims to prevent unlogged operations.

#### 5.5.8 Failure and Recovery Behavior
- Audit collector crash: Daemon restarts, opens local WAL with `O_SYNC`, reads last acknowledged sequence number, and resumes streaming without event loss.
- Total host/disk destruction: Local receipts lost; disaster recovery pipeline uses AWS S3 `ListObjectsV2`, extracts sequence ranges and SHA-256 checksums from object metadata, performs sequence-gap and duplicate detection, and rehydrates audit history.
- S3 outage: Micro-anchoring retries with exponential backoff; local `O_SYNC` buffer holds events up to 90% capacity; if capacity reached, admission shedding protects audit integrity.

#### 5.5.9 Unit and Integration Test Specifications
- 9-step WAL recycling test: Emits audit events, triggers anchoring; verifies WAL segment is deleted **only after** S3 Version ID and RFC 3161 TSA token are recorded in local `AnchorReceipt`.
- Full-object SHA-256 verification test: Generates multipart payload; asserts collector computes SHA-256 across concatenated bytes and matches `x-amz-checksum-sha256`.
- Sequence gap detection test: Injects artificial gap in audit sequence ($1, 2, 4$); asserts background scanner detects missing sequence #3 and raises alert within 60 seconds.
- Scrubber redaction test: Passes synthetic prompts containing SSNs, API keys, and credit cards; verifies scrubber redacts 100% of sensitive entities before logging.

#### 5.5.10 Adversarial Test Scenarios
- Local database admin audit tampering: DBA mutates `payload` in `public.audit_events`; asserts cryptographic Merkle chain verification fails on subsequent audit scan.
- S3 Object Lock deletion attack: S3 admin attempts issuing `DeleteObject` on anchored segment; asserts S3 rejects request with `403 Access Denied (ObjectLockConflict)`.
- WAL buffer saturation stress test: Injects burst traffic overwhelming S3 micro-anchor rate; asserts system sheds load with 503 RFC 7807 when buffer reaches 90%.

#### 5.5.11 Observability Requirements
- Metrics: `audit_events_logged_total`, `audit_wal_buffer_bytes`, `audit_wal_saturation_ratio`, `audit_anchoring_duration_seconds`, `audit_sequence_gap_count`.
- Alerts: Critical alert on `audit_sequence_gap_count > 0` or `audit_wal_saturation_ratio >= 0.85`.

#### 5.5.12 Acceptance Criteria
- 100% of audit events recorded in cryptographically chained sequence.
- S3 micro-anchoring executes every 5 minutes in Object Lock Compliance Mode.
- Full-object SHA-256 verified on all remote segments (zero multipart composite ETags accepted).
- Background gap scanner detects sequence anomalies within 60 seconds.
- Disaster recovery rehydration successfully reconstructs full audit history from S3 metadata.

#### 5.5.13 Evidence Required for Acceptance
- Cryptographic verification report proving audit chain integrity across 10,000 synthetic events.
- AWS S3 Object Lock compliance configuration attestation.
- RFC 3161 TSA token verification log.
- Automated eval suite score report ($\ge 0.92$ accuracy across regression benchmarks).

#### 5.5.14 Rollback and Recovery Strategy
- Audit collector runs out-of-process; failures do not disrupt transactional database operations until WAL buffer reaches saturation threshold.
- Disaster recovery runbook provides automated Terraform script rehydrating audit infrastructure in secondary AWS region.

#### 5.5.15 Unresolved Technical Risks
- Third-party RFC 3161 TSA server availability during prolonged internet routing outages.
- High cloud storage costs associated with continuous S3 Object Lock versioning across high-throughput enterprise workloads.

#### 5.5.16 Explicit Authorization Gate
**PHASE 4.6 AUTHORIZATION GATE:** `STRICTLY GATED / NOT AUTHORIZED`  
Prerequisites: Phase 4.5 complete and verified; formal user sign-off.
---

## 6. Mandatory Technical Qualifications & Invariant Preservation

In strict accordance with Day 3.1 acceptance qualifications, the implementation roadmap establishes the following permanent technical rules. These rules must be preserved across all downstream engineering phases.

### 6.1 Workflow Recovery: Committed Invocation vs. Durable Checkpoint
1. **Separation of Concerns:** A task's aggregate recovery state (`public.tasks.recovery_state`) is decoupled from per-invocation records (`public.tool_invocations.side_effect_status`).
2. **Intent Before Dispatch:** Workers **MUST** persist tool intent (`side_effect_status = 'PENDING'`) and downstream correlation identifiers in PostgreSQL before emitting any network request.
3. **Durable Result Recording:** External API success **MUST** be committed durably to `public.tool_invocations` (`COMMITTED`) and `public.task_checkpoints` before the task advances.
4. **Uncertainty Principle:** If a worker crashes before persisting the result, or if a network partition occurs, the side effect **MUST** be classified as `UNKNOWN`. Workers **MUST NEVER** infer external success from worker process state alone.
5. **Reconciliation Before Replay:** Tasks with uncertain invocations transition to `recovery_state = 'AWAITING_RECONCILIATION'` (`RECONCILIATION_REQUIRED`) and are strictly excluded from automated worker claims until reconciled.
6. **Transactional Outbox Boundary:** A transactional outbox guarantees internal intent delivery to message brokers; it **CANNOT** make an external third-party HTTP API call atomic with PostgreSQL.

### 6.2 Downstream Fencing Semantics (Profile 1 Atomic Validation)
Downstream services supporting Profile 1 fencing must implement a complete, atomic verification protocol:
1. **Atomic Token Validation:** The downstream service must atomically evaluate `fencing_token >= current_registered_token` against its authoritative state.
2. **Identity & Resource Binding:** The operation must be bound to the exact tenant identity, resource identifier, and logical operation scope.
3. **Protocol Distinction Matrix:**
   - *Stale-Token Rejection:* Request with `fencing_token < current_registered_token` is immediately rejected (`412 Precondition Failed`).
   - *Duplicate-Request Detection:* Repeated request with identical `fencing_token` and identical `idempotency_key` returns the cached result without re-executing.
   - *Same-Token Concurrent Requests:* Concurrent requests with identical `fencing_token` but different operation payloads trigger a mutual-exclusion conflict (`409 Conflict`).
   - *Atomic Mutation:* Successful validation advances the downstream token and executes the state change in a single atomic transaction.

### 6.3 Profile 4 Lease Runway Boundary (Risk Reduction vs. Prevention)
1. **Risk Reduction Mechanism:** The preflight lease check ($\Delta t = t_{\text{lease\_expires\_at}} - \text{CLOCK\_TIMESTAMP}() \ge 5\text{s} + t_{\text{timeout}}$) is a **risk-reduction mechanism**, NOT an external fencing or prevention guarantee.
2. **No Prevention Guarantee:** A worker can experience an OS freeze or hypervisor pause immediately after evaluating the runway and before issuing the network packet.
3. **Anti-Retry Invariant:** Because Profile 4 downstream targets lack fencing and idempotency, unconfirmed calls resulting in network drops **MUST** be treated as `UNKNOWN` and **MUST NEVER** be automatically retried.

### 6.4 Canonical Arguments & TOCTOU Protection
To eliminate Time-of-Check to Time-of-Use (TOCTOU) discrepancies and parameter injection, the platform mandates the following immutable 7-step sequence:
1. **Tool Schema Validation:** Validate raw arguments against registered JSON Schema.
2. **Permitted Field Normalization:** Apply schema-governed field normalization only to explicitly annotated fields (`x-agentops-normalize: "trim"`, `x-agentops-unicode: "nfc"`). Raw strings, code, and prompts remain unaltered.
3. **RFC 8785 Canonical Bytes:** Serialize the normalized dictionary into canonical bytes using RFC 8785 JSON Canonicalization Scheme (JCS).
4. **Canonical Argument Digest:** Compute `SHA-256` digest over the canonical bytes (`canonical_argument_hash`).
5. **Policy Authorization:** Pass the canonical representation and digest to OPA for authorization.
6. **Immutable Dispatch:** Dispatch the **exact, identical canonical bytes** to the tool sandbox.
7. **Audit Record Binding:** Durably record the digest in `public.tool_invocations` and `public.audit_events`.
8. **IEEE 754 Constraints:** Disallow `NaN`, `Infinity`, and numbers outside the safe integer range $[-(2^{53} - 1), 2^{53} - 1]$ in canonical representations.

### 6.5 Audit WAL Durability vs. Host-Loss Disaster Recovery
1. **Durability Hierarchy:**
   - *Local Write Durability:* Local append with `O_SYNC` provides synchronous disk write durability for the local host.
   - *Local Metadata Durability:* `O_SYNC` flushes file data and metadata, preventing file corruption on local OS crashes.
   - *Remote Object Durability:* S3 Object Lock Compliance Mode guarantees remote, immutable object durability surviving total host or NVMe destruction.
2. **Disaster Recovery Model:** If the local disk and receipt file (`anchor_receipts.json`) are completely destroyed:
   - Recovery uses AWS S3 `ListObjectsV2` across the WORM bucket.
   - Remote objects contain sequence ranges, timestamps, and full-object SHA-256 hashes in S3 object user metadata.
   - The disaster recovery pipeline executes sequence-gap detection and duplicate detection to reconstruct the full audit log without relying on local host receipts.
3. **Micro-Anchor Exposure Window:** The 5-minute micro-anchor interval represents an exposure window for unanchored local events during catastrophic host destruction, not an absolute guarantee that zero data loss occurs under physical hardware incineration.

### 6.6 GPU Isolation Trust Boundaries
1. **Hardware & Driver Trust:** The host kernel and NVIDIA Data Center driver (550.x+) represent the physical trust boundary.
2. **Supervisor Ownership:** Bubblewrap is recognized as a user namespace and filesystem isolation tool. It **does not** configure cgroups. cgroup v2 resource limits (`memory.max`, `pids.max`, `cpuset.cpus`) must be configured and owned by an **external root-owned supervisor daemon**.
3. **Device Node Exposure:** Profile B exposes minimal character device nodes (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`) with network unshared (`--unshare-net`).
4. **Workload Trust Profiles:**
   - *Profile A (Untrusted CPU):* Tier 3 gVisor `runsc`.
   - *Profile B (Trusted GPU):* Static allowlisted host binaries, verified weights, hardware attestation.
   - *Profile C (Untrusted GPU):* **Fails closed (`403 Forbidden`)**.
   - *Profile D (Unsupported Hardware):* **Fails closed (`400 Bad Request`)**.
5. **Confidential Computing Models:** Differentiate AMD SEV-SNP (VM memory encryption), Intel TDX (trust domain extensions), and NVIDIA Confidential Computing (CC, PCIe/GPU encryption). Hardware attestation tokens must be cryptographically verified prior to loading sensitive weights.

### 6.7 Independent Acceptance & Gating Rigor
1. **Separation of Milestones:**
   - *Documentation Completion:* Architecture specification verified for internal consistency.
   - *Implementation Completion:* Production source code authored and unit tested.
   - *Verification Completion:* Automated adversarial and chaos test suites executed and passed.
   - *Production Acceptance:* Formal stakeholder sign-off and deployment authorization.
2. **No Automatic Authorization:** A completed documentation milestone **NEVER** automatically authorizes subsequent implementation phases. Each phase requires an independent authorization gate.

---

## 7. Master Traceability Matrix

### 7.1 Architecture Domains to Implementation Roadmap Phases

| Master Architecture Domain | Primary Roadmap Phase | Supporting Workstreams | Governing ADRs | Key Deliverables |
| :--- | :---: | :--- | :--- | :--- |
| **Domain 1: Agent Runtime & Lifecycle** | Phase 4.3 | WS 1, 4, 6 | ADR-01, ADR-06 | AgentRegistry, lifecycle state machine, turn limits. |
| **Domain 2: Workflows & DAG Orchestration** | Phase 4.3 | WS 1, 9 | ADR-08 | Kahn's DAG validator, Saga compensation, cancellation. |
| **Domain 3: Task Reliability & Fencing** | Phase 4.5 | WS 6, 8 | ADR-10, ADR-11, ADR-12 | Atomic claim CTE, fencing tokens, 4 capability profiles. |
| **Domain 4: Model Execution & Routing** | Phase 4.4 | WS 11 | ADR-05 | MultiModelRouter, fallback providers, token quotas. |
| **Domain 5: Data Residency & Sovereignty** | Phase 4.4 | WS 11 | ADR-05 | Residency zone verification, domestic routing filter. |
| **Domain 6: Tool Sandboxing & Isolation** | Phase 4.4 | WS 7, 10 | ADR-03, ADR-04 | gVisor runsc, Bubblewrap bwrap, cgroups, WSL2 profile. |
| **Domain 7: Long-Term Memory & Vectors** | Phase 4.2 & 4.4 | WS 2, 12 | ADR-02 | LIST-partitioned `memory_records`, poisoning filters. |
| **Domain 8: Human Approvals & Quorums** | Phase 4.3 | WS 1, 5 | ADR-06 | Multi-sig quorums, composite CAS nonces (`ADV-40-02`). |
| **Domain 9: Identity & Zero-Trust (IAM)** | Phase 4.3 | WS 4 | ADR-06 | SPIFFE/SPIRE SVIDs, 1-hour RS256 JWT tokens. |
| **Domain 10: Policy Engine & Governance** | Phase 4.3 | WS 5 | ADR-07, ADR-12 | Embedded OPA WASM, signed Rego bundles, canonical JCS. |
| **Domain 11: Telemetry & Scrubbing** | Phase 4.6 | WS 14 | ADR-09 | OpenTelemetry tracing, 3-layer sensitive data scrubber. |
| **Domain 12: Cryptographic Audit & Evals** | Phase 4.6 | WS 13, 15 | ADR-09, ADR-12 | Out-of-process WAL, S3 Object Lock, TSA, eval suites. |

---

### 7.2 Architecture Decision Records (ADRs) to Implementation Phases

| ADR ID | Decision Title | Implementation Phase | Target Modules / Artifacts | Verification Method |
| :--- | :--- | :---: | :--- | :--- |
| **ADR-01** | Relational-First Architecture (PostgreSQL 16) | Phase 4.2 | `migrations/versions/`, `app/db/` | Schema inspection, transaction isolation tests. |
| **ADR-02** | Composite Tenant Foreign Keys & Partitioning | Phase 4.2 | `app/db/models/`, `app/db/rls.py` | Foreign key violation tests, RLS bypass suites. |
| **ADR-03** | Tiered Isolation (gVisor & Bubblewrap) | Phase 4.4 | `app/sandboxes/gvisor.py`, `app/sandboxes/bubblewrap.py` | Sandbox breakout tests, syscall filtering tests. |
| **ADR-04** | Explicit Workload Trust Profiles (A-D) | Phase 4.4 | `app/sandboxes/profiles.py` | Untrusted GPU rejection test (`403 Forbidden`). |
| **ADR-05** | Domestic Sovereignty & Model Routing | Phase 4.4 | `app/models/router.py`, `app/models/residency.py` | Cross-border routing prevention tests. |
| **ADR-06** | Zero-Trust SPIFFE Identity & CAS Quorums | Phase 4.3 | `app/identity/spiffe.py`, `app/approvals/quorum.py` | SVID attestation tests, concurrent CAS nonce race. |
| **ADR-07** | Deterministic OPA WASM Policy Bundles | Phase 4.3 | `app/policy/engine.py`, `app/policy/bundles/` | Policy evaluation benchmarks ($\le 5\text{ms}$). |
| **ADR-08** | Directed Acyclic Graph (DAG) & Saga Workflows | Phase 4.3 | `app/orchestration/dag.py`, `app/orchestration/saga.py` | Cyclic DAG rejection (`400`), compensation tests. |
| **ADR-09** | Cryptographic Audit WAL & S3 Micro-Anchors | Phase 4.6 | `app/audit/collector.py`, `app/audit/s3_anchor.py` | Tamper detection, 9-step WAL recycling verification. |
| **ADR-10** | Capability-Based Downstream Execution (Profiles 1-4) | Phase 4.5 | `app/reliability/fencing.py`, `app/tools/registry.py` | Downstream fencing tests, Profile 4 UNKNOWN tests. |
| **ADR-11** | Decoupled Task Recovery State Machine | Phase 4.2 & 4.5 | `app/runtime/lease_engine.py`, `app/db/claim.py` | Resumption from checkpoint, committed invocation skip. |
| **ADR-12** | RFC 8785 Canonical Arguments & Continuous Evals | Phase 4.3 & 4.6 | `app/policy/canonical.py`, `app/eval/runner.py` | JCS preimage verification, prompt regression eval runs. |

---

### 7.3 Consolidated Adversarial Findings to Implementation Phases

| Finding ID | Severity | Root Cause Summary | Remediating Roadmap Phase | Specific Roadmap Deliverable & Verification |
| :--- | :---: | :--- | :---: | :--- |
| **ADV-40-01** | CRITICAL | Stale worker execution of external tools. | Phase 4.5 | 4-profile capability matrix; monotonic fencing; lease runway. |
| **ADV-40-02** | CRITICAL | Cross-tenant approval nonce collision. | Phase 4.2 & 4.3 | Composite unique constraint `(tenant_id, nonce)` on Table 14. |
| **ADV-40-03** | CRITICAL | Relational model entity ambiguity. | Phase 4.2 | Canonical 24 Physical Tables catalog and Alembic DDL. |
| **ADV-40-04** | HIGH | Race condition in concurrent approval nonces. | Phase 4.3 | Atomic single-statement CAS update under PostgreSQL row locks. |
| **ADV-40-05** | HIGH | Local DBA tampering with audit records. | Phase 4.6 | Out-of-process WAL, 5-minute S3 micro-anchors, gap scanner. |
| **ADV-40-06** | HIGH | Default WSL2 configuration exposing host secrets. | Phase 4.4 | Hardened `/etc/wsl.conf`, unmount `/mnt/c/`, veth filtering. |
| **ADV-40-07** | HIGH | Workflow cancellation race; cyclic DAGs. | Phase 4.3 | Static Kahn's cycle check (`400`), 5-second deadline, Sagas. |
| **ADV-40-08** | HIGH | Model provider outage / quota exhaustion. | Phase 4.4 | MultiModelRouter, fallback providers, residency filtering. |
| **ADV-40-09** | HIGH | Agent memory poisoning & prompt injection. | Phase 4.4 | Two-tier memory poisoning filter, provenance tracking. |
| **ADV-40-10** | MEDIUM | Lack of automated prompt regression testing. | Phase 4.6 | Continuous evaluation harness running Table 20 benchmarks. |
| **REV11-01** | CRITICAL | Downstream services lack atomic fencing check. | Phase 4.5 | Profile 1 atomic fencing protocol specification and validation. |
| **REV11-02** | HIGH | Entity naming inconsistencies in Section 6. | Phase 4.2 | Canonical 24 Physical Tables 1-to-1 mapping. |
| **REV11-03** | HIGH | Missing tenant_id on foreign key references. | Phase 4.2 | Composite foreign keys `(tenant_id, parent_id)` on child tables. |
| **REV11-04** | HIGH | Incomplete saga rollback specifications. | Phase 4.3 | Backward compensation coordinator and idempotent handlers. |
| **REV11-05** | MEDIUM | Secret rotation mechanism missing. | Phase 4.4 | Vault dynamic secrets integration; ephemeral tmpfs injection. |
| **REV12-01** | HIGH | Fencing counter location and claim query. | Phase 4.2 & 4.5 | Dedicated `public.task_fencing_tokens` and atomic claim CTE. |
| **REV12-02** | HIGH | Idempotency key preimage delimiter collisions. | Phase 4.3 | Versioned RFC 8785 (JCS) JSON preimage canonicalization. |
| **REV12-03** | HIGH | Table 13 missing explicit FORCE RLS. | Phase 4.2 | `ALTER TABLE public.idempotency_records FORCE ROW LEVEL SECURITY`. |
| **REV12-04** | MEDIUM | Inconsistent task recovery states. | Phase 4.2 & 4.5 | Explicit `recovery_state` (`CLEAN_START`, `RESUMING_IN_FLIGHT`). |
| **AUDIT3-01** | MEDIUM | Stranded workflow execution after turn 1 crash. | Phase 4.2 & 4.5 | Dual claim predicate, atomic fencing increment, resumption skip. |
| **AUDIT3-02** | MEDIUM | Blanket string normalization corrupting data. | Phase 4.3 | Schema-governed field normalization, stable logical ID. |
| **AUDIT3-03** | MEDIUM | S3 multipart ETag ambiguity; WAL loss. | Phase 4.6 | Full-object SHA-256 (`x-amz-checksum-sha256`), 9-step recycling. |
| **AUDIT3-04** | LOW | GPU isolation cgroups and device nodes. | Phase 4.4 | External root cgroup supervisor, explicit `/dev/nvidia*` nodes. |

---

## 8. Governance Invariants & Standing Authorizations Summary

```
================================================================================
AGENTOPS 4.0 ENTERPRISE IMPLEMENTATION ROADMAP: GOVERNANCE SUMMARY
================================================================================
GOVERNING SPECIFICATION: AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md
SPRINT CALENDAR: DAY 4 ROADMAP FINALIZATION (24 NOVEMBER 2026)
TARGET ARCHITECTURE FREEZE: SUNDAY, 29 NOVEMBER 2026
OPERATIONAL MODE: 100% OFFLINE DOCUMENTATION-ONLY SPECIFICATION

CANONICAL RELATIONAL TABLES: 24 (POSTGRESQL 16 DDL SPECIFIED)
PROPOSED ALEMBIC MIGRATIONS: 5 SEQUENTIAL REVISIONS (001 TO 005)
IMPLEMENTATION WORKSTREAMS: 16 CROSS-FUNCTIONAL WORKSTREAMS FULLY DEFINED
PLANNED ENGINEERING PHASES: 5 GATED PHASES (PHASES 4.2 THROUGH 4.6)

ALL IMPLEMENTATION STAGES REMAIN STRICTLY GATED AND NOT AUTHORIZED
STANDING HOLDS: V3.4.10 FROZEN | SQL REV 1.10 FROZEN | PORT 54329 HARNESS HOLD
NEXT MILESTONE: DAY 5 (28 NOV) CROSS-DOCUMENT CONSISTENCY & PRE-CLEARANCE
================================================================================
```

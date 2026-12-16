# AgentOps 4.0 — Enterprise AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure
## Authoritative Master Architecture Specification

> [!IMPORTANT]
> ### STRATEGIC MANDATE: CLEAN-SLATE ENTERPRISE ARCHITECTURE
> - **Product Vision:** Advanced Frontier-Grade AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure.
> - **Architecture Strategy:** Clean-slate production platform design, unbound from historical approval-outbox constraints.
> - **Historical Baseline Preservation:** Architecture `V3.4.10`, SQL Contract `Revision 1.10`, and Alembic head `881bcb83d7fa` remain strictly frozen as historical audit artifacts.
> - **Current Operational Mode:** `OFFLINE MASTER ARCHITECTURE DESIGN AND SPECIFICATION ONLY`. Zero application source modifications, zero database operations, zero Docker/container execution, zero test execution, zero credential access, and **zero Git commands** executed.

---

## 1. Executive Architecture Summary

### 1.1 Product Positioning
AgentOps 4.0 is engineered as an **Enterprise AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure Platform**. It provides mission-critical enterprise environments with the control planes, deterministic execution engines, multi-tier isolation sandboxes, resilient transactional data layers, and deep observability pipelines required to safely operate, govern, and scale autonomous AI agents in production.

Unlike developer-centric agent frameworks that treat governance and reliability as afterthoughts, AgentOps 4.0 treats **multi-tenant isolation, cryptographically verifiable governance, bounded execution, and side-effect reconciliation as first-class architectural primitives**.

### 1.2 The Five-Plane Architectural Model
The platform physically and logically decouples operational concerns into five specialized, independently scalable planes:

```mermaid
flowchart TD
    subgraph ControlPlane["1. Enterprise Control Plane"]
        Registry["Agent & Tool Registry"]
        Identity["Zero-Trust SPIFFE/JWT Identity Engine"]
        PolicyEngine["Policy Engine (OPA / ABAC)"]
        ApprovalQuorum["Interactive Human-in-the-Loop Quorums"]
        ProviderCatalog["Authoritative Provider Registry"]
    end

    subgraph OrchestrationPlane["2. Agent Orchestration Plane"]
        WorkflowDAG["Durable Workflow DAG Choreographer"]
        MultiAgentCoord["Multi-Agent Swarm & Delegation Coordinator"]
        Planner["Bounded ReAct Planning Engine"]
        FSMOrchestrator["Hierarchical State Machine Engine"]
        Scheduler["Distributed Fair-Share Task Scheduler"]
    end

    subgraph ExecutionPlane["3. Agent Execution Plane"]
        ModelRouter["Sovereignty-Aware Multi-Model Router"]
        SandboxRuntime["Multi-Tier Sandbox Runtime (gVisor / bwrap)"]
        ContextManager["Tenant Context & Window Compactor"]
        ProcessWatchdog["Wall-Clock Watchdog & Process Terminator"]
        CheckpointEngine["Stateful Checkpoint & Rehydration Engine"]
    end

    subgraph ReliabilityPlane["4. Reliability and Data Plane"]
        TaskLedger["Authoritative PostgreSQL 16 Task Ledger"]
        OutboxInbox["Transactional Outbox / Inbox Engine"]
        LeaseManager["Distributed Lease & Fencing Token Engine"]
        SideEffectLedger["External Side-Effect & Reconciliation Ledger"]
        Deduplication["Durable Idempotency Engine"]
    end

    subgraph ObservabilityPlane["5. Intelligence and Observability Plane"]
        OTelCollector["OpenTelemetry W3C Distributed Tracing"]
        SemanticScrubber["Semantic Redaction & Schema Allowlisting"]
        EvaluationHarness["Continuous Offline/Online Eval Engine"]
        CostAttributor["Token, Latency & Financial Cost Ledger"]
        AuditLedger["Immutable Cryptographic Audit Ledger"]
    end

    ControlPlane -->|Governance Policies & Quorum Decisions| OrchestrationPlane
    OrchestrationPlane -->|Turn & Step Invocations| ExecutionPlane
    ExecutionPlane -->|State Transitions & Events| ReliabilityPlane
    ExecutionPlane -.->|Traces, Spans & Metrics| ObservabilityPlane
    ReliabilityPlane -.->|Transactional Audit Records| ObservabilityPlane
    ControlPlane -.->|Identity Assertions| ExecutionPlane
```

---

## 2. Product Vision, Scope, and Non-Goals

### 2.1 Core Mission
To provide the definitive software infrastructure for deploying, governing, and scaling high-autonomy, multi-model, multi-agent enterprise workflows with zero unverified side effects, absolute tenant partitioning, and mathematically provable audit trails.

### 2.2 System Scope
- **Multi-Tenant Autonomous Agents:** Enterprise workloads spanning internal service agents, user-delegated tasks, and background scheduled agents.
- **Heterogeneous Model Infrastructure:** Sovereign local models (e.g. Sarvam in India), enterprise commercial LLMs (Claude, GPT-4o, Gemini), and specialized domain models.
- **Polyglot Tool Sandboxing:** Secure execution of arbitrary code, SQL queries, REST integrations, and CLI tools with platform-aware kernel shielding.
- **Durable Long-Running Workflows:** Multi-step agent sagas that persist across node crashes, network partitions, and 24-hour human approval pauses.

### 2.3 Explicit Non-Goals
1. **Generic End-User Chatbot UI:** AgentOps 4.0 is backend enterprise infrastructure; consumer UI applications consume its APIs.
2. **Universal Exactly-Once External Side Effects:** Physics and distributed systems make true exactly-once side effects impossible with non-transactional external APIs. The platform guarantees **at-least-once message delivery, deterministic deduplication, and guarded reconciliation of uncertain side effects**.
3. **Proprietary Model Training Framework:** The platform orchestrates inference, routing, and fine-grained prompting; it does not train base foundational weights.

---

## 3. Architecture Principles

1. **Zero-Trust Workload Identity:** Agents, tools, tenants, and human operators possess cryptographically verifiable identities. No action is authorized implicitly.
2. **Fail-Closed by Default:** Any missing tenant residency metadata, expired approval nonce, unverifiable tool signature, or ambiguous security policy results in an immediate, safe rejection.
3. **Orthogonal Lifecycle Isolation:** Execution status, tool runner state, external side effects, and cancellation progress must never be collapsed into single ambiguous status flags.
4. **Relational Truth, Ephemeral Transport:** PostgreSQL 16 is the sole authoritative source of truth. Redis, Celery, and message streams serve strictly as ephemeral transport and caching accelerators.
5. **Defense-in-Depth Observability:** Scrubbing sensitive data occurs at the serialization boundary, reinforced by semantic filtering and regex backstops.
6. **Platform-Aware Security Realism:** Subprocess execution is an execution boundary, not a sandbox. Security claims must reflect actual kernel, namespace, and cgroup enforcement.

---

## 4. System Context and Five-Plane Architecture

```mermaid
flowchart LR
    Consumer["API Consumers / Enterprise Apps"] -->|W3C Traceparent + JWT| GW["Enterprise Gateway (FastAPI)"]
    
    subgraph AgentOpsCore["AgentOps 4.0 Enterprise Infrastructure"]
        GW --> CP["Enterprise Control Plane"]
        GW --> OP["Agent Orchestration Plane"]
        OP --> EP["Agent Execution Plane"]
        EP --> RP["Reliability & Data Plane"]
        EP -.-> IP["Intelligence & Observability Plane"]
    end

    EP -->|REST / gRPC| ExternalLLM["External Model Providers (Sarvam, OpenAI, Anthropic)"]
    EP -->|Isolated Sandboxes| Tools["Tool Executables & External APIs"]
    RP -->|ACID Transactions| Postgres["Authoritative PostgreSQL 16 Cluster"]
    IP -->|OTLP Export| Telemetry["Enterprise SIEM / Datadog / OpenSearch"]
```

---

## 5. Component Specifications by Plane

### 5.1 Enterprise Control Plane
- **Responsibilities:** Agent registration, versioning, RBAC/ABAC policy management, human approval quorums, model/tool catalogs, and cryptographic workload identity issuance.
- **Explicit Non-Responsibilities:** Step-by-step turn execution, prompt formulation, or raw subprocess management.
- **Internal Components:**
  1. `AgentRegistryService`: Manages agent personas, configurations, tool whitelists, and maximum turn/budget limits.
  2. `IdentityEngine`: Generates and validates W3C context, SPIFFE/SPIRE IDs, and tenant-scoped JWT tokens.
  3. `PolicyEngine`: High-performance policy evaluation engine (Open Policy Agent / Rego) enforcing ABAC and data access restrictions.
  4. `ApprovalQuorumEngine`: Manages multi-party approval policies, cryptographic nonces, and hardware key signatures.
  5. `ProviderCatalogService`: Authoritative registry of model providers, regional deployments, and verified data residency attestations.
- **Data Ownership:** Owns `tenants`, `principals`, `agents`, `policies`, `provider_deployments`, and `approvals`.

### 5.2 Agent Orchestration Plane
- **Responsibilities:** Multi-agent choreography, workflow DAG scheduling, bounded ReAct reasoning loops, dynamic planning, and task dependency resolution.
- **Explicit Non-Responsibilities:** Direct model HTTP connections or tool execution.
- **Internal Components:**
  1. `WorkflowDAGEngine`: Evaluates dependency DAGs, initiates parallel sub-agent tasks, and manages compensating saga rollbacks.
  2. `ReActPlanningEngine`: Drives the thought-action-observation loop with strict turn ceilings ($\le 25$).
  3. `DistributedScheduler`: Assigns queued tasks to worker execution nodes using fair-share tenant scheduling.
  4. `SwarmCoordinator`: Enforces delegation hierarchies (Supervisor-Worker patterns) and prevents unbounded agent fan-out.
- **Data Ownership:** Owns `workflows`, `workflow_nodes`, and active scheduling queues.

### 5.3 Agent Execution Plane
- **Responsibilities:** Model provider routing, prompt assembly, tool sandboxing, wall-clock watchdog monitoring, context window compaction, and state checkpointing.
- **Explicit Non-Responsibilities:** Durable multi-worker task distribution or persistent billing storage.
- **Internal Components:**
  1. `MultiModelRouter`: Sovereign provider routing, token budgeting, latency optimization, and fail-closed residency checks.
  2. `SandboxRuntimeManager`: Dispatches tool invocations to process runners, gVisor micro-containers, or WebAssembly engines.
  3. `ProcessWatchdog`: Enforces hard timeouts (30s tool, 300s turn) and executes graceful SIGTERM $\to$ 5s $\to$ SIGKILL cascades.
  4. `ContextCompactor`: Pinned sliding-window truncation preserving System Goals while compressing intermediate history.
  5. `CheckpointEngine`: Creates immutable JSON snapshots of turn history for crash rehydration.
- **Data Ownership:** Owns in-flight `ExecutionContext` and runtime scratchpads.

### 5.4 Reliability and Data Plane
- **Responsibilities:** Relational task persistence, transactional outbox/inbox messaging, lease management, fencing tokens, idempotency deduplication, and external side-effect reconciliation.
- **Explicit Non-Responsibilities:** LLM inference or business logic evaluation.
- **Internal Components:**
  1. `TaskLedger`: ACID relational store for task entities, state transitions, and checkpoints in PostgreSQL 16.
  2. `TransactionalOutbox`: Guarantees atomic state transition and event emission without dual-write hazards.
  3. `LeaseEngine`: Issues monotonically increasing fencing tokens and handles worker heartbeat leases (`FOR UPDATE SKIP LOCKED`).
  4. `SideEffectReconciler`: Tracks external mutations and orchestrates administrative or API reconciliation for `UNKNOWN` states.
  5. `DurableIdempotencyLedger`: Deduplicates requests across distributed nodes using SHA-256 fingerprinting.
- **Data Ownership:** Authoritative owner of `tasks`, `task_checkpoints`, `tool_invocations`, `side_effects`, and `idempotency_records`.

### 5.5 Intelligence and Observability Plane
- **Responsibilities:** OpenTelemetry trace propagation, structured logging, semantic sensitive-data redaction, cost attribution, offline/online evaluation benchmarking, and cryptographic audit hashing.
- **Explicit Non-Responsibilities:** Modifying task execution flow or altering authorization decisions.
- **Internal Components:**
  1. `OTelTracer`: Injects and propagates W3C `traceparent` headers across all distributed tiers.
  2. `SemanticScrubber`: Masks credentials, tokens, and PII prior to serialization into log formatters.
  3. `EvaluationHarness`: Runs synthetic datasets, hallucination detectors, and prompt regression suites.
  4. `CostLedger`: Tracks prompt tokens, completion tokens, latency, and estimated USD expenditure per tenant/agent.
  5. `CryptographicAuditSink`: Writes append-only, SHA-256 chained audit events to immutable storage.
- **Data Ownership:** Owns `audit_events`, `evaluation_runs`, and telemetry stores.

---

## 6. Twelve Production-Domain Specifications

### 6.1 Domain 1: Agent Runtime
- **Turn Limits:** Every task enforces a strict ceiling (`max_turns: int = 25`). Exceeding this boundary transitions the task to `FAILED (TURN_LIMIT_EXCEEDED)`.
- **Wall-Clock Deadlines:** Tasks maintain a strict monotonic deadline (`deadline_at`). Timers propagate through `asyncio.timeout` and OS process watchdogs.
- **Cooperative Cancellation:** Checkpoints poll cancellation tokens prior to inference, before tool dispatch, and during long-running IO.
- **State Rehydration:** If an engine node crashes, survivor nodes rehydrate the task from the last valid `public.task_checkpoints` record without repeating historical side effects.

### 6.2 Domain 2: Orchestration and Workflows
- **DAG Topologies:** Workflows are modeled as directed acyclic graphs where nodes represent agent tasks or tool actions.
- **Supervisor-Worker Delegation:** High-level supervisor agents decompose user objectives into discrete sub-agent tasks.
- **Fan-Out Ceilings:** Parallel agent spawning is strictly throttled to prevent resource exhaustion (`max_parallel_agents: int = 5`).
- **Saga Compensation:** Non-transactional multi-step workflows define explicit compensating actions (e.g. `cancel_reservation()` if `charge_card()` fails).

### 6.3 Domain 3: Distributed Systems and Concurrency
- **Relational Leasing:** Worker nodes claim queued tasks using atomic PostgreSQL operations:
  ```sql
  SELECT id FROM public.tasks 
  WHERE state = 'QUEUED' 
  ORDER BY priority DESC, created_at ASC 
  FOR UPDATE SKIP LOCKED LIMIT 1;
  ```
- **Monotonic Fencing Tokens:** Every lease grant increments an integer `fencing_token`. Any write attempt accompanied by an obsolete fencing token is rejected with `StaleWorkerError(409 Conflict)`.
- **Transactional Outbox:** Events destined for message streams are written to `public.outbox_events` in the same database transaction as the state mutation, completely eliminating dual-write inconsistencies.

### 6.4 Domain 4: Agent Security
- **Workload Identity:** Every agent execution receives a short-lived, cryptographically signed SPIFFE JWT token identifying `(tenant_id, principal_id, agent_id, execution_id)`.
- **Dual-Authorization Invariant:**
  $$\text{Authorized}(T) \iff (T \in \text{Permitted}_{\text{agent}}) \land (T \in \text{Permitted}_{\text{principal}})$$
  An agent cannot execute a tool that the initiating user does not personally possess permission to invoke, completely eliminating confused-deputy vulnerabilities.
- **Prompt Injection Defense:** External user inputs and retrieved web documents are tagged with an untrusted data classification and isolated from system instructional delimiters.

### 6.5 Domain 5: Model Infrastructure
- **Authoritative Provider Registry:** Models are registered with physical processing region, storage region, and verified provenance.
- **Data Residency Enforcement:** Tenant policies strictly restrict model dispatch to permitted geographic jurisdictions.
- **Fail-Closed Fallback:** If a sovereign provider (e.g. Sarvam in India) experiences an outage, the router **never falls back to an out-of-region provider** unless explicitly permitted by tenant policy. If no compliant provider is alive, the turn cleanly aborts with `503 NO_COMPLIANT_MODEL_AVAILABLE`.

### 6.6 Domain 6: Tool Infrastructure
- **Strongly Typed Contracts:** Tool schemas are defined via Pydantic v2 with strict validation (`extra="forbid"`, regex sanitization).
- **Four Risk Tiers:**
  1. `READ_ONLY`: Automated dispatch with process isolation.
  2. `SAFE_WRITE`: Automated dispatch with diff logging.
  3. `SENSITIVE`: Mandatory human approval quorum.
  4. `CRITICAL`: Mandatory multi-party cryptographic signature.
- **Supply-Chain Verification:** Tool scripts are packaged with cryptographic SHA-256 hashes verified against the registered manifest prior to launch.

### 6.7 Domain 7: Tool Sandboxing and Isolation
- **Platform-Aware Isolation Profiles:**
  - *Profile 1 (Trusted/Local):* Process boundary (`asyncio.create_subprocess_exec`) with stripped environment variables and 30s timeout.
  - *Profile 2 (Restricted):* Process boundary with filesystem chroot/bind mount to scratch directory.
  - *Profile 3 (Untrusted Third-Party):* **gVisor (`runsc`)** user-space application kernel on Linux hosts.
- **Mandatory gVisor Controls:** `no-new-privileges`, `cap-drop=ALL`, read-only root filesystems, ephemeral tmpfs scratchpad (`noexec,nosuid`), network namespace egress blocking, and cgroups v2 limits (512 MB RAM, 1.0 CPU, 64 PIDs).
- **Windows Restriction:** Untrusted tools are **strictly prohibited** from running directly on bare Windows hosts without WSL2 micro-VM virtualization.

### 6.8 Domain 8: Memory and Context Architecture
- **Multi-Tier Memory Architecture:**
  1. *Turn Memory:* Immediate in-memory conversation history.
  2. *Scratchpad Memory:* Temporary local workspace files deleted upon task completion.
  3. *Tenant Semantic Memory:* Vector embeddings of past interactions stored with mandatory relational foreign keys to `tenant_id`.
- **Tenant Context Isolation:** Cross-tenant vector lookups are mathematically prevented by partitioning embedding namespaces by `tenant_id`.
- **Context Compaction:** Sliding-window compaction preserves System Prompts while recursively summarizing intermediate turns.

### 6.9 Domain 9: Reliability and Side-Effect Reconciliation
- **Orthogonal State Dimensions:** Decouples execution, process runner, external side effects, and cancellation.
- **Guarded Unknown Outcomes:** If an external mutation times out or drops its connection mid-wire, `SideEffectState` transitions to `UNKNOWN`.
- **Anti-Retry Invariant:** Any task in `SideEffectState.UNKNOWN` **strictly forbids automated retries**.
- **Reconciliation Engine:** Exposes dedicated APIs for operators to inject verified external receipts (`CONFIRMED_SUCCESS` or `CONFIRMED_FAILED`), cleanly closing ambiguous tasks.

### 6.10 Domain 10: Evaluation and Quality Engineering
- **Evaluation Harness:** Native testing pipeline scoring agent trajectories against ground-truth benchmarks.
- **Continuous Evaluation Dimensions:**
  1. *Task Completion Rate:* Goal achievement verification.
  2. *Safety and Alignment:* Refusal of malicious prompt injection.
  3. *Tool Efficiency:* Unnecessary tool calls and trajectory bloat.
  4. *Cost Optimization:* Token efficiency and model tier right-sizing.
- **Release Gating:** Upgrades to system prompts, agent definitions, or model providers must pass regression benchmarks before deployment.

### 6.11 Domain 11: Observability and Telemetry
- **OpenTelemetry W3C Tracing:** End-to-end distributed tracing propagating `traceparent` through Gateway, Scheduler, Engine, Model Router, and Sandbox Runner.
- **Three-Layer Sensitive Data Scrubbing:**
  1. *Schema Allowlisting:* Raw request bodies, credentials, and prompts excluded from loggers by default.
  2. *Semantic Masking:* Automated masking of sensitive JSON keys (`password`, `ssn`, `account_id`).
  3. *Regex Defense-in-Depth:* High-entropy token and PEM certificate scrubbers.
- **Cost Attribution:** Granular tracking of prompt tokens, completion tokens, execution duration, and USD cost tagged by `tenant_id`, `agent_id`, and `principal_id`.

### 6.12 Domain 12: Governance and Auditability
- **RFC 8785 JSON Canonicalization (JCS):** Approval digests are computed using deterministic key sorting, whitespace elimination, and IEEE 754 number formatting.
- **8-Coordinate Tuple Binding:** Binds approval digests to `(tenant_id, principal_id, agent_id, execution_id, tool_name, tool_version, rfc8785(arguments), schema_version, nonce, expires_at)`.
- **Atomic Nonce Lifecycle:** Nonces transition atomically from `ISSUED` $\to$ `CONSUMED`. Replay attempts immediately return `409 Conflict`.
- **Cryptographic Audit Trail:** Audit logs are written as append-only chained records where each record contains the SHA-256 hash of the preceding record.

---

## 7. Runtime and Workflow Contracts

### 7.1 Orthogonal Lifecycles Matrix
The platform models execution progress across four distinct, non-overlapping state trackers:

```mermaid
classDiagram
    class ExecutionState {
        <<enumeration>>
        SUBMITTED
        QUEUED
        VALIDATING
        PLANNING
        EXECUTING
        AWAITING_APPROVAL
        RESUMING
        CANCELLING
        COMPLETED
        FAILED
        CANCELLED
        CANCELLED_WITH_UNCERTAIN_EFFECTS
    }
    class ToolInvocationState {
        <<enumeration>>
        NOT_INVOKED
        PREPARING
        DISPATCHED_TO_RUNNER
        RUNNING
        TIMED_OUT
        CRASHED
        SUCCEEDED
        TERMINATED_BY_WATCHDOG
    }
    class SideEffectState {
        <<enumeration>>
        NOT_STARTED
        IN_PROGRESS
        CONFIRMED_SUCCESS
        CONFIRMED_FAILED
        UNKNOWN
    }
    class CancellationState {
        <<enumeration>>
        NONE
        REQUESTED
        PROPAGATED
        TERMINATING_PROCESS
        PROCESS_TERMINATED
        CLEANLY_ABORTED
        RECONCILIATION_REQUIRED
    }
```

### 7.2 Terminal State Invariants
1. `ExecutionState.CANCELLED`: Valid if and only if the process is dead AND `SideEffectState` is `NOT_STARTED` or `CONFIRMED_FAILED`.
2. `ExecutionState.CANCELLED_WITH_UNCERTAIN_EFFECTS`: Enforced whenever the process was terminated while `SideEffectState == UNKNOWN`.
3. Process termination **must never be interpreted as proof that an external mutation did not occur**.

---

## 8. Multi-Agent Orchestration Model

```mermaid
flowchart TD
    UserReq["User Objective"] --> Supervisor["Supervisor Agent (Planning & Governance)"]
    
    subgraph DAGExecution["Workflow DAG Execution Engine"]
        Supervisor -->|Decompose & Delegate| Task1["Sub-Agent A: Data Gathering"]
        Supervisor -->|Decompose & Delegate| Task2["Sub-Agent B: Financial Reconciliation"]
        
        Task1 --> JoinNode{"Dependency Barrier (Join)"}
        Task2 --> JoinNode
        
        JoinNode --> Task3["Sub-Agent C: Synthesis & Report"]
    end

    Task3 --> QuorumNode{"Sensitive Action Detected?"}
    QuorumNode -->|Yes| Approver["Human Approval Quorum"]
    Approver -->|Signed Token| ExecutionNode["Execute External Mutation"]
    QuorumNode -->|No| ExecutionNode
```

- **Supervisor-Worker Topologies:** Supervisor agents break complex tasks into sub-tasks with bounded scopes.
- **Strict Delegation Depth:** Delegation hierarchies are capped at depth 2 (`max_delegation_depth: int = 2`) to prevent recursive agent loops.
- **Sub-Agent Capability Attenuation:** Sub-agents can never inherit permissions broader than the parent supervisor.

---

## 9. Native Relational Data Model (PostgreSQL 16)

```mermaid
erDiagram
    TENANTS ||--o{ PRINCIPALS : owns
    TENANTS ||--o{ AGENTS : configures
    TENANTS ||--o{ TASKS : owns
    TENANTS ||--o{ POLICIES : defines
    TENANTS ||--o{ APPROVALS : governs

    AGENTS ||--o{ TASKS : executes
    TASKS ||--o{ TASK_ATTEMPTS : tracks
    TASKS ||--o{ TASK_CHECKPOINTS : records
    TASKS ||--o{ TOOL_INVOCATIONS : dispatches
    TOOL_INVOCATIONS ||--o{ SIDE_EFFECT_RECORDS : mutates
    TASKS ||--o{ IDEMPOTENCY_RECORDS : deduplicates
    TASKS ||--o{ APPROVALS : suspends
```

### 9.1 Core Entity Schema Specifications

#### 1. `public.tenants`
- `id` (VARCHAR(64) PRIMARY KEY): Unique tenant slug.
- `name` (VARCHAR(255) NOT NULL): Display name.
- `data_residency_region` (VARCHAR(32) NOT NULL): Permitted ISO geographic region (e.g. `IN`, `US`, `EU`).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).

#### 2. `public.principals`
- `id` (VARCHAR(128) PRIMARY KEY): Subject identifier.
- `tenant_id` (VARCHAR(64) NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE).
- `principal_type` (VARCHAR(32) NOT NULL): `HUMAN_USER`, `SERVICE_ACCOUNT`, `WORKLOAD`.
- `roles` (TEXT[] NOT NULL DEFAULT '{}'): Assigned RBAC roles.
- `is_active` (BOOLEAN NOT NULL DEFAULT true).

#### 3. `public.agents`
- `id` (VARCHAR(64) PRIMARY KEY): Agent identifier.
- `tenant_id` (VARCHAR(64) NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE).
- `version` (INTEGER NOT NULL DEFAULT 1).
- `name` (VARCHAR(255) NOT NULL).
- `system_prompt` (TEXT NOT NULL).
- `allowed_tool_ids` (TEXT[] NOT NULL DEFAULT '{}').
- `max_turns` (INTEGER NOT NULL DEFAULT 25).
- `max_budget_usd` (NUMERIC(10, 4) NOT NULL DEFAULT 5.0000).
- `is_active` (BOOLEAN NOT NULL DEFAULT true).
- CONSTRAINT `uq_agent_version` UNIQUE (tenant_id, id, version).

#### 4. `public.tasks`
- `id` (UUID PRIMARY KEY DEFAULT gen_random_uuid()).
- `tenant_id` (VARCHAR(64) NOT NULL REFERENCES public.tenants(id)).
- `principal_id` (VARCHAR(128) NOT NULL REFERENCES public.principals(id)).
- `agent_id` (VARCHAR(64) NOT NULL).
- `workflow_id` (UUID).
- `execution_state` (VARCHAR(32) NOT NULL DEFAULT 'SUBMITTED').
- `tool_state` (VARCHAR(32) NOT NULL DEFAULT 'NOT_INVOKED').
- `side_effect_state` (VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED').
- `cancellation_state` (VARCHAR(32) NOT NULL DEFAULT 'NONE').
- `current_turn` (INTEGER NOT NULL DEFAULT 0).
- `max_turns` (INTEGER NOT NULL DEFAULT 25).
- `fencing_token` (BIGINT NOT NULL DEFAULT 1).
- `worker_id` (VARCHAR(128)).
- `lease_expires_at` (TIMESTAMPTZ).
- `input_parameters` (JSONB NOT NULL).
- `final_output` (TEXT).
- `error_detail` (JSONB).
- `reconciliation_required` (BOOLEAN NOT NULL DEFAULT false).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).
- `updated_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).
- `deadline_at` (TIMESTAMPTZ NOT NULL).
- CONSTRAINT `chk_task_execution_state` CHECK (execution_state IN (
    'SUBMITTED', 'QUEUED', 'VALIDATING', 'PLANNING', 'EXECUTING', 
    'AWAITING_APPROVAL', 'RESUMING', 'CANCELLING', 'COMPLETED', 
    'FAILED', 'CANCELLED', 'CANCELLED_WITH_UNCERTAIN_EFFECTS'
  )).

#### 5. `public.task_checkpoints`
- `id` (UUID PRIMARY KEY DEFAULT gen_random_uuid()).
- `task_id` (UUID NOT NULL REFERENCES public.tasks(id) ON DELETE CASCADE).
- `tenant_id` (VARCHAR(64) NOT NULL REFERENCES public.tenants(id)).
- `turn_number` (INTEGER NOT NULL).
- `conversation_history` (JSONB NOT NULL).
- `context_tokens_consumed` (INTEGER NOT NULL DEFAULT 0).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).
- CONSTRAINT `uq_task_checkpoint_turn` UNIQUE (task_id, turn_number).

#### 6. `public.tool_invocations`
- `id` (UUID PRIMARY KEY DEFAULT gen_random_uuid()).
- `task_id` (UUID NOT NULL REFERENCES public.tasks(id) ON DELETE CASCADE).
- `tenant_id` (VARCHAR(64) NOT NULL REFERENCES public.tenants(id)).
- `turn_number` (INTEGER NOT NULL).
- `tool_name` (VARCHAR(128) NOT NULL).
- `tool_version` (VARCHAR(32) NOT NULL).
- `arguments_payload` (JSONB NOT NULL).
- `arguments_digest` (VARCHAR(64) NOT NULL).
- `invocation_status` (VARCHAR(32) NOT NULL DEFAULT 'PREPARING').
- `stdout_capture` (TEXT).
- `stderr_capture` (TEXT).
- `duration_ms` (INTEGER).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).

#### 7. `public.side_effect_records`
- `id` (UUID PRIMARY KEY DEFAULT gen_random_uuid()).
- `tool_invocation_id` (UUID NOT NULL REFERENCES public.tool_invocations(id) ON DELETE CASCADE).
- `tenant_id` (VARCHAR(64) NOT NULL REFERENCES public.tenants(id)).
- `target_system` (VARCHAR(128) NOT NULL).
- `mutation_identifier` (VARCHAR(255)).
- `side_effect_status` (VARCHAR(32) NOT NULL DEFAULT 'IN_PROGRESS').
- `reconciliation_token` (VARCHAR(64)).
- `reconciled_by` (VARCHAR(128)).
- `reconciled_at` (TIMESTAMPTZ).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).

#### 8. `public.idempotency_records`
- `id` (UUID PRIMARY KEY DEFAULT gen_random_uuid()).
- `tenant_id` (VARCHAR(64) NOT NULL REFERENCES public.tenants(id)).
- `principal_id` (VARCHAR(128) NOT NULL REFERENCES public.principals(id)).
- `idempotency_key` (VARCHAR(128) NOT NULL).
- `request_hash` (VARCHAR(64) NOT NULL).
- `task_id` (UUID REFERENCES public.tasks(id)),
- `response_snapshot` (JSONB).
- `status` (VARCHAR(32) NOT NULL DEFAULT 'IN_FLIGHT').
- `expires_at` (TIMESTAMPTZ NOT NULL).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).
- CONSTRAINT `uq_tenant_idempotency_key` UNIQUE (tenant_id, idempotency_key).

#### 9. `public.interactive_approvals`
- `id` (UUID PRIMARY KEY DEFAULT gen_random_uuid()).
- `task_id` (UUID NOT NULL REFERENCES public.tasks(id) ON DELETE CASCADE).
- `tenant_id` (VARCHAR(64) NOT NULL REFERENCES public.tenants(id)).
- `tool_name` (VARCHAR(128) NOT NULL).
- `arguments_payload` (JSONB NOT NULL).
- `payload_digest` (VARCHAR(64) NOT NULL).
- `nonce` (VARCHAR(64) NOT NULL UNIQUE).
- `status` (VARCHAR(32) NOT NULL DEFAULT 'ISSUED').
- `decided_by` (VARCHAR(128)).
- `decision` (VARCHAR(32)).
- `decision_token` (TEXT).
- `expires_at` (TIMESTAMPTZ NOT NULL).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).
- `consumed_at` (TIMESTAMPTZ).
- CONSTRAINT `chk_approval_status` CHECK (status IN ('ISSUED', 'CONSUMED', 'EXPIRED', 'REVOKED')).

#### 10. `public.transactional_outbox`
- `id` (BIGSERIAL PRIMARY KEY).
- `tenant_id` (VARCHAR(64) NOT NULL).
- `event_type` (VARCHAR(128) NOT NULL).
- `aggregate_type` (VARCHAR(64) NOT NULL).
- `aggregate_id` (VARCHAR(64) NOT NULL).
- `payload` (JSONB NOT NULL).
- `dispatched` (BOOLEAN NOT NULL DEFAULT false).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).

#### 11. `public.audit_events`
- `id` (BIGSERIAL PRIMARY KEY).
- `tenant_id` (VARCHAR(64) NOT NULL).
- `event_type` (VARCHAR(128) NOT NULL).
- `principal_id` (VARCHAR(128) NOT NULL).
- `agent_id` (VARCHAR(64)).
- `task_id` (UUID).
- `trace_id` (VARCHAR(64) NOT NULL).
- `event_payload` (JSONB NOT NULL).
- `previous_event_hash` (VARCHAR(64) NOT NULL).
- `current_event_hash` (VARCHAR(64) NOT NULL).
- `created_at` (TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()).

---

## 10. Distributed Execution and Consistency Model

### 10.1 Task Claiming and Lease Renewal
Worker nodes acquire execution rights via an atomic `SELECT FOR UPDATE SKIP LOCKED` transaction. Upon acquisition:
1. `worker_id` is stamped to the worker's unique hostname/PID.
2. `fencing_token` is incremented monotonically:
   $$\text{fencing\_token}_{\text{new}} = \text{fencing\_token}_{\text{old}} + 1$$
3. `lease_expires_at` is set to `now() + interval '30 seconds'`.
4. Workers maintain a background heartbeat coroutine renewing the lease every 10 seconds.
5. If a worker dies, the heartbeat lapses. Survivor nodes claim the expired lease (`WHERE lease_expires_at < now()`), rehydrate from the latest checkpoint, and increment the fencing token.

### 10.2 Stale-Worker Fencing Invariant
Any update emitted by a worker (checkpoint, state transition, tool result) must evaluate:
```sql
UPDATE public.tasks 
SET execution_state = :new_state, updated_at = clock_timestamp()
WHERE id = :task_id AND fencing_token = :worker_token;
```
If the row count is 0, the worker has been fenced off. The worker immediately self-terminates its local turn loop to prevent split-brain state mutations.

---

## 11. Security Architecture and Threat Model (STRIDE)

| STRIDE Threat | Attack Vector | AgentOps 4.0 Architectural Defense |
| :--- | :--- | :--- |
| **Spoofing** | Forged JWT or spoofed caller headers. | Asymmetric cryptographic JWT validation (RSA/ECDSA) via `IdentityEngine`. Session claims extracted strictly from cryptographically verified payload. |
| **Tampering** | Mutation of arguments during approval hold. | RFC 8785 canonical JSON digest verified at resumption. Any altered byte causes immediate security abort. |
| **Repudiation** | Operator denies authorizing sensitive tool. | Signed decision tokens with approver identity, timestamp, and digest stored in append-only cryptographic audit chain. |
| **Information Disclosure** | Cross-tenant data leakage or cloud metadata theft. | Mandatory PostgreSQL RLS with `set_config('app.current_tenant_id', :id, true)`; container network namespace blocking `169.254.169.254`. |
| **Denial of Service** | Infinite ReAct loop or fork-bomb. | Hard ceilings: max turns $\le 25$; monotonic deadlines; cgroups v2 memory and PID caps. |
| **Elevation of Privilege** | Confused-deputy attack exploiting high-privilege tool. | Dual-authorization invariant: $T \in \text{Permitted}_{\text{agent}} \land T \in \text{Permitted}_{\text{principal}}$. |

---

## 12. Sandbox Architecture and Platform Isolation Profiles

```mermaid
flowchart TD
    ToolDispatch["Tool Dispatch Request"] --> ProfileRouter{"Evaluate Tool Profile"}

    ProfileRouter -->|Profile 1: Internal Trusted| ProcessRunner["Host OS Process Boundary<br/>(Clean Environment, Zero Host Secrets)"]
    ProfileRouter -->|Profile 2: Restricted Local| ChrootRunner["Chroot / Mount Boundary<br/>(Restricted Scratchpad Directory)"]
    ProfileRouter -->|Profile 3: Untrusted Third-Party| HostCheck{"Host OS Check"}
    
    HostCheck -->|Linux OS| gVisorRunner["gVisor (runsc) Sandbox<br/>(User-Space Kernel, No Host Syscall Exposure)"]
    HostCheck -->|Windows Host| WindowsCheck{"Is WSL2 / MicroVM Active?"}
    
    WindowsCheck -->|No| RejectExecution["FAIL CLOSED: Execution Rejected!<br/>Untrusted code blocked on bare Windows"]
    WindowsCheck -->|Yes| WSL2Runner["WSL2 / Hyper-V MicroVM Sandbox"]
```

### 12.1 Rigorous Technology Demarcation
- **Bare Process (`asyncio`):** **Process boundary only.** Crash containment for Python runtime. Zero security isolation.
- **Standard Docker (`runc`):** **Shared Linux kernel.** Kernel privilege escalation compromises the host. Not approved for multi-tenant untrusted tools.
- **Bubblewrap (`bwrap`):** **Namespace isolation.** User namespaces and seccomp filtering. Lacks native cgroup limits without systemd.
- **gVisor (`runsc`):** **Application kernel virtualization.** Sentry intercepts all system calls in user space. Approved for multi-tenant untrusted tools.
- **MicroVMs (Firecracker):** **Hardware-assisted KVM virtualization.** Full kernel isolation. Designated as the frontier production target for arbitrary untrusted code.

---

## 13. Model Provider Registry and Data Residency Governance

### 13.1 Authoritative Provider Registry
Providers must be registered with cryptographic or contractual provenance attestations:

```python
class ProvenanceType(str, Enum):
    CRYPTOGRAPHIC_ATTESTATION = "CRYPTOGRAPHIC_ATTESTATION"
    CONTRACTUAL_SLA = "CONTRACTUAL_SLA"
    INDEPENDENT_AUDIT_REPORT = "INDEPENDENT_AUDIT_REPORT"
    UNVERIFIED_VENDOR_CLAIM = "UNVERIFIED_VENDOR_CLAIM"

class ProviderDeploymentRecord(BaseModel):
    provider_id: str
    model_id: str
    deployment_id: str
    deployment_region: str  # e.g., 'IN-CENTRAL-1', 'US-EAST-1'
    data_processing_regions: Set[str]
    data_storage_regions: Set[str]
    provenance: ProvenanceType
    valid_from: datetime
    valid_until: datetime
    is_revoked: bool = False
```

### 13.2 Fail-Closed Routing Rule
If a provider deployment's metadata is missing, expired, revoked, or labeled `UNVERIFIED_VENDOR_CLAIM`, it is **strictly ineligible for `RESTRICTED_SOVEREIGN` or `CONFIDENTIAL` tenant data**. The router returns `503 NO_COMPLIANT_MODEL_AVAILABLE` rather than violating data residency constraints.

---

## 14. Memory and Context Architecture

- **Ephemeral Scratchpad:** Temporary filesystem workspace assigned per task (`/tmp/agentops/{task_id}`). Securely wiped upon task termination.
- **Context Compactor:** Maintains System Prompt (Turn 0) and current user objective, applying a sliding window over intermediate turns.
- **Tenant Vector Memory:** Vector embeddings stored with mandatory `tenant_id` partitioning. Queries without explicit tenant filters are rejected at the data access layer.

---

## 15. Reliability, Recovery, and Side-Effect Reconciliation

### 15.1 The Six Failure Scenarios
1. **Response Lost After Remote Mutation:** `SideEffectState` set to `UNKNOWN`. Task transitions to `CANCELLED_WITH_UNCERTAIN_EFFECTS` or `FAILED`. Automated retries are **strictly blocked**.
2. **Worker Crashes Mid-Egress:** Task detected by lease expiry. Resumed task flags previous turn as unverified.
3. **Cancellation During Network Socket IO:** Runner process killed via SIGKILL. State set to `CANCELLED_WITH_UNCERTAIN_EFFECTS`.
4. **Delayed Remote Success After Local Cancellation:** Reconciler catches delayed webhook and updates `public.side_effect_records` to `CONFIRMED_SUCCESS` with audit logging.
5. **Remote Provider Confirms 400 Bad Request:** `SideEffectState` set to `CONFIRMED_FAILED`. Execution transitions to clean `CANCELLED`. Retries permitted.
6. **Provider Supports Idempotency Reconciliation:** Reconciler queries remote provider with `reconciliation_token` to retrieve authoritative status.

---

## 16. Observability, Evaluation, and Operational Readiness

### 16.1 OpenTelemetry W3C Context Propagation
```mermaid
sequenceDiagram
    autonumber
    participant Client
    participant GW as FastAPI Gateway
    participant Sched as Task Scheduler
    participant Worker as Execution Worker
    participant Router as Model Router
    participant Sandbox as Sandbox Runner

    Client->>GW: HTTP Request (traceparent: 00-4bf92f35...-01)
    GW->>Sched: Enqueue Task (Propagate traceparent in outbox)
    Sched->>Worker: Dispatch Task (Extract traceparent)
    Worker->>Router: Turn Inference (Span: model_inference)
    Worker->>Sandbox: Tool Execution (Span: tool_runner_exec)
    Worker-->>GW: Complete Trace Tree Emitted to OTLP Collector
```

### 16.2 Three-Layer Sensitive Data Scrubbing
1. **Schema Allowlisting:** Raw prompt bodies, authorization headers, and database connection strings are excluded from log formatters by default.
2. **Semantic Masking:** Known sensitive JSON keys (`password`, `token`, `ssn`, `account_id`) are masked during serialization.
3. **Regex Defense-in-Depth:** Scans rendered diagnostic strings for residual high-entropy tokens and PEM certificate blocks.

---

## 17. Deployment and Scaling Topology

```mermaid
flowchart TD
    subgraph IngressTier["Ingress Tier (HA)"]
        ALB["Application Load Balancer"]
        API1["FastAPI Gateway Pod 1"]
        API2["FastAPI Gateway Pod 2"]
        ALB --> API1
        ALB --> API2
    end

    subgraph OrchestrationTier["Orchestration & Worker Tier"]
        Sched["Distributed Scheduler Pod"]
        Worker1["Agent Execution Worker 1"]
        Worker2["Agent Execution Worker 2"]
        Worker3["Agent Execution Worker 3"]
        API1 --> Sched
        API2 --> Sched
        Sched --> Worker1
        Sched --> Worker2
        Sched --> Worker3
    end

    subgraph DataTier["Data & Reliability Tier (Clustered)"]
        PGPrimary["PostgreSQL 16 Primary"]
        PGReplica["PostgreSQL 16 Read Replica"]
        PGPrimary --> PGReplica
        Worker1 --> PGPrimary
        Worker2 --> PGPrimary
        Worker3 --> PGPrimary
    end
```

---

## 18. Service-Level Objectives (SLOs) and Operational Readiness

| Metric | Target SLO | Measurement Boundary | Recovery Strategy |
| :--- | :--- | :--- | :--- |
| **Gateway Availability** | 99.95% | HTTP 5xx rate over 30 days | Multi-AZ deployment, automated health restarts. |
| **Task Claiming Latency** | $< 250$ ms | From `QUEUED` to `VALIDATING` | Horizontal worker auto-scaling based on queue depth. |
| **Tool Sandbox Startup** | $< 100$ ms | Subprocess / gVisor container spin-up | Pre-warmed sandbox pools. |
| **Lease Recovery Time** | $< 45$ s | Time to detect dead worker and reassign | 30s lease timeout + 15s heartbeat reaper sweep. |
| **Audit Ledger Durability**| 99.999999% (8 9s)| PostgreSQL WAL replication + S3 cold store | Multi-AZ synchronous replication + point-in-time recovery. |

---

## 19. Architecture Decision Records (ADRs)

### ADR-01: Workflow Orchestration Engine
- **Options:** Temporal.io vs. Native PostgreSQL/Event DAG Choreographer.
- **Decision:** **RECOMMENDED — VALIDATION REQUIRED:** Native PostgreSQL 16 Task Ledger with Transactional Outbox for Phase 4, with clean protocol interfaces allowing Temporal.io integration for enterprise deployments requiring millions of concurrent workflows.
- **Rationale:** Native PostgreSQL architecture eliminates external infrastructure dependencies for core AgentOps deployments while guaranteeing ACID transactional outbox consistency.

### ADR-02: Authoritative Task State Storage
- **Options:** Redis Streams vs. RabbitMQ vs. PostgreSQL Relational Ledger.
- **Decision:** **DECIDED:** PostgreSQL 16 is the **sole authoritative source of task state**. Redis and message queues are strictly ephemeral dispatch accelerators.
- **Rationale:** Financial and compliance governance requires ACID transaction isolation, relational foreign keys to tenant policies, and durable audit trails that message brokers cannot natively guarantee.

### ADR-03: Policy and Authorization Engine
- **Options:** Open Policy Agent (OPA/Rego) vs. AWS Cedar vs. Custom Python Rules.
- **Decision:** **RECOMMENDED — VALIDATION REQUIRED:** Open Policy Agent (OPA) embedded via WebAssembly / native library.
- **Rationale:** Decouples policy authoring from application code, enables declarative ABAC governance, and provides millisecond evaluation latency.

### ADR-04: Tool Sandboxing for Untrusted Code
- **Options:** Standard Docker vs. Bubblewrap vs. gVisor (`runsc`) vs. Firecracker MicroVMs.
- **Decision:** **DECIDED:** Multi-Tier Sandbox Model. Profile 1/2 uses Host Process Boundaries; Profile 3 uses **gVisor (`runsc`)** on Linux; bare Windows hosts **FAIL CLOSED** for untrusted code. Firecracker MicroVMs designated as Phase 5 frontier target.
- **Rationale:** Standard Docker shares the host kernel and is unsafe for untrusted code; gVisor eliminates host kernel attack surface.

### ADR-05: Nonce and Idempotency Durability
- **Options:** In-Memory Cache vs. Redis AOF vs. PostgreSQL Relational Constraints.
- **Decision:** **DECIDED:** PostgreSQL Relational Constraints (`public.idempotency_records` and `public.interactive_approvals`).
- **Rationale:** In-memory nonces are lossy across restarts; true global replay prevention requires relational uniqueness constraints.

---

## 20. Phased Implementation Roadmap

```mermaid
gantt
    title AgentOps 4.0 Implementation Roadmap
    dateFormat  YYYY-MM-DD
    section Phase 4.1
    Master Architecture Specification :done, p41, 2026-11-24, 1d
    section Phase 4.2
    Native Relational Data Contracts :active, p42, 2026-11-25, 3d
    section Phase 4.3
    Enterprise Control & Orchestration Planes : p43, after p42, 4d
    section Phase 4.4
    Execution Engine & Multi-Tier Sandboxes : p44, after p43, 4d
    section Phase 4.5
    Reliability, Outbox & Reconciliation : p45, after p44, 4d
    section Phase 4.6
    Observability, Evals & Production Hardening : p46, after p45, 5d
```

- **Phase 4.1 (Current):** Master Architecture Specification Authoring and Independent Review.
- **Phase 4.2:** Native Relational Data Contracts & Clean-Slate PostgreSQL 16 Migration Design.
- **Phase 4.3:** Enterprise Control Plane (Identity, ABAC Policy Engine) and Orchestration Plane (DAG engine).
- **Phase 4.4:** Execution Engine, Sovereign Multi-Model Router, and gVisor Sandbox Runner.
- **Phase 4.5:** Transactional Outbox, Distributed Leasing (`SKIP LOCKED`), and Side-Effect Reconciler.
- **Phase 4.6:** OpenTelemetry Tracing, Evaluation Benchmark Harness, and Production Security Certification.

---

## 21. Risks, Unresolved Decisions, and Assumptions

1. **gVisor Performance Overhead on High-Volume Tool Calls:** gVisor introduces a ~2-5x system call latency overhead. *Mitigation:* Trusted internal tools use Profile 1 (process boundary); only untrusted third-party tools route to gVisor.
2. **Provider Model Provenance Verification:** Cloud providers rarely provide cryptographic attestations of physical server racks. *Mitigation:* Accept contractual SLAs and SOC 2 Type II audit reports as valid provenance tiers, while maintaining `UNVERIFIED_VENDOR_CLAIM` as fail-closed for sovereign data.
3. **Temporal Integration vs. Native DAG Complexity:** Building a native DAG engine requires careful deadlock and cycle detection. *Mitigation:* Implement a clean `IWorkflowEngine` protocol allowing drop-in Temporal substitution.

---

## 22. Traceability and Acceptance Criteria Matrix

| Domain # | Production Domain | Primary Component | Governing Contract | Relational Entity | Security Control | Verification Method |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | Agent Runtime | `AgentRuntimeEngine` | `IAgentRuntimeEngine` | `public.tasks` | Monotonic deadlines | Bounded loop unit tests |
| **2** | Orchestration | `WorkflowDAGEngine` | `IWorkflowEngine` | `public.workflows` | Saga compensation | DAG dependency tests |
| **3** | Distributed Systems | `LeaseEngine` | `ILeaseManager` | `public.tasks` | Fencing tokens | Split-brain fault injection |
| **4** | Agent Security | `IdentityEngine` | `ISecurityContext` | `public.principals` | Dual-authorization | Confused-deputy tests |
| **5** | Model Infrastructure | `MultiModelRouter` | `IModelRouter` | `public.provider_deployments` | Fail-closed routing | Cross-border fallback tests |
| **6** | Tool Infrastructure | `ToolRegistry` | `IToolContract` | `public.tool_registrations` | Schema validation | Malformed argument tests |
| **7** | Tool Sandboxing | `SandboxRuntimeManager` | `ISandboxRunner` | N/A (OS Kernel) | gVisor syscall filter | Metadata endpoint block tests |
| **8** | Memory & Context | `ContextManager` | `IMemoryStore` | `public.memory_records` | Tenant RLS filtering | Cross-tenant vector search tests |
| **9** | Reliability | `SideEffectReconciler` | `IReconciler` | `public.side_effect_records` | Anti-retry on UNKNOWN | Socket timeout injection tests |
| **10**| Evaluation | `EvaluationHarness` | `IEvalRunner` | `public.evaluation_runs` | Release gates | Synthetic benchmark runs |
| **11**| Observability | `OTelTracer` | `ITracer` | `public.audit_events` | Schema allowlisting | Log leakage audit tests |
| **12**| Governance | `ApprovalQuorumEngine` | `IApprovalEngine` | `public.interactive_approvals` | RFC 8785 Nonce CAS | Replay attack tests |

---

## Final Governance Status

```
================================================================================
FINAL STATUS: MASTER ARCHITECTURE DESIGN DOCUMENTED — INDEPENDENT REVIEW REQUIRED
================================================================================
PHASE 4.2 DATA CONTRACTS & IMPLEMENTATION REMAIN STRICTLY UNAUTHORIZED / BLOCKED
================================================================================
```
This document completes the Master Architecture Specification for AgentOps 4.0. No implementation, database migration, or infrastructure deployment is authorized without a formal independent review and an explicit operator directive.

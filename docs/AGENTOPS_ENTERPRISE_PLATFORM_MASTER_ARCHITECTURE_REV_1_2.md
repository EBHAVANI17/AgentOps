# AgentOps 4.0 — Enterprise AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure
## Authoritative Master Architecture Specification — Revision 1.2

> [!IMPORTANT]
> ### FORMAL GOVERNANCE STATUS: PROPOSED FUTURE ENTERPRISE ARCHITECTURE (REVISION 1.2)
> - **Product Positioning:** Advanced Frontier-Grade AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure.
> - **Architecture State:** **PROPOSED FUTURE INFRASTRUCTURE TARGET (REVISION 1.2)**. This document specifies the future enterprise target. It does **not** modify, supersede, or silently replace frozen historical baselines.
> - **Immutable Historical Baselines:** Architecture `V3.4.10` (**FROZEN**), SQL Contract `Revision 1.10` (**FROZEN**), and Alembic Head `881bcb83d7fa` (**FROZEN**).
> - **Execution Authorizations:** PostgreSQL 16 (Port 54329) `STRICTLY UNAUTHORIZED / STANDING HOLD`. Phase 4.2 Data Contracts & Implementation `STRICTLY NOT AUTHORIZED / GATED`.
> - **Operational Boundary:** `100% OFFLINE DOCUMENTATION-ONLY SPECIFICATION AND HARDENING`. Zero application code modified, zero tests executed, zero database migrations created, zero live processes started, zero credentials accessed, and **zero Git commands** executed.

---

### Architectural Lineage & Phase Reconciliation Map

To preserve absolute governance transparency, this platform architecture maintains an explicit separation between historical baselines, completed analytical phases, and future implementation gates:

```mermaid
flowchart TD
    P25["Phase 2.5: Test Harness & DB Core (V3.4.10 / Rev 1.10)<br/>[STATUS: FROZEN HISTORICAL BASELINE | Alembic: 881bcb83d7fa]"] --> P30
    
    P30["Phase 3.0: Transport Schemas & RFC 7807 Handlers<br/>[STATUS: COMPLETE & ACCEPTED | 23 Unit Tests Passing]"] --> P31
    
    P31["Phase 3.1: Ephemeral Runtime Architecture & Reviews<br/>[STATUS: COMPLETE & ACCEPTED | Rev 1.2 Documented]"] --> P40
    
    P40["Phase 4.0: Strategic Pivot to Enterprise Frontier Platform<br/>[STATUS: AUTHORIZED ARCHITECTURAL PIVOT]"] --> P41_10
    
    P41_10["Phase 4.1 Rev 1.0: Clean-Slate Master Architecture<br/>[STATUS: CONDITIONALLY ACCEPTED — 10 Findings Registered]"] --> P41_11
    
    P41_11["Phase 4.1 Rev 1.1: Spec Remediation & 19-Entity Catalogue<br/>[STATUS: CONDITIONALLY ACCEPTED — 5 Findings Partially Closed, 5 REV11 Findings]"] --> P41_12
    
    P41_12["Phase 4.1 Rev 1.2 (CURRENT): Canonical 24-Table Architecture & Capability-Based Fencing<br/>[STATUS: DOCUMENTATION-ONLY REMEDIATION & HARDENING]"] --> P41_REV3
    
    P41_REV3["Phase 4.1 Rev 1.2 Independent Adversarial Review<br/>[STATUS: PENDING THIRD INDEPENDENT AUDIT]"] -.-> P42
    
    P42["Phase 4.2: Native Relational Data Contracts (Alembic DDL for 24 Tables)<br/>[STATUS: STRICTLY UNAUTHORIZED / GATED]"] -.-> P43
    
    P43["Phase 4.3: Control & Orchestration Plane Implementation<br/>[STATUS: STRICTLY UNAUTHORIZED / GATED]"] -.-> P44
    
    P44["Phase 4.4: Execution Engine & Multi-Tier Sandboxes<br/>[STATUS: STRICTLY UNAUTHORIZED / GATED]"] -.-> P45
    
    P45["Phase 4.5: Reliability, Outbox & Side-Effect Reconciler<br/>[STATUS: STRICTLY UNAUTHORIZED / GATED]"] -.-> P46
    
    P46["Phase 4.6: Observability, Continuous Eval & Hardening<br/>[STATUS: STRICTLY UNAUTHORIZED / GATED]"]
```

---
## 1. Executive Architecture Summary & Strategic Positioning

### 1.1 Product Positioning
AgentOps 4.0 is engineered as an **Enterprise AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure Platform**. It provides mission-critical enterprise environments with the control planes, deterministic execution engines, multi-tier isolation sandboxes, resilient transactional data layers, and deep observability pipelines required to safely operate, govern, and scale autonomous AI agents in production.

Unlike developer-centric agent frameworks that treat governance and reliability as afterthoughts, AgentOps 4.0 treats **multi-tenant isolation, cryptographically verifiable governance, bounded execution, and side-effect reconciliation as first-class architectural primitives**.

### 1.2 Scope and Non-Goals

#### Core System Scope
- **Multi-Tenant Autonomous Agents:** Enterprise workloads spanning internal service agents, user-delegated tasks, and background scheduled agents.
- **Heterogeneous Model Infrastructure:** Sovereign local models (e.g. Sarvam in India), enterprise commercial LLMs (Claude, GPT-4o, Gemini), and specialized domain models.
- **Polyglot Tool Sandboxing:** Secure execution of arbitrary code, SQL queries, REST integrations, and CLI tools with platform-aware kernel shielding.
- **Durable Long-Running Workflows:** Multi-step agent sagas that persist across node crashes, network partitions, and 24-hour human approval pauses.

#### Explicit Non-Goals
1. **Generic End-User Chatbot UI:** AgentOps 4.0 is backend enterprise infrastructure; consumer UI applications consume its APIs.
2. **Universal Exactly-Once External Side Effects:** Physics and distributed systems make true exactly-once side effects impossible with non-transactional external APIs. The platform guarantees **at-least-once message delivery, deterministic deduplication, capability-based downstream fencing, and guarded reconciliation of uncertain side effects**.
3. **Proprietary Model Training Framework:** The platform orchestrates inference, routing, and fine-grained prompting; it does not train base foundational weights.
4. **Synchronous Database Locks Over External Network Calls:** The platform **strictly refuses** to hold relational row locks or open database transactions across arbitrary third-party network requests.

---
## 2. Honest Capability Implementation-Status Matrix

To maintain rigorous engineering honesty, every major capability across the five operational planes is classified into one of seven standardized implementation states:

| Capability Domain | Architecture Component | Implementation Status | Current Codebase / Baseline Evidence | Gating Dependency |
| :--- | :--- | :---: | :--- | :--- |
| **Transport Schemas** | Pydantic v2 Transport DTOs | **EXISTING IMPLEMENTED CAPABILITY** | `app/tools/schemas.py` (5 models, 1 enum verified) | Phase 3.0 (Accepted) |
| **HTTP Error Handling**| RFC 7807 Error Protocol | **EXISTING IMPLEMENTED CAPABILITY** | `app/main.py` (3 exception handlers verified) | Phase 3.0 (Accepted) |
| **Identity & JWT** | JWT / KeyManager Cryptography | **DOCUMENTED APPLICATION-LEVEL DESIGN**| `app/security/jwt.py` (Local HMAC/RSA verification) | Requires SPIFFE/SPIRE |
| **Ephemeral Runtime** | In-Memory ReAct Loop Runner | **DOCUMENTED APPLICATION-LEVEL DESIGN**| `docs/PHASE_3_1_..._REV_1_2.md` (Single-process) | Single-process only |
| **Relational Task Store**| 24-Table PostgreSQL Schema | **REQUIRES DATABASE CONTRACT EVOLUTION** | Defined in Section 6; Revision 1.10 has only 7 tables | Phase 4.2 Authorization |
| **Transactional Outbox/Inbox**| Atomic State + Event Outbox/Inbox| **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.transactional_outbox/inbox` unbuilt | Phase 4.2 Authorization |
| **Distributed Fencing** | Monotonic Fencing Token CAS | **REQUIRES DATABASE CONTRACT EVOLUTION** | Relational `fencing_token` unmigrated | Phase 4.2 Authorization |
| **Interactive Approvals**| Tenant-Scoped Nonce + Quorum | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.interactive_approvals` unmigrated | Phase 4.2 Authorization |
| **Workflow DAG Engine** | Kahn's Algorithm & Sagas | **PROPOSED FUTURE INFRASTRUCTURE** | Architecture specified; engine unbuilt | Phase 4.3 Authorization |
| **ABAC Policy Engine** | Open Policy Agent (Rego/WASM) | **PROPOSED FUTURE INFRASTRUCTURE** | Embedded OPA runner unbuilt | Phase 4.3 Authorization |
| **Sovereignty Router** | Multi-Model Residency Routing | **PROPOSED FUTURE INFRASTRUCTURE** | Router designed; execution plane unbuilt | Phase 4.4 Authorization |
| **gVisor Sandboxing** | `runsc` Container Isolation | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Linux kernel `runsc` daemon required; bare Windows fails closed | Phase 4.4 Authorization |
| **Bubblewrap Sandbox** | `bwrap` Restricted Namespaces | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Linux user namespace configuration required | Phase 4.4 Authorization |
| **Hardened WSL2 Sandbox**| Isolated WSL2 Container Daemon | **REQUIRES EXTERNAL PLATFORM VALIDATION**| `/etc/wsl.conf` with automount/interop disabled | Phase 4.4 Authorization |
| **Vector Memory** | `pgvector` Partitioned Store | **REQUIRES DATABASE CONTRACT EVOLUTION** | Partitioned tables & HNSW indices unbuilt | Phase 4.2 Authorization |
| **Side-Effect Reconciler**| Asynchronous Webhook Reconciler| **PROPOSED FUTURE INFRASTRUCTURE** | Protocol specified; background worker unbuilt | Phase 4.5 Authorization |
| **Continuous Eval** | Synthetic Benchmark Harness | **PROPOSED FUTURE INFRASTRUCTURE** | Metric gates defined; runner unbuilt | Phase 4.6 Authorization |
| **Audit WORM Anchoring**| S3 Object Lock Merkle Roots | **REQUIRES EXTERNAL PLATFORM VALIDATION**| External cloud WORM bucket required | Phase 4.6 Authorization |
| **Universal Exactly-Once**| Distributed Atomic API Calls | **UNSUPPORTED** | Mathematically impossible with external REST APIs | Explicit Non-Goal |

---
## 3. Architecture Principles & Threat Model (STRIDE)

### 3.1 Foundational Architecture Principles
1. **Zero-Trust Workload Identity:** Agents, tools, tenants, and human operators possess cryptographically verifiable identities. No action is authorized implicitly.
2. **Fail-Closed by Default:** Any missing tenant residency metadata, expired approval nonce, unverifiable tool signature, or ambiguous security policy results in an immediate, safe rejection.
3. **Orthogonal Lifecycle Isolation:** Execution status, tool runner state, external side effects, and cancellation progress must never be collapsed into single ambiguous status flags.
4. **Relational Truth, Ephemeral Transport:** PostgreSQL 16 is the sole authoritative source of truth. Redis, Celery, and message streams serve strictly as ephemeral transport and caching accelerators.
5. **Defense-in-Depth Observability:** Scrubbing sensitive data occurs at the serialization boundary, reinforced by semantic filtering and regex backstops.
6. **Platform-Aware Security Realism:** Subprocess execution is an execution boundary, not a sandbox. Security claims must reflect actual kernel, namespace, and cgroup enforcement.

### 3.2 STRIDE Threat Model & Production Defenses

| STRIDE Category | Threat Description | Attack Vector | AgentOps 4.0 Architectural Defense | Residual Risk & Compensating Control |
| :--- | :--- | :--- | :--- | :--- |
| **Spoofing** | Compromised agent impersonating another tenant or agent. | Forged JWT claims or spoofed caller HTTP headers. | Asymmetric cryptographic JWT validation (RSA-4096 / Ed25519) via `IdentityEngine`. Claims extracted strictly from verified SPIFFE payload. | Key compromise mitigated via 1-hour token TTL and automated JWKS rotation. |
| **Tampering** | Mutation of arguments during approval hold or state transition. | Modifying tool arguments while a task is in `AWAITING_APPROVAL`. | RFC 8785 canonical JSON digest verified at resumption. Any altered byte causes immediate security abort. | In-transit tampering blocked via mTLS. Database tampering blocked via RLS and DB trigger hashing. |
| **Repudiation** | Approver or operator denies authorizing a sensitive tool invocation. | Disavowing a catastrophic tool execution. | Signed decision tokens with approver identity, timestamp, and digest stored in append-only cryptographic audit chain anchored to WORM storage. | Private key stored in hardware token (FIPS 140-2 Level 3) or enterprise IdP. |
| **Information Disclosure** | Cross-tenant data leakage or cloud metadata theft. | Sub-agent accessing another tenant's memory or reading AWS metadata (`169.254.169.254`). | Mandatory PostgreSQL RLS with `set_config('app.current_tenant_id', :id, true)`; container network namespace blocking RFC 1918 and RFC 3927 addresses. | pgvector index partitioned strictly per tenant to prevent ANN graph leakage. |
| **Denial of Service** | Infinite ReAct loop or fork-bomb exhausting node resources. | Malicious prompt forcing 10,000 reasoning turns or spawning 1,000 threads. | Hard ceilings: max turns $\le 25$; max tokens $\le 250\text{k}$; monotonic wall-clock deadlines; cgroups v2 memory (512MB) and PID (64) caps. | Out-of-memory terminates worker sandbox cleanly without crashing host agent engine. |
| **Elevation of Privilege** | Confused-deputy attack exploiting high-privilege tool. | Low-privilege user prompting an agent with access to a database deletion tool. | **Dual-Authorization Invariant:** $\text{Authorized}(T) \iff (T \in \text{Permitted}_{\text{agent}}) \land (T \in \text{Permitted}_{\text{principal}})$. An agent cannot invoke a tool the caller lacks permissions to use. | Capability attenuation enforced at each delegation hop. |

---
## 4. System Context and Five-Plane Architecture

```mermaid
flowchart TD
    subgraph CP["1. Enterprise Control Plane"]
        REG["Agent & Tool Registry"]
        IAM["SPIFFE / JWT Identity Engine"]
        POL["Policy Engine (OPA / ABAC)"]
        APPR["Approval Quorum Engine"]
        PROV["Authoritative Provider Catalog"]
    end

    subgraph OP["2. Agent Orchestration Plane"]
        DAG["Workflow DAG Engine (Kahn's Sort)"]
        SWARM["Swarm & Delegation Coordinator"]
        REACT["Bounded ReAct Planning Engine"]
        SCHED["Fair-Share Task Scheduler"]
    end

    subgraph EP["3. Agent Execution Plane"]
        ROUTER["Sovereignty-Aware Multi-Model Router"]
        SANDBOX["Multi-Tier Sandbox (bwrap / gVisor)"]
        CTX["Context Manager & Compactor"]
        WATCH["Wall-Clock Watchdog & Killer"]
        CHECK["Checkpoint & Rehydration Engine"]
    end

    subgraph DP["4. Reliability and Data Plane"]
        TASK_DB[("PostgreSQL 16 Task Ledger (24 Tables)")]
        OUTBOX["Transactional Outbox / Inbox"]
        LEASE["Lease & Fencing Token Engine"]
        RECON["Side-Effect Reconciler"]
        IDEM["Durable Idempotency Ledger"]
    end

    subgraph IP["5. Intelligence and Observability Plane"]
        OTEL["OpenTelemetry W3C Tracing"]
        SCRUB["3-Layer Sensitive Data Scrubber"]
        EVAL["Continuous Eval Benchmark Engine"]
        COST["Token, Latency & Cost Ledger"]
        AUDIT[("Cryptographic Audit Chain (WORM)")]
    end

    CP -->|Policies & Identity| OP
    OP -->|Turn Dispatch| EP
    EP -->|State Mutations & Outbox| DP
    EP -.->|Traces & Spans| IP
    DP -.->|Audit Events| IP
    CP -.->|Sovereignty Attestation| EP
```

### 4.1 Enterprise Control Plane
- **Responsibilities:** Agent registration, versioning, RBAC/ABAC policy management, human approval quorums, model/tool catalogs, and cryptographic workload identity issuance.
- **Explicit Non-Responsibilities:** Step-by-step turn execution, prompt formulation, or raw subprocess management.
- **Component Specifications:**
  1. `AgentRegistryService`: Manages agent personas, configurations, tool whitelists, and maximum turn/budget limits.
  2. `IdentityEngine`: Generates and validates W3C context, SPIFFE/SPIRE IDs, and tenant-scoped JWT tokens.
  3. `PolicyEngine`: High-performance policy evaluation engine (Open Policy Agent / Rego) enforcing ABAC and data access restrictions.
  4. `ApprovalQuorumEngine`: Manages multi-party approval policies, cryptographic nonces, and hardware key signatures.
  5. `ProviderCatalogService`: Authoritative registry of model providers, regional deployments, and verified data residency attestations.
- **Authoritative Data Ownership:** Owns `tenants`, `principals`, `agents`, `policies`, `policy_versions`, `provider_deployments`, `tenant_model_entitlements`, and `interactive_approvals`.

### 4.2 Agent Orchestration Plane
- **Responsibilities:** Multi-agent choreography, workflow DAG scheduling, bounded ReAct reasoning loops, dynamic planning, and task dependency resolution.
- **Explicit Non-Responsibilities:** Direct model HTTP connections or tool execution.
- **Component Specifications:**
  1. `WorkflowDAGEngine`: Evaluates dependency DAGs using Kahn's algorithm, initiates parallel sub-agent tasks, and manages compensating saga rollbacks.
  2. `ReActPlanningEngine`: Drives the thought-action-observation loop with strict turn ceilings (<= 25).
  3. `DistributedScheduler`: Assigns queued tasks to worker execution nodes using fair-share tenant scheduling.
  4. `SwarmCoordinator`: Enforces delegation hierarchies (Supervisor-Worker patterns) and prevents unbounded agent fan-out.
- **Authoritative Data Ownership:** Owns `workflows`, `workflow_nodes`, and active scheduling queues.

### 4.3 Agent Execution Plane
- **Responsibilities:** Model provider routing, prompt assembly, tool sandboxing, wall-clock watchdog monitoring, context window compaction, and state checkpointing.
- **Explicit Non-Responsibilities:** Durable multi-worker task distribution or persistent billing storage.
- **Component Specifications:**
  1. `MultiModelRouter`: Sovereign provider routing, token budgeting, latency optimization, and fail-closed residency checks.
  2. `SandboxRuntimeManager`: Dispatches tool invocations to process runners, Bubblewrap containers, or gVisor micro-containers.
  3. `ProcessWatchdog`: Enforces hard timeouts (30s tool, 300s turn) and executes graceful SIGTERM -> 5s -> SIGKILL cascades.
  4. `ContextCompactor`: Pinned sliding-window truncation preserving System Goals while compressing intermediate history.
  5. `CheckpointEngine`: Creates immutable JSON snapshots of turn history for crash rehydration.
- **Authoritative Data Ownership:** Owns in-flight `ExecutionContext` and temporary runtime scratchpads.

### 4.4 Reliability and Data Plane
- **Responsibilities:** Relational task persistence, transactional outbox/inbox messaging, lease management, fencing tokens, idempotency deduplication, and external side-effect reconciliation.
- **Explicit Non-Responsibilities:** LLM inference or business logic evaluation.
- **Component Specifications:**
  1. `TaskLedger`: ACID relational store for task entities, state transitions, and checkpoints in PostgreSQL 16.
  2. `TransactionalOutboxInbox`: Guarantees atomic state transition and event emission without dual-write hazards.
  3. `LeaseEngine`: Issues monotonically increasing fencing tokens and handles worker heartbeat leases (`FOR UPDATE SKIP LOCKED`).
  4. `SideEffectReconciler`: Tracks external mutations and orchestrates administrative or API reconciliation for `UNKNOWN` states.
  5. `DurableIdempotencyLedger`: Deduplicates requests across distributed nodes using SHA-256 fingerprinting.
- **Authoritative Data Ownership:** Authoritative owner of `tasks`, `task_attempts`, `task_checkpoints`, `task_fencing_tokens`, `tool_invocations`, `side_effect_records`, and `idempotency_records`.

### 4.5 Intelligence and Observability Plane
- **Responsibilities:** OpenTelemetry trace propagation, structured logging, semantic sensitive-data redaction, cost attribution, offline/online evaluation benchmarking, and cryptographic audit hashing.
- **Explicit Non-Responsibilities:** Modifying task execution flow or altering authorization decisions.
- **Component Specifications:**
  1. `OTelTracer`: Injects and propagates W3C `traceparent` headers across all distributed tiers.
  2. `SemanticScrubber`: Masks credentials, tokens, and PII prior to serialization into log formatters.
  3. `EvaluationHarness`: Runs synthetic datasets, hallucination detectors, and prompt regression suites.
  4. `CostLedger`: Tracks prompt tokens, completion tokens, latency, and estimated USD expenditure per tenant/agent.
  5. `CryptographicAuditSink`: Writes append-only, SHA-256 chained audit events anchored to external WORM storage.
- **Authoritative Data Ownership:** Owns `audit_events`, `evaluation_runs`, `evaluation_datasets`, and telemetry stores.

---

## 5. Twelve Production-Domain Deep Specifications

### 5.1 Domain 1: Agent Runtime and Lifecycle Engine
- **Three-Dimensional Resource Bounding:**
  Every agent task enforces three concurrent bounding ceilings to prevent resource exhaustion, runaway agent loops, and denial-of-wallet attacks:
  1. $\text{Turn Ceiling}: T_{\text{current}} \le T_{\text{max}} = 25$ reasoning turns per task.
  2. $\text{Token Ceiling}: \text{Tokens}_{\text{cumulative}} \le 250,000$ tokens across all model calls within the task.
  3. $\text{Wall-Clock Monotonic Ceilings}: t_{\text{turn}} \le 300\text{s}$; $t_{\text{tool}} \le 30\text{s}$.
- **Orthogonal Lifecycle Status Model:**
  The runtime explicitly decouples four independent status dimensions to eliminate ambiguous state transitions:
  1. `TaskExecutionState`: `PENDING` $\to$ `CLAIMED` $\to$ `RUNNING` $\to$ `AWAITING_APPROVAL` $\to$ `AWAITING_RECONCILIATION` $\to$ `COMPLETED` | `FAILED` | `CANCELLED`.
  2. `ToolInvocationState`: `INITIALIZED` $\to$ `DISPATCHED_TO_RUNNER` $\to$ `RUNNING_IN_SANDBOX` $\to$ `OUTPUT_COLLECTED` | `TIMED_OUT` | `KILLED`.
  3. `SideEffectStatus`: `NONE` | `PENDING` | `COMMITTED` | `UNKNOWN` | `COMPENSATED`.
  4. `CancellationState`: `NONE` | `REQUESTED` | `ACK_CANCELLING` | `CONFIRMED_GRACEFUL` | `CONFIRMED_FORCED`.
- **Checkpointing and Crash Rehydration:**
  At the conclusion of every reasoning turn (observation ingestion), the worker creates an atomic snapshot in `public.task_checkpoints` containing the full conversational context, tool outputs, and memory state serialized via RFC 8785 canonical JSON. If a worker node crashes mid-turn, a surviving worker rehydrates the task from the latest checkpoint, resumes the ReAct loop, and verifies side-effect records before re-dispatching tools.

### 5.2 Domain 2: Workflows and Multi-Agent DAG Orchestration
- **Static Cycle Detection via Kahn's Algorithm:**
  All workflow DAGs undergo static topological analysis prior to registration. The engine traverses nodes and edges; any graph with $\text{in-degree} > 0$ after iterative leaf removal is rejected with `400 Bad Request (CYCLIC_WORKFLOW_DETECTED)`.
- **Dynamic Sub-Agent Fan-Out Bounding:**
  A task tree is constrained to a maximum depth of 3 and a maximum total concurrent active sub-agent count of $\le 8$. Recursive child-spawning exceeding these limits fails closed with `429 Too Many Subagents`.
- **Formal Workflow Cancellation and Failure Semantics (ADV-40-07, REV12-02):**
  1. *Cancellation Request vs Confirmed Cancellation:* A cancellation event transitions `public.tasks.cancellation_state` to `REQUESTED`. It does NOT instantaneously mark the task `CANCELLED`.
  2. *Cooperative Cancellation Token:* The worker runtime periodically evaluates its cancellation token between tool invocations and turn boundaries. Upon detection, the worker acknowledges by issuing an atomic CAS update setting `cancellation_state = 'ACK_CANCELLING'`.
  3. *Cancellation Deadline and Watchdog Kill:* The worker has a strict 5-second grace window to clean up child processes and record state. If the worker fails to transition to a terminal state within 5 seconds (e.g. hung in a synchronous C extension or long network call), the external watchdog issues `SIGTERM`, waits 2 seconds, and escalates to `SIGKILL`, updating the task to `TaskExecutionState = CANCELLED` and `CancellationState = CONFIRMED_FORCED`.
  4. *Nested DAG Recursion:* Cancellation tokens cascade down the active dependency tree. Sibling nodes currently executing are notified immediately; pending nodes are transitioned directly to `SKIPPED`.
  5. *Partial Branch Completion:* Successfully completed parallel branches retain their committed results in `public.task_checkpoints`. Downstream joining nodes are aborted without invalidating upstream successful work.
  6. *Reverse-Chronological Saga Compensation:* For workflows configured with transactional rollback, compensating operations are executed in strict reverse chronological order based on `public.side_effect_records` where `side_effect_status = 'COMMITTED'`.
  7. *Terminal Disambiguation:* The engine explicitly distinguishes `CANCELLED` (clean user abort), `FAILED` (error or budget exhausted), and `CANCELLED_WITH_UNCERTAIN_EFFECTS` (worker killed while a non-idempotent tool was in-flight).

### 5.3 Domain 3: Task State, Reliability & Capability-Based Fencing
- **Repudiation of Unsafe Database Locking Over External Calls (ADV-40-01, REV11-01):**
  The platform explicitly repudiates holding database transactions or row-level locks open across arbitrary third-party network calls. Holding database locks across external APIs causes connection exhaustion, deadlocks, and worker starvation, and fundamentally cannot prevent an external API from processing a request if the worker crashes after dispatch.
- **Capability-Based Downstream Execution Matrix:**
  External tool executions are classified into one of four capability profiles, each governing exact dispatch, retry, and recovery behavior:

| Downstream Capability Profile | Protocol Definition & Parameters | Pre-Flight Dispatch Verification | In-Flight Failure / Network Timeout Behavior | Recovery & Lease Takeover Rules |
| :--- | :--- | :--- | :--- | :--- |
| **Profile 1: Fencing Token Supported** | Downstream accepts monotonic fencing token (e.g. Kafka, internal service, etcd). | Verify runway: $t_{\text{lease\_exp}} - \text{now}() \ge 5\text{s} + t_{\text{timeout}}$. Pass `fencing_token`. | Downstream verifies `token >= current_token`. If worker loses lease, downstream rejects stale write. | Worker 2 claims lease, increments `fencing_token = N+1`. Stale Worker 1 is rejected by downstream. |
| **Profile 2: Idempotency Key Supported** | Downstream accepts client-generated idempotency key (e.g. Stripe, OpenAI). | Derive stable key: $\text{sha256}(\text{tenant} + ":" + \text{task} + ":" + \text{turn} + ":" + \text{tool\_id})$. Record key in `public.idempotency_records`. | On timeout or network drop, retrying worker transmits identical idempotency key. Downstream returns cached result. | Worker 2 safely retries using the identical derived key without duplicate external effect. |
| **Profile 3: Both Supported** | Downstream supports fencing token AND idempotency key. | Transmit both monotonic token and deterministic idempotency key in headers. | Maximum resilience: fencing prevents stale writes; idempotency guarantees single execution. | Worker 2 claims lease ($N+1$) and presents identical idempotency key. |
| **Profile 4: Neither Supported** | Downstream does not support tokens or idempotency (legacy REST POST, unversioned API). | Verify runway $\ge 5\text{s} + t_{\text{timeout}}$. Insert `public.side_effect_records` with `side_effect_status = 'PENDING'`. | On timeout or network error, transition `side_effect_status = 'UNKNOWN'`. **Automatic retry is strictly prohibited.** | Worker 2 **CANNOT** re-execute tool. Task enters `AWAITING_RECONCILIATION`. Requires webhook probe or human operator. |

- **Bounded Dispatch Runway Invariant:**
  Before dispatching any external HTTP request, a worker must confirm that the remaining lease duration on PostgreSQL exceeds the tool timeout by at least 5 seconds:
  $$\Delta t_{\text{runway}} = \text{lease\_expires\_at} - \text{clock\_timestamp}() \ge 5\text{s} + t_{\text{timeout}}$$
  If $\Delta t_{\text{runway}} < 5\text{s} + t_{\text{timeout}}$, the worker MUST extend its heartbeat lease via `UPDATE public.tasks` before initiating the network call.
- **Worker Pause and Lease-Loss Handling:**
  If a worker experiences an unpredicted pause (e.g. Stop-The-World GC or hypervisor descheduling) and wakes up after lease expiry:
  1. The worker must check its fencing token before updating database state.
  2. If the task was claimed by another worker, the database CAS update (`WHERE fencing_token = :my_token`) will update 0 rows.
  3. The stale worker must immediately abort its execution and discard any in-memory responses without committing.
- **Explicit Non-Goal Preserved:** Universal exactly-once execution across non-transactional third-party APIs is impossible under distributed systems theory. The platform guarantees at-least-once dispatch, deterministic deduplication, capability-based fencing, and explicit tracking of uncertain side effects.

### 5.4 Domain 4: Model Execution and Sovereignty-Aware Router
- **Sovereign Provider Routing:**
  Routing decisions evaluate prompt classification, cost constraints, and tenant data residency policies:
  - Sovereign Domestic Tier: Local self-hosted LLMs (e.g. Sarvam in India, European Mistral enclaves).
  - Frontier Tier: High-reasoning enterprise APIs (Claude 3.5 Sonnet, GPT-4o, Gemini 1.5 Pro).
  - Specialized Tier: Code generation, embedding models, and synthetic evaluation judges.
- **Catalog vs Entitlement Separation (REV11-02, REV12-01):**
  The platform strictly separates global infrastructure metadata (`public.provider_deployments`) from tenant-specific access permissions (`public.tenant_model_entitlements`). A model deployment registered globally is accessible to a tenant if and only if an active entitlement record links `tenant_id` to `deployment_id`.
- **Fail-Closed Sovereign Residency:**
  If an agent task carries `data_residency = 'IN'` (India), the router restricts model calls to endpoints verified within Indian geographical boundaries. If no eligible sovereign deployment is healthy, the request fails closed with `403 Forbidden (SOVEREIGNTY_RESIDENCY_VIOLATION)`.

### 5.5 Domain 5: Data Residency and Sovereignty Attestation
- **Four-Tier Provenance Hierarchy (ADV-40-10):**
  1. *Tier 1 (Contractual & Legal Attestation):* Signed Business Associate Agreements (BAA) and vendor Data Processing Agreements (DPA) specifying geographic processing and storage.
  2. *Tier 2 (Architectural Isolation):* Dedicated VPC endpoints (AWS PrivateLink / Azure Private Link) ensuring traffic never traverses public internet.
  3. *Tier 3 (Cryptographic & Transport Verification):* Mandatory TLS 1.3 with Certificate Subject Alternative Name (SAN) verification against designated regional hosts.
  4. *Tier 4 (Network Probing & BGP Inspection):* Traceroute and IP geolocation telemetry used strictly as secondary sanity checks.

### 5.6 Domain 6: Tool Sandboxing and Process Isolation
- **Multi-Tier Execution Sandbox Architecture:**
  - *Tier 0 (In-Process):* Deterministic mathematical calculations and string transforms.
  - *Tier 1 (Subprocess with Limits):* Local execution with resource limits (Linux cgroups / Windows Job Objects). Explicitly documented as an execution boundary, NOT a security isolation boundary.
  - *Tier 2 (Bubblewrap Container):* Linux unprivileged user namespaces (`bwrap`) with read-only root, temporary tmpfs, and restricted capabilities.
  - *Tier 3 (gVisor Micro-Container):* Dedicated kernel-in-userspace container (`runsc`) providing hardware-like syscall virtualization.
- **Hardened WSL2 Sandbox Deployment Profile (ADV-40-06, REV11-04, REV12-04):**
  For Windows development hosts utilizing WSL2 for container execution, the environment must enforce the following hardened profile:
  1. *Filesystem Isolation:* The WSL2 instance must configure `/etc/wsl.conf` with:
     ```ini
     [automount]
     enabled = false
     mountFsTab = false

     [interop]
     enabled = false
     appendWindowsPath = false
     ```
     All Windows host drives (`/mnt/c/`, `/mnt/d/`) are completely unmounted. Tool sandboxes run inside a dedicated, isolated ext4 virtual disk image (`agentops-sandbox.vhdx`).
  2. *Environment Sanitization:* The runner explicitly scrubs all host environment variables (`USERPROFILE`, `APPDATA`, `AWS_*`, `AZURE_*`, `SSH_*`) before invoking the sandbox process.
  3. *Network Egress Controls:* A dedicated bridge network interface (`veth`) filters traffic via `iptables` / `nftables`, dropping all packets destined for RFC 1918 private subnets, RFC 3927 cloud metadata endpoints (`169.254.169.254`), and RFC 4291 IPv6 addresses.
  4. *Anti-DNS Rebinding:* Outbound DNS queries are pre-resolved by the host gateway against a tenant-approved domain whitelist; external DNS queries from the sandbox are blocked.
  5. *Trust Boundary Realism:* The architecture explicitly establishes that a hardened WSL2 environment is a **deployment profile requiring external validation**, not an independently certified security boundary. Untrusted multitenant execution in production requires Tier 3 gVisor on bare-metal Linux.

### 5.7 Domain 7: Long-Term Memory and Vector Store
- **Partitioned Vector Store:**
  Agent long-term memory is persisted in `public.memory_records` using PostgreSQL `pgvector`. Tables are declaratively partitioned by `tenant_id` (list partitioning), with independent HNSW vector indices built per partition to prevent cross-tenant index bleeding.
- **Memory Poisoning Defense:**
  Memory records are divided into `SYSTEM_FACTS` (immutable core instructions) and `USER_OBSERVATIONS` (dynamic learned context). User observations pass through a dual semantic filter before being committed to memory, preventing prompt injection attacks from altering long-term agent behaviors.

### 5.8 Domain 8: Human-in-the-Loop & Approval Quorums
- **Tenant-Scoped Approval Nonce Model (ADV-40-02, ADV-40-04, REV11-03):**
  1. *Cryptographic Nonce Generation:* Nonces are 256-bit cryptographically secure random values (hex-encoded 64 characters). While generated from a high-entropy source ensuring global uniqueness, **all authorization and state mutation queries strictly scope to `tenant_id`**.
  2. *Composite Uniqueness:* Table `public.interactive_approvals` enforces:
     `CONSTRAINT uq_approval_tenant_nonce UNIQUE (tenant_id, nonce)`.
  3. *Atomic CAS Consumption Query:*
     ```sql
     UPDATE public.interactive_approvals
     SET status = 'CONSUMED',
         consumed_at = clock_timestamp(),
         consumed_by_principal_id = :principal_id,
         decision = :decision,
         decision_reason = :reason
     WHERE tenant_id = :tenant_id
       AND nonce = :nonce
       AND status = 'ISSUED'
       AND expires_at > clock_timestamp()
     RETURNING id;
     ```
  4. *Immutable Action Digest Binding:* When an approval is requested, the tool invocation arguments are serialized via RFC 8785 and hashed (`sha256`). The digest is stored in `interactive_approvals.arguments_hash`. When the task resumes, the runner re-computes the argument hash; if any byte differs, the execution immediately aborts with `403 Forbidden (APPROVAL_ARGUMENT_TAMPERING)`.

### 5.9 Domain 9: Identity & Access Management (Zero-Trust)
- **Workload Identity:**
  Every agent, tool runner, and human operator possesses a cryptographically verifiable SPIFFE ID (e.g. `spiffe://agentops.internal/ns/prod/tenant/{tenant_id}/agent/{agent_id}`).
- **Dual-Authorization Invariant:**
  To prevent confused-deputy attacks, tool execution requires two independent authorization checks:
  $$\text{Authorized}(T) \iff (T \in \text{Permitted}_{\text{agent}}) \land (T \in \text{Permitted}_{\text{principal}})$$
  An agent cannot invoke a tool that the initiating user lacks authority to execute directly.

### 5.10 Domain 10: Policy Engine and Dynamic Governance
- **Open Policy Agent (Rego / WASM):**
  Access control and tool invocation constraints are evaluated using an embedded OPA engine. Policies are versioned in `public.policies` and `public.policy_versions`, compiled to WASM bytecode, and cached locally in worker memory for sub-millisecond evaluation.

### 5.11 Domain 11: Telemetry, Observability & Scrubbing
- **Three-Layer Sensitive Data Scrubber:**
  1. *Layer 1 (Pre-Serialization Schema Masking):* Pydantic serializers mask known sensitive fields (`password`, `token`, `secret`, `api_key`) before serialization.
  2. *Layer 2 (High-Performance Regex Scanner):* Compiled Hyperscan engine scrubs API tokens, JWTs, credit card numbers, and private keys.
  3. *Layer 3 (Semantic Contextual Redactor):* Lightweight asynchronous local model identifies unstructured PII before external telemetry export.
- **OpenTelemetry Distributed Tracing:**
  W3C `traceparent` headers are injected at the API gateway and propagated across worker nodes, sandbox runners, and database connections.

### 5.12 Domain 12: Cryptographic Audit & Continuous Evaluation
- **End-to-End Audit-Chain Lifecycle (ADV-40-05, REV11-05, REV12-03):**
  1. *Out-of-Process Audit Collector:* Audit events are emitted via an out-of-process daemon separated from the agent execution engine, isolating audit logging from worker crashes.
  2. *Durable Local Buffering:* Events are written to an append-only WAL buffer with `O_SYNC` before execution continues.
  3. *Strict Monotonic Sequencing:* Each tenant maintains a strictly increasing monotonic `sequence_number`.
  4. *RFC 8785 Canonical Chaining:*
     $$\text{Hash}_{n} = \text{sha256}(\text{Hash}_{n-1} \parallel ":" \parallel \text{Seq}_{n} \parallel ":" \parallel \text{JCS}(\text{Payload}_{n}))$$
  5. *Configurable Micro-Anchoring ($\le 5\text{min}$):* Every 5 minutes (or 1,000 events), the collector constructs a Merkle tree of recent events and anchors the root hash to AWS S3 Object Lock in Compliance Mode (WORM) or Google Cloud Storage Bucket Lock.
  6. *RFC 3161 Trusted Timestamps:* Each Merkle anchor receipt includes an RFC 3161 cryptographically signed timestamp from an external public Timestamp Authority (TSA).
  7. *Gap Detection and Fail-Closed Behavior:* A background integrity scanner verifies sequence continuity. If the audit collector fails or the local buffer reaches 90% capacity, high-privilege operations (tools, approvals, policies) **fail closed** until audit logging is restored.
  8. *Independent Verification API:* The platform provides a public verification endpoint `/v1/audit/verify-inclusion` allowing external auditors to independently verify any audit record against the anchored S3 Merkle root.

---

## 6. Authoritative Relational Data Model (PostgreSQL 16) — Canonical 24 Physical-Table Catalogue

### 6.1 Architectural Reconciliation: Canonical 24 Physical Tables (ADV-40-03, REV11-02)
In Master Architecture Revision 1.1, Section 6 was historically labeled as a "19-Entity Catalogue", which created ambiguity because five subordinate entities (`policy_versions`, `task_checkpoints`, `approval_signatures`, `evaluation_runs`, `transactional_inbox`) were documented under parent headings rather than receiving dedicated table specifications. Revision 1.2 formally resolves this defect by establishing the authoritative **Canonical 24 Physical-Table Architecture**.

Every physical table is classified into one of four distinct ownership models:
1. `GLOBAL`: System-wide catalog or root entity shared across all tenants without a tenant foreign key (e.g. `public.tenants`).
2. `TENANT_OWNED`: Strictly isolated to a single tenant; primary key includes `tenant_id`, all child queries enforce `tenant_id`, and PostgreSQL RLS is forced.
3. `SHARED_CATALOGUE_WITH_TENANT_SPECIFIC_ENTITLEMENT`: Shared base infrastructure catalog with tenant-specific enablement and configuration overrides (e.g. `public.provider_deployments`).
4. `SYSTEM_OWNED_INFRASTRUCTURE`: Internal platform plumbing tables owned by the database engine/daemon, partitioned or scoped by tenant where appropriate (e.g. `public.transactional_outbox`, `public.transactional_inbox`, `public.audit_events`).

---

### 6.2 Complete Canonical 24-Entity Physical Relationship Diagram

```mermaid
erDiagram
    TENANTS ||--o{ PRINCIPALS : owns
    TENANTS ||--o{ AGENTS : configures
    TENANTS ||--o{ WORKFLOWS : owns
    WORKFLOWS ||--o{ WORKFLOW_NODES : contains
    TENANTS ||--o{ TASKS : schedules
    TASKS ||--o{ TASK_ATTEMPTS : tracks
    TASKS ||--o{ TASK_CHECKPOINTS : snapshots
    TASKS ||--|| TASK_FENCING_TOKENS : fences
    TENANTS ||--o{ TOOL_REGISTRATIONS : registers
    TASKS ||--o{ TOOL_INVOCATIONS : executes
    TOOL_INVOCATIONS ||--o{ SIDE_EFFECT_RECORDS : mutates
    TASKS ||--o{ IDEMPOTENCY_RECORDS : deduplicates
    TASKS ||--o{ INTERACTIVE_APPROVALS : gates
    INTERACTIVE_APPROVALS ||--o{ APPROVAL_SIGNATURES : signs
    TENANTS ||--o{ PROVIDER_DEPLOYMENTS : configures
    TENANTS ||--o{ POLICIES : defines
    POLICIES ||--o{ POLICY_VERSIONS : versions
    AGENTS ||--o{ MEMORY_RECORDS : remembers
    TENANTS ||--o{ EVALUATION_DATASETS : curates
    EVALUATION_DATASETS ||--o{ EVALUATION_RUNS : benchmarks
    TENANTS ||--o{ TRANSACTIONAL_OUTBOX : emits
    TENANTS ||--o{ TRANSACTIONAL_INBOX : consumes
    TENANTS ||--o{ AUDIT_EVENTS : records
```

---

### 6.3 Authoritative Physical-Table Specifications (Tables 1 through 24)

#### Table 1: `public.tenants`
- **Domain:** Control Plane
- **Ownership Classification:** `GLOBAL`
- **Primary Key:** `id UUID DEFAULT gen_random_uuid()`
- **Tenant Key:** Root tenant entity (self-referential)
- **Foreign Keys:** None
- **Unique Constraints:** `CONSTRAINT uq_tenants_name UNIQUE (name)`
- **RLS Enforcement:** `ALTER TABLE public.tenants FORCE ROW LEVEL SECURITY;` (Admin-only access; tenant queries restricted)
- **Partitioning Strategy:** None (low-cardinality root table)
- **Retention & Lifecycle:** Permanent operational record; soft deletion via `deleted_at TIMESTAMPTZ`
- **Authoritative Writer:** Platform Superuser / Control Plane Onboarding Service

#### Table 2: `public.principals`
- **Domain:** Control Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_principals_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_principals_tenant_email UNIQUE (tenant_id, email)`
- **RLS Enforcement:** `ALTER TABLE public.principals FORCE ROW LEVEL SECURITY;` (`USING (tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid)`)
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Permanent operational record; soft deletion
- **Authoritative Writer:** Identity & Access Management Service

#### Table 3: `public.agents`
- **Domain:** Control Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id, version)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_agents_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_agents_tenant_name_version UNIQUE (tenant_id, name, version)`
- **RLS Enforcement:** `ALTER TABLE public.agents FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Immutable versioned releases; deprecated agents marked `is_deprecated = TRUE`
- **Authoritative Writer:** Agent Registry Service

#### Table 4: `public.workflows`
- **Domain:** Orchestration Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_workflows_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_workflows_tenant_name_version UNIQUE (tenant_id, name, version)`
- **RLS Enforcement:** `ALTER TABLE public.workflows FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Versioned workflow definitions
- **Authoritative Writer:** Workflow DAG Engine

#### Table 5: `public.workflow_nodes`
- **Domain:** Orchestration Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, workflow_id, node_id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_workflow_nodes_workflow FOREIGN KEY (tenant_id, workflow_id) REFERENCES public.workflows (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_workflow_nodes_id UNIQUE (tenant_id, workflow_id, node_id)`
- **RLS Enforcement:** `ALTER TABLE public.workflow_nodes FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Cascade-deleted with parent workflow
- **Authoritative Writer:** Workflow DAG Engine

#### Table 6: `public.tasks`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:**
  - `CONSTRAINT fk_tasks_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id)`
  - `CONSTRAINT fk_tasks_principal FOREIGN KEY (tenant_id, created_by_principal_id) REFERENCES public.principals (tenant_id, id)`
  - `CONSTRAINT fk_tasks_agent FOREIGN KEY (tenant_id, agent_id, agent_version) REFERENCES public.agents (tenant_id, id, version)`
- **Unique Constraints:** `CONSTRAINT uq_tasks_tenant_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** `ALTER TABLE public.tasks FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at` (monthly) in high-throughput enterprise deployments
- **Retention & Lifecycle:** 90 days active retention; cold archived to S3 Parquet
- **Authoritative Writer:** Distributed Scheduler & Execution Engine

#### Table 7: `public.task_attempts`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, task_id, attempt_number)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_task_attempts_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_task_attempts UNIQUE (tenant_id, task_id, attempt_number)`
- **RLS Enforcement:** `ALTER TABLE public.task_attempts FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Inherited from `tasks`
- **Retention & Lifecycle:** Cascade-deleted with task
- **Authoritative Writer:** Distributed Scheduler

#### Table 8: `public.task_checkpoints`
- **Domain:** Execution Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, task_id, turn_number)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_task_checkpoints_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_task_checkpoints UNIQUE (tenant_id, task_id, turn_number)`
- **RLS Enforcement:** `ALTER TABLE public.task_checkpoints FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Inherited from `tasks`
- **Retention & Lifecycle:** Preserved for rehydration; purged 30 days after task completion
- **Authoritative Writer:** Agent Checkpoint Engine

#### Table 9: `public.task_fencing_tokens`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, task_id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_task_fencing_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_task_fencing_token UNIQUE (tenant_id, task_id)`
- **RLS Enforcement:** `ALTER TABLE public.task_fencing_tokens FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Deleted upon task terminal state transition
- **Authoritative Writer:** Distributed Lease Engine

#### Table 10: `public.tool_registrations`
- **Domain:** Control Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id, version)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_tool_registrations_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_tool_registrations_name_ver UNIQUE (tenant_id, name, version)`
- **RLS Enforcement:** `ALTER TABLE public.tool_registrations FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Immutable versioned registrations
- **Authoritative Writer:** Tool Registry Service

#### Table 11: `public.tool_invocations`
- **Domain:** Execution Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:**
  - `CONSTRAINT fk_tool_invocations_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
  - `CONSTRAINT fk_tool_invocations_tool FOREIGN KEY (tenant_id, tool_id, tool_version) REFERENCES public.tool_registrations (tenant_id, id, version)`
- **Unique Constraints:** `CONSTRAINT uq_tool_invocations_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** `ALTER TABLE public.tool_invocations FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at`
- **Retention & Lifecycle:** 90 days retention
- **Authoritative Writer:** Execution Engine (Runner)

#### Table 12: `public.side_effect_records`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_side_effects_invocation FOREIGN KEY (tenant_id, tool_invocation_id) REFERENCES public.tool_invocations (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_side_effects_invocation UNIQUE (tenant_id, tool_invocation_id)`
- **RLS Enforcement:** `ALTER TABLE public.side_effect_records FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at`
- **Retention & Lifecycle:** Permanent operational ledger for saga compensations and auditing
- **Authoritative Writer:** Tool Invocation Runner & Side-Effect Reconciler

#### Table 13: `public.idempotency_records`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, idempotency_key)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_idempotency_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_idempotency_key UNIQUE (tenant_id, idempotency_key)`
- **RLS Enforcement:** `ALTER TABLE public.idempotency_records FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Hash partitioned by `idempotency_key` (16 partitions)
- **Retention & Lifecycle:** Time-to-Live TTL of 72 hours via automated background vacuum
- **Authoritative Writer:** Execution Engine & Ingress Gateway

#### Table 14: `public.interactive_approvals`
- **Domain:** Control Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_approvals_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_approval_tenant_nonce UNIQUE (tenant_id, nonce)` (ADV-40-02, REV11-03)
- **RLS Enforcement:** `ALTER TABLE public.interactive_approvals FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** 14 days active retention; terminal states archived to audit
- **Authoritative Writer:** Approval Quorum Engine

#### Table 15: `public.approval_signatures`
- **Domain:** Control Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, approval_id, approver_principal_id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:**
  - `CONSTRAINT fk_approval_signatures_approval FOREIGN KEY (tenant_id, approval_id) REFERENCES public.interactive_approvals (tenant_id, id) ON DELETE CASCADE`
  - `CONSTRAINT fk_approval_signatures_approver FOREIGN KEY (tenant_id, approver_principal_id) REFERENCES public.principals (tenant_id, id)`
- **Unique Constraints:** `CONSTRAINT uq_approval_signatures UNIQUE (tenant_id, approval_id, approver_principal_id)`
- **RLS Enforcement:** `ALTER TABLE public.approval_signatures FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Immutable signature ledger; preserved for compliance
- **Authoritative Writer:** Approval Quorum Engine

#### Table 16: `public.provider_deployments`
- **Domain:** Control Plane
- **Ownership Classification:** `SHARED_CATALOGUE_WITH_TENANT_SPECIFIC_ENTITLEMENT`
- **Primary Key:** `(id)`
- **Tenant Key:** `tenant_id UUID NULL` (NULL indicates global base catalog; non-null indicates tenant custom deployment/credential override)
- **Foreign Keys:** `CONSTRAINT fk_provider_deployments_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_provider_deployments UNIQUE (coalesce(tenant_id, '00000000-0000-0000-0000-000000000000'::uuid), provider_name, model_name, deployment_identifier)`
- **RLS Enforcement:** `ALTER TABLE public.provider_deployments FORCE ROW LEVEL SECURITY;` (`USING (tenant_id IS NULL OR tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid)`)
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Active catalog definitions
- **Authoritative Writer:** Platform Superuser (global) / Tenant Admin (custom overrides)

#### Table 17: `public.policies`
- **Domain:** Control Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_policies_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_policies_tenant_name UNIQUE (tenant_id, name)`
- **RLS Enforcement:** `ALTER TABLE public.policies FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Permanent operational records
- **Authoritative Writer:** Policy Engine Admin

#### Table 18: `public.policy_versions`
- **Domain:** Control Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, policy_id, version)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_policy_versions_policy FOREIGN KEY (tenant_id, policy_id) REFERENCES public.policies (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_policy_versions UNIQUE (tenant_id, policy_id, version)`
- **RLS Enforcement:** `ALTER TABLE public.policy_versions FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Immutable compiled WASM policy bytecode
- **Authoritative Writer:** Policy Engine Compiler

#### Table 19: `public.memory_records`
- **Domain:** Execution Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_memory_records_agent FOREIGN KEY (tenant_id, agent_id, agent_version) REFERENCES public.agents (tenant_id, id, version)`
- **Unique Constraints:** `CONSTRAINT uq_memory_records_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** Physical List Partitioning by `tenant_id`
- **Partitioning Strategy:** Declarative `PARTITION BY LIST (tenant_id)` with dedicated per-tenant HNSW vector indices
- **Retention & Lifecycle:** Managed via memory decay algorithms and tenant storage limits
- **Authoritative Writer:** Context & Memory Manager

#### Table 20: `public.evaluation_datasets`
- **Domain:** Intelligence & Observability Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id, version)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_eval_datasets_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_eval_datasets_name_version UNIQUE (tenant_id, name, version)`
- **RLS Enforcement:** `ALTER TABLE public.evaluation_datasets FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Versioned benchmark datasets
- **Authoritative Writer:** Continuous Eval Benchmark Service

#### Table 21: `public.evaluation_runs`
- **Domain:** Intelligence & Observability Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_eval_runs_dataset FOREIGN KEY (tenant_id, dataset_id, dataset_version) REFERENCES public.evaluation_datasets (tenant_id, id, version)`
- **Unique Constraints:** `CONSTRAINT uq_eval_runs_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** `ALTER TABLE public.evaluation_runs FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at`
- **Retention & Lifecycle:** 180 days benchmark history
- **Authoritative Writer:** Continuous Eval Benchmark Runner

#### Table 22: `public.transactional_outbox`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `SYSTEM_OWNED_INFRASTRUCTURE`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_outbox_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_outbox_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** `ALTER TABLE public.transactional_outbox FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at` (daily partitions)
- **Retention & Lifecycle:** Ephemeral queue; processed records deleted after published acknowledgment
- **Authoritative Writer:** Relational Outbox Engine

#### Table 23: `public.transactional_inbox`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `SYSTEM_OWNED_INFRASTRUCTURE`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_inbox_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_inbox_message UNIQUE (tenant_id, message_id)`
- **RLS Enforcement:** `ALTER TABLE public.transactional_inbox FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Hash partitioned by `message_id`
- **Retention & Lifecycle:** 14 days deduplication window; rolling cleanup
- **Authoritative Writer:** Inbound Event Consumer Daemon

#### Table 24: `public.audit_events`
- **Domain:** Intelligence & Observability Plane
- **Ownership Classification:** `SYSTEM_OWNED_INFRASTRUCTURE`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_audit_events_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id)`
- **Unique Constraints:** `CONSTRAINT uq_audit_tenant_sequence UNIQUE (tenant_id, sequence_number)`
- **RLS Enforcement:** `ALTER TABLE public.audit_events FORCE ROW LEVEL SECURITY;` (Append-only; `UPDATE` and `DELETE` strictly revoked from all application roles)
- **Partitioning Strategy:** Range partitioned by `created_at` (monthly)
- **Retention & Lifecycle:** 7-year regulatory retention; anchored to external S3 Object Lock (Compliance Mode)
- **Authoritative Writer:** Out-of-Process Audit Collector Daemon

---

## 7. SLOs, Backpressure, Circuit Breakers, and Disaster Recovery

### 7.1 Service-Level Objectives (SLOs)

| Metric Category | Target SLO | Measurement Boundary | Graceful Degradation / Recovery Strategy |
| :--- | :--- | :--- | :--- |
| **Gateway Availability** | 99.95% | HTTP 5xx rate over rolling 30 days | Multi-AZ deployment, automated health checks, rate-limiting. |
| **Task Claiming Latency** | $< 250$ ms | From `QUEUED` to `CLAIMED` | Horizontal worker auto-scaling based on queue depth. |
| **Tool Dispatch Latency** | $< 100$ ms | From decision to sandbox container execution | Pre-warmed container worker pools. |
| **Model Gateway Overhead** | $< 15$ ms | Ingress routing, residency check, token budgeting | In-memory WASM policy caches. |
| **Audit Ingestion Latency**| $< 50$ ms | From event generation to durable WAL append | Append-only local disk buffer with asynchronous S3 sync. |
| **Disaster Recovery RTO** | $\le 15$ minutes | Time to restore control plane on standby region | Automated Terraform / Kubernetes failover. |
| **Disaster Recovery RPO** | $0$ (Relational State) | Maximum committed data loss | Multi-AZ synchronous PostgreSQL replication. |
| **Audit Micro-Anchor RPO**| $\le 5$ minutes | Maximum un-anchored audit window | 5-minute micro-anchoring to S3 Object Lock (Compliance Mode). |

### 7.2 Backpressure and Circuit Breaking
1. **Adaptive Queue Concurrency Limits:** Each worker pool monitors CPU utilization, memory pressure, and event-loop lag. When CPU exceeds 80%, task polling pauses (`FOR UPDATE SKIP LOCKED` backing off exponentially).
2. **Per-Tenant Leaky Bucket Rate Limiting:** Enforced at the Ingress Gateway: maximum 100 concurrent active tasks and 500 tool executions per minute per tenant.
3. **Audit Collector Failure-Gating:** If the audit disk-spill buffer reaches 90% capacity, all state-mutating actions (tool execution, approval decisions, policy changes) **fail closed** until buffer drain is confirmed.

---

## 8. API Versioning, Evolution, and Rollback Protocol

### 8.1 API Versioning Standards
- **URI Versioning:** All public REST endpoints enforce URI version prefixes (`/v1/tasks`, `/v1/agents`).
- **Semantic Versioning:** Internal services adhere to Semantic Versioning (`MAJOR.MINOR.PATCH`).
- **Deprecation Lifecycle:** Deprecated endpoints are supported for a minimum of 6 months, emitting HTTP `Deprecation: true` and `Sunset: <date>` headers (RFC 8594).

### 8.2 Database Schema Evolution via Expand-Contract Pattern
To ensure zero-downtime deployments and safe rollbacks across distributed nodes:
1. **Phase 1 (Expand):** Add nullable columns, new tables, or dual-writing triggers via forward-compatible Alembic migrations.
2. **Phase 2 (Migrate):** Deploy updated application code that reads from both old and new columns while writing to both.
3. **Phase 3 (Backfill):** Asynchronously populate historical rows with default values.
4. **Phase 4 (Contract):** Apply `NOT NULL` constraints, drop obsolete columns, and deprecate old triggers in a final clean-up migration.

---

## 9. Architectural Decision Records (ADRs 01 through 10)

### ADR-01: Five-Plane Separation of Concerns
- **Context:** Agent platforms frequently mix orchestration logic, data storage, and external sandboxing, leading to cascading failures.
- **Decision:** Strictly decouple into Control, Orchestration, Execution, Reliability/Data, and Observability planes.
- **Consequences:** Clear architectural blast radii; enables independent scaling and security hardening.

### ADR-02: PostgreSQL 16 as the Sole Authoritative Source of Truth
- **Context:** Ephemeral stores (Redis) lack transactional consistency for state-machine transitions and approval quorums.
- **Decision:** Mandate PostgreSQL 16 with ACID transactions and Row-Level Security as the sole authoritative state store. Redis is restricted to caching and transient pub/sub.
- **Consequences:** Eliminates dual-write hazards and state drift.

### ADR-03: Zero-Trust Cryptographic Identity via SPIFFE/SPIRE & RS256 JWT
- **Context:** Sub-agents and delegated tools risk confused-deputy privilege escalation.
- **Decision:** Issue short-lived (1-hour) cryptographic tokens bound to verified SPIFFE IDs and enforce the Dual-Authorization Invariant.
- **Consequences:** Prohibits privilege escalation; requires robust JWKS key rotation.

### ADR-04: Multi-Tier Isolation Sandboxing (Process -> Bubblewrap -> gVisor)
- **Context:** Untrusted tool execution risks host system compromise.
- **Decision:** Tier 1 (subprocess) for trusted scripts; Tier 2 (Bubblewrap) for general Linux workloads; Tier 3 (gVisor) for untrusted multitenant execution. Bare Windows fails closed to Tier 1 unless hardened WSL2 profile is active.
- **Consequences:** Strong syscall isolation; prevents container breakouts.

### ADR-05: Transactional Outbox/Inbox with Monotonic Fencing Tokens
- **Context:** Asynchronous event publishing can desynchronize from database state during crashes.
- **Decision:** Persist events atomically in `public.transactional_outbox` within the same transaction as state changes. Use monotonic `fencing_token` for distributed worker coordination.
- **Consequences:** Guarantees at-least-once delivery without dual-write inconsistencies.

### ADR-06: Strict Tenant-Scoped Approvals with Atomic CAS Nonces
- **Context:** Cross-tenant approval replay and concurrent approval races.
- **Decision:** Require tenant-scoped atomic CAS updates (`WHERE tenant_id = :tenant_id AND nonce = :nonce AND status = 'ISSUED'`) with composite unique constraints `(tenant_id, nonce)`.
- **Consequences:** Permanently prevents approval replay attacks and cross-tenant nonce collision.

### ADR-07: Declarative Partitioned pgvector for Cross-Tenant Memory Isolation
- **Context:** Shared vector indices can leak confidential context across tenants during approximate nearest neighbor (ANN) graph traversal.
- **Decision:** Partition `public.memory_records` by `LIST (tenant_id)` with dedicated per-partition HNSW vector indices.
- **Consequences:** Absolute physical isolation of vector embeddings; prevents cross-tenant memory leakage.

### ADR-08: Kahn's Algorithm for Workflow DAGs with Reverse-Chronological Sagas
- **Context:** Unbounded or circular agent delegation graphs cause deadlocks and runaway cloud billing.
- **Decision:** Validate DAG acyclicity statically via Kahn's algorithm; bound tree depth to 3 and sub-agents to 8; execute saga compensations in reverse chronological order based on `public.side_effect_records`.
- **Consequences:** Deterministic workflow execution; clean failure recovery.

### ADR-09: Cryptographic Audit Chaining with 5-Minute Micro-Anchoring (WORM)
- **Context:** Regulatory compliance requires tamper-evident audit trails that even malicious database administrators cannot alter.
- **Decision:** Construct SHA-256 hash chains using RFC 8785 canonical JSON; anchor Merkle roots every 5 minutes to AWS S3 Object Lock in Compliance Mode with RFC 3161 timestamps.
- **Consequences:** Tamper-evident auditability bounded by a 5-minute pre-anchoring window; fail-closed operations on audit buffer saturation.

### ADR-10: Capability-Based Downstream Fencing Over Database Network Locks (REV11-01)
- **Context:** Holding database row locks or transactions open across arbitrary third-party external network calls exhausts database connection pools and fails when workers crash or networks partition.
- **Decision:** Prohibit database transactions across external network calls. Implement a 4-profile capability matrix: pass monotonic fencing tokens to token-aware downstreams, derive deterministic idempotency keys for idempotency-aware downstreams, enforce bounded dispatch runways (>= 5s + timeout), and transition uncertain non-idempotent failures to `UNKNOWN` requiring reconciliation.
- **Consequences:** Eliminates database starvation and deadlock hazards; safely bounds downstream side-effect risks without invalid assumptions.

---

## 10. Phased Implementation Roadmap & Gating Criteria

```mermaid
flowchart LR
    P41["Phase 4.1: Master Architecture Rev 1.2<br/>[CURRENT: REMEDIATION & HARDENING]"] --> P41_REV3
    P41_REV3["Third Independent Adversarial Review<br/>[INSPECTION & VALIDATION]"] -.-> P42
    P42["Phase 4.2: Native Relational Data Contracts<br/>[Alembic DDL: 24 Tables | STRICTLY UNAUTHORIZED]"] -.-> P43
    P43["Phase 4.3: Control & Orchestration Planes<br/>[OPA ABAC, Kahn DAG, Sagas | GATED]"] -.-> P44
    P44["Phase 4.4: Execution Plane & Sandboxes<br/>[gVisor, Bubblewrap, WSL2 Profile | GATED]"] -.-> P45
    P45["Phase 4.5: Reliability & Reconciler<br/>[Outbox, Fencing Tokens, Reconciler | GATED]"] -.-> P46
    P46["Phase 4.6: Observability & Hardening<br/>[WORM Micro-Anchoring, Eval | GATED]"]
```

### Implementation Gating Criteria
1. **Phase 4.1 (Current):** Master Architecture Revision 1.2 completed and submitted for independent adversarial review.
2. **Phase 4.2 (Gated / Strictly Unauthorized):** Authoring Alembic DDL migrations for the Canonical 24 Physical Tables. Requires formal acceptance of Revision 1.2 and explicit user authorization.
3. **Phase 4.3 (Gated):** Control Plane & Orchestration Plane implementation. Dependent upon Phase 4.2 migration completion.
4. **Phase 4.4 (Gated):** Execution Plane & Multi-Tier Sandbox integration. Requires Linux kernel / platform-specific verification.
5. **Phase 4.5 (Gated):** Reliability, Transactional Outbox, and Side-Effect Reconciler daemon.
6. **Phase 4.6 (Gated):** Observability, WORM S3 micro-anchoring, and continuous evaluation harness.

---

## 11. End-to-End Architectural Traceability Matrix

| Finding / Requirement ID | Severity | Root Vulnerability / Architectural Gap | Governed Section in Rev 1.2 | Architectural Defense & Component Specification | Relational Schema Mapping |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **ADV-40-01 / REV11-01** | **CRITICAL** | Stale worker execution of external tools after GC pause / lease loss. | Section 5.3, ADR-10 | Capability-based 4-profile execution matrix; bounded dispatch runway (>= 5s + timeout); repudiation of unsafe DB locks over HTTP; fail-closed anti-retry. | `public.task_fencing_tokens`, `public.idempotency_records`, `public.side_effect_records` |
| **ADV-40-02 / REV11-03** | **CRITICAL** | Cross-tenant approval nonce collisions and query authorization scoping. | Section 5.8, Section 6.3 #14 | Composite unique constraint `(tenant_id, nonce)`; tenant-scoped atomic CAS query; immutable RFC 8785 argument digest binding. | `public.interactive_approvals`, `public.approval_signatures` |
| **ADV-40-03 / REV11-02** | **CRITICAL** | Discrepancy between claimed "19-Entity Model" and 24 physical tables. | Section 6.1, Section 6.2, Section 6.3 | Canonical 24 Physical-Table Catalogue; 1-to-1 table definitions; 4 explicit ownership classifications; updated 24-entity ER diagram. | All 24 physical tables (`public.tenants` to `public.audit_events`) |
| **ADV-40-04** | **HIGH** | Race condition in concurrent approval nonce consumption. | Section 5.8, ADR-06 | Atomic single-query CAS update serialized by PostgreSQL row locks; subsequent callers receive deterministic 409 Conflict. | `public.interactive_approvals` |
| **ADV-40-05 / REV11-05** | **HIGH** | In-database audit tampering prior to delayed external cloud anchoring. | Section 5.12, ADR-09 | Out-of-process audit collector; durable WAL buffer with `O_SYNC`; monotonic sequence numbers; 5-min micro-anchoring to S3 Object Lock; gap detection. | `public.audit_events` |
| **ADV-40-06 / REV11-04** | **HIGH** | Windows WSL2 container sandbox host path leakage (`/mnt/c/`). | Section 5.6 | Hardened WSL2 deployment profile (`/etc/wsl.conf` with automount/interop false, `/mnt/c` unmounted, env wiped, packet filtering); trust boundary realism. | `public.tool_registrations` |
| **ADV-40-07 / REV12-02** | **HIGH** | Unhandled workflow cancellation race and cyclic DAG deadlocks. | Section 5.2, ADR-08 | Kahn's algorithm static cycle check; cancellation request vs confirmed disambiguation; cooperative ACK_CANCELLING (5s deadline); watchdog SIGTERM->SIGKILL; saga rollback. | `public.workflows`, `public.workflow_nodes`, `public.side_effect_records` |
| **ADV-40-08** | **MEDIUM** | Distributed worker host clock skew corrupting task lease deadlines. | Section 5.3 | Database-authoritative clock evaluation (`clock_timestamp()` on PostgreSQL primary); workers evaluate relative durations. | `public.tasks` |
| **ADV-40-09** | **MEDIUM** | Cross-tenant memory bleed in shared vector embeddings. | Section 5.7, ADR-07 | Declarative list partitioning by `tenant_id` for `public.memory_records`; dedicated per-partition HNSW vector indices; semantic poison filtering. | `public.memory_records` |
| **ADV-40-10** | **LOW** | False assurance of sovereign data residency from DNS/IP observation alone. | Section 5.5 | 4-tier provenance hierarchy (legal BAA/DPA -> AWS PrivateLink VPC -> TLS 1.3 SAN verification -> BGP probe). | `public.provider_deployments` |
| **REV12-01** | **HIGH** | Ambiguous ownership and entitlement for global model catalog. | Section 5.4, Section 6.3 #16 | Explicit classification of `public.provider_deployments` as `SHARED_CATALOGUE_WITH_TENANT_SPECIFIC_ENTITLEMENT`; hybrid RLS scoping. | `public.provider_deployments` |
| **REV12-03** | **HIGH** | Audit buffer vulnerability to worker crash before collector sync. | Section 5.12 | Dedicated out-of-process daemon and synchronous append-only disk-spill buffer; fail-closed behavior on buffer saturation. | `public.audit_events` |
| **REV12-04** | **MEDIUM** | Host environment variable and credential bleed into WSL2 sandbox. | Section 5.6 | Explicit environment sanitization wiping host `%PATH%`, `%USERPROFILE%`, and cloud credentials before container launch. | Execution Plane Runner |

---

## 12. Implementation Readiness & Final Governance Declaration

### 12.1 Implementation Readiness Assessment
The AgentOps 4.0 Master Architecture Specification has reached **Revision 1.2**. This revision formally resolves all structural, concurrency, isolation, and distributed systems findings identified across the first and second independent adversarial reviews.

However, in accordance with disciplined engineering governance:
$$\mathbf{VERDICT:}\quad\text{DOCUMENTATION REVISION COMPLETE — THIRD INDEPENDENT ADVERSARIAL REVIEW REQUIRED}$$

$$\mathbf{STATUS:}\quad\text{PHASE 4.2+ IMPLEMENTATION AND DATA CONTRACTS REMAIN STRICTLY GATED / NOT AUTHORIZED}$$

### 12.2 Standing Governance Invariants
1. **Architecture V3.4.10:** **FROZEN (HISTORICAL BASELINE)**. Preserved intact as baseline reference.
2. **SQL Contract Revision 1.10:** **FROZEN (HISTORICAL BASELINE)**. Preserved intact with 7 physical tables.
3. **Alembic Head:** `881bcb83d7fa` (**FROZEN**). Unexecuted migrations remain unchanged.
4. **Stage 5 Live PostgreSQL Test Harness (Port 54329):** **STRICTLY UNAUTHORIZED / STANDING HOLD**. No database connections permitted.
5. **Phase 4.2+ Data Contracts & Runtime Implementation:** **STRICTLY UNAUTHORIZED / GATED**. Dependent upon third independent review acceptance and explicit authorization.
6. **Operational Boundary:** 100% offline documentation-only execution. Zero source modifications, zero test changes, zero live executions, zero credentials accessed, and **zero Git commands** executed.

```
================================================================================
GOVERNANCE CHECK: AGENTOPS 4.0 MASTER ARCHITECTURE SPECIFICATION (REVISION 1.2)
================================================================================
PHYSICAL TABLES CANONICALIZED: 24 DISCRETE PHYSICAL TABLES (SECTION 6)
CAPABILITY-BASED FENCING: 4-PROFILE MATRIX SPECIFIED (SECTION 5.3, ADR-10)
WSL2 SANDBOX HARDENING: AUTOMOUNT / INTEROP DISABLED & ENV WIPED (SECTION 5.6)
AUDIT MICRO-ANCHORING: 5-MIN MERKLE ANCHOR TO S3 WORM WITH GAP DETECTION (SEC 5.12)
WORKFLOW CANCELLATION: COOPERATIVE ACK WITH 5S WATCHDOG KILL (SECTION 5.2)
================================================================================
NEXT ACTION: INDEPENDENT ADVERSARIAL REVIEW OF REVISION 1.2
PHASE 4.2 IMPLEMENTATION: STRICTLY NOT AUTHORIZED
================================================================================
```

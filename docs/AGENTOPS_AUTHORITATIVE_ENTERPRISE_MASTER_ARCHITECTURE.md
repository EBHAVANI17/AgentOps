# AgentOps 4.0 — Authoritative Enterprise Master Architecture Specification
## Consolidated Production Architecture Target — Day 3.1 Acceptance Hardening

> [!IMPORTANT]
> ### FORMAL GOVERNANCE STATUS: CONSOLIDATED PRODUCTION ARCHITECTURE TARGET
> - **Product Positioning:** Advanced Frontier-Grade AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure.
> - **Architecture State:** **AUTHORITATIVE MASTER ARCHITECTURE SPECIFICATION (DAY 3.1 ACCEPTANCE HARDENING — 24 NOVEMBER 2026)**. This document consolidates all accepted architectural decisions and resolves all adversarial findings. It specifies the enterprise target architecture and does **not** modify, supersede, or silently replace frozen historical baselines.
> - **Chronology & Evaluation Date:** Executed and assessed on **24 November 2026**. Sprint target completion remains **Sunday, 29 November 2026**.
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
    
    P41_12["Phase 4.1 Rev 1.2: Canonical 24-Table Architecture & Capability-Based Fencing<br/>[STATUS: CONDITIONALLY ACCEPTED — 4 Audit Findings Registered]"] --> P41_DAY2
    
    P41_DAY3["Phase 4.1 Day 3.1 (CURRENT - 24 Nov 2026): Authoritative Master Architecture<br/>[STATUS: ACCEPTANCE HARDENED | SPRINT FREEZE TARGET: 29 NOV 2026]"] -.-> P42
    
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

#### 5.3.1 Repudiation of Unsafe Database Locking, Capability Separation & Distinction Between DB CAS and External Fencing (ADV-40-01, REV11-01, ADR-10, DEF-05)
The platform explicitly repudiates holding database transactions or row-level locks open across arbitrary third-party network calls. Holding database locks across external APIs causes connection pool exhaustion, database deadlocks, and worker starvation.

**Fundamental Architectural Distinction: Database CAS vs External Downstream Fencing:**
It is critical to distinguish internal database lease fencing from external downstream side-effect fencing:
1. *Internal Database CAS Fencing:* Enforced via PostgreSQL queries verifying `fencing_token = :fencing_token AND lease_expires_at > clock_timestamp()`. This guarantees that a stale worker whose lease expired cannot mutate internal platform state, commit checkpoint records, or advance workflow execution.
2. *Downstream External Execution Hazard:* Database CAS **cannot prevent an already-dispatched external HTTP/gRPC request from executing on a third-party server**. If Worker 1 passes pre-flight checks, dispatches a payment request to an external unversioned REST API, and then suffers a 45-second network partition or GC pause, Worker 2 will legitimately claim the task lease via database CAS. However, the external API will still process Worker 1's request.
3. *Strict Separation of Reliability & Fencing Primitives (DEF-05):*
   The architecture strictly separates four distinct reliability and safety mechanisms that must never be conflated:
   - *Transactional Outbox Delivery:* Guarantees reliable, durable, at-least-once recording and publishing of events from the relational store to external message brokers. Outbox delivery **does not independently guarantee** that an external downstream system applies a side effect only once.
   - *Duplicate Prevention (Idempotency):* Guarantees that duplicate requests presenting identical idempotency keys yield identical results without executing redundant mutations at the destination.
   - *Downstream Fencing:* Guarantees that a target resource rejects stale worker generations presenting obsolete monotonic fencing tokens (`token < current_registered_token`).
   - *Distributed Saga Compensation:* Provides a semantic backward-recovery model (compensating transactions) to reverse partial workflow failures. Sagas **do not prevent duplicate execution** in-flight.
4. *Downstream Protection Boundary:* Downstream duplicate prevention **cannot be solved by database CAS alone**. It depends entirely on the downstream service's capability profile.

#### 5.3.2 Capability-Based Downstream Execution Matrix
External tool executions are classified into one of four capability profiles, each governing exact dispatch, retry, and recovery behavior:

| Downstream Capability Profile | Protocol Definition & Parameters | Pre-Flight Dispatch Verification | In-Flight Failure / Network Timeout Behavior | Recovery & Lease Takeover Rules |
| :--- | :--- | :--- | :--- | :--- |
| **Profile 1: Fencing Token Supported** | Downstream accepts monotonic fencing token and binds operation identity. | Verify runway: $t_{\text{lease\_exp}} - \text{now}() \ge 5\text{s} + t_{\text{timeout}}$. Pass `fencing_token`, tenant/operation ID, and idempotency key. | Downstream atomically evaluates token against authoritative state: rejects `token < current_token` (412 Precondition Failed); returns cached response if `token == current_token` and operation/payload matches (duplicate detection); rejects with 409 Conflict if `token == current_token` and payload differs; advances token and executes mutation if `token > current_token`. | Worker 2 claims lease, increments `fencing_token = N+1`. Stale Worker 1 is rejected with 412 by downstream. |
| **Profile 2: Idempotency Key Supported** | Downstream accepts client-generated idempotency key (e.g. Stripe, OpenAI). | Derive stable key: $\text{IdempotencyKey}$ based on logical `tool_invocation_id`. Record in `public.idempotency_records`. | On timeout or network drop, retrying worker transmits identical idempotency key. Downstream returns cached result. | Worker 2 safely retries using the identical derived key without duplicate external effect. |
| **Profile 3: Both Supported** | Downstream supports fencing token AND idempotency key. | Transmit both monotonic token and deterministic idempotency key in headers. | Maximum resilience: fencing prevents stale writes; idempotency guarantees single execution. | Worker 2 claims lease ($N+1$) and presents identical idempotency key. |
| **Profile 4: Neither Supported** | Downstream does not support tokens or idempotency (legacy REST POST, unversioned API). | Verify runway $\ge 5\text{s} + t_{\text{timeout}}$. Insert `public.side_effect_records` with `side_effect_status = 'PENDING'`. | On timeout or network error, transition `side_effect_status = 'UNKNOWN'`. **Automatic retry is strictly prohibited.** | Worker 2 **CANNOT** re-execute tool. Task enters `AWAITING_RECONCILIATION`. Requires webhook probe or human operator. |

**Detailed Profile 1 Downstream Atomic Protocol Specification (DAY5-CC-07, ADR-10):**
A downstream service supporting Profile 1 fencing must atomically evaluate and bind five distinct protocol elements in strict sequential order:
1. *Tenant and Resource Scope Authentication:* The operation must be bound to the authenticated `tenant_id` and target resource identifier validated via the caller's cryptographically signed SPIFFE JWT SVID.
2. *Authenticated Idempotency Lookup (Prior to Fencing Check):* Downstream looks up the idempotency record by `(tenant_id, idempotency_key)`. If an existing committed record matches the RFC 8785 canonical payload digest, downstream immediately returns the cached result without evaluating fencing tokens. This eliminates the subtle replay hazard where subsequent worker turns advance the token while replaying an already-committed idempotent call.
3. *Payload Digest Verification & Conflict Detection:* If an idempotency record exists with an identical key but a mismatched payload hash, downstream rejects the request immediately with `409 Conflict`.
4. *Fencing-Token Authority & Monotonic Advancement:* If no matching idempotency record exists (genuinely new operation):
   - *Token Authority Check:* Downstream verifies that the supplied `fencing_token` is legitimately signed in the caller's SPIFFE JWT claim by the platform authority binding `(tenant_id, task_id, fencing_token)`. Callers cannot advance or forge arbitrary token numbers.
   - *Monotonic Token Check:* If `fencing_token <= current_registered_token`, downstream rejects the call with `412 Precondition Failed` (stale worker generation).
   - *Atomic Reservation & In-Flight Transition:* If `fencing_token > current_registered_token`, downstream atomically creates an `idempotency_records` reservation with `status = 'IN_FLIGHT'`, `lease_expires_at = CLOCK_TIMESTAMP() + INTERVAL '30 seconds'`, and updates `current_registered_token = fencing_token` in a single transaction before dispatching the mutation.
5. *External Side Effects, Lost Responses & Recovery (DAY5-CC-07):*
   - *Non-Atomic Boundary:* A local database reservation cannot make an external third-party HTTP call (e.g. payment gateway, email provider) atomic with the database state. If the external operation succeeds but the network connection drops or times out before receiving the response, the outcome is uncertain.
   - *Mandatory UNKNOWN State:* Under no circumstances is the operation blindly retried. The invocation state transitions to `side_effect_status = 'UNKNOWN'`, and `public.tasks.recovery_state` transitions to `RECONCILIATION_REQUIRED` (`AWAITING_RECONCILIATION`). Automated worker re-claims are locked out.
   - *Reconciliation Probe Daemon:* A dedicated `SideEffectReconciler` daemon probes the external target using the external transaction correlation ID (`side_effect_records.external_transaction_id`) to ascertain whether the downstream mutation succeeded before any recovery, retry, or compensation is permitted.
   - *Multi-Tier Idempotency, Durable Operation Identity & Anti-Replay Architecture (DAY6-CC-07, DAY6.2-CC-07, DEF-02, DEF-03, DEF-04):*
     1. *Complete Concurrent Idempotency Protocol & Status Evaluation (DEF-02):*
        When concurrent or duplicate requests arrive for a tenant-scoped operation, the platform does not issue indiscriminate 409 conflicts. Instead, it evaluates the request against Table 12 (`public.side_effect_records`) and `public.idempotency_records` according to the formal protocol:

        | Request Situation | Matching Condition in Table 12 | Authoritative Platform Response & Action | HTTP Status Code |
        | :--- | :--- | :--- | :--- |
        | **Same operation, same payload, already committed** | `client_operation_id` matches, `canonical_argument_hash` matches, `side_effect_status = 'COMMITTED'` | Return existing cached result payload from Table 12 / `idempotency_records`. Zero redundant downstream dispatch. | `HTTP 200 OK` (with header `X-AgentOps-Idempotent-Replay: true`) |
        | **Same operation, same payload, still in-flight** | `client_operation_id` matches, `canonical_argument_hash` matches, `side_effect_status = 'PENDING'` | Operation is currently executing under another worker. Return pending status with pollable status URL and estimated retry-after. | `HTTP 202 Accepted` (`status: PENDING`, `Retry-After: 5`) |
        | **Same operation, different payload** | `client_operation_id` matches, `canonical_argument_hash` differs | Parameter mutation conflict. Operation ID reuse with different arguments is strictly prohibited. | `HTTP 409 Conflict` (RFC 7807 `IDEMPOTENCY_PAYLOAD_MISMATCH`) |
        | **Genuinely new operation, valid request** | `client_operation_id` does NOT exist in Table 12 | Atomically reserve operation in Table 12, commit reservation transaction, and dispatch external request. | `HTTP 200 OK` / `201 Created` (upon execution) |
        | **Unknown downstream outcome** | `client_operation_id` matches, `side_effect_status = 'UNKNOWN'` | Task is held in `AWAITING_RECONCILIATION`. Reconcile via provider query; never blindly replay. | `HTTP 409 Conflict` (RFC 7807 `OPERATION_AWAITING_RECONCILIATION`) |

     2. *Strict 5-Step Non-Holding Reservation Transaction Boundary & Terminal State Machine (DEF-02, D63-02, D63-03):*
        To eliminate connection pool exhaustion and prevent catastrophic database deadlocks during third-party API latency spikes, **database transactions and row locks are NEVER held open across external HTTP/gRPC execution**. The execution engine strictly enforces the five-step boundary with rigorous terminal state classifications:
        - **Step 1 (Atomic Reservation):** Open a short, isolated database transaction. Insert the pending reservation into Table 12 (`public.side_effect_records`) with `(tenant_id, client_operation_id, business_operation_key, tool_invocation_id, canonical_argument_hash, side_effect_status = 'PENDING', dispatched_at = CLOCK_TIMESTAMP())`.
          - *Transport Collision Check:* If `(tenant_id, client_operation_id)` already exists, PostgreSQL throws unique constraint violation `23505`; the transaction rolls back, and the engine executes the duplicate transport protocol in the table above.
          - *Business Collision Check (D63-03):* If `business_operation_key` is supplied and already exists in Table 12 in `PENDING` or `COMMITTED` status, partial unique index `idx_side_effects_business_op` throws `23505`; the transaction rolls back, and the request is rejected with `HTTP 409 Conflict` (`BUSINESS_OPERATION_ALREADY_EXISTS`), preventing semantic duplicate actions under fresh transport IDs.
        - **Step 2 (Commit Reservation Immediately):** **Commit the transaction immediately.** The database connection is released back to the connection pool before any external network activity begins.
        - **Step 3 (External Dispatch):** Dispatch the HTTP/gRPC request to the third-party downstream tool provider using the configured timeout $t_{\text{timeout}}$ and passing the appropriate idempotency / fencing tokens.
        - **Step 4 (Persist Definitive Outcome — D63-02):**
          - *Definitive Success (`COMMITTED`):* Upon receiving definitive external confirmation of state mutation (HTTP 200 OK, 201 Created, 204 No Content with positive confirmation), open a new short database transaction. Update Table 12 to `side_effect_status = 'COMMITTED'`, store the response digest and payload in `downstream_response`, and commit immediately.
          - *Definitive Rejection (`REJECTED`):* Upon receiving definitive external rejection confirming zero state mutation (HTTP 400 Bad Request / syntax validation failure, 401 Unauthorized, 403 Forbidden, 404 Not Found on target resource, 422 Unprocessable Entity), open a new short database transaction. Update Table 12 to `side_effect_status = 'REJECTED'`, store the rejection error in `downstream_response`, and commit immediately. Automated retries are permanently halted; the agent plan receives the rejection error directly.
          - *Rate Limiting (HTTP 429):* The request was rejected at provider ingress prior to execution. Table 12 transitions to `side_effect_status = 'REJECTED'` with backoff telemetry; this is **NEVER** classified as `COMMITTED`.
          - *Downstream Conflict (HTTP 409):* Inspect provider response body. If the provider indicates duplicate replay of an existing successful mutation, record as `COMMITTED`. If the provider indicates a business conflict or state machine rejection, record as `REJECTED`.
          - *Strict Invariant:* Under no circumstances is receipt of a 4xx response inferred as `COMMITTED`.
        - **Step 5 (Reconcile Uncertain Outcomes — `UNKNOWN`):** If a network timeout, dropped TCP socket, connection reset, HTTP 500/502/503/504 gateway error, or malformed/unparseable response occurs during Step 3, the outcome is uncertain (cannot determine whether provider processed mutation before socket termination). Open a new short database transaction, update Table 12 to `side_effect_status = 'UNKNOWN'`, transition `public.tasks.task_execution_state = 'AWAITING_RECONCILIATION'`, and commit immediately. **Automated worker retries are strictly barred.**

     3. *Provider Reconciliation Contracts & Capability Matrix (DEF-03, D63-04):*
        The platform explicitly repudiates assumptions that arbitrary third-party providers support universal idempotency-key querying. Downstream reconciliation capabilities are documented per provider and API version:

        | Downstream Provider & API Version | Supported Lookup Mechanism | Key Retention Window | Authoritative Query Supported? | Indeterminate / Timeout Behavior |
        | :--- | :--- | :--- | :---: | :--- |
        | **Stripe API (v2024-06-20+)** | Primary resource lookup by `external_transaction_id` (e.g. `ch_...`, `pi_...`). Metadata search for specific resources. Arbitrary idempotency-key search across all endpoints is **not supported**. | 24 Hours | YES (for specific resource IDs) | If no transaction ID was captured, probe resource list by client metadata; if inconclusive, fail closed to Channel D (manual SRE). |
        | **AWS Services (v2012-08-10)** | Service-specific `ClientRequestToken` (e.g. EC2 `RunInstances`, SQS `SendMessageBatch`). Describe calls with client tokens. | Bounded (typically 24h) | YES (service-specific) | If service does not support token query, fail closed to Channel D. |
        | **OpenAI / Anthropic APIs** | Supports `Idempotency-Key` header on dispatch for in-flight deduplication. Independent query endpoint by key alone is **not supported**. | In-flight / ephemeral | NO (dispatch deduplication only) | Cannot query past completion by key. Fail closed to Channel D (SRE manual inspection of model usage logs). |
        | **Legacy / Unversioned REST (Profile 4)** | Neither tokens nor idempotency keys supported. | None | NO | Strictly fail-closed to Channel D. Task held in `AWAITING_RECONCILIATION`. Zero blind retries. |

        *Reconciliation Hierarchy:*
        - *Channel A (External Transaction ID):* Used if an external transaction reference was captured in transport headers or stream chunks.
        - *Channel B (Provider Idempotency Key):* Used **only** when the provider's official API version documents querying transaction history by client `Idempotency-Key`.
        - *Channel C (Stable Platform Logical Operation Reference):* Used when the provider supports querying operations by external correlation identifier or client order ID.
        - *Channel D (Manual SRE Escalation - Fail Closed):* Where no verified, authoritative lookup mechanism exists, or if queries return ambiguous results, the operation **strictly remains in `side_effect_status = 'UNKNOWN'`** with `public.tasks.task_execution_state = 'AWAITING_RECONCILIATION'`. The reconciler alerts the SRE team via PagerDuty for manual out-of-band resolution. **Zero blind retries.**

     4. *Trusted Ingress Identity, Ingress Timestamp Provenance & Business Keys (DEF-04, D63-03):*
        - *Authoritative Ingress Timestamp Provenance:* The request arrival timestamp $t_{\text{ingress}}$ is stamped strictly by the trusted edge API Gateway / Ingress Envoy proxy upon receiving the HTTP transport frame:
          $$t_{\text{ingress}} = \text{gateway\_arrival\_wall\_clock}()$$
          Caller-supplied timestamps in HTTP headers (`X-Request-Timestamp`) or JSON bodies are **strictly untrusted client telemetry**. The platform never relies on caller timestamps for ingress verification or replay protection.
        - *Request Authentication & Integrity:* Ingress requests must present a valid, cryptographically verified RS256 JWT or SPIFFE mTLS certificate. The gateway validates that the caller has active entitlement for `tenant_id` and authorized scope for the requested tool operation.
        - *Transport-Level vs Business-Level Identity (D63-03):*
          - *Transport-Level Identity (`client_operation_id`):* Scoped to `(tenant_id, client_operation_id)`. Deduplicates network retries, transport-level duplicate requests, and gateway resubmissions.
          - *Domain Business-Operation Identity (`business_operation_key`):* For tools that execute irreversible mutations or financial transactions (e.g. payments, bookings, account creation), the domain schema mandates an explicit business key:
            `business_operation_key = sha256(tenant_id || ":" || tool_name || ":" || domain_business_ref)`
            Table 12 enforces uniqueness via partial index `idx_side_effects_business_op`. Submitting a new `client_operation_id` for the same underlying business action is rejected with `HTTP 409 Conflict`, preventing business-level replays.
          - *Limits & Anti-Pattern Repudiation:* Universal business deduplication is explicitly disclaimed. Non-mutating read queries, search queries, or general model interactions do NOT require a business key. Only domain-annotated mutating tools (`x-agentops-business-key: true`) enforce business-level deduplication.
        - *The gateway enforces $|t_{\text{ingress}} - t_{\text{gateway\_clock}}| \le 5\text{s}$ (NTP synchronized) to prevent internal gateway queuing delays from skewing ingress records.*

     5. *Tier 1 — Active Response Cache (24 to 72 Hours):* Full response payload is cached in `public.idempotency_records`. Matching incoming calls within this horizon return cached results immediately (<10ms).
     6. *Tier 2 — Compact Tombstone Retention (30 to 90 Days):* When the full payload cache expires, response bodies are purged to reclaim storage, but compact tombstone records `(tenant_id, idempotency_key, canonical_argument_hash, executed_at, terminal_status)` are retained in `public.idempotency_records`. If a delayed duplicate arrives within 30-90 days, the tombstone is matched and downstream returns `HTTP 410 Gone` with RFC 7807 detail ("Operation was previously executed but payload has aged out. Re-execution is barred. Contact operations for reconciliation.").
     7. *Tier 3 — Permanent Business Ledger & Durable Operation Identity (`public.side_effect_records`):*
        - Every operation is bound to a durable `(tenant_id, client_operation_id)` with composite unique constraint `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)` in Table 12.
        - Table 12 stores `(tenant_id, tool_invocation_id, client_operation_id, external_transaction_id, idempotency_key, executed_at, downstream_response)` **permanently** (never dropped or pruned by tombstone expiration).
        - *Privacy, GDPR & Archival Requirements:* To comply with GDPR/CCPA right-to-be-forgotten, sensitive PII payloads in `downstream_response` are scrubbed or encrypted with tenant-specific keys, while relational references `(tenant_id, client_operation_id, external_transaction_id, executed_at, canonical_argument_hash)` are preserved indefinitely. Cold storage archival preserves foreign keys and cryptographic digests.
   - *Fencing Authority & Local State Enforcement:* While a cryptographically signed SPIFFE JWT verifies that the token was minted by the authoritative platform controller and binds `(tenant_id, task_id, fencing_token)`, the downstream service **MUST** maintain local authoritative state: `current_registered_token BIGINT NOT NULL DEFAULT 0` bound to the target resource. A valid signature alone cannot bypass the downstream service's local monotonic comparison (`fencing_token > current_registered_token`).
   - *Crash During Reservation:* If a worker crashes while holding an `IN_FLIGHT` reservation, the reservation lease expires (`lease_expires_at < CLOCK_TIMESTAMP()`). Resuming workers detect the expired lease and transition the invocation to `UNKNOWN` / `AWAITING_RECONCILIATION` to probe external state before executing.

#### 5.3.3 Task-Level vs Invocation-Level State, Recovery Protocol & Atomic Claim CTE (AUDIT3-01, ADR-11)
To prevent worker thrashing and duplicate execution during workflow resumption, the platform strictly separates **task-level aggregate lifecycle state** from **individual tool invocation side-effect records**:

**1. Task-Level States (`public.tasks`):**
- `task_execution_state`: `QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`.
- `recovery_state`: `CLEAN_START` (new task), `RESUMING_IN_FLIGHT` (rehydrating post-crash without uncertain side effects), `RECONCILIATION_REQUIRED` (uncertain side effect present; automated claims locked).
- `side_effect_status`: `NOT_STARTED` (fresh), `IN_PROGRESS` (active turn executing), `COMMITTED` (at least one invocation completed), `UNKNOWN` (uncertain outcome), `COMPENSATED` (rolled back).

**2. Invocation-Level States (`public.side_effect_records` & `public.tool_invocations`):**
Tracked per discrete `tool_invocation_id`: `NOT_STARTED`, `PENDING`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`.

**Task Recovery & Partial Execution Claim Protocol:**
Consider a task executing a multi-step workflow:
1. In Turn 1, Tool Invocation A executes and successfully commits an external side effect (`COMMITTED` in `public.side_effect_records`).
2. Turn 1 checkpoint is durably written to `public.task_checkpoints`.
3. Worker 1 crashes before dispatching Tool Invocation B.
4. When Worker 1's heartbeat lease expires, the task-level state is `COMMITTED`. Under a simplistic `side_effect_status = 'NOT_STARTED'` predicate, this task would be permanently stranded.
5. *Resolution:* The supervisor/lease monitor inspects the task. Because all completed invocations are `COMMITTED` and zero invocations are `PENDING` or `UNKNOWN`, the task transitions to `task_execution_state = 'QUEUED'` with `recovery_state = 'RESUMING_IN_FLIGHT'` and `side_effect_status = 'COMMITTED'`.
6. When Worker 2 claims the task under the `RESUMING_IN_FLIGHT` predicate:
   - Worker 2 rehydrates the agent context from the latest durable checkpoint in `public.task_checkpoints`.
   - Worker 2 queries `public.side_effect_records` for all invocations linked to `task_id`.
   - Tool Invocation A is identified as `COMMITTED`; its cached response is injected directly into memory.
   - **Tool Invocation A is NEVER re-executed**.
   - Execution resumes directly at Tool Invocation B.
7. *Fail-Closed Boundary:* If any invocation was in `PENDING` or `UNKNOWN` when the lease expired, the task transitions to `task_execution_state = 'AWAITING_RECONCILIATION'` and `recovery_state = 'RECONCILIATION_REQUIRED'`. It is strictly excluded from automated worker claims until reconciled.

| `TaskExecutionState` | `RecoveryState` | `SideEffectStatus` | Eligible for Worker Claim? | Claim Transition & Action on Worker Claim |
| :--- | :--- | :--- | :---: | :--- |
| `QUEUED` | `CLEAN_START` | `NOT_STARTED` | **YES** | Normal first claim. Transitions to `CLAIMED`; increments fencing token; sets 30s lease. |
| `QUEUED` | `RESUMING_IN_FLIGHT` | `COMMITTED` | **YES** | Clean resume claim. Transitions to `CLAIMED`; increments fencing token; loads checkpoint; skips committed tool calls. |
| `CLAIMED` / `RUNNING` | Any | Any | **NO (If lease active)**<br/>**YES (If lease expired & clean)** | If lease expires cleanly without UNKNOWN/PENDING tools, resets to `QUEUED` (`RESUMING_IN_FLIGHT`). |
| `RUNNING` | Any | `PENDING` | **NO (If lease active)**<br/>**NO (If lease expired)** | Lease expired during in-flight tool. Watchdog transitions task to `AWAITING_RECONCILIATION` (`RECONCILIATION_REQUIRED`). Excluded from claims. |
| `AWAITING_APPROVAL` | Any | Any | **NO** | Blocked until approval quorum decision commits. |
| `AWAITING_RECONCILIATION`| `RECONCILIATION_REQUIRED`| `UNKNOWN` | **STRICTLY NO** | **Excluded from automated worker claims.** Requires background reconciler probe or human operator. |
| `COMPLETED` / `FAILED` | Any | Any | **STRICTLY NO** | Terminal state; read-only record. |
| Any | Any | Any (`REQUESTED`) | **NO (Normal Claim)**<br/>**YES (Watchdog Only)** | Watchdog worker claims task to issue cancellation kill cascade. |

**Atomic Worker-Claim & Monotonic Fencing Generation CTE:**
The query atomically handles both clean starts and valid workflow resumptions, incrementing `public.task_fencing_tokens.current_token = current_token + 1`:
```sql
WITH claimed_task AS (
    SELECT id, tenant_id, recovery_state FROM public.tasks
    WHERE tenant_id = :tenant_id
      AND (
          task_execution_state = 'QUEUED'
          OR (task_execution_state IN ('CLAIMED', 'RUNNING') AND lease_expires_at < clock_timestamp())
      )
      AND (
          (recovery_state = 'CLEAN_START' AND side_effect_status = 'NOT_STARTED')
          OR
          (recovery_state = 'RESUMING_IN_FLIGHT' AND side_effect_status = 'COMMITTED')
      )
      AND cancellation_state = 'NONE'
    ORDER BY priority DESC, created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED
),
advanced_token AS (
    INSERT INTO public.task_fencing_tokens (tenant_id, task_id, current_token, updated_at)
    SELECT tenant_id, id, 1, clock_timestamp() FROM claimed_task
    ON CONFLICT (tenant_id, task_id) DO UPDATE
    SET current_token = public.task_fencing_tokens.current_token + 1,
        updated_at = clock_timestamp()
    RETURNING tenant_id, task_id, current_token
)
UPDATE public.tasks t
SET worker_id = :worker_id,
    claimed_at = clock_timestamp(),
    lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
    fencing_token = a.current_token,
    attempt_count = t.attempt_count + 1,
    task_execution_state = 'CLAIMED'
FROM advanced_token a
WHERE t.tenant_id = a.tenant_id AND t.id = a.task_id
RETURNING t.id, t.fencing_token, t.attempt_count, t.recovery_state, t.lease_expires_at;
```

**Subsequent State Mutation & Comprehensive Fenced CAS Updates (DAY6.2-CC-06):**
All subsequent worker operations (heartbeat extensions, state transitions, failure recording, cancellation confirmation, and task completion) must verify lease ownership and fencing generation via Compare-And-Swap (CAS):

```sql
-- 1. Heartbeat Extension CAS:
UPDATE public.tasks
SET lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();

-- 2. Transition from CLAIMED to RUNNING:
UPDATE public.tasks
SET task_execution_state = 'RUNNING',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();

-- 3. Task Completion CAS:
UPDATE public.tasks
SET task_execution_state = 'COMPLETED',
    completed_at = clock_timestamp(),
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();

-- 4. Failure Recording CAS:
UPDATE public.tasks
SET task_execution_state = 'FAILED',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();

-- 5. Cancellation Confirmation CAS:
UPDATE public.tasks
SET cancellation_state = 'CONFIRMED',
    task_execution_state = 'CANCELLED',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id;
```

*Preemption Invariant:* If any CAS update returns 0 affected rows, the worker immediately recognizes that its lease expired or a newer worker generation was allocated. The worker must immediately abort tool execution and discard local state.
*Downstream Side-Effect Boundary:* Fencing tokens within PostgreSQL protect internal database state; downstream external side-effect fencing relies on the 4 capability profiles established in Section 5.3.2.

**Complete Transactional Outbox State Mutation & Lease Ownership CAS Predicates (DEF-06):**
In Table 22 (`public.transactional_outbox`), every claim-owned mutation executed by a publisher daemon must bind the complete ownership predicate:
`created_at = :created_at AND tenant_id = :tenant_id AND id = :id AND claimed_by = :publisher_id AND lease_generation = :lease_generation AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID AND lease_expires_at > clock_timestamp()`.

```sql
-- 1. Outbox Heartbeat Extension CAS:
UPDATE public.transactional_outbox
SET lease_expires_at = clock_timestamp() + INTERVAL '30 seconds'
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND claimed_by = :publisher_id
  AND lease_generation = :lease_generation
  AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID
  AND lease_expires_at > clock_timestamp()
  AND published = FALSE;

-- 2. Outbox Successful Completion CAS:
UPDATE public.transactional_outbox
SET published = TRUE,
    published_at = clock_timestamp()
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND claimed_by = :publisher_id
  AND lease_generation = :lease_generation
  AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID
  AND lease_expires_at > clock_timestamp()
  AND published = FALSE;

-- 3. Outbox Transient Failure & Exponential Retry Scheduling CAS:
UPDATE public.transactional_outbox
SET publish_attempts = publish_attempts + 1,
    next_attempt_at = clock_timestamp() + (INTERVAL '1 second' * POWER(2, LEAST(publish_attempts + 1, 6))) + (random() * INTERVAL '1 second'),
    claimed_by = NULL,
    lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
    lease_expires_at = NULL,
    last_error = :error_detail
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND claimed_by = :publisher_id
  AND lease_generation = :lease_generation
  AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID
  AND lease_expires_at > clock_timestamp();

-- 4. Outbox Poison-Message Quarantine CAS (After 5 Consecutive Failures):
UPDATE public.transactional_outbox
SET is_poison = TRUE,
    dead_lettered_at = clock_timestamp(),
    claimed_by = NULL,
    lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
    lease_expires_at = NULL,
    last_error = 'Quarantined to dead-letter: ' || :error_detail
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND claimed_by = :publisher_id
  AND lease_generation = :lease_generation
  AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID
  AND lease_expires_at > clock_timestamp()
  AND publish_attempts >= 5;

-- 5. Outbox Administrative Redrive Query with Concurrency & Active-Lease Safeguards (DEF-06, D63-05):
-- Requires: (1) is_poison = TRUE, (2) no active lease (expired or null), (3) atomic CAS, (4) immutable audit record.
UPDATE public.transactional_outbox
SET is_poison = FALSE,
    publish_attempts = 0,
    claimed_by = NULL,
    lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
    lease_expires_at = NULL,
    next_attempt_at = clock_timestamp(),
    last_error = 'Administratively redriven by operator ' || :admin_principal_id || ' at ' || clock_timestamp()::text || '. Reason: ' || :redrive_reason
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND is_poison = TRUE
  AND (lease_expires_at IS NULL OR lease_expires_at < clock_timestamp());```

#### 5.3.4 Logical Invocation Identity vs Execution Attempt Identity (AUDIT3-02, ADR-12)
The runtime strictly separates logical tool invocations from physical execution attempts across three distinct identifier layers:
1. `task_id UUID`: Identifies the parent agent task.
2. `tool_invocation_id UUID`: Identifies the discrete, logical tool call decided by the agent's planning loop. This identity is **stable across retries** of that specific call.
3. `attempt_id UUID`: Identifies a single physical execution attempt of that logical invocation. Retries generate new `attempt_id` records while retaining the original `tool_invocation_id`.

**Versioned Canonical RFC 8785 (JCS) Idempotency Key Preimage:**
To prevent delimiter injection attacks (e.g. colon characters embedded in tenant or tool names) and serialization key-ordering discrepancies, the idempotency key preimage is structured as a versioned canonical JSON object serialized strictly via RFC 8785 (JSON Canonicalization Scheme - JCS):

```json
{
  "schema_version": "agentops.idempotency.v1",
  "tenant_id": "018f6c4a-8d7b-7b2a-b6e8-23c4a6e89001",
  "task_id": "018f6c4a-8d7b-7b2a-b6e8-23c4a6e89002",
  "tool_name": "execute_payment_transfer",
  "tool_version": "1.4.0",
  "tool_invocation_id": "018f6c4a-8d7b-7b2a-b6e8-23c4a6e89003",
  "normalized_arguments": {
    "account_id": "acc_9921",
    "amount_cents": 50000,
    "currency": "USD"
  }
}
```

$$\text{IdempotencyKey} = \text{sha256}(\text{UTF8}(\text{JCS}(\text{preimage\_object})))$$

- **Schema-Governed Field-Specific Argument Normalization:**
  Blanket string whitespace trimming and blanket Unicode NFC normalization are **strictly prohibited** because they can alter valid business data (e.g. passwords, code blocks, literal search strings, regular expressions, formatted documents). Normalization is governed strictly by tool parameter schema annotations:
  1. *Schema Validation & Default Injection:* Inbound arguments are validated against the tool's JSON Schema; explicit default values are injected into missing optional fields to ensure deterministic serialization.
  2. *Field-Specific Trimming:* Whitespace trimming is applied **only to string fields explicitly annotated** with `x-agentops-normalize: "trim"` (e.g. customer identifiers, email addresses, currency codes). Fields without this annotation preserve all whitespace verbatim.
  3. *Field-Specific Unicode Normalization:* Unicode NFC normalization is applied **only to text fields explicitly annotated** with `x-agentops-unicode: "nfc"`. Binary representations, cryptographic hashes, and verbatim strings remain un-normalized.
  4. *Single Effective Representation for Policy & Dispatch:* Authorization policy evaluation (OPA/ABAC) and downstream dispatch MUST evaluate and transmit the **exact same validated, normalized argument representation** (`effective_arguments`). No transformations occur between policy check and dispatch.
- **RFC 8785 (JCS) Serialization Constraints:**
  1. *Acyclic Tree Structure:* Input data must form an acyclic JSON tree (circular references are strictly rejected with `400 Bad Request`).
  2. *IEEE 754 Number Representation:* Numbers must strictly adhere to IEEE 754 float64 rules. `NaN`, `+Infinity`, and `-Infinity` are strictly prohibited (rejected with `400 Bad Request`). Integers are represented without a decimal point; floating-point values follow ECMAScript canonical number format without trailing zeros or unneeded exponent notation.
  3. *Lexicographical Key Sorting:* Dictionary keys are sorted lexicographically by UTF-16 code units.
  4. *Canonical UTF-8 Encoding:* The serialized JSON string is encoded to UTF-8 without byte order marks (BOM) or whitespace between structural tokens.
- **Retry Semantics:** If an execution attempt times out or fails with a retryable network error, the retry maintains the identical `tool_invocation_id` and therefore generates the **identical external idempotency key**, ensuring downstream deduplication.
- **Changed Arguments / Changed Tools:** If an agent decides in turn $N$ to execute the same tool with different arguments, the planning engine issues a **new logical `tool_invocation_id`**, ensuring discrete idempotency scopes.
- **Downstream Provider Retention Expiry & Compensation Rules:** Idempotency keys are recorded in `public.idempotency_records` with a local TTL of 72 hours. However, external payment/downstream providers often enforce shorter idempotency retention windows (e.g. 24 hours for Stripe). If an attempt or reconciliation is initiated after the downstream provider's retention window has elapsed, automated replay is **strictly prohibited**. The task transitions to `AWAITING_RECONCILIATION` with `side_effect_status = 'UNKNOWN'`. Recovery requires explicit manual business reconciliation or an explicit compensating transaction.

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

### 5.6 Domain 6: Tool Sandboxing, Workload Trust Profiles & Hardware Isolation

#### 5.6.1 Workload Trust Profiles, GPU Driver Boundaries & Hardware Isolation (AUDIT3-04, ADR-04)
The platform establishes four explicit workload trust profiles. To prevent architectural ambiguity, the exact boundaries, limitations, and device interfaces of sandboxing and hardware virtualization technologies are explicitly defined:

**1. Bubblewrap Isolation Scope & cgroup Management:**
Bubblewrap (`bwrap`) provides unprivileged user namespace isolation (`CLONE_NEWUSER`, `CLONE_NEWNS`, `CLONE_NEWNET`, `CLONE_NEWIPC`, `CLONE_NEWPID`), filesystem chroot/pivot_root containment, and seccomp syscall filtering. **Bubblewrap does NOT independently configure or enforce cgroup resource limits.** Complete resource management (memory max, CPU quota, PID limits, blkio) must be configured and owned by an external host supervisor (systemd transient scope or dedicated cgroup v2 daemon) prior to executing `bwrap`.

**2. NVIDIA Device Node Exposure & Host-Driver Attack Surface:**
CUDA acceleration in Profile B cannot function with `/dev/nvidia0` alone. It requires exposing multiple host character device nodes:
- `/dev/nvidia0` (discrete GPU device compute context)
- `/dev/nvidiactl` (global driver control ioctl interface)
- `/dev/nvidia-uvm` & `/dev/nvidia-uvm-tools` (Unified Virtual Memory management)
Exposing these character devices grants the sandboxed process direct ioctl access to the proprietary host NVIDIA kernel module (`nvidia.ko`). This creates an inescapable host-kernel attack surface that cannot be virtualized by namespaces.

**3. Model Provenance vs Execution Safety:**
A cryptographic signature on model weights proves **artifact authenticity and tamper-resistance at rest** (guaranteeing weights originated from an authorized platform publisher). It provides **zero guarantee of binary execution safety or memory safety**. If the underlying C++/CUDA runtime (PyTorch, libtorch, ONNX) suffers from memory-corruption vulnerabilities, signed model weights do not prevent code execution exploits. Therefore, Profile B strictly prohibits user-supplied native code.

**4. Threat Differentiation in Confidential Compute Technologies:**
Hardware-level confidential computing technologies address distinct threat vectors and are **NOT interchangeable**:
- *AMD SEV-SNP (Secure Encrypted Virtualization-Secure Nested Paging):* Protects CPU VM memory and CPU register state against a compromised host hypervisor. It does NOT virtualize or protect host GPU driver ioctls unless paired with AMD ROCm confidential compute.
- *Intel TDX (Trust Domain Extensions):* Provides hardware-isolated VM Trust Domains for CPU workloads; protects guest memory from hypervisor inspection.
- *NVIDIA Confidential Computing (Hopper H100+ Architecture):* Provides hardware-enforced PCIe bus encryption and GPU memory encryption, authenticating the GPU directly to the CPU confidential computing TEE.
Hardware isolation guarantees require dedicated, platform-specific hardware attestation and validation.

| Workload Trust Profile | Target Workload Types | Isolation Boundary & Runtime Technology | Host Kernel & Device Access | Network & Secret Isolation | Hardened Security Boundaries & Enforcement |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Profile A: Untrusted CPU Workloads** | Arbitrary Python, JS, Bash, SQL code generated by LLMs. | **Tier 3: gVisor (`runsc`)** userspace micro-container. | Virtualized userspace kernel; host syscalls intercepted; zero host `/dev` access. | Dedicated veth bridge; RFC 1918/3927 dropped; host env wiped. | Syscall outside gVisor whitelist killed with SIGSYS. |
| **Profile B: Trusted GPU Workloads** | Pre-approved, static internal embedding models, computer vision, local inference. | **Tier 2: Hardened Bubblewrap (`bwrap`)** + external cgroup v2 supervisor. | Direct host kernel via namespaces; external cgroup memory/CPU limits; explicit minimal device mounts (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`). | Network access **completely revoked** (`--unshare-net`); host env wiped. | **Hardening Invariants:**<br/>1. Static allowlisted host binary (compiled without user-supplied native code).<br/>2. Verified model artifacts and SHA-256 weights signed by platform trust key.<br/>3. Dual admin authorization required.<br/>4. Dedicated physical host deployment or verified hardware confidential computing enclaves (AMD SEV-SNP, Intel TDX, NVIDIA CC) for high-assurance tenants. |
| **Profile C: Untrusted GPU Workloads** | Arbitrary unverified user-supplied code requesting GPU / CUDA acceleration. | **UNSUPPORTED / REJECTED** | N/A (Cannot safely isolate host GPU drivers against kernel exploits without hardware virtualization). | N/A | **FAILS CLOSED:** Immediately rejected with `403 Forbidden (UNTRUSTED_GPU_PROHIBITED)`. |
| **Profile D: Unsupported Hardware Combinations** | Bare-metal Windows without WSL2, custom ASICs, TPU direct access. | **UNSUPPORTED / REJECTED** | N/A | N/A | **FAILS CLOSED:** Rejected with `400 Bad Request (UNSUPPORTED_HARDWARE_PROFILE)`. |

#### 5.6.2 Hardened WSL2 Sandbox Deployment Profile (ADV-40-06, REV11-04, REV12-04)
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

#### 5.12.1 Nine-Step Audit Durability, Full-Object Checksum & WAL Recycling Protocol (AUDIT3-03, ADR-09)
The platform establishes an ordered, 9-step audit log durability and recycling lifecycle. Local disk WAL segments may be recycled if and only if an immutable anchor receipt is fully verified and persisted locally.

**Rejection of S3 ETags for Multipart Uploads:**
S3 ETags for multipart uploads are composite MD5 hashes (`md5-part1...-N`), not full-object content hashes, and do not prove WORM retention. The audit architecture mandates full-object SHA-256 verification via `x-amz-checksum-sha256` calculated across the entire concatenated payload. S3 ETags are strictly discarded as cryptographic proof.

```mermaid
flowchart TD
    STEP1["1. Seal WAL Segment & Compute Full-Object SHA-256 Digest"] --> STEP2["2. Upload Segment to AWS S3 Object Lock Bucket with SHA-256 Trailer"]
    STEP2 --> STEP3["3. Extract S3 Object Version ID (x-amz-version-id)"]
    STEP3 --> STEP4["4. Independently Verify Full-Object Checksum (x-amz-checksum-sha256)"]
    STEP4 --> STEP5["5. Query GetObjectRetention: Verify Compliance Mode & RetainUntilDate"]
    STEP5 --> STEP6["6. Submit Merkle Root to RFC 3161 TSA & Validate Signed Token"]
    STEP6 --> STEP7["7. Durably Persist Verified AnchorReceipt to Local Disk (O_SYNC)"]
    STEP7 --> STEP8["8. Associate AnchorReceipt with Exact WAL Segment & Sequence Range"]
    STEP8 --> STEP9["9. Mark WAL Segment Eligible for Recycling / Safe Deletion"]
```

1. **Segment Sealing:** The collector seals the active WAL segment upon reaching 1,000 events or 5 minutes. It records the tenant sequence range `[seq_start, seq_end]` and computes the binary SHA-256 content digest `wal_segment_sha256`.
2. **Remote Upload:** The segment is transmitted to the configured AWS S3 Object Lock bucket via TLS 1.3 with PrivateLink VPC routing, supplying `x-amz-checksum-sha256`.
3. **Version Identification:** The collector captures the unique `x-amz-version-id` returned in the HTTP 200 response headers.
4. **Full-Object Checksum Verification:** The collector performs a `HeadObject` call verifying that `x-amz-checksum-sha256` matches the pre-computed `wal_segment_sha256` bit-for-bit across the entire concatenated payload. Multipart composite ETags are rejected.
5. **WORM Retention Verification:** The collector queries `GetObjectRetention`: verifies that `ObjectLockMode == 'COMPLIANCE'` and that `RetainUntilDate >= clock_timestamp() + INTERVAL '7 years'`.
6. **RFC 3161 Timestamping:** The Merkle root of the segment is submitted to an external RFC 3161 Timestamp Authority (TSA); the returned cryptographically signed token is verified against the TSA public certificate.
7. **Local Durability of AnchorReceipt:** The complete `AnchorReceipt` is written to `anchor_receipts.json` using synchronous disk I/O (`O_SYNC`). The receipt immutably binds:
   - `s3_bucket`: S3 bucket name.
   - `s3_object_key`: Exact remote object key.
   - `s3_version_id`: Exact S3 Object Version ID (`x-amz-version-id`).
   - `full_object_sha256`: Full-object SHA-256 digest (`x-amz-checksum-sha256`).
   - `wal_sequence_range`: `[seq_start, seq_end]`.
   - `worm_retention`: Object Lock Compliance Mode confirmation and exact `RetainUntilDate`.
   - `tsa_token`: Base64-encoded RFC 3161 signed timestamp token.
   - `created_at` & `verified_at`: Local timestamps.
8. **Segment Association:** The receipt is immutably linked to the exact local WAL segment file and recorded in `public.audit_events`.
9. **Recycling Authorization:** Only after Steps 1 through 8 complete successfully is the local WAL segment flagged as eligible for background disk reclamation.

#### 5.12.2 Failure Recovery, Host/Disk Loss Recovery & Buffer Saturation
- **Host Loss and Local Disk Failure Recovery Model:**
  1. *Disaster Boundary:* If an execution host or local NVMe storage volume suffers catastrophic hardware destruction, un-anchored in-flight events residing strictly in local volatile RAM or un-synced disk buffers are permanently lost. This vulnerability window is bounded strictly by the 5-minute micro-anchoring interval and synchronous `O_SYNC` flushing.
  2. *Survival of Anchored History:* Every WAL segment that completed the 9-step recycling protocol is permanently immutable in AWS S3 Object Lock (Compliance Mode) with a validated RFC 3161 timestamp token. S3 retention is enforced at the storage tier and survives total destruction of the local host.
  3. *Post-Disaster Daemon Recovery & Explicit Loss Boundary (DAY5-CC-09):* When a replacement host is provisioned, the audit collector daemon executes full sequence rehydration from remote S3 Object Lock metadata:
     - It invokes `ListObjectsV2` across the S3 bucket and extracts the `[seq_start, seq_end]` sequence boundaries and `x-amz-checksum-sha256` from each object's user metadata.
     - It executes sequence-gap detection ($seq_{i+1}.\text{start} == seq_i.\text{end} + 1$) and duplicate-object detection across the entire historical range.
     - *Explicit Audit Loss Boundary Declaration:* If the highest finalized remote S3 segment ends at sequence $N$, and the local host NVMe volume was destroyed, $N$ is established as the highest recoverable anchored sequence. The system **CANNOT** prove no events were generated after $N$ prior to host crash. Therefore, the daemon:
       a) *Out-of-Band Administrative Recovery Channel & Signed Tombstone Linkage (DAY6-CC-09, DAY6.2-CC-09):*
          - The tombstone declaration is **NOT** emitted by the crashed local subsystem or the PostgreSQL host.
          - Instead, an independent SRE disaster recovery CLI (`agentops-dr`), executed from a secure administrative bastion via dedicated SRE IAM role with hardware MFA, queries S3 Object Lock, identifies the last valid cryptographically verified anchor receipt, prompts for security officer hardware token (YubiKey/PKCS#11 HSM) signature, and uploads the tombstone record explicitly linking to the prior verified state:
            ```json
            {
                "event_type": "AUDIT_UNRECOVERABLE_INTERVAL_DECLARED",
                "prev_anchored_seq": N,
                "prev_anchor_manifest_hash": "<SHA256_DIGEST_OF_PREVIOUS_ANCHOR>",
                "prev_tsa_token_id": "<RFC3161_TOKEN_IDENTIFIER>",
                "loss_window_start_seq": N + 1,
                "declared_at": "2026-11-24T15:00:00Z",
                "authorizing_security_officer_spiffe_id": "spiffe://agentops.internal/secops/officer/dr-admin",
                "hardware_token_signature": "<ED25519_SIGNATURE>"
            }
            ```
          - *Host Compromise Isolation:* AWS IAM bucket policies strictly prohibit the PostgreSQL database host or worker container instance profiles from writing to the S3 disaster recovery prefix. Even a full root compromise of the PostgreSQL database host cannot forge or backdate recovery tombstones.
          - *Acknowledged Loss Boundary:* Unanchored in-flight events lost during host destruction cannot be reconstructed; the tombstone documents the auditable loss boundary.
       b) Never silently reuses sequence numbers; new sequences resume strictly at $N+1$ (or after the recorded loss window).
       c) Requires an explicit, cryptographically signed recovery decision by the platform security officer before resuming normal audit generation.
       d) Distinguishes verified historical continuity from an acknowledged, auditable gap in all verification reports.
     - *Cryptographic Chain Authenticity Binding:* Remote S3 metadata alone does not constitute proof of authenticity. True regulatory non-repudiation ties together:
       1. AWS S3 Object Lock (Compliance Mode) preserving raw segment files.
       2. Exact SHA-256 payload checksum in S3 metadata (`x-amz-checksum-sha256`).
       3. Internal event Merkle tree root $R_{batch}$ recalculating from all events in the segment.
       4. Sequential hash link binding `prev_batch_hash` to the preceding batch.
       5. External RFC 3161 Timestamp Authority (TSA) signed token bundle verifiable against trusted public roots.
     - Only after contiguous sequence verification and loss-boundary logging are completed does the daemon initialize the sequence counter at verified $N+1$.
  4. *AnchorReceipt Persistence & Location:* Receipts are stored locally at `/var/log/agentops/audit/anchor_receipts.json` using atomic append with `O_SYNC` and synchronized into `public.audit_events.anchor_receipt`. Under no circumstances is a local WAL segment marked eligible for recycling until its corresponding `AnchorReceipt` is durably flushed to disk.
- **WAL Buffer Saturation Policy (90% Threshold):** If the local disk WAL buffer reaches 90% capacity:
  1. *Immediate Alert Routing:* Critical P1 alert routed to SRE and on-call engineers.
  2. *Ingress Admission Shedding:* API gateway activates admission control, rejecting new incoming agent creation and ingest requests with `503 Service Unavailable (AUDIT_BUFFER_SATURATION)` adhering to RFC 7807.
  3. *Worker Claim Pause:* Distributed schedulers cease issuing new task claims to workers.
  4. *Graceful In-Flight Draining:* In-flight tasks are permitted to complete or checkpoint; WAL writer prioritizes remote micro-anchoring to restore buffer headroom below 70% before lifting admission shedding.
- **Independent Verification API:** The platform exposes `/v1/audit/verify-inclusion`, taking an `event_id` and returning the cryptographic Merkle proof linking it to an immutable S3 Object Lock anchor.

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
- **Fencing & State Columns:**
  - `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'` (Permitted: `QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`)
  - `recovery_state VARCHAR(32) NOT NULL DEFAULT 'CLEAN_START'` (Permitted: `CLEAN_START`, `RESUMING_IN_FLIGHT`, `RECONCILIATION_REQUIRED`)
  - `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED'` (Permitted: `NOT_STARTED`, `IN_PROGRESS`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`)
  - `fencing_token BIGINT NOT NULL DEFAULT 0` (Denormalized active lease generation counter, atomically synchronized from `task_fencing_tokens`)
  - `worker_id VARCHAR(128)` (Identifier of worker node currently holding lease)
  - `lease_expires_at TIMESTAMPTZ` (Heartbeat expiry timestamp; enforced via CAS queries)
- **Foreign Keys:**
  - `CONSTRAINT fk_tasks_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id)`
  - `CONSTRAINT fk_tasks_principal FOREIGN KEY (tenant_id, created_by_principal_id) REFERENCES public.principals (tenant_id, id)`
  - `CONSTRAINT fk_tasks_agent FOREIGN KEY (tenant_id, agent_id, agent_version) REFERENCES public.agents (tenant_id, id, version)`
- **Unique Constraints:** `CONSTRAINT uq_tasks_tenant_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** `ALTER TABLE public.tasks FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Standard relational table in canonical architecture. (In extreme high-throughput deployments, range partitioning by `created_at` requires composite primary key `(created_at, tenant_id, id)` and composite foreign keys `(created_at, tenant_id, task_id)` on all child tables: task_attempts, task_checkpoints, task_fencing_tokens, tool_invocations, and interactive_approvals. Base canonical contracts standardize on non-partitioned operational storage with 90-day archive retention).
- **Retention & Lifecycle:** 90 days active retention; cold archived to S3 Parquet
- **Authoritative Writer:** Distributed Scheduler & Execution Engine (via atomic CTE lease claims and CAS mutations)

#### Table 7: `public.task_attempts`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, task_id, attempt_number)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Attempt Identifier:** `attempt_id UUID NOT NULL DEFAULT gen_random_uuid()` (Unique physical attempt instance ID)
- **Foreign Keys:** `CONSTRAINT fk_task_attempts_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:**
  - `CONSTRAINT uq_task_attempts UNIQUE (tenant_id, task_id, attempt_number)`
  - `CONSTRAINT uq_task_attempt_uuid UNIQUE (tenant_id, attempt_id)`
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
- **Monotonic Generation Counter:** `current_token BIGINT NOT NULL DEFAULT 1` (Atomically incremented via `ON CONFLICT (tenant_id, task_id) DO UPDATE SET current_token = task_fencing_tokens.current_token + 1`)
- **Foreign Keys:** `CONSTRAINT fk_task_fencing_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_task_fencing_token UNIQUE (tenant_id, task_id)`
- **RLS Enforcement:** `ALTER TABLE public.task_fencing_tokens FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** None
- **Retention & Lifecycle:** Deleted upon task terminal state transition
- **Authoritative Writer:** Distributed Lease Engine (Atomic Worker-Claim CTE)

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
- **Primary Key:** `(tenant_id, id)` (Where `id` is the stable logical `tool_invocation_id` across retries)
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Core Normalization & Fencing Columns (DAY5-CC-08, AUDIT3-02):**
  - `canonical_argument_hash VARCHAR(64) NOT NULL`: SHA-256 digest of RFC 8785 canonical bytes evaluated by OPA policy.
  - `effective_arguments JSONB NOT NULL`: Immutable schema-validated, normalized argument representation dispatched to tool. Guarantees that authorization (OPA Rego) and execution dispatch operate on identical, byte-invariant argument structures.
  - `logical_invocation_id VARCHAR(128) NOT NULL`: Stable logical tool invocation identity preserved across retries and turn rehydrations.
  - `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED'`: Permitted: `NOT_STARTED`, `PENDING`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`.
  - `fencing_token BIGINT NOT NULL DEFAULT 0`: Monotonic fencing token generation active during tool dispatch.
  - `result JSONB`: Execution output or error DTO.
- **Separation of Architectural Concerns & Normalization Pipeline (DAY5-CC-08, DAY6-CC-08):**
  - *Five-Stage Argument Normalization & Canonicalization Pipeline:*
    1. *Stage 1 (Ingress Schema Validation):* Pydantic V2 / JSON Schema validates types and constraints against versioned tool schemas.
    2. *Stage 2 (Semantic Schema Normalization):* Application normalization (Unicode NFC, whitespace trimming, enum lowercasing) is applied **strictly** to schema-annotated fields; business payloads and verbatim strings remain unmodified.
    3. *Stage 3 (RFC 8785 Canonicalization):* Deterministic JSON Canonicalization Scheme (JCS) formats JSON (lexicographical key sorting in UTF-16 code units, ECMA-262 IEEE 754 number formatting, strict whitespace elimination) to produce immutable UTF-8 bytes $B_{\text{canonical}}$.
    4. *Stage 4 (Cryptographic Digest):* Computes `canonical_argument_hash = SHA256(B_{\text{canonical}})`.
    5. *Stage 5 (Dual Dispatch, OPA Canonical String Evaluation & Execution Dispatch - DAY6-CC-08):*
       - *Ingress Parser & Lexical Normalization Invariants (DAY6.2-CC-08):*
         a) *Strict Duplicate Key Rejection:* JSON parsers (Pydantic V2 / RFC 8259) enforce strict rejection of duplicate object keys. Ingress requests containing duplicate keys (e.g. `{"account": "A", "account": "B"}`) are immediately aborted with `HTTP 400 Bad Request`. Duplicate keys are never resolved by "last-one-wins" or "first-one-wins".
         b) *Numeric Precision & Range Bounds:* In accordance with RFC 8785 Section 3.2.2.3 and ECMAScript IEEE 754 64-bit binary float specification, JSON numbers must fall within safe integer bounds $[-2^{53}+1, 2^{53}-1]$. Numeric values requiring arbitrary precision (e.g., 128-bit crypto ints or high-precision decimals) must be explicitly schema-defined as strings. `NaN`, `Infinity`, and unrepresentable types are strictly prohibited.
         c) *Unsupported JSON Types:* Functions, undefined values, and circular object references fail schema validation immediately.
       - *Authoritative Decoupled Verification Architecture:*
         a) *Application PEP Canonical Serialization:* The application runner / PEP serializes the normalized arguments using an audited RFC 8785 library into canonical UTF-8 bytes $B_{\text{canonical}}$ and string $S_{\text{canonical}} = \text{UTF-8}(B_{\text{canonical}})$.
         b) *Runner Hash Computation:* The runner computes $H_{\text{canonical}} = \text{SHA256}(B_{\text{canonical}})$.
         c) *OPA Input Envelope:* The runner constructs the OPA input envelope providing:
            - `input.arguments`: Structured parsed JSON object enabling Rego policy rules to inspect fields directly (e.g., `input.arguments.amount <= 10000`, `input.arguments.destination_account`).
            - `input.canonical_arguments_str`: The raw canonical string $S_{\text{canonical}}$.
            - `input.argument_hash`: The claimed hash $H_{\text{canonical}}$.
         d) *OPA String Digest Assertion:* OPA Rego evaluates domain policy rules against `input.arguments` and computes the cryptographic assertion directly on the pre-serialized canonical string:
            ```rego
            allow {
                crypto.sha256(input.canonical_arguments_str) == input.argument_hash
                # domain authorization rules evaluate on structured input.arguments
                input.arguments.amount <= 10000
            }
            ```
            Because `crypto.sha256` operates directly on `input.canonical_arguments_str`, OPA performs zero internal re-marshaling.
         e) *PEP AST Round-Trip Invariance Check:* Prior to dispatch, the runner PEP validates that deserializing $S_{\text{canonical}}$ yields an AST identical to `input.arguments`, ensuring the string hashed by OPA represents the exact structured data evaluated by policy.
         f) *Immutable Execution Dispatch:* Execution dispatch transmits the exact immutable bytes $B_{\text{canonical}}$ downstream to the tool provider/sandbox, guaranteeing 100% authorization-to-execution invariance.
  - *Logical Invocation Identity (`public.tool_invocations`):* `logical_invocation_id` represents the stable semantic tool call within the agent DAG plan.
  - *Physical Execution Attempt (`public.task_attempts`):* `attempt_id UUID` (Table 7) tracks the physical worker process execution instance and heartbeat. A single logical tool invocation may span multiple physical attempts during recovery.
  - *External Correlation Ledger (`public.side_effect_records`):* `external_transaction_id` (Table 12) tracks the third-party external transaction reference, ensuring clean three-tier separation of concerns.
- **Foreign Keys:**
  - `CONSTRAINT fk_tool_invocations_task FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks (tenant_id, id) ON DELETE CASCADE`
  - `CONSTRAINT fk_tool_invocations_tool FOREIGN KEY (tenant_id, tool_id, tool_version) REFERENCES public.tool_registrations (tenant_id, id, version)`
- **Unique Constraints:** `CONSTRAINT uq_tool_invocations_id UNIQUE (tenant_id, id)`
- **RLS Enforcement:** `ALTER TABLE public.tool_invocations FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Standard relational table (Non-partitioned operational storage)
- **Retention & Lifecycle:** 90 days retention
- **Authoritative Writer:** Execution Engine (Runner)

#### Table 12: `public.side_effect_records`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Business Operation Key (D63-03):** `business_operation_key VARCHAR(256)` (Optional domain business reference for financial/mutating tools)
- **Side Effect Status Enumeration (D63-02):** `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'PENDING'` (`PENDING`, `COMMITTED`, `REJECTED`, `UNKNOWN`, `COMPENSATED`)
- **Foreign Keys:** `CONSTRAINT fk_side_effects_invocation FOREIGN KEY (tenant_id, tool_invocation_id) REFERENCES public.tool_invocations (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints & Indices:**
  - `CONSTRAINT uq_side_effects_invocation UNIQUE (tenant_id, tool_invocation_id)`
  - `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)`
  - `CREATE UNIQUE INDEX idx_side_effects_business_op ON public.side_effect_records (tenant_id, business_operation_key) WHERE business_operation_key IS NOT NULL AND side_effect_status IN ('PENDING', 'COMMITTED');`
- **RLS Enforcement:** `ALTER TABLE public.side_effect_records FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at`
- **Retention & Lifecycle:** Permanent operational ledger for saga compensations, audit, and business anti-replay
- **Authoritative Writer:** Tool Invocation Runner & Side-Effect Reconciler

#### Table 13: `public.idempotency_records`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, idempotency_key)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_idempotency_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_idempotency_key UNIQUE (tenant_id, idempotency_key)`
- **RLS Enforcement:** `ALTER TABLE public.idempotency_records FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Standard relational table (Non-partitioned operational storage with B-tree index on `(tenant_id, idempotency_key)`)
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
- **RLS Enforcement:** `ALTER TABLE public.provider_deployments FORCE ROW LEVEL SECURITY;` (DAY5-CC-04)
  - *Read Policy (USING):* `CREATE POLICY provider_deployments_read ON public.provider_deployments FOR SELECT TO agentops_app_role USING (tenant_id IS NULL OR tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid);`
    - Evaluates on `SELECT`. Global catalog rows (`tenant_id IS NULL`) are visible to all authenticated tenants. Tenant custom overrides are visible exclusively to the owning tenant (`tenant_id = current_tenant_id`). Rows of other tenants return `FALSE` and are completely invisible.
  - *Mutation Policy (USING and WITH CHECK):* `CREATE POLICY provider_deployments_write ON public.provider_deployments FOR ALL TO agentops_app_role USING (tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid) WITH CHECK (tenant_id = nullif(current_setting('app.current_tenant_id', true), '')::uuid AND tenant_id IS NOT NULL);`
    - `USING` evaluates existing targeted rows on `UPDATE` or `DELETE`. Tenants can only target their own rows (`tenant_id = current_tenant_id`). Targeting a global row (`tenant_id IS NULL`) evaluates to `NULL = current_tenant_id` which is `UNKNOWN` (false), resulting in 0 rows modified.
    - `WITH CHECK` evaluates new or modified rows on `INSERT` or `UPDATE`. If a tenant attempts to insert `tenant_id = NULL` (forging a global catalog entry) or `tenant_id = other_tenant`, `WITH CHECK` fails, raising PostgreSQL RLS violation error `42501`.
  - *Role Assumptions & Administrative Role-Switching Threat Model (DAY6-CC-04, DAY6.2-CC-04):*
    1. *Application Role Isolation:* Standard application runtime sessions connect strictly as `agentops_app_role` (which does NOT possess `BYPASSRLS` or superuser privileges).
    2. *PostgreSQL Architectural Boundary Acknowledgment:* `FORCE ROW LEVEL SECURITY` does not constrain superusers or roles with `BYPASSRLS`. The platform explicitly documents that RLS does not protect against privileged administrative roles. Administrative isolation relies strictly on credential quarantine, network barriers, and active session termination.
    3. *NOINHERIT & SET ROLE Prohibition:* While `agentops_app_role` is created with `NOINHERIT`, PostgreSQL `NOINHERIT` prevents automatic privilege inheritance but does not prevent an explicit `SET ROLE` if membership was granted. Therefore, the role definition contract strictly forbids granting `agentops_app_role` membership in `agentops_admin`, `agentops_catalog_admin`, or `postgres`. Any `SET ROLE` attempt raises `ERROR: permission denied to set role`.
    4. *Network-Layer Isolation (`pg_hba.conf`):* The administrative role `agentops_catalog_admin` (which holds `BYPASSRLS` to manage global provider catalog rows where `tenant_id IS NULL`) is restricted strictly to the dedicated SRE administrative bastion IP subnet via `pg_hba.conf` requiring mutual TLS (mTLS) with client certificate verification. Any TCP connection originating from application container subnets attempting to authenticate as `agentops_catalog_admin` is rejected at the network/TLS handshake layer.
    5. *Ephemeral Dynamic Credentials, Active Session Termination & Trust Boundaries (DAY6-CC-04, DAY6.2-CC-04, DEF-07):*
       - `agentops_catalog_admin` does not use static passwords. SRE operators obtain dynamic credentials with a strict 1-hour Time-To-Live (TTL) via HashiCorp Vault.
       - *Privileged Termination Identity & Security Qualification (`agentops_session_reaper`) (DEF-07, D63-06):*
         - *PostgreSQL Engine Capability Boundary Acknowledgment:* Terminating active database backends requires signaling privileges. In PostgreSQL 14+, the built-in role `pg_signal_backend` allows signaling backends of any non-superuser role. PostgreSQL **does not natively support per-target-role grant filtering** for signaling. The platform explicitly acknowledges this engine boundary: PostgreSQL role privileges alone cannot restrict `agentops_session_reaper` to signaling only `agentops_catalog_admin`.
         - *Multi-Layered Security Containment & Target Allowlist:*
           1. *Role Hardening:* `agentops_session_reaper` has `NOINHERIT`, `NOSUPERUSER`, `NOCREATEROLE`, `NOCREATEDB`, and `LOGIN` strictly with Vault dynamic mTLS credentials.
           2. *Target-Role Allowlist Wrapper:* The reaper's SQL execution is constrained strictly to terminating sessions matching the target role in the current database:
              ```sql
              SELECT pg_terminate_backend(pid)
              FROM pg_stat_activity
              WHERE pid = :target_pid
                AND usename = 'agentops_catalog_admin'
                AND datname = current_database()
                AND pid <> pg_backend_pid();
              ```
           3. *Webhook Request Authentication & Replay Protection:* The Vault lease revocation webhook connects via mTLS with dedicated SPIFFE ID `spiffe://agentops.internal/vault/lease-revoker`. The webhook verifies an HMAC-SHA256 signature and validates a cryptographic nonce and timestamp: $|t_{\text{req}} - t_{\text{now}}| \le 30\text{s}$. Nonces are tracked to prevent replay attacks.
           4. *Immutable Audit:* Every termination invocation is audited via `pgaudit` to WORM SIEM with target PID, role, client IP, and Vault lease ID.
           5. *SRE Emergency Runbook:* Manual administrative session termination is maintained as an isolated bastion runbook completely separated from the webhook interface.
         - *Security Qualification Declaration:* Defense-in-depth relies on the application wrapper and Vault trust boundary, because PostgreSQL 16 does not natively enforce per-user signal filtering at the grant level.
       6. *Independent Immutable Audit Logging (`pgaudit`):* Every connection and SQL statement executed by `agentops_catalog_admin` or `agentops_session_reaper` is captured by `pgaudit` and streamed out-of-band to an immutable WORM SIEM (AWS CloudWatch / S3 Object Lock) outside the PostgreSQL host's security domain.
    7. *Forced RLS:* All tenant-scoped tables enforce `ALTER TABLE ... FORCE ROW LEVEL SECURITY;`, ensuring that table owners cannot bypass policies.
  - *Negative Tenant-Isolation Test Cases:*
    1. Tenant A attempts to `INSERT` global deployment (`tenant_id = NULL`): Rejected with RLS `WITH CHECK` violation (`42501`).
    2. Tenant A attempts to `INSERT` deployment with `tenant_id = Tenant B`: Rejected with RLS `WITH CHECK` violation (`42501`).
    3. Tenant A attempts to `UPDATE` or `DELETE` global deployment: 0 rows modified (rejected by `USING`).
    4. Tenant A attempts to `UPDATE` or `DELETE` Tenant B's deployment: 0 rows modified (rejected by `USING`).
    5. Tenant A attempts to `SELECT` Tenant B's deployment: 0 rows returned (filtered by `USING`).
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
- **Primary Key:** `(created_at, tenant_id, id)` (Includes partition key `created_at` complying with PostgreSQL 16 constraint rules - DAY5-CC-03)
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Poison-Message, Lease & Bounded Retry Columns (DAY5-CC-10):**
  - `claimed_by VARCHAR(128)`: Identifier of active outbox publishing worker holding lease.
  - `lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'::UUID`: Unique random lease generation token minted per claim, binding completion and heartbeat updates (eliminates stale publisher races).
  - `lease_expires_at TIMESTAMPTZ`: Heartbeat lease expiration timestamp.
  - `next_attempt_at TIMESTAMPTZ`: Earliest timestamp for next retry attempt (exponential backoff with jitter).
  - `publish_attempts INT NOT NULL DEFAULT 0`: Number of physical network dispatch attempts.
  - `last_error TEXT`: Error message and diagnostic payload from message broker failure.
  - `is_poison BOOLEAN NOT NULL DEFAULT FALSE`: Quarantined state after 5 failed attempts, preventing Head-of-Line blocking.
  - `dead_lettered_at TIMESTAMPTZ`: Timestamp of quarantine to dead-letter storage.
- **Foreign Keys:** `CONSTRAINT fk_outbox_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **RLS Enforcement:** `ALTER TABLE public.transactional_outbox FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy & Lifecycle Safety (DAY5-CC-03):** Range partitioned by `created_at` (daily partitions). Leaf sink entity with zero inbound foreign keys from other tables. Partitions pre-created 7 days in advance with default catch-all partition preventing insert failures.
- **Retention & Lifecycle:** Ephemeral queue; processed records deleted after published; 30-day archival retention acknowledgment; poison records retained for operator redrive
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
- **Primary Key:** `(timestamp, tenant_id, id)` (Includes partition key `timestamp` complying with PostgreSQL 16 constraint rules - DAY5-CC-03)
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Foreign Keys:** `CONSTRAINT fk_audit_events_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id)`
- **Partition Unique Index:** `CREATE UNIQUE INDEX idx_audit_partition_sequence ON public.audit_events (timestamp, tenant_id, sequence_number);`
- **RLS Enforcement:** `ALTER TABLE public.audit_events FORCE ROW LEVEL SECURITY;`
- **Immutability Boundaries (DAY5-CC-05):** Application-level append-only enforced via `BEFORE UPDATE OR DELETE OR TRUNCATE` trigger (defense-in-depth against accidental application mutation). Absolute regulatory WORM immutability and non-repudiation are guaranteed strictly by external AWS S3 Object Lock (Compliance Mode) with 5-minute micro-anchors and RFC 3161 TSA signed tokens.
- **Partitioning Strategy & Lifecycle Safety (DAY5-CC-03):** Range partitioned by `timestamp` (monthly partitions). Leaf sink entity with zero inbound foreign keys from child tables. Partitions pre-created 7 days in advance with default catch-all partition (`audit_events_default`). No partition may be detached or dropped without verified 7-year WORM compliance attestation (`audit_partition_archival_attestations`). Detached partitions can be re-attached or reloaded from S3 Parquet archives for regulatory audits.
- **Retention & Lifecycle:** 7-year regulatory retention; anchored to external S3 Object Lock (Compliance Mode)
- **Authoritative Writer:** Out-of-Process Audit Collector Daemon

**Historical Audit Table Lockdown & Complete Privilege Review (`public.audit_events_historical_v3`) (DAY6-CC-02, DAY6.2-CC-02, DEF-01):**
During Alembic migration Revision `e05`, the unpartitioned historical audit table from baseline V3.4.10 is renamed to `public.audit_events_historical_v3`. Because PostgreSQL privileges granted directly to roles are not revoked by revoking from `PUBLIC`, the platform enforces explicit, targeted revocations:
```sql
-- 1. Explicit targeted revocation from PUBLIC and application/runtime roles:
REVOKE ALL PRIVILEGES ON TABLE public.audit_events_historical_v3 
FROM PUBLIC, agentops_runtime, agentops_app_role;

-- 2. Preserve strictly approved historical read access:
GRANT SELECT ON TABLE public.audit_events_historical_v3 
TO agentops_auditor, agentops_runtime, agentops_app_role;

-- 3. Multi-Role Default Privileges (PostgreSQL default privileges are per-creator role):
ALTER DEFAULT PRIVILEGES FOR ROLE agentops_admin IN SCHEMA public 
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public 
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;

ALTER DEFAULT PRIVILEGES FOR ROLE agentops_catalog_admin IN SCHEMA public 
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;
```
- *Table Ownership & Role Membership:* `public.audit_events_historical_v3` is owned strictly by `agentops_admin`. `agentops_app_role` has `NOINHERIT` and is barred from membership in `agentops_admin`, `agentops_catalog_admin`, or `postgres`, preventing `SET ROLE`.
- *Sequences & Views:* Privileges on historical sequence `audit_events_id_seq` are revoked from runtime roles; canonical Table 24 uses its own sequence/UUIDs. No write-capable views exist over historical audit tables.
- *Security-Definer Routines:* All functions enforce `SET search_path = pg_catalog, public` and perform zero mutations on historical audit tables.
- *RLS Policy & Defense-in-Depth Trigger:* `FORCE ROW LEVEL SECURITY` is enabled with a tenant-scoped `SELECT` policy. Trigger `trg_audit_events_historical_no_insert` rejects any `INSERT` statements at the SQL execution level.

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

## 9. Architectural Decision Records (ADRs 01 through 12)

### ADR-01: Five-Plane Separation of Concerns
- **Context:** Agent platforms frequently mix orchestration logic, data storage, and external sandboxing, leading to cascading failures.
- **Decision:** Strictly decouple into Control, Orchestration, Execution, Reliability/Data, and Observability planes.
- **Consequences:** Clear architectural blast radii; enables independent scaling and security hardening.

### ADR-02: PostgreSQL 16 as the Sole Authoritative Source of Truth
- **Context:** Ephemeral stores (Redis) lack transactional consistency for state-machine transitions and approval quorums.
- **Decision:** Mandate PostgreSQL 16 with ACID transactions and forced Row-Level Security (`FORCE ROW LEVEL SECURITY`) as the sole authoritative state store. Redis is restricted to caching and transient pub/sub.
- **Consequences:** Eliminates dual-write hazards and state drift.

### ADR-03: Zero-Trust Cryptographic Identity via SPIFFE/SPIRE & RS256 JWT
- **Context:** Sub-agents and delegated tools risk confused-deputy privilege escalation.
- **Decision:** Issue short-lived (1-hour) cryptographic tokens bound to verified SPIFFE IDs and enforce the Dual-Authorization Invariant.
- **Consequences:** Prohibits privilege escalation; requires robust JWKS key rotation.

### ADR-04: Multi-Tier Isolation Sandboxing, Workload Trust Profiles & Hardware Isolation (AUDIT3-04)
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor. Bubblewrap provides namespace and filesystem isolation but does not independently configure or manage cgroup resource limits. Model signatures prove weight provenance at rest, not binary execution safety. NVIDIA GPU passthrough requires exposing proprietary driver ioctl device nodes (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`).
- **Decision:** Establish four explicit workload trust profiles:
  1. *Untrusted CPU Workloads (Tier 3 gVisor `runsc`):* Full syscall virtualization, isolated network namespace, drop RFC 1918/3927.
  2. *Trusted GPU Workloads (Tier 2 Hardened Bubblewrap `bwrap` + External cgroup v2 Supervisor):* Restrict strictly to static allowlisted host binaries and pre-approved signed model artifacts. Enforce memory/CPU limits via host cgroups prior to invocation. Minimal device mounts (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`). Completely revoke network access (`--unshare-net`). Require dual admin approval. Dedicated physical host deployment or verified confidential computing enclaves (AMD SEV-SNP, Intel TDX, NVIDIA CC) for high-assurance tenants.
  3. *Untrusted GPU Workloads (FAILS CLOSED / REJECTED):* Untrusted arbitrary tool code requesting GPU acceleration is **rejected with 403 Forbidden (`UNTRUSTED_GPU_PROHIBITED`)** because host GPU drivers cannot be safely isolated against kernel exploits without hardware virtualization.
  4. *Unsupported Hardware/Runtime Combinations:* Fails closed with 400 Bad Request.
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU execution; protects host kernel from driver vulnerabilities; documents distinct threat protections of confidential compute technologies.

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

### ADR-09: Cryptographic Audit Chaining with 9-Step WAL Durability, Full-Object Checksum & Disaster Recovery (AUDIT3-03)
- **Context:** In-database audit tables are vulnerable to administrator tampering; premature WAL recycling risks event loss. S3 ETags for multipart uploads are composite MD5 hashes that do not prove full-object content integrity or WORM retention. Host or local disk failure risks event loss. Buffer exhaustion risks unlogged operations.
- **Decision:** Out-of-process collector writes local `O_SYNC` WAL. Recycles WAL segments only after completing the 9-step verification: S3 Object Version ID, full-object SHA-256 checksum verification via `x-amz-checksum-sha256` across the concatenated payload (rejecting ETag alone), Object Lock Compliance Mode retention verification, RFC 3161 TSA signed token validation, and durable local `AnchorReceipt` persistence (`O_SYNC`). Local disk loss recovery relies on remote S3 immutability and sequence rehydration. If local WAL buffer reaches 90%, system activates admission shedding (503 RFC 7807) and halts worker task claims until drained.
- **Consequences:** Tamper-evident audit trails bounded by a 5-minute pre-anchoring window; zero unverified WAL recycling; fail-closed audit protection during storage saturation.

### ADR-10: Capability-Based Downstream Fencing Over Database Network Locks & Retention Expiry (REV11-01)
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and fails during network partitions. Database CAS alone cannot prevent an already-dispatched external call from executing on a third-party server. Replaying expired downstream idempotency keys causes duplicate actions.
- **Decision:** Prohibit database transactions across external network calls. Formally distinguish database CAS (which protects internal state) from downstream side-effect fencing (which requires downstream protocol support). Classify downstreams into a 4-profile capability matrix: fencing tokens for token-aware services, idempotency keys for idempotency-aware services, both, or Profile 4 fail-closed anti-retry with transition to `UNKNOWN`. If downstream retention period (e.g. 24h) expires before retry/reconciliation, automated replay is strictly prohibited and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Eliminates database starvation and deadlock hazards; prevents duplicate transactions after downstream retention window expires; explicitly bounds external side-effect guarantees.

### ADR-11: Atomic Worker-Claim CTE, Positive Predicate & Workflow Resumption Protocol (AUDIT3-01)
- **Context:** When a task commits an initial external side effect and crashes before subsequent tool invocations, simplistic `side_effect_status = 'NOT_STARTED'` predicates permanently strand the workflow. Database claim queries missing monotonic fencing increments risk split-brain execution across workers.
- **Decision:** Distinguish task-level aggregate recovery state (`recovery_state`: `CLEAN_START`, `RESUMING_IN_FLIGHT`, `RECONCILIATION_REQUIRED`) from per-invocation side-effect records. Worker task-claiming queries execute an atomic CTE claiming eligible tasks via a positive dual predicate:
  `((recovery_state = 'CLEAN_START' AND side_effect_status = 'NOT_STARTED') OR (recovery_state = 'RESUMING_IN_FLIGHT' AND side_effect_status = 'COMMITTED')) AND cancellation_state = 'NONE'`.
  Atomically increment `public.task_fencing_tokens.current_token = current_token + 1` and synchronize to `public.tasks.fencing_token`. On resumption (`RESUMING_IN_FLIGHT`), workers rehydrate from the latest checkpoint, inspect `side_effect_records`, skip already-committed tool calls, and resume at the unexecuted step. Tasks in `AWAITING_RECONCILIATION` (`RECONCILIATION_REQUIRED`) are strictly non-claimable by automated workers.
- **Consequences:** Eliminates split-brain execution; guarantees monotonic fencing generation on every claim; provides safe, deterministic resumption of partially executed workflows without duplicate external calls.

### ADR-12: Canonical RFC 8785 (JCS) JSON Preimage with Schema-Governed Normalization (AUDIT3-02)
- **Context:** String delimiter concatenation (`v1:tenant:...`) is vulnerable to delimiter injection. Blanket whitespace trimming or blanket Unicode NFC normalization alters valid business strings (passwords, code blocks, literal IDs). Discrepancies between authorization evaluation and downstream dispatch create security bypass risks.
- **Decision:** Strictly separate logical `tool_invocation_id` (stable across retries) from physical `attempt_id` (ephemeral). Derive the idempotency key using a versioned canonical JSON object serialized strictly via RFC 8785 (JCS):
  $$\text{IdempotencyKey} = \text{sha256}(\text{UTF8}(\text{JCS}(\text{preimage\_object})))$$
  Enforce schema-governed field-specific normalization: whitespace trimming and NFC normalization occur **only on explicitly annotated fields**. The authorization policy engine and downstream dispatch evaluate and transmit the **exact same effective argument dictionary**. Enforce RFC 8785 constraints (acyclic trees, IEEE 754 number representation rules, lexicographical key sorting). If downstream provider retention expires, automated replay is blocked and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Permanently prevents delimiter injection attacks; preserves business data fidelity; guarantees deterministic deduplication across worker retries; isolates distinct logical calls within the same turn.

---

## 10. Phased Implementation Roadmap & Gating Criteria

```mermaid
flowchart LR
    P41["Phase 4.1: Master Architecture Acceptance<br/>[CURRENT: SIX-DAY SPRINT | Closes 29 Nov 2026]"] --> P42
    P42["Phase 4.2: Native Relational Data Contracts<br/>[Alembic DDL: 24 Tables | STRICTLY UNAUTHORIZED]"] -.-> P43
    P43["Phase 4.3: Control & Orchestration Planes<br/>[OPA ABAC, Kahn DAG, Sagas | GATED]"] -.-> P44
    P44["Phase 4.4: Execution Plane & Sandboxes<br/>[gVisor, Bubblewrap, Hardened WSL2 | GATED]"] -.-> P45
    P45["Phase 4.5: Reliability & Reconciler<br/>[Outbox, Fencing Tokens, Reconciler | GATED]"] -.-> P46
    P46["Phase 4.6: Observability & Hardening<br/>[WORM Micro-Anchoring, Eval | GATED]"]
```

---

## 11. End-to-End Architectural Traceability Matrix

| Finding ID | Severity | Root Vulnerability / Architectural Gap | Governed Section | Architectural Defense & Component Specification | Relational Schema Mapping |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **ADV-40-01** | **CRITICAL** | Stale worker execution of external tools after GC pause. | Section 5.3, ADR-10 | Capability-based 4-profile execution matrix; bounded dispatch runway; fail-closed anti-retry. | `task_fencing_tokens`, `idempotency_records`, `side_effect_records` |
| **ADV-40-02** | **CRITICAL** | Cross-tenant approval nonce collision in shared namespace. | Section 5.8, Table #14 | Composite unique constraint `(tenant_id, nonce)`; tenant-scoped atomic CAS query. | `public.interactive_approvals` |
| **ADV-40-03** | **CRITICAL** | Schema documentation ambiguity (19 entities vs 24 tables). | Section 6.1-6.3 | Canonical 24 Physical-Table Catalogue; 1-to-1 table definitions; 4 ownership classes. | All 24 physical tables |
| **ADV-40-04** | **HIGH** | Race condition in concurrent approval nonce consumption. | Section 5.8, ADR-06 | Atomic single-query CAS update serialized by PostgreSQL row locks (409 Conflict). | `public.interactive_approvals` |
| **ADV-40-05** | **HIGH** | In-database audit tampering prior to delayed S3 sync. | Section 5.12, ADR-09 | Out-of-process collector; local `O_SYNC` WAL; 5-min S3 Object Lock micro-anchoring. | `public.audit_events` |
| **ADV-40-06** | **HIGH** | Windows WSL2 container sandbox host path leakage (`/mnt/c/`). | Section 5.6 | Hardened WSL2 profile (`/etc/wsl.conf` automount/interop false, `/mnt/c` unmounted). | Execution Plane Runner |
| **ADV-40-07** | **HIGH** | Workflow cancellation race and cyclic DAG deadlocks. | Section 5.2, ADR-08 | Kahn's algorithm static cycle check; cancellation state machine; 5s watchdog kill. | `public.workflows`, `public.workflow_nodes` |
| **ADV-40-08** | **MEDIUM** | Distributed worker host clock skew corrupting leases. | Section 5.3 | Database-authoritative clock evaluation (`clock_timestamp()` on PostgreSQL primary). | `public.tasks` |
| **ADV-40-09** | **MEDIUM** | Cross-tenant memory bleed in shared vector embeddings. | Section 5.7, ADR-07 | Declarative list partitioning by `tenant_id` for `public.memory_records`. | `public.memory_records` |
| **ADV-40-10** | **LOW** | False assurance of sovereign data residency from DNS/IP. | Section 5.5 | 4-tier provenance hierarchy (legal BAA -> PrivateLink VPC -> TLS 1.3 SAN verification). | `public.provider_deployments` |
| **REV11-01** | **HIGH** | Worker GC pause stale execution of non-idempotent tools. | Section 5.3, ADR-10 | Capability matrix: Profile 1 validates token; Profile 2 deduplicates; Profile 4 marks `UNKNOWN`. | `public.task_fencing_tokens` |
| **REV11-02** | **HIGH** | Entity count discrepancy (19 vs 24). | Section 6.1-6.3 | Canonicalized exactly 24 discrete physical tables with 1-to-1 documentation sections. | Section 6 catalogue |
| **REV11-03** | **MEDIUM** | CAS approval query in Rev 1.1 lacked tenant scoping. | Section 5.8, Table #14 | CAS query: `WHERE tenant_id = :tenant_id AND nonce = :nonce AND status = 'ISSUED'`. | `public.interactive_approvals` |
| **REV11-04** | **MEDIUM** | WSL2 default filesystem mounts host drives. | Section 5.6 | Enforced hardened `/etc/wsl.conf` with automount and interop disabled. | Execution Plane Runner |
| **REV11-05** | **MEDIUM** | Hourly anchoring leaves 60-min audit tampering window. | Section 5.12, ADR-09 | 5-minute micro-anchoring to S3 Object Lock (Compliance Mode); `O_SYNC` local WAL. | `public.audit_events` |
| **REV12-01** | **HIGH** | Global model catalog mixed with tenant custom credentials. | Section 5.4, Table #16 | Classified as `SHARED_CATALOGUE_WITH_TENANT_SPECIFIC_ENTITLEMENT`; hybrid RLS. | `public.provider_deployments` |
| **REV12-02** | **HIGH** | Cancellation request conflated with confirmed cancellation. | Section 5.2 | Orthogonal `CancellationState`: `REQUESTED` -> `ACK_CANCELLING` -> `CONFIRMED`. | `public.tasks` |
| **REV12-03** | **HIGH** | In-memory audit buffer event loss during worker crash. | Section 5.12 | Mandated synchronous local disk-spill buffer using `O_SYNC` write-ahead logging. | `public.audit_events` |
| **REV12-04** | **MEDIUM** | Host Windows environment variables bleed into WSL2 sandbox. | Section 5.6 | Sandbox runner explicitly sanitizes and wipes environment before container launch. | Execution Plane Runner |
| **AUDIT3-01** | **MEDIUM** | Scheduler claim query picking up expired tasks in `UNKNOWN` state. | Section 5.3, ADR-11 | Explicit predicate `WHERE side_effect_status NOT IN ('UNKNOWN', 'PENDING')`; task eligibility matrix. | `public.tasks` claim query |
| **AUDIT3-02** | **MEDIUM** | Idempotency key collision across multiple calls in one turn. | Section 5.3, ADR-12 | Separated logical `tool_invocation_id` from physical `attempt_id`; stable across retries. | `public.tool_invocations`, `idempotency_records` |
| **AUDIT3-03** | **MEDIUM** | Premature audit WAL recycling before verified S3 Object Lock. | Section 5.12, ADR-09 | 9-step audit WAL recycling protocol: Version ID, SHA-256 (no ETag), Compliance hold, TSA token. | `public.audit_events` |
| **AUDIT3-04** | **LOW** | Bubblewrap incorrectly represented as security-equivalent to gVisor. | Section 5.6, ADR-04 | 4 workload trust profiles: Untrusted CPU, Trusted GPU, Untrusted GPU (Fails closed), Unsupported. | Execution Sandboxes |

---

## 12. Implementation Readiness & Final Governance Declaration

### 12.1 Implementation Readiness Assessment
The AgentOps 4.0 Authoritative Enterprise Master Architecture Specification has reached Day 2 of the Six-Day Completion Sprint. All 23 findings (`ADV-40-01` through `10`, `REV11-01` through `05`, `REV12-01` through `04`, and `AUDIT3-01` through `04`) are fully resolved at the documentation specification level.

However, in accordance with disciplined engineering governance:
$$\mathbf{VERDICT:}\quad\text{DOCUMENTATION CONSOLIDATION COMPLETE — IMPLEMENTATION NOT AUTHORIZED}$$

$$\mathbf{GOVERNANCE\;STATE:}\quad\text{PHASE 4.2+ IMPLEMENTATION AND DATA CONTRACTS REMAIN STRICTLY GATED}$$

### 12.2 Standing Governance Invariants
1. **Architecture V3.4.10:** **FROZEN (HISTORICAL BASELINE)**. Preserved intact as baseline reference.
2. **SQL Contract Revision 1.10:** **FROZEN (HISTORICAL BASELINE)**. Preserved intact with 7 physical tables.
3. **Alembic Head:** `881bcb83d7fa` (**FROZEN**). Unexecuted migrations remain unchanged.
4. **Stage 5 Live PostgreSQL Test Harness (Port 54329):** **STRICTLY UNAUTHORIZED / STANDING HOLD**. No database connections permitted.
5. **Phase 4.2+ Data Contracts & Runtime Implementation:** **STRICTLY UNAUTHORIZED / GATED**. Dependent upon sprint completion and explicit user authorization.
6. **Operational Boundary:** 100% offline documentation-only execution. Zero source modifications, zero test changes, zero live executions, zero credentials accessed, and **zero Git commands** executed.

```
================================================================================
FINAL GOVERNANCE STATEMENT: DAY 2 ARCHITECTURE CONSOLIDATION COMPLETE
================================================================================
AUTHORITATIVE MASTER SPECIFICATION: CONSOLIDATED TARGET ESTABLISHED
AUDIT FINDINGS RESOLVED: AUDIT3-01 THROUGH AUDIT3-04 SPECIFIED
WORKLOAD TRUST PROFILES: 4 PROFILES DEFINED (UNTRUSTED GPU FAILS CLOSED)
AUDIT WAL RECYCLING: 9-STEP VERIFICATION PROTOCOL (ETAG ALONE REJECTED)
TASK CLAIM PREDICATE: FULL ELIGIBILITY MATRIX & UNKNOWN EXCLUSION SPECIFIED
INVOCATION IDENTITY: SEPARATED LOGICAL INVOCATION ID FROM ATTEMPT ID
================================================================================
SPRINT TARGET: SUNDAY, 29 NOVEMBER 2026 ARCHITECTURE FREEZE
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
================================================================================
```

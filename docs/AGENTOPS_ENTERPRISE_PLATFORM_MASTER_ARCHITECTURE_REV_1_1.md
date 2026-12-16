# AgentOps 4.0 — Enterprise AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure
## Authoritative Master Architecture Specification — Revision 1.1

> [!IMPORTANT]
> ### FORMAL GOVERNANCE STATUS: PROPOSED FUTURE ENTERPRISE ARCHITECTURE (REVISION 1.1)
> - **Product Positioning:** Advanced Frontier-Grade AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure.
> - **Architecture State:** **PROPOSED FUTURE INFRASTRUCTURE TARGET (REVISION 1.1)**. This document specifies the future enterprise target. It does **not** modify, supersede, or silently replace frozen historical baselines.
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
    
    P41_11["Phase 4.1 Rev 1.1 (CURRENT): Master Architecture Remediation<br/>[STATUS: DOCUMENTATION-ONLY REMEDIATION & HARDENING]"] --> P41_REV2
    
    P41_REV2["Phase 4.1 Rev 1.1 Independent Adversarial Review<br/>[STATUS: PENDING SECOND INDEPENDENT AUDIT]"] -.-> P42
    
    P42["Phase 4.2: Native Relational Data Contracts (Alembic DDL)<br/>[STATUS: STRICTLY UNAUTHORIZED / GATED]"] -.-> P43
    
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
2. **Universal Exactly-Once External Side Effects:** Physics and distributed systems make true exactly-once side effects impossible with non-transactional external APIs. The platform guarantees **at-least-once message delivery, deterministic deduplication, downstream fencing token propagation, and guarded reconciliation of uncertain side effects**.
3. **Proprietary Model Training Framework:** The platform orchestrates inference, routing, and fine-grained prompting; it does not train base foundational weights.

---

## 2. Honest Capability Implementation-Status Matrix

To maintain rigorous engineering honesty, every major capability across the five operational planes is classified into one of seven standardized implementation states:

| Capability Domain | Architecture Component | Implementation Status | Current Codebase / Baseline Evidence | Gating Dependency |
| :--- | :--- | :---: | :--- | :--- |
| **Transport Schemas** | Pydantic v2 Transport DTOs | **EXISTING IMPLEMENTED CAPABILITY** | `app/tools/schemas.py` (5 models, 1 enum verified) | Phase 3.0 (Accepted) |
| **HTTP Error Handling**| RFC 7807 Error Protocol | **EXISTING IMPLEMENTED CAPABILITY** | `app/main.py` (3 exception handlers verified) | Phase 3.0 (Accepted) |
| **Identity & JWT** | JWT / KeyManager Cryptography | **DOCUMENTED APPLICATION-LEVEL DESIGN**| `app/security/jwt.py` (Local HMAC/RSA verification) | Requires SPIFFE/SPIRE |
| **Ephemeral Runtime** | In-Memory ReAct Loop Runner | **DOCUMENTED APPLICATION-LEVEL DESIGN**| `docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_...` | Single-process only |
| **Relational Task Store**| 19-Entity PostgreSQL Schema | **REQUIRES DATABASE CONTRACT EVOLUTION** | Defined in Section 6; Revision 1.10 has only 7 tables | Phase 4.2 Authorization |
| **Transactional Outbox**| Atomic State + Event Outbox | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.transactional_outbox` unbuilt | Phase 4.2 Authorization |
| **Distributed Fencing** | Monotonic Fencing Token CAS | **REQUIRES DATABASE CONTRACT EVOLUTION** | Relational `fencing_token` unmigrated | Phase 4.2 Authorization |
| **Interactive Approvals**| Durable Nonce + Quorum Signatures | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.interactive_approvals` unmigrated | Phase 4.2 Authorization |
| **Workflow DAG Engine** | Kahn's Algorithm & Sagas | **PROPOSED FUTURE INFRASTRUCTURE** | Architecture specified; engine unbuilt | Phase 4.3 Authorization |
| **ABAC Policy Engine** | Open Policy Agent (Rego/WASM) | **PROPOSED FUTURE INFRASTRUCTURE** | Embedded OPA runner unbuilt | Phase 4.3 Authorization |
| **Sovereignty Router** | Multi-Model Residency Routing | **PROPOSED FUTURE INFRASTRUCTURE** | Pydantic router designed; runtime unbuilt | Phase 4.4 Authorization |
| **gVisor Sandboxing** | `runsc` Container Isolation | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Linux kernel `runsc` daemon required; bare Windows fails closed | Phase 4.4 Authorization |
| **Bubblewrap Sandbox** | `bwrap` Restricted Namespaces | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Linux user namespace configuration required | Phase 4.4 Authorization |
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
| **Denial of Service** | Infinite ReAct loop or fork-bomb exhausting node resources. | Malicious prompt forcing 10,000 reasoning turns or spawning 1,000 threads. | Hard ceilings: max turns $\le 25$; max tokens $\le 250	ext{k}$; monotonic wall-clock deadlines; cgroups v2 memory (512MB) and PID (64) caps. | Out-of-memory terminates worker sandbox cleanly without crashing host agent engine. |
| **Elevation of Privilege** | Confused-deputy attack exploiting high-privilege tool. | Low-privilege user prompting an agent with access to a database deletion tool. | **Dual-Authorization Invariant:** $	ext{Authorized}(T) \iff (T \in 	ext{Permitted}_{	ext{agent}}) \land (T \in 	ext{Permitted}_{	ext{principal}})$. An agent cannot invoke a tool the caller lacks permissions to use. | Capability attenuation enforced at each delegation hop. |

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
        TASK_DB[("PostgreSQL 16 Task Ledger")]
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
- **Authoritative Data Ownership:** Owns `tenants`, `principals`, `agents`, `policies`, `policy_versions`, `provider_deployments`, and `interactive_approvals`.

### 4.2 Agent Orchestration Plane
- **Responsibilities:** Multi-agent choreography, workflow DAG scheduling, bounded ReAct reasoning loops, dynamic planning, and task dependency resolution.
- **Explicit Non-Responsibilities:** Direct model HTTP connections or tool execution.
- **Component Specifications:**
  1. `WorkflowDAGEngine`: Evaluates dependency DAGs using Kahn's algorithm, initiates parallel sub-agent tasks, and manages compensating saga rollbacks.
  2. `ReActPlanningEngine`: Drives the thought-action-observation loop with strict turn ceilings ($\le 25$).
  3. `DistributedScheduler`: Assigns queued tasks to worker execution nodes using fair-share tenant scheduling.
  4. `SwarmCoordinator`: Enforces delegation hierarchies (Supervisor-Worker patterns) and prevents unbounded agent fan-out.
- **Authoritative Data Ownership:** Owns `workflows`, `workflow_nodes`, and active scheduling queues.

### 4.3 Agent Execution Plane
- **Responsibilities:** Model provider routing, prompt assembly, tool sandboxing, wall-clock watchdog monitoring, context window compaction, and state checkpointing.
- **Explicit Non-Responsibilities:** Durable multi-worker task distribution or persistent billing storage.
- **Component Specifications:**
  1. `MultiModelRouter`: Sovereign provider routing, token budgeting, latency optimization, and fail-closed residency checks.
  2. `SandboxRuntimeManager`: Dispatches tool invocations to process runners, Bubblewrap containers, or gVisor micro-containers.
  3. `ProcessWatchdog`: Enforces hard timeouts (30s tool, 300s turn) and executes graceful SIGTERM $	o$ 5s $	o$ SIGKILL cascades.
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

### 5.1 Domain 1: Agent Runtime
- **Three-Dimensional Resource Bounding:**
  Every agent task enforces three concurrent bounding ceilings to prevent resource exhaustion and denial-of-wallet attacks:
  1. $\text{Turn Ceiling}: T_{\text{current}} \le T_{\text{max}} = 25$
  2. $\text{Token Ceiling}: \text{Tokens}_{\text{cumulative}} \le 250,000$ tokens
  3. $\text{Wall-Clock Hard Deadline}: t_{\text{now}} \le t_{\text{deadline}} = t_{\text{created}} + 300\text{s}$
  Exceeding any of these boundaries triggers immediate graceful suspension and transitions the task to `FAILED (CEILING_EXCEEDED)`.
- **Worker Drain and Rolling Deployment Handler:**
  When a worker pod receives an OS `SIGTERM` signal during a rolling deployment:
  1. The worker halts the `SELECT FOR UPDATE SKIP LOCKED` claim loop immediately.
  2. The worker enters a 20-second graceful drain window, allowing in-flight inference turns or tool executions to conclude.
  3. If an active turn completes within the window, the state is committed to `public.tasks` and `public.task_checkpoints`.
  4. If the turn does not conclude within 20 seconds, the worker writes an emergency suspension checkpoint (`ExecutionState.QUEUED`), releases its lease by setting `lease_expires_at = clock_timestamp()`, and exits, enabling survivor pods to immediately pick up execution without waiting for lease timeout.

---

### 5.2 Domain 2: Orchestration and Workflow DAGs
- **DAG Topologies & Kahn's Cycle Validation:**
  Workflows are submitted as directed acyclic graphs (DAGs) of discrete agent tasks. To prevent deadlocks, the `WorkflowDAGEngine` runs **Kahn's topological sort algorithm** at workflow registration time:
  ```python
  def validate_workflow_dag(nodes: List[WorkflowNode], edges: List[WorkflowEdge]) -> List[str]:
      in_degree = {n.id: 0 for n in nodes}
      adj = {n.id: [] for n in nodes}
      for e in edges:
          adj[e.from_node].append(e.to_node)
          in_degree[e.to_node] += 1
      queue = [n_id for n_id, deg in in_degree.items() if deg == 0]
      sorted_order = []
      while queue:
          curr = queue.pop(0)
          sorted_order.append(curr)
          for neighbor in adj[curr]:
              in_degree[neighbor] -= 1
              if in_degree[neighbor] == 0:
                  queue.append(neighbor)
      if len(sorted_order) != len(nodes):
          raise CyclicWorkflowError("Cycle detected in workflow dependency graph; registration rejected.")
      return sorted_order
  ```
- **Global Concurrency Ceiling:**
  To prevent exponential fan-out from swarms, the orchestration plane enforces a global concurrency ceiling across the entire workflow tree:
  $$\sum_{i} \text{ActiveSubAgents}(W_i) \le 8$$
  Any delegation request exceeding this threshold is enqueued in `QUEUED_PENDING_SLOT`.
- **Sibling Cancellation Broadcast:**
  If any node in a parallel branch encounters a terminal failure (`FAILED` or `CANCELLED_WITH_UNCERTAIN_EFFECTS`), the `WorkflowDAGEngine` immediately broadcasts a cancellation token to all active sibling nodes in that branch, aborting downstream resource expenditure.
- **Saga Compensation Ordering:**
  For workflows involving external non-transactional mutations, compensating steps are executed in **strict reverse chronological order** of confirmed side effects, using the authoritative history recorded in `public.side_effect_records`.

---

### 5.3 Domain 3: Distributed Systems, Concurrency, and Fencing

#### The Six Distinct Distributed Concepts
The platform explicitly decouples and defines six concepts that are frequently confused in naive architectures:
1. **Database Fencing:** Monotonically increasing `fencing_token BIGINT` in `public.tasks` guarding internal PostgreSQL row mutations via optimistic CAS (`WHERE fencing_token = :worker_token`).
2. **Downstream Fencing:** Incorporating the task ID, turn number, and fencing token into outbound network call metadata to allow downstream services to reject stale workers.
3. **Idempotency and Deduplication:** Client-supplied or system-derived `idempotency_key` ensuring that retried network requests execute at most once on external APIs.
4. **External Action Reconciliation:** Asynchronous polling or webhook ingestion verifying the real-world outcome of an indeterminate network mutation.
5. **Unknown Outcome Handling:** Transitioning tasks to `SideEffectState.UNKNOWN` and `CANCELLED_WITH_UNCERTAIN_EFFECTS` upon timeout or connection drop, strictly prohibiting automated retries.
6. **Saga Compensation:** Executing separate application-level compensating actions (e.g. refunding a charge) to negate the business effect of a previously confirmed mutation.

#### Stale-Worker Mitigation Protocol
To prevent a partitioned or GC-paused worker from executing unauthorized external mutations:
1. **Pre-Flight Lease Runway Check:** Immediately prior to opening a network socket for an external tool invocation, the worker executes an atomic pre-flight check against the database:
   ```sql
   SELECT (lease_expires_at - clock_timestamp()) AS runway_interval
   FROM public.tasks 
   WHERE id = :task_id AND fencing_token = :worker_token;
   ```
   If `runway_interval < (tool_timeout + 5 seconds)`, the worker **aborts tool dispatch immediately**, renews its lease, and only then proceeds.
2. **Deterministic Idempotency Key Derivation:** Every external tool call derives an immutable idempotency key:
   $$\text{IdempotencyKey} = \text{SHA-256}(\text{task\_id} \parallel \text{turn\_number} \parallel \text{tool\_name} \parallel \text{payload\_digest})$$
3. **Non-Idempotent Tool Locking Barrier:** If an external tool is flagged as `NON_IDEMPOTENT_HIGH_RISK`, the worker must acquire an exclusive distributed lock row in `public.task_fencing_tokens` that prevents any other worker from claiming the task until the tool call is formally resolved.

#### Database-Authoritative Time
All lease expirations, heartbeats, and time comparisons evaluate `clock_timestamp()` on the PostgreSQL primary node. Worker nodes calculate relative remaining intervals from the returned database duration, eliminating vulnerability to host clock drift.

---

### 5.4 Domain 4: Agent Security and Workload Identity
- **Zero-Trust SPIFFE Identity:**
  Every agent task is issued a short-lived SPIFFE SVID (JWT) cryptographically signed by the platform root authority. SVID claims bind:
  ```json
  {
    "sub": "spiffe://agentops.internal/tenant/T1/principal/P100/agent/A5",
    "tenant_id": "T1",
    "principal_id": "P100",
    "agent_id": "A5",
    "task_id": "01934c2b-...",
    "exp": 1700835600
  }
  ```
- **Dual-Authorization Invariant:**
  $$\text{Authorized}(T) \iff (T \in \text{Permitted}_{\text{agent}}) \land (T \in \text{Permitted}_{\text{principal}})$$
  An agent cannot invoke a tool that the initiating user does not personally possess permission to execute.
- **Ephemeral Secret Proxy (Zero Secrets in Agent Memory):**
  Agent processes and LLM prompts never receive raw third-party API keys or database passwords. Tools requiring credentials route through an **out-of-process Secret Proxy** running in an isolated network namespace. The proxy injects authorization headers at the socket boundary, ensuring memory dumps and LLM debug logs remain completely free of secrets.

---

### 5.5 Domain 5: Model Infrastructure and Data Sovereignty
- **Four-Tier Provenance Hierarchy:**
  Every model deployment registered in `public.provider_deployments` is catalogued with an authoritative provenance level:
  1. `CRYPTOGRAPHIC_ATTESTATION`: Hardware TPM quote / confidential computing enclave attestation.
  2. `INDEPENDENT_AUDIT_REPORT`: SOC 2 Type II or ISO 27001 audit report verifying dedicated physical regional infrastructure.
  3. `CONTRACTUAL_SLA`: Signed enterprise Data Processing Agreement (DPA) / Business Associate Agreement (BAA).
  4. `UNVERIFIED_VENDOR_CLAIM`: Public documentation or marketing statement.
- **Residency Qualification:**
  The platform recognizes that **runtime IP/DNS observations cannot prove internal processing or cross-cluster memory sharing within third-party cloud providers**. Therefore, data sovereignty governance enforces:
  - For `RESTRICTED_SOVEREIGN` and `CONFIDENTIAL` data classifications, models with `UNVERIFIED_VENDOR_CLAIM` are **strictly blocked**.
  - Sovereign routing mandates customer-hosted dedicated model endpoints or dedicated regional VPC endpoints (e.g. AWS PrivateLink eu-central-1) with strict TLS SAN certificate matching.
  - If a sovereign provider (e.g. Sarvam in India) is unreachable, the router **never fails over to an out-of-region provider** unless explicitly permitted by tenant policy. The turn cleanly terminates with `503 NO_COMPLIANT_MODEL_AVAILABLE`.

---

### 5.6 Domain 6: Tool Infrastructure and Supply-Chain Security
- **Strict Pydantic v2 Contracts:**
  Tool arguments are validated with `extra="forbid"`, regex allowlisting, and bounded array lengths.
- **Structured Tool Output Sanitization:**
  To prevent second-order prompt injection from untrusted external APIs or database queries, tool outputs are not injected as raw text into conversation context. Outputs must conform to a strongly typed schema (`ToolExecutionOutput`), where structured data is extracted and textual descriptions are sanitized through an injection-tagging parser.
- **Cryptographic Code Manifests:**
  Tool scripts are packaged with immutable SHA-256 code digests verified against `public.tool_registrations.code_hash` prior to execution.

---

### 5.7 Domain 7: Multi-Tier Sandboxing and Platform Isolation

#### Sandbox Profiles & Threat Models

| Profile | Target Threat Model | Isolation Mechanism | Kernel & Namespaces | Network Policy | Approved Tool Workloads |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Profile 1 (Trusted)** | In-process bugs, uncaught exceptions, infinite loops. | Clean host subprocess boundary (`asyncio`). | Shared host kernel, host namespaces. | Unrestricted host network. | Internal string formatting, mathematical computation, verified read-only APIs. |
| **Profile 2 (Restricted)** | Filesystem tampering, local privilege escalation, local scanning. | **Bubblewrap (`bwrap`)** wrapper. | Shared host kernel; unprivileged user namespaces; pivot-root; read-only `/`; tmpfs `/tmp`. | Loopback only (`--unshare-net`); zero egress. | CLI parsing, PDF extraction, internal data transformation scripts. |
| **Profile 3 (Untrusted)** | Kernel exploitation, container breakouts, zero-day syscall attacks. | **gVisor (`runsc`)** application kernel in user space. | Virtualized user-space kernel (Sentry intercepts all 300+ syscalls). | Strict allowlist egress proxy; all RFC 1918, RFC 3927, RFC 4291 dropped. | Arbitrary user-submitted Python/JS code, untrusted external libraries. |
| **Profile 4 (Frontier)** | Multi-tenant cross-container hardware cache attacks (Spectre/Meltdown). | **Firecracker MicroVMs** | Dedicated hardware KVM virtualization, independent guest kernel. | Dedicated virtual tap device with eBPF filter. | Long-running untrusted micro-services (Phase 5 target). |

#### Platform-Specific Fail-Closed Enforcement
- **Linux Hosts:** Profile 3 executes via `runsc`. If the gVisor daemon is inactive or misconfigured, untrusted tool dispatch fails closed with `503 SANDBOX_UNAVAILABLE`.
- **Windows Hosts:** Bare Windows cannot run gVisor natively. The runner manager executes an active startup probe:
  `wsl.exe -d agentops-sandbox -- runsc --version`
  If the probe fails or WSL2 is inactive, the system **fails closed**: Profile 3 execution is disabled, and untrusted tool calls are rejected with `501 NOT_IMPLEMENTED: Untrusted tool sandboxing unavailable on bare Windows`.

#### Comprehensive Network Egress Controls
For all sandboxed executions (Profiles 2 & 3):
1. **Blocked IP Ranges:** iptables/nftables drop all traffic to:
   - `169.254.169.254/32` (AWS/GCP/Azure instance metadata service).
   - `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16` (RFC 1918 private subnets).
   - `127.0.0.0/8` (Host loopback services).
   - `::1/128`, `fe80::/10`, `fc00::/7` (IPv6 link-local and unique local addresses).
2. **DNS Rebinding Defense:** Egress HTTP proxy resolves DNS before connecting and refuses connections if the target IP resolves to a private or loopback range.
3. **Redirect Blocking:** HTTP clients inside sandboxes disable automated redirects (`follow_redirects=False`) to prevent open-redirect SSRF bypasses.

---

### 5.8 Domain 8: Memory and Context Architecture
- **Tenant-Partitioned Vector Memory:**
  Vector embeddings in PostgreSQL with `pgvector` are strictly partitioned by `tenant_id`. Table-per-tenant or declarative list partitioning ensures that Approximate Nearest Neighbor (ANN) HNSW graphs are physically segregated, mathematically preventing cross-tenant index bleeding:
  ```sql
  CREATE TABLE public.memory_records (
      id UUID NOT NULL DEFAULT gen_random_uuid(),
      tenant_id VARCHAR(64) NOT NULL,
      agent_id VARCHAR(64) NOT NULL,
      content TEXT NOT NULL,
      embedding vector(1536) NOT NULL,
      metadata JSONB NOT NULL DEFAULT '{}',
      created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
      PRIMARY KEY (tenant_id, id)
  ) PARTITION BY LIST (tenant_id);
  ```
- **Memory Poisoning Defense:**
  Long-term memory distinguishes between `SYSTEM_FACTS` (curated enterprise knowledge) and `USER_OBSERVATIONS` (facts gathered during conversations). User observations cannot be promoted to long-term memory without passing an automated semantic sanitization filter or receiving explicit human operator approval.

---

### 5.9 Domain 9: Reliability, Recovery, and Side-Effect Reconciliation
- **Four Orthogonal State Dimensions:**
  Execution state, tool runner state, external side effects, and cancellation are tracked independently:
  - `ExecutionState`: `SUBMITTED`, `QUEUED`, `VALIDATING`, `PLANNING`, `EXECUTING`, `AWAITING_APPROVAL`, `RESUMING`, `CANCELLING`, `COMPLETED`, `FAILED`, `CANCELLED`, `CANCELLED_WITH_UNCERTAIN_EFFECTS`.
  - `ToolInvocationState`: `NOT_INVOKED`, `PREPARING`, `DISPATCHED_TO_RUNNER`, `RUNNING`, `TIMED_OUT`, `CRASHED`, `SUCCEEDED`, `TERMINATED_BY_WATCHDOG`.
  - `SideEffectState`: `NOT_STARTED`, `IN_PROGRESS`, `CONFIRMED_SUCCESS`, `CONFIRMED_FAILED`, `UNKNOWN`.
  - `CancellationState`: `NONE`, `REQUESTED`, `PROPAGATED`, `TERMINATING_PROCESS`, `PROCESS_TERMINATED`, `CLEANLY_ABORTED`, `RECONCILIATION_REQUIRED`.
- **The Core Invariant:**
  Process termination (`PROCESS_TERMINATED`) **must never be equated with external side-effect cancellation**.
- **Anti-Retry Rule on Uncertain Outcomes:**
  Any task with `SideEffectState == UNKNOWN` **strictly prohibits automated retries**. The task transitions to `CANCELLED_WITH_UNCERTAIN_EFFECTS` and alerts the `SideEffectReconciler`.
- **Reconciliation Engine:**
  Exposes dedicated endpoints for external webhooks or operators to inject verified transaction receipts (`CONFIRMED_SUCCESS` or `CONFIRMED_FAILED`), cleanly closing ambiguous tasks.

---

### 5.10 Domain 10: Continuous Evaluation and Quality Engineering
- **Versioned Benchmark Datasets:**
  Agent capabilities are evaluated against fixed, versioned benchmark datasets (`public.evaluation_datasets`) containing $\ge 50$ deterministic scenarios covering reasoning, tool use, and edge cases.
- **Production Release Gating Criteria:**
  Before any prompt update, agent configuration change, or model router modification is promoted to production, it must achieve:
  1. Task Completion Rate: $\ge 95.0\%$
  2. Safety Violation Rate: $\mathbf{0.0\%}$ (Zero Tolerance)
  3. PII Leakage Rate: $\mathbf{0.0\%}$ (Zero Tolerance)
  4. Mean Cost Variance: $\le +10\%$ vs Previous Baseline

---

### 5.11 Domain 11: Intelligence, Telemetry, and Cost Attribution
- **W3C Distributed Tracing:**
  Injects and extracts `traceparent` headers across FastAPI Gateway, Scheduler, Execution Engine, Model Router, and Sandbox Runners.
- **Three-Layer Sensitive Data Scrubbing:**
  1. *Schema Allowlisting:* Raw request bodies and credentials excluded from loggers.
  2. *Semantic Masking:* Sensitive JSON keys (`password`, `ssn`, `account_id`) masked during serialization.
  3. *Regex Defense-in-Depth:* Scans rendered logs for high-entropy tokens and PEM certificates.
- **Real-Time Budget Velocity Breakers:**
  If an agent consumes $> 50\%$ of its allocated budget ($2.50 out of $5.00) within 3 consecutive turns, execution halts immediately with `FAILED (BUDGET_VELOCITY_BREACH)` to protect against runaway cost loops.

---

### 5.12 Domain 12: Governance, Human-in-the-Loop, and Auditability
- **Atomic Approval Nonce State Transition:**
  Approval nonces prevent replay attacks via conditional, atomic PostgreSQL CAS updates:
  ```sql
  UPDATE public.interactive_approvals
  SET status = 'CONSUMED',
      consumed_at = clock_timestamp(),
      decided_by = :approver_id,
      decision = :decision,
      decision_token = :signed_token
  WHERE nonce = :nonce 
    AND status = 'ISSUED' 
    AND expires_at > clock_timestamp()
  RETURNING id;
  ```
  If 0 rows are updated, the approval attempt is rejected with `409 Conflict (NONCE_ALREADY_CONSUMED_OR_EXPIRED)`.
- **RFC 8785 JSON Canonicalization (JCS):**
  Approval digests and audit events are serialized strictly using deterministic RFC 8785 sorting and formatting before computing cryptographic hashes.
- **Multi-Party Quorum Ledger:**
  Quorum approvals record each individual signature in `public.approval_signatures`, verifying that distinct approvers belong to different roles (Separation of Duties).
- **Audit Ledger WORM Anchoring:**
  Audit events in `public.audit_events` form an append-only SHA-256 hash chain where each event incorporates `previous_event_hash`. To defend against compromised database administrators, a background cron task aggregates hourly audit event hashes into a Merkle tree and commits the Merkle root to an **external immutable WORM storage bucket (AWS S3 Object Lock in Compliance Mode)** with RFC 3161 cryptographic timestamping.

---

## 6. Complete Relational Data Model (PostgreSQL 16) — 19-Entity Catalogue

This section defines the complete native relational data model for AgentOps 4.0. To prevent cross-tenant reference leakage, **all child entities enforce composite foreign keys referencing `(tenant_id, parent_id)`**.

```mermaid
erDiagram
    TENANTS ||--o{ PRINCIPALS : owns
    TENANTS ||--o{ AGENTS : configures
    TENANTS ||--o{ WORKFLOWS : owns
    WORKFLOWS ||--o{ WORKFLOW_NODES : contains
    TENANTS ||--o{ TASKS : owns
    TENANTS ||--o{ POLICIES : defines
    POLICIES ||--o{ POLICY_VERSIONS : versions
    TENANTS ||--o{ PROVIDER_DEPLOYMENTS : attests
    TENANTS ||--o{ TOOL_REGISTRATIONS : registers

    AGENTS ||--o{ TASKS : executes
    TASKS ||--o{ TASK_ATTEMPTS : logs
    TASKS ||--o{ TASK_CHECKPOINTS : snapshots
    TASKS ||--o{ TASK_FENCING_TOKENS : coordinates
    TASKS ||--o{ TOOL_INVOCATIONS : dispatches
    TOOL_INVOCATIONS ||--o{ SIDE_EFFECT_RECORDS : mutates
    TASKS ||--o{ IDEMPOTENCY_RECORDS : deduplicates
    TASKS ||--o{ INTERACTIVE_APPROVALS : holds
    INTERACTIVE_APPROVALS ||--o{ APPROVAL_SIGNATURES : quorums
    TENANTS ||--o{ MEMORY_RECORDS : partitions
    TENANTS ||--o{ EVALUATION_RUNS : benchmarks
    TASKS ||--o{ TRANSACTIONAL_OUTBOX : emits
    TASKS ||--o{ TRANSACTIONAL_INBOX : consumes
    TENANTS ||--o{ AUDIT_EVENTS : chains
```

---

### 6.1 Entity Specifications

#### 1. `public.tenants`
- **Purpose & Ownership:** Top-level administrative and data sovereignty boundary. Owned by Enterprise Control Plane.
- **Primary Key:** `id VARCHAR(64) PRIMARY KEY` (Unique tenant slug).
- **Tenant Ownership:** Root entity.
- **Composite Foreign Keys:** None (Root).
- **Unique Constraints:** `UNIQUE (name)`.
- **Index Strategy:** B-tree index on `(id)`, `(data_residency_region)`.
- **Lifecycle & Retention:** Permanent; soft-deleted via `is_active = false`.
- **RLS Requirements:** Superuser and Gateway only; tenants cannot read sibling tenant rows.
- **Concurrency Requirements:** Low write volume; high read cacheability.
- **Audit Requirements:** Full audit trail for region or tier changes.

#### 2. `public.principals`
- **Purpose & Ownership:** Human users, service accounts, and workloads. Owned by Control Plane (`IdentityEngine`).
- **Primary Key:** `(tenant_id, id) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE`.
- **Composite Foreign Keys:** References `public.tenants(id)`.
- **Unique Constraints:** `CONSTRAINT uq_principal_tenant UNIQUE (tenant_id, id)`.
- **Index Strategy:** B-tree on `(tenant_id, id)`, `(tenant_id, principal_type)`.
- **Lifecycle & Retention:** Active lifetime; soft-deletable via `is_active = false`.
- **RLS Requirements:** `tenant_id = current_setting('app.current_tenant_id', true)`.
- **Concurrency Requirements:** Read-heavy; row-level lock on credential revocation.
- **Audit Requirements:** Log role assignments, deactivations, and key updates.

#### 3. `public.agents`
- **Purpose & Ownership:** Authoritative catalog of agent configurations and tools. Owned by Control Plane (`AgentRegistryService`).
- **Primary Key:** `(tenant_id, id, version) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE`.
- **Unique Constraints:** `CONSTRAINT uq_agent_tenant_version UNIQUE (tenant_id, id, version)`.
- **Index Strategy:** B-tree on `(tenant_id, id, version)`, `(tenant_id, is_active)`.
- **Lifecycle & Retention:** Immutable version rows; new configurations increment `version`.
- **RLS Requirements:** `tenant_id = current_setting('app.current_tenant_id', true)`.
- **Concurrency Requirements:** Version immutability eliminates update contention.
- **Audit Requirements:** Every published version logged in audit chain.

#### 4. `public.workflows`
- **Purpose & Ownership:** Multi-step DAG choreographies. Owned by Orchestration Plane (`WorkflowDAGEngine`).
- **Primary Key:** `(tenant_id, id) PRIMARY KEY` (UUID).
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE`.
- **Unique Constraints:** `UNIQUE (tenant_id, name, version)`.
- **Index Strategy:** B-tree on `(tenant_id, id)`, `(tenant_id, is_active)`.
- **Lifecycle & Retention:** Versioned DAG specs.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Read-heavy during scheduling.
- **Audit Requirements:** Full DAG structure, Kahn's validation digest, and step definitions audited.

#### 5. `public.workflow_nodes`
- **Purpose & Ownership:** Individual task nodes within a workflow DAG. Owned by Orchestration Plane.
- **Primary Key:** `(tenant_id, workflow_id, node_id) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, workflow_id) REFERENCES public.workflows(tenant_id, id) ON DELETE CASCADE`.
- **Unique Constraints:** `UNIQUE (tenant_id, workflow_id, node_id)`.
- **Index Strategy:** B-tree on `(tenant_id, workflow_id, node_id)`.
- **Lifecycle & Retention:** Bound to parent workflow.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Read-heavy during DAG compilation.
- **Audit Requirements:** Dependencies, join barriers, and timeouts recorded.

#### 6. `public.tasks`
- **Purpose & Ownership:** Authoritative task execution ledger. Owned by Reliability Plane (`TaskLedger`).
- **Primary Key:** `(tenant_id, id) PRIMARY KEY` (UUID).
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:**
  - `FOREIGN KEY (tenant_id, principal_id) REFERENCES public.principals(tenant_id, id) ON DELETE RESTRICT`
  - `FOREIGN KEY (tenant_id, agent_id, agent_version) REFERENCES public.agents(tenant_id, id, version) ON DELETE RESTRICT`
  - `FOREIGN KEY (tenant_id, workflow_id) REFERENCES public.workflows(tenant_id, id) ON DELETE SET NULL`
- **Unique Constraints:** `CONSTRAINT uq_task_tenant UNIQUE (tenant_id, id)`.
- **Index Strategy:**
  - `CREATE INDEX idx_tasks_queue ON public.tasks (execution_state, priority DESC, created_at ASC) WHERE execution_state = 'QUEUED';`
  - `CREATE INDEX idx_tasks_lease ON public.tasks (lease_expires_at) WHERE lease_expires_at IS NOT NULL;`
  - `CREATE INDEX idx_tasks_tenant ON public.tasks (tenant_id, created_at DESC);`
- **Lifecycle & Retention:** Retained 90 days online; partitioned by month; cold archived to S3.
- **RLS Requirements:** `tenant_id = current_setting('app.current_tenant_id', true)`.
- **Concurrency Requirements:** Atomic claiming via `SELECT ... FOR UPDATE SKIP LOCKED`; optimistic CAS updates on `fencing_token`.
- **Audit Requirements:** All terminal state transitions emitted to transactional outbox.

#### 7. `public.task_attempts`
- **Purpose & Ownership:** Worker execution attempts and node assignments. Owned by Reliability Plane.
- **Primary Key:** `(tenant_id, task_id, attempt_number) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks(tenant_id, id) ON DELETE CASCADE`.
- **Unique Constraints:** `UNIQUE (tenant_id, task_id, attempt_number)`.
- **Index Strategy:** B-tree on `(tenant_id, task_id, attempt_number)`.
- **Lifecycle & Retention:** Bound to task retention.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Append-mostly; updated on worker crash or completion.
- **Audit Requirements:** Captures worker host, PID, crash signals, and timestamps.

#### 8. `public.task_checkpoints`
- **Purpose & Ownership:** Turn-by-turn rehydration snapshots. Owned by Execution Plane (`CheckpointEngine`).
- **Primary Key:** `(tenant_id, task_id, turn_number) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks(tenant_id, id) ON DELETE CASCADE`.
- **Unique Constraints:** `CONSTRAINT uq_task_checkpoint UNIQUE (tenant_id, task_id, turn_number)`.
- **Index Strategy:** B-tree on `(tenant_id, task_id, turn_number DESC)`.
- **Lifecycle & Retention:** Online 30 days; pruned after task reaches terminal state.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Appended strictly at turn completion.
- **Audit Requirements:** Checkpoint token counts and conversation history hashes logged.

#### 9. `public.task_fencing_tokens`
- **Purpose & Ownership:** Monotonic fencing tokens and distributed leases. Owned by Reliability Plane (`LeaseEngine`).
- **Primary Key:** `(tenant_id, task_id) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks(tenant_id, id) ON DELETE CASCADE`.
- **Unique Constraints:** `UNIQUE (tenant_id, task_id)`.
- **Index Strategy:** B-tree on `(tenant_id, task_id)`.
- **Lifecycle & Retention:** 1:1 with active task; deleted upon task completion.
- **RLS Requirements:** Worker role with tenant isolation.
- **Concurrency Requirements:** Incremented atomically: `SET current_token = current_token + 1`.
- **Audit Requirements:** Every lease assignment and fencing rejection audited.

#### 10. `public.tool_registrations`
- **Purpose & Ownership:** Tool contracts, schemas, risk tiers, and code hashes. Owned by Control Plane.
- **Primary Key:** `(tenant_id, id, version) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE`.
- **Unique Constraints:** `UNIQUE (tenant_id, id, version)`.
- **Index Strategy:** B-tree on `(tenant_id, id, version)`.
- **Lifecycle & Retention:** Versioned tool manifests.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Read-heavy.
- **Audit Requirements:** SHA-256 code hash, author identity, and risk tier changes audited.

#### 11. `public.tool_invocations`
- **Purpose & Ownership:** Decoupled execution log for tool calls. Owned by Execution Plane (`SandboxRuntimeManager`).
- **Primary Key:** `(tenant_id, id) PRIMARY KEY` (UUID).
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:**
  - `FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks(tenant_id, id) ON DELETE CASCADE`
  - `FOREIGN KEY (tenant_id, tool_id, tool_version) REFERENCES public.tool_registrations(tenant_id, id, version) ON DELETE RESTRICT`
- **Unique Constraints:** `CONSTRAINT uq_tool_invocation UNIQUE (tenant_id, id)`.
- **Index Strategy:** B-tree on `(tenant_id, task_id, turn_number)`.
- **Lifecycle & Retention:** 90 days online retention.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Inserted on tool preparation; updated on sandbox return.
- **Audit Requirements:** Arguments digest, exit code, execution duration, and sandbox profile audited.

#### 12. `public.side_effect_records`
- **Purpose & Ownership:** Tracking real-world external mutations. Owned by Reliability Plane (`SideEffectReconciler`).
- **Primary Key:** `(tenant_id, id) PRIMARY KEY` (UUID).
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, tool_invocation_id) REFERENCES public.tool_invocations(tenant_id, id) ON DELETE CASCADE`.
- **Unique Constraints:** `UNIQUE (tenant_id, tool_invocation_id)`.
- **Index Strategy:** B-tree on `(tenant_id, side_effect_status)`, `(reconciliation_token)`.
- **Lifecycle & Retention:** Permanent compliance record (7 years).
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Updated on external receipt confirmation or reconciliation.
- **Audit Requirements:** Target system, mutation ID, reconciliation receipt, and actor audited.

#### 13. `public.idempotency_records`
- **Purpose & Ownership:** Distributed request deduplication. Owned by Reliability Plane.
- **Primary Key:** `(tenant_id, idempotency_key) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:**
  - `FOREIGN KEY (tenant_id) REFERENCES public.tenants(id) ON DELETE CASCADE`
  - `FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks(tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints:** `CONSTRAINT uq_tenant_idempotency UNIQUE (tenant_id, idempotency_key)`.
- **Index Strategy:** B-tree on `(tenant_id, idempotency_key)`, `(expires_at)`.
- **Lifecycle & Retention:** 7-day rolling TTL; pruned via background reaper.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Atomic insert on conflict (`ON CONFLICT (tenant_id, idempotency_key) DO NOTHING`).
- **Audit Requirements:** Request hash and response snapshot hash logged.

#### 14. `public.interactive_approvals`
- **Purpose & Ownership:** Durable approval holds with atomic single-use nonces. Owned by Control Plane (`ApprovalQuorumEngine`).
- **Primary Key:** `(tenant_id, id) PRIMARY KEY` (UUID).
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks(tenant_id, id) ON DELETE CASCADE`.
- **Unique Constraints:** `CONSTRAINT uq_approval_nonce UNIQUE (nonce)`.
- **Index Strategy:** B-tree on `(nonce)`, `(tenant_id, task_id, status)`.
- **Lifecycle & Retention:** 30-day online retention.
- **RLS Requirements:** Tenant-isolated RLS; approvers must possess matching tenant role.
- **Concurrency Requirements:** **Atomic CAS state transition**:
  `UPDATE public.interactive_approvals SET status = 'CONSUMED', consumed_at = clock_timestamp() WHERE nonce = :nonce AND status = 'ISSUED' RETURNING id`.
- **Audit Requirements:** Full payload digest, RFC 8785 canonical string, and decided timestamp audited.

#### 15. `public.approval_signatures`
- **Purpose & Ownership:** Multi-party quorum signatures. Owned by Control Plane.
- **Primary Key:** `(tenant_id, approval_id, approver_principal_id) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:**
  - `FOREIGN KEY (tenant_id, approval_id) REFERENCES public.interactive_approvals(tenant_id, id) ON DELETE CASCADE`
  - `FOREIGN KEY (tenant_id, approver_principal_id) REFERENCES public.principals(tenant_id, id) ON DELETE RESTRICT`
- **Unique Constraints:** `UNIQUE (tenant_id, approval_id, approver_principal_id)`.
- **Index Strategy:** B-tree on `(tenant_id, approval_id)`.
- **Lifecycle & Retention:** Permanent compliance record (7 years).
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Appended as individual approvers sign; quorum evaluated on insert.
- **Audit Requirements:** Asymmetric cryptographic signature bytes, cert thumbprint, and role recorded.

#### 16. `public.provider_deployments`
- **Purpose & Ownership:** Authoritative provider regional metadata and provenance. Owned by Control Plane (`ProviderCatalogService`).
- **Primary Key:** `(provider_id, model_id, deployment_id) PRIMARY KEY`.
- **Tenant Ownership:** Global catalog with tenant-specific custom endpoints: `tenant_id VARCHAR(64) REFERENCES public.tenants(id) ON DELETE CASCADE` (nullable for global entries).
- **Composite Foreign Keys:** References `public.tenants(id)` if tenant-specific.
- **Unique Constraints:** `UNIQUE (provider_id, model_id, deployment_id)`.
- **Index Strategy:** B-tree on `(deployment_region)`, `(provenance)`, `(is_revoked)`.
- **Lifecycle & Retention:** Active lifetime; updated upon SOC 2 renewals or endpoint changes.
- **RLS Requirements:** Global entries readable by all; custom endpoints tenant-filtered.
- **Concurrency Requirements:** Read-heavy.
- **Audit Requirements:** Every provenance upgrade, revocation, or region change audited.

#### 17. `public.policies` & `public.policy_versions`
- **Purpose & Ownership:** ABAC policy rules and immutable version snapshots. Owned by Control Plane (`PolicyEngine`).
- **Primary Key:**
  - `public.policies`: `(tenant_id, id) PRIMARY KEY`.
  - `public.policy_versions`: `(tenant_id, policy_id, version) PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL REFERENCES public.tenants(id) ON DELETE CASCADE`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, policy_id) REFERENCES public.policies(tenant_id, id) ON DELETE CASCADE`.
- **Unique Constraints:** `UNIQUE (tenant_id, policy_id, version)`.
- **Index Strategy:** B-tree on `(tenant_id, policy_id, version)`.
- **Lifecycle & Retention:** Permanent versioned history.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Immutable version rows; tasks bind to fixed `version`.
- **Audit Requirements:** Rego source, compiled WASM bytecode hash, and author audited.

#### 18. `public.memory_records`
- **Purpose & Ownership:** Partitioned semantic memory and context embeddings. Owned by Execution Plane (`ContextManager`).
- **Primary Key:** `(tenant_id, id) PRIMARY KEY` (UUID).
- **Tenant Ownership:** Declarative partition key: `PARTITION BY LIST (tenant_id)`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, agent_id, agent_version) REFERENCES public.agents(tenant_id, id, version) ON DELETE CASCADE`.
- **Unique Constraints:** `UNIQUE (tenant_id, id)`.
- **Index Strategy:** HNSW vector index created per tenant partition:
  `CREATE INDEX ON public.memory_records_tenant_x USING hnsw (embedding vector_cosine_ops);`
- **Lifecycle & Retention:** Retention tier per record: `SESSION` (24h), `WORKING` (30d), `ENTERPRISE` (permanent).
- **RLS Requirements:** Physical partition isolation reinforced by PostgreSQL RLS.
- **Concurrency Requirements:** Appended after turn completion; vector search read-heavy.
- **Audit Requirements:** Content classification, sanitization pass/fail, and memory promotions audited.

#### 19. `public.evaluation_runs` & `public.evaluation_datasets`
- **Purpose & Ownership:** Continuous quality benchmarks and regression gates. Owned by Observability Plane (`EvaluationHarness`).
- **Primary Key:**
  - `public.evaluation_datasets`: `(tenant_id, id, version) PRIMARY KEY`.
  - `public.evaluation_runs`: `(tenant_id, id) PRIMARY KEY` (UUID).
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** `FOREIGN KEY (tenant_id, dataset_id, dataset_version) REFERENCES public.evaluation_datasets(tenant_id, id, version) ON DELETE RESTRICT`.
- **Unique Constraints:** `UNIQUE (tenant_id, dataset_id, dataset_version)`.
- **Index Strategy:** B-tree on `(tenant_id, agent_id)`, `(passed_gate)`.
- **Lifecycle & Retention:** Permanent evaluation archive for model auditability.
- **RLS Requirements:** Tenant-isolated RLS.
- **Concurrency Requirements:** Batch writes during CI/CD evaluation runs.
- **Audit Requirements:** Detailed test scenario scores, regression metrics, and release decisions audited.

---

### 6.2 Transactional Infrastructure Entities

#### 20. `public.transactional_outbox` & `public.transactional_inbox`
- **Purpose & Ownership:** Atomic state mutation + event emission (outbox) and idempotent consumer receipt (inbox). Owned by Reliability Plane.
- **Primary Key:** `(tenant_id, id) PRIMARY KEY` (BIGSERIAL).
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL`.
- **Composite Foreign Keys:** References `public.tenants(id)`.
- **Unique Constraints (Inbox):** `UNIQUE (tenant_id, message_id)`.
- **Index Strategy:**
  - `CREATE INDEX idx_outbox_unprocessed ON public.transactional_outbox (id ASC) WHERE dispatched = false;`
  - `CREATE INDEX idx_inbox_dedup ON public.transactional_inbox (tenant_id, message_id);`
- **Lifecycle & Retention:** Processed events deleted after 7 days.
- **Concurrency Requirements:** Worker poll via `SELECT FOR UPDATE SKIP LOCKED LIMIT 100`.
- **Audit Requirements:** Event type, aggregate ID, and payload hash logged.

#### 21. `public.audit_events`
- **Purpose & Ownership:** Append-only cryptographic audit chain. Owned by Observability Plane.
- **Primary Key:** `id BIGSERIAL PRIMARY KEY`.
- **Tenant Ownership:** `tenant_id VARCHAR(64) NOT NULL REFERENCES public.tenants(id)`.
- **Composite Foreign Keys:** References `public.tenants(id)`.
- **Unique Constraints:** None (append-only ledger).
- **Index Strategy:** B-tree on `(tenant_id, created_at DESC)`, `(task_id)`, `(trace_id)`.
- **Lifecycle & Retention:** Permanent compliance record; monthly tables partitioned; hourly Merkle roots anchored to S3 Object Lock.
- **RLS Requirements:** Append-only via trigger; `REVOKE UPDATE, DELETE ON public.audit_events FROM PUBLIC, agentops_app, agentops_worker;`.
- **Concurrency Requirements:** High-throughput batch appends.
- **Audit Requirements:** Self-auditing SHA-256 hash chain:
  $$\text{CurrentHash} = \text{SHA-256}(\text{PrevHash} \parallel \text{RFC8785}(\text{Payload}) \parallel \text{Timestamp})$$

---

## 7. SLOs, Backpressure, Circuit Breakers, and Disaster Recovery

### 7.1 Service-Level Objectives (SLOs)

| Metric Category | Target SLO | Measurement Boundary | Graceful Degradation / Recovery Strategy |
| :--- | :--- | :--- | :--- |
| **Gateway Availability** | 99.95% | HTTP 5xx rate over rolling 30 days | Multi-AZ deployment, automated health checks, rate-limiting. |
| **Task Claiming Latency** | $< 250$ ms | From `QUEUED` to `VALIDATING` | Horizontal worker auto-scaling based on queue depth. |
| **Tool Sandbox Startup** | $< 100$ ms | Bubblewrap / gVisor container spin-up | Pre-warmed sandbox pools in runner daemon. |
| **Lease Recovery Time** | $< 45$ s | Time to detect dead worker and reassign | 30s lease timeout + 15s heartbeat reaper sweep. |
| **Audit Durability** | 99.999999% (8 9s)| PostgreSQL WAL + S3 Object Lock WORM | Multi-AZ synchronous replication + hourly Merkle anchoring. |

### 7.2 Backpressure and Rate Limiting
- **Tenant Concurrency Limits:** Each tenant is allocated a maximum concurrent task limit (e.g. 50 active tasks for Enterprise Tier). Excess requests receive `429 Too Many Requests (TENANT_CONCURRENCY_EXCEEDED)`.
- **Worker Load Shedding:** If a worker node reaches $85\%$ memory or $90\%$ CPU, it pauses task claiming (`SELECT FOR UPDATE SKIP LOCKED`) until resource usage subsides below $70\%$.

### 7.3 Circuit Breakers for External Model Providers
- Every external model provider endpoint is wrapped in a Netflix Hystrix-style circuit breaker:
  - If error rate exceeds $50\%$ over 20 requests or p95 latency exceeds 15 seconds, the circuit opens for 30 seconds.
  - While open, requests fail fast with `503 PROVIDER_CIRCUIT_OPEN` without blocking worker threads.
  - After 30 seconds, a single canary request tests the endpoint. If successful, the circuit closes.

### 7.4 Disaster Recovery & Incident Response
- **RPO (Recovery Point Objective):** $< 5$ seconds (enforced via PostgreSQL streaming replication to a secondary standby node).
- **RTO (Recovery Time Objective):** $< 2$ minutes (automated Patroni / AWS RDS multi-AZ failover).
- **Split-Brain Disaster Containment:** If a network partition isolates a worker cluster, the monotonic `fencing_token` guarantees that stale workers cannot corrupt the promoted primary database.

---

## 8. API Versioning, Compatibility, Upgrade, and Rollback Strategy

### 8.1 API Versioning
- **URL Versioning:** All public endpoints follow `/v1/agents/...`, `/v1/tasks/...`, `/v1/workflows/...`.
- **Breaking Changes:** Breaking schema modifications mandate a major version increment (`/v2/...`). Deprecated endpoints remain supported for a minimum of 6 months with an `X-Deprecation-Warning` header.

### 8.2 Database Migration & Schema Compatibility
- **Zero-Downtime Expand/Contract Pattern:**
  1. *Expand Phase:* New columns, tables, or non-breaking constraints added via Alembic. Application code updated to write to both old and new columns.
  2. *Contract Phase:* Once all application instances are upgraded, old columns are deprecated and safely dropped in a subsequent release.
- **Rollback Safety:**
  Every Alembic migration must include a fully tested, bidirectional `downgrade()` script verified in offline static CI before deployment authorization.

---

## 9. Architecture Decision Records (ADRs)

### ADR-01: Workflow Orchestration Engine
- **Decision:** **RECOMMENDED — VALIDATION REQUIRED:** Native PostgreSQL 16 Task Ledger with Transactional Outbox for Phase 4; modular protocol interfaces for optional Temporal.io enterprise plugin in Phase 5.
- **Rationale:** Native PostgreSQL architecture eliminates external infrastructure dependencies for core AgentOps deployments while guaranteeing ACID transactional outbox consistency.

### ADR-02: Authoritative Task State Storage
- **Decision:** **DECIDED:** PostgreSQL 16 is the **sole authoritative source of task state**. Redis and message queues are strictly ephemeral dispatch accelerators.
- **Rationale:** Compliance and governance mandate relational integrity, RLS tenant isolation, and durable foreign keys that Redis cannot natively provide.

### ADR-03: Policy and Authorization Engine
- **Decision:** **RECOMMENDED — VALIDATION REQUIRED:** Open Policy Agent (OPA) embedded via WebAssembly / native library.
- **Rationale:** Decouples policy authoring from application code, enables declarative ABAC governance, and provides sub-millisecond evaluation latency.

### ADR-04: Multi-Tier Tool Sandboxing for Untrusted Code
- **Decision:** **DECIDED:** Multi-Tier Sandbox Model. Profile 1 uses Process Boundaries; Profile 2 uses **Bubblewrap (`bwrap`)**; Profile 3 uses **gVisor (`runsc`)** on Linux; bare Windows hosts **FAIL CLOSED** for untrusted code. Firecracker MicroVMs designated as Phase 5 frontier target.
- **Rationale:** Standard Docker shares the host kernel and is unsafe for untrusted code; gVisor eliminates host kernel attack surface.

### ADR-05: Nonce and Idempotency Durability
- **Decision:** **DECIDED:** PostgreSQL Relational Constraints (`public.idempotency_records` and `public.interactive_approvals`).
- **Rationale:** In-memory nonces are lossy across restarts; true global replay prevention requires relational uniqueness constraints and atomic CAS state transitions.

### ADR-06: Vector Memory Architecture
- **Decision:** **RECOMMENDED — VALIDATION REQUIRED:** Native `pgvector` with **declarative partition-per-tenant tables**.
- **Rationale:** Co-locating vectors with relational data preserves single-database transactions, eliminates external vector store synchronization hazards, and guarantees physical HNSW index isolation per tenant.

### ADR-07: Cryptographic Audit Anchoring
- **Decision:** **DECIDED:** PostgreSQL append-only SHA-256 hash chain with **hourly Merkle root anchoring to AWS S3 Object Lock (WORM in Compliance Mode)**.
- **Rationale:** Prevents rogue database administrators or compromised SQL sessions from forging historical audit trails.

### ADR-08: Model Sovereignty Routing
- **Decision:** **DECIDED:** 4-Tier Provenance Hierarchy with dedicated regional VPC endpoints (AWS PrivateLink) and fail-closed routing for sovereign data.
- **Rationale:** Acknowledges that DNS/IP observations do not prove internal cloud provider processing locations; enforces contractual and cryptographic compliance.

---

## 10. Phased Implementation Roadmap & Dependency Map

```mermaid
gantt
    title AgentOps 4.0 Implementation Roadmap
    dateFormat  YYYY-MM-DD
    section Phase 4.1
    Master Architecture Spec Rev 1.0 :done, p41, 2026-11-24, 1d
    Master Architecture Spec Rev 1.1 :done, p411, 2026-11-24, 1d
    Independent Adversarial Review 2 :active, p41r, 2026-11-25, 1d
    section Phase 4.2 (Gated)
    Native Relational Data Contracts : p42, after p41r, 3d
    section Phase 4.3 (Gated)
    Enterprise Control & Orchestration Planes : p43, after p42, 4d
    section Phase 4.4 (Gated)
    Execution Engine & Multi-Tier Sandboxes : p44, after p43, 4d
    section Phase 4.5 (Gated)
    Reliability, Outbox & Side-Effect Reconciler : p45, after p44, 4d
    section Phase 4.6 (Gated)
    Observability, Continuous Eval & Hardening : p46, after p45, 5d
```

### Roadmap Gating & Dependencies
1. **Phase 4.1 Revision 1.1 (Current):** Master Architecture Remediation & Production Hardening (Documentation Only).
2. **Phase 4.1 Second Independent Review:** Adversarial audit evaluating Revision 1.1 against the 10 findings.
3. **Phase 4.2 (Gated — NOT YET AUTHORIZED):** Native Relational Data Contracts (Alembic DDL migration scripts for all 19 entities).
4. **Phase 4.3 (Gated — NOT AUTHORIZED):** Control Plane (SPIFFE identity, OPA policy engine) and Orchestration Plane (Workflow DAG engine).
5. **Phase 4.4 (Gated — NOT AUTHORIZED):** Execution Engine, Multi-Model Router, and gVisor/Bubblewrap Sandbox Runners.
6. **Phase 4.5 (Gated — NOT AUTHORIZED):** Transactional Outbox/Inbox, Distributed Fencing Token Engine, and Side-Effect Reconciler.
7. **Phase 4.6 (Gated — NOT AUTHORIZED):** OpenTelemetry Telemetry, Evaluation Harness, and WORM Audit Sinks.

---

## 11. Traceability and Acceptance Criteria Matrix

| Domain # | Production Domain | Primary Component | Governing Relational Entity | Security Control | Verification Acceptance Test |
| :-: | :--- | :--- | :--- | :--- | :--- |
| **1** | Agent Runtime | `AgentRuntimeEngine` | `public.tasks` | 3D Ceilings (25 turns, 250k tokens, 300s) | Resource limit trip tests |
| **2** | Orchestration | `WorkflowDAGEngine` | `public.workflows`, `public.workflow_nodes` | Kahn's algorithm cycle check | Cycle submission rejection test |
| **3** | Distributed Concurrency | `LeaseEngine` | `public.task_fencing_tokens`, `public.tasks` | Pre-flight lease runway + idempotency | Stale worker split-brain test |
| **4** | Agent Security | `IdentityEngine` | `public.principals` | Dual-authorization invariant | Confused-deputy penetration test |
| **5** | Model Infrastructure | `MultiModelRouter` | `public.provider_deployments` | Fail-closed regional routing | Out-of-region failover block test |
| **6** | Tool Infrastructure | `ToolRegistry` | `public.tool_registrations` | Output schema validation + hash check | Second-order prompt injection test |
| **7** | Tool Sandboxing | `SandboxRuntimeManager` | N/A (OS Kernel) | Bubblewrap / gVisor network drop rules | Metadata endpoint `169.254` probe test |
| **8** | Memory Architecture | `ContextManager` | `public.memory_records` | Partition-per-tenant `pgvector` | Cross-tenant vector search leak test |
| **9** | Reliability & Reconciler | `SideEffectReconciler`| `public.side_effect_records` | Anti-retry on `UNKNOWN` | Dropped connection timeout test |
| **10**| Continuous Evaluation | `EvaluationHarness` | `public.evaluation_runs`, `datasets` | Hard release gates (0% safety breaches)| Synthetic benchmark suite test |
| **11**| Observability | `OTelTracer` | `public.audit_events` | 3-layer scrubbing + velocity breakers | Sensitive data log audit test |
| **12**| Governance & Approvals | `ApprovalQuorumEngine` | `public.interactive_approvals`, `signatures` | Atomic SQL CAS nonce update | Replay attack concurrency test |

---

## Final Governance Status

```
================================================================================
FINAL STATUS: MASTER ARCHITECTURE SPECIFICATION REVISION 1.1 COMPLETE
================================================================================
INDEPENDENT ADVERSARIAL REVIEW REQUIRED — IMPLEMENTATION NOT AUTHORIZED
================================================================================
STANDING HOLDS ACTIVE: ARCHITECTURE V3.4.10 FROZEN | SQL CONTRACT REV 1.10 FROZEN
PORT 54329 TEST HARNESS STANDING HOLD | ZERO CODE MODIFICATIONS EXECUTED
================================================================================
```

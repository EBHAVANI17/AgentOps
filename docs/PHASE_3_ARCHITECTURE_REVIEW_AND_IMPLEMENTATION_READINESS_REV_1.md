# AGENTOPS PLATFORM — PHASE 3
# Independent Architecture Review & Implementation Readiness (Revision 1.0)
# Pre-Implementation Readiness Gate

**Document Identifier:** `PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1`  
**Target Repository:** [agentops-platform](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform)  
**Baseline Architecture:** `V3.4.10 — FROZEN`  
**SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`  
**Alembic Head:** `881bcb83d7fa (4 migrations)`  
**Stage 5 Harness Status:** `STRICTLY UNAUTHORIZED — HOLD`  
**Document Revision:** `Revision 1.0`  
**Date:** November 23, 2026  
**Review Type:** Independent Pre-Implementation Architectural Challenge & Technical Blueprint  

---

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO RUNTIME EXECUTION (HOLD)
> This document is an architectural specification and readiness assessment. **It does NOT authorize live execution, code implementation, Docker operations, or database connections.**
>
> - Architecture `V3.4.10` remains **FROZEN**.
> - SQL Contract `Revision 1.10` remains **UNCHANGED**.
> - Stage 5 Live PostgreSQL Test Harness remains **STRICTLY UNAUTHORIZED (HOLD)**.
> - All application code, test suites, and migrations remain **READ-ONLY**.

---

## 1. Executive Summary & Review Verdict

This independent architectural review rigorously challenges the preliminary Phase 3 assessment ([PHASE_3_PRODUCT_GAP_ASSESSMENT_AND_IMPLEMENTATION_ROADMAP.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_PRODUCT_GAP_ASSESSMENT_AND_IMPLEMENTATION_ROADMAP.md)). While the initial assessment correctly cataloged missing runtime files, it lacked precise architectural models for task ownership, execution lifecycle, multi-model routing, and enterprise security boundaries.

### Review Verdict: **CONDITIONAL PASS — BLUEPRINT ESTABLISHED**
1. **Source Gaps Confirmed:** All 18 findings (GAP-01 through GAP-18) were validated against exact physical source lines in `app/`, `tests/`, and `migrations/`.
2. **Competing Task Ownership Eliminated:** Celery is redefined as a transient notification and scheduling transport; PostgreSQL remains the *single authoritative source of truth* for task state using `Revision 1.10` contracts (`FOR UPDATE SKIP LOCKED`).
3. **Formal Agent Execution Contract Defined:** Replaced the informal ReAct loop with a deterministic execution lifecycle incorporating token/cost budgets, cancellation propagation, approval suspension/resumption, and state checkpointing.
4. **Security Boundaries Disambiguated:** Established unambiguous trust boundaries separating authenticated principals, authorized tenants, database RLS contexts (`app.tenant_id`), agent identities, execution identities, and tool permissions.
5. **Phase Dependencies Re-sequenced:** Reordered the implementation roadmap so that API/domain contracts and task state machines precede runtime and worker implementation.
6. **Complete 23-Step E2E Workflow Specified:** Fully articulated the enterprise incident remediation and deployment rollback workflow with failure and recovery branches.

---

## 2. Source-Level Validation of the 18 Identified Gaps

Every gap identified in the preliminary assessment was independently inspected against the repository workspace:

| Gap ID | Source File & Relevant Lines | Claimed State | Verified Physical State | Technical Consequence | Validated Severity | Objective Acceptance Criterion |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **GAP-01** | [app/agents/runtime.py:1](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/agents/runtime.py#L1) | Missing agent execution engine | **0 bytes (empty file)** | Core agent loop cannot execute; no model-tool coordination. | **CRITICAL** | `AgentRuntimeEngine` executes multi-turn tool loops with bounded iterations. |
| **GAP-02** | [app/agents/runtime.py:1](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/agents/runtime.py#L1) | Missing lifecycle state machine | **0 bytes (empty file)** | Task states cannot be tracked or transitioned safely. | **CRITICAL** | Explicit state machine transitions through valid lifecycle states. |
| **GAP-03** | [app/llm/client.py:18-21](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/llm/client.py#L18-L21) | Import-time crash on missing key | `raise RuntimeError("SARVAM_API_KEY...")` | Importing `app.llm.client` crashes test runners if env key is unset. | **HIGH** | Client uses lazy initialization; module imports cleanly without env secrets. |
| **GAP-04** | [app/llm/client.py:24-66](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/llm/client.py#L24-L66) | No multi-model routing / sync only | Synchronous `OpenAI()`, single hardcoded model `glm5.3-flash` | No async support; vendor lock-in; no function-calling translation. | **HIGH** | `MultiModelRouter` supports async execution, schema translation, and fallback. |
| **GAP-05** | [app/tools/executor.py:150-250](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py#L150-L250) | In-process unsandboxed tool execution | `handler(**validated_args.model_dump())` executed directly in Python process | Malicious or buggy tool handlers can crash host or corrupt process memory. | **MEDIUM** | Tool execution isolated in bounded subprocess or ephemeral container. |
| **GAP-06** | [app/main.py:46-130](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py#L46-L130) | Missing runtime API endpoints | Only `/health`, `/me`, and 2 auth probe endpoints exist | Consumers cannot submit tasks, query runs, or invoke tools via HTTP. | **CRITICAL** | Standardized REST endpoints for agent dispatch, task queries, and tools. |
| **GAP-07** | [requirements.txt:1-13](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/requirements.txt#L1-L13), [compose.yaml:1-31](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/compose.yaml#L1-L31) | Missing Celery & message broker | Neither `celery` nor `redis` present in manifests | Background asynchronous processing is completely impossible. | **CRITICAL** | Celery workers and Redis broker defined and integrated cleanly. |
| **GAP-08** | [app/security/](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/) (Entire package) | Missing HMAC webhook signatures | Zero HMAC signing/verification files present | External systems cannot securely receive or verify asynchronous webhooks. | **HIGH** | RFC 2104 HMAC-SHA256 signature verification implemented for webhooks. |
| **GAP-09** | [app/main.py:1-130](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py#L1-L130) | Missing RFC 7807 error handlers | Zero `@app.exception_handler` decorators | Domain exceptions result in raw 500 errors or unstandardized JSON. | **MEDIUM** | RFC 7807 Problem Details middleware maps all domain exceptions. |
| **GAP-10** | Repository Root | Missing client SDK | No `sdk/` package or client libraries | External developers must hand-craft HTTP requests and JWT signatures. | **HIGH** | Packaged `agentops-client` Python SDK with Ed25519 signing helpers. |
| **GAP-11** | [app/main.py:1-130](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py#L1-L130) | Missing streaming execution endpoints | No Server-Sent Events (SSE) or WebSockets | Consumers cannot view live reasoning tokens or tool execution progress. | **HIGH** | `GET /api/v1/agents/{id}/stream` streams execution events via SSE. |
| **GAP-12** | [app/tools/schemas.py:1](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py#L1) | Missing public invocation envelope | **0 bytes (empty file)** | External task invocation request/response models are undefined. | **MEDIUM** | Standardized Pydantic models for task submission and tool execution envelopes. |
| **GAP-13** | [app/security/authorization.py:78-80](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/authorization.py#L78-L80) | Process-local approval tracking | `self._consumed_approvals = set()` | Multi-worker deployments allow approval replay across different processes. | **HIGH** | Atomic distributed approval store (Redis `SETNX` or PostgreSQL table). |
| **GAP-14** | [app/security/dependencies.py:71-175](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/dependencies.py#L71-L175) | Session context cleanup in errors | Context relies on `with tenant_session` | If route handlers create raw sessions, `app.tenant_id` could leak. | **HIGH** | Request-scoped dependency guarantees tenant context clearing on exit. |
| **GAP-15** | [app/tools/executor.py:1-467](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py#L1-L467) | Missing tool egress network filtering | Tool handlers have unrestricted socket access | SSRF vulnerability: tools can probe internal cloud metadata or LAN IPs. | **MEDIUM** | Egress proxy or URL allowlisting enforces boundary on HTTP tool handlers. |
| **GAP-16** | [app/](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/) (Entire package) | Unwired SQL claim functions | `fn_agent_claim_next_task` has 0 callers | Workers do not claim tasks via PostgreSQL `FOR UPDATE SKIP LOCKED`. | **CRITICAL** | Worker service actively polls and locks tasks via SQL claim contract. |
| **GAP-17** | [app/tools/executor.py:150-250](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py#L150-L250) | Missing idempotency enforcement | `idempotent: bool` flag present but unused | Duplicate requests re-execute side effects repeatedly. | **HIGH** | Idempotency key interceptor caches results and deduplicates executions. |
| **GAP-18** | [app/](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/) (Entire package) | Missing stale claim reconciliation | `fn_reconcile_stale_claims` has 0 callers | Crashed worker leases remain orphaned indefinitely. | **HIGH** | Periodic scheduler executes heartbeat reconciliation every 60 seconds. |

---

## 3. Resolution of Six Core Architectural Questions

```
┌────────────────────────────────────────────────────────────────────────┐
│               AGENTOPS PLATFORM TARGET ARCHITECTURAL MODEL             │
├────────────────────────────────────────────────────────────────────────┤
│ 1. Client / Consumer:       SDK Client signs EdDSA/ES256 JWT tokens    │
│ 2. FastAPI Gateway:         Verifies signature, sets request context   │
│ 3. PostgreSQL Database:     SINGLE SOURCE OF TRUTH (RLS, State, Audit) │
│ 4. Transactional Outbox:    Publishes notification to Redis transport  │
│ 5. Celery Worker Queue:     Transports wake-up notification to workers │
│ 6. Agent Worker Runtime:    Claims task via fn_agent_claim_next_task() │
│ 7. Multi-Model Router:      Asynchronous normalized model invocation   │
│ 8. Tool Execution Engine:   Subprocess sandbox, approval, append audit │
└────────────────────────────────────────────────────────────────────────┘
```

### 3.1 Task Ownership, Dispatch & Reconciliation Architecture
To eliminate competing task ownership between Celery and PostgreSQL:
1. **PostgreSQL Authoritative Ownership:**  
   PostgreSQL holds the sole authoritative task state machine (`PENDING`, `CLAIMED`, `RUNNING`, `WAITING_APPROVAL`, `COMPLETED`, `FAILED`, `CANCELLED`). Celery does *not* track or own task state.
2. **Transactional Outbox Dispatch:**  
   When an external client submits a task via `POST /api/v1/tasks`, the Gateway inserts the task record into `tasks` and a corresponding event into `task_outbox` *within the same database transaction*.
3. **Celery as Transport Only:**  
   A lightweight outbox publisher pushes a transient wake-up notification (`{"task_id": "...", "tenant_id": "..."}`) to Redis. If Redis crashes or drops a message, zero state is lost.
4. **Atomic Claiming via `fn_agent_claim_next_task`:**  
   When a worker receives a Celery notification (or executes its fallback polling tick), it invokes the Phase 2.5 SQL contract function `fn_agent_claim_next_task()` using PostgreSQL `FOR UPDATE SKIP LOCKED`. Only the worker that successfully acquires the database row lock obtains the lease.
5. **Heartbeat & Reconciliation:**  
   Running workers emit periodic heartbeats updating `tasks.heartbeat_at`. A periodic scheduler invokes `fn_reconcile_stale_claims(timeout_seconds=300)`. Stale leases from crashed workers are transitioned to `FAILED` or returned to `PENDING` with an incremented retry counter.

### 3.2 Formal Agent Execution Runtime Specification
A basic ReAct loop is insufficient for enterprise execution. The `AgentRuntimeEngine` must implement the following deterministic contract:
1. **Execution Identity:**  
   Every invocation is assigned an immutable `ExecutionIdentity`:
   - `execution_id`: UUIDv4 uniquely identifying this run.
   - `tenant_id`: Authoritative tenant ID bound from verified JWT.
   - `agent_id`: Authoritative persistent agent ID.
   - `correlation_id`: Distributed tracing identifier across service hops.
2. **Context & Budget Enforcement:**  
   The runtime enforces hard operational boundaries per execution:
   - **Iteration Budget:** Maximum turns $N \le 25$. If exceeded, halts with `IterationBudgetExceeded`.
   - **Wall-Clock Deadline:** Hard timeout $T \le 300\text{s}$ propagated via `asyncio.timeout()`.
   - **Token Budget:** Maximum cumulative tokens (e.g., $\le 50,000$ tokens).
   - **Cost Budget:** Cumulative USD threshold tracked per model pricing tier.
3. **Approval Suspension and Resumption:**  
   When a tool requires human-in-the-loop authorization (`requires_approval=True`):
   - If no valid `VerifiedApprovalGrant` is attached, execution halts immediately.
   - The runtime checkpoints the full conversational memory and pending tool call to PostgreSQL as `WAITING_APPROVAL`.
   - The worker releases the task claim lease.
   - When the client submits a cryptographically signed approval grant via `POST /api/v1/tasks/{id}/approve`, the task transitions to `PENDING` and is re-claimed to resume execution from the exact checkpoint.
4. **Terminal State Guarantees:**  
   Every execution terminates in exactly one of three states: `COMPLETED`, `FAILED`, or `CANCELLED`. A terminal state write commits the final output, execution duration, and audit record in a single atomic transaction.

### 3.3 Enterprise Security & Trust Boundaries
The platform strictly separates six distinct security concepts:

```
┌────────────────────────────────────────────────────────────────────────┐
│                        SECURITY TRUST BOUNDARIES                       │
├────────────────────────────────────────────────────────────────────────┤
│ 1. Authenticated Principal: Subject claim (sub) in verified JWT        │
│ 2. Authorized Tenant:       Validated tenant claim matching registry   │
│ 3. Database Context:        PostgreSQL GUC app.tenant_id (enforces RLS)│
│ 4. Agent Identity:          Authoritative server record (public.agents)│
│ 5. Execution Identity:      Ephemeral execution_id per invocation      │
│ 6. Tool Permissions:        Authoritative baseline_permissions from DB │
└────────────────────────────────────────────────────────────────────────┘
```

1. **Tenant Context Derivation:**  
   `app.tenant_id` must **never** be accepted from client headers (`X-Tenant-ID`), query parameters, or unverified JWT claims. It is derived solely from the cryptographically verified `AgentIdentity.tenant_id` returned by `IdentityResolver`.
2. **Distributed Approval Replay Prevention:**  
   `AuthorizationPolicy._consumed_approvals` is migrated from a process-local `set()` to an atomic distributed store:
   $$\text{Primary: PostgreSQL table } \texttt{consumed\_approvals(approval\_id PRIMARY KEY, ...)}$$
   $$\text{Cache: Redis } \texttt{SETNX(approval\_id, execution\_id, EX=86400)}$$
   If two workers attempt to execute the same approval grant concurrently, exactly one succeeds; the second receives an atomic constraint violation and aborts fail-closed.
3. **Audit Integrity:**  
   Audit events are appended exclusively to `audit_events`, protected by PostgreSQL append-only triggers that reject `UPDATE` and `DELETE` operations even from administrative roles.

### 3.4 Idempotency & External Side-Effect Semantics
To prevent duplicate execution and manage ambiguous network failures:
1. **Idempotency Key Scope:**  
   Idempotency keys are scoped strictly to `(tenant_id, agent_id, idempotency_key)`.
2. **Payload Hashing & Conflict Detection:**  
   The Gateway computes $H = \text{SHA-256}(\text{canonical\_json}(\text{request\_body}))$.
   - If a request arrives with an existing key and **matching** hash $H$:
     - If the task is `IN_PROGRESS`, returns `HTTP 409 Conflict` (or `HTTP 425 Too Early`) with header `Retry-After: 5`.
     - If the task is `COMPLETED`, returns the cached final result immediately without re-executing.
   - If a request arrives with an existing key but **different** hash $H^\prime \ne H$:
     - Rejects immediately with `HTTP 422 Unprocessable Entity` (`IDEMPOTENCY_KEY_PAYLOAD_MISMATCH`).
3. **External Side-Effect Realism:**  
   The platform distinguishes internal state guarantees from external tool execution:
   - **Internal Platform:** Guarantees **exactly-once state transitions** via PostgreSQL row locks and unique constraints.
   - **External Tools:** Operates under **at-least-once execution** semantics unless the external target system natively supports downstream idempotency tokens.
   - **Ambiguous Failures:** If a tool handler times out or crashes after initiating an external action, `ToolExecutor` marks the execution as `AMBIGUOUS_FAILURE` and records `AuditPersistenceFailureAfterExecution`. Automatic retries are strictly prohibited for non-idempotent tools.

### 3.5 Multi-Model Provider Architecture
The LLM integration is decoupled from single-vendor hardcoding into an extensible provider architecture:
1. **Provider Abstraction Interface (`BaseModelAdapter`):**  
   Defines standardized asynchronous methods:
   - `async def complete(request: ModelRequest) -> ModelResponse`
   - `async def stream(request: ModelRequest) -> AsyncIterator[ModelStreamChunk]`
2. **Concrete Adapters:**  
   - `OpenAIAdapter`: Native function-calling, structured outputs (`response_format`).
   - `AnthropicAdapter`: Tool use translation, system prompt structuring.
   - `SarvamAdapter`: Regional language models and specialized API endpoints.
   - `OllamaAdapter` / `LocalAdapter`: Air-gapped and local open-weights execution.
3. **Capability-Aware Fallback Policy:**  
   Fallback is permitted **only between models in the same capability tier**:
   - Tier 1 (Advanced Reasoning & Structured Tools): GPT-4o $\longleftrightarrow$ Claude 3.5 Sonnet.
   - Tier 2 (Fast Triage & Extraction): GPT-4o-mini $\longleftrightarrow$ Claude 3.5 Haiku $\longleftrightarrow$ GLM-5.3-flash.
   - **Strict Rule:** Degrading from a Tier 1 tool-calling model to a model lacking function-calling schemas is strictly rejected fail-closed.
4. **Data Residency Enforcement:**  
   The `MultiModelRouter` inspects `tenant.data_residency_region`. If a tenant is marked `EU_ONLY`, calls to US-hosted endpoints are blocked before network transmission.

### 3.6 Integration & Release Strategy
The testing and release strategy strictly enforces four distinct tiers to maintain governance boundaries:
1. **Tier 1 (Offline Unit & Static Validation):**  
   Syntax compilation, AST parsing, type checking (`pyrefly`), and unit tests using in-memory mocks. Zero external processes.
2. **Tier 2 (Mock-Based Contract Verification):**  
   Validates Pydantic schemas, state machine transitions, and error mappings against synthetic mocks.
3. **Tier 3 (Separately Authorized Live Database Integration):**  
   Validates SQL functions (`fn_agent_claim_next_task`, RLS policies) against a live PostgreSQL container.
   > **Governance Invariant:** Tier 3 execution requires a separate, explicit operator authorization. Phase 3 design does NOT grant Tier 3 execution permission.
4. **Tier 4 (Full-Stack Staging Verification):**  
   Deploys FastAPI Gateway, Celery workers, Redis, and PostgreSQL in an isolated test harness to verify end-to-end task execution.

---

## 4. End-to-End Enterprise Demonstration Workflow

### 4.1 Scenario: Automated Incident Remediation & Deployment Rollback
This end-to-end scenario exercises all platform layers in a simulated production environment:

```
[Enterprise Client] ──(1. Signed JWT)──► [FastAPI Gateway]
                                                │
                                    (2. Set Context & RLS)
                                                ▼
                                    [PostgreSQL Outbox] ──(3. Notify)──► [Redis]
                                                                           │
                                                                 (4. Celery Wake-up)
                                                                           ▼
[Tool Executor] ◄──(6. Claim & Run)── [Agent Worker Engine] ◄──────────────┘
       │
(7. High-Risk Tool) ──► [Approval Suspension] ──► [Client Approval Grant]
       │
(8. Re-invoke with Grant) ──► [Atomic Execution] ──► [Append-Only Audit Event]
```

### 4.2 Complete 23-Step Execution Sequence

1. **Authentication Token Issuance:** The enterprise client signs an asymmetric JWT token using its local Ed25519 private key (`iss="agentops-client"`, `kid="key-ops-01"`).
2. **Task Dispatch Submission:** The client submits `POST /api/v1/tasks/dispatch` with payload `{"agent_id": "sre-agent", "goal": "Triage alert: Service checkout-api CrashLoopBackOff"}`.
3. **Gateway Pre-Authentication:** Gateway verifies JWT signature against `PersistentKeyManager` via `fn_lookup_credential_preauth`.
4. **Authoritative Identity Resolution:** Gateway resolves `AgentIdentity` under transaction-local PostgreSQL RLS (`app.tenant_id = 'tenant-finance'`).
5. **Transactional Task Creation:** Gateway inserts task into `tasks` (`status='PENDING'`) and appends event to `task_outbox` in a single ACID transaction.
6. **Asynchronous Dispatch Notification:** Outbox publisher pushes `{"task_id": "tsk-101", "tenant_id": "tenant-finance"}` to Redis queue `agent_dispatch`.
7. **Client Acceptance:** Gateway returns `HTTP 202 Accepted` with `execution_id="tsk-101"` and SSE stream URL `/api/v1/tasks/tsk-101/stream`.
8. **Client SSE Stream Connection:** Client connects to `/api/v1/tasks/tsk-101/stream` using its Bearer token.
9. **Worker Claim Lease:** An idle Agent Worker receives the Redis notification and executes `SELECT * FROM fn_agent_claim_next_task('worker-node-1', 60)`.
10. **State Transition to Running:** PostgreSQL locks the row with `FOR UPDATE SKIP LOCKED` and transitions status to `RUNNING`.
11. **Initial Heartbeat:** Worker emits heartbeat updating `tasks.heartbeat_at = NOW()`.
12. **Prompt Assembly & Multi-Model Planning:** Worker loads agent prompt template and invokes Tier 1 reasoning model (`OpenAIAdapter` / `gpt-4o`).
13. **Low-Risk Tool Proposal:** Model proposes executing `kubernetes.get_pod_status(namespace="prod", service="checkout-api")`.
14. **Low-Risk Tool Execution:** Worker checks permissions (`tools:execute`). Risk level is `LOW` (`requires_approval=False`). Tool executes; output returns `CrashLoopBackOff: OOMKilled`.
15. **Audit Event Appended:** `ToolExecutor` appends `execution_succeeded` event for `kubernetes.get_pod_status` to `audit_events`.
16. **High-Risk Action Proposal:** Model determines remediation requires rolling back deployment: proposes `kubernetes.rollback_deployment(deployment="checkout-api", revision=42)`.
17. **Approval Gate Suspension:** `ToolExecutor` detects `risk_level=CRITICAL` and `requires_approval=True`. No approval grant is attached.
18. **Execution Checkpointing:** Worker checkpoints conversational history, marks task `WAITING_APPROVAL`, appends `execution_denied` audit event, and releases the row lock.
19. **Approval Request Streaming:** Gateway pushes `approval_required` event over the client's SSE stream with `tool_name="kubernetes.rollback_deployment"` and parameters.
20. **Human Operator Approval:** Enterprise SRE reviews the diff and signs an `ApprovalGrant` using their authorized private key.
21. **Approval Submission & Re-Claim:** Client submits `POST /api/v1/tasks/tsk-101/approve`. Worker re-claims task, validates `VerifiedApprovalGrant`, and atomically marks the approval consumed in Redis/PostgreSQL.
22. **Guarded Tool Execution:** `ToolExecutor` runs the rollback tool in an isolated subprocess. Rollback succeeds.
23. **Terminal Audit & Completion:** Final `execution_succeeded` audit event is written. Task transitions to `COMPLETED`. Gateway pushes final resolution summary to client SSE stream.

---

## 5. Revised Implementation Roadmap & Dependency Graph

```mermaid
flowchart TD
    subgraph Phase 3.0: Core Contracts & Data Schemas
        P30A["Task State Machine & Schemas (app/tools/schemas.py)"]
        P30B["RFC 7807 Problem Details Handler (app/main.py)"]
        P30C["Outbox & Distributed Approval Table Definitions"]
    end

    subgraph Phase 3.1: Task Ownership & Worker Loop
        P31A["PostgreSQL Outbox Publisher"]
        P31B["Worker Claim Loop (fn_agent_claim_next_task)"]
        P31C["Heartbeat Daemon (fn_reconcile_stale_claims)"]
        P31D["Atomic Distributed Approval Store"]
    end

    subgraph Phase 3.2: Multi-Model Router & Agent Runtime
        P32A["Async Multi-Model Router (app/llm/client.py)"]
        P32B["Bounded AgentRuntimeEngine (app/agents/runtime.py)"]
        P32C["Approval Suspension & Checkpoint Resumption"]
    end

    subgraph Phase 3.3: FastAPI Gateway & Streaming
        P33A["Task Dispatch & Query Endpoints (/api/v1/tasks)"]
        P33B["Server-Sent Events (SSE) Streaming Router"]
        P33C["Idempotency Middleware with Payload Hashing"]
    end

    subgraph Phase 3.4: Celery Transport & Async Tasks
        P34A["Celery Application Configuration (app/tasks/celery_app.py)"]
        P34B["Redis Broker Integration in compose.yaml"]
        P34C["Periodic Beat Maintenance Scheduler"]
    end

    subgraph Phase 3.5: Client SDK & Release Verification
        P35A["agentops-client Python Library"]
        P35B["23-Step Automated E2E Demonstration Suite"]
        P35C["Production Manifests & Helm Charts"]
    end

    P30A --> P31B
    P30C --> P31A
    P30C --> P31D
    P31B --> P32B
    P31C --> P34C
    P32A --> P32B
    P32B --> P33A
    P33A --> P33B
    P31A --> P34A
    P34A --> P35B
    P33C --> P35A
    P35A --> P35B
```

### 5.1 Phase Entry & Exit Gates

| Phase | Entry Gate | Core Deliverables | Exit Gate |
| :--- | :--- | :--- | :--- |
| **Phase 3.0** | Architecture Review Accepted | `app/tools/schemas.py`, RFC 7807 handler, outbox contract | 100% AST & schema compilation; 0 import crashes |
| **Phase 3.1** | Phase 3.0 Exit Gate Passed | Outbox publisher, worker claim loop, heartbeat daemon, Redis approval store | Unit tests verify concurrent claiming and 0 duplicate leases |
| **Phase 3.2** | Phase 3.1 Exit Gate Passed | `MultiModelRouter`, `AgentRuntimeEngine`, checkpoint resumption | Simulated multi-turn agent runs pass with mock LLM |
| **Phase 3.3** | Phase 3.2 Exit Gate Passed | `/api/v1/tasks`, `/api/v1/agents`, SSE stream, idempotency middleware | OpenAPI parity; integration tests verify idempotency caching |
| **Phase 3.4** | Phase 3.3 Exit Gate Passed | Celery app, Redis broker, Celery beat scheduler | Stress tests verify worker crash recovery & heartbeat reconciliation |
| **Phase 3.5** | Phase 3.4 Exit Gate Passed | `agentops-client` SDK package, 23-step E2E demonstration suite | Demonstration passes against synthetic test environment |

---

## 6. Strict Governance & Invariant Confirmations

All activities during this architectural challenge strictly complied with the operational governance policy:

```
================================================================================
MANDATORY PRE-IMPLEMENTATION GOVERNANCE CONFIRMATIONS
================================================================================
[x] ZERO live Docker containers started, created, or inspected.
[x] ZERO PostgreSQL database connections opened or attempted.
[x] ZERO SQL queries, DDL, or DML executed.
[x] ZERO Alembic migrations run (Head remains 881bcb83d7fa).
[x] ZERO application code files modified (app/ remains strictly untouched).
[x] ZERO test files or existing test reports modified.
[x] ZERO Git operations performed (commit, push, checkout, branch).
[x] ZERO credentials generated, requested, or logged.
[x] Architecture remains V3.4.10 — FROZEN.
[x] SQL Contract remains Revision 1.10 — UNCHANGED.
[x] Stage 5 Live PostgreSQL Execution remains STRICTLY UNAUTHORIZED — HOLD.
================================================================================
```

---

## 7. Outstanding Architectural Decisions & Risk Assessment

Before implementation of Phase 3.0 begins, the operator should review these technical decisions:

1. **Redis Requirement:** Phase 3 introduces Redis as a transient message transport and distributed approval lock. If an external Redis cluster is not desired in certain air-gapped environments, a pure PostgreSQL fallback (using PostgreSQL `LISTEN/NOTIFY` and unlogged tables) can be configured.
2. **Tool Sandboxing Strategy:** Phase 3.0–3.5 maintains subprocess-level tool isolation. Full microVM (Firecracker) or ephemeral container sandboxing is slated for Phase 4.
3. **LLM Provider Credentials:** Model API keys must be managed through secure environment injection or KMS vault integration; no keys will be stored unencrypted in PostgreSQL.

---

## Conclusion & Recommended Next Step

With this independent architecture review, the AgentOps platform has a rigorous, security-hardened, and technically coherent blueprint for Phase 3.

**Recommendation:** Accept **Revision 1.0** of the Architecture Review as the authoritative design specification. When ready, authorize **Phase 3.0 (Core Contracts & Data Schemas)** as the first implementation step. Stage 5 live execution remains strictly on **HOLD**.

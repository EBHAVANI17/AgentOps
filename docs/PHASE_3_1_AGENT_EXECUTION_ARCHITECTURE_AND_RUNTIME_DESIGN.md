# AgentOps Phase 3.1 — Agent Execution Architecture and Runtime Design Specification

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> - **Architecture Baseline:** `V3.4.10 — FROZEN`
> - **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`
> - **Alembic Head:** `881bcb83d7fa (4 migrations preserved, unexecuted)`
> - **Phase 3.0 Status:** Formally closed for administrative baseline purposes. Documented technical limitations (shallow immutability, server-side log redaction requirement, absence of general-purpose persistence) remain active constraints.
> - **Stage 5 Live PostgreSQL Test Harness:** `STRICTLY UNAUTHORIZED — STANDING HOLD`.
> - **Phase 4 Database Schema Evolution:** `STRICTLY UNAUTHORIZED / DEFERRED`.
> - **Governance Compliance:** Offline design and architecture specification only. Zero Docker operations, zero PostgreSQL connections, zero SQL executions, zero migrations, zero credentials accessed, zero source/test modifications, and **zero Git commands** executed.

---

## 1. Executive Architecture Decision

### 1.1 Purpose and Scope
This document establishes the authoritative architectural blueprint and technical specification for the **AgentOps Agent Execution Runtime** (Phase 3.1). It synthesizes enterprise governance requirements, multi-model orchestration, tool security sandboxing, human-in-the-loop approval gating, and execution lifecycle management into a cohesive, formal engineering design.

Phase 3.1 operates strictly under an **offline design and specification mandate**. No application source files are modified, no test suites are executed, no database schemas are migrated, and no external runtime services are invoked.

### 1.2 The Three-Tier Architectural Boundary
To maintain absolute compliance with the frozen baselines while enabling platform development, the AgentOps architecture is formally divided into three distinct operational tiers:

```mermaid
flowchart TD
    subgraph Tier1["Tier 1: Transport and Contract Layer (Phase 3.0 - Completed)"]
        T1A["Pydantic v2 Transport Schemas<br/>(app/tools/schemas.py)"]
        T1B["RFC 7807 Problem Details Handlers<br/>(app/main.py)"]
        T1C["JWT Authentication and Claim Extraction<br/>(app/security/jwt.py)"]
    end

    subgraph Tier2["Tier 2: Application Execution Engine (Phase 3.1 - 3.5)"]
        T2A["AgentRuntimeEngine (Bounded ReAct Loop)"]
        T2B["MultiModelRouter (Provider Abstraction)"]
        T2C["ToolExecutor and Subprocess Sandbox"]
        T2D["Approval Interceptor (Cryptographic Digest)"]
        T2E["Ephemeral / In-Memory State and Idempotency Ledger"]
    end

    subgraph Tier3["Tier 3: Database Persistence Layer (Phase 4 - Deferred)"]
        T3A["Frozen SQL Contract Rev 1.10 (Single-Action Dispatch)"]
        T3B["Future Schema Evolution Rev 2.0 (public.tasks, checkpoints)"]
        T3C["PostgreSQL RLS and Session GUC Isolation"]
    end

    Tier1 --> Tier2
    Tier2 -.->|Phase 3 Testing: Synthetic Mock / Ephemeral| Tier2
    Tier2 -.->|Phase 4 Evolution: Formal Persistence| Tier3
```

1. **Tier 1 (Completed in Phase 3.0):** Pure transport and contract definitions. Provides validated input/output schemas (`ToolDefinition`, `ToolInvocationRequest`, `ToolInvocationResponse`, `TaskSubmissionRequest`, `TaskStatusResponse`), RFC 7807 error structures, and JWT token verification. Contains zero persistence, zero state transitions, and zero execution logic.
2. **Tier 2 (Phase 3.1 Design, Phases 3.2–3.5 Implementation):** Application-layer runtime engine. Governs the multi-turn agent execution loop (max 25 turns), provider-agnostic model routing, tool sandboxing, wall-clock timeouts, cooperative cancellation, and human approval suspension. In Phase 3, this layer executes against ephemeral in-memory state and synthetic mocks, requiring zero database modifications.
3. **Tier 3 (Phase 4 Deferred):** Durable relational persistence. SQL Contract Revision 1.10 currently provides single-action approval dispatch. General-purpose task state, multi-turn checkpointing, and durable idempotency are deferred to a future Phase 4 database evolution (`SQL Contract Revision 2.0`).

### 1.3 Executive Decision
The AgentOps Runtime Engine shall be designed as an **asynchronous, event-driven, bounded ReAct (Reasoning + Acting) execution engine** decoupled from underlying database persistence. It enforces deterministic state transitions, strict multi-tenant context propagation, fail-safe tool sandboxing, and immutable cryptographic approval bindings.

---

## 2. Existing-System Evidence and Limitations

### 2.1 Repository Baseline Evidence
A static audit of the repository establishes the exact implementation baseline:

| File / Component | State | Verified Hash (SHA-256) | Architectural Determination |
| :--- | :--- | :--- | :--- |
| `app/agents/runtime.py` | 0 bytes | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` | **Runtime Absence:** Completely empty. No execution loops, agent dispatchers, or worker processes exist. |
| `app/tools/schemas.py` | 168 lines | `ef9e695592bfb905b781dcf07be2d8ecc433437322061ea1bbebb538d26cd8eb` | **Transport Schemas:** 5 Pydantic v2 models + 1 enum (`ToolRiskLevel`). Explicitly docstring-disclaimed as non-persistent transport schemas. |
| `app/main.py` | 237 lines | `49895516c7c27684c47571d5603a00eac5afededcc9497640219a6dadc4ab7c1` | **Gateway Handlers:** RFC 7807 handlers for 422, HTTP exceptions, and 500 errors. No task execution or agent dispatch endpoints. |
| `app/security/jwt.py` | 343 lines | `45c31369e709698bdf3486b4fd76dcdef05fecba63eb54a63179fb6ab09fae5f` | **Security Baseline:** Cryptographic JWT token validation, RSA/ECDSA signature verification, tenant claim extraction. |
| `tests/run_test_harness.py` | 2,917 lines | `05597103dcafdd370d0be06bc1fb7d4468c81f23b945670465cc9daf2859f404` | **Test Harness:** SQL Contract Revision 1.10 verification harness. Evaluates approval outbox dispatching only. |

### 2.2 Reconciled Phase 3.0 Limitations
Phase 3.0 was closed with four documented technical limitations that directly govern the Phase 3.1 runtime architecture:

1. **Nested Immutability (Shallow vs. Deep):** Pydantic v2 `ConfigDict(frozen=True)` enforces shallow immutability on model attributes (`request.arguments = {}` raises `ValidationError`), but nested mutable types (`dict`, `list`) remain mutable in memory (`request.arguments["key"] = "tampered"` succeeds).  
   *Runtime Architectural Mitigation:* The runtime engine must never share references to mutable input dictionaries. It must perform defensive deep copies (`copy.deepcopy()`) or freeze nested structures into immutable types (`MappingProxyType`, `tuple`) upon entering the execution boundary.
2. **Exception Logging and Information Disclosure:** `logger.exception()` and `exc_info=True` in exception handlers can expose sensitive parameter values, bearer tokens, or PII in server-side logs.  
   *Runtime Architectural Mitigation:* The runtime and gateway logging pipeline must implement a centralized sanitizing filter that strips credentials, authorization headers, and sensitive arguments before log records reach formatters or log aggregation backends.
3. **Runtime Absence:** No execution engine exists in `app/agents/runtime.py`. The transport schemas cannot execute tasks.  
   *Runtime Architectural Mitigation:* Section 6 of this specification defines the complete interface and class contracts for `AgentRuntimeEngine`, `MultiModelRouter`, and `ToolExecutor`.
4. **Absence of General-Purpose Persistence in SQL Revision 1.10:**  
   - Forensic analysis of SQL Contract Revision 1.10 (`public.approvals`, `public.approval_outbox`, `public.claim_approval_for_dispatch()`, `public.ingest_approval_result()`) proves it models **pre-authorized single-action tool dispatching**, not general-purpose agent task execution.
   - `public.claim_approval_for_dispatch()` line 1978 explicitly enforces `approvals.status = 'approved'` (`PARENT_APPROVAL_NOT_APPROVED`, `TEST-CLM-07`). Unapproved tasks cannot be claimed.
   - Relational uniqueness constraints (`uq_approval_execution`, `uq_outbox_execution`, `uq_results_execution`) enforce an immutable 1:1:1 invariant:
     $$\forall \text{ execution\_id}, \quad |\{\text{approval}\}| = 1 \land |\{\text{outbox}\}| = 1 \land |\{\text{result}\}| = 1$$
     This strictly forbids multi-turn agent execution loops from storing iterative checkpoints in these tables.
   - `approval_outbox.payload_snapshot` is locked by cryptographic digest verification (`TEST-CLM-11`). It cannot serve as a mutable checkpoint.

---

## 3. Component Architecture

The AgentOps Agent Execution Runtime comprises five core decoupled subsystems:

```mermaid
flowchart TD
    Client["Client / SDK / API Consumer"] -->|TaskSubmissionRequest| Gateway["FastAPI Gateway Layer (app/main.py)"]
    
    subgraph GatewaySubsystem["Gateway and Security Boundary"]
        Gateway --> Auth["JWT Authenticator (app/security/jwt.py)"]
        Gateway --> RFC7807["RFC 7807 Error Sanitizer"]
        Gateway --> ContextInject["Tenant and Principal Context Injector"]
    end

    ContextInject -->|Validated ExecutionContext| Engine["AgentRuntimeEngine (app/agents/runtime.py)"]

    subgraph RuntimeEngineSubsystem["Agent Runtime Subsystem"]
        Engine --> StateMgr["Execution State Machine and Epoch Lock"]
        Engine --> BudgetMgr["Budget and Deadline Manager"]
        Engine --> AuditLog["Append-Only Audit Event Ledger"]
    end

    Engine -->|Prompt and Tool Definitions| Router["MultiModelRouter (app/llm/router.py)"]

    subgraph ModelRoutingSubsystem["Model Routing Subsystem"]
        Router --> ModelSelector["Capability and Policy Matcher"]
        ModelSelector --> ProviderSarvam["Sarvam API Client (Lazy)"]
        ModelSelector --> ProviderAnthropic["Anthropic API Client (Lazy)"]
        ModelSelector --> ProviderOpenAI["OpenAI API Client (Lazy)"]
        ModelSelector --> ProviderMock["Synthetic Mock Client (Offline/Test)"]
    end

    Router -->|Parsed ToolCall| Interceptor["Approval Interceptor"]

    subgraph SecurityAndSandboxSubsystem["Tool Execution and Sandboxing"]
        Interceptor -->|Risk <= SAFE_WRITE| Executor["ToolExecutor (app/tools/executor.py)"]
        Interceptor -->|Risk >= SENSITIVE| SuspendHandler["Approval Suspension Handler"]
        SuspendHandler -->|Digest and Nonce| ApprovalHold["Awaiting Approval Store"]
        ApprovalHold -->|Signed Resumption Token| Executor
        Executor --> Sandbox["Subprocess Sandbox (OS Isolation)"]
        Sandbox --> WallClockTimer["Wall-Clock Timeout Monitor"]
    end

    Sandbox -->|Sanitized ToolInvocationResponse| Engine
    Engine -->|Terminal State / Result| Gateway
    Gateway -->|TaskStatusResponse| Client
```

### 3.1 Component Responsibilities
1. **FastAPI Gateway Layer (`app/main.py`):** Ingests incoming `TaskSubmissionRequest`, validates schemas via Pydantic v2, validates JWT bearer tokens, establishes authenticated `TenantContext`, checks idempotency headers, and formats all responses into standard JSON or RFC 7807 Problem Details.
2. **Tenant and Security Context Injector:** Resolves `tenant_id`, `principal_id`, and roles from verified JWT claims. Ensures all downstream components receive an immutable `SecurityContext`. Prevents confused-deputy attacks by binding execution permissions to the intersection of agent and principal entitlements.
3. **Agent Runtime Engine (`AgentRuntimeEngine`):** Orchestrates the iterative ReAct execution loop:
   - Formulates model prompts including conversation history and registered tool schemas.
   - Evaluates execution budgets (maximum 25 turns, wall-clock deadline, token usage limits).
   - Manages task lifecycle transitions with atomic version-epoch concurrency controls.
   - Manages cooperative task cancellation tokens.
4. **Multi-Model Router (`MultiModelRouter`):** Provides a unified provider-agnostic abstraction over multiple LLM backends:
   - Supports capability-based routing (tool use, structured JSON, context window size).
   - Implements tiered fallback and exponential backoff retry policies.
   - Uses **lazy initialization** to prevent missing environment secrets (e.g., `SARVAM_API_KEY`) from blocking application startup or offline testing.
5. **Approval Interceptor & Suspension Subsystem:** Analyzes requested tool calls against `ToolRiskLevel`:
   - Automatically permits `READ_ONLY` and `SAFE_WRITE` actions.
   - Intercepts `SENSITIVE` and `CRITICAL` actions, suspends task execution, calculates SHA-256 cryptographic payload snapshots, and generates single-use resumption nonces.
6. **Tool Executor and Subprocess Sandbox (`ToolExecutor`):** Executes authorized tools inside isolated ephemeral subprocesses:
   - Drops privileges and strips sensitive host environment variables.
   - Enforces strict wall-clock execution deadlines (`asyncio.wait_for`).
   - Captures, bounds, and sanitizes `stdout` and `stderr` streams.
7. **Audit & Checkpoint Ledger:** Emits immutable, append-only structured audit events for every state transition, model inference, tool execution, and approval event.

---

## 4. Execution Lifecycle State Machine

### 4.1 Formal State Definitions
The agent execution lifecycle is governed by an explicit nine-state finite state machine (FSM):

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED : Gateway receives TaskSubmissionRequest
    SUBMITTED --> VALIDATING : Authenticate and validate schemas
    SUBMITTED --> FAILED : Invalid schema / Auth failure

    VALIDATING --> PLANNING : Context established, turn = 1
    VALIDATING --> FAILED : Validation / policy error

    PLANNING --> EXECUTING_TOOL : LLM calls tool (Risk <= SAFE_WRITE)
    PLANNING --> AWAITING_APPROVAL : LLM calls tool (Risk >= SENSITIVE)
    PLANNING --> COMPLETED : LLM returns final text response
    PLANNING --> FAILED : LLM error / Budget exceeded

    EXECUTING_TOOL --> PLANNING : Tool returns result, turn += 1
    EXECUTING_TOOL --> FAILED : Tool timeout / Sandbox crash

    AWAITING_APPROVAL --> RESUMING : Valid signed approval token
    AWAITING_APPROVAL --> FAILED : Approval rejected / Expired
    AWAITING_APPROVAL --> CANCELLED : Cancel request received

    RESUMING --> EXECUTING_TOOL : Digest verified, rehydrate context
    RESUMING --> FAILED : Digest mismatch / Tamper detected

    PLANNING --> CANCELLED : Cancel requested
    EXECUTING_TOOL --> CANCELLED : Cancel requested (Subprocess killed)
    VALIDATING --> CANCELLED : Cancel requested

    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

| State | Description | Category | Invariants Enforced |
| :--- | :--- | :--- | :--- |
| `SUBMITTED` | Initial state. Task accepted by API gateway. | Active | Client request parsed; idempotency evaluated; unauthenticated requests rejected. |
| `VALIDATING` | Identity, tenant permissions, and agent configuration are verified. | Active | Principal must possess execute permission for target `agent_id` in `tenant_id`. |
| `PLANNING` | Execution loop active. Prompt dispatched to LLM via Router. | Active | `turn_count <= max_turns` (default 25); `now() < deadline_at`; token budget unexhausted. |
| `EXECUTING_TOOL` | Low/safe-risk tool is executing inside isolated subprocess sandbox. | Active | Sandbox has strict timeout timer; stdout capped; environment isolated. |
| `AWAITING_APPROVAL` | Sensitive tool call intercepted. Execution suspended. | Suspended | Task halted; cryptographic digest computed and persisted; timeout timer active. |
| `RESUMING` | Approval received. Verifying cryptographic signature and payload digest. | Active | Must match stored payload digest; approval must not be expired; single-use token consumed. |
| `COMPLETED` | Final answer produced by LLM. Resources released. | Terminal | Immutable. No further state transitions allowed. Result cached. |
| `FAILED` | Unrecoverable error encountered (timeout, policy, tool failure, crash). | Terminal | Immutable. Error details sanitized according to RFC 7807 rules. |
| `CANCELLED` | Explicit cancellation requested by authorized principal. | Terminal | Immutable. In-flight subprocesses terminated via SIGTERM/SIGKILL. |

### 4.2 Legal State Transition Matrix
Every state transition must be triggered by an authorized event and satisfy strict guard conditions:

| From State | To State | Trigger Event | Guard Condition / Invariant |
| :--- | :--- | :--- | :--- |
| `SUBMITTED` | `VALIDATING` | `START_VALIDATION` | JWT valid, tenant active, request schema valid. |
| `SUBMITTED` | `FAILED` | `VALIDATION_FAILED` | Malformed payload, invalid token, or forbidden tenant. |
| `SUBMITTED` | `CANCELLED` | `CANCEL_REQUESTED` | Cancel request signed by owning principal or tenant admin. |
| `VALIDATING` | `PLANNING` | `VALIDATION_PASSED` | Agent exists, tools registered, budgets allocated, `turn = 1`. |
| `VALIDATING` | `FAILED` | `POLICY_VIOLATION` | Requested model unavailable, agent inactive, or unauthorized. |
| `VALIDATING` | `CANCELLED` | `CANCEL_REQUESTED` | Authorized cancel token received. |
| `PLANNING` | `EXECUTING_TOOL` | `TOOL_CALL_DETECTED` | Tool risk is `READ_ONLY` or `SAFE_WRITE`; tool whitelisted. |
| `PLANNING` | `AWAITING_APPROVAL`| `SENSITIVE_TOOL_DETECTED`| Tool risk is `SENSITIVE` or `CRITICAL`; digest computed. |
| `PLANNING` | `COMPLETED` | `FINAL_ANSWER_PRODUCED`| Model produced final completion; turn budget respected. |
| `PLANNING` | `FAILED` | `BUDGET_EXCEEDED` | `turn_count > max_turns`, wall-clock expired, or token limit hit. |
| `PLANNING` | `FAILED` | `MODEL_ERROR` | All model provider fallbacks exhausted without valid response. |
| `PLANNING` | `CANCELLED` | `CANCEL_REQUESTED` | Authorized cancel token received; abort inference call. |
| `EXECUTING_TOOL` | `PLANNING` | `TOOL_OUTPUT_RETURNED` | Tool exited 0; output length <= max; `turn_count < max_turns`. |
| `EXECUTING_TOOL` | `FAILED` | `TOOL_TIMEOUT` | Tool subprocess exceeded wall-clock timeout; killed with SIGKILL. |
| `EXECUTING_TOOL` | `FAILED` | `SANDBOX_CRASH` | Subprocess crashed, killed by OOM, or non-retryable exit code. |
| `EXECUTING_TOOL` | `CANCELLED` | `CANCEL_REQUESTED` | In-flight subprocess aborted via SIGTERM followed by SIGKILL. |
| `AWAITING_APPROVAL`| `RESUMING` | `APPROVAL_GRANTED` | Signed approval token received; not expired; nonce valid. |
| `AWAITING_APPROVAL`| `FAILED` | `APPROVAL_REJECTED` | Operator explicitly rejected tool invocation. |
| `AWAITING_APPROVAL`| `FAILED` | `APPROVAL_TIMED_OUT` | Suspension duration exceeded `approval_timeout_seconds`. |
| `AWAITING_APPROVAL`| `CANCELLED` | `CANCEL_REQUESTED` | Authorized cancel token received. |
| `RESUMING` | `EXECUTING_TOOL` | `DIGEST_VERIFIED` | SHA-256 payload digest matches suspended snapshot exactly. |
| `RESUMING` | `FAILED` | `DIGEST_MISMATCH` | Payload tampering detected! Hash mismatch triggers security alert. |

### 4.3 Illegal State Transitions (Strictly Rejected)
The following representative transitions violate lifecycle integrity and must be rejected with an immediate `IllegalStateTransitionError`:
- Terminal to Active: `COMPLETED` $\to$ `PLANNING`, `FAILED` $\to$ `VALIDATING`, `CANCELLED` $\to$ `RESUMING`.
- Skip Planning: `SUBMITTED` $\to$ `EXECUTING_TOOL`, `VALIDATING` $\to$ `RESUMING`.
- Bypassing Approval: `AWAITING_APPROVAL` $\to$ `EXECUTING_TOOL` (without passing through `RESUMING` and cryptographic verification).
- Re-executing Completed Tool: `PLANNING` $\to$ `RESUMING`.

### 4.4 Concurrency and Version-Epoch Locking
To prevent race conditions during state transitions:
1. Every `ExecutionContext` maintains an integer `state_version` (version epoch), starting at `1`.
2. Any state transition must atomically evaluate and increment `state_version`:
   $$\text{CAS}(\text{expected\_version}, \text{new\_state}, \text{new\_version} = \text{expected\_version} + 1)$$
3. If an update is attempted with a stale `state_version`, the transition is rejected with `ConcurrencyConflictError(409 Conflict)`.
4. In-process executions maintain an asynchronous mutual exclusion lock (`asyncio.Lock`) per `execution_id`.

---

## 5. Sequence Diagrams

### 5.1 Standard Autonomous Execution Flow
```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant GW as Gateway (app/main.py)
    participant Auth as JWT Auth
    participant Engine as AgentRuntimeEngine
    participant Router as MultiModelRouter
    participant LLM as Model Provider
    participant Sandbox as Subprocess Sandbox

    Client->>GW: POST /api/v1/tasks (TaskSubmissionRequest)
    GW->>Auth: Verify JWT & extract tenant_id
    Auth-->>GW: SecurityContext(tenant_id, principal_id)
    GW->>Engine: submit_task(context, request)
    Engine-->>GW: ExecutionContext(state=SUBMITTED)
    GW-->>Client: 202 Accepted (TaskStatusResponse)

    rect rgb(240, 248, 255)
        Note over Engine: Lifecycle: VALIDATING -> PLANNING
        loop ReAct Iteration Loop (Turns <= 25)
            Engine->>Router: generate_completion(prompt, tool_schemas)
            Router->>LLM: Ingest prompt & tools
            LLM-->>Router: ToolCall(name="query_db", args={...})
            Router-->>Engine: Parsed ToolCall (Risk=READ_ONLY)
            
            Engine->>Sandbox: execute_tool("query_db", args, timeout=30s)
            Sandbox-->>Engine: ToolInvocationResponse(status=SUCCESS, result={...})
            Note over Engine: Append result to history; increment turn
        end
        Engine->>Router: generate_completion(prompt_with_history)
        Router->>LLM: Ingest conversation history
        LLM-->>Router: Final text completion
        Router-->>Engine: Task result content
        Note over Engine: Lifecycle: PLANNING -> COMPLETED
    end

    Client->>GW: GET /api/v1/tasks/{id}
    GW->>Engine: get_status(id)
    Engine-->>GW: ExecutionContext(state=COMPLETED, output=...)
    GW-->>Client: 200 OK (TaskStatusResponse)
```

### 5.2 Human-in-the-Loop Approval Suspension & Resumption
```mermaid
sequenceDiagram
    autonumber
    actor Client
    actor Operator as Human Approver
    participant Engine as AgentRuntimeEngine
    participant Router as MultiModelRouter
    participant Interceptor as Approval Interceptor
    participant Sandbox as Subprocess Sandbox

    Note over Engine: Task in PLANNING state (Turn 3)
    Engine->>Router: generate_completion(prompt)
    Router-->>Engine: ToolCall(name="transfer_funds", args={amount: 5000})
    Engine->>Interceptor: inspect_call("transfer_funds", args)
    
    Note over Interceptor: Risk Level = SENSITIVE! Trigger Suspension.
    Interceptor->>Interceptor: Compute SHA-256 Digest of (tool, args, execution_id)
    Interceptor-->>Engine: SuspendDirective(digest, nonce, expires_at)
    Note over Engine: Lifecycle: PLANNING -> AWAITING_APPROVAL

    Engine-->>Operator: Webhook / SSE Event (ApprovalRequested, digest)
    
    rect rgb(255, 250, 240)
        Note over Operator: Operator reviews payload & signs approval
        Operator->>Engine: POST /api/v1/tasks/{id}/resume (ApprovalToken)
        Note over Engine: Lifecycle: AWAITING_APPROVAL -> RESUMING
        Engine->>Engine: Verify signature, expiry, and re-compute digest
        alt Digest Matches Stored Snapshot
            Engine->>Sandbox: execute_tool("transfer_funds", args)
            Sandbox-->>Engine: ToolInvocationResponse(SUCCESS)
            Note over Engine: Lifecycle: RESUMING -> PLANNING (Turn 4)
        else Digest Mismatch / Tampering Detected
            Note over Engine: Lifecycle: RESUMING -> FAILED (Security Alert)
        end
    end
```

### 5.3 Cooperative Cancellation Flow
```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant GW as Gateway
    participant Engine as AgentRuntimeEngine
    participant Sandbox as Subprocess Sandbox

    Client->>GW: POST /api/v1/tasks/{id}/cancel
    GW->>Engine: cancel_task(id, principal_id)
    Note over Engine: Verify principal owns execution
    Engine->>Engine: Set cancellation_token.is_set() = True
    
    alt Task in EXECUTING_TOOL
        Engine->>Sandbox: Send SIGTERM to process group
        Note over Sandbox: Wait 5s grace period
        opt Process still running
            Engine->>Sandbox: Send SIGKILL to process group
        end
    else Task in PLANNING / AWAITING_APPROVAL
        Engine->>Engine: Abort pending model call or expire approval hold
    end

    Note over Engine: Lifecycle: -> CANCELLED
    Engine-->>GW: ExecutionContext(state=CANCELLED)
    GW-->>Client: 200 OK (TaskStatusResponse: CANCELLED)
```

---

## 6. Runtime Contracts and Interface Proposals

The runtime layer is defined by strict, type-annotated Python interface specifications (designed for future implementation in `app/agents/runtime.py` and supporting modules):

### 6.1 Security and Execution Context Data Structures
```python
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Set
from uuid import UUID

@dataclass(frozen=True)
class SecurityContext:
    """Immutable caller identity and tenancy boundary."""
    principal_id: str
    tenant_id: str
    roles: Set[str] = field(default_factory=set)
    permissions: Set[str] = field(default_factory=set)
    correlation_id: str = ""

@dataclass
class ExecutionContext:
    """Mutable execution state tracking a single agent task lifecycle."""
    execution_id: UUID
    security_context: SecurityContext
    agent_id: str
    state: str  # SUBMITTED, VALIDATING, PLANNING, etc.
    state_version: int = 1
    turn_count: int = 0
    max_turns: int = 25
    created_at: datetime = field(default_factory=datetime.utcnow)
    deadline_at: datetime = field(default_factory=datetime.utcnow)
    token_usage: Dict[str, int] = field(default_factory=lambda: {"prompt": 0, "completion": 0, "total": 0})
    cost_usd: float = 0.0
    conversation_history: List[Dict[str, Any]] = field(default_factory=list)
    pending_tool_call: Optional[Dict[str, Any]] = None
    approval_digest: Optional[str] = None
    approval_nonce: Optional[str] = None
    final_output: Optional[str] = None
    error_detail: Optional[str] = None
    is_cancelled: bool = False

    def deep_copy_arguments(self, raw_args: Dict[str, Any]) -> Dict[str, Any]:
        """Resolves Phase 3.0 shallow immutability limitation via defensive deep copy."""
        import copy
        return copy.deepcopy(raw_args)
```

### 6.2 Agent Runtime Engine Protocol (`IAgentRuntimeEngine`)
```python
from typing import Protocol, runtime_checkable

@runtime_checkable
class IAgentRuntimeEngine(Protocol):
    """Core orchestrator interface for agent execution."""

    async def submit_task(
        self,
        security_ctx: SecurityContext,
        agent_id: str,
        input_parameters: Dict[str, Any],
        idempotency_key: Optional[str] = None,
        max_turns: int = 25,
        timeout_seconds: int = 300,
    ) -> ExecutionContext:
        """Accepts and validates a new task submission."""
        ...

    async def step_execution(self, execution_id: UUID) -> ExecutionContext:
        """Executes a single step (LLM inference or tool execution) in the ReAct loop."""
        ...

    async def run_to_completion(self, execution_id: UUID) -> ExecutionContext:
        """Drives the execution loop until a terminal state or approval suspension."""
        ...

    async def suspend_for_approval(
        self,
        execution_id: UUID,
        tool_name: str,
        arguments: Dict[str, Any]
    ) -> ExecutionContext:
        """Suspends execution and records cryptographic approval snapshot."""
        ...

    async def resume_task(
        self,
        execution_id: UUID,
        security_ctx: SecurityContext,
        approval_token: str,
        payload_digest: str,
    ) -> ExecutionContext:
        """Resumes a suspended task after verifying approval authenticity."""
        ...

    async def cancel_task(
        self,
        execution_id: UUID,
        security_ctx: SecurityContext,
        reason: str
    ) -> ExecutionContext:
        """Cooperatively cancels an in-flight task."""
        ...

    async def get_status(
        self,
        execution_id: UUID,
        security_ctx: SecurityContext
    ) -> ExecutionContext:
        """Retrieves current execution status with tenant isolation enforcement."""
        ...
```

### 6.3 Multi-Model Router Protocol (`IMultiModelRouter`)
```python
@runtime_checkable
class IMultiModelRouter(Protocol):
    """Abstract interface for LLM provider routing and tool call parsing."""

    async def generate_turn(
        self,
        model_name: str,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        temperature: float = 0.0,
        max_tokens: int = 4096,
        timeout_seconds: float = 60.0,
    ) -> Dict[str, Any]:
        """Dispatches prompt to selected model provider with automated fallback.
        
        Returns dict containing:
          - 'type': 'TEXT' | 'TOOL_CALL'
          - 'content': Optional[str]
          - 'tool_calls': List[Dict[str, Any]]
          - 'usage': {'prompt_tokens': int, 'completion_tokens': int}
        """
        ...
```

### 6.4 Tool Executor Protocol (`IToolExecutor`)
```python
@runtime_checkable
class IToolExecutor(Protocol):
    """Sandboxed execution interface for tools."""

    async def execute_tool(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        security_ctx: SecurityContext,
        timeout_seconds: int = 30,
    ) -> Dict[str, Any]:
        """Executes a validated tool within an isolated subprocess sandbox.
        
        Returns dict containing:
          - 'status': 'SUCCESS' | 'ERROR'
          - 'result': Any
          - 'stdout': str (sanitized)
          - 'execution_duration_ms': int
        """
        ...
```

---

## 7. Identity and Authorization Model

### 7.1 The Five Identity Boundaries
To enforce zero-trust security and absolute multi-tenant partitioning, every operational artifact is bound to five orthogonal identity coordinates:

```mermaid
flowchart LR
    Principal["1. Principal Identity<br/>(sub in JWT: user/svc)"] -->|Authenticates as| Execution
    Tenant["2. Tenant Identity<br/>(tenant_id in JWT)"] -->|Hard Partition Boundary| Execution
    Agent["3. Agent Identity<br/>(agent_id in registry)"] -->|Role and Tool Whitelist| Execution
    Execution["4. Execution Identity<br/>(execution_id: UUIDv4)"] -->|Emits Telemetry| Correlation
    Correlation["5. Correlation Identity<br/>(trace_id, span_id)"]
```

1. **Principal Identity (`principal_id`):** The authenticated human user or automated service identity, extracted strictly from the validated JWT `sub` claim.
2. **Tenant Identity (`tenant_id`):** The cryptographic multi-tenant boundary, extracted strictly from the JWT `tenant_id` claim. Cross-tenant access is physically impossible: all data lookups, in-memory caches, and database sessions enforce `tenant_id = :current_tenant_id`.
3. **Agent Identity (`agent_id`):** The registered autonomous entity definition, possessing a specific configuration, system prompt, authorized tool list, and maximum resource budget.
4. **Execution Identity (`execution_id`):** A unique, cryptographically random UUIDv4 identifying a single run/lifecycle of an agent task.
5. **Correlation Identity (`trace_id`, `span_id`):** W3C Trace Context identifiers passed through headers (`traceparent`) to correlate gateway HTTP requests, Celery tasks, LLM inferences, and sandbox executions.

### 7.2 Confused-Deputy Attack Prevention
A common vulnerability in agentic architectures occurs when an unprivileged user triggers an agent that possesses elevated tool privileges (e.g., database admin), allowing the user to indirectly execute unauthorized actions.

**AgentOps Mathematical Permission Invariant:**
An execution is authorized to invoke a tool $T$ if and only if $T$ is permitted by **both** the Agent specification and the Calling Principal:
$$\text{Authorized}(T) \iff (T \in \text{Permitted}_{\text{agent}}) \land (T \in \text{Permitted}_{\text{principal}}) \land (\text{Tenant}(T) = \text{Tenant}_{\text{context}})$$

If an agent attempts to execute a tool outside the principal's personal entitlement set, the runtime immediately aborts with an RFC 7807 `403 Forbidden` (`INSUFFICIENT_PRINCIPAL_PERMISSIONS`).

---

## 8. Tool Security Model

### 8.1 Tool Registration and Schema Validation
Every tool exposed to agents must be registered with a strict Pydantic v2 `ToolDefinition` (matching `app/tools/schemas.py`). Dynamic or unvalidated tool registration is forbidden. Tool inputs and outputs are validated strictly against their JSON Schema definitions before and after execution.

### 8.2 Risk Classification Matrix
Tools are classified into four immutable risk tiers governing their dispatch mechanics:

| Risk Level | Enum Value | Examples | Dispatch Mechanism | Approval Requirement |
| :--- | :--- | :--- | :--- | :--- |
| **Tier 1: Read-Only** | `READ_ONLY` | Web search, doc retrieval, calculator, read-only SQL query | Automated dispatch via Subprocess Sandbox | None. Automated audit logging. |
| **Tier 2: Safe Write** | `SAFE_WRITE` | Append to session scratchpad, create draft, format document | Automated dispatch with sandbox isolation | None. Automated audit logging with diff tracking. |
| **Tier 3: Sensitive** | `SENSITIVE` | Sending email, executing financial transaction, modifying DB | Intercepted & Suspended | **Mandatory Human Approval.** Signed cryptographic token required. |
| **Tier 4: Critical** | `CRITICAL` | Dropping database tables, deploying code, transferring admin | Intercepted & Suspended | **Dual-Operator / Multi-Party Approval.** Hardware key or multi-signature token. |

### 8.3 Subprocess Sandbox Architecture
Tool execution must never occur within the main application process. Instead, tools execute inside ephemeral subprocess sandboxes:

```mermaid
flowchart TD
    Engine["AgentRuntimeEngine"] -->|execute_tool()| Executor["ToolExecutor"]
    Executor --> FilterEnv["Sanitize Environment (Strip SECRETS, .env, DB_PASS)"]
    FilterEnv --> Subprocess["asyncio.create_subprocess_exec()"]
    
    subgraph SandboxBoundary["OS Subprocess Sandbox Boundary"]
        Subprocess --> DropPrivs["Run as unprivileged user (nobody / sandbox_user)"]
        DropPrivs --> RestrictedFS["Read-only root filesystem / Temp scratchpad only"]
        RestrictedFS --> ExecPy["python -m app.tools.runner <tool> <args>"]
    end

    ExecPy --> Monitor["Process Watchdog"]
    Monitor --> WallClock["Wall-Clock Timeout (max 30s)"]
    Monitor --> PipeCap["Stdout/Stderr Pipe Capping (max 1MB)"]
    
    WallClock -->|Timeout Exceeded| KillProc["SIGTERM -> 5s -> SIGKILL process group"]
    KillProc --> ReturnErr["Return TIMED_OUT response"]
    PipeCap --> ReturnSuccess["Sanitize & Return Output"]
```

1. **Environment Sanitization:** The subprocess inherits **zero** host secrets. Sensitive variables (`DATABASE_URL`, `JWT_SECRET`, `SARVAM_API_KEY`, etc.) are stripped. Only an explicit whitelist of safe system variables (`PATH`, `PYTHONPATH`) is provided.
2. **Resource Capping:**
   - Wall-clock execution timeout strictly enforced via `asyncio.wait_for(timeout=30)`.
   - `stdout` and `stderr` pipes are capped at 1,048,576 bytes (1 MB) to prevent denial-of-service via memory exhaustion.
3. **Graceful and Forceful Termination:** If a subprocess exceeds its timeout, the runtime sends `SIGTERM` to the entire process group. If the process does not terminate within 5 seconds, it is terminated forcefully via `SIGKILL`.

### 8.4 External Side-Effect Uncertainty
When an external tool invocation times out or fails with a network partition, the runtime **cannot determine whether the external side effect occurred** (e.g., whether the payment gateway processed the charge before the connection dropped).
- *Strict Architectural Rule:* Non-idempotent tools that fail with network timeouts must be marked with `status = UNKNOWN_EXTERNAL_EFFECT`.
- The runtime engine is strictly **prohibited from automatically retrying** tools marked with `UNKNOWN_EXTERNAL_EFFECT`. It must suspend or fail the task, requiring human intervention.

---

## 9. Approval Lifecycle

### 9.1 Interactive Human Approval vs. Pre-Authorized Dispatch
A central finding of the Phase 3.0 audit was the fundamental distinction between:
1. **Pre-Authorized Single-Action Dispatch (SQL Contract Revision 1.10):** Modeled by `public.approvals` and `public.claim_approval_for_dispatch()`. Designed for background dispatching of actions that are *already approved* (`approvals.status = 'approved'`).
2. **Interactive Human Approval (AgentOps Phase 3.1):** An asynchronous workflow where an autonomous agent *halts its execution loop* mid-turn, solicits human input, and waits indefinitely for an operator's decision.

### 9.2 Cryptographic Approval Binding Specification
To guarantee that an approved payload cannot be tampered with or substituted prior to execution, the platform implements strict cryptographic payload binding:

$$\text{Digest} = \text{SHA-256}\Big(\text{tenant\_id} \,\|\, \text{execution\_id} \,\|\, \text{tool\_name} \,\|\, \text{canonical\_json}(\text{arguments}) \,\|\, \text{nonce}\Big)$$

```mermaid
sequenceDiagram
    autonumber
    participant Engine as AgentRuntimeEngine
    participant Store as Approval Ledger
    actor Approver as Human Operator
    participant Executor as ToolExecutor

    Note over Engine: Reaches SENSITIVE tool call
    Engine->>Engine: Generate random UUIDv4 nonce
    Engine->>Engine: Compute SHA-256 Digest of canonical payload
    Engine->>Store: Store ApprovalRequest(id, digest, nonce, expires_at)
    Engine-->>Approver: Notify Approver (Payload, Digest, Nonce)
    
    Note over Approver: Reviews payload & approves
    Approver->>Engine: Submit Decision(APPROVED, Signature/Token)
    
    rect rgb(245, 255, 245)
        Note over Engine: Verification Stage
        Engine->>Engine: Check now() < expires_at
        Engine->>Engine: Check nonce not previously consumed
        Engine->>Engine: Recompute SHA-256 Digest from raw arguments
        alt Recomputed Digest == Stored Digest
            Engine->>Store: Mark Nonce CONSUMED
            Engine->>Executor: Execute Tool
        else Mismatch Detected
            Engine->>Store: Mark Nonce REVOKED
            Engine->>Engine: Raise SecurityTamperAlert! Halt Task.
        end
    end
```

### 9.3 Anti-Replay and Revocation Semantics
- **Single-Use Consumption:** Every approval token carries a unique cryptographic nonce. Upon execution, the nonce is immediately consumed. Replaying an approval token yields `APPROVAL_ALREADY_CONSUMED (409 Conflict)`.
- **Time-to-Live (TTL):** Approvals carry an explicit `expires_at` timestamp (default: 24 hours). Expired approvals transition to `EXPIRED` and cannot resume execution.
- **Explicit Revocation:** A pending approval can be revoked by any tenant administrator at any time, instantly transitioning the suspended task to `CANCELLED` or `FAILED`.

---

## 10. Idempotency and Delivery Semantics

### 10.1 Request Deduplication Architecture
To prevent duplicate task submissions and race conditions caused by network retries, clients may supply an `Idempotency-Key` HTTP header.

$$\text{Idempotency Fingerprint} = \text{SHA-256}\Big(\text{tenant\_id} \,\|\, \text{principal\_id} \,\|\, \text{idempotency\_key} \,\|\, \text{request\_body}\Big)$$

| Scenario | Condition | System Action | HTTP Response |
| :--- | :--- | :--- | :--- |
| **New Request** | Key not seen within TTL | Create `ExecutionContext`, store key and request hash | `202 Accepted` (New `task_id`) |
| **Identical Retry** | Key seen, request hash matches, task in-flight | Return existing execution pointer | `202 Accepted` (Existing `task_id`) |
| **Completed Retry** | Key seen, request hash matches, task completed | Return cached final status and result | `200 OK` (Cached `TaskStatusResponse`) |
| **Payload Mismatch** | Key seen, but request hash **differs** | Reject request as ambiguous / conflicting | `422 Unprocessable Content` (RFC 7807) |
| **Concurrent Duplicates** | Multiple concurrent requests with same key | Distributed mutex: first acquires lock; others wait | `202 Accepted` or `409 Conflict` |

### 10.2 Delivery Guarantees
- **No False "Exactly-Once" Claims:** In a distributed system with external tool integrations, true "exactly-once" execution is physically impossible when external tools lack atomic two-phase commit (2PC) interfaces.
- **AgentOps Delivery Contract:**
  1. Internal message dispatch: **At-least-once delivery**.
  2. Agent execution steps: **At-least-once dispatch with deterministic idempotency deduplication**.
  3. External tools: **At-most-once execution for non-idempotent actions; at-least-once with retry for declared idempotent tools**.

---

## 11. Cancellation and Recovery Design

### 11.1 Cooperative Cancellation Protocol
Agent tasks are long-running asynchronous workflows that must support safe, non-destructive cancellation:
1. When a client issues `POST /api/v1/tasks/{id}/cancel`, the gateway verifies that the caller owns the execution or is a tenant administrator.
2. The runtime engine sets the task's `is_cancelled = True` flag and fires an `asyncio.Event` cancellation token.
3. Every step in the ReAct execution loop polls the cancellation token:
   - Before dispatching a prompt to the LLM.
   - Before executing any tool call.
   - During tool execution: if a subprocess sandbox is active, it receives an immediate `SIGTERM` followed by `SIGKILL`.
4. The task state transitions to `CANCELLED`, resources are released, and an audit event is logged.

### 11.2 Crash Recovery Boundaries
In the event of a worker process crash or container restart:

```mermaid
flowchart TD
    Crash["Worker Process Crashes Mid-Execution"] --> Detection["Health Monitor / Heartbeat Reaper Detects Crash"]
    Detection --> EvalState["Inspect Task State"]

    EvalState -->|State == EXECUTING_TOOL| Ambiguous["Tool Execution Boundary Unknown"]
    Ambiguous --> FailSafe["Mark Task FAILED (NON_RECOVERABLE_CRASH)<br/>Do NOT automatically re-execute tool!"]

    EvalState -->|State == PLANNING / Turn Boundary| Recoverable["Turn Checkpoint Valid"]
    Recoverable --> Replay["Phase 3: Ephemeral Test Replay<br/>Phase 4: Rehydrate from public.task_checkpoints"]

    EvalState -->|State == AWAITING_APPROVAL| SafeHold["Approval State Preserved"]
    SafeHold --> ResumeHold["Keep in AWAITING_APPROVAL until operator action"]
```

- **Ephemeral Application-Level Boundary (Phase 3):** Tasks in memory are lost on process crash. Recovery is simulated in unit/integration tests using in-memory state snapshots.
- **Durable Relational Boundary (Phase 4 Evolution):** Requires formal persistence in `public.tasks` and `public.task_checkpoints` to allow survivor worker nodes to re-lease and resume tasks without repeating previously executed tool side effects.

---

## 12. Model Routing Architecture

### 12.1 Provider Abstraction and Lazy Client Initialization
To prevent missing API keys (e.g. `SARVAM_API_KEY`) from preventing application startup or breaking offline test execution, all model provider clients must adhere to a strict **lazy initialization pattern**:

```python
class MultiModelRouter:
    """Manages model selection, fallback tiers, and lazy provider client instantiation."""

    def __init__(self):
        self._clients: Dict[str, Any] = {}

    def get_client(self, provider: str):
        """Instantiates provider client only when first invoked."""
        if provider not in self._clients:
            if provider == "sarvam":
                from app.llm.sarvam import SarvamClient
                self._clients[provider] = SarvamClient()
            elif provider == "mock":
                from tests.mocks.mock_llm import SyntheticMockClient
                self._clients[provider] = SyntheticMockClient()
            else:
                raise ValueError(f"Unsupported provider: {provider}")
        return self._clients[provider]
```

### 12.2 Tiered Fallback and Capability Matching
The router maps requested model tiers to concrete provider implementations based on task requirements:

| Capability Tier | Primary Model | Secondary Fallback | Offline Test Provider | Capability Invariants |
| :--- | :--- | :--- | :--- | :--- |
| **Fast / Reasoning** | Sarvam Chat / Claude 3.5 Sonnet | OpenAI GPT-4o-mini | `SyntheticMockClient` | JSON Schema support, Tool calling |
| **Complex Planning** | Claude 3.5 Opus / GPT-4o | Gemini 1.5 Pro | `SyntheticMockClient` | 128k+ context, System prompts |
| **Offline Synthetic** | `SyntheticMockClient` | None | `SyntheticMockClient` | Deterministic scripted responses |

### 12.3 Token Budgeting and Cost Controls
Every `ExecutionContext` enforces strict token and financial boundaries:
- `max_prompt_tokens`: Maximum tokens allowed in input history (e.g., 32,000). Context sliding window pruning is triggered when reached.
- `max_completion_tokens`: Maximum tokens generated per turn (e.g., 4,096).
- `max_task_budget_usd`: Hard ceiling on financial expenditure per task. If cumulative cost exceeds budget, the task is immediately terminated with `FAILED (BUDGET_EXCEEDED)`.

---

## 13. Observability and Audit Requirements

### 13.1 Append-Only Audit Event Ledger
Every execution emits structured, append-only JSON audit events:

```json
{
  "event_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "timestamp": "2026-11-24T02:30:00.123456Z",
  "execution_id": "a588a906-e458-44c9-b061-4b438a878e4e",
  "tenant_id": "tenant-corp-acme",
  "principal_id": "user_service_account_01",
  "agent_id": "financial_reconciliation_agent",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "event_type": "TOOL_INVOCATION_REQUESTED",
  "turn_number": 3,
  "payload": {
    "tool_name": "transfer_funds",
    "risk_level": "SENSITIVE",
    "arguments_sanitized": {
      "account_id": "acc_***REDACTED***",
      "amount": 5000.00
    },
    "payload_digest": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
  }
}
```

### 13.2 Sensitive Data Redaction and Log Protection
To resolve the Phase 3.0 exception logging limitation:
1. **Redaction Filter Engine:** All log formatters and audit sinks pass strings through a regex sanitization pipeline targeting:
   - Bearer tokens (`Bearer [a-zA-Z0-9\-\._~\+\/]+=*`) $\to$ `Bearer [REDACTED]`
   - API Keys (`(api[_-]?key|secret|password|token)\s*[:=]\s*['"][^'"]+['"]`) $\to$ `\1: [REDACTED]`
   - Credit Cards and Social Security Numbers $\to$ `[REDACTED_PII]`
2. **Stack Trace Isolation:** Stack traces generated by unhandled exceptions are logged strictly to internal diagnostic streams with sensitive locals sanitized. Client responses receive strictly compliant RFC 7807 problem details with zero internal implementation exposure.

---

## 14. Threat Model and Failure-Mode Analysis

### 14.1 STRIDE Threat Analysis
| STRIDE Category | Threat Description | Attack Vector | AgentOps Architectural Defense |
| :--- | :--- | :--- | :--- |
| **Spoofing** | Adversary impersonates another tenant or principal. | Forged JWT or modified HTTP headers. | Strict asymmetric cryptographic JWT signature verification (`app/security/jwt.py`). Claims extracted from payload, never client headers. |
| **Tampering** | Malicious alteration of tool arguments during approval suspension. | MITM attack or compromised database row. | SHA-256 payload digest verified at resumption (`RESUMING` state). Any modification causes immediate task abort. |
| **Repudiation** | Operator denies approving a sensitive tool execution. | Disputed administrative action. | Immutable, append-only audit event logging with approver `principal_id`, timestamp, and signed decision token. |
| **Information Disclosure** | Leakage of tenant data across boundaries or into logs. | Cross-tenant queries or uncaught exception traces. | Hard tenant isolation in memory and database; automated regex log redaction; RFC 7807 error sanitization. |
| **Denial of Service** | Agent enters infinite ReAct loop or spawns runaway processes. | Prompt injection or recursive tool calls. | Hard limits: `max_turns <= 25`, wall-clock timeouts (30s tool, 300s task), pipe capping (1 MB), token budgets. |
| **Elevation of Privilege** | Confused-deputy attack exploiting high-privilege agent tools. | Unprivileged user triggers admin agent tool. | Dual-authorization check: Action permitted if and only if permitted by **both** agent definition and principal claims. |

### 14.2 Failure-Mode and Effects Analysis (FMEA)
| Failure Mode | Root Cause | Severity | System Detection | Fail-Safe Response |
| :--- | :--- | :--- | :--- | :--- |
| **Tool Subprocess Hang** | Deadlock or infinite loop in tool code | High | Subprocess watchdog timer (`asyncio.wait_for`) | Terminate process group via `SIGTERM` $\to$ `SIGKILL`; transition task to `FAILED`. |
| **LLM Provider Outage** | 503 / 429 from primary provider | Medium | Router HTTP status monitor | Automatic exponential backoff; failover to secondary provider. |
| **Approval Token Expired** | Approver took >24 hours to review | Low | Resumption timestamp check | Reject resumption; transition task from `AWAITING_APPROVAL` to `FAILED`. |
| **Memory Exhaustion (OOM)** | Tool process attempts to allocate massive RAM | High | OS OOM Killer / Subprocess return code | Sandbox catches non-zero exit; masks error; transitions task to `FAILED`. |

---

## 15. SQL Revision 1.10 Compatibility Matrix

To preserve the absolute immutability of the frozen database contract, every proposed capability is categorized against SQL Contract Revision 1.10:

| Proposed Runtime Capability | SQL Revision 1.10 Status | Classification | Architectural Realization in Phase 3 |
| :--- | :--- | :--- | :--- |
| **Pre-Authorized Tool Dispatch** | Modeled by `public.approvals` and `public.approval_outbox` | **SUPPORTED BY CURRENT CONTRACT** | Utilizes `public.claim_approval_for_dispatch()` strictly for pre-authorized actions (`status = 'approved'`). |
| **Single-Action Result Ingestion**| Modeled by `public.ingest_approval_result()` | **SUPPORTED BY CURRENT CONTRACT** | Stores single-action execution outcomes and records worker assignments. |
| **Digest Verification on Dispatch**| Enforced by `TEST-CLM-11` in `run_test_harness.py` | **SUPPORTED BY CURRENT CONTRACT** | Ensures `payload_snapshot` matches cryptographic hash upon dispatch. |
| **Multi-Turn ReAct Execution Loop**| Tables enforce 1:1:1 invariant (`uq_approval_execution`)| **APPLICATION-LEVEL ONLY** | Orchestrated purely within `AgentRuntimeEngine` in application memory. Zero DB row updates per turn. |
| **Multi-Model Provider Routing** | No database dependencies | **APPLICATION-LEVEL ONLY** | Handled by `MultiModelRouter` using in-memory provider clients. |
| **Subprocess Tool Sandboxing** | No database dependencies | **APPLICATION-LEVEL ONLY** | Managed by OS subprocess APIs in `ToolExecutor`. |
| **Ephemeral Request Idempotency** | No durable task idempotency table | **APPLICATION-LEVEL ONLY** | Implemented using in-memory TTL cache (`IdempotencyLedger`). |
| **Sensitive Data Log Redaction** | Logging layer concern | **APPLICATION-LEVEL ONLY** | Realized via custom logging filters and RFC 7807 sanitizers. |
| **Durable Multi-Turn Task Entity**| Revision 1.10 has no `public.tasks` table | **UNSUPPORTED / PHASE 4 DEFERRED** | Deferred to Phase 4 schema evolution (`public.tasks`). |
| **Durable Task Checkpointing** | `approval_outbox` is immutable single-action snapshot | **UNSUPPORTED / PHASE 4 DEFERRED** | Deferred to Phase 4 schema evolution (`public.task_checkpoints`). |
| **Durable Task Idempotency Store**| No general-purpose idempotency table | **UNSUPPORTED / PHASE 4 DEFERRED** | Deferred to Phase 4 schema evolution (`public.idempotency_records`). |
| **Interactive Human Approval FSM** | `approvals` table requires pre-approved status for dispatch | **UNSUPPORTED / PHASE 4 DEFERRED** | Interactive approval suspension state managed in-memory for Phase 3; DB persistence deferred. |
| **Cross-Worker Task Crash Recovery**| Lacks re-leasing and turn checkpoint rehydration | **UNSUPPORTED / PHASE 4 DEFERRED** | Full crash-resilient worker re-leasing deferred to Phase 4. |

---

## 16. Future Phase 3.x Implementation Decomposition

The implementation of the AgentOps platform across Phase 3 is decomposed into distinct, sequential subphases. **No subphase may commence without explicit operator authorization:**

```mermaid
flowchart LR
    P30["Phase 3.0: Transport Contracts<br/>(COMPLETED)"] --> P31["Phase 3.1: Architecture & Design<br/>(CURRENT - DESIGN ONLY)"]
    P31 --> P32["Phase 3.2: Runtime Engine & Router<br/>(UNAUTHORIZED)"]
    P32 --> P33["Phase 3.3: Gateway & Streaming Endpoints<br/>(UNAUTHORIZED)"]
    P33 --> P34["Phase 3.4: Worker Dispatch & Sandboxing<br/>(UNAUTHORIZED)"]
    P34 --> P35["Phase 3.5: Client SDK & E2E Demo<br/>(UNAUTHORIZED)"]
```

### 16.1 Subphase Breakdown
1. **Phase 3.2 — Agent Execution Engine & Multi-Model Router:**
   - Implement `AgentRuntimeEngine` in `app/agents/runtime.py`.
   - Implement `MultiModelRouter` with lazy client initialization in `app/llm/router.py`.
   - Implement unit tests using synthetic mock LLM providers (100% offline, zero network).
2. **Phase 3.3 — Gateway Task Submission & Streaming Endpoints:**
   - Expose `POST /api/v1/tasks` and `GET /api/v1/tasks/{id}` on FastAPI gateway (`app/main.py`).
   - Implement Server-Sent Events (SSE) streaming for real-time turn execution monitoring.
   - Implement gateway unit tests using FastAPI `TestClient`.
3. **Phase 3.4 — Worker Task Dispatch & Subprocess Sandboxing:**
   - Implement `ToolExecutor` and subprocess sandbox runner in `app/tools/executor.py`.
   - Implement wall-clock execution watchdog and stdout/stderr stream cappers.
   - Implement security test suite verifying environment variable stripping and timeout enforcement.
4. **Phase 3.5 — Client SDK & End-to-End Enterprise Demonstration:**
   - Develop lightweight Python Client SDK in `sdk/`.
   - Construct end-to-end multi-turn agent demonstration script running completely offline.
   - Complete Phase 3 master closeout and verification audit.

---

## 17. Phase 4 Dependencies (Explicitly Deferred)

To bridge the gap between Phase 3 application testing and enterprise production durability, the following relational database capabilities are formally documented and **explicitly deferred to Phase 4 (SQL Contract Revision 2.0)**:

### 17.1 Proposed Schema Evolution Specifications (Non-Authoritative Draft)
```sql
-- DRAFT PROPOSAL FOR PHASE 4 EVOLUTION (DO NOT EXECUTE IN PHASE 3)

-- 1. General-Purpose Task Entity
CREATE TABLE public.tasks (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(64) NOT NULL,
    principal_id VARCHAR(128) NOT NULL,
    agent_id VARCHAR(64) NOT NULL,
    state VARCHAR(32) NOT NULL DEFAULT 'SUBMITTED',
    state_version INTEGER NOT NULL DEFAULT 1,
    current_turn INTEGER NOT NULL DEFAULT 0,
    max_turns INTEGER NOT NULL DEFAULT 25,
    input_parameters JSONB NOT NULL,
    final_output TEXT,
    error_detail JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    deadline_at TIMESTAMPTZ NOT NULL,
    CONSTRAINT chk_task_state CHECK (state IN (
        'SUBMITTED', 'VALIDATING', 'PLANNING', 'EXECUTING_TOOL', 
        'AWAITING_APPROVAL', 'RESUMING', 'COMPLETED', 'FAILED', 'CANCELLED'
    ))
);

-- 2. Multi-Turn Task Checkpoint Ledger
CREATE TABLE public.task_checkpoints (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    task_id UUID NOT NULL REFERENCES public.tasks(id) ON DELETE CASCADE,
    tenant_id VARCHAR(64) NOT NULL,
    turn_number INTEGER NOT NULL,
    state_snapshot JSONB NOT NULL,
    conversation_history JSONB NOT NULL,
    tokens_consumed INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT uq_task_turn UNIQUE (task_id, turn_number)
);

-- 3. Durable Idempotency Ledger
CREATE TABLE public.idempotency_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(64) NOT NULL,
    principal_id VARCHAR(128) NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    task_id UUID REFERENCES public.tasks(id),
    response_snapshot JSONB,
    status VARCHAR(32) NOT NULL DEFAULT 'IN_FLIGHT',
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT uq_tenant_idempotency UNIQUE (tenant_id, idempotency_key)
);
```

*Explicit Governance Statement:* The above SQL definitions represent preliminary design proposals for Phase 4. **No Alembic migrations, DDL scripts, or database schema modifications are authorized or executed in Phase 3.1.**

---

## 18. Acceptance Criteria

The Phase 3.1 Agent Execution Architecture and Runtime Design shall be deemed acceptable if and only if it satisfies all of the following objective criteria:

1. **Source Grounding:** Directly addresses the 0-byte state of `app/agents/runtime.py` and builds strictly on the verified Phase 3.0 transport models in `app/tools/schemas.py`.
2. **Contract Immutability:** Does not assume or require any modifications to SQL Contract Revision 1.10. Classifies all persistence capabilities accurately.
3. **FSM Completeness:** Defines an exhaustive finite state machine with 9 discrete states, explicit transition guards, an illegal transition matrix, and optimistic version locking.
4. **Security Rigor:** Establishes the 5-layer identity boundary, dual-authorization confused-deputy defense, subprocess sandbox isolation rules, and cryptographic payload digest matching.
5. **Phase 3.0 Remediation:** Incorporates concrete architectural mitigations for shallow immutability (defensive deep copying) and exception logging (redaction filters).
6. **Implementation Gating:** Does not claim implementation completion. Concludes with the mandated decision status without authorizing Phase 3.2.

---

## 19. Unresolved Decisions and Risks

The following technical trade-offs are flagged for independent architectural review:

1. **In-Memory vs. Redis for Phase 3 Ephemeral Idempotency:**
   - *Trade-off:* An in-memory Python dictionary (`IdempotencyLedger`) avoids external dependencies during unit tests but does not survive multi-process worker configurations.
   - *Resolution:* In Phase 3, an abstract `IIdempotencyStore` protocol will be implemented with an in-memory adapter for offline testing and an optional Redis adapter for multi-worker environments.
2. **Subprocess Isolation vs. Container Sandboxing:**
   - *Trade-off:* OS subprocesses (`asyncio.create_subprocess_exec`) provide fast startup (<10ms) and zero Docker dependencies, but do not provide complete Linux namespace/cgroup isolation on Windows developer hosts.
   - *Resolution:* Subprocess isolation is designated as the standard Phase 3 developer runner. A containerized runner (gVisor / Firecracker / Docker) will be designed as a configurable enterprise adapter.
3. **LLM Context Pruning Strategy:**
   - *Trade-off:* Naive sliding-window truncation can discard critical initial system instructions, while recursive summarization consumes additional tokens and latency.
   - *Resolution:* The runtime engine will preserve turn 0 (system prompt and goal) and truncate turns $1 \dots (N - k)$ using a pinned sliding window.

---

## 20. Explicit Implementation Authorization Gates

### 20.1 Implementation Status
- **Phase 3.0:** Formally closed.
- **Phase 3.1:** **DESIGN SPECIFICATION COMPLETED.**
- **Phase 3.2 (Runtime Engine Implementation):** **STRICTLY UNAUTHORIZED.**
- **Phase 4 (Database Schema Evolution):** **STRICTLY UNAUTHORIZED.**
- **Stage 5 (Live Database Test Harness):** **STRICTLY UNAUTHORIZED — STANDING HOLD.**

### 20.2 Authorization Invariant
Under no circumstances shall any agent, script, or operator:
- Create or modify any application source files in `app/`.
- Create or modify any test files in `tests/`.
- Execute any unit, integration, or harness test suites.
- Execute any SQL, DDL, or Alembic migrations.
- Access or read any `.env`, secret, or credential files.
- Execute any Git commands (`status`, `commit`, `push`, `branch`, etc.).

Any commencement of Phase 3.2 source implementation requires a fresh, explicit, and unambiguous written authorization directive from the human operator following the independent review of this document.

---

## Final Decision Verdict

```
================================================================================
FINAL VERDICT: DESIGN COMPLETE — READY FOR INDEPENDENT REVIEW
================================================================================
```
The Phase 3.1 Agent Execution Architecture and Runtime Design Specification is complete, comprehensive, source-grounded, and fully aligned with all frozen governance baselines. It is submitted herewith for independent operator review.

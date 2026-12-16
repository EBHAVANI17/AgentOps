# AgentOps Phase 3.1 — Agent Execution Architecture and Runtime Design Specification (Revision 1.1)

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> - **Architecture Baseline:** `V3.4.10 — FROZEN`
> - **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`
> - **Alembic Head:** `881bcb83d7fa (4 migrations preserved, unexecuted)`
> - **Phase 3.0 Status:** Formally closed for administrative baseline purposes.
> - **Phase 3.1 Status:** Revision 1.1 — Adversarial Finding Remediation and Architecture Correction.
> - **Stage 5 Live PostgreSQL Test Harness:** `STRICTLY UNAUTHORIZED — STANDING HOLD`.
> - **Phase 4 Database Schema Evolution:** `STRICTLY UNAUTHORIZED / DEFERRED`.
> - **Phase 3.2 Runtime Implementation:** `STRICTLY UNAUTHORIZED / BLOCKED`.
> - **Governance Compliance:** Offline architecture specification and documentation only. Zero Docker operations, zero PostgreSQL connections, zero SQL executions, zero migrations, zero credentials accessed, zero source/test modifications, and **zero Git commands** executed.

---

## 1. Revision History and Document Metadata

| Version | Date | Author / Entity | Status | Core Changes / Remediation Trigger |
| :--- | :--- | :--- | :--- | :--- |
| **1.0** | 2026-11-24 | Antigravity Platform Architect | Conditionally Accepted | Initial Phase 3.1 runtime design specification (61,107 bytes, SHA-256: `32ac6a...`). |
| **1.1** | 2026-11-24 | Antigravity Platform Architect | **Completed Design Baseline** | **Adversarial Remediation:** Fully addresses all 10 findings from [PHASE_3_1_INDEPENDENT_ADVERSARIAL_REVIEW.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_INDEPENDENT_ADVERSARIAL_REVIEW.md). Decouples execution lifecycle from external side-effect states; establishes platform-aware tool isolation; establishes concurrency capability matrix; enforces tenant data residency in model routing; standardizes on RFC 8785 JSON canonicalization; replaces regex-only redaction with structured allowlisting. |

---

## 2. Executive Architecture Decision

### 2.1 Decoupled Execution, Tool, and Side-Effect Dimensions
The central breakthrough of Revision 1.1 is the formal decoupling of what was previously a flat, 9-state state machine into **four orthogonal, coordinated lifecycles**:
1. **Execution Lifecycle:** The internal orchestrator lifecycle of the agent task (`SUBMITTED`, `QUEUED`, `VALIDATING`, `PLANNING`, `EXECUTING`, `AWAITING_APPROVAL`, `RESUMING`, `CANCELLING`, `COMPLETED`, `FAILED`, `CANCELLED`).
2. **Tool Invocation Lifecycle:** The operational state of the local tool runner process (`NOT_INVOKED`, `PREPARING`, `DISPATCHED_TO_RUNNER`, `RUNNING`, `TIMED_OUT`, `CRASHED`, `SUCCEEDED`).
3. **External Side-Effect Lifecycle:** The real-world state of the mutated resource (`NOT_STARTED`, `IN_PROGRESS`, `CONFIRMED_SUCCESS`, `CONFIRMED_FAILED`, `UNKNOWN`).
4. **Cancellation Lifecycle:** The progress of cooperative abort requests (`NONE`, `REQUESTED`, `PROPAGATED`, `TERMINATING_PROCESS`, `TERMINATED`, `RECONCILIATION_REQUIRED`).

```mermaid
flowchart TD
    subgraph ExecutionDim["1. Execution Lifecycle"]
        E1[SUBMITTED] --> E2[QUEUED]
        E2 --> E3[VALIDATING]
        E3 --> E4[PLANNING]
        E4 --> E5[EXECUTING]
        E4 --> E6[AWAITING_APPROVAL]
        E6 --> E7[RESUMING]
        E7 --> E5
        E5 --> E4
        E5 --> E8[CANCELLING]
        E4 --> E9[COMPLETED]
        E5 --> E10[FAILED]
        E8 --> E11[CANCELLED]
    end

    subgraph ToolDim["2. Tool Invocation Lifecycle"]
        T1[NOT_INVOKED] --> T2[PREPARING]
        T2 --> T3[DISPATCHED_TO_RUNNER]
        T3 --> T4[RUNNING]
        T4 --> T5[TIMED_OUT]
        T4 --> T6[CRASHED]
        T4 --> T7[SUCCEEDED]
    end

    subgraph SideEffectDim["3. External Side-Effect Lifecycle"]
        S1[NOT_STARTED] --> S2[IN_PROGRESS]
        S2 --> S3[CONFIRMED_SUCCESS]
        S2 --> S4[CONFIRMED_FAILED]
        S2 --> S5[UNKNOWN]
    end

    ExecutionDim -.->|Drives| ToolDim
    ToolDim -.->|Mutates| SideEffectDim
```

### 2.2 Core Governance Invariant
Under SQL Contract Revision 1.10, the platform provides **zero durable task persistence, zero task checkpoints, and zero multi-worker locking**. Therefore:
- Phase 3 application-level execution is strictly qualified as **Single-Worker Ephemeral In-Memory Execution**.
- Multi-worker distributed safe execution, durable task queues, and relational checkpointing are **explicitly deferred to Phase 4 (SQL Contract Revision 2.0)**.
- Any tool invocation resulting in `SideEffectState.UNKNOWN` **strictly forbids automated retries** and requires human or administrative reconciliation.

---

## 3. Evidence and Assumptions

### 3.1 Repository Verified Baseline
Every architectural assertion in this specification builds upon verified repository files:
- `app/agents/runtime.py`: Verified 0 bytes (SHA-256: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`). No runtime exists.
- `app/tools/schemas.py`: Verified 168 lines (SHA-256: `ef9e695592bfb905b781dcf07be2d8ecc433437322061ea1bbebb538d26cd8eb`). 5 Pydantic v2 transport models + 1 enum.
- `app/main.py`: Verified 237 lines (SHA-256: `49895516c7c27684c47571d5603a00eac5afededcc9497640219a6dadc4ab7c1`). 3 RFC 7807 problem details handlers.
- `app/security/jwt.py`: Verified 343 lines (SHA-256: `45c31369e709698bdf3486b4fd76dcdef05fecba63eb54a63179fb6ab09fae5f`). Cryptographic JWT validation.
- `tests/run_test_harness.py`: Verified 2,917 lines (SHA-256: `05597103dcafdd370d0be06bc1fb7d4468c81f23b945670465cc9daf2859f404`). Proves SQL Revision 1.10 is an approval-dispatch ledger enforcing a 1:1:1 invariant (`uq_approval_execution`, `uq_outbox_execution`, `uq_results_execution`), where `claim_approval_for_dispatch()` line 1978 requires `approvals.status = 'approved'`.

### 3.2 Explicit Engineering Assumptions
1. **Transport vs. Runtime Boundary:** The transport schemas in `app/tools/schemas.py` are transport-only. Deep immutability must be enforced in the runtime engine via defensive copying (`copy.deepcopy()`).
2. **Offline Testing Sandbox:** Offline testing in Phase 3 operates strictly with synthetic mock LLM providers and local ephemeral state, requiring zero live network calls and zero database connectivity.
3. **Immutability of Frozen Contracts:** No tables, columns, indexes, or procedures may be added to PostgreSQL during Phase 3.

---

## 4. Corrected Execution State Machines

### 4.1 Execution Lifecycle State Machine
The execution lifecycle tracks the high-level orchestration of the agent turn loop:

| State | Description | Category | Legal Transitions From |
| :--- | :--- | :--- | :--- |
| `SUBMITTED` | Task received by Gateway; initial authentication passed. | Initial | `None` |
| `QUEUED` | Task admitted; awaiting worker thread acquisition. | Active | `SUBMITTED` |
| `VALIDATING` | Worker claimed task; verifying agent policy and budget. | Active | `QUEUED` |
| `PLANNING` | Calling LLM via MultiModelRouter; evaluating ReAct prompt. | Active | `VALIDATING`, `EXECUTING` |
| `EXECUTING` | Tool invocation dispatched to runner process. | Active | `PLANNING`, `RESUMING` |
| `AWAITING_APPROVAL` | Sensitive/critical tool intercepted; execution suspended. | Suspended | `PLANNING` |
| `RESUMING` | Signed approval token verified; rehydrating context. | Active | `AWAITING_APPROVAL` |
| `CANCELLING` | Abort requested; actively terminating runner process. | Transitional | `VALIDATING`, `PLANNING`, `EXECUTING`, `AWAITING_APPROVAL` |
| `COMPLETED` | Final answer produced by LLM; all side effects clean. | Terminal | `PLANNING` |
| `FAILED` | Unrecoverable error; terminal error details logged. | Terminal | `SUBMITTED`, `VALIDATING`, `PLANNING`, `EXECUTING`, `AWAITING_APPROVAL`, `RESUMING`, `CANCELLING` |
| `CANCELLED` | Execution confirmed aborted; runner process dead. | Terminal | `CANCELLING` |

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED : Gateway Ingest
    SUBMITTED --> QUEUED : Admitted to Queue
    SUBMITTED --> FAILED : Auth / Schema Error
    
    QUEUED --> VALIDATING : Worker Claim
    QUEUED --> CANCELLING : Cancel Request
    
    VALIDATING --> PLANNING : Checks Pass
    VALIDATING --> FAILED : Policy Violation
    VALIDATING --> CANCELLING : Cancel Request
    
    PLANNING --> EXECUTING : Low-Risk Tool Call
    PLANNING --> AWAITING_APPROVAL : High-Risk Tool Call
    PLANNING --> COMPLETED : Final Answer Produced
    PLANNING --> FAILED : Budget / Model Error
    PLANNING --> CANCELLING : Cancel Request
    
    EXECUTING --> PLANNING : Tool Output Received
    EXECUTING --> FAILED : Crash / Unrecoverable Error
    EXECUTING --> CANCELLING : Cancel Request
    
    AWAITING_APPROVAL --> RESUMING : Valid Approval Token
    AWAITING_APPROVAL --> FAILED : Rejection / Expiration
    AWAITING_APPROVAL --> CANCELLING : Cancel Request
    
    RESUMING --> EXECUTING : Digest Verified
    RESUMING --> FAILED : Digest Mismatch / Tampering
    
    CANCELLING --> CANCELLED : Process Group Dead
    CANCELLING --> FAILED : Termination Timeout
    
    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
```

### 4.2 Strict Transition Invariants and Illegal Transitions
- **Terminal Immutability:** Once an execution reaches `COMPLETED`, `FAILED`, or `CANCELLED`, all further transition attempts raise `StateTransitionError(409 Conflict)`.
- **Approval Bypass Prohibited:** Direct transition from `AWAITING_APPROVAL` $\to$ `EXECUTING` is physically blocked. Every resumption must transition through `RESUMING` to execute cryptographic digest verification.
- **Immediate Cancellation Prohibited:** Direct transition from `EXECUTING` $\to$ `CANCELLED` is strictly forbidden. The system must transition to `CANCELLING` and remain there until the OS runner process confirmation is received.

---

## 5. Tool Invocation and External Side-Effect Lifecycle

To resolve **FINDING-ADV-31-01**, tool execution and real-world side effects are decoupled into two distinct operational dimensions:

### 5.1 Tool Invocation Lifecycle
Governs the operational status of the tool runner process:
- `NOT_INVOKED`: Initial state for the turn.
- `PREPARING`: Arguments validated against JSON schema; environment variables sanitized.
- `DISPATCHED_TO_RUNNER`: Spawned via process runner; watchdog timer armed.
- `RUNNING`: Process actively executing inside host boundary.
- `TIMED_OUT`: Wall-clock watchdog expired (SIGTERM sent).
- `CRASHED`: Process terminated with non-zero exit code or OS signal (OOM, segfault).
- `SUCCEEDED`: Process exited 0; stdout captured and validated.

### 5.2 External Side-Effect Lifecycle
Governs the state of the target external resource (database, payment gateway, cloud API):
- `NOT_STARTED`: The action is read-only or has not yet reached network egress.
- `IN_PROGRESS`: The request has been transmitted over network egress.
- `CONFIRMED_SUCCESS`: The external provider returned an unambiguous 2xx / success acknowledgment.
- `CONFIRMED_FAILED`: The external provider returned an unambiguous rejection (e.g., 400 Bad Request, Insufficient Funds) confirming no mutation occurred.
- `UNKNOWN`: The connection dropped, timed out, or crashed after network egress began. **The real-world outcome is uncertain.**

```mermaid
flowchart TD
    subgraph ToolRunner["Tool Invocation Lifecycle"]
        TR1[DISPATCHED_TO_RUNNER] --> TR2[RUNNING]
        TR2 -->|Watchdog Timer Expired| TR3[TIMED_OUT]
        TR2 -->|Exit Code 0| TR4[SUCCEEDED]
        TR2 -->|Exit Code != 0| TR5[CRASHED]
    end

    subgraph SideEffect["External Side-Effect Lifecycle"]
        SE1[NOT_STARTED] -->|Network Egress Transmitted| SE2[IN_PROGRESS]
        SE2 -->|2xx Success Acknowledged| SE3[CONFIRMED_SUCCESS]
        SE2 -->|4xx Failure Acknowledged| SE4[CONFIRMED_FAILED]
        SE2 -->|Timeout / Socket Drop| SE5[UNKNOWN]
    end

    TR2 -.-> SE2
    TR4 -.-> SE3
    TR3 -.-> SE5
    TR5 -.-> SE5
```

### 5.3 Deterministic Handling of `SideEffectState.UNKNOWN`
- **Strict Anti-Retry Invariant:** If `external_side_effect == UNKNOWN`, the runtime engine is **strictly prohibited from automatically retrying the action**, regardless of tool idempotency annotations.
- **Execution Disposition:** The task transitions to `ExecutionState.FAILED` with RFC 7807 error code `UNCERTAIN_EXTERNAL_SIDE_EFFECT`.
- **Reconciliation Requirement:** The task status response exposes a structured `reconciliation_required` payload containing the execution ID, tool name, action arguments, and timestamp, directing the client to manual or administrative reconciliation APIs.

---

## 6. Cancellation and Recovery Protocols

### 6.1 Formal Cancellation Protocol
To resolve **FINDING-ADV-31-09**, cancellation is modeled as a phased protocol rather than an instantaneous state switch:

```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant GW as Gateway
    participant Engine as AgentRuntimeEngine
    participant Watchdog as Process Watchdog
    participant Runner as Tool Runner Subprocess

    Client->>GW: POST /api/v1/tasks/{id}/cancel
    GW->>Engine: cancel_task(execution_id, principal_id)
    Note over Engine: Verify ownership; check not in terminal state
    Note over Engine: ExecutionState: -> CANCELLING
    Engine->>Watchdog: signal_cancellation(execution_id)

    alt Tool State is RUNNING
        Watchdog->>Runner: Send SIGTERM to process group
        Note over Watchdog: Start 5-second Grace Period
        alt Runner exits cleanly within 5s
            Runner-->>Watchdog: Process Exited
        else Runner still active after 5s
            Watchdog->>Runner: Send SIGKILL to process group
            Runner-->>Watchdog: Process Terminated Forcefully
        end
        Note over Watchdog: ToolInvocationState: -> TERMINATED
        Note over Engine: Evaluate SideEffectState
        alt Egress had started
            Note over Engine: SideEffectState: UNKNOWN -> RECONCILIATION_REQUIRED
        else Egress had not started
            Note over Engine: SideEffectState: NOT_STARTED
        end
    end

    Note over Engine: ExecutionState: CANCELLING -> CANCELLED
    Engine-->>GW: Cancellation Confirmed
    GW-->>Client: 200 OK (TaskStatusResponse: CANCELLED)
```

1. **Cancellation Requested:** Client issues cancel request. Gateway verifies authorization.
2. **Transition to `CANCELLING`:** State changes to `CANCELLING`. New tool dispatches and LLM inferences are immediately blocked.
3. **Process Termination:**
   - Watchdog sends `SIGTERM` (or Windows `CTRL_BREAK_EVENT`) to the tool process group.
   - Watchdog starts a strict 5.0-second grace timer.
   - If the process group does not terminate within 5.0 seconds, the watchdog issues a forceful `SIGKILL` (or Windows `TerminateProcess`).
4. **Side-Effect Evaluation:** If the tool was killed mid-flight, `external_side_effect` is set to `UNKNOWN`, flag `reconciliation_required = True` is stamped on the context, and audit logs are recorded.
5. **Transition to `CANCELLED`:** Only after OS confirmation that the process group is dead does the execution transition to terminal `CANCELLED`.

---

## 7. Concurrency Capability Matrix

To resolve **FINDING-ADV-31-03**, the platform explicitly bounds its concurrency capabilities based on existing SQL Revision 1.10 contracts versus future requirements:

| Execution Concurrency Scope | Supported Under SQL Rev 1.10? | Concurrency Mechanism | Failure Mode If Violated | Operational Boundary |
| :--- | :---: | :--- | :--- | :--- |
| **In-Process Task Co-op** | **YES** | `asyncio.Lock` per `execution_id` | Stalled event loop if coroutine blocks. | Single Python process; offline unit tests. |
| **Multi-Thread (Same Process)** | **YES** | `threading.Lock` / `asyncio` loop threadsafe calls | Race conditions on mutable context. | Single process with worker threads. |
| **Multi-Worker (Same Machine)** | **NO** | Requires Shared POSIX Semaphore / Local Redis | Duplicate execution; lost updates; race conditions. | **UNSUPPORTED in Phase 3.** Requires Phase 4 lock provider. |
| **Multi-Container / Distributed**| **NO** | Requires PostgreSQL row lock (`SELECT FOR UPDATE`) or Redis Redlock | Concurrent tool execution; duplicate billing; split-brain state. | **UNSUPPORTED in Phase 3.** Explicitly deferred to Phase 4. |
| **Durable Task Claiming** | **NO** | Requires `public.tasks` table with atomic claiming | Multiple workers claim the same task simultaneously. | **UNSUPPORTED in Phase 3.** Deferred to Phase 4 (`claim_task()`). |

### 7.1 Authoritative Concurrency Statement for Phase 3
- Under SQL Contract Revision 1.10, **there is no database table for tasks**.
- Therefore, Phase 3 application testing is **strictly bounded to Single-Process Execution**.
- The platform makes **no claim** of distributed task coordination or multi-worker safety until Phase 4 introduces the `public.tasks` schema and atomic database-level locking procedures.

---

## 8. Platform-Aware Tool Isolation Architecture

To resolve **FINDING-ADV-31-02**, the concept of tool isolation is formally refactored into a platform-aware architecture that distinguishes an **Execution Process Boundary** from a true **Security Sandbox**:

```mermaid
flowchart TD
    ToolCall["Tool Execution Request"] --> RiskEval{"Evaluate Tool Risk Tier"}

    RiskEval -->|Tier 1: Read-Only| RunnerProcess["Process Boundary Runner<br/>(asyncio.create_subprocess_exec)"]
    RiskEval -->|Tier 2: Safe Write| RunnerProcess
    RiskEval -->|Tier 3: Sensitive| ApprovalHold["Suspend for Human Approval"]
    RiskEval -->|Tier 4: Critical / Untrusted| ContainerRunner["Containerized Security Sandbox<br/>(gVisor / Docker / Bubblewrap)"]

    subgraph OSProcessBoundary["Host OS Process Boundary (Dev / Test Profile)"]
        RunnerProcess --> EnvFilter["Strip SECRETS, .env, DB_PASS"]
        RunnerProcess --> WatchdogTimer["Wall-Clock Timeout (30s)"]
        RunnerProcess --> PipeCapping["Stdout / Stderr Capping (1MB)"]
    end

    subgraph TrueSecuritySandbox["True Security Sandbox (Enterprise Prod Profile)"]
        ContainerRunner --> NetIsolation["Network Namespace (Egress Filtered)"]
        ContainerRunner --> MountIsolation["Read-Only Root Filesystem"]
        ContainerRunner --> SeccompFilter["Seccomp System Call Whitelist"]
        ContainerRunner --> CgroupLimits["Cgroups v2 (CPU, RAM, PID limits)"]
    end
```

### 8.1 Four Discrete Tool Execution Profiles
1. **Profile 1: Internal Trusted Tools (Read-Only / Local Math):**
   - Executed via standard OS process runner (`asyncio.create_subprocess_exec`).
   - Clean environment (zero secrets, zero API keys, clean `PATH`).
   - Wall-clock timeout (max 30s) and stdout capping (max 1 MB).
   - *Platform Boundary:* Provides process isolation, preventing Python memory corruption.
2. **Profile 2: Restricted Tools (Local Workspace Operations):**
   - Executed in dedicated scratch directories (`agentops-platform/scratch/`).
   - Filesystem access constrained to assigned working directory.
   - Network egress permitted only to explicitly allowlisted endpoints.
3. **Profile 3: Untrusted / Third-Party Tools:**
   - **Strict Requirement:** Must NOT run directly on host OS.
   - Requires Linux containers (Docker / Bubblewrap) with read-only root filesystems, dropped capabilities (`CAP_DROP_ALL`), and seccomp system call filtering.
   - *Windows Compatibility:* On Windows hosts, untrusted tools must run inside WSL2 or Hyper-V isolated micro-VMs. If container isolation is unavailable, execution is **strictly rejected**.
4. **Profile 4: Critical / Enterprise Admin Tools:**
   - Mandatory human approval suspension prior to execution.
   - Requires cryptographic dual-operator signature or enterprise token verification.

### 8.2 Strict Separation of Claims
- The platform **shall not claim** that bare Python subprocesses provide security sandboxing.
- Subprocess runners provide **Execution Isolation** (crash containment and resource bounds), while containerized runners provide **Security Isolation** (containment of malicious code, filesystem shielding, and network egress blocks).

---

## 9. Tenant Security, Context Propagation, and Authorization

To resolve **FINDING-ADV-31-07**, tenant context injection and database session management are formalized with strict transaction boundary guarantees:

```mermaid
sequenceDiagram
    autonumber
    participant GW as FastAPI Gateway
    participant Pool as Async Connection Pool
    participant DB as PostgreSQL 16
    
    GW->>GW: Extract tenant_id from cryptographically verified JWT
    GW->>Pool: Acquire connection from pool
    Pool-->>GW: Connection instance
    
    rect rgb(240, 255, 240)
        Note over GW,DB: Explicit Transaction Boundary
        GW->>DB: BEGIN TRANSACTION
        GW->>DB: SELECT set_config('app.current_tenant_id', :tenant_id, true)
        Note over DB: 'true' scopes GUC strictly to local transaction
        GW->>DB: Execute tenant-isolated SQL query
        DB-->>GW: Return query results
        GW->>DB: COMMIT TRANSACTION
    end

    rect rgb(255, 240, 240)
        Note over GW,Pool: Pool Return and Sanitization Hook
        GW->>DB: DISCARD ALL (or RESET ALL)
        GW->>Pool: Return sanitized connection to pool
    end
```

### 9.1 Connection-Pool Context Contamination Prevention
1. **Transaction-Local Scoping:** All session-level GUC configuration calls must explicitly pass `is_local = true`:
   ```sql
   SELECT set_config('app.current_tenant_id', :tenant_id, true);
   ```
   This guarantees PostgreSQL will automatically discard the setting upon `COMMIT` or `ROLLBACK`.
2. **Connection Check-in Reset Hook:** Async connection pool checkout/check-in listeners must execute `RESET ALL` or `DISCARD ALL` whenever a connection is released back to the pool, preventing tenant ID leakage to subsequent requests.
3. **Defense in Depth:** Application-layer queries must continue to include explicit `WHERE tenant_id = :tenant_id` clauses in addition to database RLS policies. RLS serves as a backstop, not a primary authorization mechanism.

---

## 10. Approval Integrity, Cryptographic Binding, and Replay Protection

To resolve **FINDING-ADV-31-05**, the approval security protocol is upgraded to mandate **RFC 8785 JSON Canonicalization Scheme (JCS)** and complete multi-coordinate tuple binding:

### 10.1 Multi-Coordinate Approval Tuple
An approval request is cryptographically bound to seven immutable coordinates:
$$\text{ApprovalTuple} = \Big(\text{tenant\_id}, \text{principal\_id}, \text{agent\_id}, \text{execution\_id}, \text{tool\_name}, \text{tool\_version}, \text{rfc8785}(\text{arguments}), \text{nonce}, \text{expires\_at}\Big)$$

$$\text{PayloadDigest} = \text{SHA-256}\Big(\text{canonical\_utf8\_bytes}(\text{ApprovalTuple})\Big)$$

### 10.2 RFC 8785 (JCS) Canonicalization Standard
- **Deterministic Key Sorting:** Object keys are sorted strictly by Unicode code point values.
- **Whitespace Elimination:** Zero insignificant whitespace is permitted (no spaces after colons or commas).
- **Number Representation:** Numbers must strictly follow ECMAScript / RFC 8785 formatting (no trailing fractional zeros, deterministic IEEE 754 float rendering).
- **Unicode Normalization:** Strings must be normalized to Unicode Normalization Form C (NFC) prior to hashing.

### 10.3 Nonce Lifecycle and Single-Use Consumption
```mermaid
stateDiagram-v2
    [*] --> ISSUED : Approval Suspension Triggered
    ISSUED --> CONSUMED : Valid Resumption Submitted
    ISSUED --> EXPIRED : now() > expires_at
    ISSUED --> REVOKED : Administrator Revocation
    
    CONSUMED --> [*] : Action Executed Once
    EXPIRED --> [*] : Unusable
    REVOKED --> [*] : Unusable
```

- **Unpredictable Nonces:** Generated using a cryptographically secure pseudorandom number generator (CSPRNG, `secrets.token_bytes(32)`), producing a 256-bit hexadecimal nonce.
- **Atomic Consumption:** When an approval token is submitted, the nonce is evaluated in an atomic compare-and-set operation:
  $$\text{if } \text{status}(\text{nonce}) == \text{ISSUED} \land \text{now}() < \text{expires\_at} \implies \text{status} \leftarrow \text{CONSUMED}$$
- **Replay Protection:** Any subsequent submission with a `CONSUMED`, `EXPIRED`, or `REVOKED` nonce is rejected immediately with an RFC 7807 `409 Conflict` (`APPROVAL_NONCE_ALREADY_USED`).
- **Durable Persistence Disclaimer:** Under SQL Revision 1.10, nonce storage is maintained in application memory (`IdempotencyLedger`). Surviving worker crashes requires Phase 4 database persistence.

---

## 11. Idempotency and Delivery Semantics

To resolve **FINDING-ADV-31-08**, the platform's idempotency boundaries are formally categorized into application-level ephemeral vs. database-level durable semantics:

### 11.1 Concurrency and Partition Limits
| Scenario | Ephemeral (Phase 3 App Level) | Durable (Phase 4 Relational Level) |
| :--- | :--- | :--- |
| **Duplicate Request (Same Process)** | **Deduplicated.** Cached execution returned. | **Deduplicated.** Cached execution returned. |
| **Concurrent Request (Same Process)** | **Locked.** First acquires mutex; second waits. | **Locked.** Row-level lock; second waits. |
| **Worker Process Restart** | **Lost.** Memory wiped; retry treated as new task. | **Preserved.** Database record survives restart. |
| **Multi-Worker Replicas** | **Lost.** Worker B cannot see Worker A's cache. | **Preserved.** Shared database table ensures deduplication. |
| **Cache Eviction / TTL Expiry** | **Lost.** Key expires; subsequent retry re-executes. | **Controlled.** Soft-delete / audit trail preserved. |

### 11.2 Delivery Contract
- **Internal Message Bus:** **At-least-once delivery**. Message re-delivery is anticipated and must be guarded by deduplication.
- **External Side Effects:** The platform makes **no claim of exactly-once external delivery**. External tool executions are strictly at-most-once for non-idempotent operations, and at-least-once with deterministic retry for declared idempotent tools.

---

## 12. Provider Routing and Data Residency Policy

To resolve **FINDING-ADV-31-04**, the `MultiModelRouter` incorporates strict, tenant-configurable **Data Residency and Governance Policies**:

```mermaid
flowchart TD
    Prompt["Incoming Turn Prompt"] --> PolicyCheck{"Evaluate Tenant Residency Policy"}
    
    PolicyCheck -->|Data Classification: RESTRICTED| RegionCheck{"Permitted Regions"}
    RegionCheck -->|India Only| IndiaOnlyChain["Allowed: [Sarvam Chat, Local Mock]<br/>Forbidden: [OpenAI, Anthropic (US)]"]
    RegionCheck -->|Global / US Permitted| GlobalChain["Allowed: [Claude 3.5 Sonnet, GPT-4o, Sarvam]"]
    
    IndiaOnlyChain --> PrimaryModel["Dispatch to Primary Model (Sarvam)"]
    PrimaryModel -->|503 / 429 Outage| FallbackEval{"Is Secondary Fallback Compliant?"}
    
    FallbackEval -->|No Compliant Indian Model Available| RejectTurn["REJECT TURN (503 Service Unavailable)<br/>Do NOT route to US models!"]
    FallbackEval -->|Compliant Alternative Exists| FallbackModel["Dispatch to Secondary Model"]
```

### 12.1 Data Classification and Residency Schema
```python
from enum import Enum
from typing import List, Set
from pydantic import BaseModel, Field

class DataSensitivity(str, Enum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED_SOVEREIGN = "RESTRICTED_SOVEREIGN"

class DataResidencyPolicy(BaseModel):
    """Tenant-specific data sovereignty and routing constraints."""
    allowed_processing_regions: Set[str] = Field(default_factory=lambda: {"IN", "US", "EU"})
    allowed_storage_regions: Set[str] = Field(default_factory=lambda: {"IN", "US", "EU"})
    prohibited_providers: Set[str] = Field(default_factory=set)
    allow_cross_border_transfer: bool = False
    enforce_zero_retention: bool = True
```

### 12.2 Strict Fallback Invariants
1. **No Silent Governance Downgrade:** If an outage occurs on a primary sovereign provider (e.g., Sarvam in region `IN`), the router must **never** fall back to an out-of-region provider (e.g., OpenAI/Anthropic in region `US`) if `allow_cross_border_transfer == False`.
2. **Explicit Rejection:** If all policy-compliant models in the permitted region are unavailable, the router must immediately return an RFC 7807 `503 Service Unavailable` with error code `NO_COMPLIANT_MODEL_AVAILABLE`, rather than violating data residency constraints.

---

## 13. Logging, Observability, and Sensitive Data Protection

To resolve **FINDING-ADV-31-06**, sensitive data protection transitions from fragile regex-only filtering to a **Multi-Layered Structured Ingestion Architecture**:

```mermaid
flowchart LR
    Telemetry["Application Telemetry / Events"] --> Filter1["Layer 1: Strict Schema Allowlisting<br/>(Exclude raw prompts, tokens, headers)"]
    Filter1 --> Filter2["Layer 2: Semantic Redaction<br/>(Mask known fields: password, account_id)"]
    Filter2 --> Filter3["Layer 3: Defense-in-Depth Regex Filter<br/>(Catch accidental bearer tokens, PEM keys)"]
    Filter3 --> LogSink["Secure Log Sink / Audit Ledger"]
```

### 13.1 Layer 1: Strict Schema Allowlisting
Raw HTTP request bodies, authorization headers, database passwords, and conversational prompt text are **prohibited from entering log formatters by default**. Telemetry events must map to explicit, strongly-typed Pydantic schemas where only non-sensitive metadata is declared:
- `execution_id`, `tenant_id`, `agent_id`, `turn_count`
- `model_name`, `prompt_tokens`, `completion_tokens`
- `tool_name`, `tool_execution_duration_ms`, `tool_status`

### 13.2 Layer 2: Semantic Redaction at Serialization
Arguments passed to tools undergo semantic redaction during JSON serialization:
- Any field named `password`, `secret`, `api_key`, `token`, `ssn`, `credit_card`, or `authorization` is automatically masked to `[REDACTED_SECRET]`.
- Account numbers and identifiers are partially masked (`acc_***REDACTED***`).

### 13.3 Layer 3: Defense-in-Depth Regex Scrubbing
As a secondary backstop, all rendered diagnostic strings pass through a compiled regex scrubber targeting residual JWT patterns (`Bearer eyJ...`), private key blocks (`-----BEGIN ... PRIVATE KEY-----`), and high-entropy API key signatures.

---

## 14. SQL Revision 1.10 Forensic Compatibility Matrix

Every runtime capability is mapped against direct source evidence from SQL Contract Revision 1.10:

| Proposed Capability | SQL Revision 1.10 Status | Classification | Direct Contract Evidence / Limitation |
| :--- | :--- | :---: | :--- |
| **Pre-Authorized Tool Dispatch** | Supported by Contract | **SUPPORTED** | `public.claim_approval_for_dispatch()` line 1978 enforces `approvals.status = 'approved'`. |
| **Single-Action Result Ingestion** | Supported by Contract | **SUPPORTED** | `public.ingest_approval_result()` stores execution result for single approval. |
| **Digest Verification on Dispatch** | Supported by Contract | **SUPPORTED** | `TEST-CLM-11` in `tests/run_test_harness.py` validates `payload_snapshot` digest match. |
| **Worker Lease Tracking** | Supported by Contract | **SUPPORTED** | `public.approval_worker_assignments` tracks worker IDs and lease heartbeats. |
| **Multi-Turn ReAct Loop** | Tables enforce 1:1:1 invariant | **APPLICATION-LEVEL ONLY** | Constraints `uq_approval_execution` and `uq_outbox_execution` strictly forbid multiple turns. |
| **Subprocess Execution Runner** | No DB dependencies | **APPLICATION-LEVEL ONLY** | Executed purely via OS process management. |
| **Data-Residency Model Routing** | No DB dependencies | **APPLICATION-LEVEL ONLY** | Evaluated in application memory via `MultiModelRouter`. |
| **Ephemeral Request Idempotency** | No DB dependencies | **APPLICATION-LEVEL ONLY** | Maintained in memory; lossy across worker restarts. |
| **Durable Task Entity** | No `public.tasks` table | **UNSUPPORTED / PHASE 4** | Revision 1.10 has no general task table. Formally deferred to Phase 4. |
| **Durable Task Checkpoints** | `outbox` is single-action | **UNSUPPORTED / PHASE 4** | Revision 1.10 cannot store iterative conversation turns. Deferred to Phase 4. |
| **Durable Task Idempotency Store** | No task idempotency table | **UNSUPPORTED / PHASE 4** | General-purpose deduplication ledger deferred to Phase 4. |
| **Interactive Approval Suspension**| Contract requires pre-approval| **UNSUPPORTED / PHASE 4** | Unapproved tasks cannot be claimed; interactive approval schema deferred to Phase 4. |
| **Distributed Multi-Worker CAS** | No task row-level locking | **UNSUPPORTED / PHASE 4** | Safe cross-worker claiming requires `public.tasks` with `FOR UPDATE SKIP LOCKED`. |

---

## 15. Threat Model (STRIDE)

| Threat | Category | Vector | Layered Defense |
| :--- | :--- | :--- | :--- |
| **Spoofing** | Identity | Client spoofs `tenant_id` via HTTP header. | Identity extracted strictly from cryptographically verified JWT payload (`app/security/jwt.py`). Headers ignored. |
| **Tampering** | Integrity | Arguments modified between approval and execution. | SHA-256 digest of RFC 8785 canonical JSON verified at resumption. Any bit change causes immediate abort. |
| **Repudiation**| Audit | Approver denies authorizing a wire transfer. | Cryptographically signed approval token containing approver principal ID, timestamp, and payload digest stored in append-only audit trail. |
| **Information Disclosure** | Privacy | Prompt with customer data sent to out-of-region LLM. | `DataResidencyPolicy` strictly blocks cross-border model fallback. |
| **Denial of Service** | Resource | Agent runs infinite tool loops or allocates all RAM. | Hard limits: max turns $\le 25$; process timeouts $\le 30$s; pipe capping $\le 1$MB; max prompt tokens $\le 32$k. |
| **Elevation of Privilege**| AuthZ | Unprivileged user triggers agent with admin tools. | Dual-authorization invariant: $T \in \text{Permitted}_{\text{agent}} \land T \in \text{Permitted}_{\text{principal}}$. |

---

## 16. Failure-Mode and Effects Analysis (FMEA)

| Failure Scenario | Root Cause | Severity | Detection | Automated System Mitigation |
| :--- | :--- | :---: | :--- | :--- |
| **Tool Socket Timeout** | Remote server drops socket mid-wire | High | Watchdog wall-clock alarm | Mark tool `TIMED_OUT`, side effect `UNKNOWN`. Forbid retries. Require manual reconciliation. |
| **Primary Model 503** | Sarvam API transient outage | Medium | Router HTTP status monitor | Evaluate `DataResidencyPolicy`. Fallback to secondary compliant provider or cleanly abort turn. |
| **Worker Process Crash**| Host OOM killer terminates worker | High | Process exit code monitor | Orphaned execution detected by health probe. Mark `FAILED (NON_RECOVERABLE_CRASH)`. |
| **Approval Replay Attempt**| Attacker resubmits intercepted token | High | Nonce lookup in memory ledger | Nonce already marked `CONSUMED`. Reject with RFC 7807 `409 Conflict`. |
| **Process Cancellation Race**| Cancel issued while tool is running | Medium | Watchdog cancellation token | Enter `CANCELLING`. Send SIGTERM $\to$ 5s $\to$ SIGKILL. Hold terminal `CANCELLED` until process confirmed dead. |

---

## 17. Corrected Sequence Diagrams

### 17.1 End-to-End Bounded Execution with Approval and Tool Runner
```mermaid
sequenceDiagram
    autonumber
    actor Client
    actor Operator as Human Approver
    participant GW as Gateway (app/main.py)
    participant Engine as AgentRuntimeEngine
    participant Router as MultiModelRouter
    participant LLM as Model Provider
    participant Runner as Tool Runner Process

    Client->>GW: POST /api/v1/tasks (TaskSubmissionRequest)
    GW->>Engine: submit_task()
    Note over Engine: ExecutionState: SUBMITTED -> QUEUED -> VALIDATING -> PLANNING

    loop ReAct Turns (1 to N <= 25)
        Engine->>Router: generate_turn(prompt, tools)
        Router->>LLM: Ingest prompt & tools
        LLM-->>Router: ToolCall(name="transfer_funds", args={...})
        Router-->>Engine: Parsed ToolCall (Risk=SENSITIVE)

        rect rgb(255, 250, 240)
            Note over Engine: ExecutionState: PLANNING -> AWAITING_APPROVAL
            Engine->>Engine: Compute RFC 8785 Canonical Digest + Nonce
            Engine-->>Operator: Emit ApprovalRequest Event (Digest, Nonce)
            Operator->>Engine: POST /api/v1/tasks/{id}/resume (ApprovalToken)
            Note over Engine: ExecutionState: AWAITING_APPROVAL -> RESUMING
            Engine->>Engine: Verify Signature, Nonce != CONSUMED, Digest Match
            Note over Engine: Consume Nonce -> ExecutionState: RESUMING -> EXECUTING
        end

        Engine->>Runner: dispatch_tool("transfer_funds", args, timeout=30s)
        Note over Runner: ToolInvocation: RUNNING | SideEffect: IN_PROGRESS
        Runner-->>Engine: Exit Code 0, Output JSON
        Note over Runner: ToolInvocation: SUCCEEDED | SideEffect: CONFIRMED_SUCCESS
        Note over Engine: Append result to history; ExecutionState: EXECUTING -> PLANNING
    end

    Engine->>Router: generate_turn(prompt_with_history)
    Router->>LLM: Final prompt
    LLM-->>Router: Final text answer
    Note over Engine: ExecutionState: PLANNING -> COMPLETED
    GW-->>Client: 200 OK (TaskStatusResponse: COMPLETED)
```

---

## 18. Runtime Interface Proposals (Python Protocols)

```python
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Protocol, Set, runtime_checkable
from uuid import UUID

class ExecutionState(str, Enum):
    SUBMITTED = "SUBMITTED"
    QUEUED = "QUEUED"
    VALIDATING = "VALIDATING"
    PLANNING = "PLANNING"
    EXECUTING = "EXECUTING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    RESUMING = "RESUMING"
    CANCELLING = "CANCELLING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"

class ToolInvocationState(str, Enum):
    NOT_INVOKED = "NOT_INVOKED"
    PREPARING = "PREPARING"
    DISPATCHED_TO_RUNNER = "DISPATCHED_TO_RUNNER"
    RUNNING = "RUNNING"
    TIMED_OUT = "TIMED_OUT"
    CRASHED = "CRASHED"
    SUCCEEDED = "SUCCEEDED"

class SideEffectState(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    IN_PROGRESS = "IN_PROGRESS"
    CONFIRMED_SUCCESS = "CONFIRMED_SUCCESS"
    CONFIRMED_FAILED = "CONFIRMED_FAILED"
    UNKNOWN = "UNKNOWN"

@dataclass(frozen=True)
class SecurityContext:
    principal_id: str
    tenant_id: str
    roles: Set[str] = field(default_factory=set)
    permissions: Set[str] = field(default_factory=set)
    correlation_id: str = ""

@dataclass
class ExecutionContext:
    execution_id: UUID
    security_context: SecurityContext
    agent_id: str
    execution_state: ExecutionState = ExecutionState.SUBMITTED
    tool_state: ToolInvocationState = ToolInvocationState.NOT_INVOKED
    side_effect_state: SideEffectState = SideEffectState.NOT_STARTED
    reconciliation_required: bool = False
    turn_count: int = 0
    max_turns: int = 25
    created_at: datetime = field(default_factory=datetime.utcnow)
    deadline_at: datetime = field(default_factory=datetime.utcnow)
    conversation_history: List[Dict[str, Any]] = field(default_factory=list)
    pending_tool_call: Optional[Dict[str, Any]] = None
    approval_digest: Optional[str] = None
    approval_nonce: Optional[str] = None
    final_output: Optional[str] = None
    error_detail: Optional[Dict[str, Any]] = None

    def deep_copy_args(self, raw_args: Dict[str, Any]) -> Dict[str, Any]:
        """Enforces deep immutability boundary."""
        import copy
        return copy.deepcopy(raw_args)

@runtime_checkable
class IAgentRuntimeEngine(Protocol):
    async def submit_task(self, sec_ctx: SecurityContext, agent_id: str, params: Dict[str, Any]) -> ExecutionContext: ...
    async def step_turn(self, execution_id: UUID) -> ExecutionContext: ...
    async def suspend_approval(self, execution_id: UUID, tool: str, args: Dict[str, Any]) -> ExecutionContext: ...
    async def resume_approval(self, execution_id: UUID, token: str, digest: str) -> ExecutionContext: ...
    async def cancel_execution(self, execution_id: UUID, sec_ctx: SecurityContext) -> ExecutionContext: ...
```

---

## 19. Future Phase 3.x Implementation Decomposition

1. **Phase 3.2 — Agent Execution Engine & Multi-Model Router:**
   - Implement `AgentRuntimeEngine` and multi-lifecycle state machine in `app/agents/runtime.py`.
   - Implement `MultiModelRouter` with lazy loading and `DataResidencyPolicy` in `app/llm/router.py`.
   - Verify 100% offline using synthetic mock providers.
2. **Phase 3.3 — Gateway Task Submission & SSE Streaming:**
   - Expose `POST /api/v1/tasks` and streaming turn observation in `app/main.py`.
3. **Phase 3.4 — Tool Runner & Subprocess Process Boundary:**
   - Implement tool process execution, wall-clock watchdog, and pipe cappers in `app/tools/executor.py`.
4. **Phase 3.5 — Client SDK & Master E2E Demonstration:**
   - Construct client SDK and complete offline end-to-end demonstration script.

---

## 20. Deferred Phase 4 Requirements (SQL Revision 2.0 Draft)

The following enterprise capabilities require database schema changes and are **formally deferred to Phase 4**:
1. `public.tasks`: Durable task entities, multi-worker claiming (`FOR UPDATE SKIP LOCKED`), and lease heartbeats.
2. `public.task_checkpoints`: Durable per-turn conversation history and token usage snapshots.
3. `public.idempotency_records`: Durable request hash deduplication surviving server restarts.
4. `public.interactive_approvals`: Durable approval nonces, approver signatures, and single-use consumption state.

---

## 21. Acceptance Criteria

Revision 1.1 satisfies all operational criteria if:
1. **Multi-Lifecycle Model:** Execution state is decoupled from external side effects; `SideEffectState.UNKNOWN` explicitly blocks automated retries.
2. **Tool Boundary Realism:** Bare subprocesses are classified as process isolation, not security sandboxes.
3. **Data Residency Invariant:** Router strictly forbids cross-border model fallback without tenant authorization.
4. **Canonical Hashing:** RFC 8785 JCS is mandated for approval digest generation.
5. **Baseline Immutability:** Codebase files, test harnesses, and SQL Contract Revision 1.10 remain untouched.

---

## 22. Unresolved Decisions and Architectural Trade-Offs

1. **In-Memory vs. Redis Idempotency in Phase 3.2:** *Resolution:* Use in-memory deduplication for Phase 3 offline testing with an explicit contract disclaimer that durability requires Phase 4.
2. **Subprocess vs. Container Runners in Development:** *Resolution:* Use the subprocess runner for local offline development; document containerized runners (gVisor/Bubblewrap) as mandatory for untrusted tools in production.

---

## 23. Implementation Authorization Gates

```
================================================================================
FINAL VERDICT: REVISION COMPLETE — READY FOR SECOND INDEPENDENT REVIEW
================================================================================
PHASE 3.2 RUNTIME IMPLEMENTATION IS STRICTLY UNAUTHORIZED / BLOCKED
================================================================================
```
This document completes the architectural revision. Under no circumstances shall application source files in `app/agents/runtime.py` be modified until second independent review sign-off is granted by the operator.

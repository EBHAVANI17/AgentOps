# AgentOps Phase 3.1 — Agent Execution Architecture and Runtime Design Specification (Revision 1.2)

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> - **Architecture Baseline:** `V3.4.10 — FROZEN`
> - **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`
> - **Alembic Head:** `881bcb83d7fa (4 migrations preserved, unexecuted)`
> - **Phase 3.0 Status:** Formally closed for administrative baseline purposes.
> - **Phase 3.1 Status:** Revision 1.2 — Targeted Adversarial Finding Remediation Baseline.
> - **Stage 5 Live PostgreSQL Test Harness:** `STRICTLY UNAUTHORIZED — STANDING HOLD`.
> - **Phase 4 Database Schema Evolution:** `STRICTLY UNAUTHORIZED / DEFERRED`.
> - **Phase 3.2 Runtime Implementation:** `STRICTLY UNAUTHORIZED / BLOCKED`.
> - **Governance Compliance:** Offline architecture specification and documentation only. Zero Docker operations, zero PostgreSQL connections, zero SQL executions, zero migrations, zero credentials accessed, zero source/test modifications, and **zero Git commands** executed.

---

## 1. Revision History and Document Metadata

| Version | Date | Author / Entity | Status | Core Changes / Remediation Trigger |
| :--- | :--- | :--- | :--- | :--- |
| **1.0** | 2026-11-24 | Platform Architect | Conditionally Accepted | Initial Phase 3.1 design specification (61,107 bytes, SHA-256: `32ac6a...`). |
| **1.1** | 2026-11-24 | Platform Architect | Conditionally Accepted | Addressed initial 10 findings from first adversarial review. Introduced 4-dimension lifecycle, JCS RFC 8785, and Concurrency Matrix (43,267 bytes, SHA-256: `05934d...`). |
| **1.2** | 2026-11-24 | Platform Architect | **Revision 1.2 Correction Candidate (Pending Independent Gate 3 Re-Review & Operator Sign-Off)** | **Targeted Adversarial Remediation & Gate 3 Corrections:** Documents author-proposed architectural remediations for `REV11-01`–`REV11-04` from [PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md) plus subsequent `G3-01`–`G3-10` and `G3R-01`–`G3R-09` specification corrections (zero runtime verification claimed; independent Gate 3 acceptance pending):<br/>1. **REV11-01:** Retracted claims of "permanent" replay prevention; bounded Phase 3 nonces to single-process ephemeral lifetimes; deferred durable replay protection to Phase 4.<br/>2. **REV11-02:** Introduced distinct terminal outcome `CANCELLED_WITH_UNCERTAIN_EFFECTS` to decouple process death from external action cancellation; established invariant that process termination != external action cancellation.<br/>3. **REV11-03:** Refactored sandbox models to eliminate interchangeable container claims; established Linux vs. Windows threat models and platform profiles; evaluated gVisor (`runsc`) as a hardened Linux profile rather than a silver bullet; enforced fail-closed execution.<br/>4. **REV11-04:** Established versioned Provider Registry with verified metadata provenance and `Ed25519` signatures; enforced fail-closed routing for unverified or missing residency metadata. |

---

## 2. Executive Architecture Decision

### 2.1 The Four Orthogonal Operational Dimensions
The AgentOps Runtime Engine decouples execution orchestration, process isolation, real-world mutations, and cancellation tracking into four strictly orthogonal, non-interchangeable dimensions:

```mermaid
flowchart TD
    subgraph Dim1["1. Execution Lifecycle"]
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
        E8 --> E12[CANCELLED_WITH_UNCERTAIN_EFFECTS]
    end

    subgraph Dim2["2. Tool Invocation Lifecycle"]
        T1[NOT_INVOKED] --> T2[PREPARING]
        T2 --> T3[DISPATCHED_TO_RUNNER]
        T3 --> T4[RUNNING]
        T4 --> T5[TIMED_OUT]
        T4 --> T6[CRASHED]
        T4 --> T7[SUCCEEDED]
        T4 --> T8[TERMINATED_BY_WATCHDOG]
    end

    subgraph Dim3["3. External Side-Effect Lifecycle"]
        S1[NOT_STARTED] --> S2[IN_PROGRESS]
        S2 --> S3[CONFIRMED_SUCCESS]
        S2 --> S4[CONFIRMED_FAILED]
        S2 --> S5[UNKNOWN]
    end

    subgraph Dim4["4. Cancellation Lifecycle"]
        C1[NONE] --> C2[REQUESTED]
        C2 --> C3[PROPAGATED]
        C3 --> C4[TERMINATING_PROCESS]
        C4 --> C5[PROCESS_TERMINATED]
        C5 --> C6[RECONCILIATION_REQUIRED]
        C5 --> C7[CLEANLY_ABORTED]
        C6 --> C8[RECONCILED]
    end

    Dim1 -.->|Drives| Dim2
    Dim2 -.->|Emits Network Egress| Dim3
    Dim4 -.->|Interrupts| Dim1
    Dim4 -.->|Kills Process Group| Dim2
```

### 2.2 Core Governance and Persistence Invariants
Under frozen SQL Contract Revision 1.10:
1. **No Durable Task Tables:** `public.tasks`, `public.task_checkpoints`, and `public.idempotency_records` do not exist.
2. **Ephemeral Single-Process Boundary:** All Phase 3.x runtime components operate strictly within a **Single-Process Ephemeral Execution Boundary**.
3. **No False Durability Claims:** Nonce replay protection, task claiming, and request deduplication are explicitly bounded to the lifetime of the running Python process. Durable cross-worker coordination is **formally deferred to Phase 4**.
4. **Side-Effect Ambiguity Invariant:** Process termination **must never be interpreted as proof that an external operation was cancelled, rolled back, or unsuccessful**. Any tool termination occurring after network egress has begun locks `SideEffectState` into `UNKNOWN` and transitions execution to `CANCELLED_WITH_UNCERTAIN_EFFECTS`, strictly blocking automated retries.

---

## 3. Evidence, Baseline Inventory, and Operational Assumptions

### 3.1 Verified 21-File Baseline Inventory (`ADV-31-10` Reconciliation)
Every architectural assertion in this specification builds upon the **21-file verified repository baseline** (reconciling the 5 frozen codebase artifacts, 5 Phase 3.0 artifacts, 6 historical Phase 3 readiness documents, 1 initial Phase 3.1 design, and 4 Phase 3.1 review/Revision 1.1/Second Review documents):

| # | Relative File Path | Baseline Class | Size (Bytes) | Lines | Verified SHA-256 Digest |
| :-: | :--- | :---: | :-: | :-: | :--- |
| 1 | `tests/run_test_harness.py` | **FROZEN CODE** | 143,280 | 2,917 | `05597103dcafdd370d0be06bc1fb7d4468c81f23b945670465cc9daf2859f404` |
| 2 | `tests/docker-compose.test.yml` | **FROZEN TEST** | 4,446 | 115 | `38b5095f34cf8ba7d782707b1856cf2e8ffff6d893b1527e35f5b3e11775db30` |
| 3 | `tests/db/bootstrap_test_db.py` | **FROZEN TEST** | 26,618 | 568 | `947351e7aabc1ebf001e1df660434ad8033ae3324aa99c50133e97832e29a7ad` |
| 4 | `app/agents/runtime.py` | **FROZEN (0B)** | 0 | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| 5 | `app/security/jwt.py` | **FROZEN CODE** | 12,482 | 343 | `45c31369e709698bdf3486b4fd76dcdef05fecba63eb54a63179fb6ab09fae5f` |
| 6 | `app/tools/schemas.py` | **PHASE 3.0** | 5,514 | 168 | `ef9e695592bfb905b781dcf07be2d8ecc433437322061ea1bbebb538d26cd8eb` |
| 7 | `app/main.py` | **PHASE 3.0** | 8,100 | 237 | `49895516c7c27684c47571d5603a00eac5afededcc9497640219a6dadc4ab7c1` |
| 8 | `tests/unit/test_phase3_schemas_and_rfc7807.py` | **PHASE 3.0** | 15,925 | 409 | `5dde665c33d8508942b0a775be486ebb8c2860a941e2d2f5591978e72e407814` |
| 9 | `docs/PHASE_3_0_IMPLEMENTATION_AND_VALIDATION_REPORT.md` | **PHASE 3.0** | 14,837 | 217 | `184162f68d0ee8a3c9c15447fcf048c02442d3d06759d9feea7af0547ee3fd03` |
| 10 | `docs/PHASE_3_0_FINAL_INTEGRITY_AUDIT.md` | **PHASE 3.0** | 20,006 | 248 | `b5a6a7166807b136dc20856a2b1a181897a14d662b06db309e3ee169752190a4` |
| 11 | `docs/PHASE_3_PRODUCT_GAP_ASSESSMENT_AND_IMPLEMENTATION_ROADMAP.md` | **HISTORICAL** | 20,168 | 290 | `689f5b7a05830b3b5f27e03c46a9cba1ad180abd0ddfe4754ebe6e6bbf9bb066` |
| 12 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1.md` | **HISTORICAL** | 31,113 | 353 | `16efd80f2bca5c017b4279330471ca4309ac2fa518733153c1da62d78a0e336f` |
| 13 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_1.md` | **HISTORICAL** | 37,383 | 400 | `44a160538d475cac718f9d7635a17ffd12f7bff3b2fc97ec57696002e0ceee1a` |
| 14 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_2.md` | **HISTORICAL** | 31,287 | 331 | `d5c3869e2082328410a0d4329db80c14dc27866c6fa4d14189a08dd5d5042805` |
| 15 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_3.md` | **HISTORICAL** | 34,752 | 365 | `c5c90211fba339d420e3279f0c00713c140ff22547aeedfeb7b0134411670170` |
| 16 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_4.md` | **HISTORICAL** | 21,330 | 333 | `bbcc9c1afaa40900daf6b02a739027d8327fdc922f9d7a2190647b88d1f15e4c` |
| 17 | `docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN.md` | **PHASE 3.1 BASE** | 61,107 | 1,011 | `32ac6a2e19e0691fd78ec18f37031779e71ba33d2a19f17e7021d7c7336e739d` |
| 18 | `docs/PHASE_3_1_INDEPENDENT_ADVERSARIAL_REVIEW.md` | **REV 1.0 REVIEW** | 37,707 | 412 | `56131f3d3ff9f5eed7ac1098f3ea698b6fd3ae8b3384cabec6d7a5abf1a04ad3` |
| 19 | `docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_1.md` | **REV 1.1 SPEC** | 43,267 | 740 | `05934dc48a9734baf1c26fa940c773a81a5b088826b2765b86dced72ff264275` |
| 20 | `docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_1.md` | **REV 1.1 MATRIX** | 15,917 | 183 | `6e36a921d5be1a6a58ef5ce365a69812fb74d2d62d6ab8a1db131d935d2adccd` |
| 21 | `docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md` | **REV 1.1 REVIEW** | 34,622 | 452 | `8abcab335b74b7b10613034feea2c663532223cabf1da626339ab14c5a8d19cf` |

Note: `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` (lines 1973–1978, `claim_approval_for_dispatch()`) and `tests/db/test_claim_and_reconciliation.py` (lines 527–560, `TEST-CLM-11`) confirm SQL Revision 1.10 is a single-action approval-dispatch ledger enforcing a 1:1:1 invariant (`uq_approval_execution`, `uq_outbox_execution`, `uq_results_execution`), requiring `v_approval.status IS DISTINCT FROM 'approved'` failure handling (`tests/run_test_harness.py` executes DB harness orchestration via `bootstrap_test_db.py`).

### 3.2 Operational Assumptions
1. **Offline Testing Baseline:** Phase 3 offline development operates using synthetic mock LLM clients and local ephemeral state, requiring zero live network connectivity, zero database connections, and zero cloud API keys.
2. **Defensive Deep Copying:** Pydantic models provide shallow immutability (`frozen=True`); deep immutability is enforced at the runtime boundary via `copy.deepcopy()` to prevent nested dictionary mutation.
3. **Database Contract Immutability:** No schema modifications, DDL scripts, or Alembic migrations are executed during Phase 3.

---

## 4. Multi-Lifecycle State Machine Architecture

### 4.1 Execution Lifecycle State Machine
The execution lifecycle tracks the high-level orchestration of the agent turn loop:

| State | Description | Category | Legal Transitions From |
| :--- | :--- | :--- | :--- |
| `SUBMITTED` | Task accepted by Gateway; initial auth passed. | Initial | `None` |
| `QUEUED` | Admitted to local queue; awaiting worker thread. | Active | `SUBMITTED` |
| `VALIDATING` | Worker claimed task; verifying policy and budgets. | Active | `QUEUED` |
| `PLANNING` | Calling LLM via MultiModelRouter; evaluating ReAct prompt. | Active | `VALIDATING`, `EXECUTING` |
| `EXECUTING` | Tool invocation dispatched to runner process. | Active | `PLANNING`, `RESUMING` |
| `AWAITING_APPROVAL` | Sensitive/critical tool intercepted; execution suspended. | Suspended | `PLANNING` |
| `RESUMING` | Signed approval token verified; rehydrating context. | Active | `AWAITING_APPROVAL` |
| `CANCELLING` | Abort requested; actively terminating runner process. | Transitional | `QUEUED`, `VALIDATING`, `PLANNING`, `EXECUTING`, `AWAITING_APPROVAL`, `RESUMING` |
| `COMPLETED` | Final answer produced by LLM; all side effects clean. | Terminal | `PLANNING` |
| `FAILED` | Unrecoverable error; terminal error details logged. | Terminal | `SUBMITTED`, `VALIDATING`, `PLANNING`, `EXECUTING`, `AWAITING_APPROVAL`, `RESUMING`, `CANCELLING` |
| `CANCELLED` | Cleanly aborted; process dead; **side effects confirmed clean**. | Terminal | `CANCELLING` |
| `CANCELLED_WITH_UNCERTAIN_EFFECTS` | Aborted, process dead, but **external side effect is UNKNOWN**. | Terminal | `CANCELLING` |

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED : Gateway Ingest
    SUBMITTED --> QUEUED : Enqueue
    SUBMITTED --> FAILED : Auth / Validation Error
    
    QUEUED --> VALIDATING : Claim
    QUEUED --> CANCELLING : Cancel Request
    
    VALIDATING --> PLANNING : Passed
    VALIDATING --> FAILED : Policy Violation
    VALIDATING --> CANCELLING : Cancel Request
    
    PLANNING --> EXECUTING : Low-Risk Tool Call
    PLANNING --> AWAITING_APPROVAL : High-Risk Tool Call
    PLANNING --> COMPLETED : Final Answer Produced
    PLANNING --> FAILED : Budget / Provider Outage
    PLANNING --> CANCELLING : Cancel Request
    
    EXECUTING --> PLANNING : Tool Output Received
    EXECUTING --> FAILED : Crash / Unrecoverable Error
    EXECUTING --> CANCELLING : Cancel Request
    
    AWAITING_APPROVAL --> RESUMING : Valid Approval Token
    AWAITING_APPROVAL --> FAILED : Rejection / Expiration
    AWAITING_APPROVAL --> CANCELLING : Cancel Request
    
    RESUMING --> EXECUTING : Digest & Nonce Verified
    RESUMING --> FAILED : Digest Mismatch / Tampering
    RESUMING --> CANCELLING : Cancel Request
    
    CANCELLING --> CANCELLED : Process Dead & Side Effects Clean (NOT_STARTED / CONFIRMED_FAILED)
    CANCELLING --> CANCELLED_WITH_UNCERTAIN_EFFECTS : Process Dead BUT Side Effect is UNKNOWN
    CANCELLING --> FAILED : Termination Timeout (Zombie Process)
    
    COMPLETED --> [*]
    FAILED --> [*]
    CANCELLED --> [*]
    CANCELLED_WITH_UNCERTAIN_EFFECTS --> [*]
```

### 4.2 Strict Transition Invariants and Illegal Transitions
- **Terminal Immutability & Post-Terminal Side-Effect Reconciliation Boundary:** Once `ExecutionState` reaches `COMPLETED`, `FAILED`, `CANCELLED`, or `CANCELLED_WITH_UNCERTAIN_EFFECTS`, all further `ExecutionState` transition attempts raise `StateTransitionError(409 Conflict)`. However, post-terminal reconciliation (e.g., querying a remote idempotency endpoint for `CANCELLED_WITH_UNCERTAIN_EFFECTS`) is explicitly permitted to update `SideEffectState` (`UNKNOWN` $\to$ `CONFIRMED_SUCCESS` | `CONFIRMED_FAILED`), transition `CancellationState` (`RECONCILIATION_REQUIRED` $\to$ `RECONCILED`), and clear `reconciliation_required = False` in the audit/status record **without mutating terminal `ExecutionState`**.
- **Approval Bypass Prohibited:** Direct transition from `AWAITING_APPROVAL` $\to$ `EXECUTING` is physically blocked. Every resumption must transition through `RESUMING` to execute cryptographic digest and nonce verification.
- **Clean Cancellation Invariant:** Transition to clean `CANCELLED` is strictly forbidden unless `SideEffectState` is unambiguously `NOT_STARTED` or `CONFIRMED_FAILED`. If `SideEffectState == UNKNOWN`, the execution **must transition to `CANCELLED_WITH_UNCERTAIN_EFFECTS`**.

---

## 5. Tool Invocation and External Side-Effect Lifecycle (REV11-02 Remediation)

### 5.1 Orthogonal Separation of Lifecycles
To resolve **FINDING-ADV-31-REV11-02**, process execution and external mutations are strictly decoupled into independent state trackers:

```mermaid
classDiagram
    class ExecutionContext {
        +UUID execution_id
        +ExecutionState execution_state
        +ToolInvocationState tool_state
        +SideEffectState side_effect_state
        +CancellationState cancellation_state
        +bool reconciliation_required
        +str reconciliation_token
    }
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
        RECONCILED
    }
    ExecutionContext --> ExecutionState
    ExecutionContext --> ToolInvocationState
    ExecutionContext --> SideEffectState
    ExecutionContext --> CancellationState
```

### 5.2 Comprehensive Real-World Failure Scenario Matrix
The runtime coordinates states across the six critical failure scenarios:

| Scenario # | Real-World Failure Event | Tool State | Cancellation State | Side-Effect State | Final Execution State | Permitted Retry Behavior |
| :-: | :--- | :---: | :---: | :---: | :---: | :--- |
| **1** | Remote API completes wire transfer; response socket drops before response arrives. | `TIMED_OUT` | `NONE` | `UNKNOWN` | `FAILED` | **AUTOMATIC RETRY STRICTLY FORBIDDEN.** Requires manual reconciliation. |
| **2** | Worker process dies (OOM) after initiating remote mutation. | `CRASHED` | `NONE` | `UNKNOWN` | `FAILED (NON_RECOVERABLE_CRASH)` | **AUTOMATIC RETRY STRICTLY FORBIDDEN.** Requires reconciliation. |
| **3** | Cancellation requested during active network egress; runner killed via containment. | `TERMINATED_BY_WATCHDOG` | `RECONCILIATION_REQUIRED` | `UNKNOWN` | `CANCELLED_WITH_UNCERTAIN_EFFECTS` | **AUTOMATIC RETRY STRICTLY FORBIDDEN.** Reconciliation required. |
| **4** | Cancellation requested before tool process initiated network socket. | `TERMINATED_BY_WATCHDOG` | `CLEANLY_ABORTED` | `NOT_STARTED` | `CANCELLED` | **RETRY PERMITTED.** Confirmed zero external mutation occurred. |
| **5** | Remote provider confirms 400 Bad Request before runner process aborted. | `TERMINATED_BY_WATCHDOG` | `CLEANLY_ABORTED` | `CONFIRMED_FAILED` | `CANCELLED` | **RETRY PERMITTED (WITH CORRECTED PARAMS).** |
| **6** | Post-terminal reconciliation confirms remote idempotency key completed after cancellation. | `TERMINATED_BY_WATCHDOG` | `RECONCILED` | `CONFIRMED_SUCCESS` | `CANCELLED_WITH_UNCERTAIN_EFFECTS` *(Terminal `ExecutionState` immutable; `reconciliation_required=False`)* | **NO RETRY NEEDED.** Side effect reconciled post-cancellation. |

### 5.3 User-Facing Status API Disclaimers
The user-facing API response (`TaskStatusResponse`) explicitly exposes three distinct status fields:
1. `execution_status`: Internal engine state (`COMPLETED`, `FAILED`, `CANCELLED`, `CANCELLED_WITH_UNCERTAIN_EFFECTS`, plus active/transitional states).
2. `external_side_effect_status`: Real-world mutation state (`NOT_STARTED`, `IN_PROGRESS`, `CONFIRMED_SUCCESS`, `CONFIRMED_FAILED`, `UNKNOWN`).
3. `reconciliation_required`: Boolean flag indicating whether human operator intervention is mandatory before resubmitting.

---

## 6. Phased Cancellation and Recovery Protocols

### 6.1 Deterministic Cancellation Sequence
```mermaid
sequenceDiagram
    autonumber
    actor Client
    participant GW as Gateway (app/main.py)
    participant Engine as AgentRuntimeEngine
    participant Watchdog as Process Watchdog
    participant Runner as Tool Runner Process

    Client->>GW: POST /api/v1/executions/{execution_id}/cancel
    GW->>Engine: cancel_execution(execution_id, sec_ctx)
    Note over Engine: Enforce RBAC (tasks:cancel) + tenant_id & principal ownership/admin; check not terminal
    Note over Engine: ExecutionState: -> CANCELLING
    Note over Engine: CancellationState: -> REQUESTED
    Engine->>Watchdog: signal_abort(execution_id)

    alt Tool State in {PREPARING, DISPATCHED_TO_RUNNER, RUNNING}
        Note over Engine: CancellationState: REQUESTED -> PROPAGATED -> TERMINATING_PROCESS
        Watchdog->>Runner: Signal Abort (Linux: cgroup.kill/freeze | Win32: Job Terminate)
        Note over Watchdog: Start 5.0s Grace Timer
        alt Runner exits & containment verified empty within 5.0s
            Runner-->>Watchdog: Process Tree Verified Empty
            Note over Watchdog: ToolInvocationState: -> TERMINATED_BY_WATCHDOG
            Note over Engine: CancellationState: -> PROCESS_TERMINATED
            alt Egress had started (Network Active)
                Note over Engine: SideEffectState: -> UNKNOWN
                Note over Engine: CancellationState: -> RECONCILIATION_REQUIRED
                Note over Engine: ExecutionState: -> CANCELLED_WITH_UNCERTAIN_EFFECTS
                Note over Engine: reconciliation_required = True
            else Egress had not started (Local Prep)
                Note over Engine: SideEffectState: -> NOT_STARTED
                Note over Engine: CancellationState: -> CLEANLY_ABORTED
                Note over Engine: ExecutionState: -> CANCELLED
            end
        else Containment Timeout / D-State Leak / Non-Empty Process Tree
            Runner-->>Watchdog: Termination Failed / Uncertain Containment
            Note over Watchdog: Emit CONTAINMENT_PROCESS_LEAK_ALERT
            Note over Engine: ExecutionState: -> FAILED (reason_code="FAILED_CONTAINMENT_TERMINATION")
            Note over Engine: SideEffectState: -> UNKNOWN (if egress active) | NOT_STARTED; reconciliation_required = True
        end
    else Tool State is NOT_INVOKED / PLANNING
        Note over Engine: CancellationState: REQUESTED -> PROPAGATED
        Note over Engine: Abort pending model call
        Note over Engine: SideEffectState: -> NOT_STARTED
        Note over Engine: CancellationState: -> CLEANLY_ABORTED
        Note over Engine: ExecutionState: -> CANCELLED
    end

    Engine-->>GW: Return Updated ExecutionContext
    GW-->>Client: 200 OK (TaskStatusResponse)
```

---

## 7. Concurrency Capability Matrix and Distributed Execution Realism

To resolve **FINDING-ADV-31-03**, the specification explicitly documents the supported concurrency scope versus deferred capabilities:

| Execution Concurrency Scope | Supported Under SQL Rev 1.10? | Concurrency Mechanism | Failure Mode If Violated | Phase 3 Qualification |
| :--- | :---: | :--- | :--- | :--- |
| **In-Process Task Co-op** | **YES** | `asyncio.Lock` per `execution_id` | Stalled event loop if coroutine blocks. | Supported for single-process offline testing. |
| **Multi-Thread (Same Process)** | **YES** | Threadsafe queues / `asyncio` loop calls | Race conditions on mutable context. | Supported for single-process worker threads. |
| **Multi-Worker (Same Host)** | **NO** | Requires Shared POSIX Semaphore / Redis Lock | Duplicate execution; lost updates; race conditions. | **UNSUPPORTED in Phase 3.** Deferred to Phase 4. |
| **Multi-Container / Distributed**| **NO** | Requires PostgreSQL row lock (`SELECT FOR UPDATE`) or Redis Redlock | Concurrent tool execution; duplicate billing; split-brain state. | **UNSUPPORTED in Phase 3.** Deferred to Phase 4. |
| **Durable Task Claiming** | **NO** | Requires `public.tasks` table with atomic claiming | Multiple workers claim the same task simultaneously. | **UNSUPPORTED in Phase 3.** Deferred to Phase 4 (`claim_task()`). |

### 7.1 Authoritative Concurrency Invariant
- Phase 3.x runtime components make **no claim** of multi-worker concurrency safety or distributed coordination.
- All testing and execution are qualified strictly as **Single-Process Ephemeral Execution**.
- Multi-worker safe task dispatch and distributed locking require Phase 4 database schema evolution (`public.tasks`).

---

## 8. Platform-Aware Tool Isolation Architecture and Threat Model (REV11-03 Remediation)

To resolve **FINDING-ADV-31-REV11-03**, the architecture removes all claims that Docker, Bubblewrap, and gVisor are interchangeable security sandboxes, and defines explicit platform-specific threat models across distinct security dimensions:

```mermaid
flowchart TD
    subgraph HostLinux["Linux Host Environment"]
        subgraph SubprocessRunner["Profile 1 & 2: Process Boundary Runner"]
            P1["asyncio.create_subprocess_exec"] --> P2["Clean Environment (Zero Secrets)"]
            P2 --> P3["Wall-Clock Timeout (30s)"]
            P3 --> P4["Pipe Capping (1MB)"]
        end

        subgraph ContainerSandbox["Profile 3: Hardened Untrusted Tool Sandbox"]
            C1["gVisor (runsc) Application Kernel"] --> C2["User-Space System-Call Interception"]
            C2 --> C3["Rootless / UID 65534 (nobody)"]
            C3 --> C4["Read-Only Root Filesystem + tmpfs noexec"]
            C4 --> C5["Network Namespace: Block Egress + Block 169.254.169.254"]
            C5 --> C6["cgroups v2: RAM (512MB), CPU (1.0), PIDs (64)"]
        end
    end

    subgraph HostWindows["Windows Host Environment"]
        W1["Profile 1 & 2: Win32 Subprocess in Job Object"] --> W2["CREATE_SUSPENDED -> Assign -> Resume"]
        W3["Profile 3: Untrusted Tool Execution"] --> W4["FAIL CLOSED (EXECUTION REJECTED)"]
        W4 -.-> W5["Untrusted tools prohibited without Hyper-V/WSL2 container hypervisor"]
    end
```

### 8.1 Detailed Comparison of Isolation Technologies
| Technology | Isolation Model | Host Kernel Attack Surface | Resource Control | Windows Support | Threat Boundary Assessment |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Standard Process (`asyncio`)** | Host OS Subprocess | **Full Host Kernel** (Zero syscall filtering) | OS process limits only | Native (Win32) | **Process boundary only.** Crash containment for engine. Zero security shielding against host compromise. |
| **Standard Docker (`runc`)** | Namespaces + cgroups | **Shared Host Kernel** (Vulnerable to kernel exploits) | Cgroups v1/v2 | Docker Desktop (WSL2) | **Not an untrusted sandbox.** Kernel privilege escalation directly breaches host node. |
| **Bubblewrap (`bwrap`)** | User Namespaces + seccomp | **Direct Host Kernel** (Filtered by seccomp-bpf) | **None native** (Requires external supervisor) | Unsupported | **Unprivileged namespace launcher.** Lacks native RAM/PID cgroups; vulnerable to fork bombs without external supervisor. |
| **gVisor (`runsc`)** | User-Space Sentry Kernel | **Reduced Attack Surface via Sentry Interception; Host Kernel in Trust Boundary** | Cgroups v2 integrated | Requires WSL2 / Hyper-V VM | **Hardened multi-tenant sandbox.** Sentry intercepts application syscalls in user space; Sentry itself issues host syscalls. Workload-dependent overhead (~1.5x-4x syscall heavy; <5% compute). |

### 8.2 Mandatory Enforceable Profile for Untrusted Tools (Profile 3) & Linux Containment
Untrusted or third-party tools are permitted to execute on Linux if and only if all of the following controls are enforced:
1. **Runtime & Interception:** **gVisor (`runsc`)** application kernel runtime intercepting application syscalls in user space. The host kernel, `runsc` runtime, and Sentry process strictly remain in the trust boundary. Universal sandbox immunity is not claimed.
2. **Privileges & Capabilities:** `no-new-privileges: true`, non-root execution (`user: 65534:65534`), capabilities fully dropped (`cap-drop: ALL`).
3. **Filesystem Isolation:** Read-only root filesystem (`read_only: true`), temporary scratchpad mounted as `tmpfs` with flags `noexec,nosuid,nodev`, size capped at 64 MB. Host filesystems mounted read-only (`--ro-bind`).
4. **Network Egress Control:** Explicit network namespace isolation; egress disabled by default (`--net=none`). If outbound network access is explicitly approved, cloud metadata (`169.254.169.254`) and RFC 1918 private subnets are hard-blocked via iptables/nftables.
5. **Cgroups v2 Resource Governance & Process-Tree Containment:**
   - *Cross-Profile Applicability & `runsc` Leaf-Cgroup Note:* On Linux hosts, supervisor-owned transient cgroups v2 process-tree tracking and termination (`cgroup.kill` or the `< 5.14` freeze fallback) apply across **all Linux execution profiles (Profiles 1, 2, and 3)**, closing `setsid()` / `setpgid()` orphan escapes in Profiles 1 & 2. For Profile 3, `gVisor (runsc)` must be invoked in **non-delegating systemd-free mode inside the pre-created supervisor leaf cgroup** (passing the supervisor leaf path with sub-cgroup creation disabled; host compatibility is **`NOT VERIFIABLE FROM DOCUMENTATION — REQUIRES STAGE 5 RUNTIME VERIFICATION`**).
   - *Per-Invocation Allocation, Atomic Spawn Barrier & UID Separation (`G3R-07`):*
     - **Unique Per-Attempt Cgroup Path:** Each tool execution attempt allocates a unique leaf cgroup keyed by invocation rather than `task_id`: `/sys/fs/cgroup/agentops/executions/{execution_id}/attempt-{invocation_id}`, eliminating collisions across retries and sequential ReAct turns.
     - **Atomic Pre-Execution Placement Barrier:** Before any tool code runs (`execve`), the supervisor spawns children via Linux 5.7+ `clone3(CLONE_INTO_CGROUP)` or a **pre-exec pipe synchronization barrier**: the forked worker helper pauses reading a pipe fd while the supervisor writes the helper PID into `cgroup.procs`, reads back `cgroup.procs` to confirm containment membership, and closes the barrier pipe; only then does the helper drop privileges and execute `execve`. If cgroup placement or verification fails before barrier release, the supervisor immediately sends `SIGKILL` and **fails closed** before tool instructions execute.
     - **Supervisor vs. Child UID Separation:** The supervisor/cgroup owner runs under a dedicated service identity (`agentops-supervisor`), whereas executed tool subprocesses across Profiles 1–3 run under a distinct unprivileged UID/GID (`65534:65534` `nobody` or per-worker unprivileged ephemeral UID) with zero write permissions to `cgroup.procs`, `cgroup.freeze`, `cgroup.kill`, `cgroup.subtree_control`, or cgroup directories (`CAP_SYS_ADMIN` dropped, `/sys/fs/cgroup` mounted read-only where supported), preventing children from migrating processes or signaling the supervisor.
   - *Resource Limits:* Memory ceiling 512 MB (`memory.max`), CPU quota 1.0 core (`cpu.max`), max processes (PID limit) 64 (`pids.max` to prevent fork bombs), and I/O rate limits (`io.max`).
   - *Atomic Descendant Tracking:* All child, grandchild, and detached processes spawned by the tool are atomically tracked in `cgroup.procs` regardless of `setsid()` or `setpgid()` calls.
   - *Preferred Modern Kernel Termination Protocol (Linux 5.14+):* Termination is executed by writing `1` to `cgroup.kill`. Per Linux Kernel cgroups v2 documentation (`https://docs.kernel.org/admin-guide/cgroup-v2.html`), `cgroup.kill` atomically kills the target cgroup and any descendants with `SIGKILL` while handling concurrent forks and protecting against process migrations.
   - *Older-Kernel Fallback Protocol (< 5.14) & Residual Race Assumptions:* On kernels lacking `cgroup.kill`, the supervisor executes the following ordered sequence (explicitly acknowledging kernel-documented residual race windows):
     1. *Initiate Freeze:* Write `1` to `cgroup.freeze`.
     2. *Wait for Frozen State (Configurable Timeout):* Poll `/sys/fs/cgroup/.../cgroup.events` until it reports `frozen 1`, bounded by a **configurable supervisor freeze timeout** (default `1000 ms`; **not** a fixed kernel guarantee that freezing completes within one second). If `frozen 1` is not confirmed before the timeout expires, **do not proceed or mark the workload terminated or "process dead"**: transition `ExecutionState` to **`FAILED`** (`error_detail = {"reason_code": "FAILED_CONTAINMENT_TERMINATION", "containment_status": "PROCESS_LEAK_UNCERTAIN"}`, `reconciliation_required = True` if remote egress was active, `SideEffectState = UNKNOWN` if active else `NOT_STARTED`), emit `CONTAINMENT_PROCESS_LEAK_ALERT`, and enter operator recovery.
     3. *Enumerate & Signal While Frozen:* Keeping `cgroup.freeze = 1`, read all PIDs from `cgroup.procs` (and check for unexpected descendant cgroups; enumerate their `cgroup.procs` if present) and dispatch `SIGKILL` to each enumerated PID.
     4. *Verify Emptiness BEFORE Unfreezing:* Keeping the cgroup **frozen (`frozen 1`)**, poll `cgroup.events` (`populated 0`) and `cgroup.procs` (0 bytes) under a configurable reap watchdog (default `5.0 s`). **Never unfreeze before establishing the required empty state**, so surviving processes cannot resume and fork during teardown.
     5. *Unfreeze & Remove Cgroup:* Only **after** `populated 0` and empty `cgroup.procs` are confirmed, write `0` to `cgroup.freeze` and `rmdir` the transient cgroup directory.
     6. *Uninterruptible Kernel States (`D` state) & Live-Process Leak Semantics (`G3R-06`):* On kernels < 5.14, tasks in uninterruptible sleep (`TASK_UNINTERRUPTIBLE` / `D` state) cannot complete freezing or deliver `SIGKILL` until kernel I/O completes. If any process remains in `D` state, freeze times out, or `populated 0` is not reached, the supervisor **never** claims clean termination or transitions to `CANCELLED`/`CANCELLED_WITH_UNCERTAIN_EFFECTS` (both of which assert `"process dead"`): instead, `ExecutionState` transitions strictly to **`ExecutionState.FAILED`** (`error_detail = {"reason_code": "FAILED_CONTAINMENT_TERMINATION", "containment_status": "PROCESS_LEAK_LIVE"}`), preserves `SideEffectState = UNKNOWN` + `reconciliation_required = True` if egress started, emits `CONTAINMENT_PROCESS_LEAK_ALERT`, retains cgroup diagnostics, and requires operator host recovery.

### 8.3 Windows Host Execution Restrictions & Safe Job Object Creation Sequence
- Bare Windows subprocess execution does **not** provide multi-tenant security isolation.
- On Windows host machines without WSL2 or Hyper-V micro-VM orchestration, untrusted third-party tools (Profile 3) are **strictly prohibited from executing (FAIL CLOSED)**.
- For local trusted/subprocess execution on Windows (Profiles 1 & 2), the supervisor enforces a **race-free process creation sequence** and explicit Win32 Job Object contract (grounded in Microsoft Learn: `Nested Jobs`, `SetInformationJobObject`, `QueryInformationJobObject`):
  1. *Pre-Flight Parent-Job Check:* Before creating child tools, call `IsProcessInJob(GetCurrentProcess(), NULL, &in_job)`. Because `QueryInformationJobObject(hJob, JobObjectExtendedLimitInformation)` inspects limits configured on `hJob` itself and **does NOT return ancestor-job `ActiveProcessLimit` or `JobMemoryLimit` constraints**, supervisors requiring strict isolated `ActiveProcessLimit`/`JobMemoryLimit` ceilings should run un-nested (outside enclosing jobs), or treat nested execution where parent limits cannot be queried as **`NOT ESTABLISHED — FAIL CLOSED`** unless host deployment policy explicitly permits nested inheritance.
  2. *Create Process Suspended:* Call `CreateProcessW` with `CREATE_SUSPENDED` flag (and `CREATE_NEW_PROCESS_GROUP`), and `bInheritHandles = FALSE` to prevent child processes from inheriting supervisor handles.
  3. *Job Object Creation & Handle Ownership:* Create the Job Object with `SECURITY_ATTRIBUTES.bInheritHandle = FALSE` and a restrictive DACL. The supervisor retains exclusive ownership of the sole handle and **prohibits `DuplicateHandle` or cross-process handle exposure**. Because `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` takes effect **only when the last open handle to the Job Object closes**, any leaked or duplicated handle prevents automatic termination on supervisor exit.
  4. *Assign to Job Object:* Call `AssignProcessToJobObject(hJob, hProcess)`.
  5. *Configured Limits:* The supervisor configures `JOBOBJECT_EXTENDED_LIMIT_INFORMATION` (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`, `JOB_OBJECT_LIMIT_ACTIVE_PROCESS`, `JOB_OBJECT_LIMIT_PROCESS_MEMORY`, `JOB_OBJECT_LIMIT_JOB_MEMORY`, `JOB_OBJECT_LIMIT_JOB_TIME`, `JOB_OBJECT_LIMIT_DIE_ON_UNHANDLED_EXCEPTION`) and **explicitly omits** breakaway flags (`JOB_OBJECT_LIMIT_BREAKAWAY_OK`, `JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK`).
  6. *Verify Assignment & Local Limits:* Query `QueryInformationJobObject(hJob, JobObjectExtendedLimitInformation)` after assignment to confirm local `hJob` limits match policy (acknowledging this does not surface ancestor parent-job ceilings if nested). If `AssignProcessToJobObject` fails (e.g. `ERROR_ACCESS_DENIED` inside a non-nesting/non-breakaway parent job) or local limits fail verification, immediately call `TerminateProcess(hProcess, 1)` and close handles (**fail closed** before resuming).
  7. *Resume Thread:* Only after verified assignment and limit verification, call `ResumeThread(hThread)` to allow child execution to begin.
  8. *Win32 API Emptiness Verification:* Call `QueryInformationJobObject(hJob, JobObjectBasicProcessIdList, ...)` with a dynamically allocated `JOBOBJECT_BASIC_PROCESS_ID_LIST` buffer. If `GetLastError() == ERROR_MORE_DATA`, reallocate the buffer sized for `NumberOfAssignedProcesses` and retry. A Job Object is verified empty **only** when `NumberOfAssignedProcesses == 0` and `NumberOfProcessIdsInList == 0`.

#### Windows Nested Job Object Per-Limit Inheritance Table (Microsoft Learn)
When the supervisor runs inside an enclosing parent job (Windows 8 / Server 2012+ nested jobs), limits are **not** governed by a universal intersection rule. Per Microsoft Learn (`https://learn.microsoft.com/en-us/windows/win32/procthread/nested-jobs`), only specific documented limit categories are evaluated across the parent-job chain, whereas other limits apply to the immediate job or follow hierarchical breakaway / individual-process rules:

| Limit Category | Configured by Architecture | Documented Inheritance / Evaluation Scope | Behavior When Supervisor Is Inside a Parent Job |
| :--- | :---: | :--- | :--- |
| **Per-Process Execution Time** (`JOB_OBJECT_LIMIT_PROCESS_TIME`) | Optional (Profile 2) | **Parent-job chain effective limit** | Effective per-process user-mode time limit is the most restrictive along the parent-job chain. |
| **Priority Class** (`JOB_OBJECT_LIMIT_PRIORITY_CLASS`) | Optional | **Parent-job chain effective limit** | Effective priority class is the lowest (least permissive) along the parent-job chain. |
| **Processor Affinity** (`JOB_OBJECT_LIMIT_AFFINITY`) | Optional | **Parent-job chain effective limit** | Effective affinity is the most restrictive processor subset across the parent-job chain. |
| **Per-Process Committed Memory** (`JOB_OBJECT_LIMIT_PROCESS_MEMORY`) | Yes (`ProcessMemoryLimit`) | **Parent-job chain effective limit** | Effective per-process commit limit is the most restrictive across the parent-job chain. |
| **Scheduling Class** (`JOB_OBJECT_LIMIT_SCHEDULING_CLASS`) | Optional | **Parent-job chain effective limit** | Effective scheduling class is the most restrictive along the parent-job chain. |
| **Working-Set Min/Max** (`JOB_OBJECT_LIMIT_WORKINGSET`) | Optional | **Parent-job chain effective limit** | Effective working-set min/max bounds are the most restrictive across the parent-job chain. |
| **Active-Process Count** (`JOB_OBJECT_LIMIT_ACTIVE_PROCESS`) | Yes (`ActiveProcessLimit`) | **Immediate-job limit** *(parent-chain intersection NOT established)* | Enforced on the immediate job; if nested inside a parent job whose `ActiveProcessLimit` or nesting interaction conflicts, **NOT ESTABLISHED — FAIL CLOSED** unless verified via `QueryInformationJobObject`. |
| **Per-Job Committed Memory** (`JOB_OBJECT_LIMIT_JOB_MEMORY`) | Yes (`JobMemoryLimit`) | **Immediate-job limit** *(parent-chain intersection NOT established)* | Enforced on the immediate job; if nested inside a parent job, **NOT ESTABLISHED — FAIL CLOSED** unless effective limits are verified. |
| **Per-Job Execution Time** (`JOB_OBJECT_LIMIT_JOB_TIME`) | Yes (`PerJobUserTimeLimit`) | **Immediate-job limit** (parent expiry terminates hierarchy) | Tracked per immediate job; if an ancestor job's time limit expires, processes in nested child jobs are also terminated. |
| **CPU Rate Control** (`JOBOBJECT_CPU_RATE_CONTROL_INFORMATION`) | Optional (Profile 2) | **Per-job CPU rate control** *(parent-chain intersection NOT established)* | Governed by individual CPU rate control semantics; if nested under a conflicting parent CPU rate cap, **NOT ESTABLISHED — FAIL CLOSED**. |
| **UI Restrictions** (`JOBOBJECT_BASIC_UI_RESTRICTIONS`) | Optional | **Immediate-job UI restrictions** *(parent-chain intersection NOT established)* | Configured on the supervisor's immediate job; if nested under conflicting parent UI restrictions, **NOT ESTABLISHED — FAIL CLOSED**. |
| **Security Restrictions** (`JOBOBJECT_SECURITY_LIMIT_INFORMATION`, deprecated Vista+) | Applied Individually | **Individual process security** (not inherited via nested jobs) | Must be applied individually to each created process via Restricted Tokens / AppContainer; never relied upon via nested job inheritance. |
| **Breakaway Flags** (`BREAKAWAY_OK`, `SILENT_BREAKAWAY_OK`) | Explicitly Omitted | **Hierarchical breakaway rule** | If the immediate job omits breakaway flags, child processes cannot break away (`ERROR_ACCESS_DENIED`), even if an ancestor job allows breakaway; parent disallowance also blocks breakaway. |
| **Kill-on-Job-Close** (`JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`) | Yes (Mandatory) | **Immediate-job last-handle semantics** | Fires only when the **last open handle** to that Job Object closes; closing an ancestor job's last handle terminates processes in that job and nested children. |

- *Local vs Remote Invariant:* Verified local process-tree termination on Linux or Windows does **not** stop in-flight external remote network calls. Tasks with unacknowledged mutations terminate as `CANCELLED_WITH_UNCERTAIN_EFFECTS` with zero automated retries.

---

## 9. Tenant Security, Transaction-Scoped Context, and Authorization

To resolve **FINDING-ADV-31-07**, database context injection is scoped strictly to transaction boundaries, establishing a formal separation between transaction-local GUC settings and database Row-Level Security (RLS) enforcement:

```mermaid
sequenceDiagram
    autonumber
    participant GW as FastAPI Gateway
    participant Pool as Async Connection Pool
    participant DB as PostgreSQL 16
    
    GW->>GW: Validate JWT signature & extract tenant_id
    GW->>Pool: Acquire connection
    Pool-->>GW: Connection instance
    
    rect rgb(240, 255, 240)
        Note over GW,DB: Explicit Transaction Block
        GW->>DB: BEGIN TRANSACTION
        GW->>DB: SELECT set_config('app.tenant_id', :tenant_id, true)
        Note over DB: 'true' guarantees GUC discarded on COMMIT/ROLLBACK
        GW->>DB: Execute tenant-isolated SQL query (RLS enforced)
        DB-->>GW: Query results
        GW->>DB: COMMIT (or ROLLBACK)
    end

    rect rgb(255, 240, 240)
        Note over GW,Pool: Pool Return Hook (Autocommit Mode)
        Note over Pool: Connection returned to pool outside transaction
        GW->>DB: DISCARD ALL (outside transaction block)
        Note over Pool: Purge driver-level client prepared-statement cache
        GW->>Pool: Release sanitized connection
    end
```

### 9.1 Database Security Invariants & RLS Threat Model
> [!IMPORTANT]
> **A custom PostgreSQL GUC (`app.tenant_id`) IS NOT A STANDALONE SECURITY BOUNDARY.**
> Setting a custom GUC is an application-level convention. If an application connection can execute arbitrary SQL, it can execute `SET app.tenant_id = '...'` to spoof another tenant. RLS provides defense-in-depth against application bugs and missing context, not against a fully compromised database session.
>
> **Dual-GUC Namespace Boundary (G3R-01):** The runtime uses two distinct transaction-local GUC settings:
> - **`app.tenant_id`** — set by `app/db/session.py` line 42 (`set_config('app.tenant_id', :tenant_id, true)`), used by Alembic-managed RLS policies on `audit_events`, `agents`, and `agent_credentials` tables (migrations `820852a2184e`, `f8477d88a64a`).
> - **`agentops.authenticated_tenant`** — set by SQL Rev 1.10 functions (e.g. `claim_approval_for_dispatch` at lines 1926–1970 of `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`), used by SQL Rev 1.10 tables (`approvals`, `approval_outbox`, etc.).
>
> Both are transaction-local (`is_local = true`). The runtime engine must set the appropriate GUC for each table schema context. These are NOT interchangeable.

1. **Trusted Computing Boundary:**
   - The application service (FastAPI gateway) is within the trusted boundary for establishing tenant identity from authenticated, server-side JWT context (never raw client input).
   - SQL injection or arbitrary SQL execution under the application role is categorized as an application compromise.
2. **Database-Level Defense in Depth & Role Privilege Separation:**
   - The application database connection role (`agentops_runtime` — per `app/db/config.py` and Alembic migrations `820852a2184e`, `f8477d88a64a`) must **NEVER** possess `SUPERUSER` or `BYPASSRLS` attributes.
   - The application database role must **NOT** be the owner of application tables (in PostgreSQL, table owners bypass RLS by default). Table ownership belongs to `agentops_db_owner` (per Alembic migration `881bcb83d7fa`).
   - Every application table must enforce `ALTER TABLE <table_name> FORCE ROW LEVEL SECURITY` to prevent bypass even by table-privileged queries.
   - All RLS policies must enforce both row visibility (`USING`) and write checks (`WITH CHECK`).
   - *Privileged Migration Separation:* Schema migrations and DDL are performed strictly by the `agentops_migrator` deployment role (per `app/db/config.py`), completely distinct from the unprivileged runtime application role (`agentops_runtime`). The `agentops_db_owner` role owns database objects; `agentops_migrator` deploys schema changes under separate credentials.
3. **Fail-Closed Tenant Context:**
   - RLS policies on Alembic-managed tables must evaluate: `WHERE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')`. Note: `tenant_id` is `VARCHAR(128)` (Alembic migrations `6df26d689931`, `f8477d88a64a`) or `TEXT` (SQL Rev 1.10); no `::uuid` cast is applied because the column type is a string, not UUID.
   - If `app.tenant_id` is missing, uninitialized, or empty, the comparison yields `NULL = tenant_id` (evaluating to UNKNOWN/FALSE), **failing closed and returning zero rows**.
4. **Transaction-Local Scoping:** GUC injection executes `set_config('app.tenant_id', :tenant_id, true)` or `SET LOCAL app.tenant_id = :tenant_id` (for Alembic-managed tables) and `set_config('agentops.authenticated_tenant', :tenant_id, true)` (for SQL Rev 1.10 tables). The third parameter `is_local = true` ensures PostgreSQL automatically clears each variable upon transaction `COMMIT` or `ROLLBACK`.
5. **Connection Pool Reset Semantics (`DISCARD ALL`) & Exact Reset Lifecycle:**
   - **Current Runtime Driver (`G3R-01`):** The application runtime as of Architecture V3.4.10 uses **synchronous `psycopg` (3.x)** via `postgresql+psycopg` (per `app/db/config.py`), NOT `asyncpg`. All runtime database operations currently execute synchronously through SQLAlchemy's synchronous `Engine` and `Session`. The `asyncpg`-based `AsyncEngine` pool reset strategy described below is a **Phase 3.2 architectural contract** — it specifies the target pool reset behavior for when the runtime is migrated from synchronous `psycopg` to asynchronous `asyncpg` under `AsyncEngine`. This distinction must be preserved during implementation: Phase 3.2 must implement the `PoolEvents.reset()` hook only when migrating to `AsyncEngine`.
   - In PostgreSQL, executing `DISCARD ALL` inside a transaction block raises an error (`ERROR: DISCARD ALL cannot run inside a transaction block`).
   - *Phase 3.2 Async Reset Strategy (Target):* Because SQLAlchemy `2.0.x`'s `PoolEvents.reset()` listener fires **before** the pool's default `reset_on_return` action (`https://docs.sqlalchemy.org/en/20/core/events.html#sqlalchemy.events.PoolEvents.reset`), the Phase 3.2 architecture configures `create_async_engine("postgresql+asyncpg://...", pool_reset_on_return=None, connect_args={"statement_cache_size": 0})` with `?prepared_statement_cache_size=0` (disabling default `reset_on_return`) and implements an **explicit custom `PoolEvents.reset(dbapi_connection, connection_record, reset_state)` hook** with the following deterministic sequence:
     1. *Guard `reset_state.terminate_only`:* If `reset_state.terminate_only` is `True`, the physical connection is already being discarded/terminated; **skip `DISCARD ALL` and return immediately** so the pool closes the connection.
     2. *Guard `reset_state.asyncio_safe` & Greenlet Bridge:* `PoolEvents.reset()` is a synchronous pool event interface. Under SQLAlchemy `2.0.x` `AsyncEngine`, `dbapi_connection` is an `AsyncAdapt_asyncpg_connection` adapter that bridges synchronous pool calls to the underlying `asyncpg` coroutines via SQLAlchemy's greenlet context (`await_only` / adapter methods) **only when `reset_state.asyncio_safe` is `True`**. If `reset_state.asyncio_safe` is `False` (e.g., garbage-collection outside an active event loop), immediately call `connection_record.invalidate()` so the unreset connection is discarded and **never returned to the pool**.
     3. *Explicit Rollback:* If `not reset_state.transaction_was_reset`, invoke `dbapi_connection.rollback()` (via the greenlet adapter) to abort any active transaction.
     4. *Autocommit Transition:* Set `dbapi_connection.autocommit = True` so PostgreSQL permits `DISCARD ALL` outside a transaction block.
     5. *Execute `DISCARD ALL`:* Open a cursor on `dbapi_connection`, execute `DISCARD ALL`, and close the cursor.
     6. *Restore Driver State:* Restore `dbapi_connection.autocommit = False` (default transactional state expected by SQLAlchemy).
   - *Distinction of Three Client-Side Caches (`https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#module-sqlalchemy.dialects.postgresql.asyncpg`):*
     1. **SQLAlchemy `asyncpg` dialect prepared-statement cache:** Disabled via `prepared_statement_cache_size=0`.
     2. **`asyncpg` driver connection-level statement cache:** Disabled via `connect_args={"statement_cache_size": 0}`.
     3. **`asyncpg` type / OID caches:** A separate per-connection cache for PostgreSQL type OIDs/codecs. Disabling prepared-statement caches does **not** clear `asyncpg` type/OID caches; stale type/OID caches (e.g. from external DDL) require physical connection invalidation.
   - *Failure & Invalidation Path:* If any step (3–6) raises an exception, immediately call `connection_record.invalidate()` inside the pool listener (and at the application/session boundary where an `AsyncConnection` is held, call `await conn.invalidate()` on unrecoverable errors such as `InvalidCachedStatementError` or `InternalServerError`), discarding and closing the physical `asyncpg.Connection` so it **is never returned to the available pool** (`https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html`). *(Specification-level contract; zero runtime verification claimed).*

---

## 10. Approval Security, Cryptographic Binding, and Replay Protection (REV11-01 Remediation)

To resolve **FINDING-ADV-31-REV11-01**, claims of "permanent" replay prevention are retracted, the approval payload is formalized as a 13-field immutable data contract, and Phase 3 is explicitly bounded to process-lifetime ephemeral protection:

### 10.1 Multi-Coordinate 13-Field Approval Payload Data Contract
An approval request is cryptographically bound to thirteen immutable fields:

$$\text{ApprovalPayload} = \begin{pmatrix}
1. & \text{tenant\_id} & : & \text{UUID (Tenant isolation context)} \\
2. & \text{principal\_id} & : & \text{String (Authenticated approving user or service principal)} \\
3. & \text{agent\_id} & : & \text{String / UUID (Designated agent identity)} \\
4. & \text{execution\_id} & : & \text{UUID (Immutable turn-level execution instance)} \\
5. & \text{task\_id} & : & \text{UUID (Logical workflow task identifier)} \\
6. & \text{tool\_name} & : & \text{String (Registered tool function identifier)} \\
7. & \text{tool\_version} & : & \text{String (Dual-digest binding: "<semver>@manifest:sha256:<tool\_manifest\_digest>+artifact:sha256:<artifact\_digest>")} \\
8. & \text{sanitized\_params\_hash} & : & \text{Hex String (SHA-256 of canonicalized tool input parameters)} \\
9. & \text{risk\_tier} & : & \text{String ('READ\_ONLY' | 'LOW\_RISK\_LOCAL' | 'HIGH\_RISK\_MUTATING')} \\
10. & \text{schema\_version} & : & \text{String (Contract version identifier, e.g., 'v1.2')} \\
11. & \text{created\_at\_epoch} & : & \text{Integer (Milliseconds UTC creation timestamp)} \\
12. & \text{expires\_at\_epoch} & : & \text{Integer (Milliseconds UTC expiry timestamp)} \\
13. & \text{nonce} & : & \text{String (High-entropy 256-bit single-use cryptographic token)}
\end{pmatrix}$$

### 10.2 Parameter Sanitization, Execution Invariance, Tool Manifest, and Requester Binding Contract
> [!IMPORTANT]
> **ACTION EXECUTED MUST BE EXACTLY THE ACTION AUTHORIZED:**
> $$\text{AuthorizedAction} = \text{ExecutedAction}$$

1. **Three-Stage Separation of Parameter Lifecycle & RFC 8785 Numeric Rules:**
   - Ingestion enforces strict RFC 8259 JSON parsing with duplicate key rejection (`400 Bad Request`).
   - `risk_tier` (`'READ_ONLY' | 'LOW_RISK_LOCAL' | 'HIGH_RISK_MUTATING'`) and `schema_version` (`'v1.2'`) are strictly typed, allowlisted **`String`** fields. Per **RFC 8785 Section 3.2.2.3**, JSON numbers use finite IEEE 754 `binary64` representation (fractional numbers such as `1.5` or `0.0025` are permitted). Safe-integer bounds $[-(2^{53}-1), 2^{53}-1]$ are enforced **strictly on semantically integer fields** (`created_at_epoch`, `expires_at_epoch`, and integer-typed tool arguments). High-precision decimals or 64-bit integers outside safe bounds must be encoded as strings; `NaN`, `Infinity`, and `-Infinity` are rejected.
   - *Stage 1 — Pre-Approval Schema Validation & Normalization:* Input parameters are validated against the tool's strict JSON Schema, defaults are expanded, and canonical normalizations execute **strictly before** canonicalization and hashing. Generic heuristic "injection stripping" is **not** relied upon as a security control.
   - *Stage 2 — Immutable Execution Parameters:* The normalized parameter dictionary is serialized via RFC 8785 JCS (`sanitized_params_hash = SHA-256(JCS_PARAMS_BYTES)`), approved, and passed **immutably** to execution.
   - *Stage 3 — Logging & Telemetry Redaction:* Secret scrubbing, token masking, and PII redaction apply **only to read/export copies** sent to logs, telemetry, and audit sinks — never mutating execution parameters.
2. **Post-Approval Invariance Assertion:**
   - Immediately before tool dispatch, the runner serializes the execution parameter dictionary via RFC 8785 JCS, computes `SHA-256`, and asserts:
     $$\text{recomputed\_params\_hash} == \text{approval.sanitized\_params\_hash}$$
   - Any mismatch aborts execution immediately with `409 Conflict` and logs `SECURITY_PARAMETER_MUTATION_DETECTED`.
   - Post-approval parameter modification, type coercion, default injection, or re-sanitization is strictly prohibited.
3. **Dual-Digest `ToolManifest` & Artifact Binding with Trusted Signer Authentication:**
   - A SemVer string alone or an OCI image digest alone does not authenticate external configuration or manifest metadata. Both tool registration and `ApprovalPayload.tool_version` (Field 7) must bind **two separate immutable digests**:
     1. `tool_manifest_digest = SHA-256(JCS_UTF8_BYTES(ToolManifest))`
     2. `artifact_digest` = immutable OCI container image digest (`sha256:...`) **or** exact subprocess package archive digest (`sha256:...`)
   - Bound in `tool_version` as `"<semver>@manifest:sha256:<tool_manifest_digest>+artifact:sha256:<artifact_digest>"`.
   - *Authenticated `ToolManifest` Coverage:*
     - **Manifest identity & schema/dependencies:** `manifest_version`, `tool_name`, `tool_semver`, `interface_schema_digest` (`SHA-256(JCS(ToolJSONSchema))`), `dependency_lock_digest` (`SHA-256` of `uv.lock`/`requirements.lock`/inventory), and `runtime_requirements` (pinned runtime/interpreter version, OS, arch).
     - **Executable/package bytes:** `artifact` containing `artifact_digest`, `entrypoint`, and per-file `file_digests` (`relative_path` $\to$ `sha256:<hex>`).
     - **Behavior-affecting configuration:** `behavior_config` (timeouts, sandbox profile, egress allowlist, env flags) serialized inside `ToolManifest` so external container/subprocess config is covered by `tool_manifest_digest`.
     - **Build provenance & normative cryptographic signature:** `build_provenance` (`builder_id`, `source_commit`, `built_at_epoch`, `signer_key_id`) accompanied by a detached asymmetric `manifest_signature` using **normatively mandated PureEdDSA `Ed25519` (RFC 8032)** directly over `"agentops-v1-tool-manifest:" || JCS_UTF8_BYTES(ToolManifest)` (PureEdDSA performs internal SHA-512 per RFC 8032; no external SHA-256 pre-hash is used). A `signer_identity` string alone is **not** accepted as a signature.
   - *Signer Verification, Revocation, Staging & Pre-Execution Check:* The supervisor maintains an operator-curated Trusted Signer Keyring (`signer_key_id` $\to$ `{alg: "Ed25519", public_key_b64url, status: ACTIVE | VERIFY_ONLY | REVOKED, valid_from_epoch, expires_at_epoch}`). `behavior_config` also carries an explicit `require_dual_control: bool` flag covered by `tool_manifest_digest`. To eliminate subprocess on-disk TOCTOU windows and shared-venv dependency drift (Profiles 1 & 2), subprocess tools must execute from **immutable, supervisor-owned read-only staging directories** with **identity-separated staging ownership (`G3R-08`)**: staging directories are owned by the `agentops-supervisor` identity (`chown agentops-supervisor:agentops-supervisor <staging>; chmod 755` on Linux, supervisor service account DACL on Windows), while tool subprocesses execute under a **distinct, unprivileged execution identity** (`65534:65534` `nobody` or per-tool ephemeral UID on Linux; restricted subprocess token on Windows) that has read and execute permissions on staged files but zero write permissions to staging directory ownership — preventing `chmod u+w` bypass since the executing identity is not the file owner. On Windows, the subprocess token explicitly excludes `WRITE_DAC` and `TAKE_OWNERSHIP` privileges. File extraction to staging uses `O_NOFOLLOW` (Linux) / `OPEN_REPARSE_POINT` check (Windows) to reject symlinks and reparse points. Optionally for Profile 3: bind-mount staging as read-only (`mount --bind -o ro`). After extraction and before barrier release, the supervisor verifies `set(staged_file_relative_paths) == set(ToolManifest.artifact.file_digests.keys())` — no extra, missing, or unexpected files are permitted. Post-installation venv verification: after `uv pip install` (or equivalent) in the per-tool isolated venv, verify that installed package wheel hashes match expected digests from the `dependency_lock_digest` manifest (not just the lockfile hash pre-installation). **Note: OS-level staging immutability guarantees are `NOT VERIFIABLE FROM DOCUMENTATION — REQUIRES STAGE 5 RUNTIME VERIFICATION`.** Immediately before container or subprocess dispatch, the supervisor: (a) checks `signer_key_id` has `alg == "Ed25519"`, `status in {ACTIVE, VERIFY_ONLY}` (with `ACTIVE` required for new registrations; `REVOKED` or expired keys fail closed immediately), and verifies `Keyring[signer_key_id].valid_from_epoch <= now_ms` (temporal validity), (b) verifies `manifest_signature` over `"agentops-v1-tool-manifest:" || JCS_UTF8_BYTES(ToolManifest)`, (c) recomputes `SHA-256(JCS(ToolManifest)) == approved_tool_manifest_digest`, and (d) performs a **two-level artifact integrity verification (`G3R-04`)**: (d1) asserts `ToolManifest.artifact.artifact_digest == approved_artifact_digest` (whole-artifact digest match), and (d2) for subprocess Profiles 1–2, additionally verifies each individual staged file: `sha256(staged_file_at_rel_path) == ToolManifest.artifact.file_digests[rel_path]` for every `rel_path` in `file_digests` (eliminating single-digest-covers-collection ambiguity). Additionally, the supervisor asserts the following cross-field invariants: `ToolManifest.tool_name == approval.tool_name`, `ToolManifest.tool_semver` matches the SemVer portion of `approval.tool_version`, `ToolManifest.interface_schema_digest == SHA-256(JCS(registered_tool_json_schema))` (interface schema has not been substituted since registration), and `ToolManifest.artifact.artifact_digest == approved_artifact_digest`. All signatures throughout keyrings use **unpadded base64url encoding** (RFC 4648 §5); all epoch timestamps in keyrings, `TaskRecord`, and `ApprovalPayload` are **UTC milliseconds since Unix epoch** (runtime TOCTOU/ACL resistance requires later Stage 5 runtime verification). Any mismatch or substitution of either manifest or artifact aborts execution (`409 Conflict` / `SECURITY_TOOL_INTEGRITY_MISMATCH`).
4. **Requester-to-Approver Identity Binding (`TaskRecord` & `task_record_tag` Cryptographic Contract):**
   - `principal_id` (Field 2 of `ApprovalPayload`) identifies the **approving authority** (human operator or authorized delegate), distinct from the requester.
   - *Mandatory Dual-Control Rule & RBAC (`G3R-05`):* Separation of duties (`TaskRecord.requester_principal_id != approval.principal_id`) is **unconditionally mandatory for all `HIGH_RISK_MUTATING` tool calls**, and additionally enforced for `LOW_RISK_LOCAL` calls whenever `ToolManifest.behavior_config.require_dual_control == True`. The approving principal must hold the `approvals:approve` permission for the tool's `risk_tier` (verified via `require_permissions("approvals:approve")` from `app/security/dependencies.py`). When resuming via `POST /api/v1/executions/{execution_id}/resume`, the caller's identity is additionally verified: `sec_ctx.principal_id == approval_payload.principal_id` (the resuming caller must be the declared approver).
   - To bind the **requester** cryptographically without altering the 13-field arity under Revision 1.2, `task_id` (Field 5) references an immutable `TaskRecord` protected by `task_record_tag`:
     - **Authenticated Fields (5):** `TaskRecord = {task_id, tenant_id, requester_principal_id, agent_id, created_at_epoch}`.
     - **Canonical Serialization:** RFC 8785 JCS UTF-8 byte serialization preserving exact Unicode code points; duplicate keys rejected per RFC 8259.
     - **Algorithm, Domain Separation & Key ID:** `task_record_tag = BASE64URL(HMAC-SHA256(K_task[task_key_id], "agentops-v1-task-record:" || JCS_UTF8_BYTES(TaskRecord)))`, stored in `TaskRecordEnvelope = {record: TaskRecord, task_key_id, task_record_tag}`. The `"agentops-v1-task-record:"` prefix isolates tags from `"agentops-v1-approval:"` tokens.
     - **Verification Procedure & Timing:** Executed during approval verification (Operation 5 / pre-dispatch, **before** tool execution): look up `K_task[task_key_id]`, verify constant-time HMAC (`hmac.compare_digest`), assert `TaskRecord.task_id == approval.task_id`, `TaskRecord.tenant_id == approval.tenant_id`, `TaskRecord.agent_id == approval.agent_id`, and `TaskRecord.created_at_epoch <= approval.created_at_epoch`, and extract `TaskRecord.requester_principal_id` to enforce the dual-control rule (`requester_principal_id != approval.principal_id` when required).
     - **Key Rotation & Revocation:** `K_task` keyring supports `ACTIVE` (mint+verify), `VERIFY_ONLY` (rotation grace window), and `REVOKED` (immediate rejection) states per `task_key_id`.
     - **Anti-Replacement Protection:** Workers lacking `K_task` cannot mint a valid `task_record_tag` for a fabricated `(task_id, requester_principal_id)` pair; swapping in a valid `(TaskRecord, tag)` from another task is blocked because `TaskRecord.task_id` must match the signed `approval.task_id`, and `TaskRecord` entries are write-once immutable per `task_id`.
     - **Failure Behavior:** Missing `TaskRecord`, invalid `task_record_tag`, revoked/unknown `task_key_id`, stale/mismatched fields, or conflicting write-once records **fail closed** (`401 Unauthorized` / `409 Conflict`, `SECURITY_TASK_RECORD_INTEGRITY_FAILURE`) and abort execution.
   - *Phase 4 Schema Extensions (Proposed):* In Phase 4, `public.interactive_approvals` will also promote `requester_principal_id`, `delegation_context`, and `policy_decision_id` directly into the database schema.

### 10.3 RFC 8785 (JCS) Canonicalization & Unicode Code-Point Preservation
- **Duplicate Key Rejection:** Parsers must strictly reject JSON payloads containing duplicate keys before canonicalization per RFC 8259.
- **Deterministic Key Sorting:** Object keys are sorted strictly by Unicode code point values (UTF-16 code units).
- **Whitespace Elimination:** Delimiters are bare `:` and `,` with zero insignificant whitespace.
- **Number Representation:** Numbers strictly follow ECMAScript / RFC 8785 formatting (no trailing fractional zeros, deterministic IEEE 754 float rendering).
- **Strict Unicode Code-Point Preservation:** Strings **MUST NOT** be implicitly normalized (e.g. NFC/NFD) during canonicalization and hashing. RFC 8785 preserves exact Unicode code points as transmitted in valid UTF-8. Implicit normalization mutates string bytes under signature and is prohibited.

### 10.4 Six-Operation Cryptographic Verification Pipeline & JWS Signing Contract
The verification flow enforces six sequential operations:

```mermaid
flowchart LR
    Op1["1. Parse & Reject Duplicates\n(Strict RFC 8259 Schema)"] --> Op2["2. RFC 8785 Canonicalize\n(Preserve Raw Code Points)"]
    Op2 --> Op3["3. SHA-256 Digest\n(Domain: agentops-v1-approval:)"]
    Op3 --> Op4["4. JWS HMAC Verification\n(Authenticated kid & alg)"]
    Op4 --> Op5["5. Policy & Expiry Validation\n(Clock skew & Max lifetime)"]
    Op5 --> Op6["6. Single-Use Nonce CAS\n(Atomic In-Memory Check)"]
```

1. **Transport Contract (`ApprovalResumeRequest`) & Strict JSON Parsing:**
   Because the JWS `ApprovalToken` carries only the 32-byte `PayloadDigest` (not the 13-field JSON), `POST /api/v1/executions/{execution_id}/resume` (where `{execution_id}` is the turn-level UUID, distinct from `task_id`) and `IAgentRuntimeEngine.resume_approval()` accept **both** `approval_payload_json: str` (raw UTF-8 JSON bytes of the 13-field `ApprovalPayload`) and `approval_token: str` (RFC 7515 JWS Compact Serialization). **Precondition (`G3R-03`):** Before processing, the engine asserts `exec_ctx.execution_state == ExecutionState.AWAITING_APPROVAL` — resume requests against executions in any other state are rejected (`409 Conflict`, `SECURITY_INVALID_EXECUTION_STATE`). Operation 1 parses `approval_payload_json` strictly per RFC 8259, rejecting duplicate keys and malformed types (`risk_tier` / `schema_version` must be allowlisted `String`s) (`400 Bad Request`).
2. **Deterministic Canonicalization:** RFC 8785 JCS byte serialization of `approval_payload` preserving exact Unicode code points.
3. **Domain-Separated Digest Calculation:**
   $$\text{PayloadDigest} = \text{SHA-256}\Big(\text{"agentops-v1-approval:"} \mathbin{\Vert} \text{JCS\_UTF8\_BYTES}(\text{ApprovalPayload})\Big)$$
   The domain prefix `agentops-v1-approval:` guarantees that approval signatures cannot be replayed in other protocols or contexts.
4. **JWS Compact Serialization, Payload Digest Linkage & Keyring Lifecycle (`kid`):**
   The approval token uses JWS Compact Serialization (RFC 7515 Section 2):
   $$\text{SigningInput} = \text{BASE64URL}(\text{UTF8}(\text{ProtectedHeader})) \mathbin{\Vert} \text{"."} \mathbin{\Vert} \text{BASE64URL}(\text{PayloadBytes})$$
   where `PayloadBytes` is the 32 raw binary bytes of `PayloadDigest`.
   $$\text{Signature} = \text{HMAC-SHA256}(\text{Key}, \text{SigningInput})$$
   $$\text{Token} = \text{BASE64URL}(\text{ProtectedHeader}) \mathbin{\Vert} \text{"."} \mathbin{\Vert} \text{BASE64URL}(\text{PayloadBytes}) \mathbin{\Vert} \text{"."} \mathbin{\Vert} \text{BASE64URL}(\text{Signature})$$
   - *Protected Header:* `{"alg":"HS256","kid":"key-2026-v1","typ":"agentops-approval+jwt"}` (unpadded Base64url). Any unexpected header fields cause immediate rejection (`400 Bad Request`).
   - *Approval Signing Keyring Lifecycle & Rotation:* Verifiers resolve `kid` against the control-plane Approval Keyring: `kid -> {key_material_ref, alg: "HS256", status: ACTIVE | VERIFY_ONLY | REVOKED, valid_from_epoch, expires_at_epoch}`. Only `ACTIVE` keys sign new tokens; `ACTIVE` and `VERIFY_ONLY` keys within `[valid_from_epoch, expires_at_epoch]` may verify in-flight tokens during rotation; unknown, `REVOKED`, or expired keys **fail closed immediately** (`401 Unauthorized`, `SECURITY_KEY_REVOKED_OR_EXPIRED`).
   - *Strict Algorithm Allowlisting & Constant-Time Verification:* Verifiers strictly allowlist `alg: "HS256"` (tokens specifying `"none"` or unexpected algorithms fail closed) and verify the HMAC via `hmac.compare_digest`.
   - *Digest-to-Payload & Execution Context Binding (`G3R-03`):* After signature verification, the verifier asserts `decoded_jws_payload_bytes == PayloadDigest` (from Operation 3), confirms `approval_payload` coordinates (`execution_id`, `tenant_id`, `agent_id`, `task_id`, `tool_name`, `tool_version`, `sanitized_params_hash`) match the suspended `ExecutionContext` (`409 Conflict` / `SECURITY_APPROVAL_DIGEST_MISMATCH` on mismatch), and enforces the following additional invariants: `approval_payload.schema_version == "v1.2"` (strict version check), `approval_payload.risk_tier == exec_ctx.pending_risk_tier` (risk tier invariance against manipulation), and `approval_payload.nonce == exec_ctx.approval_nonce` (nonce binding to suspended context — this check occurs BEFORE the nonce CAS in Operation 6, ensuring the approval is cryptographically bound to the specific suspended execution that issued the nonce).
   - *`approval_digest` Lifecycle Clarification (`G3R-03`):* The `approval_digest` stored on `ExecutionContext` at suspension time equals `sanitized_params_hash` — the SHA-256 hash of execution parameters computed pre-approval via `SHA-256(JCS_UTF8_BYTES(normalized_params))`. This is **distinct** from `PayloadDigest` (computed post-approval from the full 13-field payload including `principal_id`, timestamps, nonce, and `sanitized_params_hash`). The coordinate check in Operation 4 compares `approval_payload.sanitized_params_hash == exec_ctx.approval_digest`, not `PayloadDigest == exec_ctx.approval_digest`.
   - *Symmetric Trust Implications & Asymmetric Option:* HS256 is symmetric; any worker with the verification key can mint tokens. This is acceptable only within a single trusted control-plane domain. For multi-tenant or untrusted worker environments, an asymmetric scheme (`Ed25519` / `EdDSA` or `ES256`) is architecturally required so workers hold only public verification keys.
5. **Timestamp Validation, Expiration, Requester Binding & Clock-Skew Policy:**
   - *Ordering Invariant:* Must strictly enforce `expires_at_epoch > created_at_epoch`.
   - *Maximum Lifetime Ceiling:* `MAX_APPROVAL_LIFETIME = 300000` ms (5 minutes). Tokens specifying lifetimes exceeding 5 minutes are rejected (`400 Bad Request`).
   - *Clock-Skew Tolerance:* `CLOCK_SKEW_TOLERANCE = 5000` ms (5 seconds). Tokens with `created_at_epoch > now() + 5000` or `now() > expires_at_epoch + 5000` fail closed (`401 Unauthorized`).
   - *Requester, Dual-Control & RBAC Check (`G3R-05`):* Resolves `TaskRecordEnvelope` by `approval.task_id`, validates `task_record_tag` and tenant/agent matching, enforces dual-control per Section 10.2.4, verifies `sec_ctx.principal_id == approval_payload.principal_id` (caller is the declared approver), and asserts `"approvals:approve" in approver_identity.permissions` for the tool's risk tier.
6. **Atomic Single-Use Nonce Consumption (`G3R-03`):** This operation is reached **only after** the `AWAITING_APPROVAL` guard (Operation 1 precondition) and nonce binding check (`approval_payload.nonce == exec_ctx.approval_nonce`, Operation 4) have passed. Within the running worker process, atomic compare-and-swap transitions nonces (`ISSUED` $\to$ `CONSUMED`). Replay attempts return HTTP `409 Conflict`.

### 10.5 Nonce Lifecycle and Single-Process Ephemeral Realism
```mermaid
stateDiagram-v2
    [*] --> ISSUED : Approval Suspension Triggered
    ISSUED --> CONSUMED : Resumption Verified (Atomic In-Memory CAS)
    ISSUED --> EXPIRED : now() > expires_at
    ISSUED --> REVOKED : Administrator Revocation
    
    CONSUMED --> [*] : Single-Use Consumed
    EXPIRED --> [*] : Unusable
    REVOKED --> [*] : Unusable
```

- **Process-Lifetime Protection:** Within a single running Python process, atomic in-memory compare-and-set operations transition nonces from `ISSUED` to `CONSUMED`. Replaying the token within the same process yields RFC 7807 `409 Conflict`.
- **Durable Protection Deferred:** If the worker process restarts or in multi-instance deployments, in-memory nonce records are wiped or unshared. **Durable, globally enforced single-use replay prevention requires Phase 4 database evolution (`public.interactive_approvals.nonce UNIQUE`)**.

---

## 11. Idempotency and Delivery Semantics

To resolve **FINDING-ADV-31-08**, the platform explicitly bounds its deduplication guarantees:

| Idempotency Boundary | Ephemeral (Phase 3 App Level) | Durable (Phase 4 Relational Level) |
| :--- | :--- | :--- |
| **Duplicate Request (Same Process)** | **Deduplicated.** Cached execution returned. | **Deduplicated.** Cached execution returned. |
| **Concurrent Request (Same Process)** | **Locked.** First acquires mutex; second waits. | **Locked.** Row-level lock; second waits. |
| **Worker Process Restart** | **Lost.** Memory wiped; retry treated as new task. | **Preserved.** Database record survives restart. |
| **Multi-Worker Replicas** | **Lost.** Worker B cannot see Worker A's cache. | **Preserved.** Shared database table ensures deduplication. |
| **Cache Eviction / TTL Expiry** | **Lost.** Key expires; subsequent retry re-executes. | **Controlled.** Soft-delete / audit trail preserved. |

### 11.1 Delivery Guarantees
- **Internal Message Bus:** **At-least-once delivery**.
- **External Side Effects:** The platform makes **no claim of exactly-once external delivery**. External tool executions are strictly at-most-once for non-idempotent operations, and at-least-once with deterministic retry for declared idempotent tools.

---

## 12. Model Provider Routing and Authoritative Residency Registry (REV11-04 Remediation)

To resolve **FINDING-ADV-31-REV11-04**, the router incorporates an **Authoritative, Versioned Provider Registry** with fail-closed provenance verification across five operational data streams:

```mermaid
flowchart TD
    Prompt["Incoming Turn Prompt"] --> PolicyCheck{"Evaluate Tenant Residency Policy"}
    
    PolicyCheck --> RegCheck{"Query Authoritative Provider Registry"}
    RegCheck --> ProvenanceCheck{"Is Provider Metadata Verified & Unexpired?"}
    
    ProvenanceCheck -->|No / Missing / Unverified| FailClosed["FAIL CLOSED (503 NO_COMPLIANT_MODEL_AVAILABLE)<br/>Provider Ineligible for Restricted Data"]
    
    ProvenanceCheck -->|Yes: Verified Provenance| StreamCheck{"Are All 5 Data Streams Verified in Region?"}
    StreamCheck -->|No: Cross-Border Stream Leak| FailClosed
    StreamCheck -->|Yes: All 5 Streams Compliant| Dispatch["Dispatch to Verified Model"]
```

### 12.1 Separation of Data Sovereignty Properties
The architecture strictly decouples four distinct sovereignty properties:
1. **Data Residency:** The physical geographic location of compute hardware and persistent storage volumes.
2. **Data Access Jurisdiction:** The legal extraterritorial reach, government disclosure laws, and personnel citizenship/domicile of provider operators.
3. **Encryption & Key Control:** Customer-Managed Encryption Keys (CMEK) control key release at rest, but do **not** prevent plaintext exposure in memory during active inference execution.
4. **Confidential Computing Assurances:** Hardware enclaves (e.g. AMD SEV-SNP, Intel SGX) protect memory in-use, but only if the entire model pipeline, GPU interconnect, and attestation policies are cryptographically verified.

### 12.2 Five-Stream Operational Processing Scope
Residency requires verified in-region confinement across all five operational streams (stream numbering aligned with Reconciliation Report §7.1):
1. **Stream 1 — Ingress/Egress:** Request routing, CDN nodes, ingress gateways, and API endpoints.
2. **Stream 2 — Active Inference Compute:** Physical GPU/TPU matrix calculations (model inference).
3. **Stream 3 — Ephemeral Context Caching:** In-memory or NVMe key-value prompt/context caches.
4. **Stream 4 — Logging/Telemetry:** Raw prompt/completion records, persistent audit trails, OTel tracing spans, latency metrics, and error logs.
5. **Stream 5 — Backup/DR:** Cold storage snapshots and replication targets.

### 12.3 Subprocessor Routing, Infrastructure, and Administrative Support Boundaries
1. **Subprocessor Fencing:** If an LLM provider routes prompts through external subprocessors (e.g. content moderation, safety classifiers, vector embeddings), those subprocessor execution regions must be explicitly declared and certified in-region. Uncertified subprocessor routing disqualifies the provider from restricted workloads.
2. **Infrastructure Scope:** Request queues, routing metadata, CDN nodes, and ingress gateways must be bounded to compliant regions.
3. **Support & Administrative Access:** Vendor administrative access from foreign jurisdictions is **strictly prohibited for restricted tenant workloads**. CMEK protects data at rest and in transit, not plaintext in host memory/VRAM during active inference, and vendor foreign-access policies disqualify a deployment for restricted data regardless of CMEK or general compliance certifications.
4. **Certifications vs Residency:** SOC 2 Type II and ISO 27001 certifications evaluate organizational security controls; they do **not** independently prove geographic packet/token residency.
5. **Evidence Freshness & Revocation:** Evidence records must include an `evidence_id`, `attestation_issuer`, `valid_from`, `valid_until`, and an automated revocation check endpoint.

### 12.4 Authoritative Provider Registry Schema
```python
from datetime import datetime, timezone
from enum import Enum
from typing import Dict, List, Optional, Set
from pydantic import BaseModel, ConfigDict, Field, field_validator

class MetadataProvenance(str, Enum):
    CRYPTOGRAPHIC_ATTESTATION = "CRYPTOGRAPHIC_ATTESTATION"
    CONTRACTUAL_SLA = "CONTRACTUAL_SLA"
    INDEPENDENT_AUDIT_REPORT = "INDEPENDENT_AUDIT_REPORT"
    UNVERIFIED_VENDOR_CLAIM = "UNVERIFIED_VENDOR_CLAIM"

class ProviderDeploymentRecord(BaseModel):
    """Authoritative, signed registry record covering all 5 data streams (Section 12.2).
    G3R-02: Frozen model with extra='forbid'; internal signature verification;
    Stream 1 coverage via ingress_egress_regions; mandatory non-empty stream sets."""
    model_config = ConfigDict(frozen=True, extra="forbid")

    provider_id: str
    model_id: str
    deployment_id: str
    metadata_version: int
    deployment_region: str  # e.g., 'IN-CENTRAL-1', 'US-EAST-1'
    # Five-stream region coverage (Section 12.2 Streams 1-5):
    ingress_egress_regions: Set[str]      # Stream 1: Request ingress/egress gateways, CDN, routing
    data_processing_regions: Set[str]     # Stream 2: Active inference compute (GPU/TPU)
    ephemeral_cache_regions: Set[str]     # Stream 3: Ephemeral KV/prompt caches
    data_storage_regions: Set[str]        # Stream 4: Persistent logs & audit trails
    telemetry_regions: Set[str]           # Stream 5: Diagnostic telemetry & metrics (was Stream 4 pre-G3R-02)
    backup_dr_regions: Set[str]           # Stream 5: Backups & disaster recovery (renumbered)
    subprocessor_regions: Set[str]        # Declared subprocessor execution regions
    has_subprocessors: bool               # G3R-02: Gates non-empty subprocessor_regions check
    provenance_type: MetadataProvenance
    attestation_issuer: str
    evidence_id: str
    valid_from: datetime
    valid_until: datetime
    is_revoked: bool = False
    zero_retention_verified: bool = False
    foreign_admin_access_prohibited: bool = False
    revocation_check_url: Optional[str] = None  # G3R-02: Automated revocation check endpoint
    # Operator Registry Signature (PureEdDSA Ed25519 over "agentops-v1-provider-record:" || JCS(record_body))
    registry_key_id: str
    registry_signature: str
    signed_at: datetime

    @field_validator("valid_from", "valid_until", "signed_at")
    @classmethod
    def _require_tz_aware(cls, dt: datetime) -> datetime:
        if dt.tzinfo is None or dt.utcoffset() is None:
            raise ValueError("Timestamps in ProviderDeploymentRecord must be timezone-aware UTC.")
        return dt.astimezone(timezone.utc)

    def is_valid_and_verified(
        self,
        allowed_regions: Set[str],
        require_strict_sovereign: bool = True,
    ) -> bool:
        """G3R-02: Removed caller-supplied signature_verified parameter.
        Signature verification MUST be performed by the caller (MultiModelRouter)
        BEFORE constructing this frozen record — the record is only instantiated
        after Ed25519 verification succeeds. The is_revoked field reflects the
        result of revocation_check_url query, NOT a caller assertion.

        Temporal bounds: valid_from <= valid_until and signed_at <= now are
        enforced below."""
        now = datetime.now(timezone.utc)
        # Temporal bounds check (G3R-02)
        if self.valid_from >= self.valid_until:
            return False
        if self.signed_at > now:
            return False
        if self.is_revoked or now < self.valid_from or now > self.valid_until:
            return False
        if self.provenance_type not in {
            MetadataProvenance.CRYPTOGRAPHIC_ATTESTATION,
            MetadataProvenance.CONTRACTUAL_SLA,
            MetadataProvenance.INDEPENDENT_AUDIT_REPORT,
        }:
            return False
        if require_strict_sovereign:
            if not self.zero_retention_verified or not self.foreign_admin_access_prohibited:
                return False
        # G3R-02: Enforce each mandatory stream has at least one region (non-empty)
        mandatory_streams = [
            self.ingress_egress_regions,       # Stream 1
            self.data_processing_regions,      # Stream 2
            self.ephemeral_cache_regions,      # Stream 3
            self.data_storage_regions,         # Stream 4
            self.telemetry_regions,            # Stream 5a
            self.backup_dr_regions,            # Stream 5b
        ]
        for stream_set in mandatory_streams:
            if len(stream_set) < 1:
                return False  # Empty stream set = unverified coverage = fail closed
        # G3R-02: Subprocessor regions non-empty check gated by has_subprocessors
        if self.has_subprocessors and len(self.subprocessor_regions) < 1:
            return False  # Declared subprocessors but no region coverage
        all_streams = set()
        for stream_set in mandatory_streams:
            all_streams |= stream_set
        all_streams |= self.subprocessor_regions
        return self.deployment_region in allowed_regions and all_streams.issubset(allowed_regions)
```

- *Registry Key Verification (`G3R-02`):* Before instantiating `ProviderDeploymentRecord` (which is `frozen=True, extra="forbid"`), `MultiModelRouter` resolves `registry_key_id` from an operator-curated Registry Signer Keyring (`registry_key_id -> {alg: "Ed25519", public_key_b64url, status: ACTIVE | VERIFY_ONLY | REVOKED, valid_from_epoch, expires_at_epoch}`), verifies `registry_signature` using **PureEdDSA `Ed25519` (RFC 8032)** over `"agentops-v1-provider-record:" || JCS_UTF8_BYTES(canonical_record_body)` (excluding `registry_key_id`, `registry_signature`, and `signed_at` fields from the canonical body), and instantiates the frozen record only upon successful verification with a non-revoked, non-expired key. For JCS canonicalization of `Set[str]` fields, sets are serialized as **sorted JSON arrays** (lexicographic ordering); `datetime` fields are serialized as **UTC ISO 8601 strings with `Z` suffix** (e.g., `"2026-11-25T12:00:00Z"`); `bool` fields as JSON booleans (`true`/`false`).

**`DataResidencyPolicy` Schema (`G3R-02`):**
```python
@dataclass(frozen=True)
class DataResidencyPolicy:
    """Tenant-specific data residency policy evaluated by MultiModelRouter.
    Defines the allowed geographic regions and sovereignty requirements
    for a given tenant's workload classification."""
    tenant_id: str
    allowed_regions: frozenset[str]           # Set of permitted region identifiers
    require_strict_sovereign: bool = True     # Enforce zero_retention + foreign_admin prohibition
    require_zero_retention: bool = True       # Provider must verify zero prompt/response retention
    prohibit_foreign_admin: bool = True       # Prohibit vendor administrative access from foreign jurisdictions
```

### 12.5 Fail-Closed Routing Invariants
1. **Fail-Closed Default:** If a provider's deployment metadata is missing, expired, revoked, or labeled `UNVERIFIED_VENDOR_CLAIM`, the router evaluates the provider as **INELIGIBLE for `RESTRICTED_SOVEREIGN` or `CONFIDENTIAL` data**.
2. **Policy Invariant:** `CROSS-REGION FALLBACK PROHIBITED BY ROUTING POLICY — ENFORCEMENT REQUIRES IMPLEMENTATION AND VERIFICATION.`
3. **No Silent Fallback:** If all compliant regional providers fail, the router **strictly rejects the turn with 503 NO_COMPLIANT_MODEL_AVAILABLE**, preventing unverified cross-border data leakage.
4. **Statutory Accuracy:** Replaced generic blanket assertions regarding Indian data localization with accurate statutory, sectoral (e.g. banking/health), contractual, and tenant-configured policy enforcement.

---

## 13. Logging, Observability, and Sensitive Data Protection

To resolve **FINDING-ADV-31-06**, sensitive data protection operates via a three-layer pipeline:

```mermaid
flowchart LR
    Telemetry["Application Events / Logs"] --> Layer1["Layer 1: Schema Allowlisting<br/>(Exclude raw prompts, tokens, headers)"]
    Layer1 --> Layer2["Layer 2: Semantic Redaction<br/>(Mask password, account_id, ssn)"]
    Layer2 --> Layer3["Layer 3: Regex Defense-in-Depth<br/>(Catch high-entropy tokens, PEM keys)"]
    Layer3 --> LogSink["Secure Diagnostic Log / Audit Trail"]
```

1. **Layer 1 (Allowlist):** Raw prompts, request bodies, authorization headers, and database connection strings are strictly prohibited from entering formatters by default.
2. **Layer 2 (Semantic Masking):** Known sensitive keys (`password`, `token`, `ssn`, `account_id`) are masked during JSON serialization.
3. **Layer 3 (Regex Scrubbing):** Catches residual high-entropy bearer tokens and PEM private key blocks.

---

## 14. SQL Revision 1.10 Forensic Compatibility Matrix

Every capability is forensically verified against SQL Contract Revision 1.10:

| Capability Claimed | SQL Rev 1.10 Status | Classification | Contract Evidence / Forensic Limitation |
| :--- | :--- | :---: | :--- |
| **Pre-Authorized Tool Dispatch** | Supported by Contract | **SUPPORTED** | `public.claim_approval_for_dispatch()` line 1978 enforces `approvals.status = 'approved'`. |
| **Single-Action Result Ingestion** | Supported by Contract | **SUPPORTED** | `public.ingest_approval_result()` stores execution result for single approval. |
| **Digest Verification on Dispatch** | Supported by Contract | **SUPPORTED** | `TEST-CLM-11` in `tests/run_test_harness.py` validates `payload_snapshot` digest match. |
| **Worker Lease Tracking** | Supported by Contract | **SUPPORTED** | `public.approval_worker_assignments` tracks worker IDs and lease heartbeats. |
| **Multi-Turn ReAct Loop** | Tables enforce 1:1:1 invariant | **APPLICATION-LEVEL ONLY** | Constraints `uq_approval_execution` and `uq_outbox_execution` strictly forbid multiple turns. |
| **Subprocess Execution Runner** | No DB dependencies | **APPLICATION-LEVEL ONLY** | Executed purely via OS process management. |
| **Data-Residency Model Routing** | No DB dependencies | **APPLICATION-LEVEL ONLY** | Evaluated in application memory via `MultiModelRouter`. |
| **Ephemeral Request Idempotency** | No DB dependencies | **APPLICATION-LEVEL ONLY** | Maintained in memory; lossy across worker restarts. |
| **Durable Task Entity (`public.tasks`)**| No `public.tasks` table | **UNSUPPORTED / PHASE 4** | Revision 1.10 has no general task table. Formally deferred to Phase 4. |
| **Durable Task Checkpoints** | `outbox` is single-action | **UNSUPPORTED / PHASE 4** | Revision 1.10 cannot store iterative conversation turns. Deferred to Phase 4. |
| **Durable Task Idempotency Store** | No task idempotency table | **UNSUPPORTED / PHASE 4** | General-purpose deduplication ledger deferred to Phase 4. |
| **Durable Nonce Replay Enforcement** | No interactive approval tables | **UNSUPPORTED / PHASE 4** | Interactive approval schema deferred to Phase 4. |
| **Distributed Multi-Worker CAS** | No task row-level locking | **UNSUPPORTED / PHASE 4** | Safe cross-worker claiming requires `public.tasks` with `FOR UPDATE SKIP LOCKED`. |

---

## 15. Threat Model (STRIDE) and Platform Attack Surface

| Threat | Category | Vector | Layered Defense |
| :--- | :--- | :--- | :--- |
| **Spoofing** | Identity | Client spoofs `tenant_id` via HTTP header. | Identity extracted strictly from cryptographically verified JWT payload (`app/security/jwt.py`). Headers ignored. |
| **Tampering** | Integrity | Arguments modified between approval and execution. | SHA-256 digest of RFC 8785 canonical JSON verified at resumption. Any bit change causes immediate abort. |
| **Repudiation**| Audit | Approver denies authorizing a wire transfer. | Cryptographically signed approval token containing approver principal ID, timestamp, and payload digest stored in append-only audit trail. |
| **Information Disclosure** | Privacy | Prompt with customer data sent to out-of-region LLM. | `DataResidencyPolicy` and Provider Registry fail-closed blocks cross-border model fallback. |
| **Denial of Service** | Resource | Agent runs infinite tool loops or allocates all RAM. | Hard limits: max turns $\le 25$; process timeouts $\le 30$s; pipe capping $\le 1$MB; max prompt tokens $\le 32$k. |
| **Elevation of Privilege**| AuthZ | Untrusted tool attempts container breakout. | Mandated gVisor (`runsc`) user-space kernel; capabilities dropped (`CAP_DROP_ALL`); network egress blocked. |

---

## 16. Failure-Mode and Effects Analysis (FMEA)

| Failure Scenario | Root Cause | Severity | Detection | Automated System Mitigation |
| :--- | :--- | :---: | :--- | :--- |
| **Tool Socket Timeout** | Remote server drops socket mid-wire | High | Watchdog wall-clock alarm | Mark tool `TIMED_OUT`, side effect `UNKNOWN`. Move to `FAILED`. Require manual reconciliation. |
| **Cancellation During Egress**| User cancels while HTTP POST in-flight | High | Watchdog cancellation token | Terminate runner. Move to `CANCELLED_WITH_UNCERTAIN_EFFECTS`. Forbid automatic retry. |
| **Primary Model 503** | Sovereign API transient outage | Medium | Router HTTP status monitor | Evaluate `DataResidencyPolicy`. Fallback to secondary compliant provider or cleanly abort turn with 503. |
| **Worker Process Crash**| Host OOM killer terminates worker | High | Process exit code monitor | Orphaned execution detected by health probe. Mark `FAILED (NON_RECOVERABLE_CRASH)`. |
| **Approval Replay Attempt**| Attacker resubmits intercepted token | High | Nonce lookup in memory ledger | Nonce already marked `CONSUMED`. Reject with RFC 7807 `409 Conflict`. |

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
        Router->>Router: Check DataResidencyPolicy vs Provider Registry
        Router->>LLM: Ingest prompt & tools
        LLM-->>Router: ToolCall(name="transfer_funds", args={...})
        Router-->>Engine: Parsed ToolCall (Risk=HIGH_RISK_MUTATING)

        rect rgb(255, 250, 240)
            Note over Engine: ExecutionState: PLANNING -> AWAITING_APPROVAL
            Engine->>Engine: Compute RFC 8785 Canonical Digest + Nonce
            Engine-->>Operator: Emit ApprovalRequest Event (Digest, Nonce)
            Operator->>Engine: POST /api/v1/executions/{execution_id}/resume (ApprovalPayloadJSON + ApprovalToken)
            Note over Engine: ExecutionState: AWAITING_APPROVAL -> RESUMING
            Engine->>Engine: Execute 6-Op Verification (Parse Payload, Match JWS Digest, Keyring kid, TaskRecord HMAC & Dual-Control, Nonce CAS)
            Note over Engine: In-Memory CAS Nonce -> ExecutionState: RESUMING -> EXECUTING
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
from datetime import datetime, timezone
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
    CANCELLED_WITH_UNCERTAIN_EFFECTS = "CANCELLED_WITH_UNCERTAIN_EFFECTS"

class ToolInvocationState(str, Enum):
    NOT_INVOKED = "NOT_INVOKED"
    PREPARING = "PREPARING"
    DISPATCHED_TO_RUNNER = "DISPATCHED_TO_RUNNER"
    RUNNING = "RUNNING"
    TIMED_OUT = "TIMED_OUT"
    CRASHED = "CRASHED"
    SUCCEEDED = "SUCCEEDED"
    TERMINATED_BY_WATCHDOG = "TERMINATED_BY_WATCHDOG"

class SideEffectState(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    IN_PROGRESS = "IN_PROGRESS"
    CONFIRMED_SUCCESS = "CONFIRMED_SUCCESS"
    CONFIRMED_FAILED = "CONFIRMED_FAILED"
    UNKNOWN = "UNKNOWN"

class CancellationState(str, Enum):
    NONE = "NONE"
    REQUESTED = "REQUESTED"
    PROPAGATED = "PROPAGATED"
    TERMINATING_PROCESS = "TERMINATING_PROCESS"
    PROCESS_TERMINATED = "PROCESS_TERMINATED"
    CLEANLY_ABORTED = "CLEANLY_ABORTED"
    RECONCILIATION_REQUIRED = "RECONCILIATION_REQUIRED"
    RECONCILED = "RECONCILED"  # G3R-06: Terminal post-reconciliation state (SideEffectState confirmed post-cancellation)

@dataclass(frozen=True)
class SecurityContext:
    """G3R-05: Immutable security context derived from AgentIdentity.
    Mapping from app/security/identity.py AgentIdentity:
      - principal_id = AgentIdentity.agent_id
      - tenant_id = AgentIdentity.tenant_id
      - permissions = AgentIdentity.permissions (already frozenset[str])
      - correlation_id = request.headers.get("X-Correlation-ID", str(uuid4()))
    """
    principal_id: str
    tenant_id: str
    roles: frozenset[str] = field(default_factory=frozenset)        # G3R-05: frozenset, not Set
    permissions: frozenset[str] = field(default_factory=frozenset)  # G3R-05: frozenset, not Set
    correlation_id: str = ""

@dataclass
class ExecutionContext:
    execution_id: UUID
    task_id: UUID
    security_context: SecurityContext
    agent_id: str
    execution_state: ExecutionState = ExecutionState.SUBMITTED
    tool_state: ToolInvocationState = ToolInvocationState.NOT_INVOKED
    side_effect_state: SideEffectState = SideEffectState.NOT_STARTED
    cancellation_state: CancellationState = CancellationState.NONE
    reconciliation_required: bool = False
    turn_count: int = 0
    max_turns: int = 25
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    deadline_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    conversation_history: List[Dict[str, Any]] = field(default_factory=list)
    pending_tool_call: Optional[Dict[str, Any]] = None
    pending_tool_version: Optional[str] = None
    pending_risk_tier: Optional[str] = None      # G3R-03/05: Risk tier of pending tool (for approval invariance checks)
    pending_tool_name: Optional[str] = None      # G3R-03/05: Tool name of pending tool (for approval invariance checks)
    approval_digest: Optional[str] = None        # sanitized_params_hash computed at suspension time (NOT PayloadDigest)
    approval_nonce: Optional[str] = None
    final_output: Optional[str] = None
    error_detail: Optional[Dict[str, Any]] = None

    def deep_copy_args(self, raw_args: Dict[str, Any]) -> Dict[str, Any]:
        """Enforces deep immutability boundary."""
        import copy
        return copy.deepcopy(raw_args)

@runtime_checkable
class IAgentRuntimeEngine(Protocol):
    """G3R-05: Per-method RBAC permission requirements:
      - submit_task -> requires 'tasks:submit'
      - step_turn -> internal/supervisor-only (no external permission)
      - get_task_status -> requires 'tasks:status'
      - suspend_approval -> internal/supervisor-only
      - resume_approval -> requires 'approvals:resume' (caller must be declared approver)
      - cancel_execution -> requires 'tasks:cancel'
    All engine methods taking execution_id must verify sec_ctx.tenant_id == exec_ctx.security_context.tenant_id.
    tool_version in resume/suspend carries SemVer-only in AuditEventRecord.tool_version: String(32);
    dual-digest format is stored in AuditEventRecord.metadata JSONB column (G3R-03)."""
    async def submit_task(self, sec_ctx: SecurityContext, agent_id: str, params: Dict[str, Any]) -> ExecutionContext: ...
    async def step_turn(self, sec_ctx: SecurityContext, execution_id: UUID) -> ExecutionContext: ...
    async def get_task_status(self, sec_ctx: SecurityContext, execution_id: UUID) -> ExecutionContext: ...
    async def suspend_approval(self, sec_ctx: SecurityContext, execution_id: UUID, tool: str, tool_version: str, args: Dict[str, Any]) -> ExecutionContext: ...
    async def resume_approval(self, sec_ctx: SecurityContext, execution_id: UUID, approval_payload_json: str, approval_token: str) -> ExecutionContext: ...
    async def cancel_execution(self, sec_ctx: SecurityContext, execution_id: UUID) -> ExecutionContext: ...
```

---

## 19. Phase 3.x Implementation Roadmap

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
4. `public.interactive_approvals`: Durable approval nonces (`nonce UNIQUE`), approver signatures, and single-use consumption state.

---

## 21. Acceptance Criteria

Revision 1.2 satisfies all operational criteria if:
1. **Multi-Lifecycle Model:** Execution state is decoupled from external side effects; `CANCELLED_WITH_UNCERTAIN_EFFECTS` explicitly blocks automated retries.
2. **Tool Boundary Realism:** Bare subprocesses are classified as process isolation, not security sandboxes; gVisor is evaluated as a hardened Linux profile with explicit threat boundaries.
3. **Data Residency Invariant:** Router strictly forbids cross-border model fallback without tenant authorization; unverified provider metadata fails closed.
4. **Canonical Hashing & Nonces:** RFC 8785 JCS is mandated; in-memory nonces are qualified as single-process ephemeral.
5. **Baseline Immutability:** Codebase files, test harnesses, and SQL Contract Revision 1.10 remain untouched.

---

## 22. Unresolved Decisions and Architectural Trade-Offs

1. **In-Memory vs. Redis Idempotency in Phase 3.2:** *Resolution:* Use in-memory deduplication for Phase 3 offline testing with an explicit contract disclaimer that durability requires Phase 4.
2. **Subprocess vs. Container Runners in Development:** *Resolution:* Use the subprocess runner for local offline development; document containerized runners (gVisor/Bubblewrap) as mandatory for untrusted tools in production.

---

## 23. Implementation Authorization Gates

```
================================================================================
FINAL VERDICT: REVISION 1.2 COMPLETE — READY FOR INDEPENDENT ADVERSARIAL ACCEPTANCE REVIEW
================================================================================
PHASE 3.2 RUNTIME IMPLEMENTATION IS STRICTLY UNAUTHORIZED / BLOCKED
================================================================================
```
This document completes Specification Revision 1.2. Under no circumstances shall application source files in `app/agents/runtime.py` be modified until independent review sign-off is granted by the operator.

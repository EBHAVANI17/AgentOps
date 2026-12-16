# AGENTOPS PLATFORM — PHASE 3
# Product-Gap Assessment and Implementation Roadmap

**Document Identifier:** `PHASE_3_PRODUCT_GAP_ASSESSMENT_AND_IMPLEMENTATION_ROADMAP`  
**Target Repository:** [agentops-platform](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform)  
**Baseline Architecture:** `V3.4.10 — FROZEN`  
**SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`  
**Alembic Head:** `881bcb83d7fa (4 migrations)`  
**Stage 5 Harness Status:** `STRICTLY UNAUTHORIZED — HOLD`  
**Date:** November 23, 2026  
**Document Classification:** Technical Architecture & Release Engineering Specification  

---

## Executive Summary

This document establishes the comprehensive **Phase 3 Product-Gap Assessment and Implementation Roadmap** for the AgentOps Platform. It is the result of a rigorous, read-only source-level audit across `app/`, `tests/`, `migrations/`, and `docs/`.

While **Phase 2.5 (Tracks 1 & 2)** successfully established a hardened database schema contract (`Revision 1.10`), cryptographic token verification (`EdDSA`/`ES256`), and tool contracts with audit persistence, the runtime platform remains incomplete. Critical gaps exist between the static data layer contracts and an end-to-end operational multi-model agent product.

```
┌────────────────────────────────────────────────────────────────────────┐
│             AGENTOPS PLATFORM ARCHITECTURAL READINESS AUDIT            │
├────────────────────────────────────────────────────────────────────────┤
│ Layer 1: PostgreSQL & SQL Contract (Phase 2.5)       [100% SPEC / READY]│
│ Layer 2: Cryptographic Identity & JWT Verifier       [100% SPEC / READY]│
│ Layer 3: Tool Contracts, Schemas & Audit Sinks       [ 85% SPEC / READY]│
│ Layer 4: FastAPI Gateway Endpoints                   [ 20% IMPLEMENTED ]│
│ Layer 5: Agent Execution Runtime Engine              [  0% IMPLEMENTED ]│
│ Layer 6: Distributed Asynchronous Tasks (Celery)     [  0% IMPLEMENTED ]│
│ Layer 7: Client SDK & Developer Experience           [  0% IMPLEMENTED ]│
└────────────────────────────────────────────────────────────────────────┘
```

### Key Findings Summary
1. **Empty Agent Runtime:** [app/agents/runtime.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/agents/runtime.py) is a 0-byte empty file. The core agent execution loop, state machine, prompt assembler, and memory management do not exist.
2. **Coupled & Fragile LLM Client:** [app/llm/client.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/llm/client.py) has a hardcoded import-time failure on `SARVAM_API_KEY`, lacks asynchronous support, lacks fallback providers, and does not support multi-model routing or function calling.
3. **Gateway Disconnect:** [app/main.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py) exposes only 4 authentication/probe endpoints. There are zero endpoints for executing agents, dispatching tasks, invoking tools, or querying audits.
4. **Missing Asynchronous Engine:** Celery and Redis are entirely absent from `requirements.txt`, `compose.yaml`, and application code, leaving the database claim/reconciliation SQL functions unwired.
5. **No Client SDK:** Zero SDK code or client libraries exist in the repository.

---

## Workstream 1: Product Completeness & Agent Lifecycle

### 1.1 Current Implementation State
- [app/agents/runtime.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/agents/runtime.py) is completely empty (0 bytes).
- [app/db/agent_repository.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/db/agent_repository.py) provides underlying CRUD methods for persistent agent records and public key credentials.
- [app/tools/executor.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py) provides a robust `ToolExecutor` with input validation, timeout bounds, and audit persistence.

### 1.2 Identified Gaps

| Gap ID | Severity | Component | Description & Architectural Impact |
| :--- | :--- | :--- | :--- |
| **GAP-01** | **CRITICAL** | `app/agents/runtime.py` | **Missing Agent Execution Engine:** There is no agent loop, no iterative tool invocation loop (ReAct / Plan-and-Solve), and no execution context management. |
| **GAP-02** | **CRITICAL** | `app/agents/runtime.py` | **Missing Agent Lifecycle State Machine:** No tracking of execution states (`SUBMITTED`, `CLAIMED`, `RUNNING`, `WAITING_APPROVAL`, `COMPLETED`, `FAILED`, `CANCELLED`). |
| **GAP-03** | **HIGH** | `app/llm/client.py` | **Fragile Import-Time LLM Initialization:** Line 19 raises `RuntimeError` at module import time if `SARVAM_API_KEY` is unset, breaking testing and modular imports. |
| **GAP-04** | **HIGH** | `app/llm/client.py` | **No Multi-Model Routing:** Only wraps a single provider endpoint (`Sarvam API` with `glm5.3-flash`). No support for OpenAI, Anthropic, or local open-weights models. |
| **GAP-05** | **MEDIUM** | `app/tools/executor.py` | **In-Process Unsandboxed Tool Execution:** Tools execute directly in the application Python process without OS-level sandboxing, containerization, or memory limits. |

### 1.3 Technical Remediation Direction
1. Implement `AgentRuntimeEngine` in `app/agents/runtime.py` implementing an asynchronous ReAct execution loop with maximum iteration bounds ($N \le 25$).
2. Refactor `app/llm/client.py` into a unified `ModelRouter` interface supporting asynchronous execution (`AsyncOpenAI`), multiple backends, and graceful lazy initialization.
3. Define standard tool execution sandboxes with subprocess process trees or containerized runners.

---

## Workstream 2: Track 2 — Gateway, Authentication, Cryptography & Celery

### 2.1 Current Implementation State
- [app/main.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py) provides a FastAPI application (version `0.2.4`) with dependency injection for authentication.
- [app/security/jwt.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/jwt.py) provides robust asymmetric JWT token verification (`EdDSA`, `ES256`).
- [app/security/key_manager.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/key_manager.py) supports `PersistentKeyManager` backed by PostgreSQL function `fn_lookup_credential_preauth`.

### 2.2 Identified Gaps

| Gap ID | Severity | Component | Description & Architectural Impact |
| :--- | :--- | :--- | :--- |
| **GAP-06** | **CRITICAL** | `app/main.py` | **Missing Runtime Endpoints:** Gateway only exposes `/health`, `/api/v1/auth/me`, and two auth probe endpoints. Zero endpoints exist for agent execution, tool execution, or task status. |
| **GAP-07** | **CRITICAL** | Infrastructure | **Absence of Celery & Message Broker:** Neither `celery` nor `redis` is included in `requirements.txt` or `compose.yaml`. Background asynchronous execution is completely missing. |
| **GAP-08** | **HIGH** | `app/security/` | **Missing HMAC Webhook Signature Verification:** While documented in Phase 2 architecture specs, webhook signature validation and inter-service HMAC authentication are not implemented. |
| **GAP-09** | **MEDIUM** | `app/main.py` | **Lack of Global Exception Handlers:** Gateway does not map domain exceptions (`ToolExecutionFailed`, `AuthorizationDenied`, `IdentityResolutionError`) to standardized RFC 7807 Problem Details HTTP responses. |

### 2.3 Technical Remediation Direction
1. Expand `app/main.py` with modular routers:
   - `/api/v1/agents`: Agent registration, query, and execution dispatch.
   - `/api/v1/tasks`: Task status polling, claim status, and result retrieval.
   - `/api/v1/tools`: Tool registry queries and manual tool execution probes.
   - `/api/v1/audit`: Tenant-scoped audit trail querying.
2. Introduce Celery worker architecture:
   - Add `celery[redis]>=5.4.0` and `redis>=5.0.0` to `requirements.txt`.
   - Update `compose.yaml` to include Redis cache/broker service and a Celery worker service.
   - Implement `app/tasks/celery_app.py` with dedicated queues: `agent_dispatch`, `tool_execution`, and `maintenance_reconciliation`.

---

## Workstream 3: Track 3 — SDK, API Contracts & Consumer Integration

### 3.1 Current Implementation State
- Domain schemas exist in [app/tools/contracts.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/contracts.py) and [app/tools/schemas.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py).
- OpenAPI documentation is generated automatically by FastAPI for the 4 existing auth endpoints.

### 3.2 Identified Gaps

| Gap ID | Severity | Component | Description & Architectural Impact |
| :--- | :--- | :--- | :--- |
| **GAP-10** | **CRITICAL** | Repository | **Complete Absence of Client SDK:** No Python SDK, TypeScript client, or CLI exists for external consumers to interface with the platform. |
| **GAP-11** | **HIGH** | `app/main.py` | **No Streaming Output Support:** The platform lacks Server-Sent Events (SSE) or WebSocket streaming endpoints for real-time agent token generation and tool progress. |
| **GAP-12** | **MEDIUM** | `app/tools/schemas.py` | **No Public Agent Invocation Envelope:** The request/response contracts for submitting a multi-step agent task are not standardized for external callers. |

### 3.3 Technical Remediation Direction
1. Package a first-party Python client library: `agentops-client`:
   - Cryptographic signing helper using local private keys (`Ed25519` / `ES256`).
   - Synchronous and asynchronous clients (`httpx`).
   - Built-in SSE streaming listener for agent token streams.
2. Add an SSE streaming endpoint: `POST /api/v1/agents/{agent_id}/stream`.

---

## Workstream 4: Enterprise Security & Tenant Isolation

### 4.1 Current Implementation State
- PostgreSQL Row-Level Security (RLS) is fully defined on `audit_events` and enforced via `app.tenant_id`.
- Session factory in [app/db/session.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/db/session.py) provides `set_tenant_context()`.
- [app/security/authorization.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/authorization.py) defines `AuthorizationPolicy` enforcing permissions and approval grants.

### 4.2 Identified Gaps

| Gap ID | Severity | Component | Description & Architectural Impact |
| :--- | :--- | :--- | :--- |
| **GAP-13** | **HIGH** | `app/security/authorization.py` | **Process-Local Approval Tracking:** Line 78 uses an in-memory `set()` (`_consumed_approvals`) with a threading lock. In a distributed multi-worker deployment, approvals can be replayed across workers. |
| **GAP-14** | **HIGH** | `app/security/dependencies.py` | **Missing Session Cleanup in Exception Paths:** In certain exception branches of `get_current_agent`, tenant sessions must guarantee context purging to prevent thread-pool context contamination. |
| **GAP-15** | **MEDIUM** | `app/tools/executor.py` | **Egress Filtering Absence:** Tool handlers have unrestricted socket access; no egress proxy or URL allowlisting prevents Server-Side Request Forgery (SSRF) during tool execution. |

### 4.3 Technical Remediation Direction
1. Migrate `_consumed_approvals` from memory to an atomic distributed cache (Redis `SETNX` with TTL) or persistent database table.
2. Implement strict SSRF prevention in HTTP-based tool handlers, restricting destinations to validated enterprise allowlists.

---

## Workstream 5: Reliability, Idempotency & Failure Recovery

### 5.1 Current Implementation State
- SQL Contract `Revision 1.10` defines `fn_agent_claim_next_task` (`FOR UPDATE SKIP LOCKED`) and `fn_reconcile_stale_claims`.
- [app/tools/executor.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py) raises `AuditPersistenceFailureAfterExecution` if audit writes fail after side-effect execution.

### 5.2 Identified Gaps

| Gap ID | Severity | Component | Description & Architectural Impact |
| :--- | :--- | :--- | :--- |
| **GAP-16** | **CRITICAL** | Application Code | **Unwired Database Concurrency Functions:** `fn_agent_claim_next_task` and `fn_reconcile_stale_claims` exist in SQL but have zero callers in `app/`. No worker claims tasks or updates heartbeats. |
| **GAP-17** | **HIGH** | `app/tools/executor.py` | **No Idempotency Key Store:** While `ToolContract` has an `idempotent: bool` flag, `ToolExecutor` does not maintain an idempotency cache. Duplicate requests cause redundant executions. |
| **GAP-18** | **HIGH** | Maintenance | **No Heartbeat Daemon:** No background periodic task executes `fn_reconcile_stale_claims`, allowing crashed agent claims to linger as orphaned records. |

### 5.3 Technical Remediation Direction
1. Implement `WorkerTaskClaimer` in `app/agents/worker.py` that continuously polls `fn_agent_claim_next_task`.
2. Implement a Celery beat periodic task running every 60 seconds to execute `fn_reconcile_stale_claims(timeout_seconds=300)`.
3. Implement an idempotency interceptor in `ToolExecutor` storing `(execution_id, tool_name, args_hash)` in Redis with a 24-hour expiration.

---

## Workstream 6: End-to-End Enterprise Demonstration Workflow

### 6.1 Demonstration Scenario: Automated Incident Remediation Workflow
To demonstrate the full power of the AgentOps platform, the product must execute an end-to-end enterprise workflow exercising every layer of the architecture:

```mermaid
sequenceDiagram
    autonumber
    actor Operator as Enterprise Client (SDK)
    participant GW as FastAPI Gateway (/api/v1)
    participant SEC as Identity & Key Resolver
    participant Q as Redis Queue / Celery
    participant WRK as Agent Worker Runtime
    participant LLM as Multi-Model Router
    participant EXE as Tool Executor
    participant DB as PostgreSQL (RLS / Audit)

    Operator->>GW: 1. POST /api/v1/agents/incident-bot/dispatch (JWT Signed)
    GW->>SEC: 2. Verify Token & Resolve AgentIdentity under RLS
    SEC-->>GW: 3. Identity Verified & Permitted
    GW->>Q: 4. Enqueue Task (execution_id)
    GW-->>Operator: 5. 202 Accepted (Task ID & Stream URL)

    Q->>WRK: 6. Worker claims task via fn_agent_claim_next_task()
    WRK->>LLM: 7. Prompt Assembly & Planning (Reasoning Model)
    LLM-->>WRK: 8. Proposed Plan: Execute "kubernetes.get_pod_status"
    
    WRK->>EXE: 9. Invoke Tool (Low Risk)
    EXE->>DB: 10. Append Audit Event (execution_started)
    EXE-->>WRK: 11. Pod CrashLoopBackOff Detected
    
    WRK->>LLM: 12. Determine Action: Execute "deployment.restart" (High Risk)
    LLM-->>WRK: 13. High-Risk Action Selected
    WRK->>EXE: 14. Invoke Tool (requires_approval=True)
    EXE-->>WRK: 15. AuthorizationDenied (Approval Grant Required)
    
    WRK->>GW: 16. Publish Approval Request
    Operator->>GW: 17. Submit Signed ApprovalGrant
    GW->>WRK: 18. Forward VerifiedApprovalGrant
    
    WRK->>EXE: 19. Re-invoke with VerifiedApprovalGrant
    EXE->>DB: 20. Atomic Approval Consumption & Audit Succeeded
    EXE-->>WRK: 21. Deployment Restarted Successfully
    WRK->>DB: 22. Mark Task Completed & Update Heartbeat
    WRK-->>Operator: 23. Stream Completed: Incident Resolved
```

---

## Workstream 7: Prioritized Implementation Roadmap & Release Gates

The implementation of Phase 3 is structured into five sequential, test-driven phases:

```
┌────────────────────────────────────────────────────────────────────────┐
│                      PHASE 3 IMPLEMENTATION ROADMAP                    │
├────────────────────────────────────────────────────────────────────────┤
│ Phase 3.1: Core Agent Engine & LLM Provider Decoupling     [Weeks 1-2] │
│ Phase 3.2: FastAPI Gateway Expansion & RFC 7807 Errors     [Weeks 3-4] │
│ Phase 3.3: Distributed Task Queue & Worker Loop (Celery)   [Weeks 5-6] │
│ Phase 3.4: Distributed Security, Approvals & Idempotency   [Weeks 7-8] │
│ Phase 3.5: Client SDK, E2E Demonstration & Release         [Weeks 9-10]│
└────────────────────────────────────────────────────────────────────────┘
```

### 7.1 Detailed Phase Breakdown

#### Phase 3.1: Core Agent Engine & LLM Provider Decoupling
- **Deliverables:**
  - `app/agents/runtime.py`: `AgentRuntimeEngine`, `AgentState`, execution loop.
  - `app/llm/client.py`: Refactor to `MultiModelRouter` supporting async execution, streaming, and fallback.
  - Comprehensive unit test suite in `tests/agents/test_runtime.py`.
- **Quality Gate:** 100% unit test pass rate; zero import-time environment crashes.

#### Phase 3.2: FastAPI Gateway Expansion
- **Deliverables:**
  - `app/api/v1/agents.py`: Endpoints for dispatch, state inspection, and streaming.
  - `app/api/v1/tools.py`: Tool metadata queries and execution endpoints.
  - `app/api/v1/audit.py`: Tenant-isolated audit search endpoint.
  - RFC 7807 error handler middleware.
- **Quality Gate:** OpenAPI schema parity; integration tests covering all HTTP status codes.

#### Phase 3.3: Distributed Task Queue & Worker Engine
- **Deliverables:**
  - Add `celery` and `redis` to `requirements.txt` and `compose.yaml`.
  - `app/tasks/celery_app.py`: Task worker configuration and queues.
  - Wire worker to `fn_agent_claim_next_task` and Celery beat to `fn_reconcile_stale_claims`.
- **Quality Gate:** Concurrency stress test under simulated worker crashes verifying 0 orphaned tasks.

#### Phase 3.4: Distributed Security, Approvals & Idempotency
- **Deliverables:**
  - Redis-backed distributed atomic approval tracker.
  - Distributed idempotency key cache for tool executions.
  - Webhook HMAC signature generation and verification.
- **Quality Gate:** Adversarial replay attack tests fail-closed across multi-worker instances.

#### Phase 3.5: Client SDK & Release Verification
- **Deliverables:**
  - Standalone `agentops-client` Python SDK package.
  - End-to-end automated demonstration test executing the scenario in Workstream 6.
  - Production deployment Helm chart / Docker Compose production manifest.
- **Quality Gate:** Full live integration pass against Stage 5 PostgreSQL database contract.

---

## Technical Debt & Risk Matrix

| Risk / Debt | Impact | Probability | Mitigation Strategy |
| :--- | :--- | :--- | :--- |
| **Unsandboxed Tool Execution** | Critical | High | Implement containerized tool execution or microVMs in Phase 4. |
| **LLM Provider API Outages** | High | Medium | Multi-provider fallback in `MultiModelRouter` (OpenAI -> Anthropic -> Local). |
| **Distributed State Desynchronization** | High | Low | Single source of truth in PostgreSQL using `SKIP LOCKED` and ACID transactions. |
| **Transitive Dependency Drift** | Medium | Medium | Pin all transitive dependencies using `pip-tools` or `uv.lock`. |

---

## Conclusion & Next Steps

This assessment provides the technical blueprint for transforming the AgentOps platform from an isolated database contract into a production-grade, enterprise-ready multi-model agent platform.

All findings and gaps identified above are traceable directly to the codebase and require zero changes to the frozen Phase 2.5 baselines.

```
================================================================================
PHASE 3 ASSESSMENT COMPLETE — READY FOR ARCHITECTURAL REVIEW
FROZEN BASELINES (V3.4.10 / REVISION 1.10 / HEAD 881bcb83d7fa) PRESERVED
STAGE 5 LIVE EXECUTION REMAINS STRICTLY UNAUTHORIZED — HOLD
================================================================================
```

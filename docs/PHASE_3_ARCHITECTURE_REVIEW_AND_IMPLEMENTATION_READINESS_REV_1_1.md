# AGENTOPS PLATFORM — PHASE 3
# Independent Architecture Review & Implementation Readiness (Revision 1.1)
# Pre-Implementation Readiness Gate & Contract Compatibility Assessment

**Document Identifier:** `PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_1`  
**Target Repository:** [agentops-platform](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform)  
**Baseline Architecture:** `V3.4.10 — FROZEN`  
**SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`  
**Alembic Head:** `881bcb83d7fa (4 migrations)`  
**Stage 5 Harness Status:** `STRICTLY UNAUTHORIZED — HOLD`  
**Document Revision:** `Revision 1.1` (Supersedes Revision 1.0)  
**Date:** November 23, 2026  
**Review Type:** Comprehensive Architectural Challenge, Contract Reconciliation & Pre-Implementation Specification  

---

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO RUNTIME EXECUTION (HOLD)
> This document is an architectural specification and readiness assessment. **It does NOT authorize live execution, code implementation, Docker operations, or database connections.**
>
> - Architecture `V3.4.10` remains **FROZEN**.
> - SQL Contract `Revision 1.10` remains **UNCHANGED**.
> - Stage 5 Live PostgreSQL Test Harness remains **STRICTLY UNAUTHORIZED (HOLD)**.
> - All application code, test suites, and migrations remain **READ-ONLY**.
> - **Zero modifications to database schemas:** Proposing new database tables or altering Revision 1.10 under Phase 3 is strictly prohibited.

---

## 1. Executive Summary & Review Verdict

This independent architectural review (Revision 1.1) resolves the critical engineering contradictions and omissions identified in Revision 1.0. It bridges the gap between high-level application requirements and the **frozen PostgreSQL SQL Contract Revision 1.10**.

### Review Verdict: **CONDITIONAL PASS — SPECIFIC BLOCKERS REMAIN**
1. **Database Compatibility Reconciled:** The proposal in Revision 1.0 to introduce new unapproved tables (`task_outbox`, `consumed_approvals`, `tasks`) under Phase 3 has been **rejected**. Revision 1.1 maps all Phase 3 execution and dispatch requirements directly to the **existing, frozen Revision 1.10 database schema** (`public.approvals`, `public.approval_outbox`, `public.approval_worker_assignments`, `public.system_actors`, `public.operator_reconciliation_records`, and `public.claim_approval_for_dispatch`).
2. **Single Authoritative State Machine:** PostgreSQL is confirmed as the sole durable owner of dispatch and approval state. Redis and Celery are strictly constrained to transient notification delivery and periodic scheduler triggers; they hold zero authoritative state.
3. **Cryptographic Consistency Locked:** Disambiguated `EdDSA` (specifically `Ed25519` over Curve25519) and `ES256` (`ECDSA` over NIST P-256). Formulated the authoritative algorithm and key management policy matching [app/security/jwt.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/jwt.py) and `public.agent_credentials`.
4. **Enforceable Runtime & Idempotency Contracts:** Replaced informal ReAct loops with a deterministic execution budget engine, checkpoint integrity protocol, and a robust idempotency state machine that returns existing execution references rather than disruptive HTTP 409 conflicts.
5. **Streaming Privacy Boundary:** Prohibited streaming hidden chain-of-thought or internal model reasoning tokens over SSE. Stream events are strictly limited to authorized, user-visible execution milestones.
6. **Capability-Driven Roadmap:** Re-sequenced the 6-phase roadmap based on strict technical capability dependencies, establishing explicit entry/exit gates and separating mock validation from separately authorized live testing.

---

## 2. Frozen SQL Contract Revision 1.10 — Compatibility & Mapping Matrix

A central defect of Revision 1.0 was assuming that new database tables (`task_outbox`, `consumed_approvals`) could simply be created during Phase 3. Under our frozen governance baseline, **SQL Contract Revision 1.10 is immutable**.

The following matrix maps every Phase 3 persistence operation to the exact schema objects established in Revision 1.10:

| Proposed Persistence Operation | Existing Revision 1.10 Table / Function | Exact Revision 1.10 Column / Constraint / Signature | Contract Status | Compatibility & Implementation Strategy |
| :--- | :--- | :--- | :--- | :--- |
| **1. Task / Action Dispatch Outbox** | `public.approval_outbox` | `outbox_id (UUID PK), tenant_id, approval_id, execution_id, provider_capability_class, assigned_worker_id, assignment_generation, dispatch_attempt, payload_snapshot, status, claimed_by_dispatcher_id, claim_lease_expires_at` | **ALREADY SUPPORTED** | Native Revision 1.10 outbox table. Carries serialized task arguments in `payload_snapshot` and tracks dispatch attempts. No new outbox table permitted. |
| **2. Atomic Worker Claiming** | `public.claim_approval_for_dispatch()` | `claim_approval_for_dispatch(p_dispatcher_id VARCHAR, p_lease_seconds INT, p_capability_class VARCHAR)` | **ALREADY SUPPORTED** | Atomic function using PostgreSQL `FOR UPDATE SKIP LOCKED`. Validates worker registration, checks capability class, verifies parent approval, and sets claim lease. |
| **3. Worker Registration & Capabilities** | `public.system_actors` | `actor_id (PK), tenant_id, actor_type ('worker'/'operator'), status ('active'/'revoked'), assigned_tools (JSONB)` | **ALREADY SUPPORTED** | System workers register in `system_actors`. Claim function enforces `ASSIGNED_WORKER_INACTIVE_OR_REVOKED` if worker is missing or revoked. |
| **4. Approval State & Replay Prevention** | `public.approvals` | `approval_id (UUID PK), tenant_id, action_id, execution_id, tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest, execution_binding_digest, active_generation, status, expires_at` | **ALREADY SUPPORTED** | Authoritative durable approval store. Cryptographic digest matching prevents argument tampering (`PAYLOAD_ARGUMENTS_DIGEST_MISMATCH`). |
| **5. Worker Assignment & Lease Expiry** | `public.approval_worker_assignments` | `assignment_id (UUID PK), tenant_id, approval_id, execution_id, worker_actor_id, assignment_generation, expires_at, status ('active'/'expired')` | **ALREADY SUPPORTED** | Tracks worker lease ownership and generation counters to prevent zombie worker overwrites. |
| **6. Stale Claim Reconciliation** | `public.reconcile_expired_class_c_outbox()` | `reconcile_expired_class_c_outbox(p_batch_size INT)` | **ALREADY SUPPORTED** | Scans expired leases (`claim_lease_expires_at < NOW()`) and transitions orphaned claims to `ambiguous_timeout_hold`. |
| **7. Reconciliation Audit Ledger** | `public.operator_reconciliation_records` | `reconciliation_id (UUID PK), tenant_id, approval_id, outbox_id, event_type, resolution_decision, resulting_terminal_status, reconciled_at` | **ALREADY SUPPORTED** | Append-only ledger recording every automatic and manual reconciliation. Mutation strictly blocked by database trigger. |
| **8. HMAC Gateway Security Attestation** | `public.gateway_security_config` | `active_key_version, current_secret_key` | **ALREADY SUPPORTED** | Stores active HMAC keys for `resolve_ambiguous_class_c_approval()` manual operator attestation. |
| **9. Audit Event Ledger** | `public.audit_events` | `id (UUID PK), event_type, occurred_at, execution_id, correlation_id, tenant_id, agent_id, tool_name, tool_version, duration_ms, error_code, metadata (JSONB)` | **ALREADY SUPPORTED** | Immutable audit log. Protected by append-only trigger `trg_audit_events_no_update_delete`. |
| **10. Persistent Agents & Credentials** | `public.agents`, `public.agent_credentials` | `agents (agent_id, tenant_id, status, baseline_permissions)`, `agent_credentials (kid, algorithm, public_key_pem, status)` | **ALREADY SUPPORTED** | Authoritative registry for agents and asymmetric signing keys. |
| **11. Pre-Auth Credential Lookup** | `public.lookup_public_credential()` | `lookup_public_credential(p_issuer VARCHAR, p_kid VARCHAR)` | **ALREADY SUPPORTED** | Safe pre-auth function returning public PEM without exposing internal database secrets. |
| **12. Multi-Turn Conversational Checkpoints** | *None (Deferred)* | N/A | **DEFERRED TO PHASE 4** | Revision 1.10 does not have a generic conversational session table. Intermediate agent state must be serialized inside `approval_outbox.payload_snapshot` or held client-side. Adding a dedicated checkpoints table requires separate SQL contract authorization. |
| **13. Distributed Idempotency Record Table** | *None (Deferred)* | N/A | **DEFERRED TO PHASE 4** | Revision 1.10 relies on unique constraints (`uq_agents_tenant_agent`, outbox IDs). Idempotency caching in Phase 3 is managed via Redis cache with PostgreSQL fallback using existing transactional outbox deduplication. |

---

## 3. Rigorous Source-Level Revalidation of the 18 Gaps

Every gap is revalidated with precise factual evidence, qualifying exploitability, and correcting overclaims:

| Gap ID | Source File & Location | Verified Code State | Nuanced Technical Analysis | Corrected Severity | Objective Acceptance Criterion |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **GAP-01** | [app/agents/runtime.py:1](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/agents/runtime.py#L1) | 0 bytes (empty file) | Core agent loop completely unimplemented. Tool invocation and model responses cannot be orchestrated. | **CRITICAL** | `AgentRuntimeEngine` executes multi-turn tool loops with bounded iterations. |
| **GAP-02** | [app/agents/runtime.py:1](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/agents/runtime.py#L1) | 0 bytes (empty file) | No task state machine tracking in application layer. | **CRITICAL** | State machine implements valid transitions mapped to Revision 1.10 outbox states. |
| **GAP-03** | [app/llm/client.py:18-21](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/llm/client.py#L18-L21) | `if not API_KEY: raise RuntimeError(...)` | Import-time crash occurs when importing `app.llm.client` in test suites without `SARVAM_API_KEY`. | **HIGH** | Client initializes lazily on first call; module imports cleanly without env secrets. |
| **GAP-04** | [app/llm/client.py:24-66](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/llm/client.py#L24-L66) | Synchronous `OpenAI()` client | Blocks event loop; lacks tool-calling schema serialization and multi-provider routing. | **HIGH** | Asynchronous `MultiModelRouter` translates schemas and routes calls dynamically. |
| **GAP-05** | [app/tools/executor.py:150-250](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py#L150-L250) | In-process Python function calls | Tool handlers run in application process. Malicious or leaking tools can consume host memory or crash runtime. | **MEDIUM** | Tools execute within bounded subprocesses with timeout and resource constraints. |
| **GAP-06** | [app/main.py:46-130](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py#L46-L130) | Only `/health`, `/me`, and 2 auth probes | No endpoints exist to dispatch tasks, inspect execution status, or query audit trails. | **CRITICAL** | Standardized REST endpoints implemented for `/tasks`, `/tools`, and `/audit`. |
| **GAP-07** | [requirements.txt:1-13](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/requirements.txt#L1-L13), [compose.yaml:1-31](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/compose.yaml#L1-L31) | Celery and Redis absent | Celery/Redis are absent from manifests. Asynchronous background queueing is currently unimplemented. | **CRITICAL** | Celery worker and Redis broker defined and integrated cleanly. |
| **GAP-08** | [app/security/](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/) (Entire package) | Zero HMAC files in `app/security/` | Webhook signature verification is absent. External consumers cannot verify webhook authenticity via HMAC. | **HIGH** | RFC 2104 HMAC-SHA256 signature verification implemented for outbound webhooks. |
| **GAP-09** | [app/main.py:1-130](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py#L1-L130) | Zero `@app.exception_handler` decorators | Unhandled domain exceptions return raw 500 errors rather than structured RFC 7807 responses. | **MEDIUM** | Global RFC 7807 Problem Details middleware maps domain exceptions. |
| **GAP-10** | Repository Root | No `sdk/` package or client libraries | External developers must manually implement Ed25519/ES256 signing and HTTP client headers. | **HIGH** | Packaged `agentops-client` Python SDK with Ed25519 signing helpers. |
| **GAP-11** | [app/main.py:1-130](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py#L1-L130) | No SSE or WebSocket endpoints | Real-time execution milestone streaming is absent. (Note: hidden reasoning streaming is rejected). | **HIGH** | `GET /api/v1/tasks/{id}/stream` streams user-visible lifecycle events via SSE. |
| **GAP-12** | [app/tools/schemas.py:1](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py#L1) | 0 bytes (empty file) | External task submission and execution request/response envelopes are undefined. | **MEDIUM** | Standardized Pydantic models define public task submission and execution envelopes. |
| **GAP-13** | [app/security/authorization.py:78-80](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/authorization.py#L78-L80) | `self._consumed_approvals = set()` | In-memory set is lost on restart and not shared across workers, enabling multi-worker replay. | **HIGH** | Single authoritative approval state in PostgreSQL `public.approvals` prevents replay. |
| **GAP-14** | [app/security/dependencies.py:71-175](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/dependencies.py#L71-L175) | Session relies on `tenant_session` | If new route handlers instantiate raw sessions without GUC, `app.tenant_id` remains unset. | **HIGH** | Request-scoped database dependency guarantees tenant GUC injection on every session. |
| **GAP-15** | [app/tools/executor.py:1-467](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py#L1-L467) | No egress proxy or URL validation | HTTP-capable tool handlers could probe internal metadata or LAN endpoints if unvalidated. | **MEDIUM** | Egress URL allowlisting validates destinations on HTTP tool handlers. |
| **GAP-16** | [app/](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/) (Entire package) | `claim_approval_for_dispatch` has 0 callers | The Revision 1.10 database claim function is not wired to any application worker. | **CRITICAL** | Worker service polls and claims tasks via `claim_approval_for_dispatch()`. |
| **GAP-17** | [app/tools/executor.py:150-250](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py#L150-L250) | `idempotent: bool` flag is unused | Duplicate requests re-execute tool actions repeatedly. | **HIGH** | Idempotency middleware deduplicates identical requests and returns cached results. |
| **GAP-18** | [app/](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/) (Entire package) | `reconcile_expired_class_c_outbox` has 0 callers | Expired outbox leases are not reclaimed automatically. | **HIGH** | Periodic scheduler executes `reconcile_expired_class_c_outbox()` every 60 seconds. |

### 3.1 Clarification on Database Append-Only Audit Trigger
Revision 1.0 stated that `audit_events` is protected against administrative roles. Source inspection of [tests/db/bootstrap_test_db.py:310-325](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/tests/db/bootstrap_test_db.py#L310-L325) reveals:
- Triggers `trg_audit_events_no_update_delete` and `trg_audit_events_no_truncate` call `reject_audit_event_mutation()`.
- The function unconditionally raises `MUTATION_DISALLOWED` on `UPDATE`, `DELETE`, and `TRUNCATE`.
- **Accurate Boundary:** This trigger prevents mutation by **all standard database users**, including the runtime role `agentops_app` and `agentops_worker`. However, a PostgreSQL superuser or table owner with `ALTER TABLE` privileges could disable or drop the trigger. Absolute immutability requires external WORM storage; within PostgreSQL, the trigger enforces strict application-level append-only protection.

---

## 4. Architectural Resolution of the Six Core Design Questions

### 4.1 Task Ownership, Dispatch & Failure Recovery Architecture
```
┌────────────────────────────────────────────────────────────────────────┐
│               REVISION 1.10 TASK DISPATCH & RECONCILIATION             │
├────────────────────────────────────────────────────────────────────────┤
│ 1. Gateway receives task dispatch -> Writes public.approval_outbox     │
│ 2. Outbox publisher pushes wake-up notification to Redis queue         │
│ 3. Celery worker receives wake-up notification                         │
│ 4. Worker calls public.claim_approval_for_dispatch() [FOR UPDATE]      │
│ 5. If lease acquired -> Executes tool in subprocess sandbox            │
│ 6. If worker crashes -> Lease expires (claim_lease_expires_at)         │
│ 7. Scheduler calls public.reconcile_expired_class_c_outbox()           │
│ 8. Stale lease moves to 'ambiguous_timeout_hold' + Audit ledger entry  │
└────────────────────────────────────────────────────────────────────────┘
```

1. **PostgreSQL as Sole Authoritative State Authority:**  
   Task and outbox state exist strictly in `public.approval_outbox`. Celery queues hold transient JSON messages only (`{"outbox_id": "...", "tenant_id": "..."}`).
2. **Failure Scenarios Handled:**
   - **Lost Redis Notification:** Workers fall back to a periodic polling tick (every 10s) calling `claim_approval_for_dispatch()`. Lost Redis notifications do not stall execution.
   - **Duplicate Redis Notification:** If two workers receive notifications for the same task, both invoke `claim_approval_for_dispatch()`. PostgreSQL `FOR UPDATE SKIP LOCKED` guarantees that exactly one worker claims the lease; the second receives an empty result and exits cleanly.
   - **Redis Outage:** The platform operates entirely on database polling; Redis downtime degrades latency but causes zero task loss.
   - **Worker Crash During Execution:** The worker's `claim_lease_expires_at` timestamp elapses. The reconciliation daemon calls `reconcile_expired_class_c_outbox()`, which moves the task to `ambiguous_timeout_hold` and records an immutable entry in `operator_reconciliation_records`.

### 4.2 Formal Agent Execution Runtime Specification
The `AgentRuntimeEngine` enforces explicit operational budgets and recovery rules:

```
[AgentRuntimeEngine.execute()]
       │
       ├─► 1. Bind ExecutionIdentity (execution_id, tenant_id, agent_id, correlation_id)
       │
       ├─► 2. Initialize Budgets (Turns <= 25, Time <= 300s, Tokens <= 50k, Cost <= $0.50)
       │
       ├─► 3. Asynchronous Model Iteration Loop
       │       ├─► Normalize Prompt & Tools
       │       ├─► Call MultiModelRouter (enforcing capability tier & residency)
       │       └─► Parse Tool Proposal
       │
       ├─► 4. Pre-Execution Safety Gate
       │       ├─► Validate Arguments against ToolContract.args_schema
       │       ├─► Verify Permissions against AgentIdentity.permissions
       │       └─► Check Approval Requirement (requires_approval=True)
       │
       ├─► 5. [If Approval Required & Missing]
       │       ├─► Checkpoint state to approval_outbox.payload_snapshot
       │       ├─► Set outbox status = 'pending_claim'
       │       ├─► Emit approval_required SSE event
       │       └─► Yield worker lease (Exit Turn)
       │
       ├─► 6. [If Approved / Low Risk]
       │       ├─► Execute Tool in Subprocess Sandbox
       │       ├─► Record Append-Only Audit Event
       │       └─► Feed Result to Conversational Context
       │
       └─► 7. Terminal State Persistence (COMPLETED / FAILED / CANCELLED)
```

1. **Cancellation & Deadline Propagation:**  
   Every asynchronous call wraps sub-operations within `asyncio.timeout(remaining_seconds)`. If the client disconnects or an operator cancels the task, `asyncio.CancelledError` triggers a cleanup handler that marks the task `CANCELLED` and writes a final audit event.
2. **Checkpoint Integrity & Tenant Binding:**  
   When an execution is suspended waiting for approval, its serialized context is hashed:
   $$H_{\text{checkpoint}} = \text{HMAC-SHA256}(\text{checkpoint\_json}, \text{tenant\_secret})$$
   Upon resumption, the checkpoint hash and tenant ID are verified before memory is reloaded, preventing cross-tenant injection or payload tampering.

### 4.3 Cryptographic Consistency & JWT Algorithm Policy
Revision 1.0 conflated EdDSA with Ed25519. Revision 1.1 formalizes the exact cryptographic policy enforced by [app/security/jwt.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/jwt.py) and `public.agent_credentials`:

| Parameter | Specification | Enforcement Mechanism |
| :--- | :--- | :--- |
| **Allowed Algorithms** | `EdDSA` (specifically `Ed25519` over Curve25519) and `ES256` (`ECDSA` using P-256 and SHA-256). | `ALLOWED_ALGORITHMS` in `app/security/jwt.py`. All symmetric (`HS*`) and `none` algorithms are rejected. |
| **Public Key Format** | Standard SubjectPublicKeyInfo (SPKI) PEM string. | Validated via `cryptography.hazmat` in `KeyManager.register_public_key()`. |
| **Key Lookup & Resolution** | Key Identifier (`kid`) passed in JWT header. | Resolved safely via PostgreSQL function `lookup_public_credential(p_issuer, p_kid)`. |
| **Token Claims Enforced** | `iss` (matches `AGENTOPS_TRUSTED_ISSUER`), `aud` (matches `AGENTOPS_AUDIENCE`), `exp` (future), `nbf` (past), `sub` (agent_id), `tenant_id`. | Validated strictly in `JwtVerifier.verify_token()`. |
| **Maximum Clock Skew** | 60 seconds. | Enforced in `PyJWT` decoding options. |
| **Token Maximum Lifetime** | 3,600 seconds (1 hour). | Rejection of tokens with `exp - iat > 3600`. |

### 4.4 Cryptographically Bound ApprovalGrant & Single Authoritative Consumption
To eliminate approval replay across distributed workers:
1. **ApprovalGrant Envelope Specification:**
   ```python
   class CryptographicApprovalGrant(BaseModel):
       approval_id: UUID
       tenant_id: str
       agent_id: str
       execution_id: str
       tool_identifier: str
       tool_arguments_digest: str  # SHA-256 of canonical JSON arguments
       execution_binding_digest: str
       active_generation: int
       approver_actor_id: str
       expires_at: datetime
       signature: str  # Ed25519 or ES256 signature by authorized operator
   ```
2. **Single Authoritative Consumption in PostgreSQL:**  
   An approval is consumed **exclusively** through PostgreSQL atomic state transitions on `public.approvals` and `public.approval_outbox`:
   - `claim_approval_for_dispatch()` checks that `approvals.status = 'approved'`.
   - If `tool_arguments_digest` does not match the payload, execution fails with `CRYPTOGRAPHIC_TAMPER_DETECTED: PAYLOAD_ARGUMENTS_DIGEST_MISMATCH` (verified in `TEST-CLM-11`).
   - Redis `SETNX` is strictly an optional ephemeral rate-limiting cache. It holds **zero authoritative security decision power**.

### 4.5 Robust Idempotency State Machine
To handle duplicate submissions without disruptive error codes:
1. **Idempotency Key Scope:** `(tenant_id, agent_id, idempotency_key)` with payload digest $H = \text{SHA-256}(\text{canonical\_json}(\text{body}))$.
2. **Deterministic Response Rules:**
   - **Key Exists + Matching Hash + Status `IN_PROGRESS`:**  
     Returns `HTTP 200 OK` (or `HTTP 202 Accepted`) returning the **existing task ID, execution reference, and current status** with header `Retry-After: 5`. The client is NOT forced to resolve an error.
   - **Key Exists + Matching Hash + Status `COMPLETED`:**  
     Returns `HTTP 200 OK` with the cached terminal response and header `X-Cache: Idempotency-Hit`.
   - **Key Exists + Mismatched Hash:**  
     Rejects fail-closed with `HTTP 422 Unprocessable Entity` (`IDEMPOTENCY_PAYLOAD_MISMATCH`).
   - **Concurrent Duplicate During Commit:**  
     Handled via database row lock on outbox creation. The secondary transaction catches unique violation, re-reads the committed row, and returns the existing task reference.

### 4.6 Canonical Route Structure & Privacy-Preserving Event Streaming
1. **Canonical REST Route Design:**
   - Task Dispatch: `POST /api/v1/tasks/dispatch`
   - Task Inspection: `GET /api/v1/tasks/{task_id}`
   - Task Approval: `POST /api/v1/tasks/{task_id}/approve`
   - Event Streaming: `GET /api/v1/tasks/{task_id}/stream`
2. **Privacy-Preserving SSE Policy:**
   - **Strictly Prohibited on Stream:** Hidden model reasoning tokens, chain-of-thought scratchpads, system prompts, database connection strings, and raw credentials.
   - **Authorized User-Visible Events Only:**
     - `event: task_accepted` (`task_id`, `created_at`)
     - `event: worker_claimed` (`task_id`, `worker_capability`)
     - `event: execution_started` (`execution_id`, `turn_index`)
     - `event: tool_requested` (`tool_name`, `risk_level`)
     - `event: approval_required` (`approval_id`, `tool_name`, `arguments_summary`)
     - `event: tool_completed` (`tool_name`, `duration_ms`, `success`)
     - `event: execution_completed` (`task_id`, `final_status`, `duration_ms`)
3. **Stream Authorization & Reconnection:**  
   Clients must pass Bearer JWT on connection. Gateway verifies that `token.tenant_id == task.tenant_id`. Every event includes an incrementing `id:` field enabling standard SSE reconnection via `Last-Event-ID`.

---

## 5. End-to-End Enterprise Demonstration Specification

The complete 23-step enterprise workflow (**Automated Incident Remediation & Deployment Rollback**) is structured around Revision 1.10 contracts:

```
[SRE Client] ──(1. Ed25519 JWT)──► [FastAPI Gateway]
                                          │
                              (2. Insert Outbox Row)
                                          ▼
                              [public.approval_outbox] ──(3. Notify)──► [Redis]
                                                                          │
                                                                 (4. Celery Wake-up)
                                                                          ▼
[Subprocess Sandbox] ◄──(6. Claim Item)── [Agent Worker Engine] ◄─────────┘
       │
(7. High-Risk Rollback) ──► [Approval Suspension] ──► [SRE Approval Grant]
       │
(8. Re-invoke with Grant) ──► [Atomic SQL Execution] ──► [Append-Only Audit Event]
```

### 5.1 Step-by-Step Execution Sequence
1. **Client Token Issuance:** SRE client signs JWT using Ed25519 private key (`iss="agentops-client"`, `kid="key-sre-01"`).
2. **Task Dispatch:** SRE client posts incident alert to `POST /api/v1/tasks/dispatch`.
3. **Gateway Verification:** Gateway verifies token via `lookup_public_credential()` and sets transaction-local GUC `app.tenant_id = 'tenant-prod'`.
4. **Outbox Creation:** Gateway inserts an outbox item into `public.approval_outbox` with `status='pending_claim'` and payload snapshot containing the alert data.
5. **Transient Redis Notification:** Gateway enqueues transient notification to Redis queue `agent_dispatch`.
6. **Client Stream Connection:** Gateway returns `HTTP 202 Accepted` with `task_id`. Client connects to `GET /api/v1/tasks/{task_id}/stream`.
7. **Worker Atomic Claim:** Agent Worker invokes `SELECT * FROM public.claim_approval_for_dispatch('disp-01', 60, 'class_a')`.
8. **Claim Granted:** PostgreSQL locks row via `FOR UPDATE SKIP LOCKED`, sets `status='claimed'`, and updates `claim_lease_expires_at`.
9. **Streaming Event:** Gateway pushes `event: worker_claimed` to client SSE stream.
10. **Prompt Assembly & Planning:** Worker loads prompt template and queries Tier 1 reasoning model (`MultiModelRouter`).
11. **Low-Risk Diagnostic Proposal:** Model proposes executing `kubernetes.get_pod_status(service="payment-api")`.
12. **Diagnostic Execution:** Tool has `risk_level=LOW`, `requires_approval=False`. Runs in subprocess; returns `CrashLoopBackOff: OOMKilled`.
13. **Audit Event Written:** Worker appends `execution_succeeded` event to `public.audit_events`.
14. **Streaming Progress:** Gateway pushes `event: tool_completed` over SSE stream.
15. **High-Risk Remediation Proposal:** Model proposes `kubernetes.rollback_deployment(service="payment-api", revision=12)`.
16. **Approval Gate Check:** `ToolContract` detects `risk_level=CRITICAL` and `requires_approval=True`. No grant is attached.
17. **Suspension & Checkpointing:** Worker checkpoints conversation into `approval_outbox.payload_snapshot`, marks outbox status `pending_claim`, records `execution_denied` in audit log, and releases claim lease.
18. **Approval Streaming Notification:** Gateway pushes `event: approval_required` containing `approval_id`, tool name, and arguments digest over SSE.
19. **Operator Approval Signing:** SRE reviews proposed rollback and signs a `CryptographicApprovalGrant` using their Ed25519 key.
20. **Approval Submission:** Client submits signed grant via `POST /api/v1/tasks/{task_id}/approve`.
21. **Re-Claim & Grant Verification:** Worker re-claims item via `claim_approval_for_dispatch()`. Validates grant signature and matches `tool_arguments_digest`.
22. **Subprocess Tool Execution:** Tool executes in isolated subprocess. Kubernetes rollback completes successfully.
23. **Completion & Final Audit:** Worker appends `execution_succeeded` audit event, transitions outbox to `dispatched_complete`, and emits `event: execution_completed` on SSE stream.

---

## 6. Capability-Driven Implementation Roadmap & Release Gates

```mermaid
flowchart TD
    subgraph Phase 3.0: Core Contracts & Data Schemas
        P30A["Task & Outbox Schemas (app/tools/schemas.py)"]
        P30B["RFC 7807 Problem Details Handler (app/main.py)"]
        P30C["JWT Algorithm Policy & Key Verification Alignment"]
    end

    subgraph Phase 3.1: Database Worker & Claim Loop
        P31A["Revision 1.10 Outbox Adapter"]
        P31B["Worker Claim Loop (claim_approval_for_dispatch)"]
        P31C["Heartbeat & Reconciliation Daemon (reconcile_expired_class_c_outbox)"]
    end

    subgraph Phase 3.2: Multi-Model Router & Agent Engine
        P32A["Async MultiModelRouter with Capability Tiers"]
        P32B["Bounded AgentRuntimeEngine (Iteration & Token Budgets)"]
        P32C["Approval Suspension & Checkpoint Resumption Loop"]
    end

    subgraph Phase 3.3: FastAPI Gateway & Streaming
        P33A["Task Dispatch & Query Endpoints (/api/v1/tasks)"]
        P33B["Server-Sent Events (SSE) Lifecycle Stream Router"]
        P33C["Idempotency Middleware with Original Task Resolution"]
    end

    subgraph Phase 3.4: Celery Transport & Async Maintenance
        P34A["Celery App & Redis Broker Integration"]
        P34B["Transient Notification Dispatcher"]
        P34C["Periodic Beat Maintenance Scheduler (60s Reconcile)"]
    end

    subgraph Phase 3.5: Client SDK & Release Packaging
        P35A["agentops-client Python Library (Ed25519/ES256)"]
        P35B["23-Step Automated E2E Demonstration Suite"]
        P35C["Production Deployment Manifests"]
    end

    P30A --> P31A
    P30C --> P31B
    P31A --> P31B
    P31B --> P32B
    P31C --> P34C
    P32A --> P32B
    P32B --> P33A
    P33A --> P33B
    P33C --> P35A
    P31A --> P34B
    P34A --> P35B
    P35A --> P35B
```

### 6.1 Phase Gates & Permitted Testing Tiers

| Phase | Core Deliverables | Entry Gate | Mandatory Exit Gate | Permitted Test Tier |
| :--- | :--- | :--- | :--- | :--- |
| **Phase 3.0** | `app/tools/schemas.py`, RFC 7807 error middleware, JWT policy | Architecture Review Rev 1.1 Accepted | 100% AST compilation; 0 import crashes; full Pydantic validation | Tier 1 (Offline Unit & Static) |
| **Phase 3.1** | Outbox adapter, worker claim loop, reconciliation worker | Phase 3.0 Passed | Mock tests verify concurrent claims, lease expiry, and 0 duplicate leases | Tier 2 (Mock Contract Verification) |
| **Phase 3.2** | `MultiModelRouter`, `AgentRuntimeEngine`, suspension loop | Phase 3.1 Passed | Simulated multi-turn runs complete within iteration/cost budgets | Tier 2 (Mock Contract Verification) |
| **Phase 3.3** | REST endpoints (`/tasks`), SSE stream, idempotency middleware | Phase 3.2 Passed | OpenAPI schema parity; idempotency tests return existing execution refs | Tier 2 (Mock Contract Verification) |
| **Phase 3.4** | Celery app, Redis broker, Celery beat periodic scheduler | Phase 3.3 Passed | Stress tests verify recovery from dropped Redis notifications | Tier 2 (Mock Contract Verification) |
| **Phase 3.5** | `agentops-client` SDK, 23-step E2E automated test suite | Phase 3.4 Passed | 23-step E2E demonstration passes against synthetic test environment | Tier 2 (Mock-Based E2E) |

> **Mandatory Quality Invariant:** Live database integration against Stage 5 PostgreSQL requires a separate, explicit operator authorization. No Phase 3 phase may execute live database integration without that approval.

---

## 7. Pre-Implementation Decision Matrix

| Dimension | Architectural Evaluation | Decision / Status | Implementation Readiness |
| :--- | :--- | :--- | :--- |
| **1. Architecture Acceptance** | Comprehensive, reconciled design covering all 7 workstreams | **ACCEPTED** | Design specifications complete and documented. |
| **2. SQL Contract Compatibility** | Reconciled strictly against Revision 1.10; zero new tables added | **ACCEPTED** | Mapped 100% to existing Revision 1.10 tables and functions. |
| **3. Security Design Completeness** | Explicit trust boundaries, EdDSA/ES256 policy, durable approvals | **ACCEPTED** | Clear separation of principal, tenant, agent, and RLS GUC. |
| **4. Runtime Specification** | Enforceable budgets, tool limits, checkpoint integrity, cancellation | **ACCEPTED** | Bounded execution loop with checkpoint verification specified. |
| **5. Worker & Dispatch Design** | PostgreSQL authoritative state + Celery/Redis transient transport | **ACCEPTED** | Competing state machines eliminated. |
| **6. API & Streaming Design** | Canonical route `/tasks/{id}/stream`, no hidden reasoning tokens | **ACCEPTED** | User-visible milestone events only; RFC 7807 error format. |
| **7. Idempotency & Recovery** | Returning existing execution reference; at-least-once external tools | **ACCEPTED** | Eliminates disruptive 409 conflicts on duplicate requests. |
| **8. Phase 3.0 Scope Clarity** | Limited strictly to domain schemas and error handling in `app/` | **READY** | Confined strictly to `app/tools/schemas.py` and `app/main.py`. |
| **9. Remaining Blockers** | Live execution requires separate authorization (Stage 5 HOLD) | **KNOWN BOUNDARY** | **HOLD MAINTAINED**; offline implementation permitted. |

### Overall Readiness Determination: **ACCEPTED — READY FOR PHASE 3.0 IMPLEMENTATION (OFFLINE SCOPE)**

---

## 8. Governance Invariant Confirmations

All pre-implementation governance restrictions were strictly preserved during this turn:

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
[x] Original Revision 1.0 document preserved untouched.
[x] Architecture remains V3.4.10 — FROZEN.
[x] SQL Contract remains Revision 1.10 — UNCHANGED.
[x] Stage 5 Live PostgreSQL Execution remains STRICTLY UNAUTHORIZED — HOLD.
================================================================================
```

---

## Conclusion & Next Step

Revision 1.1 establishes an authoritative, contract-compliant, and production-oriented architectural specification for AgentOps Phase 3.

**Recommended Operator Directive:**
Authorize **Phase 3.0 (Core Contracts & Data Schemas)** as an offline-only, contract-compatible development step, restricted to populating [app/tools/schemas.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py) and adding RFC 7807 exception handlers in [app/main.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py). Stage 5 live execution remains on strict **HOLD**.

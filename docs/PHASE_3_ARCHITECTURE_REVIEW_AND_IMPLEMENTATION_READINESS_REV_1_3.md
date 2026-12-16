# AGENTOPS PLATFORM — PHASE 3
# Independent Architecture Review & Implementation Readiness (Revision 1.3)
# Scope Reconciliation, Contract Boundary Finalization & Phase 3.0 Specification

**Document Identifier:** `PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_3`  
**Target Repository:** [agentops-platform](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform)  
**Baseline Architecture:** `V3.4.10 — FROZEN`  
**SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`  
**Alembic Head:** `881bcb83d7fa (4 migrations)`  
**Stage 5 Harness Status:** `STRICTLY UNAUTHORIZED — HOLD`  
**Document Revision:** `Revision 1.3` (Supersedes Revision 1.2, Revision 1.1, and Revision 1.0)  
**Date:** November 23, 2026  
**Review Type:** Implementation Boundary Reconciliation, Relational Constraint Analysis & Contract Audit  

---

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> This document is an architectural specification and implementation-boundary audit. **It does NOT authorize code implementation, test execution, Docker container startup, database connections, or Git operations.**
>
> - Architecture `V3.4.10` remains **FROZEN**.
> - SQL Contract `Revision 1.10` remains **UNCHANGED**.
> - Stage 5 Live PostgreSQL Test Harness remains **STRICTLY UNAUTHORIZED (HOLD)**.
> - All application code, test suites, and migrations remain **READ-ONLY**.
> - **Zero database schema modifications:** No new tables, columns, or contract extensions under Phase 3.
> - **Principle of Semantic Integrity:** We do not silently redefine approval-dispatch tables to simulate a general-purpose agent task engine.

---

## 1. Executive Summary & Review Verdict

This document (Revision 1.3) reconciles the final architectural contradictions identified in Revision 1.2. It establishes a precise, unambiguous boundary between what can be specified and implemented in Phase 3.0, what belongs to broader application development, and what must remain deferred to a formal database schema evolution in Phase 4.

### Review Verdict: **CONDITIONAL PASS — SPECIFIC BLOCKERS REMAIN**
1. **Tier A Scope Contradiction Resolved:**  
   Phase 3.0 is strictly confined to two files: [app/tools/schemas.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py) (empty file to be populated with decoupled Pydantic domain models) and [app/main.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py) (adding standard RFC 7807 Problem Details exception handlers). All agent runtime engines, LLM clients, tool executors, and test suites are explicitly excluded from Phase 3.0.
2. **Relational Invariants of Execution Uniqueness Clarified:**  
   The audit replaces the informal claim of a "global cross-table constraint" with an exact relational proof: separate per-table unique constraints on `(tenant_id, execution_id)` across `public.approvals`, `public.approval_outbox`, and `public.approval_results`, combined with foreign key constraints `fk_outbox_composite` and `fk_results_composite`, enforce an immutable **1:1:1 relational invariant**. A single `execution_id` can represent only one atomic action, fundamentally precluding multi-turn agent sessions in these tables.
3. **Approval Lifecycle Semantics Proven:**  
   Source inspection proves that `create_approval()` inserts records with hardcoded status `'approved'` and outbox status `'pending_claim'`. The procedure acts as a worker dispatch mechanism for actions *already vetted* by the Gateway TCB. It does not implement a human review workflow or pause-and-resume capability. In fact, if an approval row has status `'pending'`, `claim_approval_for_dispatch()` actively fails with `PARENT_APPROVAL_NOT_APPROVED`.
4. **Contract Evidence Matrix Finalized:**  
   All 12 key database objects and stored procedures are mapped with exact line ranges, constraints, tests, supported use cases, unsupported use cases, and implementation consequences.
5. **Phase 3.0 Implementation Status:**  
   **NOT AUTHORIZED.** The specification is complete, but implementation awaits explicit operator directive.

---

## 2. Governance Baseline & Verification Invariants

All investigations and deliverables in this turn strictly adhere to the established governance constraints:

```
================================================================================
AGENTOPS GOVERNANCE INVARIANTS — PHASE 3 REVISION 1.3
================================================================================
[x] Architecture Baseline:           V3.4.10 — FROZEN
[x] SQL Contract Baseline:           Revision 1.10 — UNCHANGED
[x] Alembic Migration Head:          881bcb83d7fa (4 migrations preserved)
[x] Stage 5 Live PostgreSQL Harness: STRICTLY UNAUTHORIZED — HOLD
[x] Live Execution / Containers:     ZERO (No Docker, Postgres, Redis, or Celery)
[x] Application / Test Code:         ZERO modifications (100% read-only)
[x] Database Mutations:              ZERO (No SQL, DDL, DML, or migrations)
[x] Credential Access:               ZERO (No secrets generated or accessed)
[x] Git Operations:                  ZERO (No git status, commit, push, or branch)
[x] Document Integrity:              Rev 1.0, 1.1, and 1.2 preserved untouched
================================================================================
```

---

## 3. Resolution of Scope Contradictions: The Three-Tier Architecture Model

Revision 1.2 inadvertently conflated Phase 3.0's immediate scope with broader application-layer development. To eliminate ambiguity, all platform work is strictly categorized across three distinct architectural tiers:

```
┌────────────────────────────────────────────────────────────────────────┐
│ TIER 1: PHASE 3.0 PERMITTED IMPLEMENTATION SCOPE (Two Files Only)      │
├────────────────────────────────────────────────────────────────────────┤
│ • app/tools/schemas.py : Decoupled Pydantic domain & transport models  │
│ • app/main.py          : RFC 7807 Problem Details exception handlers   │
│ • Acceptance           : Static AST compilation & pure Pydantic tests  │
│ • DB / Network Impact  : ZERO (No database dependencies or adapters)   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
┌───────────────────────────────────▼────────────────────────────────────┐
│ TIER 2: FUTURE APPLICATION-LAYER RUNTIME (Phases 3.1 – 3.5)            │
├────────────────────────────────────────────────────────────────────────┤
│ • app/agents/runtime.py: Bounded ReAct agent loop (Turns <= 25)        │
│ • app/llm/client.py    : Lazy initialization & multi-provider routing  │
│ • app/tools/executor.py: Subprocess sandbox with timeout enforcement   │
│ • Client SDK & Tests   : agentops-client SDK & synthetic mock tests    │
│ • Persistence Model    : In-memory / ephemeral state & mock adapters   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │ (Requires Phase 4 Governance Approval)
┌───────────────────────────────────▼────────────────────────────────────┐
│ TIER 3: FUTURE DATABASE CONTRACT EVOLUTION (Phase 4 & Beyond)          │
├────────────────────────────────────────────────────────────────────────┤
│ • SQL Contract Rev 2.0 : Alembic migrations for public.tasks,          │
│                          public.task_checkpoints, idempotency_records  │
│ • Database Procedures  : claim_task_for_execution(), cancel_task()     │
│ • Stage 5 Live Harness : Separately authorized live PostgreSQL testing │
└────────────────────────────────────────────────────────────────────────┘
```

### 3.1 Definitive Phase 3.0 Scope Matrix

The following matrix governs Phase 3.0. No file outside this matrix may be touched:

| File / Component Path | Current State | Proposed Phase 3.0 Modification | Rationale / Role in Platform | Authorized in Phase 3.0? | Required Test Category | Dependencies | Explicit Exclusions & Prohibitions |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| [app/tools/schemas.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py) | Empty (0 bytes) | Populate with Pydantic v2 domain schemas: `ToolDefinition`, `ToolParameterSchema`, `ToolInvocationRequest`, `ToolInvocationResponse`, `TaskSubmissionRequest`, `TaskStatusResponse`. | Establishes standard public and internal contracts for tool declarations and task envelopes. | **YES (Upon Operator Approval)** | Tier 1 (Static AST & Pydantic validation) | None (Pure Python / Pydantic) | Must NOT import database models (`app.db.models`). Must NOT define fields assuming unsupported database columns. |
| [app/main.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py) | 130 lines (Has `/health`, `/me`, probes) | Add global `@app.exception_handler` decorators mapping validation, auth, and domain errors to standard RFC 7807 JSON responses. | Prevents raw 500 error leaks and standardizes error responses across API clients. | **YES (Upon Operator Approval)** | Tier 1 (Static AST & FastAPI TestClient) | `app/tools/schemas.py` | Must NOT add new API routes. Must NOT modify existing endpoints (`/health`, `/me`, auth probes). |
| [app/security/jwt.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/jwt.py) | 204 lines (Complete) | **None.** File is fully implemented with `EdDSA` and `ES256` verification. | Key and token verification engine. | **STRICTLY EXCLUDED** | None | None | **READ-ONLY.** Modification is strictly prohibited. |
| [app/agents/runtime.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/agents/runtime.py) | Empty (0 bytes) | **None.** Deferred to Phase 3.2. | Core ReAct agent execution engine. | **STRICTLY EXCLUDED** | None | Phase 3.0 | **READ-ONLY.** Must remain 0 bytes in Phase 3.0. |
| [app/llm/client.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/llm/client.py) | 66 lines (Sync client) | **None.** Deferred to Phase 3.2. | Model provider client. | **STRICTLY EXCLUDED** | None | Phase 3.0 | **READ-ONLY.** Unmodified. |
| [app/tools/executor.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/executor.py) | 467 lines | **None.** Deferred to Phase 3.2. | Tool execution sandbox. | **STRICTLY EXCLUDED** | None | Phase 3.0 | **READ-ONLY.** Unmodified. |
| [tests/](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/tests/) (All files) | Existing test suites | **None.** New unit tests for Phase 3.0 schemas will be authored in a dedicated offline test file only when authorized. | Regression and harness verification. | **STRICTLY EXCLUDED** | None | None | **READ-ONLY.** Existing test files and harness remain untouched. |

---

## 4. Rigorous Relational Analysis of Execution Uniqueness Constraints

Revision 1.2 casually referred to "a global cross-table constraint". Here we provide the precise relational analysis of the actual schema objects.

### 4.1 The Per-Table Constraints
In [docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md):

1. **Table `public.approvals` ([line 175](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L175)):**
   ```sql
   CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id)
   ```
   *Relational Effect:* For any given tenant, exactly **one** approval record can ever exist with a given `execution_id`.

2. **Table `public.approval_outbox` ([lines 199–203](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L199-L203)):**
   ```sql
   CONSTRAINT fk_outbox_composite FOREIGN KEY (tenant_id, approval_id)
       REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
   CONSTRAINT uq_outbox_approval UNIQUE (tenant_id, approval_id),
   CONSTRAINT uq_outbox_execution UNIQUE (tenant_id, execution_id)
   ```
   *Relational Effect:* An outbox entry cannot exist without a parent approval record (`fk_outbox_composite`). Furthermore, both `approval_id` and `execution_id` are individually unique in this table. This enforces a strict **1:1 bijection** between approval rows and outbox rows.

3. **Table `public.approval_results` ([lines 247–252](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L247-L252)):**
   ```sql
   CONSTRAINT fk_results_composite FOREIGN KEY (tenant_id, approval_id)
       REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
   CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id)
   ```
   *Relational Effect:* At most **one** result record can ever be ingested for a given `(tenant_id, execution_id)`.

4. **Table `public.approval_worker_assignments` ([line 226](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L226)):**
   ```sql
   CONSTRAINT uq_execution_generation UNIQUE (tenant_id, execution_id, assignment_generation)
   ```
   *Relational Effect:* Multiple assignments are permitted for an execution ID, but only if the monotonic counter `assignment_generation` is strictly incremented (e.g. upon lease expiration or worker fencing).

### 4.2 Cross-Table Relational Synthesis & Multi-Turn Impossibility
These separate constraints do not constitute a single multi-table index; rather, their relational composition enforces a rigid structural invariant:

$$\text{Execution ID} \overset{1:1}{\longleftrightarrow} \text{Approval Record} \overset{1:1}{\longleftrightarrow} \text{Outbox Dispatch} \overset{1:1}{\longleftrightarrow} \text{Terminal Result}$$

**Why this fundamentally prevents multi-turn agent sessions:**
- In an autonomous agent architecture, an execution session (represented by a persistent session/execution token) typically executes a sequence of turns:
  $$\text{Session} \to \text{Turn}_1 (\text{Tool}_A) \to \text{Turn}_2 (\text{Tool}_B) \to \text{Turn}_3 (\text{Final Synthesis})$$
- If the application attempts to use `execution_id` to represent the overall agent session:
  1. **Turn 1:** Tool A requires an approval. The application calls `create_approval(execution_id=E1, action_id=A1)`. The row is inserted into `public.approvals` and `public.approval_outbox`.
  2. **Turn 2:** Tool B requires an approval. The application calls `create_approval(execution_id=E1, action_id=A2)`.
  3. **Database Crash:** PostgreSQL immediately rejects the insertion with error `23505 (unique_violation: uq_approval_execution)`.
  4. Even if Tool B does not require human approval, attempting to enqueue an outbox item for Tool B under `E1` crashes with `23505 (unique_violation: uq_outbox_execution)`.
  5. Ingesting a second result under `E1` crashes with `23505 (unique_violation: uq_results_execution)`.

**Conclusion:**  
Under Revision 1.10, an `execution_id` is an **atomic action identifier**, strictly synonymous with a single tool invocation. It cannot represent an ongoing multi-turn agent execution session.

---

## 5. Revalidation of Approval Lifecycle Semantics

### 5.1 Source Evidence from `create_approval()`
The stored procedure `create_approval()` is defined in [docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md:529-813](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L529-L813). 

Source inspection of the actual SQL insertion ([lines 615–655](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L615-L655)) reveals:

```sql
INSERT INTO public.approvals (
    approval_id, tenant_id, action_id, execution_id,
    tool_identifier, tool_version, tool_contract_digest,
    tool_arguments_digest, execution_binding_digest,
    active_generation, status, created_at, updated_at, expires_at
) VALUES (
    v_new_approval_id, p_caller_tenant_id, p_action_id, p_execution_id,
    p_tool_identifier, p_tool_version, p_tool_contract_digest,
    p_tool_arguments_digest, p_execution_binding_digest,
    0, 'approved', v_created_at, v_created_at, p_expires_at
);

INSERT INTO public.approval_outbox (
    outbox_id, tenant_id, approval_id, execution_id,
    provider_capability_class, assigned_worker_id,
    assignment_generation, dispatch_attempt,
    claimed_by_dispatcher_id, claim_lease_expires_at,
    payload_snapshot, status, failure_reason,
    created_at, updated_at
) VALUES (
    v_new_outbox_id, p_caller_tenant_id, v_new_approval_id, p_execution_id,
    p_provider_capability_class, NULL,
    0, 0, NULL, NULL,
    p_payload_snapshot, 'pending_claim', NULL,
    v_created_at, v_created_at
);
```

### 5.2 The Function of `create_approval()`
1. **Initial Status is Always `'approved'`:**  
   `create_approval()` does **not** create a pending approval request for an operator to review. It inserts the approval with `status = 'approved'` and immediately enqueues the outbox item with `status = 'pending_claim'`.
2. **Gateway Attestation Requirement:**  
   The procedure requires `p_gateway_attestation_hmac` and verifies that the Gateway TCB has cryptographically verified affirmative authorization evidence *prior* to calling the database ([lines 550–575](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L550-L575)).
3. **No Interactive Pending/Review Workflow Exists:**  
   There is no stored procedure named `approve_approval()`, `reject_approval()`, or `submit_for_review()`. 
4. **Active Rejection of `'pending'` Approvals:**  
   If an approval row exists with `status = 'pending'`, the dispatch engine in `claim_approval_for_dispatch()` ([lines 1975–1985](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L1975-L1985)) explicitly halts dispatch:
   ```sql
   ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
       UPDATE public.approval_outbox
       SET status = 'failed',
           failure_reason = 'PARENT_APPROVAL_NOT_APPROVED: Status is ' || v_approval.status
   ```
   (Verified in `TEST-CLM-07`, [tests/db/test_claim_and_reconciliation.py:165-179](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/tests/db/test_claim_and_reconciliation.py#L165-L179)).

### 5.3 Architectural Distinction
- **What Revision 1.10 Implements:** An audited, tamper-proof **dispatch-and-execution pipeline for pre-authorized actions**.
- **What It Does NOT Implement:** An interactive, stateful **human approval review loop** or an agent execution suspend-and-resume workflow.

---

## 6. Final SQL Contract Revision 1.10 Compatibility & Boundary Matrix

The following evidence matrix covers all 12 primary database schema objects and stored procedures in the frozen contract:

| # | Database Object / Routine | Exact Contract Location | Constraint / Signature / Mechanism | Existing Test Coverage | Supported Use Case | Unsupported Use Case | Concrete Implementation Consequence |
| :- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | `public.approvals` | Contract lines 156–177 | `CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id)` | `TEST-CLM-01`, `TEST-CLM-07`, `TEST-CLM-11` | Durable audit and integrity record for a single, pre-approved action. | Multi-action or multi-turn agent execution sessions; pending approval queues. | Cannot store multiple tool steps under one execution; cannot represent interactive review. |
| **2** | `public.approval_outbox` | Contract lines 180–204 | `CONSTRAINT fk_outbox_composite`, `CONSTRAINT uq_outbox_execution UNIQUE` | `TEST-CLM-01` to `TEST-CLM-12` | Dispatch queue for pre-approved tool actions waiting for worker claiming. | Autonomous / unvetted agent task queuing; mutable checkpoint storage. | Task claiming strictly requires pre-existing parent approval row; cannot mutate payload. |
| **3** | `public.approval_worker_assignments` | Contract lines 207–227 | `CONSTRAINT uq_execution_generation UNIQUE (tenant_id, execution_id, assignment_generation)` | `TEST-CLM-01`, `TEST-CLM-08`, `TEST-REC-01` | Tracking worker lease ownership and generation fences for active tool claims. | General worker heartbeat tracking; dynamic lease extension. | Workers cannot voluntarily renew or release leases; fenced on timeout. |
| **4** | `public.approval_results` | Contract lines 230–257 | `CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id)` | `TEST-CLM-12`, `TEST-REC-01` | Cryptographically signed (`worker_signature_hex`) record of single tool result. | Multi-turn intermediate step logging; final agent conversation synthesis. | Can store exactly one result per execution; second tool result causes unique violation. |
| **5** | `public.system_actors` | Contract lines 141–153 | `actor_type IN ('scheduler', 'worker', 'operator')`, `assigned_tools TEXT[]` | `TEST-CLM-03`, `TEST-CLM-04` | Registering system infrastructure actors, capabilities, and tool whitelists. | Registering autonomous user-facing agents or end-user identity principals. | Agents are not system actors; cannot use `system_actors` for agent identities. |
| **6** | `public.operator_reconciliation_records` | Contract lines 260–292 | Append-only trigger `trg_reconciliation_append_only` (ERRCODE 42501) | `TEST-REC-05`, `TEST-REC-08` | Immutable audit ledger recording automatic or manual Class C timeout resolutions. | Mutable task error recovery; non-Class-C error logging. | Fully append-only; zero updates or deletions permitted. |
| **7** | `public.gateway_security_config` | Contract lines 115–124 | `config_key NOT LIKE 'gateway_hmac_secret:%' OR (config_value ~ '^[0-9a-fA-F]{64}$')` | `TEST-REC-08` | Storing system-scoped Gateway HMAC secret keys for Gateway attestation nonces. | Storing per-tenant encryption secrets or agent API keys. | System-level only; holds no tenant-specific secrets. |
| **8** | `public.audit_events` | Migration `6df26d689931`, `820852a2184e` | Append-only trigger `trg_audit_events_no_update_delete` | Migration tests | Immutable logging of security, auth, and tool execution audit milestones. | Stateful task querying; task status polling. | Read/insert only; cannot be modified or purged by application. |
| **9** | `claim_approval_for_dispatch()` | Contract lines 1817–2086 | `FOR UPDATE SKIP LOCKED`; checks capability, parent approval status, arguments digest | `TEST-CLM-01` to `TEST-CLM-12` | Atomic claiming of approved Class A/B/C actions by registered workers. | Claiming general-purpose agent tasks; claiming unapproved or low-risk actions. | Candidates with `status != 'approved'` are rejected with `PARENT_APPROVAL_NOT_APPROVED`. |
| **10** | `reconcile_expired_class_c_outbox()` | Contract lines 1388–1559 | Scans `provider_capability_class = 'class_c'` with `claim_lease_expires_at < clock_timestamp()` | `TEST-REC-01` to `TEST-REC-04` | Moving timed-out Class C tool dispatches to `ambiguous_timeout_hold`. | Reconciling Class A, Class B, or general agent worker crashes. | Any non-Class-C action that crashes is ignored by this reconciliation daemon. |
| **11** | `create_approval()` | Contract lines 529–813 | Requires Gateway HMAC attestation; inserts approval (`approved`) and outbox (`pending_claim`) | `TEST-CLM-01`, `TEST-CLM-11` | Gateway ingestion of affirmative authorization decisions for tool actions. | Submitting new conversational tasks; creating pending human approvals. | Cannot be called without Gateway HMAC secret; cannot create pending reviews. |
| **12** | `ingest_approval_result()` | Contract lines 1068–1385 | Validates worker signature, generation, and active lease; updates outbox and approval | `TEST-CLM-12` | Ingesting successful or failed execution results of pre-approved tool actions. | Recording multi-turn conversational answers or synthesis. | Terminal single-action completion only; terminates the outbox row. |

---

## 7. Exact Phase 3.0 Deliverable Specification (Two Files Only)

Phase 3.0 is strictly defined as an **offline domain-modeling and error-handling contract specification**. It does NOT deliver an operational runtime engine.

### 7.1 Deliverable 1: `app/tools/schemas.py`
- **File Current State:** Exactly 0 bytes (empty).
- **Target Implementation:** Populate with pure Pydantic v2 domain schemas establishing standard transport envelopes:
  1. `ToolDefinition`: Tool name, semantic version, description, risk level (`LOW`, `MEDIUM`, `HIGH`, `CRITICAL`), and JSON parameter schema.
  2. `ToolInvocationRequest`: `execution_id` (UUID), `tool_name` (str), `arguments` (Dict[str, Any]).
  3. `ToolInvocationResponse`: `execution_id` (UUID), `tool_name` (str), `status` (`SUCCESS`, `FAILED`, `DENIED`), `output` (Optional[Any]), `error` (Optional[str]), `duration_ms` (int).
  4. `TaskSubmissionRequest`: Client task payload containing `prompt` (str), `agent_id` (str), `parameters` (Dict[str, Any]).
  5. `TaskSubmissionResponse`: `task_id` (UUID), `status` (str), `created_at` (datetime).
  6. `TaskStatusResponse`: `task_id` (UUID), `status` (str), `result` (Optional[Dict[str, Any]]), `error` (Optional[str]), `created_at` (datetime), `updated_at` (datetime).
- **Independence Invariant:** This file must **NOT** import `SQLAlchemy`, `app.db.models`, or database sessions. It defines decoupled transport and domain representations.

### 7.2 Deliverable 2: `app/main.py`
- **File Current State:** 130 lines, contains `/health`, `/me`, and two auth probe endpoints.
- **Target Implementation:** Add standard RFC 7807 Problem Details exception handlers via `@app.exception_handler`:
  1. `RequestValidationError`: Returns `HTTP 422 Unprocessable Entity` with Content-Type `application/problem+json`, including field-level validation errors.
  2. `AuthenticationError` (from `app.security.jwt`): Returns `HTTP 401 Unauthorized` with Content-Type `application/problem+json`.
  3. `PermissionError`: Returns `HTTP 403 Forbidden` with Content-Type `application/problem+json`.
  4. `Exception` (catch-all): Returns `HTTP 500 Internal Server Error` with Content-Type `application/problem+json`, omitting internal tracebacks to prevent information leakage.
- **Constraint Invariant:** Zero modifications to existing routes (`/health`, `/me`, `/auth/probe-agent`, `/auth/probe-tenant`). Zero new route endpoints added.

---

## 8. Realistic Phase 3.0 Acceptance Criteria & Verification Boundaries

To prevent false claims of completion, Phase 3.0 acceptance criteria are strictly bounded to the authorized two-file scope:

### 8.1 What Phase 3.0 Delivers
- Syntactically valid Pydantic domain models for tool definitions and task envelopes.
- Deterministic, RFC 7807-compliant error responses across the FastAPI application.

### 8.2 What Phase 3.0 Does NOT Deliver
- Phase 3.0 does **NOT** deliver an operational agent runtime engine.
- Phase 3.0 does **NOT** execute tasks, route LLM prompts, or invoke tools.
- Phase 3.0 does **NOT** connect to PostgreSQL, Redis, or Celery.

### 8.3 Exact Testable Acceptance Gates (Offline Tier 1 Only)

| Acceptance Gate | Verification Method | Pass Criteria | Scope Boundaries & Exclusions |
| :--- | :--- | :--- | :--- |
| **Gate 1: Static AST Compilation** | `python -m py_compile app/tools/schemas.py app/main.py` | Exit code 0; zero syntax errors. | Strictly checks the two modified files. |
| **Gate 2: Pydantic Schema Validation** | Dedicated offline test script instantiating schemas with valid and invalid data. | Valid inputs pass; invalid inputs raise `pydantic.ValidationError`. | Pure in-memory unit tests; zero database or network access. |
| **Gate 3: RFC 7807 Error Responses** | FastAPI `TestClient(app)` triggering validation, auth, and unhandled errors. | All error responses return header `Content-Type: application/problem+json` with standard RFC 7807 fields (`type`, `title`, `status`, `detail`). | Tests execute via in-memory ASGI client; no live server started. |
| **Gate 4: Application Route Compatibility** | FastAPI `TestClient(app)` executing `GET /health` and `GET /me`. | Existing endpoints return exact previous status codes and schemas. | Verifies zero regression on existing endpoints. |
| **Gate 5: Bounded Import Smoke Test** | Python script importing specific authorized modules: `import app.main; import app.tools.schemas; import app.security.jwt`. | Clean import; zero exceptions raised. | **Explicit Exclusion:** `app.llm.client` is excluded (known to crash without `SARVAM_API_KEY`). `app.agents.runtime` is excluded (empty file). |

---

## 9. Preservation of Future Architectural Limitations

The following capabilities remain **UNSUPPORTED** under SQL Contract Revision 1.10 and are formally acknowledged as future evolution items:

1. **General-Purpose Durable Task Ownership & Lifecycle:** Unsupported. Requires dedicated `public.tasks` table in Phase 4.
2. **Multi-Turn Execution Persistence:** Unsupported. Relational uniqueness constraints (`uq_approval_execution`, `uq_outbox_execution`, `uq_results_execution`) limit execution IDs to single atomic actions.
3. **Durable Agent-Task Idempotency:** Unsupported. Revision 1.10 contains zero columns or constraints for `(tenant_id, agent_id, idempotency_key)`.
4. **Mutable Durable Execution Checkpoints:** Unsupported. `payload_snapshot` is immutable; digest checks actively block modification.
5. **In-Flight Task Cancellation:** Unsupported. No cancellation stored procedure exists.
6. **General-Purpose Worker Lease Renewal & Release:** Unsupported. `renew_lease()` and `release_claim()` procedures do not exist.
7. **General-Purpose Worker Crash Recovery:** Unsupported. Stale lease reclamation exists only for `class_c` actions.
8. **Autonomous Low-Risk Task Dispatch:** Unsupported. `claim_approval_for_dispatch()` strictly requires parent approval status `'approved'`.

**Mandatory Rule:** These limitations must not be bypassed by monkey-patching or misusing approval-dispatch tables. Full support requires a formal SQL Contract Revision 2.0 with Alembic migrations, subject to separate operator authorization.

---

## 10. Final Decision & Status Determination

### Categorized Status:
- **Database Semantic Audit:** **ACCEPTED** as a documentation finding, based on source evidence.
- **Phase 3.0 Scope:** **DEFINED AND ISOLATED** (restricted strictly to `app/tools/schemas.py` and `app/main.py`).
- **Phase 3.0 Implementation Authorization:** **WITHHELD — PENDING EXPLICIT OPERATOR DIRECTIVE**.
- **Phase 4 Database Contract Evolution:** **DEFERRED**.
- **Stage 5 Live PostgreSQL Test Harness:** **STRICTLY UNAUTHORIZED — HOLD**.

### Final Verdict: **CONDITIONAL PASS — SPECIFIC BLOCKERS REMAIN**
No code has been modified. No Docker containers or databases have been accessed. No Git commands were run.

```
================================================================================
FINAL VERIFICATION CONFIRMATION (READ-ONLY HASH CHECK)
================================================================================
[x] tests/run_test_harness.py       : 05597103dcafdd370d0be06bc1fb7d4468c81f23b945670465cc9daf2859f404 (UNCHANGED)
[x] tests/docker-compose.test.yml   : 38b5095f34cf8ba7d782707b1856cf2e8ffff6d893b1527e35f5b3e11775db30 (UNCHANGED)
[x] tests/db/bootstrap_test_db.py   : 947351e7aabc1ebf001e1df660434ad8033ae3324aa99c50133e97832e29a7ad (UNCHANGED)
[x] app/agents/runtime.py           : e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 (0 bytes, UNTOUCHED)
[x] app/tools/schemas.py            : e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 (0 bytes, UNTOUCHED)
[x] app/main.py                     : 57ea906d8a61c76b67e4b13ae0a1476bad9cb5a29e1b975a78f9ddc013989c1c (130 lines, UNTOUCHED)
[x] docs/PHASE_3_PRODUCT_GAP_...    : 689f5b7a05830b3b5f27e03c46a9cba1ad180abd0ddfe4754ebe6e6bbf9bb066 (UNCHANGED)
[x] docs/PHASE_3_ARCHITECTURE_REV_1 : 16efd80f2bca5c017b4279330471ca4309ac2fa518733153c1da62d78a0e336f (UNCHANGED)
[x] docs/PHASE_3_ARCHITECTURE_REV1_1: 44a160538d475cac718f9d7635a17ffd12f7bff3b2fc97ec57696002e0ceee1a (UNCHANGED)
[x] docs/PHASE_3_ARCHITECTURE_REV1_2: d5c3869e2082328410a0d4329db80c14dc27866c6fa4d14189a08dd5d5042805 (UNCHANGED)
[x] docs/PHASE_3_ARCHITECTURE_REV1_3: Created on disk; pending delivery
[x] Zero Git commands executed; zero database connections opened.
================================================================================
```

---

## Conclusion & Operator Decision Point

Revision 1.3 establishes complete clarity:
- **Resolved Inconsistencies:** The Tier A scope contradiction is eliminated. Execution uniqueness is proven via exact relational constraints. Approval lifecycle semantics are verified against source code. Acceptance criteria are bounded strictly to the two-file scope.
- **Unresolved Database Limitations:** Multi-turn task sessions, durable idempotency, cancellation, and mutable checkpoints are confirmed unsupported by Revision 1.10 and deferred to Phase 4.

**Exact Decision Required from Operator:**  
Does the operator approve authorizing the implementation of **Phase 3.0 strictly within the two-file boundary** ([app/tools/schemas.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py) and [app/main.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py)) under offline Tier 1 validation, keeping Stage 5 and all database evolution on strict **HOLD**?

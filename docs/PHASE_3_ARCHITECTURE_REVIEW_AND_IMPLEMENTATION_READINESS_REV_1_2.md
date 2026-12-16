# AGENTOPS PLATFORM — PHASE 3
# Independent Architecture Review & Implementation Readiness (Revision 1.2)
# Critical Database Semantic Compatibility Audit & Contract Boundary Analysis

**Document Identifier:** `PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_2`  
**Target Repository:** [agentops-platform](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform)  
**Baseline Architecture:** `V3.4.10 — FROZEN`  
**SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`  
**Alembic Head:** `881bcb83d7fa (4 migrations)`  
**Stage 5 Harness Status:** `STRICTLY UNAUTHORIZED — HOLD`  
**Document Revision:** `Revision 1.2` (Supersedes Revision 1.1 & Revision 1.0)  
**Date:** November 23, 2026  
**Review Type:** Deep Semantic Verification, Database Capability Audit & Boundary Reconciliation  

---

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> This document is an architectural audit and pre-implementation readiness specification. **It does NOT authorize live execution, code implementation, Docker operations, or database connections.**
>
> - Architecture `V3.4.10` remains **FROZEN**.
> - SQL Contract `Revision 1.10` remains **UNCHANGED**.
> - Stage 5 Live PostgreSQL Test Harness remains **STRICTLY UNAUTHORIZED (HOLD)**.
> - All application code, test suites, and migrations remain **READ-ONLY**.
> - **Zero database schema modifications:** Creating new tables, altering columns, or redefining stored procedures under Phase 3 is strictly prohibited.
> - **Principle of Semantic Honesty:** We must not force the product architecture to fit an existing database contract by silently redefining what that database contract means.

---

## 1. Executive Summary & Review Verdict

This independent architectural review (Revision 1.2) executes a rigorous, evidence-based audit of the frozen PostgreSQL SQL Contract Revision 1.10. It resolves the fundamental architectural challenge raised against Revision 1.1:

> **The Core Architectural Challenge:** Revision 1.1 treated a specialized approval-dispatch database workflow as though it were a general-purpose agent task execution, scheduling, and checkpointing system.

### Review Verdict: **CONDITIONAL PASS — SPECIFIC BLOCKERS REMAIN**
1. **Approval Dispatch Is NOT General-Purpose Agent Execution:**  
   Detailed source inspection of the 8 tables and 13 stored procedures in Revision 1.10 proves that the existing database objects were engineered exclusively for human-in-the-loop approval dispatching of high-risk actions. They cannot safely serve as a general-purpose agent execution engine, multi-turn task manager, or conversational checkpoint store.
2. **Phase 3.0 Implementation Authorization Withheld:**  
   Phase 3.0 development cannot proceed under the assumption that `public.approval_outbox` will back general-purpose agent tasks. Pydantic schemas in `app/tools/schemas.py` must be defined strictly as decoupled client/transport contracts, and must not encode unsupported database assumptions.
3. **Immutability of `payload_snapshot` Proven:**  
   Source analysis confirms that `approval_outbox.payload_snapshot` is an immutable snapshot of tool arguments cryptographically bound to an approval digest. It cannot be updated, evolved across turns, or used as a conversational checkpoint without breaking database tamper verification (`PAYLOAD_ARGUMENTS_DIGEST_MISMATCH`).
4. **Durable Idempotency and Tenant Secrets Unresolved:**  
   The frozen database schema contains zero columns or constraints for `(tenant_id, agent_id, idempotency_key)`, and zero storage or management for tenant-specific HMAC secrets. These capabilities are formally classified as **BLOCKED BY FROZEN CONTRACT** and deferred to a dedicated schema revision in Phase 4.
5. **Phase 3.0 Scope Formally Corrected:**  
   The permitted implementation boundary is restricted strictly to `app/tools/schemas.py` (decoupled Pydantic envelopes) and `app/main.py` (RFC 7807 error handlers). Modification of `app/security/jwt.py` is explicitly excluded.

---

## 2. Governance Baseline & Verification Invariants

All investigations and deliverables in this turn strictly adhere to the established governance constraints:

```
================================================================================
AGENTOPS GOVERNANCE INVARIANTS — PHASE 3 REVISION 1.2
================================================================================
[x] Architecture Baseline:           V3.4.10 — FROZEN
[x] SQL Contract Baseline:           Revision 1.10 — UNCHANGED
[x] Alembic Migration Head:          881bcb83d7fa (4 migrations)
[x] Stage 5 Live PostgreSQL Harness: STRICTLY UNAUTHORIZED — HOLD
[x] Live Execution / Containers:     ZERO (No Docker, Postgres, Redis, or Celery)
[x] Application / Test Modifications: ZERO (All source files remain read-only)
[x] Database Mutations:              ZERO (No SQL, DDL, DML, or migrations)
[x] Credential Access:               ZERO (No secrets generated or retrieved)
[x] Git Operations:                  ZERO (No commits, pushes, or branch switches)
[x] Artifact Handling:               Preserved Rev 1.0 & Rev 1.1; created Rev 1.2 only
================================================================================
```

---

## 3. Critical Database Semantic Compatibility Audit: Approval Dispatch vs General-Purpose Task Execution

### 3.1 Overview of Frozen Revision 1.10 Schema Objects
The complete database inventory established by Revision 1.10 ([docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L45-L250)) consists of exactly 8 tables and 13 stored procedures/functions:

- **System Tables:** `gateway_security_config`, `gateway_attestation_audit_records`.
- **Tenant Tables:** `system_actors`, `approvals`, `approval_outbox`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`.
- **Alembic Base Tables:** `audit_events`, `agents`, `agent_credentials`, `alembic_version`.
- **Stored Procedures:** `create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `claim_approval_for_dispatch`, `reconcile_expired_class_c_outbox`, `resolve_ambiguous_class_c_approval`, `cleanup_expired_gateway_audit_records`, `constant_time_bytes_equal`, `encode_length_prefixed_bytes`, `enforce_append_only_reconciliation`, `verify_schema_drift`, `lookup_public_credential`, `reject_audit_event_mutation`.

All direct table DML (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) is revoked from application roles (`agentops_runtime`, `agentops_worker`, `agentops_dispatcher`, `agentops_scheduler`) via lines 140–165 of the SQL Contract. Applications interact with the database **exclusively** through these stored procedures.

---

### 3.2 Evaluation of the Ten Core AgentOps Execution Capabilities

| # | Capability | Evaluated DB Objects | Contract Analysis & Source Evidence | Classification |
| :- | :--- | :--- | :--- | :--- |
| **1** | **General-Purpose Agent Task Submission** | `public.approval_outbox`, `public.approvals`, `create_approval()` | `create_approval()` ([lines 640–730](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L640-L730)) requires `p_tool_identifier`, `p_tool_version`, `p_tool_contract_digest`, `p_tool_arguments_digest`, `p_execution_binding_digest`, and a Gateway HMAC attestation. It requires that affirmative approval evidence ('APPROVED') already exists. `approval_outbox` enforces foreign key `fk_outbox_composite` referencing `public.approvals`. It cannot receive arbitrary prompt submissions, instructions, or unvetted tasks. | **NOT SUPPORTED** |
| **2** | **General-Purpose Task Ownership & Lifecycle** | `public.approvals`, `public.approval_outbox` | Constraints `chk_approval_status` and `chk_outbox_status` ([lines 150–210](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L150-L210)) enforce approval states (`pending_claim`, `claimed`, `dispatched`, `completed`, `failed`, `ambiguous_timeout_hold`). There are no states for agent planning, reasoning, or tool evaluation. Unique constraint `uq_outbox_execution UNIQUE (tenant_id, execution_id)` restricts an execution to a single action. | **NOT SUPPORTED** |
| **3** | **Multiple Execution Turns** | `public.approvals`, `public.approval_outbox`, `public.approval_results` | `uq_approval_execution`, `uq_outbox_execution`, and `uq_results_execution` each enforce strict `UNIQUE (tenant_id, execution_id)`. A single `execution_id` can never have more than one approval, outbox row, or result row. Multi-turn agent loops under a shared execution identity are strictly rejected by database uniqueness violations. | **NOT SUPPORTED** |
| **4** | **Tool Execution & Results** | `public.approval_worker_assignments`, `public.approval_results`, `ingest_approval_result()` | Fully supported for pre-approved tool actions: worker claim lease is checked, and result is ingested via `ingest_approval_result()` ([lines 1200–1350](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L1200-L1350)) with Ed25519 worker signature (`worker_signature_hex`). However, autonomous in-process execution of low-risk tools without pre-existing approvals is unsupported by the stored procedures. | **PARTIALLY SUPPORTED** |
| **5** | **Human Approval Suspension & Resumption** | `public.approvals`, `public.claim_approval_for_dispatch()` | `create_approval()` hardcodes status `'approved'` upon insertion ([line 715](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L715)). If `approvals.status` is `'pending'`, `claim_approval_for_dispatch()` explicitly fails with `PARENT_APPROVAL_NOT_APPROVED` ([lines 1975–1985](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L1975-L1985), verified in `TEST-CLM-07`). No stored procedure exists to transition an approval from `pending` to `approved` dynamically. | **NOT SUPPORTED** |
| **6** | **Worker Claim, Lease Renewal & Release** | `public.claim_approval_for_dispatch()`, `public.approval_worker_assignments` | Atomic claiming with `FOR UPDATE SKIP LOCKED` is verified (`TEST-CLM-01` to `TEST-CLM-12`). However, there is no `renew_lease()` procedure to extend an active lease during long executions, nor is there a `release_claim()` procedure to voluntarily relinquish a lease on suspension. | **PARTIALLY SUPPORTED** |
| **7** | **Worker Crash Recovery** | `public.reconcile_expired_class_c_outbox()`, `public.operator_reconciliation_records` | Stale lease reclamation exists exclusively for `provider_capability_class = 'class_c'` ([lines 1420–1520](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L1420-L1520), `TEST-REC-01`). For `class_a` or `class_b` actions, or general agent worker process crashes, no automatic reconciliation procedure exists. | **PARTIALLY SUPPORTED** |
| **8** | **Task Cancellation** | Schema-wide procedures | No `cancel_task()`, `cancel_execution()`, or `cancel_approval()` procedure exists. Because application roles have direct table `UPDATE` privileges revoked, neither clients nor operators can cancel an in-flight execution at the database layer. | **NOT SUPPORTED** |
| **9** | **Execution Completion & Failure** | `ingest_approval_result()` | Single-action terminal outcomes (`succeeded`, `failed`, `rejected`) are cleanly recorded in `approval_results` with cryptographic signatures. However, there is no mechanism to record the terminal completion, token usage, or synthesis of an overall multi-step agent session. | **PARTIALLY SUPPORTED** |
| **10** | **Durable Execution Checkpoints** | `public.approval_outbox.payload_snapshot` | `payload_snapshot JSONB NOT NULL` is immutable. Zero stored procedures exist to update it. Direct table updates are revoked. Furthermore, mutating it breaks the cryptographic arguments digest verified during claiming. | **NOT SUPPORTED** |

---

### 3.3 Detailed Capability Findings & Direct Code Evidence

#### Finding 1: The `PARENT_APPROVAL_NOT_APPROVED` Hard Tripwire
In Revision 1.1, it was assumed that `public.claim_approval_for_dispatch()` could be used by workers to claim general agent tasks. Source inspection of `claim_approval_for_dispatch` ([docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md:1975-1985](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L1975-L1985)) proves this is impossible:

```sql
ELSIF v_approval.status IS DISTINCT FROM 'approved' THEN
    UPDATE public.approval_outbox
    SET status = 'failed',
        failure_reason = 'PARENT_APPROVAL_NOT_APPROVED: Status is ' || v_approval.status,
        updated_at = clock_timestamp()
    WHERE outbox_id = v_candidate_outbox_id
      AND tenant_id = v_tenant_id;

    RETURN QUERY SELECT
        v_candidate_outbox_id, v_tenant_id, v_candidate_approval_id, v_outbox.execution_id,
        NULL::UUID, NULL::INTEGER, v_outbox.dispatch_attempt, v_outbox.payload_snapshot,
        'failed'::TEXT, ('PARENT_APPROVAL_NOT_APPROVED: Status is ' || v_approval.status)::TEXT;
```

This condition is verified by test `test_clm_07_parent_approval_not_approved` in [tests/db/test_claim_and_reconciliation.py:165-179](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/tests/db/test_claim_and_reconciliation.py#L165-L179). If a general-purpose agent task were enqueued without prior operator authorization, the claim engine immediately fails it.

#### Finding 2: Execution Uniqueness Constraints Block Multi-Turn Agents
In [docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md:160-220](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L160-L220):
- `public.approvals`: `CONSTRAINT uq_approval_execution UNIQUE (tenant_id, execution_id)`
- `public.approval_outbox`: `CONSTRAINT uq_outbox_execution UNIQUE (tenant_id, execution_id)`
- `public.approval_results`: `CONSTRAINT uq_results_execution UNIQUE (tenant_id, execution_id)`

An agent workflow that performs multiple turns, evaluates successive tools, or requires multiple approvals cannot use the same `execution_id`. The schema strictly treats `execution_id` as the identity of an **individual action**, not an agent session.

#### Finding 3: Complete Absence of Agent Identity in the Outbox
Neither `public.approvals` nor `public.approval_outbox` contains an `agent_id` column. The approval subsystem models callers exclusively as `system_actors` (`worker`, `scheduler`, `operator`). It has no concept of agent identity, agent permissions, model configurations, or instruction prompts.

---

## 4. Deep-Dive Checkpoint Persistence Audit

### 4.1 Immutability of `approval_outbox.payload_snapshot`
Revision 1.1 proposed serializing multi-turn conversational context into `approval_outbox.payload_snapshot`. We conducted an exhaustive audit of all DDL, stored procedures, and role permissions:

1. **Column Definition:** `payload_snapshot JSONB NOT NULL` ([line 175](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L175)). No column-level constraints exist on JSON structure, but it cannot be null.
2. **Privilege Revocation:** Application roles (`agentops_runtime`, `agentops_worker`) have `REVOKE ALL ON ALL TABLES IN SCHEMA public` ([lines 140-145](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L140-L145)). Direct `UPDATE public.approval_outbox SET payload_snapshot = ...` is rejected with PostgreSQL error `42501 (insufficient_privilege)`.
3. **Absence of Update Procedures:** Every stored procedure in Revision 1.10 was audited for `UPDATE public.approval_outbox`:
   - `assign_worker_to_approval`: Updates `assigned_worker_id`, `assignment_generation`, `claim_lease_expires_at`.
   - `ingest_approval_result`: Updates `status`, `failure_reason`.
   - `reconcile_expired_class_c_outbox`: Updates `status`, `failure_reason`.
   - `resolve_ambiguous_class_c_approval`: Updates `status`, `failure_reason`.
   - `claim_approval_for_dispatch`: Updates `status`, `claim_lease_expires_at`, `dispatch_attempt`, `last_dispatched_at`.
   - **Zero procedures update `payload_snapshot`.**

### 4.2 Cryptographic Tamper Tripwire
Even if a privileged procedure were created to update `payload_snapshot`, doing so would catastrophically break the claiming engine. In `claim_approval_for_dispatch` ([lines 1990-2005](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L1990-L2005)):

```sql
v_computed_args_digest := encode(digest(convert_to(v_outbox.payload_snapshot->>'arguments', 'UTF8'), 'sha256'), 'hex');

IF v_computed_args_digest IS DISTINCT FROM v_approval.tool_arguments_digest THEN
    v_tamper_reason := 'PAYLOAD_ARGUMENTS_DIGEST_MISMATCH';
    -- Transitions outbox to failed with CRYPTOGRAPHIC_TAMPER_DETECTED
```

This is verified in `TEST-CLM-11` ([tests/db/test_claim_and_reconciliation.py:220-235](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/tests/db/test_claim_and_reconciliation.py#L220-L235)). Because `tool_arguments_digest` in `public.approvals` is fixed at creation time, any modification to `payload_snapshot` causes subsequent claims to fail immediately as a security breach.

### 4.3 Conclusion on Checkpoint Persistence
`approval_outbox.payload_snapshot` is an **immutable, single-action tool payload snapshot**. It is architecturally and mathematically impossible for it to serve as a mutable multi-turn execution checkpoint under SQL Contract Revision 1.10.

---

## 5. Deep-Dive Idempotency Persistence Audit

### 5.1 Analysis of Proposed Key: `(tenant_id, agent_id, idempotency_key)`
Revision 1.1 proposed managing request deduplication using `(tenant_id, agent_id, idempotency_key)`. We audited the frozen schema for this capability:

1. **Schema Absence:** Zero tables in Revision 1.10 contain a column named `idempotency_key`. Zero tables contain a unique constraint on `(tenant_id, agent_id, idempotency_key)`.
2. **Existing Idempotency Scopes in Revision 1.10:**
   - In `create_approval()` ([line 693](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L693)): Idempotency is keyed strictly on `(tenant_id, execution_id)`. If identical parameters are resubmitted with the same `execution_id`, it returns `DUPLICATE_APPROVAL_IGNORED`. If parameters differ, it raises `23505 (unique_violation)`.
   - In `ingest_approval_result()` ([line 1256](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L1256)): Idempotency is keyed strictly on `(tenant_id, execution_id)`.
   - In `resolve_ambiguous_class_c_approval()` ([line 1725](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L1725)): Idempotency is keyed strictly on `(tenant_id, request_id)`.

### 5.2 Failure Scenarios for Arbitrary Agent Tasks
Under Revision 1.10, the database cannot distinguish or handle:
- **Same Key + Different Payload:** There is no table to compare incoming payload hashes against historical idempotency keys.
- **Concurrent Submissions:** Redis caching (`SETNX`) provides transient coordination, but during a Redis partition, restart, or cache eviction, concurrent duplicate agent requests will both bypass the cache. Without a database unique constraint, both will execute duplicate actions.
- **Retry Post-Ambiguous Outcome:** If an agent tool performs an external side-effect (e.g. an API call) and the worker crashes before checkpointing, the retry cannot determine whether the external side-effect occurred from database state alone.

### 5.3 Conclusion on Durable Idempotency
Durable, general-purpose idempotency for agent tasks is **UNSUPPORTED BY REVISION 1.10**. Redis can provide transient best-effort deduplication, but cannot provide durable exactly-once execution guarantees. Durable task idempotency requires an explicit schema table (`public.idempotency_records`) and is formally **BLOCKED BY FROZEN CONTRACT** until Phase 4.

---

## 6. Checkpoint Integrity Key Management Audit

### 6.1 Audit of the Proposed `tenant_secret` HMAC Mechanism
Revision 1.1 specified that checkpoints would be protected via:
$$H_{\text{checkpoint}} = \text{HMAC-SHA256}(\text{checkpoint\_json}, \text{tenant\_secret})$$

We audited the entire codebase and SQL contract for `tenant_secret`:

1. **Database Schema:** There is **NO** `tenant_secret` column or table anywhere in Revision 1.10.
   - `public.gateway_security_config` stores only system-scoped configuration (`gateway_hmac_secret:v1`), accessible only to the Gateway TCB for signing attestation nonces.
   - `public.agent_credentials` ([app/db/models.py:35-50](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/db/models.py#L35-L50)) stores **asymmetric public keys only** (`EdDSA` / `ES256` SPKI PEM). It holds zero symmetric HMAC secrets.
2. **Application Layer:** [app/security/key_manager.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/key_manager.py) explicitly manages asymmetric public keys. Lines 32–40 define `FORBIDDEN_ALGORITHMS`, explicitly blocking symmetric HMAC keys (`HS256`, `HS384`, `HS512`).
3. **Absence of KMS / Secret Storage:** No Key Management Service (KMS), Vault, or secret-generation mechanism exists for per-tenant symmetric secrets.

### 6.2 Key Management Findings
- **VERIFIED:** Asymmetric public signing key management for agents exists in `public.agent_credentials` and `KeyManager`.
- **VERIFIED:** System-level Gateway HMAC secret exists in `public.gateway_security_config`.
- **MISSING / FABRICATED:** Tenant-specific symmetric HMAC secrets (`tenant_secret`) do not exist.
- **ARCHITECTURAL RESOLUTION:** Any checkpoint integrity mechanism relying on `tenant_secret` must be rejected. If checkpoints are signed, they must be signed using the agent's or operator's existing asymmetric private key (`Ed25519`), verified against `public.agent_credentials`, without inventing phantom symmetric secrets.

---

## 7. Phase 3.0 Scope Correction & File Boundary Specification

### 7.1 Scope Reconciliation
Revision 1.1 inadvertently included "JWT Algorithm Policy" in the implementation deliverables of Phase 3.0, creating ambiguity regarding whether [app/security/jwt.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/jwt.py) was authorized for modification.

**Correction:** [app/security/jwt.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/security/jwt.py) is already fully implemented, containing complete `EdDSA` and `ES256` token verification and strict claim enforcement. It is **READ-ONLY** and excluded from Phase 3.0.

### 7.2 Strict Implementation Boundaries for Phase 3.0

| File Path | Permitted Action | Exact Permitted Scope |
| :--- | :--- | :--- |
| [app/tools/schemas.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py) | **POPULATE** (Currently 0 bytes) | Define pure Pydantic domain models for public task submission envelopes, tool definitions, tool parameter contracts, and execution status responses. Models must be decoupled transport schemas and must NOT assume unsupported database columns. |
| [app/main.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py) | **MODIFY** | Add standard RFC 7807 Problem Details exception handlers (`@app.exception_handler`) mapping core domain errors (validation, authentication, authorization, not found). Zero alterations to existing routes (`/health`, `/me`, probes). |
| **All Other Files in Repository** | **STRICTLY EXCLUDED (READ-ONLY)** | No changes permitted to `app/security/jwt.py`, `app/agents/runtime.py`, `app/llm/client.py`, `app/tools/executor.py`, `tests/`, `migrations/`, or Docker manifests. |

---

## 8. Comprehensive Pre-Implementation Readiness Matrix

| Dimension | Architectural Requirement | Frozen DB Contract Status | Implementation Feasibility | Final Readiness Status |
| :--- | :--- | :--- | :--- | :--- |
| **1. Agent Registration & Keys** | Persistent agent identity and asymmetric key lookup | Supported via `public.agents`, `public.agent_credentials`, and `lookup_public_credential()` | Full offline and live feasibility | **VERIFIED** |
| **2. High-Risk Tool Approvals** | Human-in-the-loop approval creation, claiming, and result signing | Supported via `approvals`, `approval_outbox`, `claim_approval_for_dispatch()`, `ingest_approval_result()` | Fully supported for pre-approved actions | **VERIFIED** |
| **3. Stale Lease Reconciliation** | Automatic reclamation of timed-out Class C claims | Supported via `reconcile_expired_class_c_outbox()` and `operator_reconciliation_records` | Fully supported for Class C | **VERIFIED** |
| **4. General-Purpose Task Dispatch** | Arbitrary task submission, scheduling, and execution tracking | Not supported in Revision 1.10; `claim_approval_for_dispatch()` enforces `PARENT_APPROVAL_NOT_APPROVED` | Blocked at database layer; must run in-memory / mock in Phase 3 | **BLOCKED BY FROZEN CONTRACT** |
| **5. Multi-Turn Conversational Checkpoints** | Mutable storage of execution state across turns | `payload_snapshot` is immutable; update procedures do not exist; digest tamper checks prevent mutation | Cannot use database outbox; must remain client-side or in-memory | **BLOCKED BY FROZEN CONTRACT** |
| **6. Durable Task Idempotency** | Durable deduplication keyed on `(tenant_id, agent_id, idempotency_key)` | No columns or unique constraints exist for this tuple in Revision 1.10 | Transient Redis cache only; durable ACID idempotency impossible | **BLOCKED BY FROZEN CONTRACT** |
| **7. Checkpoint HMAC Keys** | Symmetric tenant-specific secret management | No tenant secrets or symmetric key tables exist | Fabricated design rejected; must use asymmetric keys | **BLOCKED BY FROZEN CONTRACT** |
| **8. In-Flight Task Cancellation** | Cancellation of active executions and claims | No cancellation procedure exists; direct DML is revoked | Application-level abort only; cannot persist cancellation in DB | **BLOCKED BY FROZEN CONTRACT** |
| **9. Phase 3.0 Offline Schemas** | Decoupled Pydantic domain models and RFC 7807 error handlers | Pure application-level Python code; zero database dependencies | 100% implementable offline | **CONDITIONALLY VERIFIED** |
| **10. Live DB Integration** | Testing against Stage 5 PostgreSQL container | Port 54329 harness on standing hold | Stage 5 execution strictly unauthorized | **BLOCKED BY OPERATOR HOLD** |

---

## 9. Two-Tier Platform Realization Strategy

To preserve architectural integrity without violating frozen governance or inventing phantom database capabilities, the AgentOps platform is structured into two distinct realization tiers:

```mermaid
flowchart TD
    subgraph Tier A: Phase 3 Realization (Offline and In-Memory Application Engine)
        T3A["Pydantic Transport Schemas (app/tools/schemas.py)"]
        T3B["RFC 7807 Error Handlers (app/main.py)"]
        T3C["MultiModelRouter (app/llm/router.py)"]
        T3D["Bounded AgentRuntimeEngine (app/agents/runtime.py)"]
        T3E["Ephemeral State and In-Memory Checkpoints"]
        T3F["Mock Integration Test Suites (Tier 1 and Tier 2)"]
    end

    subgraph Tier B: Phase 4 Realization (Database Schema Evolution)
        T4A["Formal SQL Contract Revision 2.0 Proposal"]
        T4B["Alembic Migrations: tasks, checkpoints, idempotency_records"]
        T4C["General-Purpose Task Claim and Dispatch Procedures"]
        T4D["Stage 5 Live PostgreSQL Integration Authorization"]
    end

    T3A --> T3C
    T3B --> T3D
    T3C --> T3D
    T3D --> T3E
    T3E --> T3F
    T3F -.->|Separate Governance Authorization Required| T4A
    T4A --> T4B
    T4B --> T4C
    T4C --> T4D
```

### Tier A: What Can Be Built Now (Phase 3 Offline Scope)
1. **`app/tools/schemas.py`:** Pure domain models for tasks, tools, and execution envelopes.
2. **`app/main.py`:** RFC 7807 error handlers.
3. **`app/llm/router.py` & `app/agents/runtime.py`:** The multi-model routing engine and bounded ReAct execution loop, operating with ephemeral in-memory state and mock persistence adapters.
4. **Offline Test Verification:** Unit and mock integration suites validating execution budgets, tool schema validation, and error translation without requiring live database access.

### Tier B: What Must Be Deferred (Phase 4 Database Contract Evolution)
1. **General-Purpose Task Tables:** Creating `public.tasks` and `public.task_checkpoints` to support multi-turn agent sessions.
2. **Durable Idempotency Table:** Creating `public.idempotency_records` keyed on `(tenant_id, agent_id, idempotency_key)`.
3. **General-Purpose Dispatch Procedures:** Creating `claim_task_for_execution()` and `cancel_task()`.
4. **Live Stage 5 Execution:** Requires formal lifting of the standing operator HOLD.

---

## 10. Final Verdict & Governance Confirmations

### Final Review Verdict: **CONDITIONAL PASS — SPECIFIC BLOCKERS REMAIN**
- Revision 1.2 establishes an honest, factual, and evidence-based architectural boundary.
- It proves that **approval dispatch is not general-purpose agent task execution**.
- It prevents the architectural error of forcing the product to fit a specialized database contract through false assumptions.
- **Phase 3.0 implementation is NOT authorized** until the operator explicitly accepts this two-tier boundary and issues a formal directive.

```
================================================================================
PRE-IMPLEMENTATION GOVERNANCE VERIFICATION
================================================================================
[x] ZERO live Docker containers started, created, or inspected.
[x] ZERO PostgreSQL database connections opened or attempted.
[x] ZERO SQL queries, DDL, or DML executed.
[x] ZERO Alembic migrations run (Head remains 881bcb83d7fa).
[x] ZERO application code files modified (app/ remains strictly untouched).
[x] ZERO test files or existing test reports modified.
[x] ZERO Git operations performed (commit, push, checkout, branch).
[x] ZERO credentials generated, requested, or logged.
[x] Revisions 1.0 and 1.1 preserved untouched.
[x] Architecture remains V3.4.10 — FROZEN.
[x] SQL Contract remains Revision 1.10 — UNCHANGED.
[x] Stage 5 Live PostgreSQL Execution remains STRICTLY UNAUTHORIZED — HOLD.
================================================================================
```

---

## Conclusion & Recommended Next Step

Revision 1.2 provides the factual foundation necessary to build the AgentOps platform cleanly without technical debt or semantic contradictions.

**Awaiting Operator Directive:**
Review Revision 1.2 and determine whether to authorize **Phase 3.0 (Core Contracts & Data Schemas)** strictly within the corrected Tier A boundary ([app/tools/schemas.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/tools/schemas.py) and [app/main.py](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/app/main.py)), keeping all persistence decoupled and maintaining Stage 5 on strict **HOLD**.

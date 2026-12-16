# AgentOps Phase 2.5 — Track 1 Result Lifecycle & Idempotency Specification (V3.4.10)
## Approval State Transitions, Idempotency Contracts, Class C Ambiguity Resolution, and Failure Recovery

**Document Version:** 1.10 (Remediation Candidate — Pending Independent Adversarial Audit)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Scope:** Complete State Machine Specification, Idempotency Contracts, and Provider Capability Class Policies  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Master State Transition Matrix

### 1.1 Approval Lifecycle States

```
[create_approval] ──► approved (gen 0, pending_claim)
                           │
                           ├─► [assign_worker_to_approval] ──► approved (gen g+1, active assignment)
                           │
                           ├─► [claim_approval_for_dispatch] ──► approved (claimed / dispatched)
                           │
                           ├─► [ingest_approval_result: succeeded] ──► completed (TERMINAL)
                           │
                           ├─► [ingest_approval_result: failed (Class A/B, attempt < 3)] ──► approved (retryable)
                           │
                           ├─► [ingest_approval_result: failed (Class C OR attempt = 3)] ──► failed (TERMINAL)
                           │
                           ├─► [reconcile_expired_class_c_outbox: lease expired] ──► ambiguous
                           │                                                            │
                           │                                                            ├─► [resolve: manually_confirmed] ──► manually_resolved_confirmed (TERMINAL)
                           │                                                            └─► [resolve: manually_aborted] ──► manually_resolved_aborted (TERMINAL)
                           │
                           └─► [claim: expires_at <= now] ──► expired (TERMINAL)
```

### 1.2 Class C Non-Idempotent Tool Policy (AUDIT-10-05)
- Initial dispatch requires `dispatch_attempt = 0`.
- Definitive failure during ingestion transitions immediately to terminal `'failed'` (0 automated retries).
- Lease expiration transitions outbox to `'ambiguous_requires_manual_reconciliation'` and approval to `'ambiguous'`.
- Ambiguous items are barred from automatic dispatcher re-claim; they require manual operator resolution via `resolve_ambiguous_class_c_approval`.

---

## 2. Idempotency Contract & Replay Semantics (NEW-10-01)

1. **Gateway Nonce Consumption vs Database Failure:**
   - The Gateway Replay Ledger consumes the nonce via `SETNX` before invoking the database.
   - If the database transaction fails or rolls back, the nonce remains consumed in the Gateway ledger.
   - A subsequent client retry MUST generate a fresh nonce while preserving the business idempotency key (`execution_id` or `request_id`).
2. **Duplicate Ingestion Handling:**
   - Concurrent duplicate submission with identical payload digest returns `DUPLICATE_IDENTICAL_IGNORED` with the existing result ID.
   - Conflicting submission (same execution ID, differing payload digest) raises SQLSTATE `23505 (CONFLICTING_RESULT_FOR_EXECUTION)`.

3. **Approval Creation Idempotency & Conflict Semantics (REV12-03):**
   - **Exhaustive Immutable Verification:** When create_approval is called with an execution_id that already exists for the authenticated tenant, it performs a strict equality check across ALL business and security parameters:
     - ction_id
     - 	ool_identifier
     - 	ool_version
     - 	ool_contract_digest
     - 	ool_arguments_digest
     - execution_binding_digest
     - provider_capability_class
   - **Identical Request Behavior:** If every parameter matches identically, the procedure returns DUPLICATE_APPROVAL_IGNORED along with the existing pproval_id and outbox_id. No duplicate outbox or approval rows are created.
   - **Conflicting Request Behavior:** If ANY immutable parameter differs (such as a mutated arguments digest, contract digest, or provider capability class escalation), the procedure rejects the operation immediately with:
     `
     CONFLICTING_APPROVAL_REQUEST: Execution <id> already exists with differing immutable parameters (SQLSTATE 23505)
     `
   - **Cross-Tenant Isolation:** The idempotency query is scoped strictly by 	enant_id = p_caller_tenant_id under fail-closed RLS. Identical execution IDs submitted by distinct tenants are completely isolated and never shared.
   - **Concurrency Safety:** Serialized via the 64-bit Level 1 advisory lock (gentops:approval_creation:<tenant>:<exec>), eliminating race conditions between concurrent creation attempts.

4. **Approval Authorization Evidence & Initial State Invariant (REV12-03):**
   - **Pre-Approval Policy Enforcement:** `create_approval()` does NOT assume that every submitted request is automatically approved.
   - **Authorization Evidence Binding:** The parameter `p_execution_binding_digest` cryptographically binds:
     ```
     SHA256(action_id || ':' || tool_identifier || ':' || tool_version || ':' || tool_contract_digest || ':' || tool_arguments_digest || ':' || provider_capability_class || ':' || policy_decision || ':' || approver_principal_id)
     ```
   - **Executable State Gate:** The Gateway TCB evaluates the organization's authorization policy (RBAC/ABAC policy engine or human approval signature). Only when the policy decision is affirmatively `'APPROVED'` does the Gateway issue an `AGENTOPS-CREATE-APPROVAL-V1:` attestation token.
   - **Dispatch Queue Isolation:** When created with `status = 'approved'`, the approval is queued into `approval_outbox` with `status = 'pending_claim'`.
   - **Asynchronous / Pending Human Approval:** If an action requires offline human operator approval, it CANNOT be queued for worker execution. It remains in an un-dispatched state (`status = 'pending'`, with no dispatchable outbox row) until affirmative authorization evidence is cryptographically attested.


### 4. Complete Approval Creation Idempotency & Action Conflict Contract (REV12-03, AUDIT-REV13-04)

Revision 1.4 enforces exhaustive duplicate detection across all immutable request identity fields:
1. **Action Conflict Detection:** Checks if `p_action_id` already exists under a differing `execution_id`. If so, immediately raises `23505 CONFLICTING_ACTION_REQUEST` rather than leaking raw database uniqueness errors.
2. **Exhaustive Immutable Comparison:** For an existing `(tenant_id, execution_id)` row, compares:
   - `action_id`
   - `tool_identifier`
   - `tool_version`
   - `tool_contract_digest`
   - `tool_arguments_digest`
   - `execution_binding_digest`
   - `provider_capability_class`
   - `expires_at`
   - `payload_snapshot` (JSONB structural equality)
   If all 9 fields match: returns existing approval record with status `'DUPLICATE_APPROVAL_IGNORED'`.
   If any field differs: raises `23505 CONFLICTING_APPROVAL_REQUEST`.


---

## 6. Queue Audit Event Model & Authoritative Reconciliation Schema (AUDIT-REV14-04)

### 6.1 Schema Conservation Guarantee (Strict 8-Table Inventory)
Rather than introducing a separate 9th database table for background queue telemetry, AgentOps V3.4.10 Revision 1.5 conserves the authoritative 8-table schema inventory by enhancing `public.operator_reconciliation_records` to serve as the unified, append-only operational reconciliation and dispatch audit ledger.

### 6.2 Schema Definition and Event Typing
`operator_reconciliation_records` incorporates three dedicated columns for queue lifecycle traceability:
1. `event_type TEXT NOT NULL`: Classifies the provenance of the reconciliation or dispatch event. Constrained to `('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation')`.
2. `outbox_id UUID`: Directly references the associated `approval_outbox` item, enabling instantaneous bidirectional join and audit trail reconstruction.
3. `actor_identifier TEXT NOT NULL`: Captures the executing entity identity (`p_dispatcher_instance_id` for dispatchers, `'system:queue_admin'` for automatic reconcilers, or `'operator:' || p_operator_actor_id` for human operators).

### 6.3 Operational Event Dispatch Lifecycle
```mermaid
flowchart TD
    subgraph Routine Dispatch Claim
        A1[Dispatcher Claims Outbox Item] -->|claim_approval_for_dispatch| A2[Update outbox & assignment]
        A2 --> A3[Insert Record: event_type='routine_dispatch_claim']
    end
    subgraph Automatic Class C Timeout
        B1[Scheduler Detects Expired Lease] -->|reconcile_expired_class_c_outbox| B2[Update outbox to ambiguous_timeout_hold]
        B2 --> B3[Insert Record: event_type='automatic_class_c_reconciliation']
    end
    subgraph Manual Operator Resolution
        C1[Operator Reviews External Evidence] -->|resolve_ambiguous_class_c_approval| C2[Update approval & outbox to terminal status]
        C2 --> C3[Insert Record: event_type='operator_resolution']
    end
```

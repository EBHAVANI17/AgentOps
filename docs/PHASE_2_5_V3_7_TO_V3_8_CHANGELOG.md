# Phase 2.5 — Architecture Version 3.7 to Version 3.8 Change Log

This document records the exact architectural changes between Version 3.7 and Version 3.8 of the Phase 2.5 Architecture Specification, remediating independent review findings **C40 through C44**.

---

## 1. Executive Summary of Remediations (C40–C44)

| Finding | Severity | Root Cause in V3.7 | Architectural Remediation in V3.8 | Primary Sections |
| :--- | :--- | :--- | :--- | :--- |
| **C40: Approved execution not demonstrably bound to dispatched operation** | Critical Defect | `transition_consume_and_dispatch` accepted caller-supplied `p_tool_name`, `p_tool_arguments`, `p_is_idempotent`, and `p_idempotency_token`, allowing post-approval substitution of tools, arguments, or retry policies. | Removed caller control over dispatch payloads. The procedure now directly sources `tool_name = v_rec.action` and `payload = v_rec.arguments` from the approved database row. Looks up `is_idempotent` from server-side tool registry. Generates `idempotency_token` server-side via SHA-256 derivation. | Section 7.5, 10.3 |
| **C41: Business denials consume assertions without recording denial events** | Critical Defect | Lifecycle functions consumed assertions but returned `FALSE` on business denials (e.g. inactive agent, binding mismatch) without inserting denial events into `public.approval_events`. Expiration branch updated status without logging expiration event. | Guaranteed atomic denial event logging for every business denial outcome after assertion nonce consumption. Added mandatory expiration audit event logging on expiration transitions. Defined consistent assertion vs denial transaction protocol. | Section 7.2–7.6 |
| **C42: Outbox state constraints and transitions incomplete** | High Defect | `ck_tool_dispatches_state_invariants` had missing column invariants for `completed`, `failed_retryable`, `dead_letter`, and `uncertain`, and did not enforce transition state-machine DAG. | Defined exhaustive, mutually exclusive column constraints for all 7 states (including worker retention, lease clearing, dispatched/completed timestamps, and result/error exclusivity). Added state transition trigger `trg_tool_dispatches_transitions` to enforce legal state graph. | Section 5.1.5, 10.4 |
| **C43: Fencing-token guarantee overstated** | Distributed Systems Flaw | V3.7 suggested UUID lease tokens or retry counts act as fencing tokens, conflating ownership with monotonicity and omitting downstream requirements. | Distinguished lease ownership tokens (UUID) from fencing counters. Introduced a strictly monotonic `fencing_counter BIGINT` incremented on each claim. Formally qualified that database fencing cannot prevent stale external side effects without downstream enforcement. | Section 10.1, 10.2, 10.4 |
| **C44: Reconciliation actor identity binding weak** | Authorization Defect | `reconcile_uncertain_dispatch` accepted `p_operator_actor_id` without verifying it against caller identity, and `approval_events` lacked an explicit operator actor model. | Required an Actor Assertion JWT (`act = 'dispatch:reconcile'`) cryptographically verifying `p_operator_actor_id`. Updated `public.approval_events` constraint to formally support `actor_type IN ('agent', 'system', 'operator')` with strict foreign key rules. | Section 5.1.4, 10.6 |

---

## 2. Table-by-Table DDL & Trigger Updates in V3.8

### 2.1 `public.approval_events` (Actor Model Expansion C44)
Updated constraint `ck_approval_events_actor` to explicitly distinguish agents, automated system workers, and authenticated administrative operators:
```sql
ALTER TABLE public.approval_events
    DROP CONSTRAINT IF EXISTS ck_approval_events_actor;

ALTER TABLE public.approval_events
    ADD CONSTRAINT ck_approval_events_actor CHECK (
        (actor_type = 'agent' AND actor_id IS NOT NULL) OR
        (actor_type = 'operator' AND actor_id IS NOT NULL) OR
        (actor_type = 'system' AND actor_id IS NULL)
    );
```

### 2.2 `public.tool_execution_dispatches` (Exhaustive State Invariants & Fencing C42, C43)
- Added column: `fencing_counter BIGINT NOT NULL DEFAULT 1`.
- Enforced complete, mutually exclusive state invariants:
```sql
CONSTRAINT ck_tool_dispatches_state_invariants CHECK (
    (dispatch_status = 'ready' AND
        worker_id IS NULL AND lease_token IS NULL AND
        claimed_at IS NULL AND lease_expires_at IS NULL AND
        dispatched_at IS NULL AND completed_at IS NULL AND
        uncertain_at IS NULL AND result IS NULL AND error_message IS NULL)
    OR
    (dispatch_status = 'claimed' AND
        worker_id IS NOT NULL AND lease_token IS NOT NULL AND
        claimed_at IS NOT NULL AND lease_expires_at IS NOT NULL AND
        dispatched_at IS NULL AND completed_at IS NULL AND
        uncertain_at IS NULL AND result IS NULL AND error_message IS NULL)
    OR
    (dispatch_status = 'in_flight' AND
        worker_id IS NOT NULL AND lease_token IS NOT NULL AND
        claimed_at IS NOT NULL AND lease_expires_at IS NOT NULL AND
        dispatched_at IS NOT NULL AND completed_at IS NULL AND
        uncertain_at IS NULL AND result IS NULL AND error_message IS NULL)
    OR
    (dispatch_status = 'completed' AND
        worker_id IS NOT NULL AND lease_token IS NULL AND lease_expires_at IS NULL AND
        dispatched_at IS NOT NULL AND completed_at IS NOT NULL AND completed_at >= dispatched_at AND
        result IS NOT NULL AND error_message IS NULL AND uncertain_at IS NULL)
    OR
    (dispatch_status = 'failed_retryable' AND
        lease_token IS NULL AND lease_expires_at IS NULL AND
        dispatched_at IS NOT NULL AND error_message IS NOT NULL AND
        completed_at IS NULL AND uncertain_at IS NULL AND retry_count < max_retries)
    OR
    (dispatch_status = 'dead_letter' AND
        lease_token IS NULL AND lease_expires_at IS NULL AND
        dispatched_at IS NOT NULL AND error_message IS NOT NULL AND
        completed_at IS NULL AND uncertain_at IS NULL AND retry_count >= max_retries)
    OR
    (dispatch_status = 'uncertain' AND
        is_idempotent = FALSE AND lease_token IS NULL AND lease_expires_at IS NULL AND
        dispatched_at IS NOT NULL AND uncertain_at IS NOT NULL AND completed_at IS NULL)
)
```

### 2.3 State Machine Transition Enforcement Trigger (C42)
To guarantee that rows can only progress through legal DAG state transitions:
```sql
CREATE OR REPLACE FUNCTION public.trg_enforce_dispatch_transition()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
    -- Disallow any update to terminal records
    IF OLD.dispatch_status IN ('completed', 'dead_letter') THEN
        RAISE EXCEPTION 'Dispatch % is in immutable terminal state %', OLD.dispatch_id, OLD.dispatch_status;
    END IF;

    -- Enforce legal transition paths
    IF OLD.dispatch_status = 'ready' AND NEW.dispatch_status NOT IN ('claimed') THEN
        RAISE EXCEPTION 'Illegal transition from ready to %', NEW.dispatch_status;
    ELSIF OLD.dispatch_status = 'claimed' AND NEW.dispatch_status NOT IN ('in_flight', 'ready') THEN
        RAISE EXCEPTION 'Illegal transition from claimed to %', NEW.dispatch_status;
    ELSIF OLD.dispatch_status = 'in_flight' AND NEW.dispatch_status NOT IN ('completed', 'failed_retryable', 'dead_letter', 'uncertain') THEN
        RAISE EXCEPTION 'Illegal transition from in_flight to %', NEW.dispatch_status;
    ELSIF OLD.dispatch_status = 'failed_retryable' AND NEW.dispatch_status NOT IN ('ready') THEN
        RAISE EXCEPTION 'Illegal transition from failed_retryable to %', NEW.dispatch_status;
    ELSIF OLD.dispatch_status = 'uncertain' AND NEW.dispatch_status NOT IN ('completed', 'dead_letter') THEN
        RAISE EXCEPTION 'Uncertain dispatch can only be reconciled to completed or dead_letter (attempted: %)', NEW.dispatch_status;
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_protect_dispatch_transitions
    BEFORE UPDATE OF dispatch_status ON public.tool_execution_dispatches
    FOR EACH ROW EXECUTE FUNCTION public.trg_enforce_dispatch_transition();
```

---

## 3. Stored Procedure Hardening

### 3.1 Hardened `public.transition_consume_and_dispatch` (C40, C41)
- **Eliminated Caller Payload Injection:** Removed `p_tool_name`, `p_tool_arguments`, `p_is_idempotent`, and `p_idempotency_token`.
- **Direct Database Payload Sourcing:** Dispatches exact approved row data: `v_rec.action` and `v_rec.arguments`.
- **Server-Side Idempotency Derivation:** Idempotency token computed deterministically:
  `encode(digest(v_tenant_id || ':' || v_execution_id || ':' || p_approval_id::text, 'sha256'), 'hex')`.
- **Atomic Denial Logging:** On every failure path after assertion consumption (e.g. `AGENT_NOT_ACTIVE`, `INSUFFICIENT_PERMISSIONS`, `EXECUTION_BINDING_MISMATCH`), an immutable `consume_denied` event is inserted into `public.approval_events` before returning `FALSE`.
- **Atomic Expiration Logging:** If the approval is expired, updates status to `'expired'` and atomically inserts an `'expired'` event into `public.approval_events`.

### 3.2 Hardened `public.reconcile_uncertain_dispatch` (C44)
- **Cryptographic Operator Assertion:** Requires `p_assertion_jwt TEXT` verified via `public.verify_and_consume_actor_assertion(p_assertion_jwt, p_operator_actor_id, 'dispatch:reconcile')`.
- **Role Verification:** Requires session user to have membership in `agentops_admin`.
- **Audit Logging:** Inserts audit event with `actor_type = 'operator'`, `actor_id = p_operator_actor_id`.

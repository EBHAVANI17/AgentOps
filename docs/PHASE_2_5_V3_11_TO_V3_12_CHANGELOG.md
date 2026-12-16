# Phase 2.5 Architecture Changelog — Version 3.11 to Version 3.12
## Persistent Approval System & Outbox Execution Engine

---

## 1. Executive Summary

Version 3.12 of the **AgentOps Phase 2.5 Architecture Specification** delivers a focused, comprehensive remediation resolving independent review findings **C87 through C100**.

It closes every remaining trust boundary gap across worker execution, actor authorization, crash recovery, attempt history immutability, expiration consistency, and PostgreSQL-level constraint integrity.

All changes are strictly documentation and verification models. The reported Phase 2.4 baseline (`881bcb83d7fa`, 196 passing tests, 10/10 RLS audit checks) remains completely untouched.

---

## 2. Detailed Remediation Changelog (C87 – C100)

### C87 — Cryptographic Worker Authentication Across All Dispatch Operations
- **Finding:** Worker authentication was enforced only on `dispatch_claim`. Subsequent worker procedures (`dispatch_mark_in_flight`, `dispatch_complete`, `dispatch_fail_retryable`, `dispatch_heartbeat`) accepted plaintext `p_worker_id`, relying solely on bearer token possession.
- **Remediation in V3.12:**
  1. Replaced `p_worker_id` with mandatory `p_worker_assertion_jwt TEXT` across all worker stored procedures.
  2. Every procedure calls `public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, '<scope>')` (`'dispatch:mark_in_flight'`, `'dispatch:complete'`, `'dispatch:fail'`, `'dispatch:heartbeat'`).
  3. Worker identity and tenant are derived strictly from the cryptographically verified JWT payload (`tid`, `sub`, `actor_type = 'worker'`).
  4. Worker record is locked with `FOR SHARE` during each operation.

### C88 — Crash-Safe Monotonic Retry Accounting & Exhaustion
- **Finding:** When `dispatch_claim` reclaimed an expired in-flight idempotent dispatch, it reset execution timestamps but did not increment `retry_count`, permitting an idempotent operation whose workers repeatedly crash to run infinitely.
- **Remediation in V3.12:**
  1. Defined strict attempt accounting: `retry_count` tracks prior failed/crashed execution attempts.
  2. Reclaiming an expired in-flight idempotent dispatch atomically increments `retry_count = retry_count + 1`.
  3. Reclaim is permitted ONLY if `d.retry_count + 1 <= d.max_retries`.
  4. If `d.retry_count + 1 > d.max_retries`, the dispatch is excluded from worker claims and transitioned to `'dead_letter'` by `dispatch_recover_stale_leases`.
  5. Attempt numbering is strictly monotonic and linked to each attempt ID.

### C89 — Corrected Retry Limit Semantics (Off-by-One Fix)
- **Finding:** `(v_rec.retry_count + 1) >= v_rec.max_retries` caused `max_retries = 1` to transition to `dead_letter` on the very first failure, allowing zero retries.
- **Remediation in V3.12:**
  1. Standardized retry budget semantics: `max_retries` defines the number of retries permitted after the initial failure.
  2. Formula: `v_next_retry := v_rec.retry_count + 1; IF v_next_retry > v_rec.max_retries THEN target := 'dead_letter'; ELSE target := 'failed_retryable'; END IF;`.
  3. Validated boundary cases: `max_retries = 0` (0 retries, immediate dead letter), `max_retries = 1` (exactly 1 retry allowed), `max_retries = 2` (exactly 2 retries allowed).

### C90 — Truly Immutable Append-Only Attempt Audit History
- **Finding:** `tool_execution_dispatch_attempts` permitted UPDATE operations, and its trigger blocked only DELETE, allowing execution history to be rewritten.
- **Remediation in V3.12:**
  1. Converted attempt history to a strictly append-only event ledger: `public.dispatch_attempt_events`.
  2. Table records immutable lifecycle events: `event_type IN ('claimed', 'started', 'heartbeat', 'completed', 'failed', 'uncertain', 'recovered')`.
  3. Attached `trg_protect_attempt_events_immutable` blocking all `UPDATE`, `DELETE`, and `TRUNCATE` operations.
  4. Zero mutation of existing historical records is permitted.

### C91 — Authoritative Registry & Permission Checks on All Lifecycle Operations
- **Finding:** `transition_approve`, `transition_reject`, and `transition_revoke` verified assertion tokens but did not check actor active/revoked status or verify server-side permissions.
- **Remediation in V3.12:**
  1. Unified actor authorization across all lifecycle procedures:
     - If `actor_type = 'operator'`: acquires `FOR SHARE` lock on `public.operators`, verifies `is_active = TRUE AND is_revoked = FALSE`.
     - If `actor_type = 'agent'`: acquires `FOR SHARE` lock on `public.agents`, verifies `is_active = TRUE`, and verifies the specific permission (`'approval:approve'`, `'approval:reject'`, `'approval:revoke'`).
  2. Workers (`actor_type = 'worker'`) are explicitly rejected from all approval lifecycle operations.

### C92 — `create_approval` Actor Guard & Parameter Validation
- **Finding:** `create_approval` blind-cast `v_caller.actor_id::uuid` without checking that `actor_type = 'agent'`, and lacked argument size and schema validation.
- **Remediation in V3.12:**
  1. Enforced `IF v_caller.actor_type IS DISTINCT FROM 'agent' THEN RAISE EXCEPTION 'AGENT_IDENTITY_REQUIRED'; END IF;`.
  2. Verified agent active status in `public.agents` (`FOR SHARE`) and checked `'approval:create'` permission.
  3. Validated `jsonb_typeof(p_arguments) = 'object'` and bounded serialized length ($\le 65536$ bytes).
  4. Validated `target_resource` non-empty ($\le 512$ chars) and duration (between 60s and 86400s).

### C93 — Transactional Atomicity for Claim Attempts
- **Finding:** `dispatch_claim` updated the dispatch table but did not record an attempt; attempt records were only created in `dispatch_mark_in_flight`, leaving claims that crash before start unrecorded.
- **Remediation in V3.12:**
  1. `dispatch_claim` generates a unique `attempt_id UUID` and atomically writes a `'claimed'` event to `public.dispatch_attempt_events`.
  2. Returns `attempt_id` to the worker.
  3. Subsequent mutations (`mark_in_flight`, `complete`, `fail`) reference that `attempt_id` and record corresponding lifecycle events.

### C94 — Accurate Cryptographic Verification Semantics
- **Finding:** PL/pgSQL XOR loop claimed hardware constant-time guarantees.
- **Remediation in V3.12:**
  1. Formally documented function as "Software full-byte comparison without early exit".
  2. Enforced strict 32-byte length requirement before comparison: `IF octet_length(p_a) <> 32 OR octet_length(p_b) <> 32 THEN RETURN FALSE; END IF;`.

### C95 — Assertion Key Revocation Race Prevention
- **Finding:** Assertion key lookup did not lock the row, permitting concurrent revocation to race with signature verification.
- **Remediation in V3.12:**
  Key lookup in `verify_and_consume_actor_assertion` now acquires a shared lock:
  `SELECT * INTO v_key_record FROM app_security.assertion_keys WHERE tenant_id = v_tid AND key_id = v_kid FOR SHARE;`.

### C96 — Polymorphic Lifecycle Actor Metadata on Approvals
- **Finding:** Approvals table had columns only for agent actions (`approved_by_agent_id`), leaving operator approvals with NULL decider fields on the approval row.
- **Remediation in V3.12:**
  1. Refactored `public.approvals` with polymorphic decider columns:
     `decided_by_actor_type TEXT NULL CHECK (decided_by_actor_type IN ('agent', 'operator'))`,
     `decided_by_agent_id UUID NULL REFERENCES public.agents(tenant_id, agent_id)`,
     `decided_by_operator_id TEXT NULL REFERENCES public.operators(tenant_id, operator_id)`.
  2. Refactored consumer columns: `consumed_by_actor_type`, `consumed_by_agent_id`, `consumed_by_operator_id`.
  3. Added composite foreign keys with `ON DELETE RESTRICT`.

### C97 — Consistent Expiration Semantics Across All Lifecycle Functions
- **Finding:** Expiration handling was partial in `transition_approve` and omitted in `transition_reject` and `transition_revoke`.
- **Remediation in V3.12:**
  In all 4 lifecycle functions (`transition_approve`, `transition_reject`, `transition_revoke`, `transition_consume_and_dispatch`):
  Checks `v_rec.expires_at <= v_now`. If expired and in `('pending', 'approved')`, updates status to `'expired'`, verifies `ROW_COUNT = 1`, logs audit event, and returns fail-closed `APPROVAL_EXPIRED`.

### C98 — Execution Binding Strict JSON Value Type Validation
- **Finding:** Value extraction using `->>` converted JSON scalars to strings without verifying their original JSON types.
- **Remediation in V3.12:**
  Explicitly verified `jsonb_typeof()` for every field in `ExecutionBindingV1`: all 8 fields must be of type `'string'`. Enforced 64-character lowercase hex regex `^[0-9a-f]{64}$` for digests.

### C99 — Exhaustive State-Dependent Lifecycle Constraints
- **Finding:** State-specific metadata combinations on `public.approvals` were not fully constrained.
- **Remediation in V3.12:**
  Added check constraint `ck_approvals_lifecycle_state_metadata` enforcing exact column nullability across all 6 approval states (`pending`, `approved`, `rejected`, `revoked`, `consumed`, `expired`).

### C100 — Sanitized Denial Logging & Exception Safety
- **Finding:** `denial_reason = SQLERRM` could leak internal database error strings and fail if the error exceeded 256 characters.
- **Remediation in V3.12:**
  Sanitized error reasons: mapped known codes to bounded constants; for unhandled exceptions, stripped raw SQL syntax, truncated to max 256 characters, and recorded internal error details in operational logging.

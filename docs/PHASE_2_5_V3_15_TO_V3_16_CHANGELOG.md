# Phase 2.5 V3.15 → V3.16 Architecture Changelog
## Remediation of Independent Review Findings C140 through C152

---

### Executive Overview

Version 3.16 of the **Phase 2.5: Persistent Approval System & Outbox Execution Engine** specification provides a comprehensive, production-grade architectural remediation resolving independent review findings **C140 through C152**.

This revision resolves all multi-tenant actor foreign key collisions in attempt logging, establishes end-to-end cryptographic and structural binding verification against approved records, introduces a monotonic attempt counter that guarantees uniqueness across unstarted claim timeouts and execution retries, specifies an unambiguous and strictly enforced retry accounting model, applies complete conditional mutation predicates with `ROW_COUNT = 1` assertions across all lifecycle state transitions, validates execution binding JSON types and exact key envelopes, includes immutable execution binding digests on dispatches, hardens security-definer search paths with `pg_catalog` pinning, and supplies unabridged SQL for all 16 stored procedures.

---

### Remediation Matrix (C140 – C152)

| Blocker ID | Severity | Category | Architectural Remediation in V3.16 | Primary Sections |
| :--- | :--- | :--- | :--- | :--- |
| **C140** | Critical Relational Blocker | Actor Foreign Key Isolation | Replaced single `actor_id` column with polymorphic columns (`worker_id`, `operator_id`, `agent_id`, `system_actor_id`) in `dispatch_attempt_events`. Enforced mutual exclusivity via `ck_dispatch_attempt_actor_identity` and separate foreign keys to `registered_workers`, `operators`, `agents`, and `system_actors`. | Section 5.1.9 |
| **C141** | Critical Security Blocker | Cryptographic Execution Binding Verification | Implemented authoritative binding verification in `transition_consume_and_dispatch`: recomputed arguments digest from canonical arguments, compared requested binding against approved immutable `v_approval.execution_binding`, verified tool parameters against locked `tool_registry`, and computed immutable `execution_binding_digest`. | Section 7.7 |
| **C142** | Critical Concurrency Blocker | Monotonic Attempt Counter | Added `attempt_counter INT NOT NULL DEFAULT 0` on `tool_execution_dispatches`. Incremented atomically on every claim (initial, timeout recovery, or retry). Generates distinct `attempt_id` and `attempt_number` per claim, eliminating collision in `uq_dispatch_attempt_lifecycle_event`. | Sections 5.1.8, 8.1 |
| **C143** | Critical Lifecycle Blocker | Consistent Retry Accounting | Formalized unified retry model: `attempt_counter` advances on every claim; `claim_timeout_count` bounds unstarted timeouts ($\le 3$); `retry_count` strictly advances on in-flight worker failure or in-flight lease expiration ($\le \text{max\_retries}$). Tested boundary conditions ($0, 1, \text{max}$). | Sections 5.1.8, 8.1, 8.4, 8.6 |
| **C144** | High Concurrency Blocker | Worker Full Lifecycle Mutation Guards | Provided complete, unabridged worker procedures (`dispatch_mark_in_flight`, `dispatch_complete`, `dispatch_fail_retryable`, `dispatch_fail_terminal`, `dispatch_heartbeat`, `dispatch_cancel`). Every `UPDATE` checks tenant, status, worker identity, fencing counter, unexpired lease, and asserts `ROW_COUNT = 1`. | Sections 8.2–8.7 |
| **C145** | High Lifecycle Blocker | Approval Expiration & Decision Conditional Guards | Added tenant, status, and expiry predicates directly in `UPDATE public.approvals` WHERE clauses across `transition_approve`, `transition_reject`, `transition_revoke`, `transition_expire`, and `transition_consume_and_dispatch`, asserting `ROW_COUNT = 1`. | Sections 7.4–7.8 |
| **C146** | High Validation Blocker | Strict Binding JSON Type & Envelope Validation | Enforced strict `jsonb_typeof` checks for every field in `p_requested_execution_binding`. Enforced exact key count of 8, rejecting unexpected keys, non-string JSON primitives, empty strings, and malformed hex formats. | Section 7.7 |
| **C147** | High Concurrency Blocker | Heartbeat Conditional Mutation Guard | Restated full tenancy, active worker, fencing counter, in-flight/claimed status, and lease validity in `dispatch_heartbeat` `UPDATE` predicate with `ROW_COUNT = 1` assertion. | Section 8.3 |
| **C148** | High Concurrency Blocker | Stale Lease Recovery Conditional Mutation Guard | Added full tenancy, current status, stale lease timestamp, and fencing counter predicates in `dispatch_recover_stale_leases` `UPDATE` statements with `ROW_COUNT = 1` assertions. | Section 8.6 |
| **C149** | High Integrity Blocker | Stale Timeout Event Attempt Number | In `dispatch_recover_stale_leases`, recorded attempt event using `attempt_id = v_rec.active_attempt_id` and `attempt_number = v_rec.attempt_counter`, reflecting the exact active attempt that timed out. | Section 8.6 |
| **C150** | High Integrity Blocker | Immutable Binding Digest on Dispatches | Added `execution_binding JSONB NOT NULL` and `execution_binding_digest TEXT NOT NULL` to `public.tool_execution_dispatches`, storing canonical binding digest upon consumption. | Section 5.1.8, 7.7 |
| **C151** | Medium Concurrency Blocker | Atomic Approval Idempotency Handling | Provided unabridged `create_approval` procedure demonstrating atomic `FOR SHARE` deduplication, canonical parameter equality checks, `ON CONFLICT` handling, and `IDEMPOTENCY_CONFLICT` exceptions. | Section 7.3 |
| **C152** | High Security Blocker | Hardened Security-Definer Search Path | Set `SET search_path = pg_catalog, public, pg_temp;` with `pg_catalog` pinned first across all 17 functions, stored procedures, and triggers, completely preventing search path poisoning. | Sections 4.2, 6, 7, 8 |

---

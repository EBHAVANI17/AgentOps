# Phase 2.5 V3.13 → V3.14 Architecture Changelog
## Remediation of Independent Review Findings C114 through C126

---

### Executive Overview

Version 3.14 of the **Phase 2.5: Persistent Approval System & Outbox Execution Engine** specification provides an exhaustive, production-grade architectural remediation resolving independent review findings **C114 through C126**.

This revision eliminates relational discrepancies between agents and operators, corrects column check constraint references, establishes tenant-safe composite foreign keys from dispatches to approvals, removes caller-controlled retry budgets by making the tool registry authoritative, resolves attempt ledger foreign key violations by formalizing a unified system actor model, fixes repeated heartbeat uniqueness collisions, enforces bounded lease durations, establishes stable monotonic attempt sequencing, requires complete execution-identity binding checks, enforces conditional state updates with `ROW_COUNT = 1` guards, and establishes a mathematically rigorous retry recovery boundary proof.

---

### Remediation Matrix (C114 – C126)

| Blocker ID | Severity | Category | Architectural Remediation in V3.14 | Primary Sections |
| :--- | :--- | :--- | :--- | :--- |
| **C114** | Critical Relational Blocker | Operator Requester Schema | Made `requesting_agent_id` nullable in `public.approvals` and added `ck_approvals_requester_identity` enforcing mutual exclusivity: `requesting_actor_type = 'agent'` requires `requesting_agent_id IS NOT NULL` and `requesting_operator_id IS NULL`; `requesting_actor_type = 'operator'` requires `requesting_operator_id IS NOT NULL` and `requesting_agent_id IS NULL`. Retained tenant-scoped composite foreign keys. | Section 5.1.4 |
| **C115** | Critical Relational Blocker | Consumed Constraint Column Reference | Corrected typo in `ck_approvals_lifecycle_state_metadata`: replaced `decided_by_agent_id IS NULL` with `consumed_by_agent_id IS NULL` in the operator consumer branch, enforcing true mutual exclusivity between consumer actor columns. | Section 5.1.4 |
| **C116** | Critical Multitenancy Blocker | Dispatch-to-Approval Composite FK | Added `UNIQUE (tenant_id, approval_id)` to `public.approvals` and updated dispatch table with composite foreign key `CONSTRAINT fk_dispatches_approval FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT`. | Sections 5.1.4, 5.1.7 |
| **C117** | Critical Policy Blocker | Authoritative Registry Retry Policy | Added `max_retries INT NOT NULL DEFAULT 3` to `public.tool_registry`. Removed caller-controlled `p_max_retries` from `transition_consume_and_dispatch`. The procedure now derives and validates `max_retries` strictly from the authoritative tool registry under a `FOR SHARE` row lock. | Sections 5.1.1, 7.7 |
| **C118** | Critical Audit Blocker | Attempt Ledger System Actor FK | Replaced fabricated `'sweeper'` worker ID with an explicit actor model in `public.dispatch_attempt_events`: added `actor_type TEXT NOT NULL`, made `worker_id` nullable, and added `system_actor_id TEXT` and `operator_id TEXT` with conditional composite foreign keys. | Section 5.1.8 |
| **C119** | Critical Distributed Blocker | Repeated Heartbeat Collision | Replaced conflicting unique constraint on attempt events with `uq_dispatch_attempt_non_heartbeat_events` (partial unique constraint on non-heartbeat lifecycle transitions) and added `heartbeat_sequence INT` for heartbeat events, allowing arbitrary repeated heartbeats per attempt without collision. | Section 5.1.8 |
| **C120** | High Protocol Blocker | Bounded Lease Durations | Enforced strict bounds on `p_lease_duration_seconds` (5s to 300s) and `p_extension_seconds` (5s to 300s) in `dispatch_claim` and `dispatch_heartbeat`, validated against the worker's registered `max_lease_duration_seconds`. | Sections 8.1, 8.3 |
| **C121** | High Audit Blocker | Monotonic Attempt Counter | Added `attempt_counter INT NOT NULL DEFAULT 0` to `public.tool_execution_dispatches`. Every lease claim atomically increments `attempt_counter = d.attempt_counter + 1`, guaranteeing strictly unique, stable, and monotonic attempt numbering across expired claims and retries. | Sections 5.1.7, 8.1 |
| **C122** | High Validation Blocker | Complete Execution Identity Validation | Hardened `transition_consume_and_dispatch` to validate `p_execution_id IS NOT NULL`, recompute argument digest from `v_rec.arguments` against `tool_arguments_digest`, verify `action_id` binding, and verify contract digest and idempotency flags match registry. | Section 7.7 |
| **C123** | High Concurrency Blocker | Conditional State Mutation Guards | Restated full tenancy, worker, attempt ID, lease token, and fencing predicates in the `WHERE` clause of every state update across `dispatch_mark_in_flight`, `dispatch_heartbeat`, `dispatch_complete`, and `dispatch_fail_retryable`. Enforced `GET DIAGNOSTICS v_row_count = ROW_COUNT; IF v_row_count <> 1 THEN fail closed`. | Sections 8.2–8.5 |
| **C124** | High Distributed Blocker | Complete Recovery Boundary Proof | Defined unambiguous retry accounting: `max_retries` represents permitted retries after initial failure. Provided complete state transition matrix covering `max_retries = 0`, crashed claims without execution, idempotent crash recovery, and final retry failure. | Sections 8.6, 10.3 |
| **C125** | High Audit Blocker | Atomic Expiration Verification | Supplied complete, unabridged SQL bodies for `transition_approve`, `transition_reject`, and `transition_revoke` demonstrating tenant-scoped updates, atomic execution, and `ROW_COUNT = 1` event guards. | Sections 7.4–7.6 |
| **C126** | Medium Audit Blocker | Unified System Actor Specification | Defined single standard system actor model across `approval_events`, `security_denial_events`, and `dispatch_attempt_events`: `actor_type = 'system'`, `system_actor_id IN ('system:sweeper', 'system:database', 'system:reconciler')`. | Sections 5.1.5, 5.1.6, 5.1.8 |

---

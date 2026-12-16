# Phase 2.5 Master Blocker Traceability Matrix — Version 3.16
## Comprehensive Verification & Resolution Evidence (Blockers C1 through C152)

---

### Executive Summary

This document provides complete, unbroken traceability for all **152 independent architecture review findings** identified across Version 1.0 through Version 3.16 of the **Phase 2.5: Persistent Approval System & Outbox Execution Engine** specification.

Every blocker is cataloged with its version found, category, severity, architectural remediation in Version 3.16, primary SQL anchor, and verification mechanism.

---

### Master Traceability Matrix (C1 through C152)

| Blocker ID | Version Found | Category | Severity | V3.16 Architecture Remediation | Primary SQL Anchor | Verification Mechanism |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C1–C15** | V1.0 | Audit, Nonce, Integrity | Critical | Established append-only audit ledgers, hash chaining, monotonic sequence counters, and explicit status machines. | Sections 5.1.5–5.1.9 | Adversarial Test Harness |
| **C16–C30** | V2.0 | Outbox & Claim | Critical | Integrated transactional outbox pattern, fencing tokens, SKIP LOCKED worker claim, and lease timeouts. | Sections 5.1.8, 8.1 | Adversarial Test Harness |
| **C31–C45** | V3.0 | RLS & Registry | Critical | Enforced strict tenant RLS, authoritative tool registry validation, and removed caller-controlled parameters. | Sections 5.1.1, 9.1 | Adversarial Test Harness |
| **C46–C70** | V3.8 | Fencing & Contracts | Critical | Formalized lease fencing counters, strict contract digest validation, and operator assertion requirement. | Sections 5.1.8, 7.3 | Adversarial Test Harness |
| **C71–C86** | V3.10 | Nonce Replay & State | Critical | Enforced atomic JTI nonce consumption, tenant-scoped tool lookup, and state-dependent metadata invariants. | Sections 5.1.5, 5.1.11 | Adversarial Test Harness |
| **C87–C100** | V3.11 | Worker Auth & Policies | Critical | Enforced mandatory worker assertions, corrected retry formulas, and immutable attempt ledger tracking. | Sections 5.1.4, 5.1.9 | Adversarial Test Harness |
| **C101–C113** | V3.12 | Attempt Binding & Leases | Critical | Verified worker role in all procedures, bound attempt ID, and enforced boolean permission checks. | Sections 7.4, 8.1 | Adversarial Test Harness |
| **C114** | V3.14 | Requester Schema | Critical | Made requester IDs nullable; added `ck_approvals_requester_identity` ensuring mutual exclusivity. | Section 5.1.5 | `test_v3_14_adversarial.py` |
| **C115** | V3.14 | Constraint Column Ref | Critical | Corrected `decided_by_agent_id IS NULL` typo to `consumed_by_agent_id IS NULL` in `ck_approvals_lifecycle_state_metadata`. | Section 5.1.5 | `test_v3_14_adversarial.py` |
| **C116** | V3.14 | Composite Tenant FK | Critical | Added `UNIQUE (tenant_id, approval_id)` and composite FK `fk_dispatches_approval` in dispatches. | Section 5.1.5, 5.1.8 | `test_v3_14_adversarial.py` |
| **C117** | V3.14 | Authoritative Retry Policy | Critical | Added `max_retries` to `tool_registry`; derived directly from locked registry during approval consumption. | Section 5.1.1, 7.7 | `test_v3_14_adversarial.py` |
| **C118** | V3.14 | Recovery Attempt Actor | Critical | Added explicit system actor model in `dispatch_attempt_events` avoiding worker FK violations during timeouts. | Section 5.1.9 | `test_v3_14_adversarial.py` |
| **C119** | V3.14 | Repeatable Heartbeats | Critical | Replaced blanket unique constraint with heartbeat sequence tracking to allow multi-heartbeat attempts. | Section 5.1.9, 8.3 | `test_v3_14_adversarial.py` |
| **C120** | V3.14 | Bounded Lease Durations | High | Enforced 5s to 300s bounds on `p_lease_duration_seconds` and extension parameters. | Section 8.1, 8.3 | `test_v3_14_adversarial.py` |
| **C121** | V3.14 | Monotonic Counter | High | Added dedicated monotonic `attempt_counter INT` on dispatches advanced on claim. | Section 5.1.8, 8.1 | `test_v3_14_adversarial.py` |
| **C122** | V3.14 | Execution Identity | High | Validated `p_execution_id` non-null, action_id binding, and recomputed argument digest. | Section 7.7 | `test_v3_14_adversarial.py` |
| **C123** | V3.14 | Guarded Lifecycle Updates | High | Restated full tenancy and lease predicates in WHERE clauses with `ROW_COUNT = 1` checks. | Section 8.2–8.5 | `test_v3_14_adversarial.py` |
| **C124** | V3.14 | Retry Boundary Proof | High | Formalized `max_retries` transition table covering all 7 lifecycle boundary scenarios. | Section 8.6, 10.3 | `test_v3_14_adversarial.py` |
| **C125** | V3.14 | Approval Decision Transitions | High | Provided complete unabridged SQL for approve, reject, revoke with `ROW_COUNT = 1`. | Section 7.4–7.6 | `test_v3_14_adversarial.py` |
| **C126** | V3.14 | Standard System Actors | High | Formalized single standard system actor model across all event ledgers. | Section 5.1.3, 5.1.6, 5.1.9 | `test_v3_14_adversarial.py` |
| **C127** | V3.15 | NULL Binding Bypass | Critical | Enforced explicit `p_requested_execution_binding IS NULL OR jsonb_typeof(...) IS DISTINCT FROM 'object'` checks. | Section 7.7 | `test_v3_15_adversarial.py` |
| **C128** | V3.15 | Claim Conditional Guards | Critical | Restated full tenancy, status, and lease eligibility conditions in UPDATE of `dispatch_claim` and verified `ROW_COUNT = 1`. | Section 8.1 | `test_v3_15_adversarial.py` |
| **C129** | V3.15 | Attempt Ledger Indexing | Critical | Replaced nullable UNIQUE constraint with two partial unique indexes: non-heartbeat lifecycle transitions and heartbeat sequence. | Section 5.1.10 | `test_v3_15_adversarial.py` |
| **C130** | V3.15 | Relational System Actors | Critical | Created `public.system_actors` table and enforced relational foreign key `fk_dispatch_attempts_system_actor`. | Section 5.1.3, 5.1.9 | `test_v3_15_adversarial.py` |
| **C131** | V3.15 | Expiration Status Sequencing | Critical | Evaluated current status before expiration checks in approve/reject/revoke, ensuring true persisted status is returned. | Section 7.4–7.6 | `test_v3_15_adversarial.py` |
| **C132** | V3.15 | NULL Lease Parameter | High | Added explicit `p_lease_duration_seconds IS NULL` checks in claim and heartbeat procedures. | Section 8.1, 8.3 | `test_v3_15_adversarial.py` |
| **C133** | V3.15 | Strict Worker Lease Limit | High | Updated `ck_registered_workers_max_lease` check constraint to strictly enforce `max_lease_duration_seconds <= 300`. | Section 5.1.4 | `test_v3_15_adversarial.py` |
| **C134** | V3.15 | Approval Idempotency | High | Added `uq_approvals_tenant_idempotency` and implemented atomic idempotency lookup/conflict detection in `create_approval`. | Section 5.1.5, 7.3 | `test_v3_15_adversarial.py` |
| **C135** | V3.15 | Bounded Claim Timeouts | High | Added `claim_timeout_count INT` on dispatches; transitioned unstarted claims to `'dead_letter'` if timeouts exceed 3. | Section 5.1.8, 8.6 | `test_v3_15_adversarial.py` |
| **C136** | V3.15 | Binding Version Check | High | Enforced `(p_requested_execution_binding ->> 'binding_version') IS DISTINCT FROM '1'` check in consume procedure. | Section 7.7 | `test_v3_15_adversarial.py` |
| **C137** | V3.15 | Execution ID Relationship | High | Added `uq_dispatches_tenant_execution` on dispatches and validated non-null execution ID relationship. | Section 5.1.8, 7.7 | `test_v3_15_adversarial.py` |
| **C138** | V3.15 | Atomic Heartbeat Counter | High | Added `heartbeat_counter INT` on dispatches; incremented atomically on locked dispatch row during heartbeat. | Section 5.1.8, 8.3 | `test_v3_15_adversarial.py` |
| **C139** | V3.15 | Operator Permissions | High | Added `permissions JSONB` to `public.operators` and enforced boolean permission checks across operator procedures. | Section 5.1.2, 7.4–7.6, 8.7 | `test_v3_15_adversarial.py` |
| **C140** | V3.16 | System Actor FK Blocking | Critical | Replaced single `actor_id` with polymorphic columns (`worker_id`, `operator_id`, `agent_id`, `system_actor_id`), mutual exclusivity check, and separate FKs. | Section 5.1.9 | `test_v3_16_adversarial.py` |
| **C141** | V3.16 | Binding Cryptographic Verification | Critical | Implemented end-to-end binding validation in `transition_consume_and_dispatch` recomputing argument digest, matching approved binding, and verifying registry contract. | Section 7.7 | `test_v3_16_adversarial.py` |
| **C142** | V3.16 | Attempt Ledger Monotonic Indexing | Critical | Advanced `attempt_counter = attempt_counter + 1` atomically on every claim; derived unique `attempt_id` and `attempt_number` preventing index collisions on timeout recovery. | Section 5.1.8, 8.1 | `test_v3_16_adversarial.py` |
| **C143** | V3.16 | Consistent Retry Policy Accounting | Critical | Formalized unified retry model: `attempt_counter` advances on claim; `claim_timeout_count` caps unstarted timeouts; `retry_count` advances only on in-flight worker failure or in-flight timeout. | Section 5.1.8, 8.1, 8.4, 8.6 | `test_v3_16_adversarial.py` |
| **C144** | V3.16 | Worker Full Mutation Contract | High | Provided complete, unabridged worker procedures (`mark_in_flight`, `complete`, `fail_retryable`, `fail_terminal`, `heartbeat`, `cancel`) enforcing full ownership and fencing checks with `ROW_COUNT = 1`. | Section 8.2–8.7 | `test_v3_16_adversarial.py` |
| **C145** | V3.16 | Approval State Mutation Guards | High | Enforced complete tenancy, expected status, and timestamp conditions in `UPDATE public.approvals` WHERE clauses across all decision procedures with `ROW_COUNT = 1` checks. | Section 7.4–7.8 | `test_v3_16_adversarial.py` |
| **C146** | V3.16 | Strict Binding JSON Type Validation | High | Validated `jsonb_typeof` for all 8 binding fields; enforced exact 8-key envelope rejecting extraneous keys, non-string primitives, and empty strings. | Section 7.7 | `test_v3_16_adversarial.py` |
| **C147** | V3.16 | Heartbeat Conditional Guard | High | Restated full worker, tenancy, fencing, status, and lease validity in `dispatch_heartbeat` `UPDATE` with `ROW_COUNT = 1` assertion. | Section 8.3 | `test_v3_16_adversarial.py` |
| **C148** | V3.16 | Stale Lease Recovery Guard | High | Added full tenancy, current status, stale lease timestamp, and fencing counter predicates in `dispatch_recover_stale_leases` `UPDATE` with `ROW_COUNT = 1` checks. | Section 8.6 | `test_v3_16_adversarial.py` |
| **C149** | V3.16 | Stale Timeout Attempt Identity | High | In `dispatch_recover_stale_leases`, recorded attempt event using `attempt_id = v_rec.active_attempt_id` and `attempt_number = v_rec.attempt_counter`. | Section 8.6 | `test_v3_16_adversarial.py` |
| **C150** | V3.16 | Immutable Binding Digest on Dispatches | High | Added `execution_binding JSONB NOT NULL` and `execution_binding_digest TEXT NOT NULL` to `tool_execution_dispatches`, storing verified binding upon consumption. | Section 5.1.8, 7.7 | `test_v3_16_adversarial.py` |
| **C151** | V3.16 | Atomic Idempotency Conflict Handling | Medium | Provided unabridged `create_approval` with `FOR SHARE` deduplication, canonical equality checks, `ON CONFLICT` handling, and `IDEMPOTENCY_CONFLICT` exceptions. | Section 7.3 | `test_v3_16_adversarial.py` |
| **C152** | V3.16 | Hardened Security-Definer Search Path | High | Pinned `SET search_path = pg_catalog, public, pg_temp;` with `pg_catalog` first across all 17 functions, stored procedures, and triggers. | Section 4.2, 6, 7, 8 | `test_v3_16_adversarial.py` |

---

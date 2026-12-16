# Phase 2.5 V3.14 → V3.15 Architecture Changelog
## Remediation of Independent Review Findings C127 through C139

---

### Executive Overview

Version 3.15 of the **Phase 2.5: Persistent Approval System & Outbox Execution Engine** specification provides an exhaustive, production-grade architectural remediation resolving independent review findings **C127 through C139**.

This revision eliminates all SQL NULL comparison bypasses in execution bindings and lease parameters, enforces conditional update predicates with `ROW_COUNT = 1` checks in `dispatch_claim`, establishes proper partial unique indexes on the append-only attempt ledger, introduces a relational `system_actors` table with foreign key enforcement, corrects approval expiration status sequencing, enforces bounded lease durations matching registered limits, implements atomic approval idempotency with conflict detection, bounds unstarted claim timeouts to prevent infinite reclaim loops, explicitly validates `binding_version = '1'`, atomizes heartbeat sequence generation on the locked dispatch row, and enforces boolean permission checks for operators.

---

### Remediation Matrix (C127 – C139)

| Blocker ID | Severity | Category | Architectural Remediation in V3.15 | Primary Sections |
| :--- | :--- | :--- | :--- | :--- |
| **C127** | Critical Security Blocker | NULL Binding Validation | Replaced NULL-sensitive checks with explicit `IS NULL` and `IS DISTINCT FROM` comparisons in `transition_consume_and_dispatch`: `IF p_requested_execution_binding IS NULL OR jsonb_typeof(p_requested_execution_binding) IS DISTINCT FROM 'object' THEN RAISE EXCEPTION`. Checked all 8 required binding fields explicitly for non-null presence. | Section 7.7 |
| **C128** | Critical Concurrency Blocker | Claim Conditional Mutation Guards | Restated full tenancy, status, and lease eligibility conditions in the `WHERE` clause of the `UPDATE` in `dispatch_claim` and added `GET DIAGNOSTICS v_row_count = ROW_COUNT; IF v_row_count <> 1 THEN fail closed`. | Section 8.1 |
| **C129** | Critical Integrity Blocker | Attempt Ledger Partial Unique Indexes | Replaced nullable UNIQUE constraint on attempt events with two partial unique indexes: `uq_dispatch_attempt_lifecycle_event` (enforces exactly 1 event per non-heartbeat lifecycle state) and `uq_dispatch_attempt_heartbeat_sequence` (enforces sequential heartbeat uniqueness). | Section 5.1.9 |
| **C130** | Critical Relational Blocker | Relational System Actor Table & FK | Added table `public.system_actors (system_actor_id TEXT PRIMARY KEY, description TEXT, is_active BOOLEAN)` seeded with `'system:sweeper'`, `'system:database'`, `'system:reconciler'`, and enforced foreign key `fk_dispatch_attempts_system_actor` in `public.dispatch_attempt_events`. | Sections 5.1.3, 5.1.9 |
| **C131** | Critical Lifecycle Blocker | Expiration Status Sequencing | Reordered `transition_approve`, `transition_reject`, and `transition_revoke` to evaluate current status **before** checking expiration, ensuring that rows in non-pending states are returned as their true persisted state and never falsely reported as expired. | Sections 7.4–7.6 |
| **C132** | High Validation Blocker | NULL Lease Parameter Rejection | Replaced boundary checks in `dispatch_claim` and `dispatch_heartbeat` with null-safe predicates: `IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 5 OR p_lease_duration_seconds > ... THEN RAISE EXCEPTION`. | Sections 8.1, 8.3 |
| **C133** | High Protocol Blocker | Strict 5–300s Worker Lease Limit | Updated `public.registered_workers` check constraint `ck_registered_workers_max_lease` to enforce `max_lease_duration_seconds <= 300` (eliminating the contradictory 3600s upper limit). | Section 5.1.4 |
| **C134** | High Distributed Blocker | Atomic Approval Idempotency | Added `CONSTRAINT uq_approvals_tenant_idempotency UNIQUE (tenant_id, idempotency_token_digest)` on `public.approvals`. In `create_approval`, implemented atomic idempotency check returning existing approval for identical requests and raising `IDEMPOTENCY_CONFLICT` for divergent parameters. | Sections 5.1.5, 7.3 |
| **C135** | High Lifecycle Blocker | Bounded Unstarted Claim Timeouts | Added `claim_timeout_count INT NOT NULL DEFAULT 0` on `tool_execution_dispatches`. In `dispatch_recover_stale_leases`, unstarted claimed leases that time out increment `claim_timeout_count`; if it exceeds 3, the dispatch transitions to `'dead_letter'`, preventing infinite unstarted reclaim loops. | Sections 5.1.8, 8.6 |
| **C136** | High Validation Blocker | Binding Version Validation | Enforced explicit check `IF (p_requested_execution_binding ->> 'binding_version') IS DISTINCT FROM '1' THEN RAISE EXCEPTION` in `transition_consume_and_dispatch`. | Section 7.7 |
| **C137** | High Integrity Blocker | Execution ID Relationship | Added `CONSTRAINT uq_dispatches_tenant_execution UNIQUE (tenant_id, execution_id)` and validated that `p_execution_id` is non-null and cryptographically bound to the consumed approval. | Sections 5.1.8, 7.7 |
| **C138** | High Concurrency Blocker | Atomic Heartbeat Counter | Added `heartbeat_counter INT NOT NULL DEFAULT 0` on `tool_execution_dispatches`. `dispatch_heartbeat` advances `heartbeat_counter = heartbeat_counter + 1` atomically on the locked dispatch row, eliminating `MAX() + 1` concurrency races. | Sections 5.1.8, 8.3 |
| **C139** | High Authorization Blocker | Operator Boolean Permissions | Added `permissions JSONB NOT NULL DEFAULT '{}'::jsonb` to `public.operators` and enforced `(v_operator.permissions ->> 'approval:approve') IS NOT DISTINCT FROM 'true'` across all operator lifecycle procedures. | Sections 5.1.2, 7.4–7.6, 8.7 |

---

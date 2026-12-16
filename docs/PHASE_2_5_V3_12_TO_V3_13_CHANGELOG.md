# Phase 2.5 V3.12 → V3.13 Architecture Changelog
## Remediation of Independent Review Findings C101 through C113

---

### Executive Overview

Version 3.13 of the **Phase 2.5: Persistent Approval System & Outbox Execution Engine** specification provides a complete, exhaustive remediation addressing independent review findings **C101 through C113**.

This revision resolves all worker lifecycle authorization gaps, persists attempt identities bound to dispatch leases, fixes transaction rollback bugs during consume-time expiration, establishes tenant-scoped tool registries and composite foreign keys, unifies retry-budget invariants, enforces strict state-dependent approval metadata constraints, implements boolean-truth permission checks, and secures the append-only attempt ledger.

---

### Remediation Matrix (C101 – C113)

| Blocker ID | Severity | Category | Architectural Remediation in V3.13 | Primary Sections |
| :--- | :--- | :--- | :--- | :--- |
| **C101** | Critical Security Blocker | Worker Authorization | Enforced independent, mandatory worker authorization in **every** worker procedure (`dispatch_claim`, `dispatch_mark_in_flight`, `dispatch_heartbeat`, `dispatch_complete`, `dispatch_fail_retryable`). Every procedure validates `v_caller.actor_type = 'worker'`, verifies an active worker row in `public.registered_workers` with `FOR SHARE`, enforces tenant matching, and derives worker identity solely from the verified assertion. | Sections 8.1–8.5 |
| **C102** | Critical Distributed Blocker | Attempt Identity Binding | Added `active_attempt_id UUID` column to `public.tool_execution_dispatches`. `dispatch_claim` generates and persists `active_attempt_id` on the dispatch row, binding it to the worker, lease token, and fencing counter. Subsequent operations (`mark_in_flight`, `heartbeat`, `complete`, `fail_retryable`) strictly require `active_attempt_id = p_attempt_id` alongside the fencing counter and lease token. | Sections 5.1.7, 8.1–8.5 |
| **C103** | Critical Lifecycle Blocker | Expiration Event Duplication | Added `GET DIAGNOSTICS v_row_count = ROW_COUNT` checks after atomic expiration updates in `transition_approve`, `transition_reject`, and `transition_revoke`. An expiration lifecycle event is inserted **only** when `v_row_count > 0`, eliminating false or duplicate expiration events. | Sections 7.4–7.6 |
| **C104** | Critical Transaction Blocker | Consume Expiration Rollback | Fixed transaction abort bug in `transition_consume_and_dispatch`: replaced `RAISE EXCEPTION` on expiration with an atomic `UPDATE`, event insertion, and structured return `(NULL::UUID, 'EXPIRED'::text)`. Changes are reliably persisted in the transaction without rollback. | Section 7.7 |
| **C105** | Critical Multitenancy Blocker | Tenant-Scoped Tool Lookup | Replaced global tool lookups in `create_approval` and `transition_consume_and_dispatch` with strict tenant-scoped queries: `WHERE tenant_id = v_caller.tenant_id AND tool_identifier = ... AND tool_version = ... FOR SHARE`. | Sections 7.3, 7.7 |
| **C106** | Critical Distributed Blocker | Unified Retry Invariants | Formulated one authoritative retry-budget invariant across all claim paths (`queued`, `failed_retryable`, expired `claimed`, expired idempotent `in_flight`) and implemented the complete `dispatch_recover_stale_leases` recovery sweeper to sweep exhausted dispatches to `'dead_letter'`. | Sections 8.1, 8.6 |
| **C107** | Medium Relational Blocker | Expired Metadata Constraints | Refactored `ck_approvals_lifecycle_state_metadata` to explicitly define valid column nullability for expired approvals: (1) expired from `pending` (neither decider nor consumer populated); (2) expired from `approved` (decider populated, consumer NULL). Arbitrary or invalid column states are rejected. | Section 5.1.4 |
| **C108** | Critical Authorization Blocker | Boolean Permission Checks | Replaced PostgreSQL JSONB `?` key-presence checks with strict boolean truth evaluation: `(v_agent.permissions ->> '<perm>') IS DISTINCT FROM 'true'`. Keys mapped to `false`, `null`, strings, or missing values fail closed. | Sections 7.3–7.7 |
| **C109** | Critical Multitenancy Blocker | Tool Composite Keys & FKs | Redefined `public.tool_registry` with composite primary key `(tenant_id, tool_identifier, tool_version)` and added composite foreign key `fk_approvals_tool` in `public.approvals`. | Sections 5.1.1, 5.1.4 |
| **C110** | Critical Audit Blocker | Attempt Ledger Integrity | Hardened `public.dispatch_attempt_events` with composite foreign key `(tenant_id, dispatch_id)`, composite foreign key `(tenant_id, worker_id)`, unique constraint `uq_dispatch_attempt_events_per_state`, and positive integer check constraints on attempt numbers and fencing counters. | Section 5.1.8 |
| **C111** | High Privilege Blocker | Immutable Ledger Privileges | Documented four-tier role privilege isolation for `dispatch_attempt_events`: revoked all direct DML from runtime and sweeper roles, granted `SELECT, INSERT` exclusively to `agentops_definer`, revoked `UPDATE, DELETE, TRUNCATE` from all roles, and attached immutable triggers. | Sections 4.1, 6.2 |
| **C112** | High Governance Blocker | Separation of Duties | Formalized requester identity in `public.approvals` (`requesting_actor_type`, `requesting_agent_id`) and enforced separation-of-duties rules: requesters are strictly forbidden from approving their own requests across both agent and operator actor types. | Sections 5.1.4, 7.4 |
| **C113** | High Validation Blocker | Parameter Validation | Expanded parameter validation in `create_approval`: validated `p_action_id` non-null, non-empty and bounded string inputs for `tool_identifier` ($\le 128$), `tool_version` ($\le 64$), `target_resource` ($\le 512$), `idempotency_token` ($\le 256$), JSON object type validation for `p_arguments`, and duration bounds (60s–86400s). | Section 7.3 |

---

### Verification and Test Strategy
- Added pure Python simulation test suite: `scratch/test_v3_13_adversarial.py` testing the logic of findings C101–C113.
- Added comprehensive PostgreSQL execution script: `scratch/test_v3_13_pg_suite.sql` designed for execution on disposable test database instances to independently verify DDL, constraints, triggers, and procedure calls.

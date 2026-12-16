# Phase 2.5 — Architecture Version 3.6 to Version 3.7 Change Log

This document records the exact architectural changes between Version 3.6 and Version 3.7 of the Phase 2.5 Architecture Specification, remediating independent review findings **C34 through C39**.

---

## 1. Executive Summary of Remediations (C34–C39)

| Finding | Severity | Root Cause in V3.6 | Architectural Remediation in V3.7 | Primary Sections |
| :--- | :--- | :--- | :--- | :--- |
| **C34: RFC 8785 negative zero vector is incorrect** | Cryptographic Defect | Vector 3 serialized `-0.0` as `0.0`. In RFC 8785 / ECMAScript 6 Section 7.1.12.1, negative zero must serialize as integer `0`. | Corrected Vector 3: `{"zero_neg": 0}`. Updated byte length (64 bytes), canonical output, and SHA-256 digest (`8ff56bb7caa56d2d02429cd7bd91ef0ff11ef7be398427b29e9084348f5a9dd6`). | Section 9.4 |
| **C35: Unicode normalization vector does not test normalization** | Specification Gap | Vector 6 displayed length integers and already-normalized string rather than demonstrating raw NFD decomposition transformed to NFC. | Provided raw NFD input code points (`U+0065 U+0301 U+0063 U+006F U+006C U+0065`), UTF-8 byte sequences, NFC output (`U+00E9 ...`), and proven identical JCS bytes and SHA-256 digest (`bf7b77bf...`). Clarified that NFC normalization is an AgentOps application boundary pre-condition. | Section 9.1, 9.4 |
| **C36: Sweeper role execution semantics incomplete & RLS ordering** | Operational Defect | `agentops_sweeper_user` was `NOINHERIT` without specifying `SET ROLE` connection initialization; `transition_expire` queried `public.agents` before setting tenant RLS context. | Specified exact connection pool sequence (`SET ROLE agentops_sweeper_worker;`); documented runtime role containment; re-ordered `transition_expire` to set `set_config('app.tenant_id', ...)` *before* validating tenant existence against `public.agents`. | Section 4.1, 4.2, 7.8 |
| **C37: Outbox execution guarantees overclaimed** | Distributed Systems Flaw | Claimed database leases prevent duplicate execution, ignoring that network calls in-flight cannot be retracted upon lease expiration. | Formally classified delivery guarantees: internal at-least-once outbox dispatch; external effectively-once via downstream idempotency tokens or fencing tokens; non-idempotent uncertain state with automated retry lockout and manual reconciliation. | Section 10.1, 10.2 |
| **C38: Separate approval consumption and outbox creation** | Atomicity Blocker | Approval consumption and outbox dispatch creation were described as separate statements, risking desynchronization on application crash. | Unified into a single atomic PostgreSQL `SECURITY DEFINER` stored procedure `public.transition_consume_and_dispatch`: validates assertions, consumes approval, writes execution ID, inserts outbox record, and logs audit events in one ACID transaction. | Section 7.7, 10.3 |
| **C39: Outbox constraints, state invariants & reconciliation** | Relational Integrity | `public.tool_execution_dispatches` lacked state-specific column check constraints, retry bounds, and operator reconciliation authorization. | Added comprehensive multi-state check constraints (`ck_tool_dispatches_state_invariants`), retry limits ($0 \le \text{retry} \le \text{max} \le 10$), immutability triggers, and formal `reconcile_uncertain_dispatch` function restricted to `agentops_admin`. | Section 5.1.5, 10.4–10.7 |

---

## 2. Table-by-Table DDL & Constraint Updates

### 2.1 `public.tool_execution_dispatches` (Hardened DDL)
- Enforced composite foreign key referencing `public.approvals (tenant_id, approval_id)` with `ON DELETE RESTRICT`.
- Added strict multi-state check constraint `ck_tool_dispatches_state_invariants`:
  - `ready`: `worker_id IS NULL AND lease_token IS NULL AND claimed_at IS NULL AND lease_expires_at IS NULL AND completed_at IS NULL AND uncertain_at IS NULL`.
  - `claimed`: `worker_id IS NOT NULL AND lease_token IS NOT NULL AND claimed_at IS NOT NULL AND lease_expires_at IS NOT NULL AND completed_at IS NULL AND uncertain_at IS NULL`.
  - `in_flight`: `worker_id IS NOT NULL AND lease_token IS NOT NULL AND claimed_at IS NOT NULL AND lease_expires_at IS NOT NULL AND dispatched_at IS NOT NULL AND completed_at IS NULL AND uncertain_at IS NULL`.
  - `completed`: `completed_at IS NOT NULL AND result IS NOT NULL AND error_message IS NULL AND uncertain_at IS NULL`.
  - `failed_retryable`: `error_message IS NOT NULL AND completed_at IS NULL AND retry_count < max_retries`.
  - `dead_letter`: `error_message IS NOT NULL AND completed_at IS NULL AND retry_count >= max_retries`.
  - `uncertain`: `is_idempotent = FALSE AND uncertain_at IS NOT NULL AND completed_at IS NULL`.
- Added retry bounds constraint: `retry_count >= 0 AND max_retries >= 1 AND max_retries <= 10`.
- Added immutability trigger `trg_protect_dispatch_terminal_states`: prevents mutations to `completed` or `dead_letter` records.

---

## 3. Stored Procedure & Operational Updates

### 3.1 Unified `public.transition_consume_and_dispatch` (C38)
Replaces standalone `transition_consume` to guarantee database-enforced atomicity between approval consumption and outbox dispatch:
1. Validates actor assertion token for consumer agent.
2. Checks consumer agent status (`active`) and permissions (`tools:execute` via `public.agent_has_permission`).
3. Acquires row lock `FOR UPDATE` on `public.approvals`.
4. Validates approval status = `'approved'`, expiry time (`expires_at > clock_timestamp()`), and execution binding matches.
5. Updates `public.approvals`: sets `status = 'consumed'`, `consumed_at = clock_timestamp()`, `consumed_by_agent_id`, `consumed_by_execution_id`.
6. Inspects `ROW_COUNT = 1`.
7. Inserts outbox record into `public.tool_execution_dispatches` with status `'ready'`.
8. Inserts immutable audit event into `public.approval_events`.
9. Commits all operations atomically.

### 3.2 Sweeper Role Connection & Query Ordering (C36)
- **Connection Initialization:** The sweeper connection pool connects as `agentops_sweeper_user` and executes:
  `SET ROLE agentops_sweeper_worker;`
  This succeeds because `agentops_sweeper_user` is a member of `agentops_sweeper_worker`.
- **Runtime Isolation:** `REVOKE agentops_sweeper_worker FROM PUBLIC, agentops_runtime;` ensures `agentops_runtime` cannot execute `SET ROLE agentops_sweeper_worker`.
- **Query Ordering in `transition_expire`:**
  1. Validate arguments (`p_tenant_id IS NOT NULL`, `1 <= p_batch_size <= 1000`).
  2. Set transaction-local RLS context: `PERFORM set_config('app.tenant_id', p_tenant_id, true);`.
  3. Validate tenant existence: `PERFORM 1 FROM public.agents WHERE tenant_id = p_tenant_id LIMIT 1;`. (Succeeds because RLS context is already active).
  4. Lock candidate rows with `FOR UPDATE SKIP LOCKED`.
  5. Conditionally update status to `'expired'` with `ROW_COUNT = 1` checks.
  6. Insert system audit events (`actor_type = 'system'`, `actor_id = NULL`).

### 3.3 Operator Reconciliation Function (C39)
`public.reconcile_uncertain_dispatch(p_dispatch_id, p_resolution, p_operator_actor_id, p_reconciliation_notes)`:
- Strictly restricted to `agentops_admin` (`pg_has_role(session_user, 'agentops_admin', 'MEMBER')`).
- Only valid when current `dispatch_status = 'uncertain'`.
- Legal resolutions: `'mark_completed'` or `'mark_dead_letter'`.
- Enforces audit trail logging in `public.approval_events`.

---

## 4. Cryptographic Test Vector Updates

### 4.1 Vector 3 (RFC 8785 Floating-Point & Negative Zero)
- Input: `{"zero_neg": -0.0, "int_val": 42, "float_val": 1.25, "scientific": 0.0001}`
- RFC 8785 Canonical JCS Bytes: `{"float_val":1.25,"int_val":42,"scientific":0.0001,"zero_neg":0}`
- Byte Length: 64 bytes
- SHA-256 Digest: `8ff56bb7caa56d2d02429cd7bd91ef0ff11ef7be398427b29e9084348f5a9dd6`

### 4.2 Vector 6 (Unicode Decomposition to Precomposition Pipeline)
- Decomposed Input (NFD): `"e\u0301cole"` (Code points: `U+0065 U+0301 U+0063 U+006F U+006C U+0065`, UTF-8 bytes: `65 cc 81 63 6f 6c 65`, 7 bytes).
- Un-normalized JCS Bytes: `{"term":"e\u0301cole"}` (18 bytes, SHA-256: `5b1c50700857cd9892b2ffdff4315ae53210241bb5ec674395e91477a3bce833`).
- Normalized Input (NFC): `"école"` (Code points: `U+00E9 U+0063 U+006F U+006C U+0065`, UTF-8 bytes: `c3 a9 63 6f 6c 65`, 6 bytes).
- Normalized JCS Bytes: `{"term":"école"}` (17 bytes, SHA-256: `bf7b77bfb7cfb1094ab1ca86787369e601178b558b82c6268f26727b3326fb5a`).
- Verification: Demonstrates that passing NFD input through the AgentOps Value Normalization step transforms it to NFC, guaranteeing identical canonical bytes and SHA-256 digest (`bf7b77bf...`).

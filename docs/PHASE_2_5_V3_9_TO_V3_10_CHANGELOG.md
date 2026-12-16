# Phase 2.5 Architecture Changelog — Version 3.9 to Version 3.10
## Persistent Approval System & Outbox Execution Engine

---

## 1. Executive Summary

Version 3.10 of the **AgentOps Phase 2.5 Architecture Specification** resolves independent architecture review findings **C56 through C70**, completing the transition from conceptual outbox and lifecycle designs to a cryptographically authenticated, tenant-isolated, fail-closed database architecture.

All changes in Version 3.10 are **strictly architectural documentation and verification models**. The baseline Phase 2.4 deployment (`881bcb83d7fa (head)`, 196 passing tests, 10/10 RLS audit checks) remains completely untouched.

---

## 2. Detailed Remediation Changelog (C56 – C70)

### C56 — Cryptographically Authenticated Operator Identity
- **Finding:** Stored procedure `transition_consume_and_dispatch` accepted `p_operator_id` and `p_caller_tenant_id` as plaintext arguments without cryptographic verification. A caller with `EXECUTE` privileges could impersonate any active operator or supply an arbitrary tenant context.
- **Remediation in V3.10:**
  1. Replaced plaintext operator arguments with mandatory `p_assertion_jwt TEXT`.
  2. Stored procedure calls `public.verify_and_consume_actor_assertion(p_assertion_jwt, 'approval:consume')`.
  3. Operator identity and tenant context are derived strictly from the cryptographically verified JWT payload (`tid` -> tenant_id, `sub` -> operator_id, `actor_type` -> `'operator'`).
  4. Enforced database session cross-check: `current_setting('app.current_tenant_id', true)` must equal the assertion's `tid`.
  5. Verified the operator against `public.operators` for `is_active = TRUE AND is_revoked = FALSE`.
  6. Nonce replay protection via `public.actor_assertions` table.

### C57 — Exact Immutable Execution Binding
- **Finding:** Stored procedure validated only a subset of execution binding fields, permitted missing fields, failed to verify the recomputed argument hash against the approval record's persisted hash, and allowed client-side random execution ID fallbacks.
- **Remediation in V3.10:**
  1. Standardized on strict `ExecutionBindingV1` schema (exactly 8 keys: `binding_version`, `tenant_id`, `approval_id`, `execution_id`, `tool_name`, `tool_version`, `contract_digest`, `canonical_argument_hash`). Extra keys are rejected.
  2. Mandated non-null `execution_id` ($\ge 8$ chars, regex `^[a-zA-Z0-9_\-\.]{8,128}$`). Disallowed random fallback generation.
  3. Recomputed canonical argument hash directly from persisted arguments: `v_recomputed_hash := encode(sha256(public.canonical_json(v_rec.arguments)::bytea), 'hex')`.
  4. Compared `v_recomputed_hash` with `v_rec.canonical_argument_hash` AND with `p_execution_binding ->> 'canonical_argument_hash'`.
  5. Verified all 8 binding fields against the locked approval record and authoritative registry.

### C58 — Authoritative Tool-Registry Validation
- **Finding:** Tool registry lookup failed to compare `contract_digest` with the approved contract, and did not verify idempotency or retry policy against values captured at approval creation.
- **Remediation in V3.10:**
  1. `public.approvals` persists `tool_version`, `contract_digest`, `is_idempotent`, and `max_retries` captured from `public.tool_registry` at approval creation.
  2. At consumption, re-queried `public.tool_registry` for `(tenant_id, tool_name, tool_version)`.
  3. Verified `status = 'active'` (or `'deprecated'` within deprecation grace window; strictly rejected `'disabled'`).
  4. Verified `registry.contract_digest = approval.contract_digest`. Mismatches raise `TOOL_CONTRACT_CHANGED`.
  5. Verified `registry.is_idempotent = approval.is_idempotent`. Mismatches raise `TOOL_IDEMPOTENCY_CHANGED`.
  6. Verified `registry.max_retries = approval.max_retries`. Mismatches raise `TOOL_RETRY_POLICY_CHANGED`.

### C59 — Safe Handling of Expired In-Flight Work
- **Finding:** `dispatch_claim` treated expired `claimed` and expired `in_flight` dispatches alike, allowing non-idempotent in-flight operations whose workers timed out or crashed to be automatically reclaimed and re-executed, violating execution safety.
- **Remediation in V3.10:**
  1. Partitioned claim queries:
     - `status = 'ready'`: New work, safe to claim.
     - `status = 'failed_retryable'`: Known failed retryable work, safe to claim.
     - `status = 'claimed' AND lease_expires_at < v_now AND execution_started_at IS NULL`: Worker crashed before execution started, safe to reclaim.
     - `status = 'in_flight' AND lease_expires_at < v_now AND is_idempotent = TRUE`: Idempotent tool, safe to retry under downstream contract.
  2. Explicitly excluded non-idempotent in-flight work (`is_idempotent = FALSE AND execution_started_at IS NOT NULL`) from automatic worker reclaim.
  3. `dispatch_recover_stale_leases` automatically transitions expired non-idempotent in-flight dispatches to `'uncertain'`.
  4. Added `dispatch_reconcile_uncertain` requiring authenticated operator assertion and proof to resolve uncertain dispatches.

### C60 — Lease-Valid Completion and Worker Mutation
- **Finding:** `dispatch_complete` did not verify `status = 'in_flight'` or `lease_expires_at > clock_timestamp()`, permitting expired leases to complete dispatches if no other worker had reclaimed them.
- **Remediation in V3.10:**
  1. Updated all worker mutation procedures (`dispatch_mark_in_flight`, `dispatch_heartbeat`, `dispatch_complete`, `dispatch_fail_retryable`) to enforce:
     - `status = <expected_status>`
     - `claimed_by_worker_id = v_worker_id`
     - `lease_token = p_lease_token`
     - `fencing_counter = p_fencing_counter`
     - `lease_expires_at > clock_timestamp()` (lease must be currently unexpired).
  2. Enforced `GET DIAGNOSTICS v_rows = ROW_COUNT; IF v_rows <> 1 THEN RETURN FALSE;`.

### C61 — Tenant-Safe Relational Integrity
- **Finding:** Foreign keys on `approval_events`, `approvals`, and `tool_execution_dispatches` used single-column IDs, permitting cross-tenant foreign key associations if application queries contained bugs.
- **Remediation in V3.10:**
  1. Added composite unique constraints on parent tables:
     - `public.approvals(tenant_id, approval_id)`
     - `public.agents(tenant_id, agent_id)`
     - `public.operators(tenant_id, operator_id)`
  2. Converted all foreign keys to composite tenant-aware keys:
     - `approval_events(tenant_id, approval_id) -> approvals(tenant_id, approval_id)`
     - `approval_events(tenant_id, agent_actor_id) -> agents(tenant_id, agent_id)`
     - `approval_events(tenant_id, operator_actor_id) -> operators(tenant_id, operator_id)`
     - `tool_execution_dispatches(tenant_id, approval_id) -> approvals(tenant_id, approval_id)`
  3. Database constraint physically prevents cross-tenant records.

### C62 — Complete Outbox State Invariants
- **Finding:** Check constraints did not enforce exhaustive column value combinations across all 7 outbox states.
- **Remediation in V3.10:**
  1. Replaced `ck_tool_dispatches_state_invariants` with an exhaustive specification for each state:
     - `ready`: null lease, worker, execution timestamps, error, result.
     - `claimed`: non-null lease, worker, expiry; null execution started/completed, result, error.
     - `in_flight`: non-null lease, worker, expiry, execution_started_at; null completed, result.
     - `completed`: non-null execution_completed_at, result_payload; cleared lease and worker; started <= completed.
     - `failed_retryable`: non-null error; retry_count < max_retries; cleared lease and worker.
     - `dead_letter`: non-null error; retry_count >= max_retries; cleared lease and worker.
     - `uncertain`: is_idempotent = FALSE; non-null error, execution_started_at; cleared lease and worker.
  2. Bounded numeric fields: `fencing_counter >= 0`, `retry_count >= 0`, `max_retries BETWEEN 0 AND 10`.

### C63 — Worker Identity and Claim Authorization
- **Finding:** `dispatch_claim` accepted caller-supplied worker ID and lease duration without validation against an active worker registry or duration bounds.
- **Remediation in V3.10:**
  1. Created `public.registered_workers(worker_id, worker_type, assigned_tenant_id, is_active, min_lease_duration_seconds, max_lease_duration_seconds)`.
  2. `dispatch_claim` validates `p_worker_id` against active registered workers.
  3. Enforced tenant-scoped worker boundaries (`worker_type = 'tenant_scoped'` requires `tenant_id = assigned_tenant_id`).
  4. Clamped lease duration between worker's minimum (e.g. 10s) and maximum (e.g. 300s).

### C64 — Conditional Lifecycle Mutations
- **Finding:** Updates in `transition_consume_and_dispatch` and `transition_expire` used single-column predicates and did not explicitly check prior state in the UPDATE statement.
- **Remediation in V3.10:**
  1. Every lifecycle UPDATE includes `approval_id = p_approval_id AND tenant_id = v_tenant_id AND status = v_expected_status`.
  2. Enforced `GET DIAGNOSTICS v_rows = ROW_COUNT; IF v_rows <> 1 THEN RAISE EXCEPTION ...`.
  3. Atomic event insertion within the exact same transaction.

### C65 — SECURITY DEFINER and Privilege Hardening
- **Finding:** Missing detailed role ownership, default privileges, trusted search paths, and complete privilege graph.
- **Remediation in V3.10:**
  1. Dedicated `NOLOGIN` role `agentops_definer` owns all stored procedures.
  2. `SET search_path = public, pg_temp;` with all objects explicitly qualified as `public.<table_name>`.
  3. `REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;`.
  4. Specific `EXECUTE` grants to `agentops_runtime`, `agentops_sweeper_worker`, and `agentops_admin`.
  5. Created comprehensive SQL Privilege and Integrity Matrix document.

### C66 — Retry and Failure Lifecycle
- **Finding:** Retry increment timing, dead-letter transitions, and non-idempotent failure policies were not explicitly defined in a single lifecycle procedure.
- **Remediation in V3.10:**
  1. Defined complete `dispatch_fail_retryable` procedure.
  2. Non-idempotent failures after execution started transition immediately to `'uncertain'` (no retry).
  3. Idempotent failures increment `retry_count`. If `retry_count >= max_retries`, transitions to `'dead_letter'`; otherwise to `'failed_retryable'`.

### C67 — Complete Procedure Suite
- **Finding:** Previous versions provided excerpts or partial procedure suites.
- **Remediation in V3.10:**
  1. Published complete, production-ready SQL bodies for all 14 functions/procedures and 3 triggers in Section 7 and 10 of the architecture document.

### C68 — Security-Denial Metadata Controls
- **Finding:** Denial events logged raw caller-supplied JSON and hashes without size limits or field allowlisting.
- **Remediation in V3.10:**
  1. Created strict metadata allowlist: `attempted_field`, `error_type`, `received_length`, `received_type`.
  2. Disallowed raw arguments or execution payloads in `security_denial_events`.
  3. Truncated logged strings to $\le 256$ chars and serialized JSON to $\le 1024$ bytes.

### C69 — Idempotency-Token Interoperability
- **Finding:** JCS canonical JSON envelope was only tested for a single happy-path case.
- **Remediation in V3.10:**
  1. Generated 8 comprehensive test vectors covering empty strings, 128-char maximum identifiers, escaped characters (`\n`, `\t`, `"`, `\\`), non-BMP Unicode (emojis `🚀`, accents `é`, CJK `你好`), and key ordering.
  2. Cross-verified identical byte-for-byte SHA-256 digests between Python and PostgreSQL.

### C70 — PostgreSQL Cryptographic and Canonicalization Dependencies
- **Finding:** PostgreSQL environment dependencies (`canonical_json`, `sha256`, `pgcrypto`) were assumed rather than formally specified.
- **Remediation in V3.10:**
  1. Documented dependency on PostgreSQL standard `pgcrypto` extension (`CREATE EXTENSION IF NOT EXISTS pgcrypto WITH SCHEMA public;`).
  2. Formally specified recursive `public.canonical_json(JSONB)` implementation compliant with RFC 8785.
  3. Validated compatibility on PostgreSQL 15, 16, and 17.

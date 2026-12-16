# Phase 2.5 Architecture Changelog — Version 3.10 to Version 3.11
## Persistent Approval System & Outbox Execution Engine

---

## 1. Executive Summary

Version 3.11 of the **AgentOps Phase 2.5 Architecture Specification** comprehensively resolves independent review findings **C71 through C86**, hardening authentication, authorization, concurrency row-locking, outbox retry tracking, and relational integrity.

All changes in Version 3.11 are **strictly architectural documentation and verification models**. Application code under `app/`, Alembic migrations, and the PostgreSQL database remain untouched. Phase 2.4 baseline is strictly preserved at `881bcb83d7fa`.

---

## 2. Detailed Remediation Changelog (C71 – C86)

### C71 — Null-Safe JWT Claim Validation & Timestamp Policy
- **Finding:** PL/pgSQL claim checks using `<>` evaluated to `NULL` (falsy) on missing claims, allowing malformed JWTs to bypass exception branches. Expiry checks evaluated to `NULL` if `exp` or `iat` was absent.
- **Remediation in V3.11:**
  1. Converted every header and payload claim comparison to null-safe `IS DISTINCT FROM`.
  2. Enforced explicit `IS NULL` checks for `v_kid`, `v_tid`, `v_sub`, `v_act_type`, `v_act`, `v_jti`, `v_iat`, and `v_exp`.
  3. Enforced strict timestamp ordering: `v_exp <= v_iat` raises `INVALID_ASSERTION_TIMESTAMPS`.
  4. Enforced maximum token lifetime: `v_exp > (v_iat + interval '300 seconds')` raises `ASSERTION_LIFETIME_EXCEEDED`.
  5. Enforced clock-skew tolerance of at most 5 seconds.

### C72 — Retired Assertion Key Grace Period Null-Safe Evaluation
- **Finding:** If an assertion key had `status = 'retired'` with `retirement_grace_deadline = NULL`, `v_now > deadline` evaluated to `NULL`, permitting retired keys with missing deadlines to be accepted.
- **Remediation in V3.11:**
  Enforced strict fail-closed evaluation:
  ```sql
  IF NOT FOUND OR 
     (v_key_record.status IS DISTINCT FROM 'active' AND 
      (v_key_record.status IS DISTINCT FROM 'retired' OR 
       v_key_record.retirement_grace_deadline IS NULL OR 
       v_now > v_key_record.retirement_grace_deadline)) THEN
      RAISE EXCEPTION 'INVALID_OR_REVOKED_ASSERTION_KEY';
  END IF;
  ```

### C73 — Authoritative Agent Registry & Permission Validation
- **Finding:** Stored procedure validated operator identity in `public.operators`, but did not check `public.agents` when `actor_type = 'agent'`, accepting any valid HMAC without checking if the agent was active or possessed consume permissions.
- **Remediation in V3.11:**
  When `v_caller.actor_type = 'agent'`:
  1. Acquired a row lock on `public.agents`:
     `SELECT * INTO v_agent_rec FROM public.agents WHERE tenant_id = v_caller.tenant_id AND agent_id = v_caller.actor_id::uuid FOR SHARE;`
  2. Verified `v_agent_rec.is_active = TRUE`. If inactive or missing, logged security denial and returned `AGENT_NOT_ACTIVE`.
  3. Verified `public.agent_has_permission(v_agent_rec.permissions, 'approval:consume') = TRUE`. If not granted, logged security denial and returned `INSUFFICIENT_PERMISSIONS`.

### C74 — Cryptographic Worker Authentication & Identity Verification
- **Finding:** `dispatch_claim` accepted `p_worker_id TEXT` directly without verifying caller identity. Any caller with `EXECUTE` could impersonate another registered worker.
- **Remediation in V3.11:**
  1. Replaced plaintext `p_worker_id` with `p_worker_assertion_jwt TEXT`.
  2. Verified worker assertion via `public.verify_and_consume_actor_assertion(p_worker_assertion_jwt, 'dispatch:claim')`, extracting authenticated worker ID and consuming JTI nonce.
  3. Locked registered worker record with `FOR SHARE`:
     `SELECT * INTO v_worker FROM public.registered_workers WHERE worker_id = v_worker_id AND is_active = TRUE FOR SHARE;`
  4. Eliminated worker identity spoofing.

### C75 — Approved Retry Policy Invariant Enforcement
- **Finding:** Stored procedure copied `v_tool.max_retries` into the outbox dispatch without verifying that it matched the approved `approvals.max_retries`. A registry update after approval could silently alter the retry budget.
- **Remediation in V3.11:**
  1. Added verification: `IF v_tool.max_retries IS DISTINCT FROM v_rec.max_retries THEN ... RETURN 'TOOL_RETRY_POLICY_CHANGED'; END IF;`.
  2. Outbox dispatch strictly receives the approved retry policy: `max_retries = v_rec.max_retries`.

### C76 — Immutable Dispatch Attempt History
- **Finding:** When an expired in-flight idempotent dispatch or failed retry was reclaimed, resetting `execution_started_at` and `last_error` erased the record of prior execution attempts.
- **Remediation in V3.11:**
  1. Created append-only history table `public.tool_execution_dispatch_attempts`:
     `(attempt_id, dispatch_id, tenant_id, attempt_number, worker_id, fencing_counter, started_at, completed_at, outcome, last_error, is_uncertain, created_at)`.
  2. `dispatch_mark_in_flight` records an attempt row upon execution start.
  3. `dispatch_complete` and `dispatch_fail_retryable` update the attempt record with completion timestamp, terminal outcome, and error diagnostics.
  4. Every execution attempt is durably preserved across reclaims and retries.

### C77 — Global vs Tenant Worker Authorization Scope
- **Finding:** The authorization model for `global_pool` workers was not formally documented or audited.
- **Remediation in V3.11:**
  1. Restricted `global_pool` worker registration to the `agentops_admin` role.
  2. Tenant-scoped workers are strictly confined: `d.tenant_id = v_worker.assigned_tenant_id`.
  3. Worker registration and status transitions are audited in `public.worker_audit_events`.

### C78 — Strict Base64URL Padding & Decoding
- **Finding:** JWT segment decoding did not account for standard padding calculations.
- **Remediation in V3.11:**
  Added defensive padding normalization:
  `v_pad := (4 - (length(v_seg) % 4)) % 4; v_b64 := v_seg || repeat('=', v_pad);`
  Trapped decoding errors inside a defensive exception block.

### C79 — Constant-Time Cryptographic Verification
- **Finding:** Signature verification used standard SQL equality, which is susceptible to timing side-channels in software environments.
- **Remediation in V3.11:**
  Implemented constant-time byte string verification in PL/pgSQL:
  `public.constant_time_bytes_equal(BYTEA, BYTEA)` iterating across all bytes using XOR accumulation without early termination.

### C80 — Hardened Search Path & Catalog Pinning
- **Finding:** `search_path = public, pg_temp` allowed system function shadowing.
- **Remediation in V3.11:**
  Configured `SET search_path = pg_catalog, public, pg_temp;` on all `SECURITY DEFINER` procedures, pinning system built-ins first. Fully schema-qualified all application objects.

### C81 — Execution Binding Object Type Guard
- **Finding:** Calling `jsonb_object_keys(p_execution_binding)` on a non-object JSON value (array or scalar) raised an unhandled database exception.
- **Remediation in V3.11:**
  Added guard:
  `IF jsonb_typeof(p_execution_binding) IS DISTINCT FROM 'object' THEN ... RETURN 'MALFORMED_EXECUTION_BINDING'; END IF;`.

### C82 — Tool Registry Row Lock
- **Finding:** Tool registry read was vulnerable to race conditions if an administrator updated tool status during dispatch.
- **Remediation in V3.11:**
  Acquired a shared lock: `SELECT * INTO v_tool FROM public.tool_registry ... FOR SHARE;`.

### C83 — Bounded Retry Accounting
- **Finding:** Retry increments and dead-letter transitions were spread across multiple functions.
- **Remediation in V3.11:**
  Unified retry accounting in `dispatch_fail_retryable`: increments `retry_count`, transitions to `failed_retryable` if `< max_retries`, or `dead_letter` if `>= max_retries`.

### C84 — Return Contract Digest in Dispatch Claim
- **Finding:** Worker claim output omitted `contract_digest`, preventing workers from validating contract integrity prior to tool invocation.
- **Remediation in V3.11:**
  Added `contract_digest TEXT` to `dispatch_claim` return signature.

### C85 — Audit Event Immutability & Access Policies
- **Finding:** Integrity properties and immutability rules were not formally defined for audit tables.
- **Remediation in V3.11:**
  Created `trg_prevent_audit_update_delete` triggers on `public.approval_events`, `public.security_denial_events`, and `public.tool_execution_dispatch_attempts`. Revoked `UPDATE`, `DELETE`, and `TRUNCATE` from all roles.

### C86 — Unambiguous Consumed Actor Identity
- **Finding:** `consumed_by TEXT` in `public.approvals` did not distinguish between agents and operators.
- **Remediation in V3.11:**
  Replaced with:
  `consumed_by_actor_type TEXT NOT NULL CHECK (consumed_by_actor_type IN ('agent', 'operator'))`,
  `consumed_by_agent_id UUID NULL REFERENCES public.agents(tenant_id, agent_id)`,
  `consumed_by_operator_id TEXT NULL REFERENCES public.operators(tenant_id, operator_id)`.
  Enforced mutual exclusivity via check constraint.

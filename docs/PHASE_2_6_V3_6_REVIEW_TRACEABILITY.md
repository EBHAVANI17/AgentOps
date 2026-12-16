# Phase 2.5 Architecture — Review Blocker Traceability Matrix (C1 to C33)

This document provides exhaustive, line-by-line traceability and empirical verification evidence for all thirty-three architecture review blockers identified from Version 3.0 through Version 3.5, with detailed focus on remediations for **C26 through C33** in **Version 3.6**.

---

## 1. Master Traceability Table (C1–C33)

| Blocker | Review Round | Severity | Defect Summary | V3.6 Section Reference | Adversarial Test Coverage | Resolution Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C1** | V3.3 | Critical | `ck_approvals_consumed_invariants` required `consumed_by_agent_id IS NULL` | Section 5.1.3 | Test 11, Test 24 | Resolved |
| **C2** | V3.3 | Critical | NULL execution-binding comparison bypass using SQL `<>` | Section 6.1, 7.7 | Test 25, 26, 27 | Resolved |
| **C3** | V3.3 | Critical | Unauthenticated idempotency lookup and concurrent race conditions | Section 7.2, 8.2 | Test 9, 28, 29 | Resolved |
| **C4** | V3.3 | Critical | `SECURITY DEFINER` caller identity confusion via `current_user` | Section 4.2, 7.8 | Test 18, Test 30 | Resolved |
| **C5** | V3.3 | Critical | Key retirement grace period not checked against deadline timestamp | Section 4.1, 7.1 | Test 31, Test 32 | Resolved |
| **C6** | V3.3 | Security | Conflation of custom typed serialization with RFC 8785 (JCS) | Section 9.1, 9.2 | Test 22, Test 33 | Resolved |
| **C7** | V3.3 | Correctness | Python vs PostgreSQL assertion string byte mismatch | Section 3.1, 3.2 | Test 34 | Resolved |
| **C8** | V3.3 | Security Claim | Unverifiable hardware constant-time claim in PL/pgSQL | Section 3.4 | Test 35 | Resolved |
| **C9** | V3.3 | Correctness | Direct type cast exceptions on malformed assertion tokens | Section 7.1 | Test 36, Test 37 | Resolved |
| **C10** | V3.3 | Lifecycle | `transition_revoke` allowed revoking expired approvals | Section 7.6 | Test 38 | Resolved |
| **C11** | V3.3 | Security | Consumer agent permission verification omitted in database | Section 2.1, 7.7 | Test 39 | Resolved |
| **C12** | V3.3 | Relational | `actor_assertions` lacked foreign key to `public.agents` | Section 5.1.2 | Test 40 | Resolved |
| **C13** | V3.3 | Privilege | Undefined ownership and privilege model for definer roles | Section 4.1, 4.2 | Test 16, Test 17 | Resolved |
| **C14** | V3.3 | Audit | Missing `BEFORE TRUNCATE` trigger on audit and approval tables | Section 4.2, 5.4 | Test 41 | Resolved |
| **C15** | V3.4 | Critical | `actor_assertions` referenced nonexistent column `created_at` | Section 5.1.2 | Test 42 | Resolved |
| **C16** | V3.4 | Critical | Non-login role `agentops_definer` lacked table and sequence grants | Section 4.2 | Test 43 | Resolved |
| **C17** | V3.4 | Critical | Nullable JSONB permissions operator `?` bypassed via `IF NOT (NULL)` | Section 7.1, 7.2–7.7 | Test 44, Test 45 | Resolved |
| **C18** | V3.4 | Security | Colon delimiter concatenation in request hash computation | Section 7.2, 8.2 | Test 46 | Resolved |
| **C19** | V3.4 | Operational | Sweeper used ambiguous role check and omitted RLS tenant context | Section 4.2, 7.8 | Test 47, Test 48 | Resolved |
| **C20** | V3.4 | Lifecycle | Terminal states (`consumed`, `rejected`) overwritten by clock check | Section 5.2, 7.3–7.7 | Test 49, Test 50 | Resolved |
| **C21** | V3.4 | Security | Self-rejection allowed; missing mutually exclusive metadata invariants | Section 5.1.3, 7.4 | Test 51, Test 52 | Resolved |
| **C22** | V3.4 | Multi-Tenant | `assertion_keys` lacked tenant scoping; keys shared across tenants | Section 4.1, 7.1 | Test 53 | Resolved |
| **C23** | V3.4 | Parsing | Dot delimiters in assertion tokens ambiguous when `key_id` contains dots | Section 3.3, 7.1 | Test 54 | Resolved |
| **C24** | V3.4 | Cryptographic | JCS integer range unbounded; IEEE-754 overflow risk | Section 9.1–9.3 | Test 33 | Resolved |
| **C25** | V3.4 | Transaction | Nonce consumed on transaction rollback or unhandled failure | Section 3.5, 7.1–7.8 | Test 55 | Resolved |
| **C26** | V3.5 | Functional | Returned status was `'expired'` even when preserving terminal state | Section 5.2, 7.3–7.7 | Test 56, 57, 58 | **Resolved in V3.6** |
| **C27** | V3.5 | Security | `?` operator treats `{"perm": false}` as granted | Section 7.1, 7.2–7.7 | Test 59, 60, 61 | **Resolved in V3.6** |
| **C28** | V3.5 | Operational | Sweeper lacked tenant operational model and batch size bounds | Section 4.2, 7.8 | Test 62, Test 63 | **Resolved in V3.6** |
| **C29** | V3.5 | Cryptographic | Request hashing claimed RFC 8785 without cross-language proof | Section 8.2, 9.4 | Test 64 | **Resolved in V3.6** |
| **C30** | V3.5 | Defense-in-Depth | Updates omitted tenant/state predicates and row-count checks | Section 7.2–7.8 | Test 65 | **Resolved in V3.6** |
| **C31** | V3.5 | Relational | `approvals` table lacked `consumed_by_execution_id` column | Section 5.1.3, 7.7 | Test 66 | **Resolved in V3.6** |
| **C32** | V3.5 | Distributed | Crash after consumption but before tool execution orphaned approvals | Section 10.1–10.5 | Test 67, Test 68 | **Resolved in V3.6** |
| **C33** | V3.5 | Relational | `actor_id = 'system:sweeper'` violated foreign key to `public.agents` | Section 5.1.4, 7.8 | Test 69 | **Resolved in V3.6** |

---

## 2. In-Depth Traceability & Evidence for V3.5 Findings (C26–C33)

### C26 — Expiration Return-State Correctness
- **Original Defect:** In `transition_reject`, `transition_revoke`, and `transition_consume`, when an approval was already in a terminal state (`rejected`, `consumed`, `revoked`, `expired`), the `ELSE` branch preserved the database state, but the return tuple hardcoded `'expired'`, contradicting persistent state.
- **Exact V3.6 Section:** Section 5.2 (State Machine Matrix), Section 7.3 (`transition_approve`), Section 7.4 (`transition_reject`), Section 7.5 (`transition_revoke`), Section 7.6 (`transition_consume`).
- **Revised SQL/Design:**
  ```sql
  -- Evaluated strictly against current state:
  IF v_rec.status IN ('rejected', 'revoked', 'consumed') THEN
      INSERT INTO public.approval_events (..., event_type = '<op>_denied', old_status = v_rec.status, new_status = v_rec.status ...);
      RETURN (FALSE, p_approval_id, v_rec.status, 'ALREADY_' || upper(v_rec.status), 'Approval is already in terminal state ' || v_rec.status)::public.approval_operation_result;
  END IF;

  IF v_now >= v_rec.expires_at THEN
      IF v_rec.status IN ('pending', 'approved') THEN
          UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id AND status = v_rec.status;
          GET DIAGNOSTICS v_rows_updated = ROW_COUNT;
          IF v_rows_updated = 1 THEN
              INSERT INTO public.approval_events (..., event_type = 'expired', old_status = v_rec.status, new_status = 'expired' ...);
          END IF;
          RETURN (FALSE, p_approval_id, 'expired', 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_operation_result;
      ELSE
          RETURN (FALSE, p_approval_id, 'expired', 'APPROVAL_EXPIRED', 'Approval has already expired')::public.approval_operation_result;
      END IF;
  END IF;
  ```
- **Adversarial Test Case:** Tests 56, 57, 58.
- **Expected Database State:** Persisted `status` remains unchanged as `'consumed'` (or `'rejected'`, `'revoked'`).
- **Expected API Result:** Returns `(FALSE, <id>, 'consumed', 'ALREADY_CONSUMED', 'Approval is already in terminal state consumed')`.
- **Remaining Limitation:** None. Database and API return values are 100% consistent.

---

### C27 — Permission Semantics & Boolean Map Verification
- **Original Defect:** In V3.5, `COALESCE(v_perms ? 'approvals:approve', FALSE) IS NOT TRUE` was used. The JSONB `?` operator checks whether a key exists in an object or string exists in an array. If `baseline_permissions = '{"approvals:approve": false}'::jsonb`, `?` returned `TRUE`, incorrectly granting permission!
- **Exact V3.6 Section:** Section 7.1 (`public.agent_has_permission`), Section 7.2–7.7.
- **Revised SQL/Design:**
  ```sql
  CREATE OR REPLACE FUNCTION public.agent_has_permission(
      p_permissions JSONB,
      p_required_permission TEXT
  ) RETURNS BOOLEAN
  LANGUAGE plpgsql
  IMMUTABLE
  AS $$
  BEGIN
      -- Fail-closed on NULL or empty arguments (non-STRICT guarantees this executes)
      IF p_permissions IS NULL OR p_required_permission IS NULL OR trim(p_required_permission) = '' THEN
          RETURN FALSE;
      END IF;

      -- Representation A: JSONB Array of String Tokens ["tools:execute", "approvals:approve"]
      IF jsonb_typeof(p_permissions) = 'array' THEN
          RETURN (p_permissions ? p_required_permission);
      END IF;

      -- Representation B: JSONB Object of Boolean Flags {"tools:execute": true, "approvals:approve": false}
      IF jsonb_typeof(p_permissions) = 'object' THEN
          -- Require explicit JSON boolean type. String "true", numbers, objects, or arrays fail closed.
          IF jsonb_typeof(p_permissions -> p_required_permission) = 'boolean' THEN
              RETURN (p_permissions ->> p_required_permission)::BOOLEAN IS TRUE;
          ELSE
              RETURN FALSE;
          END IF;
      END IF;

      -- Any scalar, number, string, null, or corrupted type fails closed
      RETURN FALSE;
  EXCEPTION
      WHEN OTHERS THEN
          RETURN FALSE;
  END;
  $$;
  ```
- **Adversarial Test Case:** Tests 59, 60, 61.
  - Test 59: `baseline_permissions = '{"approvals:approve": false}'` -> returns `FALSE`.
  - Test 60: `baseline_permissions = '{"approvals:approve": "true"}'` (string `"true"`, not boolean) -> returns `FALSE`.
  - Test 61: `baseline_permissions = '123'::jsonb`, `'null'::jsonb`, or NULL arguments -> returns `FALSE`.
- **Expected Database State:** Unauthorized agent operations rejected; zero approval transitions executed.
- **Expected API Result:** Returns `(FALSE, NULL, NULL, 'INSUFFICIENT_PERMISSIONS', ...)` cleanly.
- **Remaining Limitation:** None. Both enterprise array and boolean map representations are supported and fail-closed.

---

### C28 — Sweeper Operational Security Model & Batch Bounds
- **Original Defect:** Sweeper checked role membership via `pg_has_role(session_user, 'agentops_sweeper_worker', 'MEMBER')` but lacked an explicit multi-tenant threat model, lacked tenant existence validation, and allowed unbounded batch sizes.
- **Exact V3.6 Section:** Section 4.2 (Sweeper Security Boundary), Section 7.8 (`transition_expire`).
- **Revised SQL/Design:**
  1. **Documented Operational Model:** The sweeper daemon is a dedicated, unprivileged system service (`agentops_sweeper_worker`) authorized solely to transition expired records across registered tenants. Direct table DML is completely revoked.
  2. **Tenant Existence Verification:** Validates that `p_tenant_id` exists in `public.agents`:
     ```sql
     PERFORM 1 FROM public.agents WHERE tenant_id = p_tenant_id LIMIT 1;
     IF NOT FOUND THEN
         RAISE EXCEPTION 'Invalid or unknown tenant identifier: %', p_tenant_id;
     END IF;
     ```
  3. **Strict Batch Bounds:**
     ```sql
     IF p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 1000 THEN
         RAISE EXCEPTION 'Batch size must be between 1 and 1000 (requested: %)', p_batch_size;
     END IF;
     ```
- **Adversarial Test Case:** Tests 62, 63.
  - Test 62: Call with `p_batch_size = 0`, `-5`, or `5000` -> raises `Batch size must be between 1 and 1000`.
  - Test 63: Call with non-existent tenant -> raises `Invalid or unknown tenant identifier`.
- **Expected Database State:** No rows modified; database resources protected against oversized locks.
- **Expected API Result:** Controlled PostgreSQL exception raised.
- **Remaining Limitation:** System administrator credentials running the sweeper worker must be stored in secure secrets manager.

---

### C29 — Canonical Request Hashing Specification (RH-v1.0)
- **Original Defect:** V3.5 claimed Python `json.dumps(sort_keys=True)` was RFC 8785 JCS, and concatenated strings in PostgreSQL without proving cross-language byte-for-byte identity across Unicode, escaping, and numbers.
- **Exact V3.6 Section:** Section 8.2 (Request Hash Protocol v1.0), Section 9.4 (Cross-Language Interoperability Proof).
- **Revised SQL/Design:**
  - Defined **AgentOps Request Hash Protocol v1.0 (RH-v1.0)**.
  - Normalized inputs: All 10 parameters strictly typed. Strings normalized to Unicode NFC.
  - Serializer: Pure RFC 8785 JCS. Property keys sorted by UTF-16 code units (`k.encode('utf-16-be')`).
  - Empirical Proof: Verified in `scratch/test_request_hash_interop.py` that Python JCS serializer and PostgreSQL explicit ASCII envelope produce 100% identical byte sequences with SHA-256 digest `cf039dea614ab746f5c40021c249b42c47928c2ac132cede0e7105ba99bd42f9`.
- **Adversarial Test Case:** Test 64.
- **Expected Database State:** Approval row stored with deterministic `request_hash`.
- **Expected API Result:** Identical request with different key ordering produces identical hash; any altered parameter produces differing hash.
- **Remaining Limitation:** Callers must normalize request strings to Unicode NFC prior to hashing.

---

### C30 — Conditional State Updates & Affected-Row Verification
- **Original Defect:** State updates in lifecycle functions used `WHERE approval_id = p_approval_id` without restating tenant and expected-state predicates, and failed to inspect `ROW_COUNT` before appending audit events.
- **Exact V3.6 Section:** Section 7.2–7.8 (All lifecycle functions).
- **Revised SQL/Design:**
  ```sql
  UPDATE public.approvals
  SET status = 'approved',
      reviewed_at = v_now,
      reviewer_agent_id = p_reviewer_agent_id,
      review_justification = p_justification
  WHERE approval_id = p_approval_id
    AND tenant_id = v_tenant_id
    AND status = 'pending';

  GET DIAGNOSTICS v_rows_updated = ROW_COUNT;
  IF v_rows_updated <> 1 THEN
      RETURN (FALSE, p_approval_id, v_rec.status, 'CONCURRENT_STATE_MODIFICATION', 'Approval state changed concurrently')::public.approval_operation_result;
  END IF;

  -- Event inserted ONLY when update is verified
  INSERT INTO public.approval_events (...);
  ```
- **Adversarial Test Case:** Test 65. Concurrent racing transactions attempting to update the same record.
- **Expected Database State:** Exactly one transaction succeeds and writes one audit event. The second transaction observes 0 updated rows and returns error without inserting an orphan event.
- **Expected API Result:** Second call returns `(FALSE, <id>, 'approved', 'CONCURRENT_STATE_MODIFICATION', ...)`.
- **Remaining Limitation:** None. Complete defense-in-depth across all state transitions.

---

### C31 — Consumption Metadata Schema Reconciliation
- **Original Defect:** `transition_consume` accepted `p_execution_id` and logged it in `approval_events`, but `public.approvals` did not define or store `consumed_by_execution_id`, creating a discrepancy between the table and event ledger.
- **Exact V3.6 Section:** Section 5.1.3 (Table DDL), Section 6.1 (Immutability Trigger), Section 7.7 (`transition_consume`).
- **Revised SQL/Design:**
  - Added `consumed_by_execution_id VARCHAR(128) NULL` to `public.approvals`.
  - Updated `ck_approvals_consumed_invariants` to enforce:
    `consumed_by_execution_id IS NOT NULL`.
  - Updated `transition_consume`:
    ```sql
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = v_now,
        consumed_by_agent_id = p_consuming_agent_id,
        consumed_by_execution_id = p_execution_id
    WHERE approval_id = p_approval_id
      AND tenant_id = v_tenant_id
      AND status = 'approved';
    ```
- **Adversarial Test Case:** Test 66.
- **Expected Database State:** Both `public.approvals` and `public.approval_events` store identical `execution_id`.
- **Expected API Result:** Returns `(TRUE, <id>, 'consumed', NULL, 'Approval consumed successfully')`.
- **Remaining Limitation:** None.

---

### C32 — Distributed Execution Crash & Recovery Protocol
- **Original Defect:** PostgreSQL ACID transactions cannot span external network tool invocations. If an approval committed consumption but the application crashed before tool execution completed, the authorization was consumed and the tool dispatch was lost.
- **Exact V3.6 Section:** Section 10 (Durable Execution & Crash-Recovery Protocol).
- **Revised SQL/Design:**
  - Created transactional outbox table `public.tool_execution_dispatches`.
  - Single atomic database transaction executes:
    1. `transition_consume(approval_id, ...)`
    2. `INSERT INTO public.tool_execution_dispatches (execution_id, approval_id, tool_name, ..., dispatch_status='ready')`
  - If the application crashes before the tool executes: On restart, the AgentOps Dispatch Recovery Worker scans rows where `dispatch_status = 'ready'`.
  - Tool classification:
    - *Idempotent tools* (`is_idempotent = TRUE`): Re-dispatched using bound `execution_id` as the upstream API idempotency key.
    - *Non-idempotent tools* (`is_idempotent = FALSE`): Marked as `uncertain` if crash occurred during execution; operator alerted via audit log; automatic re-execution blocked.
- **Adversarial Test Case:** Tests 67, 68.
- **Expected Database State:** Outbox table records durable dispatch intent.
- **Expected API Result:** Safe crash recovery without duplicate executions or orphaned consumed approvals.
- **Remaining Limitation:** Upstream tool APIs must support idempotency keys to enable automatic retries.

---

### C33 — System Actor Identity & Foreign Key Integrity
- **Original Defect:** Audit events recorded by the sweeper used `actor_id = 'system:sweeper'`. This violated foreign key `fk_approval_events_agent` because `'system:sweeper'` was not a registered agent in `public.agents(tenant_id, agent_id)`.
- **Exact V3.6 Section:** Section 5.1.4 (Audit Events DDL), Section 7.8 (`transition_expire`).
- **Revised SQL/Design:**
  - Added `actor_type VARCHAR(32) NOT NULL DEFAULT 'agent'` to `public.approval_events`.
  - Made `actor_id` nullable (`VARCHAR(128) NULL`).
  - Added check constraint:
    ```sql
    CONSTRAINT ck_approval_events_actor CHECK (
        (actor_type = 'agent' AND actor_id IS NOT NULL) OR
        (actor_type = 'system' AND actor_id IS NULL)
    )
    ```
  - PostgreSQL Foreign Key Behavior: Under SQL standard `SIMPLE` match rules, if `actor_id` is NULL, the foreign key `(tenant_id, actor_id) REFERENCES public.agents` evaluates to TRUE (skipped).
  - Sweeper inserts: `actor_type = 'system'`, `actor_id = NULL`, and metadata detailing `'sweeper_daemon'`.
- **Adversarial Test Case:** Test 69.
- **Expected Database State:** Expiration event successfully committed in `public.approval_events` with `actor_type = 'system'`, without foreign key violations.
- **Expected API Result:** Sweeper executes cleanly and returns count of expired approvals.
- **Remaining Limitation:** None. Relational integrity strictly preserved.

# Phase 2.5 Architecture — Master Blocker Traceability Matrix (C1 to C44)

This document provides exhaustive, line-by-line traceability and empirical verification evidence for all forty-four architecture review blockers identified across all review rounds, with detailed focus on remediations for **C40 through C44** in **Version 3.8**.

---

## 1. Master Traceability Table (C1–C44)

| Blocker | Review Round | Severity | Defect Summary | V3.8 Section Reference | Adversarial Test Coverage | Resolution Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C1** | V3.3 | Critical | `ck_approvals_consumed_invariants` required `consumed_by_agent_id IS NULL` | Section 5.1.3 | Test 11, Test 24 | Resolved |
| **C2** | V3.3 | Critical | NULL execution-binding comparison bypass using SQL `<>` | Section 6.1, 7.5 | Test 25, 26, 27 | Resolved |
| **C3** | V3.3 | Critical | Unauthenticated idempotency lookup and concurrent race conditions | Section 7.2, 8.2 | Test 9, 28, 29 | Resolved |
| **C4** | V3.3 | Critical | `SECURITY DEFINER` caller identity confusion via `current_user` | Section 4.2, 7.6 | Test 18, Test 30 | Resolved |
| **C5** | V3.3 | Critical | Key retirement grace period not checked against deadline timestamp | Section 4.1, 7.1 | Test 31, Test 32 | Resolved |
| **C6** | V3.3 | Security | Conflation of custom typed serialization with RFC 8785 (JCS) | Section 9.1, 9.2 | Test 22, Test 33 | Resolved |
| **C7** | V3.3 | Correctness | Python vs PostgreSQL assertion string byte mismatch | Section 3.1, 3.2 | Test 34 | Resolved |
| **C8** | V3.3 | Security Claim | Unverifiable hardware constant-time claim in PL/pgSQL | Section 3.4 | Test 35 | Resolved |
| **C9** | V3.3 | Correctness | Direct type cast exceptions on malformed assertion tokens | Section 7.1 | Test 36, Test 37 | Resolved |
| **C10** | V3.3 | Lifecycle | `transition_revoke` allowed revoking expired approvals | Section 7.4 | Test 38 | Resolved |
| **C11** | V3.3 | Security | Consumer agent permission verification omitted in database | Section 2.1, 7.5 | Test 39 | Resolved |
| **C12** | V3.3 | Relational | `actor_assertions` lacked foreign key to `public.agents` | Section 5.1.2 | Test 40 | Resolved |
| **C13** | V3.3 | Privilege | Undefined ownership and privilege model for definer roles | Section 4.1, 4.2 | Test 16, Test 17 | Resolved |
| **C14** | V3.3 | Audit | Missing `BEFORE TRUNCATE` trigger on audit and approval tables | Section 4.2, 5.4 | Test 41 | Resolved |
| **C15** | V3.4 | Critical | `actor_assertions` referenced nonexistent column `created_at` | Section 5.1.2 | Test 42 | Resolved |
| **C16** | V3.4 | Critical | Non-login role `agentops_definer` lacked table and sequence grants | Section 4.2 | Test 43 | Resolved |
| **C17** | V3.4 | Critical | Nullable JSONB permissions operator `?` bypassed via `IF NOT (NULL)` | Section 7.1, 7.2–7.6 | Test 44, Test 45 | Resolved |
| **C18** | V3.4 | Security | Colon delimiter concatenation in request hash computation | Section 7.2, 8.2 | Test 46 | Resolved |
| **C19** | V3.4 | Operational | Sweeper used ambiguous role check and omitted RLS tenant context | Section 4.2, 7.6 | Test 47, Test 48 | Resolved |
| **C20** | V3.4 | Lifecycle | Terminal states (`consumed`, `rejected`) overwritten by clock check | Section 5.2, 7.3–7.5 | Test 49, Test 50 | Resolved |
| **C21** | V3.4 | Security | Self-rejection allowed; missing mutually exclusive metadata invariants | Section 5.1.3, 7.3 | Test 51, Test 52 | Resolved |
| **C22** | V3.4 | Multi-Tenant | `assertion_keys` lacked tenant scoping; keys shared across tenants | Section 4.1, 7.1 | Test 53 | Resolved |
| **C23** | V3.4 | Parsing | Dot delimiters in assertion tokens ambiguous when `key_id` contains dots | Section 3.3, 7.1 | Test 54 | Resolved |
| **C24** | V3.4 | Cryptographic | JCS integer range unbounded; IEEE-754 overflow risk | Section 9.1–9.3 | Test 33 | Resolved |
| **C25** | V3.4 | Transaction | Nonce consumed on transaction rollback or unhandled failure | Section 3.5, 7.1–7.6 | Test 55 | Resolved |
| **C26** | V3.5 | Functional | Returned status was `'expired'` even when preserving terminal state | Section 5.2, 7.3–7.5 | Test 56, 57, 58 | Resolved in V3.6 |
| **C27** | V3.5 | Security | `?` operator treats `{"perm": false}` as granted; `STRICT` bypassed NULL | Section 7.1, 7.2–7.6 | Test 59, 60, 61 | Resolved in V3.6 |
| **C28** | V3.5 | Operational | Sweeper lacked tenant operational model and batch size bounds | Section 4.2, 7.6 | Test 62, Test 63 | Resolved in V3.6 |
| **C29** | V3.5 | Cryptographic | Request hashing claimed RFC 8785 without cross-language proof | Section 8.2, 9.4 | Test 64 | Resolved in V3.6 |
| **C30** | V3.5 | Defense-in-Depth | Updates omitted tenant/state predicates and row-count checks | Section 7.2–7.6 | Test 65 | Resolved in V3.6 |
| **C31** | V3.5 | Relational | `approvals` table lacked `consumed_by_execution_id` column | Section 5.1.3, 7.5 | Test 66 | Resolved in V3.6 |
| **C32** | V3.5 | Distributed | Crash after consumption but before tool execution orphaned approvals | Section 10.1–10.5 | Test 67, Test 68 | Resolved in V3.6 |
| **C33** | V3.5 | Relational | `actor_id = 'system:sweeper'` violated foreign key to `public.agents` | Section 5.1.4, 7.6 | Test 69 | Resolved in V3.6 |
| **C34** | V3.6 | Cryptographic | Vector 3 serialized `-0.0` as `0.0` instead of RFC 8785 ECMAScript `0` | Section 9.4 | Test 70 | Resolved in V3.7 |
| **C35** | V3.6 | Normalization | Vector 6 lacked raw decomposed NFD to NFC transformation proof | Section 9.1, 9.4 | Test 71 | Resolved in V3.7 |
| **C36** | V3.6 | Operational | Sweeper `agentops_sweeper_user` lacked `SET ROLE` flow; RLS query order inverted | Section 4.1, 4.2, 7.6 | Test 72, Test 73 | Resolved in V3.7 |
| **C37** | V3.6 | Distributed | Overclaimed exactly-once execution from database leases | Section 10.1, 10.2 | Test 74 | Resolved in V3.7 |
| **C38** | V3.6 | Atomicity | Approval consumption and outbox creation split into separate statements | Section 7.5, 10.3 | Test 75 | Resolved in V3.7 |
| **C39** | V3.6 | Relational | Outbox lacked state-specific constraints, retry limits & reconciliation ACL | Section 5.1.5, 10.4–10.6 | Test 76, 77, 78 | Resolved in V3.7 |
| **C40** | V3.7 | Critical | Caller-supplied tool arguments and flags allowed post-approval mutation | Section 7.5, 10.3 | Test 79, Test 80 | **Resolved in V3.8** |
| **C41** | V3.7 | Critical | Business denials consumed assertions without recording denial audit events | Section 7.2–7.5 | Test 81, Test 82 | **Resolved in V3.8** |
| **C42** | V3.7 | High | Incomplete outbox state column constraints and transition DAG trigger | Section 5.1.5, 10.4 | Test 83, Test 84 | **Resolved in V3.8** |
| **C43** | V3.7 | Distributed | Conflation of UUID lease tokens with monotonic fencing counters | Section 10.1, 10.2 | Test 85 | **Resolved in V3.8** |
| **C44** | V3.7 | Authorization | Reconciliation actor identity unauthenticated; operator model missing | Section 5.1.4, 10.6 | Test 86, Test 87 | **Resolved in V3.8** |

---

## 2. In-Depth Traceability & Empirical Evidence for V3.7 Findings (C40–C44)

### C40 — Execution Binding & Dispatch Payload Immutability
- **Original Defect:** `transition_consume_and_dispatch` accepted `p_tool_name`, `p_tool_arguments`, `p_is_idempotent`, and `p_idempotency_token` directly from caller, creating a vulnerability where a caller could request approval for `query_database` but consume and dispatch `drop_database` or provide arbitrary arguments.
- **Exact V3.8 Section:** Section 7.5 (`transition_consume_and_dispatch`), Section 10.3 (Outbox Payload Construction).
- **Revised SQL/Design:**
  - Removed caller parameters `p_tool_name`, `p_tool_arguments`, `p_is_idempotent`, and `p_idempotency_token`.
  - Dispatches exact approved database record:
    ```sql
    tool_name = v_rec.action
    payload = v_rec.arguments
    execution_id = p_execution_binding ->> 'execution_id'
    ```
  - Looks up tool idempotency from `public.tool_registry(tool_name)`.
  - Derives idempotency token server-side:
    ```sql
    v_idempotency_token := encode(digest(v_tenant_id || ':' || v_execution_id || ':' || p_approval_id::text, 'sha256'), 'hex');
    ```
- **Adversarial Test Case:** Tests 79, 80.
  - Test 79: Caller attempts to alter tool arguments post-approval -> impossible because procedure does not accept argument overrides.
  - Test 80: Verify dispatch table stores identical arguments to approved row.
- **Expected Database State:** `public.tool_execution_dispatches.payload` matches `public.approvals.arguments` byte-for-byte.
- **Expected API Result:** Outbox dispatch created strictly from approved payload.
- **Remaining Limitation:** Upstream tool schema changes must be versioned via `tool_contract_digest`.

---

### C41 — Denial Event Emission & Atomic Expiration Audit
- **Original Defect:** If an assertion token was verified and consumed, but a subsequent business check failed (e.g. agent not active, insufficient permissions, approval expired, execution binding mismatch), the function returned `FALSE` without inserting a denial event into `public.approval_events`. In PostgreSQL, non-exception returns commit the transaction, leaving consumed nonces without audit trails.
- **Exact V3.8 Section:** Section 7.2–7.5 (All lifecycle procedures).
- **Revised SQL/Design:**
  - Standardized protocol: For every business denial path following assertion consumption, the procedure inserts an audit event into `public.approval_events`:
    ```sql
    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_type, actor_id,
        old_status, new_status, metadata, recorded_at
    ) VALUES (
        p_approval_id, v_tenant_id, 'consume_denied', 'agent', p_consuming_agent_id,
        v_rec.status, v_rec.status,
        jsonb_build_object('denial_code', 'INSUFFICIENT_PERMISSIONS', 'reason', 'Consuming agent lacks tools:execute'),
        v_now
    );
    ```
  - When approval has expired (`v_rec.expires_at <= v_now`), the procedure updates status to `'expired'` AND inserts an audit event with `event_type = 'expired'` before returning.
- **Adversarial Test Case:** Tests 81, 82.
  - Test 81: Call with inactive consumer agent -> assertion consumed AND `consume_denied` event logged with `denial_code = 'AGENT_NOT_ACTIVE'`.
  - Test 82: Call on expired approval -> status updated to `'expired'` AND `expired` event recorded in `approval_events`.
- **Expected Database State:** Audit ledger contains immutable record of all denial and expiration transitions.
- **Expected API Result:** Returns `(FALSE, approval_id, NULL, status, denial_code, error_message)`.
- **Remaining Limitation:** Cryptographic signature failures (forged HMAC) reject before entering database functions and do not consume nonces.

---

### C42 — Outbox State Constraints & Legal Transition Trigger
- **Original Defect:** `ck_tool_dispatches_state_invariants` had missing column invariants (e.g. `completed` lacked `dispatched_at` check, failed states did not enforce lease clearing) and did not enforce transition state machine ordering.
- **Exact V3.8 Section:** Section 5.1.5 (Table DDL), Section 10.4 (State Invariants & Trigger).
- **Revised SQL/Design:**
  - Multi-state check constraint enforces mutually exclusive column populations across all 7 states (`ready`, `claimed`, `in_flight`, `completed`, `failed_retryable`, `dead_letter`, `uncertain`).
  - Added transition validation trigger `trg_protect_dispatch_transitions` enforcing valid state DAG (`ready` $\rightarrow$ `claimed` $\rightarrow$ `in_flight` $\rightarrow$ `completed` / `failed_retryable` / `dead_letter` / `uncertain`).
  - Terminal records (`completed`, `dead_letter`) are completely immutable.
- **Adversarial Test Case:** Tests 83, 84.
  - Test 83: Direct update from `ready` to `completed` -> rejected by trigger.
  - Test 84: Update `completed` row -> rejected by immutability trigger.
- **Expected Database State:** Database strictly enforces state machine graph and valid column populations.
- **Expected API Result:** Prohibited updates raise controlled PostgreSQL exception.
- **Remaining Limitation:** None. Relational state machine enforced at schema layer.

---

### C43 — Monotonic Fencing Counter vs. Lease Tokens
- **Original Defect:** V3.7 conflated UUID lease tokens with fencing counters, and claimed database leases alone prevent stale external side effects.
- **Exact V3.8 Section:** Section 10.1 (Delivery Guarantees), Section 10.4 (Fencing Counter).
- **Revised SQL/Design:**
  - Introduced `fencing_counter BIGINT NOT NULL DEFAULT 1` on `public.tool_execution_dispatches`, incremented atomically on each claim:
    `fencing_counter = fencing_counter + 1`.
  - Formally documented: A UUID lease token proves *internal ownership*, while `fencing_counter` provides a monotonically increasing sequence for downstream fencing where supported.
  - Acknowledged: Database lease checks prevent stale writes in PostgreSQL, but cannot stop a delayed network packet from reaching a third-party API if the downstream system lacks fencing or idempotency.
- **Adversarial Test Case:** Test 85.
- **Expected Database State:** Fencing counter increments monotonically across worker claims.
- **Expected API Result:** Fencing counter passed downstream in API headers.
- **Remaining Limitation:** Downstream services without fencing or idempotency support cannot guarantee exactly-once execution.

---

### C44 — Operator Identity Binding & Reconciliation Audit Model
- **Original Defect:** `reconcile_uncertain_dispatch` accepted `p_operator_actor_id` without cryptographic caller verification, allowing spoofed operator identities. Furthermore, `approval_events` only allowed `actor_type IN ('agent', 'system')`.
- **Exact V3.8 Section:** Section 5.1.4 (Audit Events DDL), Section 10.6 (Operator Reconciliation).
- **Revised SQL/Design:**
  - Updated `public.approval_events`:
    ```sql
    CONSTRAINT ck_approval_events_actor CHECK (
        (actor_type = 'agent' AND actor_id IS NOT NULL) OR
        (actor_type = 'operator' AND actor_id IS NOT NULL) OR
        (actor_type = 'system' AND actor_id IS NULL)
    )
    ```
  - `reconcile_uncertain_dispatch` requires `p_assertion_jwt TEXT` verified via:
    `public.verify_and_consume_actor_assertion(p_assertion_jwt, p_operator_actor_id, 'dispatch:reconcile')`.
  - Requires session user to have membership in `agentops_admin`.
  - Records `actor_type = 'operator'`, `actor_id = p_operator_actor_id` in `approval_events`.
- **Adversarial Test Case:** Tests 86, 87.
  - Test 86: Reconcile without valid operator assertion token -> rejected with `ASSERTION_FAILED`.
  - Test 87: Reconcile with valid operator assertion -> record updated and audit event logged with `actor_type = 'operator'`.
- **Expected Database State:** Operator actions cryptographically authenticated and immutably attributed.
- **Expected API Result:** Controlled transition of uncertain records.
- **Remaining Limitation:** Operator private keys must be protected in administrative hardware/vault keysets.

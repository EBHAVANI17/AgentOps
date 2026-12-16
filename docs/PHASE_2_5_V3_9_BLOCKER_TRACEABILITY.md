# Phase 2.5 Architecture — Master Blocker Traceability Matrix (C1 to C55)

This document provides exhaustive, line-by-line traceability and empirical verification evidence for all fifty-five architecture review blockers identified across all review rounds, with detailed focus on remediations for **C45 through C55** in **Version 3.9**.

---

## 1. Master Traceability Table (C1–C55)

| Blocker | Review Round | Severity | Defect Summary | V3.9 Section Reference | Adversarial Test Coverage | Resolution Status |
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
| **C39** | V3.6 | Relational | Outbox lacked state-specific constraints, retry limits & reconciliation ACL | Section 5.1.6, 10.4–10.6 | Test 76, 77, 78 | Resolved in V3.7 |
| **C40** | V3.7 | Critical | Caller-supplied tool arguments and flags allowed post-approval mutation | Section 7.5, 10.3 | Test 79, Test 80 | Resolved in V3.8 |
| **C41** | V3.7 | Critical | Business denials consumed assertions without recording denial audit events | Section 7.2–7.5 | Test 81, Test 82 | Resolved in V3.8 |
| **C42** | V3.7 | High | Incomplete outbox state column constraints and transition DAG trigger | Section 5.1.6, 10.4 | Test 83, Test 84 | Resolved in V3.8 |
| **C43** | V3.7 | Distributed | Conflation of UUID lease tokens with monotonic fencing counters | Section 10.1, 10.2 | Test 85 | Resolved in V3.8 |
| **C44** | V3.7 | Authorization | Reconciliation actor identity unauthenticated; operator model missing | Section 5.1.2, 5.1.4, 10.6 | Test 86, Test 87 | Resolved in V3.8 |
| **C45** | V3.8 | Critical | Idempotency derived from caller argument `$is_idempotent` | Section 5.1.1, 7.2, 7.5, 11 | Test 88, Test 89 | **Resolved in V3.9** |
| **C46** | V3.8 | Critical | Execution binding loosely checked; random execution ID generated | Section 6.1, 6.2, 7.5 | Test 90, Test 91 | **Resolved in V3.9** |
| **C47** | V3.8 | Critical | Denial events failed on nonexistent approvals/agents due to FKs | Section 5.1.4, 5.1.5, 7.1–7.5 | Test 92, Test 93 | **Resolved in V3.9** |
| **C48** | V3.8 | Critical | Operator identity lacked dedicated registry and foreign key model | Section 5.1.2, 5.1.4, 10.6 | Test 94, Test 95 | **Resolved in V3.9** |
| **C49** | V3.8 | Critical | Outbox transition trigger lacked privilege revocation & procedure ACL | Section 4.2, 5.1.7, 10.3–10.6 | Test 96, Test 97 | **Resolved in V3.9** |
| **C50** | V3.8 | High | Monotonic fencing counter not enforced in full procedure suite | Section 10.3–10.5 | Test 98, Test 99 | **Resolved in V3.9** |
| **C51** | V3.8 | Relational | Missing worker, lease, and timestamp invariants across outbox states | Section 5.1.6 | Test 100 | **Resolved in V3.9** |
| **C52** | V3.8 | Relational | Outbox payload and execution identity unprotected during non-status updates | Section 5.1.7 | Test 101 | **Resolved in V3.9** |
| **C53** | V3.8 | Lifecycle | Outbox allowed direct insertion into invalid or terminal states | Section 5.1.7 | Test 102 | **Resolved in V3.9** |
| **C54** | V3.8 | Concurrency | Expiration update omitted affected-row check before event logging | Section 7.3, 7.5, 7.6 | Test 103 | **Resolved in V3.9** |
| **C55** | V3.8 | Cryptographic | Idempotency token used colon delimiter string concatenation | Section 8.3, 10.3 | Test 104 | **Resolved in V3.9** |

---

## 2. In-Depth Traceability & Empirical Evidence for V3.8 Findings (C45–C55)

### C45 — Authoritative Tool Registry & Idempotency Derivation
- **Original Defect:** V3.8 derived tool idempotency from `(v_rec.arguments ->> '$is_idempotent')::BOOLEAN`, allowing callers to dictate tool execution policies.
- **Exact V3.9 Section:** Section 5.1.1 (`public.tool_registry`), Section 7.2 (`create_approval`), Section 7.5 (`transition_consume_and_dispatch`), Section 11 (Tool Contract Digest).
- **Revised SQL/Design:**
  - Created `public.tool_registry`: stores `tool_name`, `tool_version`, `contract_digest`, `is_idempotent`, `max_retries`, `timeout_seconds`, `status`.
  - Approval creation binds `tool_version`, `contract_digest`, `is_idempotent`, and `max_retries` from registry.
  - Consumption re-verifies registry status (`'active'`) and contract digest, and dispatches using registry policy.
- **Adversarial Test Case:** Tests 88, 89.
  - Test 88: Call creation with mismatched contract digest -> rejected with `INVALID_TOOL_CONTRACT`.
  - Test 89: Caller injects `{"$is_idempotent": true}` into arguments for a non-idempotent tool -> ignored; dispatch created as `is_idempotent = false`.
- **Expected Database State:** Dispatch policy reflects authoritative registry.
- **Expected API Result:** Registry values enforced.
- **Remaining Limitation:** Registry tools must be pre-registered by platform administrators.

---

### C46 — Strict Execution-Binding Schema & Recomputation
- **Original Defect:** Execution binding lacked a formal schema, allowed random ID generation on fallback (`COALESCE(..., gen_random_uuid())`), and did not recompute argument hash at consumption.
- **Exact V3.9 Section:** Section 6.1 (Binding Schema v1.0), Section 6.2 (Verification Rules), Section 7.5 (`transition_consume_and_dispatch`).
- **Revised SQL/Design:**
  - Enforced schema v1.0: `binding_version`, `execution_id`, `tool_name`, `tool_version`, `contract_digest`, `canonical_argument_hash`, `requested_by_agent_id`, `tenant_id`.
  - Removed random execution ID generation.
  - Recomputed canonical argument hash from approved row arguments via RFC 8785 JCS; compared with binding.
- **Adversarial Test Case:** Tests 90, 91.
  - Test 90: Missing execution ID or length < 8 -> rejected with `INVALID_EXECUTION_BINDING`.
  - Test 91: Altered argument hash -> rejected with `EXECUTION_BINDING_MISMATCH`.
- **Expected Database State:** Outbox execution ID matches verified binding exactly.
- **Expected API Result:** Rejection on any schema or hash mismatch.
- **Remaining Limitation:** Client must construct canonical binding v1.0.

---

### C47 — Dual Event Model & Nonce Consumption Protocol
- **Original Defect:** `public.approval_events` had strict foreign keys to `approvals` and `agents`. Recording denial events for non-existent approvals or agents failed with FK violations. Returning `FALSE` committed nonce consumption without audit logs.
- **Exact V3.9 Section:** Section 5.1.4 (`approval_events`), Section 5.1.5 (`security_denial_events`), Section 7.1–7.5.
- **Revised SQL/Design:**
  - Separated audit tables:
    1. `public.approval_events`: For valid approval lifecycles; FKs to `approvals`, `agents`, `operators`.
    2. `public.security_denial_events`: For authorization denials; NO foreign keys on attempted IDs, preserving tenant context, denial code, timestamp, without cross-tenant leaks.
  - Formally specified nonce consumption and transaction rollback matrix: malformed tokens or forged signatures roll back without consuming nonce; authenticated agents attempting invalid business operations consume nonce and commit security denial event.
- **Adversarial Test Case:** Tests 92, 93.
  - Test 92: Non-existent approval consumption -> assertion consumed, security denial logged in `security_denial_events`, no FK violation.
  - Test 93: Tampered signature -> transaction aborted, nonce unconsumed.
- **Expected Database State:** Zero FK errors; complete audit trail across all denial scenarios.
- **Expected API Result:** Clean denial responses with proper status codes.
- **Remaining Limitation:** Denial events depend on valid tenant context in token.

---

### C48 — Operator Registry & Polymorphic Foreign Keys
- **Original Defect:** `approval_events` had `actor_id REFERENCES agents`, causing FK violations when human operators recorded reconciliation events.
- **Exact V3.9 Section:** Section 5.1.2 (`public.operators`), Section 5.1.4 (`approval_events`), Section 10.6 (`reconcile_uncertain_dispatch`).
- **Revised SQL/Design:**
  - Created `public.operators(tenant_id, operator_id)`.
  - Refactored `approval_events`:
    `agent_actor_id REFERENCES public.agents`
    `operator_actor_id REFERENCES public.operators`
    `CONSTRAINT ck_approval_events_actor CHECK ((actor_type = 'agent' AND agent_actor_id IS NOT NULL AND operator_actor_id IS NULL) OR (actor_type = 'operator' AND operator_actor_id IS NOT NULL AND agent_actor_id IS NULL) OR (actor_type = 'system' AND agent_actor_id IS NULL AND operator_actor_id IS NULL))`
  - Operator assertion token verified via `verify_and_consume_actor_assertion` and matched to operator registry.
- **Adversarial Test Case:** Tests 94, 95.
  - Test 94: Operator reconciliation logs event with `operator_actor_id` matching `public.operators` -> succeeds with zero FK errors.
  - Test 95: Unregistered operator identity -> rejected with `OPERATOR_NOT_FOUND`.
- **Expected Database State:** Human operator and agent identities relationally segregated and validated.
- **Expected API Result:** Secure administrative reconciliation.
- **Remaining Limitation:** Operator accounts must be provisioned in `public.operators`.

---

### C49 — Exclusive Outbox Transition Authorization
- **Original Defect:** Triggers alone cannot substitute for access control. Direct table `UPDATE` privileges were granted to definer, but runtime/workers could potentially bypass lifecycle functions if granted table DML.
- **Exact V3.9 Section:** Section 4.2 (Privilege Grants), Section 5.1.7 (Triggers), Section 10.3–10.6.
- **Revised SQL/Design:**
  - Completely revoked `INSERT, UPDATE, DELETE, TRUNCATE` on `tool_execution_dispatches` from `PUBLIC`, `agentops_runtime`, and `agentops_sweeper_worker`.
  - Granted `EXECUTE` on specific outbox stored procedures exclusively.
  - Added trigger `trg_protect_dispatch_transitions` enforcing that transitions occur only via authorized state machine paths.
- **Adversarial Test Case:** Tests 96, 97.
  - Test 96: Direct `UPDATE public.tool_execution_dispatches` as `agentops_runtime` -> rejected with SQL error 42501 (permission denied).
  - Test 97: Out-of-order transition via procedure -> rejected by trigger.
- **Expected Database State:** Outbox table modified strictly through stored procedures.
- **Expected API Result:** Permission denied on direct SQL calls.
- **Remaining Limitation:** Definer role must be kept unprivileged outside stored procedures.

---

### C50 — Monotonic Fencing Counter & Full Stored Procedure Suite
- **Original Defect:** Fencing counter advancement was not enforced at the database layer; worker procedures lacked lease token ownership checks.
- **Exact V3.9 Section:** Section 10.3–10.5 (Complete Outbox Procedure Suite).
- **Revised SQL/Design:**
  - Implemented 6 dedicated stored procedures:
    1. `public.dispatch_claim`: advances `fencing_counter = fencing_counter + 1`, generates lease.
    2. `public.dispatch_mark_in_flight`: verifies lease token and fencing counter.
    3. `public.dispatch_heartbeat`: validates lease ownership and extends deadline.
    4. `public.dispatch_complete`: validates lease ownership and fencing counter, clears lease.
    5. `public.dispatch_fail_retryable`: handles retry limits and dead-letter transitions.
    6. `public.dispatch_recover_stale_leases`: recovers expired leases and flags non-idempotent tools as `uncertain`.
- **Adversarial Test Case:** Tests 98, 99.
  - Test 98: Worker with stale lease token attempts to complete dispatch -> rejected with `STALE_LEASE_TOKEN`.
  - Test 99: Worker with stale fencing counter attempts to commit -> rejected with `FENCING_COUNTER_MISMATCH`.
- **Expected Database State:** Fencing counter increments monotonically; stale worker commits rejected.
- **Expected API Result:** Safe worker concurrency.
- **Remaining Limitation:** Downstream services must validate fencing counters in request headers.

---

### C51 — Exhaustive State Column Invariants
- **Original Defect:** `ck_tool_dispatches_state_invariants` had missing column nullability constraints.
- **Exact V3.9 Section:** Section 5.1.6 (`ck_tool_dispatches_state_invariants`).
- **Revised SQL/Design:** Enforced strict, mutually exclusive column rules for all 7 states (including worker retention, lease clearing, timestamps, and error/result exclusivity).
- **Adversarial Test Case:** Test 100.
- **Expected Database State:** Invalid column combinations rejected at database level.
- **Expected API Result:** Controlled PostgreSQL check constraint error.
- **Remaining Limitation:** None.

---

### C52 — Immutable Payload Protection
- **Original Defect:** Triggers permitted modifying payload or execution ID if status did not change.
- **Exact V3.9 Section:** Section 5.1.7 (`trg_protect_dispatch_immutable_fields`).
- **Revised SQL/Design:** Added trigger rejecting any modification to `tenant_id`, `approval_id`, `execution_id`, `tool_name`, `payload`, or `idempotency_token`.
- **Adversarial Test Case:** Test 101.
- **Expected Database State:** Core dispatch fields are permanently immutable.
- **Expected API Result:** Update rejected if immutable fields differ.
- **Remaining Limitation:** None.

---

### C53 — Direct Insert Prevention
- **Original Defect:** Triggers did not restrict initial INSERT status.
- **Exact V3.9 Section:** Section 5.1.7 (`trg_enforce_dispatch_initial_state`).
- **Revised SQL/Design:** Enforced that all new rows must have `dispatch_status = 'ready'` and unassigned worker/lease fields.
- **Adversarial Test Case:** Test 102.
- **Expected Database State:** No rows inserted directly into terminal or in-flight states.
- **Expected API Result:** Rejected if initial status is not `ready`.
- **Remaining Limitation:** None.

---

### C54 — Verification of ROW_COUNT on Expiration Updates
- **Original Defect:** Expiration updates omitted `ROW_COUNT = 1` checks before logging events.
- **Exact V3.9 Section:** Section 7.3, 7.5, 7.6.
- **Revised SQL/Design:** Added `GET DIAGNOSTICS v_rows_updated = ROW_COUNT; IF v_rows_updated <> 1 THEN ...` before inserting expiration audit events.
- **Adversarial Test Case:** Test 103.
- **Expected Database State:** Expiration events logged only when row is actually updated.
- **Expected API Result:** No orphan expiration events under concurrency.
- **Remaining Limitation:** None.

---

### C55 — Canonical Idempotency Token Generation
- **Original Defect:** Idempotency token used colon delimiter string concatenation.
- **Exact V3.9 Section:** Section 8.3 (Canonical Idempotency Protocol), Section 10.3.
- **Revised SQL/Design:** Replaced with **AgentOps Canonical Hash Protocol**: canonical JSON envelope `{"approval_id": "...", "execution_id": "...", "tenant_id": "..."}` serialized via RFC 8785 JCS and hashed with SHA-256. Verified in `scratch/test_v3_9_execution_binding.py`.
- **Adversarial Test Case:** Test 104.
- **Expected Database State:** Tokens deterministic and collision-free.
- **Expected API Result:** Exact 64-character hex digest generated.
- **Remaining Limitation:** None.

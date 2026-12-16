# Phase 2.5 Architecture — Master Blocker Traceability Matrix (C1 to C39)

This document provides exhaustive, line-by-line traceability and empirical verification evidence for all thirty-nine architecture review blockers identified from Version 3.0 through Version 3.6, with detailed focus on remediations for **C34 through C39** in **Version 3.7**.

---

## 1. Master Traceability Table (C1–C39)

| Blocker | Review Round | Severity | Defect Summary | V3.7 Section Reference | Adversarial Test Coverage | Resolution Status |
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
| **C26** | V3.5 | Functional | Returned status was `'expired'` even when preserving terminal state | Section 5.2, 7.3–7.7 | Test 56, 57, 58 | Resolved in V3.6 |
| **C27** | V3.5 | Security | `?` operator treats `{"perm": false}` as granted; `STRICT` bypassed NULL | Section 7.1, 7.2–7.7 | Test 59, 60, 61 | Resolved in V3.6 |
| **C28** | V3.5 | Operational | Sweeper lacked tenant operational model and batch size bounds | Section 4.2, 7.8 | Test 62, Test 63 | Resolved in V3.6 |
| **C29** | V3.5 | Cryptographic | Request hashing claimed RFC 8785 without cross-language proof | Section 8.2, 9.4 | Test 64 | Resolved in V3.6 |
| **C30** | V3.5 | Defense-in-Depth | Updates omitted tenant/state predicates and row-count checks | Section 7.2–7.8 | Test 65 | Resolved in V3.6 |
| **C31** | V3.5 | Relational | `approvals` table lacked `consumed_by_execution_id` column | Section 5.1.3, 7.7 | Test 66 | Resolved in V3.6 |
| **C32** | V3.5 | Distributed | Crash after consumption but before tool execution orphaned approvals | Section 10.1–10.5 | Test 67, Test 68 | Resolved in V3.6 |
| **C33** | V3.5 | Relational | `actor_id = 'system:sweeper'` violated foreign key to `public.agents` | Section 5.1.4, 7.8 | Test 69 | Resolved in V3.6 |
| **C34** | V3.6 | Cryptographic | Vector 3 serialized `-0.0` as `0.0` instead of RFC 8785 ECMAScript `0` | Section 9.4 | Test 70 | **Resolved in V3.7** |
| **C35** | V3.6 | Normalization | Vector 6 lacked raw decomposed NFD to NFC transformation proof | Section 9.1, 9.4 | Test 71 | **Resolved in V3.7** |
| **C36** | V3.6 | Operational | Sweeper `agentops_sweeper_user` lacked `SET ROLE` flow; RLS query order inverted | Section 4.1, 4.2, 7.8 | Test 72, Test 73 | **Resolved in V3.7** |
| **C37** | V3.6 | Distributed | Overclaimed exactly-once execution from database leases | Section 10.1, 10.2 | Test 74 | **Resolved in V3.7** |
| **C38** | V3.6 | Atomicity | Approval consumption and outbox creation split into separate statements | Section 7.7, 10.3 | Test 75 | **Resolved in V3.7** |
| **C39** | V3.6 | Relational | Outbox lacked state-specific constraints, retry limits & reconciliation ACL | Section 5.1.5, 10.4–10.7 | Test 76, 77, 78 | **Resolved in V3.7** |

---

## 2. In-Depth Traceability & Empirical Evidence for V3.6 Findings (C34–C39)

### C34 — RFC 8785 Negative Zero Serialization
- **Original Defect:** Vector 3 in V3.6 published `{"float_val":1.25,"int_val":42,"scientific":0.0001,"zero_neg":0.0}`. RFC 8785 Section 3.2.2.3 requires ECMAScript 6 Section 7.1.12.1 number serialization: "+0 and -0 return the String '0'". The `.0` suffix violated the RFC specification.
- **Exact V3.7 Section:** Section 9.4 (Vector 3: Floating-Point Normalization & Negative Zero).
- **Revised SQL/Design:**
  - JCS serializer converts `-0.0` to `0`.
  - Input: `{"zero_neg": -0.0, "int_val": 42, "float_val": 1.25, "scientific": 0.0001}`
  - Canonical JCS Bytes: `{"float_val":1.25,"int_val":42,"scientific":0.0001,"zero_neg":0}`
  - Byte Length: 64 bytes
  - SHA-256 Digest: `8ff56bb7caa56d2d02429cd7bd91ef0ff11ef7be398427b29e9084348f5a9dd6`
- **Adversarial Test Case:** Test 70.
- **Expected Database State:** Request hash matches exact RFC 8785 digest.
- **Expected API Result:** Identical hash produced in Python and PostgreSQL.
- **Remaining Limitation:** Floats outside safe IEEE-754 range $[-2^{53}+1, 2^{53}-1]$ must use tagged decimal strings (`$type: decimal`).

---

### C35 — Unicode Normalization Pipeline & Verification Vector
- **Original Defect:** Vector 6 displayed integer lengths and an already-normalized string rather than showing raw NFD input transformed into NFC canonical output.
- **Exact V3.7 Section:** Section 9.1 (AgentOps Value Normalization Pipeline), Section 9.4 (Vector 6: Unicode Normalization Proof).
- **Revised SQL/Design:**
  - Documented explicit pipeline: (1) Input decode $\rightarrow$ (2) AgentOps Value Normalization (Unicode NFC conversion) $\rightarrow$ (3) RFC 8785 JCS structure serialization $\rightarrow$ (4) SHA-256 hashing.
  - Raw Decomposed NFD Input: `"e\u0301cole"` (Code points: `U+0065`, `U+0301`, `U+0063`, `U+006F`, `U+006C`, `U+0065`; UTF-8 bytes: `65 cc 81 63 6f 6c 65`, 7 bytes).
  - Raw Precomposed NFC Input: `"école"` (Code points: `U+00E9`, `U+0063`, `U+006F`, `U+006C`, `U+0065`; UTF-8 bytes: `c3 a9 63 6f 6c 65`, 6 bytes).
  - Transformation Proof: Running NFD input through `unicodedata.normalize('NFC', ...)` yields `c3 a9 63 6f 6c 65`.
  - Canonical JCS Output: `{"term":"école"}` (17 bytes).
  - SHA-256 Digest: `bf7b77bfb7cfb1094ab1ca86787369e601178b558b82c6268f26727b3326fb5a`.
- **Adversarial Test Case:** Test 71.
- **Expected Database State:** Requests submitted with NFD strings are transformed to NFC prior to computing `request_hash`.
- **Expected API Result:** Equivalent NFD and NFC payloads produce byte-for-byte identical request hashes.
- **Remaining Limitation:** Normalization occurs at the AgentOps application boundary prior to RFC 8785 serialization.

---

### C36 — Sweeper Role Execution Semantics & RLS Context Ordering
- **Original Defect:** `agentops_sweeper_user` was created `NOINHERIT IN ROLE agentops_sweeper_worker` without specifying `SET ROLE` connection initialization; `transition_expire` queried `public.agents` before setting tenant RLS context, causing query failure under forced RLS.
- **Exact V3.7 Section:** Section 4.1 (Role Hierarchy), Section 4.2 (Privilege Grants), Section 7.8 (`transition_expire`).
- **Revised SQL/Design:**
  1. Sweeper Connection Initialization:
     `agentops_sweeper_user` connects and immediately issues: `SET ROLE agentops_sweeper_worker;`. Succeeded via explicit membership.
  2. Runtime Containment: `REVOKE agentops_sweeper_worker FROM PUBLIC, agentops_runtime;`. Runtime role cannot execute `SET ROLE agentops_sweeper_worker` (raises SQL error 42501).
  3. Execution Ordering in `transition_expire`:
     ```sql
     -- 1. Validate arguments
     IF p_tenant_id IS NULL OR trim(p_tenant_id) = '' THEN ... END IF;
     IF p_batch_size < 1 OR p_batch_size > 1000 THEN ... END IF;

     -- 2. Establish RLS context FIRST
     PERFORM set_config('app.tenant_id', p_tenant_id, true);

     -- 3. Validate tenant existence against public.agents (Now visible under RLS)
     PERFORM 1 FROM public.agents WHERE tenant_id = p_tenant_id LIMIT 1;
     IF NOT FOUND THEN
         RAISE EXCEPTION 'Invalid or unknown tenant identifier: %', p_tenant_id;
     END IF;
     ```
- **Adversarial Test Case:** Tests 72, 73.
- **Expected Database State:** Sweeper successfully expires pending/approved records without RLS bypass or denial.
- **Expected API Result:** Count of expired approvals returned; runtime role cannot execute function or switch roles.
- **Remaining Limitation:** Sweeper daemon must run under isolated background process credentials.

---

### C37 — Distributed Execution Guarantees & Non-Idempotent Reconciliation
- **Original Defect:** V3.6 implied that database row locks and lease tokens guarantee exactly-once external execution, ignoring that network calls in-flight cannot be retracted if a lease expires.
- **Exact V3.7 Section:** Section 10.1 (Delivery Models), Section 10.2 (Idempotency, Fencing & Uncertain State).
- **Revised SQL/Design:**
  - **Internal Guarantee:** At-least-once outbox dispatch.
  - **External Mutation Guarantees:**
    - *Idempotent Tools:* External service accepts idempotency token (derived from `(tenant_id, execution_id)`). Network duplicates are safely deduplicated upstream.
    - *Fencing Tokens:* Monotonically increasing `dispatch_retry_count` passes downstream where supported.
    - *Non-Idempotent Tools:* If worker crashes while `in_flight`, dispatch enters `uncertain`. Automated re-execution is strictly prohibited. Operator manual reconciliation required.
- **Adversarial Test Case:** Test 74.
- **Expected Database State:** Stale worker lease expiration for non-idempotent tool sets `dispatch_status = 'uncertain'`.
- **Expected API Result:** Alert event emitted; no duplicate external calls dispatched.
- **Remaining Limitation:** Non-idempotent tools require human or operator inspection of downstream system state.

---

### C38 — Atomic Approval Consumption & Outbox Dispatch
- **Original Defect:** Approval consumption (`transition_consume`) and outbox insertion (`tool_execution_dispatches`) were separate statements, creating a crash window where approval is consumed but tool dispatch is never created.
- **Exact V3.7 Section:** Section 7.7 (`public.transition_consume_and_dispatch`), Section 10.3 (Transactional Outbox).
- **Revised SQL/Design:**
  Unified into a single `SECURITY DEFINER` function:
  ```sql
  CREATE OR REPLACE FUNCTION public.transition_consume_and_dispatch(
      p_approval_id UUID,
      p_consuming_agent_id VARCHAR(128),
      p_execution_id VARCHAR(128),
      p_execution_binding JSONB,
      p_assertion_jwt TEXT,
      p_tool_name VARCHAR(256),
      p_tool_arguments JSONB,
      p_is_idempotent BOOLEAN,
      p_idempotency_token VARCHAR(256)
  ) RETURNS public.approval_consumption_result ...
  ```
  In one atomic ACID transaction:
  1. Validates actor assertion token.
  2. Validates consumer agent status and `tools:execute` permission.
  3. Locks `public.approvals` row `FOR UPDATE`.
  4. Validates status = `'approved'`, not expired, execution binding matches.
  5. Updates `public.approvals`: `status = 'consumed'`, `consumed_by_agent_id`, `consumed_by_execution_id`.
  6. Verifies `ROW_COUNT = 1`.
  7. Inserts dispatch into `public.tool_execution_dispatches` (`dispatch_status = 'ready'`).
  8. Inserts audit event into `public.approval_events`.
  9. Commits all operations atomically. If any step fails, entire transaction rolls back.
- **Adversarial Test Case:** Test 75.
- **Expected Database State:** Approval consumption and outbox dispatch are completely atomic. No orphaned consumptions.
- **Expected API Result:** Returns `(TRUE, approval_id, dispatch_id, 'consumed', NULL, 'Consumption and dispatch committed')`.
- **Remaining Limitation:** None. Database-enforced transactional boundary.

---

### C39 — Outbox Lifecycle Invariants, State Constraints & Operator Reconciliation
- **Original Defect:** `tool_execution_dispatches` lacked state-specific column check constraints, retry limits, and operator reconciliation authorization.
- **Exact V3.7 Section:** Section 5.1.5 (Outbox Table DDL), Section 10.4–10.7 (State Machine, Constraints, Reconciliation).
- **Revised SQL/Design:**
  1. Multi-state check constraint `ck_tool_dispatches_state_invariants` validates state-specific column populations (`ready`, `claimed`, `in_flight`, `completed`, `failed_retryable`, `dead_letter`, `uncertain`).
  2. Retry bounds: `retry_count >= 0 AND max_retries >= 1 AND max_retries <= 10`.
  3. Immutability trigger `trg_protect_dispatch_terminal_states` prevents modifying `completed` or `dead_letter` records.
  4. Operator reconciliation procedure `reconcile_uncertain_dispatch` restricted to `agentops_admin` with mandatory justification and audit logging.
- **Adversarial Test Case:** Tests 76, 77, 78.
- **Expected Database State:** Invalid state combinations rejected at database level; operator reconciliation tracked in audit events.
- **Expected API Result:** Controlled transition of uncertain records to `completed` or `dead_letter`.
- **Remaining Limitation:** Operator credentials must be authenticated via enterprise admin role.

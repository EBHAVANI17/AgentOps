# Phase 2.5 V3.13 Master Traceability Matrix
## Comprehensive Resolution Tracking for Historical Review Findings (C1 through C113)

---

### Matrix Column Definitions
1. **Blocker ID**: Identifier assigned during independent architecture reviews (C1 through C113).
2. **Short Description**: Brief statement of the architectural defect or vulnerability.
3. **Target Version**: Version in which the architectural resolution was designed and implemented.
4. **Remediation Summary**: Concrete technical remediation implemented in the specification.
5. **Primary Section / File**: Reference in the architecture specification or supporting documentation.
6. **Verification Evidence**: Python adversarial test, PostgreSQL test script, or structural invariant.
7. **Status**: Resolved / Pending Review.

---

### Master Traceability Table (C1 to C113)

| Blocker ID | Short Description | Target Version | Remediation Summary | Primary Section / File | Verification Evidence | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C1–C39** | Initial review findings (audit, RLS, schema baseline) | V1.0–V3.6 | Resolved in baseline migrations and architecture revisions. | Phase 2.4 Baseline | Alembic head `881bcb83d7fa` | Resolved |
| **C40–C44** | Execution binding gaps & outbox constraints | V3.7 | Defined canonical JSON hashing and dual outbox status constraints. | `V3.7 Changelog` | RFC 8785 vector suite | Resolved |
| **C45–C55** | Tool registry, caller-controlled idempotency, dual-event model | V3.8 | Authoritative tool registry, removal of caller-supplied arguments. | `V3.8 Architecture` | Test suite V3.8 | Resolved |
| **C56–C70** | Operator assertion authentication, fencing counter, crash recovery | V3.9 | Ephemeral assertions, monotonic fencing counter, lease token checks. | `V3.9 Architecture` | Test suite V3.9 | Resolved |
| **C71** | JWT claim validation NULL bypass | V3.10 | Null-safe claim checks using `IS DISTINCT FROM` and explicit NULL predicates. | Section 7.2 | `test_v3_10_adversarial.py` | Resolved |
| **C72** | Retired key null grace deadline bypass | V3.10 | Explicit check `status = 'retired' AND deadline IS NOT NULL AND now <= deadline`. | Section 7.2 | `test_v3_10_adversarial.py` | Resolved |
| **C73** | Execution binding top-level key envelope | V3.10 | Strict 8-key envelope check rejecting unexpected keys. | Section 7.5 | `test_v3_10_adversarial.py` | Resolved |
| **C74** | Tool registry race condition | V3.10 | Acquired `FOR SHARE` lock during approval consumption. | Section 7.5 | `test_v3_10_adversarial.py` | Resolved |
| **C75** | Expired idempotent dispatch claim constraint violation | V3.10 | Cleared lease token and expires fields on retry transition. | Section 8.5 | `test_v3_10_adversarial.py` | Resolved |
| **C76** | Failed retryable state constraint violation | V3.10 | Restored clean unassigned state on failed retryable. | Section 8.5 | `test_v3_10_adversarial.py` | Resolved |
| **C77** | Worker foreign key cascade nullification | V3.10 | Changed worker foreign key to `ON DELETE RESTRICT`. | Section 5.1.7 | `test_v3_10_adversarial.py` | Resolved |
| **C78** | JWT assertion length and format checks | V3.10 | Enforced $\le 4096$ chars and strict 3-segment regex. | Section 7.2 | `test_v3_10_adversarial.py` | Resolved |
| **C79** | Missing assertion key lookup validation | V3.10 | Checked key existence and active status before HMAC verification. | Section 7.2 | `test_v3_10_adversarial.py` | Resolved |
| **C80** | Catalog search path hijacking | V3.10 | Declared `SET search_path = pg_catalog, public, pg_temp`. | Section 4.2 | Code review inspection | Resolved |
| **C81** | Nonce replay table lock escalation | V3.10 | Inserted nonce directly with unique constraint; avoided table lock. | Section 7.2 | `test_v3_10_adversarial.py` | Resolved |
| **C82** | Two-party approval rule bypass | V3.10 | Enforced requesting agent cannot approve its own request. | Section 7.4 | `test_v3_10_adversarial.py` | Resolved |
| **C83** | Outbox insertion detached from consumption | V3.10 | Executed approval consumption and outbox dispatch in single ACID transaction. | Section 7.5 | Code review inspection | Resolved |
| **C84** | Deprecated tool usage without grace period | V3.10 | Rejected deprecated tools with missing or expired grace deadlines. | Section 7.3 | `test_v3_10_adversarial.py` | Resolved |
| **C85** | Denial audit log truncation vulnerability | V3.10 | Bounded denial reason to 256 chars and isolated in separate transaction. | Section 7.2 | `test_v3_10_adversarial.py` | Resolved |
| **C86** | Tool registry update race during consumption | V3.10 | Validated tool contract digest under `FOR SHARE` lock. | Section 7.5 | `test_v3_10_adversarial.py` | Resolved |
| **C87** | Worker authentication across dispatch lifecycle | V3.12 | Replaced plaintext worker ID with mandatory JWT assertions across all worker procedures. | Section 8.1–8.5 | `test_v3_12_adversarial.py` | Resolved |
| **C88** | Retry accounting bypassed on worker crash | V3.12 | `dispatch_claim` atomically advances `retry_count` on reclaim of expired in-flight dispatches. | Section 8.1 | `test_v3_12_adversarial.py` | Resolved |
| **C89** | Off-by-one retry limit calculation | V3.12 | Corrected retry formula: `(retry_count + 1) > max_retries THEN dead_letter`. | Section 8.5 | `test_v3_12_adversarial.py` | Resolved |
| **C90** | Mutable attempt history table | V3.12 | Replaced with append-only ledger `public.dispatch_attempt_events` protected by trigger. | Section 5.1.8 | `test_v3_12_adversarial.py` | Resolved |
| **C91** | Inconsistent actor authorization across approvals | V3.12 | Enforced authoritative active checks and permissions in approve, reject, revoke. | Section 7.4–7.6 | `test_v3_12_adversarial.py` | Resolved |
| **C92** | `create_approval` actor guard & bounds | V3.12 | Restricted to agents; enforced size bounds on arguments, resources, and duration. | Section 7.3 | `test_v3_12_adversarial.py` | Resolved |
| **C93** | Unrecorded attempt identity on crash | V3.12 | Atomic generation and recording of `attempt_id` upon dispatch claim. | Section 8.1 | `test_v3_12_adversarial.py` | Resolved |
| **C94** | Constant-time comparison semantics | V3.12 | Formally documented software full-byte XOR comparison without early exit. | Section 9.1 | `test_v3_12_adversarial.py` | Resolved |
| **C95** | Assertion key revocation race | V3.12 | Acquired shared row lock (`FOR SHARE`) during key lookup. | Section 7.2 | `test_v3_12_adversarial.py` | Resolved |
| **C96** | Polymorphic approval actor metadata | V3.12 | Added polymorphic columns (`decided_by_*`, `consumed_by_*`) with composite FKs. | Section 5.1.4 | `test_v3_12_adversarial.py` | Resolved |
| **C97** | Inconsistent approval expiration semantics | V3.12 | Enforced atomic expiration checks across approve, reject, revoke, and consume. | Section 7.4–7.7 | `test_v3_12_adversarial.py` | Resolved |
| **C98** | Execution binding strict JSON scalar typing | V3.12 | Enforced string types for all 8 keys and 64-character lowercase hex regex for digests. | Section 7.5 | `test_v3_12_adversarial.py` | Resolved |
| **C99** | State-dependent approval metadata constraints | V3.12 | Enforced `ck_approvals_lifecycle_state_metadata` across all approval states. | Section 5.1.4 | `test_v3_12_adversarial.py` | Resolved |
| **C100** | Unhandled exception denial leakage | V3.12 | Sanitized denial messages; truncated to 256 chars; internal logs separated. | Section 7.2, 11 | `test_v3_12_adversarial.py` | Resolved |
| **C101** | Incomplete worker authorization in procedures | V3.13 | Independently verified `actor_type = 'worker'`, active status in `registered_workers` (`FOR SHARE`), tenant scope, and operation scope in every worker procedure. | Section 8.1–8.5 | `test_v3_13_adversarial.py` | Resolved |
| **C102** | Attempt ID unbound to claimed dispatch lease | V3.13 | Added `active_attempt_id` to dispatch table; bound atomically to lease on claim; matched on all operations. | Section 5.1.7, 8.1–8.5 | `test_v3_13_adversarial.py` | Resolved |
| **C103** | Approval expiration records false events | V3.13 | Checked `ROW_COUNT > 0` before recording expiration events in `transition_approve/reject/revoke`. | Section 7.4–7.6 | `test_v3_13_adversarial.py` | Resolved |
| **C104** | Consume expiration rollback via exception | V3.13 | Replaced `RAISE EXCEPTION` on consume expiration with atomic update and structured return `(NULL, 'EXPIRED')`. | Section 7.7 | `test_v3_13_adversarial.py` | Resolved |
| **C105** | Missing tenant scope in tool registry lookups | V3.13 | Lookups in `create_approval` and `transition_consume_and_dispatch` strictly require `tenant_id = v_caller.tenant_id`. | Section 7.3, 7.7 | `test_v3_13_adversarial.py` | Resolved |
| **C106** | Inconsistent `max_retries` enforcement | V3.13 | Unified retry budget across all claim paths; completed `dispatch_recover_stale_leases` recovery sweeper to dead-letter exhausted work. | Section 8.1, 8.6 | `test_v3_13_adversarial.py` | Resolved |
| **C107** | Loose metadata constraint for expired approvals | V3.13 | Defined explicit constraint branches for approvals expired from `pending` vs expired from `approved`. | Section 5.1.4 | `test_v3_13_adversarial.py` | Resolved |
| **C108** | JSONB `?` key-existence check instead of boolean | V3.13 | Replaced `?` with `(permissions ->> '<perm>') IS DISTINCT FROM 'true'`. | Section 7.3–7.7 | `test_v3_13_adversarial.py` | Resolved |
| **C109** | Tool registry composite keys and tenant isolation | V3.13 | Primary key `(tenant_id, tool_identifier, tool_version)` and matching composite foreign key in approvals. | Section 5.1.1, 5.1.4 | `test_v3_13_adversarial.py` | Resolved |
| **C110** | Attempt ledger lacks composite keys and event uniqueness | V3.13 | Added composite foreign keys `(tenant_id, dispatch_id)`, `(tenant_id, worker_id)`, unique constraint `uq_dispatch_attempt_events_per_state`, and positive number checks. | Section 5.1.8 | `test_v3_13_adversarial.py` | Resolved |
| **C111** | Immutable event ledger privilege verification | V3.13 | Enforced role privilege matrix: direct DML revoked from runtime roles; `SELECT, INSERT` granted to `agentops_definer`; triggers owned by admin. | Section 4.1, 6.2 | `PHASE_2_5_V3_13_SQL_PRIVILEGE_AND_INTEGRITY_MATRIX.md` | Resolved |
| **C112** | Separation of duties incomplete across actors | V3.13 | Formalized requester identity (`requesting_actor_type`, `requesting_agent_id`) and strictly prohibited requesters from approving their own requests. | Section 5.1.4, 7.4 | `test_v3_13_adversarial.py` | Resolved |
| **C113** | Insufficient input validation in `create_approval` | V3.13 | Validated `p_action_id` non-null, non-empty and bounded string inputs for `tool_identifier`, `tool_version`, `target_resource`, `idempotency_token`, JSON object arguments. | Section 7.3 | `test_v3_13_adversarial.py` | Resolved |

---

# Phase 2.5 V3.15 Master Traceability Matrix
## Comprehensive Resolution Tracking for Historical Review Findings (C1 through C139)

---

### Matrix Column Definitions
1. **Blocker ID**: Identifier assigned during independent architecture reviews (C1 through C139).
2. **Short Description**: Brief statement of the architectural defect or vulnerability.
3. **Target Version**: Version in which the architectural resolution was designed and implemented.
4. **Remediation Summary**: Concrete technical remediation implemented in the specification.
5. **Primary Section / File**: Reference in the architecture specification or supporting documentation.
6. **Verification Evidence**: Python adversarial test, PostgreSQL test script, or structural invariant.
7. **Status**: Resolved / Pending Review.

---

### Master Traceability Table (C1 to C139)

| Blocker ID | Short Description | Target Version | Remediation Summary | Primary Section / File | Verification Evidence | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C1–C39** | Initial review findings (audit, RLS, schema baseline) | V1.0–V3.6 | Resolved in baseline migrations and architecture revisions. | Phase 2.4 Baseline | Alembic head `881bcb83d7fa` | Resolved |
| **C40–C55** | Execution binding, tool registry, caller-controlled idempotency | V3.7–V3.8 | Authoritative tool registry, canonical JSON hashing, removal of caller arguments. | `V3.8 Architecture` | Test suite V3.8 | Resolved |
| **C56–C70** | Operator assertion authentication, fencing counter, crash recovery | V3.9 | Ephemeral assertions, monotonic fencing counter, lease token checks. | `V3.9 Architecture` | Test suite V3.9 | Resolved |
| **C71–C86** | Assertions, cryptographic checks, locking, outbox atomicity | V3.10–V3.11 | Null-safe JWT validation, constant-time bytes comparison, catalog pinning. | `V3.11 Architecture` | Test suite V3.11 | Resolved |
| **C87–C100** | Worker assertions, retry formulas, attempt ledger, polymorphic deciders | V3.12 | Mandatory worker assertions, corrected retry bounds, immutable attempt ledger. | `V3.12 Architecture` | Test suite V3.12 | Resolved |
| **C101–C113** | Independent worker authorization, attempt binding, non-rollback expiry | V3.13 | Verified worker role in all procedures, bound attempt ID, boolean permission checks. | `V3.13 Architecture` | Test suite V3.13 | Resolved |
| **C114** | Operator requester schema inconsistency | V3.14 | Made requester IDs nullable; added `ck_approvals_requester_identity`. | Section 5.1.4 | `test_v3_14_adversarial.py` | Resolved |
| **C115** | Consumed-state constraint typo in column reference | V3.14 | Corrected `decided_by_agent_id IS NULL` to `consumed_by_agent_id IS NULL`. | Section 5.1.4 | `test_v3_14_adversarial.py` | Resolved |
| **C116** | Dispatch-to-approval missing composite FK | V3.14 | Added `UNIQUE (tenant_id, approval_id)` and composite FK in dispatches. | Section 5.1.4, 5.1.7 | `test_v3_14_adversarial.py` | Resolved |
| **C117** | Retry policy caller-controlled in consume procedure | V3.14 | Added `max_retries` to `tool_registry`; derived directly from locked registry. | Section 5.1.1, 7.7 | `test_v3_14_adversarial.py` | Resolved |
| **C118** | Recovery sweeper violates attempt-ledger worker FK | V3.14 | Explicit system actor model in `dispatch_attempt_events`. | Section 5.1.8 | `test_v3_14_adversarial.py` | Resolved |
| **C119** | Repeated heartbeats conflict with unique constraint | V3.14 | Replaced blanket unique constraint with heartbeat sequence tracking. | Section 5.1.8, 8.3 | `test_v3_14_adversarial.py` | Resolved |
| **C120** | Claim and heartbeat lease durations unbounded | V3.14 | Enforced 5s to 300s bounds on `p_lease_duration_seconds` and extensions. | Section 8.1, 8.3 | `test_v3_14_adversarial.py` | Resolved |
| **C121** | Attempt numbering unstable across unstarted claims | V3.14 | Added dedicated monotonic `attempt_counter INT` on dispatches. | Section 5.1.7, 8.1 | `test_v3_14_adversarial.py` | Resolved |
| **C122** | Approval consumption execution identity incomplete | V3.14 | Validated `p_execution_id` non-null, action_id binding, recomputed argument digest. | Section 7.7 | `test_v3_14_adversarial.py` | Resolved |
| **C123** | Dispatch lifecycle updates not consistently conditional | V3.14 | Restated full tenancy and lease predicates in WHERE clauses with `ROW_COUNT = 1`. | Section 8.2–8.5 | `test_v3_14_adversarial.py` | Resolved |
| **C124** | Recovery retry accounting boundary proof missing | V3.14 | Formalized `max_retries` transition table covering all 7 lifecycle boundary scenarios. | Section 8.6, 10.3 | `test_v3_14_adversarial.py` | Resolved |
| **C125** | Approval event and expiration paths incomplete | V3.14 | Provided complete unabridged SQL for approve, reject, revoke with `ROW_COUNT = 1`. | Section 7.4–7.6 | `test_v3_14_adversarial.py` | Resolved |
| **C126** | System actor identity insufficiently specified | V3.14 | Formalized single standard system actor model across all event ledgers. | Section 5.1.5, 5.1.6, 5.1.8 | `test_v3_14_adversarial.py` | Resolved |
| **C127** | NULL execution-binding bypass | V3.15 | Enforced explicit `p_requested_execution_binding IS NULL OR jsonb_typeof(...) IS DISTINCT FROM 'object'` and `IS DISTINCT FROM` comparisons on all binding fields. | Section 7.7 | `test_v3_15_adversarial.py` | Resolved |
| **C128** | Dispatch claim UPDATE lacks conditional guards | V3.15 | Restated full tenancy, status, and lease eligibility conditions in UPDATE of `dispatch_claim` and verified `ROW_COUNT = 1`. | Section 8.1 | `test_v3_15_adversarial.py` | Resolved |
| **C129** | Attempt-ledger uniqueness permits duplicate events | V3.15 | Replaced nullable UNIQUE constraint with two partial unique indexes: non-heartbeat lifecycle transitions and heartbeat sequence. | Section 5.1.9 | `test_v3_15_adversarial.py` | Resolved |
| **C130** | System actor identity lacks relational enforcement | V3.15 | Created `public.system_actors` table and enforced relational foreign key `fk_dispatch_attempts_system_actor`. | Section 5.1.3, 5.1.9 | `test_v3_15_adversarial.py` | Resolved |
| **C131** | Expired approval falsely reported in `transition_approve` | V3.15 | Evaluated current status before expiration checks in approve/reject/revoke, ensuring true persisted status is returned. | Section 7.4–7.6 | `test_v3_15_adversarial.py` | Resolved |
| **C132** | NULL lease parameters bypass duration validation | V3.15 | Added explicit `p_lease_duration_seconds IS NULL` checks in claim and heartbeat procedures. | Section 8.1, 8.3 | `test_v3_15_adversarial.py` | Resolved |
| **C133** | Worker registration permits 3600s contradictory limit | V3.15 | Updated `ck_registered_workers_max_lease` check constraint to strictly enforce `max_lease_duration_seconds <= 300`. | Section 5.1.4 | `test_v3_15_adversarial.py` | Resolved |
| **C134** | Approval idempotency lacks atomic lookup/insert | V3.15 | Added `uq_approvals_tenant_idempotency` and implemented atomic idempotency lookup/conflict detection in `create_approval`. | Section 5.1.5, 7.3 | `test_v3_15_adversarial.py` | Resolved |
| **C135** | Unstarted claim timeouts allow infinite reclaim loops | V3.15 | Added `claim_timeout_count INT` on dispatches; transitioned unstarted claims to `'dead_letter'` if timeouts exceed 3. | Section 5.1.8, 8.6 | `test_v3_15_adversarial.py` | Resolved |
| **C136** | Execution binding version is not validated | V3.15 | Enforced `(p_requested_execution_binding ->> 'binding_version') IS DISTINCT FROM '1'` check in consume procedure. | Section 7.7 | `test_v3_15_adversarial.py` | Resolved |
| **C137** | Execution ID not cryptographically bound | V3.15 | Added `uq_dispatches_tenant_execution` on dispatches and validated non-null execution ID relationship. | Section 5.1.8, 7.7 | `test_v3_15_adversarial.py` | Resolved |
| **C138** | Heartbeat sequence generation concurrency race | V3.15 | Added `heartbeat_counter INT` on dispatches; incremented atomically on locked dispatch row during heartbeat. | Section 5.1.8, 8.3 | `test_v3_15_adversarial.py` | Resolved |
| **C139** | Operator authorization lacks explicit permissions | V3.15 | Added `permissions JSONB` to `public.operators` and enforced boolean permission checks across operator procedures. | Section 5.1.2, 7.4–7.6, 8.7 | `test_v3_15_adversarial.py` | Resolved |

---

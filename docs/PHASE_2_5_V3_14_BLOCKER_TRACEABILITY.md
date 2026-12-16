# Phase 2.5 V3.14 Master Traceability Matrix
## Comprehensive Resolution Tracking for Historical Review Findings (C1 through C126)

---

### Matrix Column Definitions
1. **Blocker ID**: Identifier assigned during independent architecture reviews (C1 through C126).
2. **Short Description**: Brief statement of the architectural defect or vulnerability.
3. **Target Version**: Version in which the architectural resolution was designed and implemented.
4. **Remediation Summary**: Concrete technical remediation implemented in the specification.
5. **Primary Section / File**: Reference in the architecture specification or supporting documentation.
6. **Verification Evidence**: Python adversarial test, PostgreSQL test script, or structural invariant.
7. **Status**: Resolved / Pending Review.

---

### Master Traceability Table (C1 to C126)

| Blocker ID | Short Description | Target Version | Remediation Summary | Primary Section / File | Verification Evidence | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C1–C39** | Initial review findings (audit, RLS, schema baseline) | V1.0–V3.6 | Resolved in baseline migrations and architecture revisions. | Phase 2.4 Baseline | Alembic head `881bcb83d7fa` | Resolved |
| **C40–C44** | Execution binding gaps & outbox constraints | V3.7 | Defined canonical JSON hashing and dual outbox status constraints. | `V3.7 Changelog` | RFC 8785 vector suite | Resolved |
| **C45–C55** | Tool registry, caller-controlled idempotency, dual-event model | V3.8 | Authoritative tool registry, removal of caller-supplied arguments. | `V3.8 Architecture` | Test suite V3.8 | Resolved |
| **C56–C70** | Operator assertion authentication, fencing counter, crash recovery | V3.9 | Ephemeral assertions, monotonic fencing counter, lease token checks. | `V3.9 Architecture` | Test suite V3.9 | Resolved |
| **C71–C86** | Assertions, cryptographic checks, locking, outbox atomicity | V3.10–V3.11 | Null-safe JWT validation, constant-time bytes comparison, catalog pinning. | `V3.11 Architecture` | Test suite V3.11 | Resolved |
| **C87–C100** | Worker assertions, retry formulas, attempt ledger, polymorphic deciders | V3.12 | Mandatory worker assertions, corrected retry bounds, immutable attempt ledger. | `V3.12 Architecture` | Test suite V3.12 | Resolved |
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
| **C114** | Operator requester schema inconsistency | V3.14 | Made requester IDs nullable; added `ck_approvals_requester_identity` enforcing mutually exclusive agent/operator requester IDs. | Section 5.1.4 | `test_v3_14_adversarial.py` | Resolved |
| **C115** | Consumed-state constraint typo in column reference | V3.14 | Corrected `decided_by_agent_id IS NULL` to `consumed_by_agent_id IS NULL` in `ck_approvals_lifecycle_state_metadata`. | Section 5.1.4 | `test_v3_14_adversarial.py` | Resolved |
| **C116** | Dispatch-to-approval relationship missing tenant composite FK | V3.14 | Added `UNIQUE (tenant_id, approval_id)` to approvals; added composite foreign key `(tenant_id, approval_id)` from dispatches to approvals. | Section 5.1.4, 5.1.7 | `test_v3_14_adversarial.py` | Resolved |
| **C117** | Retry policy caller-controlled in consume procedure | V3.14 | Added `max_retries` to `tool_registry`; removed caller-controlled `p_max_retries` in `transition_consume_and_dispatch`; derived directly from locked registry. | Section 5.1.1, 7.7 | `test_v3_14_adversarial.py` | Resolved |
| **C118** | Recovery sweeper violates attempt-ledger worker FK | V3.14 | Explicit system actor model in `dispatch_attempt_events`: made `worker_id` nullable, added `actor_type`, `system_actor_id`, and `operator_id` with conditional FKs. | Section 5.1.8 | `test_v3_14_adversarial.py` | Resolved |
| **C119** | Repeated heartbeats conflict with unique constraint | V3.14 | Replaced blanket unique constraint with partial unique constraint on non-heartbeat transitions and added `heartbeat_sequence INT`. | Section 5.1.8, 8.3 | `test_v3_14_adversarial.py` | Resolved |
| **C120** | Claim and heartbeat lease durations unbounded | V3.14 | Enforced 5s to 300s bounds on `p_lease_duration_seconds` and `p_extension_seconds` checked against worker's `max_lease_duration_seconds`. | Section 8.1, 8.3 | `test_v3_14_adversarial.py` | Resolved |
| **C121** | Attempt numbering unstable across unstarted expired claims | V3.14 | Added dedicated monotonic `attempt_counter INT` on dispatches; advanced by 1 on every claim independently of `retry_count`. | Section 5.1.7, 8.1 | `test_v3_14_adversarial.py` | Resolved |
| **C122** | Approval consumption execution identity validation incomplete | V3.14 | Validated `p_execution_id` non-null, action_id binding, recomputed argument digest, and verified tool contract and idempotency flags match registry. | Section 7.7 | `test_v3_14_adversarial.py` | Resolved |
| **C123** | Dispatch lifecycle updates not consistently conditional | V3.14 | Restated full tenancy, worker, attempt ID, lease token, and fencing counter predicates in WHERE clauses of all worker updates with `ROW_COUNT = 1` checks. | Section 8.2–8.5 | `test_v3_14_adversarial.py` | Resolved |
| **C124** | Recovery retry accounting boundary proof missing | V3.14 | Formalized `max_retries` transition table covering `max_retries = 0`, crashed claims without execution, idempotent crash recovery, and final retry failure. | Section 8.6, 10.3 | `test_v3_14_adversarial.py` | Resolved |
| **C125** | Approval event and expiration paths incompletely verified | V3.14 | Provided complete unabridged SQL for `transition_approve`, `transition_reject`, and `transition_revoke` with tenant-scoped atomic updates and `ROW_COUNT = 1` checks. | Section 7.4–7.6 | `test_v3_14_adversarial.py` | Resolved |
| **C126** | System actor identity insufficiently specified | V3.14 | Formalized single standard system actor model across `approval_events`, `security_denial_events`, and `dispatch_attempt_events`. | Section 5.1.5, 5.1.6, 5.1.8 | `test_v3_14_adversarial.py` | Resolved |

---

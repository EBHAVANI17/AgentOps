# AgentOps Phase 2.5 — V3.4.3 to V3.4.4 Changelog
## Chronological Record of Targeted Security & Integrity Corrections

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Chronological Changelog of Targeted Security Corrections from V3.4.3 to V3.4.4  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Overview & Remediation Motivation

The V3.4.4 release resolves all technical findings and specification gaps identified during the independent security review of V3.4.3 (Findings `C09`–`C14`).

### Key Remediation Highlights:
1. **Corrected `SECURITY DEFINER` Identity Semantics (`C09`):**  
   Replaced `CURRENT_USER` checks with `SESSION_USER`. Inside PostgreSQL `SECURITY DEFINER` functions, `CURRENT_USER` resolves to the function owner (`agentops_db_owner`), which previously caused all legitimate dispatcher calls to fail with `42501 UNAUTHORIZED_CALLER`. Now checks `SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'` and records `SESSION_USER` as `claimed_by_dispatcher_id`.
2. **Durable Poison-Pill Recording on Integrity Tampering (`C10`):**  
   Eliminated `RAISE EXCEPTION` on invariant violations. In PostgreSQL, raising an unhandled exception rolls back the transaction, discarding the `UPDATE ... SET status = 'failed'`. In V3.4.4, the function updates outbox status to `'failed'`, records `failure_reason`, and returns cleanly, ensuring the poisoned record is permanently dead-lettered and committed.
3. **Dispatcher Workload Identity & Isolation Specification (`C11`):**  
   Formally defined the dispatcher control plane’s SPIFFE/SPIRE identity (`spiffe://agentops.internal/ns/control-plane/sa/dispatcher`), certificate rotation lifecycle, dedicated PgBouncer connection pool constraints, and role privilege boundaries.
4. **Complete 12-Point Relational Binding Verification (`C12`):**  
   Expanded the claim procedure's atomic validation to assert complete relational equality across all 12 attributes: `tenant_id`, `approval_id`, `action_id`, `execution_id`, `tool_identifier`, `tool_version`, `tool_contract_digest`, `tool_arguments_digest`, `execution_binding_digest`, `assigned_worker_id`, `assignment_generation`, and `payload_snapshot`.
5. **Three-Tier Fencing Architecture (`C13`):**  
   Detailed fencing guarantees across all three distributed tiers: Tier 1 (Database monotonic generation counters), Tier 2 (Worker runtime lease watchdog and active SIGKILL termination), and Tier 3 (External provider capability classification and stable idempotency keys $K_{\text{ext}}$).
6. **Execution Identification Tripartite & Deduplication (`C14`):**  
   Formalized the lifecycle, mutability, and scope of five distinct identifiers (`execution_id`, `jti`, `assignment_generation`, `dispatch_attempt`, and `worker_ack_id`), and specified durable worker-side deduplication storage alongside database uniqueness constraints.

---

## 2. Detailed Changelog by Finding ID

### 2.1 C09 — `SECURITY DEFINER` Identity Semantics (`CURRENT_USER` vs `SESSION_USER`)
- **Previous State (V3.4.3):**
  ```sql
  IF CURRENT_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
      RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % is not authorized...', CURRENT_USER;
  END IF;
  ...
  SET claimed_by_dispatcher_id = CURRENT_USER;
  ```
- **Defect Identified:** Inside a `SECURITY DEFINER` function, `CURRENT_USER` switches to the function owner (`agentops_db_owner`). As a result:
  1. The authorization check compared `'agentops_db_owner'` against `'agentops_dispatcher'`, causing 100% of legitimate dispatcher calls to fail with `42501`.
  2. `claimed_by_dispatcher_id` recorded the schema owner rather than the calling dispatcher identity.
- **V3.4.4 Resolution:**
  - Corrected authorization assertion:
    ```sql
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;
    ```
  - Corrected audit field assignment:
    ```sql
    claimed_by_dispatcher_id = SESSION_USER;
    ```
  - Documented PgBouncer connection pooling constraints: dispatcher connections use dedicated pools authenticated via client certificate mapping (`pg_ident.conf`), binding `SESSION_USER` securely at the transport layer.

---

### 2.2 C10 — Durable Transaction Semantics on Integrity Violations
- **Previous State (V3.4.3):**
  ```sql
  UPDATE public.approval_outbox SET status = 'failed' ...;
  RAISE EXCEPTION 'INTEGRITY_TAMPER: ...' USING ERRCODE = '23514';
  ```
- **Defect Identified:** In PostgreSQL, `RAISE EXCEPTION` aborts the current transaction and rolls back all modifications. The `'failed'` status update was rolled back, leaving the tampered record in `pending_claim` and causing infinite re-claim retry loops.
- **V3.4.4 Resolution:**
  - Removed `RAISE EXCEPTION` from the integrity violation branch.
  - Procedure executes:
    ```sql
    UPDATE public.approval_outbox
    SET status = 'failed',
        failure_reason = v_tamper_reason,
        updated_at = clock_timestamp()
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
    ```
  - Returns a structured result record with `outbox_status = 'failed'` and `failure_reason = v_tamper_reason`.
  - Transaction commits cleanly, permanently recording the failure in the database.
  - Dispatcher process detects `outbox_status = 'failed'` and emits an autonomous SIEM alert.

---

### 2.3 C11 — Dispatcher Workload Identity & Isolation
- **Previous State (V3.4.3):** Mentioned mTLS certificate mapping, but lacked full specification of dispatcher workload identity, certificate renewal lifecycle, connection pool segregation, and role permissions.
- **V3.4.4 Resolution:**
  - Defined SPIFFE ID: `spiffe://agentops.internal/ns/control-plane/sa/dispatcher`.
  - Documented SPIRE X.509 SVID rotation every 30 minutes with dynamic connection pool reloading.
  - Configured PostgreSQL mTLS authentication (`hostssl ... cert clientcert=verify-full map=dispatcher_cert_map`).
  - Formalized least-privilege role matrix: `agentops_dispatcher` has no table DDL rights, no direct access to `public.approvals`, no insert rights on `public.approval_outbox`, and exclusive execution rights on `claim_approval_for_dispatch`.

---

### 2.4 C12 — Complete 12-Point Relational Binding Verification
- **Previous State (V3.4.3):** Asserted equality on `tenant_id`, `execution_id`, and two tool digests, but omitted checks on `action_id`, `tool_version`, `execution_binding_digest`, and worker assignment validity.
- **V3.4.4 Resolution:**
  - Implemented exhaustive 12-attribute invariant verification:
    1. `v_approval.tenant_id = v_outbox.tenant_id`
    2. `v_approval.approval_id = v_outbox.approval_id`
    3. `v_approval.action_id = (v_outbox.payload_snapshot ->> 'action_id')::uuid`
    4. `v_approval.execution_id = v_outbox.execution_id`
    5. `v_approval.tool_identifier = (v_outbox.payload_snapshot ->> 'tool_identifier')`
    6. `v_approval.tool_version = (v_outbox.payload_snapshot ->> 'tool_version')`
    7. `v_approval.tool_contract_digest = (v_outbox.payload_snapshot ->> 'tool_contract_digest')`
    8. `v_approval.tool_arguments_digest = (v_outbox.payload_snapshot ->> 'tool_arguments_digest')`
    9. `v_approval.execution_binding_digest = (v_outbox.payload_snapshot ->> 'execution_binding_digest')`
    10. `v_outbox.assigned_worker_id IS NOT NULL`
    11. `v_outbox.assignment_generation >= 1`
    12. `v_outbox.payload_snapshot IS NOT NULL`
  - Any invariant violation durably updates outbox to `'failed'` with specific reason code.

---

### 2.5 C13 — Three-Tier Distributed Fencing Semantics
- **Previous State (V3.4.3):** Mentioned monotonic generation counter, but lacked clear breakdown across database, worker runtime, and external third-party API tiers.
- **V3.4.4 Resolution:**
  - Formulated Three-Tier Fencing Model:
    - **Tier 1 (Database):** Monotonic `assignment_generation` incremented on claim; result ingestion asserts generation match.
    - **Tier 2 (Worker Runtime):** Lease timer watchdog triggers active termination: `SIGTERM` followed by `SIGKILL` after 2000ms if heartbeat fails or returns `FENCED_GENERATION_REJECTED`.
    - **Tier 3 (External Side-Effects):** Categorized external providers into Class A (native idempotency keys using invariant $K_{\text{ext}}$), Class B (conditional headers/ETags), and Class C (non-idempotent; pre-call heartbeat checks and reconciliation alerts).

---

### 2.6 C14 — Durable Deduplication & Identification Tripartite
- **Previous State (V3.4.3):** Defined table of five identifiers, but did not specify durable worker-side storage schemas or interaction flows.
- **V3.4.4 Resolution:**
  - Defined worker local deduplication store schema (`execution_id PRIMARY KEY, status, generation, cached_result`).
  - Mapped step-by-step worker receipt logic: replay check (`jti`), in-flight status check (`execution_id`), and generation fence verification.
  - Reaffirmed database unique constraint: `uq_approval_results_execution (tenant_id, execution_id)`.

---

## 3. Deliverables Status & Boundaries

| Deliverable Path | Purpose | Status |
| :--- | :--- | :--- |
| `docs/PHASE_2_5_V3_4_4_ARCHITECTURE.md` | Authoritative normative specification for V3.4.4 Dispatcher Architecture. | COMPLETE |
| `docs/PHASE_2_5_V3_4_4_CHANGELOG.md` | Detailed chronological diffs and finding resolutions from V3.4.3 to V3.4.4. | COMPLETE |
| `docs/PHASE_2_5_V3_4_4_FINDING_TRACEABILITY.md` | Comprehensive finding traceability matrix mapping C01–C14 and ATT-01 to ATT-18. | COMPLETE |
| `docs/PHASE_2_5_V3_4_4_VERIFICATION_REPORT.md` | Verification report documenting test audits, unexecuted DB status, and PG test plan. | COMPLETE |

---

## 4. Unchanged Baselines & Strict Scope Adherence
- **Baseline Freeze:** Alembic migration head `881bcb83d7fa` remains untouched.
- **Codebase Freeze:** `0` files modified under `app/`.
- **Database Freeze:** `0` live DDL/DML statements executed.
- **Test Freeze:** `0` test files modified in `tests/` or `scratch/`.
- **Progression Gate:** Status remains **`HOLD — NOT APPROVED YET`**. Track 2 and Track 3 remain strictly blocked.

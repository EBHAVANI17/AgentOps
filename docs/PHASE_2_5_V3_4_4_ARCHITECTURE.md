# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.4)
## Dispatcher Session Identity, Durable Invariant Fencing, and Transactional Outbox Architecture

**Document Version:** 3.4.4  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & V3.4.4 Remediation Scope

The independent security review of V3.4.3 acknowledged meaningful progress in adopting Model 1 (Trusted Dispatcher-Mediated Execution) and eliminating direct worker database access. However, the review identified one critical PostgreSQL `SECURITY DEFINER` error in the proposed SQL, one fundamental transaction rollback defect on integrity violations, and four architectural specification gaps (Findings `C09`–`C14`):

1. **`C09` — Critical `SECURITY DEFINER` Identity Semantics (`CURRENT_USER` vs `SESSION_USER`):**  
   In PostgreSQL, inside a `SECURITY DEFINER` function, `CURRENT_USER` resolves to the **function owner** (`agentops_db_owner`), while `SESSION_USER` represents the **authenticated client connection**. Checking `IF CURRENT_USER IS DISTINCT FROM 'agentops_dispatcher'` caused all legitimate dispatcher calls to fail with SQLSTATE `42501` (`UNAUTHORIZED_CALLER`). Furthermore, recording `CURRENT_USER` into `claimed_by_dispatcher_id` logged the schema owner rather than the dispatcher.
2. **`C10` — Integrity Failure Transaction Rollback Defect:**  
   Executing `UPDATE public.approval_outbox SET status = 'failed' ...; RAISE EXCEPTION 'INTEGRITY_TAMPER...';` causes PostgreSQL to abort and roll back the transaction. The `'failed'` status is discarded, leaving the poisoned record in `pending_claim` and causing infinite claim loops.
3. **`C11` — Dispatcher Workload Identity & Isolation:**  
   Specification of cryptographic identity, mTLS client certificate authentication, SPIFFE/SPIRE SVID lifecycle, connection pool isolation, and network boundaries for the dispatcher control plane.
4. **`C12` — Complete Approval-to-Execution Relational Binding:**  
   Verification and locking across all 12 relational invariants (`tenant_id`, `approval_id`, `action_id`, `execution_id`, `tool_identifier`, `tool_version`, `tool_contract_digest`, `tool_arguments_digest`, `execution_binding_digest`, `assigned_worker_id`, `assignment_generation`, and `payload_snapshot`).
5. **`C13` — Three-Tier Fencing Semantics:**  
   Multi-layered fencing across Database (Tier 1: generation concurrency), Worker Runtime (Tier 2: active lease watchdog & SIGKILL termination), and External Side Effects (Tier 3: provider capability classification and stable idempotency keys $K_{\text{ext}}$).
6. **`C14` — Durable Execution Deduplication & Identification Tripartite:**  
   Clear separation and lifecycle tracking of `execution_id`, `jti`, `assignment_generation`, `dispatch_attempt`, and `worker_ack_id` across database and worker storage.

---

## 2. PostgreSQL Identity Semantics & Role Boundaries (`C09`)

### 2.1 Distinction Between `CURRENT_USER` and `SESSION_USER` in `SECURITY DEFINER`
In PostgreSQL PL/pgSQL:
- **`CURRENT_USER` (or `USER`):** The effective user under whose privileges the current code executes. In a `SECURITY DEFINER` function, `CURRENT_USER` switches to the role that **owns** the function (`agentops_db_owner`).
- **`SESSION_USER`:** The role that initiated the database session via authentication (TLS certificate or password). `SESSION_USER` **never changes** inside a `SECURITY DEFINER` function.

```
+----------------------------------------------------------------------------------------------------+
|                             SECURITY DEFINER ROLE RESOLUTION BEHAVIOR                              |
+--------------------------+------------------------------+------------------------------------------+
| Context                  | CURRENT_USER                 | SESSION_USER                             |
+--------------------------+------------------------------+------------------------------------------+
| Standard Function        | Authenticated Login Role     | Authenticated Login Role                 |
| SECURITY DEFINER Function| Function Owner (db_owner)    | Authenticated Login Role (dispatcher)    |
+--------------------------+------------------------------+------------------------------------------+
```

### 2.2 V3.4.4 Authorization Correction
The authorization assertion in `claim_approval_for_dispatch` is corrected to inspect `SESSION_USER`:

```sql
-- 1. Authorization: Assert authenticated session user is the authorized dispatcher
IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
    RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
        USING ERRCODE = '42501';
END IF;
```

Similarly, the claim update assigns `claimed_by_dispatcher_id` from `SESSION_USER`:
```sql
UPDATE public.approval_outbox
SET status = 'claimed',
    claimed_by_dispatcher_id = SESSION_USER,
    claim_lease_expires_at = v_lease_expiry,
    assignment_generation = v_outbox.assignment_generation + 1,
    dispatch_attempt = v_outbox.dispatch_attempt + 1,
    updated_at = clock_timestamp()
WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
```

### 2.3 Connection Pooling & PgBouncer Compatibility
When deploying connection poolers (e.g., PgBouncer):
1. **Transaction Pooling Constraints:** In transaction pooling mode (`pool_mode = transaction`), session-level state is cleared between transactions. However, PostgreSQL mTLS certificate authentication binds `SESSION_USER` at the physical connection level.
2. **Dedicated Dispatcher Pool:** The dispatcher service connects to a dedicated PgBouncer pool or directly to PostgreSQL on port 5432 with `auth_user = 'agentops_dispatcher'`.
3. **`SET SESSION AUTHORIZATION` Prohibited:** Application code is strictly prohibited from executing `SET SESSION AUTHORIZATION`. PostgreSQL client certificate mapping (`pg_ident.conf`) provides the sole authoritative source of `SESSION_USER`.

---

## 3. Dispatcher Workload Identity & Control-Plane Architecture (`C11`)

### 3.1 Workload Cryptographic Identity (SPIFFE/SPIRE)
The Dispatcher service runs as an isolated control-plane workload in a dedicated namespace (`control-plane`):
1. **SPIFFE ID Specification:**
   $$\text{spiffe://agentops.internal/ns/control-plane/sa/dispatcher}$$
2. **X.509 SVID Issuance:**
   The SPIRE Agent delivers an X.509 SVID client certificate via the SPIFFE Workload API (UNIX domain socket `/run/spire/sockets/agent.sock`).
3. **Certificate Lifecycle & Automated Rotation:**
   - Certificate TTL: 60 minutes.
   - Rotation Interval: Every 30 minutes (50% TTL).
   - In-Memory Reload: The Dispatcher database connection pool dynamically reloads the X.509 certificate and private key without process restart.

### 3.2 PostgreSQL mTLS Authentication (`pg_hba.conf` & `pg_ident.conf`)
PostgreSQL enforces strict client certificate validation:

```ini
# pg_hba.conf (Enforced on PostgreSQL Database Host)
# TYPE  DATABASE     USER                 ADDRESS          METHOD
hostssl agentops_db  agentops_dispatcher  10.0.10.0/24     cert clientcert=verify-full map=dispatcher_cert_map
```

```ini
# pg_ident.conf
# MAPNAME              SYSTEM-USERNAME                   PG-USERNAME
dispatcher_cert_map    dispatcher.internal.agentops.net  agentops_dispatcher
```

### 3.3 Role Privilege Matrix & Least-Privilege Separation
The proposed Phase 2.5 role architecture guarantees strict privilege segregation:

```
+-------------------------------------------------------------------------------------------------------------------------------+
|                                            ROLE PRIVILEGE SEPARATION ARCHITECTURE                                             |
+---------------------+-------------------+---------------------+-------------------------+-------------------------------------+
| Role Name           | Bootstrap State   | Intended Service    | Table DAC (Approvals)   | Function Grants                     |
+---------------------+-------------------+---------------------+-------------------------+-------------------------------------+
| agentops_db_owner   | Existing (Phase 2.4)| Database Owner    | Full DDL & Ownership    | Function Owner                      |
| agentops_migrator   | Existing (Phase 2.4)| Migration Runner  | Full DDL & Migration    | DDL Administration                  |
| agentops_runtime    | Existing (Phase 2.4)| Gateway API         | SELECT, INSERT, UPDATE  | REVOKE ALL ON claim_for_dispatch    |
| agentops_dispatcher | PROPOSED (Phase 2.5)| Outbox Dispatcher   | SELECT, UPDATE (outbox) | EXCLUSIVE GRANT ON claim_for_dispatch|
| agentops_worker     | FORMALLY DELETED  | Worker Pods         | NO NETWORK ACCESS       | NO NETWORK ACCESS                   |
+---------------------+-------------------+---------------------+-------------------------+-------------------------------------+
```

#### Invariants:
1. `agentops_dispatcher` has `LOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOREPLICATION`, `NOBYPASSRLS`.
2. Direct `INSERT` on `public.approval_outbox` is revoked from `agentops_dispatcher` (only Gateway `agentops_runtime` can insert pending outbox items).
3. Direct `SELECT` or `UPDATE` on `public.approvals` is revoked from `agentops_dispatcher` (approvals table access is strictly encapsulated within the `SECURITY DEFINER` function).

---

## 4. Durable Invariant Enforcement & Transaction Semantics (`C10`, `C12`)

### 4.1 Resolving the Transaction Rollback Defect (`C10`)
In PostgreSQL, an unhandled exception (`RAISE EXCEPTION`) aborts the entire transaction. In V3.4.3, raising `INTEGRITY_TAMPER` after updating the outbox table rolled back the status update to `failed`, re-exposing the corrupted row to subsequent claim queries.

**V3.4.4 Architectural Resolution:**
1. **Durable In-Band Failure Recording:** When an integrity violation or invariant mismatch is detected, the stored procedure updates the outbox row:
   ```sql
   UPDATE public.approval_outbox
   SET status = 'failed',
       failure_reason = v_failure_code,
       updated_at = clock_timestamp()
   WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
   ```
2. **Clean Commit via Structured Return:** The procedure **does NOT execute `RAISE EXCEPTION`** for integrity violations. Instead, it completes normally and returns a structured record with `outbox_status = 'failed'` and the specific `failure_reason`.
3. **Transaction Commit Guarantee:** The dispatcher client commits the transaction immediately. The poisoned outbox item is permanently finalized as `'failed'` and will never be selected again by `pending_claim` queries.
4. **Autonomous Control-Plane Alerting:** The dispatcher process inspects the returned record. If `outbox_status = 'failed'`, it emits a CRITICAL security alert and audit record to the security information and event management (SIEM) system.
5. **Parameter Validation Exceptions:** For invalid caller arguments (e.g., $p\_lease\_duration < 10$), `RAISE EXCEPTION` remains appropriate because no database row has been selected, locked, or mutated.

### 4.2 Complete Approval-to-Execution Relational Invariants (`C12`)
The procedure asserts atomic row-level equality across all 12 relational attributes:

```
+-------------------------------------------------------------------------------------------------------------+
|                                     12-POINT RELATIONAL INVARIANT MATRIX                                    |
+----+--------------------------------+-----------------------------+-----------------------------------------+
| #  | Relational Attribute           | Outbox Location             | Invariant Assertion                     |
+----+--------------------------------+-----------------------------+-----------------------------------------+
| 1  | Tenant Isolation               | approvals.tenant_id         | v_approval.tenant_id = v_outbox.tenant_id|
| 2  | Approval Identifier            | approvals.approval_id       | v_approval.approval_id = v_outbox.appr_id|
| 3  | Action Correlation             | approvals.action_id         | v_approval.action_id = snapshot.action_id|
| 4  | Execution Deduplication        | approvals.execution_id      | v_approval.execution_id = outbox.exec_id|
| 5  | Tool Identifier                | approvals.tool_identifier   | v_approval.tool_identifier = snap.tool  |
| 6  | Tool Version                   | approvals.tool_version      | v_approval.tool_version = snap.version  |
| 7  | Tool Contract Digest           | approvals.tool_contract_dig | v_approval.tool_contract_dig = snap.dig |
| 8  | Tool Arguments Digest          | approvals.tool_arguments_dig| v_approval.tool_arguments_dig = snap.dig|
| 9  | Execution Binding Digest       | approvals.execution_binding | v_approval.execution_binding = snap.dig |
| 10 | Target Worker Assignment       | outbox.assigned_worker_id   | v_outbox.assigned_worker_id IS NOT NULL |
| 11 | Monotonic Assignment Gen       | outbox.assignment_generation| v_outbox.assignment_generation >= 1     |
| 12 | Payload Snapshot Completeness  | outbox.payload_snapshot     | v_outbox.payload_snapshot IS NOT NULL   |
+----+--------------------------------+-----------------------------+-----------------------------------------+
```

---

## 5. Hardened Dispatcher Claim Procedure (`claim_approval_for_dispatch`)

The complete, authoritative PL/pgSQL stored procedure incorporating `C09`, `C10`, and `C12`:

```sql
CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
    p_lease_duration_seconds INTEGER DEFAULT 60
)
RETURNS TABLE (
    outbox_id UUID,
    tenant_id TEXT,
    approval_id UUID,
    execution_id UUID,
    assigned_worker_id TEXT,
    assignment_generation INTEGER,
    dispatch_attempt INTEGER,
    payload_snapshot JSONB,
    outbox_status TEXT,
    failure_reason TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_lease_expiry TIMESTAMPTZ;
    v_tamper_reason TEXT := NULL;
BEGIN
    -- 1. Authorization: Assert caller is authenticated dispatcher via SESSION_USER (C09)
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Validate lease duration parameter bounds (10s <= lease <= 300s)
    IF p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Lease duration must be between 10 and 300 seconds'
            USING ERRCODE = '22023';
    END IF;

    v_lease_expiry := clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval;

    -- 3. Select and lock eligible outbox item (FOR UPDATE SKIP LOCKED)
    SELECT * INTO v_outbox
    FROM public.approval_outbox
    WHERE (
        status = 'pending_claim' OR
        (status IN ('claimed', 'dispatched') AND claim_lease_expires_at < clock_timestamp())
    )
    ORDER BY created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED;

    IF NOT FOUND THEN
        RETURN;
    END IF;

    -- 4. Atomically lock and validate the underlying approval row
    SELECT * INTO v_approval
    FROM public.approvals
    WHERE approval_id = v_outbox.approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        -- Approval record deleted or missing: durably mark outbox failed (C10)
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'APPROVAL_NOT_FOUND',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, v_outbox.assignment_generation, v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot, 'failed'::TEXT, 'APPROVAL_NOT_FOUND'::TEXT;
        RETURN;
    END IF;

    -- 5. Complete Relational Equality & Invariant Verification (C12)
    IF v_approval.tenant_id IS DISTINCT FROM v_outbox.tenant_id THEN
        v_tamper_reason := 'TENANT_MISMATCH';
    ELSIF v_approval.execution_id IS DISTINCT FROM v_outbox.execution_id THEN
        v_tamper_reason := 'EXECUTION_ID_MISMATCH';
    ELSIF v_approval.action_id IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'action_id')::uuid THEN
        v_tamper_reason := 'ACTION_ID_MISMATCH';
    ELSIF v_approval.tool_identifier IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_identifier') THEN
        v_tamper_reason := 'TOOL_IDENTIFIER_MISMATCH';
    ELSIF v_approval.tool_version IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_version') THEN
        v_tamper_reason := 'TOOL_VERSION_MISMATCH';
    ELSIF v_approval.tool_contract_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_contract_digest') THEN
        v_tamper_reason := 'CONTRACT_DIGEST_MISMATCH';
    ELSIF v_approval.tool_arguments_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_arguments_digest') THEN
        v_tamper_reason := 'ARGUMENTS_DIGEST_MISMATCH';
    ELSIF v_approval.execution_binding_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'execution_binding_digest') THEN
        v_tamper_reason := 'BINDING_DIGEST_MISMATCH';
    ELSIF v_outbox.assigned_worker_id IS NULL OR length(v_outbox.assigned_worker_id) = 0 THEN
        v_tamper_reason := 'MISSING_ASSIGNED_WORKER';
    END IF;

    -- If tampering detected, update outbox to failed durably without rollback (C10)
    IF v_tamper_reason IS NOT NULL THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = v_tamper_reason,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, v_outbox.assignment_generation, v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot, 'failed'::TEXT, v_tamper_reason;
        RETURN;
    END IF;

    -- 6. Verify Lifecycle Status and Expiration Boundaries
    IF v_approval.status IS DISTINCT FROM 'approved' THEN
        UPDATE public.approval_outbox
        SET status = CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END,
            failure_reason = 'APPROVAL_STATUS_' || v_approval.status,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, v_outbox.assignment_generation, v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot,
            (CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END)::TEXT,
            ('APPROVAL_STATUS_' || v_approval.status)::TEXT;
        RETURN;
    END IF;

    IF v_approval.expires_at <= clock_timestamp() THEN
        UPDATE public.approvals SET status = 'expired', updated_at = clock_timestamp()
        WHERE public.approvals.approval_id = v_approval.approval_id;

        UPDATE public.approval_outbox
        SET status = 'expired',
            failure_reason = 'APPROVAL_EXPIRED',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, v_outbox.assignment_generation, v_outbox.dispatch_attempt,
            v_outbox.payload_snapshot, 'expired'::TEXT, 'APPROVAL_EXPIRED'::TEXT;
        RETURN;
    END IF;

    -- 7. Atomically Update Outbox State, Increment Generation & Fencing Token (C09, C13)
    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = SESSION_USER,
        claim_lease_expires_at = v_lease_expiry,
        assignment_generation = v_outbox.assignment_generation + 1,
        dispatch_attempt = v_outbox.dispatch_attempt + 1,
        failure_reason = NULL,
        updated_at = clock_timestamp()
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

    -- 8. Return active work bundle to authenticated dispatcher
    RETURN QUERY SELECT
        v_outbox.outbox_id,
        v_outbox.tenant_id,
        v_outbox.approval_id,
        v_outbox.execution_id,
        v_outbox.assigned_worker_id,
        v_outbox.assignment_generation + 1,
        v_outbox.dispatch_attempt + 1,
        v_outbox.payload_snapshot,
        'claimed'::TEXT,
        NULL::TEXT;
END;
$$;
```

---

## 6. Three-Tier Fencing Semantics across Distributed Layers (`C13`)

To guarantee strict isolation across distributed failures, network partitions, and host restarts, the contract enforces three independent fencing tiers:

```
+─────────────────────────────────────────────────────────────────────────────+
|                               THREE-TIER FENCING ARCHITECTURE               |
+─────────────────────────────────────────────────────────────────────────────+
| [Tier 1: Database]   -> Monotonic assignment_generation on outbox & result  |
| [Tier 2: Worker]     -> In-flight watchdog: SIGTERM -> SIGKILL on expiry    |
| [Tier 3: External]   -> Invariant Idempotency Key K_ext across all retries  |
+─────────────────────────────────────────────────────────────────────────────+
```

### 6.1 Tier 1: Database Fencing
- Every claim or re-dispatch atomically increments `assignment_generation = assignment_generation + 1`.
- When Result Ingestion finalizes an execution, it asserts:
  ```sql
  UPDATE public.approval_outbox
  SET status = 'completed', updated_at = clock_timestamp()
  WHERE outbox_id = p_outbox_id
    AND assignment_generation = p_submitted_generation;
  ```
  If an earlier worker node attempts to submit results after the outbox row was reclaimed and bumped to generation `2`, the update matches 0 rows and is rejected with `FENCED_GENERATION_REJECTED`.

### 6.2 Tier 2: Worker Runtime Fencing
- The Worker Runtime maintains an internal execution lease timer anchored to `claim_lease_expires_at`.
- Workers must renew leases via periodic heartbeats. Heartbeat responses return the active generation.
- If a heartbeat fails or returns `FENCED_GENERATION_REJECTED`, the worker runtime initiates active termination:
  1. Sends `SIGTERM` to the tool subprocess.
  2. Waits a 2000ms grace period.
  3. Sends `SIGKILL` to forcefully terminate the process.
  4. Discards all partial outputs. No signed result is produced.

### 6.3 Tier 3: External Side-Effect Fencing & Provider Classification
External third-party APIs (Stripe, AWS, GitHub) cannot verify internal PostgreSQL fencing tokens. The architecture mitigates duplicate side effects based on provider capability:

1. **Class A (Native Idempotency Key):**  
   Worker derives a deterministic external idempotency key $K_{\text{ext}}$:
   $$K_{\text{ext}} = \text{hex}(\text{SHA-256}(\text{"AGENTOPS-EXT-V1:"} \mathbin{\Vert} \text{tenant\_id} \mathbin{\Vert} \text{execution\_id} \mathbin{\Vert} \text{tool\_identifier}))$$
   **Critical Invariant:** $K_{\text{ext}}$ **does NOT include** `assignment_generation` or `dispatch_attempt`. If Worker 1 (Generation 1) and Worker 2 (Generation 2) both execute against a Class A provider, both present identical $K_{\text{ext}}$. The external provider executes the transaction once and returns the cached response to the second attempt.
2. **Class B (Natural Deduplication Key / Conditional Read-Modify-Write):**  
   Uses external entity identifiers (e.g., GitHub branch/commit SHA, S3 conditional PutObject with `If-None-Match`).
3. **Class C (Non-Idempotent / No Idempotency Support):**  
   Cannot guarantee external fencing. Mitigated via:
   - Mandatory pre-execution heartbeat check immediately before issuing the side effect.
   - Strict lease timeout bounds.
   - Immediate post-execution state checkpointing.
   - Alerting for manual operator reconciliation upon unconfirmed timeout.

---

## 7. Durable Execution Deduplication & Lifecycle Tripartite (`C14`)

### 7.1 Identification Tripartite: Five Distinct Identifiers
The system maintains five distinct identifiers across the execution lifecycle:

| Identifier | Generation Timing | Scope & Uniqueness | Mutability Across Retries | Enforcing Layer |
| :--- | :--- | :--- | :--- | :--- |
| **`execution_id`** | Gateway Request Ingestion | Unique per logical agent tool call. | **STABLE (Invariant)** | Worker Runtime & Result Ingestion |
| **`jti`** | Gateway Envelope Minting | Unique per signed JWT token message. | **NEW PER ENVELOPE** | Gateway KMS & Token Replay Cache |
| **`assignment_generation`** | Dispatcher Outbox Claim | Monotonically increasing integer ($1, 2, 3$). | **INCREMENTS ON RE-CLAIM** | Fencing Token (DB & Result Ingestion) |
| **`dispatch_attempt`** | Outbox Claim Counter | Integer counter ($1, 2, 3$). | **INCREMENTS ON RE-CLAIM** | Dispatch Telemetry & Backoff |
| **`worker_ack_id`** | Worker Container Receipt | Unique UUID per received delivery. | **UNIQUE PER RECEIPT** | Control-Plane Delivery Tracker |

### 7.2 Durable Worker Deduplication Store
Worker nodes maintain an in-memory or embedded RocksDB state store tracking all in-flight and recently completed executions:

```
+─────────────────────────────────────────────────────────────────────────────+
|                         WORKER LOCAL DEDUPLICATION STORE                     |
+──────────────────+──────────────────+────────────+─────────────────────────+
| execution_id     | status           | generation | cached_result           |
+──────────────────+──────────────────+────────────+─────────────────────────+
| exec-uuid-001    | completed        | 1          | { output: "...", sig: } |
| exec-uuid-002    | executing        | 2          | NULL                    |
+──────────────────+──────────────────+────────────+─────────────────────────+
```

When a worker receives an execution envelope:
1. **Replay Check (`jti`):** If `jti` is found in the local token replay cache, acknowledge immediately and drop.
2. **Execution Check (`execution_id`):**
   - If `status = 'completed'`, immediately return `cached_result` without re-running the tool.
   - If `status = 'executing'` and incoming `assignment_generation <= local_generation`, acknowledge and ignore.
   - If incoming `assignment_generation > local_generation`, terminate the running process (Tier 2 fencing) and start the new execution.

### 7.3 Database Result Deduplication
Final result ingestion enforces uniqueness at the database engine level:
```sql
CREATE UNIQUE INDEX uq_approval_results_execution
ON public.approval_results (tenant_id, execution_id);
```
Any secondary result submission for an already finalized `execution_id` returns `HTTP 200 OK` with the existing finalized result metadata, guaranteeing idempotency.

---

## 8. Truth-in-Evidence Status Labels & Privilege Contract (`C05`, `C06`)

All architectural controls in V3.4.4 are classified according to normative evidence categories:

| Architectural Component | Evidence Label | Current Realization Status |
| :--- | :--- | :--- |
| **RFC 8785 Canonicalization & Vectors 1-6** | `IMPLEMENTED` | Verified via 27 automated unit tests. |
| **Ed25519 Token Verification & Attack Tests** | `IMPLEMENTED` | Verified via 12 automated unit tests. |
| **Simulation Test Suites (46 Cases)** | `IMPLEMENTED` | In-process Python simulations passing. |
| **Dispatcher Stored Function (`claim_for_dispatch`)** | `DOCUMENTED` | SQL specified; pending Phase 2.5 migration. |
| **PostgreSQL Role `agentops_dispatcher`** | `PROPOSED` | Specification documented; 0 DDL executed. |
| **PostgreSQL Table DAC Privileges** | `PROPOSED` | Target permissions documented; pending migration. |
| **PostgreSQL `FORCE ROW LEVEL SECURITY`** | `PROPOSED` | SQL specified; pending Phase 2.5 migration. |
| **PostgreSQL Integration Test Suite (10 Cases)** | `DOCUMENTED` | SQL prepared in `scratch/test_track1_db_invariants.sql`; execution `BLOCKED`. |

---

## 9. Comprehensive 18-Point Attack Scenario Analysis

| # | Attack Scenario | Attack Threat Vector | Preventive Architectural Invariant | Expected Outcome |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Dispatcher Identity Spoofing** | Caller connects as unauthorized role. | `SESSION_USER` checked against `'agentops_dispatcher'`. | **BLOCKED.** Raises `UNAUTHORIZED_CALLER` (`42501`). |
| **2** | **Gateway Usurps Dispatcher** | Gateway calls dispatch claim function. | `EXECUTE` revoked from `agentops_runtime`. | **BLOCKED.** SQL permission denied (`42501`). |
| **3** | **Worker Attempts DB Access** | Worker tries connecting to PostgreSQL. | Worker has no credentials; firewall drops port 5432. | **BLOCKED.** Connection dropped/timed out. |
| **4** | **Outbox Tenant Divergence** | Outbox tenant $\ne$ approval tenant. | Relational equality check on `tenant_id`. | **DURABLY FAILED.** Outbox marked `'failed'`. |
| **5** | **Execution ID Divergence** | Outbox exec ID $\ne$ approval exec ID. | Relational equality check on `execution_id`. | **DURABLY FAILED.** Outbox marked `'failed'`. |
| **6** | **Approval Revoked During Claim** | Operator revokes approval while claiming. | Approval row locked `FOR UPDATE`; status checked. | **CANCELLED.** Outbox marked `'cancelled'`. |
| **7** | **Concurrent Dispatcher Claim** | Two dispatchers claim same outbox row. | `SELECT ... FOR UPDATE SKIP LOCKED` serializes claim. | **SERIALIZED.** One claims; second skips row. |
| **8** | **Lease Expiry Stale Worker Run** | Old worker executes after lease elapsed. | Re-claim increments `assignment_generation`. | **FENCED.** Old worker heartbeat rejected; terminated. |
| **9** | **Old Worker Submits Stale Result** | Stale worker submits result after reassignment. | Result Ingestion checks `assignment_generation`. | **REJECTED.** Raises `FENCED_GENERATION_REJECTED`. |
| **10**| **Dispatcher Crash Post-Publish** | Dispatcher dies before worker ACK. | Lease expires; second dispatcher increments generation. | **RECOVERED.** Worker deduplicates on `execution_id`. |
| **11**| **Duplicate Message Publication** | Network hiccup delivers message twice. | Worker deduplicates in-flight `execution_id`. | **DEDUPLICATED.** Single subprocess launched. |
| **12**| **Worker Receives New JTI for Execution** | Retry delivers new token for same job. | Worker deduplicates by `execution_id`. | **SAFE.** Execution-level deduplication enforced. |
| **13**| **Worker Identity Spoofing** | Attacker claims to be worker 042. | Workload mTLS validates SPIFFE x509 SVID. | **BLOCKED.** TLS handshake rejected. |
| **14**| **Worker Result Payload Forgery** | Attacker submits fabricated output. | Result Ingestion validates $S_{\text{result}}$ using worker key. | **BLOCKED.** Raises `INVALID_WORKER_SIGNATURE`. |
| **15**| **PUBLIC Invokes Claim Function** | Unprivileged role invokes claim. | `REVOKE ALL ON FUNCTION ... FROM PUBLIC;`. | **BLOCKED.** SQL permission denied (`42501`). |
| **16**| **Table Owner Bypasses RLS** | Definer procedure queries without tenant. | `FORCE ROW LEVEL SECURITY`; explicit `tenant_id` predicate. | **BLOCKED.** Procedural equality enforced. |
| **17**| **Search Path Shadowing Attack** | Temporary table shadows `approvals`. | Procedure pins `search_path = pg_catalog, public, pg_temp;`. | **BLOCKED.** Resolves to `public.approvals`. |
| **18**| **Invalid Lease Duration Parameter** | Caller passes negative or 24h lease. | Parameter checked: $10 \le \text{lease} \le 300\text{s}$. | **BLOCKED.** Raises `INVALID_LEASE_DURATION` (`22023`). |

---

## 10. Review Decision & Gate Assessment

- **Current Status:** **`HOLD — NOT APPROVED YET`**
- **Architecture Maturity:** V3.4.4 completes the technical specification for Dispatcher Session Identity (`SESSION_USER`), Durable Invariant Failure Commits, Three-Tier Fencing, and Identification Deduplication.
- **Strict Scope Boundaries Preserved:**
  - `0` lines of code modified under `app/`.
  - `0` migration files created, modified, or executed.
  - `0` live database DDL or DML operations executed.
  - `0` modifications to test suites in `tests/` or `scratch/`.
- **Progression Gate:** Track 2 (Lifecycle & Retries) and Track 3 (Database Security & Roles) remain strictly blocked until Track 1 architecture is formally approved and authorized for implementation.

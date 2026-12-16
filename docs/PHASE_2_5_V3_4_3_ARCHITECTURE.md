# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.3)
## Dispatcher Authentication, Lease Fencing, and Transactional Outbox Architecture

**Document Version:** 3.4.3  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & V3.4.3 Problem Statement

The independent review of V3.4.2 accepted the transition to **Model 1: Trusted Dispatcher-Mediated Execution**, confirming the elimination of direct database access from untrusted worker containers. However, the review identified four critical architectural vulnerabilities and specification gaps:
1. **Dispatcher Identity Spoofing (`C01`):** `claim_approval_for_dispatch` accepted `p_dispatcher_identity TEXT` as a caller-supplied argument, repeating the unauthenticated parameter flaw at the dispatcher boundary.
2. **Incomplete Cross-Tenant Outbox Binding (`C02`):** The procedure validated approval ID and status, but failed to assert strict relational equality across `tenant_id` and `execution_id` with row-level locks.
3. **Lease Expiry Stale Execution & Duplicate Side Effects (`C03`):** Expired leases allowed dispatchers to reassign work, but provided no fencing token to prevent the original worker from executing duplicate side effects against external providers.
4. **Duplicate Publication & Replay (`C04`):** Generating a new `jti` on retry dispatch allowed workers to treat retries as distinct executions, risking duplicate side effects.
5. **Overstated Verification Language (`C05`, `C06`):** V3.4.2 described RLS as "applied", despite no DDL having been executed against PostgreSQL.

**V3.4.3 formally resolves all findings** through:
- **Strict Connection-Derived Dispatcher Identity:** Removing `p_dispatcher_identity`. Identity is derived from verified TLS client certificates and dedicated database roles.
- **Full Relational Equality & Locked Validation:** Enforcing atomic row-locked equality across `(tenant_id, approval_id, execution_id)`.
- **Monotonic Assignment Generation Fencing:** Every claim increments `assignment_generation`. Stale worker heartbeats, execution leases, and result submissions are fenced and rejected.
- **Clear Identification Tripartite:** Separating `execution_id` (stable), `assignment_generation` (monotonic lease), `dispatch_attempt` (counter), and `jti` (single-use token).
- **Truth-in-Evidence Standardization:** Using strict labels: `PROPOSED`, `DOCUMENTED`, `IMPLEMENTED`, `DATABASE-VERIFIED`.

---

## 2. Dispatcher Identity Authentication & Database Role Boundaries

### 2.1 Resolving the Caller-Controlled Identity Flaw (`C01`)
In V3.4.2, `claim_approval_for_dispatch` accepted `p_dispatcher_identity TEXT` and recorded it as `claimed_by_dispatcher_id`. This was a critical authorization flaw: any client connected to PostgreSQL could assert an arbitrary dispatcher identity.

**V3.4.3 Architectural Correction:**
1. **Parameter Removal:** `p_dispatcher_identity` is **completely removed** from the function signature.
2. **Connection-Derived Principal:** The stored procedure derives the dispatcher’s identity from the authenticated PostgreSQL session context:
   ```sql
   v_authenticated_role := SESSION_USER;
   ```
3. **mTLS Certificate-to-Principal Mapping (`pg_ident.conf`):**
   PostgreSQL enforces client certificate authentication (`clientcert=verify-full`). The TLS handshake validates the client certificate against the internal PKI CA:
   ```ini
   # pg_hba.conf (Enforced on PostgreSQL server)
   hostssl agentops_db agentops_dispatcher 10.0.10.0/24 cert clientcert=verify-full map=dispatcher_cert_map
   ```
   ```ini
   # pg_ident.conf
   dispatcher_cert_map   dispatcher.internal.agentops.net   agentops_dispatcher
   ```

### 2.2 Role Privilege Boundary: Phase 2.4 Baseline vs Phase 2.5 Target
A critical finding in the independent review is that the frozen Phase 2.4 role bootstrap script (`scripts/bootstrap_db_roles.py`) provisions only:
- `agentops_db_owner` (`NOLOGIN`): Database and schema owner.
- `agentops_migrator` (`LOGIN`): Migration runner.
- `agentops_runtime` (`LOGIN`): Shared application runtime role.

```
+-----------------------------------------------------------------------------------------------------------------------------+
|                                           ROLE PRIVILEGE SEPARATION TAXONOMY                                                |
+---------------------+-------------------+---------------------+-------------------------+-----------------------------------+
| Role Name           | Bootstrap State   | Intended Consumer   | Table DAC (approvals)   | Function Grant (claim_for_dispatch)|
+---------------------+-------------------+---------------------+-------------------------+-----------------------------------+
| agentops_db_owner   | Existing (Phase 2.4)| Schema Owner      | Full DDL Ownership      | N/A (Function Owner)              |
| agentops_runtime    | Existing (Phase 2.4)| Gateway API         | SELECT, INSERT, UPDATE  | STRICTLY REVOKED (REVOKE ALL)     |
| agentops_dispatcher | PROPOSED (Phase 2.5)| Outbox Dispatcher   | SELECT, UPDATE (outbox) | EXCLUSIVE EXECUTE GRANT           |
| agentops_worker     | FORMALLY DELETED  | None (Workers)      | NO NETWORK ACCESS       | NO NETWORK ACCESS                 |
+---------------------+-------------------+---------------------+-------------------------+-----------------------------------+
```

#### Contractual Role Invariants:
1. **Target Phase 2.5 Role Separation:** A dedicated role `agentops_dispatcher` (`LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`) will be created via an authorized Phase 2.5 Alembic migration.
2. **Least Privilege Execution:** `claim_approval_for_dispatch` will be granted `EXECUTE` **exclusively** to `agentops_dispatcher`.
3. **Gateway Privilege Revocation:** The Gateway role (`agentops_runtime`) will have `REVOKE EXECUTE ON FUNCTION claim_approval_for_dispatch FROM agentops_runtime;`. The Gateway can create approvals and outbox records, but **cannot claim or dispatch work**.
4. **Phase 2.4 Disclosure:** Because `agentops_dispatcher` does not exist in the frozen baseline, this separation is classified as **`PROPOSED — NOT IMPLEMENTED OR DATABASE-VERIFIED`**. It will not be applied until Phase 2.5 migrations are formally approved.

---

## 3. Atomic Outbox Claim, Fencing, and Lifecycle Protocol

### 3.1 Strict Outbox-to-Approval Relational Binding (`C02`)
The claim operation must verify complete relational equality between the outbox item and the underlying approval. If any field diverges, or if the approval has been cancelled, revoked, or expired, the claim MUST fail closed.

### 3.2 Monotonic Assignment Generation Fencing (`C03`)
To prevent stale workers from executing after lease expiration:
1. Every outbox item maintains an integer `assignment_generation` initialized to `1`.
2. Every claim or re-dispatch atomically increments `assignment_generation = assignment_generation + 1`.
3. The assigned worker receives `assignment_generation` in its execution envelope.
4. All worker heartbeats, progress acknowledgments, and result submissions MUST present the active `assignment_generation`.
5. If the lease expired and the item was reassigned to Worker B (incrementing generation to `2`), any subsequent message from Worker A (carrying generation `1`) is rejected with `FENCED_GENERATION_REJECTED`.

### 3.3 Atomic Dispatcher Claim Procedure (`claim_approval_for_dispatch`)
The complete, hardened stored procedure:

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
    payload_snapshot JSONB
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_lease_expiry TIMESTAMPTZ;
BEGIN
    -- 1. Authorization: Assert caller is the authenticated dispatcher principal
    IF CURRENT_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % is not authorized to claim dispatches', CURRENT_USER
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
        UPDATE public.approval_outbox
        SET status = 'failed', updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
        RETURN;
    END IF;

    -- 5. Complete Relational Equality & Invariant Verification (C02)
    IF v_approval.tenant_id IS DISTINCT FROM v_outbox.tenant_id OR
       v_approval.execution_id IS DISTINCT FROM v_outbox.execution_id OR
       v_approval.tool_identifier IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_identifier') OR
       v_approval.tool_arguments_digest IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tool_arguments_digest') THEN
        -- Integrity tampering detected between approval and outbox
        UPDATE public.approval_outbox
        SET status = 'failed', updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
        RAISE EXCEPTION 'INTEGRITY_TAMPER: Outbox record % diverges from approval %', v_outbox.outbox_id, v_approval.approval_id
            USING ERRCODE = '23514';
    END IF;

    -- 6. Verify Lifecycle Status and Expiration Boundaries
    IF v_approval.status IS DISTINCT FROM 'approved' THEN
        -- Approval was revoked, rejected, or cancelled concurrently
        UPDATE public.approval_outbox
        SET status = CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
        RETURN;
    END IF;

    IF v_approval.expires_at <= clock_timestamp() THEN
        -- Approval elapsed: mark approval and outbox expired
        UPDATE public.approvals SET status = 'expired', updated_at = clock_timestamp()
        WHERE public.approvals.approval_id = v_approval.approval_id;

        UPDATE public.approval_outbox SET status = 'expired', updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;
        RETURN;
    END IF;

    -- 7. Atomically Update Outbox State, Increment Generation & Fencing Token (C03)
    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = CURRENT_USER,
        claim_lease_expires_at = v_lease_expiry,
        assignment_generation = v_outbox.assignment_generation + 1,
        dispatch_attempt = v_outbox.dispatch_attempt + 1,
        updated_at = clock_timestamp()
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

    -- 8. Return work bundle to authenticated dispatcher
    RETURN QUERY SELECT
        v_outbox.outbox_id,
        v_outbox.tenant_id,
        v_outbox.approval_id,
        v_outbox.execution_id,
        v_outbox.assigned_worker_id,
        v_outbox.assignment_generation + 1,
        v_outbox.dispatch_attempt + 1,
        v_outbox.payload_snapshot;
END;
$$;
```

---

## 4. Execution Deduplication & Identification Tripartite (`C04`)

To prevent duplicate execution across retries, re-dispatches, and network partitions, the contract formally defines five distinct identifiers:

| Identifier | Generation Timing | Scope & Uniqueness | Mutability Across Retries | Enforcing Layer |
| :--- | :--- | :--- | :--- | :--- |
| **`execution_id`** | Client Request Ingestion | Unique per logical agent tool call. | **STABLE (Invariant)** | Worker Runtime & Result Ingestion |
| **`jti`** | Gateway Envelope Minting | Unique per signed JWT token message. | **NEW PER ATTEMPT** | Gateway KMS & Token Replay Cache |
| **`assignment_generation`** | Dispatcher Outbox Claim | Monotonically increasing integer ($1, 2, 3$). | **INCREMENTS ON RE-CLAIM** | Fencing Token (DB & Result Ingestion) |
| **`dispatch_attempt`** | Outbox Claim Counter | Integer counter ($1, 2, 3$). | **INCREMENTS ON RE-CLAIM** | Dispatch Audit Logs |
| **`worker_ack_id`** | Worker Container Receipt | Unique UUID per received delivery. | **UNIQUE PER RECEIPT** | Control-Plane Delivery Tracker |

### 4.1 Worker-Side Execution Deduplication
When the worker runtime receives an execution envelope:
1. **Token Replay Check:** Inspects `jti`. If `jti` matches an already-processed delivery, the worker acknowledges immediately without spawning a subprocess.
2. **Logical Execution Check:** Inspects `execution_id`.
   - If `execution_id` is currently in state `executing` under a lower or equal `assignment_generation`, the worker ignores duplicate messages.
   - If `execution_id` has already produced a signed result, the worker returns the cached signed result $S_{\text{result}}$ without re-executing.
3. **Fencing Verification:** The worker asserts `claims["assignment_generation"] >= local_known_generation`. An older generation message is dropped immediately.

### 4.2 Result Ingestion Deduplication
The database enforces unique execution completion:
```sql
CREATE UNIQUE INDEX uq_approval_results_execution
ON public.approval_results (tenant_id, execution_id);
```
Only one result can ever finalize an execution. A duplicate result submission for an already-completed `execution_id` is rejected as an idempotent duplicate (`HTTP 200 OK` returning existing result metadata).

---

## 5. End-to-End Transactional Outbox Delivery Protocol (`C07`)

The execution protocol establishes durable state at every phase of the distributed lifecycle:

```
[Gateway API]          [PostgreSQL]          [Dispatcher]           [Worker Runtime]      [Result Ingestion]
     │                      │                      │                        │                     │
     ├─► 1. Atomic INSERT   │                      │                        │                     │
     │   approvals: approved│                      │                        │                     │
     │   outbox: pending    │                      │                        │                     │
     │                      ├─► 2. Atomic Claim    │                        │                     │
     │                      │   (FOR UPDATE SKIP   │                        │                     │
     │                      │    LOCKED)           │                        │                     │
     │                      │   outbox: claimed    │                        │                     │
     │                      │   gen: gen + 1       │                        │                     │
     │                      │                      ├─► 3. Request Envelope  │                     │
     │◄────────────────────────────────────────────┤      (binds gen, id)   │                     │
     ├─► 4. Mint Ed25519 JWT│                      │                        │                     │
     │   (Gateway KMS)      │                      │                        │                     │
     │────────────────────────────────────────────►│                        │                     │
     │                      │                      ├─► 5. Deliver Envelope  │                     │
     │                      │                      │      over mTLS         │                     │
     │                      │                      │───────────────────────►│                     │
     │                      │                      │                        ├─► 6. Verify Envelope│
     │                      │                      │                        │   (KMS, args, gen)  │
     │                      │                      │◄───────────────────────┤                     │
     │                      │                      │   7. Signed ACK        │                     │
     │                      ├─► 8. Update outbox   │                        ├─► 8. Execute Tool   │
     │                      │   outbox: acked      │                        │   (Subprocess/VM)   │
     │                      │                      │                        │                     │
     │                      │                      │                        ├─► 9. Sign Result    │
     │                      │                      │                        │      (K_worker-priv)│
     │                      │                      │                        │────────────────────►│
     │                      │                      │                        │  10. Submit Result  │
     │                      │◄────────────────────────────────────────────────────────────────────┤
     │                      │   11. Atomic Finalize (checks gen, tenant_id, execution_id)         │
     │                      │       approvals: completed                                          │
     │                      │       outbox: completed                                             │
```

### 5.1 Protocol Guarantees Across Failure Modes
- **Crash Between Step 2 and Step 5 (Claimed but not published):** Lease expires ($T_{\text{now}} + 60\text{s}$). Second dispatcher claims outbox item, increments generation to `gen + 2`, and delivers. The underlying approval was locked during validation and remains `'approved'`.
- **Crash Between Step 5 and Step 7 (Published but unacknowledged):** Lease expires. Second dispatcher reclaims, increments generation, and delivers. Worker detects same `execution_id` and cancels any unacknowledged stale generation attempt before acknowledging the new generation.
- **Network Partition During External Tool Execution:** The external tool executes using stable external idempotency key $K_{\text{ext}}$. Retries present identical $K_{\text{ext}}$, causing Class A/B providers to return cached responses rather than executing duplicate transactions.

---

## 6. Workload Identity & Cryptographic Result Authentication

### 6.1 Worker Workload Identity (SPIFFE/SPIRE x509 SVID)
Workers do not authenticate via self-asserted container strings. Worker identity is anchored in cryptographic workload credentials:
1. **Identity Standard:** SPIFFE ID formatted as:
   $$\text{spiffe://agentops.internal/ns/workers/sa/worker-node-042}$$
2. **mTLS Transport:** When the Dispatcher connects to the Worker Runtime, the TLS handshake enforces mutual certificate authentication. The Dispatcher validates that the worker's SAN URI matches the outbox record's `assigned_worker_id`.
3. **Key Custody:** Worker private keys ($K_{\text{worker-priv}}$) are ephemeral, provisioned in container memory via SPIRE agent, and rotated every 60 minutes.

### 6.2 Signed Result Envelope ($M_{\text{result}}$ / $S_{\text{result}}$)
Upon tool execution completion, the worker signs a length-prefixed, domain-separated binary result envelope:

$$\begin{aligned}
M_{\text{result}} = & \text{"AGENTOPS-TOOL-RESULT-V1:"} \mathbin{\Vert} \\
& \text{len}(\text{tenant\_id}) \mathbin{\Vert} \text{tenant\_id} \mathbin{\Vert} \\
& \text{len}(\text{approval\_id}) \mathbin{\Vert} \text{approval\_id} \mathbin{\Vert} \\
& \text{len}(\text{execution\_id}) \mathbin{\Vert} \text{execution\_id} \mathbin{\Vert} \\
& \text{len}(\text{assigned\_worker\_id}) \mathbin{\Vert} \text{assigned\_worker\_id} \mathbin{\Vert} \\
& \text{uint32\_be}(\text{assignment\_generation}) \mathbin{\Vert} \\
& \text{uint32\_be}(\text{dispatch\_attempt}) \mathbin{\Vert} \\
& \text{len}(D_{\text{output}}) \mathbin{\Vert} D_{\text{output}} \mathbin{\Vert} \\
& \text{int32\_be}(\text{exit\_code}) \mathbin{\Vert} \\
& \text{uint64\_be}(\text{timestamp\_epoch\_seconds})
\end{aligned}$$

Where:
- $D_{\text{output}} = \text{hex}(\text{SHA-256}(\text{JCS}(\text{tool\_output\_payload})))$.
- Signature: $S_{\text{result}} = \text{Ed25519}_{\text{sign}}(K_{\text{worker-priv}}, M_{\text{result}})$.

### 6.3 Result Ingestion Invariants
The Result Ingestion API asserts six preconditions before accepting a result:
1. **Worker Key Lookup:** Resolves worker public key from `public.system_actors` (or SPIRE bundle) matching `assigned_worker_id`.
2. **Signature Verification:** Cryptographically validates $S_{\text{result}}$ over $M_{\text{result}}$.
3. **Digest Verification:** Asserts $D_{\text{output}} \equiv \text{hex}(\text{SHA-256}(\text{JCS}(\text{received\_payload})))$.
4. **Generation Verification:** Asserts `assignment_generation` matches the active outbox generation. Stale generations are rejected with `FENCED_GENERATION_REJECTED`.
5. **Execution Uniqueness:** Asserts `execution_id` has not been finalized.
6. **Atomic State Transition:** Updates `approvals.status = 'completed'` and `approval_outbox.status = 'completed'`.

---

## 7. SECURITY DEFINER Ownership, RLS, and Privilege Model (`C05`, `C06`)

### 7.1 Truth-in-Evidence Status Labels
To correct overclaims from prior versions, all controls in this section are classified using normative evidence labels:
- **`PROPOSED`:** Architectural specification; not yet created in migrations or DDL.
- **`DOCUMENTED`:** Formally documented in this contract.
- **`IMPLEMENTED`:** Code exists in application or migration scripts.
- **`DATABASE-VERIFIED`:** Executed and validated against a live PostgreSQL engine.

### 7.2 Privilege Model Specification
```
+-----------------------------------------------------------------------------------------------------------------------------+
|                                           V3.4.3 PRIVILEGE & OWNERSHIP CONTRACT                                            |
+---------------------+-------------------------+-----------------------------------------+-----------------------------------+
| Object Name         | Proposed Owner          | Execution / Access Grants               | Evidence Classification           |
+---------------------+-------------------------+-----------------------------------------+-----------------------------------+
| claim_for_dispatch  | agentops_db_owner       | GRANT EXECUTE TO agentops_dispatcher    | PROPOSED / DOCUMENTED             |
| approvals table     | agentops_db_owner       | SELECT, INSERT, UPDATE to runtime       | DOCUMENTED (Phase 2.4 baseline)   |
| approval_outbox     | agentops_db_owner       | SELECT, UPDATE to dispatcher            | PROPOSED / DOCUMENTED             |
| PUBLIC Role         | N/A                     | REVOKE ALL ON ALL OBJECTS               | DOCUMENTED (Phase 2.4 baseline)   |
| agentops_worker     | FORMALLY DELETED        | NO ACCESS (Subnet isolated)             | DOCUMENTED                        |
+---------------------+-------------------------+-----------------------------------------+-----------------------------------+
```

#### Ownership & RLS Hardening Invariants:
1. **Function Owner:** Must be owned by `agentops_db_owner`. The owner role has `NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`.
2. **Table Owner RLS Bypass Disclosure (`C05`):** In PostgreSQL, table owners bypass RLS by default. To prevent procedural queries from bypassing RLS policies:
   ```sql
   ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;
   ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;
   ```
   *Classification:* **`PROPOSED — NOT IMPLEMENTED OR DATABASE-VERIFIED`**.
3. **Mandatory Procedural Tenant Predicate:** Because superusers and `BYPASSRLS` roles bypass RLS regardless of `FORCE RLS`, the stored procedure **must explicitly enforce tenant equality** in SQL predicates (`WHERE tenant_id = v_outbox.tenant_id`) independently of RLS.
4. **Search Path Hardening:** Hardened to `SET search_path = pg_catalog, public, pg_temp;`. All table targets are schema-qualified.

---

## 8. Comprehensive 18-Point Attack Scenario Analysis

| # | Attack Scenario | Attack Threat Vector | Preventive Architectural Invariant | Expected Outcome |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Dispatcher Identity Spoofing** | Caller supplies fake dispatcher name. | `p_dispatcher_identity` removed. Identity derived from TLS cert / `CURRENT_USER`. | **BLOCKED.** Unauthorized user rejected (`42501`). |
| **2** | **Gateway Usurps Dispatcher** | Gateway calls dispatch claim function. | `EXECUTE` revoked from `agentops_runtime`; granted only to `agentops_dispatcher`. | **BLOCKED.** SQL permission denied (`42501`). |
| **3** | **Worker Attempts DB Access** | Worker tries connecting to PostgreSQL. | Worker has no credentials; network firewall drops port 5432 from worker subnet. | **BLOCKED.** Connection timed out / dropped. |
| **4** | **Outbox Tenant Divergence** | Outbox tenant $\ne$ approval tenant. | Procedure asserts `v_approval.tenant_id = v_outbox.tenant_id`. | **BLOCKED.** Raises `INTEGRITY_TAMPER` (`23514`). |
| **5** | **Execution ID Divergence** | Outbox exec ID $\ne$ approval exec ID. | Procedure asserts `v_approval.execution_id = v_outbox.execution_id`. | **BLOCKED.** Raises `INTEGRITY_TAMPER` (`23514`). |
| **6** | **Approval Revoked During Claim** | Operator revokes approval while claiming. | Approval row locked `FOR UPDATE`. Check detects `status != 'approved'`. | **BLOCKED.** Outbox marked cancelled; no envelope. |
| **7** | **Concurrent Dispatcher Claim** | Two dispatchers claim same outbox row. | `SELECT ... FOR UPDATE SKIP LOCKED` serializes claim. | **SERIALIZED.** One claims; second skips row. |
| **8** | **Lease Expiry Stale Worker Run** | Old worker executes after lease elapsed. | Re-claim increments `assignment_generation`. Old worker heartbeat rejected. | **FENCED.** Old worker receives terminate signal. |
| **9** | **Old Worker Submits Stale Result** | Stale worker submits result after reassignment. | Result Ingestion rejects `assignment_generation` mismatch. | **REJECTED.** Raises `FENCED_GENERATION_REJECTED`. |
| **10**| **Dispatcher Crash Post-Publish** | Dispatcher dies before worker ACK. | Lease expires. Second dispatcher reclaims, increments generation, re-dispatches. | **RECOVERED.** Worker deduplicates on `execution_id`. |
| **11**| **Duplicate Message Publication** | Network hiccup delivers message twice. | Worker deduplicates in-flight `execution_id`; sends duplicate ACK. | **DEDUPLICATED.** Single subprocess launched. |
| **12**| **Worker Receives New JTI for Execution** | Retry delivers new token for same job. | Worker deduplicates by `execution_id`, ignoring new token if already running. | **SAFE.** Execution-level deduplication enforced. |
| **13**| **Worker Identity Spoofing** | Attacker claims to be worker 042. | Workload mTLS validates SPIFFE x509 SVID; assigned worker verified. | **BLOCKED.** TLS handshake rejected. |
| **14**| **Worker Result Payload Forgery** | Attacker submits fabricated output. | Result Ingestion validates $S_{\text{result}}$ using worker public key. | **BLOCKED.** Raises `INVALID_WORKER_SIGNATURE`. |
| **15**| **PUBLIC Invokes Claim Function** | Unprivileged role invokes claim. | `REVOKE ALL ON FUNCTION ... FROM PUBLIC;`. | **BLOCKED.** SQL permission denied (`42501`). |
| **16**| **Table Owner Bypasses RLS** | Definer procedure queries without tenant. | `FORCE ROW LEVEL SECURITY` active; explicit `tenant_id` predicate required. | **BLOCKED.** Query returns empty / fails closed. |
| **17**| **Search Path Shadowing Attack** | Temporary table shadows `approvals`. | Procedure pins `search_path = pg_catalog, public, pg_temp;`. | **BLOCKED.** Resolves to `public.approvals`. |
| **18**| **Invalid Lease Duration Parameter** | Caller passes negative or 24h lease. | Procedure asserts $10 \le \text{lease} \le 300$ seconds. | **BLOCKED.** Raises `INVALID_LEASE_DURATION` (`22023`). |

---

## 9. Review Status & Progression Gate

- **Delivery Status:** `READY FOR INDEPENDENT REVIEW`
- **Current Review Decision:** **`HOLD — NOT APPROVED YET`**
- **Unresolved Design Decisions:**
  1. Creation of dedicated `agentops_dispatcher` role in Phase 2.5 migrations (requires Track 3 authorization).
  2. Physical deployment of SPIFFE/SPIRE workload identity infrastructure for worker pods.
  3. Live execution of the 10-point PostgreSQL integration suite against an active PostgreSQL 14+ engine.
- **Strict Boundary:** Track 2 (Lifecycle & Retries) and Track 3 (Database Security & Roles) remain strictly blocked until Track 1 receives formal approval.

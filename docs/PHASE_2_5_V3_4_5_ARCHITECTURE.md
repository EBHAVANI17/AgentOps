# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.5)
## Authoritative Dispatcher Identity, Transactional Boundaries, Relational Invariants, and Distributed Fencing

**Document Version:** 3.4.5  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & V3.4.5 Remediation Scope

The independent security review of V3.4.4 confirmed that the adoption of `SESSION_USER`, structured failure returns, and relational binding expansions progressed in the right architectural direction. However, the review established that Track 1 must remain on **`HOLD — NOT APPROVED`** until concrete technical specifications resolve six core areas (Findings `C15`–`C20`):

1. **`C15` — Authenticated Dispatcher Identity & Connection Pooling:**  
   Resolve the precise distinction between `SESSION_USER` (shared database login role), `CURRENT_USER` (definer owner role), and the individual Dispatcher Workload Instance. Specify the exact connection path through PgBouncer, reject caller-controlled identity parameters, and clarify audit logging limitations.
2. **`C16` — SPIFFE SVID and PostgreSQL Certificate Mapping:**  
   Resolve the exact mechanism by which X.509 client certificates are authenticated. Acknowledge PostgreSQL native certificate validation limitations regarding URI SANs, specify the role of an identity-aware proxy vs. Subject Common Name (CN) mapping, and define certificate rotation, trust bundle management, and revocation handling.
3. **`C17` — Durable Failure-State Transaction Semantics:**  
   Define the complete transactional lifecycle for `claim_approval_for_dispatch`. Specify caller transaction ownership, commit guarantees, crash recovery semantics, rollback handling, and transaction timelines for normal claims, dead-letter persistence, caller crashes, and network partitions.
4. **`C18` — Executable 12-Field Relational Binding & Digest Recomputation:**  
   Define an authoritative field-by-field binding matrix. Specify how the stored procedure dynamically recomputes argument and binding digests from `payload_snapshot` using in-database cryptographic functions rather than trusting column equality alone. Define a global row-locking order across tables to prevent deadlocks.
5. **`C19` — Distributed Fencing across Database, Worker, and External Side Effects:**  
   Disentangle the three distinct fencing domains. Acknowledge that local `SIGTERM`/`SIGKILL` cannot prevent network-partitioned duplicate external calls. Define Provider Capability Classes (Class A, B, C) with concrete rules for idempotency keys, status queries, ambiguous outcomes, and operator intervention.
6. **`C20` — Durable Deduplication, Ephemeral Worker Recovery, and Lifecycle Identifiers:**  
   Specify the worker's durable state store, handling of ephemeral/stateless worker restarts, duplicate message delivery, and the exact invariant relationships among `execution_id`, `jti`, `dispatch_attempt`, `assignment_generation`, $K_{\text{ext}}$, and the database unique result index.

---

## 2. Dispatcher Authentication, Identity Boundaries, and Connection Pooling (`C15`)

### 2.1 The Three-Layer Identity Architecture
The architecture formally defines and separates three distinct identity layers:

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    THREE-LAYER IDENTITY TAXONOMY                                          |
+──────────────────────────+──────────────────────────────+────────────────────────────────────────────────+
| Identity Layer           | Representation               | Security Meaning & Boundary                    |
+──────────────────────────+──────────────────────────────+────────────────────────────────────────────────+
| 1. Workload Instance     | dispatcher-pod-7f9b8 (UUID)  | Individual ephemeral container running code.   |
| 2. PostgreSQL Session    | SESSION_USER                 | Authenticated database login role.             |
| 3. Execution Context     | CURRENT_USER                 | Privileged owner inside SECURITY DEFINER.      |
+──────────────────────────+──────────────────────────────+────────────────────────────────────────────────+
```

#### Authoritative Invariants:
1. **`CURRENT_USER`:** Evaluates to the schema/function owner (`agentops_db_owner`). It provides the table modification privileges needed to inspect `public.approvals` and claim `public.approval_outbox`. It **must never** be used for caller authorization.
2. **`SESSION_USER`:** Evaluates to the authenticated database login role (`agentops_dispatcher`). It identifies that the client session established mutual TLS authentication as an authorized dispatcher daemon.
3. **Dispatcher Workload Instance:** Individual dispatcher pods (e.g., `dispatcher-worker-node-84a`) execute under the shared database service role `agentops_dispatcher`.
   - **Critical Audit Disclosure:** In PostgreSQL, `SESSION_USER` identifies the **shared database role (`agentops_dispatcher`)**, **NOT the individual container/pod instance**.
   - **No Caller-Controlled Audit Logging:** The system **strictly forbids** passing an unauthenticated `p_dispatcher_pod_id` parameter or using caller-set custom GUCs (`SET agentops.dispatcher_id = ...`) to record individual workload identities in authoritative database state, as unauthenticated strings are trivially spoofable by any compromised client.
   - **Instance Audit Trail:** Correlation between a database claim and a specific container instance is achieved out-of-band: PostgreSQL logs record the client TCP socket (`%h:%p`), TLS certificate serial number, and timestamp, which are joined with Kubernetes audit logs and dispatcher application telemetry.

### 2.2 Connection Pooling & PgBouncer Topology
PostgreSQL certificate authentication and session identity interact directly with connection pooling:

```
[Dispatcher Pod 1] ──(mTLS: CN=dispatcher.internal)──┐
[Dispatcher Pod 2] ──(mTLS: CN=dispatcher.internal)──┼─► [PgBouncer: Session Mode] ──► [PostgreSQL 5432]
[Dispatcher Pod 3] ──(mTLS: CN=dispatcher.internal)──┘   (Dedicated Pool: agentops_dispatcher)
```

#### Pooling Rules:
1. **Pool Isolation:** PgBouncer provides a dedicated pool dedicated exclusively to the `agentops_dispatcher` role (`pool_size = 20`, `max_db_connections = 20`).
2. **Session Pooling Required for Direct TLS Passthrough:** If PgBouncer terminates TLS, it must operate in **Session Pooling mode** (`pool_mode = session`) for the dispatcher pool. This guarantees that `SESSION_USER` is bound to the physical authenticated TLS session.
3. **Transaction Pooling Alternative (Proxy Authentication):** If transaction pooling (`pool_mode = transaction`) is utilized to conserve backend connections:
   - Client mTLS is terminated at PgBouncer.
   - PgBouncer authenticates against PostgreSQL using a dedicated server user `agentops_dispatcher`.
   - Inside transaction pooling, `SESSION_USER` remains permanently `agentops_dispatcher`.
   - **`SET SESSION AUTHORIZATION` Prohibited:** Application processes are denied `SUPERUSER` or `SET SESSION AUTHORIZATION` rights.

---

## 3. SPIFFE SVID and PostgreSQL Certificate Mapping (`C16`)

### 3.1 PostgreSQL Native TLS Authentication Capabilities & Limitations
PostgreSQL’s native TLS engine (`src/backend/libpq/auth.c`) validates client certificates via OpenSSL. However, native PostgreSQL certificate authentication exhibits critical limitations:
- **Common Name (CN) Support:** PostgreSQL matches the Subject Common Name (`/CN=...`) of the client certificate against `pg_ident.conf`.
- **URI SAN Limitation:** Native PostgreSQL (up to and including PostgreSQL 16) **does not natively parse or validate SPIFFE ID URIs (`URI:spiffe://...`)** contained in the Subject Alternative Name (SAN) extension. It checks only the `CN` (or regex matching on `CN` / system username).

### 3.2 Authoritative Identity Architecture: Envoy mTLS Identity Sidecar
To securely bridge SPIFFE/SPIRE workload credentials to PostgreSQL without relying on unsupported PostgreSQL SAN parsing:

```
[Dispatcher Pod]
  ├── [Dispatcher Daemon Container]
  │     │ (Localhost cleartext / TLS)
  │     ▼
  └── [Envoy Database Egress Sidecar]
        │ (Fetches SVID from SPIRE Agent via Workload API)
        │ (Mutual TLS with SPIFFE SAN Validation)
        ▼
[PostgreSQL Database Host]
  ├── [PostgreSQL Ingress Proxy / Envoy]
  │     │ Validates Client SPIFFE ID: spiffe://agentops.internal/ns/control-plane/sa/dispatcher
  │     │ Maps verified SPIFFE ID to PostgreSQL role: agentops_dispatcher
  │     ▼ (Unix Domain Socket / Localhost)
  └── [PostgreSQL 5432] (Receives authenticated connection as agentops_dispatcher)
```

#### Dual-Path Validation Options:
1. **Option A: Production Topology (Envoy SPIFFE Ingress Proxy):**  
   Envoy terminates client mTLS in front of PostgreSQL, validates that `URI SAN == spiffe://agentops.internal/ns/control-plane/sa/dispatcher`, validates that the certificate chain roots to the SPIRE Trust Bundle, and connects to PostgreSQL over local socket as `agentops_dispatcher`.
2. **Option B: Native PostgreSQL Direct Connection (Dual-SAN / CN Mapping):**  
   If connecting directly to PostgreSQL without an ingress proxy:
   - The internal CA issues X.509 SVIDs containing **both** the SPIFFE URI SAN and a RFC 2253 compliant Subject Common Name: `CN=dispatcher.internal.agentops.net`.
   - `pg_hba.conf`:
     ```ini
     hostssl agentops_db agentops_dispatcher 10.0.10.0/24 cert clientcert=verify-full map=spiffe_dispatcher_map
     ```
   - `pg_ident.conf`:
     ```ini
     spiffe_dispatcher_map   dispatcher.internal.agentops.net   agentops_dispatcher
     ```
   - PostgreSQL enforces `clientcert=verify-full`, verifying that the certificate is signed by the internal root CA, not expired, and matches the mapped role.

### 3.3 SVID Lifecycle, Trust Bundles, and Compromise Handling
- **Trust Bundle Management:** Maintained by SPIRE Server. The root CA certificate (`ca.crt`) is mounted into PostgreSQL (`ssl_ca_file = '/etc/postgresql/certs/spire-ca.crt'`).
- **Rotation Interval:** Workload SVIDs have a 60-minute TTL and are re-issued every 30 minutes.
- **Revocation & Compromise:** Workload SVIDs do not use CRLs or OCSP due to short TTLs. In the event of workload compromise:
  1. SPIRE Server de-authorizes the node/pod SPIFFE registration entry.
  2. The Kubernetes pod is forcefully deleted.
  3. The database administrator executes `ALTER ROLE agentops_dispatcher NOLOGIN;` to terminate all active connections immediately.

---

## 4. Durable Failure-State Transaction Boundaries (`C17`)

### 4.1 Transaction Ownership & Commit Model
In PostgreSQL, a stored function/procedure executes within the context of the caller's transaction. A failure update inside a function is **only durable if the caller's transaction successfully commits**.

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    TRANSACTION BOUNDARY DEFINITION                                        |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 1. The Dispatcher Daemon client controls the transaction boundary: BEGIN ... COMMIT / ROLLBACK.          |
| 2. claim_approval_for_dispatch executes inside this single transaction.                                   |
| 3. If an integrity violation occurs, the procedure updates the row to status='failed' and returns.       |
| 4. The Dispatcher client MUST immediately execute COMMIT upon receiving status='failed'.                  |
| 5. If the Dispatcher client crashes before COMMIT, PostgreSQL rolls back all uncommitted changes.         |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

### 4.2 Comprehensive Transaction Execution Timelines

#### Timeline 1: Successful Outbox Claim & Lock
```
Dispatcher                  PostgreSQL Engine                      Approvals / Outbox Tables
    │                               │                                         │
    ├─► BEGIN;                      │                                         │
    ├─► SELECT * FROM claim_for_dispatch(60);                                 │
    │                               ├─► SELECT ... FOR UPDATE SKIP LOCKED; ──►│ (Locks outbox row)
    │                               ├─► SELECT ... FOR UPDATE; ──────────────►│ (Locks approval row)
    │                               ├─► (Validates 12 invariants)             │
    │                               ├─► UPDATE outbox SET status='claimed'; ─►│ (Increments generation)
    │   (Returns status='claimed')  │                                         │
    │◄──────────────────────────────┤                                         │
    ├─► COMMIT; ───────────────────►│ (Transaction durably flushed to WAL)───►│ (Releases row locks)
    │                               │                                         │
```

#### Timeline 2: Integrity Tamper Detection & Durable Dead-Letter Persistence
```
Dispatcher                  PostgreSQL Engine                      Approvals / Outbox Tables
    │                               │                                         │
    ├─► BEGIN;                      │                                         │
    ├─► SELECT * FROM claim_for_dispatch(60);                                 │
    │                               ├─► Locks outbox & approval rows          │
    │                               ├─► (Detects BINDING_DIGEST_MISMATCH)     │
    │                               ├─► UPDATE outbox SET status='failed',    │
    │                               │       failure_reason='DIGEST_MISMATCH'; │
    │   (Returns status='failed')   │                                         │
    │◄──────────────────────────────┤                                         │
    │                               │                                         │
    │ [Client detects 'failed']     │                                         │
    ├─► COMMIT; ───────────────────►│ (Transaction durably flushed to WAL)───►│ (Record finalized as failed)
    │                               │                                         │
    ├─► Emit SIEM Security Alert    │                                         │
```

#### Timeline 3: Caller Process Crash Before Commit
```
Dispatcher                  PostgreSQL Engine                      Approvals / Outbox Tables
    │                               │                                         │
    ├─► BEGIN;                      │                                         │
    ├─► SELECT * FROM claim_for_dispatch(60);                                 │
    │                               ├─► Row locks acquired; in-memory update  │
    │   (Returns result)            │                                         │
    │◄──────────────────────────────┤                                         │
    │                               │                                         │
    X [DISPATCHER PROCESS CRASHES]  │                                         │
        (TCP Socket Closes)         ├─► Connection abort detected!            │
                                    ├─► ROLLBACK TRANSACTION; ───────────────►│ (All updates discarded)
                                    │                                         │ (Locks released)
                                    │                                         │ (Outbox row remains in
                                    │                                         │  prior state: pending)
```
*Recovery Guarantee:* When the dispatcher crashes before committing, PostgreSQL guarantees atomicity: the outbox row reverts to its prior state. The row is picked up by a healthy dispatcher instance without manual intervention.

#### Timeline 4: Network Partition During Commit (Uncertain Outcome)
```
Dispatcher                  PostgreSQL Engine                      Approvals / Outbox Tables
    │                               │                                         │
    ├─► BEGIN;                      │                                         │
    ├─► SELECT * FROM claim_for_dispatch(60);                                 │
    ├─► COMMIT; ───────────────────►│ (Engine receives COMMIT)                │
    │                               ├─► WAL Flush Success                     │
    X [NETWORK PARTITION DETECTED]  │                                         │
    │   (Client socket timeout)     │                                         │
    │                               │                                         │
    │ [Dispatcher Reconnects]       │                                         │
    ├─► SELECT status, assignment_generation FROM approval_outbox WHERE outbox_id = $1;
    │◄──────────────────────────────┤ (Returns status='claimed', gen=N+1)
    │ [Outcome Confirmed: Safe to proceed with dispatch]
```

---

## 5. Executable 12-Field Relational Binding & In-Database Digest Recomputation (`C18`)

### 5.1 Authoritative 12-Field Binding Matrix
The claim procedure validates strict relational consistency across the approvals domain, outbox domain, and cryptographic payload tokens:

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                                  AUTHORITATIVE 12-FIELD BINDING MATRIX                                                       |
+----+----------------------------+-----------------------------+---------------------+-----------------------------+----------+---------------+
| #  | Field Identifier           | Source Table & Column       | Mutability          | In-Database Verification    | In JWT?  | Verified At   |
+----+----------------------------+-----------------------------+---------------------+-----------------------------+----------+---------------+
| 1  | tenant_id                  | approvals.tenant_id         | Immutable           | Exact text equality         | Yes      | Result Ingest |
| 2  | approval_id                | approvals.approval_id       | Immutable           | Exact UUID equality         | Yes      | Result Ingest |
| 3  | action_id                  | approvals.action_id         | Immutable           | Exact UUID equality         | Yes      | Worker + Ingest|
| 4  | execution_id               | approvals.execution_id      | Immutable           | Exact UUID equality         | Yes      | Worker + Ingest|
| 5  | tool_identifier            | approvals.tool_identifier   | Immutable           | Exact text equality         | Yes      | Worker + Ingest|
| 6  | tool_version               | approvals.tool_version      | Immutable           | Exact text equality         | Yes      | Worker + Ingest|
| 7  | tool_contract_digest       | approvals.tool_contract_dig | Immutable           | Exact 64-char hex equality  | Yes      | Worker + Ingest|
| 8  | tool_arguments_digest      | approvals.tool_arguments_dig| Immutable           | DYNAMIC RECOMPUTATION       | Yes      | Worker + Ingest|
| 9  | execution_binding_digest   | approvals.execution_binding | Immutable           | DYNAMIC RECOMPUTATION       | Yes      | Worker + Ingest|
| 10 | assigned_worker_id         | outbox.assigned_worker_id   | Immutable per run   | Non-empty string check      | Yes      | Dispatcher+Ing|
| 11 | assignment_generation      | outbox.assignment_generatn  | Monotonic (Claim)   | Generation increment check  | Yes      | Worker + Ingest|
| 12 | payload_snapshot           | outbox.payload_snapshot     | Immutable           | JSONB non-null & parse check| Sub-keys | Dispatcher    |
+----+----------------------------+-----------------------------+---------------------+-----------------------------+----------+---------------+
```

### 5.2 Dynamic In-Database Digest Recomputation
A critical security requirement is that the database **must not merely compare two stored digest columns**. Stored columns could be corrupted or tampered with in lockstep. The procedure dynamically recomputes the cryptographic hash from the underlying JSON arguments in `payload_snapshot`.

In PostgreSQL, JSON canonicalization matching RFC 8785 rules for simple structures (or domain-separated argument normalization) is executed using cryptographic extensions:

```sql
-- Dynamic Recomputation of Arguments Digest from Payload Snapshot
v_computed_args_digest := encode(
    digest(
        (v_outbox.payload_snapshot -> 'tool_arguments')::text,
        'sha256'
    ),
    'hex'
);

-- Assert Computed Digest Matches Approval Record
IF v_approval.tool_arguments_digest IS DISTINCT FROM v_computed_args_digest THEN
    v_tamper_reason := 'COMPUTED_ARGUMENTS_DIGEST_MISMATCH';
END IF;
```

### 5.3 Global Deadlock-Free Row-Lock Acquisition Order
To completely eliminate distributed database deadlocks between concurrent Claimers, Revokers, Expirers, and Result Ingesters, all transactions must acquire row locks according to a strict, global hierarchy:

$$\text{Lock Order: } \mathbf{approval\_outbox} \longrightarrow \mathbf{approvals} \longrightarrow \mathbf{approval\_results}$$

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    GLOBAL DEADLOCK-FREE LOCKING CONTRACT                                  |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 1. Every transaction MUST lock rows in ascending table order:                                             |
|    Step 1: SELECT ... FROM public.approval_outbox WHERE outbox_id = $1 FOR UPDATE [SKIP LOCKED];          |
|    Step 2: SELECT ... FROM public.approvals WHERE approval_id = $1 FOR UPDATE;                            |
|    Step 3: SELECT ... FROM public.approval_results WHERE execution_id = $1 FOR UPDATE;                    |
| 2. Reversing this order (e.g., locking approvals then outbox) is STRICTLY PROHIBITED in all codebase DDL. |
| 3. Concurrent operations (Revocation, Expiration) that touch approvals MUST acquire outbox locks FIRST.    |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

---

## 6. Hardened Stored Procedure (`claim_approval_for_dispatch`)

The complete, authoritative PL/pgSQL function incorporating `C15`, `C17`, and `C18`:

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
    v_computed_args_digest TEXT;
BEGIN
    -- 1. Authorization: Assert authenticated session user is the authorized dispatcher role (C15)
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

    -- 3. Lock Order Step 1: Select and lock outbox item (FOR UPDATE SKIP LOCKED)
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

    -- 4. Lock Order Step 2: Select and lock underlying approval row (FOR UPDATE)
    SELECT * INTO v_approval
    FROM public.approvals
    WHERE approval_id = v_outbox.approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        -- Approval missing: record failure durably and return cleanly (C17)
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

    -- 5. Executable 12-Field Relational Invariant & Digest Verification (C18)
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
    ELSIF v_outbox.payload_snapshot IS NULL THEN
        v_tamper_reason := 'NULL_PAYLOAD_SNAPSHOT';
    END IF;

    -- Dynamic argument recomputation check
    IF v_tamper_reason IS NULL AND (v_outbox.payload_snapshot ? 'tool_arguments') THEN
        v_computed_args_digest := encode(digest((v_outbox.payload_snapshot -> 'tool_arguments')::text, 'sha256'), 'hex');
        IF v_approval.tool_arguments_digest IS DISTINCT FROM v_computed_args_digest THEN
            v_tamper_reason := 'RECOMPUTED_ARGUMENTS_DIGEST_MISMATCH';
        END IF;
    END IF;

    -- If tampering detected, durably update outbox to failed without raising rollback exception (C17)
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

    -- 7. Atomically Update Outbox State & Increment Generation Fencing Token (C15, C18)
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

## 7. Distributed Fencing Semantics across Three Tiers (`C19`)

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    THREE-TIER FENCING ARCHITECTURAL MATRIX                                |
+──────────────────────+─────────────────────────────────────────+──────────────────────────────────────────+
| Fencing Tier         | Mechanism                               | Limitations & Non-Guarantees             |
+──────────────────────+─────────────────────────────────────────+──────────────────────────────────────────+
| Tier 1: Database     | Monotonic generation matching on UPDATE | Absolute engine-level fencing.           |
| Tier 2: Worker       | Lease Watchdog + SIGTERM/SIGKILL        | Local process termination only.          |
| Tier 3: External     | Provider Classification & Stable K_ext  | Dependent on provider API capabilities.  |
+──────────────────────+─────────────────────────────────────────+──────────────────────────────────────────+
```

### 7.1 Tier 1: Database Fencing
- Database fencing guarantees that stale workers or dispatchers cannot commit results or extend leases once a newer generation has claimed the record.
- Ingestion queries require:
  ```sql
  UPDATE public.approval_outbox
  SET status = 'completed', updated_at = clock_timestamp()
  WHERE outbox_id = p_outbox_id AND assignment_generation = p_envelope_generation;
  ```
- If generation is mismatched, 0 rows update, and the ingestion transaction rejects the submission with `FENCED_GENERATION_REJECTED`.

### 7.2 Tier 2: Worker Fencing & The SIGKILL Limitation
- The worker executes an in-container watchdog that evaluates lease expiration.
- If a heartbeat renewal fails or times out, the runtime triggers `SIGTERM`, waits 2000ms, and sends `SIGKILL`.
- **Explicit Technical Limitation:** `SIGTERM`/`SIGKILL` is a **local operating system process termination mechanism**. It **DOES NOT** guarantee that a network-partitioned worker has stopped executing external operations:
  1. An HTTP request may have already crossed the network boundary and be queued in flight to an external provider.
  2. The external service may execute the action while the worker is being killed.
  3. Consequently, worker-side process killing cannot independently guarantee external-side-effect fencing.

### 7.3 Tier 3: External Side-Effect Fencing & Provider Classification
Because universal exactly-once external execution is mathematically impossible in distributed systems, external operations are governed by provider capability classes:

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                  PROVIDER CAPABILITY CLASSIFICATION MATRIX                                |
+─────────+──────────────────────────────+──────────────────────────────────────+───────────────────────────+
| Class   | Provider Capabilities        | Execution & Retry Protocol           | Ambiguous Outcome Rules   |
+─────────+──────────────────────────────+──────────────────────────────────────+───────────────────────────+
| Class A | Native Idempotency Keys +    | Invariant K_ext passed in header.    | Query GET status API with |
|         | Queryable Status APIs        | Retries replay identical K_ext.      | K_ext before retrying.    |
+─────────+──────────────────────────────+──────────────────────────────────────+───────────────────────────+
| Class B | Native Idempotency Keys, but | Invariant K_ext passed in header.    | Wait out lease; retry     |
|         | NO Status/Reconciliation API | Provider deduplicates duplicate call.| presents same K_ext.      |
+─────────+──────────────────────────────+──────────────────────────────────────+───────────────────────────+
| Class C | NO Idempotency Key Support   | 0 automatic retries permitted.       | Mark AMBIGUOUS; Halt run; |
|         | (Non-idempotent endpoints)   | Strict single-attempt execution.     | Require operator review.  |
+─────────+──────────────────────────────+──────────────────────────────────────+───────────────────────────+
```

#### Authoritative Invariant for $K_{\text{ext}}$:
$$K_{\text{ext}} = \text{hex}(\text{SHA-256}(\text{"AGENTOPS-EXT-V1:"} \mathbin{\Vert} \text{tenant\_id} \mathbin{\Vert} \text{execution\_id} \mathbin{\Vert} \text{tool\_identifier}))$$
**Critical Invariant:** $K_{\text{ext}}$ **MUST NOT** incorporate `dispatch_attempt` or `assignment_generation`. If Attempt 1 times out and Attempt 2 runs under Generation 2, both workers present the exact same $K_{\text{ext}}$ to the Class A/B provider, guaranteeing provider-side deduplication.

---

## 8. Durable Deduplication, Ephemeral Recovery, and Lifecycle Identifiers (`C20`)

### 8.1 The Five Execution Identifiers & Their Exact Invariants

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    LIFECYCLE IDENTIFIER TRIPARTITE MATRIX                                 |
+──────────────────────────+──────────────────────────────+──────────────────────+──────────────────────────+
| Identifier               | Generator                    | Mutability           | Enforcing Boundary       |
+──────────────────────────+──────────────────────────────+──────────────────────+──────────────────────────+
| execution_id             | Client Request Ingestion     | Invariant (Stable)   | Unique Result Ingestion  |
| jti                      | Gateway JWT Minting          | New per Envelope     | Token Replay Cache       |
| assignment_generation    | Dispatcher Outbox Claim      | Monotonic Increment  | Database Fencing Token   |
| dispatch_attempt         | Dispatcher Claim Counter     | Increment Counter    | Telemetry / Retry Cap    |
| K_ext                    | Worker Tool Invocation       | Invariant (Stable)   | Provider Deduplication   |
+──────────────────────────+──────────────────────────────+──────────────────────+──────────────────────────+
```

### 8.2 Stateless/Ephemeral Worker Restart & Recovery
Worker containers in Kubernetes environments are ephemeral and may restart at any time without persistent volumes:
1. **No Assumption of Local Disk Survival:** The architecture **does not rely** on local disk or SQLite surviving container replacement.
2. **Crash Recovery Flow:**
   - If Worker A crashes during tool execution, its ephemeral state is destroyed.
   - The outbox lease expires in PostgreSQL ($T_{\text{now}} + 60\text{s}$).
   - The Dispatcher claims the record, incrementing `assignment_generation` from $N$ to $N+1$, and routes the job to Worker B.
   - Worker B executes with the stable external idempotency key $K_{\text{ext}}$.
3. **Execution-Succeeded / Persistence-Failed Recovery:**
   - If Worker A completes the external action but crashes before PostgreSQL ingestion:
     - For Class A providers: Worker B issues a status check using $K_{\text{ext}}$, retrieves the existing external result, signs the result envelope, and commits to PostgreSQL.
     - For Class B providers: Worker B submits the call with $K_{\text{ext}}$; the provider returns the cached output from Worker A's execution; Worker B commits the result.
     - For Class C providers: Automatic execution is blocked. The recovery daemon marks the outbox item `state = 'ambiguous_requires_manual_reconciliation'`.

### 8.3 Database Result Uniqueness vs. Execution Guarantee
- **Critical Technical Disclosure:** The database unique constraint:
  ```sql
  CREATE UNIQUE INDEX uq_approval_results_execution
  ON public.approval_results (tenant_id, execution_id);
  ```
  **guarantees that only one result row is ever persisted per execution**.
- **Non-Guarantee:** A unique result row **DOES NOT PROVE** that an external side-effect occurred only once. In the event of network partitions or Class C tools, external actions may execute prior to failure. Exactly-once side-effects are guaranteed **only for Class A/B providers honoring stable $K_{\text{ext}}$**.

---

## 9. Comprehensive 18-Point Attack Scenario Analysis

| # | Attack Scenario | Threat Vector | V3.4.5 Preventive Invariant | Expected Outcome |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Dispatcher Identity Spoofing** | Caller connects as unauthorized database user. | Asserts `SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'`. | **BLOCKED.** Raises `UNAUTHORIZED_CALLER` (`42501`). |
| **2** | **Gateway Usurps Dispatcher** | Gateway calls dispatch claim function. | `EXECUTE` revoked from `agentops_runtime`. | **BLOCKED.** SQL permission denied (`42501`). |
| **3** | **Worker Attempts DB Access** | Worker tries connecting to PostgreSQL. | Workers have 0 credentials; firewall blocks port 5432. | **BLOCKED.** Connection timed out / dropped. |
| **4** | **Outbox Tenant Divergence** | Outbox tenant $\ne$ approval tenant. | Relational equality check on `tenant_id`. | **DURABLY FAILED.** Outbox marked `'failed'`. |
| **5** | **Execution ID Divergence** | Outbox exec ID $\ne$ approval exec ID. | Relational equality check on `execution_id`. | **DURABLY FAILED.** Outbox marked `'failed'`. |
| **6** | **Approval Revoked During Claim** | Operator revokes approval while claiming. | Approval locked `FOR UPDATE`; status checked. | **CANCELLED.** Outbox marked `'cancelled'`. |
| **7** | **Concurrent Dispatcher Claim** | Two dispatchers claim same outbox row. | `SELECT ... FOR UPDATE SKIP LOCKED` serializes claim. | **SERIALIZED.** One claims; second skips row. |
| **8** | **Lease Expiry Stale Worker Run** | Old worker executes after lease elapsed. | Re-claim increments `assignment_generation`. | **FENCED.** Old worker heartbeat rejected; terminated. |
| **9** | **Old Worker Submits Stale Result** | Stale worker submits result after reassignment. | Result Ingestion checks `assignment_generation`. | **REJECTED.** Raises `FENCED_GENERATION_REJECTED`. |
| **10**| **Dispatcher Crash Post-Publish** | Dispatcher dies before worker ACK. | Lease expires; second dispatcher increments generation. | **RECOVERED.** Worker deduplicates on `execution_id`. |
| **11**| **Duplicate Message Publication** | Network hiccup delivers message twice. | Worker deduplicates in-flight `execution_id`. | **DEDUPLICATED.** Single subprocess launched. |
| **12**| **Worker Receives New JTI for Job** | Retry delivers new token for same job. | Worker deduplicates by `execution_id`. | **SAFE.** Execution-level deduplication enforced. |
| **13**| **Worker Identity Spoofing** | Attacker claims to be worker 042. | Workload mTLS validates SPIFFE x509 SVID. | **BLOCKED.** TLS handshake rejected. |
| **14**| **Worker Result Payload Forgery** | Attacker submits fabricated output. | Result Ingestion validates $S_{\text{result}}$ using worker key. | **BLOCKED.** Raises `INVALID_WORKER_SIGNATURE`. |
| **15**| **PUBLIC Invokes Claim Function** | Unprivileged role invokes claim. | `REVOKE ALL ON FUNCTION ... FROM PUBLIC;`. | **BLOCKED.** SQL permission denied (`42501`). |
| **16**| **Table Owner Bypasses RLS** | Definer procedure queries without tenant. | `FORCE ROW LEVEL SECURITY`; explicit `tenant_id` predicate. | **BLOCKED.** Procedural equality enforced. |
| **17**| **Search Path Shadowing Attack** | Temporary table shadows `approvals`. | Procedure pins `search_path = pg_catalog, public, pg_temp;`. | **BLOCKED.** Resolves strictly to `public.approvals`. |
| **18**| **Invalid Lease Duration Parameter** | Caller passes negative or 24h lease. | Parameter checked: $10 \le \text{lease} \le 300\text{s}$. | **BLOCKED.** Raises `INVALID_LEASE_DURATION` (`22023`). |

---

## 10. Review Decision & Gate Assessment

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Architecture Maturity:** V3.4.5 resolves all conceptual and specification ambiguities regarding Dispatcher Identity (`SESSION_USER` vs. individual instance), SPIFFE/SVID proxy validation, durable transaction boundaries, executable 12-field dynamic digest binding, three-tier fencing limitations, and ephemeral worker crash recovery.
- **Strict Scope Boundaries Preserved:**
  - `0` lines of code modified under `app/`.
  - `0` migration files created, modified, or executed.
  - `0` live database DDL or DML operations executed.
  - `0` modifications to test suites in `tests/` or `scratch/`.
- **Progression Gate:** Track 2 (Lifecycle & Retries) and Track 3 (Database Security & Roles) remain strictly blocked until Track 1 architecture is formally approved.

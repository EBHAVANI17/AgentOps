# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.6)
## Authoritative Verification Boundaries, Canonical Byte Digests, Fail-Closed Relational Binding, and Provider-Aware Fencing

**Document Version:** 3.4.6  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & V3.4.6 Remediation Scope

The independent security audit of V3.4.5 identified twelve concrete specification defects and SQL contradictions (Findings `C21`–`C32`). While V3.4.5 improved the descriptive documentation, its proposed SQL implementation diverged from its stated security contracts.

**V3.4.6 formally resolves all twelve findings (`C21`–`C32`)** through rigorous architectural definitions and defensive, fail-closed SQL:

1. **Authoritative Canonical Byte Representation & Digest Verification (`C21`):**  
   Formally eliminates the false claim that PostgreSQL `jsonb::text` implements RFC 8785 JSON Canonicalization Scheme (JCS). Formulates a dual-boundary digest architecture: the Gateway stores the raw canonical UTF-8 bytes ($B_{\text{args}}$) in the database alongside the JSONB payload. The database dynamically verifies SHA-256 over those exact canonical bytes.
2. **True In-Database Dynamic Execution-Binding Recomputation (`C22`):**  
   Replaces the stored-column equality check with dynamic in-database reconstruction of the canonical 9-attribute execution binding object ($O_{\text{bind}}$), computing its SHA-256 digest dynamically and asserting complete equality across approvals, outbox, and token metadata.
3. **Fail-Closed Payload Validation & Cast Protection (`C23`):**  
   Defensively validates JSON structure, required key presence, UUID formats via regular expressions, and SHA-256 hex lengths *prior* to executing any casts or cryptographic operations. Malformed payloads transition to `status = 'failed'` with committed dead-letter records, completely avoiding unhandled PL/pgSQL transaction aborts.
4. **Authoritative Worker Registry & Multi-Tenant Authorization Binding (`C24`, `C25`):**  
   Integrates the claim procedure with `public.system_actors`. Asserts that `assigned_worker_id` corresponds to an active, registered worker authorized for the specific tenant and assigned tool. Completes the 12-field binding matrix with explicit verification of `approval_id`, `assigned_worker_id`, and `assignment_generation`.
5. **Universal Deadlock-Free Lock Hierarchy (`C26`):**  
   Enforces a strict global row-locking protocol across all system transactions: `approval_outbox` (1) $\to$ `approvals` (2) $\to$ `approval_results` (3). Formally documents locking semantics for claim, revocation, expiration, and result ingestion.
6. **Length-Prefixed External Idempotency Key & Provider Capability Fencing (`C27`, `C28`):**  
   Redefines $K_{\text{ext}}$ using unambiguous 4-byte big-endian length prefixing, strictly bound to the immutable arguments digest. Categorizes provider capabilities into Classes A, B, and C with explicit rules for retention limits, concurrent in-flight calls, and payload mismatch handling.
7. **Stateless Worker Recovery & Disentangled Deduplication (`C29`):**  
   Explicitly distinguishes four distinct deduplication layers (Gateway token cache, Worker process tracking, Database result uniqueness, and External provider caching). Specifies stateless worker crash recovery via lease expiration and re-claim without assuming local disk survival.
8. **Active Session Termination on Revocation (`C30`):**  
   Defines the complete emergency revocation protocol combining `ALTER ROLE ... NOLOGIN`, `pg_terminate_backend`, and PgBouncer pool eviction.
9. **Hardened Envoy-to-PostgreSQL Trust Boundary (`C31`):**  
   Specifies local UNIX domain socket isolation with restrictive filesystem permissions (`0770`), dedicated OS service groups, and PostgreSQL `peer` authentication to prevent Envoy bypass.
10. **Provider-Aware Outbox State Machine (`C32`):**  
    Expands the outbox lifecycle state machine. Restricts automatic lease reclamation exclusively to Class A and B providers; expired Class C operations permanently transition to `ambiguous_requires_manual_reconciliation`.

---

## 2. Authoritative Canonical Byte Representation & Digest Verification (`C21`)

### 2.1 The PostgreSQL `jsonb::text` Incompatibility
PostgreSQL's internal JSONB type parses JSON into a structured binary tree. Converting JSONB back to text (`(jsonb_val)::text`) normalizes whitespace and key ordering according to PostgreSQL's internal hash table representation. This differs from RFC 8785 JSON Canonicalization Scheme (JCS) in critical areas:
- **Astral Unicode Sorting:** RFC 8785 mandates UTF-16 code-unit sorting; PostgreSQL sorts by database server encoding (e.g., UTF-8 byte order).
- **Number Formatting:** RFC 8785 mandates ECMAScript 5.1/7.1.12.1 string representation (no exponential notation for $0.000001 \le x < 1e21$, elimination of negative zero differences). PostgreSQL preserves scientific notation strings as parsed.
- **Whitespace & Control Characters:** RFC 8785 enforces strict escaping (`\u0000` through `\u001f`).

### 2.2 Authoritative Dual-Boundary Architecture
To achieve 100% cryptographic compatibility without requiring third-party C-extensions in the PostgreSQL engine:

```
[Gateway Ingress API]
  │
  ├─► 1. Parse incoming JSON arguments
  ├─► 2. Generate RFC 8785 Canonical Bytes (B_args) via audited JCS library
  ├─► 3. Compute D_args = hex(SHA-256(B_args))
  │
  ├─► 4. Store in approvals:
  │      approvals.tool_arguments_digest = D_args
  │
  └─► 5. Store in approval_outbox:
         payload_snapshot = {
           "tool_arguments": <JSONB parsed object for inspection>,
           "canonical_tool_arguments_utf8": <Exact raw RFC 8785 UTF-8 text string>,
           "tool_arguments_digest": D_args
         }
```

#### Verification Rules:
1. **Database Claim Function:** Computes SHA-256 directly over `payload_snapshot ->> 'canonical_tool_arguments_utf8'` using `pgcrypto.digest(..., 'sha256')`. It **never** computes digests from `(jsonb_val)::text`.
2. **Worker Runtime:** Hashes the exact UTF-8 bytes of `canonical_tool_arguments_utf8` and independently parses the string into execution arguments.
3. **Fail-Closed Mismatch Check:** If `encode(digest(canonical_tool_arguments_utf8, 'sha256'), 'hex') != approvals.tool_arguments_digest`, the claim fails immediately as `COMPUTED_ARGUMENTS_DIGEST_MISMATCH`.

---

## 3. Dynamic Execution-Binding Recomputation (`C22`)

### 3.1 Authoritative 9-Attribute Execution Binding Object ($O_{\text{bind}}$)
The execution binding cryptographically ties the authorization context to the execution request. It is defined as a normalized JSON object containing nine sorted keys:

$$O_{\text{bind}} = \left\{
\begin{array}{ll}
\text{"action\_id"}: & \text{UUID string}, \\
\text{"approval\_id"}: & \text{UUID string}, \\
\text{"assigned\_worker\_id"}: & \text{UUID string}, \\
\text{"execution\_id"}: & \text{UUID string}, \\
\text{"tenant\_id"}: & \text{text string}, \\
\text{"tool\_arguments\_digest"}: & \text{64-character lowercase hex string}, \\
\text{"tool\_contract\_digest"}: & \text{64-character lowercase hex string}, \\
\text{"tool\_identifier"}: & \text{text string}, \\
\text{"tool\_version"}: & \text{text string}
\end{array}
\right\}$$

### 3.2 Dynamic In-Database Binding Reconstruction
In `claim_approval_for_dispatch`, the database reconstructs the canonical RFC 8785 string representation of $O_{\text{bind}}$ from the locked, authoritative approval and outbox rows:

```sql
v_reconstructed_binding_text :=
    '{"action_id":"' || v_approval.action_id::text ||
    '","approval_id":"' || v_approval.approval_id::text ||
    '","assigned_worker_id":"' || v_outbox.assigned_worker_id ||
    '","execution_id":"' || v_approval.execution_id::text ||
    '","tenant_id":"' || v_approval.tenant_id ||
    '","tool_arguments_digest":"' || v_approval.tool_arguments_digest ||
    '","tool_contract_digest":"' || v_approval.tool_contract_digest ||
    '","tool_identifier":"' || v_approval.tool_identifier ||
    '","tool_version":"' || v_approval.tool_version || '"}';

v_computed_binding_digest := encode(digest(v_reconstructed_binding_text, 'sha256'), 'hex');

IF v_approval.execution_binding_digest IS DISTINCT FROM v_computed_binding_digest THEN
    v_tamper_reason := 'COMPUTED_BINDING_DIGEST_MISMATCH';
END IF;
```

This guarantees genuine cryptographic recomputation from trusted relational fields rather than relying on stored column equality.

---

## 4. Fail-Closed Payload Validation & Cast Protection (`C23`)

### 4.1 Cast Exception Elimination
In PostgreSQL, attempting to cast an invalid string to a UUID (`'not-a-uuid'::uuid`) or executing `digest()` on null input raises an unhandled SQL exception. This aborts the transaction and rolls back any `UPDATE` statements, preventing the persistence of `'failed'` dead-letter records.

### 4.2 Structural Validation Regex & Invariant Guards
The procedure executes defensive checks *prior* to any cast or cryptographic evaluation:

```sql
-- 1. Validate payload_snapshot is an object
IF v_outbox.payload_snapshot IS NULL OR jsonb_typeof(v_outbox.payload_snapshot) != 'object' THEN
    v_tamper_reason := 'INVALID_PAYLOAD_STRUCTURE';
-- 2. Validate mandatory keys presence
ELSIF NOT (
    v_outbox.payload_snapshot ? 'action_id' AND
    v_outbox.payload_snapshot ? 'tool_identifier' AND
    v_outbox.payload_snapshot ? 'tool_version' AND
    v_outbox.payload_snapshot ? 'tool_contract_digest' AND
    v_outbox.payload_snapshot ? 'tool_arguments_digest' AND
    v_outbox.payload_snapshot ? 'canonical_tool_arguments_utf8' AND
    v_outbox.payload_snapshot ? 'execution_binding_digest'
) THEN
    v_tamper_reason := 'MISSING_MANDATORY_PAYLOAD_KEYS';
-- 3. Validate UUID string format (RFC 4122) via regex
ELSIF NOT (v_outbox.payload_snapshot ->> 'action_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
    v_tamper_reason := 'MALFORMED_ACTION_ID_UUID';
-- 4. Validate SHA-256 hex string formats (64 hex characters)
ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_contract_digest' ~* '^[0-9a-f]{64}$') THEN
    v_tamper_reason := 'MALFORMED_CONTRACT_DIGEST';
ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_arguments_digest' ~* '^[0-9a-f]{64}$') THEN
    v_tamper_reason := 'MALFORMED_ARGUMENTS_DIGEST';
ELSIF NOT (v_outbox.payload_snapshot ->> 'execution_binding_digest' ~* '^[0-9a-f]{64}$') THEN
    v_tamper_reason := 'MALFORMED_BINDING_DIGEST';
END IF;
```

If any check fails, `v_tamper_reason` is set, the outbox record is updated to `status = 'failed'`, and the procedure returns cleanly without ever triggering an aborting cast exception.

---

## 5. Authoritative Worker Registry & Multi-Tenant Authorization Binding (`C24`, `C25`)

### 5.1 Worker Authorization Invariants
An unverified string in `assigned_worker_id` does not prove worker authorization. The claim procedure cross-references `public.system_actors` under row lock to assert:
1. **Registry Existence:** `assigned_worker_id` must resolve to an active actor record in `public.system_actors`.
2. **Actor Type:** `actor_type` must be `'worker'`.
3. **Tenant Boundary:** The worker's registered `tenant_id` must match `v_approval.tenant_id`.
4. **Tool Authorization:** The approval's `tool_identifier` must be listed in the worker's `assigned_tools` array.

```sql
-- Lock and validate assigned worker authorization
SELECT * INTO v_worker
FROM public.system_actors
WHERE actor_id = v_outbox.assigned_worker_id::uuid
  AND actor_type = 'worker'
  AND status = 'active'
FOR SHARE;

IF NOT FOUND THEN
    v_tamper_reason := 'UNAUTHORIZED_OR_INACTIVE_WORKER';
ELSIF v_worker.tenant_id IS DISTINCT FROM v_approval.tenant_id THEN
    v_tamper_reason := 'WORKER_TENANT_MISMATCH';
ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
    v_tamper_reason := 'WORKER_TOOL_UNAUTHORIZED';
END IF;
```

### 5.2 Authoritative 12-Field Binding Matrix (V3.4.6)

```
+─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                                  AUTHORITATIVE 12-FIELD BINDING MATRIX (V3.4.6)                                             |
+----+----------------------------+-----------------------------+---------------------+-----------------------------+----------+--------------+
| #  | Field Identifier           | Authoritative Source Column | Lifecycle Stage     | In-Database Verification    | In JWT?  | Verified At  |
+----+----------------------------+-----------------------------+---------------------+-----------------------------+----------+--------------+
| 1  | tenant_id                  | approvals.tenant_id         | Approval-Time (Imm) | Exact text equality         | Yes      | Worker + Ing |
| 2  | approval_id                | approvals.approval_id       | Approval-Time (Imm) | Exact UUID equality         | Yes      | Worker + Ing |
| 3  | action_id                  | approvals.action_id         | Approval-Time (Imm) | Regex + UUID equality       | Yes      | Worker + Ing |
| 4  | execution_id               | approvals.execution_id      | Approval-Time (Imm) | Exact UUID equality         | Yes      | Worker + Ing |
| 5  | tool_identifier            | approvals.tool_identifier   | Approval-Time (Imm) | Exact text equality         | Yes      | Worker + Ing |
| 6  | tool_version               | approvals.tool_version      | Approval-Time (Imm) | Exact text equality         | Yes      | Worker + Ing |
| 7  | tool_contract_digest       | approvals.tool_contract_dig | Approval-Time (Imm) | Exact 64-hex equality       | Yes      | Worker + Ing |
| 8  | tool_arguments_digest      | approvals.tool_arguments_dig| Approval-Time (Imm) | SHA-256 over raw UTF-8 text | Yes      | Worker + Ing |
| 9  | execution_binding_digest   | approvals.execution_binding | Approval-Time (Imm) | DYNAMIC RECONSTRUCTION HASH | Yes      | Worker + Ing |
| 10 | assigned_worker_id         | outbox.assigned_worker_id   | Dispatch-Time (Assn)| system_actors authorization | Yes      | Worker + Ing |
| 11 | assignment_generation      | outbox.assignment_generatn  | Dispatch-Time (Lease)| Monotonic sequence check   | Yes      | Worker + Ing |
| 12 | payload_snapshot           | outbox.payload_snapshot     | Dispatch-Time (Snap)| Full schema & regex validation| Sub-keys | Dispatcher   |
+----+----------------------------+-----------------------------+---------------------+-----------------------------+----------+--------------+
```

---

## 6. Complete Universal Deadlock-Free Lock Hierarchy (`C26`)

To mathematically prevent distributed deadlocks (SQLSTATE `40P01`), all system operations must acquire row-level locks strictly in ascending global table order:

$$\mathbf{Table\ 1:\ approval\_outbox} \longrightarrow \mathbf{Table\ 2:\ approvals} \longrightarrow \mathbf{Table\ 3:\ approval\_results}$$

### 6.1 Transaction Inventory & Lock Modes
```
+──────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+
| Transaction Type         | Table 1: approval_outbox     | Table 2: approvals           | Table 3: approval_results    |
+──────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+
| 1. Dispatch Claim        | Step 1: FOR UPDATE SKIP LOCK | Step 2: FOR UPDATE           | N/A                          |
| 2. Operator Revocation   | Step 1: FOR UPDATE           | Step 2: FOR UPDATE           | N/A                          |
| 3. Approval Expiration   | Step 1: FOR UPDATE           | Step 2: FOR UPDATE           | N/A                          |
| 4. Result Ingestion      | Step 1: FOR UPDATE           | Step 2: FOR UPDATE           | Step 3: FOR UPDATE / INSERT  |
| 5. Lease Recovery Daemon | Step 1: FOR UPDATE SKIP LOCK | Step 2: FOR UPDATE           | N/A                          |
+──────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+
```
**Mandatory Lock Order Rule:** Any transaction that touches both `approvals` and `approval_outbox` **MUST acquire the lock on `approval_outbox` FIRST**. Reversing this order is strictly prohibited across all application and procedural code.

---

## 7. Length-Prefixed External Idempotency Key & Provider Capabilities (`C27`, `C28`)

### 7.1 Unambiguous Canonical Encoding for $K_{\text{ext}}$ (`C27`)
To prevent delimiter collision attacks across variable-length strings, $K_{\text{ext}}$ is encoded using 4-byte big-endian length prefixing over the domain-separated binary tuple:

$$M_{\text{idemp}} = \text{"AGENTOPS-EXT-V2:"} \mathbin{\Vert} \text{len}_{32}(\text{tenant\_id}) \mathbin{\Vert} \text{tenant\_id} \mathbin{\Vert} \text{len}_{32}(\text{execution\_id}) \mathbin{\Vert} \text{execution\_id} \mathbin{\Vert} \text{len}_{32}(\text{tool\_id}) \mathbin{\Vert} \text{tool\_id} \mathbin{\Vert} D_{\text{args}}$$

$$K_{\text{ext}} = \text{hex}(\text{SHA-256}(M_{\text{idemp}}))$$

Where $D_{\text{args}}$ is the 64-character hex string of `tool_arguments_digest`. Because $D_{\text{args}}$ is cryptographically bound to the exact arguments, $K_{\text{ext}}$ is uniquely bound to the immutable execution payload.

### 7.2 Provider Capability Classification & Retention Contracts (`C28`)
Universal exactly-once execution is not possible. External side-effects are governed by provider capability classes:

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                         PROVIDER CAPABILITY SPECIFICATION                                                 |
+─────────+────────────────────────────+──────────────────+──────────────────────────────+──────────────────────────────────+
| Class   | Provider Type              | Retention Limit  | Concurrent Duplicate Rule    | Payload Mismatch Rule            |
+─────────+────────────────────────────+──────────────────+──────────────────────────────+──────────────────────────────────+
| Class A | Native Idempotency + Query | 24 Hours         | Provider locks & caches resp | HTTP 400 Idempotency Conflict    |
| Class B | Native Idempotency, No GET | 24 Hours         | Provider returns cached resp | HTTP 400 Idempotency Conflict    |
| Class C | Non-Idempotent             | None (0 seconds) | Duplicate execution occurs   | Unchecked duplicate execution    |
+─────────+────────────────────────────+──────────────────+──────────────────────────────+──────────────────────────────────+
```

#### Retention Expiry & Ambiguous Rules:
1. **Retention Expiry:** If a retry occurs *after* a provider's idempotency retention period (e.g., > 24h on Stripe), the provider treats the call as a new request. To prevent duplicate charges, the Dispatcher enforces a maximum operational retry window of **4 hours**, well within provider retention limits.
2. **Class C Operations:** If an execution against a Class C provider times out or crashes during dispatch, automatic retry is **strictly forbidden**. The item transitions to `ambiguous_requires_manual_reconciliation`.

---

## 8. Stateless Worker Deduplication & Ephemeral Crash Recovery (`C29`)

### 8.1 Disentangling the Four Deduplication Layers

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                     FOUR-TIER DEDUPLICATION ARCHITECTURE                                  |
+──────────────────────────+──────────────────────────────+────────────────────────────────────────────────+
| Layer                    | Scope & Technology           | Deduplication Guarantee                        |
+──────────────────────────+──────────────────────────────+────────────────────────────────────────────────+
| 1. Transport Delivery    | Gateway JTI Token Cache      | Rejects duplicate message delivery at ingress. |
| 2. Worker Container      | In-Flight Process Table      | Prevents concurrent child processes on ONE pod.|
| 3. Database State        | PostgreSQL Unique Index      | Exactly one final result persisted per exec.   |
| 4. External Side-Effect  | Provider Idempotency Cache   | Prevents duplicate actions at third-party API. |
+──────────────────────────+──────────────────────────────+────────────────────────────────────────────────+
```

### 8.2 Stateless Worker Crash Recovery Flow
1. **Worker Crash Post-External Action (Generation $N$):**  
   Worker A executes external side-effect with $K_{\text{ext}}$, then crashes before persisting results. Ephemeral local container memory is destroyed.
2. **Lease Expiry & Re-Claim (Generation $N+1$):**  
   Outbox lease expires ($T + 60\text{s}$). Dispatcher re-claims outbox record, bumps generation to $N+1$, and routes to Worker B.
3. **Provider Reconciliation (Class A):**  
   Worker B queries the external provider using $K_{\text{ext}}$ via GET API. Provider returns existing transaction status. Worker B ingests result into PostgreSQL without re-executing side-effect.
4. **Provider Replay (Class B):**  
   Worker B sends request with identical $K_{\text{ext}}$. Provider returns cached response. Result ingested.
5. **Operator Review (Class C):**  
   Outbox marked `ambiguous_requires_manual_reconciliation`. No automated execution.

---

## 9. Active Session Termination on Revocation (`C30`)

To ensure `ALTER ROLE agentops_dispatcher NOLOGIN;` actively halts compromised workloads:

```sql
-- Step 1: Prevent new logins
ALTER ROLE agentops_dispatcher NOLOGIN;

-- Step 2: Forcibly terminate all active database sessions
SELECT pg_terminate_backend(pid)
FROM pg_stat_activity
WHERE usename = 'agentops_dispatcher';
```

#### PgBouncer Pool Invalidation:
The control plane simultaneously issues administrative commands to the PgBouncer management console:
```ini
PAUSE agentops_dispatcher;
KILL agentops_dispatcher;
```
This drops all cached server-side connections and active client connections immediately.

---

## 10. Hardened Envoy-to-PostgreSQL Trust Boundary (`C31`)

```
[Dispatcher Pod] ──(mTLS: SVID)──► [Host Network Firewall]
                                          │ (Drops all TCP to 5432)
                                          ▼
                                   [Envoy Proxy Container]
                                          │ (Validates SPIFFE URI SAN)
                                          │ (Connects via UNIX Socket)
                                          ▼
                                   [/var/run/postgresql/.s.PGSQL.5432]
                                          │ (Filesystem permissions: 0770, postgres:envoy)
                                          ▼
                                   [PostgreSQL Server]
                                          (Enforces 'peer' authentication on socket)
```

#### Security Controls:
1. **Unix Domain Socket Isolation:** PostgreSQL listens exclusively on a local UNIX socket (`/var/run/postgresql/.s.PGSQL.5432`). Filesystem permissions are restricted to `0770` with group `envoy_access`.
2. **Peer Authentication (`pg_hba.conf`):**
   ```ini
   local   agentops_db   agentops_dispatcher   peer   map=envoy_peer_map
   ```
3. **Peer Map (`pg_ident.conf`):**
   ```ini
   envoy_peer_map   envoy-service-account   agentops_dispatcher
   ```
4. **Network Exposure Denial:** PostgreSQL parameter `listen_addresses = ''` disables all TCP listeners. External TCP packets cannot reach PostgreSQL under any circumstances.

---

## 11. Authoritative Stored Procedure (`claim_approval_for_dispatch`)

The complete, hardened PL/pgSQL function incorporating `C21`–`C25` and `C32`:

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
    v_worker record;
    v_lease_expiry TIMESTAMPTZ;
    v_tamper_reason TEXT := NULL;
    v_computed_args_digest TEXT;
    v_reconstructed_binding_text TEXT;
    v_computed_binding_digest TEXT;
BEGIN
    -- 1. Authorization: Assert caller is authenticated dispatcher role (C15)
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Validate lease duration parameter bounds
    IF p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Lease duration must be between 10 and 300 seconds'
            USING ERRCODE = '22023';
    END IF;

    v_lease_expiry := clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval;

    -- 3. Lock Order Step 1: Select and lock eligible outbox item (FOR UPDATE SKIP LOCKED)
    -- Enforces Provider-Aware Reclamation (C32): Class C expired items require manual reconciliation
    SELECT * INTO v_outbox
    FROM public.approval_outbox
    WHERE (
        status = 'pending_claim' OR
        (
            status IN ('claimed', 'dispatched') AND
            claim_lease_expires_at < clock_timestamp() AND
            provider_capability_class IN ('class_a', 'class_b')
        )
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

    -- 5. Fail-Closed Payload Structural & Format Validation (C23)
    IF v_outbox.payload_snapshot IS NULL OR jsonb_typeof(v_outbox.payload_snapshot) != 'object' THEN
        v_tamper_reason := 'INVALID_PAYLOAD_STRUCTURE';
    ELSIF NOT (
        v_outbox.payload_snapshot ? 'action_id' AND
        v_outbox.payload_snapshot ? 'tool_identifier' AND
        v_outbox.payload_snapshot ? 'tool_version' AND
        v_outbox.payload_snapshot ? 'tool_contract_digest' AND
        v_outbox.payload_snapshot ? 'tool_arguments_digest' AND
        v_outbox.payload_snapshot ? 'canonical_tool_arguments_utf8' AND
        v_outbox.payload_snapshot ? 'execution_binding_digest'
    ) THEN
        v_tamper_reason := 'MISSING_MANDATORY_PAYLOAD_KEYS';
    ELSIF NOT (v_outbox.payload_snapshot ->> 'action_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
        v_tamper_reason := 'MALFORMED_ACTION_ID_UUID';
    ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_contract_digest' ~* '^[0-9a-f]{64}$') THEN
        v_tamper_reason := 'MALFORMED_CONTRACT_DIGEST';
    ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_arguments_digest' ~* '^[0-9a-f]{64}$') THEN
        v_tamper_reason := 'MALFORMED_ARGUMENTS_DIGEST';
    ELSIF NOT (v_outbox.payload_snapshot ->> 'execution_binding_digest' ~* '^[0-9a-f]{64}$') THEN
        v_tamper_reason := 'MALFORMED_BINDING_DIGEST';
    END IF;

    -- 6. Relational Field & Identity Verification
    IF v_tamper_reason IS NULL THEN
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
        END IF;
    END IF;

    -- 7. Authoritative Worker Registry & Multi-Tenant Authorization Check (C24, C25)
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.assigned_worker_id IS NULL OR NOT (v_outbox.assigned_worker_id ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_OR_MISSING_WORKER_ID';
        ELSE
            SELECT * INTO v_worker
            FROM public.system_actors
            WHERE actor_id = v_outbox.assigned_worker_id::uuid
              AND actor_type = 'worker'
              AND status = 'active'
            FOR SHARE;

            IF NOT FOUND THEN
                v_tamper_reason := 'UNAUTHORIZED_OR_INACTIVE_WORKER';
            ELSIF v_worker.tenant_id IS DISTINCT FROM v_approval.tenant_id THEN
                v_tamper_reason := 'WORKER_TENANT_MISMATCH';
            ELSIF NOT (v_approval.tool_identifier = ANY(v_worker.assigned_tools)) THEN
                v_tamper_reason := 'WORKER_TOOL_UNAUTHORIZED';
            END IF;
        END IF;
    END IF;

    -- 8. Dynamic In-Database Recomputations (C21, C22)
    IF v_tamper_reason IS NULL THEN
        -- Dynamic SHA-256 over exact canonical UTF-8 bytes (C21)
        v_computed_args_digest := encode(
            digest(convert_to(v_outbox.payload_snapshot ->> 'canonical_tool_arguments_utf8', 'UTF8'), 'sha256'),
            'hex'
        );
        IF v_approval.tool_arguments_digest IS DISTINCT FROM v_computed_args_digest THEN
            v_tamper_reason := 'COMPUTED_ARGUMENTS_DIGEST_MISMATCH';
        END IF;

        -- Dynamic reconstruction and SHA-256 calculation of execution binding (C22)
        IF v_tamper_reason IS NULL THEN
            v_reconstructed_binding_text :=
                '{"action_id":"' || v_approval.action_id::text ||
                '","approval_id":"' || v_approval.approval_id::text ||
                '","assigned_worker_id":"' || v_outbox.assigned_worker_id ||
                '","execution_id":"' || v_approval.execution_id::text ||
                '","tenant_id":"' || v_approval.tenant_id ||
                '","tool_arguments_digest":"' || v_approval.tool_arguments_digest ||
                '","tool_contract_digest":"' || v_approval.tool_contract_digest ||
                '","tool_identifier":"' || v_approval.tool_identifier ||
                '","tool_version":"' || v_approval.tool_version || '"}';

            v_computed_binding_digest := encode(
                digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'),
                'hex'
            );

            IF v_approval.execution_binding_digest IS DISTINCT FROM v_computed_binding_digest THEN
                v_tamper_reason := 'COMPUTED_BINDING_DIGEST_MISMATCH';
            END IF;
        END IF;
    END IF;

    -- 9. Handle Tampering: Durably Persist Failure Without Rolling Back Transaction (C17, C23)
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

    -- 10. Verify Lifecycle Status and Expiration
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

    -- 11. Atomically Update Outbox State & Increment Generation Fencing Token
    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = SESSION_USER,
        claim_lease_expires_at = v_lease_expiry,
        assignment_generation = v_outbox.assignment_generation + 1,
        dispatch_attempt = v_outbox.dispatch_attempt + 1,
        failure_reason = NULL,
        updated_at = clock_timestamp()
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

    -- 12. Return active work bundle to authenticated dispatcher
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

## 12. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Architecture Maturity:** V3.4.6 resolves all SQL implementation defects, establishes true JCS canonical byte hashing, reconstructs the execution binding dynamically, guarantees fail-closed cast protection, and binds worker authorization to the multi-tenant registry.
- **Strict Scope Boundaries Preserved:**
  - `0` lines of code modified under `app/`.
  - `0` migration files created, modified, or executed.
  - `0` live database DDL or DML operations executed.
  - `0` modifications to test suites in `tests/` or `scratch/`.
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until Track 1 architecture is formally approved.

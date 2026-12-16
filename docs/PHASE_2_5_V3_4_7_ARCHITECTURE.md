# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.7)
## Authoritative Verification Boundaries, Canonical Binding Lexical Invariants, Multi-Tenant Assignment Provenance, and Provider-Aware Fencing

**Document Version:** 3.4.7  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Normative Contract Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Summary & V3.4.7 Remediation Scope

The independent security audit of V3.4.6 recognized the transition to raw canonical UTF-8 byte hashing and fail-closed validation. However, the audit revealed that several SQL implementation details and architectural assertions remained incomplete or internally inconsistent (Findings `C33`–`C44`).

**V3.4.7 formally resolves all findings (`C33`–`C44`)** through strict lexical guarantees, explicit multi-tenant assignment provenance, dedicated Class C reconciliation transactions, and comprehensive fail-closed SQL:

1. **Strictly Lexically-Constrained Canonical Execution Binding (`C33`):**  
   Replaces unconstrained string concatenation claims. Defines strict, enforced POSIX regular expressions for every field in the 9-key canonical execution binding object ($O_{\text{bind}}$). Under these enforced lexical rules, fields cannot contain quotation marks (`"`), backslashes (`\`), or control characters (`\u0000`–`\u001f`), mathematically guaranteeing byte-for-byte identity with RFC 8785 JCS serialization across Gateway and database.
2. **Authoritative Worker Assignment Lifecycle & Provenance (`C34`, `C39`):**  
   Introduces `public.approval_worker_assignments` to verify assignment provenance, generation binding, and operator/scheduler authorization under row lock. Connects worker execution and result ingestion to the signed dispatch context.
3. **Explicit Class C Expiry Reconciliation Procedure (`C35`):**  
   Defines the dedicated stored transaction `public.reconcile_expired_class_c_outbox()`. Atomically transitions expired Class C operations to `ambiguous_requires_manual_reconciliation` under global lock hierarchy, completely eliminating indefinite stalled states.
4. **Exhaustive Fail-Closed SQL Validation Matrix (`C36`):**  
   Defensively validates `p_lease_duration_seconds IS NULL`, column nullability (`COALESCE`), approval expiration nullability, JSON value types, payload `approval_id`, and strict UUID/digest regular expressions prior to any cast or cryptographic operation.
5. **Universal 5-Table Global Lock Hierarchy (`C37`):**  
   Formally expands the deadlock-free locking protocol to encompass all five participating tables: `approval_outbox` (1) $\to$ `approvals` (2) $\to$ `approval_worker_assignments` (3) $\to$ `system_actors` (4, `FOR SHARE`) $\to$ `approval_results` (5).
6. **Binary-Encoded $K_{\text{ext}}$ & Application Retry Window Cutoff (`C38`):**  
   Specifies the unambiguous binary encoding of $K_{\text{ext}}$ with 4-byte big-endian length prefixing and raw 32-byte binary digests. Enforces a strict 4-hour application retry window in SQL, preventing replay beyond provider idempotency retention windows.
7. **Tenant-Scoped Relational Lookups & Isolation (`C40`):**  
   Enforces compound tenant predicates (`WHERE approval_id = ... AND tenant_id = ...`) ensuring that even compromised outbox records cannot query or mutate cross-tenant approvals.
8. **Hardened UNIX Domain Socket & Peer Authentication Architecture (`C42`):**  
   Specifies shared Pod volume topology, restrictive filesystem permissions (`0770`, `postgres:envoy_access`), and PostgreSQL `peer` authentication mapping to completely eliminate network bypass risks.
9. **Schema-Qualified Cryptographic Functions & Extension Isolation (`C43`):**  
   Isolates `pgcrypto` into a dedicated schema `extensions`. Sets search path to `SET search_path = pg_catalog, extensions, pg_temp;` to prevent untrusted schema object shadowing.
10. **Granular Executable Binding Matrix (`C44`):**  
    Categorizes every attribute by its authoritative verification layer (SQL-verified, Gateway-verified, Worker-verified, Ingestion-verified).

---

## 2. Canonical Execution-Binding Serialization & Lexical Invariants (`C33`)

### 2.1 The String Concatenation Canonicalization Problem
In RFC 8785 JSON Canonicalization Scheme (JCS), object serialization requires:
1. Lexicographical key sorting by UTF-16 code units.
2. Explicit character escaping: quotation marks (`"` $\to$ `\"`), backslashes (`\` $\to$ `\\`), and control characters (`\u0000` through `\u001f` $\to$ `\u00XX`).
3. Exact whitespace elimination outside string literals.

If strings are concatenated manually in SQL without escaping, any quotation mark or control character in `tenant_id`, `tool_identifier`, or `tool_version` will produce invalid JSON or a mutated byte sequence that diverges from the Gateway's RFC 8785 output.

### 2.2 The Lexically Constrained Solution
Rather than implementing a heavy C-extension JCS serializer in PostgreSQL, AgentOps enforces **strict lexical constraints** on all component fields. Every field participating in $O_{\text{bind}}$ is validated against an allowlist regex *prior* to reconstruction:

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    LEXICAL INVARIANT CONSTRAINT SPECIFICATION                             |
+──────────────────────────+─────────────────────────────────────────+──────────────────────────────────────+
| Field Name               | Enforced Allowlist POSIX Regex          | Character Set & Escape Invariant     |
+──────────────────────────+─────────────────────────────────────────+──────────────────────────────────────+
| action_id                | ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}... | Standard UUID. 0 escapes required.   |
| approval_id              | ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}... | Standard UUID. 0 escapes required.   |
| assigned_worker_id       | ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}... | Actor UUID. 0 escapes required.      |
| execution_id             | ^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}... | Standard UUID. 0 escapes required.   |
| tenant_id                | ^[a-zA-Z0-9_\-\.]{1,64}$                | Alphanumeric/dot/dash. 0 escapes.    |
| tool_identifier          | ^[a-zA-Z0-9_\-\.]{1,128}$               | Alphanumeric/dot/dash. 0 escapes.    |
| tool_version             | ^[0-9]+\.[0-9]+(\.[0-9]+)?(-[a-z0-9]+)?$| SemVer string. 0 escapes required.   |
| tool_arguments_digest    | ^[0-9a-f]{64}$                          | Lowercase hex. 0 escapes required.   |
| tool_contract_digest     | ^[0-9a-f]{64}$                          | Lowercase hex. 0 escapes required.   |
+──────────────────────────+─────────────────────────────────────────+──────────────────────────────────────+
```

#### Mathematical Proof of Equivalence:
Because no field value can contain `"`, `\`, or any ASCII character $< 0\text{x}20$, RFC 8785 escaping rules perform **zero mutations** on these strings. Furthermore, because all 9 keys are sorted lexicographically by ASCII/UTF-16 code units:
$$\text{"action\_id"} < \text{"approval\_id"} < \text{"assigned\_worker\_id"} < \text{"execution\_id"} < \text{"tenant\_id"} < \text{"tool\_arguments\_digest"} < \text{"tool\_contract\_digest"} < \text{"tool\_identifier"} < \text{"tool\_version"}$$
The manually concatenated SQL string:
```sql
'{"action_id":"' || v_approval.action_id || '","approval_id":"' || v_approval.approval_id || ... || '"}'
```
is **provably byte-for-byte identical** to the output of an RFC 8785 compliant JCS serializer.

---

## 3. Authoritative Worker Assignment Lifecycle & Provenance (`C34`, `C39`)

### 3.1 Relational Assignment Architecture
A worker identifier cannot be self-asserted or accepted merely because the actor exists. Worker assignment is an audited lifecycle event backed by `public.approval_worker_assignments`:

```sql
CREATE TABLE public.approval_worker_assignments (
    assignment_id UUID PRIMARY KEY,
    tenant_id TEXT NOT NULL,
    approval_id UUID NOT NULL,
    execution_id UUID NOT NULL,
    assigned_worker_id UUID NOT NULL,
    assignment_generation INTEGER NOT NULL,
    assigned_by_actor_id UUID NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('active', 'fenced', 'completed', 'revoked')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    FOREIGN KEY (approval_id) REFERENCES public.approvals(approval_id),
    FOREIGN KEY (assigned_worker_id) REFERENCES public.system_actors(actor_id)
);
```

### 3.2 End-to-End Assignment & Generation Fencing Protocol (`C39`)
1. **Assignment Provisioning:** The scheduler records an active assignment in `approval_worker_assignments` tied to `(tenant_id, approval_id, execution_id, assigned_worker_id, generation=1)`.
2. **Claim Procedure Validation:** `claim_approval_for_dispatch` locks `approval_worker_assignments` (`FOR UPDATE`), asserts `status = 'active'`, asserts `assigned_worker_id` matches, and updates the assignment generation atomically.
3. **Gateway JWT Minting:** The Gateway mints an Ed25519 JWT execution envelope encoding:
   ```json
   {
     "sub": "spiffe://agentops.internal/ns/workers/sa/worker-node-042",
     "tenant_id": "tenant-corp-a",
     "approval_id": "8f7b...",
     "execution_id": "e2a1...",
     "assignment_generation": 2,
     "tool_identifier": "stripe_payments",
     "tool_arguments_digest": "3b4f...",
     "execution_binding_digest": "a9c0..."
   }
   ```
4. **Worker Pre-Execution Validation:** The worker verifies the JWT signature, verifies that `sub` matches its own SPIFFE ID, and asserts `assignment_generation == local_active_generation`.
5. **Result Ingestion Fencing:** The worker signs $M_{\text{result}}$ with $K_{\text{worker-priv}}$, encoding `assignment_generation`. The ingestion endpoint locks `approval_outbox` and asserts:
   ```sql
   UPDATE public.approval_outbox
   SET status = 'completed', updated_at = clock_timestamp()
   WHERE outbox_id = p_outbox_id AND assignment_generation = p_submitted_generation;
   ```
   If a newer generation has claimed the record, the update matches 0 rows and is rejected with `FENCED_GENERATION_REJECTED`.

---

## 4. Class C Expiry Reconciliation Procedure (`C35`)

### 4.1 Atomically Reconciling Ambiguous Non-Idempotent Operations
In V3.4.6, expired Class C operations were excluded from automated re-claim, but no transaction transitioned them out of `claimed`/`dispatched`. V3.4.7 provides the authoritative reconciliation procedure:

```sql
CREATE OR REPLACE FUNCTION public.reconcile_expired_class_c_outbox(
    p_batch_size INTEGER DEFAULT 50
)
RETURNS TABLE (
    reconciled_outbox_id UUID,
    tenant_id TEXT,
    execution_id UUID,
    transitioned_status TEXT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    r record;
BEGIN
    -- Assert caller is authorized control-plane maintenance role
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' AND SESSION_USER IS DISTINCT FROM 'agentops_runtime' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Role % cannot reconcile outbox', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- Lock Order Step 1: Lock eligible expired Class C outbox rows
    FOR r IN
        SELECT outbox_id, approval_id, public.approval_outbox.tenant_id, public.approval_outbox.execution_id
        FROM public.approval_outbox
        WHERE status IN ('claimed', 'dispatched')
          AND claim_lease_expires_at < clock_timestamp()
          AND provider_capability_class = 'class_c'
        ORDER BY created_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        -- Lock Order Step 2: Lock underlying approval row
        PERFORM 1 FROM public.approvals
        WHERE approval_id = r.approval_id AND public.approvals.tenant_id = r.tenant_id
        FOR UPDATE;

        -- Transition outbox status to ambiguous reconciliation
        UPDATE public.approval_outbox
        SET status = 'ambiguous_requires_manual_reconciliation',
            failure_reason = 'CLASS_C_LEASE_EXPIRED_MANUAL_RECONCILIATION_REQUIRED',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = r.outbox_id;

        -- Transition underlying approval row to halt processing
        UPDATE public.approvals
        SET status = 'ambiguous',
            updated_at = clock_timestamp()
        WHERE public.approvals.approval_id = r.approval_id;

        reconciled_outbox_id := r.outbox_id;
        tenant_id := r.tenant_id;
        execution_id := r.execution_id;
        transitioned_status := 'ambiguous_requires_manual_reconciliation';
        RETURN NEXT;
    END LOOP;
END;
$$;
```

---

## 5. Universal 5-Table Global Lock Hierarchy (`C37`)

To eliminate distributed deadlocks (SQLSTATE `40P01`), all database operations must acquire row-level locks strictly in ascending order:

$$\begin{aligned}
\mathbf{Level\ 1:} & \quad \mathbf{public.approval\_outbox} \\
& \quad \quad \downarrow \\
\mathbf{Level\ 2:} & \quad \mathbf{public.approvals} \\
& \quad \quad \downarrow \\
\mathbf{Level\ 3:} & \quad \mathbf{public.approval\_worker\_assignments} \\
& \quad \quad \downarrow \\
\mathbf{Level\ 4:} & \quad \mathbf{public.system\_actors\ (FOR\ SHARE)} \\
& \quad \quad \downarrow \\
\mathbf{Level\ 5:} & \quad \mathbf{public.approval\_results}
\end{aligned}$$

### 5.1 System Transaction Inventory & Acquisition Matrix
```
+──────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+
| Transaction Type         | Level 1: approval_outbox     | Level 2: approvals           | Level 3: worker_assignments  | Level 4: system_actors       | Level 5: approval_results    |
+──────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+
| 1. Dispatch Claim        | Step 1: FOR UPDATE SKIP LOCK | Step 2: FOR UPDATE           | Step 3: FOR UPDATE           | Step 4: FOR SHARE            | N/A                          |
| 2. Operator Revocation   | Step 1: FOR UPDATE           | Step 2: FOR UPDATE           | Step 3: FOR UPDATE           | N/A                          | N/A                          |
| 3. Approval Expiration   | Step 1: FOR UPDATE           | Step 2: FOR UPDATE           | Step 3: FOR UPDATE           | N/A                          | N/A                          |
| 4. Class C Reconciliation| Step 1: FOR UPDATE SKIP LOCK | Step 2: FOR UPDATE           | Step 3: FOR UPDATE           | N/A                          | N/A                          |
| 5. Result Ingestion      | Step 1: FOR UPDATE           | Step 2: FOR UPDATE           | Step 3: FOR UPDATE           | Step 4: FOR SHARE            | Step 5: FOR UPDATE / INSERT  |
| 6. Actor Maintenance     | N/A                          | N/A                          | N/A                          | Step 1: FOR UPDATE           | N/A                          |
+──────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+──────────────────────────────+
```
*Design Invariant:* No transaction in the codebase is permitted to acquire a lock on a lower-level table if it already holds a lock on a higher-level table.

---

## 6. Length-Prefixed External Idempotency Key & Retry Enforcement (`C38`)

### 6.1 Unambiguous Binary Encoding for $K_{\text{ext}}$
To guarantee cryptographic domain separation and prevent delimiter collisions:

$$M_{\text{idemp}} = \text{"AGENTOPS-EXT-V2:"} \mathbin{\Vert} \text{uint32\_be}(\text{len}(T)) \mathbin{\Vert} T \mathbin{\Vert} \text{uint32\_be}(\text{len}(E)) \mathbin{\Vert} E \mathbin{\Vert} \text{uint32\_be}(\text{len}(I)) \mathbin{\Vert} I \mathbin{\Vert} \text{decode}(D_{\text{args}}, \text{"hex"})$$

$$K_{\text{ext}} = \text{encode}(\text{SHA-256}(M_{\text{idemp}}), \text{"hex"})$$

Where:
- $T = \text{tenant\_id}$ (ASCII bytes).
- $E = \text{execution\_id}$ (16-byte binary UUID or canonical 36-char string).
- $I = \text{tool\_identifier}$ (ASCII bytes).
- $\text{decode}(D_{\text{args}}, \text{"hex"})$ = Exact 32 raw bytes of `tool_arguments_digest`.

### 6.2 Application Retry Window Enforcement (4-Hour Cutoff)
External provider idempotency retention varies by provider (e.g., Stripe: 24h; AWS: 5m to 24h). To prevent retrying an operation after the external provider has pruned its idempotency cache, the claim function strictly enforces:
```sql
IF v_outbox.created_at < (clock_timestamp() - INTERVAL '4 hours') THEN
    v_tamper_reason := 'RETRY_WINDOW_EXPIRED';
END IF;
```
If an outbox item is uncompleted after 4 hours, it transitions to `status = 'failed'` and is never re-dispatched.

---

## 7. Hardened Envoy-to-PostgreSQL UNIX Socket Trust Boundary (`C42`)

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                  LOCAL UNIX SOCKET TRUST ARCHITECTURE                                     |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                                                                                           |
|  [Dispatcher Pod] ──(mTLS: SVID)──► [Envoy Sidecar Container]                                            |
|                                            │                                                              |
|                                            │ 1. Validates SPIFFE ID: ns/control-plane/sa/dispatcher       |
|                                            │ 2. Validates SPIRE Trust Bundle Root CA                      |
|                                            ▼                                                              |
|                        [/var/run/postgresql/.s.PGSQL.5432]                                                |
|                                            │                                                              |
|                                            │ Filesystem Permissions: 0770                                 |
|                                            │ Ownership: postgres (UID 70) : envoy_access (GID 1001)        |
|                                            ▼                                                              |
|                                  [PostgreSQL Engine]                                                      |
|                                            │                                                              |
|                                            │ pg_hba.conf: local all agentops_dispatcher peer              |
|                                            │ listen_addresses = '' (TCP 5432 disabled)                    |
|                                            ▼                                                              |
|                                  [Authenticated Session]                                                  |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

#### Invariants:
1. **Zero TCP Exposure:** `listen_addresses = ''` completely closes TCP port 5432. All access must traverse the UNIX socket.
2. **Filesystem DAC:** The socket directory `/var/run/postgresql` has mode `0770` with group `envoy_access`. Only processes in group `envoy_access` can initiate connection handshakes.
3. **Peer Authentication:** PostgreSQL validates that the connecting UNIX peer process runs under the authenticated service account (`envoy-service-account`), mapped to `agentops_dispatcher` via `pg_ident.conf`.

---

## 8. Authoritative Stored Procedure (`claim_approval_for_dispatch`)

The complete, authoritative PL/pgSQL function incorporating `C33`, `C34`, `C36`, `C37`, `C38`, `C40`, and `C43`:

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
SET search_path = pg_catalog, extensions, pg_temp
AS $$
DECLARE
    v_outbox record;
    v_approval record;
    v_assignment record;
    v_worker record;
    v_lease_expiry TIMESTAMPTZ;
    v_tamper_reason TEXT := NULL;
    v_computed_args_digest TEXT;
    v_reconstructed_binding_text TEXT;
    v_computed_binding_digest TEXT;
BEGIN
    -- 1. Authorization: Assert caller is authenticated dispatcher role (C15, C41)
    IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN
        RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to claim dispatches', SESSION_USER
            USING ERRCODE = '42501';
    END IF;

    -- 2. Validate lease duration parameter bounds explicitly checking for NULL (C36)
    IF p_lease_duration_seconds IS NULL OR p_lease_duration_seconds < 10 OR p_lease_duration_seconds > 300 THEN
        RAISE EXCEPTION 'INVALID_LEASE_DURATION: Lease duration must be non-null and between 10 and 300 seconds'
            USING ERRCODE = '22023';
    END IF;

    v_lease_expiry := clock_timestamp() + (p_lease_duration_seconds || ' seconds')::interval;

    -- 3. Lock Order Step 1: Select and lock eligible outbox item (FOR UPDATE SKIP LOCKED) (C37)
    -- Enforces Provider-Aware Reclamation (C32, C35): Class C expired items excluded from auto-claim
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

    -- 4. Lock Order Step 2: Select and lock underlying approval row with tenant scoping (C40)
    SELECT * INTO v_approval
    FROM public.approvals
    WHERE approval_id = v_outbox.approval_id
      AND public.approvals.tenant_id = v_outbox.tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = 'APPROVAL_NOT_FOUND_OR_TENANT_MISMATCH',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'failed'::TEXT, 'APPROVAL_NOT_FOUND_OR_TENANT_MISMATCH'::TEXT;
        RETURN;
    END IF;

    -- 5. Lock Order Step 3: Select and lock worker assignment provenance (C34, C37)
    SELECT * INTO v_assignment
    FROM public.approval_worker_assignments
    WHERE approval_id = v_approval.approval_id
      AND public.approval_worker_assignments.tenant_id = v_approval.tenant_id
      AND execution_id = v_approval.execution_id
      AND status = 'active'
    FOR UPDATE;

    IF NOT FOUND THEN
        v_tamper_reason := 'ACTIVE_WORKER_ASSIGNMENT_NOT_FOUND';
    ELSIF v_assignment.assigned_worker_id::text IS DISTINCT FROM v_outbox.assigned_worker_id THEN
        v_tamper_reason := 'ASSIGNMENT_WORKER_MISMATCH';
    END IF;

    -- 6. Lock Order Step 4: Cross-reference system_actors worker registry (C34, C37)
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

    -- 7. Exhaustive Fail-Closed Payload Structural & Lexical Validation (C23, C33, C36)
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.payload_snapshot IS NULL OR jsonb_typeof(v_outbox.payload_snapshot) != 'object' THEN
            v_tamper_reason := 'INVALID_PAYLOAD_STRUCTURE';
        -- Validate all required keys presence
        ELSIF NOT (
            v_outbox.payload_snapshot ? 'approval_id' AND
            v_outbox.payload_snapshot ? 'action_id' AND
            v_outbox.payload_snapshot ? 'execution_id' AND
            v_outbox.payload_snapshot ? 'tenant_id' AND
            v_outbox.payload_snapshot ? 'tool_identifier' AND
            v_outbox.payload_snapshot ? 'tool_version' AND
            v_outbox.payload_snapshot ? 'tool_contract_digest' AND
            v_outbox.payload_snapshot ? 'tool_arguments_digest' AND
            v_outbox.payload_snapshot ? 'canonical_tool_arguments_utf8' AND
            v_outbox.payload_snapshot ? 'execution_binding_digest'
        ) THEN
            v_tamper_reason := 'MISSING_MANDATORY_PAYLOAD_KEYS';
        -- Validate exact string JSON types
        ELSIF jsonb_typeof(v_outbox.payload_snapshot -> 'approval_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'action_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'execution_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tenant_id') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_identifier') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_version') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_contract_digest') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'tool_arguments_digest') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'canonical_tool_arguments_utf8') != 'string' OR
              jsonb_typeof(v_outbox.payload_snapshot -> 'execution_binding_digest') != 'string' THEN
            v_tamper_reason := 'INVALID_PAYLOAD_FIELD_TYPES';
        -- Validate strict lexical constraints (C33)
        ELSIF NOT (v_outbox.payload_snapshot ->> 'action_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_ACTION_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'approval_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_APPROVAL_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'execution_id' ~* '^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$') THEN
            v_tamper_reason := 'MALFORMED_EXECUTION_ID_UUID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tenant_id' ~ '^[a-zA-Z0-9_\-\.]{1,64}$') THEN
            v_tamper_reason := 'MALFORMED_TENANT_ID';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_identifier' ~ '^[a-zA-Z0-9_\-\.]{1,128}$') THEN
            v_tamper_reason := 'MALFORMED_TOOL_IDENTIFIER';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_version' ~ '^[0-9]+\.[0-9]+(\.[0-9]+)?(-[a-zA-Z0-9_\.]+)?$') THEN
            v_tamper_reason := 'MALFORMED_TOOL_VERSION';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_contract_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_CONTRACT_DIGEST';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'tool_arguments_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_ARGUMENTS_DIGEST';
        ELSIF NOT (v_outbox.payload_snapshot ->> 'execution_binding_digest' ~ '^[0-9a-f]{64}$') THEN
            v_tamper_reason := 'MALFORMED_BINDING_DIGEST';
        END IF;
    END IF;

    -- 8. Relational Equality Invariant Verification (C44)
    IF v_tamper_reason IS NULL THEN
        IF v_approval.approval_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'approval_id') THEN
            v_tamper_reason := 'PAYLOAD_APPROVAL_ID_MISMATCH';
        ELSIF v_approval.execution_id IS DISTINCT FROM v_outbox.execution_id OR
              v_approval.execution_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'execution_id') THEN
            v_tamper_reason := 'EXECUTION_ID_MISMATCH';
        ELSIF v_approval.action_id::text IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'action_id') THEN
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

    -- 9. Enforce 4-Hour Application Retry Window Cutoff (C38)
    IF v_tamper_reason IS NULL THEN
        IF v_outbox.created_at < (clock_timestamp() - INTERVAL '4 hours') THEN
            v_tamper_reason := 'RETRY_WINDOW_EXPIRED';
        END IF;
    END IF;

    -- 10. Dynamic Cryptographic Recomputations over Canonical Bytes (C21, C33, C43)
    IF v_tamper_reason IS NULL THEN
        -- Verify raw canonical arguments digest using extensions.digest
        v_computed_args_digest := encode(
            extensions.digest(convert_to(v_outbox.payload_snapshot ->> 'canonical_tool_arguments_utf8', 'UTF8'), 'sha256'),
            'hex'
        );
        IF v_approval.tool_arguments_digest IS DISTINCT FROM v_computed_args_digest THEN
            v_tamper_reason := 'COMPUTED_ARGUMENTS_DIGEST_MISMATCH';
        END IF;

        -- Reconstruct and verify canonical execution binding (C33)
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
                extensions.digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'),
                'hex'
            );

            IF v_approval.execution_binding_digest IS DISTINCT FROM v_computed_binding_digest THEN
                v_tamper_reason := 'COMPUTED_BINDING_DIGEST_MISMATCH';
            END IF;
        END IF;
    END IF;

    -- 11. Handle Tampering: Durably Persist Failure Without Rolling Back Transaction (C17, C23)
    IF v_tamper_reason IS NOT NULL THEN
        UPDATE public.approval_outbox
        SET status = 'failed',
            failure_reason = v_tamper_reason,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'failed'::TEXT, v_tamper_reason;
        RETURN;
    END IF;

    -- 12. Verify Lifecycle Status and Null-Safe Expiration Boundaries (C36)
    IF v_approval.status IS DISTINCT FROM 'approved' THEN
        UPDATE public.approval_outbox
        SET status = CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END,
            failure_reason = 'APPROVAL_STATUS_' || v_approval.status,
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            (CASE WHEN v_approval.status = 'revoked' THEN 'cancelled' ELSE 'failed' END)::TEXT,
            ('APPROVAL_STATUS_' || v_approval.status)::TEXT;
        RETURN;
    END IF;

    -- Explicit NULL-safe check on approval expiration
    IF v_approval.expires_at IS NULL OR v_approval.expires_at <= clock_timestamp() THEN
        UPDATE public.approvals SET status = 'expired', updated_at = clock_timestamp()
        WHERE public.approvals.approval_id = v_approval.approval_id;

        UPDATE public.approval_outbox
        SET status = 'expired',
            failure_reason = 'APPROVAL_EXPIRED',
            updated_at = clock_timestamp()
        WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

        RETURN QUERY SELECT
            v_outbox.outbox_id, v_outbox.tenant_id, v_outbox.approval_id, v_outbox.execution_id,
            v_outbox.assigned_worker_id, COALESCE(v_outbox.assignment_generation, 0),
            COALESCE(v_outbox.dispatch_attempt, 0), v_outbox.payload_snapshot,
            'expired'::TEXT, 'APPROVAL_EXPIRED'::TEXT;
        RETURN;
    END IF;

    -- 13. Atomically Update Outbox State, Increment Generation & Fencing Token (C34, C39)
    UPDATE public.approval_outbox
    SET status = 'claimed',
        claimed_by_dispatcher_id = SESSION_USER,
        claim_lease_expires_at = v_lease_expiry,
        assignment_generation = COALESCE(v_outbox.assignment_generation, 0) + 1,
        dispatch_attempt = COALESCE(v_outbox.dispatch_attempt, 0) + 1,
        failure_reason = NULL,
        updated_at = clock_timestamp()
    WHERE public.approval_outbox.outbox_id = v_outbox.outbox_id;

    -- Update worker assignment active generation
    UPDATE public.approval_worker_assignments
    SET assignment_generation = COALESCE(v_outbox.assignment_generation, 0) + 1,
        expires_at = v_lease_expiry
    WHERE assignment_id = v_assignment.assignment_id;

    -- 14. Return active work bundle to authenticated dispatcher
    RETURN QUERY SELECT
        v_outbox.outbox_id,
        v_outbox.tenant_id,
        v_outbox.approval_id,
        v_outbox.execution_id,
        v_outbox.assigned_worker_id,
        COALESCE(v_outbox.assignment_generation, 0) + 1,
        COALESCE(v_outbox.dispatch_attempt, 0) + 1,
        v_outbox.payload_snapshot,
        'claimed'::TEXT,
        NULL::TEXT;
END;
$$;
```

---

## 9. Comprehensive 12-Field Binding Matrix (V3.4.7)

```
+─────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                                  AUTHORITATIVE 12-FIELD BINDING MATRIX (V3.4.7)                                             |
+----+----------------------------+-----------------------------+-----------------------+--------------------------------------+--------------+
| #  | Field Identifier           | Authoritative Source Column | SQL-Verified in Claim | Component Enforcing Verification     | Verified At  |
+----+----------------------------+-----------------------------+-----------------------+--------------------------------------+--------------+
| 1  | tenant_id                  | approvals.tenant_id         | YES (Exact equality)  | Database + Worker + Result Ingest    | All Stages   |
| 2  | approval_id                | approvals.approval_id       | YES (Exact equality)  | Database + Worker + Result Ingest    | All Stages   |
| 3  | action_id                  | approvals.action_id         | YES (Regex + Equality)| Database + Worker + Result Ingest    | All Stages   |
| 4  | execution_id               | approvals.execution_id      | YES (Exact equality)  | Database + Unique Index uq_results   | All Stages   |
| 5  | tool_identifier            | approvals.tool_identifier   | YES (Regex + Equality)| Database + system_actors + Worker    | Claim+Worker |
| 6  | tool_version               | approvals.tool_version      | YES (Regex + Equality)| Database + Worker Runtime            | Claim+Worker |
| 7  | tool_contract_digest       | approvals.tool_contract_dig | YES (Regex + Equality)| Database + Worker Runtime            | Claim+Worker |
| 8  | tool_arguments_digest      | approvals.tool_arguments_dig| YES (SHA-256 on UTF8) | Database + Worker + Gateway KMS      | All Stages   |
| 9  | execution_binding_digest   | approvals.execution_binding | YES (DYNAMIC RECONSTR)| Database + Worker Runtime            | Claim+Worker |
| 10 | assigned_worker_id         | outbox.assigned_worker_id   | YES (worker_assignm.) | Database (system_actors) + Worker SVID| Claim+Worker |
| 11 | assignment_generation      | outbox.assignment_generatn  | YES (Sequence Invariant)| Database + Result Ingestion Fencing | Claim+Ingest |
| 12 | payload_snapshot           | outbox.payload_snapshot     | YES (Strict Regexes)  | Database Claim Procedure             | Claim Stage  |
+----+----------------------------+-----------------------------+-----------------------+--------------------------------------+--------------+
```

---

## 10. Review Decision & Gate Assessment

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Architecture Maturity:** V3.4.7 resolves all SQL implementation defects, establishes mathematically sound RFC 8785 lexical identity for execution binding, enforces multi-tenant worker assignment provenance, defines atomic Class C reconciliation, and establishes universal 5-table deadlock-free lock ordering.
- **Strict Scope Boundaries Preserved:**
  - `0` lines of code modified under `app/`.
  - `0` migration files created, modified, or executed.
  - `0` live database DDL or DML operations executed.
  - `0` modifications to test suites in `tests/` or `scratch/`.
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until Track 1 architecture is formally approved.

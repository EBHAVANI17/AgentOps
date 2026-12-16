# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4)

**Document Version:** 3.4  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Documentation Only (0 application modifications under `app/`, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Boundary, Scope, and Threat Model

This specification governs the Phase 2.5 Track 1 Security & Integrity Contract for AgentOps. It provides normative requirements for tool authorization, cryptographic assertion issuance and verification, database privileges, atomic idempotency deduplication, and worker runtime isolation.

### 1.1 Trusted Computing Base (TCB)
The TCB comprises:
1. **FastAPI Gateway Service:** Authenticates incoming client requests, verifies client digital signatures, enforces tenant isolation, constructs canonical 12-key execution bindings, generates domain-separated idempotency tokens, and mints Ed25519 execution assertions via Gateway KMS.
2. **Gateway KMS / Hardware Security Module:** Custodian of the private signing key ($K_{\text{gateway-priv}}$). Signs execution assertions presented to execution workers.
3. **PostgreSQL Relational Engine (Target Version $\ge$ 10, Minimum Production Recommended $\ge$ 14):** Enforces relational integrity, check constraints, lifecycle state machines, row-level locks, and discretionary access control (DAC).
4. **Execution Worker Sandbox:** Isolated runtime executing tool calls. Enforces mandatory cryptographic verification before any tool process invocation.

### 1.2 System Actors and Network Topology
```
[Client / Calling Agent]
       │
       ▼ (mTLS + HTTP Request + Client Signature M_client)
[FastAPI Gateway Ingestion Service (10.0.10.0/24)]
       │
       ├─► [Gateway KMS / HSM] (Signs M_gateway with Ed25519)
       │
       ├─► (mTLS: role agentops_runtime / verify-full)
       ▼
[PostgreSQL Database Engine (10.0.10.5)]
       ▲
       │ (mTLS: role agentops_worker / verify-full)
       │ (Calls SECURITY DEFINER claim_and_fetch_approval_context)
       │
[Execution Worker Sandbox (10.0.20.0/24)]
```

---

## 2. Cryptographic Contract Consistency (V3.4)

### 2.1 Authoritative Client Request Signature ($M_{\text{client}}$)
The calling client (agent or operator) signs a length-prefixed, domain-separated binary message using its private Ed25519 key ($K_{\text{client-priv}}$):

$$\begin{aligned}
M_{\text{client}} = & \text{"AGENTOPS-TOOL-PREAUTH-V1:"} \mathbin{\Vert} \\
& \text{len}(D_{\text{args}}) \mathbin{\Vert} D_{\text{args}} \mathbin{\Vert} \\
& \text{len}(\text{tenant\_id}) \mathbin{\Vert} \text{tenant\_id} \mathbin{\Vert} \\
& \text{len}(\text{action\_id}) \mathbin{\Vert} \text{action\_id} \mathbin{\Vert} \\
& \text{len}(\text{execution\_id}) \mathbin{\Vert} \text{execution\_id} \mathbin{\Vert} \\
& \text{len}(\text{actor\_type}) \mathbin{\Vert} \text{actor\_type} \mathbin{\Vert} \\
& \text{len}(\text{actor\_id}) \mathbin{\Vert} \text{actor\_id} \mathbin{\Vert} \\
& \text{len}(\text{tool\_identifier}) \mathbin{\Vert} \text{tool\_identifier} \mathbin{\Vert} \\
& \text{len}(\text{tool\_version}) \mathbin{\Vert} \text{tool\_version} \mathbin{\Vert} \\
& \text{len}(\text{client\_nonce}) \mathbin{\Vert} \text{client\_nonce}
\end{aligned}$$

Where:
- $\text{len}(x)$ is a 4-byte unsigned big-endian integer representing the exact byte length of UTF-8 string $x$.
- $D_{\text{args}} = \text{hex}(\text{SHA-256}(\text{JCS}(\text{tool\_arguments})))$.
- Signature: $S_{\text{client}} = \text{Ed25519}_{\text{sign}}(K_{\text{client-priv}}, M_{\text{client}})$.

### 2.2 Client Nonce Specification ($N_{\text{client}}$)
To prevent replay attacks of client pre-authorization signatures:
1. **Entropy & Encoding:** 128-bit (16 bytes) cryptographically secure pseudorandom number, hex-encoded (32 hex characters).
2. **Uniqueness Scope:** Unique per tuple `(tenant_id, requesting_actor_id, client_nonce)`.
3. **Sliding Window & Expiration:** Valid for 900 seconds (15 minutes). A client signature carrying a timestamp outside $[T_{\text{now}} - 900\text{s}, T_{\text{now}} + 30\text{s}]$ is rejected.
4. **Replay Persistence & Rejection:** The Gateway records nonces in a dedicated table:
   ```sql
   CREATE TABLE agentops.client_request_nonces (
       tenant_id TEXT NOT NULL,
       actor_id TEXT NOT NULL,
       nonce TEXT NOT NULL,
       expires_at TIMESTAMPTZ NOT NULL,
       CONSTRAINT pk_client_request_nonces PRIMARY KEY (tenant_id, actor_id, nonce)
   );
   ```
   The Gateway executes an atomic insert:
   ```sql
   INSERT INTO agentops.client_request_nonces (tenant_id, actor_id, nonce, expires_at)
   VALUES (:tenant_id, :actor_id, :nonce, :expires_at)
   ON CONFLICT ON CONSTRAINT pk_client_request_nonces DO NOTHING;
   ```
   If 0 rows are inserted, the Gateway aborts immediately with `HTTP 409 Conflict (CLIENT_NONCE_REPLAYED)`.

### 2.3 Authoritative Gateway Assertion Token ($M_{\text{gateway}}$ / $S_{\text{gateway}}$)
After validating $S_{\text{client}}$, checking client nonce uniqueness, and canonicalizing arguments, the Gateway mints an EdDSA (RFC 8037 / RFC 7515 / RFC 7519) JSON Web Token signed with Gateway KMS key $K_{\text{gateway-priv}}$.

#### Authoritative Token Parameters
- **Audience (`aud`):** `"agentops-worker-runtime"`.  
  *Justification:* The execution worker runtime is the sole recipient and cryptographic verifier of the assertion token. PostgreSQL does NOT parse or verify JWTs (it relies on mTLS client certificates and database roles).
- **Type (`typ`):** `"agentops-tool-auth+jwt"`.  
  *Justification:* RFC 7519 explicit typing protects against cross-protocol token substitution.
- **Algorithm (`alg`):** `"EdDSA"`.
- **Key ID (`kid`):** `"kms-gw-key-2026-v1"`.
- **Header Structure (RFC 7515):** The protected header MUST contain only standard JWS parameters (`alg`, `typ`, `kid`). It MUST NOT contain JWK parameters such as `crv` (the curve `Ed25519` belongs strictly in the JWKS public key representation).

#### Normative JWT Example
```json
// Protected Header (JWS)
{
  "alg": "EdDSA",
  "typ": "agentops-tool-auth+jwt",
  "kid": "kms-gw-key-2026-v1"
}

// Payload (JWT Claims)
{
  "iss": "agentops-gateway",
  "aud": "agentops-worker-runtime",
  "jti": "550e8400-e29b-41d4-a716-446655440000",
  "iat": 1795000000,
  "exp": 1795000300,
  "tenant_id": "11111111-1111-1111-1111-111111111111",
  "action_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "execution_id": "3f8d3840-7e3e-4d43-9831-29471f54cf21",
  "actor_type": "agent",
  "actor_id": "agent-orchestrator-01",
  "tool_identifier": "database_migration_tool",
  "tool_version": "1.2.0",
  "tool_arguments_digest": "c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869",
  "execution_binding_digest": "a30c5b45793d1de39000b3c0eebd7cf4498f7e199dc173d8e8b5dc45db1f1050",
  "client_nonce": "nonce-773a-44bf-8812"
}
```
*Note on Timestamps:* `iat: 1795000000` (Fri Nov 20 2026 11:06:40 UTC) and `exp: 1795000300` (5-minute TTL) are active illustrative November 2026 timestamps. In production, `iat = floor(epoch_seconds())` and `exp = iat + 300`.

#### Normative 12-Key Binding Test Vector (Vector 6)
The canonical 12-key execution binding corresponding to the example above:
```json
{"action_id":"9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d","binding_version":"1","execution_id":"3f8d3840-7e3e-4d43-9831-29471f54cf21","idempotency_token_digest":"a591a6d40bf420404a011733cfb7b190d62c65bf0bcda32b57b277d9ad9f146e","requesting_actor_id":"agent-orchestrator-01","requesting_actor_type":"agent","target_resource":"production_rds_cluster","tenant_id":"11111111-1111-1111-1111-111111111111","tool_arguments_digest":"c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869","tool_contract_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","tool_identifier":"database_migration_tool","tool_version":"1.2.0"}
```
- **Byte Length (UTF-8):** 524 bytes
- **Authoritative SHA-256 Digest:** `a30c5b45793d1de39000b3c0eebd7cf4498f7e199dc173d8e8b5dc45db1f1050`

### 2.4 Worker Revocation Boundary Disclosure
Workers cache Gateway JWKS with a **strict TTL of 60 seconds**.
- Key revocation in KMS immediately stops new token minting.
- Active workers with unexpired cached JWKS will validate already-minted tokens until cache TTL expiration (at most 60 seconds).
- Therefore, token revocation is **bounded by a 60-second propagation window** across distributed workers. Replay of already-consumed tokens within that window is prevented by persistent database replay protection.

---

## 3. Worker Verification & Execution Invariants

### 3.1 Complete Worker Tripartite Verification Invariant
Before launching any tool execution subprocess, the worker runtime MUST verify:

$$\mathcal{D}_{\text{JWT}} = \mathcal{D}_{\text{DB}} = \text{SHA256}(\text{JCS}(\mathcal{B}_{\text{DB}}))$$

Where:
1. $\mathcal{D}_{\text{JWT}}$: The `execution_binding_digest` claim inside the verified Gateway JWT.
2. $\mathcal{D}_{\text{DB}}$: The `canonical_binding_sha256` (persisted as `execution_binding_digest`) column retrieved from PostgreSQL.
3. $\mathcal{B}_{\text{DB}}$: The 12-key `execution_binding` JSONB object retrieved from PostgreSQL, re-canonicalized in-memory by the worker runtime using RFC 8785 (JCS).
4. If $\mathcal{D}_{\text{JWT}} \ne \mathcal{D}_{\text{DB}}$ or $\mathcal{D}_{\text{DB}} \ne \text{SHA256}(\text{JCS}(\mathcal{B}_{\text{DB}}))$, execution is ABORTED with `BINDING_VERIFICATION_FAILED`.

### 3.2 Exact Argument Digest Verification Invariant
To ensure arguments have not been altered between client signing, gateway ingestion, database storage, and worker execution:

$$\mathcal{A}_{\text{EXEC}} = \text{SHA256}(\text{JCS}(\text{tool\_arguments\_to\_execute})) = \mathcal{A}_{\text{JWT}} = \mathcal{A}_{\text{DB}}$$

Where:
1. $\text{tool\_arguments\_to\_execute}$: The exact parsed arguments object the worker will pass to the tool.
2. $\mathcal{A}_{\text{EXEC}}$: The SHA-256 digest of its RFC 8785 canonical byte serialization computed by the worker.
3. $\mathcal{A}_{\text{JWT}}$: The `tool_arguments_digest` claim in the Gateway JWT.
4. $\mathcal{A}_{\text{DB}}$: The `tool_arguments_digest` column in the database approval record.
5. If $\mathcal{A}_{\text{EXEC}} \ne \mathcal{A}_{\text{JWT}}$ or $\mathcal{A}_{\text{EXEC}} \ne \mathcal{A}_{\text{DB}}$, execution is ABORTED with `ARGUMENT_PAYLOAD_TAMPERED`.

### 3.3 Worker Database Access: Principle of Least Privilege via Narrow `SECURITY DEFINER`
**Resolution of Worker Access Contradiction:**
- Workers connect under PostgreSQL role `agentops_worker`.
- Role `agentops_worker` is granted `REVOKE ALL ON public.approvals;` (including `REVOKE SELECT`). Workers CANNOT execute direct `SELECT * FROM approvals`.
- Instead, workers read execution context exclusively via a dedicated `SECURITY DEFINER` function:
  ```sql
  CREATE OR REPLACE FUNCTION agentops.claim_and_fetch_approval_context(
      p_approval_id UUID,
      p_token_id UUID,
      p_worker_actor_id UUID
  )
  RETURNS TABLE (
      approval_id UUID,
      status TEXT,
      execution_binding JSONB,
      execution_binding_digest TEXT,
      tool_arguments_digest TEXT,
      arguments JSONB
  )
  LANGUAGE plpgsql
  SECURITY DEFINER
  SET search_path = pg_catalog, public, pg_temp
  AS $$
  DECLARE
      v_row record;
  BEGIN
      -- Atomic state transition: claim approved row for consumption
      UPDATE public.approvals
      SET status = 'consumed',
          consumed_at = clock_timestamp(),
          consumed_by_actor_type = 'worker',
          consumed_by_agent_id = p_worker_actor_id::text,
          consumed_by_operator_id = NULL,
          updated_at = clock_timestamp()
      WHERE public.approvals.approval_id = p_approval_id
        AND public.approvals.status = 'approved'
      RETURNING * INTO v_row;

      IF NOT FOUND THEN
          -- Either already consumed, rejected, expired, or non-existent
          RETURN;
      END IF;

      -- Return strictly the fields needed for worker cryptographic verification
      RETURN QUERY SELECT
          v_row.approval_id,
          v_row.status,
          v_row.execution_binding,
          v_row.execution_binding_digest,
          v_row.tool_arguments_digest,
          v_row.arguments;
  END;
  $$;

  REVOKE ALL ON FUNCTION agentops.claim_and_fetch_approval_context FROM PUBLIC;
  GRANT EXECUTE ON FUNCTION agentops.claim_and_fetch_approval_context TO agentops_worker;
  ```
This guarantees:
1. `agentops_worker` has no broad table `SELECT` or `UPDATE` privileges.
2. Approval claiming and context retrieval occur atomically in a single SQL operation.
3. Only approved records can be claimed; once claimed, status immediately transitions to `'consumed'`.

### 3.4 Persistent Atomic Token Replay Protection
A JWT `jti` check in worker memory is insufficient in distributed systems. Replay protection is enforced persistently at the database level:
```sql
CREATE TABLE agentops.token_consumption_registry (
    token_id UUID PRIMARY KEY,
    approval_id UUID NOT NULL REFERENCES public.approvals(approval_id),
    worker_actor_id TEXT NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL
);

ALTER TABLE agentops.token_consumption_registry ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON agentops.token_consumption_registry FROM PUBLIC;
GRANT SELECT, INSERT ON agentops.token_consumption_registry TO agentops_runtime;
```
Inside the claiming transaction:
```sql
INSERT INTO agentops.token_consumption_registry (token_id, approval_id, worker_actor_id, expires_at)
VALUES (p_token_id, p_approval_id, p_worker_actor_id::text, clock_timestamp() + interval '300 seconds');
```
If a second worker attempts to present the same `token_id`, the insert fails with `23505 (unique_violation)` on the primary key, immediately aborting the transaction.

### 3.5 Transaction Boundaries & Network Partition Semantics
1. **Transaction Ownership:** PostgreSQL stored functions cannot issue `BEGIN` or `COMMIT`. The FastAPI Gateway connection pool owns transaction boundaries.
2. **Lock Lifetime:** The `FOR SHARE` row lock on `system_actors` and existing `approvals` rows is acquired during procedure execution and held continuously until the Gateway issues `COMMIT` or `ROLLBACK`.
3. **Network Drops & Partition Handling:**
   - In distributed systems, if a TCP connection drops while awaiting a response to `COMMIT`, the outcome is fundamentally **`UNCERTAIN`**.
   - PostgreSQL does not promise instantaneous client drop detection; disconnection is detected via TCP keepalive timeout.
   - An uncommitted transaction whose connection aborts will eventually be rolled back by the backend. However, if the server executed `COMMIT` before the network drop, the change is permanently committed and CANNOT be rolled back.
   - **Contract Rule:** Callers facing connection drops during `COMMIT` MUST NOT assume rollback. Callers MUST treat the outcome as `UNCERTAIN` and safely re-query the Gateway using the identical 16-field equivalence tuple. The Gateway will return the committed record without duplicating side effects.

---

## 4. Authoritative 30-Column Schema Inventory & Constraints

### 4.1 Authoritative 30-Column Table Inventory
The `public.approvals` table contains **exactly 30 columns**, partitioned into four mutually exclusive groups:

$$\text{Total (30)} = \text{Input Equivalence (16)} + \text{Payload (1)} + \text{System Audit (3)} + \text{Mutable Lifecycle (10)}$$

| # | Column Name | PostgreSQL Type | Mutually Exclusive Group | Mutability | Insert-Time Invariant | Enforcement Mechanism |
| :---: | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | `approval_id` | `UUID` | System Audit Keys | **IMMUTABLE** | `DEFAULT gen_random_uuid()` | Primary Key Constraint |
| **2** | `tenant_id` | `TEXT` | Input Equivalence (Lookup) | **IMMUTABLE** | Valid tenant string | Table UNIQUE Constraint (`uq_approvals_tenant_idempotency`) |
| **3** | `idempotency_token_digest` | `TEXT` | Input Equivalence (Lookup) | **IMMUTABLE** | Valid SHA-256 hex (64 chars) | Table UNIQUE Constraint (`uq_approvals_tenant_idempotency`) |
| **4** | `action_id` | `UUID` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid UUID | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **5** | `execution_id` | `UUID` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid UUID | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **6** | `requesting_actor_type` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | `'agent'` or `'operator'` | Check Constraint `ck_approvals_requesting_actor_type` |
| **7** | `requesting_agent_id` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Required if agent, else NULL | Check Constraint `ck_approvals_requesting_actor_shape` |
| **8** | `requesting_operator_id` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Required if operator, else NULL | Check Constraint `ck_approvals_requesting_actor_shape` |
| **9** | `tool_identifier` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid registered tool | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **10** | `tool_version` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid SemVer string | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **11** | `tool_contract_digest` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid SHA-256 hex | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **12** | `tool_arguments_digest` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid SHA-256 hex | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **13** | `target_resource` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | NFC-normalized URI | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **14** | `max_retries` | `INTEGER` | Input Equivalence (Explicit) | **IMMUTABLE** | $\ge 0$ (Default: 3) | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **15** | `expires_at` | `TIMESTAMPTZ` | Input Equivalence (Explicit) | **IMMUTABLE** | $> \text{now} + 60\text{s}$ | Stored Procedure Invariant Check |
| **16** | `execution_binding` | `JSONB` | Input Equivalence (Explicit) | **IMMUTABLE** | 12-key canonical JSON object | Check Constraint `ck_approvals_binding_consistency` |
| **17** | `execution_binding_digest` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid SHA-256 hex | Stored Procedure & Trigger `IS DISTINCT FROM` |
| **18** | `arguments` | `JSONB` | Payload Storage | **IMMUTABLE** | Non-null JSON value | Immutability Trigger |
| **19** | `created_at` | `TIMESTAMPTZ` | System Audit Timestamps | **IMMUTABLE** | `DEFAULT clock_timestamp()` | Immutability Trigger |
| **20** | `updated_at` | `TIMESTAMPTZ` | System Audit Timestamps | **MUTABLE** | `DEFAULT clock_timestamp()` | Trigger updates timestamp on transition |
| **21** | `status` | `TEXT` | Mutable Lifecycle State | **MUTABLE** | Initial state MUST be `'pending'` | Lifecycle State Machine Trigger & Check Constraint |
| **22** | `decided_at` | `TIMESTAMPTZ` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Trigger enforces timestamp on decision |
| **23** | `decided_by_actor_type` | `TEXT` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Trigger enforces `'operator'` on approval |
| **24** | `decided_by_agent_id` | `TEXT` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Mutual exclusivity on decider |
| **25** | `decided_by_operator_id` | `TEXT` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Mutual exclusivity on decider |
| **26** | `decision_reason` | `TEXT` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Trigger records justification |
| **27** | `consumed_at` | `TIMESTAMPTZ` | Mutable Consumption Audit | **MUTABLE** | `NULL` on insertion | Trigger enforces timestamp on dispatch |
| **28** | `consumed_by_actor_type` | `TEXT` | Mutable Consumption Audit | **MUTABLE** | `NULL` on insertion | Trigger enforces `'worker'` or `'agent'` |
| **29** | `consumed_by_agent_id` | `TEXT` | Mutable Consumption Audit | **MUTABLE** | `NULL` on insertion | Mutual exclusivity on consumer |
| **30** | `consumed_by_operator_id` | `TEXT` | Mutable Consumption Audit | **MUTABLE** | `NULL` on insertion | Mutual exclusivity on consumer |

### 4.2 Table Constraints & Procedure Usage
To support atomic deduplication, PostgreSQL requires a non-partial table-level unique constraint matching the `ON CONFLICT ON CONSTRAINT` clause:

```sql
-- 1. Table-level Unique Constraint (Non-partial)
ALTER TABLE public.approvals
ADD CONSTRAINT uq_approvals_tenant_idempotency
UNIQUE (tenant_id, idempotency_token_digest);

-- 2. 12-Key Execution Binding Check Constraint
ALTER TABLE public.approvals
ADD CONSTRAINT ck_approvals_binding_consistency CHECK (
    (
        jsonb_typeof(execution_binding) = 'object' AND
        execution_binding ?& array[
            'binding_version', 'tenant_id', 'action_id', 'execution_id',
            'requesting_actor_type', 'requesting_actor_id', 'tool_identifier',
            'tool_version', 'tool_contract_digest', 'tool_arguments_digest',
            'idempotency_token_digest', 'target_resource'
        ] AND
        (
            execution_binding - array[
                'binding_version', 'tenant_id', 'action_id', 'execution_id',
                'requesting_actor_type', 'requesting_actor_id', 'tool_identifier',
                'tool_version', 'tool_contract_digest', 'tool_arguments_digest',
                'idempotency_token_digest', 'target_resource'
            ]
        ) = '{}'::jsonb AND
        jsonb_typeof(execution_binding -> 'binding_version') = 'string' AND
        jsonb_typeof(execution_binding -> 'tenant_id') = 'string' AND
        jsonb_typeof(execution_binding -> 'action_id') = 'string' AND
        jsonb_typeof(execution_binding -> 'execution_id') = 'string' AND
        jsonb_typeof(execution_binding -> 'requesting_actor_type') = 'string' AND
        jsonb_typeof(execution_binding -> 'requesting_actor_id') = 'string' AND
        jsonb_typeof(execution_binding -> 'tool_identifier') = 'string' AND
        jsonb_typeof(execution_binding -> 'tool_version') = 'string' AND
        jsonb_typeof(execution_binding -> 'tool_contract_digest') = 'string' AND
        jsonb_typeof(execution_binding -> 'tool_arguments_digest') = 'string' AND
        jsonb_typeof(execution_binding -> 'idempotency_token_digest') = 'string' AND
        jsonb_typeof(execution_binding -> 'target_resource') = 'string' AND
        (execution_binding ->> 'binding_version') = '1' AND
        (execution_binding ->> 'tenant_id') = tenant_id::text AND
        (execution_binding ->> 'action_id') = action_id::text AND
        (execution_binding ->> 'execution_id') = execution_id::text AND
        (execution_binding ->> 'tool_identifier') = tool_identifier AND
        (execution_binding ->> 'tool_version') = tool_version AND
        (execution_binding ->> 'tool_contract_digest') = tool_contract_digest AND
        (execution_binding ->> 'tool_arguments_digest') = tool_arguments_digest AND
        (execution_binding ->> 'idempotency_token_digest') = idempotency_token_digest AND
        (execution_binding ->> 'target_resource') = target_resource AND
        (
            (
                requesting_actor_type = 'agent' AND
                requesting_agent_id IS NOT NULL AND
                requesting_operator_id IS NULL AND
                (execution_binding ->> 'requesting_actor_type') = 'agent' AND
                (execution_binding ->> 'requesting_actor_id') = requesting_agent_id
            ) OR (
                requesting_actor_type = 'operator' AND
                requesting_operator_id IS NOT NULL AND
                requesting_agent_id IS NULL AND
                (execution_binding ->> 'requesting_actor_type') = 'operator' AND
                (execution_binding ->> 'requesting_actor_id') = requesting_operator_id
            )
        )
    )
);
```

### 4.3 Stored Procedure Insertion with `ON CONFLICT ON CONSTRAINT`
```sql
-- Attempt atomic insertion
INSERT INTO public.approvals (
    approval_id, tenant_id, action_id, execution_id,
    requesting_actor_type, requesting_agent_id, requesting_operator_id,
    tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest,
    idempotency_token_digest, target_resource, max_retries,
    execution_binding, execution_binding_digest, arguments, status, expires_at
) VALUES (
    v_new_approval_id, v_caller.tenant_id, p_action_id, p_execution_id,
    v_caller.actor_type, v_req_agent, v_req_operator,
    p_tool_identifier, p_tool_version, v_tool.contract_digest, v_arg_digest,
    v_idem_digest, p_target_resource, v_tool.max_retries,
    v_binding, v_binding_digest, p_arguments, 'pending', p_expires_at
)
ON CONFLICT ON CONSTRAINT uq_approvals_tenant_idempotency DO NOTHING
RETURNING approval_id, status INTO v_new_approval_id, v_new_status;

IF FOUND THEN
    -- Newly created approval
    RETURN QUERY SELECT v_new_approval_id, v_new_status, FALSE;
    RETURN;
END IF;

-- Row conflict occurred -> lock existing row FOR SHARE to evaluate equivalence
SELECT * INTO v_existing
FROM public.approvals
WHERE tenant_id = v_caller.tenant_id
  AND idempotency_token_digest = v_idem_digest
FOR SHARE;

IF NOT FOUND THEN
    RAISE EXCEPTION 'IDEMPOTENCY_RACE: Conflict occurred but existing record not visible'
        USING ERRCODE = '40001';
END IF;

-- NULL-safe equivalence comparison across all 14 explicit parameters
IF v_existing.action_id IS DISTINCT FROM p_action_id OR
   v_existing.execution_id IS DISTINCT FROM p_execution_id OR
   v_existing.requesting_actor_type IS DISTINCT FROM v_caller.actor_type OR
   v_existing.requesting_agent_id IS DISTINCT FROM v_req_agent OR
   v_existing.requesting_operator_id IS DISTINCT FROM v_req_operator OR
   v_existing.tool_identifier IS DISTINCT FROM p_tool_identifier OR
   v_existing.tool_version IS DISTINCT FROM p_tool_version OR
   v_existing.tool_contract_digest IS DISTINCT FROM v_tool.contract_digest OR
   v_existing.tool_arguments_digest IS DISTINCT FROM v_arg_digest OR
   v_existing.target_resource IS DISTINCT FROM p_target_resource OR
   v_existing.max_retries IS DISTINCT FROM v_tool.max_retries OR
   v_existing.expires_at IS DISTINCT FROM p_expires_at OR
   v_existing.execution_binding IS DISTINCT FROM v_binding OR
   v_existing.execution_binding_digest IS DISTINCT FROM v_binding_digest THEN
    RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT: Key % reused with divergent parameters', p_idempotency_token
        USING ERRCODE = '23505';
END IF;

-- Identical match: return existing approval without modification
RETURN QUERY SELECT v_existing.approval_id, v_existing.status, TRUE;
RETURN;
```

---

## 5. Provider Capability Classes & Stable External Idempotency Key

### 5.1 External Idempotency Key Stability ($K_{\text{ext}}$)
To ensure automated crash retries do not execute duplicate operations against external providers (e.g., Stripe API, AWS SDK), the external idempotency key **MUST remain stable across all attempts of the same logical side effect**.

$$\begin{aligned}
K_{\text{ext}} = \text{hex}\Big(\text{SHA-256}\big( & \text{"AGENTOPS-EXT-IDEMPOTENCY-V1:"} \mathbin{\Vert} \\
& \text{len}(E) \mathbin{\Vert} E \mathbin{\Vert} \\
& \text{len}(T) \mathbin{\Vert} T \mathbin{\Vert} \\
& \text{len}(C) \mathbin{\Vert} C \big)\Big)
\end{aligned}$$

Where:
- $E = \text{execution\_id}$ (UTF-8 bytes)
- $T = \text{tool\_identifier}$ (UTF-8 bytes)
- $C = \text{tool\_call\_id}$ (UTF-8 bytes)
- $\text{len}(S) = \text{uint32\_be}(\text{byte\_length}(S))$
- `attempt_number` is **strictly excluded** from $K_{\text{ext}}$. Retries 1, 2, and 3 present the identical $K_{\text{ext}}$ to the provider. `attempt_number` is tracked exclusively in internal dispatch audit metadata.

### 5.2 Provider Capability Classes
| Capability Class | Provider Idempotency Model | Status Query API | Automated Retry Policy |
| :--- | :--- | :--- | :--- |
| **Class A (Full Idempotency)** | Native Idempotency Keys supported with deduplication retention $\ge 24\text{h}$. | Dedicated GET / Status API available. | **Permitted.** Worker checks status API first. If unknown/pending, retries presenting identical $K_{\text{ext}}$. |
| **Class B (Blind Idempotency)** | Native Idempotency Keys supported. Provider returns cached result on duplicate. | No query/status endpoint. | **Permitted ONLY IF** provider retention window $\ge$ total retry timeout. If retention window is unknown or smaller, automated retries are prohibited. |
| **Class C (Non-Idempotent)** | No idempotency key support. Each call initiates a new side effect. | None or variable. | **STRICTLY PROHIBITED.** No automated retry under any circumstance. On crash or network drop, the action is marked `DISPATCH_UNCERTAIN` and routed to operator manual reconciliation. |

---

## 6. Review Status & Progression Gate

- **Delivery Status:** `READY FOR INDEPENDENT REVIEW`
- **Review Decision:** `HOLD — NOT APPROVED YET`
- **Next Permitted Step:** Independent Review of V3.4 Contract & Traceability.
- **Strict Boundary:** Track 2 (Lifecycle & Retries) and Track 3 (Database Security & Roles) remain strictly blocked until Track 1 receives explicit approval.

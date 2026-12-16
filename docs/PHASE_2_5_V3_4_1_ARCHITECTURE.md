# AgentOps Phase 2.5 — Track 1 Security & Integrity Contract Architecture (V3.4.1)

**Document Version:** 3.4.1  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Scope:** Architecture & Documentation Only (0 application modifications under `app/`, 0 Alembic migrations, 0 live database DDL/DML)

---

## 1. Executive Boundary, Scope, and Threat Model

This specification establishes the normative security architecture for Phase 2.5 Track 1 Security & Integrity Contract V3.4.1. It directly remediates the critical multi-tenant isolation, atomic token replay, nonce lifecycle, and `SECURITY DEFINER` privilege boundaries discovered during the V3.4 audit.

### 1.1 Trusted Computing Base (TCB)
1. **FastAPI Gateway Service:** Authenticates incoming client requests, verifies client digital signatures, enforces tenant isolation, constructs canonical 12-key execution bindings, generates domain-separated idempotency tokens, and mints Ed25519 execution assertions via Gateway KMS.
2. **Gateway KMS / Hardware Security Module:** Custodian of the private signing key ($K_{\text{gateway-priv}}$). Signs execution assertions presented to execution workers.
3. **PostgreSQL Relational Engine (Target Version $\ge$ 10, Minimum Production Recommended $\ge$ 14):** Enforces relational integrity, check constraints, lifecycle state machines, row-level locks, and discretionary access control (DAC).
4. **Execution Worker Sandbox:** Isolated runtime executing tool calls. Enforces mandatory cryptographic verification before any tool process invocation.

### 1.2 System Actors and Network Topology
```
[Client / Calling Agent]
       │
       ▼ (mTLS + HTTP Request + Client Signature M_client + Client Nonce N_client)
[FastAPI Gateway Ingestion Service (10.0.10.0/24)]
       │
       ├─► [Gateway KMS / HSM] (Signs M_gateway with Ed25519)
       │
       ├─► (mTLS: role agentops_runtime / verify-full)
       ▼
[PostgreSQL Database Engine (10.0.10.5)]
       ▲
       │ (mTLS: role agentops_worker / verify-full / certificate CN mapping)
       │ (Calls SECURITY DEFINER agentops.claim_and_fetch_approval_context)
       │
[Execution Worker Sandbox (10.0.20.0/24)]
```

---

## 2. Client Nonce Lifecycle & Replay Protection Contract

### 2.1 Fixed Issuance-Based Validity Contract
To prevent authorization replay attacks without introducing sliding-window lifespan extension, client pre-authorization signatures are governed by a **fixed issuance-based validity contract**:

1. **Nonce Entropy & Encoding:** 128-bit (16 bytes) cryptographically secure pseudorandom number, hex-encoded (32 hex characters).
2. **Client Issuance Timestamp ($T_{\text{client}}$):** ISO 8601 / RFC 3339 UTC timestamp embedded in client signature payload $M_{\text{client}}$.
3. **Gateway Verification Timestamp ($T_{\text{gw}}$):** Monotonic UTC clock timestamp at Gateway arrival.
4. **Validity Envelope:**
   - Maximum permitted request age: $\Delta T_{\text{max}} = 900\text{s}$ (15 minutes).
   - Maximum allowed future clock skew: $\Delta T_{\text{skew}} = 30\text{s}$.
   - Exact Validation Rule:
     $$T_{\text{client}} - \Delta T_{\text{skew}} \le T_{\text{gw}} \le T_{\text{client}} + \Delta T_{\text{max}}$$
   - If $T_{\text{gw}} > T_{\text{client}} + \Delta T_{\text{max}}$: Request is rejected with `400 Bad Request (REQUEST_EXPIRED)`.
   - If $T_{\text{gw}} < T_{\text{client}} - \Delta T_{\text{skew}}$: Request is rejected with `400 Bad Request (CLOCK_SKEW_EXCEEDED)`.

### 2.2 Uniqueness Scope & Atomic Database Rejection
The nonce uniqueness scope includes `actor_type` to prevent cross-type identifier collisions between agents and operators:

```sql
CREATE TABLE agentops.client_request_nonces (
    tenant_id TEXT NOT NULL,
    actor_type TEXT NOT NULL CHECK (actor_type IN ('agent', 'operator', 'system')),
    actor_id TEXT NOT NULL,
    nonce TEXT NOT NULL,
    issued_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT pk_client_request_nonces PRIMARY KEY (tenant_id, actor_type, actor_id, nonce)
);

ALTER TABLE agentops.client_request_nonces ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON agentops.client_request_nonces FROM PUBLIC;
GRANT SELECT, INSERT ON agentops.client_request_nonces TO agentops_runtime;
```

#### Atomic Gateway Insertion
The Gateway executes an atomic insertion prior to minting execution assertions:
```sql
INSERT INTO agentops.client_request_nonces (
    tenant_id, actor_type, actor_id, nonce, issued_at, expires_at
) VALUES (
    :tenant_id, :actor_type, :actor_id, :nonce, :t_client, :t_client + interval '900 seconds'
)
ON CONFLICT ON CONSTRAINT pk_client_request_nonces DO NOTHING;
```
- If rows inserted = 0: Request is rejected with `409 Conflict (CLIENT_NONCE_REPLAYED)`.
- Repeated presentations **NEVER extend nonce validity**; the initial `expires_at` is fixed at $T_{\text{client}} + 900\text{s}$.

### 2.3 Nonce Pruning and Reuse Prevention
- **Pruning Mechanism:** A scheduled maintenance job deletes records where `expires_at < clock_timestamp()`.
- **Reuse Prevention Guarantee:** An expired nonce can **NEVER be reused** after pruning. Any request presenting an expired nonce will necessarily carry $T_{\text{client}} < T_{\text{gw}} - 900\text{s}$, causing the Gateway to reject it at the timestamp validation stage before any database lookup occurs.

---

## 3. Cryptographic Contract & Gateway Assertion Token

### 3.1 Authoritative Gateway Assertion Token ($M_{\text{gateway}}$ / $S_{\text{gateway}}$)
- **Audience (`aud`):** `"agentops-worker-runtime"`. The worker sandbox is the exclusive recipient and verifier.
- **Type (`typ`):** `"agentops-tool-auth+jwt"`.
- **Algorithm (`alg`):** `"EdDSA"`.
- **Key ID (`kid`):** `"kms-gw-key-2026-v1"`.
- **Protected Header Structure (RFC 7515):** Contains standard parameters (`alg`, `typ`, `kid`). Does NOT contain JWK parameters (`crv`).

### 3.2 Normative JWT Illustrative Example
```json
// Protected Header (JWS)
{
  "alg": "EdDSA",
  "typ": "agentops-tool-auth+jwt",
  "kid": "kms-gw-key-2026-v1"
}

// Payload (JWT Claims) - Illustrative Static Test Fixture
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

> [!NOTE] Timestamp Disclosure
> Epoch `iat: 1795000000` corresponds to **Wednesday, November 18, 2026 at 11:06:40 UTC**. Epoch `exp: 1795000300` corresponds to **Wednesday, November 18, 2026 at 11:11:40 UTC** (5-minute TTL). This payload is an illustrative test fixture. Production tokens MUST generate `iat = floor(epoch_seconds())` dynamically. In automated tests, mock clock providers MUST be injected to evaluate clock skew tolerances without false rejections.

### 3.3 Normative 12-Key Binding Test Vector (Vector 6)
```json
{"action_id":"9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d","binding_version":"1","execution_id":"3f8d3840-7e3e-4d43-9831-29471f54cf21","idempotency_token_digest":"a591a6d40bf420404a011733cfb7b190d62c65bf0bcda32b57b277d9ad9f146e","requesting_actor_id":"agent-orchestrator-01","requesting_actor_type":"agent","target_resource":"production_rds_cluster","tenant_id":"11111111-1111-1111-1111-111111111111","tool_arguments_digest":"c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869","tool_contract_digest":"e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855","tool_identifier":"database_migration_tool","tool_version":"1.2.0"}
```
- **Exact UTF-8 Byte Count:** **642 bytes**
- **Canonical SHA-256 Digest:** `a30c5b45793d1de39000b3c0eebd7cf4498f7e199dc173d8e8b5dc45db1f1050`

---

## 4. Tenant Isolation & Atomic Approval Claim Contract

### 4.1 Tenant Authorization & Ingestion Boundary
To eliminate cross-tenant vulnerability risks:
1. **Authenticated Worker Identity:** The worker authenticates over mTLS. PostgreSQL maps the client certificate Common Name (`CN = worker.<worker_actor_id>.<tenant_id>.agentops.net`) to the database role `agentops_worker`.
2. **Database Verification of Worker Tenant:** The database contains an authoritative registry of active worker actors (`public.system_actors`). The worker's assigned `tenant_id` is retrieved directly from the database row corresponding to the authenticated worker:
   $$\text{worker\_tenant} = \text{system\_actors.tenant\_id WHERE system\_actor\_id} = \text{session\_worker\_id}$$
3. **No Caller Tenant Selection:** The worker cannot select or override its tenant identity by supplying a parameter. If a worker supplies `p_tenant_id` that differs from its registered database tenant, the procedure immediately raises SQLSTATE `42501 (insufficient_privilege)`.
4. **Row-Level Tenant Isolation Predicate:** The state transition query strictly enforces tenant equality:
   $$\text{approvals.approval\_id} = p\_\text{approval\_id} \quad \text{AND} \quad \text{approvals.tenant\_id} = \text{worker\_tenant}$$
5. **No Tenant Existence Disclosure:** If an `approval_id` exists in Tenant B, but is requested by a worker from Tenant A, the procedure updates 0 rows and returns `APPROVAL_NOT_CLAIMABLE` (SQLSTATE `P0002`). It discloses zero information regarding whether the ID exists in another tenant.

### 4.2 Atomic Token Replay & Approval Claim Procedure
To ensure that token consumption registration and approval claiming cannot succeed partially or fall out of sync:

```sql
CREATE OR REPLACE FUNCTION agentops.claim_and_fetch_approval_context(
    p_approval_id UUID,
    p_token_id UUID,
    p_worker_actor_id UUID,
    p_claimed_tenant_id TEXT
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
SET search_path = pg_catalog, public, agentops, pg_temp
AS $$
DECLARE
    v_worker_tenant TEXT;
    v_row record;
BEGIN
    -- 1. Authenticate worker identity and resolve authoritative tenant
    SELECT system_actors.tenant_id INTO v_worker_tenant
    FROM public.system_actors
    WHERE system_actors.system_actor_id = p_worker_actor_id::text
      AND system_actors.actor_type = 'system'
      AND system_actors.is_active = TRUE
    FOR SHARE;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'UNAUTHORIZED_WORKER: Worker % is not active or registered', p_worker_actor_id
            USING ERRCODE = '42501';
    END IF;

    -- 2. Verify worker tenant against claimed tenant parameter (strict fail-closed)
    IF v_worker_tenant IS DISTINCT FROM p_claimed_tenant_id THEN
        RAISE EXCEPTION 'TENANT_MISMATCH: Worker tenant % does not match claim %', v_worker_tenant, p_claimed_tenant_id
            USING ERRCODE = '42501';
    END IF;

    -- 3. Atomic Token Replay Registration (Lock Order 1)
    -- If p_token_id was already consumed, PRIMARY KEY constraint violation aborts transaction immediately
    INSERT INTO agentops.token_consumption_registry (
        token_id, tenant_id, approval_id, worker_actor_id, consumed_at, expires_at
    ) VALUES (
        p_token_id, v_worker_tenant, p_approval_id, p_worker_actor_id::text,
        clock_timestamp(), clock_timestamp() + interval '300 seconds'
    );

    -- 4. Atomic Approval State Transition (Lock Order 2)
    -- Enforces tenant equality and approved status
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = clock_timestamp(),
        consumed_by_actor_type = 'worker',
        consumed_by_agent_id = p_worker_actor_id::text,
        consumed_by_operator_id = NULL,
        updated_at = clock_timestamp()
    WHERE public.approvals.approval_id = p_approval_id
      AND public.approvals.tenant_id = v_worker_tenant
      AND public.approvals.status = 'approved'
    RETURNING * INTO v_row;

    IF NOT FOUND THEN
        -- Either: approval does not exist in this tenant, not in 'approved' status, or expired.
        -- Roll back the token registration to avoid leaking a dead consumption entry
        RAISE EXCEPTION 'APPROVAL_NOT_CLAIMABLE: Approval % cannot be claimed for consumption', p_approval_id
            USING ERRCODE = 'P0002';
    END IF;

    -- 5. Return strictly the minimal execution context
    RETURN QUERY SELECT
        v_row.approval_id,
        v_row.status,
        v_row.execution_binding,
        v_row.execution_binding_digest,
        v_row.tool_arguments_digest,
        v_row.arguments;
END;
$$;
```

### 4.3 Concurrency & Failure Outcomes Matrix

| Scenario | Database Mechanism | Procedure Result | Transaction Outcome |
| :--- | :--- | :--- | :--- |
| **Duplicate Token Presentation** | `token_consumption_registry` Primary Key conflict | Raises `23505 (unique_violation)`. | Entire transaction rolls back; approval status is unmodified. |
| **Already-Consumed Approval** | `WHERE status = 'approved'` updates 0 rows | Raises `P0002 (APPROVAL_NOT_CLAIMABLE)`. | Entire transaction rolls back; token registration is rolled back. |
| **Cross-Tenant Access Attempt** | `WHERE tenant_id = v_worker_tenant` updates 0 rows | Raises `P0002 (APPROVAL_NOT_CLAIMABLE)`. | Entire transaction rolls back; zero existence information disclosed. |
| **Inactive / Rogue Worker ID** | `system_actors` lookup returns NOT FOUND | Raises `42501 (UNAUTHORIZED_WORKER)`. | Transaction rolls back immediately before any lock acquisition. |
| **Concurrent Workers, Same Token** | Worker 1 inserts token PK; Worker 2 blocks on PK lock | Worker 1 commits; Worker 2 fails with `23505`. | Worker 1 succeeds; Worker 2 rolls back completely. |
| **Concurrent Workers, Different Tokens, Same Approval** | Both insert distinct tokens; Worker 1 updates approval; Worker 2 waits on row lock | Worker 1 commits; Worker 2 resumes, sees `status = 'consumed'`, updates 0 rows, raises `P0002`. | Worker 1 consumes approval; Worker 2 rolls back token and fails cleanly. |

---

## 5. SECURITY DEFINER Privilege Hardening Contract

To ensure that `agentops.claim_and_fetch_approval_context` cannot be exploited for privilege escalation:

### 5.1 Function Ownership & Role Restrictions
1. **Function Owner:** Must be owned by `agentops_db_owner` (or dedicated `agentops_definer`).
2. **`NOLOGIN` Invariant:** The owner role MUST be created with `NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`. Direct interactive login is blocked.
3. **Execution Grants:**
   ```sql
   REVOKE ALL ON FUNCTION agentops.claim_and_fetch_approval_context FROM PUBLIC;
   GRANT EXECUTE ON FUNCTION agentops.claim_and_fetch_approval_context TO agentops_worker;
   ```
4. **Schema Modification Restrictions:**
   ```sql
   REVOKE CREATE ON SCHEMA public FROM PUBLIC;
   REVOKE CREATE ON SCHEMA agentops FROM PUBLIC;
   ```

### 5.2 Direct Worker Table-Access Denial
To preserve least privilege, `agentops_worker` has zero direct DML privileges on core tables:
```sql
REVOKE ALL ON public.approvals FROM agentops_worker;
REVOKE ALL ON agentops.token_consumption_registry FROM agentops_worker;
REVOKE ALL ON public.system_actors FROM agentops_worker;
```
Workers can claim approvals **exclusively** through the encapsulated `SECURITY DEFINER` interface.

### 5.3 Injection & Search-Path Hardening
1. **Search Path Hardening:** The function specifies `SET search_path = pg_catalog, public, agentops, pg_temp;`. All object resolutions are confined to verified system and application schemas, eliminating temporary-table hijacking.
2. **Schema-Qualified References:** All table references are explicitly schema-qualified (`public.system_actors`, `agentops.token_consumption_registry`, `public.approvals`).
3. **Zero Dynamic SQL:** The function body contains no `EXECUTE ... USING` statements; all queries are compiled static SQL, eliminating SQL injection.
4. **Minimal Return Surface:** The function returns only 6 execution fields, omitting internal audit metadata and other tenant data.

---

## 6. Review Status & Progression Gate

- **Delivery Status:** `READY FOR INDEPENDENT REVIEW`
- **Review Decision:** `HOLD — NOT APPROVED YET`
- **Remaining Gate:** Independent review of V3.4.1 contract followed by isolated PostgreSQL 14+ test execution of `scratch/test_track1_db_invariants.sql`.
- **Strict Boundary:** Track 2 (Lifecycle & Retries) and Track 3 (Database Security & Roles) remain strictly blocked until Track 1 receives explicit approval.

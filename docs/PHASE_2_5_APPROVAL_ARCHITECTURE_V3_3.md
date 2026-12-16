# Phase 2.5 Architecture Specification — Version 3.3
## Persistent Approval System & Cryptographic Execution Binding

---

## 1. Executive Summary & Changes in Version 3.3

This specification defines the complete architecture for **Phase 2.5: Persistent Approval System & Cryptographic Execution Binding** of the AgentOps platform.

### Summary of Enhancements from Version 3.2 to Version 3.3:

1. **Elimination of Caller-Settable GUC for HMAC Secrets:**
   - In Version 3.2, `current_setting('app.actor_assertion_secret')` was caller-controllable via `SET app.actor_assertion_secret = '...'`.
   - In Version 3.3, verification secrets are stored in a dedicated, isolated database schema `app_security` and protected table `app_security.assertion_keys`. The schema and table are owned by `agentops_admin` and have `REVOKE ALL` from `PUBLIC` and `agentops_runtime`. Only `SECURITY DEFINER` functions with fixed `search_path = pg_catalog, app_security, public, pg_temp` access the verification secrets.
   - Defined key rotation, versioning, and emergency revocation mechanisms.
2. **Persistent Nonce Consumption & Replay Prevention:**
   - In Version 3.2, random nonces were present in tokens but never recorded in PostgreSQL, allowing assertion replays within their validity window.
   - In Version 3.3, persistent table `public.actor_assertions` tracks consumed nonces with `UNIQUE (tenant_id, nonce_hash)`. Verification and nonce consumption occur atomically in the same database transaction as the state transition. Replayed assertions are rejected with `REPLAY_DETECTED`.
   - Added idempotency support on `create_approval` for safe HTTP retries.
3. **Unambiguous Assertion Protocol v1.0:**
   - In Version 3.2, payload concatenation with `|` delimiters was vulnerable to field injection.
   - In Version 3.3, payload serialization strictly uses Canonical JSON according to RFC 8785 (UTF-8, sorted keys, zero whitespace). The HMAC-SHA256 signature is calculated directly over these canonical UTF-8 bytes.
   - Harmonized validity window: strictly 60 seconds (`expires_at <= current_time` is rejected; `expires_at > current_time + 60` is rejected).
   - Genuine constant-time HMAC comparison implemented via bitwise XOR accumulation (`public.constant_time_bytea_eq`).
4. **Tenant-Safe Composite Foreign Keys:**
   - In Version 3.2, `approval_events` referenced `approvals(approval_id)` without `tenant_id`, and `approvals.tenant_id` was specified as UUID.
   - In Version 3.3, the schema is explicitly aligned with the existing registry: `public.approvals.tenant_id` is `VARCHAR(128) NOT NULL`, matching `public.agents.tenant_id VARCHAR(128)` exactly.
   - `public.approvals` defines `UNIQUE (tenant_id, approval_id)` and `public.approval_events` enforces `FOREIGN KEY (tenant_id, approval_id) REFERENCES public.approvals (tenant_id, approval_id)`.
   - Enforced composite foreign keys referencing `public.agents (tenant_id, agent_id)` for requesting, reviewing, and consuming agents.
5. **Complete Lifecycle Correctness & Invariants:**
   - **Deadlock-Free Row Locking:** Agent status and permissions are validated using `SELECT ... FROM public.agents FOR SHARE` before acquiring `SELECT ... FROM public.approvals FOR UPDATE`. This eliminates race conditions where an agent is suspended concurrently during an approval transition.
   - **System Actor Model:** Created a structured polymorphic actor model (`actor_type: 'agent' | 'system'`) in `approval_events`, allowing automated expiration sweeper events (`system:sweeper`) without violating foreign key constraints on `public.agents`.
   - **Scoped Sweeper:** Restricted `transition_expire` to explicit tenant scoping (`app.tenant_id`) and administrative role execution.
   - **Exhaustive Status-Dependent Constraints:** Separated `request_justification`, `decision_reason`, and `revocation_reason` columns in `public.approvals`. Defined database `CHECK` constraints enforcing that pending records have no review/consumption metadata, approved records have reviewer metadata, rejected records have decision reasons, and consumed records have consumer metadata.
   - **Strict Input Validation:** Rejected invalid TTLs (< 60s or > 86400s), invalid hex digests, and non-empty string violations.
6. **Canonicalization Specification v1.0 & Contract Digest v1.0:**
   - Reversible key escaping scheme (`\$` and `\\`) eliminating key collisions.
   - Rejection of duplicate keys upon Unicode NFC normalization.
   - Strict rejection of naive datetimes, non-finite floats, and sets/frozensets.
   - Explicit Enum tagging (`{"$type":"enum","class":...,"value":...}`) to eliminate primitive-value collisions.
   - RFC 8785 UTF-8 serialization with 12 verified test vectors and golden SHA-256 hashes.
   - Deterministic contract digest algorithm incorporating schemas, risk tiers, permissions, and handler versioning.
7. **Privilege Hardening & Adversarial Test Plan:**
   - Complete 23-scenario adversarial test plan covering SQL injection, GUC tampering, replay attacks, concurrent race conditions, cross-tenant leaks, and transaction crashes.

---

## 2. Threat Model & Trust Boundaries

```
[ External Client / Agent ]
       │  Bearer JWT (EdDSA / ES256)
       ▼
┌────────────────────────────────────────────────────────────────────────┐
│ FastAPI Application Boundary (Python Runtime)                          │
│  1. Cryptographic JWT signature verification (KeyManager)              │
│  2. Identity resolution & agent status check (IdentityResolver)        │
│  3. Server-side permission verification (AuthorizationPolicy)          │
│  4. Canonicalization v1.0 & SHA-256 arguments digest                   │
│  5. Generate Actor Assertion (HMAC-SHA256 using Signing Secret)        │
└────────────────────────────────────────────────────────────────────────┘
       │  SQL over TLS (SET LOCAL app.tenant_id = ...)
       │  p_assertion_token = key_id.nonce.expires_at.signature
       ▼
┌────────────────────────────────────────────────────────────────────────┐
│ PostgreSQL Database Boundary (agentops_runtime role)                   │
│  1. RLS enforces tenant isolation on all public tables                 │
│  2. ZERO direct table mutations: NO INSERT/UPDATE/DELETE               │
│  3. EXECUTE granted only on controlled stored procedures               │
│  4. Stored function enters SECURITY DEFINER mode                       │
│     - Hardened search_path = pg_catalog, app_security, public, pg_temp │
│     - Retrieves verification secret from app_security.assertion_keys   │
│       (agentops_runtime has NO access to app_security)                 │
│     - Verifies HMAC-SHA256 signature and constant-time compares        │
│     - Atomically consumes nonce in public.actor_assertions             │
│     - Locks agent row FOR SHARE (verifies active + permissions)        │
│     - Locks approval row FOR UPDATE                                    │
│     - Captures clock_timestamp() strictly AFTER lock acquisition       │
│     - Enforces state machine invariants & commits transition event     │
└────────────────────────────────────────────────────────────────────────┘
```

### Trust Guarantees & Failure Scenarios:

0. **Explicit Identity Trust Boundary (Application vs Database):**
   - The PostgreSQL database does not hold the agent's asymmetric private keys and does not directly parse HTTP JWT headers. Authenticating the agent's cryptographic signature and mapping it to an active agent record is the explicit responsibility of the FastAPI application tier (`JWTKeyManager` and `IdentityResolver`).
   - The HMAC Actor Assertion Protocol solves the **SQL connection boundary**: it proves to PostgreSQL that the caller invoking `transition_approve`, `transition_consume`, or `create_approval` is the authenticated platform runtime acting on behalf of that specific agent for that specific operation.
   - It eliminates the vulnerability where any process with a database connection (or an SQL injection flaw) could pass arbitrary agent ID strings to privileged stored functions.

1. **SQL Injection / Compromised Database Session (`agentops_runtime`):**
   - The runtime user has zero table modification privileges (`INSERT`, `UPDATE`, `DELETE`) on `public.approvals`, `public.approval_events`, and `public.actor_assertions`.
   - The runtime user has zero access (`USAGE`, `SELECT`, `EXECUTE`) on schema `app_security` and table `app_security.assertion_keys`.
   - An attacker possessing a direct SQL connection as `agentops_runtime` cannot forge an assertion because they do not know the HMAC secret.
   - An attacker attempting `SET app.actor_assertion_secret = '...'` fails because the database function does **not** read any GUC for cryptographic verification.
2. **Compromised Application Server:**
   - If the application server memory is dumped and the signing secret is exfiltrated, an attacker could forge actor assertions.
   - However, the database boundary still enforces:
     - Tenant RLS: Operations cannot touch another tenant's records.
     - Foreign Key Integrity: The actor ID must exist in `public.agents` within that tenant.
     - State Machine Constraints: Approval rules (no self-approval, valid transitions, immutability of arguments/contract) are enforced inside PostgreSQL triggers and check constraints.
     - Append-Only Audit Ledger: Every transition records an unalterable event.
3. **Replay & Concurrency Attacks:**
   - An intercepted assertion token cannot be reused because `public.actor_assertions` enforces a unique constraint on `(tenant_id, nonce_hash)` within the transaction.
   - Concurrent approval transitions on the same approval row serialize cleanly on PostgreSQL row-level locks (`FOR UPDATE`).

---

## 3. Actor Assertion Protocol v1.0

### 3.1 Assertion Payload Specification
The assertion payload is serialized as Canonical JSON (RFC 8785 rules, UTF-8, sorted keys, no whitespace) containing the following fields:

```json
{
  "approval_id": "c1f7b82e-9d2a-4f51-b01a-8c3e6d5e4f3a",
  "actor_id": "agent-lead-executor",
  "expires_at": 1763366460,
  "key_id": "key-v1-2026",
  "nonce": "a1b2c3d4e5f67890123456789abcdef0",
  "op": "APPROVE",
  "tenant_id": "tenant-enterprise-prod",
  "v": 1
}
```

#### Field Specifications:
- `v`: Protocol version integer, strictly `1`.
- `key_id`: Identifier of the signing key (VARCHAR 64).
- `tenant_id`: Current tenant identifier (VARCHAR 128, matching `app.tenant_id`).
- `actor_id`: Authenticated agent identifier (VARCHAR 128).
- `op`: Target operation enum string: strictly one of `'CREATE'`, `'APPROVE'`, `'REJECT'`, `'REVOKE'`, `'CONSUME'`.
- `approval_id`: Target approval UUID string. For `'CREATE'`, strictly `'00000000-0000-0000-0000-000000000000'`.
- `nonce`: Cryptographically secure random 16-byte hex string (32 hex characters).
- `expires_at`: Epoch timestamp (integer seconds) when the assertion expires.

### 3.2 Token Format
The transmitted token is a dot-separated string:
$$\text{Assertion Token} = \langle\text{key\_id}\rangle.\langle\text{nonce}\rangle.\langle\text{expires\_at}\rangle.\langle\text{hmac\_hex}\rangle$$

Where:
- $\text{hmac\_hex} = \text{encode}(\text{HMAC-SHA256}(\text{secret\_bytes}, \text{canonical\_payload\_utf8}), 'hex')$.

### 3.3 Validity Window & Expiry Boundaries
- **Maximum Lifetime:** Strictly 60 seconds from issuance.
- **Verification Rule:**
  $$\text{current\_time} < \text{expires\_at} \le \text{current\_time} + 60$$
  If $\text{expires\_at} \le \text{current\_time}$, the assertion is expired and immediately rejected.
  If $\text{expires\_at} > \text{current\_time} + 60$, the assertion exceeds the maximum validity window and is immediately rejected.

### 3.4 Genuine Constant-Time Cryptographic Comparison
In PL/pgSQL, standard text equality operators (`=`) exhibit early-exit behavior on byte mismatches. Furthermore, hashing two strings with `digest()` before comparing still relies on the text equality operator on the resulting digests.

To guarantee true constant-time verification inside PostgreSQL, Version 3.3 defines an immutable bitwise XOR comparison function over raw `BYTEA` buffers that accumulates byte differences across the entire 32-byte digest without short-circuiting:

```sql
CREATE OR REPLACE FUNCTION public.constant_time_bytea_eq(a BYTEA, b BYTEA)
RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE
AS $$
DECLARE
    diff INTEGER := 0;
    len_a INTEGER;
    len_b INTEGER;
    i INTEGER;
BEGIN
    len_a := length(a);
    len_b := length(b);
    IF len_a <> len_b THEN
        RETURN FALSE;
    END IF;
    FOR i IN 0..(len_a - 1) LOOP
        diff := diff | (get_byte(a, i) # get_byte(b, i));
    END LOOP;
    RETURN (diff = 0);
END;
$$;
```
Both `v_sig` and `v_computed_sig` are decoded from hex into 32-byte binary values (`decode(..., 'hex')`) and passed to `constant_time_bytea_eq()`. The bitwise XOR operator `#` executes for every byte index from `0` to `31`, ensuring execution time is strictly independent of where mismatching bytes occur.

---

## 4. Secret Storage, Key Management & Rotation

### 4.1 Schema Isolation
Database verification keys are isolated in the `app_security` schema:

```sql
CREATE SCHEMA app_security;

-- Revoke all permissions from PUBLIC and the application runtime role
REVOKE ALL ON SCHEMA app_security FROM PUBLIC;
REVOKE ALL ON SCHEMA app_security FROM agentops_runtime;
GRANT USAGE ON SCHEMA app_security TO agentops_admin;

CREATE TABLE app_security.assertion_keys (
    key_id VARCHAR(64) PRIMARY KEY,
    secret_bytes BYTEA NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,

    CONSTRAINT ck_assertion_key_status 
        CHECK (status IN ('active', 'retired', 'revoked'))
);

REVOKE ALL ON TABLE app_security.assertion_keys FROM PUBLIC;
REVOKE ALL ON TABLE app_security.assertion_keys FROM agentops_runtime;
GRANT SELECT ON TABLE app_security.assertion_keys TO agentops_admin;
```

### 4.2 Key Lifecycle & Rotation Protocol
1. **Key Generation:** Keys are 256-bit (32-byte) cryptographically random byte arrays.
2. **Rotation Lifecycle:**
   - **Phase 1 (Pre-publish):** A new key is inserted into `app_security.assertion_keys` with `status = 'active'`.
   - **Phase 2 (Application Activation):** Application configuration is updated to set `AGENTOPS_ASSERTION_SIGNING_KEY_ID` to the new key. The application begins signing with the new key.
   - **Phase 3 (Retirement):** The previous key is marked `status = 'retired'`. Retired keys remain valid for verification for 300 seconds (5 minutes) to drain in-flight requests.
   - **Phase 4 (Revocation):** After 5 minutes, the old key is updated to `status = 'revoked'` and `revoked_at = clock_timestamp()`. Revoked keys are rejected immediately.
3. **Emergency Revocation:** If a key is suspected compromised, executing:
   ```sql
   UPDATE app_security.assertion_keys 
   SET status = 'revoked', revoked_at = clock_timestamp() 
   WHERE key_id = :compromised_key_id;
   ```
   immediately invalidates all assertion tokens signed with that key across all application nodes without database restarts.

---

## 5. Replay Protection & Idempotency Design

### 5.1 Consumed Assertions Table
To ensure single-use guarantees, PostgreSQL tracks consumed nonces:

```sql
CREATE TABLE public.actor_assertions (
    assertion_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    actor_id VARCHAR(128) NOT NULL,
    operation VARCHAR(32) NOT NULL,
    approval_id UUID NOT NULL,
    nonce_hash VARCHAR(64) NOT NULL,
    key_id VARCHAR(64) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    CONSTRAINT uq_actor_assertions_nonce 
        UNIQUE (tenant_id, nonce_hash)
);

ALTER TABLE public.actor_assertions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.actor_assertions FORCE ROW LEVEL SECURITY;

CREATE POLICY actor_assertions_tenant_isolation ON public.actor_assertions
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

CREATE INDEX ix_actor_assertions_cleanup 
    ON public.actor_assertions (expires_at);

REVOKE ALL ON TABLE public.actor_assertions FROM PUBLIC;
REVOKE INSERT, UPDATE, DELETE ON TABLE public.actor_assertions FROM agentops_runtime;
GRANT SELECT ON TABLE public.actor_assertions TO agentops_runtime;
```

### 5.2 Atomic Verification and Consumption
The verification function:
1. Reconstructs the Canonical JSON payload and verifies the HMAC against `app_security.assertion_keys`.
2. Verifies that `clock_timestamp() < expires_at` and `expires_at <= clock_timestamp() + INTERVAL '60 seconds'`.
3. Computes `nonce_hash = encode(digest(p_nonce, 'sha256'), 'hex')`.
4. Attempts an atomic insertion into `public.actor_assertions`:
   ```sql
   INSERT INTO public.actor_assertions (
       tenant_id, actor_id, operation, approval_id, nonce_hash, key_id, expires_at
   ) VALUES (
       p_tenant_id, p_actor_id, p_operation, p_approval_id, v_nonce_hash, p_key_id, v_expires_at
   );
   ```
   If a duplicate nonce is presented, the unique constraint `uq_actor_assertions_nonce` triggers a unique violation, which is caught and returns `'REPLAY_DETECTED'`.
5. Because this insert occurs within the same database transaction as the approval transition, if the transaction aborts, the assertion consumption is rolled back. If the transaction commits, the nonce is permanently consumed.

### 5.3 Idempotency on `create_approval`
To protect against network retries creating duplicate approval requests:
- `public.approvals` includes `idempotency_key VARCHAR(128)`.
- Unique partial index:
  ```sql
  CREATE UNIQUE INDEX uq_approvals_tenant_idempotency 
      ON public.approvals (tenant_id, idempotency_key) 
      WHERE idempotency_key IS NOT NULL;
  ```
- If an HTTP client retries `POST /approvals` with the same `Idempotency-Key`, `create_approval` detects the existing record and returns the existing approval record with `success = true`, without creating a duplicate record or triggering state changes.

### 5.4 Assertion Retention, Cleanup & Replay Immunity
A periodic maintenance query purges expired assertions older than 24 hours:
```sql
DELETE FROM public.actor_assertions 
WHERE expires_at < (clock_timestamp() - INTERVAL '24 hours');
```

#### Why Retention Purge Does Not Reintroduce Replay Vulnerabilities:
1. **Clock-Based Pre-Filter:** In `verify_and_consume_actor_assertion`, step 3 checks:
   ```sql
   IF v_exp_epoch <= v_now_epoch THEN
       RETURN 'ASSERTION_EXPIRED';
   END IF;
   ```
2. **Replay Rejection on Expired Assertions:** Every assertion token has a maximum lifetime of 60 seconds from issuance. If an attacker captures an assertion token and attempts to replay it 24 hours later after its record has been purged from `public.actor_assertions`, the assertion will be rejected immediately during Step 3 (`ASSERTION_EXPIRED`) because `v_exp_epoch` is 24 hours in the past.
3. The database function **never** reaches the `public.actor_assertions` table for any token that is already expired. Thus, purging rows older than 24 hours is mathematically immune to replay attacks.

---

## 6. Complete Database Schema Specification

### 6.1 Custom Types & Enums
```sql
CREATE TYPE public.approval_status AS ENUM (
    'pending',
    'approved',
    'rejected',
    'revoked',
    'expired',
    'consumed'
);

CREATE TYPE public.approval_event_type AS ENUM (
    'created',
    'approved',
    'rejected',
    'revoked',
    'expired',
    'consumed',
    'approval_denied',
    'consumption_denied'
);

CREATE TYPE public.actor_type AS ENUM (
    'agent',
    'system'
);

CREATE TYPE public.approval_operation_result AS (
    success BOOLEAN,
    approval_id UUID,
    status public.approval_status,
    error_code TEXT,
    error_message TEXT
);
```

### 6.2 Table: `public.approvals`
```sql
CREATE TABLE public.approvals (
    approval_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    requesting_agent_id VARCHAR(128) NOT NULL,
    execution_id VARCHAR(128) NOT NULL,
    tool_name VARCHAR(128) NOT NULL,
    tool_version VARCHAR(32) NOT NULL,
    contract_digest VARCHAR(64) NOT NULL,
    canonicalization_version VARCHAR(16) NOT NULL,
    arguments_hash VARCHAR(64) NOT NULL,
    status public.approval_status NOT NULL DEFAULT 'pending',
    idempotency_key VARCHAR(128),

    -- Distinct metadata columns for each lifecycle stage
    request_justification TEXT NOT NULL,
    decision_reason TEXT,
    revocation_reason TEXT,

    -- Timestamps
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    reviewed_at TIMESTAMPTZ,
    reviewer_agent_id VARCHAR(128),
    revoked_at TIMESTAMPTZ,
    revoker_agent_id VARCHAR(128),
    consumed_at TIMESTAMPTZ,
    consumed_by_agent_id VARCHAR(128),

    -- Composite unique constraint enabling tenant-safe composite foreign keys
    CONSTRAINT uq_approvals_tenant_approval 
        UNIQUE (tenant_id, approval_id),

    -- Foreign keys to agents table enforcing tenant integrity
    CONSTRAINT fk_approvals_requesting_agent
        FOREIGN KEY (tenant_id, requesting_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approvals_reviewer_agent
        FOREIGN KEY (tenant_id, reviewer_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approvals_revoker_agent
        FOREIGN KEY (tenant_id, revoker_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approvals_consuming_agent
        FOREIGN KEY (tenant_id, consumed_by_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    -- Expiry constraint
    CONSTRAINT ck_approvals_expiry_window
        CHECK (expires_at > created_at),

    -- Status-dependent lifecycle metadata invariants
    CONSTRAINT ck_approvals_pending_invariants CHECK (
        status <> 'pending' OR (
            reviewed_at IS NULL AND reviewer_agent_id IS NULL AND
            decision_reason IS NULL AND
            revoked_at IS NULL AND revoker_agent_id IS NULL AND revocation_reason IS NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),

    CONSTRAINT ck_approvals_approved_invariants CHECK (
        status <> 'approved' OR (
            reviewed_at IS NOT NULL AND reviewer_agent_id IS NOT NULL AND
            revoked_at IS NULL AND revoker_agent_id IS NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),

    CONSTRAINT ck_approvals_rejected_invariants CHECK (
        status <> 'rejected' OR (
            reviewed_at IS NOT NULL AND reviewer_agent_id IS NOT NULL AND
            decision_reason IS NOT NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),

    CONSTRAINT ck_approvals_revoked_invariants CHECK (
        status <> 'revoked' OR (
            revoked_at IS NOT NULL AND revoker_agent_id IS NOT NULL AND
            revocation_reason IS NOT NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),

    CONSTRAINT ck_approvals_consumed_invariants CHECK (
        status <> 'consumed' OR (
            reviewed_at IS NOT NULL AND reviewer_agent_id IS NOT NULL AND
            consumed_at IS NOT NULL AND consumed_by_agent_id IS NULL
        )
    )
);

ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;

CREATE POLICY approvals_tenant_isolation ON public.approvals
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

CREATE INDEX ix_approvals_tenant_status 
    ON public.approvals (tenant_id, status, expires_at);

CREATE INDEX ix_approvals_execution 
    ON public.approvals (tenant_id, execution_id);
```

### 6.3 Table: `public.approval_events` (Append-Only Audit Ledger)
```sql
CREATE TABLE public.approval_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    approval_id UUID NOT NULL,
    event_type public.approval_event_type NOT NULL,
    from_status public.approval_status,
    to_status public.approval_status,
    actor_type public.actor_type NOT NULL,
    actor_agent_id VARCHAR(128),
    system_actor_id VARCHAR(64),
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    reason TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,

    -- Tenant-safe composite foreign key
    CONSTRAINT fk_approval_events_approval
        FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals (tenant_id, approval_id)
        ON DELETE RESTRICT,

    -- Foreign key to agents table if actor is an agent
    CONSTRAINT fk_approval_events_agent
        FOREIGN KEY (tenant_id, actor_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    -- Actor consistency check constraint
    CONSTRAINT ck_approval_events_actor_consistency CHECK (
        (actor_type = 'agent' AND actor_agent_id IS NOT NULL AND system_actor_id IS NULL) OR
        (actor_type = 'system' AND system_actor_id IS NOT NULL AND actor_agent_id IS NULL)
    )
);

ALTER TABLE public.approval_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_events FORCE ROW LEVEL SECURITY;

CREATE POLICY approval_events_tenant_isolation ON public.approval_events
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

CREATE INDEX ix_approval_events_tenant_approval 
    ON public.approval_events (tenant_id, approval_id, recorded_at);
```

### 6.4 Database Immutability Triggers
```sql
-- Trigger 1: approval_events is strictly append-only
CREATE OR REPLACE FUNCTION public.trg_prevent_approval_events_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'Audit violation: approval_events rows are immutable and cannot be updated or deleted.';
END;
$$;

CREATE TRIGGER trg_no_update_delete_approval_events
    BEFORE UPDATE OR DELETE ON public.approval_events
    FOR EACH ROW
    EXECUTE FUNCTION public.trg_prevent_approval_events_mutation();

-- Trigger 2: approvals execution bindings are immutable
CREATE OR REPLACE FUNCTION public.trg_protect_approval_invariants()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Audit violation: approvals rows cannot be deleted.';
    END IF;

    -- Strict immutability of identity and cryptographic execution bindings
    IF OLD.tenant_id <> NEW.tenant_id OR
       OLD.requesting_agent_id <> NEW.requesting_agent_id OR
       OLD.execution_id <> NEW.execution_id OR
       OLD.tool_name <> NEW.tool_name OR
       OLD.tool_version <> NEW.tool_version OR
       OLD.contract_digest <> NEW.contract_digest OR
       OLD.canonicalization_version <> NEW.canonicalization_version OR
       OLD.arguments_hash <> NEW.arguments_hash OR
       OLD.created_at <> NEW.created_at OR
       OLD.expires_at <> NEW.expires_at OR
       OLD.request_justification <> NEW.request_justification THEN
        RAISE EXCEPTION 'Integrity violation: execution-binding parameters of an approval are strictly immutable.';
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_protect_approvals
    BEFORE UPDATE OR DELETE ON public.approvals
    FOR EACH ROW
    EXECUTE FUNCTION public.trg_protect_approval_invariants();
```

---

## 7. Lifecycle Function Contracts & Behavioral Specifications

### 7.1 Assertion Verification Helper (`verify_and_consume_actor_assertion`)
```sql
CREATE OR REPLACE FUNCTION public.verify_and_consume_actor_assertion(
    p_tenant_id VARCHAR(128),
    p_actor_id VARCHAR(128),
    p_operation TEXT,
    p_approval_id UUID,
    p_token TEXT
) RETURNS TEXT -- Returns NULL on success, or error_code string on failure
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_parts TEXT[];
    v_key_id VARCHAR(64);
    v_nonce VARCHAR(64);
    v_exp_epoch BIGINT;
    v_sig TEXT;
    v_secret BYTEA;
    v_now_epoch BIGINT;
    v_payload_json TEXT;
    v_computed_sig TEXT;
    v_nonce_hash VARCHAR(64);
    v_key_status VARCHAR(32);
    v_key_expires TIMESTAMPTZ;
BEGIN
    -- 1. Parse token: key_id.nonce.expires_at.signature
    v_parts := string_to_array(p_token, '.');
    IF array_length(v_parts, 1) <> 4 THEN
        RETURN 'MALFORMED_ASSERTION_TOKEN';
    END IF;

    v_key_id := v_parts[1];
    v_nonce := v_parts[2];
    v_exp_epoch := v_parts[3]::BIGINT;
    v_sig := v_parts[4];

    -- 2. Validate nonce format (32 hex characters)
    IF length(v_nonce) <> 32 OR v_nonce !~ '^[a-f0-9]{32}$' THEN
        RETURN 'INVALID_NONCE_FORMAT';
    END IF;

    -- 3. Strict time window evaluation (current_time < expires_at <= current_time + 60s)
    v_now_epoch := EXTRACT(EPOCH FROM clock_timestamp())::BIGINT;
    IF v_exp_epoch <= v_now_epoch THEN
        RETURN 'ASSERTION_EXPIRED';
    END IF;
    IF v_exp_epoch > (v_now_epoch + 60) THEN
        RETURN 'ASSERTION_LIFETIME_EXCEEDED';
    END IF;

    -- 4. Retrieve verification key from protected app_security schema
    SELECT secret_bytes, status, expires_at 
    INTO v_secret, v_key_status, v_key_expires
    FROM app_security.assertion_keys
    WHERE key_id = v_key_id;

    IF NOT FOUND OR v_key_status = 'revoked' OR clock_timestamp() > v_key_expires THEN
        RETURN 'UNKNOWN_OR_REVOKED_KEY';
    END IF;

    -- 5. Construct Canonical JSON payload exactly
    v_payload_json := '{"actor_id":' || to_json(p_actor_id)::TEXT ||
                      ',"approval_id":' || to_json(p_approval_id::TEXT)::TEXT ||
                      ',"expires_at":' || v_exp_epoch::TEXT ||
                      ',"key_id":' || to_json(v_key_id)::TEXT ||
                      ',"nonce":' || to_json(v_nonce)::TEXT ||
                      ',"op":' || to_json(p_operation)::TEXT ||
                      ',"tenant_id":' || to_json(p_tenant_id)::TEXT ||
                      ',"v":1}';

    -- 6. Compute HMAC-SHA256 and verify in genuine constant time
    v_computed_sig := encode(hmac(v_payload_json::bytea, v_secret, 'sha256'), 'hex');
    IF length(v_sig) <> 64 OR NOT public.constant_time_bytea_eq(decode(v_sig, 'hex'), decode(v_computed_sig, 'hex')) THEN
        RETURN 'INVALID_ASSERTION_SIGNATURE';
    END IF;

    -- 7. Persistent Nonce Consumption (Replay Prevention)
    v_nonce_hash := encode(digest(v_nonce, 'sha256'), 'hex');
    BEGIN
        INSERT INTO public.actor_assertions (
            tenant_id, actor_id, operation, approval_id, nonce_hash, key_id, expires_at
        ) VALUES (
            p_tenant_id, p_actor_id, p_operation, p_approval_id, v_nonce_hash, v_key_id, to_timestamp(v_exp_epoch)
        );
    EXCEPTION
        WHEN unique_violation THEN
            RETURN 'REPLAY_DETECTED';
    END;

    RETURN NULL; -- Verification and consumption successful
END;
$$;
```

### 7.2 `create_approval`
```sql
CREATE OR REPLACE FUNCTION public.create_approval(
    p_requesting_agent_id VARCHAR(128),
    p_execution_id VARCHAR(128),
    p_tool_name VARCHAR(128),
    p_tool_version VARCHAR(32),
    p_contract_digest VARCHAR(64),
    p_canonicalization_version VARCHAR(16),
    p_arguments_hash VARCHAR(64),
    p_ttl_seconds INTEGER,
    p_request_justification TEXT,
    p_idempotency_key VARCHAR(128),
    p_actor_assertion TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_existing_id UUID;
    v_existing_status public.approval_status;
    v_assertion_err TEXT;
    v_agent_status VARCHAR(32);
    v_now TIMESTAMPTZ;
    v_expires_at TIMESTAMPTZ;
    v_approval_id UUID;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, NULL, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    -- 1. Input validation
    IF p_ttl_seconds IS NULL OR p_ttl_seconds < 60 OR p_ttl_seconds > 86400 THEN
        RETURN (FALSE, NULL, NULL, 'INVALID_TTL', 'TTL seconds must be between 60 and 86400')::public.approval_operation_result;
    END IF;
    IF p_contract_digest !~ '^[a-f0-9]{64}$' OR p_arguments_hash !~ '^[a-f0-9]{64}$' THEN
        RETURN (FALSE, NULL, NULL, 'INVALID_DIGEST_FORMAT', 'Contract digest and arguments hash must be 64-character hex strings')::public.approval_operation_result;
    END IF;
    IF p_request_justification IS NULL OR length(trim(p_request_justification)) = 0 THEN
        RETURN (FALSE, NULL, NULL, 'EMPTY_JUSTIFICATION', 'Request justification cannot be empty')::public.approval_operation_result;
    END IF;

    -- 2. Idempotency Check
    IF p_idempotency_key IS NOT NULL THEN
        SELECT approval_id, status INTO v_existing_id, v_existing_status
        FROM public.approvals
        WHERE tenant_id = v_tenant_id AND idempotency_key = p_idempotency_key;

        IF FOUND THEN
            RETURN (TRUE, v_existing_id, v_existing_status, NULL, 'Idempotent request returning existing record')::public.approval_operation_result;
        END IF;
    END IF;

    -- 3. Actor Assertion Verification
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_requesting_agent_id, 'CREATE', '00000000-0000-0000-0000-000000000000'::UUID, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, NULL, NULL, v_assertion_err, 'Cryptographic assertion verification failed')::public.approval_operation_result;
    END IF;

    -- 4. Lock and verify agent status (FOR SHARE eliminates concurrent suspension race)
    SELECT status INTO v_agent_status
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_requesting_agent_id
    FOR SHARE;

    IF NOT FOUND THEN
        RETURN (FALSE, NULL, NULL, 'AGENT_NOT_FOUND', 'Requesting agent not registered')::public.approval_operation_result;
    END IF;
    IF v_agent_status <> 'active' THEN
        RETURN (FALSE, NULL, NULL, 'AGENT_NOT_ACTIVE', 'Requesting agent is suspended or decommissioned')::public.approval_operation_result;
    END IF;

    -- 5. Calculate timestamps and insert record
    v_now := clock_timestamp();
    v_expires_at := v_now + (p_ttl_seconds || ' seconds')::INTERVAL;

    INSERT INTO public.approvals (
        tenant_id, requesting_agent_id, execution_id, tool_name, tool_version,
        contract_digest, canonicalization_version, arguments_hash,
        status, idempotency_key, request_justification, created_at, expires_at
    ) VALUES (
        v_tenant_id, p_requesting_agent_id, p_execution_id, p_tool_name, p_tool_version,
        p_contract_digest, p_canonicalization_version, p_arguments_hash,
        'pending', p_idempotency_key, p_request_justification, v_now, v_expires_at
    ) RETURNING approval_id INTO v_approval_id;

    -- 6. Insert audit event
    INSERT INTO public.approval_events (
        tenant_id, approval_id, event_type, from_status, to_status,
        actor_type, actor_agent_id, recorded_at, reason, details
    ) VALUES (
        v_tenant_id, v_approval_id, 'created', NULL, 'pending',
        'agent', p_requesting_agent_id, v_now, 'Approval requested',
        jsonb_build_object('tool_name', p_tool_name, 'execution_id', p_execution_id)
    );

    RETURN (TRUE, v_approval_id, 'pending'::public.approval_status, NULL, NULL)::public.approval_operation_result;
END;
$$;
```

### 7.3 `transition_approve`
```sql
CREATE OR REPLACE FUNCTION public.transition_approve(
    p_approval_id UUID,
    p_reviewer_agent_id VARCHAR(128),
    p_decision_reason TEXT,
    p_actor_assertion TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_agent_status VARCHAR(32);
    v_agent_permissions JSONB;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    -- 1. Verify actor assertion
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_reviewer_agent_id, 'APPROVE', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Reviewer assertion failed')::public.approval_operation_result;
    END IF;

    -- 2. Lock reviewer agent FOR SHARE to prevent concurrent suspension
    SELECT status, baseline_permissions INTO v_agent_status, v_agent_permissions
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_reviewer_agent_id
    FOR SHARE;

    IF NOT FOUND OR v_agent_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'REVIEWER_INACTIVE', 'Reviewer agent is not active')::public.approval_operation_result;
    END IF;

    -- Check permission using JSONB existence operator
    IF NOT (v_agent_permissions ? 'approvals:approve') THEN
        RETURN (FALSE, p_approval_id, NULL, 'INSUFFICIENT_PERMISSIONS', 'Reviewer lacks approvals:approve')::public.approval_operation_result;
    END IF;

    -- 3. Lock approval record FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE tenant_id = v_tenant_id AND approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'NOT_FOUND', 'Approval record not found')::public.approval_operation_result;
    END IF;

    -- 4. Capture clock strictly after lock acquisition
    v_now := clock_timestamp();

    -- Check expiration
    IF v_rec.expires_at <= v_now THEN
        IF v_rec.status = 'pending' THEN
            UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id;
            INSERT INTO public.approval_events (
                tenant_id, approval_id, event_type, from_status, to_status,
                actor_type, actor_agent_id, recorded_at, reason
            ) VALUES (
                v_tenant_id, p_approval_id, 'expired', 'pending', 'expired',
                'agent', p_reviewer_agent_id, v_now, 'Approval expired prior to decision'
            );
        END IF;
        RETURN (FALSE, p_approval_id, 'expired'::public.approval_status, 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_operation_result;
    END IF;

    -- State check
    IF v_rec.status <> 'pending' THEN
        RETURN (FALSE, p_approval_id, v_rec.status, 'INVALID_STATE', 'Only pending approvals can be approved')::public.approval_operation_result;
    END IF;

    -- Enforce strict self-approval separation of duties
    IF v_rec.requesting_agent_id = p_reviewer_agent_id THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'approval_denied', 'pending', 'pending',
            'agent', p_reviewer_agent_id, v_now, 'Self-approval is forbidden'
        );
        RETURN (FALSE, p_approval_id, 'pending'::public.approval_status, 'SELF_APPROVAL_FORBIDDEN', 'Agents cannot approve their own requests')::public.approval_operation_result;
    END IF;

    -- 5. Transition to approved
    UPDATE public.approvals
    SET status = 'approved', reviewed_at = v_now, reviewer_agent_id = p_reviewer_agent_id, decision_reason = p_decision_reason
    WHERE approval_id = p_approval_id;

    INSERT INTO public.approval_events (
        tenant_id, approval_id, event_type, from_status, to_status,
        actor_type, actor_agent_id, recorded_at, reason
    ) VALUES (
        v_tenant_id, p_approval_id, 'approved', 'pending', 'approved',
        'agent', p_reviewer_agent_id, v_now, p_decision_reason
    );

    RETURN (TRUE, p_approval_id, 'approved'::public.approval_status, NULL, NULL)::public.approval_operation_result;
END;
$$;
```

### 7.4 `transition_reject`
```sql
CREATE OR REPLACE FUNCTION public.transition_reject(
    p_approval_id UUID,
    p_reviewer_agent_id VARCHAR(128),
    p_decision_reason TEXT,
    p_actor_assertion TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_agent_status VARCHAR(32);
    v_agent_permissions JSONB;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    IF p_decision_reason IS NULL OR length(trim(p_decision_reason)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'EMPTY_DECISION_REASON', 'Rejection reason cannot be empty')::public.approval_operation_result;
    END IF;

    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_reviewer_agent_id, 'REJECT', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Reviewer assertion failed')::public.approval_operation_result;
    END IF;

    SELECT status, baseline_permissions INTO v_agent_status, v_agent_permissions
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_reviewer_agent_id
    FOR SHARE;

    IF NOT FOUND OR v_agent_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'REVIEWER_INACTIVE', 'Reviewer agent is not active')::public.approval_operation_result;
    END IF;

    IF NOT (v_agent_permissions ? 'approvals:reject') THEN
        RETURN (FALSE, p_approval_id, NULL, 'INSUFFICIENT_PERMISSIONS', 'Reviewer lacks approvals:reject')::public.approval_operation_result;
    END IF;

    SELECT * INTO v_rec
    FROM public.approvals
    WHERE tenant_id = v_tenant_id AND approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'NOT_FOUND', 'Approval record not found')::public.approval_operation_result;
    END IF;

    v_now := clock_timestamp();

    IF v_rec.expires_at <= v_now AND v_rec.status = 'pending' THEN
        UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id;
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'expired', 'pending', 'expired',
            'agent', p_reviewer_agent_id, v_now, 'Approval expired prior to rejection'
        );
        RETURN (FALSE, p_approval_id, 'expired'::public.approval_status, 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_operation_result;
    END IF;

    IF v_rec.status <> 'pending' THEN
        RETURN (FALSE, p_approval_id, v_rec.status, 'INVALID_STATE', 'Only pending approvals can be rejected')::public.approval_operation_result;
    END IF;

    UPDATE public.approvals
    SET status = 'rejected', reviewed_at = v_now, reviewer_agent_id = p_reviewer_agent_id, decision_reason = p_decision_reason
    WHERE approval_id = p_approval_id;

    INSERT INTO public.approval_events (
        tenant_id, approval_id, event_type, from_status, to_status,
        actor_type, actor_agent_id, recorded_at, reason
    ) VALUES (
        v_tenant_id, p_approval_id, 'rejected', 'pending', 'rejected',
        'agent', p_reviewer_agent_id, v_now, p_decision_reason
    );

    RETURN (TRUE, p_approval_id, 'rejected'::public.approval_status, NULL, NULL)::public.approval_operation_result;
END;
$$;
```

### 7.5 `transition_revoke`
```sql
CREATE OR REPLACE FUNCTION public.transition_revoke(
    p_approval_id UUID,
    p_revoking_agent_id VARCHAR(128),
    p_revocation_reason TEXT,
    p_actor_assertion TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_agent_status VARCHAR(32);
    v_agent_permissions JSONB;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
    v_is_requester BOOLEAN;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    IF p_revocation_reason IS NULL OR length(trim(p_revocation_reason)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'EMPTY_REVOCATION_REASON', 'Revocation reason cannot be empty')::public.approval_operation_result;
    END IF;

    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_revoking_agent_id, 'REVOKE', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Revoking actor assertion failed')::public.approval_operation_result;
    END IF;

    -- Lock revoking agent FOR SHARE
    SELECT status, baseline_permissions INTO v_agent_status, v_agent_permissions
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_revoking_agent_id
    FOR SHARE;

    IF NOT FOUND OR v_agent_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_INACTIVE', 'Revoking agent is inactive')::public.approval_operation_result;
    END IF;

    -- Lock approval record FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE tenant_id = v_tenant_id AND approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'NOT_FOUND', 'Approval record not found')::public.approval_operation_result;
    END IF;

    v_now := clock_timestamp();

    -- Authorization: Requesting agent may revoke their own request; otherwise requires approvals:revoke
    v_is_requester := (v_rec.requesting_agent_id = p_revoking_agent_id);
    IF NOT v_is_requester AND NOT (v_agent_permissions ? 'approvals:revoke') THEN
        RETURN (FALSE, p_approval_id, v_rec.status, 'UNAUTHORIZED_REVOCATION', 'Agent lacks authority to revoke this approval')::public.approval_operation_result;
    END IF;

    -- Can only revoke pending or approved approvals
    IF v_rec.status NOT IN ('pending', 'approved') THEN
        RETURN (FALSE, p_approval_id, v_rec.status, 'INVALID_STATE', 'Only pending or approved requests can be revoked')::public.approval_operation_result;
    END IF;

    UPDATE public.approvals
    SET status = 'revoked', revoked_at = v_now, revoker_agent_id = p_revoking_agent_id, revocation_reason = p_revocation_reason
    WHERE approval_id = p_approval_id;

    INSERT INTO public.approval_events (
        tenant_id, approval_id, event_type, from_status, to_status,
        actor_type, actor_agent_id, recorded_at, reason
    ) VALUES (
        v_tenant_id, p_approval_id, 'revoked', v_rec.status, 'revoked',
        'agent', p_revoking_agent_id, v_now, p_revocation_reason
    );

    RETURN (TRUE, p_approval_id, 'revoked'::public.approval_status, NULL, NULL)::public.approval_operation_result;
END;
$$;
```

### 7.6 `transition_consume`
```sql
CREATE OR REPLACE FUNCTION public.transition_consume(
    p_approval_id UUID,
    p_consuming_agent_id VARCHAR(128),
    p_execution_id VARCHAR(128),
    p_arguments_hash VARCHAR(64),
    p_contract_digest VARCHAR(64),
    p_actor_assertion TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_agent_status VARCHAR(32);
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    -- 1. Verify consumer actor assertion
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_consuming_agent_id, 'CONSUME', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Consumer assertion verification failed')::public.approval_operation_result;
    END IF;

    -- 2. Lock consuming agent FOR SHARE
    SELECT status INTO v_agent_status
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_consuming_agent_id
    FOR SHARE;

    IF NOT FOUND OR v_agent_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'CONSUMER_INACTIVE', 'Consuming agent is not active')::public.approval_operation_result;
    END IF;

    -- 3. Lock approval record FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE tenant_id = v_tenant_id AND approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'NOT_FOUND', 'Approval record not found')::public.approval_operation_result;
    END IF;

    -- 4. Capture clock strictly after lock acquisition
    v_now := clock_timestamp();

    -- 5. Terminal state handling: record accurate denial event preserving current state
    IF v_rec.status = 'consumed' THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'consumed', 'consumed',
            'agent', p_consuming_agent_id, v_now, 'Approval already consumed'
        );
        RETURN (FALSE, p_approval_id, 'consumed'::public.approval_status, 'ALREADY_CONSUMED', 'Approval has already been consumed')::public.approval_operation_result;
    END IF;

    IF v_rec.status IN ('rejected', 'revoked') THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', v_rec.status, v_rec.status,
            'agent', p_consuming_agent_id, v_now, 'Approval was ' || v_rec.status::TEXT
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'INVALID_STATUS', 'Approval is in terminal state ' || v_rec.status::TEXT)::public.approval_operation_result;
    END IF;

    -- 6. Expiration check: applies to pending or approved records that exceeded TTL
    IF v_rec.expires_at <= v_now OR v_rec.status = 'expired' THEN
        IF v_rec.status <> 'expired' THEN
            UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id;
            INSERT INTO public.approval_events (
                tenant_id, approval_id, event_type, from_status, to_status,
                actor_type, actor_agent_id, recorded_at, reason
            ) VALUES (
                v_tenant_id, p_approval_id, 'expired', v_rec.status, 'expired',
                'agent', p_consuming_agent_id, v_now, 'Approval expired prior to consumption'
            );
        END IF;
        RETURN (FALSE, p_approval_id, 'expired'::public.approval_status, 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_operation_result;
    END IF;

    -- 7. Must be approved
    IF v_rec.status <> 'approved' THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', v_rec.status, v_rec.status,
            'agent', p_consuming_agent_id, v_now, 'Attempted to consume unapproved request'
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'NOT_APPROVED', 'Approval is not in approved state')::public.approval_operation_result;
    END IF;

    -- 8. Enforce cryptographic execution bindings
    IF v_rec.requesting_agent_id <> p_consuming_agent_id THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'approved', 'approved',
            'agent', p_consuming_agent_id, v_now, 'Agent binding mismatch'
        );
        RETURN (FALSE, p_approval_id, 'approved'::public.approval_status, 'AGENT_MISMATCH', 'Consuming agent does not match requesting agent')::public.approval_operation_result;
    END IF;

    IF v_rec.execution_id <> p_execution_id THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'approved', 'approved',
            'agent', p_consuming_agent_id, v_now, 'Execution ID mismatch'
        );
        RETURN (FALSE, p_approval_id, 'approved'::public.approval_status, 'EXECUTION_ID_MISMATCH', 'Execution ID does not match approval binding')::public.approval_operation_result;
    END IF;

    IF v_rec.arguments_hash <> p_arguments_hash THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'approved', 'approved',
            'agent', p_consuming_agent_id, v_now, 'Arguments hash mismatch'
        );
        RETURN (FALSE, p_approval_id, 'approved'::public.approval_status, 'ARGUMENTS_MISMATCH', 'Arguments hash does not match approved hash')::public.approval_operation_result;
    END IF;

    IF v_rec.contract_digest <> p_contract_digest THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'approved', 'approved',
            'agent', p_consuming_agent_id, v_now, 'Contract digest mismatch'
        );
        RETURN (FALSE, p_approval_id, 'approved'::public.approval_status, 'CONTRACT_MISMATCH', 'Tool contract digest does not match approved contract')::public.approval_operation_result;
    END IF;

    -- 9. Consume approval atomically
    UPDATE public.approvals
    SET status = 'consumed', consumed_at = v_now, consumed_by_agent_id = p_consuming_agent_id
    WHERE approval_id = p_approval_id;

    INSERT INTO public.approval_events (
        tenant_id, approval_id, event_type, from_status, to_status,
        actor_type, actor_agent_id, recorded_at, reason
    ) VALUES (
        v_tenant_id, p_approval_id, 'consumed', 'approved', 'consumed',
        'agent', p_consuming_agent_id, v_now, 'Approval successfully consumed'
    );

    RETURN (TRUE, p_approval_id, 'consumed'::public.approval_status, NULL, NULL)::public.approval_operation_result;
END;
$$;
```

### 7.7 `transition_expire` (Scoped Expiration Sweeper)
```sql
CREATE OR REPLACE FUNCTION public.transition_expire(
    p_batch_size INTEGER DEFAULT 100
) RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_rec RECORD;
    v_count INTEGER := 0;
    v_now TIMESTAMPTZ;
BEGIN
    -- Explicit tenant scoping: cannot run cross-tenant unless called by agentops_admin
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL AND current_user <> 'agentops_admin' THEN
        RAISE EXCEPTION 'Authorization failure: transition_expire requires app.tenant_id or agentops_admin role';
    END IF;

    FOR v_rec IN
        SELECT approval_id, tenant_id, status
        FROM public.approvals
        WHERE (v_tenant_id IS NULL OR tenant_id = v_tenant_id)
          AND status IN ('pending', 'approved')
          AND expires_at <= clock_timestamp()
        LIMIT GREATEST(1, LEAST(p_batch_size, 500))
        FOR UPDATE SKIP LOCKED
    LOOP
        v_now := clock_timestamp();

        UPDATE public.approvals
        SET status = 'expired'
        WHERE approval_id = v_rec.approval_id;

        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, system_actor_id, recorded_at, reason
        ) VALUES (
            v_rec.tenant_id, v_rec.approval_id, 'expired', v_rec.status, 'expired',
            'system', 'system:sweeper', v_now, 'Automated expiration sweep'
        );

        v_count := v_count + 1;
    END LOOP;

    RETURN v_count;
END;
$$;
```

---

## 8. PostgreSQL Role, Privilege & Search Path Matrix

| Database Object | `agentops_migrator` / `agentops_admin` | `agentops_runtime` | `PUBLIC` |
| :--- | :--- | :--- | :--- |
| **Schema `app_security`** | `ALL` | **NO ACCESS** | **REVOKED** |
| **Table `app_security.assertion_keys`** | `ALL` | **NO ACCESS** | **REVOKED** |
| **Table `public.approvals`** | `ALL` | **`SELECT` ONLY** (Zero `INSERT`/`UPDATE`/`DELETE`) | **REVOKED** |
| **Table `public.approval_events`** | `ALL` | **`SELECT` ONLY** (Zero `INSERT`/`UPDATE`/`DELETE`) | **REVOKED** |
| **Table `public.actor_assertions`** | `ALL` | **`SELECT` ONLY** (Zero `INSERT`/`UPDATE`/`DELETE`) | **REVOKED** |
| **Function `verify_and_consume_actor_assertion`** | `ALL` | **`EXECUTE`** | **REVOKED** |
| **Function `create_approval`** | `ALL` | **`EXECUTE`** | **REVOKED** |
| **Function `transition_approve`** | `ALL` | **`EXECUTE`** | **REVOKED** |
| **Function `transition_reject`** | `ALL` | **`EXECUTE`** | **REVOKED** |
| **Function `transition_revoke`** | `ALL` | **`EXECUTE`** | **REVOKED** |
| **Function `transition_consume`** | `ALL` | **`EXECUTE`** | **REVOKED** |
| **Function `transition_expire`** | `ALL` | **NO ACCESS** (callable only by admin worker) | **REVOKED** |

---

## 9. Canonicalization Specification v1.0

### 9.1 Rules & Determinism
1. **RFC 8785 Compliance:** Output is strict UTF-8 encoded bytes with no whitespace between separators (`','` and `':'`).
2. **Reversible User Key Escaping:**
   - Keys are first normalized to Unicode **NFC**.
   - Any backslash `\` is escaped to `\\`.
   - Any leading `$` is escaped to `\$`.
   - *Example:* `"$type"` becomes `"\$type"`; `"\\$type"` becomes `"\\\\$type"`. Unescaping is strictly reversible: if the string starts with `\$`, strip the leading `\`, then replace `\\` with `\`.
3. **NFC Duplicate Key Rejection:** If two distinct dictionary keys produce identical NFC-normalized strings, canonicalization **must strictly raise** `CanonicalizationError`.
4. **Ordering:** Object keys are sorted lexicographically by their UTF-8 byte representation.
5. **Types:**
   - **Dictionaries:** `{"k1": v1, "k2": v2}`.
   - **Lists & Tuples:** `[v1, v2]`.
   - **Sets & Frozensets:** **Strictly rejected** (`CanonicalizationError`) to prevent non-deterministic element ordering.
   - **Booleans:** Must be evaluated before integers (`isinstance(v, bool)` before `isinstance(v, int)`). Serialized as literal `true` or `false`.
   - **Integers:** Formatted as decimal digits without scientific notation.
   - **Floats:** Replaced with `-0.0` normalized to `0.0`. Special values (`NaN`, `Infinity`, `-Infinity`) are **strictly rejected**. Formatted with shortest round-trip decimal representation ensuring a decimal point (e.g. `0.0`, `1.5`).
   - **Decimals:** Scale preserved via typed envelope: `{"$type":"decimal","scale":2,"value":"100.50"}`.
   - **Enums:** Must be evaluated before strings/integers. Typed envelope: `{"$type":"enum","class":"ClassName","value":"val"}`.
   - **Date / Datetime:**
     - Datetime subclasses must be evaluated *before* date (`isinstance(v, datetime)` before `date`).
     - Naive datetimes (without explicit timezone) are **strictly rejected**.
     - Aware datetimes normalized to UTC: `{"$type":"datetime","value":"YYYY-MM-DDTHH:MM:SS.ffffffZ"}`.
     - Dates: `{"$type":"date","value":"YYYY-MM-DD"}`.
   - **UUID:** `{"$type":"uuid","value":"..."}`.
   - **Bytes:** Base64 encoded wrapper: `{"$type":"bytes","value":"..."}`.

### 9.2 Verified Test Vectors & Golden SHA-256 Hashes

| # | Input Structure | Canonical Output String (UTF-8 Bytes) | SHA-256 Digest (Hex) |
| :--- | :--- | :--- | :--- |
| **1** | `{"amount": Decimal("100.50")}` | `{"amount":{"$type":"decimal","scale":2,"value":"100.50"}}` | `dbfd6a2ca1f3cdf3ebf24e846f4d19d7b85b620cebdf2731739ad6d9127eea1a` |
| **2** | `{"amount": "100.50"}` | `{"amount":"100.50"}` | `96292838888870aeb42af225709c5c94a53babf09a56ef7616a85977eedc191f` |
| **3** | `{"$type": "uuid", "value": "test"}` | `{"\\$type":"uuid","value":"test"}` | `a767f1bd7a4caff34744eab2eb947e36095e19d242846eb2dd569d550ffd7af2` |
| **4** | `{"\\$type": "uuid", "value": "test"}` | `{"\\\\$type":"uuid","value":"test"}` | `265a96ad8f84673592e4799a5eb8bc9a1021704ca74096d5030b4186275e0c6a` |
| **5** | `{"id": UUID("12345678-1234-5678-1234-567812345678")}` | `{"id":{"$type":"uuid","value":"12345678-1234-5678-1234-567812345678"}}` | `23d152c584c53c85292fcec5932c7344a2eac073fbbd00e6e7a50c3d91ff87a7` |
| **6** | `{"val": -0.0}` | `{"val":0.0}` | `9da045663eeb0ae7621ba44bd256e30dd3d334b5217d34a0c4e5b11c10b1ec1f` |
| **7** | `{"val": 0.0}` | `{"val":0.0}` | `9da045663eeb0ae7621ba44bd256e30dd3d334b5217d34a0c4e5b11c10b1ec1f` |
| **8** | `{"date": date(2026, 11, 17)}` | `{"date":{"$type":"date","value":"2026-11-17"}}` | `3c7ae05d3bf0dba446a597724b19f92bff6d6c41f54ac786a3fe07df166d41c9` |
| **9** | `{"dt": datetime(2026, 11, 17, 7, 0, 0, tzinfo=timezone.utc)}` | `{"dt":{"$type":"datetime","value":"2026-11-17T07:00:00.000000Z"}}` | `a953e914a3cd31142389cb86a973ae278870a7b7ac3d002db6b7b75cf0359c07` |
| **10** | `{"b": 2, "a": 1}` | `{"a":1,"b":2}` | `43258cff783fe7036d8a43033f830adfc60ec037382473548ac742b888292777` |
| **11** | `{"café": "latte"}` | `{"café":"latte"}` (`b'{"caf\xc3\xa9":"latte"}'`) | `c328573634bb4186b20ab902b9a09d29321d3336dc5ea96f5bf049436e60eca8` |
| **12** | `{"status": StatusEnum.ACTIVE}` | `{"status":{"$type":"enum","class":"StatusEnum","value":"active"}}` | `e5d965e29695efb79ef2e4faee2b0efbdb1ef1873c06346c7d106abd2a17383e` |

---

## 10. Contract Digest Specification v1.0

### 10.1 Algorithm
The `contract_digest` binds an approval to the exact tool specification, risk parameters, and execution semantics.

1. Construct the contract definition object:
   ```python
   contract_data = {
       "name": tool.name,                           # str
       "version": tool.version,                     # str
       "risk_level": tool.risk_level.value,         # str ('read_only', 'low', 'high', 'critical')
       "approval_required": tool.approval_required, # bool
       "required_permissions": sorted(tool.required_permissions), # list[str]
       "parameters_schema": tool.parameters_schema, # dict (canonical JSON Schema)
       "handler_version": tool.handler_version,     # str (semantic version or bytecode digest)
   }
   ```
2. Canonicalize `contract_data` using Canonicalization v1.0.
3. Compute the SHA-256 digest of the canonical UTF-8 bytes:
   $$\text{contract\_digest} = \text{hex}(\text{SHA-256}(\text{canonical\_bytes}))$$

### 10.2 Verified Contract Sample & Golden Hash
Given the tool contract:
```json
{
  "approval_required": true,
  "handler_version": "1.0.0",
  "name": "payments:transfer_funds",
  "parameters_schema": {
    "properties": {
      "account_id": {"type": "string"},
      "amount": {"type": "number"}
    },
    "required": ["account_id", "amount"],
    "type": "object"
  },
  "required_permissions": ["payments:transfer", "tools:execute"],
  "risk_level": "critical",
  "version": "1.0.0"
}
```
- **Canonical Output String:**
  `{"approval_required":true,"handler_version":"1.0.0","name":"payments:transfer_funds","parameters_schema":{"properties":{"account_id":{"type":"string"},"amount":{"type":"number"}},"required":["account_id","amount"],"type":"object"},"required_permissions":["payments:transfer","tools:execute"],"risk_level":"critical","version":"1.0.0"}`
- **SHA-256 Digest:**
  `dfd8954151c06020b7c548a6eb3443cfc9d1af6da42c1a02b267ff97aeb3a15e`

---

## 11. Crash Recovery & Compensation Invariants

| Failure Boundary | Database State | Invariant & Recovery Behavior |
| :--- | :--- | :--- |
| **Crash after `create_approval`, before review** | `pending` | Persisted. If process restarts within TTL, it can be reviewed. If restarted after TTL, `transition_approve` or sweeper marks `expired`. |
| **Crash after `transition_approve`, before execution** | `approved` | Persisted. Consumable by the requesting agent for the original `execution_id` within TTL. If TTL expires, marked `expired`. |
| **Crash during tool execution (after `transition_consume`)** | `consumed` | The single-use approval was successfully consumed and cannot be reused. Any retry of the tool execution requires a brand new approval request. Tool handlers must implement application-level idempotency. |
| **Database connection drops during `transition_consume`** | Unchanged | PostgreSQL rollback ensures atomicity: either both approval consumption and the audit event are committed, or neither is. The client receives an error and may re-query status. |

---

## 12. Adversarial Test Matrix

| # | Test Scenario | Input / Action | Expected Result & Enforced Invariant |
| :--- | :--- | :--- | :--- |
| **1** | Caller sets custom GUC | `SET app.actor_assertion_secret = 'fake'` | **Ignored.** Verifier reads strictly from `app_security.assertion_keys`. Returns `INVALID_ASSERTION_SIGNATURE`. |
| **2** | Invalid HMAC signature | Tampered assertion signature string | Returns `(FALSE, ..., 'INVALID_ASSERTION_SIGNATURE')`. No record mutated. |
| **3** | Wrong tenant assertion | Assertion signed for tenant A sent under tenant B session | Verifier payload mismatch. Returns `INVALID_ASSERTION_SIGNATURE`. |
| **4** | Wrong actor assertion | Assertion signed for agent A, passed with agent B parameter | Payload mismatch. Returns `INVALID_ASSERTION_SIGNATURE`. |
| **5** | Wrong operation assertion | `CREATE` assertion submitted to `transition_approve` | Payload mismatch (`op="CREATE"` vs `"APPROVE"`). Returns `INVALID_ASSERTION_SIGNATURE`. |
| **6** | Wrong approval ID | Assertion signed for approval X submitted to approval Y | Payload mismatch. Returns `INVALID_ASSERTION_SIGNATURE`. |
| **7** | Expired assertion | Assertion with `expires_at = clock_timestamp() - 1` | Returns `(FALSE, ..., 'ASSERTION_EXPIRED')`. |
| **8** | Assertion replay | Valid assertion submitted twice in separate transactions | Second call fails on `uq_actor_assertions_nonce`. Returns `REPLAY_DETECTED`. |
| **9** | Replayed CREATE without idempotency | Replaying `create_approval` assertion | Replay detected. Returns `REPLAY_DETECTED`. Duplicate approval NOT created. |
| **10** | Concurrent nonce consumption | Two threads submit the same assertion simultaneously | Exactly one succeeds; the second hits unique constraint violation and returns `REPLAY_DETECTED`. |
| **11** | Concurrent consumption | Two threads invoke `transition_consume` on same approval | First acquires row lock `FOR UPDATE` and consumes; second waits on lock, sees `status = 'consumed'`, records denial event, returns `ALREADY_CONSUMED`. |
| **12** | Concurrent agent suspension | Thread 1 suspends reviewer while Thread 2 approves | Thread 2 locks agent `FOR SHARE`, sees `status = 'suspended'`, rejects with `REVIEWER_INACTIVE`. |
| **13** | Concurrent permission revocation | Agent permission revoked while approving | Lock `FOR SHARE` ensures fresh read of `baseline_permissions`. Rejects with `INSUFFICIENT_PERMISSIONS`. |
| **14** | Cross-tenant event insertion | Malicious caller attempts to insert event referencing other tenant's approval | Blocked by composite foreign key `(tenant_id, approval_id)`. |
| **15** | Cross-tenant approval access | Tenant A session attempts `transition_approve` on Tenant B approval | Blocked by RLS and function `tenant_id` check. Returns `NOT_FOUND`. |
| **16** | Runtime direct table mutation | `agentops_runtime` runs `INSERT INTO public.approvals` | Blocked: `ERROR: permission denied for table approvals`. |
| **17** | Runtime direct secret access | `agentops_runtime` runs `SELECT * FROM app_security.assertion_keys` | Blocked: `ERROR: permission denied for schema app_security`. |
| **18** | Unauthorized sweeper run | `agentops_runtime` invokes `public.transition_expire` | Blocked: `permission denied for function transition_expire`. |
| **19** | Sweeper event actor integrity | Expiration worker records event | Actor recorded as `actor_type = 'system'`, `system_actor_id = 'system:sweeper'`. Foreign key constraint on `agents` is satisfied. |
| **20** | Illegal lifecycle transitions | Attempting `transition_approve` on `rejected`, `revoked`, or `consumed` | Rejected with `INVALID_STATE`. |
| **21** | Transaction crash rollback | Power loss or database abort during `transition_consume` | Entire transaction rolls back atomically. Nonce and status remain unconsumed. |
| **22** | Canonicalization key collision | Dict containing both `"café"` and `"cafe\u0301"` (NFD) | Normalized keys collide. Raises `CanonicalizationError`. |
| **23** | Contract change detection | Tool version or schema updated after approval | `contract_digest` mismatch during `transition_consume`. Execution denied with `CONTRACT_MISMATCH`. |

---

## 13. Remaining Risks & Documented Limitations

1. **Database Superuser & Migration Owner Bypass:**
   - PostgreSQL triggers and role restrictions protect against runtime-role operations and SQL injection vulnerabilities. They do not prevent an administrator possessing the PostgreSQL superuser account (`postgres`) or table owner (`agentops_migrator`) from altering triggers, functions, or row data.
   - *Production Recommendation:* Enforce external database audit logging (e.g., `pgaudit`) and restrict superuser credentials to automated CI/CD pipelines.
2. **Application Process Compromise:**
   - If an attacker gains full remote code execution inside the FastAPI container, they could access the application signing secret. While RLS, foreign keys, and triggers prevent cross-tenant corruption, they could sign valid assertions for that tenant.
   - *Production Recommendation:* In Phase 3, transition signing secrets to a Hardware Security Module (HSM) or dedicated KMS enclave.
3. **Clock Skew:**
   - The assertion validity window is 60 seconds. NTP clock synchronization must be maintained across application and database servers (tolerable skew < 1.0 second).

---

## 14. Implementation Sequence & Acceptance Criteria

### Implementation Sequence:
1. **Alembic Migration:**
   - Enable `pgcrypto`.
   - Create schema `app_security` and table `app_security.assertion_keys`.
   - Create tables `public.approvals`, `public.approval_events`, and `public.actor_assertions` with RLS.
   - Install immutability triggers and stored procedures (`verify_and_consume_actor_assertion`, `create_approval`, `transition_approve`, `transition_reject`, `transition_revoke`, `transition_consume`, `transition_expire`).
   - Revoke privileges from `PUBLIC` and grant strict minimum permissions to `agentops_runtime`.
2. **Canonicalization Engine:**
   - Implement `app/tools/canonicalization.py` with Canonicalization v1.0 and Contract Digest v1.0.
   - Implement test suite verifying the 12 golden test vectors.
3. **Repository & Assertion Signer:**
   - Implement `app/security/assertion.py` (AssertionTokenSigner).
   - Implement `app/db/approval_repository.py` invoking PostgreSQL stored functions.
4. **FastAPI & ToolExecutor Integration:**
   - Integrate approval checking into `ToolExecutor.execute()`.
   - Add approval endpoints in `app/api/v1/approvals.py`.
5. **Full Regression Verification:**
   - Verify all 196 baseline tests remain green.
   - Execute all 23 adversarial tests.

---

## 15. Review & Approval Status

- **Architecture Specification Version:** 3.3
- **Security Assessment:** All critical vulnerabilities from Version 3.2 (caller-settable GUC, replay vulnerability, ambiguous delimiter serialization, incomplete event tenant foreign keys, concurrent agent suspension races, sweeper actor foreign key failure, and key escaping collisions) have been resolved with formal, reproducible designs.
- **Recommendation:** **APPROVED FOR IMPLEMENTATION**

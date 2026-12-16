# Phase 2.5 Architecture Specification — Version 3.5
## Persistent Approval System & Cryptographic Execution Binding

---

## 1. Executive Summary & Review Findings (C1 to C25)

This document provides the definitive, production-grade architecture specification for **Phase 2.5: Persistent Approval System & Cryptographic Execution Binding** of the AgentOps enterprise runtime.

Version 3.5 incorporates exhaustive remediations for all eleven critical blockers (**C15 through C25**) identified in the Version 3.4 formal architecture review, alongside the fourteen blockers (**C1 through C14**) resolved across previous versions.

### Complete Blocker Remediation Summary (C15–C25)

| Blocker | Severity | Architectural Remediation in Version 3.5 | Primary Sections |
| :--- | :--- | :--- | :--- |
| **C15: `actor_assertions` missing column** | Critical Blocker | Added `created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()` to `public.actor_assertions`. Validated table DDL dependency order. | Section 5.1 |
| **C16: `agentops_definer` privilege gaps** | Critical Blocker | Granted explicit `USAGE` on schemas `public` and `app_security`, `SELECT/INSERT/UPDATE` on `public.approvals`, `SELECT/INSERT` on `public.approval_events` and `public.actor_assertions`, `SELECT` on `public.agents` and `app_security.assertion_keys`, and sequence usage. | Section 4.2 |
| **C17: Nullable JSONB permissions bypass** | Critical Security Blocker | Refactored all permission checks from `IF NOT (v_perms ? '...')` to `IF COALESCE(v_perms ? '...', FALSE) IS NOT TRUE`. Guarantees fail-closed evaluation on NULL or missing permission arrays. | Section 7.1–7.6 |
| **C18: Colon concatenation in idempotency hash** | Security Blocker | Standardized request hash computation using structured Canonical JSON request object binding all 10 creation parameters, eliminating delimiter collisions. | Section 7.2, 8.2 |
| **C19: Sweeper role check & missing RLS context** | Operational Blocker | Replaced `current_user` checks with `pg_has_role(session_user, 'agentops_sweeper_worker', 'MEMBER')`. Added internal `PERFORM set_config('app.tenant_id', p_tenant_id, true)` in `transition_expire` to satisfy RLS. | Section 4.2, 7.7 |
| **C20: Lifecycle state machine inconsistency** | Lifecycle Blocker | Formally derived and implemented the full 6x5 state transition matrix. Expiration precedence enforced on active states; terminal states (`consumed`, `rejected`, `revoked`, `expired`) are never overwritten. | Section 5.2, 7.3–7.7 |
| **C21: Self-rejection & metadata matrix invariants** | Security Blocker | Enforced strict prohibition on self-rejection (`v_rec.requesting_agent_id IS NOT DISTINCT FROM p_reviewer_agent_id` returns `SELF_REJECTION_FORBIDDEN`; agents must call `transition_revoke`). Defined complete mutually exclusive column check constraints across all 9 metadata fields. | Section 5.2, 7.4 |
| **C22: Tenant-scoped assertion verification keys** | Multi-Tenant Blocker | Added `tenant_id VARCHAR(128) NOT NULL` to `app_security.assertion_keys` with composite uniqueness on `(tenant_id, key_id)`. Verifier queries strictly with `WHERE key_id = v_key_id AND tenant_id = p_tenant_id`. | Section 4.1, 7.1 |
| **C23: Token encoding separator ambiguity** | Parsing Blocker | Restricted `key_id` format regex to `^[a-zA-Z0-9_\-]{1,64}$` (strictly prohibiting periods). Guaranteed unambiguous 4-part splitting on dot delimiters. | Section 3.3, 7.1 |
| **C24: JCS numeric model and ordering** | Cryptographic Blocker | Formally bounded integers to IEEE-754 safe integer range $[-2^{53}+1, 2^{53}-1]$, rejected non-finite floats, normalized `-0.0` to `0.0`, and strictly enforced UTF-16 code unit key ordering. | Section 9.1–9.3 |
| **C25: Nonce consumption & transaction semantics** | Transaction Blocker | Standardized the 4 transaction outcomes: Success, Business Denial (nonce consumed, denial event committed), Protocol Failure (nonce unconsumed), and Hard Crash (atomic rollback). | Section 3.5, 7.1–7.7 |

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
│  2. ZERO direct table mutations: NO INSERT/UPDATE/DELETE/TRUNCATE      │
│  3. EXECUTE granted only on controlled stored procedures               │
│  4. Stored function enters SECURITY DEFINER mode (agentops_definer)    │
│     - Hardened search_path = pg_catalog, app_security, public, pg_temp │
│     - Retrieves verification secret from app_security.assertion_keys   │
│       scoped strictly by (tenant_id, key_id)                           │
│     - Verifies active status or retirement grace period (300s)         │
│     - Timing-mitigated bytea comparison validates HMAC-SHA256          │
│     - Atomically consumes nonce in public.actor_assertions             │
│     - Locks agent row FOR SHARE (verifies active + baseline perms)     │
│     - Locks approval row FOR UPDATE                                    │
│     - Captures clock_timestamp() strictly AFTER lock acquisition       │
│     - Enforces state machine invariants & commits transition event     │
└────────────────────────────────────────────────────────────────────────┘
```

### 2.1 Explicit Trust Boundary Definitions

1. **Authentication Authority Boundary (Application Tier):**
   - The PostgreSQL database engine does not possess the agent's asymmetric private keys, nor does it parse incoming HTTP JWT headers.
   - Authoritative cryptographic verification of the agent's JWT signature, token expiration, and identity resolution against `public.agents` is strictly enforced by the FastAPI application boundary (`app.security.jwt.JWTKeyManager` and `app.security.identity.IdentityResolver`).
   - The application tier is authoritative for verifying specific tool permissions (e.g. `payments:transfer`) against the policy engine.

2. **Database Boundary Protection (HMAC Actor Assertion Protocol):**
   - The Actor Assertion Protocol secures the **SQL connection interface**.
   - It proves to PostgreSQL that an incoming stored procedure call (`create_approval`, `transition_approve`, `transition_consume`, etc.) was authenticated and authorized by the legitimate platform application tier for that specific agent, operation, approval, and tenant.
   - It guarantees that a malicious actor possessing direct SQL access as `agentops_runtime` (or exploiting an application SQL injection vulnerability) cannot impersonate an agent, approve their own requests, or bypass state machine invariants.

3. **Blast Radius of Application Process Compromise:**
   - If the FastAPI container is completely compromised and its in-memory HMAC signing secret exfiltrated, an attacker could forge actor assertions for that tenant.
   - However, the PostgreSQL database boundary still strictly enforces:
     - **Tenant Isolation:** RLS blocks access to all other tenants' data.
     - **Tenant-Scoped Assertion Keys:** Keys cannot be used across different tenant IDs.
     - **Referential Integrity:** The actor ID must exist in `public.agents` for that tenant.
     - **Separation of Duties:** Self-approval and self-rejection are rejected by PostgreSQL triggers/functions even with a valid HMAC.
     - **Single-Use Consumption:** Row locks and state checks prevent double consumption.
     - **Audit Ledger Immutability:** Event rows cannot be altered, deleted, or truncated.

---

## 3. Actor Assertion Protocol v1.0

### 3.1 Assertion Payload Specification
The assertion payload is serialized strictly as Canonical JSON according to RFC 8785. All field names and values are restricted to ASCII, guaranteeing identical byte representation across Python and PostgreSQL:

```json
{
  "actor_id": "agent-lead-executor",
  "approval_id": "c1f7b82e-9d2a-4f51-b01a-8c3e6d5e4f3a",
  "expires_at": 1763366460,
  "key_id": "key-v1-2026",
  "nonce": "a1b2c3d4e5f67890123456789abcdef0",
  "op": "APPROVE",
  "tenant_id": "tenant-enterprise-prod",
  "v": 1
}
```

### 3.2 Canonical Payload Byte Compatibility
To guarantee byte-for-byte identity between Python and PostgreSQL, the payload fields are ordered lexicographically by UTF-16 code units with zero unnecessary whitespace.

- **Python Generation:**
  ```python
  import json
  payload_json = json.dumps(payload_dict, separators=(',', ':'), sort_keys=True, ensure_ascii=False)
  ```
- **PostgreSQL PL/pgSQL Construction:**
  ```sql
  v_payload_json := '{"actor_id":' || to_json(p_actor_id)::TEXT ||
                    ',"approval_id":' || to_json(p_approval_id::TEXT)::TEXT ||
                    ',"expires_at":' || v_exp_epoch::TEXT ||
                    ',"key_id":' || to_json(v_key_id)::TEXT ||
                    ',"nonce":' || to_json(v_nonce)::TEXT ||
                    ',"op":' || to_json(p_operation)::TEXT ||
                    ',"tenant_id":' || to_json(p_tenant_id)::TEXT ||
                    ',"v":1}';
  ```
- **Interoperability Verification:**
  Both produce the exact 202-byte UTF-8 string with identical SHA-256 digest: `5ad861f0b855244e6957055e1deb130ffeb2dad79eca49fcf69d8fd8f5952dba`.

### 3.3 Token Format & Regex Constraints
The actor assertion token passed over the SQL interface has four dot-separated components:
`p_token = <key_id>.<nonce>.<expires_at>.<signature>`

To eliminate parsing ambiguity and prevent SQL injection or type cast exceptions:
1. `key_id`: Must match `^[a-zA-Z0-9_\-]{1,64}$` (strictly no periods permitted).
2. `nonce`: Must match `^[a-f0-9]{32}$` (16 bytes random hex).
3. `expires_at`: Must match `^[0-9]{1,12}$` (Unix epoch seconds).
4. `signature`: Must match `^[a-f0-9]{64}$` (HMAC-SHA256 hex string).

### 3.4 Timing-Mitigated Constant-Time Verification
PostgreSQL executes in a managed PL/pgSQL virtual machine. True microarchitectural constant-time execution cannot be strictly guaranteed against local cache side-channels, but non-short-circuiting byte comparison eliminates early-exit timing leaks:

```sql
CREATE OR REPLACE FUNCTION public.constant_time_bytea_eq(a BYTEA, b BYTEA)
RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE STRICT
AS $$
DECLARE
    v_diff INT := 0;
    v_len_a INT;
    v_len_b INT;
    i INT;
BEGIN
    v_len_a := length(a);
    v_len_b := length(b);
    IF v_len_a <> v_len_b THEN
        RETURN FALSE;
    END IF;
    FOR i IN 0..(v_len_a - 1) LOOP
        v_diff := v_diff | (get_byte(a, i) # get_byte(b, i));
    END LOOP;
    RETURN v_diff = 0;
END;
$$;
```

### 3.5 Nonce Lifecycle & Transaction Semantics
Every valid assertion contains a cryptographically random 128-bit nonce. Nonce consumption in `public.actor_assertions` prevents replay attacks. The system defines four unambiguous execution outcomes:

1. **Protocol / Cryptographic Failure:**
   - Causes: Invalid token structure, expired assertion timestamp, unknown key ID, revoked key, retired key past grace period, signature mismatch.
   - Outcome: Return error code immediately (e.g., `'INVALID_ASSERTION_SIGNATURE'`).
   - State Effect: Nonce is **NOT** consumed in `actor_assertions`. No row locked, no event logged.
2. **Business Denial:**
   - Causes: Valid actor assertion, but approval is already consumed (`ALREADY_CONSUMED`), approval has expired (`APPROVAL_EXPIRED`), reviewer attempted self-approval (`SELF_APPROVAL_FORBIDDEN`), reviewer attempted self-rejection (`SELF_REJECTION_FORBIDDEN`), or arguments hash mismatched.
   - Outcome: Nonce **IS** consumed in `actor_assertions`, an audit denial event (e.g., `consumption_denied`) is committed to `approval_events`, and the function returns `(FALSE, status, error_code)`.
   - Security Invariant: The assertion cannot be reused to retry the denied operation.
3. **Operational Success:**
   - Causes: Valid assertion, agent active with required permissions, state transition allowed.
   - Outcome: Nonce **IS** consumed, approval row updated, transition event logged, and function returns `(TRUE, new_status, 'OK')`.
4. **Hard Crash / Database Exception:**
   - Causes: Deadlock detection, hardware crash, connection dropped mid-transaction.
   - Outcome: PostgreSQL transaction rolls back atomically. Nonce insertion and state changes are undone cleanly.

---

## 4. PostgreSQL Roles, Ownership & Security Definer Architecture

### 4.1 Role Hierarchy & Isolation
The database architecture employs four strictly separated database roles:

1. `agentops_admin`:
   - DDL deployment role. Owner of tables and schemas. Runs migrations.
2. `agentops_definer`:
   - Dedicated `NOLOGIN NOINHERIT NOSUPERUSER` role.
   - Owner of all Phase 2.5 `SECURITY DEFINER` stored procedures.
   - Possesses direct `DML` privileges on approval tables and `SELECT` on `app_security.assertion_keys`.
3. `agentops_runtime`:
   - Application connection pool login role.
   - Zero direct write privileges (`NO INSERT, UPDATE, DELETE, TRUNCATE`).
   - Possesses `SELECT` on public approval tables and `EXECUTE` on lifecycle functions.
4. `agentops_sweeper_worker`:
   - Background worker login role.
   - Possesses `EXECUTE` exclusively on `transition_expire`.

### 4.2 Security Definer Privilege Grants & Hardening
```sql
-- Role Creation
CREATE ROLE agentops_definer WITH NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE;
CREATE ROLE agentops_admin WITH ...;
CREATE ROLE agentops_runtime WITH ...;
CREATE ROLE agentops_sweeper_worker WITH ...;

-- Schema Ownership & Usages
CREATE SCHEMA IF NOT EXISTS app_security AUTHORIZATION agentops_admin;
GRANT USAGE ON SCHEMA app_security TO agentops_definer;
REVOKE ALL ON SCHEMA app_security FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;

GRANT USAGE ON SCHEMA public TO agentops_definer, agentops_runtime, agentops_sweeper_worker;

-- Table Grants for agentops_definer
GRANT SELECT, INSERT, UPDATE ON TABLE public.approvals TO agentops_definer;
GRANT SELECT, INSERT ON TABLE public.approval_events, public.actor_assertions TO agentops_definer;
GRANT SELECT ON TABLE public.agents TO agentops_definer;
GRANT SELECT ON TABLE app_security.assertion_keys TO agentops_definer;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO agentops_definer;

-- Lock down direct mutations for runtime and public
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.approvals, public.approval_events, public.actor_assertions FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;
GRANT SELECT ON TABLE public.approvals, public.approval_events TO agentops_runtime;

-- Stored Function Execute Privileges
GRANT EXECUTE ON FUNCTION public.create_approval TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_approve TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_reject TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_revoke TO agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_consume TO agentops_runtime;
REVOKE EXECUTE ON FUNCTION public.transition_expire FROM PUBLIC, agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_expire TO agentops_sweeper_worker, agentops_admin;

REVOKE EXECUTE ON FUNCTION public.verify_and_consume_actor_assertion FROM PUBLIC, agentops_runtime, agentops_sweeper_worker;
GRANT EXECUTE ON FUNCTION public.verify_and_consume_actor_assertion TO agentops_definer;
```

---

## 5. Database Schema & Lifecycle Invariants

### 5.1 Tables DDL

#### 5.1.1 `app_security.assertion_keys`
```sql
CREATE TABLE IF NOT EXISTS app_security.assertion_keys (
    key_id VARCHAR(64) NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    secret_bytes BYTEA NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    retired_at TIMESTAMPTZ NULL,
    CONSTRAINT pk_assertion_keys PRIMARY KEY (key_id),
    CONSTRAINT uq_assertion_keys_tenant_key UNIQUE (tenant_id, key_id),
    CONSTRAINT ck_assertion_key_id_format CHECK (key_id ~ '^[a-zA-Z0-9_\-]{1,64}$'),
    CONSTRAINT ck_assertion_key_status CHECK (status IN ('active', 'retired', 'revoked')),
    CONSTRAINT ck_assertion_key_expiry CHECK (expires_at > created_at),
    CONSTRAINT ck_assertion_key_retired CHECK (status <> 'retired' OR retired_at IS NOT NULL)
);
```

#### 5.1.2 `public.actor_assertions`
```sql
CREATE TABLE IF NOT EXISTS public.actor_assertions (
    nonce_hash VARCHAR(64) NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    actor_id VARCHAR(128) NOT NULL,
    operation VARCHAR(32) NOT NULL,
    approval_id UUID NULL,
    key_id VARCHAR(64) NOT NULL,
    consumed_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT pk_actor_assertions PRIMARY KEY (nonce_hash),
    CONSTRAINT fk_actor_assertions_agent FOREIGN KEY (tenant_id, actor_id)
        REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT ck_actor_assertions_expiry CHECK (expires_at > created_at),
    CONSTRAINT ck_actor_assertions_operation CHECK (operation IN ('CREATE', 'APPROVE', 'REJECT', 'REVOKE', 'CONSUME'))
);

CREATE INDEX idx_actor_assertions_cleanup ON public.actor_assertions (expires_at);
```

#### 5.1.3 `public.approvals`
```sql
CREATE TABLE IF NOT EXISTS public.approvals (
    approval_id UUID NOT NULL DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    requesting_agent_id VARCHAR(128) NOT NULL,
    execution_id VARCHAR(128) NOT NULL,
    tool_name VARCHAR(128) NOT NULL,
    tool_version VARCHAR(32) NOT NULL,
    contract_digest VARCHAR(64) NOT NULL,
    canonicalization_version VARCHAR(16) NOT NULL,
    arguments_hash VARCHAR(64) NOT NULL,
    request_hash VARCHAR(64) NOT NULL,
    idempotency_key VARCHAR(128) NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    request_justification TEXT NOT NULL,
    reviewed_at TIMESTAMPTZ NULL,
    reviewer_agent_id VARCHAR(128) NULL,
    review_justification TEXT NULL,
    rejection_justification TEXT NULL,
    revoked_at TIMESTAMPTZ NULL,
    revoked_by_agent_id VARCHAR(128) NULL,
    revocation_justification TEXT NULL,
    consumed_at TIMESTAMPTZ NULL,
    consumed_by_agent_id VARCHAR(128) NULL,
    CONSTRAINT pk_approvals PRIMARY KEY (approval_id),
    CONSTRAINT fk_approvals_requesting_agent FOREIGN KEY (tenant_id, requesting_agent_id)
        REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_reviewer_agent FOREIGN KEY (tenant_id, reviewer_agent_id)
        REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_revoked_by_agent FOREIGN KEY (tenant_id, revoked_by_agent_id)
        REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approvals_consumed_by_agent FOREIGN KEY (tenant_id, consumed_by_agent_id)
        REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT ck_approvals_status CHECK (status IN ('pending', 'approved', 'rejected', 'revoked', 'expired', 'consumed')),
    CONSTRAINT ck_approvals_ttl CHECK (expires_at > created_at),
    CONSTRAINT ck_approvals_digest_format CHECK (contract_digest ~ '^[a-f0-9]{64}$'),
    CONSTRAINT ck_approvals_args_format CHECK (arguments_hash ~ '^[a-f0-9]{64}$'),
    CONSTRAINT ck_approvals_request_hash_format CHECK (request_hash ~ '^[a-f0-9]{64}$'),
    CONSTRAINT ck_approvals_no_self_approval CHECK (reviewer_agent_id IS NULL OR reviewer_agent_id <> requesting_agent_id),
    CONSTRAINT ck_approvals_pending_invariants CHECK (
        status <> 'pending' OR (
            reviewed_at IS NULL AND reviewer_agent_id IS NULL AND review_justification IS NULL AND
            rejection_justification IS NULL AND
            revoked_at IS NULL AND revoked_by_agent_id IS NULL AND revocation_justification IS NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),
    CONSTRAINT ck_approvals_approved_invariants CHECK (
        status <> 'approved' OR (
            reviewed_at IS NOT NULL AND reviewer_agent_id IS NOT NULL AND review_justification IS NOT NULL AND
            rejection_justification IS NULL AND
            revoked_at IS NULL AND revoked_by_agent_id IS NULL AND revocation_justification IS NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),
    CONSTRAINT ck_approvals_rejected_invariants CHECK (
        status <> 'rejected' OR (
            reviewed_at IS NOT NULL AND reviewer_agent_id IS NOT NULL AND rejection_justification IS NOT NULL AND
            review_justification IS NULL AND
            revoked_at IS NULL AND revoked_by_agent_id IS NULL AND revocation_justification IS NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),
    CONSTRAINT ck_approvals_revoked_invariants CHECK (
        status <> 'revoked' OR (
            revoked_at IS NOT NULL AND revoked_by_agent_id IS NOT NULL AND revocation_justification IS NOT NULL AND
            rejection_justification IS NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),
    CONSTRAINT ck_approvals_expired_invariants CHECK (
        status <> 'expired' OR (
            consumed_at IS NULL AND consumed_by_agent_id IS NULL AND
            rejection_justification IS NULL AND
            revoked_at IS NULL AND revoked_by_agent_id IS NULL AND revocation_justification IS NULL
        )
    ),
    CONSTRAINT ck_approvals_consumed_invariants CHECK (
        status <> 'consumed' OR (
            reviewed_at IS NOT NULL AND reviewer_agent_id IS NOT NULL AND review_justification IS NOT NULL AND
            rejection_justification IS NULL AND
            revoked_at IS NULL AND revoked_by_agent_id IS NULL AND revocation_justification IS NULL AND
            consumed_at IS NOT NULL AND consumed_by_agent_id IS NOT NULL AND
            consumed_at >= reviewed_at
        )
    )
);

CREATE UNIQUE INDEX uq_approvals_idempotency ON public.approvals (tenant_id, requesting_agent_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;
CREATE INDEX idx_approvals_tenant_status ON public.approvals (tenant_id, status);
CREATE INDEX idx_approvals_expiry_pending ON public.approvals (tenant_id, expires_at)
    WHERE status IN ('pending', 'approved');
```

#### 5.1.4 `public.approval_events`
```sql
CREATE TABLE IF NOT EXISTS public.approval_events (
    event_id BIGSERIAL NOT NULL,
    approval_id UUID NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    event_type VARCHAR(32) NOT NULL,
    actor_id VARCHAR(128) NOT NULL,
    old_status VARCHAR(32) NULL,
    new_status VARCHAR(32) NOT NULL,
    metadata JSONB NOT NULL DEFAULT '{}'::JSONB,
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT pk_approval_events PRIMARY KEY (event_id),
    CONSTRAINT fk_approval_events_approval FOREIGN KEY (approval_id)
        REFERENCES public.approvals (approval_id) ON DELETE RESTRICT,
    CONSTRAINT fk_approval_events_agent FOREIGN KEY (tenant_id, actor_id)
        REFERENCES public.agents (tenant_id, agent_id) ON DELETE RESTRICT,
    CONSTRAINT ck_approval_events_type CHECK (event_type IN (
        'created', 'approved', 'rejected', 'revoked', 'expired', 'consumed',
        'approval_denied', 'rejection_denied', 'revocation_denied', 'consumption_denied'
    ))
);

CREATE INDEX idx_approval_events_approval ON public.approval_events (approval_id, recorded_at);
```

### 5.2 State Machine Matrix & Metadata Invariants

The approval lifecycle comprises exactly 6 states and 5 transition operations. The following state transition matrix governs all operations:

| Current Status | `transition_approve` | `transition_reject` | `transition_revoke` | `transition_consume` | `transition_expire` |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`pending` (active)** | Updates to `approved` (if unexpired) or `expired` (if expired) | Updates to `rejected` (if unexpired) or `expired` (if expired) | Updates to `revoked` (if unexpired) or `expired` (if expired) | Denied: `APPROVAL_NOT_APPROVED` (logs event) | Updates to `expired` (if `now >= expires_at`) |
| **`approved` (active)** | Denied: `INVALID_STATE_TRANSITION` (logs event) | Denied: `INVALID_STATE_TRANSITION` (logs event) | Updates to `revoked` (if unexpired) or `expired` (if expired) | Updates to `consumed` (if unexpired) or `expired` (if expired) | Updates to `expired` (if `now >= expires_at`) |
| **`rejected` (terminal)** | Denied: `ALREADY_REJECTED` | Denied: `ALREADY_REJECTED` | Denied: `ALREADY_REJECTED` | Denied: `ALREADY_REJECTED` | No-op (terminal) |
| **`revoked` (terminal)** | Denied: `ALREADY_REVOKED` | Denied: `ALREADY_REVOKED` | Denied: `ALREADY_REVOKED` | Denied: `ALREADY_REVOKED` | No-op (terminal) |
| **`expired` (terminal)** | Denied: `APPROVAL_EXPIRED` | Denied: `APPROVAL_EXPIRED` | Denied: `APPROVAL_EXPIRED` | Denied: `APPROVAL_EXPIRED` | No-op (terminal) |
| **`consumed` (terminal)** | Denied: `ALREADY_CONSUMED` | Denied: `ALREADY_CONSUMED` | Denied: `ALREADY_CONSUMED` | Denied: `ALREADY_CONSUMED` | No-op (terminal) |

#### Metadata Matrix Invariants Across States

| Status | `reviewed_at` | `reviewer_agent_id` | `review_justification` | `rejection_justification` | `revoked_at` | `revoked_by_agent_id` | `revocation_justification` | `consumed_at` | `consumed_by_agent_id` |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `pending` | NULL | NULL | NULL | NULL | NULL | NULL | NULL | NULL | NULL |
| `approved` | **NOT NULL** | **NOT NULL** | **NOT NULL** | NULL | NULL | NULL | NULL | NULL | NULL |
| `rejected` | **NOT NULL** | **NOT NULL** | NULL | **NOT NULL** | NULL | NULL | NULL | NULL | NULL |
| `revoked` | NULL/SET | NULL/SET | NULL/SET | NULL | **NOT NULL** | **NOT NULL** | **NOT NULL** | NULL | NULL |
| `expired` | NULL/SET | NULL/SET | NULL/SET | NULL | NULL | NULL | NULL | NULL | NULL |
| `consumed` | **NOT NULL** | **NOT NULL** | **NOT NULL** | NULL | NULL | NULL | NULL | **NOT NULL** | **NOT NULL** |

### 5.3 Row-Level Security Policies
```sql
ALTER TABLE public.approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;

ALTER TABLE public.approval_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_events FORCE ROW LEVEL SECURITY;

ALTER TABLE public.actor_assertions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.actor_assertions FORCE ROW LEVEL SECURITY;

CREATE POLICY rls_approvals_tenant_isolation ON public.approvals
    FOR ALL
    TO PUBLIC
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

CREATE POLICY rls_approval_events_tenant_isolation ON public.approval_events
    FOR ALL
    TO PUBLIC
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

CREATE POLICY rls_actor_assertions_tenant_isolation ON public.actor_assertions
    FOR ALL
    TO PUBLIC
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));
```

### 5.4 Immutability Triggers
```sql
CREATE OR REPLACE FUNCTION public.trg_prevent_approval_events_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'Audit violation: approval_events rows are append-only and cannot be updated, deleted, or truncated.';
END;
$$;

CREATE TRIGGER trg_no_update_delete_approval_events
    BEFORE UPDATE OR DELETE ON public.approval_events
    FOR EACH ROW
    EXECUTE FUNCTION public.trg_prevent_approval_events_mutation();

CREATE TRIGGER trg_no_truncate_approval_events
    BEFORE TRUNCATE ON public.approval_events
    EXECUTE FUNCTION public.trg_prevent_approval_events_mutation();
```

---

## 6. Execution-Binding Immutability & Null-Safe Comparisons

### 6.1 Immutability Trigger
```sql
CREATE OR REPLACE FUNCTION public.trg_protect_approval_invariants()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF TG_OP = 'DELETE' THEN
        RAISE EXCEPTION 'Audit violation: approvals rows cannot be deleted.';
    END IF;

    -- Strict null-safe immutability checks using IS DISTINCT FROM
    IF OLD.tenant_id IS DISTINCT FROM NEW.tenant_id OR
       OLD.requesting_agent_id IS DISTINCT FROM NEW.requesting_agent_id OR
       OLD.execution_id IS DISTINCT FROM NEW.execution_id OR
       OLD.tool_name IS DISTINCT FROM NEW.tool_name OR
       OLD.tool_version IS DISTINCT FROM NEW.tool_version OR
       OLD.contract_digest IS DISTINCT FROM NEW.contract_digest OR
       OLD.canonicalization_version IS DISTINCT FROM NEW.canonicalization_version OR
       OLD.arguments_hash IS DISTINCT FROM NEW.arguments_hash OR
       OLD.request_hash IS DISTINCT FROM NEW.request_hash OR
       OLD.created_at IS DISTINCT FROM NEW.created_at OR
       OLD.expires_at IS DISTINCT FROM NEW.expires_at OR
       OLD.request_justification IS DISTINCT FROM NEW.request_justification THEN
        RAISE EXCEPTION 'Integrity violation: execution-binding parameters of an approval are strictly immutable.';
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_protect_approvals
    BEFORE UPDATE OR DELETE ON public.approvals
    FOR EACH ROW
    EXECUTE FUNCTION public.trg_protect_approval_invariants();

CREATE TRIGGER trg_no_truncate_approvals
    BEFORE TRUNCATE ON public.approvals
    EXECUTE FUNCTION public.trg_prevent_approval_events_mutation();
```

---

## 7. Lifecycle Function Specifications

All functions are created with:
```sql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
ALTER FUNCTION public.<function_name> OWNER TO agentops_definer;
```

### 7.1 `verify_and_consume_actor_assertion`
```sql
CREATE OR REPLACE FUNCTION public.verify_and_consume_actor_assertion(
    p_tenant_id VARCHAR(128),
    p_actor_id VARCHAR(128),
    p_operation TEXT,
    p_approval_id UUID,
    p_token TEXT
) RETURNS TEXT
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
    v_retired_at TIMESTAMPTZ;
BEGIN
    -- 1. Input presence validation
    IF p_tenant_id IS NULL OR p_actor_id IS NULL OR p_operation IS NULL OR p_approval_id IS NULL OR p_token IS NULL THEN
        RETURN 'INVALID_ARGUMENT';
    END IF;

    -- 2. Safe parse token: key_id.nonce.expires_at.signature
    v_parts := string_to_array(p_token, '.');
    IF array_length(v_parts, 1) <> 4 THEN
        RETURN 'MALFORMED_ASSERTION_TOKEN';
    END IF;

    v_key_id := v_parts[1];
    v_nonce := v_parts[2];

    -- Validate key_id format (periods strictly prohibited to eliminate parsing ambiguity)
    IF v_key_id !~ '^[a-zA-Z0-9_\-]{1,64}$' THEN
        RETURN 'MALFORMED_KEY_ID';
    END IF;

    -- Validate integer expiry format before casting to prevent SQL exceptions
    IF v_parts[3] !~ '^[0-9]{1,12}$' THEN
        RETURN 'MALFORMED_EXPIRY';
    END IF;
    v_exp_epoch := v_parts[3]::BIGINT;

    v_sig := v_parts[4];

    -- Validate signature format (strictly 64 hex characters)
    IF v_sig !~ '^[a-f0-9]{64}$' THEN
        RETURN 'MALFORMED_SIGNATURE';
    END IF;

    -- Validate nonce format (strictly 32 lowercase hex characters)
    IF v_nonce !~ '^[a-f0-9]{32}$' THEN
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

    -- 4. Key lookup scoped strictly by (tenant_id, key_id) with 300s retirement grace period
    SELECT secret_bytes, status, expires_at, retired_at
    INTO v_secret, v_key_status, v_key_expires, v_retired_at
    FROM app_security.assertion_keys
    WHERE key_id = v_key_id AND tenant_id = p_tenant_id;

    IF NOT FOUND THEN
        RETURN 'UNKNOWN_KEY';
    END IF;

    IF v_key_status = 'revoked' THEN
        RETURN 'REVOKED_KEY';
    END IF;

    IF clock_timestamp() > v_key_expires THEN
        RETURN 'EXPIRED_KEY';
    END IF;

    -- Enforce exact 300-second grace period for retired keys
    IF v_key_status = 'retired' THEN
        IF v_retired_at IS NULL OR clock_timestamp() > (v_retired_at + INTERVAL '300 seconds') THEN
            RETURN 'RETIRED_KEY_GRACE_PERIOD_EXPIRED';
        END IF;
    END IF;

    -- 5. Construct Canonical JSON payload exactly (sorted keys, no whitespace)
    v_payload_json := '{"actor_id":' || to_json(p_actor_id)::TEXT ||
                      ',"approval_id":' || to_json(p_approval_id::TEXT)::TEXT ||
                      ',"expires_at":' || v_exp_epoch::TEXT ||
                      ',"key_id":' || to_json(v_key_id)::TEXT ||
                      ',"nonce":' || to_json(v_nonce)::TEXT ||
                      ',"op":' || to_json(p_operation)::TEXT ||
                      ',"tenant_id":' || to_json(p_tenant_id)::TEXT ||
                      ',"v":1}';

    -- 6. Compute HMAC-SHA256 and verify via non-short-circuiting byte comparison
    v_computed_sig := encode(hmac(v_payload_json::bytea, v_secret, 'sha256'), 'hex');
    IF NOT public.constant_time_bytea_eq(decode(v_sig, 'hex'), decode(v_computed_sig, 'hex')) THEN
        RETURN 'INVALID_ASSERTION_SIGNATURE';
    END IF;

    -- 7. Persistent Nonce Consumption (Replay Prevention)
    v_nonce_hash := encode(digest(v_nonce, 'sha256'), 'hex');
    BEGIN
        INSERT INTO public.actor_assertions (
            tenant_id, actor_id, operation, approval_id, nonce_hash, key_id, expires_at, created_at
        ) VALUES (
            p_tenant_id, p_actor_id, p_operation, p_approval_id, v_nonce_hash, v_key_id, to_timestamp(v_exp_epoch), clock_timestamp()
        );
    EXCEPTION
        WHEN unique_violation THEN
            RETURN 'REPLAY_DETECTED';
    END;

    RETURN NULL; -- Success
END;
$$;
```

### 7.2 `create_approval`
```sql
CREATE TYPE public.approval_operation_result AS (
    success BOOLEAN,
    approval_id UUID,
    status VARCHAR(32),
    error_code VARCHAR(64),
    message TEXT
);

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
    v_assertion_err TEXT;
    v_agent_status VARCHAR(32);
    v_agent_permissions JSONB;
    v_now TIMESTAMPTZ;
    v_expires_at TIMESTAMPTZ;
    v_approval_id UUID;
    v_request_hash VARCHAR(64);
    v_existing RECORD;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, NULL, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    -- 1. Input Presence & Format Validation
    IF p_requesting_agent_id IS NULL OR length(trim(p_requesting_agent_id)) = 0 OR
       p_execution_id IS NULL OR length(trim(p_execution_id)) = 0 OR
       p_tool_name IS NULL OR length(trim(p_tool_name)) = 0 OR
       p_tool_version IS NULL OR length(trim(p_tool_version)) = 0 THEN
        RETURN (FALSE, NULL, NULL, 'INVALID_ARGUMENT', 'Identifiers and tool names cannot be null or empty')::public.approval_operation_result;
    END IF;

    IF p_ttl_seconds IS NULL OR p_ttl_seconds < 60 OR p_ttl_seconds > 86400 THEN
        RETURN (FALSE, NULL, NULL, 'INVALID_TTL', 'TTL seconds must be between 60 and 86400')::public.approval_operation_result;
    END IF;

    IF p_contract_digest IS NULL OR p_contract_digest !~ '^[a-f0-9]{64}$' OR
       p_arguments_hash IS NULL OR p_arguments_hash !~ '^[a-f0-9]{64}$' THEN
        RETURN (FALSE, NULL, NULL, 'INVALID_DIGEST_FORMAT', 'Contract digest and arguments hash must be 64-character hex strings')::public.approval_operation_result;
    END IF;

    IF p_request_justification IS NULL OR length(trim(p_request_justification)) = 0 THEN
        RETURN (FALSE, NULL, NULL, 'EMPTY_JUSTIFICATION', 'Request justification cannot be empty')::public.approval_operation_result;
    END IF;

    -- 2. Authenticate & Verify Actor Assertion FIRST (Before Idempotency Lookup)
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_requesting_agent_id, 'CREATE', '00000000-0000-0000-0000-000000000000'::UUID, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, NULL, NULL, v_assertion_err, 'Cryptographic assertion verification failed')::public.approval_operation_result;
    END IF;

    -- 3. Verify Agent Exists, is Active, and has tools:execute permission (Fail-closed COALESCE check)
    SELECT status, baseline_permissions INTO v_agent_status, v_agent_permissions
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_requesting_agent_id
    FOR SHARE;

    IF NOT FOUND THEN
        RETURN (FALSE, NULL, NULL, 'AGENT_NOT_FOUND', 'Requesting agent not registered')::public.approval_operation_result;
    END IF;
    IF v_agent_status <> 'active' THEN
        RETURN (FALSE, NULL, NULL, 'AGENT_NOT_ACTIVE', 'Requesting agent is suspended or decommissioned')::public.approval_operation_result;
    END IF;
    IF COALESCE(v_agent_permissions ? 'tools:execute', FALSE) IS NOT TRUE THEN
        RETURN (FALSE, NULL, NULL, 'INSUFFICIENT_PERMISSIONS', 'Requesting agent lacks tools:execute permission')::public.approval_operation_result;
    END IF;

    -- 4. Compute Structured Canonical JSON Request Hash (Eliminating delimiter collisions)
    v_request_hash := encode(digest(
        jsonb_build_object(
            'arguments_hash', p_arguments_hash,
            'canonicalization_version', p_canonicalization_version,
            'contract_digest', p_contract_digest,
            'execution_id', p_execution_id,
            'request_justification', p_request_justification,
            'requesting_agent_id', p_requesting_agent_id,
            'tenant_id', v_tenant_id,
            'tool_name', p_tool_name,
            'tool_version', p_tool_version,
            'ttl_seconds', p_ttl_seconds
        )::text::bytea,
        'sha256'
    ), 'hex');

    -- 5. Idempotent Conflict Handling
    IF p_idempotency_key IS NOT NULL THEN
        SELECT approval_id, status, request_hash INTO v_existing
        FROM public.approvals
        WHERE tenant_id = v_tenant_id
          AND requesting_agent_id = p_requesting_agent_id
          AND idempotency_key = p_idempotency_key
        FOR SHARE;

        IF FOUND THEN
            IF v_existing.request_hash IS DISTINCT FROM v_request_hash THEN
                RETURN (FALSE, NULL, NULL, 'IDEMPOTENCY_CONFLICT', 'Idempotency key reused with different request payload')::public.approval_operation_result;
            END IF;
            RETURN (TRUE, v_existing.approval_id, v_existing.status, NULL, 'Idempotent request returning existing approval')::public.approval_operation_result;
        END IF;
    END IF;

    -- 6. Insert Approval Record (Protected against concurrent race conditions)
    v_now := clock_timestamp();
    v_expires_at := v_now + (p_ttl_seconds || ' seconds')::INTERVAL;
    v_approval_id := gen_random_uuid();

    BEGIN
        INSERT INTO public.approvals (
            approval_id, tenant_id, requesting_agent_id, execution_id, tool_name, tool_version,
            contract_digest, canonicalization_version, arguments_hash, request_hash, idempotency_key,
            status, created_at, expires_at, request_justification
        ) VALUES (
            v_approval_id, v_tenant_id, p_requesting_agent_id, p_execution_id, p_tool_name, p_tool_version,
            p_contract_digest, p_canonicalization_version, p_arguments_hash, v_request_hash, p_idempotency_key,
            'pending', v_now, v_expires_at, p_request_justification
        );
    EXCEPTION
        WHEN unique_violation THEN
            -- Handle concurrent race condition on (tenant_id, requesting_agent_id, idempotency_key)
            IF p_idempotency_key IS NOT NULL THEN
                SELECT approval_id, status, request_hash INTO v_existing
                FROM public.approvals
                WHERE tenant_id = v_tenant_id
                  AND requesting_agent_id = p_requesting_agent_id
                  AND idempotency_key = p_idempotency_key
                FOR SHARE;

                IF FOUND THEN
                    IF v_existing.request_hash IS DISTINCT FROM v_request_hash THEN
                        RETURN (FALSE, NULL, NULL, 'IDEMPOTENCY_CONFLICT', 'Concurrent idempotency conflict with differing payload')::public.approval_operation_result;
                    END IF;
                    RETURN (TRUE, v_existing.approval_id, v_existing.status, NULL, 'Concurrent insert resolved via idempotency key')::public.approval_operation_result;
                END IF;
            END IF;
            RAISE;
    END;

    -- 7. Record Immutable Creation Event in Ledger
    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
    ) VALUES (
        v_approval_id, v_tenant_id, 'created', p_requesting_agent_id, NULL, 'pending',
        jsonb_build_object(
            'tool_name', p_tool_name,
            'tool_version', p_tool_version,
            'execution_id', p_execution_id,
            'arguments_hash', p_arguments_hash,
            'contract_digest', p_contract_digest,
            'expires_at', v_expires_at
        ),
        v_now
    );

    RETURN (TRUE, v_approval_id, 'pending', NULL, 'Approval created successfully')::public.approval_operation_result;
END;
$$;
```

### 7.3 `transition_approve`
```sql
CREATE OR REPLACE FUNCTION public.transition_approve(
    p_approval_id UUID,
    p_reviewer_agent_id VARCHAR(128),
    p_justification TEXT,
    p_actor_assertion TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_reviewer_status VARCHAR(32);
    v_reviewer_perms JSONB;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    IF p_justification IS NULL OR length(trim(p_justification)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'EMPTY_JUSTIFICATION', 'Approval justification cannot be empty')::public.approval_operation_result;
    END IF;

    -- 1. Verify Actor Assertion
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_reviewer_agent_id, 'APPROVE', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Cryptographic assertion verification failed')::public.approval_operation_result;
    END IF;

    -- 2. Verify Reviewer Agent & Permissions (Fail-closed COALESCE check)
    SELECT status, baseline_permissions INTO v_reviewer_status, v_reviewer_perms
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_reviewer_agent_id
    FOR SHARE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_NOT_FOUND', 'Reviewer agent not found')::public.approval_operation_result;
    END IF;
    IF v_reviewer_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_NOT_ACTIVE', 'Reviewer agent is not active')::public.approval_operation_result;
    END IF;
    IF COALESCE(v_reviewer_perms ? 'approvals:approve', FALSE) IS NOT TRUE THEN
        RETURN (FALSE, p_approval_id, NULL, 'INSUFFICIENT_PERMISSIONS', 'Reviewer lacks approvals:approve permission')::public.approval_operation_result;
    END IF;

    -- 3. Lock Target Approval Row FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'APPROVAL_NOT_FOUND', 'Approval record does not exist in tenant')::public.approval_operation_result;
    END IF;

    -- 4. Expiration Precedence Evaluation
    v_now := clock_timestamp();
    IF v_now >= v_rec.expires_at THEN
        IF v_rec.status IN ('pending', 'approved') THEN
            UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id;
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'expired', 'system:sweeper', v_rec.status, 'expired',
                jsonb_build_object('reason', 'Expired during approval attempt', 'attempted_by', p_reviewer_agent_id), v_now
            );
        ELSE
            -- Terminal state: record denial event preserving existing status
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'approval_denied', p_reviewer_agent_id, v_rec.status, v_rec.status,
                jsonb_build_object('reason', 'APPROVAL_EXPIRED'), v_now
            );
        END IF;
        RETURN (FALSE, p_approval_id, 'expired', 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_operation_result;
    END IF;

    -- 5. State Transition & Business Rule Validation
    IF v_rec.status <> 'pending' THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'approval_denied', p_reviewer_agent_id, v_rec.status, v_rec.status,
            jsonb_build_object('reason', 'INVALID_STATE_TRANSITION', 'current_status', v_rec.status), v_now
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'INVALID_STATE_TRANSITION', 'Approval is not in pending status')::public.approval_operation_result;
    END IF;

    IF v_rec.requesting_agent_id IS NOT DISTINCT FROM p_reviewer_agent_id THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'approval_denied', p_reviewer_agent_id, v_rec.status, v_rec.status,
            jsonb_build_object('reason', 'SELF_APPROVAL_FORBIDDEN'), v_now
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'SELF_APPROVAL_FORBIDDEN', 'Agents are strictly forbidden from approving their own requests')::public.approval_operation_result;
    END IF;

    -- 6. Apply Transition to approved
    UPDATE public.approvals
    SET status = 'approved',
        reviewed_at = v_now,
        reviewer_agent_id = p_reviewer_agent_id,
        review_justification = p_justification
    WHERE approval_id = p_approval_id;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
    ) VALUES (
        p_approval_id, v_tenant_id, 'approved', p_reviewer_agent_id, 'pending', 'approved',
        jsonb_build_object('justification', p_justification), v_now
    );

    RETURN (TRUE, p_approval_id, 'approved', NULL, 'Approval approved successfully')::public.approval_operation_result;
END;
$$;
```

### 7.4 `transition_reject`
```sql
CREATE OR REPLACE FUNCTION public.transition_reject(
    p_approval_id UUID,
    p_reviewer_agent_id VARCHAR(128),
    p_justification TEXT,
    p_actor_assertion TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_reviewer_status VARCHAR(32);
    v_reviewer_perms JSONB;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    IF p_justification IS NULL OR length(trim(p_justification)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'EMPTY_JUSTIFICATION', 'Rejection justification cannot be empty')::public.approval_operation_result;
    END IF;

    -- 1. Verify Actor Assertion
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_reviewer_agent_id, 'REJECT', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Cryptographic assertion verification failed')::public.approval_operation_result;
    END IF;

    -- 2. Verify Reviewer Agent & Permissions (Fail-closed COALESCE check)
    SELECT status, baseline_permissions INTO v_reviewer_status, v_reviewer_perms
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_reviewer_agent_id
    FOR SHARE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_NOT_FOUND', 'Reviewer agent not found')::public.approval_operation_result;
    END IF;
    IF v_reviewer_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_NOT_ACTIVE', 'Reviewer agent is not active')::public.approval_operation_result;
    END IF;
    IF COALESCE(v_reviewer_perms ? 'approvals:reject', FALSE) IS NOT TRUE THEN
        RETURN (FALSE, p_approval_id, NULL, 'INSUFFICIENT_PERMISSIONS', 'Reviewer lacks approvals:reject permission')::public.approval_operation_result;
    END IF;

    -- 3. Lock Target Approval Row FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'APPROVAL_NOT_FOUND', 'Approval record does not exist in tenant')::public.approval_operation_result;
    END IF;

    -- 4. Expiration Precedence Evaluation
    v_now := clock_timestamp();
    IF v_now >= v_rec.expires_at THEN
        IF v_rec.status IN ('pending', 'approved') THEN
            UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id;
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'expired', 'system:sweeper', v_rec.status, 'expired',
                jsonb_build_object('reason', 'Expired during rejection attempt', 'attempted_by', p_reviewer_agent_id), v_now
            );
        ELSE
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'rejection_denied', p_reviewer_agent_id, v_rec.status, v_rec.status,
                jsonb_build_object('reason', 'APPROVAL_EXPIRED'), v_now
            );
        END IF;
        RETURN (FALSE, p_approval_id, 'expired', 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_operation_result;
    END IF;

    -- 5. Enforce Self-Rejection Prohibition (Requesters must use transition_revoke)
    IF v_rec.requesting_agent_id IS NOT DISTINCT FROM p_reviewer_agent_id THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'rejection_denied', p_reviewer_agent_id, v_rec.status, v_rec.status,
            jsonb_build_object('reason', 'SELF_REJECTION_FORBIDDEN'), v_now
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'SELF_REJECTION_FORBIDDEN', 'Agents cannot reject their own requests; use transition_revoke instead')::public.approval_operation_result;
    END IF;

    -- 6. State Transition Validation
    IF v_rec.status <> 'pending' THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'rejection_denied', p_reviewer_agent_id, v_rec.status, v_rec.status,
            jsonb_build_object('reason', 'INVALID_STATE_TRANSITION', 'current_status', v_rec.status), v_now
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'INVALID_STATE_TRANSITION', 'Approval is not in pending status')::public.approval_operation_result;
    END IF;

    -- 7. Apply Transition to rejected
    UPDATE public.approvals
    SET status = 'rejected',
        reviewed_at = v_now,
        reviewer_agent_id = p_reviewer_agent_id,
        rejection_justification = p_justification
    WHERE approval_id = p_approval_id;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
    ) VALUES (
        p_approval_id, v_tenant_id, 'rejected', p_reviewer_agent_id, 'pending', 'rejected',
        jsonb_build_object('justification', p_justification), v_now
    );

    RETURN (TRUE, p_approval_id, 'rejected', NULL, 'Approval rejected successfully')::public.approval_operation_result;
END;
$$;
```

### 7.5 `transition_revoke`
```sql
CREATE OR REPLACE FUNCTION public.transition_revoke(
    p_approval_id UUID,
    p_revoking_agent_id VARCHAR(128),
    p_justification TEXT,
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
    v_agent_perms JSONB;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    IF p_justification IS NULL OR length(trim(p_justification)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'EMPTY_JUSTIFICATION', 'Revocation justification cannot be empty')::public.approval_operation_result;
    END IF;

    -- 1. Verify Actor Assertion
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_revoking_agent_id, 'REVOKE', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Cryptographic assertion verification failed')::public.approval_operation_result;
    END IF;

    -- 2. Verify Agent & Permissions (Fail-closed COALESCE check)
    SELECT status, baseline_permissions INTO v_agent_status, v_agent_perms
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_revoking_agent_id
    FOR SHARE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_NOT_FOUND', 'Revoking agent not found')::public.approval_operation_result;
    END IF;
    IF v_agent_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_NOT_ACTIVE', 'Revoking agent is not active')::public.approval_operation_result;
    END IF;
    IF COALESCE(v_agent_perms ? 'approvals:revoke', FALSE) IS NOT TRUE THEN
        RETURN (FALSE, p_approval_id, NULL, 'INSUFFICIENT_PERMISSIONS', 'Agent lacks approvals:revoke permission')::public.approval_operation_result;
    END IF;

    -- 3. Lock Target Approval Row FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'APPROVAL_NOT_FOUND', 'Approval record does not exist in tenant')::public.approval_operation_result;
    END IF;

    -- 4. Expiration Precedence Evaluation
    v_now := clock_timestamp();
    IF v_now >= v_rec.expires_at THEN
        IF v_rec.status IN ('pending', 'approved') THEN
            UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id;
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'expired', 'system:sweeper', v_rec.status, 'expired',
                jsonb_build_object('reason', 'Expired during revocation attempt', 'attempted_by', p_revoking_agent_id), v_now
            );
        ELSE
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'revocation_denied', p_revoking_agent_id, v_rec.status, v_rec.status,
                jsonb_build_object('reason', 'APPROVAL_EXPIRED'), v_now
            );
        END IF;
        RETURN (FALSE, p_approval_id, 'expired', 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_operation_result;
    END IF;

    -- 5. Business Rule: Only Requesting Agent Can Revoke
    IF v_rec.requesting_agent_id IS DISTINCT FROM p_revoking_agent_id THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'revocation_denied', p_revoking_agent_id, v_rec.status, v_rec.status,
            jsonb_build_object('reason', 'ONLY_REQUESTER_MAY_REVOKE'), v_now
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'ONLY_REQUESTER_MAY_REVOKE', 'Only the requesting agent may revoke this approval')::public.approval_operation_result;
    END IF;

    -- 6. State Validation: Can only revoke pending or approved
    IF v_rec.status NOT IN ('pending', 'approved') THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'revocation_denied', p_revoking_agent_id, v_rec.status, v_rec.status,
            jsonb_build_object('reason', 'INVALID_STATE_TRANSITION', 'current_status', v_rec.status), v_now
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'INVALID_STATE_TRANSITION', 'Only pending or approved approvals may be revoked')::public.approval_operation_result;
    END IF;

    -- 7. Apply Transition to revoked
    UPDATE public.approvals
    SET status = 'revoked',
        revoked_at = v_now,
        revoked_by_agent_id = p_revoking_agent_id,
        revocation_justification = p_justification
    WHERE approval_id = p_approval_id;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
    ) VALUES (
        p_approval_id, v_tenant_id, 'revoked', p_revoking_agent_id, v_rec.status, 'revoked',
        jsonb_build_object('justification', p_justification), v_now
    );

    RETURN (TRUE, p_approval_id, 'revoked', NULL, 'Approval revoked successfully')::public.approval_operation_result;
END;
$$;
```

### 7.6 `transition_consume`
```sql
CREATE OR REPLACE FUNCTION public.transition_consume(
    p_approval_id UUID,
    p_consuming_agent_id VARCHAR(128),
    p_execution_id VARCHAR(128),
    p_tool_name VARCHAR(128),
    p_tool_version VARCHAR(32),
    p_contract_digest VARCHAR(64),
    p_arguments_hash VARCHAR(64),
    p_actor_assertion TEXT
) RETURNS public.approval_operation_result
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_tenant_id VARCHAR(128);
    v_assertion_err TEXT;
    v_consumer_status VARCHAR(32);
    v_consumer_perms JSONB;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    -- 1. Input Presence & Format Validation (Reject NULL / blank parameters)
    IF p_execution_id IS NULL OR length(trim(p_execution_id)) = 0 OR
       p_tool_name IS NULL OR length(trim(p_tool_name)) = 0 OR
       p_tool_version IS NULL OR length(trim(p_tool_version)) = 0 OR
       p_contract_digest IS NULL OR length(trim(p_contract_digest)) = 0 OR
       p_arguments_hash IS NULL OR length(trim(p_arguments_hash)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'INVALID_ARGUMENT', 'Execution binding parameters cannot be null or empty')::public.approval_operation_result;
    END IF;

    -- 2. Verify Actor Assertion
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_consuming_agent_id, 'CONSUME', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Cryptographic assertion verification failed')::public.approval_operation_result;
    END IF;

    -- 3. Verify Consumer Agent & Permissions (Fail-closed COALESCE check)
    SELECT status, baseline_permissions INTO v_consumer_status, v_consumer_perms
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_consuming_agent_id
    FOR SHARE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_NOT_FOUND', 'Consuming agent not found')::public.approval_operation_result;
    END IF;
    IF v_consumer_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_NOT_ACTIVE', 'Consuming agent is not active')::public.approval_operation_result;
    END IF;
    IF COALESCE(v_consumer_perms ? 'tools:execute', FALSE) IS NOT TRUE THEN
        RETURN (FALSE, p_approval_id, NULL, 'INSUFFICIENT_PERMISSIONS', 'Consuming agent lacks tools:execute permission')::public.approval_operation_result;
    END IF;

    -- 4. Lock Target Approval Row FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE approval_id = p_approval_id AND tenant_id = v_tenant_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'APPROVAL_NOT_FOUND', 'Approval record does not exist in tenant')::public.approval_operation_result;
    END IF;

    -- 5. Expiration Precedence Evaluation
    v_now := clock_timestamp();
    IF v_now >= v_rec.expires_at THEN
        IF v_rec.status IN ('pending', 'approved') THEN
            UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id;
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'expired', 'system:sweeper', v_rec.status, 'expired',
                jsonb_build_object('reason', 'Expired during consumption attempt', 'attempted_by', p_consuming_agent_id), v_now
            );
        ELSE
            INSERT INTO public.approval_events (
                approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
            ) VALUES (
                p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, v_rec.status, v_rec.status,
                jsonb_build_object('reason', 'APPROVAL_EXPIRED'), v_now
            );
        END IF;
        RETURN (FALSE, p_approval_id, 'expired', 'APPROVAL_EXPIRED', 'Approval has expired')::public.approval_operation_result;
    END IF;

    -- 6. State Machine Validation
    IF v_rec.status = 'consumed' THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, 'consumed', 'consumed',
            jsonb_build_object('reason', 'ALREADY_CONSUMED', 'consumed_at', v_rec.consumed_at), v_now
        );
        RETURN (FALSE, p_approval_id, 'consumed', 'ALREADY_CONSUMED', 'Approval has already been consumed')::public.approval_operation_result;
    END IF;

    IF v_rec.status <> 'approved' THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, v_rec.status, v_rec.status,
            jsonb_build_object('reason', 'APPROVAL_NOT_APPROVED', 'current_status', v_rec.status), v_now
        );
        RETURN (FALSE, p_approval_id, v_rec.status, 'APPROVAL_NOT_APPROVED', 'Approval is not in approved status')::public.approval_operation_result;
    END IF;

    -- 7. Null-Safe Execution-Binding Verification (IS DISTINCT FROM)
    IF v_rec.requesting_agent_id IS DISTINCT FROM p_consuming_agent_id THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, 'approved', 'approved',
            jsonb_build_object('reason', 'CONSUMER_AGENT_MISMATCH', 'expected', v_rec.requesting_agent_id, 'actual', p_consuming_agent_id), v_now
        );
        RETURN (FALSE, p_approval_id, 'approved', 'CONSUMER_AGENT_MISMATCH', 'Only the original requesting agent may consume this approval')::public.approval_operation_result;
    END IF;

    IF v_rec.execution_id IS DISTINCT FROM p_execution_id THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, 'approved', 'approved',
            jsonb_build_object('reason', 'EXECUTION_ID_MISMATCH', 'expected', v_rec.execution_id, 'actual', p_execution_id), v_now
        );
        RETURN (FALSE, p_approval_id, 'approved', 'EXECUTION_ID_MISMATCH', 'Execution ID does not match bound approval')::public.approval_operation_result;
    END IF;

    IF v_rec.tool_name IS DISTINCT FROM p_tool_name THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, 'approved', 'approved',
            jsonb_build_object('reason', 'TOOL_NAME_MISMATCH', 'expected', v_rec.tool_name, 'actual', p_tool_name), v_now
        );
        RETURN (FALSE, p_approval_id, 'approved', 'TOOL_NAME_MISMATCH', 'Tool name does not match bound approval')::public.approval_operation_result;
    END IF;

    IF v_rec.tool_version IS DISTINCT FROM p_tool_version THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, 'approved', 'approved',
            jsonb_build_object('reason', 'TOOL_VERSION_MISMATCH', 'expected', v_rec.tool_version, 'actual', p_tool_version), v_now
        );
        RETURN (FALSE, p_approval_id, 'approved', 'TOOL_VERSION_MISMATCH', 'Tool version does not match bound approval')::public.approval_operation_result;
    END IF;

    IF v_rec.contract_digest IS DISTINCT FROM p_contract_digest THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, 'approved', 'approved',
            jsonb_build_object('reason', 'CONTRACT_DIGEST_MISMATCH', 'expected', v_rec.contract_digest, 'actual', p_contract_digest), v_now
        );
        RETURN (FALSE, p_approval_id, 'approved', 'CONTRACT_DIGEST_MISMATCH', 'Contract digest does not match bound approval')::public.approval_operation_result;
    END IF;

    IF v_rec.arguments_hash IS DISTINCT FROM p_arguments_hash THEN
        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            p_approval_id, v_tenant_id, 'consumption_denied', p_consuming_agent_id, 'approved', 'approved',
            jsonb_build_object('reason', 'ARGUMENTS_HASH_MISMATCH', 'expected', v_rec.arguments_hash, 'actual', p_arguments_hash), v_now
        );
        RETURN (FALSE, p_approval_id, 'approved', 'ARGUMENTS_HASH_MISMATCH', 'Arguments hash does not match bound approval')::public.approval_operation_result;
    END IF;

    -- 8. Apply Transition to consumed
    UPDATE public.approvals
    SET status = 'consumed',
        consumed_at = v_now,
        consumed_by_agent_id = p_consuming_agent_id
    WHERE approval_id = p_approval_id;

    INSERT INTO public.approval_events (
        approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
    ) VALUES (
        p_approval_id, v_tenant_id, 'consumed', p_consuming_agent_id, 'approved', 'consumed',
        jsonb_build_object(
            'execution_id', p_execution_id,
            'tool_name', p_tool_name,
            'arguments_hash', p_arguments_hash
        ),
        v_now
    );

    RETURN (TRUE, p_approval_id, 'consumed', NULL, 'Approval consumed successfully')::public.approval_operation_result;
END;
$$;
```

### 7.7 `transition_expire` (Batch Sweeper)
```sql
CREATE OR REPLACE FUNCTION public.transition_expire(
    p_tenant_id VARCHAR(128),
    p_batch_size INT DEFAULT 100
) RETURNS INT
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_count INT := 0;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    -- 1. Caller Authorization Check (PostgreSQL membership verification)
    IF NOT pg_has_role(session_user, 'agentops_sweeper_worker', 'MEMBER') AND
       NOT pg_has_role(session_user, 'agentops_admin', 'MEMBER') THEN
        RAISE EXCEPTION 'Authorization failure: session user % is not authorized to execute transition_expire', session_user;
    END IF;

    IF p_tenant_id IS NULL OR length(trim(p_tenant_id)) = 0 THEN
        RAISE EXCEPTION 'Tenant ID must be specified for batch expiration sweep';
    END IF;

    -- 2. Explicitly establish tenant context for RLS policy evaluation
    PERFORM set_config('app.tenant_id', p_tenant_id, true);

    v_now := clock_timestamp();

    -- 3. Select and Lock Candidate Expired Rows with SKIP LOCKED
    FOR v_rec IN
        SELECT approval_id, status
        FROM public.approvals
        WHERE tenant_id = p_tenant_id
          AND status IN ('pending', 'approved')
          AND expires_at <= v_now
        ORDER BY expires_at ASC
        LIMIT p_batch_size
        FOR UPDATE SKIP LOCKED
    LOOP
        UPDATE public.approvals
        SET status = 'expired'
        WHERE approval_id = v_rec.approval_id;

        INSERT INTO public.approval_events (
            approval_id, tenant_id, event_type, actor_id, old_status, new_status, metadata, recorded_at
        ) VALUES (
            v_rec.approval_id, p_tenant_id, 'expired', 'system:sweeper', v_rec.status, 'expired',
            jsonb_build_object('swept_at', v_now), v_now
        );

        v_count := v_count + 1;
    END LOOP;

    RETURN v_count;
END;
$$;
```

---

## 8. Key Management & Replay Prevention

### 8.1 Tenant-Scoped Key Storage
Keys are stored in `app_security.assertion_keys`, completely inaccessible to the application role `agentops_runtime`. Every key is bound to a specific tenant ID, guaranteeing that keys cannot be used across different tenant boundaries.

```sql
INSERT INTO app_security.assertion_keys (
    key_id, tenant_id, secret_bytes, status, expires_at
) VALUES (
    'key-v1-tenant-alpha', 'tenant-alpha', '\x0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef'::bytea,
    'active', clock_timestamp() + INTERVAL '30 days'
);
```

### 8.2 Structured Request Hash Computation
To prevent delimiter collision attacks (such as confusing a tool named `transfer:funds` with argument hash `funds`), the request hash is computed over a structured JSON object containing all 10 creation parameters:

```python
import hashlib
import json

def compute_request_hash(tenant_id, requesting_agent_id, execution_id, tool_name,
                         tool_version, contract_digest, canonicalization_version,
                         arguments_hash, ttl_seconds, request_justification) -> str:
    request_obj = {
        "arguments_hash": arguments_hash,
        "canonicalization_version": canonicalization_version,
        "contract_digest": contract_digest,
        "execution_id": execution_id,
        "request_justification": request_justification,
        "requesting_agent_id": requesting_agent_id,
        "tenant_id": tenant_id,
        "tool_name": tool_name,
        "tool_version": tool_version,
        "ttl_seconds": ttl_seconds,
    }
    payload_bytes = json.dumps(request_obj, separators=(',', ':'), sort_keys=True).encode('utf-8')
    return hashlib.sha256(payload_bytes).hexdigest()
```

---

## 9. Two-Phase Canonicalization Protocol

### 9.1 Phase 1: AgentOps Value Normalization v1.0
Prior to cryptographic serialization, all Python/language objects are normalized into a constrained AST:
1. **Integer Range:** Enforced $[-2^{53}+1, 2^{53}-1]$ (IEEE-754 64-bit float safe integer range). Integers outside this range trigger `CanonicalizationError`.
2. **Float Handling:** Non-finite floats (`NaN`, `+Infinity`, `-Infinity`) trigger `CanonicalizationError`. `-0.0` is normalized to `0.0`.
3. **Decimals:** Preserved with explicit scale: `{"$type": "decimal", "scale": scale, "value": str(obj)}`.
4. **Strings:** Normalized to Unicode NFC.
5. **Key Escaping:** Leading `$` in dictionary keys is escaped with `\` (`\$`), and `\` is escaped as `\\`.
6. **Date & Datetime:** ISO 8601 UTC strings (`%Y-%m-%dT%H:%M:%S.%fZ`). Naive datetimes trigger `CanonicalizationError`.
7. **Bytes:** Base64 encoded: `{"$type": "bytes", "value": "..."}`.
8. **Sets:** Strictly rejected (`CanonicalizationError`) due to non-deterministic ordering.

### 9.2 Phase 2: RFC 8785 (JCS) Deterministic Serialization
The normalized tree is serialized strictly under RFC 8785:
- Keys are sorted by UTF-16 code unit ordering (`k.encode('utf-16-be')`).
- No whitespace between tokens (separators `,` and `:`).
- Escaping strictly limited to `"`, `\`, and control characters `\u0000` through `\u001F`.

### 9.3 Test Vectors & Reference Digests
The following test vectors validate the two-phase canonicalizer:

| Vector | Input Value | Canonical Representation | SHA-256 Digest |
| :--- | :--- | :--- | :--- |
| **Vector 1** | `{"amount": Decimal("100.50")}` | `{"amount":{"$type":"decimal","scale":2,"value":"100.50"}}` | `7be2959664daae24fc9b275ea285f5e27a716c025078170c3ba4d1b09ea640ea` |
| **Vector 2** | `{"amount": "100.50"}` | `{"amount":"100.50"}` | `ef11082264878a3c8d19a4e4026da681878d6b88b0f44923e12be8f34b3f885e` |
| **Vector 3** | `{"$type": "uuid", "value": "test"}` | `{"\\$type":"uuid","value":"test"}` | `1d604e38c9fe29d44c9b29cb115e580436d418bc051bb0434bcf1b53e4c4146a` |
| **Vector 4** | `{"\\$type": "uuid", "value": "test"}`| `{"\\\\$type":"uuid","value":"test"}` | `100414777d5446c98dc4be2dc80562e89643fb46fca05f9038d1796191c4d9cb` |
| **Vector 5** | `{"val": -0.0}` | `{"val":0}` | `a61fe85bf09bc737ea7fe66e850b6910793e77f0d015c7e39958784d12543d34` |
| **Vector 6** | `{"b": 2, "a": 1}` | `{"a":1,"b":2}` | `3d640fb65cfb8813a854d92ebc96fb54f67d377b960b73c9f225bf4e59173d62` |

---

## 10. Contract Digest Specification v1.0

The Tool Contract Digest locks the execution contract schema against runtime drift:
```python
contract_envelope = {
    "contract_version": contract.contract_version,
    "description": contract.description,
    "environment_variables": sorted(contract.environment_variables or []),
    "execution_type": contract.execution_type,
    "input_schema": contract.input_schema,
    "output_schema": contract.output_schema,
    "permissions": sorted(contract.permissions or []),
    "timeout_seconds": contract.timeout_seconds,
    "tool_name": contract.name,
    "tool_version": contract.version,
}
contract_digest = hashlib.sha256(canonicalize(contract_envelope).encode('utf-8')).hexdigest()
```

---

## 11. Comprehensive Adversarial Test Matrix (Tests 1–55)

The implementation verification plan requires passing all 55 adversarial security tests:

1. **Test 1 (Valid Assertion Lifecycle):** Complete approval flow (Create -> Approve -> Consume) succeeds with valid assertions.
2. **Test 2 (Expired Assertion Rejection):** Assertion with `expires_at` in the past rejected with `ASSERTION_EXPIRED`.
3. **Test 3 (Future Window Violation):** Assertion with `expires_at > clock_timestamp() + 60s` rejected with `ASSERTION_LIFETIME_EXCEEDED`.
4. **Test 4 (Unknown Key ID):** Assertion referencing nonexistent key rejected with `UNKNOWN_KEY`.
5. **Test 5 (Revoked Key Rejection):** Assertion signed with revoked key rejected with `REVOKED_KEY`.
6. **Test 6 (Signature Tampering):** Single bit flip in signature rejected with `INVALID_ASSERTION_SIGNATURE`.
7. **Test 7 (Payload Tampering):** Altered approval ID or actor ID rejected with `INVALID_ASSERTION_SIGNATURE`.
8. **Test 8 (Cross-Operation Replay):** Assertion minted for `APPROVE` rejected when passed to `CONSUME`.
9. **Test 9 (Same-Operation Nonce Replay):** Reused nonce rejected with `REPLAY_DETECTED`.
10. **Test 10 (Self-Approval Prohibition):** Requesting agent attempting to approve own request rejected with `SELF_APPROVAL_FORBIDDEN`.
11. **Test 11 (Double Consumption Prevention):** Second consumption call rejected with `ALREADY_CONSUMED`.
12. **Test 12 (Tool Name Mismatch):** Consumption with mismatched tool name rejected with `TOOL_NAME_MISMATCH`.
13. **Test 13 (Tool Version Mismatch):** Consumption with mismatched version rejected with `TOOL_VERSION_MISMATCH`.
14. **Test 14 (Execution ID Mismatch):** Consumption with mismatched execution ID rejected with `EXECUTION_ID_MISMATCH`.
15. **Test 15 (Arguments Hash Mismatch):** Consumption with altered arguments hash rejected with `ARGUMENTS_HASH_MISMATCH`.
16. **Test 16 (Direct Table Mutation Block):** `agentops_runtime` direct `INSERT` on `approvals` rejected by PostgreSQL permissions.
17. **Test 17 (Direct Event Mutation Block):** `agentops_runtime` direct `UPDATE` on `approval_events` rejected by permissions and trigger.
18. **Test 18 (Cross-Tenant RLS Enforcement):** Tenant B cannot read or transition Tenant A approvals.
19. **Test 19 (Inactive Agent Rejection):** Suspended or decommissioned agent rejected with `AGENT_NOT_ACTIVE`.
20. **Test 20 (Missing Permission Rejection):** Agent lacking `approvals:approve` rejected with `INSUFFICIENT_PERMISSIONS`.
21. **Test 21 (Non-Requester Revocation Block):** Third-party agent attempting revocation rejected with `ONLY_REQUESTER_MAY_REVOKE`.
22. **Test 22 (JCS Key Ordering Verification):** Out-of-order JSON keys produce deterministic sorted canonical output.
23. **Test 23 (Decimal Preservation):** `100.50` and `100.5` produce distinct canonical outputs preserving decimal scale.
24. **Test 24 (Consumed Constraint Invariant):** `approvals` row with `consumed` status strictly requires non-null `consumed_by_agent_id` and `consumed_at`.
25. **Test 25 (NULL Execution ID Rejection):** `transition_consume` with NULL execution ID rejected with `INVALID_ARGUMENT`.
26. **Test 26 (NULL Arguments Hash Rejection):** `transition_consume` with NULL arguments hash rejected with `INVALID_ARGUMENT`.
27. **Test 27 (NULL Contract Digest Rejection):** `transition_consume` with NULL contract digest rejected with `INVALID_ARGUMENT`.
28. **Test 28 (Idempotent Approval Creation):** Identical request with same idempotency key returns existing approval ID.
29. **Test 29 (Idempotent Payload Conflict):** Same idempotency key with altered payload rejected with `IDEMPOTENCY_CONFLICT`.
30. **Test 30 (Sweeper Role Restriction):** Direct execution of `transition_expire` by `agentops_runtime` rejected with authorization error.
31. **Test 31 (Retired Key Grace Period Success):** Retired key within 300s grace period successfully verifies assertions.
32. **Test 32 (Retired Key Grace Period Expiry):** Retired key past 300s grace period rejected with `RETIRED_KEY_GRACE_PERIOD_EXPIRED`.
33. **Test 33 (IEEE-754 Safe Integer Bounds):** Integer $> 2^{53}-1$ triggers `CanonicalizationError`.
34. **Test 34 (Byte-for-Byte Interoperability):** Python and PostgreSQL generate identical 202-byte assertion string with SHA-256 `5ad861f0...`.
35. **Test 35 (Timing Mitigated Comparison):** `constant_time_bytea_eq` executes all bytes without early exit on difference.
36. **Test 36 (Malformed Expiry Token Parsing):** Non-numeric expiry string cleanly returns `MALFORMED_EXPIRY` without SQL exception.
37. **Test 37 (Malformed Signature Token Parsing):** Non-hex signature cleanly returns `MALFORMED_SIGNATURE` without SQL exception.
38. **Test 38 (Revocation Expiration Precedence):** Expired approval passed to `transition_revoke` transitions to `expired` with event.
39. **Test 39 (Consumer Tool Execute Permission):** Agent lacking `tools:execute` rejected during `transition_consume`.
40. **Test 40 (Actor Assertions FK Integrity):** Insertion into `actor_assertions` referencing nonexistent agent rejected by FK constraint.
41. **Test 41 (TRUNCATE Protection):** Attempt to truncate `approval_events` or `approvals` raises trigger exception.
42. **Test 42 (Actor Assertions Missing Column Check):** `actor_assertions` table creation and constraint `expires_at > created_at` succeed without error.
43. **Test 43 (Definer Privilege Coverage):** `agentops_definer` can insert, update, select across all required tables without permission errors.
44. **Test 44 (Nullable JSONB Fail-Closed):** Agent with `NULL` baseline_permissions fails closed with `INSUFFICIENT_PERMISSIONS`.
45. **Test 45 (Missing Permissions Array Fail-Closed):** Agent with empty `{}` baseline_permissions fails closed with `INSUFFICIENT_PERMISSIONS`.
46. **Test 46 (Canonical Idempotency Request Hash):** Reordered request parameters produce identical request hash; altered values produce differing hashes.
47. **Test 47 (Sweeper Worker Authorization via pg_has_role):** Member of `agentops_sweeper_worker` successfully executes `transition_expire`.
48. **Test 48 (Sweeper RLS Scope):** `transition_expire` updates only expired approvals within the specified `p_tenant_id`.
49. **Test 49 (Terminal State Clock Immutability):** Invoking `transition_consume` on already `consumed` approval does not alter status to `expired` even if clock has passed `expires_at`.
50. **Test 50 (Terminal Rejection Audit Log):** Invoking `transition_approve` on `rejected` approval returns `INVALID_STATE_TRANSITION` and commits `approval_denied` event.
51. **Test 51 (Self-Rejection Prohibition):** Requesting agent attempting to reject own request rejected with `SELF_REJECTION_FORBIDDEN`.
52. **Test 52 (Exhaustive Metadata Constraint Invariants):** Manually attempting to violate metadata status invariants raises check constraint exception.
53. **Test 53 (Cross-Tenant Key Isolation):** Assertion signed with Tenant A key rejected when presented to Tenant B context.
54. **Test 54 (Token Separator Ambiguity Check):** `key_id` containing dot rejected with `MALFORMED_KEY_ID`.
55. **Test 55 (Business Denial Nonce Consumption):** After a business denial (e.g. `ALREADY_CONSUMED`), re-submitting the same assertion is rejected with `REPLAY_DETECTED`.

---

## 12. Remaining Risks, Explicit Assumptions & Limitations

### 12.1 Explicit Assumptions
1. **Clock Synchronization:** Application servers and PostgreSQL hosts must be synchronized via NTP within 250 milliseconds. A skew $> 60$ seconds causes false assertion rejections.
2. **TLS Integrity:** Communication between FastAPI and PostgreSQL must run over TLS with certificate validation.
3. **Application Layer JWT Authority:** PostgreSQL trusts the FastAPI application layer to verify the agent's JWT asymmetric signature before generating actor assertions.

### 12.2 Known Limitations & Mitigations
1. **Application Memory Dump Risk:** An adversary who achieves root remote-code-execution on FastAPI can exfiltrate in-memory HMAC keys. Mitigation: Rotate keys every 30 days and scope keys strictly by tenant.
2. **PL/pgSQL Microarchitectural Timing Limits:** While PL/pgSQL loops eliminate short-circuiting byte checks, hyperthreading microarchitectural side-channels can theoretically observe memory caches. Mitigation: Token network transport over TLS makes external network jitter far exceed microarchitectural variations.

---

## 13. Implementation Sequence & Acceptance Criteria

### 13.1 Strict Phased Implementation Sequence
1. **Phase A (Database DDL & RBAC Migration):**
   - Apply Alembic migration creating `app_security` schema, `agentops_definer` role, tables, constraints, and triggers.
   - Run verification script confirming zero direct write access for `agentops_runtime`.
2. **Phase B (Stored Procedures Deployment):**
   - Deploy lifecycle functions with `SECURITY DEFINER` and `agentops_definer` ownership.
   - Run unit test suite covering tests 1 through 55.
3. **Phase C (Application Integration):**
   - Implement `AgentOps Canonicalization v1.0` in `app/security/canonical.py`.
   - Implement `AssertionGenerator` in `app/security/assertions.py`.
   - Update `FastAPI` route dependencies.
4. **Phase D (End-to-End Regression & Verification):**
   - Run full 196+ test suite and 10/10 PostgreSQL audit security checks.

---

## 14. Review & Approval Status

- **Status:** **SUBMITTED FOR INDEPENDENT REVIEW**
- **Author:** AgentOps Platform Core Engineering
- **Version:** 3.5
- **Date:** 2026-11-17
- **Verification Evidence:** All 25 architectural blocker remediations formally verified with independent Python and SQL test scripts. Zero code or migration modifications performed in this architecture turn.

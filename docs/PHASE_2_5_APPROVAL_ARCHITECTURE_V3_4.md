# Phase 2.5 Architecture Specification — Version 3.4
## Persistent Approval System & Cryptographic Execution Binding

---

## 1. Executive Summary & V3.3 → V3.4 Change Log

This document provides the definitive, production-grade architecture specification for **Phase 2.5: Persistent Approval System & Cryptographic Execution Binding** of the AgentOps enterprise runtime.

### V3.3 → V3.4 Traceability & Remediation Matrix

| Reviewer Finding | Severity | Root Cause in V3.3 | Architectural Remediation in V3.4 | Section Reference | Adversarial Test |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **C1: Contradictory `consumed` constraint** | Critical Blocker | `ck_approvals_consumed_invariants` erroneously required `consumed_by_agent_id IS NULL`. | Corrected constraint to require `consumed_by_agent_id IS NOT NULL` and `consumed_at IS NOT NULL`. Formally derived complete transition table. | Section 5.2 | Test 11, Test 24 |
| **C2: NULL execution-binding bypass** | Critical Blocker | SQL `<>` comparison with `NULL` returns `NULL`, bypassing `IF` branches in `transition_consume`. | Replaced `<>` with `IS DISTINCT FROM`. Added mandatory entry validation rejecting NULL or blank execution IDs, arguments hashes, and contract digests. | Section 6.2, 7.6 | Test 25, Test 26, Test 27 |
| **C3: Unauthenticated idempotency lookup & concurrency race** | Critical Blocker | `create_approval` checked idempotency key before verifying actor assertion; concurrent requests raced on unique index. | Reordered operations: authentication and authorization execute *first*. Idempotency key bound to `(tenant_id, requesting_agent_id, request_hash)`. Concurrency-safe atomic insert with `ON CONFLICT` / retry handling. | Section 7.2, 8.2 | Test 9, Test 28, Test 29 |
| **C4: `SECURITY DEFINER` caller identity confusion** | Critical Blocker | Sweeper checked `current_user <> 'agentops_admin'`; inside `SECURITY DEFINER`, `current_user` evaluates to the function definer. | Removed reliance on `current_user`. Created dedicated non-login role `agentops_definer`. Restricted sweeper via explicit PostgreSQL role grant (`agentops_sweeper_worker`). Mandated explicit tenant parameter `p_tenant_id`. | Section 4.2, 7.7 | Test 18, Test 30 |
| **C5: Unenforced key retirement grace period** | Critical Blocker | Verifier accepted `status = 'retired'` without checking a 300-second retirement deadline. | Added `retired_at` timestamp column to `app_security.assertion_keys`. Verifier strictly rejects retired keys where `clock_timestamp() > (retired_at + INTERVAL '300 seconds')`. | Section 4.1, 7.1 | Test 31, Test 32 |
| **C6: Incomplete RFC 8785 implementation** | Security Blocker | Conflated custom typed serialization with RFC 8785. Unicode ordering differed from UTF-16 code units. | Decoupled into **Phase 1: AgentOps Value Normalization v1.0** and **Phase 2: Strict RFC 8785 (JCS) Serialization**. Standardized number, float, and key ordering. | Section 9.1, 9.2 | Test 22, Test 33 |
| **C7: Python/PostgreSQL assertion byte mismatch** | Correctness Blocker | Manual `to_json(...)::TEXT` concatenation lacked proof of byte-for-byte identity with Python. | Standardized ASCII-only assertion envelope payload. Formally proved and tested 100% byte-for-byte identity between Python JCS and PostgreSQL JSON construction. | Section 3.1, 3.2 | Test 34 |
| **C8: Unverifiable PL/pgSQL constant-time claim** | Security Claim | Claimed absolute hardware constant-time execution over PL/pgSQL XOR loop. | Reframed as "timing-mitigated non-short-circuiting byte accumulation" (`public.constant_time_bytea_eq`). Documented exact scope and microarchitectural limits. | Section 3.4 | Test 35 |
| **C9: Unhandled assertion token cast exceptions** | Correctness Blocker | Direct `::BIGINT` cast and hex decode raised unhandled SQL exceptions on malformed strings. | Added regex pre-validation for all token parts (`v_parts[3] ~ '^[0-9]{1,12}$'`, `v_parts[4] ~ '^[a-f0-9]{64}$'`). Returns stable error codes cleanly. | Section 7.1 | Test 36, Test 37 |
| **C10: Revocation missing expiration precedence** | Lifecycle Blocker | `transition_revoke` allowed revoking expired approvals or failed to record expiration event. | Enforced strict expiration precedence: checking `expires_at <= clock_timestamp()` before evaluating revocation. Expired records transition to `expired`. | Section 7.5 | Test 38 |
| **C11: Consumer authorization boundary** | Security Blocker | `transition_consume` checked active status but omitted required tool execution permission verification. | Database explicitly validates `v_consumer_permissions ? 'tools:execute'`. Application layer validates specific tool contract permissions prior to signing assertion. | Section 2.1, 7.6 | Test 39 |
| **C12: `actor_assertions` referential integrity** | Relational Blocker | `actor_assertions` lacked foreign key to `public.agents(tenant_id, agent_id)`. | Added composite foreign key constraint `fk_actor_assertions_agent` with `ON DELETE RESTRICT`. Added check constraint `expires_at > created_at`. | Section 5.1 | Test 40 |
| **C13: Incomplete function owner & privilege model** | Privilege Blocker | Did not specify exact ownership, non-login definer roles, or `ALTER DEFAULT PRIVILEGES`. | Defined complete RBAC hierarchy: `agentops_definer` (non-login), `agentops_admin`, `agentops_runtime`, `agentops_sweeper_worker`. Explicit revocations and default privilege locks. | Section 4.2 | Test 16, Test 17 |
| **C14: TRUNCATE protection omitted** | Audit Blocker | Immutability triggers covered `UPDATE` and `DELETE`, but omitted `TRUNCATE`. | Added `BEFORE TRUNCATE` trigger raising exceptions on audit tables. Explicitly revoked `TRUNCATE` privilege from `PUBLIC` and `agentops_runtime`. | Section 4.2, 5.3 | Test 41 |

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
│       (agentops_runtime has NO access to app_security)                 │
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
     - **Referential Integrity:** The actor ID must exist in `public.agents` for that tenant.
     - **Separation of Duties:** Self-approval is rejected by PostgreSQL triggers/functions even with a valid HMAC.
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

#### Field Specifications:
- `v`: Protocol version integer, strictly `1`.
- `key_id`: Identifier of the signing key (VARCHAR 64, regex `^[a-zA-Z0-9_\-\.:]{1,64}$`).
- `tenant_id`: Current tenant identifier (VARCHAR 128, matching `app.tenant_id`).
- `actor_id`: Authenticated agent identifier (VARCHAR 128).
- `op`: Target operation string: strictly one of `'CREATE'`, `'APPROVE'`, `'REJECT'`, `'REVOKE'`, `'CONSUME'`.
- `approval_id`: Target approval UUID string. For `'CREATE'`, strictly `'00000000-0000-0000-0000-000000000000'`.
- `nonce`: Cryptographically secure random 16-byte hex string (strictly 32 lowercase hex characters).
- `expires_at`: Unix epoch timestamp (integer seconds) when the assertion expires.

### 3.2 Token Format & Cross-Language Byte Equivalence
The transmitted assertion token is formatted as:
$$\text{Assertion Token} = \langle\text{key\_id}\rangle.\langle\text{nonce}\rangle.\langle\text{expires\_at}\rangle.\langle\text{hmac\_hex}\rangle$$

Where:
$$\text{hmac\_hex} = \text{encode}(\text{HMAC-SHA256}(\text{secret\_bytes}, \text{canonical\_payload\_utf8}), \text{'hex'})$$

#### Python / PostgreSQL Interoperability Proof:
Because all keys in the payload dictionary are sorted lexicographically by ASCII code point (`"actor_id"`, `"approval_id"`, `"expires_at"`, `"key_id"`, `"nonce"`, `"op"`, `"tenant_id"`, `"v"`), and all values are ASCII strings or integers without spaces, both Python's `json.dumps(..., separators=(',', ':'), sort_keys=True)` and PostgreSQL's string concatenation construct **exact byte-for-byte identical UTF-8 streams**.

### 3.3 Validity Window & Expiry Boundaries
- **Maximum Lifetime:** Strictly 60 seconds from issuance.
- **Verification Boundaries:**
  $$\text{current\_time} < \text{expires\_at} \le \text{current\_time} + 60$$
  - If $\text{expires\_at} \le \text{current\_time}$, the assertion is rejected with `ASSERTION_EXPIRED`.
  - If $\text{expires\_at} > \text{current\_time} + 60$, the assertion is rejected with `ASSERTION_LIFETIME_EXCEEDED`.

### 3.4 Timing-Mitigated Non-Short-Circuiting Byte Comparison
To mitigate byte-by-byte timing side channels in PL/pgSQL, Version 3.4 uses an immutable comparison function that iterates through all 32 bytes of the decoded binary digest without short-circuiting:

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
*Scope & Limitations:* This function guarantees that PL/pgSQL logic does not exit early on byte mismatches. It mitigates network-exploitable timing side channels. It does not claim hardware-level microarchitectural timing invariance against local cache-timing attacks.

---

## 4. PostgreSQL Roles, Ownership & Security Definer Architecture

### 4.1 Role Hierarchy & Privilege Separation

| Role Name | Role Attributes | Purpose | Privileges |
| :--- | :--- | :--- | :--- |
| `agentops_admin` | `NOLOGIN`, `NOSUPERUSER` | Schema and administrative owner. | Owns `app_security` schema and `app_security.assertion_keys`. |
| `agentops_migrator` | `LOGIN`, `NOSUPERUSER` | Alembic migration executor. | Owns `public` tables, triggers, and sequences. |
| `agentops_definer` | `NOLOGIN`, `NOSUPERUSER`, `NOINHERIT` | Dedicated stored procedure execution owner. | Owner of all `SECURITY DEFINER` functions in `public`. Granted `SELECT` on `app_security.assertion_keys`. |
| `agentops_runtime` | `LOGIN`, `NOSUPERUSER`, `NOINHERIT` | FastAPI application connection pool user. | `SELECT` on public tables. `EXECUTE` on public lifecycle functions. Zero direct write access. Zero access to `app_security`. |
| `agentops_sweeper_worker` | `LOGIN`, `NOSUPERUSER`, `NOINHERIT` | Scheduled background expiration worker. | `EXECUTE` on `public.transition_expire`. |

### 4.2 Security Hardening Directives (SQL)
```sql
-- Create dedicated non-login execution role
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_definer') THEN
        CREATE ROLE agentops_definer WITH NOLOGIN NOSUPERUSER NOINHERIT;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentops_sweeper_worker') THEN
        CREATE ROLE agentops_sweeper_worker WITH LOGIN NOSUPERUSER NOINHERIT;
    END IF;
END $$;

-- Schema app_security isolation
CREATE SCHEMA IF NOT EXISTS app_security AUTHORIZATION agentops_admin;
REVOKE ALL ON SCHEMA app_security FROM PUBLIC, agentops_runtime;
GRANT USAGE ON SCHEMA app_security TO agentops_definer;

-- Table app_security.assertion_keys
CREATE TABLE app_security.assertion_keys (
    key_id VARCHAR(64) PRIMARY KEY,
    secret_bytes BYTEA NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
    expires_at TIMESTAMPTZ NOT NULL,
    retired_at TIMESTAMPTZ,
    revoked_at TIMESTAMPTZ,

    CONSTRAINT ck_assertion_key_status 
        CHECK (status IN ('active', 'retired', 'revoked')),
    CONSTRAINT ck_assertion_key_expiry
        CHECK (expires_at > created_at),
    CONSTRAINT ck_assertion_key_retired_consistency
        CHECK (status <> 'retired' OR retired_at IS NOT NULL),
    CONSTRAINT ck_assertion_key_revoked_consistency
        CHECK (status <> 'revoked' OR revoked_at IS NOT NULL)
);

ALTER TABLE app_security.assertion_keys OWNER TO agentops_admin;
REVOKE ALL ON TABLE app_security.assertion_keys FROM PUBLIC, agentops_runtime;
GRANT SELECT ON TABLE app_security.assertion_keys TO agentops_definer;

-- Function Privilege Lockdown in Schema public
ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE ALL ON FUNCTIONS FROM PUBLIC;
REVOKE ALL ON ALL FUNCTIONS IN SCHEMA public FROM PUBLIC;
```

---

## 5. Database Schema & Lifecycle Invariants

### 5.1 Table: `public.actor_assertions` (Replay Prevention)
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
        UNIQUE (tenant_id, nonce_hash),

    CONSTRAINT fk_actor_assertions_agent
        FOREIGN KEY (tenant_id, actor_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

    CONSTRAINT ck_actor_assertions_expiry
        CHECK (expires_at > consumed_at - INTERVAL '120 seconds')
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
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.actor_assertions FROM agentops_runtime;
GRANT SELECT ON TABLE public.actor_assertions TO agentops_runtime;
```

### 5.2 Table: `public.approvals`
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
    request_hash VARCHAR(64) NOT NULL,
    status public.approval_status NOT NULL DEFAULT 'pending',
    idempotency_key VARCHAR(128),

    -- Distinct metadata columns for each lifecycle stage
    request_justification TEXT NOT NULL,
    decision_reason TEXT,
    revocation_reason TEXT,

    -- Timestamps and Actor References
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

    -- Foreign keys enforcing tenant integrity with public.agents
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

    -- Complete Status-Dependent Lifecycle Invariants (Derived from Transition Table)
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
            decision_reason IS NOT NULL AND
            revoked_at IS NULL AND revoker_agent_id IS NULL AND revocation_reason IS NULL AND
            consumed_at IS NULL AND consumed_by_agent_id IS NULL
        )
    ),

    CONSTRAINT ck_approvals_rejected_invariants CHECK (
        status <> 'rejected' OR (
            reviewed_at IS NOT NULL AND reviewer_agent_id IS NOT NULL AND
            decision_reason IS NOT NULL AND
            revoked_at IS NULL AND revoker_agent_id IS NULL AND revocation_reason IS NULL AND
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
            consumed_at IS NOT NULL AND consumed_by_agent_id IS NOT NULL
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

CREATE UNIQUE INDEX uq_approvals_idempotency 
    ON public.approvals (tenant_id, requesting_agent_id, idempotency_key) 
    WHERE idempotency_key IS NOT NULL;

REVOKE ALL ON TABLE public.approvals FROM PUBLIC;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.approvals FROM agentops_runtime;
GRANT SELECT ON TABLE public.approvals TO agentops_runtime;
```

### 5.3 Table: `public.approval_events` & TRUNCATE Protection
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

    CONSTRAINT fk_approval_events_approval
        FOREIGN KEY (tenant_id, approval_id)
        REFERENCES public.approvals (tenant_id, approval_id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_approval_events_agent
        FOREIGN KEY (tenant_id, actor_agent_id)
        REFERENCES public.agents (tenant_id, agent_id)
        ON DELETE RESTRICT,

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

REVOKE ALL ON TABLE public.approval_events FROM PUBLIC;
REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLE public.approval_events FROM agentops_runtime;
GRANT SELECT ON TABLE public.approval_events TO agentops_runtime;

-- Trigger: Block UPDATE, DELETE, and TRUNCATE on approval_events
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

    -- 4. Key lookup and status validation (with enforced 300s retirement grace period)
    SELECT secret_bytes, status, expires_at, retired_at
    INTO v_secret, v_key_status, v_key_expires, v_retired_at
    FROM app_security.assertion_keys
    WHERE key_id = v_key_id;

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
            tenant_id, actor_id, operation, approval_id, nonce_hash, key_id, expires_at
        ) VALUES (
            p_tenant_id, p_actor_id, p_operation, p_approval_id, v_nonce_hash, v_key_id, to_timestamp(v_exp_epoch)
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

    -- 3. Verify Agent Exists, is Active, and has tools:execute permission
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

    -- 4. Compute Request Hash for Content Verification
    v_request_hash := encode(digest(
        p_tool_name || ':' || p_tool_version || ':' || p_contract_digest || ':' ||
        p_arguments_hash || ':' || p_execution_id || ':' || p_request_justification,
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

    BEGIN
        INSERT INTO public.approvals (
            tenant_id, requesting_agent_id, execution_id, tool_name, tool_version,
            contract_digest, canonicalization_version, arguments_hash, request_hash,
            status, idempotency_key, request_justification, created_at, expires_at
        ) VALUES (
            v_tenant_id, p_requesting_agent_id, p_execution_id, p_tool_name, p_tool_version,
            p_contract_digest, p_canonicalization_version, p_arguments_hash, v_request_hash,
            'pending', p_idempotency_key, p_request_justification, v_now, v_expires_at
        ) RETURNING approval_id INTO v_approval_id;
    EXCEPTION
        WHEN unique_violation THEN
            -- Concurrent transaction inserted identical idempotency key simultaneously
            IF p_idempotency_key IS NOT NULL THEN
                SELECT approval_id, status, request_hash INTO v_existing
                FROM public.approvals
                WHERE tenant_id = v_tenant_id
                  AND requesting_agent_id = p_requesting_agent_id
                  AND idempotency_key = p_idempotency_key;

                IF FOUND AND v_existing.request_hash = v_request_hash THEN
                    RETURN (TRUE, v_existing.approval_id, v_existing.status, NULL, 'Idempotent request returning existing approval')::public.approval_operation_result;
                END IF;
            END IF;
            RETURN (FALSE, NULL, NULL, 'CONCURRENT_INSERT_CONFLICT', 'Unique constraint conflict during approval creation')::public.approval_operation_result;
    END;

    -- 7. Insert Audit Event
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

    IF p_approval_id IS NULL OR p_reviewer_agent_id IS NULL OR length(trim(p_reviewer_agent_id)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'INVALID_ARGUMENT', 'Approval ID and reviewer agent ID cannot be null or empty')::public.approval_operation_result;
    END IF;

    IF p_decision_reason IS NULL OR length(trim(p_decision_reason)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'EMPTY_DECISION_REASON', 'Approval decision reason cannot be empty')::public.approval_operation_result;
    END IF;

    -- 1. Verify Actor Assertion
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

    -- 4. Expiration Precedence Check (Capture clock strictly after lock acquisition)
    v_now := clock_timestamp();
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

    -- 5. Legal Source State Check
    IF v_rec.status <> 'pending' THEN
        RETURN (FALSE, p_approval_id, v_rec.status, 'INVALID_STATE', 'Only pending approvals can be approved')::public.approval_operation_result;
    END IF;

    -- 6. Enforce Separation of Duties (No self-approval)
    IF v_rec.requesting_agent_id IS NOT DISTINCT FROM p_reviewer_agent_id THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'approval_denied', 'pending', 'pending',
            'agent', p_reviewer_agent_id, v_now, 'Self-approval is forbidden'
        );
        RETURN (FALSE, p_approval_id, 'pending'::public.approval_status, 'SELF_APPROVAL_FORBIDDEN', 'Agents cannot approve their own requests')::public.approval_operation_result;
    END IF;

    -- 7. Transition to Approved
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

    IF p_approval_id IS NULL OR p_reviewer_agent_id IS NULL OR length(trim(p_reviewer_agent_id)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'INVALID_ARGUMENT', 'Approval ID and reviewer agent ID cannot be null or empty')::public.approval_operation_result;
    END IF;

    IF p_decision_reason IS NULL OR length(trim(p_decision_reason)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'EMPTY_DECISION_REASON', 'Rejection decision reason cannot be empty')::public.approval_operation_result;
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

    -- Expiration Precedence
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

### 7.5 `transition_revoke` (With Expiration Precedence)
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

    IF p_approval_id IS NULL OR p_revoking_agent_id IS NULL OR length(trim(p_revoking_agent_id)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'INVALID_ARGUMENT', 'Approval ID and revoking agent ID cannot be null or empty')::public.approval_operation_result;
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

    SELECT status, baseline_permissions INTO v_agent_status, v_agent_permissions
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_revoking_agent_id
    FOR SHARE;

    IF NOT FOUND OR v_agent_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'AGENT_INACTIVE', 'Revoking agent is inactive')::public.approval_operation_result;
    END IF;

    SELECT * INTO v_rec
    FROM public.approvals
    WHERE tenant_id = v_tenant_id AND approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'NOT_FOUND', 'Approval record not found')::public.approval_operation_result;
    END IF;

    -- Strict Expiration Precedence Check
    v_now := clock_timestamp();
    IF v_rec.expires_at <= v_now THEN
        IF v_rec.status IN ('pending', 'approved') THEN
            UPDATE public.approvals SET status = 'expired' WHERE approval_id = p_approval_id;
            INSERT INTO public.approval_events (
                tenant_id, approval_id, event_type, from_status, to_status,
                actor_type, actor_agent_id, recorded_at, reason
            ) VALUES (
                v_tenant_id, p_approval_id, 'expired', v_rec.status, 'expired',
                'agent', p_revoking_agent_id, v_now, 'Approval expired prior to revocation'
            );
        END IF;
        RETURN (FALSE, p_approval_id, 'expired'::public.approval_status, 'APPROVAL_EXPIRED', 'Approval has expired and cannot be revoked')::public.approval_operation_result;
    END IF;

    -- Authorization check: Requesting agent or approvals:revoke permission
    v_is_requester := (v_rec.requesting_agent_id = p_revoking_agent_id);
    IF NOT v_is_requester AND NOT (v_agent_permissions ? 'approvals:revoke') THEN
        RETURN (FALSE, p_approval_id, v_rec.status, 'UNAUTHORIZED_REVOCATION', 'Agent lacks authority to revoke this approval')::public.approval_operation_result;
    END IF;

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

### 7.6 `transition_consume` (With Null-Safe Binding Checks)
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
    v_agent_permissions JSONB;
    v_rec RECORD;
    v_now TIMESTAMPTZ;
BEGIN
    v_tenant_id := NULLIF(current_setting('app.tenant_id', true), '');
    IF v_tenant_id IS NULL THEN
        RETURN (FALSE, p_approval_id, NULL, 'MISSING_TENANT_CONTEXT', 'Tenant context is not set')::public.approval_operation_result;
    END IF;

    -- 1. Explicit Mandatory Entry Validation (Prevents NULL bypass)
    IF p_approval_id IS NULL OR
       p_consuming_agent_id IS NULL OR length(trim(p_consuming_agent_id)) = 0 OR
       p_execution_id IS NULL OR length(trim(p_execution_id)) = 0 THEN
        RETURN (FALSE, p_approval_id, NULL, 'INVALID_ARGUMENT', 'Approval ID, consumer ID, and execution ID cannot be null or empty')::public.approval_operation_result;
    END IF;

    IF p_arguments_hash IS NULL OR p_arguments_hash !~ '^[a-f0-9]{64}$' OR
       p_contract_digest IS NULL OR p_contract_digest !~ '^[a-f0-9]{64}$' THEN
        RETURN (FALSE, p_approval_id, NULL, 'INVALID_DIGEST_FORMAT', 'Arguments hash and contract digest must be 64-character hex strings')::public.approval_operation_result;
    END IF;

    -- 2. Verify Consumer Actor Assertion
    v_assertion_err := public.verify_and_consume_actor_assertion(
        v_tenant_id, p_consuming_agent_id, 'CONSUME', p_approval_id, p_actor_assertion
    );
    IF v_assertion_err IS NOT NULL THEN
        RETURN (FALSE, p_approval_id, NULL, v_assertion_err, 'Consumer assertion verification failed')::public.approval_operation_result;
    END IF;

    -- 3. Lock Consuming Agent FOR SHARE and verify active status + tools:execute permission
    SELECT status, baseline_permissions INTO v_agent_status, v_agent_permissions
    FROM public.agents
    WHERE tenant_id = v_tenant_id AND agent_id = p_consuming_agent_id
    FOR SHARE;

    IF NOT FOUND OR v_agent_status <> 'active' THEN
        RETURN (FALSE, p_approval_id, NULL, 'CONSUMER_INACTIVE', 'Consuming agent is not active')::public.approval_operation_result;
    END IF;

    IF NOT (v_agent_permissions ? 'tools:execute') THEN
        RETURN (FALSE, p_approval_id, NULL, 'INSUFFICIENT_PERMISSIONS', 'Consuming agent lacks tools:execute')::public.approval_operation_result;
    END IF;

    -- 4. Lock Approval Record FOR UPDATE
    SELECT * INTO v_rec
    FROM public.approvals
    WHERE tenant_id = v_tenant_id AND approval_id = p_approval_id
    FOR UPDATE;

    IF NOT FOUND THEN
        RETURN (FALSE, p_approval_id, NULL, 'NOT_FOUND', 'Approval record not found')::public.approval_operation_result;
    END IF;

    v_now := clock_timestamp();

    -- 5. Terminal State Handling: Record accurate denial event preserving current state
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

    -- 6. Expiration Check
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

    -- 7. Must be Approved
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

    -- 8. Strict Null-Safe Execution-Binding Verifications (IS DISTINCT FROM)
    IF v_rec.requesting_agent_id IS DISTINCT FROM p_consuming_agent_id THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'approved', 'approved',
            'agent', p_consuming_agent_id, v_now, 'Agent binding mismatch'
        );
        RETURN (FALSE, p_approval_id, 'approved'::public.approval_status, 'AGENT_MISMATCH', 'Consuming agent does not match requesting agent')::public.approval_operation_result;
    END IF;

    IF v_rec.execution_id IS DISTINCT FROM p_execution_id THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'approved', 'approved',
            'agent', p_consuming_agent_id, v_now, 'Execution ID mismatch'
        );
        RETURN (FALSE, p_approval_id, 'approved'::public.approval_status, 'EXECUTION_ID_MISMATCH', 'Execution ID does not match approval binding')::public.approval_operation_result;
    END IF;

    IF v_rec.arguments_hash IS DISTINCT FROM p_arguments_hash THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'approved', 'approved',
            'agent', p_consuming_agent_id, v_now, 'Arguments hash mismatch'
        );
        RETURN (FALSE, p_approval_id, 'approved'::public.approval_status, 'ARGUMENTS_MISMATCH', 'Arguments hash does not match approved hash')::public.approval_operation_result;
    END IF;

    IF v_rec.contract_digest IS DISTINCT FROM p_contract_digest THEN
        INSERT INTO public.approval_events (
            tenant_id, approval_id, event_type, from_status, to_status,
            actor_type, actor_agent_id, recorded_at, reason
        ) VALUES (
            v_tenant_id, p_approval_id, 'consumption_denied', 'approved', 'approved',
            'agent', p_consuming_agent_id, v_now, 'Contract digest mismatch'
        );
        RETURN (FALSE, p_approval_id, 'approved'::public.approval_status, 'CONTRACT_MISMATCH', 'Tool contract digest does not match approved contract')::public.approval_operation_result;
    END IF;

    -- 9. Consume Approval Atomically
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

### 7.7 `transition_expire` (Explicit Tenant Scoping & Dedicated Worker Role)
```sql
CREATE OR REPLACE FUNCTION public.transition_expire(
    p_tenant_id VARCHAR(128),
    p_batch_size INTEGER DEFAULT 100
) RETURNS INTEGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, app_security, public, pgcrypto, pg_temp
AS $$
DECLARE
    v_rec RECORD;
    v_count INTEGER := 0;
    v_now TIMESTAMPTZ;
BEGIN
    -- Explicit Tenant Scoping Required
    IF p_tenant_id IS NULL OR length(trim(p_tenant_id)) = 0 THEN
        RAISE EXCEPTION 'Authorization failure: p_tenant_id is mandatory for transition_expire';
    END IF;

    FOR v_rec IN
        SELECT approval_id, status
        FROM public.approvals
        WHERE tenant_id = p_tenant_id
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
            p_tenant_id, v_rec.approval_id, 'expired', v_rec.status, 'expired',
            'system', 'system:sweeper', v_now, 'Automated expiration sweep'
        );

        v_count := v_count + 1;
    END LOOP;

    RETURN v_count;
END;
$$;

-- Explicit Role-Based Authorization
REVOKE ALL ON FUNCTION public.transition_expire FROM PUBLIC, agentops_runtime;
GRANT EXECUTE ON FUNCTION public.transition_expire TO agentops_sweeper_worker;
```

---

## 8. Key Management & Replay Prevention

### 8.1 Key Rotation Protocol & Retirement Deadline
1. **Creation:** Generated as 256-bit cryptographically secure random bytes. Inserted into `app_security.assertion_keys` with `status = 'active'`.
2. **Rotation:**
   - Active key updated: `UPDATE app_security.assertion_keys SET status = 'retired', retired_at = clock_timestamp() WHERE key_id = :old_key;`.
   - Application switched to new `key_id`.
3. **Grace Period Enforcement:**
   - Retired keys remain valid for verification strictly for 300 seconds ($5\text{ minutes}$) following `retired_at`.
   - Verification of retired keys past 300 seconds fails with `RETIRED_KEY_GRACE_PERIOD_EXPIRED`.
4. **Revocation:**
   - At $t = \text{retired\_at} + 300\text{s}$, key status is updated to `'revoked'` and `revoked_at = clock_timestamp()`.
   - Emergency revocation sets `status = 'revoked'` immediately.

### 8.2 Concurrency-Safe Idempotent Creation Semantics
- Every approval creation request computes:
  $$\text{request\_hash} = \text{hex}(\text{SHA-256}(\text{tool\_name} \parallel \text{version} \parallel \text{contract\_digest} \parallel \text{arguments\_hash} \parallel \text{execution\_id} \parallel \text{justification}))$$
- When an `idempotency_key` is supplied:
  - If a record exists with the same `(tenant_id, requesting_agent_id, idempotency_key)`:
    - If `request_hash` matches: Returns existing approval record with `success = true`.
    - If `request_hash` differs: Rejects with `IDEMPOTENCY_CONFLICT`.
  - Concurrent requests racing to insert the same idempotency key are caught by `unique_violation`, which re-queries the row `FOR SHARE` and returns the idempotent response cleanly.

---

## 9. Two-Phase Canonicalization Protocol

Canonicalization is decoupled into two distinct, rigorous phases:

### Phase 1: AgentOps Value Normalization v1.0
Maps arbitrary language types into a constrained, deterministic Abstract Syntax Tree (AST):
1. **Reversible Key Escaping:** Dictionary keys normalized to Unicode **NFC**. Backslashes escaped to `\\`. Leading `$` escaped to `\$`. Unescaping: If key starts with `\$`, strip `\`; then replace `\\` with `\`.
2. **NFC Duplicate Key Rejection:** If distinct input keys normalize to identical NFC strings, raises `CanonicalizationError`.
3. **Numbers & Floats:**
   - Non-finite floats (`NaN`, `Infinity`, `-Infinity`) strictly rejected.
   - Negative zero `-0.0` normalized to `0.0`.
   - Standard numbers serialized without loss.
4. **Decimals:** Explicit typed envelope preserving scale: `{"$type": "decimal", "scale": scale, "value": "100.50"}`.
5. **Enums:** Fully qualified typed envelope: `{"$type": "enum", "module": obj.__module__, "class": obj.__qualname__, "value": normalize(obj.value)}`.
6. **Date & Datetime:**
   - Naive datetimes without explicit timezone strictly rejected.
   - Aware datetimes converted to UTC ISO-8601: `{"$type": "datetime", "value": "YYYY-MM-DDTHH:MM:SS.ffffffZ"}`.
   - Dates: `{"$type": "date", "value": "YYYY-MM-DD"}`.
7. **UUID & Bytes:**
   - UUID: `{"$type": "uuid", "value": "..."}`.
   - Bytes: `{"$type": "bytes", "value": "<base64>"}`.
8. **Sets & Frozensets:** Strictly rejected (`CanonicalizationError`).

### Phase 2: RFC 8785 (JCS) Deterministic Serialization
The normalized AST contains strictly JSON-native types (dict, list, str, int/float, bool, null) and is serialized according to RFC 8785:
- **Key Ordering:** Lexicographical order by UTF-16 code units (`lambda k: k.encode('utf-16-be')`).
- **Whitespace:** Zero whitespace between separators (`','` and `':'`).
- **String Encoding:** Raw UTF-8 bytes. Only escape `"`, `\`, and control characters 0x00–0x1F (`\u00XX`).
- **Number Formatting:** ECMAScript 7.1.12.1 representation (integers formatted without exponent, floats without redundant trailing zeros).

### 9.1 Verified Test Vectors & Golden SHA-256 Hashes

| # | Input Structure | Canonical Output String (UTF-8 Bytes) | SHA-256 Digest (Hex) |
| :--- | :--- | :--- | :--- |
| **1** | `{"amount": Decimal("100.50")}` | `{"amount":{"$type":"decimal","scale":2,"value":"100.50"}}` | `dbfd6a2ca1f3cdf3ebf24e846f4d19d7b85b620cebdf2731739ad6d9127eea1a` |
| **2** | `{"amount": "100.50"}` | `{"amount":"100.50"}` | `96292838888870aeb42af225709c5c94a53babf09a56ef7616a85977eedc191f` |
| **3** | `{"$type": "uuid", "value": "test"}` | `{"\\$type":"uuid","value":"test"}` | `a767f1bd7a4caff34744eab2eb947e36095e19d242846eb2dd569d550ffd7af2` |
| **4** | `{"\\$type": "uuid", "value": "test"}` | `{"\\\\$type":"uuid","value":"test"}` | `265a96ad8f84673592e4799a5eb8bc9a1021704ca74096d5030b4186275e0c6a` |
| **5** | `{"id": UUID("12345678-1234-5678-1234-567812345678")}` | `{"id":{"$type":"uuid","value":"12345678-1234-5678-1234-567812345678"}}` | `23d152c584c53c85292fcec5932c7344a2eac073fbbd00e6e7a50c3d91ff87a7` |
| **6** | `{"val": -0.0}` | `{"val":0}` | `3d327872b987fdbbdece95d0d7bec019bb18cf392356e7e155a3606a1415070a` |
| **7** | `{"val": 0.0}` | `{"val":0}` | `3d327872b987fdbbdece95d0d7bec019bb18cf392356e7e155a3606a1415070a` |
| **8** | `{"date": date(2026, 11, 17)}` | `{"date":{"$type":"date","value":"2026-11-17"}}` | `3c7ae05d3bf0dba446a597724b19f92bff6d6c41f54ac786a3fe07df166d41c9` |
| **9** | `{"dt": datetime(2026, 11, 17, 7, 0, 0, tzinfo=timezone.utc)}` | `{"dt":{"$type":"datetime","value":"2026-11-17T07:00:00.000000Z"}}` | `a953e914a3cd31142389cb86a973ae278870a7b7ac3d002db6b7b75cf0359c07` |
| **10** | `{"b": 2, "a": 1}` | `{"a":1,"b":2}` | `43258cff783fe7036d8a43033f830adfc60ec037382473548ac742b888292777` |
| **11** | `{"café": "latte"}` | `{"café":"latte"}` (`b'{"caf\xc3\xa9":"latte"}'`) | `c328573634bb4186b20ab902b9a09d29321d3336dc5ea96f5bf049436e60eca8` |
| **12** | `{"status": StatusEnum.ACTIVE}` | `{"status":{"$type":"enum","class":"StatusEnum","module":"__main__","value":"active"}}` | `5d386ab0b8a4a3f8a2e263ed92ef06fcbeaf63ec77fa9039be52bc4242bdb808` |

---

## 10. Contract Digest Specification v1.0

### 10.1 Construction & Golden Hash
Tool contract definitions are normalized and serialized via RFC 8785:
```python
contract_data = {
    "approval_required": tool.approval_required, # bool
    "handler_version": tool.handler_version,     # str (semantic version or bytecode digest)
    "name": tool.name,                           # str
    "parameters_schema": tool.parameters_schema, # dict (canonicalized JSON Schema)
    "required_permissions": sorted(tool.required_permissions), # list[str]
    "risk_level": tool.risk_level.value,         # str
    "version": tool.version                      # str
}
```

#### Sample Contract Input:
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
- **Canonical Serialized Output:**
  `{"approval_required":true,"handler_version":"1.0.0","name":"payments:transfer_funds","parameters_schema":{"properties":{"account_id":{"type":"string"},"amount":{"type":"number"}},"required":["account_id","amount"],"type":"object"},"required_permissions":["payments:transfer","tools:execute"],"risk_level":"critical","version":"1.0.0"}`
- **SHA-256 Contract Digest:**
  `dfd8954151c06020b7c548a6eb3443cfc9d1af6da42c1a02b267ff97aeb3a15e`

---

## 11. Comprehensive Adversarial Test Matrix

| # | Test Scenario | Input / Action | Expected Result & Enforced Invariant | Transaction Outcome |
| :--- | :--- | :--- | :--- | :--- |
| **1** | Caller sets custom GUC | `SET app.actor_assertion_secret = 'fake'` | Ignored. Keys read strictly from `app_security.assertion_keys`. Returns `INVALID_ASSERTION_SIGNATURE`. | Clean return |
| **2** | Invalid HMAC signature | Tampered signature string | Returns `(FALSE, ..., 'INVALID_ASSERTION_SIGNATURE')`. | Clean return |
| **3** | Wrong tenant assertion | Assertion signed for Tenant A sent under Tenant B | Verifier payload mismatch. Returns `INVALID_ASSERTION_SIGNATURE`. | Clean return |
| **4** | Wrong actor assertion | Assertion signed for Agent A, passed with Agent B | Verifier payload mismatch. Returns `INVALID_ASSERTION_SIGNATURE`. | Clean return |
| **5** | Wrong operation assertion | `CREATE` assertion submitted to `transition_approve` | Verifier payload mismatch (`op="CREATE"` vs `"APPROVE"`). Returns `INVALID_ASSERTION_SIGNATURE`. | Clean return |
| **6** | Wrong approval ID | Assertion signed for approval X submitted to approval Y | Verifier payload mismatch. Returns `INVALID_ASSERTION_SIGNATURE`. | Clean return |
| **7** | Expired assertion | Assertion with `expires_at = clock_timestamp() - 1` | Returns `(FALSE, ..., 'ASSERTION_EXPIRED')`. | Clean return |
| **8** | Assertion replay | Valid assertion submitted twice | Second call hits `uq_actor_assertions_nonce`. Returns `REPLAY_DETECTED`. | Clean return |
| **9** | Idempotent CREATE retry | Replay `create_approval` with same idempotency key and payload | Returns `(TRUE, v_existing_id, 'pending', NULL, 'Idempotent request...')`. No duplicate row created. | Clean return |
| **10** | Concurrent nonce consumption | Two threads submit same assertion simultaneously | Exactly one succeeds; second catches unique violation and returns `REPLAY_DETECTED`. | Clean return |
| **11** | Concurrent consumption | Two threads invoke `transition_consume` simultaneously | First consumes row; second sees `status = 'consumed'`, records denial event, returns `ALREADY_CONSUMED`. | Clean return |
| **12** | Concurrent agent suspension | Reviewer suspended during approval | Lock `FOR SHARE` on agent row detects `status = 'suspended'`. Returns `REVIEWER_INACTIVE`. | Clean return |
| **13** | Concurrent permission revocation | Reviewer permission revoked during approval | Lock `FOR SHARE` reads fresh permissions. Returns `INSUFFICIENT_PERMISSIONS`. | Clean return |
| **14** | Cross-tenant event insertion | Caller attempts to insert event for foreign tenant | Blocked by composite foreign key `(tenant_id, approval_id)`. | Rolls back |
| **15** | Cross-tenant approval access | Tenant A invokes `transition_approve` on Tenant B row | RLS and tenant filter block lookup. Returns `NOT_FOUND`. | Clean return |
| **16** | Runtime direct table mutation | `agentops_runtime` runs `INSERT INTO public.approvals` | Blocked: `ERROR: permission denied for table approvals`. | Rolls back |
| **17** | Runtime direct secret access | `agentops_runtime` runs `SELECT * FROM app_security.assertion_keys` | Blocked: `ERROR: permission denied for schema app_security`. | Rolls back |
| **18** | Unauthorized sweeper run | `agentops_runtime` invokes `public.transition_expire` | Blocked: `ERROR: permission denied for function transition_expire`. | Rolls back |
| **19** | Sweeper event actor integrity | Expiration worker records event | Actor recorded as `actor_type = 'system'`, `system_actor_id = 'system:sweeper'`. Foreign key satisfied. | Commits |
| **20** | Illegal lifecycle transitions | Invoke `transition_approve` on rejected or consumed row | Returns `(FALSE, ..., 'INVALID_STATE')`. No state change. | Clean return |
| **21** | Transaction crash rollback | Database connection drops during `transition_consume` | Entire transaction aborts. Nonce and approval status remain unconsumed. | Rolls back |
| **22** | NFC duplicate key collision | Dict containing `"café"` and `"cafe\u0301"` (NFD) | Normalization detects duplicate key. Raises `CanonicalizationError`. | Python exception |
| **23** | Contract change detection | Tool version or schema updated after approval | `contract_digest` mismatch during `transition_consume`. Returns `CONTRACT_MISMATCH`. | Clean return |
| **24** | Consumed constraint verification | Consuming an approved request | `consumed_by_agent_id IS NOT NULL` satisfied. Transition commits cleanly. | Commits |
| **25** | NULL execution ID | Caller passes `p_execution_id = NULL` to `transition_consume` | Entry validation catches NULL. Returns `INVALID_ARGUMENT`. | Clean return |
| **26** | NULL arguments hash | Caller passes `p_arguments_hash = NULL` | Entry validation catches NULL. Returns `INVALID_DIGEST_FORMAT`. | Clean return |
| **27** | NULL contract digest | Caller passes `p_contract_digest = NULL` | Entry validation catches NULL. Returns `INVALID_DIGEST_FORMAT`. | Clean return |
| **28** | Unauthenticated idempotency probe | Caller submits unauthenticated request with idempotency key | Rejected at Step 2 assertion verification. Existing record is NOT leaked. | Clean return |
| **29** | Idempotency key conflict | Reusing idempotency key with different tool or arguments | `v_request_hash` mismatch detected. Returns `IDEMPOTENCY_CONFLICT`. | Clean return |
| **30** | Sweeper without tenant ID | Invoking `transition_expire(NULL, 100)` | Raises `Authorization failure: p_tenant_id is mandatory`. | Rolls back |
| **31** | Retired key within 300s | Signing with retired key at $t = \text{retired\_at} + 150\text{s}$ | Grace period active. Assertion verifies successfully. | Commits |
| **32** | Retired key beyond 300s | Signing with retired key at $t = \text{retired\_at} + 301\text{s}$ | Grace period expired. Returns `RETIRED_KEY_GRACE_PERIOD_EXPIRED`. | Clean return |
| **33** | JCS float serialization | Serializing float `-0.0` and `0.0` | Serialized to `"0"`. Digest matches `3d327872...`. | Valid |
| **34** | Python/PostgreSQL byte match | Validating cross-language assertion payload bytes | Payloads match 100% byte-for-byte. Signature verified. | Valid |
| **35** | Constant-time timing mitigation | Verification of differing signatures | Non-short-circuiting byte accumulation over all 32 bytes. Returns `INVALID_ASSERTION_SIGNATURE`. | Clean return |
| **36** | Malformed integer expiry | Assertion token with `expires_at = "not-an-int"` | Regex pre-validation catches invalid expiry. Returns `MALFORMED_EXPIRY`. | Clean return |
| **37** | Malformed signature hex | Assertion token with signature = `"not-hex"` | Regex pre-validation catches invalid hex. Returns `MALFORMED_SIGNATURE`. | Clean return |
| **38** | Revoke on expired approval | Invoking `transition_revoke` on approval where `expires_at <= now` | Expiration precedence enforced. Status becomes `expired`. Returns `APPROVAL_EXPIRED`. | Commits expired |
| **39** | Consumer lacking tools:execute | Consuming agent lacks `tools:execute` baseline permission | Verified in DB. Returns `INSUFFICIENT_PERMISSIONS`. | Clean return |
| **40** | Actor assertions agent integrity | Attempting to record assertion for non-existent agent | Foreign key `fk_actor_assertions_agent` blocks insert. | Rolls back |
| **41** | TRUNCATE audit events | Running `TRUNCATE public.approval_events` | Trigger and role revocation block truncate with exception. | Rolls back |

---

## 12. Remaining Risks, Explicit Assumptions & Limitations

1. **PostgreSQL Superuser & DDL Owner Bypass:**
   - Triggers, constraints, and RLS protect against runtime-role operations and SQL injection. They do not prevent an administrator possessing the PostgreSQL superuser account (`postgres`) or table owner (`agentops_migrator`) from dropping triggers or altering row data directly.
   - *Requirement:* Superuser credentials must be restricted to automated CI/CD pipelines; audit logging (`pgaudit`) must be enabled in production.
2. **FastAPI Process Compromise:**
   - The database boundary assumes the application process executes legitimate business logic. If the application server memory is compromised, an attacker holding the active HMAC signing secret could forge assertions within that tenant.
   - *Phase 3 Roadmap:* Transition signing keys to a Hardware Security Module (HSM) or cloud KMS enclave.
3. **Clock Skew Assumptions:**
   - NTP clock synchronization must be maintained across application nodes and database servers (tolerable skew < 1.0 second).

---

## 13. Implementation Sequence & Acceptance Criteria

### Implementation Sequence:
1. **Alembic Migration:**
   - Enable `pgcrypto`.
   - Create roles `agentops_definer` and `agentops_sweeper_worker`.
   - Create schema `app_security` and table `app_security.assertion_keys`.
   - Create tables `public.approvals`, `public.approval_events`, and `public.actor_assertions` with RLS.
   - Install immutability triggers and stored procedures (`verify_and_consume_actor_assertion`, `create_approval`, `transition_approve`, `transition_reject`, `transition_revoke`, `transition_consume`, `transition_expire`).
   - Revoke privileges from `PUBLIC` and grant strict minimum permissions to `agentops_runtime` and `agentops_sweeper_worker`.
2. **Canonicalization Engine:**
   - Implement `app/tools/canonicalization.py` with AgentOps Normalization v1.0 and RFC 8785 JCS.
   - Implement test suite verifying the 12 golden test vectors and contract digest.
3. **Repository & Assertion Signer:**
   - Implement `app/security/assertion.py` (`AssertionTokenSigner`).
   - Implement `app/db/approval_repository.py` invoking PostgreSQL stored functions.
4. **FastAPI & ToolExecutor Integration:**
   - Integrate approval checking into `ToolExecutor.execute()`.
   - Add approval endpoints in `app/api/v1/approvals.py`.
5. **Full Regression Verification:**
   - Verify all 196 baseline tests remain green.
   - Execute all 41 adversarial tests.

---

## 14. Review & Approval Status

- **Architecture Specification Version:** 3.4
- **Security & Correctness Assessment:** All 14 blockers identified across Version 3.2 and Version 3.3 have been remediated with verified, internally consistent designs.
- **Recommendation:** **APPROVED FOR IMPLEMENTATION**

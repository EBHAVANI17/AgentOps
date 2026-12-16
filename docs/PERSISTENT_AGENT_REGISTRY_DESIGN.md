# AgentOps — Persistent Agent Registry & Identity Resolver Design

**Document Version:** 1.0.0  
**Status:** Implemented & Verified  
**Phase:** Phase 2.3 — Persistent Agent Registry and Identity Resolver  
**Target Codebase:** `c:\Users\Bhavani\Agent Op\agentops-platform`

---

## 1. Architectural Overview & Trust Flow

Phase 2.3 bridges the gap between cryptographic JWT verification and authorized agent execution. A cryptographically valid signature proves only that a keyholder signed a token; it does **not** prove that the agent is currently active, that the key is unrevoked, or that the agent possesses any tool-execution permissions.

### 1.1 The Strict Four-Stage Trust Pipeline

```
[ UNTRUSTED INCOMING DATA ]
Incoming HTTP Bearer JWT / Request
          |
          v
[ STAGE 1: CRYPTOGRAPHIC JWT VERIFICATION ]
JwtVerifier.verify_token(token)
  ├── Extract kid from header
  ├── Resolve public key from PersistentKeyManager (scoped to server's trusted_issuer)
  ├── Validate Ed25519 / ES256 asymmetric signature
  ├── Enforce standard claims (exp, nbf, iat, iss, aud, sub, jti)
  └── Isolate token permissions into untrusted_claims
          |
          v
VerifiedToken (Validated signature, issuer, audience, subject, key_id)
          |
          v
[ STAGE 2: AUTHORITATIVE IDENTITY RESOLUTION ]
IdentityResolver.resolve_identity(verified_token)
  ├── Enter tenant_session(verified_token.tenant_id)
  ├── Query public.agents (enforce active status, reject suspended/decommissioned)
  ├── Query public.agent_credentials (enforce active/retired grace period, reject revoked/expired)
  ├── Validate ownership consistency (agent, tenant, issuer, kid)
  └── Fetch authoritative server-side baseline_permissions from database
          |
          v
AgentIdentity (Trusted, immutable, verified permissions)
          |
          v
[ STAGE 3: GOVERNED AUTHORIZATION ENGINE ]
AuthorizationPolicy.authorize(identity, contract, execution_id, approval)
  ├── Enforce identity.permissions >= contract.required_permissions
  └── If contract.requires_approval: Validate verified approval grant
          |
          v
[ STAGE 4: CONTROLLED TOOL EXECUTION ]
ToolExecutor.execute()
```

---

## 2. Database Schema & RLS Policies

Implemented in Alembic migration `f8477d88a64a` (`migrations/versions/f8477d88a64a_create_agents_and_credentials_tables_.py`).

### 2.1 Table: `public.agents`

Stores authoritative agent identity metadata, lifecycle status, and server-side permissions.

```sql
CREATE TABLE public.agents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    agent_id VARCHAR(128) NOT NULL,
    tenant_id VARCHAR(128) NOT NULL,
    issuer VARCHAR(256) NOT NULL,
    subject_type VARCHAR(32) NOT NULL DEFAULT 'service',
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    display_name VARCHAR(256) NOT NULL,
    baseline_permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    suspended_at TIMESTAMP WITH TIME ZONE,
    decommissioned_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT ck_agents_status CHECK (status IN ('active', 'suspended', 'decommissioned')),
    CONSTRAINT ck_agents_subject_type CHECK (subject_type IN ('service', 'user')),
    CONSTRAINT uq_agents_tenant_agent UNIQUE (tenant_id, agent_id)
);

CREATE INDEX ix_agents_tenant_agent ON public.agents (tenant_id, agent_id);
CREATE INDEX ix_agents_tenant_status ON public.agents (tenant_id, status);
```

### 2.2 Table: `public.agent_credentials`

Stores registered public signing keys only. Private keys are **never** persisted in PostgreSQL.

```sql
CREATE TABLE public.agent_credentials (
    credential_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    agent_id VARCHAR(128) NOT NULL,
    issuer VARCHAR(256) NOT NULL,
    kid VARCHAR(128) NOT NULL,
    algorithm VARCHAR(32) NOT NULL,
    public_key_pem TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    not_before TIMESTAMP WITH TIME ZONE NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_at TIMESTAMP WITH TIME ZONE,
    rotation_group VARCHAR(128),
    CONSTRAINT ck_agent_credentials_algorithm CHECK (algorithm IN ('EdDSA', 'ES256')),
    CONSTRAINT ck_agent_credentials_status CHECK (status IN ('active', 'retired', 'revoked', 'expired')),
    CONSTRAINT ck_agent_credentials_expiry_after_nbf CHECK (expires_at > not_before),
    CONSTRAINT uq_agent_credentials_issuer_kid UNIQUE (issuer, kid)
);

CREATE INDEX ix_agent_credentials_kid ON public.agent_credentials (kid);
CREATE INDEX ix_agent_credentials_tenant_agent ON public.agent_credentials (tenant_id, agent_id);
CREATE INDEX ix_agent_credentials_tenant_status ON public.agent_credentials (tenant_id, status);
```

---

## 3. Database Privilege & Row-Level Security Architecture

### 3.1 Least-Privilege Role Separation

| Database Operation | `agentops_runtime` (Application Worker) | `agentops_db_owner` / `agentops_migrator` (Admin) |
|---|:---:|:---:|
| `SELECT agents` | Allowed (Tenant-scoped via RLS) | Allowed (All) |
| `SELECT agent_credentials` | Allowed (Tenant-scoped via RLS) | Allowed (All) |
| `INSERT agents` | **DENIED** | Allowed |
| `UPDATE agents` | **DENIED** | Allowed |
| `DELETE agents` | **DENIED** | Allowed |
| `INSERT agent_credentials`| **DENIED** | Allowed |
| `UPDATE agent_credentials`| **DENIED** | Allowed |
| `DELETE agent_credentials`| **DENIED** | Allowed |
| `CREATE TABLE` / Schema | **DENIED** | Allowed |

### 3.2 Row-Level Security Policies

```sql
-- Runtime RLS policies
CREATE POLICY agents_tenant_select ON public.agents
FOR SELECT TO agentops_runtime
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

CREATE POLICY agent_credentials_tenant_select ON public.agent_credentials
FOR SELECT TO agentops_runtime
USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

-- Administrative policies
CREATE POLICY agents_admin_all ON public.agents
FOR ALL TO agentops_db_owner
USING (true) WITH CHECK (true);

CREATE POLICY agent_credentials_admin_all ON public.agent_credentials
FOR ALL TO agentops_db_owner
USING (true) WITH CHECK (true);
```

---

## 4. Lifecycle State Machines

### 4.1 Agent Lifecycle
```
             [Register]
                 |
                 v
             +--------+
             | ACTIVE | <--------------------+
             +--------+                      |
               |    |                        |
     [Suspend] |    | [Decommission]         | [Reactivate]
               v    v                        |
  +-----------+    +----------------+        |
  | SUSPENDED |    | DECOMMISSIONED |        |
  +-----------+    +----------------+        |
        |                  |                 |
        +------------------+-----------------+
```
- **`active`**: Authorized to execute tools within baseline permissions.
- **`suspended`**: Temporarily frozen (e.g. security investigation). All token verification fails immediately with `AgentSuspendedError`.
- **`decommissioned`**: Permanently retired. Cannot authenticate or execute. Resolution raises `AgentDecommissionedError`.

### 4.2 Credential Lifecycle & Rotation
- **`active`**: Fully active. Accepted for signing and verification.
- **`retired`**: Old key rotated out. Accepted **for verification only** during a bounded grace period (`retired_grace_period_seconds = 300` / 5 minutes). Past grace period, fails with `ExpiredSigningKey` / `CredentialRetiredError`.
- **`revoked`**: Key compromised or revoked. **Fails immediately** with `RevokedSigningKey` / `CredentialRevokedError` regardless of timestamp.
- **`expired`**: Natural lifetime reached (`expires_at <= now`). Fails immediately with `ExpiredSigningKey` / `CredentialExpiredError`.

---

## 5. Trusted versus Untrusted Data Boundaries

| Data Field | Source | Trust Status | How Handled |
|---|---|:---:|---|
| **JWT Header `alg`** | Client Request | Untrusted | Validated against `ALLOWED_ALGORITHMS` (`EdDSA`, `ES256`). Rejects `none`, `HS256`, etc. |
| **JWT Header `kid`** | Client Request | Untrusted | Looked up strictly under server's `expected_issuer` in PostgreSQL. |
| **JWT Claims `permissions`**| Client Request | **UNTRUSTED** | **Completely ignored.** Quarantined in `untrusted_claims`. Never applied to `AgentIdentity`. |
| **JWT Claims `tenant_id`** | Client Request | Untrusted | Verified against public key ownership record in PostgreSQL. |
| **JWT Claims `sub`** | Client Request | Untrusted | Verified against public key ownership record in PostgreSQL. |
| **`baseline_permissions`** | Database `agents` table | **TRUSTED** | Authoritative permissions assigned directly to `AgentIdentity.permissions`. |
| **Agent Status** | Database `agents` table | **TRUSTED** | Checked server-side; blocks non-active agents. |

---

## 6. Failure Modes & Exceptions

All failures fail-closed and return structured exceptions without leaking database credentials or private keys:

| Failure Condition | Exception Raised | Security Consequence |
|---|---|---|
| Agent not in database | `AgentNotFoundError` | Request aborted; 401/403. |
| Agent is suspended | `AgentSuspendedError` | Immediate lockout. |
| Agent decommissioned | `AgentDecommissionedError`| Permanent lockout. |
| Key revoked | `RevokedSigningKey` / `CredentialRevokedError` | Immediate lockout. |
| Key expired / grace ended | `ExpiredSigningKey` / `CredentialExpiredError` | Invalidation. |
| Key registered to another agent | `KeyOwnershipMismatch` | Cross-agent spoofing blocked. |
| Key registered to another tenant | `KeyOwnershipMismatch` | Cross-tenant spoofing blocked. |
| Database connection error | `RegistryDatabaseError` | Fail-closed before handler execution. |

---

## 7. Known Security Limitations & Threat Model

### 7.1 Runtime Database Tenant Setting Limitation
PostgreSQL Row-Level Security relies on the transaction setting:
`current_setting('app.tenant_id', true)`.

**Critical Threat Limitation:**  
The runtime application connects as `agentops_runtime`, a database role that has permission to execute `SELECT set_config('app.tenant_id', ...)`.  
Therefore, this architecture provides **application-governed multi-tenancy**, **not cryptographic tenant isolation**.  
If an attacker achieves arbitrary code execution within the Python application runtime, they could execute `set_config('app.tenant_id', 'victim')` and read another tenant's agents or audit logs.  

### 7.2 Mitigation Roadmap
- In Phase 2.4, FastAPI middleware will authenticate the token before establishing the database session, ensuring `app.tenant_id` is derived strictly from verified cryptographic tokens.
- In Phase 8 (Deployment Hardening), database connection pooling will isolate tenant credentials or utilize schema-per-tenant where extreme hardware/database boundary isolation is required.

---

## 8. Verification Results

- **Alembic Head:** `f8477d88a64a` (latest revision, zero pending operations).
- **PostgreSQL Audit Checks:** 10/10 checks passing.
- **Pytest Suite:** 173 automated tests passing in 15.41s (0 failures, 0 regressions).

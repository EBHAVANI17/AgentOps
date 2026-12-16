# AgentOps — Phase 2 Security Architecture & Implementation Specification
## Agent Identity, Cryptographic Approvals, and Governed Authorization

**Document Version:** 1.0.0  
**Status:** Architecture Proposal & Security Audit  
**Phase:** Phase 2.1 (Security Review & Architecture Specification)  
**Author:** Google DeepMind / AgentOps Engineering  
**Target Codebase:** `c:\Users\Bhavani\Agent Op\agentops-platform`

---

## 1. Current-State Analysis & Security Audit

### 1.1 Existing Security Baseline (Phase 1)
In Phase 1, AgentOps established a durable, tenant-isolated audit persistence layer:
- **`app/tools/audit.py`**: Immutable domain `AuditEvent` and in-memory sink.
- **`app/tools/postgres_audit.py`**: Durable `PostgresAuditSink` writing to PostgreSQL with transaction-local tenant context.
- **`app/db/session.py`**: Transaction-managed sessions executing `SELECT set_config('app.tenant_id', :tenant_id, true)` with automatic pool-checkout reset.
- **`app/db/repository.py`**: Metadata-sanitized audit event mapping rejecting sensitive keys (`secret`, `password`, `token`, `arguments`, `output`).
- **PostgreSQL Database Security**: Migration `820852a2184e` enforcing forced Row-Level Security (RLS) on `public.audit_events` and append-only trigger rejection of `UPDATE`, `DELETE`, and `TRUNCATE` under the restricted `agentops_runtime` user.
- **Verification Status**: 106 automated tests passing in `pytest`, 10/10 security checks passing in `scripts/verify_audit_security.py`.

### 1.2 Security Findings & Vulnerability Analysis

A comprehensive audit of the security and execution components revealed the following critical gaps:

| Finding ID | Component | Vulnerability / Gap | Risk Level |
|---|---|---|---|
| **SEC-01** | `app/security/identity.py` | **No Authentication Boundary:** `AgentIdentity` is an unverified Pydantic model. Any caller can instantiate it with arbitrary `agent_id`, `tenant_id`, and `permissions`. | **CRITICAL** |
| **SEC-02** | `app/tools/executor.py` | **Tenant Context Spoofing:** `ToolInvocationRequest.identity.tenant_id` is passed directly to the audit sink and database session. An untrusted caller can specify any `tenant_id`, and PostgreSQL RLS will adopt it via `app.tenant_id`. | **CRITICAL** |
| **SEC-03** | `app/security/authorization.py` | **Unsigned Approval Grants:** `VerifiedApprovalGrant` contains plain metadata without cryptographic signatures or issuer verification. Anyone can forge an approval. | **CRITICAL** |
| **SEC-04** | `app/security/authorization.py` | **In-Memory Replay Prevention:** `_consumed_approvals` is a Python in-memory `set`. Consumed approvals are lost on process restart and not shared across distributed workers. | **HIGH** |
| **SEC-05** | `app/security/authorization.py` | **Missing Approval Revocation:** No mechanism exists to revoke an approval before its expiry timestamp. | **HIGH** |
| **SEC-06** | `app/security/` | **Missing Agent Credential Lifecycle:** No agent registry, no public key infrastructure, no credential rotation, no revocation of compromised agents. | **HIGH** |
| **SEC-07** | `app/security/authorization.py` | **Confused Deputy & Unchecked Delegation:** No delegation tracking exists. If Agent A calls Agent B, Agent B executes using its own authority rather than a bounded delegation grant. | **HIGH** |
| **SEC-08** | `app/db/session.py` | **Application-Controlled Database Tenant Context:** The database trusts `set_config('app.tenant_id', ...)`. Application authentication is the sole defense against cross-tenant data corruption. | **HIGH** |
| **SEC-09** | `app/tools/executor.py` | **Payload Unbound Approvals:** `VerifiedApprovalGrant` validates `tool_name` and `execution_id`, but does NOT bind to the tool invocation arguments (`arguments_hash`). An approved grant could be re-routed with altered arguments. | **HIGH** |

---

## 2. Threat Model & Trust Boundaries

### 2.1 Attacker Profiles
1. **External Unauthenticated Attacker:** Attempts to call AgentOps APIs without credentials, forge JWTs, or brute-force tokens.
2. **Malicious / Compromised Tenant User:** Authenticated in Tenant A; attempts to access Tenant B's agents, executions, approvals, or audit trails (Horizontal Privilege Escalation).
3. **Compromised Autonomous Agent:** An agent whose prompt was injected (Prompt Injection) or whose model hallucinated high-risk actions. Attempts to invoke sensitive tools without approvals or exceed granted permissions.
4. **Internal Network / Replay Attacker:** Eavesdrops on network traffic or inspects logs; attempts to replay an expired or already-used approval grant.

### 2.2 Trust Boundaries

```
[ UNTRUSTED ZONE ]
External Clients / Users / LLM Model Outputs / Webhook Callers
        |
=== TRUST BOUNDARY 1: Authentication Gateway ====================
        |  (Strict JWT Signature, Algorithm Allowlist, Expiry, Nonce)
        v
[ IDENTITY ZONE ]
FastAPI Authentication Middleware & KeyManager
        |  (Resolves Token -> Active, Unrevoked Agent Record in Tenant)
        v
[ TRUSTED RUNTIME ZONE ]
AgentIdentity (Cryptographically Proven)
        |
=== TRUST BOUNDARY 2: Authorization & Policy Engine =============
        |  (RBAC check: identity.permissions >= contract.required_permissions)
        |  (If sensitive: Cryptographically Signed Approval Grant required)
        |  (Atomic distributed replay check in PostgreSQL)
        v
[ GOVERNED EXECUTION BOUNDARY ]
ToolExecutor
        |  (Fail-closed Pre-Execution Audit Event persisted in DB via RLS)
        v
Tool Handler Execution (Sandboxed external side effects)
        |
=== TRUST BOUNDARY 3: Persistent Database Layer =================
PostgreSQL 17 (RLS enforced via session app.tenant_id; Append-Only triggers)
```

---

## 3. Proposed Phase 2 Architecture

### 3.1 Component Breakdown

```
app/security/
├── identity.py               # Immutable domain AgentIdentity (retained & strengthened)
├── authentication.py         # Authentication interfaces & token extraction
├── jwt.py                    # Strict JWT validation (Ed25519 / ES256, asymmetric keys)
├── key_manager.py            # Asymmetric key loading, rotation, and JWKS support
├── identity_resolver.py      # Translates validated token claims to trusted AgentIdentity
├── authorization.py          # Authorization policy enhanced with persistent stores
├── approvals/
│   ├── models.py             # Domain models (ApprovalRequest, SignedApprovalGrant, Revocation)
│   ├── signing.py            # Cryptographic signing service (asymmetric private key)
│   ├── verification.py       # Cryptographic signature verification (public key)
│   ├── repository.py         # PostgreSQL repository for requests, grants, consumptions
│   ├── service.py            # Human/automated approval workflow orchestration
│   └── revocation.py         # Revocation checking & enforcement
└── delegation/
    ├── models.py             # Scoped delegation grants between agents
    ├── service.py            # Delegation issuance, validation, and attenuation
    └── policy.py             # Delegation enforcement in authorization engine
```

### 3.2 Design Principles
1. **Deny by Default:** Every operation is denied unless explicitly permitted by an unexpired, active credential and policy grant.
2. **Never Trust Client Claims:** Tenant ID, Agent ID, and Permissions are never read from request parameters or HTTP headers. They are derived exclusively from verified cryptographic tokens matched against the database.
3. **Payload Binding:** Approval grants must bind not only to `(tenant_id, agent_id, tool_name, tool_version, execution_id)`, but also to the SHA-256 hash of the normalized tool arguments (`arguments_hash`).
4. **Atomic Single-Use (Replay Prevention):** Consumed approvals are recorded in PostgreSQL with unique database constraints inside an atomic transaction.
5. **Separation of Concerns:**
   - **Authentication:** Verifies *who* is calling.
   - **Identity Resolution:** Maps identity to *tenant context and status*.
   - **Authorization:** Checks *what* permissions the identity possesses.
   - **Approval:** Verifies *explicit external consent* for a sensitive side-effect.

---

## 4. End-to-End Security Flows

### 4.1 Authentication & Identity Resolution Flow

```mermaid
sequenceDiagram
    autonumber
    actor Client as Client / Caller
    participant Middleware as Auth Middleware
    participant JWT as JWT Engine
    participant KeyMgr as Key Manager
    participant Resolver as Identity Resolver
    participant DB as PostgreSQL (agents & credentials)
    participant Context as Request Context

    Client->>Middleware: HTTP Request with Header: Authorization: Bearer <jwt>
    Middleware->>JWT: decode_and_validate(token)
    JWT->>KeyMgr: get_public_key(kid)
    KeyMgr-->>JWT: Public Key (Ed25519 / ES256)
    JWT->>JWT: Verify Signature, exp, nbf, iss, aud, jti
    JWT-->>Middleware: Validated Claims (sub, tenant_id, kid, jti)
    Middleware->>Resolver: resolve(tenant_id, sub)
    Resolver->>DB: Query agent status & registered permissions (scoped to tenant)
    DB-->>Resolver: AgentRecord (status: ACTIVE)
    Resolver->>Resolver: Construct immutable AgentIdentity
    Resolver-->>Middleware: Trusted AgentIdentity
    Middleware->>Context: Bind AgentIdentity to Request State
```

### 4.2 Governed Tool Invocation & Approval Flow

```mermaid
sequenceDiagram
    autonumber
    participant Agent as Agent Execution Task
    participant Executor as ToolExecutor
    participant Policy as AuthorizationPolicy
    participant ApprovalSvc as Approval Service
    participant DB as PostgreSQL (Approvals & Audit)
    participant Tool as Tool Handler

    Agent->>Executor: execute(ToolInvocationRequest)
    Executor->>DB: [Audit] EXECUTION_REQUESTED (Fail-closed)
    Executor->>Policy: authorize(identity, contract, execution_id, grant)
    Policy->>Policy: Check RBAC permissions
    alt Sensitive Tool (requires_approval == True)
        Policy->>ApprovalSvc: verify_grant(grant, request, identity)
        ApprovalSvc->>ApprovalSvc: 1. Verify Cryptographic Signature
        ApprovalSvc->>ApprovalSvc: 2. Check Expiration & Tenant/Agent Binding
        ApprovalSvc->>ApprovalSvc: 3. Verify arguments_hash matches request.arguments
        ApprovalSvc->>DB: 4. Check if Grant Revoked
        ApprovalSvc->>DB: 5. Atomic INSERT into approval_consumptions (ON CONFLICT FAIL)
        DB-->>ApprovalSvc: Consumed OK
    end
    Policy-->>Executor: AuthorizationDecision(ALLOWED)
    Executor->>DB: [Audit] EXECUTION_STARTED (Fail-closed)
    Executor->>Tool: Execute Handler
    Tool-->>Executor: Raw Output
    Executor->>Executor: Validate Output Schema & Size Limit
    Executor->>DB: [Audit] EXECUTION_SUCCEEDED
    Executor-->>Agent: ToolExecutionResult
```

---

## 5. Cryptographic Specifications

### 5.1 Token Algorithms & Key Management
- **Primary Algorithm:** `EdDSA` (Curve25519) — ultra-fast verification, constant-time execution, small signature footprint (64 bytes).
- **Secondary / Fallback Algorithm:** `ES256` (ECDSA with NIST P-256 and SHA-256) for corporate environments requiring FIPS 140-2 compliance.
- **Strict Allowlisting:** Symmetric algorithms (`HS256`, `HS384`, `HS512`) and `none` are **strictly forbidden** to prevent algorithm confusion attacks.
- **Key Identifiers (`kid`):** Every key must carry a `kid`. Unrecognized `kid` values are immediately rejected without performing signature computation.

### 5.2 Cryptographically Signed Approval Grant Structure

The grant token is formatted as a compact signed payload:

```json
{
  "header": {
    "alg": "EdDSA",
    "typ": "agentops-approval+jwt",
    "kid": "approval-signer-2026-v1"
  },
  "payload": {
    "iss": "agentops-approval-service",
    "aud": "agentops-runtime",
    "jti": "grant-uuid-8821",
    "tenant_id": "tenant-enterprise-prod",
    "agent_id": "incident-responder-01",
    "tool_name": "kubernetes.scale_deployment",
    "tool_version": "1.2.0",
    "execution_id": "exec-run-9901",
    "arguments_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "approved_by": "security-lead@enterprise.com",
    "iat": 1794916800,
    "nbf": 1794916800,
    "exp": 1794917700
  }
}
```

---

## 6. Distributed Replay Prevention & Revocation

### 6.1 Atomic Database Replay Protection
In-process memory sets do not protect multi-worker distributed clusters. Phase 2 introduces the `approval_consumptions` table:

```sql
CREATE TABLE public.approval_consumptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    grant_jti VARCHAR(128) NOT NULL,
    execution_id VARCHAR(128) NOT NULL,
    consumed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    consumed_by_agent_id VARCHAR(128) NOT NULL,
    CONSTRAINT uq_approval_consumption_jti UNIQUE (tenant_id, grant_jti)
);
```

**Atomic Consumption Transaction:**
```sql
-- Attempt atomic consumption
INSERT INTO public.approval_consumptions (
    tenant_id, grant_jti, execution_id, consumed_by_agent_id
) VALUES (
    :tenant_id, :grant_jti, :execution_id, :agent_id
);
-- If grant_jti was already consumed, PostgreSQL raises unique_violation (23505),
-- which translates directly to AuthorizationDenied("Approval has already been consumed").
```

### 6.2 Instantaneous Revocation Strategy
Approvals or agent credentials can be revoked before natural expiration:
1. Revocation records are written to `approval_revocations` or `agent_credential_revocations`.
2. High-performance lookup:
   - For fast path: In-memory LRU / Redis TTL cache populated on write.
   - Authoritative path: Direct database query within the RLS tenant context prior to granting approval or issuing execution.

---

## 7. Scoped Agent Delegation Model

### 7.1 The Confused Deputy Threat
When Agent A (Orchestrator) invokes Agent B (Worker), Agent B must not automatically inherit full system privileges.

### 7.2 Delegation Grant
A Delegation Grant establishes an attenuated permission envelope:
- **`delegator_agent_id`**: The originating agent.
- **`delegatee_agent_id`**: The target agent.
- **`scoped_permissions`**: Subset of delegator's permissions:
  $$\text{scoped\_permissions} \subseteq \text{delegator.permissions}$$
- **`depth_limit`**: Maximum chaining depth (default = 1, disallowing cascading sub-delegations).
- **`validity_window`**: Tightly bounded time-to-live (e.g., $\le 10$ minutes).

---

## 8. Database Schema & Migration Design

Phase 2 will be applied as Migration `c39d81e01234_phase2_identity_and_approvals.py` preserving existing tables and RLS policies.

```sql
-- =====================================================================
-- 1. AGENTS
-- =====================================================================
CREATE TABLE public.agents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    agent_id VARCHAR(128) NOT NULL,
    name VARCHAR(256) NOT NULL,
    description TEXT,
    subject_type VARCHAR(32) NOT NULL DEFAULT 'service',
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    permissions JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT ck_agents_status CHECK (status IN ('active', 'suspended', 'decommissioned')),
    CONSTRAINT ck_agents_subject_type CHECK (subject_type IN ('service', 'user')),
    CONSTRAINT uq_agents_tenant_agent UNIQUE (tenant_id, agent_id)
);

CREATE INDEX ix_agents_tenant_status ON public.agents (tenant_id, status);

-- =====================================================================
-- 2. AGENT CREDENTIALS
-- =====================================================================
CREATE TABLE public.agent_credentials (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    agent_id VARCHAR(128) NOT NULL,
    credential_type VARCHAR(32) NOT NULL,
    key_id VARCHAR(128) NOT NULL,
    public_key_pem TEXT NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    created_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE,
    CONSTRAINT ck_agent_cred_status CHECK (status IN ('active', 'revoked', 'expired')),
    CONSTRAINT uq_agent_credentials_key_id UNIQUE (tenant_id, key_id)
);

-- =====================================================================
-- 3. APPROVAL REQUESTS
-- =====================================================================
CREATE TABLE public.approval_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    agent_id VARCHAR(128) NOT NULL,
    tool_name VARCHAR(128) NOT NULL,
    tool_version VARCHAR(32) NOT NULL,
    execution_id VARCHAR(128) NOT NULL,
    arguments_hash VARCHAR(64) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    requested_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_at TIMESTAMP WITH TIME ZONE,
    decided_by VARCHAR(128),
    rejection_reason TEXT,
    CONSTRAINT ck_approval_req_status CHECK (status IN ('pending', 'approved', 'rejected', 'expired', 'revoked')),
    CONSTRAINT uq_approval_request_exec UNIQUE (tenant_id, execution_id)
);

-- =====================================================================
-- 4. APPROVAL CONSUMPTIONS (Replay Protection)
-- =====================================================================
CREATE TABLE public.approval_consumptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    grant_jti VARCHAR(128) NOT NULL,
    execution_id VARCHAR(128) NOT NULL,
    consumed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    consumed_by_agent_id VARCHAR(128) NOT NULL,
    CONSTRAINT uq_approval_consumptions_jti UNIQUE (tenant_id, grant_jti)
);

-- =====================================================================
-- 5. APPROVAL REVOCATIONS
-- =====================================================================
CREATE TABLE public.approval_revocations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    grant_jti VARCHAR(128) NOT NULL,
    revoked_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    revoked_by VARCHAR(128) NOT NULL,
    reason TEXT NOT NULL,
    CONSTRAINT uq_approval_revocations_jti UNIQUE (tenant_id, grant_jti)
);

-- =====================================================================
-- 6. AGENT DELEGATIONS
-- =====================================================================
CREATE TABLE public.agent_delegations (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id VARCHAR(128) NOT NULL,
    delegation_id VARCHAR(128) NOT NULL,
    delegator_agent_id VARCHAR(128) NOT NULL,
    delegatee_agent_id VARCHAR(128) NOT NULL,
    scoped_permissions JSONB NOT NULL,
    depth_limit INT NOT NULL DEFAULT 1,
    status VARCHAR(32) NOT NULL DEFAULT 'active',
    issued_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT ck_delegation_status CHECK (status IN ('active', 'revoked', 'expired')),
    CONSTRAINT uq_delegations_id UNIQUE (tenant_id, delegation_id)
);

-- =====================================================================
-- ROW LEVEL SECURITY (RLS) POLICIES FOR ALL PHASE 2 TABLES
-- =====================================================================
ALTER TABLE public.agents ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agents FORCE ROW LEVEL SECURITY;
CREATE POLICY agents_tenant_isolation ON public.agents
    FOR ALL TO agentops_runtime
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

ALTER TABLE public.agent_credentials ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_credentials FORCE ROW LEVEL SECURITY;
CREATE POLICY agent_credentials_tenant_isolation ON public.agent_credentials
    FOR ALL TO agentops_runtime
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

ALTER TABLE public.approval_requests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_requests FORCE ROW LEVEL SECURITY;
CREATE POLICY approval_requests_tenant_isolation ON public.approval_requests
    FOR ALL TO agentops_runtime
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

ALTER TABLE public.approval_consumptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_consumptions FORCE ROW LEVEL SECURITY;
CREATE POLICY approval_consumptions_tenant_isolation ON public.approval_consumptions
    FOR ALL TO agentops_runtime
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

ALTER TABLE public.approval_revocations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.approval_revocations FORCE ROW LEVEL SECURITY;
CREATE POLICY approval_revocations_tenant_isolation ON public.approval_revocations
    FOR ALL TO agentops_runtime
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

ALTER TABLE public.agent_delegations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.agent_delegations FORCE ROW LEVEL SECURITY;
CREATE POLICY agent_delegations_tenant_isolation ON public.agent_delegations
    FOR ALL TO agentops_runtime
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

-- Grant runtime privileges
GRANT SELECT, INSERT, UPDATE ON TABLE
    public.agents,
    public.agent_credentials,
    public.approval_requests,
    public.approval_consumptions,
    public.approval_revocations,
    public.agent_delegations
TO agentops_runtime;
```

---

## 9. Proposed Management & Execution API Endpoints

All endpoints require JWT Bearer Authentication and resolve `AgentIdentity` via FastAPI dependencies:

| Method | Endpoint | Description | Required Permission |
|---|---|---|---|
| `POST` | `/api/v1/auth/tokens/verify` | Verify current agent token & permissions | None (Authenticated) |
| `POST` | `/api/v1/tools/execute` | Governed tool invocation envelope | `tools:execute` |
| `POST` | `/api/v1/approvals/requests` | Request approval for sensitive tool | `approvals:request` |
| `GET` | `/api/v1/approvals/requests/{id}` | Query status of an approval request | `approvals:read` |
| `POST` | `/api/v1/approvals/{id}/approve` | Human/Admin approval (issues signed grant) | `approvals:grant` |
| `POST` | `/api/v1/approvals/{id}/reject` | Reject pending approval request | `approvals:grant` |
| `POST` | `/api/v1/approvals/grants/{jti}/revoke` | Immediately revoke an active grant | `approvals:revoke` |
| `POST` | `/api/v1/delegations` | Issue a scoped sub-delegation grant | `delegation:issue` |

---

## 10. Security Test Matrix

Phase 2 will implement comprehensive automated tests against the 15 required acceptance gates:

| Gate | Test Identifier | Target Validation |
|:---:|---|---|
| **01** | `test_missing_token_rejected` | Request without Authorization header returns 401 Unauthorized |
| **02** | `test_invalid_signature_rejected` | Tampered token signature fails signature verification |
| **03** | `test_expired_token_rejected` | Token with `exp < now` fails with ExpiredTokenError |
| **04** | `test_incorrect_issuer_rejected` | Untrusted or unknown `iss` claim rejected |
| **05** | `test_incorrect_audience_rejected` | Token for another audience (`aud != agentops-runtime`) rejected |
| **06** | `test_revoked_agent_credentials_rejected` | Active token for suspended/revoked agent rejected by resolver |
| **07** | `test_client_cannot_spoof_tenant` | Client claims `tenant_b`, but token belongs to `tenant_a` -> rejected |
| **08** | `test_agent_cannot_exceed_permissions` | Agent without contract permission blocked with `AuthorizationDenied` |
| **09** | `test_approval_cannot_be_reused` | Subsequent execution with same `jti` blocked by unique constraint |
| **10** | `test_approval_execution_id_binding` | Valid grant presented for mismatched `execution_id` rejected |
| **11** | `test_approval_tenant_binding` | Valid grant presented by Agent in Tenant B rejected by Tenant A check |
| **12** | `test_revoked_approval_rejected` | Grant listed in `approval_revocations` blocked even if unexpired |
| **13** | `test_expired_approval_rejected` | Grant with `expires_at < now` blocked |
| **14** | `test_delegation_attenuation` | Delegatee cannot be granted permissions not held by Delegator |
| **15** | `test_concurrent_approval_consumption` | Parallel concurrent invocations cannot consume the same grant twice |
| **+** | `test_key_rotation_in_flight` | Verification succeeds seamlessly during scheduled key rotation |

---

## 11. Proposed Dependencies

To support asymmetric cryptography and robust token verification without bloat:

1. **`cryptography`** (already installed transitively or standard in virtualenv):
   - For Ed25519 (`ed25519.Ed25519PrivateKey`, `Ed25519PublicKey`) and ECDSA curve verification.
2. **`pyjwt`**:
   - Industry standard RFC 7519 JWT implementation with native support for `cryptography` asymmetric algorithms and strict claim validation.

*No unnecessary heavy dependencies (e.g. Ory, Keycloak, or external server daemons) will be introduced.*

---

## 12. Ordered Implementation Plan (Phase 2 Roadmap)

1. **Task 2.1:** Security architecture specification & baseline verification (**Current**).
2. **Task 2.2:** Cryptographic JWT engine and Key Manager (`app/security/jwt.py`, `app/security/key_manager.py`).
3. **Task 2.3:** Database migration for Agents, Credentials, Approvals, Consumptions, and Delegations.
4. **Task 2.4:** Agent Identity Resolver & database repository (`app/security/identity_resolver.py`, `app/db/repository.py`).
5. **Task 2.5:** FastAPI authentication dependencies & middleware (`app/api/dependencies.py`).
6. **Task 2.6:** Signed approval grant generation, validation, and payload argument hashing.
7. **Task 2.7:** Atomic PostgreSQL replay protection (`approval_consumptions`).
8. **Task 2.8:** Approval revocation engine (`approval_revocations`).
9. **Task 2.9:** Scoped agent delegation engine (`app/security/delegation/`).
10. **Task 2.10:** Integration with `ToolExecutor` and comprehensive security test suite.

---

## 13. Acceptance Criteria for Phase 2 Completion

Phase 2 will be declared complete when:
- All 15 security gates in Section 10 pass automated testing.
- No `AgentIdentity` can be forged or adopted without valid cryptographic proof.
- Approvals are cryptographically signed, argument-bound, single-use, and revocable.
- PostgreSQL RLS isolates all new tables across tenants.
- Zero regressions in existing Phase 1 audit and tool execution tests.

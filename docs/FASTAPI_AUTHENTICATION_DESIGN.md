# AgentOps — FastAPI Authentication & Authorization Integration Design

**Document Version:** 1.0.0  
**Status:** Implemented & Verified  
**Phase:** Phase 2.4 — FastAPI Authentication Integration  
**Target Codebase:** `c:\Users\Bhavani\Agent Op\agentops-platform`

---

## 1. Executive Summary & Objective

Phase 2.4 integrates the cryptographic JWT verification engine (Phase 2.2) and persistent PostgreSQL identity resolution layer (Phase 2.3) into the FastAPI application runtime (`app/main.py`, `app/security/dependencies.py`).

The primary challenge resolved in this phase is the **authentication ordering constraint under PostgreSQL Row-Level Security (RLS)**:
1. When an HTTP request arrives, the incoming JWT claims (including `tenant_id`) are untrusted.
2. The server must retrieve the asymmetric public key matching the token header's `kid` under the configured `trusted_issuer` **before** the signature can be verified.
3. Because persistent registry tables enforce tenant-level RLS, the application must **never** trust or use an unverified `tenant_id` claim from an unauthenticated token to set database context (`app.tenant_id`).
4. We resolve this by providing a safe, read-only pre-authentication key lookup function (`public.lookup_public_credential`), ensuring `app.tenant_id` is only set **after** the signature, claims, and key ownership are cryptographically validated.

---

## 2. End-to-End Authentication Request Flow

```mermaid
sequenceDiagram
    autonumber
    actor Client as External Client / Agent
    participant API as FastAPI (app/main.py)
    participant Dep as Dependencies (get_current_agent)
    participant Verifier as JwtVerifier (app/security/jwt.py)
    participant PKM as PersistentKeyManager
    participant DB as PostgreSQL (PostgreSQL 17)
    participant Resolver as IdentityResolver
    participant Endpoint as Protected Route / Action

    Client->>API: HTTP Request (Authorization: Bearer <JWT>)
    API->>Dep: Depends(get_current_agent)
    Dep->>Dep: Extract Bearer token from header (fail 401 if missing/invalid scheme)
    Dep->>Verifier: verify_token(token) (tenant_id=None)
    Verifier->>Verifier: Parse unverified header (kid, alg). Never parse payload for tenant_id.
    Verifier->>PKM: verify_key_validity(kid, tenant_id=None)
    PKM->>DB: SELECT * FROM public.lookup_public_credential(trusted_issuer, kid)
    Note over PKM,DB: Pre-auth lookup executed under agentops_runtime via SECURITY DEFINER.<br/>No app.tenant_id is set; no unverified claims trusted.
    DB-->>PKM: Return public_key_pem, algorithm, status, validity bounds
    PKM->>PKM: Verify key status (reject revoked, expired, or retired outside grace period)
    PKM-->>Verifier: Return PublicKeyEntry
    Verifier->>Verifier: Asymmetric signature verification (EdDSA/ES256)<br/>Validate exp, nbf, iat, iss, aud, sub, jti, tenant_id
    Verifier->>PKM: validate_key_ownership(kid, iss, tenant_id, sub)
    Verifier-->>Dep: Return VerifiedToken (claims cryptographically proven)
    Dep->>Resolver: resolve_identity(verified_token)
    Note over Resolver,DB: Post-auth tenant session entered.<br/>tenant_session(verified_token.tenant_id) sets app.tenant_id.
    Resolver->>DB: Query public.agents & public.agent_credentials under RLS
    DB-->>Resolver: Return AgentRecord (status, baseline_permissions)
    Resolver->>Resolver: Assert status == 'active'; discard token payload permissions;<br/>Load authoritative server baseline_permissions
    Resolver-->>Dep: Return trusted, immutable AgentIdentity
    Dep->>API: Set request.state.identity & request.state.tenant_id
    API->>Endpoint: Invoke route handler with trusted AgentIdentity
    Endpoint-->>Client: HTTP 200 OK (Response data, no secrets)
```

---

## 3. Critical Security Boundaries

### 3.1 Pre-Authentication Public Key Lookup
* **Vulnerability Avoided:** If the application parsed an unverified JWT's `tenant_id` claim to query the database, an unauthenticated attacker could supply arbitrary strings to influence database transaction state or RLS filtering.
* **Architecture Solution:** 
  - Alembic migration `881bcb83d7fa` created `public.lookup_public_credential(p_issuer, p_kid)`.
  - Owned by `agentops_db_owner` with `SECURITY DEFINER` and `SET search_path = public, pg_temp`.
  - Strictly read-only (`STABLE`), querying exclusively by `(issuer, kid)`.
  - Granted execute permission to `agentops_runtime`.
  - Retrieves only the public key material and lifecycle timestamps needed for signature verification.
  - Direct `SELECT` queries on `public.agent_credentials` and `public.agents` remain strictly enforced by PostgreSQL Row-Level Security.

### 3.2 Post-Authentication Tenant Context Establishment
* Only after PyJWT cryptographically confirms the signature using the asymmetric public key is `verified_token.tenant_id` considered trusted.
* `IdentityResolver` opens `tenant_session(verified_token.tenant_id)`, executing:
  ```sql
  SELECT set_config('app.tenant_id', :tenant_id, true);
  ```
  This activates PostgreSQL RLS for that exact tenant.

### 3.3 Authoritative Permissions vs. Token Claims
* Any permissions present in incoming JWT claims are quarantined into `VerifiedToken.untrusted_claims` and rejected.
* Authoritative permissions are retrieved solely from `public.agents.baseline_permissions` in PostgreSQL.
* Runtime updates to an agent's permissions in the registry take effect immediately on subsequent requests without requiring token re-issuance.

---

## 4. HTTP Error Handling & Status Code Mapping

All authentication failures return HTTP 401 with standard `WWW-Authenticate: Bearer` response headers, and generic, uniform error details (`"Invalid authentication credentials."`) to prevent user/key enumeration. Detailed failure diagnostics are restricted to server-side structured security logs:

| Failure Condition | HTTP Status | Response Header | Public Response Detail | Structured Log Diagnostic |
| :--- | :--- | :--- | :--- | :--- |
| **Missing Authorization header** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Missing or empty Bearer token."` | `Authentication rejected: Missing or empty Authorization header.` |
| **Non-Bearer scheme (e.g. Basic)** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication scheme. Bearer scheme is required."` | `Authentication rejected: Invalid authentication scheme 'Basic'.` |
| **Malformed / empty Bearer token** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Missing or empty Bearer token."` | `Authentication rejected: Empty Bearer token value.` |
| **Invalid signature** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication credentials."` | `error_type=InvalidSignature, reason=...` |
| **Expired JWT token** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication credentials."` | `error_type=ExpiredToken, reason=...` |
| **Untrusted issuer / audience** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication credentials."` | `error_type=InvalidIssuer/InvalidAudience, reason=...` |
| **Unknown signing key (kid)** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication credentials."` | `error_type=UnknownSigningKey, reason=...` |
| **Revoked credential** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication credentials."` | `error_type=RevokedSigningKey, reason=...` |
| **Key ownership mismatch** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication credentials."` | `error_type=InvalidAgentIdentity, reason=...` |
| **Agent suspended** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication credentials."` | `agent_id=..., error_type=AgentSuspendedError, reason=...` |
| **Agent decommissioned** | `401 Unauthorized` | `WWW-Authenticate: Bearer` | `"Invalid authentication credentials."` | `agent_id=..., error_type=AgentDecommissionedError, reason=...` |
| **Missing required permission** | `403 Forbidden` | — | `"Forbidden: Insufficient agent permissions."` | `Authorization denied: agent_id=..., missing_permissions=...` |
| **PostgreSQL registry down** | `503 Service Unavailable` | — | `"Authentication registry service temporarily unavailable."` | `Authentication registry database unavailable: <exc>` |

---

## 5. Concurrency & Request Isolation

* **FastAPI Dependency Scope:** `get_current_agent` executes per request.
* **Zero Global Mutable State:** Identities are never stored in global variables, process singletons, or unbounded thread-locals.
* **Context Isolation:** Requests binding `request.state.identity` and `request.state.tenant_id` are bound only to the active `Request` instance and garbage-collected upon request completion.
* **Connection Pooling:** PostgreSQL connections checked out during identity resolution execute `set_config('app.tenant_id', ..., true)` with transaction-locality (`is_local=true`), ensuring that connection checkins automatically discard tenant context.

---

## 6. Observability & Security Logging

Structured logs are recorded via Python's standard `logging` module under logger name `agentops.security`:
* **Authentication Success:** Logged at `INFO` level:
  `Authentication succeeded: agent_id=<id>, tenant_id=<id>, kid=<kid>`
* **Authentication Failure:** Logged at `WARNING` level with failure type and sanitized reason:
  `Authentication rejected: error_type=<type>, reason=<reason>`
* **Authorization Denial:** Logged at `WARNING` level:
  `Authorization denied: agent_id=<id>, tenant_id=<id>, missing_permissions=<list>`
* **Service Unavailability:** Logged at `ERROR` level:
  `Authentication registry database unavailable: <exc>`

**Invariants Maintained:**
- Raw Bearer tokens and JWT strings are **never** logged.
- Private signing keys are **never** logged or stored in PostgreSQL.
- Database passwords and internal file paths are omitted from all logs.

---

## 7. Known Limitations & Roadmap Deferred Capabilities

1. **Persistent Approvals (Phase 2.5):** Approval grants and human-in-the-loop review tickets remain in-memory; persistent PostgreSQL storage and approval lifecycle will be implemented in Phase 2.5.
2. **Cryptographic Approval Verification (Phase 2.6):** Approval grants are not yet cryptographically signed by dedicated human/reviewer keys.
3. **Distributed Token Revocation & JTI Blacklisting (Phase 2.7):** Individual token `jti` revocation across distributed workers requires a distributed cache / Redis store.
4. **Agent-to-Agent Delegation (Phase 2.8):** On-behalf-of delegation chains and constrained sub-delegation are scheduled for Phase 2.8.

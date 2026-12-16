# AgentOps JWT Authentication & Key Management Specification

**Phase:** Phase 2.2 — Cryptographic JWT Engine and Key Manager  
**Status:** Implemented & Verified  
**Target Codebase:** `c:\Users\Bhavani\Agent Op\agentops-platform`

---

## 1. Overview & Core Security Decisions

The AgentOps JWT authentication engine establishes an asymmetric cryptographic trust boundary between external clients/agents and the AgentOps runtime execution platform.

Three core security principles are enforced:

1. **Permissions are Never Trusted from JWT Claims:**
   A valid cryptographic signature proves *who* issued the token and *which agent/tenant* presented it. It does **not** grant the permissions listed in token payload claims. Authoritative permissions must always be resolved server-side from the persistent agent registry and authorization policy.
2. **Signing Keys are Strictly Bound to Agent and Tenant Identities:**
   Every registered key specifies:
   - Expected Issuer (`iss`).
   - Bound Tenant ID (`tenant_id`).
   - Bound Agent ID (`agent_id` / `sub`).
   - Bound Algorithm (`EdDSA` or `ES256`).
   A valid signature from an unrelated key cannot authenticate an agent or switch tenants.
3. **Private Keys are Held Outside PostgreSQL:**
   Only public key material (`SubjectPublicKeyInfo` PEM format) and key metadata reside in application registry and database stores. Private signing keys remain with the agent/issuer or in an external KMS/HSM.

---

## 2. JWT Structure & Claims

### 2.1 Header
```json
{
  "typ": "JWT",
  "alg": "EdDSA",
  "kid": "agent-ed-key-01"
}
```
- **`typ`**: Must be `JWT`.
- **`alg`**: Must be one of `EdDSA` or `ES256`. All symmetric algorithms (`HS256`, `HS384`, `HS512`) and `none` are strictly rejected.
- **`kid`**: Required non-empty string. Used by `KeyManager` to locate the exact public key.

### 2.2 Payload
```json
{
  "iss": "agentops-auth",
  "aud": "agentops-runtime",
  "sub": "incident-responder-01",
  "tenant_id": "tenant-acme-corp",
  "iat": 1794916800,
  "nbf": 1794916800,
  "exp": 1794920400,
  "jti": "d4e2a149-8c90-4e3a-b58f-28771a39d892"
}
```

| Claim | Type | Description | Validation Rule |
|---|---|---|---|
| **`iss`** | String | Issuer authority | Must equal expected issuer (`agentops-auth`) and match key registration. |
| **`aud`** | String | Audience service | Must equal expected runtime audience (`agentops-runtime`). |
| **`sub`** | String | Subject / Agent ID | Must be non-empty and match the `agent_id` bound to the key. |
| **`tenant_id`** | String | Tenant scope | Must be non-empty and match the `tenant_id` bound to the key. |
| **`iat`** | Integer | Issued at timestamp | Must be present and valid epoch. |
| **`nbf`** | Integer | Not before timestamp | Current time must be $\ge \text{nbf} - \text{leeway}$. |
| **`exp`** | Integer | Expiration timestamp | Current time must be $\le \text{exp} + \text{leeway}$. |
| **`jti`** | String | Unique token ID | Must be non-empty string (UUID recommended). |

---

## 3. Asymmetric Signing & Verification

### 3.1 Supported Algorithms
- **`EdDSA` (Curve25519 / Ed25519):** High-speed, constant-time, collision-resilient asymmetric signatures. Primary algorithm for high-throughput agent operations.
- **`ES256` (NIST P-256 / SECP256R1 with SHA-256):** FIPS-compliant elliptic curve signature standard.

### 3.2 Verification Lifecycle (`JwtVerifier.verify_token`)
1. **Unverified Header Extraction:**
   - Extracts `alg` and `kid`.
   - Validates `alg \in \{\text{EdDSA}, \text{ES256}\}`.
   - Rejects `none`, `HS256`, `HS384`, `HS512` immediately.
2. **Key Retrieval & Status Verification:**
   - Looks up `PublicKeyEntry` via `KeyManager.get_key(kid)`.
   - Rejects if unknown (`UnknownSigningKey`).
   - Rejects if `status == REVOKED` (`RevokedSigningKey`).
   - Rejects if `status == EXPIRED` or $\text{expires\_at} \le \text{now}$ (`ExpiredSigningKey`).
3. **Algorithm Substitution Protection:**
   - Confirms header `alg` matches `key_entry.algorithm`.
4. **Cryptographic Signature Verification:**
   - Uses `jwt.decode` with the registered public key object.
   - Enforces `require: ["exp", "nbf", "iat", "iss", "aud", "sub", "jti"]`.
   - Applies 30-second clock skew leeway.
5. **Ownership & Identity Verification:**
   - Verifies `key_entry.issuer == claims["iss"]`.
   - Verifies `key_entry.tenant_id == claims["tenant_id"]`.
   - Verifies `key_entry.agent_id == claims["sub"]`.
   - Any mismatch raises `InvalidAgentIdentity`.
6. **Output Transformation (`VerifiedToken`):**
   - Emits an immutable `VerifiedToken` object.
   - Strips any `permissions` claim from trusted properties into `untrusted_claims`.

---

## 4. Key Management & Lifecycle

Implemented in `app/security/key_manager.py`:

```
PublicKeyEntry
  ├── kid: str
  ├── algorithm: AllowedAlgorithm (EdDSA | ES256)
  ├── public_key: Ed25519PublicKey | EllipticCurvePublicKey
  ├── public_key_pem: str
  ├── issuer: str
  ├── tenant_id: str
  ├── agent_id: str
  ├── status: KeyStatus (active | revoked | expired)
  ├── created_at: datetime (UTC)
  ├── expires_at: datetime (UTC)
  └── revoked_at: datetime | None (UTC)
```

### 4.1 Key Rotation
Zero-downtime key rotation is supported by registering multiple active keys for the same `(tenant_id, agent_id)` pair with distinct `kid` values:
1. Administrator/Agent registers `agent-key-v2` while `agent-key-v1` is still active.
2. New tokens are signed using `agent-key-v2`.
3. In-flight requests with `agent-key-v1` continue to be accepted until its expiry or revocation.
4. Once migration is complete, `agent-key-v1` is revoked.

### 4.2 Key Revocation
Calling `key_manager.revoke_key(kid, reason)` immediately changes `status` to `KeyStatus.REVOKED` and timestamps `revoked_at`. Subsequent verification attempts for tokens using that `kid` immediately fail with `RevokedSigningKey`.

---

## 5. Threat Model & Mitigations

| Threat | Attack Vector | Mitigation |
|---|---|---|
| **Algorithm Confusion** | Attacker sets `alg: HS256` using the public key as HMAC secret | `FORBIDDEN_ALGORITHMS` explicitly rejects `HS256`, `HS384`, `HS512`, and `none`. Strict algorithm allowlist enforced before key lookup. |
| **Key Substitution** | Attacker signs a token with their own key, claiming victim's `sub` or `tenant_id` | `validate_key_ownership` requires key's registered `tenant_id` and `agent_id` to strictly match token claims. |
| **Claim Injection** | Attacker includes `"permissions": ["admin:all"]` in token | Token permissions are isolated to `untrusted_claims`. `VerifiedToken` contains no trusted permissions. Authoritative permissions come exclusively from server-side registry. |
| **Replay of Expired Token** | Attacker re-presents captured expired token | `exp` claim verified with 30s max leeway. Key expiration also verified independently. |
| **Token Tampering** | Attacker alters payload or signature | Ed25519 / ES256 cryptographic verification fails, raising `InvalidSignature`. |

---

## 6. Production KMS / HSM Migration Strategy

In development and local environments, `KeyManager` operates as an in-memory registry populated at startup.

For production deployment:
1. **Public Key Retrieval via Database / JWKS:**
   - `KeyManager` interface will query PostgreSQL table `public.agent_credentials` (Phase 2.3) or a remote JWKS endpoint.
2. **KMS / Cloud HSM Integration:**
   - Production agents running in GCP / AWS / Azure will utilize Cloud KMS (e.g. Google Cloud KMS Asymmetric Signing with `EC_SIGN_P256_SHA256`) to sign JWTs.
   - The private key never touches application memory or disks.
   - The public key is exported to AgentOps runtime's `KeyManager`.
3. **Key Rotation Orchestration:**
   - KMS creates a new key version (`kid`).
   - AgentOps runtime registers the new public key version.
   - Agent switches signing to the new key version.

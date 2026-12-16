# Phase 2.5: Track 1 Remediation V3.3 Specification
## Authoritative Security, Integrity & Concurrency Architecture (T1-R13 – T1-R21)

---

### Executive Overview & Scope

This specification provides the comprehensive, authoritative remediation of independent review findings **T1-R13 through T1-R21** for **AgentOps Phase 2.5: Track 1 (Security & Integrity Contract)**, incorporating the **V3.3 Targeted Final Correction**.

In strict adherence to the project governance boundaries:
- **Phase 2.4 Baseline is Frozen:** Alembic head `881bcb83d7fa` remains unmodified.
- **Zero Application Modifications:** No files under `app/` are altered.
- **Zero Database Mutations:** No Alembic migrations, DDL, or DML are executed against the project database.
- **Honest Verification Scoping:** Clearly distinguishes `SPECIFIED`, `UNIT TESTED`, `SIMULATED`, and `DATABASE VERIFIED` evidence states.
- **Status:** **READY FOR INDEPENDENT REVIEW** (Review Status remains **HOLD — NOT APPROVED YET** pending independent review and verification in an isolated live PostgreSQL instance).

---

## 1. Remediation of T1-R13: PostgreSQL Operator Compatibility & Binding Check Constraint

### 1.1 Root Cause & PostgreSQL Version Compatibility
In PostgreSQL, subqueries are strictly prohibited inside table `CHECK` constraints (`ERROR: cannot use subquery in check constraint`, SQLSTATE `42601`). The expression `(SELECT count(*) FROM jsonb_object_keys(execution_binding)) = 12` fails syntax validation.

Regarding operator support:
- Single-key deletion (`jsonb - text`) was introduced in PostgreSQL 9.5.
- Multi-key array deletion (`jsonb - text[]`), utilized below to strip all 12 keys, was introduced in **PostgreSQL 10** (not PostgreSQL 9.5).
- **Supported Baseline:** Minimum supported PostgreSQL version for AgentOps is **PostgreSQL 14** (standard LTS across AWS RDS, GCP Cloud SQL, and Azure Database for PostgreSQL). The enterprise production target is **PostgreSQL 16+**.

### 1.2 Normative Subquery-Free Solution & Fail-Closed Evaluation
To enforce exactly 12 keys, with all 12 required keys present, no extra keys, and all 12 values typed strictly as JSON strings, the constraint utilizes native PostgreSQL JSONB key deletion (`jsonb - text[]`), presence operators (`?&`), and type inspection (`jsonb_typeof`).

Relational column consistency avoids unsafe casting `(execution_binding ->> 'col')::uuid = col`, which would raise an unhandled `invalid input syntax for type uuid` (SQLSTATE `22P02`) aborting the transaction before constraint evaluation. Instead, it compares `(execution_binding ->> 'col') = col::text`, which guarantees safe string equality against the already-validated table column.

```sql
ALTER TABLE public.approvals
ADD CONSTRAINT ck_approvals_binding_consistency CHECK (
    (
        -- 1. execution_binding must be a non-null JSONB object
        jsonb_typeof(execution_binding) = 'object' AND

        -- 2. All 12 required keys must be present
        execution_binding ?& array[
            'binding_version', 'tenant_id', 'action_id', 'execution_id',
            'requesting_actor_type', 'requesting_actor_id', 'tool_identifier',
            'tool_version', 'tool_contract_digest', 'tool_arguments_digest',
            'idempotency_token_digest', 'target_resource'
        ] AND

        -- 3. No extra keys permitted (deleting all 12 required keys leaves an empty JSON object)
        -- Supported in PostgreSQL 10+
        (
            execution_binding - array[
                'binding_version', 'tenant_id', 'action_id', 'execution_id',
                'requesting_actor_type', 'requesting_actor_id', 'tool_identifier',
                'tool_version', 'tool_contract_digest', 'tool_arguments_digest',
                'idempotency_token_digest', 'target_resource'
            ]
        ) = '{}'::jsonb AND

        -- 4. All 12 field values must be strictly JSON string type (rejects numbers, booleans, objects, arrays, and JSON nulls)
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

        -- 5. Pin envelope version to string '1'
        (execution_binding ->> 'binding_version') = '1' AND

        -- 6. Direct relational column consistency (safe text comparison against table columns)
        (execution_binding ->> 'tenant_id') = tenant_id::text AND
        (execution_binding ->> 'action_id') = action_id::text AND
        (execution_binding ->> 'execution_id') = execution_id::text AND
        (execution_binding ->> 'tool_identifier') = tool_identifier AND
        (execution_binding ->> 'tool_version') = tool_version AND
        (execution_binding ->> 'tool_contract_digest') = tool_contract_digest AND
        (execution_binding ->> 'tool_arguments_digest') = tool_arguments_digest AND
        (execution_binding ->> 'idempotency_token_digest') = idempotency_token_digest AND
        (execution_binding ->> 'target_resource') = target_resource AND

        -- 7. Requesting actor mutual exclusivity and exact ID match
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
    ) IS TRUE -- Guarantees fail-closed behavior: SQL NULL evaluates to FALSE and is rejected
);
```

### 1.3 Failure Case Matrix
| Failure Scenario | Input State | Triggered Condition | Result |
| :--- | :--- | :--- | :--- |
| **SQL NULL binding** | `execution_binding IS NULL` | `jsonb_typeof(NULL) = 'object'` $\to$ NULL $\to$ `IS TRUE` evaluates to `FALSE` | **REJECTED** (SQLSTATE `23514`) |
| **JSON null value** | `{"tool_arguments_digest": null}` | `jsonb_typeof(execution_binding -> 'tool_arguments_digest') = 'null'` | **REJECTED** (SQLSTATE `23514`) |
| **Missing key** | 11 keys provided (`target_resource` omitted) | `execution_binding ?& array[...]` evaluates to `FALSE` | **REJECTED** (SQLSTATE `23514`) |
| **Extra key** | 13 keys provided (`"extra": "exploit"`) | `(execution_binding - array[...]) = '{"extra": "exploit"}'::jsonb <> '{}'::jsonb` | **REJECTED** (SQLSTATE `23514`) |
| **Wrong JSON type** | `{"binding_version": 1}` (number) | `jsonb_typeof(execution_binding -> 'binding_version') = 'number'` | **REJECTED** (SQLSTATE `23514`) |
| **Malformed UUID** | `{"tenant_id": "not-a-uuid"}` | `(execution_binding ->> 'tenant_id') = tenant_id::text` compares `"not-a-uuid"` with relational UUID $\to$ `FALSE` | **REJECTED** (SQLSTATE `23514`) |
| **Relational mismatch**| Relational `agent_id = 'agent-02'`, binding has `'agent-01'` | Actor identity equality evaluates to `FALSE` | **REJECTED** (SQLSTATE `23514`) |

### 1.4 Verification Status
- **Status:** `SIMULATED` (15/15 test scenarios verified in Python via `scratch/test_binding_constraint_check.py`).
- **PostgreSQL Database Verification:** `NOT VERIFIED` (Blocked by unavailable local PostgreSQL service).

---

## 2. Remediation of T1-R14 & T1-R18: Complete Cryptographic Assertion Contract & Trust Boundary

### 2.1 Distinct Signer Roles, Key Ownership & Complete Signed Payloads
The architecture explicitly defines two distinct cryptographic operations with unabridged, byte-exact payload specifications:

| Dimension | Client Request Signature ($S_{\text{client}}$) | Gateway Assertion Token ($S_{\text{gateway}}$) |
| :--- | :--- | :--- |
| **Signer Identity** | Client (Calling Agent or Human Operator Interface) | FastAPI Gateway Ingestion Service (part of the TCB) |
| **Private Key Custody** | Client local keystore / TPM / WebCrypto | Hardware KMS / HSM (AWS KMS, GCP Cloud KMS, Vault Transit) |
| **Signed Message Format** | Complete length-prefixed domain-separated string $M_{\text{client}}$ | Conforming EdDSA (RFC 8037 / RFC 7515) JWT Token $M_{\text{gateway}}$ |
| **Verifier** | FastAPI Gateway Ingestion Service | Execution Worker Sandbox & Independent Auditor |
| **Public Key Registry** | Database table `app_security.client_public_keys` | Published JWKS (`app_security.gateway_public_keys`) |
| **Bootstrap & Retrieval** | Gateway queries DB at boot via read-only role `agentops_auth_reader` over mTLS; cached in memory. | Worker retrieves gateway public key from cluster JWKS endpoint (`https://gateway.internal.agentops.net/.well-known/jwks.json`). |
| **Revocation Mechanism** | Webhook / Redis pub/sub invalidates Gateway cache. | Bounded propagation window ($\le 60\text{s}$ cache TTL). |

#### 1. Exact Client Request Message ($M_{\text{client}}$)
The Client constructs the canonical arguments digest $D_{\text{args}} = \text{hex}(\text{SHA-256}(\text{RFC8785}(\text{tool\_arguments})))$ and signs the following byte sequence using $K_{\text{client-priv}}$:

$$\begin{aligned}
M_{\text{client}} = \;& \text{"AGENTOPS-CLIENT-REQUEST-V1:"} \mathbin{\Vert} \\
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
*(where $\text{len}(x)$ is a 4-byte unsigned big-endian integer representing the exact byte length of UTF-8 string $x$)*.

#### 2. Exact Gateway Assertion Token ($S_{\text{gateway}}$)
After validating $S_{\text{client}}$ and canonicalizing arguments, the Gateway constructs the 12-key envelope $B_{\text{bind-jcs}}$ and computes $D_{\text{bind}} = \text{hex}(\text{SHA-256}(B_{\text{bind-jcs}}))$. The Gateway mints an EdDSA (RFC 8037) JWT signed with $K_{\text{gateway-priv}}$:

- **JWT Header:**
  ```json
  {"alg":"EdDSA","crv":"Ed25519","typ":"JWT","kid":"gateway-kms-2026-prod-01"}
  ```
- **JWT Payload:**
  ```json
  {
    "iss": "agentops-gateway",
    "aud": "agentops-worker-runtime",
    "jti": "550e8400-e29b-41d4-a716-446655440000",
    "iat": 1773820000,
    "exp": 1773820300,
    "tenant_id": "11111111-1111-1111-1111-111111111111",
    "action_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "execution_id": "3f8d3840-7e3e-4d43-9831-29471f54cf21",
    "actor_type": "agent",
    "actor_id": "agent-orchestrator-01",
    "tool_identifier": "database_migration_tool",
    "tool_version": "1.2.0",
    "tool_arguments_digest": "c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869",
    "execution_binding_digest": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "client_nonce": "nonce-773a-44bf-8812"
  }
  ```
- **Signing Input:** `BASE64URL(UTF8(JCS(Header))) || '.' || BASE64URL(UTF8(JCS(Payload)))`
- **Signature:** $S_{\text{gateway}} = \text{Ed25519}_{\text{sign}}(K_{\text{gateway-priv}}, \text{SigningInput})$.

#### 3. Honest Revocation & Caching Boundary Disclosure
Workers cache the Gateway JWKS in local memory with a strict TTL of 60 seconds. When an administrative key revocation occurs:
- New token issuance is halted immediately at the Gateway KMS level.
- Workers with warm caches will continue to accept already-issued valid tokens until their 60-second cache TTL expires.
- **Therefore, key revocation is NOT instantaneous across workers; it is strictly bounded by the 60-second propagation window.** Replay protection is enforced by checking `jti` uniqueness and checking `exp` ($\le 300\text{s}$).

### 2.2 Complete Trusted-Byte Chain & Pipeline
```
[Client / Calling Agent]
       │
       ├─► 1. Compute D_args = hex(SHA-256(RFC8785(tool_arguments)))
       ├─► 2. Sign M_client using Client Private Key -> S_client
       │
       ▼ (Submits over TLS to Gateway API)
[FastAPI Gateway (TCB Boundary)]
       │
       ├─► 3. Look up Client Public Key by kid in local auth cache
       ├─► 4. Verify S_client over M_client (Fails closed on signature mismatch)
       ├─► 5. Canonicalize tool arguments to B_args_jcs via RFC 8785
       ├─► 6. Recompute D_args; verify matches M_client
       ├─► 7. Construct 12-key execution binding envelope: B_bind_jcs
       ├─► 8. Compute D_bind = hex(SHA-256(B_bind_jcs))
       ├─► 9. Sign M_gateway using Gateway KMS Key -> S_gateway
       │
       ▼ (Submits via mTLS as role agentops_runtime)
[PostgreSQL Database Engine]
       │
       ├─► 10. Stores execution_binding as binary JSONB (decomposed format)
       ├─► 11. Stores binding_digest as immutable TEXT column
       ├─► 12. Enforces subquery-free CHECK constraint ck_approvals_binding_consistency
       │
       │   CRITICAL TECHNICAL INVARIANT:
       │   PostgreSQL JSONB decomposes JSON, removes whitespace, and normalizes key order.
       │   Converting execution_binding::text in SQL DOES NOT reproduce B_bind_jcs.
       │   Therefore, PostgreSQL does NOT attempt to re-canonicalize or re-hash JSONB text.
       │   PostgreSQL enforces relational consistency and protects columns via immutability triggers.
       │
       ▼ (Claimed by Execution Worker over mTLS)
[Execution Worker Sandbox]
       │
       ├─► 13. Worker reads execution_binding JSONB and binding_digest from PostgreSQL.
       ├─► 14. Worker canonicalizes execution_binding via RFC 8785: B_verify_jcs
       ├─► 15. Worker asserts: hex(SHA-256(B_verify_jcs)) == binding_digest.
       └─► 16. Worker verifies S_gateway signature against Gateway JWKS.
```

### 2.3 Gateway-to-PostgreSQL Authentication & mTLS Identity Boundary
mTLS encryption alone does not establish application identity. The PostgreSQL server enforces strict certificate authentication and role mapping:

1. **PostgreSQL TLS Configuration (`postgresql.conf`):**
   ```ini
   ssl = on
   ssl_ca_file = '/etc/postgresql/certs/agentops_internal_ca.crt'
   ssl_cert_file = '/etc/postgresql/certs/postgres_server.crt'
   ssl_key_file = '/etc/postgresql/certs/postgres_server.key'
   ssl_crl_file = '/etc/postgresql/certs/agentops_crl.pem'
   ```
2. **Host-Based Access Rules (`pg_hba.conf`):**
   ```
   # TYPE    DATABASE     USER              ADDRESS         METHOD
   hostssl   agentops_db  agentops_runtime  10.0.10.0/24    cert clientcert=verify-full map=gateway_cert_map
   ```
3. **Certificate-to-Database-Role Mapping (`pg_ident.conf`):**
   ```
   # MAPNAME           SYSTEM-USERNAME (Client Cert CN)    PG-ROLE
   gateway_cert_map    gateway.internal.agentops.net       agentops_runtime
   ```
4. **Credential Isolation & Non-Repudiation:**
   - The Gateway client certificate (`gateway.internal.agentops.net`) is provisioned to Gateway pods via ephemeral in-memory volumes (Kubernetes SPIFFE/SPIRE).
   - Worker processes run in a separate subnet (`10.0.20.0/24`) and connect under role `agentops_worker` using a distinct worker certificate (`worker.internal.agentops.net`), which is strictly restricted to outbox claiming and has `REVOKE ALL` on `approvals`.
   - Impersonation of `agentops_runtime` is physically blocked by subnet firewalling + strict client certificate CN verification (`verify-full`).

---

## 3. Remediation of T1-R15: Procedure Authorization Context & Role Security Model

### 3.1 Unforgeable Authorization vs Custom GUCs
The setting `current_setting('agentops.authorized_procedure_context', true) = 'true'` is a custom PostgreSQL GUC (`PGC_USERSET`). Any connected session can issue `SET agentops.authorized_procedure_context = 'true';`.

**The GUC is NOT an unforgeable authorization token.**

The true security boundary is **PostgreSQL Discretionary Access Control (DAC), strict table privilege revocation, and `SECURITY DEFINER` encapsulation**:

### 3.2 Three-Tier Role Privilege Architecture
```
                         ┌─────────────────────────────────┐
                         │         agentops_admin          │
                         │   (NOLOGIN - Schema/Table Owner)│
                         └────────────────┬────────────────┘
                                          │ OWNS TABLES & PROCEDURES
                                          ▼
                         ┌─────────────────────────────────┐
                         │        agentops_definer         │
                         │   (NOLOGIN - Procedure Definer) │
                         │   • INSERT, UPDATE on approvals │
                         └────────────────┬────────────────┘
                                          │ EXECUTE ONLY (SECURITY DEFINER)
                                          ▼
                         ┌─────────────────────────────────┐
                         │        agentops_runtime         │
                         │   (LOGIN - App Connection Pool) │
                         │   • REVOKE ALL ON approvals     │
                         │   • SELECT ONLY (Read-Only)     │
                         │   • GRANT EXECUTE ON procedures │
                         └─────────────────────────────────┘
```

1. **Role Memberships:**
   - `agentops_admin`: `NOLOGIN`. Owns schemas and tables.
   - `agentops_definer`: `NOLOGIN`. Holds `INSERT` and `UPDATE` on `public.approvals`.
   - `agentops_runtime`: `LOGIN`. The application connection role.
   - **Crucial Invariant:** `agentops_runtime` is **NOT granted membership in `agentops_definer`** (`REVOKE agentops_definer FROM agentops_runtime;`). The application cannot run `SET ROLE agentops_definer`.
2. **Table Privilege Revocation:**
   ```sql
   REVOKE ALL ON public.approvals FROM PUBLIC, agentops_runtime;
   GRANT SELECT ON public.approvals TO agentops_runtime;
   GRANT INSERT, UPDATE ON public.approvals TO agentops_definer;
   ```
3. **Physical Proof of Direct Update Denial:**
   If an attacker or compromised application thread runs:
   ```sql
   SET agentops.authorized_procedure_context = 'true';
   UPDATE public.approvals SET status = 'approved' WHERE approval_id = '...';
   ```
   PostgreSQL evaluates table-level DAC privileges **before** evaluating row triggers. Because `agentops_runtime` lacks `UPDATE` privilege on `public.approvals`, PostgreSQL terminates execution immediately:
   `ERROR: permission denied for table approvals` (SQLSTATE `42501`).
   The query never reaches the trigger.
4. **Purpose of the Context Trigger:**
   The trigger acts as an internal defense-in-depth barrier inside `SECURITY DEFINER` execution to block bugs in definer procedures from executing raw SQL updates.

### 3.3 Direct-Update Attack Scenarios
| Attack Scenario | Execution Attempt | Defense Layer | Expected Rejection |
| :--- | :--- | :--- | :--- |
| **Raw SQL UPDATE** | `agentops_runtime` executes `UPDATE public.approvals SET status = 'approved'` | Table DAC Privileges | `ERROR: permission denied for table approvals` (SQLSTATE `42501`) |
| **GUC Forgery + UPDATE** | `agentops_runtime` executes `SET agentops.authorized_procedure_context = 'true'; UPDATE public.approvals ...` | Table DAC Privileges | `ERROR: permission denied for table approvals` (SQLSTATE `42501`) |
| **Role Escalation Attempt** | `agentops_runtime` executes `SET ROLE agentops_definer` | Role Membership Check | `ERROR: permission denied to set role "agentops_definer"` (SQLSTATE `42501`) |
| **Definer Direct UPDATE** | Internal function running as `agentops_definer` updates without setting GUC | Lifecycle Trigger | `ERROR: DIRECT_UPDATE_PROHIBITED` (SQLSTATE `55000`) |

---

## 4. Remediation of T1-R16: Equivalence Tuple Reconciliation & Table Constraints

### 4.1 Authoritative 30-Column Schema Inventory
Every actual column in `public.approvals` appears **exactly once** in this mutually exclusive classification:

| Column Name | PostgreSQL Type | Classification | Mutability | Insert-Time Invariant | Enforcement Mechanism |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `approval_id` | `UUID` | Generated System Key | **IMMUTABLE** | `DEFAULT gen_random_uuid()` | Primary Key Constraint |
| `tenant_id` | `TEXT` | Input Equivalence (Lookup) | **IMMUTABLE** | Valid tenant string | Table UNIQUE Constraint (`uq_approvals_tenant_idempotency`) |
| `idempotency_token_digest` | `TEXT` | Input Equivalence (Lookup) | **IMMUTABLE** | Valid SHA-256 hex (64 chars) | Table UNIQUE Constraint (`uq_approvals_tenant_idempotency`) |
| `action_id` | `UUID` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid UUID | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `execution_id` | `UUID` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid UUID | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `requesting_actor_type` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | `'agent'` or `'operator'` | Check Constraint `ck_approvals_requesting_actor_type` |
| `requesting_agent_id` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Required if actor is agent | Mutual Exclusivity Check Constraint |
| `requesting_operator_id` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Required if actor is operator | Mutual Exclusivity Check Constraint |
| `tool_identifier` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid registered tool | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `tool_version` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid SemVer string | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `tool_contract_digest` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid SHA-256 hex | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `tool_arguments_digest` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid SHA-256 hex | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `target_resource` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | NFC-normalized URI/resource | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `max_retries` | `INTEGER` | Input Equivalence (Explicit) | **IMMUTABLE** | $\ge 0$ (Default: 3) | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `expires_at` | `TIMESTAMPTZ` | Input Equivalence (Explicit) | **IMMUTABLE** | $> \text{now} + 60\text{s}$ | Stored Procedure Invariant Check |
| `execution_binding` | `JSONB` | Input Equivalence (Explicit) | **IMMUTABLE** | 12-key canonical JSON object | Check Constraint `ck_approvals_binding_consistency` |
| `execution_binding_digest` | `TEXT` | Input Equivalence (Explicit) | **IMMUTABLE** | Valid SHA-256 hex | Stored Procedure & Trigger `IS DISTINCT FROM` |
| `arguments` | `JSONB` | Payload Storage | **IMMUTABLE** | Non-null JSON value | Stored Procedure & Immutability Trigger |
| `created_at` | `TIMESTAMPTZ` | System Audit Timestamp | **IMMUTABLE** | `DEFAULT clock_timestamp()` | Immutability Trigger |
| `updated_at` | `TIMESTAMPTZ` | System Audit Timestamp | **MUTABLE** | `DEFAULT clock_timestamp()` | Trigger updates timestamp on each transition |
| `status` | `TEXT` | Mutable Lifecycle State | **MUTABLE** | Initial state MUST be `'pending'` | Lifecycle State Machine Trigger (`ck_approvals_status`) |
| `decided_at` | `TIMESTAMPTZ` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Trigger enforces timestamp on decision |
| `decided_by_actor_type` | `TEXT` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Trigger enforces `'operator'` on approval |
| `decided_by_agent_id` | `TEXT` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Mutual exclusivity on decider |
| `decided_by_operator_id` | `TEXT` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Mutual exclusivity on decider |
| `decision_reason` | `TEXT` | Mutable Decision Audit | **MUTABLE** | `NULL` on insertion | Trigger records justification |
| `consumed_at` | `TIMESTAMPTZ` | Mutable Consumption Audit | **MUTABLE** | `NULL` on insertion | Trigger enforces timestamp on dispatch |
| `consumed_by_actor_type` | `TEXT` | Mutable Consumption Audit | **MUTABLE** | `NULL` on insertion | Trigger enforces `'worker'` or `'agent'` |
| `consumed_by_agent_id` | `TEXT` | Mutable Consumption Audit | **MUTABLE** | `NULL` on insertion | Mutual exclusivity on consumer |
| `consumed_by_operator_id` | `TEXT` | Mutable Consumption Audit | **MUTABLE** | `NULL` on insertion | Mutual exclusivity on consumer |

**Inventory Accounting:**
- Input Equivalence Tuple: Exactly 16 columns (2 lookup + 14 explicit).
- Payload Storage: Exactly 1 column (`arguments`).
- System Audit Keys/Timestamps: Exactly 3 columns (`approval_id`, `created_at`, `updated_at`).
- Mutable Lifecycle & Transition Audit: Exactly 10 columns (`status`, `decided_*`, `consumed_*`, `decision_reason`).
- **Total Mutually Exclusive Columns: EXACTLY 30.**
- *Note on `status`:* Appears exactly once in the schema inventory under Mutable Lifecycle State. On insertion, its invariant requires `'pending'`; subsequently, its transitions are strictly governed by `trg_enforce_approval_lifecycle_transitions`.

### 4.2 Table-Level UNIQUE CONSTRAINT vs Partial Index
In PostgreSQL, `ON CONFLICT ON CONSTRAINT <constraint_name>` requires an actual table-level constraint created via `ADD CONSTRAINT ... UNIQUE (...)`. It cannot target a partial unique index (`CREATE UNIQUE INDEX ... WHERE ...`).

Therefore, `uq_approvals_tenant_idempotency` is formally specified as a **non-partial table-level UNIQUE constraint**:
```sql
ALTER TABLE public.approvals
ADD CONSTRAINT uq_approvals_tenant_idempotency UNIQUE (tenant_id, idempotency_token_digest);
```

### 4.3 Stored Procedure Equivalence Verification
```sql
-- Acquire FOR SHARE lock on conflicting row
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
   v_existing.target_resource IS DISTINCT FROM v_norm_target_resource OR
   v_existing.max_retries IS DISTINCT FROM v_tool.max_retries OR
   v_existing.expires_at IS DISTINCT FROM p_expires_at OR
   v_existing.execution_binding IS DISTINCT FROM v_binding OR
   v_existing.execution_binding_digest IS DISTINCT FROM v_binding_digest THEN
    RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT: Key % reused with divergent parameters', p_idempotency_key
        USING ERRCODE = '23505';
END IF;

-- Identical match: return existing approval without modification
RETURN QUERY SELECT v_existing.approval_id, v_existing.status, TRUE;
RETURN;
```

---

## 5. Remediation of T1-R20: PostgreSQL Transaction Ownership & Lock Lifetime

### 5.1 Caller Transaction Ownership vs Procedure Scope
In PostgreSQL, stored functions (`CREATE FUNCTION ...`) run inside the caller's transaction context and cannot execute independent transaction control statements (`BEGIN` or `COMMIT`). The transaction boundary is owned strictly by the connecting database client (the FastAPI Gateway connection pool).

```
[Application Caller / Gateway Session]
       │
       ▼ Starts Transaction: BEGIN (or autocommit single-statement execution)
[PostgreSQL Backend Transaction Engine]
       │
       ├─► 1. Invokes: SELECT * FROM public.request_approval(...)
       │
       ├─► 2. Function acquires row lock:
       │      SELECT is_active INTO v_active FROM public.system_actors
       │      WHERE actor_id = p_actor_id FOR SHARE;
       │
       ├─► 3. Function validates active state:
       │      IF NOT v_active THEN RAISE EXCEPTION 'AUTHORIZATION_DENIED'; END IF;
       │
       ├─► 4. Function executes inserts:
       │      INSERT INTO public.approvals (...) VALUES (...);
       │      INSERT INTO public.dispatch_outbox (...) VALUES (...);
       │
       ├─► 5. Function returns result record to caller.
       │
       ▼ (FOR SHARE lock held continuously throughout Steps 1 - 5)
[Application Caller / Gateway Session]
       │
       ▼ Ends Transaction: Issues COMMIT
[PostgreSQL Backend Transaction Engine]
       │
       └─► Lock is released ONLY upon successful transaction COMMIT.
```

### 5.2 Network Connection Drop & Uncertain Commit Outcomes
1. **Network Disconnect Mid-Execution:**
   - If a network partition occurs while Step 2, 3, or 4 is executing, the PostgreSQL backend detects socket closure (via `client_connection_check_interval` and TCP keepalive timeouts). PostgreSQL immediately issues an automatic `ROLLBACK`, releasing the `FOR SHARE` lock. Zero orphaned records are created.
2. **Connection Drop Around COMMIT (The Uncertain Commit State):**
   - If the connection drops *after* the client transmits `COMMIT` but *before* receiving server acknowledgement, the outcome is **UNKNOWN/UNCERTAIN** to the client.
   - **Resolution Contract:** The client reconnects and retries the exact same request using the exact same `idempotency_key`. If the previous transaction committed, the 16-field equivalence check returns the existing approval record with `is_duplicate = TRUE`. If the previous transaction rolled back, the new attempt inserts it cleanly.

---

## 6. Remediation of T1-R21: External Idempotency & Reconciliation Contract

### 6.1 Stable External Idempotency Key Formula
To guarantee that retrying an interrupted task does not cause duplicate external side effects, the external idempotency key **MUST remain stable across all attempts of the same logical side effect**. The `attempt_number` is strictly excluded from the external deduplication key and is recorded exclusively in internal execution audit metadata:

$$\text{idempotency\_key}_{\text{external}} = \text{hex}(\text{SHA-256}(\text{"AGENTOPS-EXT-IDEMPOTENCY-V1:"} \mathbin{\Vert} \text{len}(E) \mathbin{\Vert} E \mathbin{\Vert} \text{len}(T) \mathbin{\Vert} T \mathbin{\Vert} \text{len}(C) \mathbin{\Vert} C))$$
- Domain prefix: `"AGENTOPS-EXT-IDEMPOTENCY-V1:"`
- Length prefix: 4-byte unsigned big-endian integer for each component
- Components: $E = \text{execution\_id}$ (UUID string), $T = \text{tool\_identifier}$ (string), $C = \text{tool\_call\_id}$ (string).

*Verification:* Attempts 1, 2, and 3 of the same logical tool call produce the exact same external idempotency key, allowing providers (e.g. Stripe, AWS) to suppress duplicate executions.

### 6.2 Strengthened Provider Capability Classes & Safe Retries
In distributed systems, terminating a local worker via `SIGTERM`/`SIGKILL` provides zero rollback for network requests already in-flight. The platform defines explicit operational contracts across three provider capability classes:

| Provider Class | Capabilities | Worker In-Flight Interrupt Behavior | Automated Retry Allowed? | Reconciliation Protocol & Mandatory Pre-Conditions |
| :--- | :--- | :--- | :---: | :--- |
| **Class A (Full Support)** | Supports idempotency keys AND status/GET API (e.g. Stripe, AWS ClientRequestToken). | Marks outbox row `INTERRUPTED_UNCERTAIN`. | **YES (Controlled)** | Janitor daemon queries provider status using $\text{idempotency\_key}_{\text{external}}$ before permitting retry or marking completed. |
| **Class B (Blind Idempotent)** | Supports idempotency keys, but NO status API (e.g. webhooks with deduplication headers). | Marks outbox row `INTERRUPTED_UNCERTAIN`. | **YES (Conditional)** | Automated retry is permitted **ONLY IF** provider documents that idempotency retention window $\ge$ retry window (e.g. $\ge 1$ hour) AND duplicate requests with identical parameters return cached response without duplicate side effects. If retention is unknown or expired, retry is **BLOCKED**. |
| **Class C (Non-Idempotent)** | Does NOT support idempotency keys (e.g. legacy REST, arbitrary shell scripts). | Marks outbox row `INTERRUPTED_UNCERTAIN`. | **STRICTLY PROHIBITED** | Automated retries are **disabled**. Task is flagged `REQUIRES_OPERATOR_MANUAL_RECONCILIATION` and an administrative alert is raised. |

---

## 7. Isolated PostgreSQL Security Verification Plan

When a disposable, isolated PostgreSQL 14/16 instance is provisioned, the following test plan must be executed to verify database security guarantees:

1. **Table DAC Enforcement:** Connect as `agentops_runtime` and execute `UPDATE public.approvals SET status = 'approved'`. Must raise `42501` (`permission denied for table approvals`).
2. **Role Escalation Prevention:** Connect as `agentops_runtime` and execute `SET ROLE agentops_definer`. Must raise `42501` (`permission denied to set role`).
3. **GUC Bypass Prevention:** Connect as `agentops_runtime`, execute `SET agentops.authorized_procedure_context = 'true';`, then attempt `UPDATE`. Must fail with `42501` at table DAC check before trigger.
4. **Procedure Search Path Hardening:** Assert that all `SECURITY DEFINER` functions have `search_path = pg_catalog, public, pg_temp;`.
5. **Execution Privileges:** Connect as `PUBLIC` / unauthenticated and attempt `SELECT public.request_approval(...)`. Must be denied.
6. **Certificate Authentication:** Connect with valid Gateway client cert (`CN=gateway.internal.agentops.net`) $\to$ maps to `agentops_runtime`. Connect with worker cert (`CN=worker.internal.agentops.net`) $\to$ maps to `agentops_worker`.
7. **Worker Privilege Isolation:** Connect as `agentops_worker` and attempt `SELECT * FROM public.approvals`. Must be denied with `42501`.
8. **Idempotency Concurrency:** Launch 10 concurrent sessions inserting identical approval parameters. Exactly 1 must return `is_duplicate = FALSE`; 9 must return `is_duplicate = TRUE` with identical `approval_id`.
9. **Actor Lock Serialization:** Session 1 locks actor `FOR SHARE` inside transaction; Session 2 attempts `UPDATE system_actors SET is_active = false`. Session 2 must block until Session 1 commits.

---

## 8. Real RFC 8785 Canonicalizer Conformance (T1-R17)

### 8.1 Cross-Runtime Conformance Scope
Real RFC 8785 canonicalizers were authored from raw specifications in Python (`scratch/test_rfc8785_real_canonicalizer.py`) and Node.js (`scratch/test_rfc8785_real_canonicalizer.js`):
1. **UTF-16 Code-Unit Key Sorting:** Real sorting by UTF-16 code units. Non-BMP character U+1F680 (🚀, UTF-16 `0xD83D 0xDE80`) sorts before U+FFFD (`0xFFFD`).
2. **Escaping:** Control characters U+0000..U+001F escaped as `\u00XX` lowercase hex, short escapes used, solidus `/` unescaped.
3. **Duplicate Keys:** Parser strictly rejects duplicate keys before canonicalization.
4. **Number Formatting:** Implements ECMAScript `Number.prototype.toString()`, normalizes `-0.0` to `0`, handles decimal/exponential notation boundaries ($10^{-6}$ vs $10^{-7}$, $10^{20}$ vs $10^{21}$).

### 8.2 Verification Status
- **Status:** `UNIT TESTED` (15 real canonicalizer tests passed across Python and Node.js).
- **PostgreSQL Database Verification:** N/A (Runs inside Gateway TCB prior to database ingestion).

---

## 9. V3.3 Change Log & Traceability

| Review Finding | V3.2 State | V3.3 Remediation & Final Architectural Decision | Document Section |
| :--- | :--- | :--- | :--- |
| **External Idempotency Key (T1-V33-01 / R21)** | Included `attempt_number` in the hash, causing key divergence across retries. | Excluded `attempt_number` from the external idempotency key. Formulated length-prefixed domain-separated hash based on `(execution_id, tool_id, tool_call_id)`. Added tests proving attempt key stability. | Section 6.1 |
| **30-Column Schema Inventory (T1-V33-02 / R16)** | Counted `status` twice (in initial state invariants and in mutable lifecycle fields). | Provided an authoritative 30-column table inventory where every column appears exactly once. Explicitly categorized `status` under Mutable Lifecycle State with an initial insert invariant of `'pending'`. | Section 4.1 |
| **Transaction Semantics (T1-V33-03 / R20)** | Showed `BEGIN...COMMIT` statements inside a function; did not address connection drop around commit. | Clarified that stored functions run inside caller-owned transactions. Documented client transaction boundaries, socket drop rollback, and uncertain commit resolution via idempotency. | Section 5.1, 5.2 |
| **Cryptographic Assertion Contract (T1-V33-04 / R14, R18)** | Abbreviated message definitions (`...`); claimed instant revocation despite worker caching. | Specified complete byte-exact formulas for $M_{\text{client}}$ and $M_{\text{gateway}}$ JWT. Disclosed realistic 60-second propagation window for key revocation due to worker JWKS caching. | Section 2.1 |
| **Provider Capability Classes (T1-V33-05 / R21)** | Class B allowed retries without checking provider retention windows. | Strengthened Class B: retries allowed only if provider retention $\ge$ retry timeout and duplicate suppression is documented. Class C retries strictly prohibited. | Section 6.2 |
| **PostgreSQL Integration Test Plan (T1-V33-06 / R15, R18)** | High-level test goals without detailed privilege and role escalation test steps. | Expanded into a comprehensive 9-point isolated PostgreSQL test plan covering DAC, role escalation, GUC bypass, search path, mTLS, and multi-session concurrency. | Section 7.0 |
| **Traceability Consistency (T1-V33-07 / R20)** | Traceability matrix contained the phrase "FOR SHARE non-blocking reader semantics". | Removed the inaccurate phrase from all documentation and traceability matrices. Reconciled strict conflict semantics (`FOR SHARE` conflicts with `FOR UPDATE`). | Section 5.1 & Traceability |

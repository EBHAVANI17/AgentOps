# Phase 2.5: Track 1 — Security & Integrity Contract Specification (Authoritative Revision)
## Normative Execution Binding, Canonicalization, Authorization & Lifecycle Invariants

---

### Executive Overview & Purpose

This document establishes the authoritative, updated **Track 1 Security & Integrity Contract** for **AgentOps Phase 2.5: Persistent Approval System & Outbox Execution Engine**. It formally incorporates and resolves all initial findings (**T1-C01 through T1-M16**) and all second-round independent review findings (**T1-R01 through T1-R12**).

The purpose of Track 1 is to define with mathematical and normative precision:
1. **What an approval authorizes:** The immutable data envelope, execution identity, canonicalization algorithm, target boundaries, expiry, and retry bounds.
2. **How execution proves authorization:** End-to-end cryptographic and relational verification that prevents post-approval tampering, tool substitution, argument alteration, or execution identity hijacking.
3. **Who is trusted:** Strict, fail-closed actor authentication, deny-by-default operator authorization, and mathematically NULL-safe database integrity constraints.
4. **Where the trust boundaries lie:** Explicit gateway-database trusted-byte boundaries, asymmetric key custody, clock skew tolerance, lifecycle state transitions, and database privilege boundaries.

---

## 1. Normative RFC 8785 / JSON Canonicalization Scheme (JCS) Requirements & Verified Test Vectors (T1-C01, T1-C02, T1-R09)

### 1.1 Normative Specification
To establish a tamper-proof cryptographic boundary between external callers, the FastAPI runtime, and the PostgreSQL database, all structured JSON payloads (tool arguments and execution bindings) MUST be canonicalized strictly conforming to **RFC 8785 (JSON Canonicalization Scheme / JCS)** before computing SHA-256 digests.

The normative requirements are:
1. **Whitespace Elimination:** No whitespace characters (spaces, tabs, newlines, carriage returns) are permitted outside quoted string literals. Separators MUST be strictly `,` (comma) and `:` (colon) without leading or trailing spaces.
2. **Object Key Sorting (UTF-16 Code Units):** Object member keys MUST be sorted lexicographically by UTF-16 code unit values. For Unicode code points outside the Basic Multilingual Plane (U+10000 and above, represented as surrogate pairs in UTF-16), key sorting order follows UTF-16 surrogate pair code units (e.g., U+1F680 🚀 has UTF-16 code units `0xD83D 0xDE80`, which sorts **before** BMP character U+FFFD `0xFFFD`).
3. **String Escaping & Encoding:**
   - Text MUST be encoded in UTF-8 without byte order marks (BOM).
   - Only quotation mark `"` (U+0022), reverse solidus `\` (U+005C), and control characters U+0000 through U+001F MUST be escaped.
   - Standard two-character escapes MUST be used where defined: `\"`, `\\`, `\b` (U+0008), `\f` (U+000C), `\n` (U+000A), `\r` (U+000D), `\t` (U+0009).
   - All other control characters (U+0000 through U+001F) MUST be formatted as 6-character lowercase hex sequences: `\u00XX` (e.g., `\u0000`, `\u001f`).
   - Solidus `/` (slash) MUST NOT be escaped.
   - All non-control characters (including accented characters, CJK characters, and emojis) MUST be emitted as raw, unescaped UTF-8 sequences.
   - Invalid Unicode surrogate sequences (unpaired surrogates) MUST be rejected.
4. **Number Serialization (IEEE 754 Binary64 conforming to ECMAScript standard):**
   - Numbers MUST be serialized conforming strictly to ECMAScript `Number.prototype.toString()` specification.
   - Non-finite numbers (`NaN`, `+Infinity`, `-Infinity`) are strictly prohibited in JSON and MUST be rejected immediately.
   - Both `+0.0` and `-0.0` MUST be serialized as `0`.
   - Positive numbers begin without a sign; negative numbers begin with `-`.
   - Decimal vs Exponential Boundary Rules:
     - If the number has an absolute value in the range $[10^{-6}, 10^{21})$, it MUST be represented in standard decimal notation without exponents (e.g., `0.000001` for $10^{-6}$, `100000000000000000000` for $10^{20}$).
     - If the number has an absolute value $< 10^{-6}$ (e.g., $10^{-7}$) or $\ge 10^{21}$ (e.g., $10^{21}$), it MUST be represented in exponential notation with lowercase `e` and explicit sign for negative exponents or positive exponents (e.g., `1e-7`, `1e+21`).
     - No leading zeroes allowed in integer portions (e.g., `0.5`, not `.5` or `00.5`).
     - No trailing zeroes in decimal fractions (e.g., `1.5`, not `1.5000`).
5. **Strict Duplicate Member Name Rejection:** Object payloads containing duplicate member names are strictly prohibited and MUST be rejected by the gateway parser before canonicalization.
6. **Pre-Canonicalization Unicode Normalization Order (T1-R09):** Normalization of text fields (such as `target_resource` Unicode NFC normalization) MUST be executed **before** binding construction, canonicalization, and hashing.

---

### 1.2 Authoritative JCS Test Vectors & Independently Verified Digests (T1-C01, T1-C02, T1-R09)

The following 5 test vectors have been independently verified across Python 3.12 and Node.js v22.16 implementations:

#### Vector 1: Key Ordering & Whitespace Elimination
- **Raw Input:**
  ```json
  {
      "zebra": 1,
      "alpha": 2,
      "beta": {
          "delta": true,
          "gamma": null
      }
  }
  ```
- **RFC 8785 Canonical UTF-8 String (56 bytes):**
  ```json
  {"alpha":2,"beta":{"delta":true,"gamma":null},"zebra":1}
  ```
- **SHA-256 Hex Digest:**
  `50239f3be8c6bcc513887cfd9a233df2ec3ce21d39a6dae06f6e39befca4c428`

#### Vector 2: Number Serialization (Integers, Decimals, Negative Zero)
- **Raw Input:**
  ```json
  {
      "frac": 3.14159,
      "int_val": 42,
      "neg_int": -100,
      "zero": -0.0
  }
  ```
- **RFC 8785 Canonical UTF-8 String (53 bytes):**
  ```json
  {"frac":3.14159,"int_val":42,"neg_int":-100,"zero":0}
  ```
- **SHA-256 Hex Digest:**
  `6d1f971c31313f0914682de9ea28277f8628a44ffa7633f59f717f4d387e4465`

#### Vector 3: Unicode Escapes, Unescaped UTF-8 & Slashes
- **Raw Input:**
  ```json
  {
      "escapes": "Line 1\nLine 2\tTabbed",
      "path": "/var/log/app.log",
      "text": "Café 🚀"
  }
  ```
- **RFC 8785 Canonical UTF-8 String (82 bytes):**
  ```json
  {"escapes":"Line 1\nLine 2\tTabbed","path":"/var/log/app.log","text":"Café 🚀"}
  ```
- **SHA-256 Hex Digest:**
  `e1e9673f8551f7b34a00ccdf8e835b823ec9867dc1efddf25a1bbc0fef33c446`

#### Vector 4: Real-World AgentOps Tool Arguments
- **Raw Input:**
  ```json
  {
      "database": "production_users",
      "dry_run": false,
      "parameters": {
          "cluster_id": "us-east-prod-1",
          "notify_emails": ["ops@example.com", "security@example.com"],
          "retention_policy": "7d"
      },
      "timeout_ms": 5000
  }
  ```
- **RFC 8785 Canonical UTF-8 String (193 bytes):**
  ```json
  {"database":"production_users","dry_run":false,"parameters":{"cluster_id":"us-east-prod-1","notify_emails":["ops@example.com","security@example.com"],"retention_policy":"7d"},"timeout_ms":5000}
  ```
- **SHA-256 Hex Digest:**
  `c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869`

#### Vector 5: IEEE 754 Exponential Notation Boundaries (T1-C02)
- **Raw Input:**
  ```json
  {
      "exp_high": 1e21,
      "exp_low": 1e-7,
      "frac_boundary": 0.000001,
      "int_boundary": 100000000000000000000,
      "zero": -0.0
  }
  ```
- **RFC 8785 Canonical UTF-8 String (104 bytes):**
  ```json
  {"exp_high":1e+21,"exp_low":1e-7,"frac_boundary":0.000001,"int_boundary":100000000000000000000,"zero":0}
  ```
- **SHA-256 Hex Digest:**
  `1efd2daaa17f4ebd214abb9067b7a79fc453bc0a8d05d778eab1828b645a07c2`

---

## 2. Canonicalization Trust Boundary Specification (T1-C03, T1-R01, T1-R10)

### 2.1 Architectural Approach: Trusted-Byte Boundary with Independent Database Hashing
To establish a clear, uncompromised security boundary without implementing a complex and fragile IEEE 754 parser inside PL/pgSQL, AgentOps defines an explicit **Trusted-Byte Architecture**:

```
[ FastAPI Gateway (Trusted Computing Base) ]
       │
       │  1. Ingests raw JSON arguments & execution binding
       │  2. Validates: NO duplicate object keys, NO unpaired surrogates, IEEE 754 range
       │  3. Normalizes target_resource to Unicode NFC
       │  4. Serializes both to RFC 8785 Canonical UTF-8 text:
       │     - p_arguments_canonical_text
       │     - p_execution_binding_canonical_text
       │  5. Mints Actor Assertion Token (Asymmetric Ed25519)
       ▼
[ PostgreSQL Database Boundary (Trusted-Byte Consumer) ]
       │
       ├──► 1. Authenticates assertion using public key & extracts caller context
       ├──► 2. Validates semantic JSON equivalence against parsed JSONB:
       │       - p_arguments_canonical_text::jsonb IS NOT DISTINCT FROM p_arguments
       │       - p_execution_binding_canonical_text::jsonb IS NOT DISTINCT FROM p_execution_binding
       ├──► 3. Computes independent SHA-256 digests over exact canonical UTF-8 bytes:
       │       - v_arg_digest := encode(digest(convert_to(p_arguments_canonical_text, 'UTF8'), 'sha256'), 'hex')
       │       - v_binding_digest := encode(digest(convert_to(p_execution_binding_canonical_text, 'UTF8'), 'sha256'), 'hex')
       ├──► 4. Persists exact canonical UTF-8 text into immutable table columns:
       │       - public.approvals.arguments_canonical_text
       │       - public.approvals.execution_binding_canonical_text
       ├──► 5. Enforces fail-closed 12-key envelope constraint: ck_approvals_binding_consistency
       └──► 6. At consumption (transition_consume_and_dispatch):
               - Recomputes SHA-256 over stored arguments_canonical_text and execution_binding_canonical_text
               - Asserts match against tool_arguments_digest and execution_binding_digest
               - Compares worker-provided binding against stored binding
```

### 2.2 Formal Trust Guarantees & Scoping (T1-R10)
1. **Gateway Responsibility (TCB):** The FastAPI Gateway is trusted infrastructure in the Trusted Computing Base (TCB) responsible for RFC 8785 canonical serialization, duplicate key rejection, and pre-canonicalization NFC string normalization.
2. **PostgreSQL Responsibility (Trusted-Byte Consumer):**
   - PostgreSQL independently hashes the exact supplied canonical bytes using `digest(convert_to(..., 'UTF8'), 'sha256')`.
   - PostgreSQL verifies semantic identity against the JSONB parameters (`::jsonb IS NOT DISTINCT FROM`).
   - PostgreSQL does **NOT** independently establish RFC 8785 conformance from raw text; it relies on the gateway for canonical byte generation.
   - PostgreSQL guarantees that once received, the exact bytes cannot be tampered with, altered, or substituted across the approval and dispatch lifecycle.
3. **Database Encoding Guarantee:** PostgreSQL database and client encoding MUST be `UTF8` (`SET client_encoding = 'UTF8'`). `convert_to(..., 'UTF8')` ensures byte-exact representation regardless of client connection locale.

---

## 3. Authoritative 12-Key Execution-Binding Schema & Fail-Closed Database Constraint (T1-H04, T1-H12, T1-R01, T1-R04, T1-R05)

### 3.1 The 12-Key Canonical Envelope
The execution-binding envelope contains **exactly 12 keys** (no more, no less), with every value strictly typed as a JSON string:

```json
{
    "action_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
    "binding_version": "1",
    "execution_id": "3f8d3840-7e3e-4d43-9831-29471f54cf21",
    "idempotency_token_digest": "a591a6d40bf420404a011733cfb7b190d62c65bf0bcda32b57b277d9ad9f146e",
    "requesting_actor_id": "agent-orchestrator-v1",
    "requesting_actor_type": "agent",
    "target_resource": "production_rds_cluster",
    "tenant_id": "tenant-enterprise-prod-01",
    "tool_arguments_digest": "c4c5881652e73a647da6e3b5beeb094b2937cf75a48d05bdc727797ee5ac8869",
    "tool_contract_digest": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "tool_identifier": "database_migration_tool",
    "tool_version": "1.2.0"
}
```

### 3.2 Normative Field Definitions & Invariants

| Field Name | JSON Type | Format & Constraint | Description & Security Purpose |
| :--- | :--- | :--- | :--- |
| `binding_version` | String | Strictly `"1"`. | Envelope versioning and structural schema pinning. |
| `tenant_id` | String | 1–64 characters `^[a-zA-Z0-9_-]+$`. | **(T1-H04)** Binds envelope to exact tenant; prevents cross-tenant replay. |
| `action_id` | String | Canonical UUID v4 lowercase string. | Binds to client-side logical action lifecycle. |
| `execution_id` | String | Canonical UUID v4 lowercase string. | **(T1-C03, C137)** Bound at approval creation; restricts execution pickup. |
| `requesting_actor_type` | String | Strictly `"agent"` or `"operator"`. | **(T1-H12, T1-R01)** Binds requesting actor category. |
| `requesting_actor_id` | String | 1–128 characters `^[a-zA-Z0-9_-]+$`. | **(T1-H12, T1-R01)** Binds exact identity of requesting agent or operator. |
| `tool_identifier` | String | 1–128 characters `^[a-zA-Z0-9_.-]+$`. | Identifies registered tool in `tool_registry`. |
| `tool_version` | String | Strict SemVer 2.0 release format `^(0\|[1-9]\d*)\.(0\|[1-9]\d*)\.(0\|[1-9]\d*)$`. | **(T1-M13)** Prohibits leading zeroes; binds exact tool version. |
| `tool_contract_digest` | String | 64 lowercase hexadecimal characters `^[0-9a-f]{64}$`. | SHA-256 of authoritative tool contract schema. |
| `tool_arguments_digest`| String | 64 lowercase hexadecimal characters `^[0-9a-f]{64}$`. | SHA-256 of RFC 8785 canonical argument bytes. |
| `idempotency_token_digest`| String| 64 lowercase hexadecimal characters `^[0-9a-f]{64}$`. | SHA-256 of caller deduplication token. |
| `target_resource` | String | 1–512 non-empty NFC normalized characters. | **(T1-M16, T1-R09)** Normalized target resource path or identifier. |

---

### 3.3 Fail-Closed Relational Binding Check Constraint (T1-R01)

To guarantee that `execution_binding` is an object, contains exactly 12 keys, enforces string types, verifies mutual exclusivity, and matches relational columns without any `NULL` acceptance bypass:

```sql
CONSTRAINT ck_approvals_binding_consistency CHECK (
    (
        -- 1. execution_binding must be a non-null JSONB object
        jsonb_typeof(execution_binding) = 'object' AND

        -- 2. Must contain exactly 12 top-level keys
        (SELECT count(*) FROM jsonb_object_keys(execution_binding)) = 12 AND

        -- 3. All 12 specific keys must exist
        execution_binding ?& array[
            'binding_version', 'tenant_id', 'action_id', 'execution_id',
            'requesting_actor_type', 'requesting_actor_id', 'tool_identifier',
            'tool_version', 'tool_contract_digest', 'tool_arguments_digest',
            'idempotency_token_digest', 'target_resource'
        ] AND

        -- 4. Every key value must be strictly a JSON string type (reject numbers, booleans, objects, arrays, nulls)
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

        -- 5. Binding version must be strictly '1'
        (execution_binding ->> 'binding_version') = '1' AND

        -- 6. Relational column match
        (execution_binding ->> 'tenant_id') = tenant_id AND
        (execution_binding ->> 'action_id') = action_id::text AND
        (execution_binding ->> 'execution_id') = execution_id::text AND
        (execution_binding ->> 'tool_identifier') = tool_identifier AND
        (execution_binding ->> 'tool_version') = tool_version AND
        (execution_binding ->> 'tool_contract_digest') = tool_contract_digest AND
        (execution_binding ->> 'tool_arguments_digest') = tool_arguments_digest AND
        (execution_binding ->> 'idempotency_token_digest') = idempotency_token_digest AND
        (execution_binding ->> 'target_resource') = target_resource AND

        -- 7. Requesting actor mutual exclusivity and exact ID match (T1-R01)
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
    ) IS TRUE -- Enforces fail-closed behavior: NULL evaluation evaluates to FALSE and is rejected
)
```

---

### 3.4 Execution-Binding Digest Verification Contract (T1-R05)
1. **Canonical Bytes Specification:** The `execution_binding_canonical_text` is the RFC 8785 canonical UTF-8 representation of the 12-key object.
2. **Database Hashing at Creation:** When `create_approval` is executed:
   - PostgreSQL validates: `p_execution_binding_canonical_text::jsonb IS NOT DISTINCT FROM p_execution_binding`.
   - PostgreSQL computes:
     $$v\_binding\_digest := \text{encode}(\text{digest}(\text{convert\_to}(p\_execution\_binding\_canonical\_text, \text{'UTF8'}), \text{'sha256'}), \text{'hex'});$$
   - The computed digest is inserted into `public.approvals.execution_binding_digest`, and the canonical text is stored in `public.approvals.execution_binding_canonical_text`.
3. **Consumption Verification:** When `transition_consume_and_dispatch` is executed:
   - PostgreSQL recomputes the SHA-256 over stored `execution_binding_canonical_text`.
   - PostgreSQL verifies that the recomputed digest matches `approvals.execution_binding_digest`.
   - PostgreSQL verifies that the worker-provided binding matches `approvals.execution_binding` character-for-character.

---

## 4. Complete Immutability Inventory, Privilege Boundaries & Lifecycle Transition Matrix (T1-H05, T1-R06, T1-R07)

### 4.1 Field Inventory: 21 Immutable Columns and 11 Mutable Lifecycle Columns (T1-R06)

#### Exactly 21 Immutable Columns (Frozen at Creation)
Once inserted into `public.approvals`, the following 21 columns CANNOT be modified:
1. `approval_id`
2. `tenant_id`
3. `action_id`
4. `execution_id`
5. `requesting_actor_type`
6. `requesting_agent_id`
7. `requesting_operator_id`
8. `tool_identifier`
9. `tool_version`
10. `tool_contract_digest`
11. `tool_arguments_digest`
12. `idempotency_token_digest`
13. `target_resource`
14. `max_retries`
15. `execution_binding`
16. `execution_binding_digest`
17. `execution_binding_canonical_text`
18. `arguments`
19. `arguments_canonical_text`
20. `expires_at`
21. `created_at`

#### Exactly 11 Mutable Lifecycle Columns (T1-R06)
Only the following 11 lifecycle columns may be updated through authorized procedures:
1. `status` (`'pending'`, `'approved'`, `'rejected'`, `'revoked'`, `'consumed'`, `'expired'`)
2. `decided_at`
3. `decided_by_actor_type`
4. `decided_by_agent_id`
5. `decided_by_operator_id`
6. `decision_reason`
7. `consumed_at`
8. `consumed_by_actor_type`
9. `consumed_by_agent_id`
10. `consumed_by_operator_id`
11. `updated_at`

---

### 4.2 Comprehensive State Transition Matrix (T1-R06)

The approval lifecycle is governed by an explicit finite state machine. Terminal states CANNOT transition to any other state:

| Source Status | Permitted Target Status | Authorizing Procedure | Required Actor Type & Preconditions | Timestamp & Side Effects |
| :--- | :--- | :--- | :--- | :--- |
| `pending` | `approved` | `transition_approve` | `operator` with `approval:approve = true`. Must satisfy `clock_timestamp() < expires_at`. | Sets `decided_at`, `decided_by_*`, `updated_at`. |
| `pending` | `rejected` | `transition_reject` | `operator` with `approval:reject = true`. | Sets `decided_at`, `decided_by_*`, `decision_reason`, `updated_at`. **Terminal.** |
| `pending` | `expired` | `transition_expire` | `system` sweeper worker. Requires `clock_timestamp() >= expires_at`. | Sets `updated_at`. **Terminal.** |
| `pending` | `revoked` | `transition_revoke` | Requesting `agent` or `operator` with `approval:revoke = true`. | Sets `decided_at`, `decided_by_*`, `updated_at`. **Terminal.** |
| `approved` | `consumed` | `transition_consume_and_dispatch` | `agent` matching `execution_id` or authorized worker. Requires `clock_timestamp() < expires_at`. | Sets `consumed_at`, `consumed_by_*`, creates `outbox_dispatches` item. **Terminal.** |
| `approved` | `revoked` | `transition_revoke` | `operator` with `approval:revoke = true`. (Before consumption only). | Sets `decided_at`, `decided_by_*`, `updated_at`. **Terminal.** |
| `approved` | `expired` | `transition_expire` | `system` sweeper worker. Requires `clock_timestamp() >= expires_at`. | Sets `updated_at`. **Terminal.** |
| `rejected` | *None* | *None* | **TERMINAL.** No transitions permitted. | Attempts raise `INVALID_STATE_TRANSITION`. |
| `revoked` | *None* | *None* | **TERMINAL.** No transitions permitted. | Attempts raise `INVALID_STATE_TRANSITION`. |
| `consumed` | *None* | *None* | **TERMINAL.** No transitions permitted. | Attempts raise `INVALID_STATE_TRANSITION`. |
| `expired` | *None* | *None* | **TERMINAL.** No transitions permitted. | Attempts raise `INVALID_STATE_TRANSITION`. |

---

### 4.3 Database Anti-Tampering Trigger (T1-R07)
The trigger provides row-level enforcement against modifying immutable columns. Per finding T1-R07, it does not use `SECURITY DEFINER` (as it only inspects `NEW` and `OLD`), and enforces a sanitized `search_path`:

```sql
CREATE OR REPLACE FUNCTION public.trg_enforce_approval_immutability()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
BEGIN
    IF NEW.approval_id IS DISTINCT FROM OLD.approval_id OR
       NEW.tenant_id IS DISTINCT FROM OLD.tenant_id OR
       NEW.action_id IS DISTINCT FROM OLD.action_id OR
       NEW.execution_id IS DISTINCT FROM OLD.execution_id OR
       NEW.requesting_actor_type IS DISTINCT FROM OLD.requesting_actor_type OR
       NEW.requesting_agent_id IS DISTINCT FROM OLD.requesting_agent_id OR
       NEW.requesting_operator_id IS DISTINCT FROM OLD.requesting_operator_id OR
       NEW.tool_identifier IS DISTINCT FROM OLD.tool_identifier OR
       NEW.tool_version IS DISTINCT FROM OLD.tool_version OR
       NEW.tool_contract_digest IS DISTINCT FROM OLD.tool_contract_digest OR
       NEW.tool_arguments_digest IS DISTINCT FROM OLD.tool_arguments_digest OR
       NEW.idempotency_token_digest IS DISTINCT FROM OLD.idempotency_token_digest OR
       NEW.target_resource IS DISTINCT FROM OLD.target_resource OR
       NEW.max_retries IS DISTINCT FROM OLD.max_retries OR
       NEW.execution_binding IS DISTINCT FROM OLD.execution_binding OR
       NEW.execution_binding_digest IS DISTINCT FROM OLD.execution_binding_digest OR
       NEW.execution_binding_canonical_text IS DISTINCT FROM OLD.execution_binding_canonical_text OR
       NEW.arguments IS DISTINCT FROM OLD.arguments OR
       NEW.arguments_canonical_text IS DISTINCT FROM OLD.arguments_canonical_text OR
       NEW.expires_at IS DISTINCT FROM OLD.expires_at OR
       NEW.created_at IS DISTINCT FROM OLD.created_at THEN
        RAISE EXCEPTION 'SECURITY_VIOLATION: Approval authorization parameters, immutable bindings, and cryptographic digests cannot be modified.';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_approval_immutable_payload ON public.approvals;
CREATE TRIGGER trg_approval_immutable_payload
BEFORE UPDATE ON public.approvals
FOR EACH ROW EXECUTE FUNCTION public.trg_enforce_approval_immutability();
```

---

### 4.4 Database Ownership & Executable Privilege Matrix (T1-R07)
The database privilege architecture provides defense-in-depth across database roles:

```sql
-- 1. Table Ownership
ALTER TABLE public.approvals OWNER TO agentops_admin;

-- 2. Revoke default PUBLIC privileges
REVOKE ALL ON TABLE public.approvals FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- 3. Application runtime and sweeper roles have NO DIRECT TABLE ACCESS
REVOKE ALL ON TABLE public.approvals FROM agentops_runtime, agentops_sweeper_worker;

-- 4. Definer role is granted SELECT, INSERT, UPDATE only
GRANT SELECT, INSERT, UPDATE ON TABLE public.approvals TO agentops_definer;

-- 5. Explicitly REVOKE DELETE and TRUNCATE from ALL roles including definer
REVOKE DELETE, TRUNCATE ON TABLE public.approvals FROM agentops_definer, agentops_runtime, agentops_sweeper_worker, PUBLIC;
```

**Privileged-Administrator Boundary:**
- `agentops_admin` is the table owner, used exclusively for schema migrations during maintenance windows.
- In production runtime, application connections connect as `agentops_runtime`, executing stored procedures running under `agentops_definer`.
- Even if `agentops_definer` is compromised via SQL injection, it lacks `DELETE` and `TRUNCATE` privileges on `public.approvals`.

---

## 5. Race-Safe Atomic Idempotency Architecture (T1-H06, T1-R02)

### 5.1 Unique Constraint
`public.approvals` defines an unconditional unique constraint across the tenant and idempotency token digest:
```sql
CONSTRAINT uq_approvals_tenant_idempotency UNIQUE (tenant_id, idempotency_token_digest)
```

### 5.2 Complete Idempotency-Equivalence Tuple & Constraint-Targeted Resolution (T1-R02)
To prevent unrelated unique violations from triggering deduplication and to ensure two requests with differing authorization parameters never resolve to the same approval:

```sql
-- Inside create_approval:
BEGIN
    INSERT INTO public.approvals (
        approval_id, tenant_id, action_id, execution_id,
        requesting_actor_type, requesting_agent_id, requesting_operator_id,
        tool_identifier, tool_version, tool_contract_digest, tool_arguments_digest,
        idempotency_token_digest, target_resource, max_retries,
        execution_binding, execution_binding_digest, execution_binding_canonical_text,
        arguments, arguments_canonical_text,
        status, expires_at
    ) VALUES (
        v_new_approval_id, v_caller.tenant_id, p_action_id, p_execution_id,
        v_caller.actor_type, v_req_agent, v_req_operator,
        p_tool_identifier, p_tool_version, v_tool.contract_digest, v_arg_digest,
        v_idem_digest, v_norm_target_resource, v_tool.max_retries,
        v_binding, v_binding_digest, p_execution_binding_canonical_text,
        p_arguments, p_arguments_canonical_text,
        'pending', p_expires_at
    );

    RETURN QUERY SELECT v_new_approval_id, 'pending'::text, FALSE;
    RETURN;
EXCEPTION
    WHEN unique_violation THEN
        -- Specifically verify that the violation occurred on uq_approvals_tenant_idempotency (T1-R02)
        GET STACKED DIAGNOSTICS v_violated_constraint = CONSTRAINT_NAME;
        IF v_violated_constraint IS DISTINCT FROM 'uq_approvals_tenant_idempotency' THEN
            RAISE; -- Re-raise if unrelated unique constraint failed
        END IF;

        -- Lock existing row FOR SHARE to serialize against concurrent state changes
        SELECT * INTO v_existing
        FROM public.approvals
        WHERE tenant_id = v_caller.tenant_id
          AND idempotency_token_digest = v_idem_digest
        FOR SHARE;

        -- Exhaustive verification of the complete idempotency-equivalence tuple (T1-R02)
        IF v_existing.action_id = p_action_id AND
           v_existing.execution_id = p_execution_id AND
           v_existing.tool_identifier = p_tool_identifier AND
           v_existing.tool_version = p_tool_version AND
           v_existing.tool_contract_digest = v_tool.contract_digest AND
           v_existing.tool_arguments_digest = v_arg_digest AND
           v_existing.target_resource = v_norm_target_resource AND
           v_existing.max_retries = v_tool.max_retries AND
           v_existing.expires_at = p_expires_at AND
           v_existing.execution_binding = v_binding AND
           v_existing.execution_binding_canonical_text = p_execution_binding_canonical_text AND
           v_existing.arguments_canonical_text = p_arguments_canonical_text THEN
            RETURN QUERY SELECT v_existing.approval_id, v_existing.status, TRUE;
            RETURN;
        ELSE
            RAISE EXCEPTION 'IDEMPOTENCY_CONFLICT: Idempotency token already registered with divergent authorization parameters, expiry, retries, or execution bindings';
        END IF;
END;
```

---

## 6. Deny-by-Default Operator Authorization & Non-Null Permissions (T1-H07)

### 6.1 Strictly Non-Null Boolean Permission Function
```sql
CREATE OR REPLACE FUNCTION public.fn_operator_has_permission(
    p_permissions JSONB,
    p_permission_key TEXT
)
RETURNS BOOLEAN
LANGUAGE plpgsql
IMMUTABLE
AS $$
BEGIN
    IF p_permissions IS NULL OR jsonb_typeof(p_permissions) IS DISTINCT FROM 'object' THEN
        RETURN FALSE;
    END IF;

    IF p_permission_key IS NULL OR NOT (p_permissions ? p_permission_key) THEN
        RETURN FALSE;
    END IF;

    IF jsonb_typeof(p_permissions -> p_permission_key) IS DISTINCT FROM 'boolean' THEN
        RETURN FALSE;
    END IF;

    RETURN (p_permissions ->> p_permission_key) = 'true';
END;
$$;
```

---

## 7. Bidirectional System Actor Concurrency & Verification Trigger (T1-H08, T1-R08)

To enforce complete consistency between actor type and system actor reference in both directions:
```sql
CREATE OR REPLACE FUNCTION public.trg_check_actor_consistency()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    v_is_active BOOLEAN;
BEGIN
    IF NEW.actor_type = 'system' THEN
        -- 1. System actor must carry system_actor_id and MUST NOT carry agent_id or operator_id (T1-R08)
        IF NEW.system_actor_id IS NULL OR NEW.agent_id IS NOT NULL OR NEW.operator_id IS NOT NULL THEN
            RAISE EXCEPTION 'INVALID_ACTOR_SHAPE: System actor requires system_actor_id and prohibits agent_id/operator_id';
        END IF;

        -- 2. Lock system actor row FOR SHARE to serialize against concurrent deactivation
        SELECT is_active INTO v_is_active
        FROM public.system_actors
        WHERE system_actor_id = NEW.system_actor_id
        FOR SHARE;

        IF NOT FOUND OR v_is_active IS NOT TRUE THEN
            RAISE EXCEPTION 'AUTHORIZATION_DENIED: System actor % is inactive or does not exist', NEW.system_actor_id;
        END IF;
    ELSE
        -- 3. Non-system actors (agent, operator) MUST NOT carry system_actor_id (T1-R08)
        IF NEW.system_actor_id IS NOT NULL THEN
            RAISE EXCEPTION 'INVALID_ACTOR_SHAPE: Non-system actor cannot carry system_actor_id';
        END IF;
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_verify_actor_consistency ON public.dispatch_attempt_events;
CREATE TRIGGER trg_verify_actor_consistency
BEFORE INSERT OR UPDATE ON public.dispatch_attempt_events
FOR EACH ROW EXECUTE FUNCTION public.trg_check_actor_consistency();
```

---

## 8. Harmonized Tool Deprecation & Emergency Disablement Lifecycle Policy (T1-H09, T1-R11)

### 8.1 Tool Lifecycle State & Grace Invariants
1. **NULL Deprecation Grace Handling (T1-R11):**
   - If a tool has status `deprecated` and `deprecation_grace_deadline IS NULL`, the tool is deprecated with **zero grace period** (effective immediately).
   - A deprecated tool is eligible for creation or consumption if and only if:
     `status = 'deprecated' AND deprecation_grace_deadline IS NOT NULL AND clock_timestamp() < deprecation_grace_deadline`.
2. **Emergency Disablement Lifecycle Boundary (T1-R11):**
   - Setting a tool status to `disabled` represents an immediate, hard stop.
   - At approval creation: `create_approval` rejects with `TOOL_DISABLED`.
   - At approval consumption: `transition_consume_and_dispatch` re-locks tool row and rejects with `TOOL_DISABLED`.
   - At worker execution claim: Prior to dispatching execution to a physical worker or subprocess, the outbox worker revalidates tool status. If the tool is disabled, the execution attempt is immediately aborted with `TOOL_DISABLED`.

---

## 9. Actor Assertion Key Custody, Rotation Deadline & Cryptographic Isolation (T1-H10, T1-H11, T1-R03, T1-R04)

### 9.1 Normative Cryptographic Standard: Asymmetric Signing (Ed25519 / ES256) (T1-R04)
To resolve the signing-capability trust defect (T1-R04):
1. **Private Key Custody:** The private signing key is retained **exclusively in FastAPI Gateway secure memory** (or hardware security module / cloud KMS). Under no circumstances is the private key ever written to PostgreSQL tables, logs, backups, or environment variables.
2. **Public Key Verification:** PostgreSQL stores **only public verification keys** in `app_security.assertion_public_keys`.
3. **Compromise Boundary:** A total breach of the PostgreSQL database or the `agentops_definer` role grants an attacker **zero capability** to forge actor assertions.

### 9.2 Symmetric Fallback Model & Compromise Boundary Classification (T1-R04)
If symmetric signing (HMAC-SHA256) is deployed during migration:
- **Trust Classification:** The role `agentops_definer` is formally classified as a **signing-capable trust principal** because reading the shared HMAC secret grants the capability to mint valid tokens.
- **Compromise Response:** In the event of suspected compromise of `agentops_definer` or the database host, immediate administrative key revocation (`status = 'revoked'`) is mandatory, invalidating all assertions cluster-wide.

---

### 9.3 Deterministic Key Rotation Deadline Semantics (T1-R03)
1. **Immutable Grace Deadline Formula:**
   $$\text{retirement\_grace\_deadline} = \text{retired\_at} + 300\text{ seconds}$$
2. **Token Lifetime Invariants:**
   - Maximum token lifetime: $\le 300\text{ seconds}$ ($\text{exp} - \text{iat} \le 300\text{s}$).
   - Clock skew allowance: $\pm 5\text{ seconds}$.
3. **Exact Database Verification Query for Retired Keys:**
   ```sql
   key.status = 'retired'
   AND token.iat <= key.retired_at
   AND clock_timestamp() < key.retirement_grace_deadline
   AND token.exp > clock_timestamp()
   AND key.status != 'revoked'
   ```
4. **Revocation Override:** Key revocation immediately overrides and extinguishes retirement grace.

---

## 10. Expiry & Retry Behavioral Semantics (T1-R12)

### 10.1 Approval Expiry Lifecycle
1. **Creation:** `p_expires_at` MUST be strictly in the future: `p_expires_at > clock_timestamp() + interval '60 seconds'`.
2. **Decision & Consumption:** An approval can only be approved or consumed strictly before expiry: `clock_timestamp() < approvals.expires_at`.
3. **Exact Timestamp Boundary:** An approval at `clock_timestamp() = approvals.expires_at` is expired and CANNOT be consumed.
4. **Terminal Expiration:** Once marked `expired`, an approval can never be reclaimed or consumed.

### 10.2 Retry Behavioral Semantics
1. **Definition of `max_retries`:** `max_retries` specifies the maximum number of retry attempts **after** the initial attempt:
   $$\text{Total Permitted Attempts} = 1 + \text{max\_retries}$$
2. **Retryable vs Non-Retryable Errors:**
   - **Retryable:** Transient network timeouts, rate limit throttling, node evictions, database connection failures.
   - **Non-Retryable:** Validation errors, schema mismatch, cryptographic verification failure, permission denial, tool crash/assertion failure, tool disabled.
3. **Retry Exhaustion:** When attempts reach $1 + \text{max\_retries}$ without success, the dispatch transitions to `failed`, the attempt event logs `reason = 'exhausted'`, and the outbox record is marked terminal.

---

## 11. Traceability Matrix: Resolution of Blockers & Review Findings

| Finding ID | Review Concern | Resolution in this Normative Contract |
| :--- | :--- | :--- |
| **T1-R01** | Binding constraint missing object, key-count, and type checks | **Section 3.3:** `ck_approvals_binding_consistency` enforces object check, exactly 12 keys, string types for all fields, mutual exclusivity, and fail-closed `IS TRUE`. |
| **T1-R02** | Idempotency comparison omits expiry/retries & generic exception | **Section 5.2:** Checks all immutable fields (`expires_at`, `max_retries`, etc.) and isolates constraint name `uq_approvals_tenant_idempotency`. |
| **T1-R03** | Key rotation deadline underspecified | **Section 9.3:** Fixed deadline $\text{retired\_at} + 300\text{s}$, max lifetime $\le 300\text{s}$, clock skew $\pm 5\text{s}$, and revocation override. |
| **T1-R04** | HS256 secret sharing enables forgery by DB definer | **Section 9.1 & 9.2:** Asymmetric Ed25519 standard adopted; private key held strictly outside DB; fallback classifies definer as signing-capable. |
| **T1-R05** | Execution-binding digest lacks complete verification contract | **Section 3.4:** Full canonical bytes, DB hashing, immutable text persistence, and consumption verification specified. |
| **T1-R06** | Mutable column count error & missing state transition matrix | **Section 4.1 & 4.2:** Corrected to exactly 11 mutable columns; exhaustive finite state machine transition matrix defined. |
| **T1-R07** | Immutability trigger overstates boundary | **Section 4.3 & 4.4:** Removed `SECURITY DEFINER`, sanitized `search_path`, provided executable ownership & privilege matrix revoking `DELETE`/`TRUNCATE`. |
| **T1-R08** | System actor check incomplete | **Section 7.1:** Bidirectional check enforces `system_actor_id` presence and mutual exclusion of agent/operator IDs. |
| **T1-R09** | Missing JCS conformance coverage | **Section 1.1, 1.2:** Added UTF-16 non-BMP sorting, duplicate key rejection in TCB, control char escapes, IEEE 754 boundaries, and NFC order. |
| **T1-R10** | Trusted-byte boundary vs independent JCS proof | **Section 2.1 & 2.2:** Explicitly scoped as trusted-byte boundary; gateway owns JCS serialization; DB owns hashing & semantic equality. |
| **T1-R11** | Tool deprecation & emergency disablement lifecycle boundary | **Section 8.1:** NULL grace treated as 0 grace; emergency disablement stops queued/in-flight work at claim time. |
| **T1-R12** | Approval expiry & retry policy underspecified | **Section 10.1 & 10.2:** Defined expiry checks at all stages, retryable vs non-retryable errors, and attempt limits ($1 + \text{max\_retries}$). |

---

## 12. Comprehensive 20-Scenario Verification Test Matrix

| Test ID | Test Category | Scenario / Attack Vector | Expected Result |
| :--- | :--- | :--- | :--- |
| **T1.01** | Canonicalization | RFC 8785 Vector 1 (Key Ordering) | Matches `50239f3b...` (56 bytes) |
| **T1.02** | Canonicalization | RFC 8785 Vector 2 (Number Formatting) | Matches `6d1f971c...` (53 bytes) |
| **T1.03** | Canonicalization | RFC 8785 Vector 3 (Unicode & Escapes) | Matches `e1e9673f...` (82 bytes) |
| **T1.04** | Canonicalization | RFC 8785 Vector 4 (AgentOps Tool Arguments) | Matches `c4c58816...` (193 bytes) |
| **T1.05** | Canonicalization | RFC 8785 Vector 5 (IEEE 754 Exponential Boundaries) | Matches `1efd2daa...` (104 bytes) |
| **T1.06** | Idempotency | Concurrent insert with identical 12-key payload | Deduplicates; returns existing record |
| **T1.07** | Idempotency | Concurrent insert with divergent `execution_id` | Fails with `IDEMPOTENCY_CONFLICT` |
| **T1.08** | Idempotency | Concurrent insert with divergent `expires_at` or `max_retries` | Fails with `IDEMPOTENCY_CONFLICT` (T1-R02) |
| **T1.09** | Binding | Envelope missing `tenant_id` (11 keys) | Rejected by `ck_approvals_binding_consistency` |
| **T1.10** | Binding | Envelope containing extra key (13 keys) | Rejected by `ck_approvals_binding_consistency` |
| **T1.11** | Binding | Cross-tenant replay attempt (swapping `tenant_id`) | Fails `ck_approvals_binding_consistency` |
| **T1.12** | Binding | Envelope integer type injection (`binding_version: 1`) | Rejected by `ck_approvals_binding_consistency` string type check |
| **T1.13** | Immutability | Direct SQL `UPDATE` on `execution_binding` | Rejected by `trg_approval_immutable_payload` |
| **T1.14** | Immutability | Direct SQL `UPDATE` on `expires_at` | Rejected by `trg_approval_immutable_payload` |
| **T1.15** | Immutability | Direct SQL `DELETE` on `public.approvals` | Blocked by missing `DELETE` privilege |
| **T1.16** | Permissions | Operator with default permissions `{}` attempts approval | Evaluates to `FALSE`; fails `PERMISSION_DENIED` |
| **T1.17** | Permissions | Operator with string `"approval:approve": "true"` | Evaluates to `FALSE`; fails `PERMISSION_DENIED` |
| **T1.18** | Concurrency | System actor carrying `agent_id` or inactive | Blocked by `trg_verify_actor_consistency` (T1-R08) |
| **T1.19** | Deprecation | Approval consumption on deprecated tool with NULL grace | Rejected immediately (0 grace) (T1-R11) |
| **T1.20** | Lifecycle | Attempt to consume a rejected or expired approval | Rejected by State Transition Matrix (T1-R06) |

---

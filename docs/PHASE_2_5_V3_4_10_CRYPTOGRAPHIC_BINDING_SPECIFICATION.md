# AgentOps Phase 2.5 — Track 1 Cryptographic Binding Specification (V3.4.10)
## Canonical Binary Encoding, Constant-Time HMAC Verification, Versioned Key Rotation, Gateway Replay Ledger Architecture, and Verified Test Vectors

**Document Version:** 1.7 (Remediation Candidate — Pending Independent Static Re-Audit)  
**Date:** November 19, 2026  
**Status:** READY FOR INDEPENDENT RE-AUDIT (`HOLD — AWAITING INDEPENDENT RE-AUDIT`)  
**Scope:** Cryptographic Protocols, Binary Serialization, Constant-Time Operations, Gateway Replay Ledger, and Deterministic Test Vectors  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation & SQL Contract Remediation Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Gateway-Managed Durable Replay Ledger Architecture (NEW-10-01)

### 1.1 Structural Defect of In-Database Replay Guards
In prior revisions, attestation nonces were inserted directly into a PostgreSQL table (`gateway_attestation_replay_guards`) inside the caller's transaction. If an exception occurred (such as an outbox state mismatch, lock timeout, or application error) or if the transaction was aborted, the transaction rollback completely un-consumed the nonce. An attacker intercepting a valid signed request could replay the request once the failure condition cleared.

### 1.2 Architectural Replay Ledger Specification
To achieve durable replay protection that survives database rollbacks without requiring non-existent autonomous transactions in PL/pgSQL, **replay protection is decoupled from PostgreSQL transaction boundaries and managed by the Gateway Replay Ledger**:

```
[Client Request with Nonce N and Timestamp T]
       │
       ▼
[Gateway TCB Boundary (Envoy / API Gateway)]
       │
       ├─► 1. Authenticate Request Signature (mTLS / Ed25519)
       ├─► 2. Validate Freshness Window (abs(now - T) <= 300s)
       │
       ├─► 3. ATOMIC NONCE RESERVATION (External Distributed Replay Ledger)
       │      Command: SET agentops:replay:<tenant_id>:<gateway_id>:<nonce> <digest> NX EX 600
       │      ├── If Key Exists: REJECT (409 Conflict / REPLAY_DETECTED)
       │      └── If Ledger Down: FAIL-CLOSED (503 Service Unavailable)
       │
       ├─► 4. Generate Gateway Attestation Token (HMAC-SHA256 over Preimage)
       │
       ▼
[PostgreSQL Database Transaction]
       │
       ├─► 5. Authenticate Gateway Attestation Token via HMAC
       ├─► 6. Set Authenticated Tenant Context: agentops.authenticated_tenant
       ├─► 7. Record Immutable Provenance Audit: gateway_attestation_audit_records
       ├─► 8. Execute Business Mutation (under L1 -> L2 -> L3 -> L4 -> L5 lock order)
       │
       ▼ (If DB Fails or Rolls Back)
[Transaction Aborted in PostgreSQL]
       │
       └─► Nonce N REMAINS CONSUMED in the Gateway Replay Ledger!
           A subsequent replay of the same signed request is REJECTED by Gateway SETNX.
           Legitimate retries MUST obtain a fresh nonce while preserving the business idempotency key.
```

### 1.3 Key Operational Invariants of the Replay Ledger
1. **Namespace & Key Structure:** `agentops:replay:<tenant_id>:<gateway_id>:<nonce>`
2. **Value Binding:** Value stored is `SHA256(request_body) || ':' || timestamp`.
3. **Atomic Primitives:** Enforced via `SET ... NX EX 600` (600-second TTL covers 300s clock drift window + 300s network safety buffer).
4. **Fail-Closed Policy:** If the replay ledger cluster is unreachable or partitioned, all mutative operations are immediately rejected with HTTP 503.
5. **Database Audit Ledger:** The database records each processed token in `public.gateway_attestation_audit_records` for long-term immutable compliance and non-repudiation.

---

## 2. Canonical Binary Length-Prefix Encoding Helper

```sql
CREATE OR REPLACE FUNCTION public.encode_length_prefixed_bytes(p_input TEXT)
RETURNS BYTEA LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT decode(lpad(to_hex(octet_length(convert_to(COALESCE(p_input, ''), 'UTF8'))), 8, '0'), 'hex')
           || convert_to(COALESCE(p_input, ''), 'UTF8');
$$;
```

---

## 3. Constant-Time HMAC Verification Function (AUDIT-10-03, NEW-10-07)

```sql
CREATE OR REPLACE FUNCTION public.constant_time_bytes_equal(p_a BYTEA, p_b BYTEA)
RETURNS BOOLEAN LANGUAGE plpgsql IMMUTABLE STRICT LEAKPROOF PARALLEL SAFE AS $$
DECLARE
    v_diff INTEGER := 0;
    v_len_a INTEGER;
    v_len_b INTEGER;
    v_i INTEGER;
BEGIN
    v_len_a := octet_length(p_a);
    v_len_b := octet_length(p_b);

    -- Reject NULL or non-32-byte values immediately (SHA-256 HMAC digest must be exactly 32 bytes)
    IF v_len_a IS DISTINCT FROM 32 OR v_len_b IS DISTINCT FROM 32 THEN
        RETURN FALSE;
    END IF;

    -- Unconditional loop across all 32 bytes; bitwise OR of XOR differences prevents timing early-exit
    FOR v_i IN 0 .. 31 LOOP
        v_diff := v_diff | (get_byte(p_a, v_i) # get_byte(p_b, v_i));
    END LOOP;

    RETURN v_diff = 0;
END;
$$;
```

> [!NOTE]
> The database-side helper `constant_time_bytes_equal` eliminates short-circuit branch exits in PL/pgSQL. However, formal microarchitectural constant-time guarantees are enforced at the Gateway TCB boundary using audited cryptographic libraries (e.g. OpenSSL `CRYPTO_memcmp` or libsodium `sodium_memcmp`).

---

## 4. Key Rotation & Secret Lookup Architecture (AUDIT-10-04, REV12-02)

### 4.1 Canonical Key Storage Representation
1. **Database Storage Format:** Gateway HMAC secrets are stored in public.gateway_security_config under keys gateway_hmac_secret:<version> as **validated 64-character hexadecimal text** representing a 256-bit cryptographically secure key.
2. **Schema Constraint:** Table public.gateway_security_config enforces CONSTRAINT ck_gateway_secret_format CHECK (config_key NOT LIKE 'gateway_hmac_secret:%' OR (config_value ~ '^[0-9a-fA-F]{64}$')).
3. **Canonical Binary Decoding:** Every HMAC verification procedure in PostgreSQL decodes this value to exact binary bytes using:
   `sql
   v_gateway_secret_bytes := decode(v_gateway_secret, 'hex');
   `
   and validates that octet_length(v_gateway_secret_bytes) = 32.
4. **Encoding Parity:** Both the Gateway signing process and the database verification process use the identical 32-byte decoded key (ytes.fromhex(hex_string) in Python / decode(v_gateway_secret, 'hex') in PL/pgSQL). UTF-8 string conversion of hexadecimal strings is strictly prohibited.

1. **Version Selection:** Stored procedures accept `p_gateway_key_version` from the Gateway token.
2. **Active vs Grace Period:** Stored procedures look up `active_gateway_hmac_key_version` and `previous_gateway_hmac_key_version` from `public.gateway_security_config`.
3. **Secret Isolation:** Secrets are stored under `gateway_hmac_secret:<version>` in `public.gateway_security_config`.
4. **Preimage Binding:** `p_gateway_key_version` is explicitly length-prefixed and hashed into the attestation payload.

---

## 5. Verified Deterministic Test Vectors (NEW-10-05)

All test vectors below use the shared HMAC test key:
- **HMAC Key (hex):** `0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef` (32 bytes)

### Test Vector 1: Worker Assignment (`AGENTOPS-ASSIGN-WORKER-V1:`)
- **Domain:** `AGENTOPS-ASSIGN-WORKER-V1:`
- **Input Fields:**
  - `tenant_id`: `tenant-prod-01`
  - `approval_id`: `11111111-1111-1111-1111-111111111111`
  - `execution_id`: `22222222-2222-2222-2222-222222222222`
  - `worker_actor_id`: `33333333-3333-3333-3333-333333333333`
  - `scheduler_actor_id`: `44444444-4444-4444-4444-444444444444`
  - `gateway_key_version`: `v1`
  - `gateway_attestation_nonce`: `55555555-5555-5555-5555-555555555555`
  - `gateway_attestation_timestamp`: `2026-11-18T12:00:00.000000Z`
- **Preimage Byte Length:** `281` bytes
- **Preimage Hex:** `4147454e544f50532d41535349474e2d574f524b45522d56313a0000000e74656e616e742d70726f642d30310000002431313131313131312d313131312d313131312d313131312d3131313131313131313131310000002432323232323232322d323232322d323232322d323232322d3232323232323232323232320000002433333333333333332d333333332d333333332d333333332d3333333333333333333333330000002434343434343434342d343434342d343434342d343434342d3434343434343434343434340000000276310000002435353535353535352d353535352d353535352d353535352d3535353535353535353535350000001b323032362d31312d31385431323a30303a30302e3030303030305a`
- **Expected HMAC-SHA256 (hex):** `1d4536d03422fe58abc92c39615cab548847d6ebf9766178246b481b12f404c5`

### Test Vector 2: Result Ingestion (`AGENTOPS-INGEST-RESULT-V1:`)
- **Domain:** `AGENTOPS-INGEST-RESULT-V1:`
- **Input Fields:**
  - `tenant_id`: `tenant-prod-01`
  - `approval_id`: `11111111-1111-1111-1111-111111111111`
  - `execution_id`: `22222222-2222-2222-2222-222222222222`
  - `worker_actor_id`: `33333333-3333-3333-3333-333333333333`
  - `submitted_generation`: `1`
  - `result_status`: `succeeded`
  - `result_payload_digest`: `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`
  - `worker_signature_hex`: `aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa` (128 hex chars)
  - `worker_key_version`: `1`
  - `gateway_key_version`: `v1`
  - `gateway_attestation_nonce`: `66666666-6666-6666-6666-666666666666`
  - `gateway_attestation_timestamp`: `2026-11-18T12:00:00.000000Z`
- **Preimage Byte Length:** `464` bytes
- **Preimage Hex:** `4147454e544f50532d494e474553542d524553554c542d56313a0000000e74656e616e742d70726f642d30310000002431313131313131312d313131312d313131312d313131312d3131313131313131313131310000002432323232323232322d323232322d323232322d323232322d3232323232323232323232320000002433333333333333332d333333332d333333332d333333332d333333333333333333333333000000013100000009737563636565646564000000406533623063343432393866633163313439616662663463383939366662393234323761653431653436343962393334636134393539393162373835326238353500000080616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616161616100000001310000000276310000002436363636363636362d363636362d363636362d363636362d3636363636363636363636360000001b323032362d31312d31385431323a30303a30302e3030303030305a`
- **Expected HMAC-SHA256 (hex):** `b837b57d0342efc32ea04528d3694207ee8d2d7406051336928917058a5b58a9`

### Test Vector 3: Operator Resolution (`AGENTOPS-RESOLVE-OPERATOR-V1:`)
- **Domain:** `AGENTOPS-RESOLVE-OPERATOR-V1:`
- **Input Fields:**
  - `tenant_id`: `tenant-prod-01`
  - `request_id`: `77777777-7777-7777-7777-777777777777`
  - `approval_id`: `11111111-1111-1111-1111-111111111111`
  - `resolution`: `manually_confirmed`
  - `operator_actor_id`: `88888888-8888-8888-8888-888888888888`
  - `external_evidence_ref`: `ticket-12345`
  - `audit_justification`: `Verified external execution on cloud provider console`
  - `gateway_key_version`: `v1`
  - `gateway_attestation_nonce`: `99999999-9999-9999-9999-999999999999`
  - `gateway_attestation_timestamp`: `2026-11-18T12:00:00.000000Z`
- **Preimage Byte Length:** `339` bytes
- **Preimage Hex:** `4147454e544f50532d5245534f4c56452d4f50455241544f522d56313a0000000e74656e616e742d70726f642d30310000002437373737373737372d373737372d373737372d373737372d3737373737373737373737370000002431313131313131312d313131312d313131312d313131312d313131313131313131313131000000126d616e75616c6c795f636f6e6669726d65640000002438383838383838382d383838382d383838382d383838382d3838383838383838383838380000000c7469636b65742d31323334350000003556657269666965642065787465726e616c20657865637574696f6e206f6e20636c6f75642070726f766964657220636f6e736f6c650000000276310000002439393939393939392d393939392d393939392d393939392d3939393939393939393939390000001b323032362d31312d31385431323a30303a30302e3030303030305a`
- **Expected HMAC-SHA256 (hex):** `b95b226f4689adf7ff618d16e7b44cdf3ec0185e4d00e8ae00fc41d95a9d7560`

### Test Vector 4: Approval Creation (`AGENTOPS-CREATE-APPROVAL-V1:`)
- **Domain:** `AGENTOPS-CREATE-APPROVAL-V1:`
- **Input Fields:**
  - `tenant_id`: `tenant-prod-01`
  - `action_id`: `aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa`
  - `execution_id`: `22222222-2222-2222-2222-222222222222`
  - `tool_identifier`: `kubernetes:delete_pod`
  - `tool_version`: `v1.0.0`
  - `tool_contract_digest`: `bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb` (64 hex chars)
  - `tool_arguments_digest`: `cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc` (64 hex chars)
  - `execution_binding_digest`: `dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd` (64 hex chars)
  - `provider_capability_class`: `class_b`
  - `gateway_key_version`: `v1`
  - `gateway_attestation_nonce`: `bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb`
  - `gateway_attestation_timestamp`: `2026-11-18T12:00:00.000000Z`
- **Preimage Byte Length:** `453` bytes
- **Preimage Hex:** `4147454e544f50532d4352454154452d415050524f56414c2d56313a0000000e74656e616e742d70726f642d30310000002461616161616161612d616161612d616161612d616161612d6161616161616161616161610000002432323232323232322d323232322d323232322d323232322d323232323232323232323232000000156b756265726e657465733a64656c6574655f706f640000000676312e302e3000000040626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262626262620000004063636363636363636363636363636363636363636363636363636363636363636363636363636363636363636363636363636363636363636363636363636363000000406464646464646464646464646464646464646464646464646464646464646464646464646464646464646464646464646464646464646464646464646464646400000007636c6173735f620000000276310000002462626262626262622d626262622d626262622d626262622d6262626262626262626262620000001b323032362d31312d31385431323a30303a30302e3030303030305a`
- **Expected HMAC-SHA256 (hex):** `54c5cf211ba7a7a465a1f3ffae83e99ac81b4c93224836eac07295bd332a2df6`


---

## 6. Comprehensive Cryptographic Verification Test Matrix (REV12-02)

To verify the integrity of the HMAC key lifecycle and attestation verification, the contract mandates the following 9 test cases:

| Test Case ID | Test Focus | Input Condition | Expected Result | Enforcement Layer |
|:---|:---|:---|:---|:---|
| **TC-CRYPTO-KEY-01** | Valid 32-Byte Decoded Key | 64-char valid hex string decoding to 32 bytes | HMAC computed and verified successfully | `decode(config_value, 'hex')` |
| **TC-CRYPTO-KEY-02** | Valid 64-Character Hex Storage | Key stored with 64 hex characters `[0-9a-fA-F]{64}` | Passes table constraint `ck_gateway_secret_format` | DDL Check Constraint |
| **TC-CRYPTO-KEY-03** | Invalid Hex Characters | Key contains non-hex character (e.g. `g`, `z`, punctuation) | Rejects with `INVALID_GATEWAY_SECRET_FORMAT (55000)` | Procedural regex validation |
| **TC-CRYPTO-KEY-04** | Odd-Length Hex String | Key contains 63 or 65 hex characters | Rejects with `INVALID_GATEWAY_SECRET_FORMAT (55000)` | Procedural length check |
| **TC-CRYPTO-KEY-05** | Incorrect Decoded Byte Length | Secret decodes to 16 or 64 bytes instead of 32 | Rejects with `INVALID_GATEWAY_SECRET_LENGTH (55000)` | `octet_length() <> 32` check |
| **TC-CRYPTO-KEY-06** | Missing Key Version | Secret for requested key version not found in config | Rejects with `GATEWAY_SECURITY_CONFIG_MISSING (55000)` | `NOT FOUND` exception |
| **TC-CRYPTO-KEY-07** | Unknown / Expired Key Version | Key version is neither active nor in grace period | Rejects with `INVALID_OR_EXPIRED_KEY_VERSION (55000)` | Key rotation check |
| **TC-CRYPTO-KEY-08** | Key Rotation Grace Period | Request signed with previous key during grace window | Successfully accepted and verified | Previous key version fallback |
| **TC-CRYPTO-KEY-09** | Gateway & DB Output Parity | Evaluated across all 4 canonical test vectors | 100% exact byte-for-byte HMAC digest parity | Cryptographic equivalence assertion |

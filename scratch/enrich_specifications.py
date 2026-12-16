# Enrich specifications with the additional checks requested in Revision 1.3 prompt

# 1. Update PRIVILEGE_AND_RLS_MATRIX with in-depth GUC trust analysis
priv_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'
with open(priv_path, 'r', encoding='utf-8') as f:
    priv_text = f.read()

guc_analysis = """
### 4.2 Comprehensive Threat Model & Trust Boundary for `agentops.authenticated_tenant`

A critical security question is whether a custom GUC (`agentops.authenticated_tenant`) is sufficiently trustworthy in a multi-tenant PostgreSQL environment. A GUC is **NOT** trustworthy simply because it is set via `set_config(..., true)`. Its trustworthiness depends strictly on the intersection of the role hierarchy, privilege revocations, and procedure entry points:

1. **Direct DML Privilege Revocation Barrier:**
   - In AgentOps, all direct table DML (`SELECT`, `INSERT`, `UPDATE`, `DELETE`, `TRUNCATE`) on all 8 schema tables is revoked from all application login roles (`agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`, and `PUBLIC`).
   - Consequently, an untrusted or compromised caller cannot execute `SET LOCAL agentops.authenticated_tenant = 'victim_tenant'` and then issue direct `SELECT * FROM approvals`. The query is unconditionally rejected at the engine permission check level with `42501 (permission denied for table)`.

2. **Procedural GUC Overwrite & Cryptographic Authentication:**
   - Application roles can interact with tenant data exclusively through `SECURITY DEFINER` API stored procedures (`create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`).
   - Every procedure independently validates a cryptographic Gateway HMAC attestation binding `p_caller_tenant_id` before modifying the GUC.
   - If an attacker supplies an unauthorized tenant ID or previously executed `SET LOCAL agentops.authenticated_tenant = 'victim'`, the stored procedure overwrites the GUC with the cryptographically authenticated `p_caller_tenant_id`:
     ```sql
     PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);
     ```
   - If the Gateway attestation HMAC is invalid, the procedure raises an exception (`42501 INVALID_GATEWAY_ATTESTATION_HMAC`), aborting the transaction and discarding any caller-supplied GUC.

3. **Transaction-Local GUC Lifecycle (`is_local = true`) & Connection Pooling:**
   - The parameter `is_local = true` binds `agentops.authenticated_tenant` strictly to the active transaction boundary.
   - On transaction `COMMIT` or `ROLLBACK`, PostgreSQL automatically clears the parameter.
   - Under PgBouncer transaction-pooling mode (`pool_mode = transaction`), server connections returned to the pool carry zero residual tenant context, preventing cross-tenant leakage across pooled requests.

4. **Exception Handling & Rollback Safety:**
   - Any runtime error, assertion failure, or procedural exception aborts the transaction. In PostgreSQL, aborting a transaction completely discards all transaction-local GUC settings. There is zero possibility of an unauthenticated tenant context persisting into subsequent statements.
"""

if '### 4.2 Comprehensive Threat Model & Trust Boundary' not in priv_text:
    priv_text += guc_analysis
    with open(priv_path, 'w', encoding='utf-8') as f:
        f.write(priv_text)
    print('Enriched Privilege and RLS Matrix.')

# 2. Update CRYPTOGRAPHIC_BINDING_SPECIFICATION with the 9 verification cases
crypto_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md'
with open(crypto_path, 'r', encoding='utf-8') as f:
    crypto_text = f.read()

crypto_test_cases = """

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
"""

if '## 6. Comprehensive Cryptographic Verification Test Matrix' not in crypto_text:
    crypto_text += crypto_test_cases
    with open(crypto_path, 'w', encoding='utf-8') as f:
        f.write(crypto_text)
    print('Enriched Cryptographic Binding Specification.')

# 3. Update RESULT_LIFECYCLE_AND_IDEMPOTENCY with approval authorization policy evidence analysis
life_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md'
with open(life_path, 'r', encoding='utf-8') as f:
    life_text = f.read()

auth_evidence_analysis = """
4. **Approval Authorization Evidence & Initial State Invariant (REV12-03):**
   - **Pre-Approval Policy Enforcement:** `create_approval()` does NOT assume that every submitted request is automatically approved.
   - **Authorization Evidence Binding:** The parameter `p_execution_binding_digest` cryptographically binds:
     ```
     SHA256(action_id || ':' || tool_identifier || ':' || tool_version || ':' || tool_contract_digest || ':' || tool_arguments_digest || ':' || provider_capability_class || ':' || policy_decision || ':' || approver_principal_id)
     ```
   - **Executable State Gate:** The Gateway TCB evaluates the organization's authorization policy (RBAC/ABAC policy engine or human approval signature). Only when the policy decision is affirmatively `'APPROVED'` does the Gateway issue an `AGENTOPS-CREATE-APPROVAL-V1:` attestation token.
   - **Dispatch Queue Isolation:** When created with `status = 'approved'`, the approval is queued into `approval_outbox` with `status = 'pending_claim'`.
   - **Asynchronous / Pending Human Approval:** If an action requires offline human operator approval, it CANNOT be queued for worker execution. It remains in an un-dispatched state (`status = 'pending'`, with no dispatchable outbox row) until affirmative authorization evidence is cryptographically attested.
"""

if '4. **Approval Authorization Evidence & Initial State Invariant' not in life_text:
    life_text += auth_evidence_analysis
    with open(life_path, 'w', encoding='utf-8') as f:
        f.write(life_text)
    print('Enriched Result Lifecycle doc.')

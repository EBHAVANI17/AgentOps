import os, hashlib

vr_path = r'c:/Users/Bhavani/Agent Op/agentops-platform/docs/PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md'
with open(vr_path, 'r', encoding='utf-8') as f:
    text = f.read()

# Update header
text = text.replace(
    "**Document Version:** 1.5 (Remediation Candidate — Pending Independent Re-Audit)",
    "**Document Version:** 1.6 (Remediation Candidate — Pending Independent Static Re-Audit)"
)
text = text.replace(
    "**Status:** READY FOR INDEPENDENT RE-AUDIT (`HOLD — AWAITING INDEPENDENT RE-AUDIT`)",
    "**Status:** REVISION 1.6 REMEDIATION CANDIDATE (`HOLD — PENDING INDEPENDENT RE-AUDIT`)"
)

# 1. Add TC-LIFECYCLE-13 to Domain B
target_b_end = text.find("### Domain C: Concurrency")
tc_lifecycle_13 = """#### TC-LIFECYCLE-13: Outbox Relational Corruption Exception Classification (AUDIT-REV15-05)
- **Target:** `create_approval()` unique violation exception handler
- **Setup:** Insert parent approval row directly into `public.approvals` for `(tenant_A, exec_X)` without creating a corresponding `approval_outbox` row (simulated relational corruption).
- **Action:** Call `create_approval()` presenting identical immutable request parameters for `(tenant_A, exec_X)`.
- **Expected Result:** Function detects missing outbox row via `LEFT JOIN` and raises `55000: APPROVAL_RELATION_CORRUPTED`. It must NEVER raise `23505 (CONFLICTING_APPROVAL_REQUEST)`.
- **Status:** `SPECIFIED — NOT EXECUTED (Harness Not Authorized)`

"""
if "#### TC-LIFECYCLE-13" not in text:
    text = text[:target_b_end] + tc_lifecycle_13 + text[target_b_end:]

# 2. Add TC-CONCURRENCY-10 to Domain C
target_c_end = text.find("### Domain D: State")
tc_concurrency_10 = """#### TC-CONCURRENCY-10: Bidirectional Deadlock Stress Test for Two-Stage Claim Protocol (AUDIT-REV15-01)
- **Target:** `claim_approval_for_dispatch` vs `assign_worker_to_approval` & `resolve_ambiguous_class_c_approval`
- **Setup:** Populate 100 eligible pending approvals and outbox items across 5 tenants.
- **Action:** Concurrently spawn 20 dispatcher workers calling `claim_approval_for_dispatch`, 20 scheduler workers calling `assign_worker_to_approval`, and 10 operator sessions calling `resolve_ambiguous_class_c_approval` on overlapping records.
- **Expected Result:** Zero `40P01 (deadlock_detected)` errors across 10,000 iterations. Monotonic L2 -> L3 lock ordering is maintained across all sessions.
- **Status:** `SPECIFIED — NOT EXECUTED (Harness Not Authorized)`

"""
if "#### TC-CONCURRENCY-10" not in text:
    text = text[:target_c_end] + tc_concurrency_10 + text[target_c_end:]

# 3. Add TC-PRIV-13 to Domain E
target_e_end = text.find("### Domain F: Infrastructure")
tc_priv_13 = """#### TC-PRIV-13: system_actors Tenant Isolation & Privilege Defense-in-Depth (AUDIT-REV15-03)
- **Target:** `public.system_actors` table and `rls_actors_tenant_isolation` policy
- **Setup:** Register worker actors for Tenant A and Tenant B.
- **Action:** 
  1. Under `agentops_app_user` with `agentops.authenticated_tenant = 'tenant_A'`, query `system_actors`. Assert only Tenant A actors returned.
  2. With GUC unset or empty string `''`, query `system_actors`. Assert 0 rows returned.
  3. Attempt direct `INSERT`/`UPDATE` under `agentops_runtime`. Assert rejected with `42501 (insufficient_privilege)`.
- **Expected Result:** Strict fail-closed tenant isolation. Zero cross-tenant metadata leakage.
- **Status:** `SPECIFIED — NOT EXECUTED (Harness Not Authorized)`

"""
if "#### TC-PRIV-13" not in text:
    text = text[:target_e_end] + tc_priv_13 + text[target_e_end:]

# 4. Add TC-INFRA-10 to Domain F
target_f_end = text.find("## 3. Test Inventory Summary Table")
tc_infra_10 = """#### TC-INFRA-10: Schema Drift Verifier 60-Assertion Zero-Drift Execution (AUDIT-REV15-02, AUDIT-REV15-03)
- **Target:** `public.verify_schema_drift()`
- **Setup:** Clean deployment of Phase 2.5 V3.4.10 schema under baseline head `881bcb83d7fa`.
- **Action:** Execute `SELECT * FROM public.verify_schema_drift();`.
- **Expected Result:** Exactly 60 rows evaluated. 0 rows with `drift_detected = true`. Phantom procedure `record_approval_attestation` is not checked; `system_actors` policy is verified.
- **Status:** `SPECIFIED — NOT EXECUTED (Harness Not Authorized)`

"""
if "#### TC-INFRA-10" not in text:
    text = text[:target_f_end] + tc_infra_10 + text[target_f_end:]

# 5. Add Domain G and updated Summary Table + Cross-Walk Table
domain_g_and_summary = """### Domain G: Key Lifecycle & Secret Management (AUDIT-REV15-04)

#### TC-CRYPTO-KEY-01: Valid 32-Byte Decoded Key
- **Target:** Gateway HMAC key decoding in stored procedures
- **Setup:** Valid 64-char hex string in `gateway_security_config`.
- **Action:** Execute `decode(config_value, 'hex')` inside attestation verification.
- **Expected Result:** Key successfully decoded to exact 32 bytes; HMAC computed and matched.
- **Status:** `OFFLINE CRYPTOGRAPHIC PARITY CONFIRMED`

#### TC-CRYPTO-KEY-02: Valid 64-Character Hex Storage Constraint
- **Target:** `gateway_security_config.ck_gateway_secret_format`
- **Setup:** Insert valid 64-character lowercase hex string.
- **Action:** Verify table constraint validation.
- **Expected Result:** Insertion accepted by DDL check constraint.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-03: Invalid Hex Characters Rejection
- **Target:** Procedural secret format regex validation
- **Setup:** Secret containing invalid characters (`'0123...xyz'`).
- **Action:** Attempt procedure execution.
- **Expected Result:** Rejected with `55000: INVALID_GATEWAY_SECRET_FORMAT`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-04: Odd-Length Hex String Rejection
- **Target:** Procedural length validation
- **Setup:** Hex string with 63 or 65 characters.
- **Action:** Attempt procedure execution.
- **Expected Result:** Rejected with `55000: INVALID_GATEWAY_SECRET_FORMAT`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-05: Incorrect Decoded Byte Length Rejection
- **Target:** Procedural `octet_length()` check
- **Setup:** Secret decoding to 16 or 64 bytes instead of 32.
- **Action:** Attempt procedure execution.
- **Expected Result:** Rejected with `55000: INVALID_GATEWAY_SECRET_LENGTH`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-06: Missing Key Version Handling
- **Target:** Key lookup in `gateway_security_config`
- **Setup:** Procedure called with non-existent key version.
- **Action:** Query security config.
- **Expected Result:** Raises `55000: GATEWAY_SECURITY_CONFIG_MISSING`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-07: Unknown or Expired Key Version Rejection
- **Target:** Key version rotation window check
- **Setup:** Key version is past grace period.
- **Action:** Call attestation verification.
- **Expected Result:** Raises `55000: INVALID_OR_EXPIRED_KEY_VERSION`.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-08: Key Rotation Grace Period Fallback
- **Target:** Previous key version grace window
- **Setup:** Active key version `v2`, previous key version `v1` within grace window.
- **Action:** Submit request signed with `v1`.
- **Expected Result:** Successfully accepted and verified under fallback key.
- **Status:** `STATICALLY REVIEWED`

#### TC-CRYPTO-KEY-09: Gateway & Database Output Parity
- **Target:** 4 Canonical Gateway HMAC-SHA256 test vectors
- **Setup:** Hex key `0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef`.
- **Action:** Compare HMAC digests across Python standard library and SQL specifications.
- **Expected Result:** 100% bitwise parity across all 4 vectors (0 discrepancy).
- **Status:** `OFFLINE CRYPTOGRAPHIC PARITY CONFIRMED`

---

## 3. Authoritative Test Inventory Summary Table

| Domain | Enumerated Canonical Test Cases | Count | Execution Status Summary |
|:---|:---|:---:|:---|
| **Domain A: Cryptographic Attestation & Replay** | `TC-CRYPTO-01` to `TC-CRYPTO-14` | 14 | 5 Statically Reviewed, 7 Blocked by Harness, 2 Blocked by Redis |
| **Domain B: Result Lifecycle & Idempotency** | `TC-LIFECYCLE-01` to `TC-LIFECYCLE-13` | 13 | 13 Blocked by Harness (Includes `TC-LIFECYCLE-13` Corruption Assert) |
| **Domain C: Concurrency & Lease Lifecycle** | `TC-CONCURRENCY-01` to `TC-CONCURRENCY-10` | 10 | 10 Blocked by Harness (Includes `TC-CONCURRENCY-10` Deadlock Stress) |
| **Domain D: State Transition Safety** | `TC-STATE-01` to `TC-STATE-08` | 8 | 8 Blocked by Harness |
| **Domain E: Privilege & RLS Enforcement** | `TC-PRIV-01` to `TC-PRIV-13` | 13 | 4 Statically Reviewed, 9 Blocked by Harness (Includes `TC-PRIV-13` Actor Isolation) |
| **Domain F: Infrastructure & Catalog Verifier** | `TC-INFRA-01` to `TC-INFRA-10` | 10 | 5 Statically Reviewed, 2 Blocked by Harness, 3 Blocked by Cluster/Env |
| **Domain G: Key Lifecycle & Secret Management** | `TC-CRYPTO-KEY-01` to `TC-CRYPTO-KEY-09` | 9 | 2 Offline Parity Confirmed, 7 Statically Reviewed |
| **TOTAL CANONICAL TEST SUITE** | **Domains A through G** | **77** | **16 Statically Reviewed / Offline Parity, 56 Blocked by Harness, 5 Blocked by Cluster/Env** |

---

## 4. Two-Way Traceability Cross-Walk Matrix (Canonical vs Execution Aliases)

| Canonical Domain ID | Execution Alias | Execution Mode | Target Assertion / Scope |
|:---|:---|:---|:---|
| `TC-CRYPTO-01..04` | `TC-STAT-01..04` | Static Offline / Python stdlib | HMAC-SHA256 Bitwise Parity across 4 Gateway Vectors |
| `TC-CRYPTO-05..08` | `TC-PG-01..04` | Disposable PG Harness | Gateway Attestation Table Ingestion & Hash Uniqueness |
| `TC-CRYPTO-09..11` | `TC-PG-05..07` | Disposable PG Harness | Attestation Linkage to `approval_id` & Timestamp Window |
| `TC-CRYPTO-12..14` | `TC-REDIS-01..02`, `TC-PG-08`| Hybrid Redis/PG Harness | Dual-Layer Replay Barrier: Redis TTL + Postgres Ledger |
| `TC-LIFECYCLE-01..04` | `TC-PG-09..12` | Disposable PG Harness | `create_approval()` Idempotent Re-play & Action Collisions |
| `TC-LIFECYCLE-05..08` | `TC-PG-13..16` | Disposable PG Harness | Result Ingestion: Deterministic State Resolution |
| `TC-LIFECYCLE-09..12` | `TC-PG-17..20` | Disposable PG Harness | Ambiguous Class-C Resolution & Split-Brain Mitigation |
| `TC-LIFECYCLE-13` | `TC-PG-55` | Disposable PG Harness | Missing Outbox Row Relational Corruption Classification (`55000`) |
| `TC-CONCURRENCY-01..03` | `TC-PG-21..23` | Disposable PG Harness | Outbox Queue Dispatch Monotonic Lock Hierarchy (Rev 1.6) |
| `TC-CONCURRENCY-04..06` | `TC-PG-24..26` | Disposable PG Harness | Worker Assignment Serialization & Lease Timeout Race |
| `TC-CONCURRENCY-07..09` | `TC-PG-27..29` | Disposable PG Harness | Multi-Worker Contention & Deadlock Freedom (`40P01` = 0) |
| `TC-CONCURRENCY-10` | `TC-PG-56` | Disposable PG Harness | Bidirectional Deadlock Stress Test (Claim vs Assign vs Resolve) |
| `TC-STATE-01..04` | `TC-PG-30..33` | Disposable PG Harness | Terminal State Immutability (`approved`, `rejected`) |
| `TC-STATE-05..08` | `TC-PG-34..37` | Disposable PG Harness | Audit Log Append-Only Enforcement & Trigger Rejection |
| `TC-PRIV-01..06` | `TC-PG-38..43` | Disposable PG Harness | RLS Fail-Closed Isolation (GUC unset, spoofed, mismatched) |
| `TC-PRIV-07..12` | `TC-PG-44..49` | Disposable PG Harness | `agentops_queue_admin` BYPASSRLS Explicit Tenant Predicates |
| `TC-PRIV-13` | `TC-PG-57` | Disposable PG Harness | `system_actors` RLS Isolation & Direct DML Revocation |
| `TC-INFRA-01..05` | `TC-PG-50..54` | Disposable PG Harness | Schema Verifier `verify_schema_drift()` Initial Assertions |
| `TC-INFRA-06..09` | `TC-STAT-05..08` | Static Offline Tooling | Migration Lineage Integrity (`881bcb83d7fa`), Clean DDL |
| `TC-INFRA-10` | `TC-PG-58` | Disposable PG Harness | Schema Verifier Zero-Drift Assert across all 60 Assertions |
| `TC-CRYPTO-KEY-01..05` | `TC-STAT-09..13` | Static Offline / Codebase | 256-Bit Hex Decoding, Key Rotation, & Secret Sanitization |
| `TC-CRYPTO-KEY-06..08` | `TC-LIVE-01..03` | Deployment / KMS Mock | Key Storage Privilege Isolation & Hardware Bound Secrets |
| `TC-CRYPTO-KEY-09` | `TC-STAT-14` | Static Offline / Python stdlib | Gateway & Database Output Parity across 4 Canonical Vectors |
"""

# Replace old section 3 with domain G + new summary and cross-walk
start_s3 = text.find("## 3. Test Inventory Summary Table")
text = text[:start_s3] + domain_g_and_summary

# Save to docs and artifacts
with open(vr_path, 'w', encoding='utf-8') as f:
    f.write(text)

art_vr_path = r'C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e/PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md'
with open(art_vr_path, 'w', encoding='utf-8') as f:
    f.write(text)

h = hashlib.sha256(text.encode('utf-8')).hexdigest()
print("Updated Verification Requirements SHA-256:", h)

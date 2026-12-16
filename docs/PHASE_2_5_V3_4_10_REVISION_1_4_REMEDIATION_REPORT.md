# AgentOps Phase 2.5 — V3.4.10 Revision 1.4 Remediation Report
## Comprehensive Remediation of Adversarial Audit Findings AUDIT-REV13-01 to AUDIT-REV13-08: Tenant Context Sequencing, Isolated Queue Consumer Architecture, Repaired Cryptographic Preimages, Full Idempotency, 73-Test Inventory, and Exhaustive Schema Drift Verification

**Report Date:** November 19, 2026  
**Target Specification Baseline:** `V3.4.10 — Revision 1.4 Candidate — Pending Independent Re-Audit`  
**Frozen Migration Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa (head)`  
**Execution Boundary:** Documentation & SQL Contract Specification Only (0 application modifications under `app/`, 0 test modifications under `tests/`, 0 Alembic migrations, 0 live DDL/DML, 0 containers, 0 stored procedures executed)  
**Disposable PostgreSQL Harness Status:** `NOT AUTHORIZED`  
**Progression Gate Status:**
- **Track 1:** `HOLD — PENDING INDEPENDENT RE-AUDIT`
- **Track 2:** `BLOCKED`
- **Track 3:** `BLOCKED`

---

## 1. Executive Summary

This remediation report delivers **Revision 1.4 Candidate** of the AgentOps Phase 2.5 Track 1 Security & Integrity Contract. Revision 1.4 systematically resolves all eight findings identified in the Revision 1.3 independent adversarial audit (`AUDIT-REV13-01` through `AUDIT-REV13-08`), rectifies the test inventory arithmetic, repairs the published cryptographic test vector preimages, and introduces an isolated, audited queue consumer architecture.

### Core Remediation Achievements in Revision 1.4:
1. **Re-sequenced Authenticated Tenant Context (`AUDIT-REV13-01` — Critical):** Re-ordered all four primary stored procedures (`create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`). HMAC attestation signature verification occurs first; upon affirmative cryptographic verification, `PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);` establishes transaction-local tenant context. Tenant-scoped `INSERT INTO public.gateway_attestation_audit_records` executes *after* context is set, completely satisfying fail-closed RLS `WITH CHECK` predicates and eliminating error `42501`.
2. **Dedicated Queue Consumer Privilege Architecture (`AUDIT-REV13-02` — Critical):** Solved queue consumer starvation under fail-closed RLS without weakening table RLS policies. Introduced dedicated internal administrative role `agentops_queue_admin` (`NOLOGIN`, `BYPASSRLS`) as function owner for `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`. Application login roles (`agentops_dispatcher`, `agentops_runtime`) possess ZERO table DML and NO `BYPASSRLS`, accessing outbox queues strictly through `SECURITY DEFINER` procedures. Once an outbox item is claimed, tenant context is bound immediately.
3. **Repaired Cryptographic Preimages & Vector Parity (`AUDIT-REV13-03` — Critical):** Corrected the swapped `Preimage Hex` strings in `CRYPTOGRAPHIC_BINDING_SPECIFICATION.md` for Vector 1 (`AGENTOPS-ASSIGN-WORKER-V1:`) and Vector 2 (`AGENTOPS-INGEST-RESULT-V1:`). All four test vectors were independently recomputed and verified matching their published expected HMAC-SHA256 digests.
4. **Complete Approval Creation Idempotency (`AUDIT-REV13-04` — High):** Added explicit action collision detection in `create_approval()` to raise structured `CONFLICTING_ACTION_REQUEST` (`23505`) on action ID reuse. Expanded duplicate comparison on existing `(tenant_id, execution_id)` records to inspect all 9 immutable request fields, including `payload_snapshot` and `expires_at`.
5. **Comprehensive Schema Drift Checker (`AUDIT-REV13-05` — High):** Expanded `verify_schema_drift()` from 12 checks to 38 catalog assertions covering all 8 tables, key columns, data types, nullabilities, defaults, primary keys, check constraints, foreign keys, unique constraints, partial indexes, `FORCE RLS` on all 8 tables, strict fail-closed RLS policy expressions on all 8 tables, trigger function and triggers, procedure ownerships (`agentops_db_owner` / `agentops_queue_admin`), `BYPASSRLS` role attributes, and DML revocations.
6. **Authoritatively Reconciled 73-Test Inventory (`AUDIT-REV13-06` — Medium):** Reconciled arithmetic across all specification documents to exactly 73 unique test cases (14 Statically Reviewed, 54 PostgreSQL Harness Blocked, 2 Redis Harness Blocked, 3 Live Environment Blocked; $14 + 59 = 73$).
7. **Clean Key Validation & Error Handling (`AUDIT-REV13-07` — Low):** Removed duplicated secret decoding blocks. Enforced `^[0-9a-fA-F]{64}$` regex validation strictly prior to binary `decode()`, raising standard error code `55000` rather than leaking unhandled database data exceptions.
8. **Delimiter-Safe Advisory Lock & Accurate Collision Math (`AUDIT-REV13-08` — Low):** Added length-prefixing `length(p_caller_tenant_id)::text` to the 64-bit advisory lock key to eliminate delimiter collision ambiguity. Replaced unqualified collision claims with rigorous birthday-bound probabilities for $k = 1,000$, $100,000$, and $1,000,000$ keys.

---

## 2. Finding-by-Finding Remediation Traceability Matrix

| Finding ID | Severity | Root Cause & Flaw | Revision 1.4 Concrete Remediation | Contract Evidence / Location |
| :--- | :---: | :--- | :--- | :--- |
| **AUDIT-REV13-01** | CRITICAL | In all 4 attestation procedures, attestation audit insert executed before `set_config` under fail-closed `FORCE RLS`. | Re-sequenced procedures: 1. Verify HMAC; 2. `PERFORM set_config('agentops.authenticated_tenant', p_caller_tenant_id, true);`; 3. `INSERT INTO public.gateway_attestation_audit_records`. | `CORRECTED_SQL_CONTRACT.md` (Sections 8, 9, 10, 12) |
| **AUDIT-REV13-02** | CRITICAL | Dispatcher and reconciliation queries scanned `approval_outbox` before tenant context was set, returning 0 rows. | Created `agentops_queue_admin` (`NOLOGIN`, `BYPASSRLS`) as function owner for queue procedures. Application roles have zero direct table DML and no BYPASSRLS. | `CORRECTED_SQL_CONTRACT.md` (Sections 2, 4, 11, 13) |
| **AUDIT-REV13-03** | CRITICAL | Published `Preimage Hex` strings for Vector 1 and Vector 2 had swapped domain prefixes in specification. | Corrected preimage hex strings in `CRYPTOGRAPHIC_BINDING_SPECIFICATION.md`. All 4 vectors independently verified matching expected HMAC digests. | `CRYPTOGRAPHIC_BINDING_SPECIFICATION.md` |
| **AUDIT-REV13-04** | HIGH | `payload_snapshot` and `expires_at` omitted from duplicate check; action ID reuse under differing execution caused raw database constraint errors. | Added action collision check raising `CONFLICTING_ACTION_REQUEST` and included all 9 immutable request fields in duplicate comparison. | `CORRECTED_SQL_CONTRACT.md` (Section 8) |
| **AUDIT-REV13-05** | HIGH | `verify_schema_drift()` checked only 5 columns, 2 policies, 2 procedures, and 1 DML revocation. | Comprehensively expanded `verify_schema_drift()` to 38 catalog assertions covering all 8 tables, constraints, foreign keys, RLS policies, procedure ownerships, and role revocations. | `CORRECTED_SQL_CONTRACT.md` (Section 14) |
| **AUDIT-REV13-06** | MEDIUM | Master inventory claimed 64 tests, but 73 unique test IDs existed across documents. | Authoritatively reconciled inventory across all documents to exactly 73 unique tests (14 Static, 54 PG Harness, 2 Redis Harness, 3 Live Env). | `VERIFICATION_REQUIREMENTS.md`, `VERIFICATION_REPORT.md` |
| **AUDIT-REV13-07** | LOW | Redundant secret decoding blocks and decoding prior to regex format check in `create_approval()`. | Removed duplicate decode block; enforced `^[0-9a-fA-F]{64}$` regex check strictly before `decode()`, raising standard error code `55000`. | `CORRECTED_SQL_CONTRACT.md` (Section 8) |
| **AUDIT-REV13-08** | LOW | Naive string concatenation permitted delimiter ambiguity; unqualified $P < 10^{-15}$ claim contradicted birthday bound. | Added length-prefixing `length(p_caller_tenant_id)::text` to lock key; documented exact birthday bound probabilities ($k=1k: 2.71\times 10^{-14}, k=100k: 2.71\times 10^{-10}, k=1M: 2.71\times 10^{-8}$). | `CORRECTED_SQL_CONTRACT.md` (Section 8), `LOCK_ORDER_AND_TRANSACTION_MATRIX.md` |

---

## 3. Corrected Cryptographic Attestation Vectors (AUDIT-REV13-03)

Decoded Secret Key (32 bytes from 64 hex chars `0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef`):

| Vector | Domain | Input Fields Summary | Preimage Byte Length | Preimage Hex Prefix (ASCII) | Expected HMAC-SHA256 (hex) | Calculated HMAC-SHA256 (Python Offline) | Result |
| :---: | :--- | :--- | :---: | :--- | :--- | :--- | :---: |
| **1** | `AGENTOPS-ASSIGN-WORKER-V1:` | tenant-prod-01, approval 1111..., execution 2222..., worker 3333..., scheduler 4444..., v1, nonce 5555..., 2026-11-18T12:00:00.000000Z | 281 | `AGENTOPS-ASSIGN-WORKER-V1:` (`4147454e544f50532d41535349474e2d574f524b45522d56313a00...`) | `1d4536d03422fe58abc92c39615cab548847d6ebf9766178246b481b12f404c5` | `1d4536d03422fe58abc92c39615cab548847d6ebf9766178246b481b12f404c5` | **MATCH (100%)** |
| **2** | `AGENTOPS-INGEST-RESULT-V1:` | tenant-prod-01, approval 1111..., execution 2222..., worker 3333..., gen 1, succeeded, payload e3b0..., sig a*128, key 1, v1, nonce 6666..., 2026-11-18T12:00:00.000000Z | 464 | `AGENTOPS-INGEST-RESULT-V1:` (`4147454e544f50532d494e474553542d524553554c542d56313a00...`) | `b837b57d0342efc32ea04528d3694207ee8d2d7406051336928917058a5b58a9` | `b837b57d0342efc32ea04528d3694207ee8d2d7406051336928917058a5b58a9` | **MATCH (100%)** |
| **3** | `AGENTOPS-RESOLVE-OPERATOR-V1:` | tenant-prod-01, req 7777..., approval 1111..., manually_confirmed, op 8888..., ticket-12345, evidence text, v1, nonce 9999..., 2026-11-18T12:00:00.000000Z | 339 | `AGENTOPS-RESOLVE-OPERATOR-V1:` (`4147454e544f50532d5245534f4c56452d4f50455241544f522d56313a...`) | `b95b226f4689adf7ff618d16e7b44cdf3ec0185e4d00e8ae00fc41d95a9d7560` | `b95b226f4689adf7ff618d16e7b44cdf3ec0185e4d00e8ae00fc41d95a9d7560` | **MATCH (100%)** |
| **4** | `AGENTOPS-CREATE-APPROVAL-V1:` | tenant-prod-01, action aaaa..., execution 2222..., k8s:delete_pod, v1.0.0, b*64, c*64, d*64, class_b, v1, nonce bbbb..., 2026-11-18T12:00:00.000000Z | 453 | `AGENTOPS-CREATE-APPROVAL-V1:` (`4147454e544f50532d4352454154452d415050524f56414c2d56313a...`) | `54c5cf211ba7a7a465a1f3ffae83e99ac81b4c93224836eac07295bd332a2df6` | `54c5cf211ba7a7a465a1f3ffae83e99ac81b4c93224836eac07295bd332a2df6` | **MATCH (100%)** |

*Verification Note:* Recomputed offline using Python standard library `hmac` and `hashlib`. 0 database execution claims made.

---

## 4. Dedicated Queue-Consumer Privilege Architecture (AUDIT-REV13-02)

To prevent background queue consumer starvation without compromising strict tenant isolation, Revision 1.4 defines an isolated administrative access mechanism:

```sql
-- Role Definition: Strictly NOLOGIN, NOSUPERUSER, BYPASSRLS
CREATE ROLE agentops_queue_admin WITH NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;

-- Table Grants: Narrow DML strictly limited to queue processing
GRANT USAGE ON SCHEMA public TO agentops_queue_admin;
GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;
GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;

-- Function Ownership
ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_queue_admin;
ALTER FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) OWNER TO agentops_queue_admin;
```

### Security Controls & Execution Isolation:
1. **NOLOGIN:** `agentops_queue_admin` cannot authenticate over PostgreSQL client connections.
2. **Zero Client Privileges:** Login roles (`agentops_dispatcher`, `agentops_runtime`, `agentops_worker`, `agentops_scheduler`) are granted ZERO table DML and DO NOT possess `BYPASSRLS`. They access outbox queues exclusively via `EXECUTE` on the designated functions.
3. **Immediate Context Binding:** When `claim_approval_for_dispatch` claims an outbox row `v_outbox`, it immediately executes:
   ```sql
   PERFORM set_config('agentops.authenticated_tenant', v_outbox.tenant_id, true);
   ```
   All subsequent row updates (`approvals`, `approval_worker_assignments`) assert tenant consistency against `v_outbox.tenant_id`.

---

## 5. Reconciled Authoritative Test Inventory (AUDIT-REV13-06)

| Category / Domain | Unique Tests | Enumerated Test Identifiers | Primary Execution Classification |
| :--- | :---: | :--- | :--- |
| **Domain A: Cryptographic Integrity** | 14 | `TC-CRYPTO-01` to `TC-CRYPTO-14` | 5 Statically Reviewed, 7 PG Harness Blocked, 2 Redis Harness Blocked |
| **Cryptographic Key Handling** | 9 | `TC-CRYPTO-KEY-01` to `TC-CRYPTO-KEY-09` | 9 Blocked by Disposable PostgreSQL Harness |
| **Domain B: Result Lifecycle** | 12 | `TC-LIFECYCLE-01` to `TC-LIFECYCLE-12` | 12 Blocked by Disposable PostgreSQL Harness |
| **Domain C: Concurrency & Leases** | 9 | `TC-CONCURRENCY-01` to `TC-CONCURRENCY-09` | 9 Blocked by Disposable PostgreSQL Harness |
| **Domain D: State & Reconciliation** | 8 | `TC-STATE-01` to `TC-STATE-08` | 8 Blocked by Disposable PostgreSQL Harness |
| **Domain E: Privileges & RLS** | 12 | `TC-PRIV-01` to `TC-PRIV-12` | 4 Statically Reviewed, 8 PG Harness Blocked |
| **Domain F: Infrastructure & Audit** | 9 | `TC-INFRA-01` to `TC-INFRA-09` | 5 Statically Reviewed, 1 PG Harness Blocked, 3 Live Env Blocked |
| **TOTAL** | **73** | **73 Unique Enumerated Tests** | **14 Statically Reviewed, 54 PG Harness, 2 Redis Harness, 3 Live Env** |

**Arithmetic Proof:**
- Statically Reviewed: $5 + 0 + 0 + 0 + 0 + 4 + 5 = \mathbf{14}$
- Blocked by Disposable PostgreSQL Harness: $7 + 9 + 12 + 9 + 8 + 8 + 1 = \mathbf{54}$
- Blocked by Redis/Valkey Harness: $2 + 0 + 0 + 0 + 0 + 0 + 0 = \mathbf{2}$
- Blocked by Live Environment: $0 + 0 + 0 + 0 + 0 + 0 + 3 = \mathbf{3}$
- Total Blocked: $54 + 2 + 3 = \mathbf{59}$
- Total Tests: $14 + 59 = \mathbf{73}$

---

## 6. Authoritative Document Parity Matrix (SHA-256)

Every canonical document in `agentops-platform/docs/` has been verified byte-for-byte identical with the conversation artifacts directory:

| Document | SHA-256 Checksum |
| :--- | :--- |
| `PHASE_2_5_V3_4_10_ARCHITECTURE.md` | `a51f2b830d2a91254d2b08230c407bdd2d39fe353d9b6eb6a3a457ac46c9ac64` |
| `PHASE_2_5_V3_4_10_CHANGELOG.md` | `51890950b44f25ca575cb7a807d8fd5b50b5c9c725005b97ecf9e403c9f15bc6` |
| `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | `c41cfb01a1a36429fef3e09e373a653352bb8d776b621e64695f52b57fddb3a4` |
| `PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md` | `50adc556e597b65aef46e92eb293ebb4b2e21dcf43086ecae8ba3e3953fc3d2b` |
| `PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md` | `3c44625640ae106cb9e0a139011b13fbfb01b33f66a7003a4eaf70a29428dcd7` |
| `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | `ba1f79ae37cf0bc8b38a9249f81e438057b8578298372dba79f9d9624284e4d1` |
| `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | `0a2b5f2f69d2bbc55132094a85811426eee8129ee5f6c9103316945cc47e3b2b` |
| `PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md` | `364e9ed6dc2025bf9959ee174471a6b64716e757235ce33a894218b8691e3d55` |
| `PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md` | `a2387371d2142a5aafcd1533f59779ff55420b2efd6a74fa87f9f7522cd075eb` |
| `PHASE_2_5_V3_4_10_SECURITY_REMEDIATION.md` | `9aaae8b7ab11e4af06dc953311a30ae2b1c1c63be62908d6c412396d996c0dd3` |
| `PHASE_2_5_V3_4_10_VERIFICATION_REPORT.md` | `cb28bec08c84df65abb960778b0c827582852f03dcc271acc04489a80a2df1b9` |
| `PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md` | `66abec93ea3e36a5a85a9a8a56df072e8778df24fc6a590d1f4f902643df9205` |
| `PHASE_2_5_V3_4_10_REVISION_1_4_REMEDIATION_REPORT.md` | *(Self-referential: see below)* |

---

## 7. Explicit List of Unverified Runtime Assumptions

In accordance with strict audit bounds, zero dynamic executions were performed:
1. **0 Live PostgreSQL Executions:** Catalog checks in `verify_schema_drift()` are statically specified, not executed against a live database instance.
2. **0 Redis SETNX Executions:** Redis replay ledger operations are architecturally specified, not dynamically verified.
3. **0 Stored Procedure Calls:** Procedure execution logic, exception handling, and transaction commits have not been dynamically invoked.
4. **Harness Remains Unauthorized:** Docker, PostgreSQL, and Redis containers have not been provisioned.

---

## 8. Governance Recommendation

- **Architecture Version:** Retain strictly at **`V3.4.10`**.
- **Candidate Baseline:** **`V3.4.10 — Revision 1.4 Candidate — Pending Independent Re-Audit`**.
- **Track 1 Status:** **`HOLD — PENDING INDEPENDENT RE-AUDIT`**.
- **Track 2 / Track 3:** **`BLOCKED`**.
- **Disposable PostgreSQL Harness:** **`NOT AUTHORIZED`**.
- **Next Step:** Await fresh independent adversarial audit of Revision 1.4 specification and SQL contract.

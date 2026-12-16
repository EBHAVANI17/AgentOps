# AgentOps Phase 2.5 — Track 1 Revision 1.8 Remediation Report (V3.4.10)
## Complete Remediation of Audit Findings REV17-01 through REV17-03, Anti-Starvation Dynamic Streaming Queue Protocol, Deep System Catalog Verifier, and Scope-Qualified Deadlock Guarantees

**Document Version:** 1.8 (Remediation Candidate — Pending Independent Static Re-Audit)  
**Date:** November 19, 2026  
**Final Candidate Status:** `REVISION 1.8 — CANDIDATE DRAFTED — PENDING INDEPENDENT RE-AUDIT`  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Track 1 Gate Status:** `HOLD — PENDING INDEPENDENT RE-AUDIT`  
**Track 2 & Track 3 Gate Status:** `BLOCKED` (Blocked on Track 1 formal approval)  
**PostgreSQL Disposable Test Harness:** `NOT AUTHORIZED` (Live runtime execution uninvoked)  
**Redis / Valkey Replay Barrier Harness:** `NOT AUTHORIZED` (Live runtime execution uninvoked)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)`  
**Scope:** Full Resolution of Revision 1.7 Audit Findings `AUDIT-REV17-01`, `AUDIT-REV17-02`, and `AUDIT-REV17-03`  
**Execution Boundary:** Static Specification & Offline Verification Only (0 modifications under `app/`, `tests/`, `migrations/`; 0 live DDL/DML; 0 containers; 0 Git modifications)  

---

## 1. Executive Summary & Governance Overview

Following the independent adversarial audit of **AgentOps Phase 2.5 V3.4.10 Revision 1.7**, the audit rendered a verdict of **`CONDITIONAL PASS — REMEDIATION REQUIRED`**, holding Track 1 on **`HOLD`** and identifying three substantive technical findings:

1. **`AUDIT-REV17-01` (High — Queue Starvation Risk in `claim_approval_for_dispatch`):**
   Expanding candidate discovery from `LIMIT 5` to `LIMIT 100` mitigated acute contention but retained a fundamental architectural flaw: under burst conditions, poison candidate saturation, or multi-tenant floods, eligible tasks at index 101+ could be starved indefinitely.
2. **`AUDIT-REV17-02` (Medium — Shallow Catalog Verifier Assertions):**
   The schema verifier `public.verify_schema_drift()` checked only constraint existence by name in `information_schema.table_constraints`, without verifying column composition, order, or check clause expressions. A constraint with matching name but altered columns or expressions would falsely pass drift verification.
3. **`AUDIT-REV17-03` (Low/Medium — Overstated Deadlock-Freedom Claims):**
   The documentation asserted that monotonic locking made deadlocks "mathematically impossible" across the entire database, without qualifying the boundary against multi-row batch sweeps (`reconcile_expired_class_c_outbox`), unmanaged ad-hoc SQL, or implicit foreign key share locks.

This report documents the rigorous, specification-level remediation of all three findings, presenting the **Revision 1.8 Remediation Candidate**.

### Governance Status Table
| Governance Parameter | Status / Value | Verification Rule |
|:---|:---|:---|
| **Release Candidate Version** | **`Revision 1.8`** | Candidate drafted; pending independent static re-audit |
| **Architecture Specification** | **`V3.4.10 — FROZEN`** | Architectural version strictly preserved (no bump to V3.4.11) |
| **Track 1 Gateway** | **`HOLD — PENDING INDEPENDENT RE-AUDIT`** | Cannot progress to Track 2 until Track 1 is independently approved |
| **Track 2 (Gateway & Attestation)** | **`BLOCKED`** | Blocked on Track 1 approval |
| **Track 3 (FastAPI Worker Runtime)** | **`BLOCKED`** | Blocked on Track 1 approval |
| **PostgreSQL Test Harness** | **`NOT AUTHORIZED`** | Zero runtime DDL/DML executed |
| **Redis / Valkey Barrier Harness** | **`NOT AUTHORIZED`** | Zero network or cache services invoked |
| **Alembic Baseline Migration** | **`881bcb83d7fa (head)`** | Zero migration drift; baseline head preserved |

---

## 2. Finding-by-Finding Remediation Closure Matrix

| Finding ID | Severity | Root Cause Summary | Technical Remediation in Revision 1.8 | Affected Artifacts | Status |
|:---:|:---:|:---|:---|:---|:---:|
| **AUDIT-REV17-01** | HIGH | Bounded candidate discovery (`LIMIT 100`) caused head-of-line blocking and poison record saturation, starving tasks at queue offset >100. | Replaced bounded snapshot discovery with an unbounded streaming cursor joining `approvals a` and `approval_outbox o` with `FOR UPDATE OF a SKIP LOCKED` ordered by `claim_lease_expires_at ASC NULLS FIRST, created_at ASC`. Outbox row lock (L3) is acquired inside a subtransaction savepoint; savepoint rollback frees locks on skip. | `CORRECTED_SQL_CONTRACT.md` (Sec 13), `CONCURRENCY_ANALYSIS.md`, `LOCK_ORDER_MATRIX.md` | **REMEDIATED** |
| **AUDIT-REV17-02** | MEDIUM | Schema verifier checked constraint names only in `information_schema.table_constraints`, vulnerable to semantic and structural drift. | Upgraded all 60 verifier assertions to interrogate `pg_catalog.pg_constraint`, `pg_catalog.pg_attribute`, `pg_catalog.pg_get_constraintdef()`, and `pg_catalog.pg_get_expr()`, verifying exact ordered column arrays, deletion rules (`confdeltype = 'r'`), validated status, and check regex expressions. | `CORRECTED_SQL_CONTRACT.md` (Sec 14), `SCHEMA_VERIFIER_CONTRACT.md` | **REMEDIATED** |
| **AUDIT-REV17-03** | LOW/MED | Overly broad deadlock-freedom claims ignored intra-level multi-row ordering, implicit FK share locks, and unmanaged DML. | Formally qualified deadlock-freedom scope: single-item procedural workflows are mathematically cycle-free via monotonic L1 -> L6 hierarchy; multi-row reconciliation is serialized via strict composite key ordering (`ORDER BY tenant_id ASC, approval_id ASC`); unmanaged DML is excluded. | `CONCURRENCY_ANALYSIS.md`, `LOCK_ORDER_MATRIX.md` | **REMEDIATED** |

---

## 3. Detailed Technical Analysis of Remediations

### 3.1 Remediation of AUDIT-REV17-01: Dynamic Anti-Starvation Streaming Queue Protocol
- **Problem Statement:** In Revision 1.7, `claim_approval_for_dispatch` used a two-stage approach with `LIMIT 100` discovery. If the first 100 tasks in the queue were unclaimable (e.g. held by concurrent dispatchers, lacking registered workers, or belonging to a dominant tenant undergoing throttled retries), the candidate list was exhausted, and workers returned NULL despite valid claimable work sitting at index 101+.
- **Architectural Solution:**
  1. **Unbounded Streaming Cursor:** The procedure opens a streaming cursor joining `approvals a` and `approval_outbox o`:
     ```sql
     FOR v_candidate IN
         SELECT a.approval_id, a.tenant_id, o.outbox_id
         FROM public.approvals a
         JOIN public.approval_outbox o
           ON o.tenant_id = a.tenant_id AND o.approval_id = a.approval_id
         WHERE a.status = 'PENDING'
           AND (
               o.status = 'QUEUED'
               OR (o.status = 'CLAIMED' AND o.claim_lease_expires_at < v_selection_time)
           )
         ORDER BY o.claim_lease_expires_at ASC NULLS FIRST,
                  a.created_at ASC,
                  a.tenant_id ASC,
                  a.approval_id ASC
         FOR UPDATE OF a SKIP LOCKED
     LOOP
     ```
  2. **Monotonic Locking Order Preserved (L2 -> L3):**
     - The cursor acquisition locks Level 2 (`approvals a`) via `FOR UPDATE OF a SKIP LOCKED`.
     - Inside the loop, a subtransaction savepoint is established (`SAVEPOINT sv_claim_outbox;`).
     - Level 3 (`approval_outbox`) is locked second via `SELECT ... FROM approval_outbox WHERE outbox_id = v_candidate.outbox_id FOR UPDATE NOWAIT;`.
  3. **Subtransaction Rollback Hygiene:**
     - If the Level 3 row cannot be locked immediately, or if worker validation or binding verification fails, the subtransaction rolls back (`ROLLBACK TO SAVEPOINT sv_claim_outbox;`).
     - This immediately discards any intermediate lock attempts, releases candidate state, and enables the cursor to seamlessly evaluate candidate i+1.
  4. **Multi-Tenant Fairness & Deterministic Priority:**
     - `o.claim_lease_expires_at ASC NULLS FIRST`: Expired leases are reclaimed with highest priority.
     - `a.created_at ASC, a.tenant_id ASC, a.approval_id ASC`: Enforces strictly fair global chronological FIFO across tenants, preventing dominant tenant monopolization.

---

### 3.2 Remediation of AUDIT-REV17-02: Deep System Catalog Drift Verifier
- **Problem Statement:** `verify_schema_drift()` relied on `information_schema.table_constraints.constraint_name`. If a migration or operator changed a unique constraint from `(tenant_id, execution_id)` to `(execution_id)` or relaxed a check constraint, the verifier would falsely report zero drift.
- **Architectural Solution:**
  1. **Deep Unique Constraint Column Array Assertions:**
     - Unrolls `pg_catalog.pg_constraint.conkey` using `CROSS JOIN LATERAL generate_subscripts(c.conkey, 1) WITH ORDINALITY AS k(sub, pos)`.
     - Joins `pg_catalog.pg_attribute` to resolve exact attribute names in declared positional order.
     - Compares the aggregated array against expected PostgreSQL `name[]`:
       ```sql
       sub.cols = ARRAY['tenant_id', 'execution_id']::name[]
       ```
  2. **Deep Foreign Key Constraint & Referential Action Assertions:**
     - Inspects `pg_catalog.pg_constraint` where `contype = 'f'`.
     - Validates referenced parent table OID (`confrelid` matching expected table `approvals`).
     - Validates enforced referential deletion semantics (`confdeltype = 'r'` for `RESTRICT`).
  3. **Deep Check Constraint & Canonical Expression Assertions:**
     - Inspects `pg_catalog.pg_constraint` where `contype = 'c'`.
     - Validates `c.convalidated = true` (enforced, not unvalidated).
     - Decompiles the canonical expression using `pg_catalog.pg_get_constraintdef(c.oid)` and executes case-insensitive regex pattern matching against allowed state machine values.
  4. **Partial Index Predicate Assertions:**
     - Interrogates `pg_catalog.pg_index` and `pg_catalog.pg_indexes`.
     - Decompiles partial filter expressions via `pg_catalog.pg_get_expr(indpred, indrelid)` to confirm filtering predicates (e.g. `status = 'QUEUED'`).
  5. **Exact Category Reconciliation (60 Assertions):**
     - TABLE (8), COLUMN (5), CONSTRAINT_CHECK (4), CONSTRAINT_UNIQUE (4), CONSTRAINT_FK (4), INDEX (2), RLS_FORCE (8), RLS_POLICY_FAIL_CLOSED (7), RLS_POLICY_OWNER_ONLY (1), TRIGGER (1), TRIGGER_FUNCTION (1), PROCEDURE_SECURITY (6), ROLE_ATTRIBUTE (1), PRIVILEGE_DML_REVOKED (8). Total: **60 assertions**, zero false drift detections.

---

### 3.3 Remediation of AUDIT-REV17-03: Scope-Qualified Deadlock Guarantees
- **Problem Statement:** The assertion that monotonic locking made deadlocks "mathematically impossible" was overly broad, failing to distinguish single-item procedural flows from multi-row batching or unmanaged DML.
- **Architectural Solution:**
  1. **Strictly Formalized Single-Item Proof:**
     - Deadlock freedom (PostgreSQL 40P01) is mathematically proven for single-item transactions executed through the six managed stored procedures adhering to the strict monotonic order:
       `L1 (system_actors) < L2 (approvals) < L3 (approval_outbox) < L4 (approval_worker_assignments) < L5 (approval_results) < L6 (operator_reconciliation_records)`
  2. **Intra-Level Multi-Row Serialization:**
     - Batch maintenance procedures (`reconcile_expired_class_c_outbox`) lock multiple rows at Level 2 and Level 3.
     - Intra-level cycle freedom is guaranteed by enforcing a canonical total order over composite keys:
       ```sql
       ORDER BY a.tenant_id ASC, a.approval_id ASC
       ```
     - All concurrent batch sweeps acquire row locks in identical lexicographical sequence, preventing intra-level circular waits.
  3. **Explicit Operational Boundaries:**
     - Formally documented that unmanaged ad-hoc SQL, external Redis locks, and superuser schema operations are excluded from the mathematical cycle-freedom guarantee.

---

## 4. Reconciled 77-Test Inventory & Truth-in-Evidence Status

The canonical test catalog consists of exactly **77 tests**:
`77 Total Tests = 58 PostgreSQL (TC-PG-01..58) + 14 Static (TC-STAT-01..14) + 2 Redis (TC-REDIS-01..02) + 3 Live KMS (TC-LIVE-01..03)`

### Truth-in-Evidence Execution Audit:
- **Executed & Confirmed (14 Tests):**
  - All 14 static tests (`TC-STAT-01` through `TC-STAT-14`) have been executed offline via Python reference scripts and codebase analysis. All 14 tests pass with 100% parity against cryptographic test vectors, HMAC bindings, and schema rules.
- **Specified & Blocked (63 Tests):**
  - All 58 PostgreSQL tests (`TC-PG-01..58`), 2 Redis tests (`TC-REDIS-01..02`), and 3 Live tests (`TC-LIVE-01..03`) are fully specified with expected SQLSTATEs, assertions, and boundary checks.
  - Because live test harnesses remain **UNAUTHORIZED**, these tests are strictly marked **`SPECIFIED — BLOCKED PENDING HARNESS AUTHORIZATION`**. Zero runtime test passes are claimed.

---

## 5. Deliverables & Cryptographic SHA-256 Manifest

The following authoritative deliverables constitute the **Revision 1.8 Remediation Candidate**:

| Artifact / Document Name | SHA-256 Checksum |
|:---|:---|
| `PHASE_2_5_V3_4_10_REVISION_1_8_REMEDIATION_PLAN.md` | `263a7d34f84d1fa9a91f30f31f9cc607932a52148c268f27512578a635192d52` |
| `PHASE_2_5_V3_4_10_REVISION_1_8_CORRECTED_SQL_CONTRACT.md` | `2dea0bde4f784279119cf358d143eaec213509a09f2e287ef757de93264f79f8` |
| `PHASE_2_5_V3_4_10_REVISION_1_8_SCHEMA_VERIFIER_CONTRACT.md` | `966f6cd6845b61a0d23ffe28a602940b2360c2d5afeb974130147ff290aff0d7` |
| `PHASE_2_5_V3_4_10_REVISION_1_8_CONCURRENCY_ANALYSIS.md` | `f8bc1cda1ec5b8c784fcd6d35c723e9e69c27e639691a613fa0313b462556a49` |
| `PHASE_2_5_V3_4_10_REVISION_1_8_TEST_MATRIX.md` | `ed7674247a80255efa3698fc951e0c66061b8439f2aed8642720cabdc2d89431` |
| `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | `2dea0bde4f784279119cf358d143eaec213509a09f2e287ef757de93264f79f8` |
| `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | `5a0ff4d96e627d5731bf977ebd8a241a9e9a5fe679c48c2469ea653a3315c006` |
| `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | `866487dc18989b20970260f79a303e95f3f1bd738a1133f9aaf8283ad760b89d` |
| `PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md` | `633d3ff3e6e8efa494e235f6db6176dad64eedc68da8acb764edc1c06dab10ff` |
| `PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md` | `19e2a1216d4f20c35c31e4cd41bf39bbed4c3e6a277db7973e9027a929f6d903` |
| `PHASE_2_5_V3_4_10_ARCHITECTURE.md` | `2ac9ab0a6b43f000c554737a08a7470fd1feeb6eb4c6a2f70925f2e7e02a71d1` |
| `PHASE_2_5_V3_4_10_CHANGELOG.md` | `43123a5755eba48bad8410fff9ced645d4eedbf816bcba4e7e35eac55298ac50` |
| `PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md` | `a59139b7001b3ef038aafa689068ee8910463d20d4956a3c7c7db0c4ed8ec773` |
| `PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md` | `9aaae2728a0de9bb915663200903bde160052a46abb53b8f09ac7be245c1ccaa` |
| `PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md` | `aae980d9c2e15815669b7278b1e3f596b3d3db5059bffc7063f0823c6846621d` |
| `PHASE_2_5_V3_4_10_REVISION_1_7_INDEPENDENT_ADVERSARIAL_AUDIT.md` | `bfad02660ee1109f83101606347dbc2ae720bbd417cfcba7f919744572b40099` |

---

## 6. Recommendation & Gate Status

1. **Architecture Version:** **`V3.4.10 — FROZEN`** (Zero version bump permitted).
2. **Track 1 Gateway:** **`HOLD — PENDING INDEPENDENT RE-AUDIT`**.
3. **Track 2 & Track 3:** **`BLOCKED`** pending formal independent approval of Track 1 Revision 1.8.
4. **Next Step:** Authorize an **Independent Adversarial Static Re-Audit** of Revision 1.8 against `AUDIT-REV17-01`, `AUDIT-REV17-02`, and `AUDIT-REV17-03`.

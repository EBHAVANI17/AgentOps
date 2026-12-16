# scratch/build_audit_4_p3.py

part3 = """
---

## 8. Audit E — Schema Verifier: 90-Assertion Deep Semantic Audit (`AUDIT4-A05`)

### 8.1 Structural Verification
We performed offline static analysis on the CTE in Section 14 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`:
- **Total Assertions Extracted:** Exactly 90.
- **Total `UNION ALL` Delimiters:** Exactly 89.
- **Assertion ID Sequence:** Monotonically continuous from 1 to 90. Zero duplicates; zero gaps.
- **Category Counts (16 Distinct Categories):**
  - Category 1 (`TABLE`): 8 (IDs 1–8)
  - Category 2 (`COLUMN`): 5 (IDs 9–13)
  - Category 3 (`CONSTRAINT_CHECK`): 4 (IDs 14–17)
  - Category 4 (`CONSTRAINT_UNIQUE`): 4 (IDs 18–21)
  - Category 5 (`CONSTRAINT_FK`): 4 (IDs 22–25)
  - Category 6 (`INDEX`): 2 (IDs 26–27)
  - Category 7 (`RLS_FORCE`): 8 (IDs 28–35)
  - Category 8 (`RLS_POLICY`): 9 (IDs 36–44)
  - Category 9 (`RLS_POLICY_COUNT`): 8 (IDs 45–52)
  - Category 10 (`TRIGGER` / `TRIGGER_FUNCTION`): 2 (IDs 53–54)
  - Category 11 (`PROCEDURE_SIGNATURE`): 6 (IDs 55–60)
  - Category 12 (`ROUTINE_SECURITY`): 6 (IDs 61–66)
  - Category 13 (`ROUTINE_OWNER`): 6 (IDs 67–72)
  - Category 14 (`ROUTINE_GRANT_EXECUTE`): 6 (IDs 73–78)
  - Category 15 (`ROUTINE_REVOKE_PUBLIC`): 6 (IDs 79–84)
  - Category 16 (`ROUTINE_RESTRICT_UNAUTHORIZED`): 6 (IDs 85–90)

---

### 8.2 Forensic Audit Findings in the Schema Verifier

#### Finding 1: Foreign Key Inversion in Assertions 22 & 23 (`AUDIT4-02`, Critical)
- **Defect in SQL Contract Section 14:**
  Assertions 22 and 23 evaluate `pg_catalog.pg_get_constraintdef(con.oid, true)` against string:
  `FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE CASCADE`
- **Contradiction with Section 5 DDL:**
  In Section 5, lines 89–90 and 110–111 explicitly create the foreign keys as:
  ```sql
  CONSTRAINT fk_outbox_composite FOREIGN KEY (tenant_id, approval_id)
  REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
  
  CONSTRAINT fk_assignments_composite FOREIGN KEY (tenant_id, approval_id)
  REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT,
  ```
- **Architectural Impact:** `ON DELETE RESTRICT` is mandatory under Phase 2.5 architecture to prevent accidental cascading deletion of outbox queue records. However, Assertions 22 and 23 require `ON DELETE CASCADE`. On any database deployed from Section 5 DDL, Assertions 22 and 23 **will report false-positive drift alarms**.

#### Finding 2: Check Constraint Enum Mismatch in Assertions 16 & 17 (`AUDIT4-03`, High)
- **Defect in SQL Contract Section 14:**
  - Assertion 16 checks `chk_reconciliation_event_type` against:
    `event_type = ANY (ARRAY['reconciliation_sweep', 'operator_resolution', 'ambiguity_escalation'])`
  - Assertion 17 checks `chk_resolution_decision` against:
    `resolution_decision = ANY (ARRAY['pending_manual_investigation', 'marked_ambiguous', 'manually_confirmed', 'manually_aborted'])`
- **Contradiction with Section 5 DDL:**
  In Section 5, lines 167 and 169 define the constraints as:
  ```sql
  CONSTRAINT chk_reconciliation_event_type CHECK (
      event_type IN ('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation')
  ),
  CONSTRAINT chk_resolution_decision CHECK (
      resolution_decision IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired')
  ),
  ```
- **Architectural Impact:** The enums checked by the verifier represent an obsolete schema draft. On a clean deployment, Assertions 16 and 17 **will fail unconditionally**.

#### Finding 3: Missing DDL Indexes for Assertions 26 & 27 (`AUDIT4-04`, High)
- **Defect in SQL Contract Section 14:**
  - Assertion 26 checks partial index `idx_approval_outbox_queue` on `approval_outbox USING btree (created_at, tenant_id, approval_id) WHERE ((status)::text = 'pending_claim'::text)`.
  - Assertion 27 checks partial index `idx_operator_reconciliation_unresolved` on `operator_reconciliation_records USING btree (tenant_id, created_at) WHERE ((resolution_decision)::text = 'pending_manual_investigation'::text)`.
- **Contradiction with Section 5 DDL:**
  Section 5 DDL **does not create either index**. There is no `CREATE INDEX idx_approval_outbox_queue` or `CREATE INDEX idx_operator_reconciliation_unresolved` anywhere in Section 5.
- **Contradiction with Concurrency Specification:**
  `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` (Section 8.1) states that `idx_approval_outbox_queue` is defined as:
  `CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox (claim_lease_expires_at, status, provider_capability_class, dispatch_attempt) WHERE status IN ('pending_claim', 'claimed', 'dispatched');`
  This contradicts Assertion 26 in column list, index keys, and partial predicate.

#### Finding 4: Restrictive Policy Blind Spot in Category 9 (`AUDIT4-06`, Medium)
- In Category 9 (Assertions 45–52), policy counts are computed as:
  ```sql
  SELECT COUNT(*) FROM pg_catalog.pg_policy p
  JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
  JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relname = '...' AND p.polpermissive = true
  ```
- **Vulnerability:** By filtering `AND p.polpermissive = true`, the count ignores any `AS RESTRICTIVE` policy. If an attacker or misconfigured migration creates a restrictive policy, it combines with `AND`, potentially denying row visibility to all users. The verifier will count only permissive policies and report 0 drift, allowing rogue restrictive policies to bypass detection.

#### Finding 5: Specification Divergence in `SCHEMA_VERIFIER_CONTRACT.md` (`AUDIT4-07`, Medium)
- In `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md`, the markdown description table diverges from Section 14 SQL:
  - Table maps Assertion 16 to `approval_worker_assignments`, but SQL checks `operator_reconciliation_records`.
  - Table maps Assertions 18–21 to primary composite keys, but SQL checks action, execution, and generation keys.
  - Table maps Assertion 27 to `gateway_attestation_audit_records`, but SQL checks `operator_reconciliation_records`.
  - Table maps Assertions 36–44 starting with `approval_outbox`, but SQL starts with `gateway_security_config`.

#### Finding 6: Missing `table_type = 'BASE TABLE'` in Category 1 (`AUDIT4-08`, Low)
- Assertions 1–8 query `information_schema.tables WHERE table_schema = 'public' AND table_name = '...'` without asserting `table_type = 'BASE TABLE'`. A view or foreign table with the same name would satisfy the assertion.

---

## 9. Audit F — Concurrency, Lock Hierarchy & Transaction Semantics (`AUDIT4-A06`)

### 9.1 Complete Lock-Acquisition Inventory
We audited lock acquisitions across all six routines:

| Routine | Relation | Lock Mode | Mechanism | Timing / Duration |
|:---|:---|:---:|:---|:---|
| `claim_approval_for_dispatch` | `approval_outbox` | Tuple Exclusive | `SELECT ... FOR UPDATE SKIP LOCKED` | Released on rollback; held to COMMIT on success |
| `claim_approval_for_dispatch` | `approvals` | Tuple Exclusive | `SELECT ... FOR UPDATE NOWAIT` | Released on subxact abort; held to COMMIT on success |
| `claim_approval_for_dispatch` | `approval_worker_assignments` | Tuple Exclusive | `SELECT ... FOR UPDATE NOWAIT` | Held to COMMIT |
| `claim_approval_for_dispatch` | `system_actors` | Tuple Shared | `SELECT ... FOR SHARE NOWAIT` | Held to COMMIT |
| `reconcile_expired_class_c_outbox`| `approvals` | Tuple Exclusive | `SELECT ... FOR UPDATE NOWAIT` | Released on subxact rollback; held to COMMIT |
| `reconcile_expired_class_c_outbox`| `approval_outbox` | Tuple Exclusive | `SELECT ... FOR UPDATE NOWAIT` | Held to COMMIT |
| `assign_worker_to_approval` | `approvals` | Tuple Exclusive | Canonical L2 `FOR UPDATE` | Held to COMMIT |
| `assign_worker_to_approval` | `approval_outbox` | Tuple Exclusive | Canonical L3 `FOR UPDATE` | Held to COMMIT |
| `assign_worker_to_approval` | `approval_worker_assignments`| Tuple Exclusive | Canonical L4 `FOR UPDATE` | Held to COMMIT |
| `ingest_approval_result` | `approvals` | Tuple Exclusive | Canonical L2 `FOR UPDATE` | Held to COMMIT |
| `ingest_approval_result` | `approval_outbox` | Tuple Exclusive | Canonical L3 `FOR UPDATE` | Held to COMMIT |

### 9.2 Relation-Level Locks vs. Tuple Locks
1. All DML statements acquire relation-level `RowShareLock` (mode 2) or `RowExclusiveLock` (mode 3).
2. Modes 2 and 3 do not conflict with each other. Consequently, concurrent DML transactions never block on relation-level locks.
3. Conflicts occur solely at the tuple level.

### 9.3 Concurrency Classification Determination
- **Deadlock Avoidance:** Formally classified as **Static deadlock-risk analysis completed; deadlock freedom not runtime-verified**. Because `claim_approval_for_dispatch` reverses the canonical lock order (locking L3 outbox before L2 approvals), deadlock freedom relies entirely on subtransaction non-blocking abort (`NOWAIT` + `55P03` rollback). Runtime verification under concurrency is required.
- **Queue Progress:** **CONDITIONAL** (contingent upon responsive database connections and absence of persistent unclaimable poison pills).
- **Starvation Freedom:** **UNPROVEN** under V3.4.10 frozen baseline (10-attempt cap bounds latency per call, but head-of-line blocking can persist across invocations).
- **Tenant Fairness:** **UNPROVEN** under V3.4.10 frozen baseline (FIFO queue ordering permits single-tenant domination).

---

## 10. Audit G — Documentation & Contract Consistency (`AUDIT4-A07`)

We audited all documents for historical discrepancies and stale definitions:
1. **`AS RESTRICTIVE`:** Completely purged from `PHASE_2_5_V3_4_10_ARCHITECTURE.md`.
2. **Scheduler Grants:** `reconcile_expired_class_c_outbox` execution is granted strictly to `agentops_scheduler` in all documents.
3. **Index Definitions:** Major contradiction between `CONCURRENCY_ANALYSIS.md` (partial index on `claim_lease_expires_at, status, ...`), `CORRECTED_SQL_CONTRACT.md` (Assertion 26 on `created_at, tenant_id, ...`), and Section 5 DDL (zero index created).
4. **Foreign Key Action:** Contradiction between Section 5 DDL (`ON DELETE RESTRICT`) and Section 14 Assertions 22 & 23 (`ON DELETE CASCADE`).

---

## 11. Audit H — Baseline & Repository Integrity (`AUDIT4-A08`)

1. **Alembic Baseline:** Inspected `migrations/versions/`. Exactly 4 migration files exist. The head migration `881bcb83d7fa_add_preauth_credential_lookup_function.py` specifies:
   - `revision: str = '881bcb83d7fa'`
   - `down_revision = 'f8477d88a64a'`
   Zero new migration files were created. Alembic head is **strictly preserved at `881bcb83d7fa`**.
2. **Application & Test Code Integrity:** Zero files under `app/` or `tests/` have been modified.
3. **Git Repository Status:** The workspace root `c:\\Users\\Bhavani\\Agent Op` is a non-git project directory. Git status commands fail with fatal: not a git repository. Static file tree inspection confirms repository cleanliness.
"""

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\audit4_part3.md', 'w', encoding='utf-8') as f:
    f.write(part3)
print('Wrote audit4_part3.md')

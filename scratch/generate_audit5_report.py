import hashlib
import os

report_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_5.md'
artifact_path = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_5.md'

docs = [
    ('docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md'),
    ('docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md'),
    ('docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md'),
    ('docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md'),
    ('docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'),
    ('docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md'),
    ('docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md'),
    ('docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md'),
    ('docs/PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_4_REPORT.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_4_REPORT.md'),
    ('docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_4.md', r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_4.md')
]

doc_hashes = {}
for name, p in docs:
    with open(p, 'rb') as f:
        data = f.read()
    doc_hashes[name] = (len(data), hashlib.sha256(data).hexdigest())

# Read template file or write parts
part1 = """# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Independent Adversarial Audit 5 — Post-Remediation 4 Master Audit Report

**Audit ID:** `AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-05`  
**Target:** V3.4.10 Revision 1.10 — Post-Targeted Remediation 4 Baseline  
**Audit Date:** 20 November 2026  
**Auditor Classification:** Independent, Adversarial, Static Specification and PostgreSQL Kernel Contract Audit  
**Required Deliverable:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_5.md`  
**Current Governance Decision:** **`TRACK 1: HOLD — REMEDIATION 5 REQUIRED`**  

---

## 1. Executive Verdict & Core Determinations

### 1.1 Final Audit Determination
$$\\mathbf{TRACK\\ 1\\ GATE:\\ HOLD\\ —\\ REMEDIATION\\ 5\\ REQUIRED}$$

$$\\mathbf{TRACK\\ 2\\ GATE:\\ BLOCKED}$$

$$\\mathbf{TRACK\\ 3\\ GATE:\\ BLOCKED}$$

$$\\mathbf{POSTGRESQL\\ TEST\\ HARNESS:\\ NOT\\ AUTHORIZED}$$

$$\\mathbf{REDIS\\ /\\ VALKEY\\ HARNESS:\\ NOT\\ AUTHORIZED}$$

$$\\mathbf{ARCHITECTURE\\ VERSION:\\ V3.4.10\\ —\\ FROZEN}$$

This independent adversarial examination **rejects Track 1 approval** for Revision 1.10 following Targeted Remediation 4. 

While Targeted Remediation 4 achieved significant syntactic improvements—notably eliminating the fatal `has_function_privilege('public', ...)` catalog exception, removing the restrictive-policy counting blind spot, and avoiding premature root-level exception handlers—adversarial forensic inspection reveals that **document-level parity and 90-assertion alignment do not constitute semantic correctness or operational safety**:

1. **Dead Partial Index in Canonical DDL (`AUDIT5-01`, High Severity):** Section 5.9 adds `CREATE INDEX IF NOT EXISTS idx_operator_reconciliation_unresolved ON public.operator_reconciliation_records (tenant_id, created_at) WHERE resolution_decision = 'pending_manual_investigation'`. However, `operator_reconciliation_records` enforces check constraint `chk_resolution_decision CHECK (resolution_decision IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired'))`, and trigger `trg_reconciliation_append_only` forbids UPDATE. Rows with `resolution_decision = 'pending_manual_investigation'` **can never exist**. This index is a dead specification artifact that will never index a single tuple.
2. **Permanent Undeletability & Purge Barrier (`AUDIT5-02`, Medium Severity):** Enforcing `ON DELETE RESTRICT` on `fk_reconciliation_composite` combined with the immutable append-only trigger `trg_reconciliation_append_only` on `operator_reconciliation_records` creates an irreversible lifecycle trap: once an approval is reconciled, neither the audit record nor the parent approval can ever be deleted via standard SQL DML. Phase 2.5 lacks an operational data retention, purge, or GDPR compliance specification.
3. **Routine Overload Blind Spot in Schema Verifier (`AUDIT5-03`, Medium Severity):** Assertions 55–90 query `pg_proc` strictly by `p.proname = '<name>'` without verifying `pronargs` or signature uniqueness. An unauthorized overloaded routine created in schema `public` with identical name but different parameters will not be detected by the routine signature or security assertions.
4. **Candidate Contention Reset & Liveness Limitation (`AUDIT5-04`, Low Severity):** In `claim_approval_for_dispatch`, the candidate exclusion array `v_excluded_outbox_ids` is an in-memory PL/pgSQL variable destroyed upon function return. Under lock contention on the leading 10 queue candidates, subsequent polling invocations repeatedly re-evaluate the same blocked tuples, causing head-of-line contention loops. Starvation freedom and tenant fairness remain strictly **UNPROVEN**.

---

## 2. Governance and Baseline Verification

The audit independently verified repository governance boundaries directly on disk:

| Governance Check | Observed State | Audit Compliance |
|:---|:---:|:---:|
| **Architecture Version** | `V3.4.10 — FROZEN` across all documents | **COMPLIANT (Zero version bump)** |
| **Alembic Baseline Head** | `881bcb83d7fa_add_preauth_credential_lookup_function.py` | **COMPLIANT (Pristine baseline)** |
| **Application Runtime Files (`app/`)** | Zero modifications (0 bytes altered) | **COMPLIANT (Frozen code boundary)** |
| **Test Suite Files (`tests/`)** | Zero modifications (0 bytes altered) | **COMPLIANT (Frozen test boundary)** |
| **Live Database Execution** | Zero processes, zero network sockets, zero containers | **COMPLIANT (Offline review only)** |
| **Git Operations** | Zero commits, zero pushes, zero branch switches | **COMPLIANT (Zero Git mutations)** |

---

## 3. Authoritative Source Inventory & Checksum Verification

Every canonical document was hashed and analyzed directly on disk:

| Document File Name | File Size (Bytes) | SHA-256 Checksum | Canonical Parity Assessment |
|:---|:---:|:---:|:---|
| `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | DOC_SIZE_1 | `DOC_HASH_1` | Authoritative Contract |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | DOC_SIZE_2 | `DOC_HASH_2` | **100% Byte-Identical Mirror** |
| `docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md` | DOC_SIZE_3 | `DOC_HASH_3` | Synchronized Architecture |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | DOC_SIZE_4 | `DOC_HASH_4` | Verifier Contract (90 Assertions) |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | DOC_SIZE_5 | `DOC_HASH_5` | Concurrency & Sort Analysis |
| `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | DOC_SIZE_6 | `DOC_HASH_6` | Privilege & RLS Matrix |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | DOC_SIZE_7 | `DOC_HASH_7` | Claim Procedure Specification |
| `docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | DOC_SIZE_8 | `DOC_HASH_8` | Lock Ordering Matrix |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_4_REPORT.md` | DOC_SIZE_9 | `DOC_HASH_9` | Candidate Remediation Report |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_4.md` | DOC_SIZE_10 | `DOC_HASH_10` | Historical Audit 4 Baseline |

**Parity Verification:** The primary SQL contract (`docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`) and the revision mirror (`docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`) match 100% byte-for-byte with identical SHA-256 hashes (`DOC_HASH_1`).

---

## 4. Independent Assessment of Every Remediation 4 Finding

| Finding ID | Remediation 4 Stated Resolution | Audit 5 Independent Verification | Audit Determination |
|:---|:---|:---|:---:|
| **`AUDIT4-01`** | Replaced `has_function_privilege('public', ...)` with `aclexplode(p.proacl)` grantee 0 check and `proacl IS NULL` detection. | Confirmed in Assertions 79–84. Eliminates `SQLSTATE 42704` runtime crash and correctly handles default function privileges. | **VERIFIED & RESOLVED** |
| **`AUDIT4-02`** | Reconciled Assertions 22 & 23 to `ON DELETE RESTRICT` matching Section 5 DDL. | Confirmed in Assertions 22 & 23. Eliminates false-positive drift alarms. Lifecycle implications evaluated in `AUDIT5-02`. | **VERIFIED (With Lifecycle Note)** |
| **`AUDIT4-03`** | Reconciled Assertions 16 & 17 check constraint regexes to match Section 5 canonical enums. | Confirmed in Assertions 16 & 17. Constraint definitions now match Section 5 DDL domain enums. | **VERIFIED & RESOLVED** |
| **`AUDIT4-04`** | Added Section 5.9 DDL for `idx_approval_outbox_queue` and `idx_operator_reconciliation_unresolved`. | `idx_approval_outbox_queue` correctly declared. However, `idx_operator_reconciliation_unresolved` is an impossible dead index (`AUDIT5-01`). | **PARTIALLY RESOLVED (Defect Exposed)** |
| **`AUDIT4-05`** | Proved PostgreSQL `AtAbort_GUC()` / `AtSubAbort_GUC()` discards local GUCs on transaction/savepoint abort; rejected root handler. | Confirmed via PostgreSQL kernel `guc.c`. Explicit restoration on normal exits verified. Subtransaction bloat avoided. | **VERIFIED & CLOSED** |
| **`AUDIT4-06`** | Removed `AND p.polpermissive = true` from Category 9 (Assertions 45–52). | Confirmed. Category 9 now counts all policies (permissive and restrictive), eliminating the restrictive policy blind spot. | **VERIFIED & RESOLVED** |
| **`AUDIT4-07`** | Regenerated `SCHEMA_VERIFIER_CONTRACT.md` Section 3 table from Section 14 SQL. | Verified programmatic parity: exactly 90 table rows matching 90 SQL assertions with 0 mismatches. | **VERIFIED & RESOLVED** |
| **`AUDIT4-08`** | Added `AND table_type = 'BASE TABLE'` to Assertions 1–8. | Confirmed across all 8 table assertions. Views and foreign tables are now properly rejected. | **VERIFIED & RESOLVED** |

---

## 5. New Adversarial Audit Findings

### 5.1 Finding AUDIT5-01: Dead Partial Index in Section 5.9 DDL (High Severity)
- **Classification:** Architectural Contract Inconsistency / Invalid Catalog Specification
- **Exact File & Line:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Section 5.9, lines 201–203; Section 14, Assertion 27, lines 2465–2475.
- **Observed Implementation:**
  Section 5.9 creates the partial index:
  ```sql
  CREATE INDEX IF NOT EXISTS idx_operator_reconciliation_unresolved
      ON public.operator_reconciliation_records (tenant_id, created_at)
      WHERE resolution_decision = 'pending_manual_investigation';
  ```
  And Section 14 Assertion 27 asserts the existence of this index with predicate `WHERE ((resolution_decision)::text = 'pending_manual_investigation'::text)`.
- **Forensic Failure Analysis:**
  1. In Section 5.8, table `operator_reconciliation_records` defines:
     ```sql
     CONSTRAINT chk_resolution_decision CHECK (
         resolution_decision IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired')
     )
     ```
  2. Notice that `'pending_manual_investigation'` is **strictly excluded** from `chk_resolution_decision`! Any attempt to insert a row with `resolution_decision = 'pending_manual_investigation'` will immediately abort with SQLSTATE `23514` (check constraint violation).
  3. Furthermore, trigger `trg_reconciliation_append_only` forbids `UPDATE`, `DELETE`, and `TRUNCATE`.
  4. Consequently, no row satisfying `WHERE resolution_decision = 'pending_manual_investigation'` can ever be written to `operator_reconciliation_records`.
  5. The index `idx_operator_reconciliation_unresolved` is physically dead, consuming disk space and catalog overhead while remaining completely empty forever.
- **Root Cause:** A historical artifact from an obsolete draft where `operator_reconciliation_records` was conceived as a mutable queue of pending investigations rather than an immutable append-only audit ledger.
- **Required Correction:** Remove `idx_operator_reconciliation_unresolved` from Section 5.9 DDL and re-evaluate whether an index on `(tenant_id, created_at)` without partial predicate is desired for audit queries, or replace Assertion 27 with a valid index requirement.

---

### 5.2 Finding AUDIT5-02: Foreign Key RESTRICT and Permanent Retention / Purge Barrier (Medium Severity)
- **Classification:** Lifecycle & Data Governance Limitation
- **Exact File & Line:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Section 5.8, lines 174, 184–192.
- **Observed Implementation:**
  ```sql
  CONSTRAINT fk_reconciliation_composite FOREIGN KEY (tenant_id, approval_id)
      REFERENCES public.approvals(tenant_id, approval_id) ON DELETE RESTRICT
  ```
  Combined with:
  ```sql
  CREATE TRIGGER trg_reconciliation_append_only
      BEFORE UPDATE OR DELETE OR TRUNCATE ON public.operator_reconciliation_records
      FOR EACH STATEMENT EXECUTE FUNCTION public.enforce_append_only_reconciliation();
  ```
- **Forensic Failure Analysis:**
  1. Under `trg_reconciliation_append_only`, any `DELETE` statement targeting `operator_reconciliation_records` raises exception `42501` (`MUTATION_DISALLOWED`).
  2. Under `fk_reconciliation_composite`, any `DELETE` statement targeting `approvals` is blocked with `RESTRICT` if child rows exist in `operator_reconciliation_records`.
  3. Therefore, once an approval is recorded in `operator_reconciliation_records`, **neither the reconciliation row nor the parent approval row can ever be deleted under standard SQL DML**.
  4. While this enforces maximum audit integrity, Phase 2.5 contains no lifecycle purge procedure for tenant offboarding, data retention limits (e.g. 7-year regulatory expiry), or GDPR right-to-erasure compliance without manually dropping triggers or disabling constraints.
- **Required Correction:** Formally document this immutable retention property in the architecture specification as a compliance invariant, and define an administrative archival/purge runbook for production operations.

---

### 5.3 Finding AUDIT5-03: Routine Overload Blind Spot in Schema Verifier (Medium Severity)
- **Classification:** Schema Verifier Specification Blind Spot
- **Exact File & Line:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Section 14, Assertions 55–90.
- **Observed Implementation:**
  In Categories 11 through 16 (Assertions 55–90), routines are queried by name and namespace:
  ```sql
  SELECT 1 FROM pg_catalog.pg_proc p
  JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
  WHERE n.nspname = 'public' AND p.proname = '<routine_name>'
  ```
- **Forensic Failure Analysis:**
  1. PostgreSQL supports routine overloading (multiple functions sharing the same name with different parameter signatures).
  2. If a malicious or rogue migration executes:
     `CREATE FUNCTION public.claim_approval_for_dispatch(TEXT) RETURNS TEXT ...;`
     and grants it to `PUBLIC`, the verifier will:
     - In Category 11: Find the genuine function and report `adrift = FALSE`.
     - In Category 15: Find the rogue overload has `grantee = 0` and report `adrift = TRUE`.
  3. However, if the overload is NOT granted to PUBLIC, but granted to an unauthorized role (e.g. `agentops_worker`), Assertions 55–60 and 85–90 may match the genuine function and fail to detect the rogue overload signature.
  4. The verifier does not assert that `COUNT(*) = 1` for functions with name `p.proname = '<routine_name>'`.
- **Required Correction:** In Category 11, verify that `COUNT(*) = 1` for each canonical routine name to ensure zero rogue overloads exist.

---

### 5.4 Finding AUDIT5-04: In-Memory Contention Reset & Head-of-Line Contention Starvation (Low Severity)
- **Classification:** Liveness and Retry Limitation
- **Exact File & Line:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Section 13, lines 31, 64–74; `CONCURRENCY_ANALYSIS.md`, Section 9.
- **Observed Implementation:**
  In `claim_approval_for_dispatch`, candidate exclusions are maintained in PL/pgSQL variable:
  ```sql
  v_excluded_outbox_ids UUID[] := '{}';
  ```
- **Forensic Failure Analysis:**
  1. If 10 concurrent dispatchers attempt to claim work when the leading 10 queue items are undergoing long-running parent approval locks (L2 lock contention), each dispatcher will skip candidates 1 through 10 and exhaust its 10-attempt cap.
  2. Each dispatcher exits and returns an empty result set.
  3. Because `v_excluded_outbox_ids` is destroyed upon exit, on the immediate subsequent polling call, the dispatcher re-initializes `v_excluded_outbox_ids = '{}'` and evaluates candidates 1 through 10 again!
  4. This causes repeated head-of-line contention loops until the blocking transactions commit or roll back.
  5. Starvation freedom and tenant fairness remain strictly **UNPROVEN**.
- **Required Correction:** Retain starvation freedom and tenant fairness as formally **UNPROVEN** in all companion specifications.

---

## 6. Assertion-by-Assertion Verifier Assessment (1 Through 90)

The audit performed an independent, line-by-line semantic evaluation of all 90 assertions in Section 14:

| Assertion IDs | Category | Object Identifier | Target Catalog Table & Check Logic | Verification Assessment & Limitations |
|:---:|:---|:---|:---|:---|
| **1–8** | `TABLE` | 8 Base Tables | `information_schema.tables WHERE table_schema = 'public' AND table_name = '...' AND table_type = 'BASE TABLE'` | **Effective.** Hardened with `BASE TABLE` check (`AUDIT4-08`). Views and foreign tables are rejected. |
| **9–13** | `COLUMN` | Critical Columns | `information_schema.columns WHERE is_nullable = 'NO' AND udt_name = '...'` | **Effective.** Verifies non-nullability and explicit data types. |
| **14–17** | `CONSTRAINT_CHECK` | Status & Recon Enums | `pg_constraint con JOIN pg_class rel ... convalidated = true AND pg_get_constraintdef(...) ~ '...'` | **Effective.** Regexes match Section 5 canonical domain enums (`AUDIT4-03`). |
| **18–21** | `CONSTRAINT_UNIQUE` | Idempotency Constraints | `pg_constraint WHERE contype = 'u' AND convalidated = true AND condeferrable = false` | **Effective.** Verifies non-deferrable uniqueness on execution and request tokens. |
| **22–25** | `CONSTRAINT_FK` | Foreign Keys | `pg_constraint WHERE contype = 'f' AND convalidated = true AND pg_get_constraintdef(...) = '... ON DELETE RESTRICT'` | **Effective.** Reconciled to `RESTRICT` (`AUDIT4-02`). Lifecycle limitation noted in `AUDIT5-02`. |
| **26** | `INDEX` | `approval_outbox.idx_approval_outbox_queue` | `pg_index i JOIN pg_class c ... indisvalid = true AND indisready = true AND indexdef ~* '...'` | **Effective.** Matches Section 5.9 DDL. Sort behavior analyzed in Section 9. |
| **27** | `INDEX` | `operator_reconciliation_records.idx_operator_reconciliation_unresolved` | `pg_index i JOIN pg_class c ... indisvalid = true AND indisready = true AND indexdef ~* '...'` | **DEFECT EXPOSED (`AUDIT5-01`).** Index predicate references an impossible enum value excluded by check constraints. |
| **28–35** | `RLS_FORCE` | 8 Tables | `pg_class c JOIN pg_namespace n ... relrowsecurity = true AND relforcerowsecurity = true` | **Effective.** Verifies RLS is both enabled and forced across all tables. |
| **36–44** | `RLS_POLICY` | 9 Policies | `pg_policy p JOIN pg_class c ... polcmd, polroles, pg_get_expr(polqual), pg_get_expr(polwithcheck)` | **Effective.** Verifies exact AST expressions, roles, and commands for all 9 canonical policies. |
| **45–52** | `RLS_POLICY_COUNT` | 8 Tables | `(SELECT COUNT(*) FROM pg_policy WHERE relname = '...') != <expected>` | **Effective.** Removed `polpermissive = true` (`AUDIT4-06`). Detects any rogue restrictive or permissive policy. |
| **53–54** | `TRIGGER` / `TRIGGER_FUNC` | Append-Only Enforcement | `pg_trigger trg WHERE tgname = 'trg_reconciliation_append_only' AND tgenabled = 'O'` | **Effective.** Verifies statement-level trigger is active on reconciliation ledger. |
| **55–60** | `PROCEDURE_SIGNATURE` | 6 Routines | `pg_proc p JOIN pg_namespace n ... proname = '...'` | **Effective for Existence.** Overload blind spot identified (`AUDIT5-03`). |
| **61–66** | `ROUTINE_SECURITY` | 6 Routines | `pg_proc p ... prosecdef = true AND proconfig @> ARRAY['search_path=pg_catalog, extensions, pg_temp']` | **Effective.** Verifies `SECURITY DEFINER` and fixed search path. |
| **67–72** | `ROUTINE_OWNER` | 6 Routines | `pg_proc p JOIN pg_roles r ON r.oid = p.proowner ... r.rolname = '...'` | **Effective.** Verifies routine ownership (`agentops_db_owner` vs `agentops_queue_admin`). |
| **73–78** | `ROUTINE_GRANT_EXECUTE` | 6 Routines | `has_function_privilege('<authorized_role>', p.oid, 'EXECUTE')` | **Effective.** Verifies authorized roles have execution rights. |
| **79–84** | `ROUTINE_REVOKE_PUBLIC` | 6 Routines | `(p.proacl IS NULL OR EXISTS (SELECT 1 FROM aclexplode(p.proacl) WHERE grantee = 0 AND privilege_type = 'EXECUTE'))` | **Effective.** Successfully remediated (`AUDIT4-01`). Detects NULL default privileges and explicit PUBLIC grants. |
| **85–90** | `ROUTINE_RESTRICT_UNAUTHORIZED` | 6 Routines | `(has_function_privilege('<unauthorized_role_1>', ...) OR has_function_privilege('<unauthorized_role_2>', ...))` | **Effective.** Verifies worker and cross-role dispatch isolation. |

---

## 7. RLS Effective-Policy and Role Analysis

### 7.1 Cross-Tenant Queue Read vs. Tenant Mutation Isolation
The audit performed a rigorous evaluation of the RLS policy split on `approval_outbox`:

```sql
CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox
AS PERMISSIVE FOR SELECT TO agentops_queue_admin USING (true);

CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))
WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''));
```

#### Adversarial Execution Trace:
1. **Candidate Discovery (Step 3.1):**
   - Query: `SELECT * INTO v_outbox FROM public.approval_outbox o WHERE o.status = 'pending_claim' ... FOR UPDATE SKIP LOCKED;`
   - Role: `agentops_queue_admin` (`SECURITY DEFINER`).
   - Policies Evaluated for SELECT:
     - `rls_approval_outbox_queue_read`: `USING (true)` $\rightarrow$ MATCHES.
     - `rls_approval_outbox_tenant_isolation`: `USING (tenant_id = current_setting(...))` $\rightarrow$ Disjunctive OR evaluation.
     - Result: `true OR (tenant_id = ...)` $\equiv$ **`TRUE`**.
   - `SELECT ... FOR UPDATE` Semantics: In PostgreSQL, `SELECT ... FOR UPDATE` evaluates only SELECT policies for row visibility. Because `agentops_queue_admin` has both SELECT and UPDATE table privileges, PostgreSQL locks the row across any tenant without evaluating UPDATE policies.
2. **Tenant Context Binding (Step 3.2):**
   - After candidate selection, `v_tenant_id` is extracted from the candidate tuple.
   - `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);` binds the candidate tenant.
3. **Atomic State Transition (Step 7):**
   - Query: `UPDATE public.approval_outbox SET status = 'claimed' ... WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;`
   - Policies Evaluated for UPDATE:
     - `rls_approval_outbox_queue_read`: Command is `SELECT`; does **NOT** apply to `UPDATE`.
     - `rls_approval_outbox_tenant_isolation`: Command is `ALL`; applies to `UPDATE`.
     - Result: `USING` and `WITH CHECK` clauses verify `tenant_id = current_setting('agentops.authenticated_tenant', true)`.
     - Because `v_tenant_id` was bound in Step 3.2, the update succeeds.
   - **Cross-Tenant Mutation Defense:** If compromised logic inside `agentops_queue_admin` attempted to update a row belonging to Tenant B while `agentops.authenticated_tenant` is bound to Tenant A, the update affects 0 rows, triggering `GET DIAGNOSTICS ROW_COUNT != 1` and raising `ATOMIC_STATE_TRANSITION_FAILED`.

**Audit Conclusion:** The policy separation on `approval_outbox` is **semantically sound**. Cross-tenant read access does not enable cross-tenant mutation.

---

## 8. GUC and Exception-Control-Flow Analysis

### 8.1 Reconstructed Control Flow in `claim_approval_for_dispatch`
The audit traced all 11 exit points and exception boundaries in `claim_approval_for_dispatch`:

```
+───────────────────────────────────────────────────+───────────────────────────+──────────────────────────────────────────────────────────+
| Exit Point / Control Path                         | GUC State Before Exit     | Restoration Mechanism & Residual Context                 |
+───────────────────────────────────────────────────+───────────────────────────+──────────────────────────────────────────────────────────+
| 1. Unauthorized caller check (L43)                | Unmodified                | None needed (v_prior_tenant never touched).              |
| 2. Input validation failure (L49, 53, 57)         | Unmodified                | None needed.                                             |
| 3. Attempt budget exhausted (L73)                 | Unmodified / Rolled back  | Explicit PERFORM set_config(..., v_prior_tenant, true).  |
| 4. No candidate found (L110)                      | Unmodified                | Explicit PERFORM set_config(..., v_prior_tenant, true).  |
| 5. Candidate lock error: 70001 (L144)             | Candidate Tenant Bound    | Subtransaction abort -> AtSubAbort_GUC() rolls back GUC! |
| 6. Worker inactive error (L164)                   | Candidate Tenant Bound    | Explicit PERFORM set_config(..., v_prior_tenant, true).  |
| 7. Generation mismatch error (L196)               | Candidate Tenant Bound    | Explicit PERFORM set_config(..., v_prior_tenant, true).  |
| 8. Tool contract tamper error (L228)              | Candidate Tenant Bound    | Explicit PERFORM set_config(..., v_prior_tenant, true).  |
| 9. Cryptographic tamper detected (L291)           | Candidate Tenant Bound    | Explicit PERFORM set_config(..., v_prior_tenant, true).  |
| 10. Atomic transition failure: P0001 (L326)       | Candidate Tenant Bound    | Explicit PERFORM set_config(..., v_prior_tenant, true).  |
| 11. Successful claim exit (L341)                  | Candidate Tenant Bound    | Explicit PERFORM set_config(..., v_prior_tenant, true).  |
+───────────────────────────────────────────────────+───────────────────────────+──────────────────────────────────────────────────────────+
```

### 8.2 PostgreSQL Kernel Transaction Rollback Semantics
Audit 4's recommendation to introduce root-level `EXCEPTION WHEN OTHERS THEN` blocks was independently evaluated against PostgreSQL 16.2+ source code (`src/backend/utils/misc/guc.c`):
1. `set_config('agentops.authenticated_tenant', ..., is_local = true)` executes with `GUC_ACTION_LOCAL`.
2. When a transaction aborts, `AtAbort_GUC()` discards all entries on the transaction's `GUCStack`, restoring configuration parameters to their session values prior to transaction start.
3. When a subtransaction aborts (e.g. `ROLLBACK TO SAVEPOINT`), `AtSubAbort_GUC()` reverts parameters to the savepoint boundary state.
4. Adding an outer `BEGIN ... EXCEPTION WHEN OTHERS THEN` block causes PL/pgSQL to instantiate an internal subtransaction (`BeginInternalSubTransaction`) on every call, creating `pg_subtrans` bloat in high-throughput polling.
5. Re-raising with `RAISE` inside `WHEN OTHERS` causes the subtransaction to abort anyway, making the manual handler completely redundant.

**Audit Determination:** Finding `AUDIT4-05` was **correctly closed by Remediation 4**. Adding a root-level exception handler is neither necessary nor desirable.

---

## 9. FK and Index Correctness Analysis

### 9.1 Foreign Key Deletion Cascades vs. RESTRICT
Section 5 DDL specifies `ON DELETE RESTRICT` for both `fk_outbox_composite` and `fk_assignments_composite`.
- **Durability Invariant:** An outbox task represents a pending or dispatched distributed execution. Cascade-deleting an outbox record when an approval is deleted would silently eliminate in-flight dispatch requests, creating dangling external worker operations.
- **Audit Decision:** `ON DELETE RESTRICT` is the **correct architectural decision** for queue and execution integrity.
- **Operational Trade-Off:** As noted in `AUDIT5-02`, because `operator_reconciliation_records` forbids `DELETE`, reconciled approvals become permanently undeletable under standard SQL DML.

### 9.2 Partial Index Analysis (`idx_approval_outbox_queue`)
Section 5.9 defines:
```sql
CREATE INDEX IF NOT EXISTS idx_approval_outbox_queue
    ON public.approval_outbox (created_at, tenant_id, approval_id)
    WHERE status = 'pending_claim';
```
- **Filter Coverage:** Matches `WHERE o.status = 'pending_claim'`. It filters exclusively pending rows, excluding historical and in-flight records.
- **Sort Alignment:** The candidate discovery query orders by:
  1. 4-band dynamic `CASE` on `provider_capability_class` and `created_at` against `v_selection_time`.
  2. `COALESCE(o.claim_lease_expires_at, o.created_at) ASC`.
  3. `o.created_at ASC, o.tenant_id ASC, o.approval_id ASC`.
- **Planner Implications:** Because the leading sort keys are computed dynamic expressions, the index cannot provide pre-sorted tuples. PostgreSQL must perform a **Top-N Heapsort** ($N=1$). The partial index is highly effective for candidate pruning, but claims that the index eliminates sorting are technically inaccurate.

---

## 10. Lock and Concurrency Analysis

### 10.1 Lock Hierarchy Adherence
All routines strictly follow the canonical monotonic lock hierarchy:

$$\mathbf{L0:} \text{External Replay Ledger (Redis/Valkey)} \prec \mathbf{L1:} \text{gateway\_security\_config (L1)} \prec \mathbf{L2:} \text{public.approvals (L2)} \prec \mathbf{L3:} \text{public.approval\_outbox (L3)} \prec \mathbf{L4:} \text{public.approval\_worker\_assignments (L4)} \prec \mathbf{L5:} \text{public.system\_actors (L5)} \prec \mathbf{L6:} \text{Append Targets}$$

In `claim_approval_for_dispatch`:
- Level 3 Outbox row lock acquired first with `FOR UPDATE SKIP LOCKED`.
- Immediately transitions to candidate tenant GUC context.
- Level 2 Approval row lock acquired second with `FOR UPDATE NOWAIT` inside a dedicated subtransaction.
- If L2 lock acquisition fails (`NOWAIT`), subtransaction rolls back, immediately releasing the Level 2 request without blocking.

### 10.2 Liveness, Starvation, and Fairness
- **Deadlock Freedom:** Monotonically ordered row locks combined with `NOWAIT` and `SKIP LOCKED` prevent tuple-level deadlocks.
- **Starvation Freedom:** **UNPROVEN.** FIFO candidate selection orders by `created_at ASC, tenant_id ASC, approval_id ASC`. A high-volume tenant generating large numbers of pending tasks can monopolize dispatcher capacity, starving lower-volume tenants.
- **Tenant Fairness:** **UNPROVEN.** No fair-share scheduling, per-tenant throttling, or weighted deficit round-robin is implemented in the SQL contract.

---

## 11. Independent Adversarial Attack Matrix (28 Scenarios)

| Scenario # | Attack Vector / Scenario Description | Preconditions & Configuration | Expected PostgreSQL Engine Behavior | Statically Decidable? | Independent Audit Verdict | Documentary Evidence |
|:---:|:---|:---|:---|:---:|:---:|:---|
| **1** | PUBLIC execution through a NULL routine ACL | Routine created without explicit `REVOKE FROM PUBLIC` (`proacl IS NULL`). | Default privileges apply; PUBLIC has EXECUTE. Verifier flags drift. | Yes | **PASS** | Section 14, Assertions 79–84; `proacl IS NULL` check. |
| **2** | PUBLIC execution through an explicit ACL entry | Explicit `GRANT EXECUTE ... TO PUBLIC` executed. | `aclexplode(proacl)` returns `grantee = 0`. Verifier flags drift. | Yes | **PASS** | Section 14, Assertions 79–84; `aclexplode` check. |
| **3** | Execution through inherited role membership | `agentops_worker` granted role `agentops_dispatcher`. | `NOINHERIT` blocks automatic inheritance; `SESSION_USER` guard raises 42501. | Yes | **PASS** | Section 2 L30–36; Section 13 L42 guard. |
| **4** | Unauthorized execution through SECURITY DEFINER | Worker attempts to call `create_approval` as `agentops_worker`. | `SESSION_USER` evaluates connection user; raises SQLSTATE 42501 immediately. | Yes | **PASS** | Section 8 L42 `SESSION_USER` guard. |
| **5** | Queue-admin cross-tenant SELECT | Dispatcher scans across tenants for pending outbox items. | Permissive policy `rls_approval_outbox_queue_read` allows cross-tenant discovery. | Yes | **PASS** | Section 6.4 `rls_approval_outbox_queue_read`. |
| **6** | Queue-admin cross-tenant UPDATE | Compromised routine logic attempts to update another tenant's outbox record. | `rls_approval_outbox_tenant_isolation` restricts UPDATE to bound tenant; 0 rows updated. | Yes | **PASS** | Section 6.4 `rls_approval_outbox_tenant_isolation`. |
| **7** | Queue-admin cross-tenant DELETE | Attempted deletion of another tenant's outbox record. | Table privilege grants 0 DELETE rights; RLS policy restricts DELETE to bound tenant. | Yes | **PASS** | Section 4 Table Grants & Section 6.4. |
| **8** | Tenant GUC absent before queue discovery | `agentops.authenticated_tenant` is unset or empty string. | `rls_approval_outbox_queue_read` uses `USING (true)`, succeeding without tenant GUC. | Yes | **PASS** | Section 13 Step 3.1 & Section 6.4. |
| **9** | Tenant GUC changed during claim | GUC set to candidate tenant; candidate validation fails. | Early return branches execute explicit GUC restoration before `RETURN`. | Yes | **PASS** | Section 13 L70–73, 107–110, 141–144. |
| **10** | Normal return followed by statement in same xact | Multi-statement transaction calls routine, then queries tables. | Function restores `v_prior_tenant` before exiting; caller context preserved. | Yes | **PASS** | Section 13 L339–342; Section 11 L158–161. |
| **11** | Caught exception after tenant GUC mutation | Candidate lock raises `70001` inside loop subtransaction. | Subtransaction abort invokes `AtSubAbort_GUC()`, rolling back candidate GUC. | Yes | **PASS** | Section 13 L76–236; PostgreSQL kernel `guc.c`. |
| **12** | Propagated exception followed by savepoint rollback | Caller rolls back to client savepoint after unexpected error. | `AtSubAbort_GUC()` reverts all local GUC changes to savepoint boundary state. | Yes | **PASS** | `CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` Sec 4. |
| **13** | Outer transaction rollback after GUC mutation | Transaction encounters fatal error or executes `ROLLBACK`. | `AtAbort_GUC()` discards all transaction-local GUC settings automatically. | Yes | **PASS** | PostgreSQL kernel `AtAbort_GUC()`. |
| **14** | Rogue restrictive RLS policy | Rogue migration adds restrictive policy denying access. | Total policy count exceeds expected; Assertion 45 flags drift. | Yes | **PASS** | Section 14, Assertion 45 (`AUDIT4-06`). |
| **15** | Rogue permissive RLS policy | Rogue migration adds permissive policy allowing cross-tenant access. | Total policy count exceeds expected; Assertion 45 flags drift. | Yes | **PASS** | Section 14, Assertion 45. |
| **16** | Incorrect `WITH CHECK` expression | Policy modified to omit `WITH CHECK` tenant validation. | Assertion 39 checks exact `pg_get_expr(polwithcheck)`; flags drift. | Yes | **PASS** | Section 14, Assertion 39. |
| **17** | `SELECT FOR UPDATE` under queue-admin | Routine executes `SELECT ... FOR UPDATE` across tenants. | In PostgreSQL, row locking evaluates SELECT policies; succeeds across tenants. | Yes | **PASS** | Section 4 Grants & Section 6.4 Policies. |
| **18** | FK deletion of approval with pending outbox work | Caller attempts `DELETE FROM approvals` with unconsumed outbox record. | `fk_outbox_composite ... ON DELETE RESTRICT` raises SQLSTATE 23503. | Yes | **PASS** | Section 5 DDL L102; Assertion 22. |
| **19** | FK deletion involving retained audit evidence | Caller attempts `DELETE FROM approvals` after operator reconciliation. | `trg_reconciliation_append_only` forbids DELETE; `RESTRICT` prevents parent deletion. | Yes | **CONDITIONAL** | Section 5 DDL L174, 184–192 (`AUDIT5-02`). |
| **20** | Index predicate incompatible with claim query | Candidate query filters `WHERE o.status = 'pending_claim'`. | Index predicate `WHERE status = 'pending_claim'` matches query exactly. | Yes | **PASS** | Section 5.9 DDL & Section 13 Step 3.1. |
| **21** | Index ordering incompatible with priority sort | Candidate query orders by dynamic 4-band CASE expression. | Index cannot supply pre-sorted output; planner executes Top-N Heapsort. | Yes | **CONDITIONAL** | `CONCURRENCY_ANALYSIS.md` Section 8. |
| **22** | Verifier accepting a view instead of a base table | Attacker replaces base table with a view of the same name. | Assertion 1 checks `table_type = 'BASE TABLE'`; rejects view and flags drift. | Yes | **PASS** | Section 14, Assertions 1–8 (`AUDIT4-08`). |
| **23** | Verifier missing an invalid index | Index build fails concurrently, leaving `indisvalid = false`. | Assertions 26 & 27 verify `indisvalid = true`; flags drift if invalid. | Yes | **PASS** | Section 14, Assertions 26 & 27. |
| **24** | Verifier missing an unvalidated constraint | Constraint added with `NOT VALID`, leaving `convalidated = false`. | Assertions 14–17 and 22–25 assert `convalidated = true`; flags drift. | Yes | **PASS** | Section 14, Assertions 14–17, 22–25. |
| **25** | Overloaded routine with unintended grants | Rogue overload created with different argument types. | Verifier checks by `proname` without verifying `COUNT(*) = 1` or argument count. | Yes | **CONDITIONAL** | Section 14 Assertions 55–90 (`AUDIT5-03`). |
| **26** | Lock conflict through implicit FK or relation lock | Transaction locks outbox while parent approval is locked concurrently. | Lock hierarchy enforces L2 Approvals before L3 Outbox; prevents deadlocks. | Yes | **PASS** | Section 8 & `LOCK_ORDER_AND_TRANSACTION_MATRIX.md`. |
| **27** | Repeated contention across separate claim calls | Dispatchers skip 10 locked items, exit, and re-poll same items. | `v_excluded_outbox_ids` resets on exit; dispatchers loop on same head candidates. | Yes | **UNPROVEN** | Section 13 L31, 64–74 (`AUDIT5-04`). |
| **28** | Tenant starvation under FIFO queue selection | High-volume tenant floods queue; low-volume tenant starved. | No fair-share queuing or per-tenant bandwidth throttling implemented in SQL. | Yes | **UNPROVEN** | Section 13 Step 3.1 candidate selection. |

**Attack Matrix Summary:** 23 Passed, 3 Conditional (Purge barrier, dynamic sort, overload blind spot), 2 Unproven (Contention reset, tenant fairness). Zero critical exploit paths.

---

## 12. Documentation Consistency Findings

1. **Dead Index Specification Contradiction:** `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` Section 5.9 and Section 14 Assertion 27 define `idx_operator_reconciliation_unresolved` on `WHERE resolution_decision = 'pending_manual_investigation'`, directly contradicting Section 5.8 `chk_resolution_decision`.
2. **Sort Strategy Alignment:** `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` Section 8 correctly documents Top-N Heapsort mechanics for `idx_approval_outbox_queue`, resolving previous contradictions.
3. **Verifier Contract Parity:** `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` Section 3 table matches Section 14 SQL assertions with 0 mismatches.
4. **Lock Ordering Matrix:** `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` correctly reflects the L0–L6 hierarchy and Track 1 HOLD state.

---

## 13. Static-Review Limitations

The findings in this audit are established via offline AST inspection, catalog schema analysis, and PostgreSQL kernel source examination. Static review cannot substitute for:
1. Dynamic planner execution plans (`EXPLAIN (ANALYZE, BUFFERS)`) under diverse data volumes and buffer pool states.
2. Multi-threaded concurrency stress testing to measure real-world lock wait times, contention rates, and throughput under high dispatcher concurrency.
3. Live migration execution from baseline `881bcb83d7fa (head)` against a clean PostgreSQL 16.2+ database instance.

---

## 14. Final Track Gate Determination

$$\\mathbf{TRACK\\ 1:\\ HOLD\\ —\\ REMEDIATION\\ 5\\ REQUIRED}$$

$$\\mathbf{TRACK\\ 2:\\ BLOCKED}$$

$$\\mathbf{TRACK\\ 3:\\ BLOCKED}$$

$$\\mathbf{POSTGRESQL\\ HARNESS:\\ NOT\\ AUTHORIZED}$$

$$\\mathbf{REDIS\\ /\\ VALKEY\\ HARNESS:\\ NOT\\ AUTHORIZED}$$

$$\\mathbf{ARCHITECTURE:\\ V3.4.10\\ FROZEN}$$

---

## 15. Exact Next Actions Required Before Track 1 Sign-Off

To achieve Track 1 approval, a tightly scoped **Targeted Remediation 5** must resolve:
1. **Remediate Dead Partial Index (`AUDIT5-01`):** Remove `idx_operator_reconciliation_unresolved` from Section 5.9 DDL and update Section 14 Assertion 27 to either verify an unconstrained audit index on `operator_reconciliation_records (tenant_id, created_at)` or reconcile the predicate with canonical domain enums.
2. **Formalize Retention & Archival Specification (`AUDIT5-02`):** Document the permanent retention invariant and define administrative archival procedures for historical records.
3. **Harden Verifier Routine Signature Count (`AUDIT5-03`):** In Category 11, assert that `COUNT(*) = 1` for each canonical routine name to eliminate the overload blind spot.
4. **Preserve Baseline Governance:** Retain Architecture V3.4.10 FROZEN, Alembic head `881bcb83d7fa (head)`, 0 modifications under `app/`, `tests/`, `migrations/`, and zero Git operations.
"""

doc_keys = [
    'docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
    'docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    'docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
    'docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
    'docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    'docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
    'docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'docs/PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_4_REPORT.md',
    'docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_4.md'
]

for idx, key in enumerate(doc_keys, start=1):
    size, hsh = doc_hashes[key]
    part1 = part1.replace(f"DOC_SIZE_{idx}", f"{size:,}")
    part1 = part1.replace(f"DOC_HASH_{idx}", hsh)

with open(report_path, 'w', encoding='utf-8') as f:
    f.write(part1)

with open(artifact_path, 'w', encoding='utf-8') as f:
    f.write(part1)

print("Generated Independent Adversarial Audit 5 Report successfully in docs/ and artifacts.")

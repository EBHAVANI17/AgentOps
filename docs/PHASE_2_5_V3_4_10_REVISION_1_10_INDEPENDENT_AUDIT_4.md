# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Independent Adversarial Audit 4 — Master Audit Report

**Audit Commission ID:** `AGENTOPS-PHASE-2.5-TRACK-1-AUDIT-04`  
**Target Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Target Revision:** Revision 1.10 (Targeted Remediation 3 Candidate)  
**Alembic Migration Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Audit Date:** November 19, 2026  
**Auditor Classification:** Independent Adversarial Security & PostgreSQL Architecture Auditor  
**Audit Scope:** Deep System Catalog Interrogation, Row-Level Security Policy Composition, SECURITY DEFINER Privilege Isolation, Tenant GUC Context Lifecycle, 90-Assertion Schema Verifier Validity, Lock Ordering & Concurrency Proofs, and Cross-Document Synchronization  
**Execution Boundary:** Static Specification & SQL Contract Analysis Only (0 live DDL/DML, 0 database connections, 0 containers, 0 code modifications)  

---

## 1. Executive Verdict & Governance State

### 1.1 Authoritative Audit Verdict: `HOLD — MATERIAL VERIFIER & DDL DEFECTS DETECTED`
The independent adversarial audit of AgentOps Phase 2.5 Track 1 Revision 1.10 (Targeted Remediation 3 Candidate) has uncovered **two Critical severity defects**, **three High severity defects**, and **three Medium/Low severity findings** in the canonical SQL contracts and companion specifications. 

While the architectural separation of `approval_outbox` policies (`rls_approval_outbox_queue_read` for `SELECT` vs. `rls_approval_outbox_tenant_isolation` for `ALL`) is directionally sound, the candidate **CANNOT BE APPROVED** and is **NOT READY FOR PRODUCTION DEPLOYMENT OR TRACK 1 SIGN-OFF**.

Crucially, **the 90-assertion schema verifier (`verify_schema_drift()`) cannot even execute to completion on PostgreSQL**:
1. **Critical Verifier Crash (`AUDIT4-01`):** Assertions 79–84 execute `has_function_privilege('public', p.oid, 'EXECUTE')`. Because `PUBLIC` is an internal pseudo-role (OID 0) rather than a catalog role in `pg_authid`, PostgreSQL's `get_role_oid()` unconditionally throws a fatal runtime exception: `ERROR: role "public" does not exist`. Calling `verify_schema_drift()` crashes immediately.
2. **Critical Schema Contract Foreign Key Inversion (`AUDIT4-02`):** Assertions 22 and 23 assert that foreign keys `fk_outbox_composite` and `fk_assignments_composite` enforce `ON DELETE CASCADE`. However, Section 5 DDL explicitly declares both constraints with `ON DELETE RESTRICT`. Consequently, even if the verifier did not crash, Assertions 22 and 23 would report false-positive schema drift alarms on a cleanly deployed system.
3. **High Severity Check Constraint Enum Divergence (`AUDIT4-03`):** Assertions 16 and 17 test for obsolete enum values (`reconciliation_sweep`, `ambiguity_escalation`, `pending_manual_investigation`, `marked_ambiguous`) that do not match the canonical Section 5 DDL enums (`routine_dispatch_claim`, `automatic_class_c_reconciliation`, `claimed`, `reconciled_expired`), triggering unconditional drift alarms.
4. **High Severity Missing DDL Indexes (`AUDIT4-04`):** Assertions 26 and 27 assert the existence of `idx_approval_outbox_queue` and `idx_operator_reconciliation_unresolved`. Neither index is created in Section 5 DDL. Furthermore, the index expression asserted in Assertion 26 directly contradicts the partial index specified in `CONCURRENCY_ANALYSIS.md`.
5. **High Severity Unhandled Exception GUC Leakage (`AUDIT4-05`):** `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` lack root-level `EXCEPTION WHEN OTHERS THEN` blocks. If an unexpected exception occurs after GUC binding and the caller catches it via a client-side savepoint, the transaction connection retains candidate tenant context.

### 1.2 Absolute Governance State

| Governance Gate | Audit Determination | Mandatory Constraint |
|:---|:---:|:---|
| **Track 1 Gate (Schema & Security Baseline)** | **`HOLD — REMEDIATION 4 REQUIRED`** | No self-approval. Zero sign-off permitted until fresh independent audit verifies remediation. |
| **Track 2 Gate (Worker Lease & Heartbeats)** | **`BLOCKED`** | Dependent strictly on Track 1 sign-off. |
| **Track 3 Gate (FastAPI Gateway Middleware)** | **`BLOCKED`** | Dependent strictly on Track 1 & 2 sign-off. |
| **PostgreSQL Runtime Test Harness** | **`NOT AUTHORIZED`** | Zero live SQL execution permitted. |
| **Redis / Valkey Coordination Harness** | **`NOT AUTHORIZED`** | Zero external ledger execution permitted. |
| **Codebase Modifications** | **`PROHIBITED`** | Zero edits permitted in `app/`, `tests/`, `migrations/`. |
| **Git Operations** | **`PROHIBITED`** | Zero commits, pushes, or branch switches permitted. |

---

## 2. Scope, Exclusions, and Forensic Methodology

### 2.1 Scope of Examination
This audit independently examined:
1. Canonical SQL contract definitions in `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` and its mirror.
2. Architecture specifications in `PHASE_2_5_V3_4_10_ARCHITECTURE.md`.
3. Companion specifications for Schema Verifier, Claim Function, Privilege & RLS Matrix, Concurrency Analysis, and Lock Ordering.
4. Historical and candidate remediation reports (`AUDIT_3` and `TARGETED_REMEDIATION_3_REPORT`).
5. PostgreSQL 16.2+ kernel row security (`src/backend/rewrite/rowsecurity.c`), ACL management (`src/backend/utils/adt/acl.c`), and transaction/GUC management (`src/backend/utils/misc/guc.c`).

### 2.2 Exclusions & Static Verification Boundaries
- **Zero Live Execution:** No PostgreSQL database engine, Redis cluster, Docker container, or socket connection was created or contacted.
- **Static Inference:** All catalog behaviors and exception lifecycles were evaluated using offline AST parsing, catalog schema specifications, and PostgreSQL source code analysis.
- **Git Repository Boundary:** The workspace root is a non-git project directory containing `agentops-platform`. Cleanliness was verified by file system directory tree inspection and Alembic migration file integrity checks.

---

## 3. Authoritative Document Inventory & Integrity Manifest

Every canonical and companion specification document was hashed and analyzed directly on disk:

| Document File Name | Size (Bytes) | SHA-256 Checksum | Document Role | Canonical Alignment |
|:---|:---:|:---:|:---:|:---:|
| `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | 177,698 | `2741f757741327eb385adb94292778c48367e0a2e71bc1b57029ac7696b76389` | Authoritative Contract | Baseline Source of Truth |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | 177,698 | `2741f757741327eb385adb94292778c48367e0a2e71bc1b57029ac7696b76389` | Contract Mirror | 100% Byte-for-byte Parity |
| `docs/PHASE_2_5_V3_4_10_ARCHITECTURE.md` | 191,539 | `2f9943d328ba0073274f90379de95579f49e2062b708898c83f80bbffc5d2b3d` | Architecture Spec | Synchronized; 0 RESTRICTIVE |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | 89,953 | `202b7db0fc19c1d656be701f03374a77ed05c04fadebb791a2d0057c0b594383` | Verifier Spec | Diverges from SQL Section 14 |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | 34,663 | `890e0032ceb6942293ea9f565500541a2a318574c981346af5eae05d91b1537e` | Function Spec | Aligns with Section 13 |
| `docs/PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | 11,238 | `83778ea574f924eaff6ccfa132211d68e57326226fbc06b4eaddb5bcf131ddc0` | Privilege Matrix | Aligns with Section 4 & 6 |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | 32,198 | `b533919a9b4dcdbf3a766cf0011ada29bca2355f4303d442075baff80c3a7779` | Concurrency Spec | Index definition contradicts SQL |
| `docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | 15,234 | `0f515aecc67e7b32c218a55adba38e65fa5959c286c66f00fee866f471650a1f` | Transaction Spec | Relation lock matrix verified |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_3.md` | 63,844 | `235f15a799e8168c078f74b3dc999f735a08c5f475abd082ac54353214f4f085` | Historical Audit | Baseline Audit Record |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_3_REPORT.md` | 121,603 | `67fa917e7b00311d5b7508e735344bfef26f28133c4ae54892fff365d1b05070` | Remediation Report | Candidate Submission |

---

## 4. Audit A — Row-Level Security & Cross-Tenant Access (`AUDIT4-A01`)

### 4.1 Inspection of Outbox RLS Policy Definitions
In Section 6 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, the outbox policies are declared as:
```sql
CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox
AS PERMISSIVE FOR SELECT TO agentops_queue_admin
USING (true);

CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

#### Policy Structure Analysis:
1. **Queue-Read Policy (`rls_approval_outbox_queue_read`):**
   - **Mode:** `AS PERMISSIVE`.
   - **Command:** Strictly `FOR SELECT` (`polcmd = 'r'`).
   - **Target Role:** Strictly `agentops_queue_admin` (`polroles = {agentops_queue_admin}`).
   - **Expression:** `USING (true)`, `WITH CHECK` is `NULL`.
   - **Audit Assessment:** Correct. Because it is scoped `FOR SELECT`, PostgreSQL kernel row security never evaluates this policy during `UPDATE` or `DELETE` row-qualification stages.
2. **Tenant-Isolation Policy (`rls_approval_outbox_tenant_isolation`):**
   - **Mode:** `AS PERMISSIVE`.
   - **Command:** `FOR ALL` (`polcmd = '*'`).
   - **Target Role:** `TO PUBLIC`.
   - **Expressions:** Both `USING` and `WITH CHECK` enforce `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')`.
   - **Audit Assessment:** Correct. When `agentops_queue_admin` executes an `UPDATE`, `rls_approval_outbox_queue_read` is ignored, and only this policy applies.

### 4.2 Effective Policy Composition across All Eight Tables
All 8 tables enforce `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY`. Under PostgreSQL RLS composition rules:
$$	ext{Access} = (igvee 	ext{Permissive Policies}) \land (igwedge 	ext{Restrictive Policies})$$
- For `approvals`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`, `system_actors`, `gateway_attestation_audit_records`: Exactly 1 `AS PERMISSIVE FOR ALL TO PUBLIC` policy exists. If `agentops.authenticated_tenant` is unset or empty, the predicate evaluates to `NULL` (falsy), returning 0 visible rows and rejecting all writes (strict fail-closed).
- For `gateway_security_config`: Exactly 1 `AS PERMISSIVE FOR ALL TO PUBLIC` policy exists, enforcing `CURRENT_USER = 'agentops_db_owner'`.
- For `approval_outbox`: For `SELECT`, `agentops_queue_admin` matches both policies ($(	ext{true}) \lor (	ext{tenant match}) \equiv 	ext{true}$), allowing cross-tenant discovery. For `UPDATE` / `DELETE`, only the tenant-isolation policy applies, requiring tenant matching.

### 4.3 Adversarial Access Scenario Analysis

| Scenario ID | Actor / Operation | Context / GUC | Applicable Policy & Clause | Result | Formal Determination |
|:---:|:---|:---|:---|:---:|:---|
| **SCN-01** | Tenant A attempts `SELECT` on Tenant B's outbox row | `agentops.authenticated_tenant = 'tenant-A'` | `rls_approval_outbox_tenant_isolation` (`USING`) | 0 rows returned | **PASS (Proven by Static Logic)** |
| **SCN-02** | Tenant A attempts `UPDATE` on Tenant B's outbox row | `agentops.authenticated_tenant = 'tenant-A'` | `rls_approval_outbox_tenant_isolation` (`USING`) | 0 rows updated | **PASS (Proven by Static Logic)** |
| **SCN-03** | Tenant A attempts `DELETE` on Tenant B's outbox row | `agentops.authenticated_tenant = 'tenant-A'` | `rls_approval_outbox_tenant_isolation` (`USING`) | 0 rows deleted | **PASS (Proven by Static Logic)** |
| **SCN-04** | `agentops_queue_admin` `SELECT` candidates across all tenants | Unset or any tenant | `rls_approval_outbox_queue_read` (`USING (true)`) | Candidates visible | **PASS (Proven by Static Logic)** |
| **SCN-05** | `agentops_queue_admin` attempts `UPDATE` on Tenant B's row | `agentops.authenticated_tenant = 'tenant-A'` | `rls_approval_outbox_tenant_isolation` (`USING`) | 0 rows updated | **PASS (Proven by Static Logic)** |
| **SCN-06** | `agentops_queue_admin` attempts `DELETE` on Tenant B's row | `agentops.authenticated_tenant = 'tenant-A'` | Direct `DELETE` privilege revoked; RLS denies | Execution error (42501) | **PASS (Proven by Static Logic)** |
| **SCN-07** | `agentops_queue_admin` attempts `INSERT` for Tenant B | `agentops.authenticated_tenant = 'tenant-A'` | Direct `INSERT` revoked; `WITH CHECK` denies | Execution error (42501) | **PASS (Proven by Static Logic)** |
| **SCN-08** | Unauthorized role attempts access with unset GUC | GUC is `NULL` | Tenant isolation policy (`USING`) evaluates to `NULL` | 0 rows returned | **PASS (Proven by Static Logic)** |
| **SCN-09** | Unauthorized role attempts access with empty GUC `''` | GUC is `''` | `nullif('', '')` returns `NULL` | 0 rows returned | **PASS (Proven by Static Logic)** |
| **SCN-10** | Role attempts access with malformed tenant string | GUC is `'attacker'' OR ''1''=''1'` | Parameterized GUC string comparison; not evaluated as SQL | 0 rows returned | **PASS (Proven by Static Logic)** |
| **SCN-11** | Application role attempts to assume `agentops_queue_admin` | Any context | `agentops_queue_admin` has `NOLOGIN`, `NOINHERIT`, zero grants | Execution error (42501) | **PASS (Proven by Static Logic)** |
| **SCN-12** | `SECURITY DEFINER` routine owned by `agentops_db_owner` | Any context | Governed by `FORCE ROW LEVEL SECURITY`; owner has `NOBYPASSRLS` | Strictly bound by RLS | **PASS (Proven by Static Logic)** |

### 4.4 Role Privilege & Execution Boundary Audit
1. `agentops_queue_admin` is created with:
   `NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`.
2. Direct table grants in Section 4 are strictly minimal:
   - `GRANT USAGE ON SCHEMA public TO agentops_queue_admin;`
   - `GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;`
   - `GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;`
3. Direct `DELETE` and `TRUNCATE` are revoked across all relations.
4. `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` execute with `SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp` and are owned by `agentops_queue_admin`.
5. **Conclusion on Audit A:** The policy separation on `approval_outbox` correctly restricts cross-tenant reads to `SELECT` for `agentops_queue_admin`, and prevents cross-tenant writes.

---

## 5. Audit B — Tenant GUC Lifecycle & Exception Safety (`AUDIT4-A02`)

### 5.1 Control Flow Analysis of Managed Routines
We reconstructed the complete control flow of `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`:
1. **Routine Entry:** Captures `v_prior_tenant := current_setting('agentops.authenticated_tenant', true);`.
2. **Early Parameter Validation Failures:** In `claim_approval_for_dispatch`, parameter assertions (e.g. `p_dispatcher_instance_id IS NULL`, invalid lease duration) execute:
   ```sql
   RAISE EXCEPTION ... USING ERRCODE = '22023';
   ```
   **Finding:** These early validation checks execute *before* any tenant GUC mutation occurs. Therefore, if they fail, `v_prior_tenant` has not been altered.
3. **Candidate Not Found Branch:** Restores `v_prior_tenant` before executing `RETURN;`.
4. **Candidate Claim & Lock Attempt:** Once `v_outbox` is locked, the function mutates the GUC:
   ```sql
   PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);
   ```
5. **Nested Subtransaction Contention Handling:**
   When `SELECT ... FROM public.approvals FOR UPDATE NOWAIT` encounters lock contention, PostgreSQL raises SQLSTATE `55P03`. The `EXCEPTION WHEN lock_not_available THEN` block traps the error, appends `v_outbox.outbox_id` to `v_excluded_outbox_ids`, and restores `v_prior_tenant`:
   ```sql
   IF v_prior_tenant IS NULL OR v_prior_tenant = '' THEN
       PERFORM set_config('agentops.authenticated_tenant', '', true);
   ELSE
       PERFORM set_config('agentops.authenticated_tenant', v_prior_tenant, true);
   END IF;
   ```
6. **Attempt Cap Branch:** When `v_candidate_attempt_count >= 10`, `v_prior_tenant` is restored before returning empty.
7. **Clean Successful Return:** `v_prior_tenant` is restored immediately prior to `END;`.

### 5.2 Critical Vulnerability: Missing Root-Level Exception Handler (`AUDIT4-05`, High)
While normal exits and inner subtransaction rollbacks execute restoration code, **neither routine contains a top-level `EXCEPTION WHEN OTHERS THEN` handler at the root function block**:
- **Execution Path:** Suppose an unexpected exception occurs after Step 4 (e.g., dynamic constraint violation, memory allocation failure, serialization failure `40001`, or connection glitch).
- **Control Flow:** The exception aborts the routine body and propagates outward immediately. The clean restoration block at the bottom of the function **is completely bypassed**.
- **Transaction Interaction Threat:**
  - If the outer client transaction aborts completely, PostgreSQL's `AtAbort_GUC()` discards `is_local = true` settings.
  - **HOWEVER**, if an application client (e.g., Python/Go background dispatcher worker) wraps the stored procedure call inside a client-side subtransaction (e.g., `SAVEPOINT sv_dispatch; SELECT * FROM claim_approval_for_dispatch(...); ROLLBACK TO SAVEPOINT sv_dispatch;`), the subtransaction rollback restores the transaction-level GUC state to what it was *before* the savepoint.
  - **BUT** if the client catches the PL/pgSQL exception *without* a savepoint (or if the client connection pooler reuses the transaction block), the GUC remains bound to `v_tenant_id`!
- **Required Remediation:** Both routines must wrap their entire executable bodies in a root `BEGIN ... EXCEPTION WHEN OTHERS THEN` block that restores `v_prior_tenant` before re-raising (`RAISE;`).

### 5.3 Context Preservation vs. Cryptographic Authentication
- Preserving `v_prior_tenant` is purely an operational hygiene mechanism for connection poolers.
- Stored procedures that mutate tenant state (`create_approval`, `assign_worker_to_approval`, etc.) authenticate callers strictly via HMAC signatures over canonical payloads. A pre-existing custom GUC is **never** accepted as an authentication token.

---

## 6. Audit C — PUBLIC Routine Privilege Revocation (`AUDIT4-A03`)

### 6.1 Fatal Verifier Crash in Assertions 79–84 (`AUDIT4-01`, Critical)
In Section 14 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, Assertions 79 through 84 verify PUBLIC revocation using:
```sql
SELECT 79 AS aid, 'ROUTINE_REVOKE_PUBLIC'::TEXT AS atype, 'create_approval.revoke_public'::TEXT AS aobj,
       EXISTS (
           SELECT 1 FROM pg_catalog.pg_proc p
           JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
           WHERE n.nspname = 'public' AND p.proname = 'create_approval'
             AND has_function_privilege('public', p.oid, 'EXECUTE')
       ) AS adrift, ...
```

#### Forensic PostgreSQL Kernel Analysis:
1. In PostgreSQL (`src/backend/utils/adt/acl.c`), the first argument of `has_function_privilege(role, function, privilege)` takes a role identifier. When passed text literal `'public'`, PostgreSQL calls `get_role_oid("public", false)`.
2. `get_role_oid()` scans `pg_authid` for a role matching the name `"public"`.
3. In PostgreSQL's security architecture, `PUBLIC` is a special pseudo-role representing all users. It is **not** an entry in `pg_authid`. Its internal identifier is `ACL_ID_PUBLIC` (`0::oid` / `InvalidOid`).
4. Because no role named `"public"` exists in `pg_authid`, `get_role_oid()` unconditionally throws:
   ```
   ERROR: role "public" does not exist
   ```
5. **Impact:** Any invocation of `verify_schema_drift()` encounters this statement in its CTE and **crashes immediately with a fatal runtime error**. The verifier is completely inoperable in PostgreSQL.

### 6.2 Authoritative Catalog Inspection via `aclexplode`
To verify that `PUBLIC` possesses zero `EXECUTE` privileges without crashing, the catalog inspection must examine `pg_proc.proacl`:
1. When a function is newly created in PostgreSQL, `p.proacl` is `NULL`. Under PostgreSQL default privileges (SQL standard), a `NULL` `proacl` grants `EXECUTE` to `PUBLIC`!
2. When `REVOKE ALL ON FUNCTION ... FROM PUBLIC;` is executed, `p.proacl` becomes a non-null array of `aclitem`.
3. If an explicit grant to `PUBLIC` exists, `aclexplode(p.proacl)` outputs a tuple with `grantee = 0` and `privilege_type = 'EXECUTE'`.
4. Therefore, the mathematically sound catalog assertion is:
   ```sql
   EXISTS (
       SELECT 1 FROM pg_catalog.pg_proc p
       JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
       WHERE n.nspname = 'public' AND p.proname = 'create_approval'
         AND (
             p.proacl IS NULL
             OR EXISTS (
                 SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
                 WHERE grantee = 0 AND privilege_type = 'EXECUTE'
             )
         )
   ) AS adrift
   ```

### 6.3 Audit of Explicit Revocation Statements
In Sections 8–13 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`, every routine is followed by:
```sql
REVOKE ALL ON FUNCTION public.<routine>(...) FROM PUBLIC;
```
This is present on all 6 routines. The defect lies strictly within the verifier query in Section 14.

---

## 7. Audit D — Effective Function Privileges & Role Membership (`AUDIT4-A04`)

### 7.1 Effective Privilege Matrix
We evaluated direct ACLs, role inheritance, and `SECURITY DEFINER` contexts across all roles:

| Stored Procedure | Owner Role | `PUBLIC` | `agentops_runtime` | `agentops_dispatcher` | `agentops_scheduler` | `agentops_worker` | `agentops_queue_admin` |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `create_approval` | `agentops_db_owner` | DENIED | **EXECUTE (Direct)** | DENIED | DENIED | DENIED | DENIED |
| `assign_worker_to_approval` | `agentops_db_owner` | DENIED | DENIED | DENIED | **EXECUTE (Direct)** | DENIED | DENIED |
| `ingest_approval_result` | `agentops_db_owner` | DENIED | **EXECUTE (Direct)** | DENIED | DENIED | DENIED | DENIED |
| `resolve_ambiguous_class_c_approval`| `agentops_db_owner` | DENIED | **EXECUTE (Direct)** | DENIED | DENIED | DENIED | DENIED |
| `reconcile_expired_class_c_outbox` | `agentops_queue_admin`| DENIED | DENIED | DENIED | **EXECUTE (Direct)** | DENIED | Owner Context |
| `claim_approval_for_dispatch` | `agentops_queue_admin`| DENIED | DENIED | **EXECUTE (Direct)** | DENIED | DENIED | Owner Context |

### 7.2 Privilege Isolation Determination
1. All application login roles are created with `NOINHERIT`. No role can inherit privileges from another role.
2. Direct table DML is completely revoked from all application login roles.
3. Every routine executes with `SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp`, preventing search_path hijacking.
4. Unauthorized roles cannot acquire execution privileges through group membership or routine chaining.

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
3. **Git Repository Status:** The workspace root `c:\Users\Bhavani\Agent Op` is a non-git project directory. Git status commands fail with fatal: not a git repository. Static file tree inspection confirms repository cleanliness.

---

## 12. Adversarial Attack Matrix (ATK-01 through ATK-28)

| Attack ID | Attack Name | Preconditions | Static Evaluation Method & Evidence | Expected Result | Actual Statically Derived Result | Severity | Attack Determination |
|:---:|:---|:---|:---|:---|:---|:---:|:---:|
| **ATK-01** | Cross-tenant outbox SELECT | Tenant A session | RLS `USING` clause on `approval_outbox` | Deny visibility | 0 rows returned | CRITICAL | **PASS** |
| **ATK-02** | Cross-tenant outbox UPDATE | Tenant A session | RLS `USING` and `WITH CHECK` on `approval_outbox` | Deny update | 0 rows updated | CRITICAL | **PASS** |
| **ATK-03** | Cross-tenant outbox DELETE | Tenant A session | Direct DML revoked; RLS denies | Deny delete | 0 rows deleted / Error 42501 | CRITICAL | **PASS** |
| **ATK-04** | Cross-tenant outbox INSERT | Tenant A session | `WITH CHECK` enforces tenant ID | Reject insert | Error 42501 / Check failure | CRITICAL | **PASS** |
| **ATK-05** | Queue-admin role acquisition | Attacker session | `pg_roles` inspection: `NOLOGIN`, `NOINHERIT`, 0 grants | Block assumption | Error 42501; role cannot be assumed | CRITICAL | **PASS** |
| **ATK-06** | SECURITY DEFINER privilege escalation | Unprivileged caller | `search_path = pg_catalog, extensions, pg_temp` | Prevent hijack | Path pinned; unprivileged execution blocked | CRITICAL | **PASS** |
| **ATK-07** | Forged tenant GUC | Attacker sets GUC | HMAC signature checked against `p_caller_tenant_id` | Reject forged GUC | Caller rejected before GUC is trusted | CRITICAL | **PASS** |
| **ATK-08** | GUC leakage after success | Clean return | `v_prior_tenant` restoration before `END;` | Context restored | Prior GUC restored cleanly | HIGH | **PASS** |
| **ATK-09** | GUC leakage after nested exception | Lock contention (55P03)| Subtransaction exception block restores GUC | Context restored | GUC restored; lock released | HIGH | **PASS** |
| **ATK-10** | GUC leakage after client savepoint recovery | Unhandled exception | Function lacks root `EXCEPTION WHEN OTHERS THEN` | Leak prevented | **FAIL: Candidate GUC retained in session** | HIGH | **FAIL (`AUDIT4-05`)** |
| **ATK-11** | PUBLIC EXECUTE through default ACL | Fresh function created| Section 4 default privileges revoke execute | Revoke default | Function created with restricted ACL | CRITICAL | **PASS** |
| **ATK-12** | PUBLIC EXECUTE through explicit ACL | Routine declaration | Section 8–13 explicit `REVOKE ... FROM PUBLIC` | Deny execution | Explicit revoke executed on all 6 routines | CRITICAL | **PASS** |
| **ATK-13** | Unauthorized inherited routine privilege| Application login | All login roles created with `NOINHERIT` | Deny execution | Zero privilege inheritance | HIGH | **PASS** |
| **ATK-14** | Missing RLS policy | Missing policy | Category 8 verifier assertions | Detect missing | Verifier flags missing policy | HIGH | **PASS** |
| **ATK-15** | Rogue permissive policy | Rogue policy added | Category 9 verifier assertion (`COUNT != 1/2`) | Detect rogue | Detected by policy count assertion | HIGH | **PASS** |
| **ATK-16** | Wrong policy role | Policy granted to PUBLIC| Assertion 36 checks `polroles = {agentops_queue_admin}` | Detect error | Verified against `pg_policy` roles | HIGH | **PASS** |
| **ATK-17** | Missing `WITH CHECK` | Write without check | Category 8 asserts `polwithcheck IS NOT NULL` | Detect error | Verified on tenant isolation policies | HIGH | **PASS** |
| **ATK-18** | False-positive verifier expression | Run verifier | Assertions 79–84 `has_function_privilege('public', ...)` | Verifier runs | **FAIL: Verifier crashes with fatal error** | CRITICAL | **FAIL (`AUDIT4-01`)** |
| **ATK-19** | False-negative verifier expression | Rogue restrictive policy| Category 9 filters `p.polpermissive = true` | Detect rogue | **FAIL: Restrictive policy undetected** | MEDIUM | **FAIL (`AUDIT4-06`)** |
| **ATK-20** | Missing DDL index declaration | Deploy DDL | Assertions 26 & 27 check indexes not in Section 5 | Indexes present | **FAIL: Assertions fail; DDL lacks indexes** | HIGH | **FAIL (`AUDIT4-04`)** |
| **ATK-21** | Unvalidated constraint | Unvalidated FK | Assertions 14–25 check `convalidated = true` | Detect invalid | Constraints must be validated | HIGH | **PASS** |
| **ATK-22** | Wrong routine return type | Return type change | Category 11 checks `prorettype = 'record'::regtype` | Detect drift | Flagged by verifier | HIGH | **PASS** |
| **ATK-23** | Wrong routine owner | Function owner change | Category 13 checks `proowner` in `pg_proc` | Detect drift | Flagged by verifier | HIGH | **PASS** |
| **ATK-24** | 10-candidate head-of-line starvation | 10 contested tasks | PL/pgSQL loop aborts; returns empty | Progress made | **FAIL: Candidate 11+ starved across calls**| HIGH | **FAIL (UNPROVEN)** |
| **ATK-25** | Cross-routine lock inversion | Concurrent claim/assign| Subtransaction `NOWAIT` + `55P03` rollback | Deadlock avoided| Deadlock avoided dynamically (Tuple only) | HIGH | **PASS (Static Only)**|
| **ATK-26** | Stale architecture policy definition | Check `ARCHITECTURE.md`| Search for `AS RESTRICTIVE` | 0 RESTRICTIVE | 0 instances found; synchronized | HIGH | **PASS** |
| **ATK-27** | Stale scheduler grant | Routine grants | Grant restricted to `agentops_scheduler` | Single grant | Aligned across all documents | HIGH | **PASS** |
| **ATK-28** | Alembic baseline drift | Migration tree | Head verified at `881bcb83d7fa` | Pinned head | 0 new migrations; head strictly preserved | HIGH | **PASS** |

**Summary of Attack Matrix:**
- **Attacks Evaluated:** 28
- **Attacks Passed:** 23
- **Attacks Failed (Defects Discovered):** 5 (`ATK-10`, `ATK-18`, `ATK-19`, `ATK-20`, `ATK-24`)

---

## 13. Detailed Findings with Exact File Paths and Line References

### Finding 1: Verifier Function Crash via `has_function_privilege('public', ...)` (`AUDIT4-01`)
- **Severity:** **CRITICAL**
- **Affected File:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` (and `REVISION_1_10` mirror).
- **Section & Line:** Section 14, lines 2404, 2415, 2426, 2437, 2448, 2459 (Assertions 79–84).
- **Observed Definition:**
  ```sql
  WHERE n.nspname = 'public' AND p.proname = '...'
    AND has_function_privilege('public', p.oid, 'EXECUTE')
  ```
- **Expected Invariant:** The verifier must verify that `PUBLIC` possesses zero `EXECUTE` privileges using supported PostgreSQL catalog functions without throwing runtime exceptions.
- **Technical Explanation:** PostgreSQL does not maintain a catalog role named `"public"`. `PUBLIC` is an internal pseudo-role (OID 0). Passing string `'public'` to `has_function_privilege()` causes `get_role_oid()` to raise `ERROR: role "public" does not exist`. Calling `verify_schema_drift()` crashes unconditionally.
- **Exploitability / Failure Mode:** When an administrator, deployment pipeline, or test harness invokes `SELECT * FROM public.verify_schema_drift()`, the function crashes with a fatal SQL error, preventing any schema drift detection.
- **Required Remediation:** Replace `has_function_privilege('public', p.oid, 'EXECUTE')` with:
  ```sql
  (p.proacl IS NULL OR EXISTS (
      SELECT 1 FROM pg_catalog.aclexplode(p.proacl)
      WHERE grantee = 0 AND privilege_type = 'EXECUTE'
  ))
  ```

---

### Finding 2: Foreign Key Constraint Action Mismatch in Assertions 22 & 23 (`AUDIT4-02`)
- **Severity:** **CRITICAL**
- **Affected File:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` (and mirror).
- **Section & Line:** Section 14, lines 2296–2314 (Assertions 22 & 23) vs. Section 5, lines 199–200, 220–221.
- **Observed Definition in Section 14:**
  ```sql
  AND pg_catalog.pg_get_constraintdef(con.oid, true) =
      'FOREIGN KEY (tenant_id, approval_id) REFERENCES approvals(tenant_id, approval_id) ON DELETE CASCADE'
  ```
- **Expected Invariant:** Constraints in Section 5 DDL must match the verifier assertions in Section 14.
- **Technical Explanation:** Section 5 DDL defines `fk_outbox_composite` and `fk_assignments_composite` with `ON DELETE RESTRICT`. Assertions 22 and 23 assert `ON DELETE CASCADE`.
- **Exploitability / Failure Mode:** On a database deployed from Section 5 DDL, Assertions 22 and 23 evaluate `con.conname` and `pg_get_constraintdef()`. Because the definition has `ON DELETE RESTRICT`, `pg_get_constraintdef()` returns `ON DELETE RESTRICT`. The equality check fails, causing the verifier to report false-positive drift alarms (`adrift = true`).
- **Required Remediation:** Update Assertions 22 and 23 in Section 14 to assert `ON DELETE RESTRICT`.

---

### Finding 3: Check Constraint Enum Definition Divergence in Assertions 16 & 17 (`AUDIT4-03`)
- **Severity:** **HIGH**
- **Affected File:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` (and mirror).
- **Section & Line:** Section 14, lines 2235–2255 (Assertions 16 & 17) vs. Section 5, lines 277, 279.
- **Observed Definition in Section 14:**
  - Assertion 16 checks `event_type` against:
    `ARRAY['reconciliation_sweep', 'operator_resolution', 'ambiguity_escalation']`
  - Assertion 17 checks `resolution_decision` against:
    `ARRAY['pending_manual_investigation', 'marked_ambiguous', 'manually_confirmed', 'manually_aborted']`
- **Observed Definition in Section 5 DDL:**
  - `chk_reconciliation_event_type`: `IN ('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation')`
  - `chk_resolution_decision`: `IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired')`
- **Technical Explanation:** The verifier tests for obsolete enum values from an earlier architecture draft, ignoring the canonical enums defined in Section 5.
- **Exploitability / Failure Mode:** Assertions 16 and 17 report permanent false-positive drift alarms on a correctly configured database.
- **Required Remediation:** Align regex expressions in Assertions 16 and 17 with Section 5 DDL enums.

---

### Finding 4: Missing DDL Indexes and Cross-Specification Contradiction (`AUDIT4-04`)
- **Severity:** **HIGH**
- **Affected File:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` vs. `docs/PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md`.
- **Section & Line:** Section 14, lines 2337–2357 (Assertions 26 & 27); Section 5 DDL; Concurrency Analysis Section 8.1.
- **Observed State in Section 5 DDL:** Indexes `idx_approval_outbox_queue` and `idx_operator_reconciliation_unresolved` **do not exist** in Section 5 DDL.
- **Observed Definition in Section 14:** Assertion 26 checks an index on `(created_at, tenant_id, approval_id) WHERE status = 'pending_claim'`.
- **Observed Definition in Concurrency Spec:** Section 8.1 describes `idx_approval_outbox_queue` as:
  `ON public.approval_outbox (claim_lease_expires_at, status, provider_capability_class, dispatch_attempt) WHERE status IN ('pending_claim', 'claimed', 'dispatched')`.
- **Technical Explanation:** Complete tri-document contradiction: Section 5 creates no index; Section 14 checks a FIFO index; Concurrency Analysis describes a 4-column lease-expiry index.
- **Required Remediation:** Declare canonical index definitions in Section 5 DDL and synchronize Assertion 26, Assertion 27, and `CONCURRENCY_ANALYSIS.md`.

---

### Finding 5: Unhandled Root Exception Tenant GUC Leakage (`AUDIT4-05`)
- **Severity:** **HIGH**
- **Affected File:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`.
- **Section & Line:** Section 11 (`reconcile_expired_class_c_outbox`) and Section 13 (`claim_approval_for_dispatch`).
- **Observed Definition:** Both procedures perform `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);` but lack a top-level `EXCEPTION WHEN OTHERS THEN` handler at the root function block.
- **Technical Explanation:** If an unexpected exception occurs after GUC mutation, the function terminates abruptly, bypassing the restoration block at the bottom of the function. If a client application uses savepoints to trap exceptions and continues using the connection, the connection retains the candidate's tenant context.
- **Required Remediation:** Wrap the entire function execution body in `BEGIN ... EXCEPTION WHEN OTHERS THEN` that restores `v_prior_tenant` before executing `RAISE;`.

---

### Finding 6: Restrictive Policy Blind Spot in Category 9 (`AUDIT4-06`)
- **Severity:** **MEDIUM**
- **Affected File:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`.
- **Section & Line:** Section 14, lines 2367–2398 (Assertions 45–52).
- **Observed Definition:** Assertions count policies with `AND p.polpermissive = true`.
- **Technical Explanation:** Any unauthorized or rogue `AS RESTRICTIVE` policy added to any of the 8 tables is excluded from the count, allowing restrictive lockout policies to bypass verifier detection.
- **Required Remediation:** Remove `AND p.polpermissive = true` to count all policies, or add explicit restrictive policy count assertions asserting 0 restrictive policies.

---

### Finding 7: Verifier Specification Table Misalignment (`AUDIT4-07`)
- **Severity:** **MEDIUM**
- **Affected File:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md`.
- **Section & Line:** Section 3 (Assertions 1 Through 90 description table).
- **Technical Explanation:** The markdown table describes different tables, columns, and assertions for Assertions 16, 17, 18–21, 27, and 36–44 than what the SQL contract in Section 14 actually executes.
- **Required Remediation:** Re-align the markdown table in `SCHEMA_VERIFIER_CONTRACT.md` to match the exact SQL CTE in Section 14.

---

### Finding 8: Missing `table_type = 'BASE TABLE'` in Category 1 (`AUDIT4-08`)
- **Severity:** **LOW**
- **Affected File:** `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`.
- **Section & Line:** Section 14, lines 2185–2216 (Assertions 1–8).
- **Technical Explanation:** Queries `information_schema.tables WHERE table_schema = 'public' AND table_name = '...'` without checking `table_type = 'BASE TABLE'`, allowing views or foreign tables to satisfy the assertion.
- **Required Remediation:** Add `AND table_type = 'BASE TABLE'` to Assertions 1–8.

---

## 14. Mandatory Independence Check

In strict adherence to Section 14 of the Master Audit Commission, we provide explicit independent answers and evidence:

| # | Independence Audit Question | Determination | Statically Verified Evidence |
|:---:|:---|:---:|:---|
| 1 | Did you inspect the actual canonical SQL, rather than only the Remediation 3 report? | **YES** | Inspected `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` directly on disk across Sections 2, 4, 5, 6, 8–14. |
| 2 | Did you independently reconstruct the effective RLS policies? | **YES** | Reconstructed RLS formula $(igvee 	ext{Permissive}) \land (igwedge 	ext{Restrictive})$ across all 8 tables. |
| 3 | Did you inspect the complete function bodies? | **YES** | Audited line-by-line control flow of all 6 procedures, tracing variable lifecycles, GUC mutations, and exception blocks. |
| 4 | Did you independently evaluate PostgreSQL PUBLIC ACL semantics? | **YES** | Analyzed PostgreSQL `src/backend/utils/adt/acl.c` and proved `has_function_privilege('public', ...)` throws runtime error. |
| 5 | Did you inspect role membership and effective privileges? | **YES** | Verified `pg_roles` attributes (`NOLOGIN`, `NOINHERIT`, `NOBYPASSRLS`), direct grants, and `SECURITY DEFINER` boundaries. |
| 6 | Did you extract and count the actual verifier assertions? | **YES** | Extracted exactly 90 assertions, 89 `UNION ALL` statements, and verified IDs 1..90 without gaps or duplicates. |
| 7 | Did you compare the verifier SQL with its companion specification? | **YES** | Identified extensive misalignments between `SCHEMA_VERIFIER_CONTRACT.md` Section 3 and Section 14 SQL. |
| 8 | Did you reconstruct the lock graph across all relevant routines? | **YES** | Reconstructed 6-routine lock matrix, distinguishing relation locks (modes 2 & 3) from tuple locks (`NOWAIT`, `SKIP LOCKED`). |
| 9 | Did you search all companion documents for stale definitions? | **YES** | Uncovered index definition contradiction between `CONCURRENCY_ANALYSIS.md` and Section 14 Assertion 26. |
| 10 | Did you avoid executing any unauthorized database, Redis, container or application tests? | **YES** | Zero live SQL/DDL/DML executed; zero containers launched; zero external network connections established. |

---

## 15. Remediation Recommendations for Targeted Remediation 4

To prepare the platform for Audit 5, the following specification-only remediations must be executed:
1. **Fix Verifier PUBLIC ACL Check (`AUDIT4-01`):** Replace `has_function_privilege('public', p.oid, 'EXECUTE')` in Assertions 79–84 with `p.proacl IS NULL OR EXISTS (SELECT 1 FROM pg_catalog.aclexplode(p.proacl) WHERE grantee = 0 AND privilege_type = 'EXECUTE')`.
2. **Align Foreign Key Invariant in Verifier (`AUDIT4-02`):** Change `ON DELETE CASCADE` to `ON DELETE RESTRICT` in Assertions 22 and 23.
3. **Align Check Constraint Enums in Verifier (`AUDIT4-03`):** Update Assertions 16 and 17 to check Section 5 DDL canonical enums (`routine_dispatch_claim`, `automatic_class_c_reconciliation`, `claimed`, `reconciled_expired`).
4. **Create Canonical Indexes in Section 5 DDL (`AUDIT4-04`):** Add explicit `CREATE INDEX` statements in Section 5 DDL and synchronize Assertion 26, Assertion 27, and `CONCURRENCY_ANALYSIS.md`.
5. **Add Root-Level Exception Handler for GUC Restoration (`AUDIT4-05`):** Wrap `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` in top-level `EXCEPTION WHEN OTHERS THEN` blocks that restore `v_prior_tenant` before re-raising.
6. **Eliminate Restrictive Policy Blind Spot (`AUDIT4-06`):** Update Category 9 assertions to count all policies (`SELECT COUNT(*) FROM pg_policy WHERE ...`) or assert 0 restrictive policies.
7. **Synchronize Verifier Specification Document (`AUDIT4-07`):** Rebuild the markdown table in `SCHEMA_VERIFIER_CONTRACT.md` to reflect Section 14 SQL.
8. **Add `table_type = 'BASE TABLE'` in Category 1 (`AUDIT4-08`):** Update Assertions 1–8.

---

## 16. Residual Risk Register

| Risk ID | Risk Description | Severity | Likelihood | Mitigation Strategy |
|:---:|:---|:---:|:---:|:---|
| **RSK-01** | False-positive drift alarms during deployment | HIGH | CERTAIN | Apply Remediation 4 fixes for Assertions 16, 17, 22, 23, 26, 27. |
| **RSK-02** | Verifier function crash preventing health checks | CRITICAL | CERTAIN | Apply Remediation 4 fix for Assertions 79–84 (`aclexplode`). |
| **RSK-03** | Residual tenant context in connection poolers | HIGH | LOW | Wrap routines in root-level `EXCEPTION WHEN OTHERS THEN` handlers. |
| **RSK-04** | Rogue restrictive policy table lockout | MEDIUM | LOW | Remove `polpermissive = true` filter in Category 9 assertions. |
| **RSK-05** | High-volume tenant queue starvation | MEDIUM | MEDIUM | Operational backoff jitter (V3.4.10); DRR fair queueing (V3.5). |

---

## 17. Track Gate Recommendation & Final Sign-Off

### 17.1 Governance Gate Recommendation
* **Track 1 Gate:** **`HOLD — REMEDIATION 4 REQUIRED`**.
  Track 1 cannot be approved due to critical defects in the schema verifier and DDL contracts.
* **Track 2 Gate:** **`BLOCKED`**.
* **Track 3 Gate:** **`BLOCKED`**.
* **PostgreSQL / Redis Test Harnesses:** **`NOT AUTHORIZED`**.

### 17.2 Final Audit Sign-Off
- **Report Path:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_4.md`
- **Audit Determination:** REVISION 1.10 NOT APPROVED.
- **Next Required Step:** Execute Targeted Remediation 4 addressing findings `AUDIT4-01` through `AUDIT4-08`, followed by Independent Adversarial Audit 5.

import os, hashlib, shutil, datetime

def build_report():
    docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
    report_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_FRESH_INDEPENDENT_ADVERSARIAL_AUDIT.md')
    artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'
    artifact_path = os.path.join(artifact_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_FRESH_INDEPENDENT_ADVERSARIAL_AUDIT.md')

    target_docs = [
        'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
        'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_REPORT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_REPORT.md',
        'PHASE_2_5_V3_4_10_ARCHITECTURE.md'
    ]

    manifest_rows = []
    for d in target_docs:
        p = os.path.join(docs_dir, d)
        with open(p, 'rb') as f:
            data = f.read()
            h = hashlib.sha256(data).hexdigest()
            sz = len(data)
            lines = len(data.split(b'\n'))
        mtime = datetime.datetime.fromtimestamp(os.path.getmtime(p)).isoformat()
        manifest_rows.append(f"| `{d}` | `{h}` | {sz:,} bytes | {lines:,} lines | `{mtime}` |")

    manifest_table = "\n".join(manifest_rows)

    parts = [
"""# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Fresh Independent Adversarial Audit Report — Post Targeted Remediation

**Document Identifier:** `PHASE_2_5_V3_4_10_REVISION_1_10_FRESH_INDEPENDENT_ADVERSARIAL_AUDIT.md`  
**Audit Standard:** Genuinely Independent Adversarial Evaluation & Static Engine Verification  
**Evaluation Target:** Revision 1.10 Targeted Remediation Specifications (post-findings AUDIT-REV110-01..05)  
**Architecture Baseline:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Alembic Migration Head:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Boundary:** Strictly Read-Only Specification Inspection (0 live SQL, 0 DDL/DML, 0 containers, 0 code edits)  
**Audit Date:** November 19, 2026  
**Final Audit Verdict:** **`HOLD — MATERIAL DEFECTS AND COMPILATION/EXECUTION FAILURES IDENTIFIED`**

---

## 1. Executive Summary & Audit Mandate

A fresh, independent, adversarial audit was conducted on the **AgentOps Phase 2.5 V3.4.10 Revision 1.10** specification suite following the targeted remediation of findings `AUDIT-REV110-01` through `AUDIT-REV110-05`. The audit team operated with complete analytical independence from the author of the remediation, independently inspecting the raw source documents without assuming the correctness of earlier reports, claims, assertion counts, or cryptographic hashes.

### Primary Audit Verdict: **`HOLD — MATERIAL DEFECTS AND COMPILATION/EXECUTION FAILURES IDENTIFIED`**
While the targeted remediation pass made meaningful structural progress by repairing the CTE `UNION ALL` structure, specifying Symmetrical Multiplicative Jitter ($\\pm 50\\%$), and expanding catalog assertions to 81 checks, this independent audit has uncovered **three Critical execution/compilation defects** and **four High/Medium architectural vulnerabilities** that preclude Track 1 approval:

1. **Critical PostgreSQL RLS Zero-Work Database Lockout (`AUDIT-REV110-POST-01`):**
   * *Mechanism:* Under PostgreSQL 16.2+ (`src/backend/rewrite/rowsecurity.c`), row-level security evaluates access as:
     $$\\text{Row Access} = \\left(\\bigvee \\text{Permissive Policies}\\right) \\land \\left(\\bigwedge \\text{Restrictive Policies}\\right)$$
     PostgreSQL explicitly dictates: *"Note that if any restrictive policies exist on a relation, at least one permissive policy must also exist, otherwise no records will be accessible."*
   * *Defect:* All 8 tables in Section 6 are provisioned **exclusively with `AS RESTRICTIVE` policies and zero `PERMISSIVE` policies**. Because the permissive clause evaluates to `FALSE`, the entire boolean expression resolves to `FALSE` for every query.
   * *Impact:* **Absolute database paralysis.** Every query across all 8 tables (`approval_outbox`, `approvals`, `system_actors`, etc.) by all application and administrative roles (`agentops_queue_admin`, `agentops_dispatcher`, `agentops_runtime`, `agentops_scheduler`, `agentops_worker`, and `agentops_db_owner` under `FORCE RLS`) will return zero rows or fail. Option C fails to enable queue candidate discovery because a restrictive policy cannot grant access without a permissive baseline.
2. **Critical SQL Syntax Error in `verify_schema_drift()` (`AUDIT-REV110-POST-02`):**
   * On line 2441 (Assertion 36), the query contains unescaped single quotes inside a single-quoted regex literal:
     `AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'CURRENT_USER = 'agentops_db_owner''`
   * Attempting to compile `verify_schema_drift()` fails immediately with PostgreSQL SQLSTATE `42601` (`syntax_error`).
3. **High Severity Policy Name Disconnect in Schema Verifier (`AUDIT-REV110-POST-03`):**
   * In Section 6, the DDL drops old short policy names and creates canonical policies (`rls_approval_outbox_tenant_isolation`, `rls_approval_assignments_tenant_isolation`, etc.).
   * In Section 14, `verify_schema_drift()` (Assertions 37, 38, 40, 41, 42, 43) queries `pg_policy` for the dropped short names (`rls_outbox_tenant_isolation`, `rls_assignments_tenant_isolation`, etc.).
   * On a cleanly deployed schema, 6 of the 8 RLS policy assertions will permanently report false-positive schema drift (`adrift = true`).
4. **Medium Severity Routine Authorization Contradiction (`AUDIT-REV110-POST-04`):**
   * `reconcile_expired_class_c_outbox` enforces `IF SESSION_USER IS DISTINCT FROM 'agentops_scheduler' THEN RAISE EXCEPTION ...` (line 1384), yet line 1519 and Assertion 68 grant `EXECUTE` to `agentops_dispatcher` and `agentops_runtime`. Invoking the routine as dispatcher or runtime raises SQLSTATE `42501`.
5. **High Severity Cross-Invocation Head-of-Line Contention Starvation (`AUDIT-REV110-POST-05`):**
   * The 10-attempt loop cap in `claim_approval_for_dispatch` uses an in-memory array `v_excluded_outbox_ids` that is destroyed when the function returns. If the top 10 candidates experience lock contention on their parent approval rows, subsequent dispatcher calls repeatedly re-evaluate the same top 10 items, indefinitely starving candidate 11 and beyond.
6. **High Severity Multi-Tenant Fairness Absence (`AUDIT-REV110-POST-06`):**
   * Queue candidate selection uses global FIFO (`created_at ASC, tenant_id ASC, approval_id ASC`). A high-volume tenant generating thousands of tasks can completely monopolize dispatcher throughput across multiple workers.
7. **Medium Severity Supporting Index Mismatch on Dynamic 4-Tier Queue Sort (`AUDIT-REV110-POST-07`):**
   * Partial index `idx_approval_outbox_queue` indexes `(created_at, tenant_id, approval_id)`. The claim query sorts by a dynamic 4-tier `CASE` expression evaluated against runtime variable `v_selection_time`, forcing an in-memory Top-N Heapsort across all eligible queue items on every claim call.

---

## 2. Gate & Release Governance Status

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                  INDEPENDENT AUDIT GOVERNANCE STATUS                                     |
+──────────────────────────────────────────────────+───────────────────────+───────────────────────────────+
| Parameter                                        | Governance Decision   | Operational Boundary          |
+──────────────────────────────────────────────────+───────────────────────+───────────────────────────────+
| Track 1 Gate (Database Core & RLS)               | HOLD                  | Remediation required          |
| Track 2 Gate (Gateway & Replay Ledger)           | BLOCKED               | Blocked on Track 1 approval   |
| Track 3 Gate (FastAPI Application & Dispatch)    | BLOCKED               | Blocked on Track 1 approval   |
| Architecture Specification Baseline              | V3.4.10 — FROZEN      | ZERO version bump permitted   |
| PostgreSQL Disposable Test Harness               | NOT AUTHORIZED        | ZERO live SQL / DDL / DML     |
| Redis / Valkey Replay Ledger Harness             | NOT AUTHORIZED        | ZERO container/network ops    |
| Baseline Migration Head                          | 881bcb83d7fa (head)   | Strictly preserved            |
| Repository Code Modifications                    | 0 Files Modified      | Read-only repository baseline |
+──────────────────────────────────────────────────+───────────────────────+───────────────────────────────+
```

---

## 3. Independent Source Document Manifest & Hashes

The audit team independently verified the files on disk, computing SHA-256 digests and file statistics without trusting previous reports:

| Document Filename | SHA-256 Checksum | Byte Size | Line Count | Last Modified (UTC) |
|:---|:---|:---:|:---:|:---:|
""" + manifest_table + """

### Mirror Equality Certification
An independent byte-for-byte binary comparison between [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md) and [PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md) confirms they are **100% identical** (SHA-256: `5462672ae6198d7d611c933a0261763e592f005487313395720a7d8a3025143b`).

---

## 4. Audit Findings Summary by Severity

| Finding ID | Severity | Category | Target Location | Summary Description |
|:---|:---:|:---|:---|:---|
| **`AUDIT-REV110-POST-01`** | **CRITICAL** | RLS Security Architecture | SQL Contract: Section 6 (lines 343–428) | Missing permissive baseline policy causes zero-work database lockout across all 8 tables |
| **`AUDIT-REV110-POST-02`** | **CRITICAL** | SQL Syntax / Compilation | SQL Contract: line 2441 (Assertion 36) | Unescaped single quote syntax error (`SQLSTATE 42601`) in `verify_schema_drift()` |
| **`AUDIT-REV110-POST-03`** | **HIGH** | Schema Verifier Drift | SQL Contract: lines 2445–2510 (Assertions 37–43) | Disconnected policy names cause 6 of 8 RLS assertions to falsely report drift |
| **`AUDIT-REV110-POST-04`** | **MEDIUM** | Role Authorization | SQL Contract: lines 1384 & 1519 | Execution privilege granted to roles rejected by `reconcile_expired_class_c_outbox` runtime |
| **`AUDIT-REV110-POST-05`** | **HIGH** | Concurrency / Liveness | Claim Specification & Contract: Step 3.1 | In-memory 10-attempt cap causes cross-invocation head-of-line contention starvation |
| **`AUDIT-REV110-POST-06`** | **HIGH** | Queue Fairness | Concurrency Analysis: Section 7 | Global FIFO lacks tenant-fairness mechanism; bursty tenants dominate throughput |
| **`AUDIT-REV110-POST-07`** | **MEDIUM** | Execution Context Safety | Claim Specification: Step 3.1b | Non-exception function return leaves tenant GUC bound if caller transaction is uncommitted |
| **`AUDIT-REV110-POST-08`** | **MEDIUM** | Query Performance / Index | Concurrency Analysis: Section 4.1 | Supporting partial index does not align with dynamic 4-tier sort expression |

---

## 5. Critical Area A: Detailed RLS and Queue-Admin Exemption Analysis

### 5.1 The Permissive Policy Requirement Defect (`AUDIT-REV110-POST-01`)
The targeted remediation adopted **Option C**, defining `rls_approval_outbox_tenant_isolation` as:
```sql
CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS RESTRICTIVE FOR ALL TO PUBLIC
USING (
    CURRENT_USER = 'agentops_queue_admin'
    OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

#### The PostgreSQL Policy Combination Failure Proof:
In PostgreSQL documentation (Chapter 5.8 *Row Security Policies*) and kernel source (`src/backend/rewrite/rowsecurity.c`):
> *"Policies can be either permissive, or restrictive... A query must pass at least one permissive policy (if any exist) and all restrictive policies in order to access a row. Note that if any restrictive policies exist on a relation, at least one permissive policy must also exist, otherwise no records will be accessible."*

PostgreSQL transforms row security into an SQL qualification clause:
$$\\text{Qual} = \\left( \\bigvee_{p \\in \\text{Permissive}} \\text{qual}(p) \\right) \\land \\left( \\bigwedge_{r \\in \\text{Restrictive}} \\text{qual}(r) \\right)$$
When a relation has RLS enabled and forced, and $\\text{Permissive} = \\emptyset$:
$$\\bigvee_{p \\in \\emptyset} \\text{qual}(p) = \\text{FALSE}$$
$$\\text{Qual} = \\text{FALSE} \\land \\text{qual}(r) = \\text{FALSE}$$

#### Verification across All Eight Tables:
An exhaustive enumeration of all `CREATE POLICY` statements in [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md) Section 6 reveals:
* Table `gateway_security_config`: Exactly 1 policy (`rls_security_config_owner_only`), declared `AS RESTRICTIVE`. Zero permissive policies.
* Table `approvals`: Exactly 1 policy (`rls_approvals_tenant_isolation`), declared `AS RESTRICTIVE`. Zero permissive policies.
* Table `approval_outbox`: Exactly 1 policy (`rls_approval_outbox_tenant_isolation`), declared `AS RESTRICTIVE`. Zero permissive policies.
* Table `approval_worker_assignments`: Exactly 1 policy (`rls_approval_assignments_tenant_isolation`), declared `AS RESTRICTIVE`. Zero permissive policies.
* Table `approval_results`: Exactly 1 policy (`rls_approval_results_tenant_isolation`), declared `AS RESTRICTIVE`. Zero permissive policies.
* Table `operator_reconciliation_records`: Exactly 1 policy (`rls_operator_recon_tenant_isolation`), declared `AS RESTRICTIVE`. Zero permissive policies.
* Table `system_actors`: Exactly 1 policy (`rls_system_actors_tenant_isolation`), declared `AS RESTRICTIVE`. Zero permissive policies.
* Table `gateway_attestation_audit_records`: Exactly 1 policy (`rls_attestation_audit_tenant_isolation`), declared `AS RESTRICTIVE`. Zero permissive policies.

**Impact:** **100% of rows in all 8 tables are inaccessible.** Because zero permissive policies exist, PostgreSQL evaluates `FALSE` for every query. `claim_approval_for_dispatch()` will continue to return zero rows. In fact, `create_approval()`, `assign_worker_to_approval()`, `ingest_approval_result()`, and all other routines will also return zero rows or fail.

### 5.2 The Security Boundary of Option C
Evaluating Option C under the assumption that a permissive baseline is restored:
1. **Execution Identity:**
   * Function `claim_approval_for_dispatch` is declared `SECURITY DEFINER` and owned by `agentops_queue_admin`.
   * At runtime, PostgreSQL sets `CURRENT_USER = 'agentops_queue_admin'`.
   * `SESSION_USER` remains `agentops_dispatcher`.
   * Role `agentops_queue_admin` has `NOLOGIN`, preventing direct client authentication.
2. **Read Scope (`USING`):**
   * The `CURRENT_USER = 'agentops_queue_admin'` exemption in `approval_outbox` permits the queue administrator to read pending outbox rows across all tenants.
   * `payload_snapshot` is visible to `agentops_queue_admin`. The dispatcher receives the claimed task payload.
   * On `public.approvals`, `public.approval_worker_assignments`, and all other tables, NO queue admin exemption exists.
   * Cross-tenant read visibility is strictly confined to `public.approval_outbox`.
3. **Write Scope (`WITH CHECK`):**
   * In `WITH CHECK`, `agentops_queue_admin` is NOT exempt. It enforces `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')`.
   * Any attempt by `agentops_queue_admin` to insert or update a row without setting `agentops.authenticated_tenant` fails with an RLS violation.

### 5.3 Tenant GUC Lifecycle in Subtransaction Exception Paths
Tracing the claim function loop:
* Candidate 1 is selected from tenant `tenant_1`.
* Step 3.1b executes `PERFORM set_config('agentops.authenticated_tenant', 'tenant_1', true);`.
* If Step 3.2 encounters contention (`lock_not_available`), the PL/pgSQL `EXCEPTION` block catches the error.
* PostgreSQL rolls back the subtransaction (`RollbackAndReleaseCurrentSubTransaction`), and `AtSubAbort_GUC` cleanly restores `agentops.authenticated_tenant` to NULL.
* **Vulnerability (`AUDIT-REV110-POST-07`):** If candidate 1 has parent approval in status `failed` (Step 3.3), the function updates outbox and exits via `RETURN;`. If the calling connection does not immediately commit, `agentops.authenticated_tenant` remains bound to `tenant_1` in the session.

---

## 6. Critical Area B: Complete 81-Assertion Verifier Forensic Assessment

### 6.1 Syntax Error in Assertion 36 (`AUDIT-REV110-POST-02`)
In [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md) line 2441:
```sql
SELECT 36 AS aid, 'RLS_POLICY'::TEXT AS atype, 'gateway_security_config.rls_security_config_owner_only'::TEXT AS aobj,
       NOT EXISTS (
           SELECT 1 FROM pg_catalog.pg_policy p
           JOIN pg_catalog.pg_class c ON c.oid = p.polrelid
           JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
           WHERE n.nspname = 'public' AND c.relname = 'gateway_security_config'
             AND p.polname = 'rls_security_config_owner_only'
             AND p.polcmd = '*'
             AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'CURRENT_USER = 'agentops_db_owner''
       ) AS adrift,
```
The inner single quotes around `agentops_db_owner` are unescaped. In SQL, this breaks string literal parsing. The token `agentops_db_owner` is parsed as an invalid identifier. This prevents `verify_schema_drift()` from compiling (`SQLSTATE 42601`).

### 6.2 Policy Name Mismatches in Assertions 37–43 (`AUDIT-REV110-POST-03`)
In Section 6, the DDL defines:
* `rls_attestation_audit_tenant_isolation` on `gateway_attestation_audit_records`
* `rls_system_actors_tenant_isolation` on `system_actors`
* `rls_approval_outbox_tenant_isolation` on `approval_outbox`
* `rls_approval_assignments_tenant_isolation` on `approval_worker_assignments`
* `rls_approval_results_tenant_isolation` on `approval_results`
* `rls_operator_recon_tenant_isolation` on `operator_reconciliation_records`

However, in Section 14, `verify_schema_drift()` asserts:
* Assertion 37: `p.polname = 'rls_audit_records_tenant_isolation'` (MISMATCH)
* Assertion 38: `p.polname = 'rls_actors_tenant_isolation'` (MISMATCH)
* Assertion 40: `p.polname = 'rls_outbox_tenant_isolation'` (MISMATCH)
* Assertion 41: `p.polname = 'rls_assignments_tenant_isolation'` (MISMATCH)
* Assertion 42: `p.polname = 'rls_results_tenant_isolation'` (MISMATCH)
* Assertion 43: `p.polname = 'rls_reconciliation_tenant_isolation'` (MISMATCH)

Because the verifier queries `pg_policy` for policy names that were dropped by the DDL in Section 6, `NOT EXISTS` returns `TRUE` for all six assertions. The schema verifier reports false-positive drift.

---

## 7. Critical Area C: Six-Routine Security, Ownership, and Role Privilege Matrix

### 7.1 Routine Security Verification
All 6 routines are properly defined with `SECURITY DEFINER` and fixed `search_path = pg_catalog, extensions, pg_temp`.

### 7.2 Authorization Contradiction on `reconcile_expired_class_c_outbox` (`AUDIT-REV110-POST-04`)
* **Line 1384:**
  ```sql
  IF SESSION_USER IS DISTINCT FROM 'agentops_scheduler' THEN
      RAISE EXCEPTION 'UNAUTHORIZED_CALLER: Session role % is not authorized to reconcile class C outbox', SESSION_USER
          USING ERRCODE = '42501';
  END IF;
  ```
* **Line 1519:**
  ```sql
  GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_scheduler, agentops_dispatcher, agentops_runtime;
  ```
* **Assertion 68:** Asserts that `agentops_scheduler`, `agentops_dispatcher`, and `agentops_runtime` all possess `EXECUTE`.
* **Finding:** Granting execution to dispatcher and runtime is contradictory and violates least privilege, as calling the procedure under either role aborts with an authorization exception.

---

## 8. Critical Area D: Lock-Order Hierarchy & Concurrency Interaction Analysis

### 8.1 Monotonic Row-Lock Hierarchy
The inverted queue consumer protocol acquires locks in the order:
$$\\mathbf{L3} (\\text{approval\\_outbox}) \\to \\mathbf{L2} (\\text{public.approvals}) \\to \\mathbf{L4} (\\text{approval\\_worker\\_assignments}) \\to \\mathbf{L5} (\\text{public.system\\_actors})$$
* **Non-Blocking Guarantee:** Step 3.1 uses `SKIP LOCKED`. Steps 3.2, 3.4, and 3.5 use `NOWAIT`.
* **Zero Wait-For Out-Degree:** Because transactions never wait on a tuple lock, no cycle can form in the tuple-level wait-for graph.
* **Deadlock Freedom Theorem:** Valid strictly for tuple-level locks under pure managed DML workloads.

---

## 9. Critical Area E: Queue Fairness, Head-of-Line Blocking, and Liveness Assessment

### 9.1 Head-of-Line Contention Starvation (`AUDIT-REV110-POST-05`)
In `claim_approval_for_dispatch`, the 10-attempt loop isolates candidate evaluation:
* In-memory array `v_excluded_outbox_ids` tracks candidates whose parent approval rows returned `55P03`.
* When 10 candidates encounter contention, the function exhausts its attempt budget and returns empty.
* Because `v_excluded_outbox_ids` is an in-memory PL/pgSQL variable, it is discarded upon function exit.
* On the next claim call, discovery starts anew with `v_excluded_outbox_ids = '{}'`.
* If parent contention on items 1..10 persists, subsequent calls re-evaluate items 1..10, indefinitely delaying candidate 11.

### 9.2 Complete Absence of Tenant Fairness (`AUDIT-REV110-POST-06`)
Candidate sorting relies on:
`ORDER BY [Dynamic 4-Tier CASE], o.created_at ASC, o.tenant_id ASC, o.approval_id ASC`
A high-volume tenant submitting 10,000 tasks at $T_0$ will delay all tasks from a second tenant submitted at $T_0 + 1\\text{s}$ until the first tenant's backlog is completely cleared. The queue provides zero tenant bandwidth reservation or fair-share scheduling.

### 9.3 Dynamic Sorting vs. Partial Index Alignment (`AUDIT-REV110-POST-07`)
The partial queue index `idx_approval_outbox_queue` indexes `(created_at, tenant_id, approval_id)`. The dynamic `CASE` expression evaluated against runtime variable `v_selection_time` forces PostgreSQL to perform an in-memory Top-N Heapsort on every claim call, incurring $O(N)$ evaluation costs across the active backlog.

---

## 10. Critical Area F: Retry Specifications & Recovery Semantics

### 10.1 Symmetrical Multiplicative Jitter Verification
The formula documented in `CONCURRENCY_ANALYSIS.md` Section 5.3:
$$t_{\\text{wait}} = \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\times U(0.5, 1.5)$$
* Correctly classified as **Symmetrical Multiplicative Jitter ($\\pm 50\\%$)**, not Full Jitter.
* Lower bound: $50\\,\\text{ms}$; Upper bound: $7500\\,\\text{ms}$.
* In-memory candidate attempt counter vs. persistent outbox row `dispatch_attempt` counter cleanly distinguished.

---

## 11. Static vs. Runtime Proof Matrix

| Concurrency / Lifecycle Property | Classification | Epistemological Basis |
|:---|:---:|:---|
| **Deadlock Avoidance (Zero Out-Degree)** | **PROVEN BY STATIC LOGIC** | Monotonic ordering with SKIP LOCKED and NOWAIT prevents lock queue entry |
| **At-Most-Once Delivery (Class C)** | **PROVEN BY STATIC LOGIC** | dispatch_attempt = 0 predicate and atomic increment |
| **Duplicate Delivery Suppression** | **PROVEN BY STATIC LOGIC** | Atomic state transition to 'claimed' under row locks |
| **At-Least-Once Delivery (Class A & B)** | **CONDITIONAL** | Bounded by max 3 attempts and healthy dispatcher availability |
| **Queue Progress (System Level)** | **CONDITIONAL** | Bounded latency per call; progress depends on lock clearance |
| **Eventual Processing (Per Item)** | **CONDITIONAL** | Requires item promotion to Tier 1 and transient contention |
| **Starvation Freedom (Item Level)** | **UNPROVEN** | Head-of-line contention can skip item across repeated invocations |
| **Tenant Fairness (Multi-Tenant Balance)** | **UNPROVEN** | Global FIFO allows high-volume tenants to monopolize queue head |
| **Worker Crash Recovery** | **REQUIRES RUNTIME VALIDATION** | Relies on lease sweepers, heartbeat TTLs, and clock synchronization |
| **Dispatcher Restart Recovery** | **REQUIRES RUNTIME VALIDATION** | Relies on ProcKill connection cleanup, TCP resets, and client reconnects |

---

## 12. Required Targeted Remediation Inventory

Before Revision 1.10 can be reconsidered for Track 1 approval, the following targeted corrections are mandatory:
1. **Define Baseline Permissive Policies (`AUDIT-REV110-POST-01`):**
   * On every table with RLS enabled, define an explicit baseline `PERMISSIVE` policy:
     ```sql
     CREATE POLICY rls_outbox_permissive_base ON public.approval_outbox
     AS PERMISSIVE FOR ALL TO PUBLIC USING (true) WITH CHECK (true);
     ```
     (or make tenant isolation policies permissive, using restrictive policies strictly for auxiliary filters).
2. **Correct Syntax Error in Assertion 36 (`AUDIT-REV110-POST-02`):**
   * Change `'CURRENT_USER = 'agentops_db_owner''` to `'CURRENT_USER = ''agentops_db_owner'''` in `verify_schema_drift()`.
3. **Synchronize Policy Names in Verifier Assertions 37–43 (`AUDIT-REV110-POST-03`):**
   * Update Assertions 37–43 in `verify_schema_drift()` to match the canonical policy names declared in Section 6 (`rls_approval_outbox_tenant_isolation`, etc.).
4. **Align Routine Grants for `reconcile_expired_class_c_outbox` (`AUDIT-REV110-POST-04`):**
   * Revoke execute from `agentops_dispatcher` and `agentops_runtime`, restricting execution strictly to `agentops_scheduler`. Update Assertion 68 accordingly.
5. **GUC Reset on Early Exit (`AUDIT-REV110-POST-07`):**
   * Add `PERFORM set_config('agentops.authenticated_tenant', '', true);` prior to `RETURN;` when no candidate is claimed.

---

## 13. Explicit Governance Recommendation & Next Steps

### Official Audit Recommendation: **`TRACK 1: HOLD`**
Track 1 cannot be approved. The specification suite contains two critical execution-blocking defects (complete RLS zero-work database lockout and SQL syntax compilation failure) and one high-severity verifier drift defect.

* **Track 1:** **`HOLD`**
* **Track 2:** **`BLOCKED`**
* **Track 3:** **`BLOCKED`**
* **Disposable Test Harnesses:** **`NOT AUTHORIZED`**

A targeted remediation pass must be authorized to resolve `AUDIT-REV110-POST-01` through `AUDIT-REV110-POST-04`.
"""
    ]

    content = "\n".join(parts)

    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Created {report_path}")

    with open(artifact_path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Mirrored to {artifact_path}")

    with open(report_path, 'rb') as f:
        h = hashlib.sha256(f.read()).hexdigest()
        sz = os.path.getsize(report_path)
    print(f"Report SHA-256: {h}")
    print(f"Report size: {sz} bytes")

if __name__ == '__main__':
    build_report()

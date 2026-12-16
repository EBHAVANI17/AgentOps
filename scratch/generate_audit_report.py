import os, hashlib, shutil

def create_audit_report():
    report_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_POST_REMEDIATION_INDEPENDENT_AUDIT.md'
    artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'
    artifact_path = os.path.join(artifact_dir, os.path.basename(report_path))

    docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
    target_docs = [
        'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
        'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_FINAL_ADVERSARIAL_VERIFICATION.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_REPORT.md',
        'PHASE_2_5_V3_4_10_ARCHITECTURE.md'
    ]

    manifest_lines = []
    for d in target_docs:
        p = os.path.join(docs_dir, d)
        with open(p, 'rb') as f:
            h = hashlib.sha256(f.read()).hexdigest()
            sz = os.path.getsize(p)
        manifest_lines.append(f"| `{d}` | `{h}` | {sz:,} bytes |")

    manifest_table = "\n".join(manifest_lines)

    parts = [
        """# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Independent Post-Remediation Adversarial Audit Report

**Document Version:** 1.0 (Official Audit Deliverable)  
**Audit Standard:** Independent Adversarial Specification & Static Engine Verification  
**Evaluation Target:** Revision 1.10 Remediation Candidate and Synchronized Contracts  
**Architecture Baseline:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Alembic Migration Head:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Boundary:** Strictly Read-Only Inspection (0 live SQL, 0 DDL/DML, 0 containers, 0 app/test edits)  
**Audit Date:** November 19, 2026  
**Final Audit Verdict:** **`HOLD — REMEDIATION REQUIRED`**

---

## 1. Executive Summary & Audit Mandate

An independent adversarial audit was conducted on the **AgentOps Phase 2.5 V3.4.10 Revision 1.10 Remediation Candidate**. This audit independently evaluated whether the remediations claimed in [PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_REPORT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_REPORT.md) factually and semantically resolve the ten findings (`VERIF-REV110-01` through `VERIF-REV110-10`), examined the 60-assertion system catalog verifier, analyzed PostgreSQL 16.2+ lock compatibility (`lmgr/lock.c`, `pl_exec.c`), evaluated queue starvation and liveness, and audited role provisioning and least privilege.

### Primary Audit Verdict: **`HOLD — REMEDIATION REQUIRED`**
While the Revision 1.10 remediation pass corrected the function ownership signature, relation-lock compatibility documentation, and modernized the lock-order matrix, this audit has uncovered **two Critical specification/compilation defects** and **three High/Medium architectural vulnerabilities** that preclude approval:

1. **Critical SQL Syntax Error in `verify_schema_drift()` (`AUDIT-REV110-01`):** In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` (lines 2106–2149), the `UNION ALL` set operator was omitted between table assertions 1, 2, 3, 4, 5, 6, 7, and 8. Attempting to deploy `verify_schema_drift()` fails immediately with PostgreSQL SQLSTATE `42601` (`syntax_error`).
2. **Critical RLS Self-Starvation of Outbox Queue Worker (`AUDIT-REV110-02`):** `agentops_queue_admin` is provisioned with `NOBYPASSRLS`. `public.approval_outbox` has `FORCE ROW LEVEL SECURITY` with policy `rls_approval_outbox_tenant_isolation` enforcing `USING (tenant_id = current_setting('agentops.authenticated_tenant', true))`. In `claim_approval_for_dispatch`, candidate selection executes in Step 3.1 **before** `agentops.authenticated_tenant` is set. Because `current_setting(...)` is NULL, PostgreSQL RLS silently hides all candidate rows from `approval_outbox`. At runtime, `claim_approval_for_dispatch` will **permanently return zero rows**.
3. **Semantic Blind Spots in Routine Ownership & Grants (`AUDIT-REV110-03`):** Assertions 58–60 in `verify_schema_drift()` only verify ownership and execution for `claim_approval_for_dispatch` and `create_approval`. Four of the six managed procedures (`assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`, and `reconcile_expired_class_c_outbox`) have zero ownership verification, five have zero execution grant verification, and `PUBLIC` execute revocations are unverified.
4. **Mislabeled Jitter Policy (`AUDIT-REV110-04`):** The documented formula $\\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\times \\text{random}(0.5, 1.5)$ is Symmetrical Multiplicative Jitter ($\\pm 50\\%$), not Full Jitter ($U(0, \text{cap})$).
5. **Liveness & Head-of-Line Blocking Hazards (`AUDIT-REV110-05`):** The 10-attempt cap permits cross-invocation head-of-line blocking when the top 10 candidates contend, and global FIFO allows high-volume tenants to monopolize queue dispatch.

---

## 2. Gate & Release Governance Status

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    INDEPENDENT AUDIT GOVERNANCE VERDICT                                      |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                                                                                              |
|                                       HOLD — REMEDIATION REQUIRED                                            |
|                                                                                                              |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

| Metric / Gateway | State | Authority / Governance Invariant |
| :--- | :--- | :--- |
| **Architecture Version** | **`V3.4.10 — FROZEN`** | Strict freeze; zero version bump to `V3.4.11` permitted |
| **Track 1 (Database Core & RLS)** | **`HOLD — REMEDIATION REQUIRED`** | Cannot progress to approval until Critical findings 01–02 are remediated |
| **Track 2 (Gateway & Cryptographic Protocol)** | **`BLOCKED`** | Blocked on Track 1 formal approval |
| **Track 3 (FastAPI Worker Runtime & Dispatch)** | **`BLOCKED`** | Blocked on Track 1 formal approval |
| **PostgreSQL Disposable Test Harness** | **`NOT AUTHORIZED`** | Zero live SQL/DDL/DML, zero containers, zero network connections |
| **Redis / Valkey Test Harness** | **`NOT AUTHORIZED`** | Zero live cache/broker operations |
| **Alembic Baseline Migration** | **`881bcb83d7fa (head)`** | Baseline migration head strictly preserved |
| **Code Modification Scope** | **`STRICTLY READ-ONLY AUDIT`** | 0 edits in `app/`, `tests/`, `migrations/`, `alembic/`; workspace is not a Git repo |

---

## 3. Finding-by-Finding Disposition (VERIF-REV110-01 through 10)

```
+───────────────────+──────────+──────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
| Finding ID        | Priority | Target Verification Property             | Independent Audit Evaluation                             | Audit Disposition           |
+───────────────────+──────────+──────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
| VERIF-REV110-01   | P0       | 3-arg claim routine signature            | Confirmed (TEXT, INTEGER, TEXT) across DDL, ALTER, GRANT | RESOLVED                    |
| VERIF-REV110-02   | P0       | 60-assertion verifier implementation     | 60 assertions defined, but contains syntax error (no UNION)| PARTIALLY RESOLVED (BLOCKED)|
| VERIF-REV110-03   | P2       | Queue index vs sort execution cost       | Distinguishes Top-N heapsort vs quicksort & trade-offs   | RESOLVED                    |
| VERIF-REV110-04   | P1       | Relation-lock compatibility & WFG scope  | RowShareLock compatible with ShareLock; theorem scoped   | RESOLVED                    |
| VERIF-REV110-05   | P1       | Lock order matrix modernization          | Purged Rev 1.7-1.9; synchronized Rev 1.10 inverted flow  | RESOLVED                    |
| VERIF-REV110-06   | P1       | 10-attempt cap & retry backoff policy    | Counterexample analyzed; retry backoff policy detailed   | RESOLVED                    |
| VERIF-REV110-07   | P2       | Obsolete schema column reconciliation    | Confirmed status & dispatch_attempt match DDL            | RESOLVED                    |
| VERIF-REV110-08   | P2       | Procedural parameter domain validation   | Confirmed IF ... NOT IN validation in SQL body           | RESOLVED                    |
| VERIF-REV110-09   | P2       | Subtransaction rollback & memory hygiene | Confirmed subtransaction releases lock, memory persists  | RESOLVED                    |
| VERIF-REV110-10   | P2       | Purge non-existent trigger reference     | Purged trg_enforce_approval_results; verified recon trg  | RESOLVED                    |
+───────────────────+──────────+──────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
```

---

## 4. Semantic Audit of the 60 Schema Verifier Assertions

Every assertion in `verify_schema_drift()` was evaluated against PostgreSQL 16.2+ system catalog semantics (`pg_catalog`):

| ID | Category | Target Object | Catalog Source | Semantic Property Evaluated | Expected Value | Failure / Remediation Behavior | Audit Assessment & Blind Spots |
|:---:|:---|:---|:---|:---|:---|:---|:---|
| **1** | `TABLE` | `approvals` | `information_schema.tables` | Table existence in schema public | `table_name = 'approvals'` | `CREATE TABLE public.approvals` | **SYNTAX ERROR (Missing UNION ALL after this line)** |
| **2** | `TABLE` | `approval_outbox` | `information_schema.tables` | Table existence in schema public | `table_name = 'approval_outbox'` | `CREATE TABLE public.approval_outbox` | **SYNTAX ERROR (Missing UNION ALL after this line)** |
| **3** | `TABLE` | `approval_worker_assignments` | `information_schema.tables` | Table existence in schema public | `table_name = 'approval_worker_assignments'` | `CREATE TABLE public.approval_worker_assignments` | **SYNTAX ERROR (Missing UNION ALL after this line)** |
| **4** | `TABLE` | `approval_results` | `information_schema.tables` | Table existence in schema public | `table_name = 'approval_results'` | `CREATE TABLE public.approval_results` | **SYNTAX ERROR (Missing UNION ALL after this line)** |
| **5** | `TABLE` | `operator_reconciliation_records` | `information_schema.tables` | Table existence in schema public | `table_name = 'operator_reconciliation_records'` | `CREATE TABLE public.operator_reconciliation_records`| **SYNTAX ERROR (Missing UNION ALL after this line)** |
| **6** | `TABLE` | `gateway_security_config` | `information_schema.tables` | Table existence in schema public | `table_name = 'gateway_security_config'` | `CREATE TABLE public.gateway_security_config` | **SYNTAX ERROR (Missing UNION ALL after this line)** |
| **7** | `TABLE` | `gateway_attestation_audit_records` | `information_schema.tables` | Table existence in schema public | `table_name = 'gateway_attestation_audit_records'` | `CREATE TABLE public.gateway_attestation_audit_records`| **SYNTAX ERROR (Missing UNION ALL after this line)** |
| **8** | `TABLE` | `system_actors` | `information_schema.tables` | Table existence in schema public | `table_name = 'system_actors'` | `CREATE TABLE public.system_actors` | Semantically valid existence check |
| **9** | `COLUMN` | `approvals.execution_binding_digest` | `information_schema.columns` | Column presence & NOT NULL | `is_nullable = 'NO'` | `ALTER TABLE public.approvals SET NOT NULL` | Verified |
| **10**| `COLUMN` | `approval_outbox.provider_capability_class`| `information_schema.columns` | Column presence & NOT NULL | `is_nullable = 'NO'` | `ALTER TABLE public.approval_outbox SET NOT NULL` | Verified |
| **11**| `COLUMN` | `operator_reconciliation_records.event_type` | `information_schema.columns` | Column presence & NOT NULL | `is_nullable = 'NO'` | `ALTER TABLE public.operator_reconciliation_records SET NOT NULL`| Verified |
| **12**| `COLUMN` | `operator_reconciliation_records.actor_identifier`| `information_schema.columns`| Column presence & NOT NULL | `is_nullable = 'NO'` | `ALTER TABLE public.operator_reconciliation_records SET NOT NULL`| Verified |
| **13**| `COLUMN` | `operator_reconciliation_records.outbox_id` | `information_schema.columns` | Column presence & NOT NULL | `is_nullable = 'NO'` | `ALTER TABLE public.operator_reconciliation_records SET NOT NULL`| Verified |
| **14**| `CONSTRAINT_CHECK` | `approvals.chk_approval_status` | `pg_constraint` / `pg_get_constraintdef` | Validated CHECK constraint AST | Exact 13-state regex pattern | `ALTER TABLE public.approvals ADD CONSTRAINT ...` | Verified exact AST decompilation |
| **15**| `CONSTRAINT_CHECK` | `approval_outbox.chk_outbox_status` | `pg_constraint` / `pg_get_constraintdef` | Validated CHECK constraint AST | Exact 11-state regex pattern | `ALTER TABLE public.approval_outbox ADD CONSTRAINT ...`| Verified exact AST decompilation |
| **16**| `CONSTRAINT_CHECK` | `operator_reconciliation_records.chk_reconciliation_event_type` | `pg_constraint` / `pg_get_constraintdef` | Validated CHECK constraint AST | Exact 3-state regex pattern | `ALTER TABLE public.operator_reconciliation_records ...`| Verified exact AST decompilation |
| **17**| `CONSTRAINT_CHECK` | `operator_reconciliation_records.chk_resolution_decision` | `pg_constraint` / `pg_get_constraintdef` | Validated CHECK constraint AST | Exact 4-state regex pattern | `ALTER TABLE public.operator_reconciliation_records ...`| Verified exact AST decompilation |
| **18**| `CONSTRAINT_UNIQUE`| `approvals.uq_approval_action` | `pg_constraint` (`contype = 'u'`) | Composite unique columns | `ARRAY['tenant_id', 'action_id']` | `ALTER TABLE public.approvals ADD CONSTRAINT ...` | Verified ordered array resolution |
| **19**| `CONSTRAINT_UNIQUE`| `approvals.uq_approval_execution` | `pg_constraint` (`contype = 'u'`) | Composite unique columns | `ARRAY['tenant_id', 'execution_id']` | `ALTER TABLE public.approvals ADD CONSTRAINT ...` | Verified ordered array resolution |
| **20**| `CONSTRAINT_UNIQUE`| `approval_worker_assignments.uq_execution_generation` | `pg_constraint` (`contype = 'u'`) | Composite unique columns | `ARRAY['tenant_id', 'execution_id', 'assignment_generation']` | `ALTER TABLE public.approval_worker_assignments ...` | Verified ordered array resolution |
| **21**| `CONSTRAINT_UNIQUE`| `approval_results.uq_results_execution` | `pg_constraint` (`contype = 'u'`) | Composite unique columns | `ARRAY['tenant_id', 'execution_id']` | `ALTER TABLE public.approval_results ADD CONSTRAINT ...` | Verified ordered array resolution |
| **22**| `CONSTRAINT_FK` | `approval_outbox.fk_outbox_composite` | `pg_constraint` (`contype = 'f'`) | Bidirectional composite FK | Source & Target `(tenant_id, approval_id)` + `confdeltype='r'` | `ALTER TABLE public.approval_outbox ADD CONSTRAINT ...` | Verified RESTRICT action |
| **23**| `CONSTRAINT_FK` | `approval_worker_assignments.fk_assignments_composite` | `pg_constraint` (`contype = 'f'`) | Bidirectional composite FK | Source & Target `(tenant_id, approval_id)` + `confdeltype='r'` | `ALTER TABLE public.approval_worker_assignments ...` | Verified RESTRICT action |
| **24**| `CONSTRAINT_FK` | `approval_results.fk_results_composite` | `pg_constraint` (`contype = 'f'`) | Bidirectional composite FK | Source & Target `(tenant_id, approval_id)` + `confdeltype='r'` | `ALTER TABLE public.approval_results ADD CONSTRAINT ...` | Verified RESTRICT action |
| **25**| `CONSTRAINT_FK` | `operator_reconciliation_records.fk_reconciliation_composite` | `pg_constraint` (`contype = 'f'`) | Bidirectional composite FK | Source & Target `(tenant_id, approval_id)` + `confdeltype='r'` | `ALTER TABLE public.operator_reconciliation_records ...`| Verified RESTRICT action |
| **26**| `INDEX` | `approval_outbox.idx_approval_outbox_queue` | `pg_index` / `pg_class` | Ordered keys & partial filter | Key cols: `[claim_lease_expires_at, status, provider_capability_class, dispatch_attempt]` | `CREATE INDEX idx_approval_outbox_queue ...` | Verified ordered keys & predicate expression |
| **27**| `INDEX` | `operator_reconciliation_records.idx_operator_reconciliation_unresolved` | `pg_index` / `pg_class` | Ordered keys & partial filter | Key cols: `[tenant_id, approval_id]`, predicate: `resolved_at IS NULL` | `CREATE INDEX idx_operator_reconciliation_unresolved ...`| Verified ordered keys & predicate expression |
| **28–35**| `RLS_FORCE` | 8 Core Tables | `pg_class` (`relrowsecurity` & `relforcerowsecurity`) | Forced RLS posture | Both booleans `true` | `ALTER TABLE public.<tbl> FORCE ROW LEVEL SECURITY` | Verified across all 8 tables |
| **36–43**| `RLS_POLICY` | 8 Tenant & Owner Policies | `pg_policy` (`polpermissive = false`) | Restrictive tenant isolation | `polname` match and restrictive mode | `CREATE POLICY <polname> AS RESTRICTIVE ...` | Blind spot: Does not verify WITH CHECK string contents |
| **44**| `TRIGGER` | `operator_reconciliation_records.trg_reconciliation_append_only` | `pg_trigger` / `pg_class` | Trigger presence & non-internal | `tgname = 'trg_reconciliation_append_only'` | `CREATE TRIGGER trg_reconciliation_append_only ...` | Verified |
| **45**| `TRIGGER_FUNCTION` | `enforce_append_only_reconciliation` | `pg_proc` | Trigger function existence | `proname = 'enforce_append_only_reconciliation'` | `CREATE FUNCTION enforce_append_only_reconciliation() ...`| Verified |
| **46–50**| `PROCEDURE_SIGNATURE`| 5 Managed Mutating Routines | `pg_proc` (`oidvectortypes(p.proargtypes)`) | Exact parameter type lists | Matches authoritative type vectors | `CREATE OR REPLACE FUNCTION public.<pname>(...)` | Verified |
| **51**| `PROCEDURE_SIGNATURE`| `claim_approval_for_dispatch` | `pg_proc` (`oidvectortypes(p.proargtypes)`) | 3-argument routine signature | `text, integer, text` | `CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT)` | Verified |
| **52–57**| `ROUTINE_SECURITY` | 6 Managed Routines | `pg_proc` (`prosecdef` & `proconfig`) | Security Definer & search path | `prosecdef = true` and `search_path=pg_catalog, extensions, pg_temp` | `ALTER FUNCTION ... SECURITY DEFINER SET search_path ...` | Verified search-path lockdown |
| **58**| `ROUTINE_OWNER` | `claim_approval_for_dispatch.owner` | `pg_proc` / `pg_roles` | Function owner verification | `rolname = 'agentops_queue_admin'` | `ALTER FUNCTION ... OWNER TO agentops_queue_admin` | Blind spot: Routines 46–50 ownership unverified |
| **59**| `ROUTINE_GRANT` | `claim_approval_for_dispatch.execute` | `has_function_privilege()` | Privilege verification | `EXECUTE` privilege for `agentops_dispatcher` | `GRANT EXECUTE ON FUNCTION ... TO agentops_dispatcher` | Blind spot: Routines 46–50 grants unverified |
| **60**| `ROUTINE_OWNER` | `create_approval.owner` | `pg_proc` / `pg_roles` | Function owner verification | `rolname = 'agentops_db_owner'` | `ALTER FUNCTION public.create_approval OWNER TO agentops_db_owner` | Blind spot: Routines 47–50 ownership unverified |

---

## 5. Role Provisioning & Least-Privilege Security Analysis

### 5.1 Provisioning of `agentops_queue_admin`
- **Role Attributes:** `NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`.
- **Schema & Table Grants:**
  - `GRANT USAGE ON SCHEMA public TO agentops_queue_admin;`
  - `GRANT SELECT, UPDATE ON public.approval_outbox, public.approvals, public.approval_worker_assignments TO agentops_queue_admin;`
  - `GRANT INSERT ON public.operator_reconciliation_records TO agentops_queue_admin;`
- **Ownership:** Owns `claim_approval_for_dispatch(TEXT, INTEGER, TEXT)` and `reconcile_expired_class_c_outbox(INTEGER)`.

### 5.2 The Critical RLS Self-Starvation Invariant (`AUDIT-REV110-02`)
A critical relational conflict exists between `NOBYPASSRLS`, `FORCE ROW LEVEL SECURITY`, and candidate discovery:
1. `public.approval_outbox` has `FORCE ROW LEVEL SECURITY`.
2. Policy `rls_approval_outbox_tenant_isolation` enforces:
   ```sql
   CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox 
   AS RESTRICTIVE FOR ALL TO PUBLIC 
   USING (tenant_id = current_setting('agentops.authenticated_tenant', true))
   WITH CHECK (tenant_id = current_setting('agentops.authenticated_tenant', true));
   ```
3. `agentops_queue_admin` does **NOT** possess `BYPASSRLS`. Under `FORCE ROW LEVEL SECURITY`, table owners and routine owners with `NOBYPASSRLS` are subject to RLS policies.
4. When `claim_approval_for_dispatch` runs, Step 3.1 executes:
   ```sql
   SELECT o.outbox_id, o.tenant_id, o.approval_id, ...
   FROM public.approval_outbox o
   WHERE ...
   ```
5. At Step 3.1, `agentops.authenticated_tenant` has not yet been set (it is only set at Step 3.2 after a candidate is discovered).
6. Because `current_setting('agentops.authenticated_tenant', true)` is `NULL`, the expression `tenant_id = NULL` evaluates to `NULL` (Falsy).
7. Under PostgreSQL `RESTRICTIVE` policy evaluation, all rows are hidden. The candidate query returns `NOT FOUND` immediately.
8. **Outcome:** `claim_approval_for_dispatch` will permanently return zero rows in runtime.

---

## 6. Complete Lock Acquisition Graph & Deadlock Invariant Audit

### 6.1 Routine Pairwise Lock Sequences
Every managed routine was audited to extract lock acquisition sequences:
- `create_approval`: Advisory Lock -> L1 (AccessShare) -> L2 (Insert) -> L3 (Insert) -> L6 (Insert audit).
- `assign_worker_to_approval`: L1 (AccessShare) -> L2 (FOR UPDATE) -> L3 (FOR UPDATE) -> L4 (UPDATE) -> L5 (FOR SHARE) -> L6 (Insert).
- `ingest_approval_result`: L1 (AccessShare) -> L2 (FOR UPDATE) -> L3 (FOR UPDATE) -> L4 (FOR SHARE) -> L5 (FOR SHARE) -> L6 (Insert).
- `resolve_ambiguous_class_c_approval`: L1 (AccessShare) -> L2 (FOR UPDATE) -> L3 (FOR UPDATE) -> L4 (UPDATE) -> L5 (FOR SHARE) -> L6 (Insert).
- `reconcile_expired_class_c_outbox`: L3 (SKIP LOCKED) -> L2 (SKIP LOCKED) -> L4 (UPDATE) -> L6 (Insert).
- `claim_approval_for_dispatch`: L3 (SKIP LOCKED) -> L2 (NOWAIT) -> L4 (NOWAIT) -> L5 (NOWAIT) -> In-place UPDATEs.

### 6.2 Deadlock Theorem Scope Boundaries
The scoped deadlock theorem in `GLOBAL_LOCK_INTERACTION_ANALYSIS.md` is valid strictly under the following assumptions:
1. **Workload Invariant:** Concurrent operations execute exclusively via the six managed routines.
2. **Lock Mode Invariant:** Zero concurrent operations acquire relation lock modes >= 4 (`ShareLock`, `ExclusiveLock`, `AccessExclusiveLock`).
3. **Tuple-Level Scope:** The guarantee out-degree = 0 applies solely to tuple locks.
4. **Exclusions:** Table-level locks on DDL (`ALTER TABLE`, `VACUUM FULL`) and external ad-hoc transactions are explicitly excluded.

---

## 7. Queue Liveness, Fairness, and Backoff Evaluation

### 7.1 Evaluation of the Six Liveness Scenarios

| Scenario | Architectural Mechanism | Audit Classification | Technical Rationale |
| :--- | :--- | :---: | :--- |
| **1. 10 Repeatedly Contended Items** | 10-attempt cap + in-memory array | **CONTRADICTED** | Function returns empty; next call restarts at item 1, repeating collisions. Candidate 11+ is starved across calls. |
| **2. Continuous Urgent Replenishment** | 120s aging promotion into Tier 1 | **CONDITIONAL** | Holds if and only if arrival rate < capacity and expired lease backlog is finite. |
| **3. Low-Priority (Tier 4) Starvation** | Fallback sorting band | **UNPROVEN / STARVATION-PRONE** | Tier 4 has no aging promotion; continuous traffic in Tiers 1–3 starves Tier 4 indefinitely. |
| **4. Multi-Tenant Global Queue** | Collation by `created_at ASC` | **UNPROVEN / DEFERRED** | A single bursty tenant with older timestamps monopolizes dispatch; tenant fairness deferred to Gateway. |
| **5. Repeated Dispatcher Restarts** | Lease expiry + retry counter | **PROVEN** | Class A/B leases expire and retry up to 3 times; Class C is strictly at-most-once. |
| **6. Worker Crash Post-Claim** | Lease expiration timestamp | **PROVEN** | Lease expires after 30s; outbox row transitions to expired retry band. |

### 7.2 Backoff Terminology & Specification Gaps
The formula documented in `CONCURRENCY_ANALYSIS.md`:
$$t_{\\text{wait}} = \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\times \\text{random}(0.5, 1.5)$$
- **Classification:** **Multiplicative Symmetrical Jitter (±50%)**, NOT Full Jitter.
- **Specification Defect:** Attempt counter ownership (dispatcher RAM vs Redis), reset triggers, and per-tenant backoff boundaries are omitted.

---

## 8. Cross-Document Consistency Audit

The 10 core documents were compared for cross-document consistency:

| Document Pair / Comparison | Status | Consistency Findings |
| :--- | :---: | :--- |
| `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` vs `REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | **IDENTICAL** | SHA-256 byte-for-byte identical (`97b1795e...`, 158,846 bytes). |
| `CORRECTED_SQL_CONTRACT.md` vs `CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | **CONSISTENT** | Routine signature and `agentops_queue_admin` ownership match 100%. |
| `CORRECTED_SQL_CONTRACT.md` vs `SCHEMA_VERIFIER_CONTRACT.md` | **INCONSISTENT** | `SCHEMA_VERIFIER_CONTRACT.md` documents 60 valid assertions, but SQL contract has syntax error in CTE. |
| `LOCK_ORDER_AND_TRANSACTION_MATRIX.md` vs `GLOBAL_LOCK_INTERACTION_ANALYSIS.md` | **CONSISTENT** | Both documents now reflect re-anchored hierarchy L0 -> L6 and scoped deadlock proof. |
| `CONCURRENCY_ANALYSIS.md` vs `CORRECTED_SQL_CONTRACT.md` | **CONSISTENT** | Both use `status`, `dispatch_attempt`, and 4-tier sorting. |

---

## 9. Comprehensive Adversarial Finding Inventory

```
+───────────────────+──────────+─────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
| Finding ID        | Severity | Location (File & Line)                  | Defect Summary                                           | Verification Verdict        |
+───────────────────+──────────+─────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
| AUDIT-REV110-01   | CRITICAL | SQL Contract: Lines 2106-2149           | Syntax Error: Missing UNION ALL between assertions 1-8   | NOT RESOLVED (BLOCKING)     |
| AUDIT-REV110-02   | CRITICAL | SQL Contract: Lines 71 & 326 / Step 3.1 | RLS Self-Starvation: NOBYPASSRLS hides candidates from o | NOT RESOLVED (BLOCKING)     |
| AUDIT-REV110-03   | HIGH     | SQL Contract: Lines 2780-2810           | Verifier Semantic Blind Spot: Routines 46-50 unverified  | PARTIALLY RESOLVED          |
| AUDIT-REV110-04   | MEDIUM   | Concurrency Analysis: Section 5.3       | Mislabeled Jitter: Multiplicative jitter named full jitter| PARTIALLY RESOLVED          |
| AUDIT-REV110-05   | MEDIUM   | Concurrency Analysis: Section 5.2       | Unproven Liveness: 10-attempt cap cross-invocation block | PARTIALLY RESOLVED          |
+───────────────────+──────────+─────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
```

---

### Detailed Audit Finding Analysis

#### `AUDIT-REV110-01`: SQL Syntax Error in `verify_schema_drift()`
- **Severity:** `CRITICAL`
- **Location:** [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L2106-L2149).
- **Evidence:**
  ```sql
  2106: SELECT 1 AS aid, 'TABLE'::TEXT AS atype, 'approvals'::TEXT AS aobj, ...
  2112: SELECT 2 AS aid, 'TABLE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj, ...
  2118: SELECT 3 AS aid, 'TABLE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj, ...
  ```
- **Technical Consequence:** PostgreSQL does not permit consecutive `SELECT` statements inside a CTE (`WITH assertions_suite AS (...)`) without set operators (`UNION ALL`). Executing the contract script raises:
  `ERROR: syntax error at or near "SELECT" (SQLSTATE 42601)`.
- **Required Remediation:** Insert `UNION ALL` before `SELECT 2 AS aid`, `SELECT 3 AS aid`, through `SELECT 8 AS aid`.

---

#### `AUDIT-REV110-02`: RLS Self-Starvation on Outbox Queue Worker
- **Severity:** `CRITICAL`
- **Location:** [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L71), Line 326, and Step 3.1 (Line 1850).
- **Evidence:**
  - `CREATE ROLE agentops_queue_admin WITH NOLOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;`
  - `ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;`
  - `CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox AS RESTRICTIVE FOR ALL TO PUBLIC USING (tenant_id = current_setting('agentops.authenticated_tenant', true));`
- **Technical Consequence:** `agentops_queue_admin` does not bypass RLS. `approval_outbox` has `FORCE RLS`. At Step 3.1, `agentops.authenticated_tenant` has not been set yet. The RLS policy evaluates `tenant_id = NULL` (Falsy), filtering out 100% of rows. `claim_approval_for_dispatch` will never return any work.
- **Required Remediation:** Grant `BYPASSRLS` to `agentops_queue_admin` (strictly bounded to the NOLOGIN routine owner), OR update the restrictive policy on `approval_outbox` to:
  `USING (CURRENT_USER = 'agentops_queue_admin' OR tenant_id = current_setting('agentops.authenticated_tenant', true))`.

---

#### `AUDIT-REV110-03`: Schema Verifier Semantic Blind Spots in Ownership and Grants
- **Severity:** `HIGH`
- **Location:** [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md#L2780-L2810).
- **Evidence:** Assertions 58–60 only test ownership of `claim_approval_for_dispatch` and `create_approval`, and `EXECUTE` on `claim_approval_for_dispatch`.
- **Technical Consequence:** Routines `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`, and `reconcile_expired_class_c_outbox` have zero ownership verification and zero grant verification. Unauthorized permissions or public execution could exist undetected.
- **Required Remediation:** Expand assertions or group them to assert ownership and permissions for all six managed routines.

---

## 10. Final Verification Manifest & Hash Verification

```
+───────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    AUDITED SOURCE DOCUMENTS SHA-256 MANIFEST                                      |
+───────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
""" + manifest_table + """
+───────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

---

## 11. Final Audit Verdict & Governance Conclusion

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                      FINAL AUDIT DECISION                                                    |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                                                                                              |
|                                       HOLD — REMEDIATION REQUIRED                                            |
|                                                                                                              |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

### Summary of Next Steps:
1. **Preserve Governance Freeze:** Architecture version remains **`V3.4.10 — FROZEN`**. Track 1 remains on **`HOLD — REMEDIATION REQUIRED`**. Tracks 2 and 3 remain **`BLOCKED`**.
2. **Remediate Critical Defects:**
   - Add missing `UNION ALL` operators between assertions 1–8 in `verify_schema_drift()`.
   - Resolve RLS candidate filtering on `approval_outbox` for `agentops_queue_admin`.
   - Expand routine ownership and permission verifier assertions.
   - Correct retry backoff terminology to Symmetrical Multiplicative Jitter.
3. **Re-Audit Required:** Following remediation of `AUDIT-REV110-01` and `AUDIT-REV110-02`, a follow-up verification audit must be conducted before Track 1 approval can be considered.
"""
    ]

    full_text = "".join(parts)
    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(full_text)
    print(f"Created {report_path}")

    shutil.copy2(report_path, artifact_path)
    print(f"Mirrored to {artifact_path}")

    with open(report_path, 'rb') as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    print(f"Report SHA-256: {sha}")
    print(f"Report size: {len(full_text)} bytes")

if __name__ == '__main__':
    create_audit_report()

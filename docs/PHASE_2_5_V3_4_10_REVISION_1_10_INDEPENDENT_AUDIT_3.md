# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
## Independent Audit 3 — Post-Remediation 2 Security, RLS Policy Composition, and SQL Contract Verification

**Document Version:** 1.10-AUDIT-3 (Authoritative Independent Adversarial Audit)  
**Date:** November 19, 2026  
**Auditor:** Independent Adversarial Security Auditor (External Reviewer)  
**Audit Target:** Revision 1.10 Post-Remediation 2 Candidate Specifications & Contracts  
**Track 1 Gate Verdict:** **`HOLD — REMEDIATION REQUIRED`** (Approval Denied)  
**Downstream Authorization:** **`Track 2: BLOCKED`** | **`Track 3: BLOCKED`**  
**Disposable Test Harnesses:** **`PostgreSQL Harness: NOT AUTHORIZED`** | **`Redis / Valkey Harness: NOT AUTHORIZED`**  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Audit Execution Boundary:** Static Forensic Specification Analysis Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Audit Verdict

An independent adversarial forensic audit has been conducted on the **Revision 1.10 Targeted Remediation 2** candidate across all nine authoritative architectural and SQL specification documents. The audit operated under strict epistemological skepticism, refusing to trust prior remediation claims, assertion counts, self-reported metrics, or hash manifests.

### The Good:
Engineering's decision to standardize all eight tenant isolation policies on explicit `AS PERMISSIVE` policies (Option 2) is **directionally correct**. Under PostgreSQL 16.2+ kernel RLS semantics (`src/backend/rewrite/rowsecurity.c`), row access evaluates as:

$$\text{AccessPermitted} = \left( \bigvee_{p \in \mathbf{P}_{\text{permissive}}} \text{qual}(p) \right) \land \left( \bigwedge_{r \in \mathbf{R}_{\text{restrictive}}} \text{qual}(r) \right)$$

By establishing permissive policies that natively evaluate to `FALSE` when `agentops.authenticated_tenant` is unset or empty, Option 2 eliminates the catastrophic 100% database lockout defect (`AUDIT-REV110-POST-01`) while properly rejecting the dangerous open-baseline model of `PUBLIC USING (true)` (Option 1). Furthermore, the SQL contracts mirror each other with 100% byte-for-byte SHA-256 identity (`7b8e5c195a9b329751b9e6585de5c351fe8e60c5c65908faf82edc13512f6ebd`), and the catalog drift verifier compiles cleanly with 80 `UNION ALL` set operators joining 81 deterministic assertions.

### The Critical Gaps (Why Track 1 Cannot Be Approved):
However, Targeted Remediation 2 introduced or failed to resolve several significant security, isolation, and documentation defects:
1. **Unintended Cross-Tenant Write Scope in Queue-Admin Policy (`AUDIT3-01`, High):** The queue-admin outbox exception is declared as a single policy `AS PERMISSIVE FOR ALL TO PUBLIC` with `USING (CURRENT_USER = 'agentops_queue_admin' OR ...)`. Because the policy scope is `FOR ALL`, the `USING` qualification applies to `UPDATE` and `DELETE` commands. This grants `agentops_queue_admin` the ability to target *any* tenant's outbox rows during an `UPDATE`. The `WITH CHECK` clause validates only the resulting row, meaning `agentops_queue_admin` can target Tenant B's rows while executing under Tenant A. The exception was only ever required for candidate discovery `SELECT`; declaring it `FOR ALL` violates the principle of least privilege.
2. **Post-Binding GUC Leakage Across Multiple Exit Paths (`AUDIT3-02`, High):** Remediation 2 added empty-string GUC resets (`PERFORM set_config('agentops.authenticated_tenant', '', true);`) only to early return paths *before* candidate acquisition. In Step 3.1b, `set_config` binds `agentops.authenticated_tenant` to the candidate's tenant. Every subsequent exit path (Step 3.3 parent not found, Step 3.3 parent unapproved, Step 3.4 no worker assignment, Step 3.5 worker inactive, Step 6 cryptographic tamper detected, and the final successful dispatch claim) **fails to reset the GUC**. Furthermore, `reconcile_expired_class_c_outbox` mutates the GUC in a cursor loop and exits with zero cleanup, leaving the last processed tenant active in the caller's session.
3. **Severe Cross-Document Contradictions in `ARCHITECTURE.md` (`AUDIT3-03`, Medium):** While the canonical SQL contract was updated, `PHASE_2_5_V3_4_10_ARCHITECTURE.md` was left with active contradictions: lines 373–447 still declare all eight policies as `AS RESTRICTIVE FOR ALL TO PUBLIC` using obsolete policy names, and lines 1492 and 2796 still grant execution of `reconcile_expired_class_c_outbox` to `agentops_dispatcher` and `agentops_runtime`, directly contradicting the scheduler-only lockdown.
4. **Semantic Blind Spots in Catalog Verifier Assertions (`AUDIT3-04`, Medium):** Assertion 36 checks `pg_get_expr(p.polqual, p.polrelid) ~* 'agentops_db_owner'`. This loose substring check passes mutations such as `USING (CURRENT_USER = 'agentops_db_owner' OR true)` or `USING (CURRENT_USER != 'agentops_db_owner')`. Crucially, Assertions 36–43 **do not check `polwithcheck` at all**, do not verify applicable roles (`polroles`), and do not check whether *additional* permissive policies exist that could broaden access via OR composition.
5. **Cross-Invocation Head-of-Line Contention Blocking (`AUDIT3-05`, Medium):** The 10-attempt discovery cap in `claim_approval_for_dispatch` bounds per-call latency to $O(1)$, but under concurrent load where the top 10 items in the queue have their parent approvals locked, all dispatchers scan the same 10 contested rows, hit contention, and return empty. Uncontended candidates at queue position 11+ are completely starved.

### Final Verdict:
**`TRACK 1: HOLD — REMEDIATION REQUIRED`**.  
The candidate is **REJECTED** for Track 1 gate sign-off. Remediation of Findings `AUDIT3-01` through `AUDIT3-07` is mandatory before another audit may be commissioned. Downstream Tracks 2 and 3 remain **BLOCKED**.

---

## 2. Scope & Audit Limitations

- **Forensic Static Boundary:** This audit inspected text specifications, SQL DDL statements, PL/pgSQL stored procedures, and PostgreSQL catalog interrogation queries. In strict adherence to Track 1 governance, **no live database connections, container runtimes, or disposable test harnesses were initialized.**
- **Epistemological Discipline:** Static analysis can verify syntax, relation-level lock modes, monotonic lock ordering, and procedural control flow. However, physical properties such as lock manager queue dynamics, clock skew under NTP drift, TCP socket cleanup across process crashes, and actual contention latency **cannot be proven by static text alone** and will require runtime verification if and when Track 1 approval is granted.
- **Scope of Analyzed Artifacts:** Exactly nine specification files in `c:\Users\Bhavani\Agent Op\agentops-platform\docs` were audited line-by-line.

---

## 3. Authoritative Source Manifest

| Document Name | File Path | File Size | SHA-256 Digest | Inspected Line Range |
|:---|:---|:---:|:---:|:---:|
| `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | 162,958 bytes | `7b8e5c195a9b329751b9e6585de5c351fe8e60c5c65908faf82edc13512f6ebd` | Lines 1–2,915 |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | 162,958 bytes | `7b8e5c195a9b329751b9e6585de5c351fe8e60c5c65908faf82edc13512f6ebd` | Lines 1–2,915 |
| `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md` | 72,212 bytes | `fd20405f25b0a11717b22f236e49a5be5bfeb56efb17fc1120661e0c17130cd4` | Lines 1–996 |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | 28,164 bytes | `e2b6ac0b9e32d35ea3422507a2ca81a6df795dcb6959c8c131259b147c81546f` | Lines 1–382 |
| `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md` | 28,964 bytes | `137584ec4115f345439bd499ef40d20214959553b5fd676636422780155fd54c` | Lines 1–385 |
| `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md` | 16,075 bytes | `efa502b5ead423647f64ac69abea3ea54e1fd40053c124794d9a4f8361998fc6` | Lines 1–188 |
| `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` | 15,242 bytes | `17e83a4839982352fa3ffe6b11bb82ab7688d0f41ac65e2f962a3747a451d392` | Lines 1–153 |
| `PHASE_2_5_V3_4_10_ARCHITECTURE.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md` | 185,797 bytes | `bab0fd4ae6988671ad5e16a7c9bca3c20aad9b6ab90721272ef0b812c94431ee` | Lines 1–3,566 |
| `PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_2_REPORT.md` | `c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_2_REPORT.md` | 83,583 bytes | `1b89b14a513d40c420f7d8bb8b168114f06ed73a25de70390b7aece6ccd16523` | Lines 1–1,024 |

---

## 4. Findings Summary by Severity

| Finding ID | Severity | Category | Summary Description | Impact / Blast Radius |
|:---|:---:|:---:|:---|:---|
| **AUDIT3-01** | **High** | RLS Policy Scope | Single `FOR ALL` policy on `approval_outbox` extends cross-tenant `USING` exception to `UPDATE` (and `DELETE`). | `agentops_queue_admin` can target any tenant's outbox rows during an update; exception is broader than read-only candidate discovery. |
| **AUDIT3-02** | **High** | Session State / GUC | Multiple post-binding exit paths in `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` leak `agentops.authenticated_tenant` into caller transaction. | Caller connection session retains specific tenant identity after failed steps or completed sweeps, risking cross-tenant pollution in pooled sessions. |
| **AUDIT3-03** | **Medium** | Documentation Drift | `PHASE_2_5_V3_4_10_ARCHITECTURE.md` contains obsolete `AS RESTRICTIVE` DDL and grants `reconcile_expired_class_c_outbox` to dispatcher and runtime. | Architectural source of truth contradicts canonical SQL contract, confusing operators and verifiers. |
| **AUDIT3-04** | **Medium** | Verifier Blind Spots | Assertions 36–43 perform loose substring checks on `polqual`, ignore `polwithcheck`, ignore `polroles`, and cannot detect rogue permissive policies. | Adversary or developer could introduce `WITH CHECK (true)` or an additional permissive bypass policy without triggering drift. |
| **AUDIT3-05** | **Medium** | Concurrency / Liveness | 10-attempt cap in `claim_approval_for_dispatch` causes cross-invocation head-of-line contention blocking. | Contention on top 10 rows completely starves dispatching of uncontended tasks at positions 11+ across all concurrent dispatchers. |
| **AUDIT3-06** | **Low** | Routine DDL Hardening | Contract routines lack individual explicit `REVOKE ALL ON FUNCTION ... FROM PUBLIC;` statements in Sections 8–13. | Functions rely on ambient default privileges; if deployed under different session defaults, routines could be exposed to `PUBLIC`. |
| **AUDIT3-07** | **Low** | Verifier Precision | Verifier omits deep checks for `indisvalid` on indexes, `convalidated` on check/FK constraints, `condeferrable` on unique constraints, and `prorettype` on functions. | Corrupted indexes, unvalidated constraints, or altered function return types would pass the verifier without detection. |


---

## 5. Audit A — Eight-Table RLS Correctness & Policy Composition

### 5.1 Deep Inspection of All Eight RLS Policies
The contract specifies eight RLS-protected tables in schema `public`. In accordance with Option 2, all eight policies are declared `AS PERMISSIVE FOR ALL TO PUBLIC`:

| Table Name | Policy Identifier | Mode | Cmd Scope | Target Role | USING Expression | WITH CHECK Expression | FORCE RLS |
|:---|:---|:---:|:---:|:---:|:---|:---|:---:|
| `public.gateway_security_config` | `rls_security_config_owner_only` | `PERMISSIVE` | `ALL` | `PUBLIC` | `CURRENT_USER = 'agentops_db_owner'` | `CURRENT_USER = 'agentops_db_owner'` | `YES` |
| `public.approvals` | `rls_approvals_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.approval_outbox` | `rls_approval_outbox_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `CURRENT_USER = 'agentops_queue_admin' OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.approval_worker_assignments` | `rls_approval_assignments_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.approval_results` | `rls_approval_results_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.operator_reconciliation_records` | `rls_operator_recon_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.system_actors` | `rls_system_actors_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |
| `public.gateway_attestation_audit_records` | `rls_attestation_audit_tenant_isolation` | `PERMISSIVE` | `ALL` | `PUBLIC` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')` | `YES` |

### 5.2 Complete Role-by-Table-by-Command Access Matrix

The table below reconstructs the effective capabilities of each database role, accounting for table grants (Section 4 DDL), table ownership, forced RLS, role attributes (`NOBYPASSRLS`), and RLS policy evaluation:

```
Role / Principal        | gateway_sec_config | approvals          | approval_outbox    | worker_assignments | approval_results   | operator_recon     | system_actors      | gateway_audit      
────────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────┼────────────────────
agentops_runtime        | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
agentops_dispatcher     | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
agentops_scheduler      | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
agentops_worker         | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
agentops_queue_admin    | DENIED (0 grant)   | SELECT, UPDATE     | SELECT (Cross-Tnt) | SELECT, UPDATE     | DENIED (0 grant)   | INSERT             | DENIED (0 grant)   | DENIED (0 grant)   
                        |                    | (Tnt-scoped only)  | UPDATE (Tnt-target)| (Tnt-scoped only)  |                    | (Append trigger)   |                    |                    
agentops_db_owner       | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   | ALL (Owner, RLS)   
                        | (Self-only)        | (Tnt-scoped only)  | (Tnt-scoped only)  | (Tnt-scoped only)  | (Tnt-scoped only)  | (Append trigger)   | (Tnt-scoped only)  | (Tnt-scoped only)  
Unauthorized App Role   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   | DENIED (0 grant)   
Superuser / BYPASSRLS   | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    | BYPASS (Global)    
```

#### Detailed Access Mechanics:
1. **Application Roles (`runtime`, `dispatcher`, `scheduler`, `worker`):** In Section 4, `REVOKE ALL ON ALL TABLES IN SCHEMA public FROM agentops_runtime, agentops_dispatcher, agentops_scheduler, agentops_worker, PUBLIC;` strips all direct table privileges. Even if RLS policies evaluate to `TRUE`, direct `SELECT`, `INSERT`, `UPDATE`, or `DELETE` attempts by these roles fail with PostgreSQL SQLSTATE `42501` (`insufficient_privilege`). All application interactions *must* traverse the six authorized `SECURITY DEFINER` routines.
2. **Dedicated Routine Owner `agentops_queue_admin`:** Possesses `NOLOGIN`, `NOINHERIT`, and `NOBYPASSRLS`. Possesses explicit table grants for `SELECT, UPDATE` on `approval_outbox`, `approvals`, `approval_worker_assignments`, and `INSERT` on `operator_reconciliation_records`. Because RLS is forced (`FORCE ROW LEVEL SECURITY`), all queries executed as `agentops_queue_admin` are strictly evaluated through RLS quals.
3. **Table Owner `agentops_db_owner`:** Owns all 8 tables. However, because `FORCE ROW LEVEL SECURITY` is applied to all 8 tables, `agentops_db_owner` cannot bypass RLS when executing DML statements unless it is granted `BYPASSRLS` (which Section 2 explicitly normalizes to `NOBYPASSRLS`). When executing `create_approval`, `agentops_db_owner` is bound by `tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')`.

### 5.3 Risk of Multi-Policy Permissive Composition
In PostgreSQL, permissive policies combine via **logical OR**:

$$\text{Qual}_{\text{permissive}} = \text{qual}(p_1) \lor \text{qual}(p_2) \lor \dots \lor \text{qual}(p_k)$$

- If any rogue, legacy, or extension-created permissive policy exists on a table (e.g. `CREATE POLICY rls_open ON public.approvals AS PERMISSIVE USING (true);`), that single policy will grant access to all rows regardless of the strict tenant clause in `rls_approvals_tenant_isolation`.
- **Audit Verification:** We inspected the entire DDL in Section 6. Exactly eight `CREATE POLICY` statements exist in schema `public`—exactly one per table. Zero additional permissive policies exist in the contract.
- **Verifier Vulnerability:** However, the schema drift verifier (`verify_schema_drift()`, Category 8) only checks that each expected canonical policy *exists*; **it does not assert that the total number of policies on each table is exactly 1.** A mutated database containing an extra bypass policy would pass all 81 assertions undetected.

---

## 6. Audit B — Queue-Admin Exception Threat Model

### 6.1 Policy Analysis on `public.approval_outbox`
The canonical policy on `approval_outbox` is:

```sql
CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
AS PERMISSIVE FOR ALL TO PUBLIC
USING (
    CURRENT_USER = 'agentops_queue_admin'
    OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
)
WITH CHECK (
    tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
);
```

### 6.2 Detailed Command Scope & Privilege Matrix for `agentops_queue_admin`

| Command | Applicable RLS Qual Clause | Effective Evaluation for `agentops_queue_admin` | Granted in DDL? | Operational Risk / Threat Assessment |
|:---|:---:|:---|:---:|:---|
| **`SELECT`** | `USING` | `TRUE` (Evaluates `CURRENT_USER = 'agentops_queue_admin'`) | **YES** | **Authorized:** Allows candidate discovery (`SELECT ... FROM approval_outbox FOR UPDATE SKIP LOCKED`) across all tenants before tenant GUC is known. |
| **`UPDATE`** | `USING` (Existing Row) + `WITH CHECK` (New Row) | `USING`: **`TRUE`** (Targets any tenant row!)<br>`WITH CHECK`: Enforces `tenant_id = authenticated_tenant` | **YES** | **HIGH RISK (Finding AUDIT3-01):** When updating, `USING` determines which existing rows are visible for modification. Because `USING` evaluates to `TRUE`, `agentops_queue_admin` can target *any* tenant's outbox row. If `authenticated_tenant` is set to Tenant A, it can target a Tenant B outbox row! |
| **`INSERT`** | `WITH CHECK` (New Row) | Enforces `tenant_id = authenticated_tenant` | **NO** | Zero direct table grant in Section 4. If granted, inserts would still be restricted to the authenticated tenant. |
| **`DELETE`** | `USING` (Existing Row) | **`TRUE`** (Targets any tenant row!) | **NO** | Zero direct table grant in Section 4. However, PostgreSQL does NOT apply `WITH CHECK` to `DELETE`. If `DELETE` were granted in the future, `agentops_queue_admin` could delete any tenant's rows. |

### 6.3 Trace of SQL Statements in `claim_approval_for_dispatch`
We traced every SQL statement in `claim_approval_for_dispatch` that touches `approval_outbox`:
1. **Statement 1 (Step 3.1, Candidate Discovery):**
   ```sql
   SELECT * INTO v_outbox
   FROM public.approval_outbox o
   WHERE o.status = 'pending_claim' ...
   ORDER BY ... LIMIT 1 FOR UPDATE SKIP LOCKED;
   ```
   *RLS Evaluation:* Uses `USING`. Evaluates to `TRUE` via `CURRENT_USER = 'agentops_queue_admin'`. Selects top candidate across all tenants. **Valid and intended.**
2. **Statement 2 (Step 3.3, Parent Failure Update):**
   ```sql
   UPDATE public.approval_outbox
   SET status = 'failed', failure_reason = 'PARENT_APPROVAL_NOT_FOUND', ...
   WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
   ```
   *RLS Evaluation:* Uses `USING` and `WITH CHECK`. Notice that `v_tenant_id` is explicitly in the `WHERE` clause AND `agentops.authenticated_tenant` was set to `v_tenant_id` in Step 3.1b.
3. **Statement 3 (Step 3.4 & 3.5, Worker Failure Updates):**
   ```sql
   UPDATE public.approval_outbox SET status = 'failed' ... WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
   ```
   *RLS Evaluation:* Explicit `WHERE tenant_id = v_tenant_id` matches GUC.
4. **Statement 4 (Step 6, Cryptographic Tamper Failure Update):**
   ```sql
   UPDATE public.approval_outbox SET status = 'failed' ... WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
   ```
   *RLS Evaluation:* Explicit `WHERE tenant_id = v_tenant_id` matches GUC.
5. **Statement 5 (Step 7, Claim Lease State Transition):**
   ```sql
   UPDATE public.approval_outbox
   SET status = 'claimed', claim_lease_expires_at = v_lease_expiry, ...
   WHERE outbox_id = v_outbox.outbox_id AND tenant_id = v_tenant_id;
   ```
   *RLS Evaluation:* Explicit `WHERE tenant_id = v_tenant_id` matches GUC.

### 6.4 Threat Model Verdict on Finding `AUDIT3-01`
While all five `UPDATE` statements inside `claim_approval_for_dispatch` explicitly filter by `AND tenant_id = v_tenant_id`, **the policy itself provides no defense-in-depth on the write path.**
- Because the policy is declared `FOR ALL`, any rogue query, extension, or auxiliary procedure executed by `agentops_queue_admin` can target any tenant's existing rows for an `UPDATE`.
- Furthermore, because `approval_outbox` references `approvals(tenant_id, approval_id)` via a composite foreign key, an attempt to alter `tenant_id` from Tenant B to Tenant A would fail FK validation unless a matching `approval_id` exists in Tenant A. However, in-place corruption of other fields (e.g. marking Tenant B's outbox row as `failed` while running in Tenant A context) is permitted by the policy.
- **Remediation Mandate:** Split the policy into two distinct permissive policies:
  1. `rls_approval_outbox_queue_read`: `AS PERMISSIVE FOR SELECT TO PUBLIC USING (CURRENT_USER = 'agentops_queue_admin')`
  2. `rls_approval_outbox_tenant_isolation`: `AS PERMISSIVE FOR ALL TO PUBLIC USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')) WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))`
  Under this split, `agentops_queue_admin` enjoys cross-tenant read privileges *strictly* for `SELECT`, while all write operations (`UPDATE`, `DELETE`) are strictly constrained to the authenticated tenant at the policy layer.

---

## 7. Audit C — SECURITY DEFINER Identity Matrix

### 7.1 Authoritative Managed Routine Identity Inventory

| Routine Name | Invoking Role (`SESSION_USER`) | Routine Owner | Effective Execution User (`CURRENT_USER`) | Function Identity Guard | Fixed `search_path` | Public Execute Status | Authorized Execute Role |
|:---|:---:|:---:|:---:|:---|:---:|:---:|:---:|
| `create_approval` | `agentops_runtime` | `agentops_db_owner` | `agentops_db_owner` | `SESSION_USER = 'agentops_runtime'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_runtime` |
| `assign_worker_to_approval` | `agentops_scheduler` | `agentops_db_owner` | `agentops_db_owner` | `SESSION_USER = 'agentops_scheduler'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_scheduler` |
| `ingest_approval_result` | `agentops_runtime` | `agentops_db_owner` | `agentops_db_owner` | `SESSION_USER = 'agentops_runtime'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_runtime` |
| `resolve_ambiguous_class_c_approval`| `agentops_runtime` | `agentops_db_owner` | `agentops_db_owner` | `SESSION_USER = 'agentops_runtime'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_runtime` |
| `reconcile_expired_class_c_outbox` | `agentops_scheduler` | `agentops_queue_admin` | `agentops_queue_admin` | `SESSION_USER = 'agentops_scheduler'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_scheduler` |
| `claim_approval_for_dispatch` | `agentops_dispatcher` | `agentops_queue_admin` | `agentops_queue_admin` | `SESSION_USER = 'agentops_dispatcher'` | `pg_catalog, extensions, pg_temp` | `REVOKED` | `agentops_dispatcher` |

### 7.2 Identity Guard vs. Grant Consistency
1. **Verification of Routine Identity Guards:**
   Every one of the six routines enforces an explicit assertion at Step 1:
   ```sql
   IF SESSION_USER IS DISTINCT FROM '<authorized_role>' THEN
       RAISE EXCEPTION 'UNAUTHORIZED_CALLER: ...', SESSION_USER USING ERRCODE = '42501';
   END IF;
   ```
   This ensures that even if a role acquires `EXECUTE` privilege through an accidental grant, the routine fails closed immediately upon execution.
2. **Scheduler Authorization on `reconcile_expired_class_c_outbox`:**
   - In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` line 1519, the grant is strictly `TO agentops_scheduler;`.
   - In `verify_schema_drift()`, Assertion 68 verifies `has_function_privilege('agentops_scheduler', p.oid, 'EXECUTE')`, and Assertion 80 verifies that `agentops_worker`, `agentops_dispatcher`, and `agentops_runtime` are denied execute.
   - **Contradiction (Finding AUDIT3-03):** In `PHASE_2_5_V3_4_10_ARCHITECTURE.md` lines 1492 and 2796, the text still states `GRANT EXECUTE ON FUNCTION public.reconcile_expired_class_c_outbox(INTEGER) TO agentops_dispatcher, agentops_runtime;`. This documentation drift must be resolved.

### 7.3 Indirect Privilege Escalation & Call Chaining Analysis
We examined the PL/pgSQL body of all six routines for indirect execution risks:
- None of the six routines invoke another managed routine.
- None of the six routines invoke dynamic SQL (`EXECUTE format(...)`).
- All cryptographic functions (`digest()`, `convert_to()`, `encode()`) and utility functions (`clock_timestamp()`, `gen_random_uuid()`) resolve to `pg_catalog` or `extensions` via fixed `search_path = pg_catalog, extensions, pg_temp`.
- A caller executing `claim_approval_for_dispatch` cannot indirectly trigger `create_approval` or `assign_worker_to_approval`.


---

## 8. Audit D — Tenant GUC Lifecycle Trace & Isolation Analysis

### 8.1 Trace of `claim_approval_for_dispatch` Execution Paths

We traced `agentops.authenticated_tenant` from invocation through every single exit path:

```
Step / Line | Engine Operation / State Transition     | GUC State Before Step   | GUC State After Step    | Cleanup Status / Risk
────────────┼─────────────────────────────────────────┼─────────────────────────┼─────────────────────────┼──────────────────────────────────────────
Entry (L41) | Function entered by agentops_dispatcher | NULL / Unset            | NULL / Unset            | Initial state
L67         | Attempt count > 10 (Budget exhausted)   | NULL / Unset            | Set to ''               | Explicit cleanup performed
L121        | Candidate SELECT returns NOT FOUND      | NULL / Unset            | Set to ''               | Explicit cleanup performed
L125-126    | Candidate acquired; v_tenant_id bound   | NULL / Unset            | Set to v_tenant_id      | Context bound to candidate tenant!
L148        | Step 3.3 Parent approval NOT FOUND      | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L161        | Step 3.3 Parent status != 'approved'    | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L186        | Step 3.4 Worker assignment NOT FOUND    | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L211        | Step 3.5 System worker NOT FOUND        | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L219-224    | Subxact caught 55P03 lock contention    | Equal to v_tenant_id    | Reverted to NULL        | Kernel AtSubAbort_GUC() reverts subxact
L230        | Post-loop: v_candidate_found = FALSE    | NULL / Unset            | Set to ''               | Explicit cleanup performed
L263        | Step 6 Cryptographic tamper detected    | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
L298        | Final Step 7: Successful claim return   | Equal to v_tenant_id    | Equal to v_tenant_id    | LEAK! GUC NOT RESET BEFORE RETURN!
```

### 8.2 Forensic Analysis of Finding `AUDIT3-02`
1. **Cosmetic Nature of Remediation 2 Cleanup:**
   Remediation 2 placed `PERFORM set_config('agentops.authenticated_tenant', '', true);` at lines 67, 121, and 230. However:
   - At line 67, no candidate has been acquired; `authenticated_tenant` was never set.
   - At line 121, candidate query returned `NOT FOUND`; `authenticated_tenant` was never set.
   - At line 230, candidate loop exited without acquiring a valid candidate; any subtransactions were aborted, so `authenticated_tenant` was already reverted by PostgreSQL kernel rollback.
2. **Post-Binding Exit Paths Left Completely Uncleaned:**
   - Once Step 3.1b executes (`PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`), the subtransaction commits, promoting the GUC assignment to the outer transaction!
   - If any validation failure occurs subsequently (parent approval missing, worker assignment expired, worker revoked, or cryptographic HMAC mismatch), the function records failure in the database, returns a failure record to the dispatcher, and executes `RETURN;` at lines 148, 161, 186, 211, or 263.
   - **In not one of these five paths is `set_config` called!**
   - Even on a **successful claim** (line 298), the function executes `RETURN QUERY SELECT ...` and exits **without resetting the GUC**!
3. **Trace of `reconcile_expired_class_c_outbox`:**
   In `reconcile_expired_class_c_outbox`, the procedure iterates through expired Class C outbox items across multiple tenants. Inside the loop, it executes `PERFORM set_config('agentops.authenticated_tenant', r.tenant_id, true);`. When the loop finishes, **it exits with zero GUC cleanup.** The caller session (`agentops_scheduler`) is left with `agentops.authenticated_tenant` bound to whichever tenant was processed in the final iteration!

### 8.3 Custom GUCs, Transaction Isolation, and Authorization Identity
- **Transaction-Local vs. Session-Level:**
  The third argument to `set_config('param', 'val', is_local)` controls whether the parameter applies to the current transaction (`is_local = true`) or persists across the entire connection session (`is_local = false`). In all six routines, `is_local = true` is correctly supplied.
  - When the calling client transaction commits or rolls back, PostgreSQL's transaction manager (`AtEOXact_GUC()`) automatically restores all transaction-local parameters to their pre-transaction values.
  - **However, if the client connection pool executes `claim_approval_for_dispatch` within an explicit transaction block (`BEGIN; ... COMMIT;`), any statements executed *after* the claim function within that same transaction block inherit `agentops.authenticated_tenant = v_tenant_id`.**
- **Authorization Identity Fallacy:**
  A GUC parameter is **configuration state, not an authenticated security principal.** Any role with connection access can issue `SET agentops.authenticated_tenant = 'victim_tenant';`. If database security relied solely on the caller setting this parameter truthfully, an attacker could spoof any tenant.
  - In Phase 2.5, **authorization is verified cryptographically at the Gateway TCB** via HMAC attestation digests (`p_gateway_attestation_hmac`), not by trusting the GUC.
  - The GUC acts solely as a transaction-local *filter parameter* for PostgreSQL RLS rewriter expressions (`tenant_id = nullif(current_setting(...))`).
  - Nonetheless, failing to reset this filter parameter creates session cross-contamination risks when connections are reused across tasks.

---

## 9. Audit E — All-81-Assertion Verifier Coverage Matrix & Adversarial Mutation Analysis

### 9.1 All-81-Assertion Deep Catalog Interrogation Matrix

| ID Range | Category Name | Assertions Count | Deep Catalog Table | Specific Catalog Fields Evaluated | Target Structural Invariant |
|:---:|:---|:---:|:---|:---|:---|
| **1–8** | `TABLE` | 8 | `information_schema.tables` | `table_schema = 'public'`, `table_name` | Physical presence of all 8 core tables |
| **9–13** | `COLUMN` | 5 | `information_schema.columns` | `column_name`, `is_nullable = 'NO'` | Critical non-nullable integrity columns |
| **14–17** | `CONSTRAINT_CHECK` | 4 | `pg_constraint`, `pg_class` | `contype = 'c'`, `pg_get_constraintdef()` | Canonical regex for status/event enums |
| **18–21** | `CONSTRAINT_UNIQUE` | 4 | `pg_constraint`, `pg_attribute` | `contype = 'u'`, unnested `conkey` arrays | Composite uniqueness boundaries |
| **22–25** | `CONSTRAINT_FK` | 4 | `pg_constraint`, `pg_class` | `contype = 'f'`, `pg_get_constraintdef()` | Composite CASCADE and RESTRICT foreign keys |
| **26–27** | `INDEX` | 2 | `pg_indexes` | `schemaname`, `tablename`, `indexdef` regex | Partial queue and reconciliation indexes |
| **28–35** | `RLS_FORCE` | 8 | `pg_class`, `pg_namespace` | `relrowsecurity = true`, `relforcerowsecurity = true` | Universal forced RLS across all 8 tables |
| **36–43** | `RLS_POLICY` | 8 | `pg_policy`, `pg_class` | `polname`, `polcmd = '*'`, `polpermissive = true`, `polqual` | Permissive tenant isolation & queue admin exemption |
| **44–45** | `TRIGGER` | 2 | `pg_trigger`, `pg_proc` | `tgname`, `tgenabled = 'O'`, `prosecdef = true`, `proconfig` | Append-only immutability trigger & handler |
| **46–51** | `PROCEDURE_SIGNATURE` | 6 | `pg_proc`, `pg_namespace` | `oidvectortypes(p.proargtypes)` | Exact argument type vectors for all 6 routines |
| **52–57** | `ROUTINE_SECURITY` | 6 | `pg_proc` | `prosecdef = true`, `proconfig` search_path | SECURITY DEFINER & fixed search_path lockdown |
| **58–63** | `ROUTINE_OWNER` | 6 | `pg_proc`, `pg_roles` | `proowner = r.oid`, `r.rolname` | Ownership verification for all 6 routines |
| **64–69** | `ROUTINE_GRANT_EXECUTE` | 6 | `pg_proc` | `has_function_privilege(role, p.oid, 'EXECUTE')` | Authorized execution grants for all 6 routines |
| **70–75** | `ROUTINE_REVOKE_PUBLIC` | 6 | `pg_proc` | `NOT has_function_privilege('public', p.oid, 'EXECUTE')` | Complete PUBLIC execute revocation |
| **76–81** | `ROUTINE_RESTRICT_UNAUTHORIZED` | 6 | `pg_proc` | `NOT has_function_privilege(unauth, p.oid, 'EXECUTE')` | Privilege isolation blocking unauthorized roles |

### 9.2 Adversarial Mutation Analysis (Paper Testing of Incorrect Catalog States)

We conducted a systematic adversarial mutation analysis across all 15 categories to identify incorrect database states that would successfully pass the verifier:

```
Category / Assertion Range   | Adversarial Mutation (Incorrect State)                       | Verifier Evaluation | Catalog Blind Spot Identified
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 1: TABLE (1..8)          | Table exists but has completely wrong columns, wrong types, | PASSES (adverse)    | Inspects only information_schema.tables; ignores column
                             | or is declared UNLOGGED (`relpersistence = 'u'`).            |                     | types, constraints, and persistence attributes.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 2: COLUMN (9..13)        | Column exists and is NOT NULL, but datatype is INT instead   | PASSES (adverse)    | Checks only is_nullable = 'NO'; does not assert data_type
                             | of expected UUID or TEXT digest format.                      |                     | or udt_name.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 3: CHECK (14..17)        | Check constraint was added with NOT VALID (`convalidated=f`),| PASSES (adverse)    | Does not check con.convalidated = true. An unvalidated
                             | allowing existing invalid rows in the table.                 |                     | constraint passes.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 4: UNIQUE (18..21)       | Unique constraint is DEFERRABLE INITIALLY DEFERRED,          | PASSES (adverse)    | Does not check con.condeferrable or condeferred. A
                             | allowing intra-transaction unique violations.                |                     | deferrable constraint passes.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 5: FK (22..25)           | Foreign key constraint is marked NOT VALID (`convalidated=f`)| PASSES (adverse)    | Checks pg_get_constraintdef() text, which matches even
                             | and is not enforced against existing rows.                   |                     | when convalidated = false!
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 6: INDEX (26..27)        | Index build failed during CREATE INDEX CONCURRENTLY, leaving | PASSES (adverse)    | Queries pg_indexes view, which omits pg_index.indisvalid!
                             | index corrupted and unusable (`indisvalid = false`).         |                     | An invalid index passes.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 7: RLS_FORCE (28..35)    | FORCE RLS is set, but table has 0 policies attached.         | PASSES (adverse)    | Checks relforcerowsecurity in isolation; does not assert
                             |                                                              |                     | that valid policies actually exist on the table.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 8: RLS_POLICY (36..43)   | (1) Assertion 36: USING (CURRENT_USER != 'agentops_db_owner')| PASSES (adverse)    | (1) Loose regex substring matching (~* 'agentops_db_owner')
                             | (2) Policy has WITH CHECK (true), allowing cross-tenant write| PASSES (adverse)    | (2) Checks only p.polqual; completely ignores polwithcheck!
                             | (3) Extra permissive bypass policy added to table.           | PASSES (adverse)    | (3) Checks expected policy exists; does not check count = 1.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 9: TRIGGER (44..45)      | Trigger event modified from BEFORE UPDATE OR DELETE to       | PASSES (adverse)    | Checks only tgname and tgenabled='O'; does not verify
                             | AFTER INSERT, permitting mutations to succeed before firing! |                     | tgtype bits (BEFORE vs AFTER, UPDATE vs INSERT).
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 10: SIGNATURE (46..51)   | Function return type altered from TABLE (...) to VOID or INT.| PASSES (adverse)    | Checks only proargtypes via oidvectortypes(); completely
                             |                                                              |                     | ignores prorettype!
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 11: SECURITY (52..57)    | Routine is SECURITY DEFINER, but written in untrusted C      | PASSES (adverse)    | Checks prosecdef and search_path; ignores prolang (e.g.
                             | extension or Python instead of plpgsql.                      |                     | plpgsql vs c).
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 12: OWNER (58..63)       | Owner role agentops_queue_admin granted SUPERUSER or         | PASSES (adverse)    | Checks p.proowner role name; does not verify that the owner
                             | BYPASSRLS directly in pg_roles.                              |                     | role retains NOBYPASSRLS in pg_roles!
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 13: GRANTS (64..69)      | Role granted EXECUTE WITH GRANT OPTION, permitting it to     | PASSES (adverse)    | has_function_privilege() returns true regardless of
                             | delegate execute privileges to unauthorized roles.           |                     | whether grant option is held.
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 14: REVOKE (70..75)      | PUBLIC execute revoked, but an intermediate group role       | PASSES (adverse)    | Only checks pseudo-role 'public'.
                             | granted execute to all database users.                       |                     |
─────────────────────────────┼──────────────────────────────────────────────────────────────┼─────────────────────┼──────────────────────────────────────────────────────────
Cat 15: RESTRICT (76..81)    | New application role agentops_auditor created and granted    | PASSES (adverse)    | Hardcoded role list checks only 2 or 3 predefined roles;
                             | execute on claim_approval_for_dispatch.                      |                     | blind to newly added application roles.
```

### 9.3 Evaluation of Assertion 36
In Remediation 2, Assertion 36 was modified to:
```sql
AND pg_catalog.pg_get_expr(p.polqual, p.polrelid) ~* 'agentops_db_owner'
```
- **Auditor Evaluation:** This modification resolved the syntax error (`SQLSTATE 42601`).
- **Semantic Weakness:** However, searching for `'agentops_db_owner'` via case-insensitive regex substring matching is semantically fragile. A policy defined as `USING (CURRENT_USER = 'agentops_db_owner' OR true)` or `USING (CURRENT_USER != 'agentops_db_owner')` or `USING (false AND CURRENT_USER = 'agentops_db_owner')` matches `~* 'agentops_db_owner'` and passes. The verifier should normalize whitespace and assert the exact canonical expression `^CURRENT_USER = 'agentops_db_owner'$`.


---

## 10. Audit F — Concurrency, Lock Ordering, and Epistemological Fairness Analysis

### 10.1 Reconstructed Lock Acquisition Hierarchy
The system defines a global monotonic hierarchy:

$$\mathbf{L0:} \text{External Replay Ledger (Redis/Valkey)} \prec \mathbf{L1:} \text{gateway\_security\_config} \prec \mathbf{L2:} \text{approvals} \prec \mathbf{L3:} \text{approval\_outbox} \prec \mathbf{L4:} \text{approval\_worker\_assignments} \prec \mathbf{L5:} \text{system\_actors} \prec \mathbf{L6:} \text{Append Targets}$$

- Mutating procedures (`create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`) strictly respect this order: acquiring L2 row locks before L3, and L3 before L4.
- In `reconcile_expired_class_c_outbox`, the two-stage protocol acquires L2 (`approvals`) row lock with `SKIP LOCKED`, then L3 (`approval_outbox`) row lock with `SKIP LOCKED`, strictly adhering to L2 $\prec$ L3.

### 10.2 Queue Consumer Inverted Lock Order & Zero Out-Degree Deadlock Avoidance
In `claim_approval_for_dispatch`, physical lock acquisition executes:

$$\mathbf{L3} (\text{approval\_outbox}) \longrightarrow \mathbf{L2} (\text{approvals}) \longrightarrow \mathbf{L4} (\text{approval\_worker\_assignments}) \longrightarrow \mathbf{L5} (\text{system\_actors})$$

- This reverses the canonical order between L2 and L3.
- **Deadlock Avoidance Analysis:** Deadlock freedom is achieved dynamically because `claim_approval_for_dispatch` **never enters a blocking wait state**:
  1. Step 3.1 acquires L3 via `FOR UPDATE SKIP LOCKED`. If the row is locked, PostgreSQL skips it with zero wait.
  2. Steps 3.2, 3.4, and 3.5 acquire L2, L4, and L5 using `NOWAIT`.
  3. If another transaction holds the L2 row, PostgreSQL immediately raises SQLSTATE `55P03` (`lock_not_available`).
  4. The PL/pgSQL subtransaction exception handler traps `55P03`, rolling back the internal subtransaction and **instantly releasing the L3 row lock**.
  5. In the transaction Wait-For Graph (WFG), transaction $T_{\text{claim}}$ never has an outgoing edge ($T_{\text{claim}} \to T_j$).
  6. Because its out-degree is identically 0, $T_{\text{claim}}$ cannot participate in a directed wait cycle.
- **Verdict on Deadlock Avoidance:** **PROVEN BY STATIC LOGIC.**

### 10.3 The 10-Attempt Cap & Head-of-Line Contention Starvation (`AUDIT3-05`)
While deadlock freedom is established, **queue liveness under contention is vulnerable**:
1. `claim_approval_for_dispatch` enforces a hard cap: `v_candidate_attempt_count <= 10`.
2. Suppose the queue contains 50 items. Items 1 through 10 are valid tasks whose parent approvals happen to be temporarily locked by long-running transactions (or stuck in external review).
3. Dispatcher 1 enters `claim_approval_for_dispatch`. It evaluates Item 1, hits `NOWAIT` contention (`55P03`), rolls back, appends Item 1 to `v_excluded_outbox_ids`, and evaluates Item 2.
4. It repeats this for Items 1 through 10. At attempt 11, the loop terminates (`v_candidate_attempt_count > 10`), and Dispatcher 1 returns empty.
5. Concurrently, Dispatcher 2, Dispatcher 3, and Dispatcher 4 execute `claim_approval_for_dispatch`. Each starts with an empty `v_excluded_outbox_ids = '{}'`.
6. Every dispatcher evaluates the exact same 10 contested candidates, hits contention on all 10, exhausts its 10-attempt budget, and returns empty.
7. Items 11 through 50—which may be completely free and uncontended—**are never evaluated by any dispatcher.**
8. **Verdict:** The 10-attempt cap guarantees $O(1)$ bounded per-call latency, but **induces cross-invocation head-of-line blocking**. Queue progress at the system level is only **CONDITIONAL** on the absence of persistent contention on the top 10 queue items.

### 10.4 Tenant Fairness Under Global FIFO
The queue candidate query orders rows as:
```sql
ORDER BY
    CASE ... END ASC, -- Priority Tiering (Tiers 1-4)
    COALESCE(o.claim_lease_expires_at, o.created_at) ASC,
    o.created_at ASC,
    o.tenant_id ASC,
    o.approval_id ASC
```
- Because queue order is global FIFO across all tenants, a high-volume tenant submitting 500 tasks will completely fill Tiers 2 and 3.
- All active dispatchers will service this tenant's tasks until exhausted, effectively starving low-volume tenants who submitted tasks moments later.
- Without Deficit Round-Robin (DRR) or per-tenant partitioning, **Multi-Tenant Fairness is UNPROVEN.**

---

## 11. Audit G — Cross-Document Consistency Matrix

| Consistency Vector | Inspected Specifications | Finding / Alignment Status | Impact |
|:---|:---|:---|:---:|
| **Canonical Contract SHA-256 Equivalence** | `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`<br>`PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` | **PASS (100% Identical):** Both files have identical byte size (162,958 bytes) and identical SHA-256: `7b8e5c195a9b329751b9e6585de5c351fe8e60c5c65908faf82edc13512f6ebd`. | Neutral |
| **RLS Policy Mode Consistency** | `CORRECTED_SQL_CONTRACT.md` vs. `ARCHITECTURE.md` | **FAIL (Finding AUDIT3-03):** Contract declares all 8 policies `AS PERMISSIVE`. `ARCHITECTURE.md` lines 373–447 still declare all 8 policies `AS RESTRICTIVE` using obsolete names. | Medium |
| **Reconcile Routine Grant Consistency** | `CORRECTED_SQL_CONTRACT.md` vs. `ARCHITECTURE.md` | **FAIL (Finding AUDIT3-03):** Contract restricts grant strictly to `agentops_scheduler`. `ARCHITECTURE.md` lines 1492 & 2796 still grant execute to `agentops_dispatcher, agentops_runtime`. | Medium |
| **Schema Verifier Assertions Count** | `SCHEMA_VERIFIER_CONTRACT.md` vs. `CORRECTED_SQL_CONTRACT.md` | **PASS:** Both define exactly 81 assertions joined by 80 `UNION ALL` operators across 15 categories. | Neutral |
| **Claim Procedure Signature Consistency** | `CORRECTED_SQL_CONTRACT.md` vs. `CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` | **PASS:** Both define `public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT DEFAULT NULL)` returning 10 columns. | Neutral |
| **Lock Hierarchy Ordering** | `LOCK_ORDER_AND_TRANSACTION_MATRIX.md` vs. `GLOBAL_LOCK_INTERACTION_ANALYSIS.md` | **PASS:** Both consistently specify monotonic hierarchy L0 $\prec$ L1 $\prec$ L2 $\prec$ L3 $\prec$ L4 $\prec$ L5 $\prec$ L6. | Neutral |
| **Governance Status Declarations** | All 9 Documents | **PASS:** All documents consistently state `V3.4.10 — FROZEN`, `881bcb83d7fa (head)`, and Track 1 `HOLD`. | Neutral |

---

## 12. Static vs. Runtime Proof Classification

To maintain epistemological integrity, the architectural properties of Phase 2.5 are categorized into formal verification boundaries:

| Architectural Property | Static Text Proof Status | Runtime Testing Dependency | Formal Epistemological Category |
|:---|:---:|:---:|:---|
| **SQL Syntax & Compilation** | Evaluated by Static Parser | Verified upon execution in engine | **PROVEN BY STATIC LOGIC** |
| **Relation Lock Compatibility** | Proved via PostgreSQL lmgr matrix | Zero relation conflicts among DML | **PROVEN BY STATIC LOGIC** |
| **Tuple-Level Deadlock Freedom** | Proved via zero out-degree WFG | Verified under concurrent load | **PROVEN BY STATIC LOGIC** |
| **Composite FK & Unique Constraints** | Proved via catalog definitions | Verified by duplicate inserts | **PROVEN BY STATIC LOGIC** |
| **Option 2 Fail-Closed Tenant Isolation** | Proved via qual formula evaluation | Verified by unauthenticated queries | **PROVEN BY STATIC LOGIC** |
| **At-Most-Once Delivery (Class C)** | Proved via `dispatch_attempt = 0` | Verified under lease expiry | **PROVEN BY STATIC LOGIC** |
| **At-Least-Once Delivery (Class A/B)** | Conditional on worker health | Requires network failure testing | **CONDITIONAL** |
| **Queue Progress (System Level)** | Conditional on non-contention | Requires contention benchmark | **CONDITIONAL** |
| **Queue Starvation Freedom (Item Level)**| Unproven under 10-attempt cap | Fails under persistent contention | **UNPROVEN** |
| **Multi-Tenant Fairness** | Unproven under global FIFO | Fails under burst ingestion | **UNPROVEN** |
| **Lease Expiry Reclaim** | Statically defined clock interval | Depends on NTP drift bounds | **REQUIRES RUNTIME VALIDATION** |
| **Dispatcher Crash Recovery** | Proved via ProcKill backend cleanup | Depends on connection pool behavior | **REQUIRES RUNTIME VALIDATION** |

---

## 13. Required Remediation (Mandatory Prior to Approval)

To achieve Track 1 sign-off, engineering must complete **Targeted Remediation 3**:

1. **Remediate Queue-Admin Policy Scope (`AUDIT3-01`):**
   Replace the single `FOR ALL` policy on `public.approval_outbox` with two distinct policies:
   ```sql
   -- Cross-tenant candidate discovery strictly for SELECT
   CREATE POLICY rls_approval_outbox_queue_read ON public.approval_outbox
   AS PERMISSIVE FOR SELECT TO PUBLIC
   USING (CURRENT_USER = 'agentops_queue_admin');

   -- Absolute tenant isolation for all commands (including UPDATE and DELETE)
   CREATE POLICY rls_approval_outbox_tenant_isolation ON public.approval_outbox
   AS PERMISSIVE FOR ALL TO PUBLIC
   USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))
   WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''));
   ```
2. **Implement Universal GUC Cleanup Across All Exit Paths (`AUDIT3-02`):**
   In `claim_approval_for_dispatch`, ensure that every failure exit path after Step 3.1b (lines 148, 161, 186, 211, 263) and the final successful return (line 298) explicitly execute:
   ```sql
   PERFORM set_config('agentops.authenticated_tenant', '', true);
   ```
   Similarly, add a GUC reset at the exit of `reconcile_expired_class_c_outbox`.
3. **Synchronize `PHASE_2_5_V3_4_10_ARCHITECTURE.md` (`AUDIT3-03`):**
   Update lines 373–447 to reflect Option 2 `AS PERMISSIVE` policies and canonical policy names. Update lines 1492 and 2796 to restrict `reconcile_expired_class_c_outbox` execution grant strictly to `agentops_scheduler`.
4. **Harden Verifier Policy Assertions (`AUDIT3-04`):**
   In `verify_schema_drift()`, update Assertion 36 to match the exact string `^CURRENT_USER = 'agentops_db_owner'$`. Update Assertions 36–43 to assert that `p.polwithcheck` matches the expected expression. Add an assertion verifying that each table has exactly the expected count of permissive policies (preventing rogue bypass policies).
5. **Mitigate Head-of-Line Contention (`AUDIT3-05`):**
   Document operational dispatcher backoff and recommend V3.5 architecture (such as randomized candidate offset or per-tenant partitioning) to mitigate HOL contention across invocations.
6. **Add Explicit Individual Function Revocations (`AUDIT3-06`):**
   Append `REVOKE ALL ON FUNCTION public.<func>(...) FROM PUBLIC;` immediately after each function creation in Sections 8–13 of the contract.
7. **Harden Verifier Catalog Checks (`AUDIT3-07`):**
   Update index assertions to inspect `pg_index.indisvalid = true`, and check `con.convalidated = true` on check constraints and foreign keys.

---

## 14. Track 1 Approval Recommendation

### Verdict: **`HOLD — REMEDIATION REQUIRED`**

Engineering has made commendable progress in adopting Option 2 permissive policies and building the comprehensive 81-assertion verifier. However, the discovery of the **overly broad write scope on the queue-admin outbox policy (`AUDIT3-01`)**, **uncleaned post-binding GUC leakage across all failure and success paths (`AUDIT3-02`)**, and **active contradictions in `ARCHITECTURE.md` (`AUDIT3-03`)** represents real security and operational debt.

In accordance with enterprise risk standards:
- **Track 1 Gate:** **`HOLD`** (Do not approve).
- **Track 2 (Worker Runtime Integration):** **`BLOCKED`**.
- **Track 3 (Production Deployment):** **`BLOCKED`**.
- **Runtime Testing:** **`NOT AUTHORIZED`**. Zero containers, zero live database connections.
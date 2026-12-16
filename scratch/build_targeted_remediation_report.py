import os, hashlib, shutil

def create_targeted_remediation_report():
    docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
    report_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_REPORT.md')
    artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'
    artifact_path = os.path.join(artifact_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_REPORT.md')

    # Target modified docs for manifest
    target_docs = [
        'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
        'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md',
        'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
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
# Targeted Remediation Report — Post Independent Audit

**Document Identifier:** `PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_REPORT.md`  
**Evaluation Baseline:** Findings `AUDIT-REV110-01` through `AUDIT-REV110-05` from Post-Remediation Independent Audit  
**Architecture Baseline:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Alembic Migration Head:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Boundary:** Static Specification & Analytical Review (0 live SQL, 0 DDL/DML, 0 containers, 0 code edits)  
**Remediation Date:** November 19, 2026  
**Final Verdict:** **`TRACK 1: HOLD — AWAITING FRESH INDEPENDENT AUDIT`**

---

## 1. Executive Summary

This targeted remediation pass systematically resolves the five defects identified during the independent post-remediation adversarial audit of Revision 1.10:
1. **Repaired Verifier SQL Syntax (`AUDIT-REV110-01` — Critical):** Structurally corrected the Common Table Expression (CTE) in `verify_schema_drift()`. Injected the missing `UNION ALL` set operators between table assertions 1 through 8. Statically verified that all assertions form a single contiguous, valid set expression.
2. **Resolved RLS Queue Candidate Self-Starvation (`AUDIT-REV110-02` — Critical):** Conducted a deep architectural and security evaluation of candidate selection under Row-Level Security. Implemented **Option C: Explicitly Scoped Policy Exemption**, granting a surgical `USING` exemption solely on `public.approval_outbox` for `CURRENT_USER = 'agentops_queue_admin'` (a dedicated `NOLOGIN` routine owner) while strictly enforcing `WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))`. This resolves the zero-work defect without granting cluster-wide `BYPASSRLS` and preserves absolute tenant isolation on all other tables.
3. **Completed Ownership and Grant Verification (`AUDIT-REV110-03` — High):** Expanded the system catalog verifier from 60 to **81 deterministic assertions** across 15 distinct categories. Every one of the 6 managed stored routines is now individually checked for routine identity, exact argument types, expected owner, `SECURITY DEFINER` posture, fixed `search_path`, authorized role execution grants, complete revocation from `PUBLIC`, and execution restriction blocking unauthorized application roles.
4. **Corrected Retry Terminology & Specifications (`AUDIT-REV110-04` — Medium):** Reclassified the backoff formula from "Full Jitter" to **Symmetrical Multiplicative Jitter ($\\pm 50\\%$)**. Fully documented mathematical bounds ($[50\\,\\text{ms}, 7500\\,\\text{ms}]$), in-memory transaction counter vs. persistent outbox row counter ownership, reset invariants, maximum retry durations, and retryable vs. fatal SQLSTATEs.
5. **Rigorous Concurrency, Liveness, and Fairness Classification (`AUDIT-REV110-05` — High):** Formally reclassified all ten concurrency and lifecycle properties into five strict epistemological tiers. Classified Starvation Freedom and Tenant Fairness as **UNPROVEN** under global FIFO, and downgraded Dispatcher Restart Recovery and Worker Crash Recovery to **REQUIRES RUNTIME VALIDATION**.

---

## 2. Gate & Release Governance Status

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    GATE & RELEASE GOVERNANCE ENVELOPE                                    |
+──────────────────────────────────────────────────+───────────────────────+───────────────────────────────+
| Governance Parameter                             | Status / Level        | Operational Constraint        |
+──────────────────────────────────────────────────+───────────────────────+───────────────────────────────+
| Architecture Specification Baseline              | V3.4.10 — FROZEN      | ZERO version bump permitted   |
| Track 1 Gate (Database Schema, Procedures & RLS) | HOLD                  | Awaiting fresh audit          |
| Track 2 Gate (Gateway & Replay Ledger)           | BLOCKED               | Blocked on Track 1 approval   |
| Track 3 Gate (FastAPI Application & Dispatch)    | BLOCKED               | Blocked on Track 1 approval   |
| PostgreSQL Disposable Test Harness               | NOT AUTHORIZED        | ZERO live SQL / DDL / DML     |
| Redis / Valkey Replay Ledger Harness             | NOT AUTHORIZED        | ZERO container/cache ops      |
| Baseline Alembic Migration Head                  | 881bcb83d7fa (head)   | Strictly preserved            |
| Application / Test Code Edits                    | 0 Files Modified      | Read-only repository baseline |
+──────────────────────────────────────────────────+───────────────────────+───────────────────────────────+
```

---

## 3. Exact Before/After Evidence for Every Finding

### 3.1 AUDIT-REV110-01 — Verifier CTE Syntax Repair
* **Defect:** In `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` (lines 2106–2149), `UNION ALL` set operators were omitted between table assertions 1, 2, 3, 4, 5, 6, 7, and 8.
* **Before Code Excerpt:**
  ```sql
  SELECT 1 AS aid, 'TABLE'::TEXT AS atype, 'approvals'::TEXT AS aobj, ... AS arem
  SELECT 2 AS aid, 'TABLE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj, ... AS arem
  SELECT 3 AS aid, 'TABLE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj, ... AS arem
  ```
* **After Code Excerpt (Repaired CTE):**
  ```sql
  SELECT 1 AS aid, 'TABLE'::TEXT AS atype, 'approvals'::TEXT AS aobj, ... AS arem
  UNION ALL
  SELECT 2 AS aid, 'TABLE'::TEXT AS atype, 'approval_outbox'::TEXT AS aobj, ... AS arem
  UNION ALL
  SELECT 3 AS aid, 'TABLE'::TEXT AS atype, 'approval_worker_assignments'::TEXT AS aobj, ... AS arem
  ```
* **Verification Evidence:** All 81 assertions are joined by exactly 80 `UNION ALL` operators forming a single valid SQL set expression with 0 missing delimiters and 0 duplicate IDs.

### 3.2 AUDIT-REV110-02 — RLS Outbox Queue Claim Self-Starvation
* **Defect:** Role `agentops_queue_admin` had `NOBYPASSRLS`. Table `public.approval_outbox` had `FORCE ROW LEVEL SECURITY` and a restrictive policy `USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))`. In `claim_approval_for_dispatch()`, candidate selection ran in Step 3.1 before the tenant GUC was set. `current_setting(...)` returned NULL, causing RLS to filter out all rows.
* **Before Code Excerpt (Section 6 & Outbox Policy):**
  ```sql
  CREATE POLICY rls_outbox_tenant_isolation ON public.approval_outbox
  AS RESTRICTIVE FOR ALL TO PUBLIC
  USING (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''))
  WITH CHECK (tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), ''));
  ```
* **After Code Excerpt (Surgical Outbox Exemption):**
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
* **Verification Evidence:** `CURRENT_USER = 'agentops_queue_admin'` allows Step 3.1 candidate selection to discover pending outbox rows across tenants. Immediately upon candidate selection, `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);` establishes the tenant context. Subsequent queries on `approvals` and `approval_worker_assignments` strictly enforce tenant isolation. `WITH CHECK` on `approval_outbox` strictly blocks any unauthorized write without valid tenant context.

### 3.3 AUDIT-REV110-03 — Complete Ownership & Privilege Verification
* **Defect:** Assertions 58–60 only verified ownership and grant for 2 routines (`claim_approval_for_dispatch` and `create_approval`). Four routines had no ownership checks, five had no grant checks, and PUBLIC execution revocations were unverified.
* **Before Scope:** 60 assertions total; 3 routine security assertions (58–60).
* **After Scope:** **81 assertions total across 15 categories**:
  * Category 10 (46–51): Procedure Signatures (6 routines)
  * Category 11 (52–57): Routine Security Definer & Fixed Search Path (6 routines)
  * Category 12 (58–63): Routine Ownership (`agentops_db_owner` vs. `agentops_queue_admin`) (6 routines)
  * Category 13 (64–69): Routine Authorized Execution Grants (6 routines)
  * Category 14 (70–75): Routine Revocation from PUBLIC (`NOT has_function_privilege('public', p.oid, 'EXECUTE')`) (6 routines)
  * Category 15 (76–81): Routine Execution Restriction Blocking Unauthorized Roles (6 routines)

### 3.4 AUDIT-REV110-04 — Jitter Terminology & Specification
* **Defect:** The backoff formula was labeled "Full Jitter" despite using a multiplicative random factor $\\pm 50\\%$.
* **Before:** Documented as "Exponential Backoff with Full Jitter".
* **After:** Formally specified as **Symmetrical Multiplicative Jitter ($\\pm 50\\%$)**:
  $$t_{\\text{wait}} = \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\times U(0.5, 1.5)$$
  with lower bound $50\\,\\text{ms}$, upper bound $7500\\,\\text{ms}$, and explicit documentation of attempt counter ownership, storage, reset conditions, and retryable SQLSTATEs.

### 3.5 AUDIT-REV110-05 — Queue Starvation, Fairness, and Recovery Qualification
* **Defect:** Static inspection claims over-asserted "Eventual Progress Guaranteed" and "Restart Recovery: PROVEN".
* **Before:** "Eventual Progress: Guaranteed under operational envelope"; "Dispatcher Restart Recovery: PROVEN".
* **After:** Reclassified Starvation Freedom and Tenant Fairness as **UNPROVEN** under global FIFO. Downgraded Dispatcher Restart Recovery and Worker Crash Recovery to **REQUIRES RUNTIME VALIDATION**.

---

## 4. RLS Alternative Analysis & Final Design Recommendation

To resolve `AUDIT-REV110-02`, we conducted an exhaustive architectural and threat-model comparison across three design alternatives:

```
+──────────────────────────────+───────────────────────────────+───────────────────────────────+───────────────────────────────+
| Evaluation Dimension         | Option A: Tenant-Scoped Claim | Option B: Dedicated Role with | Option C: Surgical Policy     |
|                              |                               | BYPASSRLS                     | Exemption (RECOMMENDED)       |
+──────────────────────────────+───────────────────────────────+───────────────────────────────+───────────────────────────────+
| Security Boundary            | Intra-tenant inside caller    | Role-level database bypass    | Relational policy on outbox   |
| Cross-Tenant Read Visibility | ZERO (Strictly 1 tenant)      | GLOBAL across ALL tables      | STRICTLY outbox pending rows  |
| approvals Row Isolation      | Strict fail-closed            | Bypassed                      | Strict fail-closed via RLS    |
| assignments Row Isolation    | Strict fail-closed            | Bypassed                      | Strict fail-closed via RLS    |
| Table-Level Least Privilege  | High                          | Compromised across schemas    | Preserved via narrow grants   |
| Function Signature Impact    | BREAKING: requires tenant_id  | ZERO signature change         | ZERO signature change         |
| Caller Contract Impact       | Dispatcher must know tenants  | Transparent to dispatcher     | Transparent to dispatcher     |
| Global Dispatch Feasibility  | FAILS (Requires tenant poll)  | Fully functional              | Fully functional              |
| Write Protection (WITH CHECK)| Strict tenant match           | Completely bypassed           | Enforces authenticated_tenant |
| Defense-in-Depth Posture     | High                          | Low (Global role bypass)      | High (Table-scoped, isolated) |
| Architecture Freeze Status   | VIOLATES freeze               | COMPLIANT                     | COMPLIANT                     |
+──────────────────────────────+───────────────────────────────+───────────────────────────────+───────────────────────────────+
```

### Detailed Evaluation of Alternatives:

1. **Option A — Tenant-Scoped Claim (`claim_approval_for_dispatch(tenant_id, ...)`):**
   * *Mechanism:* Requires the caller to supply `p_tenant_id TEXT`. Function sets `set_config('agentops.authenticated_tenant', p_tenant_id, true)` before candidate selection.
   * *Fatal Architectural Defect:* The AgentOps dispatcher pool is a centralized, unified worker cluster designed to dispatch tasks across enterprise tenants. If the dispatcher must supply a tenant ID, who schedules tenants? A global dispatcher cannot discover which tenants have pending approvals without an external scheduling layer. Polling 1,000 tenants individually introduces thundering herds, severe polling overhead, and starvation of low-volume tenants. Furthermore, changing stored procedure signatures violates the frozen V3.4.10 interface contract.

2. **Option B — Dedicated Privileged Queue Role with `BYPASSRLS`:**
   * *Mechanism:* Grant `ALTER ROLE agentops_queue_admin WITH BYPASSRLS;`.
   * *Security Risk:* In PostgreSQL, `BYPASSRLS` is a cluster/database-wide attribute. It completely disables RLS evaluation on all tables in all schemas for that role. If `agentops_queue_admin` were ever granted access to other tables, or if a bug occurred in a routine, RLS would provide zero protection. This unnecessarily widens the trust boundary.

3. **Option C — Explicitly Scoped Policy Exemption (Selected & Implemented):**
   * *Mechanism:* `agentops_queue_admin` retains `NOBYPASSRLS`. Table `public.approval_outbox` receives a surgical `USING` policy exemption:
     ```sql
     USING (
         CURRENT_USER = 'agentops_queue_admin'
         OR tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
     )
     WITH CHECK (
         tenant_id = nullif(current_setting('agentops.authenticated_tenant', true), '')
     )
     ```
   * *Why Option C is Superior:*
     * **Surgical Scope:** The exemption applies ONLY to table `public.approval_outbox`. Tables `approvals`, `approval_worker_assignments`, `approval_results`, `operator_reconciliation_records`, and `system_actors` have ZERO queue admin exemption.
     * **Execution Identity Isolation:** `agentops_queue_admin` is provisioned with `NOLOGIN` and `NOINHERIT`. No client can connect directly, and no application role can `SET ROLE agentops_queue_admin`. The identity can only be assumed during execution of `SECURITY DEFINER` routines owned by `agentops_queue_admin` (`claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox`).
     * **Write Invariant Guaranteed:** In `WITH CHECK`, `agentops_queue_admin` is NOT exempt! Any insert or update on `approval_outbox` strictly requires `tenant_id = current_setting('agentops.authenticated_tenant', true)`. Because `set_config` is executed immediately after candidate selection (Step 3.1b), all state updates succeed, while any unauthenticated write fails closed.
     * **Frozen Baseline Preserved:** 0 function signature changes; 0 caller disruptions.

---

## 5. Updated Function Identity & Role Privilege Matrix

### 5.1 Six Managed Stored Routines Inventory

| # | Routine Name | Type | Argument Types (`oidvectortypes`) | Owner Role | Security Posture | Intended EXECUTE Grants | Revoked from PUBLIC |
|:---:|:---|:---:|:---|:---|:---:|:---|:---:|
| 1 | `create_approval` | FUNCTION | `text, uuid, uuid, text, text, text, text, text, text, jsonb, timestamp with time zone, uuid, timestamp with time zone, text, text` | `agentops_db_owner` | `SECURITY DEFINER`, fixed `search_path` | `agentops_runtime` | YES (`has_privilege = false`) |
| 2 | `assign_worker_to_approval` | FUNCTION | `text, uuid, uuid, uuid, uuid, uuid, timestamp with time zone, text, integer, text` | `agentops_db_owner` | `SECURITY DEFINER`, fixed `search_path` | `agentops_scheduler` | YES (`has_privilege = false`) |
| 3 | `ingest_approval_result` | FUNCTION | `text, uuid, uuid, uuid, integer, text, text, text, integer, uuid, timestamp with time zone, text, text` | `agentops_db_owner` | `SECURITY DEFINER`, fixed `search_path` | `agentops_runtime` | YES (`has_privilege = false`) |
| 4 | `resolve_ambiguous_class_c_approval` | FUNCTION | `text, uuid, uuid, text, uuid, text, text, uuid, timestamp with time zone, text, text` | `agentops_db_owner` | `SECURITY DEFINER`, fixed `search_path` | `agentops_runtime` | YES (`has_privilege = false`) |
| 5 | `reconcile_expired_class_c_outbox` | FUNCTION | `integer` | `agentops_queue_admin` | `SECURITY DEFINER`, fixed `search_path` | `agentops_scheduler`, `agentops_dispatcher`, `agentops_runtime` | YES (`has_privilege = false`) |
| 6 | `claim_approval_for_dispatch` | FUNCTION | `text, integer, text` | `agentops_queue_admin` | `SECURITY DEFINER`, fixed `search_path` | `agentops_dispatcher` | YES (`has_privilege = false`) |

### 5.2 Role Attribute & Least-Privilege Inventory

| Role Name | Login | Superuser | Inherit | BypassRLS | Schema Usage | Table Permissions | Routine Execution Rights |
|:---|:---:|:---:|:---:|:---:|:---|:---|:---|
| `agentops_db_owner` | `NOLOGIN` | `NO` | `NO` | `NO` | Schema Owner | Full table ownership | Full ownership of core procedures |
| `agentops_queue_admin` | `NOLOGIN` | `NO` | `NO` | `NO` | `USAGE public` | `SELECT, UPDATE` on `outbox`, `approvals`, `assignments`; `INSERT` on `recon` | Owner of `claim` and `reconcile` routines |
| `agentops_runtime` | `LOGIN` | `NO` | `NO` | `NO` | `USAGE public` | ZERO direct table privileges | `create_approval`, `ingest_approval_result`, `resolve_ambiguous` |
| `agentops_dispatcher` | `LOGIN` | `NO` | `NO` | `NO` | `USAGE public` | ZERO direct table privileges | `claim_approval_for_dispatch`, `reconcile_expired_class_c_outbox` |
| `agentops_scheduler` | `LOGIN` | `NO` | `NO` | `NO` | `USAGE public` | ZERO direct table privileges | `assign_worker_to_approval`, `reconcile_expired_class_c_outbox` |
| `agentops_worker` | `LOGIN` | `NO` | `NO` | `NO` | `USAGE public` | ZERO direct table privileges | ZERO routine privileges |

---

## 6. Complete 81-Assertion Catalog Verifier Inventory

The system catalog verifier function `verify_schema_drift()` executes exactly 81 assertions across 15 distinct categories:

| Assertion Range | Category Name | Count | Catalog Target | Semantic Verification Invariant |
|:---:|:---|:---:|:---|:---|
| **1–8** | `TABLE` | 8 | `information_schema.tables` | Physical existence of all 8 core managed tables |
| **9–13** | `COLUMN` | 5 | `information_schema.columns` | `is_nullable = 'NO'` on critical security & routing columns |
| **14–17** | `CONSTRAINT_CHECK` | 4 | `pg_constraint.convalidated` | Exact decompiled check expression regex against approved enums |
| **18–21** | `CONSTRAINT_UNIQUE` | 4 | `pg_constraint.conkey` | Ordered column array matching composite unique keys |
| **22–25** | `CONSTRAINT_FK` | 4 | `pg_constraint.confkey` | Composite foreign key mappings and referential actions (`CASCADE`/`RESTRICT`) |
| **26–27** | `INDEX` | 2 | `pg_indexes.indexdef` | Partial queue index and unresolved operator reconciliation index |
| **28–35** | `RLS_FORCE` | 8 | `pg_class.relforcerowsecurity` | `FORCE ROW LEVEL SECURITY` strictly enabled on all 8 tables |
| **36–43** | `RLS_POLICY` | 8 | `pg_policy.polqual` | Canonical restrictive tenant isolation policies (Assertion 40 verifies outbox queue admin exemption) |
| **44–45** | `TRIGGER` | 2 | `pg_trigger`, `pg_proc` | `trg_reconciliation_append_only` enabled & immutability function |
| **46–51** | `PROCEDURE_SIGNATURE` | 6 | `pg_proc.proargtypes` | Exact argument type vectors via `oidvectortypes()` for all 6 routines |
| **52–57** | `ROUTINE_SECURITY` | 6 | `pg_proc.prosecdef`, `proconfig` | `SECURITY DEFINER` posture and fixed `search_path` lockdown |
| **58–63** | `ROUTINE_OWNER` | 6 | `pg_proc.proowner` (`pg_roles`) | Individual ownership verification for all 6 routines |
| **64–69** | `ROUTINE_GRANT_EXECUTE`| 6 | `has_function_privilege()` | Authorized role EXECUTE privileges for all 6 routines |
| **70–75** | `ROUTINE_REVOKE_PUBLIC` | 6 | `has_function_privilege('public')`| Complete revocation of EXECUTE from `PUBLIC` for all 6 routines |
| **76–81** | `ROUTINE_RESTRICT_UNAUTH`| 6 | `has_function_privilege(unauth)` | Privilege isolation blocking unauthorized roles for all 6 routines |
| **TOTAL** | | **81** | **System Catalogs** | **100% Comprehensive Deep Catalog Verification Coverage** |

---

## 7. Updated Liveness and Fairness Classification

In accordance with independent adversarial audit standards, concurrency and queue properties are classified under five formal epistemological tiers:

```
+─────────────────────────────────────────+───────────────────────────────+────────────────────────────────────────────────────────────+
| Property                                | Classification                | Formal Epistemological Grounding                           |
+─────────────────────────────────────────+───────────────────────────────+────────────────────────────────────────────────────────────+
| Deadlock Avoidance (Zero Out-Degree)    | PROVEN BY STATIC LOGIC        | Non-blocking lock hierarchy (SKIP LOCKED + NOWAIT); 0 wait |
| At-Most-Once Initial Delivery (Class C) | PROVEN BY STATIC LOGIC        | Candidate filter dispatch_attempt = 0; atomic update = 1   |
| Duplicate Delivery Suppression          | PROVEN BY STATIC LOGIC        | Atomic transition to 'claimed' under exclusive row locks   |
| At-Least-Once Delivery (Class A & B)    | CONDITIONAL                   | Bounded by max 3 attempts and active dispatcher pool       |
| Queue Progress (System Level)           | CONDITIONAL                   | Progress maintained if database responsive and locks free  |
| Eventual Processing (Per Item)          | CONDITIONAL                   | Requires item promotion to Tier 1 and transient contention |
| Starvation Freedom (Item Level)         | UNPROVEN                      | Head-of-line contention can skip item across invocations   |
| Tenant Fairness (Multi-Tenant Balance)  | UNPROVEN                      | Global FIFO ordering allows bursty tenants to dominate top |
| Worker Crash Recovery                   | REQUIRES RUNTIME VALIDATION   | Dependent on lease sweepers, clock skew, and heartbeat TTL |
| Dispatcher Restart Recovery             | REQUIRES RUNTIME VALIDATION   | Dependent on backend ProcKill, client pool, and TCP states |
+─────────────────────────────────────────+───────────────────────────────+────────────────────────────────────────────────────────────+
```

---

## 8. Updated Retry Policy (Symmetrical Multiplicative Jitter)

### 8.1 Mathematical Definition & Bounds
When `claim_approval_for_dispatch` returns empty while queue backlog depth is non-zero, the client dispatcher executes an operational backoff:
$$t_{\\text{wait}} = \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\times U(0.5, 1.5)$$

* **Base Delay ($t_{\\text{base}}$):** $100\\,\\text{ms}$ (0.10s)
* **Maximum Cap ($t_{\\max}$):** $5000\\,\\text{ms}$ (5.0s)
* **Jitter Distribution:** Continuous uniform variable $U(0.5, 1.5)$ providing symmetrical $\\pm 50\\%$ variation.
* **Calculated Mathematical Bounds:**
  * Lower Bound ($U=0.5$): $t_{\\text{wait, min}} = 0.5 \\times \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\ge 50\\,\\text{ms}$
  * Upper Bound ($U=1.5$): $t_{\\text{wait, max}} = 1.5 \\times \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\le 7500\\,\\text{ms}$

### 8.2 Architectural Specifications:
1. **Attempt Counter Ownership:** In-memory discovery loop counter (`v_candidate_attempt_count`) is owned by the PL/pgSQL transaction invocation. Persistent queue retry counter (`dispatch_attempt`) is owned by the database row in `public.approval_outbox`. Client backoff counter is owned by the external dispatcher process.
2. **Persistence & Reset Invariants:** In-memory counters reset to 0 at every function invocation. Database `dispatch_attempt` is atomically incremented by +1 upon each lease claim and is NEVER reset during automated retry. Client dispatcher backoff resets to 0 immediately upon claiming a task.
3. **Maximum Retry Bounds:** Bounded by 10 candidate discovery iterations per invocation ($O(1)$ latency). Task lifecycle bounded by 3 dispatch attempts for Class A/B, and 0 retries for Class C.
4. **Retryable vs. Non-Retryable SQLSTATEs:** Transient concurrency conflicts (`55P03`, `40001`, `40P01`) are retryable; fatal privilege and integrity violations (`42501`, `22023`, `23505`, `P0001`) abort immediately.
5. **Dispatcher Restart Behavior:** Process crash results in instantaneous PostgreSQL backend termination (`ProcKill`), uncommitted subtransaction rollback, zero row lock retention, and immediate return of outbox rows to the candidate pool.

---

## 9. Cross-Document Consistency & Synchronization Results

All core specification documents have been inspected, synchronized, and verified for exact structural alignment:
* **SQL Contracts Synchronized:** Both [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md) and [PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md) are **100% byte-for-byte identical** (SHA-256: `5462672ae6198d7d611c933a0261763e592f005487313395720a7d8a3025143b`).
* **Assertion Count Alignment:** Exactly **81 assertions** are declared and synchronized across SQL contracts, verifier contracts, and remediation reports.
* **Canonical Policy Names Standardized:** Standardized across DDL and verifier assertions (`rls_approval_outbox_tenant_isolation`, `rls_approvals_tenant_isolation`, etc.).
* **Frozen Baseline Invariant:** Baseline migration head strictly preserved at `881bcb83d7fa (head)`. Architecture version strictly `V3.4.10 — FROZEN`.

---

## 10. Remaining Unresolved Issues

While all five audit findings have been resolved at the specification level, the following architectural boundaries remain open by design:
1. **Multi-Tenant Queue Fairness under Global FIFO:** Global chronological ordering (`created_at ASC, tenant_id ASC, approval_id ASC`) does not implement Deficit Round Robin (DRR) or token-bucket tenant isolation in SQL. High-volume tenants generating thousands of tasks can monopolize queue head positions. Mitigated partially by Tier 1 aging promotion (>120s), but true tenant fairness remains an unproven scheduling property.
2. **Head-of-Line Contention Starvation:** When the top 10 candidates in the queue experience persistent lock contention on their parent approval rows, an uncontended 11th candidate will be skipped across repeated dispatcher invocations until client backoff allows parent lock clearance.
3. **Physical Query Plan Execution:** Whether PostgreSQL executes Top-N Heapsort or Full Sort on the dynamic 4-tier `CASE` expression cannot be measured statically and requires empirical `EXPLAIN (ANALYZE, BUFFERS)` in an authorized test harness.

---

## 11. Static-Only Verification Limitations

This remediation report is based strictly on **static document inspection and analytical modeling**:
* **No Database Execution:** No PostgreSQL instances, live connections, DDL, DML, or queries have been executed.
* **No Dynamic Verification:** Claims regarding plan selection, query latency, lock manager contention, and failover behavior represent analytical derivations, not measured empirical data.
* **No Self-Approval:** This report serves as evidence for governance evaluation. Approval of Track 1 requires independent review by an authorized reviewer.

---

## 12. SHA-256 Manifest of Modified Documents

The table below provides the authoritative cryptographic manifest of all specification documents updated during this targeted remediation pass:

| Document Filename | SHA-256 Checksum | File Size |
|:---|:---|:---:|
""" + manifest_table + """

---

## 13. Final Acceptance Decision & Next Step

### Governance Verdict: **`TRACK 1: HOLD — AWAITING FRESH INDEPENDENT AUDIT`**
* All five audit findings (`AUDIT-REV110-01` through `AUDIT-REV110-05`) have been remediated in the specification documents.
* In accordance with governance instructions, Track 1 remains on **`HOLD`**.
* The mandatory next step is a **fresh independent adversarial audit**, conducted by a separate reviewer or independent evaluation persona, to challenge the Option C surgical RLS design and verify that tenant security is preserved without runtime deadlock or zero-work starvation.
"""
    ]

    report_content = "\n".join(parts)

    with open(report_path, 'w', encoding='utf-8') as f:
        f.write(report_content)
    print(f"Created {report_path}")

    with open(artifact_path, 'w', encoding='utf-8') as f:
        f.write(report_content)
    print(f"Mirrored to {artifact_path}")

    with open(report_path, 'rb') as f:
        h = hashlib.sha256(f.read()).hexdigest()
        sz = os.path.getsize(report_path)
    print(f"Report SHA-256: {h}")
    print(f"Report size: {sz} bytes")

if __name__ == '__main__':
    create_targeted_remediation_report()

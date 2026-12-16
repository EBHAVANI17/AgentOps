p4 = """---

## 10. Audit F — Concurrency, Lock Ordering, and Epistemological Fairness Analysis

### 10.1 Reconstructed Lock Acquisition Hierarchy
The system defines a global monotonic hierarchy:

$$\\mathbf{L0:} \\text{External Replay Ledger (Redis/Valkey)} \\prec \\mathbf{L1:} \\text{gateway\\_security\\_config} \\prec \\mathbf{L2:} \\text{approvals} \\prec \\mathbf{L3:} \\text{approval\\_outbox} \\prec \\mathbf{L4:} \\text{approval\\_worker\\_assignments} \\prec \\mathbf{L5:} \\text{system\\_actors} \\prec \\mathbf{L6:} \\text{Append Targets}$$

- Mutating procedures (`create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`) strictly respect this order: acquiring L2 row locks before L3, and L3 before L4.
- In `reconcile_expired_class_c_outbox`, the two-stage protocol acquires L2 (`approvals`) row lock with `SKIP LOCKED`, then L3 (`approval_outbox`) row lock with `SKIP LOCKED`, strictly adhering to L2 $\\prec$ L3.

### 10.2 Queue Consumer Inverted Lock Order & Zero Out-Degree Deadlock Avoidance
In `claim_approval_for_dispatch`, physical lock acquisition executes:

$$\\mathbf{L3} (\\text{approval\\_outbox}) \\longrightarrow \\mathbf{L2} (\\text{approvals}) \\longrightarrow \\mathbf{L4} (\\text{approval\\_worker\\_assignments}) \\longrightarrow \\mathbf{L5} (\\text{system\\_actors})$$

- This reverses the canonical order between L2 and L3.
- **Deadlock Avoidance Analysis:** Deadlock freedom is achieved dynamically because `claim_approval_for_dispatch` **never enters a blocking wait state**:
  1. Step 3.1 acquires L3 via `FOR UPDATE SKIP LOCKED`. If the row is locked, PostgreSQL skips it with zero wait.
  2. Steps 3.2, 3.4, and 3.5 acquire L2, L4, and L5 using `NOWAIT`.
  3. If another transaction holds the L2 row, PostgreSQL immediately raises SQLSTATE `55P03` (`lock_not_available`).
  4. The PL/pgSQL subtransaction exception handler traps `55P03`, rolling back the internal subtransaction and **instantly releasing the L3 row lock**.
  5. In the transaction Wait-For Graph (WFG), transaction $T_{\\text{claim}}$ never has an outgoing edge ($T_{\\text{claim}} \\to T_j$).
  6. Because its out-degree is identically 0, $T_{\\text{claim}}$ cannot participate in a directed wait cycle.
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
| **Lock Hierarchy Ordering** | `LOCK_ORDER_AND_TRANSACTION_MATRIX.md` vs. `GLOBAL_LOCK_INTERACTION_ANALYSIS.md` | **PASS:** Both consistently specify monotonic hierarchy L0 $\\prec$ L1 $\\prec$ L2 $\\prec$ L3 $\\prec$ L4 $\\prec$ L5 $\\prec$ L6. | Neutral |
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
"""

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\audit_part4.md', 'w', encoding='utf-8') as f:
    f.write(p4)
print("Wrote Part 4")

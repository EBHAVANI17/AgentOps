# AgentOps Phase 2.5 — Revision 1.10 Final Adversarial Verification Report

**Document Identifier:** `PHASE_2_5_V3_4_10_REVISION_1_10_FINAL_ADVERSARIAL_VERIFICATION.md`  
**Evaluation Standard:** Independent Adversarial Architectural & Static Code Verification  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump to V3.4.11 permitted)  
**Candidate Evaluated:** Revision 1.10 Forensic Remediation Candidate  
**Baseline Migration Head:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Execution Boundary:** Strictly Read-Only Specification Inspection (0 live SQL/DDL/DML, 0 containers, 0 Alembic migrations, 0 application code modifications)  
**Audit Date:** November 19, 2026  
**Final Verdict:** **`HOLD — REMEDIATION REQUIRED`**

---

## 1. Executive Summary & Verification Mission

This adversarial verification was commissioned to independently evaluate the claims made in the **Revision 1.10 Forensic Remediation Report** for AgentOps Phase 2.5 Architecture V3.4.10. Specifically, this audit examines whether the six remediation items (`FINDING-01` through `FINDING-06`) were factually and mathematically resolved, verifies the authoritative SQL contract line-by-line, audits the complete relation- and tuple-level locking mechanics against the PostgreSQL 16.2+ kernel (`lock.c`, `pl_exec.c`), checks queue starvation bounds, and validates schema drift verifier coverage.

### Key Audit Findings:
1. **Critical Syntax Defect in Contract (`VERIF-REV110-01`):** `ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_queue_admin;` in the master SQL contract omits the third parameter (`p_worker_capability TEXT`), causing PostgreSQL to fail with SQLSTATE `42883` (`undefined_function`) upon deployment.
2. **Schema Verifier Incomplete & Testing Obsolete Procedure (`VERIF-REV110-02`):** The automated catalog verifier `verify_schema_drift()` implements only 27 assertions in SQL. The remaining 33 assertions (assertions 28–60) are a single inline comment. In `SCHEMA_VERIFIER_CONTRACT.md`, Assertion 12 asserts an obsolete procedure `claim_next_dispatch_task(VARCHAR, VARCHAR, INT)` from Phase 2.5 V3.4; `claim_approval_for_dispatch` is completely unverified by the catalog suite.
3. **Overbroad Mathematical Deadlock Proof (`VERIF-REV110-04`):** The claim that $\text{out-degree}(T_{claim}) = 0$ at all times is factually invalid across all lock scopes. In PostgreSQL, `SELECT ... FOR UPDATE SKIP LOCKED` and `NOWAIT` acquire relation-level `RowShareLock` (mode 2) via `relation_open()`, which does not support non-blocking flags. If a concurrent transaction acquires an `ExclusiveLock` (mode 7) or `AccessExclusiveLock` (mode 8) (e.g. DDL or administrative lock), $T_{claim}$ enters `WaitList` and has $\text{out-degree} \ge 1$. The zero-out-degree theorem is valid strictly at the tuple level against concurrent DML holding modes 2 and 3, and must be formally qualified.
4. **Lock Hierarchy Inversion & Discrepancy (`VERIF-REV110-05`):** The declared canonical hierarchy is $\mathbf{L2} (\text{Approvals}) \prec \mathbf{L3} (\text{Outbox}) \prec \mathbf{L4} (\text{Assignments}) \prec \mathbf{L5} (\text{System Actors})$. However, `claim_approval_for_dispatch` physically requests $\mathbf{L3} (\text{Outbox}) \to \mathbf{L2} (\text{Approvals})$. This is a deliberate non-blocking exception relying on dynamic subtransaction abort-and-release (`55P03`), not static hierarchy compliance. Invoking Havender's Theorem (which requires an identical total order across all transactions) is theoretically invalid for interactions involving the claim function. Furthermore, `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` was never updated for Revision 1.10 and still describes obsolete Revision 1.7 (`LIMIT 100`, `70001`), Revision 1.8 (`streaming cursor`), and Revision 1.9 (`FOR UPDATE OF a, o`).
5. **Partial Index Ineffective for Queue Sorting (`VERIF-REV110-03`):** The partial index `idx_approval_outbox_queue` indexes `(claim_lease_expires_at, status, provider_capability_class, dispatch_attempt)`. The candidate query orders by a dynamic four-tier `CASE` expression followed by `o.created_at ASC, o.tenant_id ASC, o.approval_id ASC`. PostgreSQL B-tree indexes cannot satisfy this dynamic `ORDER BY`. The query planner must perform an explicit in-memory Sort over all candidate rows, turning an expected $O(1)$ index seek into an $O(N \log N)$ sort under load.
6. **Ten-Attempt Cap Causes Head-of-Line Blocking Across Invocations (`VERIF-REV110-06`):** The 10-attempt cap (`v_max_candidate_attempts = 10`) terminates the function call if the first 10 candidates in the priority queue encounter contended parent approvals. Because the exclusion array `v_excluded_outbox_ids` is local to the function memory, subsequent invocations restart from the head of the queue, repeating the same 10 collisions and starving uncontentious tasks at position 11+.

---

## 2. Gate & Release Status Summary

| Gate / Component | Status | Mandate & Impact |
| :--- | :--- | :--- |
| **Architecture Version** | **`V3.4.10 — FROZEN`** | Strict freeze; zero version bump permitted |
| **Track 1 (Database Core & RLS)** | **`HOLD — REMEDIATION REQUIRED`** | Cannot progress to approval until critical and high defects are remediated |
| **Track 2 (Gateway & Cryptographic Protocol)** | **`BLOCKED`** | Blocked on Track 1 formal approval |
| **Track 3 (FastAPI Worker Runtime & Dispatch)** | **`BLOCKED`** | Blocked on Track 1 formal approval |
| **PostgreSQL Disposable Test Harness** | **`NOT AUTHORIZED`** | Zero live SQL/DDL/DML, zero containers, zero live network connections |
| **Redis / Valkey Test Harness** | **`NOT AUTHORIZED`** | Zero live cache/broker operations |
| **Alembic Baseline Migration** | **`881bcb83d7fa (head)`** | Baseline migration head strictly preserved |
| **Code Modification Scope** | **`STRICTLY SPECIFICATION-ONLY`** | 0 edits in `app/`, `tests/`, `migrations/`, `alembic/` |

---

## 3. Authoritative Stored Function Audit

### 3.1 Identification of Authoritative Source
- **Authoritative File:** [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md) (mirrored identically in [PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md)).
- **Companion Specification:** [PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md).
- **Line Range:** Lines 1777 to 2080.
- **Complete Signature:**
  ```sql
  CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(
      p_dispatcher_instance_id TEXT,
      p_lease_duration_seconds INTEGER DEFAULT 30,
      p_worker_capability TEXT DEFAULT NULL
  )
  RETURNS TABLE (
      outbox_id UUID,
      tenant_id TEXT,
      approval_id UUID,
      execution_id UUID,
      assigned_worker_id UUID,
      assignment_generation INTEGER,
      dispatch_attempt INTEGER,
      payload_snapshot JSONB,
      status TEXT,
      failure_reason TEXT
  )
  LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, extensions, pg_temp;
  ```

### 3.2 Security Definer & Environment Controls
- **Language:** `plpgsql`
- **Security Definer:** Yes (`SECURITY DEFINER`)
- **Search Path:** Fixed strictly to `pg_catalog, extensions, pg_temp` (prevents malicious search-path hijacking).
- **Caller Authentication:** Verified at runtime via `IF SESSION_USER IS DISTINCT FROM 'agentops_dispatcher' THEN RAISE EXCEPTION ... USING ERRCODE = '42501';`.
- **Target Tables Referenced:**
  1. `public.approval_outbox` (L3)
  2. `public.approvals` (L2)
  3. `public.approval_worker_assignments` (L4)
  4. `public.system_actors` (L5)

### 3.3 Explicit Row-Locking & Mutation Sequence
1. **L3 Child Outbox Candidate Discovery:**
   `SELECT ... FROM public.approval_outbox o WHERE ... ORDER BY [4-Band Expression] FOR UPDATE SKIP LOCKED LIMIT 1;`
2. **Tenant Isolation GUC:**
   `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`
3. **L2 Parent Approval Validation:**
   `SELECT * INTO v_approval FROM public.approvals WHERE approval_id = v_outbox.approval_id AND tenant_id = v_tenant_id FOR UPDATE NOWAIT;`
4. **L4 Worker Assignment Fencing:**
   `SELECT * INTO v_assignment FROM public.approval_worker_assignments WHERE approval_id = v_outbox.approval_id AND tenant_id = v_tenant_id AND status = 'active' ORDER BY assignment_generation DESC FOR UPDATE NOWAIT LIMIT 1;`
5. **L5 Worker Actor Verification:**
   `SELECT * INTO v_worker FROM public.system_actors WHERE actor_id = v_assignment.assigned_worker_id AND tenant_id = v_tenant_id AND actor_type = 'worker' AND status = 'active' FOR SHARE NOWAIT;`
6. **Cryptographic Validation:**
   Computes SHA-256 of `tool_arguments` and compound `execution_binding_digest`.
7. **Atomic State Mutations (Step 7):**
   - `UPDATE public.approval_outbox SET status = 'claimed', claim_lease_expires_at = ..., dispatch_attempt = dispatch_attempt + 1 ...`
   - `UPDATE public.approval_worker_assignments SET claim_expires_at = ..., last_heartbeat_at = ...`
   - `UPDATE public.approvals SET status = 'claimed' ...`
   - Verified via `GET DIAGNOSTICS ... ROW_COUNT` ensuring exactly $(1, 1, 1)$ rows mutated.

---

## 4. Complete Transaction Lock Inventory across All Managed Procedures

The AgentOps Phase 2.5 relational layer contains exactly **six managed transactional procedures**. The table below inventories all explicit row locks, table-level relation locks, implicit locks, and blocking characteristics for each procedure:

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 1. create_approval(p_caller_tenant_id, p_action_id, p_execution_id, ...)                                                                    |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Resource / Target                     | Lock Scope  | Mode Acquired         | Non-Blocking? | Contention / Waiting Behavior                   |
| Session Advisory Lock                 | Application | 64-bit Exclusive      | Blocking      | Waits on concurrent duplicate (tenant, exec)    |
| public.gateway_security_config (L1)   | Relation    | AccessShareLock       | Blocking      | Compatible with modes 1-7; blocks on AccessExcl |
| public.approvals (L2)                 | Relation    | RowExclusiveLock      | Blocking      | Compatible with modes 1-3; blocks on Share+     |
| public.approvals (L2)                 | Row / Heap  | Exclusive Tuple Lock  | Non-blocking  | Inserts uncommitted row; uq collision handled   |
| public.approval_outbox (L3)           | Relation    | RowExclusiveLock      | Blocking      | Compatible with modes 1-3; blocks on Share+     |
| public.approval_outbox (L3)           | Row / Heap  | Exclusive Tuple Lock  | Non-blocking  | Inserts uncommitted row                         |
| FK: outbox -> approvals               | Row / Heap  | Implicit KeyShareLock | Non-blocking  | Self-compatible with self-held insert in same xid|
| public.gateway_attestation_audit (L6) | Relation    | RowExclusiveLock      | Blocking      | Compatible with modes 1-3; blocks on Share+     |
| public.gateway_attestation_audit (L6) | Row / Heap  | Exclusive Tuple Lock  | Non-blocking  | Append-only insert                               |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 2. assign_worker_to_approval(p_caller_tenant_id, p_approval_id, p_execution_id, p_worker_actor_id, ...)                                      |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Resource / Target                     | Lock Scope  | Mode Acquired         | Non-Blocking? | Contention / Waiting Behavior                   |
| public.approvals (L2)                 | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approvals (L2)                 | Row / Heap  | FOR UPDATE            | Blocking      | Linear wait on concurrent worker assignment     |
| public.approval_outbox (L3)           | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approval_outbox (L3)           | Row / Heap  | FOR UPDATE            | Blocking      | Linear wait; follows monotonic L2 -> L3 order   |
| public.approval_worker_assignments(L4)| Relation    | RowExclusiveLock      | Blocking      | Relation open; blocks on ShareLock+             |
| public.approval_worker_assignments(L4)| Row / Heap  | Exclusive (UPDATE)    | Blocking      | Fences previous active assignment               |
| public.system_actors (L5)             | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.system_actors (L5)             | Row / Heap  | FOR SHARE             | Blocking      | Read-only worker validation; leaf check         |
| public.approval_worker_assignments(L6)| Row / Heap  | Exclusive Tuple Lock  | Non-blocking  | Inserts new assignment with incremented gen     |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 3. ingest_approval_result(p_caller_tenant_id, p_approval_id, p_execution_id, p_worker_actor_id, ...)                                         |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Resource / Target                     | Lock Scope  | Mode Acquired         | Non-Blocking? | Contention / Waiting Behavior                   |
| public.approvals (L2)                 | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approvals (L2)                 | Row / Heap  | FOR UPDATE            | Blocking      | Linear wait on L2                               |
| public.approval_outbox (L3)           | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approval_outbox (L3)           | Row / Heap  | FOR UPDATE            | Blocking      | Linear wait; follows monotonic L2 -> L3 order   |
| public.approval_worker_assignments(L4)| Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approval_worker_assignments(L4)| Row / Heap  | FOR SHARE             | Blocking      | Validates worker generation and lease validity  |
| public.system_actors (L5)             | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.system_actors (L5)             | Row / Heap  | FOR SHARE             | Blocking      | Worker actor status check                       |
| public.approval_results (L6)          | Row / Heap  | Exclusive Tuple Lock  | Non-blocking  | Append-only immutable result ingestion          |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 4. resolve_ambiguous_class_c_approval(p_caller_tenant_id, p_approval_id, p_execution_id, p_resolution_decision, ...)                         |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Resource / Target                     | Lock Scope  | Mode Acquired         | Non-Blocking? | Contention / Waiting Behavior                   |
| public.approvals (L2)                 | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approvals (L2)                 | Row / Heap  | FOR UPDATE            | Blocking      | Linear wait on L2                               |
| public.approval_outbox (L3)           | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approval_outbox (L3)           | Row / Heap  | FOR UPDATE            | Blocking      | Linear wait; follows monotonic L2 -> L3 order   |
| public.approval_worker_assignments(L4)| Relation    | RowExclusiveLock      | Blocking      | Fences active assignments                       |
| public.system_actors (L5)             | Relation    | RowShareLock          | Blocking      | Operator actor validation                       |
| public.operator_reconciliation (L6)   | Row / Heap  | Exclusive Tuple Lock  | Non-blocking  | Inserts audit trail; trg_reconciliation verifies|
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 5. reconcile_expired_class_c_outbox(p_batch_size)                                                                                            |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Resource / Target                     | Lock Scope  | Mode Acquired         | Non-Blocking? | Contention / Waiting Behavior                   |
| public.approval_outbox (L3)           | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approval_outbox (L3)           | Row / Heap  | FOR UPDATE SKIP LOCKED| Non-blocking  | Skips contended outbox rows                     |
| public.approvals (L2)                 | Relation    | RowShareLock          | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approvals (L2)                 | Row / Heap  | FOR UPDATE SKIP LOCKED| Non-blocking  | Skips contended parent approvals                |
| public.approval_worker_assignments(L4)| Relation    | RowExclusiveLock      | Blocking      | Fences active worker assignment                 |
| public.operator_reconciliation (L6)   | Row / Heap  | Exclusive Tuple Lock  | Non-blocking  | Inserts automated reconciliation audit record   |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 6. claim_approval_for_dispatch(p_dispatcher_instance_id, p_lease_duration_seconds, p_worker_capability)                                      |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Resource / Target                     | Lock Scope  | Mode Acquired         | Non-Blocking? | Contention / Waiting Behavior                   |
| public.approval_outbox (L3)           | Relation    | RowShareLock (mode 2) | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approval_outbox (L3)           | Row / Heap  | FOR UPDATE SKIP LOCKED| Non-blocking  | Skips locked candidate outbox rows              |
| public.approvals (L2)                 | Relation    | RowShareLock (mode 2) | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approvals (L2)                 | Row / Heap  | FOR UPDATE NOWAIT     | Non-blocking  | Raises 55P03 immediately on contention          |
| public.approval_worker_assignments(L4)| Relation    | RowShareLock (mode 2) | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.approval_worker_assignments(L4)| Row / Heap  | FOR UPDATE NOWAIT     | Non-blocking  | Raises 55P03 immediately on contention          |
| public.system_actors (L5)             | Relation    | RowShareLock (mode 2) | Blocking      | Relation open; blocks on ExclusiveLock+        |
| public.system_actors (L5)             | Row / Heap  | FOR SHARE NOWAIT      | Non-blocking  | Raises 55P03 immediately on contention          |
| public.approval_outbox (Step 7)       | Relation    | RowExclusiveLock (m 3)| Blocking      | Relation open; blocks on ShareLock+             |
| public.approval_outbox (Step 7)       | Row / Heap  | Exclusive UPDATE      | Non-blocking  | Row is already self-held from Step 3.1          |
| public.approval_worker_assignments    | Relation    | RowExclusiveLock (m 3)| Blocking      | Relation open; blocks on ShareLock+             |
| public.approval_worker_assignments    | Row / Heap  | Exclusive UPDATE      | Non-blocking  | Row is already self-held from Step 3.4          |
| public.approvals (Step 7)             | Relation    | RowExclusiveLock (m 3)| Blocking      | Relation open; blocks on ShareLock+             |
| public.approvals (Step 7)             | Row / Heap  | Exclusive UPDATE      | Non-blocking  | Row is already self-held from Step 3.2          |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

---

## 5. Re-Evaluation of the Deadlock Theorem & Scope Boundaries

### 5.1 Critique of the Claim: $\text{out-degree}(T_{claim}) = 0 \text{ at all times}$
The Revision 1.10 Forensic Remediation Report asserted:
> *"Because every lock operation is non-blocking, PostgreSQL lock manager (`LockAcquireExtended` with `DONT_WAIT`) never enqueues $T_{claim}$ into `WaitList`. Out-degree is identically 0: $\text{out-degree}(T_{claim}) = 0$. By graph theory, $T_{claim}$ cannot participate in any directed cycle in the WFG."*

**Adversarial Verdict:** **WITHDRAWN AS OVERBROAD / QUALIFIED.**

#### Technical Reasoning:
1. **Relation-Level Lock Acquisition:**
   In PostgreSQL (`src/backend/access/heap/heapam.c` and `src/backend/utils/cache/relcache.c`), before any tuple can be inspected or locked, the query engine calls `relation_open(relid, lockmode)`.
   - For `SELECT ... FOR UPDATE SKIP LOCKED`, PostgreSQL requests `RowShareLock` (mode 2) on relation `public.approval_outbox`.
   - For `SELECT ... FOR UPDATE NOWAIT`, PostgreSQL requests `RowShareLock` (mode 2) on relation `public.approvals`.
   - For `UPDATE public.approval_outbox`, PostgreSQL requests `RowExclusiveLock` (mode 3).
   - In PostgreSQL, **relation locks do NOT inherit `SKIP LOCKED` or `NOWAIT` syntax**. SQL `NOWAIT` and `SKIP LOCKED` apply strictly to tuple-level heap locks via `heap_lock_tuple()` / `LockTuple()`.
   - If a concurrent transaction acquires an `ExclusiveLock` (mode 7, e.g. `LOCK TABLE ... IN EXCLUSIVE MODE`) or `AccessExclusiveLock` (mode 8, e.g. `ALTER TABLE`, `VACUUM FULL`, `DROP TABLE`), the call to `relation_open()` blocks in `LockAcquireExtended()`.
   - While suspended in `LockAcquireExtended()`, $T_{claim}$ is enqueued in the lock's `WaitList`, meaning $\text{out-degree}(T_{claim}) \ge 1$.
2. **Mutual Compatibility of DML Relation Locks:**
   Between concurrent executions of the six managed procedures (`create_approval`, `assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`, `reconcile_expired_class_c_outbox`, and `claim_approval_for_dispatch`), all procedures acquire **only mode 2 (`RowShareLock`) and mode 3 (`RowExclusiveLock`)** at the relation level.
   - In PostgreSQL's lock conflict matrix (`src/backend/storage/lmgr/lock.c`), mode 2 and mode 3 are mutually compatible:
     $$\text{ConflictTable}[RowShareLock][RowExclusiveLock] = \text{FALSE}$$
   - Therefore, under the explicit assumption that **no unmanaged transaction, DDL, or administrative utility acquires mode 4 or higher (`ShareLock`, `ShareRowExclusiveLock`, `ExclusiveLock`, `AccessExclusiveLock`)**, $T_{claim}$ will never wait for a relation-level lock.

### 5.2 Formally Scope-Bounded Deadlock Invariant
The formal guarantee must be rewritten with explicit scope boundaries:

> **Theorem 1 (Scope-Bounded Acyclicity of Claim Dispatch):**  
> Under the operational assumptions that:  
> 1. All concurrent transactions execute exclusively within the six managed stored procedures.  
> 2. Zero concurrent transactions execute DDL or administrative statements acquiring table lock modes $\ge 4$.  
> 3. Zero external unmanaged queries execute raw DML on the core tables.  
> 
> Then:  
> 1. At the relation level, all lock requests are mutually compatible, resulting in zero relation-level wait edges.  
> 2. At the tuple level, every row lock requested by $T_{claim}$ specifies either `SKIP LOCKED` or `NOWAIT`. If an entity is contended, PostgreSQL immediately raises SQLSTATE `55P03` (`lock_not_available`) rather than enqueuing $T_{claim}$ into `WaitList`.  
> 3. All subsequent `UPDATE` statements in Step 7 mutate rows previously locked by $T_{claim}$ in Step 3, incurring zero row-lock waits.  
> 4. Consequently, under these scoped conditions, $\text{out-degree}(T_{claim}) = 0$ in the tuple-level Wait-For Graph, and $T_{claim}$ cannot participate in a tuple-level deadlock cycle.

---

## 6. Reconciliation of the Lock Hierarchy & Claim Acquisition Order

### 6.1 The Physical vs Declared Order Discrepancy
The canonical lock hierarchy declared in Section 1 of the architecture is:
$$\mathbf{L2} (\text{Approvals}) \prec \mathbf{L3} (\text{Outbox}) \prec \mathbf{L4} (\text{Assignments}) \prec \mathbf{L5} (\text{System Actors})$$

However, the physical acquisition sequence executed by `claim_approval_for_dispatch` is:
$$\mathbf{L3} (\text{Outbox}) \longrightarrow \mathbf{L2} (\text{Approvals}) \longrightarrow \mathbf{L4} (\text{Assignments}) \longrightarrow \mathbf{L5} (\text{System Actors})$$

This represents a physical inversion of Levels $\mathbf{L2}$ and $\mathbf{L3}$.

### 6.2 Architectural Justification: Queue Consumer Inversion
Why must `claim_approval_for_dispatch` acquire Outbox before Approvals?
- `claim_approval_for_dispatch` is a queue consumer.
- Queue candidate selection evaluates lease expiration timestamps, retry attempts, capability classes, and priority ranking. All of this state resides in `public.approval_outbox`.
- The procedure cannot determine which parent `approvals` row to lock until a candidate is selected from `approval_outbox`.
- Reversing the query to select `approvals` first would require scanning approvals that may not have pending outbox rows or locking parent rows speculatively, collapsing concurrency.

### 6.3 Why Havender's Theorem Does Not Apply (and What Actually Prevents Deadlock)
- **Havender's Principle (1968):** Resource allocation is guaranteed deadlock-free if and only if **all** transactions request resources according to the **identical global total order** $\prec$.
- Because `claim_approval_for_dispatch` requests $\mathbf{L3} \to \mathbf{L2}$ while `assign_worker_to_approval` and `ingest_approval_result` request $\mathbf{L2} \to \mathbf{L3}$, the system violates global monotonic total ordering.
- **The True Deadlock Prevention Mechanism:** Deadlock freedom between $T_{claim}$ and $T_{mutating}$ is achieved dynamically via **non-blocking preemption and subtransaction rollback**, not static hierarchy compliance:
  1. Suppose Transaction $T_m$ (`assign_worker_to_approval`) locks parent row $a \in \mathbf{L2}$.
  2. Transaction $T_{claim}$ locks child outbox row $o \in \mathbf{L3}$ via `FOR UPDATE SKIP LOCKED`.
  3. $T_m$ requests row $o \in \mathbf{L3}$ and blocks, creating wait edge $T_m \xrightarrow{\text{waits on L3}} T_{claim}$.
  4. $T_{claim}$ then attempts to lock parent row $a \in \mathbf{L2}$ via `FOR UPDATE NOWAIT`.
  5. If $T_{claim}$ used a blocking lock, it would create wait edge $T_{claim} \xrightarrow{\text{waits on L2}} T_m$, creating cycle $T_m \leftrightarrow T_{claim}$ (Deadlock!).
  6. Because $T_{claim}$ uses `NOWAIT`, PostgreSQL immediately raises `55P03`.
  7. The subtransaction exception handler executes `RollbackAndReleaseCurrentSubTransaction()`, which **instantly aborts the subtransaction and releases row lock $o \in \mathbf{L3}$**.
  8. Unblocking: Releasing $o$ eliminates edge $T_m \to T_{claim}$, allowing $T_m$ to proceed immediately to completion.
  9. $T_{claim}$ appends $o$ to `v_excluded_outbox_ids` and evaluates the next candidate.

**Conclusion:** The documentation must explicitly categorize `claim_approval_for_dispatch` as a **deliberate non-blocking exception** to the canonical lock hierarchy. Representing it as "strictly adhering to the monotonic hierarchy" is factually false.

---

## 7. Queue Priority, Starvation Analysis, and Liveness Bounds

### 7.1 Schema Column Reconciliation: `status` vs `dispatch_status`
The previous review identified references to `dispatch_status`, `retry_count`, and `max_retries`.
- **Authoritative DDL Inspection (`approval_outbox`):**
  - Column name is `status TEXT NOT NULL` (contains 11 allowable states).
  - Column name is `dispatch_attempt INTEGER NOT NULL DEFAULT 0`.
  - Column `max_retries` **does not exist** in the schema; maximum retry threshold (3) is enforced by code constants.
  - Column `dispatch_status` **does not exist** in Architecture V3.4.10.
- **Contract Inspection:** In `CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md` (lines 154–189), the SQL correctly references `o.status`, `o.dispatch_attempt`, and `o.claim_lease_expires_at`. The obsolete names appeared only in chat narrative summaries copied from legacy Phase 2.5 V3.6/V3.10 documentation.

### 7.2 The Four-Tier Queue Priority Analysis
The authoritative candidate selection query orders candidates as follows:
```sql
ORDER BY
    CASE
        -- Tier 1: Urgent Expired Leases (> 60s overdue) AND Aged Pending Tasks (> 120s waiting)
        WHEN (o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time - INTERVAL '60 seconds')
             OR (o.status = 'pending_claim' AND o.created_at < v_selection_time - INTERVAL '120 seconds') THEN 1
        -- Tier 2: Standard Expired Leases (expired <= 60s ago)
        WHEN o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time THEN 2
        -- Tier 3: Standard Pending Tasks (Normal FIFO Arrivals)
        WHEN o.status = 'pending_claim' THEN 3
        -- Tier 4: Fallback / Low Priority
        ELSE 4
    END ASC,
    -- Tier 2 Intra-Sort: order by lease expiry timestamp
    CASE
        WHEN o.status IN ('claimed', 'dispatched') AND o.claim_lease_expires_at < v_selection_time
             AND o.claim_lease_expires_at >= v_selection_time - INTERVAL '60 seconds'
        THEN o.claim_lease_expires_at
        ELSE NULL
    END ASC NULLS LAST,
    -- Universal Chronological Tie-Breaker
    o.created_at ASC,
    o.tenant_id ASC,
    o.approval_id ASC
```

#### Starvation Freedom Evaluation:
1. **Intra-Tier Ordering:** Within each tier (Tiers 1, 3, 4), candidates are ordered strictly by immutable creation timestamp (`o.created_at ASC, o.tenant_id ASC, o.approval_id ASC`). This ensures strict deterministic FIFO within each priority band.
2. **Aging Promotion Mechanism:** Normal pending tasks arrive in **Tier 3**. If a continuous flood of standard expired leases (Tier 2) enters the system, Tier 3 tasks are delayed. However, as soon as a Tier 3 task waits longer than 120 seconds, the predicate `o.created_at < v_selection_time - INTERVAL '120 seconds'` evaluates to TRUE, **promoting the task into Tier 1**.
3. **Preemption Protection:** In Tier 1, the task shares priority with urgent recovery tasks and is sorted by `o.created_at ASC`. Because the aged task was created at least 120 seconds prior, its `created_at` timestamp is earlier than recently created tasks, guaranteeing service before newer arrivals.
4. **Starvation Condition:** True starvation freedom is **conditional**, not absolute:
   - If the arrival rate of urgent tasks in Tier 1 permanently exceeds dispatcher processing capacity ($\lambda_{\text{urgent}} \ge \mu$), lower-tier tasks will never be serviced.
   - Under standard operational stability assumptions ($\lambda < \mu$), maximum queue wait time for any task is bounded by:
     $$T_{\text{max\_wait}} \le 120\text{s} + \frac{N_{\text{urgent\_ahead}}}{\mu}$$

### 7.3 The Ten-Attempt Cap as a Liveness Limitation
The candidate evaluation loop enforces:
```sql
v_candidate_attempt_count := v_candidate_attempt_count + 1;
IF v_candidate_attempt_count > v_max_candidate_attempts THEN
    RETURN; -- Attempt budget exhausted (max 10); returns empty
END IF;
```

#### Adversarial Assessment:
1. **Intra-Invocation Bounding:** The 10-attempt cap prevents unbounded CPU spinning and subtransaction allocation inside PostgreSQL during pathological contention storms.
2. **Cross-Invocation Head-of-Line Blocking Hazard:**
   - Suppose the top 10 items in the queue have contended parent approvals (locked by a slow external transition).
   - Candidate 11 is completely eligible and uncontentious.
   - Invocation 1 evaluates candidates 1–10, catches `55P03` on each, populates `v_excluded_outbox_ids`, hits the 10-attempt limit, and executes `RETURN;`. Candidate 11 is never inspected.
   - On Invocation 2, `v_excluded_outbox_ids` is re-initialized to `'{}'`.
   - Invocation 2 evaluates candidates 1–10 again, encounters the same locks, hits the limit, and returns empty again.
   - **Result:** As long as items 1–10 remain locked, all dispatcher instances burn their 10 attempts on the same 10 items and return empty, completely starving candidate 11 and all subsequent queue items.
3. **Required Mitigation:** The 10-attempt cap is a circuit breaker, not a starvation-free queue algorithm. To prevent cross-invocation starvation, the dispatcher runtime must either:
   - Implement exponential backoff with jitter upon receiving empty returns.
   - Maintain short-lived contention marks in Redis or outbox metadata (e.g. `last_contended_at`) to deprioritize contended items across invocations.

---

## 8. Verification of PL/pgSQL Subtransaction Behavior

Line-by-line verification of the candidate loop in `claim_approval_for_dispatch` against PostgreSQL 16.2+ PL/pgSQL engine mechanics (`src/pl/plpgsql/src/pl_exec.c`):

| Subtransaction Invariant | Verification Result | Evidence & Technical Mechanics |
| :--- | :---: | :--- |
| **Candidate ID Assigned Pre-Lock** | **VERIFIED** | Step 3.1 executes `SELECT ... INTO v_outbox FROM public.approval_outbox ...` before Step 3.2 attempts the non-blocking parent lock. |
| **ID Available After Subtransaction Abort** | **VERIFIED** | In `pl_exec.c:exec_stmt_block`, `RollbackAndReleaseCurrentSubTransaction()` rolls back database heap changes. However, PL/pgSQL datum variables in memory (`estate->datums`) are NOT reverted (PostgreSQL 16 Ch. 43.6.8.1). `v_outbox.outbox_id` remains populated. |
| **Outbox Row Lock Released on Contention** | **VERIFIED** | Row locks acquired by `SELECT ... FOR UPDATE` are associated with the current subtransaction. Subtransaction abort immediately releases the L3 outbox lock. |
| **Exclusion Array Updated in Handler** | **VERIFIED** | `v_excluded_outbox_ids := array_append(v_excluded_outbox_ids, v_outbox.outbox_id)` executes inside the `EXCEPTION` block after subtransaction abort. The updated array persists across loop iterations. |
| **GUC Tenant Restoration** | **VERIFIED** | `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);` passes `is_local = true`. In PostgreSQL `guc.c`, transaction-local GUC settings are subtransaction-scoped and automatically revert upon subtransaction abort. |
| **Exception Scope Discrimination** | **VERIFIED** | Handler specifies `WHEN lock_not_available THEN` (SQLSTATE `55P03`). Unexpected application exceptions, integrity violations, and system errors bypass this block and abort the outer transaction cleanly. |
| **Unrelated Lock Masking Risk** | **PARTIALLY VERIFIED** | If an unexpected lock collision occurs on a foreign-key check or relation lock inside the subtransaction, it also raises `55P03`, causing the candidate to be treated as contended without differentiating the root cause. |

---

## 9. Comprehensive Adversarial Finding Inventory

The table below catalogs all ten adversarial verification findings identified during this audit:

```
+───────────────────+──────────+─────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
| Finding ID        | Severity | Location (File & Line)                  | Defect Summary                                           | Verification Verdict        |
+───────────────────+──────────+─────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
| VERIF-REV110-01   | CRITICAL | SQL Contract: Line 2079                 | ALTER FUNCTION signature mismatch (TEXT, INT vs 3 args)  | NOT RESOLVED                |
| VERIF-REV110-02   | CRITICAL | SQL Contract: Line 2518 / Verifier Doc  | Schema verifier missing 33 assertions; wrong proc tested | NOT RESOLVED                |
| VERIF-REV110-03   | HIGH     | SQL Contract: Line 1867 & Line 2482     | Partial index idx_approval_outbox_queue sort mismatch    | PARTIALLY VERIFIED          |
| VERIF-REV110-04   | HIGH     | Global Lock Analysis: Lines 183-220     | Overbroad deadlock theorem ignores relation locks        | NOT RESOLVED (WITHDRAWN)    |
| VERIF-REV110-05   | HIGH     | Lock Order Matrix: Lines 80-100         | Lock matrix out of sync; describes obsolete Rev 1.7-1.9  | NOT RESOLVED                |
| VERIF-REV110-06   | HIGH     | Claim Specification: Line 145           | Ten-attempt cap creates cross-invocation head-of-line    | PARTIALLY VERIFIED          |
| VERIF-REV110-07   | MEDIUM   | Previous Remediation Report Narrative   | Obsolete column names (dispatch_status, retry_count)     | VERIFIED — STATIC EVIDENCE  |
| VERIF-REV110-08   | MEDIUM   | Claim Specification: Line 110           | Parameter validation is procedural, not a column CHECK   | VERIFIED — STATIC EVIDENCE  |
| VERIF-REV110-09   | MEDIUM   | Claim Specification: Lines 147-199      | Subtransaction rollback releases lock, memory persists   | VERIFIED — STATIC EVIDENCE  |
| VERIF-REV110-10   | MEDIUM   | Global Lock Analysis: Line 236          | Non-existent trigger trg_enforce_approval_results cited  | NOT RESOLVED                |
+───────────────────+──────────+─────────────────────────────────────────+──────────────────────────────────────────────────────────+─────────────────────────────+
```

---

### Detailed Findings & Technical Evidence

#### `VERIF-REV110-01`: Syntax Defect in `ALTER FUNCTION` Signature
- **Severity:** `CRITICAL`
- **Location:** [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md), line 2079 (and `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`, line 2079).
- **Evidence:**
  ```sql
  2078: GRANT EXECUTE ON FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) TO agentops_dispatcher;
  2079: ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER) OWNER TO agentops_queue_admin;
  ```
- **Architectural Invariant:** Function ownership must match the exact deployed signature.
- **Actual Behavior:** Line 2078 specifies 3 parameters `(TEXT, INTEGER, TEXT)`. Line 2079 specifies only 2 parameters `(TEXT, INTEGER)`.
- **Failure Scenario:** In PostgreSQL, function identity depends on the parameter type list. Executing `ALTER FUNCTION claim_approval_for_dispatch(TEXT, INTEGER)` against a database where the function was created with `(TEXT, INTEGER, TEXT)` immediately aborts the script with:
  `ERROR: function public.claim_approval_for_dispatch(text, integer) does not exist (SQLSTATE 42883)`.
- **Status:** **`NOT RESOLVED`**. Must be corrected to `(TEXT, INTEGER, TEXT)`.

---

#### `VERIF-REV110-02`: Incomplete Catalog Drift Verifier & Testing of Obsolete Procedure
- **Severity:** `CRITICAL`
- **Location:** [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md), lines 2085–2524; [PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md).
- **Evidence:**
  - In `verify_schema_drift()`, there are only 27 executable `UNION ALL` assertions (lines 2097–2487).
  - Line 2518 contains:
    `-- Additional assertions 28-60 (RLS Force, RLS Fail-Closed Policies, Triggers, Routine Signatures)`
    Assertions 28 through 60 do not exist in SQL; they are represented by an empty comment.
  - In `SCHEMA_VERIFIER_CONTRACT.md`, Assertion 12 reads:
    `| 12 | PROCEDURE_CLAIM | 1 | information_schema.routines confirming claim_next_dispatch_task(VARCHAR, VARCHAR, INT) stored procedure | Baseline Integrity |`
- **Architectural Invariant:** The schema verifier must assert 100% of the deployed DDL, RLS policies, triggers, and stored procedures, specifically validating `claim_approval_for_dispatch(TEXT, INTEGER, TEXT)`.
- **Actual Behavior:** `claim_approval_for_dispatch` is completely omitted from the verifier SQL. The documentation still checks a procedure from Phase 2.5 V3.4 that no longer exists in Architecture V3.4.10.
- **Status:** **`NOT RESOLVED`**.

---

#### `VERIF-REV110-03`: Partial Index Ineffective for Priority Queue Sorting
- **Severity:** `HIGH`
- **Location:** [PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md), lines 1867–1892 and lines 2482–2485.
- **Evidence:**
  - Partial Index Definition:
    `CREATE INDEX idx_approval_outbox_queue ON public.approval_outbox (claim_lease_expires_at, status, provider_capability_class, dispatch_attempt) WHERE status IN ('pending_claim', 'claimed', 'dispatched');`
  - Query Sort Specification:
    `ORDER BY [4-Tier Dynamic CASE Expression] ASC, [Tier 2 Lease Expiry CASE] ASC NULLS LAST, o.created_at ASC, o.tenant_id ASC, o.approval_id ASC`
- **Architectural Invariant:** The partial index should support index-ordered scanning to satisfy `LIMIT 1` in $O(1)$ time without an explicit sort.
- **Actual Behavior:** The leading column of the index is `claim_lease_expires_at`. The leading sort key in the query is a dynamic `CASE` statement computing intervals against `v_selection_time`. PostgreSQL cannot map this dynamic expression to B-Tree index ordering.
- **Technical Consequence:** The PostgreSQL query planner must execute an explicit `Sort Node` across all active queue candidates before applying `LockRows` and `LIMIT 1`. While functionally correct, queue claims incur $O(N \log N)$ in-memory sort latency as queue depth increases.
- **Status:** **`PARTIALLY VERIFIED`** (Query executes, but index acceleration claims are invalidated).

---

#### `VERIF-REV110-04`: Overbroad Deadlock-Freedom Proof Omitting Relation Locks
- **Severity:** `HIGH`
- **Location:** [PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md), lines 183–220.
- **Evidence:** Theorem 1 states:
  `out-degree(T_claim) = 0 at all times ... can never participate in a deadlock cycle with any transaction. Cycles(G) = \emptyset AT ALL TIMES.`
- **Architectural Invariant:** Deadlock-freedom proofs must account for relation-level locks, triggers, and maintenance contention.
- **Actual Behavior:** `FOR UPDATE SKIP LOCKED` and `NOWAIT` do not apply to relation-level `RowShareLock` or `RowExclusiveLock` acquisitions. If a concurrent transaction requests or holds table lock mode $\ge 4$, $T_{claim}$ blocks in `LockAcquireExtended`, creating a wait edge.
- **Status:** **`NOT RESOLVED (WITHDRAWN)`**. The theorem must be scoped strictly to tuple locks among managed DML procedures.

---

#### `VERIF-REV110-05`: Lock Matrix Synchronization Failure
- **Severity:** `HIGH`
- **Location:** [PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md), lines 80–100, 154–199.
- **Evidence:**
  - Section 4 describes Revision 1.7 (`LIMIT 100`, internal exception `70001 (CANDIDATE_SKIPPED)`).
  - Section 7 describes Revision 1.8 (`streaming cursor`, `SAVEPOINT sv_claim_outbox`).
  - Section 8 describes Revision 1.9 (`FOR UPDATE OF a, o SKIP LOCKED`).
  - The document contains **zero sections for Revision 1.10**.
- **Architectural Invariant:** The master lock order matrix must be authoritative and fully synchronized with the candidate SQL specification.
- **Actual Behavior:** The document describes three discarded historical implementations and contradicts the Revision 1.10 candidate specification.
- **Status:** **`NOT RESOLVED`**.

---

#### `VERIF-REV110-06`: Ten-Attempt Bound as Cross-Invocation Starvation Hazard
- **Severity:** `HIGH`
- **Location:** [PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md), lines 145–200.
- **Evidence:**
  `v_max_candidate_attempts CONSTANT INTEGER := 10;`
- **Architectural Invariant:** The queue algorithm should ensure progress for eligible candidates even when head-of-line candidates are contended.
- **Actual Behavior:** If the top 10 candidates are locked by long-running parent approval transitions, the function aborts after 10 subtransaction rollbacks and returns empty. The exclusion array `v_excluded_outbox_ids` is lost when the function exits. The next call begins again at candidate 1, repeating the same 10 collisions and permanently blocking candidate 11+.
- **Status:** **`PARTIALLY VERIFIED`** (Bounded execution verified; starvation freedom across invocations disproved).

---

#### `VERIF-REV110-07`: Obsolete Column Names in Previous Remediation Narrative
- **Severity:** `MEDIUM`
- **Location:** Previous remediation report text vs Section 5 DDL.
- **Evidence:** The previous chat report presented:
  `WHEN o.dispatch_status = 'failed' AND o.retry_count < o.max_retries THEN 0`
- **Actual Schema:** Authoritative DDL uses `status` and `dispatch_attempt`. Columns `dispatch_status`, `retry_count`, and `max_retries` do not exist.
- **Status:** **`VERIFIED — STATIC EVIDENCE`** (Corrected in SQL contract; narrative error isolated).

---

#### `VERIF-REV110-08`: Explicit Procedural Parameter Validation
- **Severity:** `MEDIUM`
- **Location:** [PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md), lines 110–124.
- **Evidence:**
  ```sql
  IF p_worker_capability IS NOT NULL AND p_worker_capability NOT IN ('class_a', 'class_b', 'class_c') THEN
      RAISE EXCEPTION 'INVALID_WORKER_CAPABILITY: Must be class_a, class_b, class_c, or NULL'
          USING ERRCODE = '22023';
  END IF;
  ```
- **Architectural Invariant:** Parameter domain validation must reject unsupported non-null values without claiming impossible SQL column `CHECK` constraints on arguments.
- **Actual Behavior:** Procedural validation is correctly implemented with SQLSTATE `22023`.
- **Status:** **`VERIFIED — STATIC EVIDENCE`**.

---

#### `VERIF-REV110-09`: Subtransaction Rollback Hygiene & Memory Persistence
- **Severity:** `MEDIUM`
- **Location:** [PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md), lines 147–199.
- **Evidence:** Verified against `pl_exec.c:exec_stmt_block` in PostgreSQL 16.2+.
- **Actual Behavior:** Catches `55P03`, executes `RollbackAndReleaseCurrentSubTransaction()`, releases L3 outbox lock, retains `v_outbox.outbox_id` in PL/pgSQL memory, updates `v_excluded_outbox_ids`, and resets transaction-local GUCs cleanly.
- **Status:** **`VERIFIED — STATIC EVIDENCE`**.

---

#### `VERIF-REV110-10`: Hallucinated Trigger Name in Documentation
- **Severity:** `MEDIUM`
- **Location:** [PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md), line 236.
- **Evidence:** Document cites `trg_enforce_approval_results_immutability` on `approval_results`.
- **Actual Schema:** The authoritative SQL contract defines only `trg_reconciliation_append_only` on `operator_reconciliation_records`. No trigger named `trg_enforce_approval_results_immutability` exists in the contract.
- **Status:** **`NOT RESOLVED`**.

---

## 10. Final Verification Decision & Audit Verdict

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    FINAL ADVERSARIAL AUDIT VERDICT                                           |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
|                                                                                                              |
|                                       HOLD — REMEDIATION REQUIRED                                            |
|                                                                                                              |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

### Justification:
While the Revision 1.10 forensic candidate made meaningful progress on PL/pgSQL variable persistence and non-blocking tuple locking, it **cannot be approved** due to two critical defects and four high-severity specification issues:
1. **Critical:** Deploying the master SQL contract fails immediately on line 2079 with SQLSTATE `42883` due to the `ALTER FUNCTION` signature mismatch (`VERIF-REV110-01`).
2. **Critical:** 33 of the claimed 60 catalog verifier assertions are missing from the SQL function body, and the verifier documentation tests a non-existent legacy procedure rather than `claim_approval_for_dispatch` (`VERIF-REV110-02`).
3. **High:** The deadlock-freedom theorem claims an unconditional global guarantee ($\text{out-degree} = 0 \text{ at all times}$) that ignores PostgreSQL relation-level locks and must be formally qualified (`VERIF-REV110-04`).
4. **High:** The master `LOCK_ORDER_AND_TRANSACTION_MATRIX.md` document is out of sync, documenting legacy Revisions 1.7–1.9 and omitting Revision 1.10 entirely (`VERIF-REV110-05`).
5. **High:** The partial queue index does not match the dynamic query collation, requiring full in-memory sorts on every claim attempt (`VERIF-REV110-03`).
6. **High:** The 10-attempt cap creates a head-of-line blocking hazard across separate function invocations (`VERIF-REV110-06`).

### Mandatory Remediation Tasks Prior to Next Audit:
1. Fix line 2079 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` to `ALTER FUNCTION public.claim_approval_for_dispatch(TEXT, INTEGER, TEXT) OWNER TO agentops_queue_admin;`.
2. Fully implement assertions 28 through 60 in `verify_schema_drift()`, including catalog verification for `claim_approval_for_dispatch(TEXT, INTEGER, TEXT)`.
3. Update `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md` with a complete Revision 1.10 section documenting the re-anchored hierarchy, the non-blocking claim exception, and the 6x6 matrix.
4. Formally qualify the deadlock theorem in all documentation to reflect scoped relation- and tuple-level invariants.
5. Reconcile the partial index definition `idx_approval_outbox_queue` with the candidate query sort order, or document the explicit sort overhead as an accepted latency trade-off.
6. Specify dispatcher runtime backoff semantics to prevent cross-invocation head-of-line blocking on the 10-attempt cap.

### Preserved Governance Boundaries:
- Architecture Version remains strictly **`V3.4.10 — FROZEN`**.
- Track 1 remains on **`HOLD — REMEDIATION REQUIRED`**.
- Tracks 2 and 3 remain strictly **`BLOCKED`**.
- PostgreSQL and Redis/Valkey disposable test harnesses remain strictly **`NOT AUTHORIZED`**.
- Zero live execution, zero code modifications in `app/`, `tests/`, `migrations/`, `alembic/`.

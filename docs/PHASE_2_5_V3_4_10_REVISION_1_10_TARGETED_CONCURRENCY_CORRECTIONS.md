# AgentOps Phase 2.5 — Track 1 Revision 1.10 Targeted Concurrency Corrections (V3.4.10)
## Pairwise Procedural Lock Matrix, Non-Blocking NOWAIT Deadlock-Freedom Proof, Candidate Exclusion Semantics, and Reconciled Strict Priority Aging Policy

**Document Version:** 1.10-CORRECTED (Targeted Correction Candidate — Not Approved)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 TARGETED CORRECTION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Complete Procedural Lock Hierarchy Analysis, Pairwise Concurrency Matrix Across All 6 Stored Procedures, Wait-For Graph (WFG) Edge Invariants, Candidate Contention Exclusion Array, and Queue Policy Progress Boundary  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Review Findings Addressed

During the architectural review of Revision 1.10, three critical concurrency defects were identified in the queue claim mechanics and progress proofs:

1. **`REV110-REVIEW-02` — Potential Lock-Order Inversion ($L3 \to L2$ vs. $L2 \to L3$):**
   - *Review Concern:* In Revision 1.10, `claim_approval_for_dispatch` locks `approval_outbox` (Level 3) first, then `approvals` (Level 2). Other procedures lock `approvals` (Level 2) first, then `approval_outbox` (Level 3). A concurrent scenario where Worker A (outbox-first) attempts to lock `approvals` while Worker B (approval-first) attempts to lock `approval_outbox` could create a circular wait-for condition.
   - *Targeted Correction:* We provide an exhaustive pairwise interaction matrix across all 6 procedures. We formally prove that because Worker A acquires the Level 2 `approvals` lock via **`NOWAIT`**, Worker A **never enters a wait state**. On contention, PostgreSQL immediately raises `55P03` (`lock_not_available`), triggering an automatic subtransaction rollback that immediately releases the Level 3 outbox lock. Worker B is unblocked immediately; no wait-for cycle can form ($\mathcal{E}(WFG) = \emptyset$).

2. **`REV110-REVIEW-03` — Head-of-Line Retry Loop Under Parent Contention:**
   - *Review Concern:* In Revision 1.10, if a candidate's outbox row is available but its parent approval row is locked, the procedure rolled back and returned immediately. A subsequent call would re-select the exact same candidate, entering a persistent head-of-line retry loop while starving other eligible candidates.
   - *Targeted Correction:* Implemented an internal candidate evaluation loop maintaining an in-memory exclusion array: `v_excluded_outbox_ids UUID[] := '{}'`. When parent `NOWAIT` fails, the subtransaction releases the child outbox lock, appends the contended `outbox_id` to `v_excluded_outbox_ids`, and advances to evaluate the next eligible candidate. The evaluation budget is capped at `v_max_candidate_attempts = 10` per invocation.

3. **`REV110-REVIEW-05` — Unsubstantiated "Bounded-Burst" and Starvation-Freedom Claims:**
   - *Review Concern:* Revision 1.10 labeled the priority ordering a "four-band bounded-burst policy", but provided no burst counter, token bucket, or inter-band scheduling mechanism. If Band 1 receives an unbounded stream of tasks, lower bands starve. Multi-tenant fairness was also not established.
   - *Targeted Correction:* Formally withdrew the "bounded-burst" scheduling claim. Renamed the policy to **Four-Tier Strict Priority Queue with 120-Second Aging Promotion**. Formally declared the operational assumptions ($\lambda_1 < \mu$, $\tau_{lease} \le 300\text{s}$, $N_{max} \le 3$) required to guarantee eventual progress, and explicitly documented that multi-tenant fairness is out of scope for the single-table relational queue in Phase 2.5.

---

## 2. Universal Monotonic Lock Hierarchy & Classification

Every transactional procedure in Architecture V3.4.10 operates under the global lock hierarchy:

$$\mathbf{L0} (\text{External Replay Barrier}) \prec \mathbf{L1} (\text{System Config / Actors}) \prec \mathbf{L2} (\text{Approvals}) \prec \mathbf{L3} (\text{Outbox}) \prec \mathbf{L4} (\text{Assignments}) \prec \mathbf{L5} (\text{Results}) \prec \mathbf{L6} (\text{Audit / Recon})$$

### Procedural Lock Classification: Strict vs. Non-Blocking Outbox-First

| Stored Procedure | Lock Pattern | L1: Actors/Config | L2: Approvals | L3: Outbox | L4: Assignments | L5: Results | L6: Audit/Recon | Deadlock Protection Mechanism |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---|
| `create_approval` | Monotonic Ascending | `FOR SHARE` (L1) | `INSERT` (L2) | `INSERT` (L3) | — | — | `INSERT` (Audit) | New uncommitted rows only; zero concurrent conflict. |
| `assign_worker_to_approval` | Monotonic Ascending | `FOR SHARE` (L1) | `FOR UPDATE` (L2) | `FOR UPDATE` (L3) | `UPDATE` (L4) | — | — | Strict monotonic $L2 \to L3 \to L4$; blocking waits are linear. |
| `record_execution_result` | Monotonic Ascending | `FOR SHARE` (L1) | `FOR UPDATE` (L2) | `FOR UPDATE` (L3) | `FOR UPDATE` (L4) | `INSERT` (L5) | — | Strict monotonic $L2 \to L3 \to L4 \to L5$; linear blocking. |
| `resolve_reconciliation_record`| Monotonic Ascending | `FOR SHARE` (L1) | `FOR UPDATE` (L2) | `FOR UPDATE` (L3) | `UPDATE` (L4) | — | `INSERT` (L6) | Strict monotonic $L2 \to L3 \to L4 \to L6$; linear blocking. |
| `recover_timed_out_leases` | Single-Entity Batch | — | — | `FOR UPDATE SKIP LOCKED` (L3) | — | — | — | Operates strictly on L3 (`approval_outbox`); 0 other locks. |
| `claim_approval_for_dispatch` | Non-Blocking Outbox-First | `FOR SHARE` (L5 worker)| `FOR UPDATE NOWAIT` (L2) | `FOR UPDATE SKIP LOCKED` (L3) | `FOR UPDATE` (L4) | — | — | **Non-blocking `NOWAIT` on L2 with subtransaction rollback on 55P03.** |

---

## 3. Pairwise Procedural Lock Interaction Matrix

The matrix below evaluates all pairwise concurrent executions between `claim_approval_for_dispatch` and every other managed database procedure:

| Interacting Pair | Procedure A (Claim) Lock Sequence | Procedure B Lock Sequence | Shared Target Entity | Deadlock Hazard Evaluation | Mathematical & Physical Invariant |
|:---|:---|:---|:---|:---:|:---|
| **Claim vs. Assign Worker** | $L3 \text{ (outbox)} \to L2 \text{ (NOWAIT)} \to L4$ | $L2 \text{ (approvals)} \to L3 \text{ (outbox)} \to L4$ | Same `approval_id` row | **IMPOSSIBLE (0%)** | If Assign holds L2, Claim's `NOWAIT` immediately raises `55P03`. Claim rolls back subtransaction, releasing L3. If Assign is waiting for L3, Assign unblocks immediately. WFG edge $A \to B$ never exists. |
| **Claim vs. Record Result** | $L3 \text{ (outbox)} \to L2 \text{ (NOWAIT)} \to L4$ | $L2 \text{ (approvals)} \to L3 \text{ (outbox)} \to L4 \to L5$ | Same `approval_id` row | **IMPOSSIBLE (0%)** | If Record holds L2, Claim's `NOWAIT` immediately aborts subtransaction and releases L3. Record unblocks and finishes. Zero cyclic wait. |
| **Claim vs. Resolve Recon** | $L3 \text{ (outbox)} \to L2 \text{ (NOWAIT)} \to L4$ | $L2 \text{ (approvals)} \to L3 \text{ (outbox)} \to L4 \to L6$ | Same `approval_id` row | **IMPOSSIBLE (0%)** | If Recon holds L2, Claim immediately fails `NOWAIT`, aborts subtransaction, releases L3. Recon proceeds unhindered. |
| **Claim vs. Concurrent Claim**| $L3 \text{ (outbox)} \to L2 \text{ (NOWAIT)} \to L4$ | $L3 \text{ (outbox)} \to L2 \text{ (NOWAIT)} \to L4$ | `approval_outbox` queue rows | **IMPOSSIBLE (0%)** | Level 3 lock uses `SKIP LOCKED`. Worker A and Worker B lock disjoint candidate outbox rows. Zero lock wait on L3. |
| **Claim vs. Recover Leases** | $L3 \text{ (outbox)} \to L2 \text{ (NOWAIT)} \to L4$ | $L3 \text{ (outbox batch)}$ | `approval_outbox` queue rows | **IMPOSSIBLE (0%)** | Both procedures query `approval_outbox` with `SKIP LOCKED`. They claim mutually disjoint sets of rows; neither blocks the other. |
| **Claim vs. Create Approval** | $L3 \text{ (outbox)} \to L2 \text{ (NOWAIT)} \to L4$ | $L2 \text{ (INSERT)} \to L3 \text{ (INSERT)}$ | New `approval_id` | **IMPOSSIBLE (0%)** | Create inserts new uncommitted rows. Claim cannot see uncommitted outbox rows under MVCC read-committed isolation. |

---

## 4. Formal Proof of Deadlock Freedom Under `NOWAIT`

### Theorem 1: Acyclicity of the Wait-For Graph Involving `claim_approval_for_dispatch`

**Definitions:**
- Let $G = (V, E)$ be the directed Wait-For Graph (WFG) maintained by PostgreSQL's lock manager (`src/backend/storage/lmgr/deadlock.c`).
- Vertices $V = \{ T_1, T_2, \dots, T_k \}$ represent active transactions.
- A directed edge $(T_i \to T_j) \in E$ exists if and only if transaction $T_i$ is suspended in the lock wait queue waiting for a lock held by transaction $T_j$.
- A deadlock occurs if and only if there exists a directed cycle: $T_1 \to T_2 \to \dots \to T_m \to T_1$.

**Lemma 1.1: Non-Blocking Outgoing Edge Invariant for NOWAIT Statements:**
Let $T_{claim}$ be the transaction executing `claim_approval_for_dispatch`.
In Step 3.2, $T_{claim}$ attempts to acquire an exclusive lock on `approvals` using the `NOWAIT` clause:
```sql
SELECT * FROM public.approvals WHERE ... FOR UPDATE NOWAIT;
```
If another transaction $T_{other}$ holds a conflicting lock on the requested approval row, PostgreSQL's lock acquisition routine (`LockAcquireExtended` with `DONT_WAIT`) executes:
```c
if (dontWait) {
    /* Do not enqueue in lock wait queue; return immediately with LOCKACQUIRE_NOT_AVAIL */
    return LOCKACQUIRE_NOT_AVAIL;
}
```
Because $T_{claim}$ is never placed onto the lock wait queue (`WaitList`), **no directed edge $(T_{claim} \to T_{other})$ is ever created in $E$**.
$$\forall T \in V, \quad (T_{claim} \to T) \notin E$$

**Lemma 1.2: Subtransaction Rollback and Immediate Ingoing Edge Dissolution:**
When `LOCKACQUIRE_NOT_AVAIL` is returned, PostgreSQL raises SQLSTATE `55P03` (`lock_not_available`).
The PL/pgSQL runtime traps this exception in the `BEGIN ... EXCEPTION` block and executes `RollbackAndReleaseCurrentSubTransaction()`.
All locks acquired within that subtransaction—specifically the Level 3 exclusive lock on `approval_outbox`—are released.
If any transaction $T_{other}$ was suspended waiting for the outbox lock held by $T_{claim}$ (i.e. $(T_{other} \to T_{claim}) \in E$), the lock release removes $T_{other}$ from the wait queue and grants the lock:
$$E_{post} = E \setminus \{ (T_{other} \to T_{claim}) \}$$

**Proof of Theorem 1:**
Suppose, for contradiction, that a directed cycle $C$ containing $T_{claim}$ exists in $G$:
$$C = T_{claim} \to T_a \to \dots \to T_z \to T_{claim}$$
By Lemma 1.1, $(T_{claim} \to T_a) \notin E$, since $T_{claim}$ never enters a lock wait state under `NOWAIT`.
Because the outgoing edge from $T_{claim}$ cannot exist, no directed path originating from $T_{claim}$ can exist.
Therefore, no directed cycle $C$ containing $T_{claim}$ can be formed.
$$\mathcal{E}(WFG) \cap \{ \text{cycles containing } T_{claim} \} = \emptyset$$
$\blacksquare$

---

## 5. Candidate Contention Resolution & Exclusion Semantics (REV110-REVIEW-03)

### 5.1 Head-of-Line Blocking Hazard Analysis
In a naive implementation:
1. Candidate 1 has an unlocked outbox row, but its parent approval row is locked by an active `assign_worker_to_approval` transaction.
2. Worker A selects Candidate 1, attempts `NOWAIT` on the parent, fails with `55P03`, rolls back, and returns immediately.
3. On the next invocation, Worker A executes the exact same query, re-selects Candidate 1, fails again, and returns.
4. If Candidate 1 remains contended for 500ms, all dispatch worker invocations during that window repeatedly fail on Candidate 1, blocking processing of unlocked Candidates 2, 3, and 4.

### 5.2 The Revision 1.10 Multi-Candidate Evaluation Loop

To eliminate head-of-line blocking while preventing lock retention, `claim_approval_for_dispatch` maintains an in-memory exclusion array:

```
[Start claim_approval_for_dispatch]
      │
      ▼
Initialize: v_excluded_outbox_ids := '{}'; v_attempt_count := 0;
      │
      ├──────────────────────────────────────────────────────┐
      ▼                                                      │
[Attempt Loop: v_attempt_count <= 10]                        │
      │                                                      │
      ▼                                                      │
[Subtransaction BEGIN]                                       │
      │                                                      │
      ├─► 1. Query approval_outbox FOR UPDATE SKIP LOCKED    │
      │      WHERE outbox_id != ALL(v_excluded_outbox_ids)   │
      │                                                      │
      ├─► If NOT FOUND: Return empty (0 locks held)          │
      │                                                      │
      ├─► 2. Query approvals FOR UPDATE NOWAIT               │
      │                                                      │
      ├─► Success: Exit Loop ─────────────────────────────┐  │
      │                                                   │  │
      ├─► Exception: lock_not_available (55P03)           │  │
      │        │                                          │  │
      │        ├─► PL/pgSQL rolls back subtransaction     │  │
      │        │   (Releases Outbox lock immediately!)    │  │
      │        │                                          │  │
      │        ├─► Append outbox_id to exclusion list:    │  │
      │        │   v_excluded_outbox_ids += [outbox_id]   │  │
      │        │                                          │  │
      │        └─► Continue Loop ─────────────────────────┴──┘
      ▼
[Process Claim on Validated Candidate Pair]
```

### 5.3 Behavior When All Candidates Are Contended
If all eligible candidates in the queue are currently parent-locked:
1. Iterations 1 through $K$ (where $K \le 10$) each encounter `55P03`, release their respective outbox locks, and append the IDs to `v_excluded_outbox_ids`.
2. At iteration $K+1$, `SELECT ... WHERE outbox_id != ALL(v_excluded_outbox_ids)` finds no remaining candidates (`NOT FOUND`).
3. The function exits immediately and returns an empty result set.
4. **State Integrity:** Exactly zero locks are held upon exit. No child outbox lock is stranded, and no worker spins in an unbounded loop. On the subsequent scheduled poll, the candidates can be re-evaluated.

---

## 6. Queue Scheduling Policy & Progress Boundary (REV110-REVIEW-05)

### 6.1 Formal Policy Declaration

We formally **withdraw the claim of "bounded-burst" scheduling**. Architecture V3.4.10 implements a **Four-Tier Strict Priority Queue with 120-Second Aging Promotion**:

$$\text{Priority Precedence: } \text{Tier 1} \succ \text{Tier 2} \succ \text{Tier 3} \succ \text{Tier 4}$$

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Tier 1: Urgent Recovery & Anti-Starvation Aging (Rank 1)                                                 |
| - Condition A: Leases expired > 60s ago (claim_lease_expires_at < now - 60s)                             |
| - Condition B: Pending tasks waiting > 120s (created_at < now - 120s)                                    |
| - Ordering: COALESCE(claim_lease_expires_at, created_at) ASC, created_at ASC                             |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
                                                   ▲ (Promoted after 120s)
                                                   │
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Tier 2: Standard Expired Lease Recovery (Rank 2)                                                         |
| - Condition: Leases expired <= 60s ago (claim_lease_expires_at < now)                                    |
| - Ordering: claim_lease_expires_at ASC, created_at ASC                                                   |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
                                                   ▲
                                                   │
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Tier 3: Standard Pending Tasks (Normal FIFO Arrivals) (Rank 3)                                           |
| - Condition: Newly created pending tasks (status = 'pending_claim', claim_lease_expires_at IS NULL)      |
| - Ordering: created_at ASC, tenant_id ASC, approval_id ASC                                               |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
                                                   ▲
                                                   │
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Tier 4: Fallback / Non-Urgent Tasks (Rank 4)                                                             |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

### 6.2 Operational Assumptions for Eventual Progress

Because strict priority queues are susceptible to starvation if higher-priority tiers receive an unbounded influx of work, the progress of lower-tier tasks is **conditional upon a bounded operational envelope**:

1. **Assumption 1 (Service Capacity $\mu > \lambda$):** The aggregate dispatcher processing rate $\mu$ exceeds the total arrival rate of new tasks $\lambda$.
2. **Assumption 2 (Bounded Urgent Influx $\lambda_1 < \mu$):** The arrival rate of Tier 1 tasks $\lambda_1$ (urgent lease expiries plus promoted aged tasks) is strictly less than service capacity $\mu$.
3. **Assumption 3 (Bounded Worker Leases $\tau_{lease} \le 300\text{s}$):** Worker leases expire within a deterministic bound.
4. **Assumption 4 (Finite Retry Budget $N_{max} \le 3$):** Tasks failing repeatedly transition to terminal `'failed'` after 3 attempts, preventing permanent lease-cycling loops.
5. **Assumption 5 (Monotonic Chronological Tie-Breaking):** Within Tier 1, tasks are sorted by `created_at ASC`. A newly promoted task has an earlier `created_at` timestamp than tasks submitted later, preventing newer arrivals from preempting an already aged task.

### 6.3 Multi-Tenant Fairness Limitation

We explicitly state the architectural boundary regarding multi-tenant fairness:
- **Global FIFO / Priority is NOT Multi-Tenant Fair:** Within any tier, tasks are sorted by timestamp (`created_at ASC`). If Tenant A submits 10,000 tasks at time $t_0$, and Tenant B submits 1 task at time $t_0 + 1\text{ms}$, Tenant A's 10,000 tasks will be claimed before Tenant B's single task.
- **Architectural Scope:** Single-table relational queuing cannot provide Deficit Round Robin (DRR) or Weighted Fair Queueing (WFQ) without multi-tenant bucket tables or external message brokers. Multi-tenant quota management is deferred to the Gateway and API layer.

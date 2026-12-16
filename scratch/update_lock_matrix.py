def generate_lock_order_matrix():
    path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md'
    
    content = """# AgentOps Phase 2.5 — Track 1 Universal Lock Ordering & Transaction Matrix (V3.4.10)
## Formal Strict Ascending Row-Lock Hierarchy, Two-Stage Queue Claim Protocol, and Static Deadlock-Freedom Architecture

**Document Version:** 1.10 (Authoritative Remediation Candidate — Post-Adversarial Verification)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Scope-Qualified Tuple-Level Deadlock Proof, Re-Anchored Monotonic Hierarchy (L0–L6), Non-Blocking Inverted Consumer Protocol, PostgreSQL Relation-Level Compatibility Matrix, Pairwise Procedural WFG Analysis, and Operational Retry Backoff Policy  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Universal Canonical Lock Hierarchy (NEW-10-08, AUDIT-REV15-01, FINDING-04)

To prevent circular wait-for dependencies among concurrent transactions executing the managed workflows, the canonical global hierarchy orders database resources monotonically:

$$\mathbf{L0:} \text{External Replay Ledger (Redis/Valkey)} \prec \mathbf{L1:} \text{gateway\_security\_config (L1)} \prec \mathbf{L2:} \text{public.approvals (L2)} \prec \mathbf{L3:} \text{public.approval\_outbox (L3)} \prec \mathbf{L4:} \text{public.approval\_worker\_assignments (L4)} \prec \mathbf{L5:} \text{public.system\_actors (L5 FOR SHARE)} \prec \mathbf{L6:} \text{Append Targets (Results, Recon, Audit)}$$

```
+───────────────────────────────────────────────────────────+──────────────────────────+───────────────────────────────────────────+
| Level                                                     | Target Resource          | Lock Acquisition Mechanism                |
+───────────────────────────────────────────────────────────+──────────────────────────+───────────────────────────────────────────+
| Level 0: External Replay Ledger Coordination (NEW-10-01)   | Redis/Valkey / Spanner   | Atomic SETNX with TTL=600s                |
| Level 1: Read-Only System Configuration                   | gateway_security_config  | AccessShareLock (Snapshot Read)           |
| Level 2: Parent Approvals Rows (Core State Entity)        | public.approvals         | SELECT ... FOR UPDATE [NOWAIT]            |
| Level 3: Child Outbox Rows (Queue Lifecycle Entity)       | public.approval_outbox   | SELECT ... FOR UPDATE SKIP LOCKED         |
| Level 4: Worker Assignment Fencing & Renewal              | approval_worker_assignments | SELECT ... FOR UPDATE NOWAIT / UPDATE  |
| Level 5: System Actor Validation & Authentication         | public.system_actors     | SELECT ... FOR SHARE NOWAIT               |
| Level 6: Immutable Append Targets (Results, Audit, Recon) | Results, Audit, Recon    | INSERT (Strictly Append-Only)             |
+───────────────────────────────────────────────────────────+──────────────────────────+───────────────────────────────────────────+
```

---

## 2. Complete Transaction Locking Inventory across All 6 Managed Procedures

| Managed Stored Procedure | L0: External Replay | L1: Security Config | L2: Approvals (Parent) | L3: Outbox (Queue) | L4: Assignments | L5: System Actors | L6: Append Targets |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|
| `create_approval` | Atomic `SETNX` | `AccessShareLock` | `INSERT` (Self-held L2) | `INSERT` (Self-held L3) | — | — | `INSERT audit` (L6) |
| `assign_worker_to_approval` | Atomic `SETNX` | `AccessShareLock` | `FOR UPDATE` (L2) | `FOR UPDATE` (L3) | `UPDATE status='fenced'` (L4) | `FOR SHARE` (L5) | `INSERT assignments`, `INSERT audit` (L6) |
| `ingest_approval_result` | Atomic `SETNX` | `AccessShareLock` | `FOR UPDATE` (L2) | `FOR UPDATE` (L3) | `FOR SHARE` (L4) | `FOR SHARE` (L5) | `INSERT results` (L6) |
| `resolve_ambiguous_class_c_approval`| Atomic `SETNX`| `AccessShareLock` | `FOR UPDATE` (L2) | `FOR UPDATE` (L3) | `UPDATE status='fenced'` (L4) | `FOR SHARE` (L5) | `INSERT recon` (L6) |
| `reconcile_expired_class_c_outbox` | — | — | `FOR UPDATE SKIP LOCKED` (L2)| `FOR UPDATE SKIP LOCKED` (L3)| `UPDATE status='fenced'` (L4) | — | `INSERT recon` (L6) |
| `claim_approval_for_dispatch` | — | — | `FOR UPDATE NOWAIT` (L2) | `FOR UPDATE SKIP LOCKED` (L3)| `FOR UPDATE NOWAIT` (L4) | `FOR SHARE NOWAIT` (L5) | In-place L2/L3/L4 `UPDATE` |

---

## 3. PostgreSQL Relation-Level vs. Tuple-Level Lock Mechanics

### 3.1 Lock Scope Differentiation
In PostgreSQL, locking operates across distinct architectural layers:
1. **Relation-Level (Table) Locks (`LockRelationOid`):** Acquired upon opening any relation (`relation_open`). These locks govern DDL and concurrent table access.
2. **Tuple-Level (Row) Locks (`heap_lock_tuple` / `LockTuple`):** Acquired on individual heap tuples. Clauses such as `SKIP LOCKED` and `NOWAIT` apply **strictly and exclusively** to tuple locks.

### 3.2 Corrected PostgreSQL Relation-Lock Compatibility Matrix
The table below specifies PostgreSQL relation-level lock compatibility (`src/backend/storage/lmgr/lock.c`):

```
+──────────────────────────+───────────────────────────────────────────────────────────────────────────────────────────+
| Lock Mode Acquired       | Compatible Modes (Do NOT Conflict)        | Conflicting Modes (WILL BLOCK)                |
+──────────────────────────+───────────────────────────────────────────+───────────────────────────────────────────────+
| AccessShareLock (mode 1) | Modes 1, 2, 3, 4, 5, 6, 7                 | AccessExclusiveLock (mode 8)                  |
| RowShareLock (mode 2)    | AccessShare, RowShare, RowExclusive, Share | ShareRowExclusive (5), Exclusive (7), AccessExcl (8) |
| RowExclusiveLock (mode 3)| AccessShare, RowShare, RowExclusive       | Share (4), ShareRowExcl (5), Excl (7), AccessExcl (8) |
+──────────────────────────+───────────────────────────────────────────+───────────────────────────────────────────────+
```

#### Critical Corrections:
- `RowShareLock` (mode 2, acquired during `SELECT ... FOR UPDATE` or `FOR SHARE`) **IS COMPATIBLE** with `ShareLock` (mode 4).
- `RowShareLock` conflicts with `ShareRowExclusiveLock` (mode 5), `ExclusiveLock` (mode 7), and `AccessExclusiveLock` (mode 8).
- Between `RowShareLock` (mode 2) and `RowExclusiveLock` (mode 3), they are **mutually compatible**.
- Consequently, all six managed DML procedures acquire only modes 1, 2, and 3, ensuring zero relation-level conflicts among themselves.

---

## 4. The Deliberate Non-Blocking Consumer Exception in `claim_approval_for_dispatch`

### 4.1 Physical Acquisition Sequence vs. Canonical Order
While mutating procedures follow the canonical order $\mathbf{L2} (\text{Approvals}) \prec \mathbf{L3} (\text{Outbox}) \prec \mathbf{L4} (\text{Assignments}) \prec \mathbf{L5} (\text{System Actors})$, the queue claim routine physically executes:

$$\mathbf{L3} (\text{approval\_outbox}) \longrightarrow \mathbf{L2} (\text{approvals}) \longrightarrow \mathbf{L4} (\text{approval\_worker\_assignments}) \longrightarrow \mathbf{L5} (\text{system\_actors})$$

### 4.2 Architectural Justification
- `claim_approval_for_dispatch` is a queue consumer.
- Work discovery requires querying queue metadata (lease expiration, capability class, dispatch attempt, and priority tiers) located exclusively on `approval_outbox` (L3).
- The procedure cannot know which approval row to lock in L2 until candidate discovery identifies an eligible outbox row in L3.

### 4.3 Deadlock Avoidance via Dynamic Non-Blocking Preemption
Because `claim_approval_for_dispatch` reverses L2 and L3, Havender's Theorem (which requires an identical total order across all participants) does not apply. Deadlock freedom is achieved dynamically via **subtransaction-isolated non-blocking abort-and-release**:
1. $T_{claim}$ locks child outbox row $o \in \mathbf{L3}$ with `FOR UPDATE SKIP LOCKED`.
2. Concurrently, $T_m$ (`assign_worker_to_approval`) holds parent approval row $a \in \mathbf{L2}$ and attempts to acquire $o \in \mathbf{L3}$. $T_m$ blocks on $o$, creating wait edge $T_m \to T_{claim}$.
3. $T_{claim}$ requests row $a \in \mathbf{L2}$ using `FOR UPDATE NOWAIT`.
4. Because row $a$ is held by $T_m$, PostgreSQL immediately raises SQLSTATE `55P03` (`lock_not_available`) rather than waiting.
5. The subtransaction block catches `55P03` and executes `RollbackAndReleaseCurrentSubTransaction()`, which **instantly aborts the subtransaction and releases row lock $o \in \mathbf{L3}$**.
6. Edge $T_m \to T_{claim}$ is dissolved. $T_m$ unblocks and commits.
7. $T_{claim}$ records $o$ in `v_excluded_outbox_ids` and evaluates the next candidate.

---

## 5. Exhaustive 6x6 Pairwise Procedural Lock Interaction Matrix

The matrix below evaluates all 36 pairwise interactions across the six managed procedures:

| | 1. Create | 2. Assign Worker | 3. Ingest Result | 4. Resolve Recon | 5. Reconcile Class C | 6. Claim Dispatch |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|
| **1. Create Approval** | Self-compatible (Disjoint keys) | No conflict (MVCC isolation) | No conflict (MVCC isolation) | No conflict (MVCC isolation) | No conflict (MVCC isolation) | No conflict (MVCC isolation) |
| **2. Assign Worker** | No conflict | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | Non-blocking (`reconcile` uses `SKIP LOCKED`) | **Acyclic (Claim uses NOWAIT)** |
| **3. Ingest Result** | No conflict | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** (Same execution_id) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | Non-blocking (`reconcile` uses `SKIP LOCKED`) | **Acyclic (Claim uses NOWAIT)** |
| **4. Resolve Recon** | No conflict | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | Non-blocking (`reconcile` uses `SKIP LOCKED`) | **Acyclic (Claim uses NOWAIT)** |
| **5. Reconcile Class C**| No conflict | Non-blocking (`SKIP LOCKED`) | Non-blocking (`SKIP LOCKED`) | Non-blocking (`SKIP LOCKED`) | Non-blocking (`SKIP LOCKED` on L3/L2)| Non-blocking (`SKIP LOCKED` on L3) |
| **6. Claim Dispatch** | No conflict | **Acyclic (Claim uses NOWAIT)** | **Acyclic (Claim uses NOWAIT)** | **Acyclic (Claim uses NOWAIT)** | Non-blocking (`SKIP LOCKED` on L3) | Non-blocking (`SKIP LOCKED` on disjoint items)|

---

## 6. Formally Scoped Deadlock-Freedom Guarantee

### 6.1 Withdrawal of Unqualified Zero-Out-Degree Claim
The claim that $\text{out-degree}(T_{claim}) = 0 \text{ at all times}$ across all database lock scopes is formally **WITHDRAWN**. Relation-level locks (`RowShareLock`, `RowExclusiveLock`) do not support non-blocking clauses and can block if external administrative locks or DDL acquire mode $\ge 4$.

### 6.2 Scoped Deadlock Theorem
> **Theorem (Tuple-Level Deadlock Freedom of Managed Workloads):**  
> Under the operational invariants that:  
> 1. All concurrent database operations execute strictly via the six managed stored procedures.  
> 2. Zero concurrent transactions execute DDL or administrative queries acquiring table lock modes $\ge 4$.  
> 3. Zero external unmanaged queries execute raw DML on core tables.  
>  
> Then:  
> 1. Relation-level locks are mutually compatible (modes 1, 2, and 3), producing zero relation-level wait edges.  
> 2. All tuple-level row locks requested by `claim_approval_for_dispatch` specify `SKIP LOCKED` or `NOWAIT`.  
> 3. Contention triggers SQLSTATE `55P03`, rolling back the subtransaction and releasing row locks without enqueuing $T_{claim}$ into `WaitList`.  
> 4. Consequently, $\text{out-degree}(T_{claim}) = 0$ in the tuple-level Wait-For Graph, and $T_{claim}$ cannot participate in a tuple-level deadlock cycle.

---

## 7. Ten-Attempt Cap, Liveness Limitations, and Operational Retry Policy

### 7.1 Liveness Limitation & Counterexample
`claim_approval_for_dispatch` bounds loop execution with `v_max_candidate_attempts = 10`.
- **Counterexample:** Suppose candidates 1 through 10 in the priority queue have contended parent approvals (e.g. concurrent transitions). Candidate 11 is available and uncontentious.
- **Outcome:** The function evaluates candidates 1–10, catches `55P03`, appends outbox IDs to `v_excluded_outbox_ids`, hits the 10-attempt cap, and executes `RETURN;` (empty result). Candidate 11 is never inspected.
- **Cross-Invocation Blocking:** On the subsequent invocation, `v_excluded_outbox_ids` is reset to `'{}'`. The dispatcher restarts at candidate 1, repeating the same 10 collisions and returning empty again.

### 7.2 Operational Retry Backoff Policy
To prevent busy-spinning and starvation of downstream candidates across separate calls:
1. **Exponential Backoff with Full Jitter:** When a dispatcher receives an empty claim result while queue backlog is reported:
   $$t_{\text{wait}} = \min(t_{\text{max}}, t_{\text{base}} \times 2^{\text{attempt}}) \times \text{random}(0.5, 1.5)$$
   with $t_{\text{base}} = 50\text{ms}$ and $t_{\text{max}} = 2000\text{ms}$.
2. **Telemetry & Monitoring:** Dispatcher runtime reports:
   - `dispatcher_claim_empty_total`
   - `dispatcher_claim_contention_aborts_total`
   - `queue_oldest_pending_age_seconds`
3. **Alert Thresholds:** Alert triggers if Tier 3 queue age exceeds 180 seconds or if empty claim rate exceeds 20% while queue depth $> 0$.
"""

    with open(path, 'w', encoding='utf-8') as f:
        f.write(content)
    print(f"Updated {path} successfully.")

if __name__ == '__main__':
    generate_lock_order_matrix()

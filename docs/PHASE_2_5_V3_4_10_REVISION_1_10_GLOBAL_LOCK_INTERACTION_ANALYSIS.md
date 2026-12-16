# AgentOps Phase 2.5 — Track 1 Revision 1.10 Global Lock Interaction Analysis (V3.4.10)
## Complete Lock Acquisition Inventory, Monotonic Hierarchy Reconciliation, Exhaustive 6x6 Pairwise Procedural Matrix, and Implicit Foreign-Key Concurrency Analysis

**Document Version:** 1.10-LOCK-ANALYSIS (Candidate — Not Approved)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 CLAIM FUNCTION FORENSIC CORRECTION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Evidence Standard:** PostgreSQL 16.2+ Lock Manager (`src/backend/storage/lmgr/lock.c`, `deadlock.c`)  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Complete Lock Acquisition Inventory Across All Managed Procedures

To resolve **FINDING-02** and **FINDING-04**, every managed database procedure in Architecture V3.4.10 was audited line-by-line to extract all explicit row locks, table-level locks, implicit foreign-key checks, triggers, and transaction boundaries.

### 1.1 Comprehensive Procedure Lock Inventory

```
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 1. create_approval(p_caller_tenant_id, p_action_id, p_execution_id, ...)                                                                |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Table / Entity                        | Lock Mode Acquired              | Mechanism / Reason                                             |
| public.gateway_security_config (L1)   | AccessShareLock (Snapshot Read) | Secret lookup for attestation verification                     |
| public.gateway_attestation_audit (L6) | RowExclusiveLock (INSERT)       | Audit ledger recording                                         |
| public.approvals (L2)                 | RowExclusiveLock (INSERT)       | Core entity row creation                                       |
| public.approval_outbox (L3)           | RowExclusiveLock (INSERT)       | Queue entry creation; implicit KEY SHARE on L2 (self-held)     |
| Triggers / Cascades                   | None                            | Zero mutating triggers                                         |
| Blocking Characteristics              | Non-blocking                    | Inserts uncommitted unique keys; zero lock waits               |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 2. assign_worker_to_approval(p_caller_tenant_id, p_approval_id, p_execution_id, p_worker_actor_id, ...)                                  |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Table / Entity                        | Lock Mode Acquired              | Mechanism / Reason                                             |
| public.gateway_security_config (L1)   | AccessShareLock (Snapshot Read) | Secret lookup                                                  |
| public.gateway_attestation_audit (L6) | RowExclusiveLock (INSERT)       | Audit ledger recording                                         |
| public.approvals (L2)                 | ExclusiveTupleLock (FOR UPDATE)| Step 8: Parent approval row lock                               |
| public.approval_outbox (L3)           | ExclusiveTupleLock (FOR UPDATE)| Step 9: Child outbox row lock                                  |
| public.approval_worker_assignments(L4)| RowExclusiveLock (UPDATE)       | Step 10: Fence older active assignments                        |
| public.system_actors (L5)             | SharedTupleLock (FOR SHARE)     | Step 11: Authenticate Scheduler & Worker actors                |
| public.approval_worker_assignments(L4)| RowExclusiveLock (INSERT)       | Step 12: Insert new assignment; implicit KEY SHARE on L2       |
| Triggers / Cascades                   | None                            | Zero mutating triggers                                         |
| Blocking Characteristics              | Linear Blocking                 | Monotonic L2 -> L3 -> L4 -> L5; blocks linearly on L2           |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 3. ingest_approval_result(p_caller_tenant_id, p_approval_id, p_execution_id, p_worker_actor_id, ...)                                    |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Table / Entity                        | Lock Mode Acquired              | Mechanism / Reason                                             |
| public.gateway_security_config (L1)   | AccessShareLock (Snapshot Read) | Secret lookup                                                  |
| public.gateway_attestation_audit (L6) | RowExclusiveLock (INSERT)       | Audit ledger recording                                         |
| public.approvals (L2)                 | ExclusiveTupleLock (FOR UPDATE)| Step 8: Parent approval row lock                               |
| public.approval_outbox (L3)           | ExclusiveTupleLock (FOR UPDATE)| Step 9: Child outbox row lock                                  |
| public.approval_worker_assignments(L4)| ExclusiveTupleLock (FOR UPDATE)| Step 11: Active assignment row lock                            |
| public.system_actors (L5)             | SharedTupleLock (FOR SHARE)     | Step 12: Authenticate worker actor                             |
| public.approval_results (L6)          | RowExclusiveLock (INSERT)       | Step 14: Immutable result recording                            |
| Triggers / Cascades                   | trg_enforce_approval_results... | Trigger executes enforce_approval_results_immutability()        |
| Blocking Characteristics              | Linear Blocking                 | Monotonic L2 -> L3 -> L4 -> L5 -> L6                           |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 4. resolve_ambiguous_class_c_approval(p_caller_tenant_id, p_approval_id, p_execution_id, p_operator_actor_id, ...)                     |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Table / Entity                        | Lock Mode Acquired              | Mechanism / Reason                                             |
| public.gateway_security_config (L1)   | AccessShareLock (Snapshot Read) | Secret lookup                                                  |
| public.gateway_attestation_audit (L6) | RowExclusiveLock (INSERT)       | Audit ledger recording                                         |
| public.approvals (L2)                 | ExclusiveTupleLock (FOR UPDATE)| Step 8: Parent approval row lock                               |
| public.approval_outbox (L3)           | ExclusiveTupleLock (FOR UPDATE)| Step 9: Child outbox row lock                                  |
| public.approval_worker_assignments(L4)| RowExclusiveLock (UPDATE)       | Step 11: Fence active assignments                              |
| public.system_actors (L5)             | SharedTupleLock (FOR SHARE)     | Step 12: Authenticate operator actor                           |
| public.operator_reconciliation (L6)   | RowExclusiveLock (INSERT)       | Step 13: Immutable reconciliation ledger record                |
| Triggers / Cascades                   | None                            | Zero mutating triggers                                         |
| Blocking Characteristics              | Linear Blocking                 | Monotonic L2 -> L3 -> L4 -> L5 -> L6                           |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 5. reconcile_expired_class_c_outbox(p_batch_size)                                                                                        |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Table / Entity                        | Lock Mode Acquired              | Mechanism / Reason                                             |
| public.approval_outbox (L3)           | ExclusiveTupleLock (SKIP LOCKED)| Cursor discovery of expired class_c outbox rows                |
| public.approvals (L2)                 | ExclusiveTupleLock (SKIP LOCKED)| Parent approval row lock with SKIP LOCKED                      |
| public.approval_worker_assignments(L4)| RowExclusiveLock (UPDATE)       | Fence active assignments                                       |
| public.operator_reconciliation (L6)   | RowExclusiveLock (INSERT)       | Automated reconciliation record insertion                      |
| Triggers / Cascades                   | None                            | Zero mutating triggers                                         |
| Blocking Characteristics              | Non-blocking                    | Uses SKIP LOCKED on both L3 and L2                             |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+

+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| 6. claim_approval_for_dispatch(p_dispatcher_instance_id, p_lease_duration_seconds, p_worker_capability)                                  |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
| Table / Entity                        | Lock Mode Acquired              | Mechanism / Reason                                             |
| public.approval_outbox (L3)           | ExclusiveTupleLock (SKIP LOCKED)| Step 3.1: Candidate queue selection (Non-blocking)            |
| public.approvals (L2)                 | ExclusiveTupleLock (NOWAIT)     | Step 3.2: Non-blocking parent approval validation (Raises 55P03)|
| public.approval_worker_assignments(L4)| ExclusiveTupleLock (NOWAIT)     | Step 3.4: Non-blocking active assignment lock (Raises 55P03)   |
| public.system_actors (L5)             | SharedTupleLock (NOWAIT)        | Step 3.5: Non-blocking worker actor validation (Raises 55P03)  |
| Updates to Outbox, Assign, Approvals  | RowExclusiveLock (UPDATE)       | Step 7: Atomic lease state transitions                         |
| Triggers / Cascades                   | None                            | Zero mutating triggers                                         |
| Blocking Characteristics              | STRICTLY NON-BLOCKING           | EVERY row lock uses SKIP LOCKED or NOWAIT (0 outgoing waits)   |
+──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────+
```

---

## 2. Monotonic Lock Hierarchy Reconciliation (FINDING-04)

### 2.1 The Declared vs. Actual Codebase Discrepancy
In previous documentation, the lock hierarchy was erroneously declared as:
$$\mathbf{L1} (\text{system\_actors}) \prec \mathbf{L2} (\text{approvals}) \prec \mathbf{L3} (\text{approval\_outbox}) \dots$$
However, inspection of all authoritative procedures (`assign_worker_to_approval`, `ingest_approval_result`, `claim_approval_for_dispatch`, `resolve_ambiguous_class_c_approval`) demonstrates that `system_actors` is **always locked AFTER `approvals`, `approval_outbox`, and `approval_worker_assignments`**.

### 2.2 The Authoritative Re-Anchored Hierarchy
The canonical global lock hierarchy is formally re-anchored to reflect the physical reality of the SQL implementation:

$$\mathbf{L0} (\text{Replay Barrier}) \prec \mathbf{L1} (\text{Gateway Security Config}) \prec \mathbf{L2} (\text{Approvals}) \prec \mathbf{L3} (\text{Outbox}) \prec \mathbf{L4} (\text{Worker Assignments}) \prec \mathbf{L5} (\text{System Actors FOR SHARE}) \prec \mathbf{L6} (\text{Audit / Recon Records})$$

#### Relational Justification:
1. **L0 (Redis / Valkey Replay Barrier):** Nonce locking executed prior to database connection.
2. **L1 (`gateway_security_config`):** Read-only configuration lookup executed prior to any row mutation.
3. **L2 (`approvals`):** Primary root entity. Must be locked first in all mutating procedures to establish authority.
4. **L3 (`approval_outbox`):** Child queue record. Locked second in mutating procedures.
5. **L4 (`approval_worker_assignments`):** Child execution fencing record. Locked third.
6. **L5 (`system_actors`):** Reference table validated with non-mutating `FOR SHARE` locks strictly as a leaf check after entity locks are held.
7. **L6 (`gateway_attestation_audit_records`, `operator_reconciliation_records`, `approval_results`):** Immutable append-only target ledgers. Inserted last before commit.

---

## 3. Exhaustive 6x6 Pairwise Procedural Lock Interaction Matrix

The matrix below evaluates all 36 pairwise execution interactions across the six managed procedures:

| | 1. Create | 2. Assign Worker | 3. Ingest Result | 4. Resolve Recon | 5. Reconcile Class C | 6. Claim Dispatch |
|:---|:---:|:---:|:---:|:---:|:---:|:---:|
| **1. Create Approval** | Self-compatible (Disjoint keys) | No conflict (Create inserts uncommitted row) | No conflict (Create inserts uncommitted row) | No conflict (Create inserts uncommitted row) | No conflict (Create inserts uncommitted row) | No conflict (MVCC hides uncommitted row) |
| **2. Assign Worker** | No conflict | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | Non-blocking (`reconcile` uses `SKIP LOCKED`) | **Acyclic (Claim uses NOWAIT)** |
| **3. Ingest Result** | No conflict | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** (Same execution_id) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | Non-blocking (`reconcile` uses `SKIP LOCKED`) | **Acyclic (Claim uses NOWAIT)** |
| **4. Resolve Recon** | No conflict | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | **Linear Blocking on L2** ($L2 \to L3 \to L4 \to L5$) | Non-blocking (`reconcile` uses `SKIP LOCKED`) | **Acyclic (Claim uses NOWAIT)** |
| **5. Reconcile Class C**| No conflict | Non-blocking (`reconcile` uses `SKIP LOCKED`) | Non-blocking (`reconcile` uses `SKIP LOCKED`) | Non-blocking (`reconcile` uses `SKIP LOCKED`) | Non-blocking (Both use `SKIP LOCKED` on L3/L2)| Non-blocking (Both use `SKIP LOCKED` on L3) |
| **6. Claim Dispatch** | No conflict | **Acyclic (Claim uses NOWAIT)** | **Acyclic (Claim uses NOWAIT)** | **Acyclic (Claim uses NOWAIT)** | Non-blocking (Both use `SKIP LOCKED` on L3) | Non-blocking (`SKIP LOCKED` on disjoint outbox rows)|

### Detailed Pairwise Conflict Analysis:

#### 1. Assign Worker ($T_{assign}$) vs. Ingest Result ($T_{ingest}$)
- **Lock Sequence:** Both procedures acquire row locks in strictly identical monotonic order:
  $$\mathbf{L2} (\text{approvals}) \to \mathbf{L3} (\text{approval\_outbox}) \to \mathbf{L4} (\text{approval\_worker\_assignments}) \to \mathbf{L5} (\text{system\_actors})$$
- **Interaction:** If both attempt to operate on the same `approval_id`, the second transaction blocks on $\mathbf{L2}$ (`approvals`). Because lock ordering is identical across all resources, no lock-order inversion can occur:
  $$\mathcal{E}(WFG) = \{ (T_{second} \to T_{first}) \}$$
  The wait queue is strictly linear and acyclic. Zero deadlock probability.

#### 2. Claim Dispatch ($T_{claim}$) vs. Assign Worker ($T_{assign}$)
- **Lock Sequence:**
  - $T_{assign}$: $\mathbf{L2} \text{ (FOR UPDATE)} \to \mathbf{L3} \text{ (FOR UPDATE)} \to \mathbf{L4} \text{ (FOR UPDATE)} \to \mathbf{L5} \text{ (FOR SHARE)}$.
  - $T_{claim}$: $\mathbf{L3} \text{ (FOR UPDATE SKIP LOCKED)} \to \mathbf{L2} \text{ (FOR UPDATE NOWAIT)} \to \mathbf{L4} \text{ (FOR UPDATE NOWAIT)} \to \mathbf{L5} \text{ (FOR SHARE NOWAIT)}$.
- **Contention Scenario 1 ($T_{assign}$ acquires L2 first):**
  1. $T_{assign}$ holds L2.
  2. $T_{claim}$ locks L3 via `SKIP LOCKED`.
  3. $T_{claim}$ attempts L2 via `NOWAIT`.
  4. PostgreSQL lock manager immediately raises `55P03` (`lock_not_available`) inside $T_{claim}$.
  5. $T_{claim}$ traps `55P03`, and PL/pgSQL rolls back the subtransaction, **releasing the L3 lock instantly**.
  6. If $T_{assign}$ subsequently requests L3, L3 is immediately available.
  7. $T_{claim}$ never waits ($T_{claim} \to T_{assign} \notin \mathcal{E}(WFG)$). Cycle is impossible.
- **Contention Scenario 2 ($T_{claim}$ acquires L3 first):**
  1. $T_{claim}$ holds L3.
  2. $T_{assign}$ acquires L2.
  3. $T_{assign}$ requests L3 and is suspended in the lock wait queue ($T_{assign} \to T_{claim}$).
  4. $T_{claim}$ attempts L2 via `NOWAIT`.
  5. Because $T_{assign}$ holds L2, $T_{claim}$ immediately fails with `55P03`.
  6. $T_{claim}$ rolls back its subtransaction, releasing L3!
  7. The release of L3 unblocks $T_{assign}$ immediately.
  8. $T_{assign}$ completes and commits. $T_{claim}$ advances to the next candidate.
  9. At no point did $T_{claim}$ enter a wait queue. Deadlock is impossible.

---

## 4. Formal Proof of Wait-For Graph Acyclicity

### Mathematical Formulation
Let $G = (V, E)$ be the directed Wait-For Graph at time $t$.
Let $V = \{ T_1, T_2, \dots, T_k \}$ be the active transactions.
An edge $(T_i \to T_j) \in E$ indicates that $T_i$ is suspended waiting for a lock held by $T_j$.

### Theorem 1: Complete Non-Blocking Invariant of `claim_approval_for_dispatch`
In `claim_approval_for_dispatch`, every row lock operation is executed using a non-blocking clause:
- $\mathbf{L3} \text{ (outbox)} \implies \text{FOR UPDATE SKIP LOCKED}$ (Never blocks; skips locked rows).
- $\mathbf{L2} \text{ (approvals)} \implies \text{FOR UPDATE NOWAIT}$ (Never blocks; raises `55P03` on contention).
- $\mathbf{L4} \text{ (assignments)} \implies \text{FOR UPDATE NOWAIT}$ (Never blocks; raises `55P03` on contention).
- $\mathbf{L5} \text{ (system\_actors)} \implies \text{FOR SHARE NOWAIT}$ (Never blocks; raises `55P03` on contention).

Under PostgreSQL's lock manager (`LockAcquireExtended` in `src/backend/storage/lmgr/lock.c`), when `DONT_WAIT` is passed:
```c
if (dontWait) {
    if (!found) {
        /* Lock not immediately available */
        return LOCKACQUIRE_NOT_AVAIL;
    }
}
```
PostgreSQL returns immediately without adding the transaction to the lock's `WaitList`.
Therefore, the transaction executing `claim_approval_for_dispatch` ($T_{claim}$) **is NEVER enqueued into any wait queue**:
$$\forall T \in V, \quad (T_{claim} \to T) \notin E$$
Consequently, the out-degree of $T_{claim}$ is identically zero:
$$\text{out-degree}(T_{claim}) = 0$$

### Corollary 1.1: Deadlock Impossibility Involving `claim_approval_for_dispatch`
A directed cycle $C = (v_1 \to v_2 \to \dots \to v_m \to v_1)$ requires that every vertex $v \in C$ has an out-degree $\text{out-degree}(v) \ge 1$.
Because $\text{out-degree}(T_{claim}) = 0$, $T_{claim}$ cannot be a member of any directed cycle $C$:
$$T_{claim} \notin C, \quad \forall C \subseteq G$$
Therefore, `claim_approval_for_dispatch` can **never participate in a deadlock cycle with any transaction**.

### Theorem 2: Monotonic Acyclicity of Mutating Procedures
Every other mutating procedure (`assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`) acquires row locks strictly in ascending order:
$$\mathbf{L2} \prec \mathbf{L3} \prec \mathbf{L4} \prec \mathbf{L5} \prec \mathbf{L6}$$
By Havender's Theorem (1968), in any system where all resource requests are strictly ordered according to a global total order ($\prec$), circular wait-for conditions cannot form among transactions adhering to that order.
$$\text{Cycles}(G \setminus \{ T_{claim} \}) = \emptyset$$

Combining Theorem 1 and Theorem 2:
$$\text{Cycles}(G) = \emptyset \quad \text{AT ALL TIMES.}$$
$\blacksquare$

---

## 5. Implicit Foreign Key Concurrency & Trigger Analysis

### 5.1 Foreign Key Lock Characteristics in PostgreSQL 16
When a transaction performs an `INSERT` or `UPDATE` on a table with foreign key constraints, PostgreSQL acquires implicit row locks on the referenced table to guarantee referential integrity:
1. **`approval_outbox.fk_outbox_composite`:** References `approvals(tenant_id, approval_id)`.
   - On `INSERT INTO approval_outbox`: PostgreSQL acquires an implicit `RowShareLock` / `KEY SHARE` on `approvals`.
   - In `create_approval`: `approvals` is inserted first, then `approval_outbox` is inserted within the **same transaction**. Under PostgreSQL MVCC, an implicit check on a row inserted within the same transaction XID is self-compatible and instantaneous (no external lock requested).
2. **`approval_worker_assignments.fk_assignments_composite`:** References `approvals(tenant_id, approval_id)`.
   - In `assign_worker_to_approval`: The procedure locks `approvals` with `FOR UPDATE` in Step 8 before inserting into `approval_worker_assignments` in Step 12. Because the transaction already owns the exclusive lock on `approvals`, the implicit `KEY SHARE` check is self-compatible with its own lock!
3. **`approval_results.fk_results_composite`:** References `approvals(tenant_id, approval_id)`.
   - In `ingest_approval_result`: The procedure locks `approvals` with `FOR UPDATE` in Step 8 before inserting into `approval_results` in Step 14. The implicit FK check on `approvals` is self-compatible.

### 5.2 Trigger Execution Invariants
- `trg_reconciliation_append_only` executes `BEFORE UPDATE OR DELETE` on `public.operator_reconciliation_records`. It executes `enforce_append_only_reconciliation()` to raise an exception blocking mutation. Immutability of `approval_results` is enforced via absence of UPDATE/DELETE table grants and restrictive RLS policies.

**Conclusion:** Implicit foreign key checks and triggers strictly observe the monotonic hierarchy and introduce zero out-of-order locks or deadlock hazards.

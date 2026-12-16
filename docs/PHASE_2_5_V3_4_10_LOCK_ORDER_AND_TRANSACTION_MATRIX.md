# AgentOps Phase 2.5 — Track 1 Universal Lock Ordering & Transaction Matrix (V3.4.10)
## Formal Strict Ascending Row-Lock Hierarchy, Two-Stage Queue Claim Protocol, and Static Deadlock-Freedom Architecture

**Document Version:** 1.10 (Targeted Remediation 6 Candidate — Post-Independent Audit 6)
**Date:** November 20, 2026
**Status:** REVISION 1.10 REMEDIATION CANDIDATE (`HOLD — AWAITING INDEPENDENT AUDIT 7`)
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
| `claim_approval_for_dispatch` | — | — | `FOR UPDATE NOWAIT` (L2, Step 3.2) | `FOR UPDATE NOWAIT` (L3, Step 3.3b)| `FOR UPDATE NOWAIT` (L4, Step 3.4) | `FOR SHARE NOWAIT` (L5, Step 5) | In-place L2/L3/L4 `UPDATE` |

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

## 4. Two-Stage Queue Claim Protocol: Strict Ascending Lock Order Restoration (REM5-CRIT, REM6)

### 4.1 Elimination of Inverted Lock Acquisition
Prior to Revision 1.10 Remediation 5, queue claim routines acquired outbox locks (L3) prior to approval locks (L2), creating an inverted acquisition order. The **Two-Stage Queue Claim Protocol** completely eliminates this inversion by decoupling candidate discovery from row locking:

$$\mathbf{Stage\ 1\ (Discovery):}\quad \text{Plain } \mathbf{SELECT} \text{ on } \mathbf{L3}\text{ (Zero row locks held; AccessShareLock only)}$$
$$\mathbf{Stage\ 2\ (Forward\ Locking):}\quad \mathbf{L2}\ (\text{approvals}) \longrightarrow \mathbf{L3}\ (\text{approval\_outbox}) \longrightarrow \mathbf{L4}\ (\text{approval\_worker\_assignments}) \longrightarrow \mathbf{L5}\ (\text{system\_actors})$$

### 4.2 Candidate Identity Preservation & Forward Locking Mechanics
1. **Stage 1 Discovery:** Plain `SELECT * INTO v_outbox FROM public.approval_outbox ... LIMIT 1;` executes under `rls_approval_outbox_queue_discovery`. No row locks (`FOR UPDATE`) are requested.
2. **Scalar Identity Capture (AUDIT6-01):** Discovered candidate IDs are immediately preserved in dedicated scalar variables (`v_candidate_outbox_id`, `v_candidate_approval_id`, `v_candidate_tenant_id`).
3. **Service-Selected Tenant Binding (AUDIT6-02):** The candidate tenant context is bound via `PERFORM set_config('agentops.authenticated_tenant', v_tenant_id, true);`.
4. **Canonical Step 3.2 (Level 2):** Parent approval row is locked first: `SELECT * INTO v_approval FROM public.approvals WHERE approval_id = v_candidate_approval_id AND tenant_id = v_tenant_id FOR UPDATE NOWAIT;`.
5. **Canonical Step 3.3b (Level 3):** Outbox candidate row is locked second: `SELECT * INTO v_outbox FROM public.approval_outbox o WHERE o.outbox_id = v_candidate_outbox_id AND o.tenant_id = v_tenant_id AND o.status = 'pending_claim' FOR UPDATE NOWAIT;`.
6. **Canonical Step 3.4 (Level 4):** Active worker assignment is locked third: `SELECT * INTO v_assignment FROM public.approval_worker_assignments ... FOR UPDATE NOWAIT;`.
7. **Canonical Step 3.5 (Level 5):** Worker actor is validated fourth: `SELECT * INTO v_worker FROM public.system_actors ... FOR SHARE NOWAIT;`.

Because all row locks are acquired in strictly ascending order ($L2 \prec L3 \prec L4 \prec L5$), Havender's Single-Resource Order Theorem is satisfied across single tuples of these relations.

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

## 6. Concurrency Boundaries, Scoped Invariants, and UNPROVEN Properties (AUDIT6-03)

### 6.1 Statically Proven Invariant
Static specification analysis proves that all state-changing database functions acquire explicit row locks in the strictly ascending canonical hierarchy:
$$\mathbf{L2: approvals} \prec \mathbf{L3: approval\_outbox} \prec \mathbf{L4: approval\_worker\_assignments} \prec \mathbf{L5: system\_actors} \prec \mathbf{L6: append\_targets}$$
Because no transaction acquires an L3 lock before an L2 lock, pairwise inverse-order cyclic deadlocks between single tuples are mathematically impossible under static analysis.

### 6.2 Empirical Concurrency Boundary: UNPROVEN Global Deadlock Freedom
In accordance with `AUDIT6-03`, the platform team explicitly retracts any unqualified claims of "guaranteed 100% deadlock freedom". Global deadlock freedom across all transaction interleavings remains **`UNPROVEN`** because:
1. **Asymmetric Lock Modes:** In `reconcile_expired_class_c_outbox`, Level 4 (`approval_worker_assignments`) uses blocking `FOR UPDATE`, whereas `claim_approval_for_dispatch` uses `FOR UPDATE NOWAIT`.
2. **Contention Backoff vs Mathematical Progress:** `NOWAIT` causes immediate transaction abort (`lock_not_available`), which is an operational contention-backoff heuristic rather than a mathematical proof of deadlock-free progress.
3. **Implicit Foreign Key Locks:** Under PostgreSQL engine mechanics, inserting or updating child rows (`approval_outbox`) triggers implicit `FOR KEY SHARE` locks on referenced parent rows (`approvals`).
4. **Multi-Tuple Contention:** Batch operations touching multiple tuples in the same relation can encounter lock-order inversions if tuples are processed in differing orders.

Therefore, global deadlock freedom, starvation freedom, and cross-tenant scheduling fairness are formally classified as **`UNPROVEN`** pending separately authorized runtime concurrency stress testing.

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

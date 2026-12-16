import re

def update_global_lock_analysis():
    path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md'
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()

    # 1. Fix trigger reference in Section 5.2
    old_trigger = "### 5.2 Trigger Execution Invariants\n- `trg_enforce_approval_results_immutability` executes `BEFORE UPDATE OR DELETE` on `approval_results`. It strictly raises an exception to block mutation; it performs zero child table queries and acquires zero additional locks."
    new_trigger = "### 5.2 Trigger Execution Invariants\n- `trg_reconciliation_append_only` executes `BEFORE UPDATE OR DELETE` on `public.operator_reconciliation_records`. It executes `enforce_append_only_reconciliation()` to raise an exception blocking mutation. Immutability of `approval_results` is enforced via absence of UPDATE/DELETE table grants and restrictive RLS policies."
    if old_trigger in text:
        text = text.replace(old_trigger, new_trigger)
        print("Updated trigger reference in Section 5.2")
    else:
        text = re.sub(r'### 5\.2 Trigger Execution Invariants.*?(?=###|\Z)', new_trigger + "\n\n", text, flags=re.DOTALL)
        print("Replaced trigger section via regex")

    # 2. Fix relation lock compatibility & scoped deadlock theorem in Section 4
    old_thm = re.search(r'## 4\. Mathematical Graph-Theoretic Cycle-Freedom Proof.*?(?=## 5|\Z)', text, re.DOTALL)
    if old_thm:
        scoped_proof = """## 4. Mathematical Graph-Theoretic Cycle-Freedom Proof & Scoped Deadlock Guarantees

### 4.1 Scope Qualification and Relation-Level Lock Compatibility
In PostgreSQL (`src/backend/storage/lmgr/lock.c`), table-level relation locks differ fundamentally from tuple locks:
- **Relation Lock Compatibility:**
  - `RowShareLock` (mode 2, acquired during `SELECT ... FOR UPDATE` or `FOR SHARE`) **is compatible with `ShareLock` (mode 4)**.
  - `RowShareLock` conflicts with `ShareRowExclusiveLock` (mode 5), `ExclusiveLock` (mode 7), and `AccessExclusiveLock` (mode 8).
  - `RowExclusiveLock` (mode 3, acquired during `UPDATE`, `INSERT`, `DELETE`) conflicts with modes 4, 5, 7, and 8.
  - Between `RowShareLock` (mode 2) and `RowExclusiveLock` (mode 3), they are **mutually compatible**.
- **Withdrawal of Unqualified Claim:** The statement that $\\text{out-degree}(T_{claim}) = 0$ at all times across all database lock scopes is formally **WITHDRAWN**. Relation-level locks do not support non-blocking syntax. If external administrative operations acquire table lock mode $\\ge 4$, $T_{claim}$ enters `WaitList`.

### 4.2 Theorem 1: Scoped Tuple-Level Non-Blocking Invariant
Under the explicit operational conditions that:
1. All concurrent operations execute strictly within the six managed stored procedures.
2. Zero concurrent operations execute DDL or administrative commands acquiring table lock modes $\\ge 4$.
3. Zero external unmanaged queries execute raw DML on core tables.

Then:
- All relation-level locks acquired are mutually compatible (modes 1, 2, 3), resulting in zero relation-level wait edges.
- Every row lock requested by `claim_approval_for_dispatch` specifies `SKIP LOCKED` or `NOWAIT`.
- In `src/backend/storage/lmgr/lock.c`, when `DONT_WAIT` is passed:
  ```c
  if (dontWait) {
      if (!found) {
          return LOCKACQUIRE_NOT_AVAIL;
      }
  }
  ```
  PostgreSQL immediately returns `LOCKACQUIRE_NOT_AVAIL`, raising SQLSTATE `55P03` (`lock_not_available`) without enqueuing $T_{claim}$ into `WaitList`.
- All subsequent mutations in Step 7 update tuples previously locked by $T_{claim}$ in Step 3, incurring zero row-lock waits.
- Consequently, within this managed domain:
  $$\\text{out-degree}(T_{claim}) = 0$$

### 4.3 Theorem 2: Cycle Freedom Involving `claim_approval_for_dispatch`
Because $\\text{out-degree}(T_{claim}) = 0$ in the tuple-level Wait-For Graph (WFG) under the scoped conditions, $T_{claim}$ cannot participate in any directed cycle $C$:
$$T_{claim} \\notin C, \\quad \\forall C \\subseteq G$$
Furthermore, when $T_{claim}$ encounters contention on parent approval $\\mathbf{L2}$, catching `55P03` in the subtransaction exception block triggers `RollbackAndReleaseCurrentSubTransaction()`, which **immediately releases the child outbox lock $\\mathbf{L3}$**, dissolving any incoming wait edge from concurrent mutating procedures.

### 4.4 Theorem 3: Monotonic Acyclicity of Mutating Procedures
Mutating procedures (`assign_worker_to_approval`, `ingest_approval_result`, `resolve_ambiguous_class_c_approval`) acquire row locks strictly in ascending order $\\mathbf{L2} \\prec \\mathbf{L3} \\prec \\mathbf{L4} \\prec \\mathbf{L5} \\prec \\mathbf{L6}$. By Havender's Theorem, no cycles can form among transactions adhering to that order.

Combining Theorems 1, 2, and 3:
$$\\text{Cycles}(G) = \\emptyset \\quad \\text{under scoped managed DML workloads.}$$
"""
        text = text[:old_thm.start()] + scoped_proof + text[old_thm.end():]
        print("Updated Section 4 with scoped deadlock proof and relation lock matrix")

    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f"Saved {path} successfully.")

if __name__ == '__main__':
    update_global_lock_analysis()

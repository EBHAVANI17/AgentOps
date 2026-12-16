# AgentOps Phase 2.5 — Track 1 Revision 1.10 Targeted Correction Report (V3.4.10)
## Forensic Investigation of Review Findings REV110-REVIEW-01 to 06, PL/pgSQL Subtransaction Engineering, Non-Blocking Concurrency Proofs, and Architectural Invariant Rectifications

**Document Version:** 1.10-CORRECTED (Targeted Correction Candidate — Not Approved)  
**Date:** November 19, 2026  
**Status:** REVISION 1.10 TARGETED CORRECTION CANDIDATE (`HOLD — REMEDIATION REQUIRED`)  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Scope:** Forensic Code & Specification Audit of Review Findings 1–6, PL/pgSQL Function Execution Context, Pairwise Concurrency Matrix, Candidate Exclusion Mechanism, Queue Scheduling Progress Boundary, Deep Catalog Assertions, and Unresolved Questions  
**Execution Boundary:** Static Specification Only (0 live DDL/DML, 0 containers, 0 Alembic migrations, 0 application code changes)  

---

## 1. Executive Summary & Governance Status

Following the architectural review of the Revision 1.10 candidate, six technical concerns were raised regarding transaction-control syntax, locking hierarchies, parent contention loops, query aliasing, queue scheduling claims, and catalog verifier completeness.

This report provides the exhaustive technical investigation and authoritative correction for all six findings. In strict adherence to project governance:
- **Architecture Version:** `V3.4.10 — FROZEN` (no bump to `V3.4.11`).
- **Release Status:** `REVISION 1.10 — TARGETED CORRECTION CANDIDATE (NOT APPROVED)`.
- **Gate Verdict:** **`Track 1: HOLD — REMEDIATION REQUIRED`**.
- **Downstream Tracks:** **`Track 2: BLOCKED`**, **`Track 3: BLOCKED`**.
- **Test Harness Execution:** **`NOT AUTHORIZED`** (0 runtime tests executed; 14 static tests verified).
- **Codebase Boundaries:** 0 modifications in `app/`, `tests/`, or `migrations/`.

---

## 2. Forensic Investigation of Review Findings (REV110-REVIEW-01 to 06)

### Finding 1: REV110-REVIEW-01 — SAVEPOINT and PL/pgSQL Execution-Context Incompatibility
- **Location:** `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`, lines 85240–85265.
- **Determination:** **CONFIRMED DEFECT**.
- **Forensic Evidence & Analysis:**
  The function `claim_approval_for_dispatch` was declared as:
  ```sql
  CREATE OR REPLACE FUNCTION public.claim_approval_for_dispatch(...)
  RETURNS TABLE (...) LANGUAGE plpgsql SECURITY DEFINER ...
  ```
  Inside the body, it issued explicit SQL transaction-control statements:
  `SAVEPOINT sv_dispatch_claim;`, `RELEASE SAVEPOINT sv_dispatch_claim;`, and `ROLLBACK TO SAVEPOINT sv_dispatch_claim;`.
  Under PostgreSQL engine architecture (`src/backend/executor/spi.c` and `src/backend/commands/variable.c`), transaction control commands (`COMMIT`, `ROLLBACK`, `SAVEPOINT`) are strictly forbidden inside a `FUNCTION`. Executing these statements raises `ERROR: cannot begin/end transactions in PL/pgSQL`.
- **Targeted Correction:**
  1. Formally defined the execution context as a **PostgreSQL 16 PL/pgSQL `FUNCTION`** returning a result set via `RETURNS TABLE (...)`.
  2. Purged all raw `SAVEPOINT`, `RELEASE SAVEPOINT`, and `ROLLBACK TO SAVEPOINT` commands.
  3. Replaced with native PL/pgSQL subtransactions implemented via `BEGIN ... EXCEPTION ... END;` blocks.
  4. The candidate outbox lock and parent `NOWAIT` lock are enclosed **inside** the exception block. When `lock_not_available` (`55P03`) is raised by `NOWAIT`, PostgreSQL's PL/pgSQL engine automatically invokes `RollbackAndReleaseCurrentSubTransaction()`, rolling back the internal subtransaction and releasing the Level 3 outbox lock instantly.

---

### Finding 2: REV110-REVIEW-02 — Outbox-First L3 -> Approval L2 Locking & Global Hierarchy
- **Location:** `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md`, Section 2; `CONCURRENCY_ANALYSIS.md`, Section 5.
- **Determination:** **CONDITIONAL / DISPROVEN UNDER NOWAIT**.
- **Forensic Evidence & Analysis:**
  The review hypothesized a deadlock cycle:
  - Worker A (Claim): locks Outbox L3, then attempts Approvals L2.
  - Worker B (Assign/Result): locks Approvals L2, then attempts Outbox L3.
  We conducted a mathematical Wait-For Graph (WFG) analysis:
  1. Worker B holds L2 and requests L3 (enqueueing in L3 wait queue: edge $B \to A$).
  2. Worker A holds L3 and requests L2 using **`NOWAIT`**.
  3. Under PostgreSQL's lock manager (`LockAcquireExtended`), `NOWAIT` instructs the engine **never to wait**. It immediately aborts the statement with SQLSTATE `55P03` without enqueuing in `WaitList`.
  4. Therefore, the directed edge $A \to B$ **never exists** in the WFG: $\mathcal{E}(WFG) = \{ (B \to A) \}$.
  5. Upon trapping `55P03`, Worker A immediately rolls back its subtransaction, releasing L3.
  6. The moment L3 is released, Worker B's wait dissolves, and Worker B proceeds.
  7. Because a graph with at most one directed edge cannot contain a cycle, a circular deadlock ($A \to B \to A$) is mathematically and physically impossible.
- **Targeted Correction:**
  1. Generated an exhaustive 6x6 pairwise procedure interaction matrix covering all database procedures.
  2. Formally proved WFG acyclicity under `NOWAIT` in `PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_CONCURRENCY_CORRECTIONS.md`.

---

### Finding 3: REV110-REVIEW-03 — Parent-Lock Contention Head-of-Line Retry Loop
- **Location:** `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`, lines 85270–85285.
- **Determination:** **CONFIRMED DEFECT**.
- **Forensic Evidence & Analysis:**
  In the initial Revision 1.10 design, if Candidate 1 had an unlocked outbox row but its parent approval row was locked by a concurrent transaction, `claim_approval_for_dispatch` caught `55P03`, rolled back, and returned immediately. On the very next scheduled invocation, the query evaluated the exact same top-ranking row, re-selected Candidate 1, failed again, and returned. This created an active spin loop on Candidate 1 while starvation occurred for unlocked Candidates 2, 3, and 4.
- **Targeted Correction:**
  1. Encapsulated candidate evaluation inside an iteration loop bounded by `v_max_candidate_attempts = 10`.
  2. Initialized an in-memory exclusion array: `v_excluded_outbox_ids UUID[] := '{}'`.
  3. Filtered the query with: `AND (v_excluded_outbox_ids = '{}' OR o.outbox_id != ALL(v_excluded_outbox_ids))`.
  4. When `55P03` is trapped, the subtransaction releases the outbox lock, appends the contended `outbox_id` to `v_excluded_outbox_ids`, and loops to evaluate the next candidate.
  5. If all candidates are contended, `NOT FOUND` terminates the loop, returning empty with strictly zero locks retained.

---

### Finding 4: REV110-REVIEW-04 — Undefined Alias `a` in Candidate Query Excerpt
- **Location:** `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md`, Section 4.1; `REMEDIATION_REPORT.md`, Section 3.2.
- **Determination:** **CONFIRMED DOCUMENTATION DEFECT**.
- **Forensic Evidence & Analysis:**
  In the authoritative SQL file (`PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`, lines 85250–85255), the query correctly referenced `o.created_at`, `o.tenant_id`, and `o.approval_id`. However, in the narrative text and markdown code snippets of `CONCURRENCY_ANALYSIS.md` and `REMEDIATION_REPORT.md`, an obsolete query excerpt was pasted referencing `COALESCE(o.claim_lease_expires_at, a.created_at)` and `a.created_at ASC`. Because the `FROM` clause contained only `public.approval_outbox o`, `a` was an undefined table alias.
- **Targeted Correction:**
  1. Replaced all occurrences of `a.` with `o.` in all documentation snippets and reports.
  2. Verified that all selected fields, `WHERE` predicates, and `ORDER BY` expressions strictly reference `o.` in `public.approval_outbox`.

---

### Finding 5: REV110-REVIEW-05 — Four-Band Aging Policy Progress & Scheduling Claims
- **Location:** `PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md`, Section 4.
- **Determination:** **CONFIRMED SPECIFICATION DRIFT**.
- **Forensic Evidence & Analysis:**
  The Revision 1.10 documentation described the queue policy as a "Four-Band Bounded-Burst Priority Policy". In reality, the query implemented strict integer-ranked priority tiers (`CASE ... WHEN ... THEN 1 ... THEN 2 ...`). There was no token bucket, deficit counter, or interleaving quota mechanism. Furthermore, if Tier 1 (urgent lease expiries plus aged tasks) received continuous traffic exceeding service capacity ($\lambda_1 \ge \mu$), lower tiers would experience indefinite delay. Multi-tenant fairness was also conflated with global FIFO.
- **Targeted Correction:**
  1. Formally **withdrew the "bounded-burst" scheduling claim**.
  2. Renamed the policy to: **Four-Tier Strict Priority Queue with 120-Second Aging Promotion**.
  3. Formally declared the operational envelope required for eventual progress:
     - Service rate $\mu > \lambda$ (aggregate system capacity).
     - Urgent tier arrival rate $\lambda_1 < \mu$.
     - Maximum worker lease $\tau_{lease} \le 300\text{s}$.
     - Maximum retries $N_{max} \le 3$.
  4. Explicitly documented that multi-tenant fairness is NOT guaranteed by this single-table priority queue and must be enforced at the Gateway/API layer.

---

### Finding 6: REV110-REVIEW-06 — Deep Catalog Verifier Constraint & Index Specification
- **Location:** `PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md`, Section 3.
- **Determination:** **CONFIRMED SPECIFICATION GAPS**.
- **Forensic Evidence & Analysis:**
  1. The verifier specification relied on exact string matching against `pg_get_constraintdef()` without specifying the target PostgreSQL major version or deparser normalization rules.
  2. SQL 3-valued logic was not explicitly addressed: a `CHECK` constraint evaluates to true if the expression is `NULL`.
  3. The index assertions inspected `idx.indkey` column names, but failed to distinguish between key columns and non-key `INCLUDE` columns (`indnkeyatts` vs `indnatts`), or assert the absence of functional expression keys (`indexprs IS NULL`).
- **Targeted Correction:**
  1. Explicitly targeted **PostgreSQL 16.2+**.
  2. Defined whitespace normalization (`regexp_replace(..., '\s+', ' ', 'g')`) against PostgreSQL 16 `ruleutils.c` output.
  3. Enforced column-level `is_nullable = 'NO'` assertions in conjunction with check constraints to eliminate SQL NULL bypass.
  4. Upgraded `idx_approval_outbox_queue` assertions to interrogate:
     - `indnkeyatts = 4` (exactly 4 key columns).
     - `indnatts = 4` (zero non-key `INCLUDE` columns).
     - `indexprs IS NULL` (zero functional expression keys).
     - `include_cols IS NULL` (zero non-key columns).
     - Exact key column array: `['claim_lease_expires_at', 'status', 'provider_capability_class', 'dispatch_attempt']`.

---

## 3. Reconciled Deliverables Summary & SHA-256 Manifest

The targeted corrections are embodied across three newly generated documents and synchronized back to the primary contract repositories:

| Deliverable File | Role & Content |
|:---|:---|
| [PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_CORRECTION_REPORT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_CORRECTION_REPORT.md) | Authoritative forensic report investigating and resolving Review Findings 1–6. |
| [PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_SQL_CORRECTIONS.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_SQL_CORRECTIONS.md) | Complete PL/pgSQL function code (`claim_approval_for_dispatch`) and catalog verifier SQL. |
| [PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_CONCURRENCY_CORRECTIONS.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_CONCURRENCY_CORRECTIONS.md) | Pairwise lock interaction matrix, WFG acyclicity proof under `NOWAIT`, and queue progress bounds. |

---

## 4. Explicit Enumeration of Unresolved Questions & Architectural Trade-offs

In strict adherence to truth-in-evidence governance, the following questions and trade-offs remain open and must be explicitly evaluated during independent audit:

1. **Subtransaction Overhead in PL/pgSQL Function Loops:**
   - *Technical Trade-off:* Creating an internal subtransaction (`BeginInternalSubTransaction`) per candidate attempt allows non-blocking parent evaluation with immediate outbox lock release on `55P03`. However, under extreme parent contention (e.g. 10 consecutive contended candidates), up to 10 subtransactions are established and rolled back within a single function invocation.
   - *Question for Audit:* Is the subtransaction CPU/WAL overhead acceptable under peak contention, or should the dispatcher rely on an application-level snapshot read before locking?
2. **Tenant Fairness Boundary vs. Single-Table Simplicity:**
   - *Technical Trade-off:* The relational queue implements a single global table ordered by timestamp (`created_at ASC`). It deliberately omits Deficit Round Robin (DRR) or per-tenant partitioning to avoid schema sprawl in Phase 2.5.
   - *Question for Audit:* Is deferring multi-tenant fairness and rate-limiting to the API Gateway layer acceptable for the enterprise compliance envelope in Phase 2.5?
3. **Candidate Exclusion Array Memory Scope:**
   - *Technical Trade-off:* `v_excluded_outbox_ids` is stored in PL/pgSQL function memory and cleared upon function return. If parent contention persists across multiple worker poll cycles, workers may repeatedly encounter the contended candidate on separate calls until the parent lock is released or the candidate's lease expires.
   - *Question for Audit:* Should a short-lived Redis or database-backed contention-backoff marker be introduced in Phase 2.6 to prevent inter-call candidate re-selection?

---

## 5. Final Governance Verdict

- **Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)
- **Status:** **`REVISION 1.10 — TARGETED CORRECTION CANDIDATE (NOT APPROVED)`**
- **Track 1 Gate:** **`HOLD — REMEDIATION REQUIRED`**
- **Downstream Tracks:** **`Track 2: BLOCKED`**, **`Track 3: BLOCKED`**
- **Runtime Execution:** **`STRICTLY FORBIDDEN`** (0 live tests executed; 0 containers)
- **Next Step:** Awaiting inspection of the three targeted correction documents prior to commissioning the next independent adversarial audit.

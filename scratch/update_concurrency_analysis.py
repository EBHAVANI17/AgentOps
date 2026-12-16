import re

def update_concurrency_analysis():
    path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()

    new_sections = """

---

## 4. Query Sorting Strategy, Index Collation, and Execution Cost Analysis (VERIF-REV110-03)

### 4.1 Index Alignment vs. Dynamic Priority Expression
The partial queue index is defined as:
```sql
CREATE INDEX idx_approval_outbox_queue 
ON public.approval_outbox (claim_lease_expires_at, status, provider_capability_class, dispatch_attempt) 
WHERE status IN ('pending_claim', 'claimed', 'dispatched');
```
The candidate discovery query sorts by:
```sql
ORDER BY
    [4-Band Dynamic CASE Expression evaluated against v_selection_time] ASC,
    [Tier 2 Intra-Sort on claim_lease_expires_at] ASC NULLS LAST,
    o.created_at ASC,
    o.tenant_id ASC,
    o.approval_id ASC
```

### 4.2 Planning and Execution Implications
1. **Index-Order Incompatibility:** Because the leading sort expression is a dynamic `CASE` statement computing intervals against runtime variable `v_selection_time` (e.g. `v_selection_time - INTERVAL '60 seconds'`), the B-tree index cannot supply pre-sorted rows directly.
2. **Planner Sort Selection (Top-N Heapsort):**
   - For queries with `ORDER BY ... LIMIT 1`, the PostgreSQL planner frequently selects a **Top-N Heapsort** rather than a full quicksort.
   - A Top-N Heapsort maintains an in-memory priority queue of exactly $N=1$ elements. As matching candidates are scanned, each row is compared against the single top element. This requires $O(N)$ comparisons rather than an unconstrained $O(N \log N)$ sort over the entire table.
3. **Candidate Filtering Efficiency:** The partial index `idx_approval_outbox_queue` remains highly effective for **filtering**:
   - The predicate `WHERE status IN ('pending_claim', 'claimed', 'dispatched')` eliminates historical completed, failed, and expired items.
   - The `provider_capability_class` column accelerates capability pruning when `p_worker_capability` is supplied.
4. **Empirical Verification Requirement:** Precise sort execution strategy, work memory usage, and scan latency cannot be asserted from static inspection alone. Confirming whether the planner selects a Top-N Heapsort, Incremental Sort, or Full Sort requires dynamic `EXPLAIN (ANALYZE, BUFFERS)` execution in an authorized test harness.
5. **Retained Trade-Off:** In Architecture V3.4.10, the current index is retained as an accepted trade-off to ensure strict schema freeze and robust partial filtering without introducing redundant expression indexes.

---

## 5. Ten-Attempt Cap, Liveness Limitations, and Operational Retry Policy (VERIF-REV110-06)

### 5.1 The Ten-Attempt Circuit Breaker
`claim_approval_for_dispatch` enforces a hard candidate evaluation bound:
```sql
v_candidate_attempt_count := v_candidate_attempt_count + 1;
IF v_candidate_attempt_count > v_max_candidate_attempts THEN
    RETURN; -- Attempt budget exhausted (max 10); returns empty
END IF;
```

### 5.2 Concrete Counterexample: Head-of-Line Contention Starvation
1. **Scenario:** The queue contains 20 eligible pending tasks. Candidates 1 through 10 have parent approvals undergoing concurrent active transitions (locked with Level 2 row locks). Candidate 11 has an uncontentious, fully approved parent row.
2. **Single-Invocation Behavior:**
   - The function acquires candidate 1 (L3), attempts `NOWAIT` on parent (L2), catches `55P03`, rolls back the subtransaction (releasing L3), and appends candidate 1 to `v_excluded_outbox_ids`.
   - It repeats this sequence for candidates 2 through 10.
   - At attempt 11, `v_candidate_attempt_count > 10` triggers, and the function executes `RETURN;` (empty result).
   - Candidate 11 is never inspected.
3. **Cross-Invocation Blocking Hazard:**
   - PL/pgSQL variable `v_excluded_outbox_ids` is stored in transient function memory. When the function returns, this array is deallocated.
   - On the next call by the dispatcher, `v_excluded_outbox_ids` is initialized to `'{}'`.
   - The dispatcher restarts from candidate 1, repeating the same 10 lock collisions and returning empty again.
   - As long as candidates 1–10 remain locked, uncontentious candidate 11 is starved.

### 5.3 Operational Dispatcher Retry Policy
To prevent busy-spinning and mitigate head-of-line blocking across invocations, the external dispatcher runtime must implement an explicit operational retry policy:
1. **Exponential Backoff with Full Jitter:**
   When `claim_approval_for_dispatch` returns empty while queue depth is non-zero:
   $$t_{\\text{wait}} = \\min(t_{\\text{max}}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\times \\text{random}(0.5, 1.5)$$
   where $t_{\\text{base}} = 50\\text{ms}$ and $t_{\\text{max}} = 2000\\text{ms}$.
2. **Contention vs. Depletion Telemetry:**
   Dispatcher instances must track:
   - `dispatcher_claim_empty_total` (claims returning 0 rows)
   - `queue_oldest_pending_age_seconds` (queue latency)
   - `queue_backlog_depth` (pending items)
3. **Alert Thresholds (Proposed Configuration):**
   - Alert Severity WARNING if Tier 3 pending age exceeds 180 seconds.
   - Alert Severity CRITICAL if empty claim rate exceeds 20% while queue backlog depth $> 0$.
"""

    # Append or replace Sections 4 & 5
    if "## 4. Query Sorting Strategy" in text:
        text = text[:text.index("## 4. Query Sorting Strategy")] + new_sections.strip() + "\n"
    else:
        text = text.rstrip() + "\n" + new_sections.strip() + "\n"

    with open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    print(f"Updated {path} successfully.")

if __name__ == '__main__':
    update_concurrency_analysis()

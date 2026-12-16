import os, re

doc_path = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md'
with open(doc_path, 'r', encoding='utf-8') as f:
    text = f.read()

# 1. Update Section 5.3: Jitter policy and parameters
old_sec53 = """### 5.3 Operational Dispatcher Retry Policy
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
   - Alert Severity CRITICAL if empty claim rate exceeds 20% while queue backlog depth $> 0$."""

new_sec53 = """### 5.3 Operational Dispatcher Retry Policy (Symmetrical Multiplicative Jitter) (AUDIT-REV110-04)
To prevent busy-spinning and mitigate head-of-line blocking across invocations, the external dispatcher runtime must implement an explicit operational retry policy:

1. **Formal Mathematical Definition & Bounds (Symmetrical Multiplicative Jitter):**
   When `claim_approval_for_dispatch` returns empty while queue depth is non-zero:
   $$t_{\\text{wait}} = \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\times U(0.5, 1.5)$$
   - **Base Backoff ($t_{\\text{base}}$):** $100\\,\\text{ms}$ (0.10s)
   - **Maximum Backoff Cap ($t_{\\max}$):** $5000\\,\\text{ms}$ (5.0s)
   - **Jitter Distribution:** Continuous uniform random variable $U(0.5, 1.5)$ providing symmetrical $\\pm 50\\%$ variation around the calculated backoff.
   - **Mathematical Bounds:**
     - Lower Bound ($U=0.5$): $t_{\\text{wait, min}} = 0.5 \\times \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\ge 50\\,\\text{ms}$
     - Upper Bound ($U=1.5$): $t_{\\text{wait, max}} = 1.5 \\times \\min(t_{\\max}, t_{\\text{base}} \\times 2^{\\text{attempt}}) \\le 7500\\,\\text{ms}$
   - **Terminology Clarification:** This policy is **Symmetrical Multiplicative Jitter ($\pm 50\%$)**, NOT Full Jitter. In Full Jitter ($U(0, \\text{cap})$), backoff can collapse to near 0ms; Symmetrical Multiplicative Jitter maintains an exponential floor with controlled variance.

2. **Attempt Counter Ownership & Scope:**
   - **In-Memory Discovery Counter:** `v_candidate_attempt_count INTEGER := 0;` inside `claim_approval_for_dispatch`. Owned by the PL/pgSQL transaction invocation; destroyed upon function return.
   - **Persistent Queue Item Dispatch Counter:** `public.approval_outbox.dispatch_attempt INTEGER`. Owned by the database row; atomically incremented upon lease grant.
   - **Client Dispatcher Backoff Counter:** Owned by the external dispatcher process connection pool; tracks consecutive empty returns.

3. **Counter Persistence & Storage:**
   - In-memory candidate discovery attempts are transient and never written to disk.
   - Persistent `dispatch_attempt` is written to `public.approval_outbox` under exclusive row lock.
   - Client backoff counters are stored in client process memory (e.g. Go/Python worker loop).

4. **Counter Reset Conditions:**
   - `v_candidate_attempt_count` resets to 0 at each invocation of `claim_approval_for_dispatch`.
   - `dispatch_attempt` in `approval_outbox` is NEVER reset during automated retry. Tasks reaching max attempts transition to terminal `failed` or `ambiguous_requires_manual_reconciliation`.
   - Client dispatcher backoff counter resets to 0 immediately upon successfully claiming a task (`claim_approval_for_dispatch` returning 1 row).

5. **Maximum Retry Duration & Caps:**
   - In-memory discovery loop: hard-capped at 10 candidates per invocation ($O(1)$ bounded latency).
   - Dispatch leases (Class A/B): hard-capped at 3 dispatch attempts (`dispatch_attempt < 3`).
   - Dispatch leases (Class C): hard-capped at 1 attempt (`dispatch_attempt = 0`, at-most-once initial dispatch).

6. **Retryable vs. Non-Retryable SQLSTATEs:**
   - **Retryable (Transient Concurrency Conflicts):**
     - `55P03` (`lock_not_available`): Handled in-function by subtransaction rollback; candidate excluded; next candidate evaluated.
     - `40001` (`serialization_failure`) / `40P01` (`deadlock_detected`): Retried by external dispatcher using Symmetrical Multiplicative Jitter.
     - `08006` / `08001` (`connection_failure`): Transient network disconnect; retried by client dispatcher.
   - **Non-Retryable (Fatal Errors - Zero Retry):**
     - `42501` (`insufficient_privilege`): Unauthorized caller; immediate abort.
     - `22023` (`invalid_parameter_value`): Parameter validation error; immediate abort.
     - `23505` (`unique_violation`): Unique constraint violation; immediate abort.
     - `P0001` (`raise_exception`): Atomic state transition mismatch; immediate abort.

7. **Dispatcher Restart Behavior:**
   - Process crash during claim: PostgreSQL lock manager (`ProcKill`) releases all locks; uncommitted transaction rolls back cleanly; 0 state leaked; outbox row remains available for other workers.
   - Process restart: Worker reconnects with fresh in-memory state and backoff counter = 0.

8. **Telemetry & Alert Thresholds:**
   - Alert WARNING if Tier 3 pending age exceeds 180 seconds.
   - Alert CRITICAL if empty claim rate exceeds 20% while queue backlog depth $> 0$."""

text = text.replace(old_sec53, new_sec53)

# 2. Update Section 7: Formal Classification Table (AUDIT-REV110-05)
old_sec7 = """## 7. Scope-Bounded Operational Envelope for Eventual Progress

We formally specify the **Operational Envelope** under which Conditional Eventual Progress is guaranteed:

1. **System Service Capacity:** The aggregate worker processing rate $\\mu$ exceeds the task arrival rate $\\lambda$ ($\\mu > \\lambda$).
2. **Bounded Lease Duration:** All worker leases expire within a deterministic bound $\\tau_{lease} < 300\\text{s}$.
3. **Bounded Retries:** Dispatch attempts are capped at $N_{max} = 5$; exhausted tasks transition to `failed` / `poison`.
4. **Isolated Tenant Ingestion:** Per-tenant burst submission cannot starve system recovery due to Band 1 anti-starvation aging promotion ($> 120\\text{s}$).

**Conclusion:** Under the defined operational envelope, every valid approval task transitions from `pending_claim` to terminal state (`completed`, `failed`, or `reconciled`) within a finite time bound $T_{max} < \\infty$."""

new_sec7 = """## 7. Rigorous Concurrency, Liveness, and Fairness Classification (AUDIT-REV110-05)

A backoff policy is not proof of starvation freedom. In accordance with strict independent audit standards, we classify the concurrency, liveness, fairness, and recovery properties of the Phase 2.5 architecture into five formal epistemological tiers:

| Property | Classification | Formal Rationale & Missing Invariants |
|:---|:---|:---|
| **Deadlock Avoidance (Zero Out-Degree)** | **PROVEN BY STATIC LOGIC** | Enforced by static lock ordering: Step 3.1 uses `SKIP LOCKED` (0 wait), Steps 3.2 and 3.4 use `NOWAIT` (0 wait). Transactions never enter PostgreSQL lock wait queues (`LockAcquire` never sleeps). Wait-for graph out-degree is identically 0. |
| **At-Most-Once Initial Delivery (Class C)** | **PROVEN BY STATIC LOGIC** | Candidate query strictly enforces `provider_capability_class = 'class_c' AND o.dispatch_attempt = 0`. Step 7 increments `dispatch_attempt = 1` atomically under exclusive row lock. No automatic retry path exists; lease expiry transitions to manual reconciliation. |
| **Duplicate Delivery Suppression** | **PROVEN BY STATIC LOGIC** | Atomic state transition `SET status = 'claimed'` under row-exclusive locks on `approval_outbox` and `approvals` prevents concurrent claims of the same outbox item. Generation fencing invalidates stale worker submissions. |
| **At-Least-Once Delivery (Class A & B)** | **CONDITIONAL** | Holds under the condition that worker heartbeat leases expire and at least one healthy dispatcher is active to claim tasks within `dispatch_attempt < 3`. Fails if all 3 attempts encounter unrecoverable worker crashes or if candidate is starved by head-of-line contention. |
| **Queue Progress (System Level)** | **CONDITIONAL** | At least one dispatcher makes progress provided the database is responsive and not all eligible candidates are locked by long-running transactions. The 10-attempt cap guarantees bounded latency per claim call ($O(1)$) but returns empty if 10 consecutive candidates are contested. |
| **Eventual Processing (Per Item)** | **CONDITIONAL** | An individual outbox item will eventually be claimed provided contention on its parent approval row is temporary and its aging tier promotes it to Tier 1 (`created_at < now() - 120s`). |
| **Starvation Freedom (Item Level)** | **UNPROVEN** | Under continuous adversarial arrival of higher-priority tasks or persistent contention on the top 10 candidates, an item can be skipped repeatedly. The 10-attempt cap bounds discovery per invocation, not across infinite invocations. Without a fair round-robin or multi-attempt reservation, true starvation freedom cannot be proven. |
| **Tenant Fairness (Multi-Tenant Balance)** | **UNPROVEN** | Global FIFO queue ordering (`o.created_at ASC, o.tenant_id ASC, o.approval_id ASC`) allows a high-volume tenant generating hundreds of tasks to dominate the top of the queue across multiple dispatchers. There is no per-tenant deficit round-robin (DRR) or token bucket in the database queue query. |
| **Worker Crash Recovery** | **REQUIRES RUNTIME VALIDATION** | State transitions and lease expiries are statically defined (`claim_lease_expires_at < clock_timestamp()`), but real-world lease reclaim depends on worker clock synchronization, NTP drift bounds, and runtime lease sweeper execution. Cannot be proven from static text alone. |
| **Dispatcher Restart Recovery** | **REQUIRES RUNTIME VALIDATION** | Connection teardown releases backend locks via PostgreSQL `ProcKill`, and uncommitted claims roll back. However, runtime recovery requires validation of client connection pool reconnects, lingering TCP sockets, and idempotency across crash-restart boundaries. |

### 7.1 Scope-Bounded Operational Envelope
Under uncontended steady-state conditions, system progress is maintained when:
1. Aggregate worker processing rate $\\mu$ exceeds task arrival rate $\\lambda$ ($\\mu > \\lambda$).
2. Worker lease duration is bounded ($\\tau_{\\text{lease}} \\le 300\\,\\text{s}$).
3. Contention rate on parent approval rows remains $< 10\\%$.
4. Multi-tenant load is balanced or burst volumes remain below dispatcher concurrency limits."""

text = text.replace(old_sec7, new_sec7)

with open(doc_path, 'w', encoding='utf-8') as f:
    f.write(text)
print(f"Updated {doc_path}")

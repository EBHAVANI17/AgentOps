import os

file_path = r"agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Update Section 5.3.3 and 5.3.4
old_sec53 = """#### 5.3.3 Atomic Worker-Claim Eligibility Predicate & State Matrix (AUDIT3-01, ADR-11)
To prevent worker thrashing and unsafe re-execution of tasks with uncertain side effects, worker task-claiming queries operate under a strict state-matrix eligibility contract:

| `TaskExecutionState` | `SideEffectStatus` | `CancellationState` | Eligible for Worker Claim? | Transition & Action on Worker Claim |
| :--- | :--- | :--- | :---: | :--- |
| `PENDING` | `NONE` | `NONE` | **YES** | Transitions to `CLAIMED`; issues initial heartbeat lease (30s). |
| `CLAIMED` / `RUNNING` | `NONE` / `COMMITTED` | `NONE` | **NO (If lease active)**<br/>**YES (If lease expired)** | If lease expired, Worker 2 claims lease via CAS, incrementing `fencing_token = N+1`. |
| `RUNNING` | `PENDING` | `NONE` | **NO (If lease active)**<br/>**NO (If lease expired)** | Lease expired during in-flight tool. Worker 2 transitions task to `AWAITING_RECONCILIATION` (`UNKNOWN`). |
| `AWAITING_APPROVAL` | Any | Any | **NO** | Blocked until approval quorum decision commits. |
| `AWAITING_RECONCILIATION`| `UNKNOWN` | Any | **STRICTLY NO** | **Excluded from automated claim.** Requires administrative probe or operator. |
| `COMPLETED` / `FAILED` | Any | Any | **STRICTLY NO** | Terminal state; read-only record. |
| Any | Any | `REQUESTED` | **NO (Normal Claim)**<br/>**YES (Watchdog Only)** | Watchdog worker claims task to issue cancellation kill cascade. |

The distributed scheduler task-claiming query enforces this eligibility predicate atomically via PostgreSQL:
```sql
UPDATE public.tasks
SET worker_id = :worker_id,
    claimed_at = clock_timestamp(),
    lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
    task_execution_state = 'CLAIMED'
WHERE (tenant_id, id) IN (
    SELECT tenant_id, id FROM public.tasks
    WHERE tenant_id = :tenant_id
      AND task_execution_state = 'QUEUED'
      AND side_effect_status NOT IN ('UNKNOWN', 'PENDING')
      AND cancellation_state = 'NONE'
    ORDER BY priority DESC, created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED
)
RETURNING id, fencing_token;
```

#### 5.3.4 Logical Invocation Identity vs Execution Attempt Identity (AUDIT3-02, ADR-12)
The runtime strictly separates logical tool invocations from physical execution attempts across three distinct identifier layers:
1. `task_id UUID`: Identifies the parent agent task.
2. `tool_invocation_id UUID`: Identifies the discrete, logical tool call decided by the agent's planning loop. This identity is **stable across retries** of that specific call.
3. `attempt_id UUID`: Identifies a single physical execution attempt of that logical invocation. Retries generate new `attempt_id` records while retaining the original `tool_invocation_id`.

**Canonical Idempotency Key Derivation Formula:**
$$\\text{IdempotencyKey} = \\text{sha256}(\\text{"v1:"} \\parallel \\text{tenant\\_id} \\parallel ":" \\parallel \\text{task\\_id} \\parallel ":" \\parallel \\text{tool\\_name} \\parallel ":" \\parallel \\text{tool\\_version} \\parallel ":" \\parallel \\text{tool\\_invocation\\_id} \\parallel ":" \\parallel \\text{JCS}(\\text{arguments}))$$

- **Retry Semantics:** If an execution attempt times out or fails with a retryable network error, the retry maintains the identical `tool_invocation_id` and therefore transmits the **identical external idempotency key**, ensuring downstream deduplication.
- **Changed Arguments / Changed Tools:** If an agent decides in turn $N$ to execute the same tool with different arguments, the planning engine issues a **new logical `tool_invocation_id`**, ensuring discrete idempotency scopes.
- **Downstream Compatibility & Retention:** Idempotency keys are recorded in `public.idempotency_records` with an active TTL of 72 hours. Downstream responses are cached in the record to satisfy retried requests without duplicate external execution."""

new_sec53 = """#### 5.3.3 Atomic Worker-Claim Eligibility Predicate, Monotonic Fencing Counter & State Machines (AUDIT3-01, ADR-11)
To prevent worker thrashing and unsafe re-execution of tasks with uncertain side effects, worker task-claiming queries operate under a strict state-matrix eligibility contract across formally defined lifecycle states:

**Authoritative Task Execution States (`task_execution_state`):**
`QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`.

**Authoritative Side-Effect States (`side_effect_status`):**
`NOT_STARTED` (initial default), `PENDING`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`.

| `TaskExecutionState` | `SideEffectStatus` | `CancellationState` | Eligible for Worker Claim? | Transition & Action on Worker Claim |
| :--- | :--- | :--- | :---: | :--- |
| `QUEUED` | `NOT_STARTED` | `NONE` | **YES** | Transitions to `CLAIMED`; atomically increments monotonic fencing counter; issues initial heartbeat lease (30s). |
| `CLAIMED` / `RUNNING` | `NOT_STARTED` / `COMMITTED` | `NONE` | **NO (If lease active)**<br/>**YES (If lease expired)** | If lease expired, claiming worker advances fencing counter `current_token + 1` via atomic CTE, taking over ownership. |
| `RUNNING` | `PENDING` | `NONE` | **NO (If lease active)**<br/>**NO (If lease expired)** | Lease expired during in-flight tool. Watchdog transitions task to `AWAITING_RECONCILIATION` (`UNKNOWN`). Excluded from normal worker claims. |
| `AWAITING_APPROVAL` | Any | Any | **NO** | Blocked until approval quorum decision commits. |
| `AWAITING_RECONCILIATION`| `UNKNOWN` | Any | **STRICTLY NO** | **Excluded from automated worker claims.** Requires administrative probe, reconciler daemon, or operator action. |
| `COMPLETED` / `FAILED` | Any | Any | **STRICTLY NO** | Terminal state; read-only record. |
| Any | Any | `REQUESTED` | **NO (Normal Claim)**<br/>**YES (Watchdog Only)** | Watchdog worker claims task to issue cancellation kill cascade. |

**Atomic Worker-Claim & Monotonic Fencing Generation CTE:**
To prevent split-brain execution across worker nodes, every lease claim MUST monotonically advance the generation counter in `public.task_fencing_tokens` and atomically synchronize it to `public.tasks.fencing_token`. The claim query uses a positive filtering predicate:
```sql
WITH claimed_task AS (
    SELECT id, tenant_id FROM public.tasks
    WHERE tenant_id = :tenant_id
      AND task_execution_state = 'QUEUED'
      AND side_effect_status = 'NOT_STARTED'
      AND cancellation_state = 'NONE'
    ORDER BY priority DESC, created_at ASC
    LIMIT 1
    FOR UPDATE SKIP LOCKED
),
advanced_token AS (
    INSERT INTO public.task_fencing_tokens (tenant_id, task_id, current_token, updated_at)
    SELECT tenant_id, id, 1, clock_timestamp() FROM claimed_task
    ON CONFLICT (tenant_id, task_id) DO UPDATE
    SET current_token = public.task_fencing_tokens.current_token + 1,
        updated_at = clock_timestamp()
    RETURNING tenant_id, task_id, current_token
)
UPDATE public.tasks t
SET worker_id = :worker_id,
    claimed_at = clock_timestamp(),
    lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
    fencing_token = a.current_token,
    task_execution_state = 'CLAIMED'
FROM advanced_token a
WHERE t.tenant_id = a.tenant_id AND t.id = a.task_id
RETURNING t.id, t.fencing_token, t.lease_expires_at;
```

**Subsequent State Mutation & CAS Lease Heartbeat:**
All subsequent worker operations (heartbeat extensions, state transitions, tool execution commits) must verify lease ownership and fencing generation via Compare-And-Swap (CAS):
```sql
UPDATE public.tasks
SET lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();
```
*Preemption Invariant:* If the CAS update returns 0 affected rows, the worker immediately recognizes that its lease expired or a newer worker generation was allocated. The worker must immediately abort tool execution and discard local state.

#### 5.3.4 Logical Invocation Identity vs Execution Attempt Identity (AUDIT3-02, ADR-12)
The runtime strictly separates logical tool invocations from physical execution attempts across three distinct identifier layers:
1. `task_id UUID`: Identifies the parent agent task.
2. `tool_invocation_id UUID`: Identifies the discrete, logical tool call decided by the agent's planning loop. This identity is **stable across retries** of that specific call.
3. `attempt_id UUID`: Identifies a single physical execution attempt of that logical invocation. Retries generate new `attempt_id` records while retaining the original `tool_invocation_id`.

**Versioned Canonical RFC 8785 (JCS) Idempotency Key Preimage:**
To prevent delimiter injection attacks (e.g. colon characters embedded in tenant or tool names) and serialization key-ordering discrepancies, the idempotency key preimage is structured as a versioned canonical JSON object serialized strictly via RFC 8785 (JSON Canonicalization Scheme - JCS):

```json
{
  "schema_version": "agentops.idempotency.v1",
  "tenant_id": "018f6c4a-8d7b-7b2a-b6e8-23c4a6e89001",
  "task_id": "018f6c4a-8d7b-7b2a-b6e8-23c4a6e89002",
  "tool_name": "execute_payment_transfer",
  "tool_version": "1.4.0",
  "tool_invocation_id": "018f6c4a-8d7b-7b2a-b6e8-23c4a6e89003",
  "normalized_arguments": {
    "account_id": "acc_9921",
    "amount_cents": 50000,
    "currency": "USD"
  }
}
```

$$\\text{IdempotencyKey} = \\text{sha256}(\\text{UTF8}(\\text{JCS}(\\text{preimage\\_object})))$$

- **Deterministic Pre-Dispatch Argument Normalization:** Before computing the idempotency key and evaluating authorization, tool arguments undergo strict canonicalization:
  1. JSON Schema validation and default value injection.
  2. String whitespace trimming and Unicode NFC normalization.
  3. Key sorting and numeric canonicalization (as specified by RFC 8785).
- **Retry Semantics:** If an execution attempt times out or fails with a retryable network error, the retry maintains the identical `tool_invocation_id` and therefore generates the **identical external idempotency key**, ensuring downstream deduplication.
- **Changed Arguments / Changed Tools:** If an agent decides in turn $N$ to execute the same tool with different arguments, the planning engine issues a **new logical `tool_invocation_id`**, ensuring discrete idempotency scopes.
- **Downstream Provider Retention Expiry & Compensation Rules:** Idempotency keys are recorded in `public.idempotency_records` with a local TTL of 72 hours. However, external payment/downstream providers often enforce shorter idempotency retention windows (e.g. 24 hours for Stripe). If an attempt or reconciliation is initiated after the downstream provider's retention window has elapsed, automated replay is **strictly prohibited**. The task transitions to `AWAITING_RECONCILIATION` with `side_effect_status = 'UNKNOWN'`. Recovery requires explicit manual business reconciliation or an explicit compensating transaction."""

assert old_sec53 in content, "old_sec53 not found in content"
content = content.replace(old_sec53, new_sec53)
print("Replaced Section 5.3 successfully")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

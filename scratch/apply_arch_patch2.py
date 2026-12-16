file_path = r"agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

old_sec533 = """#### 5.3.3 Atomic Worker-Claim Eligibility Predicate, Monotonic Fencing Counter & State Machines (AUDIT3-01, ADR-11)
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
```"""

new_sec533 = """#### 5.3.3 Task-Level vs Invocation-Level State, Recovery Protocol & Atomic Claim CTE (AUDIT3-01, ADR-11)
To prevent worker thrashing and duplicate execution during workflow resumption, the platform strictly separates **task-level aggregate lifecycle state** from **individual tool invocation side-effect records**:

**1. Task-Level States (`public.tasks`):**
- `task_execution_state`: `QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`.
- `recovery_state`: `CLEAN_START` (new task), `RESUMING_IN_FLIGHT` (rehydrating post-crash without uncertain side effects), `RECONCILIATION_REQUIRED` (uncertain side effect present; automated claims locked).
- `side_effect_status`: `NOT_STARTED` (fresh), `IN_PROGRESS` (active turn executing), `COMMITTED` (at least one invocation completed), `UNKNOWN` (uncertain outcome), `COMPENSATED` (rolled back).

**2. Invocation-Level States (`public.side_effect_records` & `public.tool_invocations`):**
Tracked per discrete `tool_invocation_id`: `NOT_STARTED`, `PENDING`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`.

**Task Recovery & Partial Execution Claim Protocol:**
Consider a task executing a multi-step workflow:
1. In Turn 1, Tool Invocation A executes and successfully commits an external side effect (`COMMITTED` in `public.side_effect_records`).
2. Turn 1 checkpoint is durably written to `public.task_checkpoints`.
3. Worker 1 crashes before dispatching Tool Invocation B.
4. When Worker 1's heartbeat lease expires, the task-level state is `COMMITTED`. Under a simplistic `side_effect_status = 'NOT_STARTED'` predicate, this task would be permanently stranded.
5. *Resolution:* The supervisor/lease monitor inspects the task. Because all completed invocations are `COMMITTED` and zero invocations are `PENDING` or `UNKNOWN`, the task transitions to `task_execution_state = 'QUEUED'` with `recovery_state = 'RESUMING_IN_FLIGHT'` and `side_effect_status = 'COMMITTED'`.
6. When Worker 2 claims the task under the `RESUMING_IN_FLIGHT` predicate:
   - Worker 2 rehydrates the agent context from the latest durable checkpoint in `public.task_checkpoints`.
   - Worker 2 queries `public.side_effect_records` for all invocations linked to `task_id`.
   - Tool Invocation A is identified as `COMMITTED`; its cached response is injected directly into memory.
   - **Tool Invocation A is NEVER re-executed**.
   - Execution resumes directly at Tool Invocation B.
7. *Fail-Closed Boundary:* If any invocation was in `PENDING` or `UNKNOWN` when the lease expired, the task transitions to `task_execution_state = 'AWAITING_RECONCILIATION'` and `recovery_state = 'RECONCILIATION_REQUIRED'`. It is strictly excluded from automated worker claims until reconciled.

| `TaskExecutionState` | `RecoveryState` | `SideEffectStatus` | Eligible for Worker Claim? | Claim Transition & Action on Worker Claim |
| :--- | :--- | :--- | :---: | :--- |
| `QUEUED` | `CLEAN_START` | `NOT_STARTED` | **YES** | Normal first claim. Transitions to `CLAIMED`; increments fencing token; sets 30s lease. |
| `QUEUED` | `RESUMING_IN_FLIGHT` | `COMMITTED` | **YES** | Clean resume claim. Transitions to `CLAIMED`; increments fencing token; loads checkpoint; skips committed tool calls. |
| `CLAIMED` / `RUNNING` | Any | Any | **NO (If lease active)**<br/>**YES (If lease expired & clean)** | If lease expires cleanly without UNKNOWN/PENDING tools, resets to `QUEUED` (`RESUMING_IN_FLIGHT`). |
| `RUNNING` | Any | `PENDING` | **NO (If lease active)**<br/>**NO (If lease expired)** | Lease expired during in-flight tool. Watchdog transitions task to `AWAITING_RECONCILIATION` (`RECONCILIATION_REQUIRED`). Excluded from claims. |
| `AWAITING_APPROVAL` | Any | Any | **NO** | Blocked until approval quorum decision commits. |
| `AWAITING_RECONCILIATION`| `RECONCILIATION_REQUIRED`| `UNKNOWN` | **STRICTLY NO** | **Excluded from automated worker claims.** Requires background reconciler probe or human operator. |
| `COMPLETED` / `FAILED` | Any | Any | **STRICTLY NO** | Terminal state; read-only record. |
| Any | Any | Any (`REQUESTED`) | **NO (Normal Claim)**<br/>**YES (Watchdog Only)** | Watchdog worker claims task to issue cancellation kill cascade. |

**Atomic Worker-Claim & Monotonic Fencing Generation CTE:**
The query atomically handles both clean starts and valid workflow resumptions, incrementing `public.task_fencing_tokens.current_token = current_token + 1`:
```sql
WITH claimed_task AS (
    SELECT id, tenant_id, recovery_state FROM public.tasks
    WHERE tenant_id = :tenant_id
      AND task_execution_state = 'QUEUED'
      AND (
          (recovery_state = 'CLEAN_START' AND side_effect_status = 'NOT_STARTED')
          OR
          (recovery_state = 'RESUMING_IN_FLIGHT' AND side_effect_status = 'COMMITTED')
      )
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
RETURNING t.id, t.fencing_token, t.recovery_state, t.lease_expires_at;
```"""

assert old_sec533 in content, "old_sec533 not found"
content = content.replace(old_sec533, new_sec533)
print("Updated Section 5.3.3 successfully")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

import os

base_dir = "agentops-platform"
arch_path = os.path.join(base_dir, "docs", "AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md")

with open(arch_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update Section 5.3.1 for DEF-05
p1_old = """#### 5.3.1 Repudiation of Unsafe Database Locking & Distinction Between DB CAS and External Fencing (ADV-40-01, REV11-01, ADR-10)
The platform explicitly repudiates holding database transactions or row-level locks open across arbitrary third-party network calls. Holding database locks across external APIs causes connection pool exhaustion, database deadlocks, and worker starvation.

**Fundamental Architectural Distinction: Database CAS vs External Downstream Fencing:**
It is critical to distinguish internal database lease fencing from external downstream side-effect fencing:
1. *Internal Database CAS Fencing:* Enforced via PostgreSQL queries verifying `fencing_token = :fencing_token AND lease_expires_at > clock_timestamp()`. This guarantees that a stale worker whose lease expired cannot mutate internal platform state, commit checkpoint records, or advance workflow execution.
2. *Downstream External Execution Hazard:* Database CAS **cannot prevent an already-dispatched external HTTP/gRPC request from executing on a third-party server**. If Worker 1 passes pre-flight checks, dispatches a payment request to an external unversioned REST API, and then suffers a 45-second network partition or GC pause, Worker 2 will legitimately claim the task lease via database CAS. However, the external API will still process Worker 1's request.
3. *Downstream Protection Boundary:* Downstream duplicate prevention **cannot be solved by database CAS alone**. It depends entirely on downstream capability profiles (fencing support, idempotency support, or fail-closed anti-retry reconciliation). Under no circumstances does the platform claim that database CAS alone prevents stale external side effects."""

p1_new = """#### 5.3.1 Repudiation of Unsafe Database Locking, Capability Separation & Distinction Between DB CAS and External Fencing (ADV-40-01, REV11-01, ADR-10, DEF-05)
The platform explicitly repudiates holding database transactions or row-level locks open across arbitrary third-party network calls. Holding database locks across external APIs causes connection pool exhaustion, database deadlocks, and worker starvation.

**Fundamental Architectural Distinction: Database CAS vs External Downstream Fencing:**
It is critical to distinguish internal database lease fencing from external downstream side-effect fencing:
1. *Internal Database CAS Fencing:* Enforced via PostgreSQL queries verifying `fencing_token = :fencing_token AND lease_expires_at > clock_timestamp()`. This guarantees that a stale worker whose lease expired cannot mutate internal platform state, commit checkpoint records, or advance workflow execution.
2. *Downstream External Execution Hazard:* Database CAS **cannot prevent an already-dispatched external HTTP/gRPC request from executing on a third-party server**. If Worker 1 passes pre-flight checks, dispatches a payment request to an external unversioned REST API, and then suffers a 45-second network partition or GC pause, Worker 2 will legitimately claim the task lease via database CAS. However, the external API will still process Worker 1's request.
3. *Strict Separation of Reliability & Fencing Primitives (DEF-05):*
   The architecture strictly separates four distinct reliability and safety mechanisms that must never be conflated:
   - *Transactional Outbox Delivery:* Guarantees reliable, durable, at-least-once recording and publishing of events from the relational store to external message brokers. Outbox delivery **does not independently guarantee** that an external downstream system applies a side effect only once.
   - *Duplicate Prevention (Idempotency):* Guarantees that duplicate requests presenting identical idempotency keys yield identical results without executing redundant mutations at the destination.
   - *Downstream Fencing:* Guarantees that a target resource rejects stale worker generations presenting obsolete monotonic fencing tokens (`token < current_registered_token`).
   - *Distributed Saga Compensation:* Provides a semantic backward-recovery model (compensating transactions) to reverse partial workflow failures. Sagas **do not prevent duplicate execution** in-flight.
4. *Downstream Protection Boundary:* Downstream duplicate prevention **cannot be solved by database CAS alone**. It depends entirely on the downstream service's capability profile."""

if p1_old in text:
    text = text.replace(p1_old, p1_new)
    print("Replaced p1 successfully!")
else:
    print("p1_old not found (already replaced?)")

# 2. Update Section 5.3.2 for DEF-02, DEF-03, DEF-04
idx1 = text.find('i-Replay Architecture (DAY6-CC-07, DAY6.2-CC-07):*\n     1. *Tier 1 — Active Response Cache')
idx2 = text.find('- *Fencing Authority & Local State Enforcement:*', idx1)

if idx1 != -1 and idx2 != -1:
    target_slice = text[idx1:idx2]
    p2_new = """i-Replay Architecture (DAY6-CC-07, DAY6.2-CC-07, DEF-02, DEF-03, DEF-04):*
     1. *Complete Concurrent Idempotency Protocol & Status Evaluation (DEF-02):*
        When concurrent or duplicate requests arrive for a tenant-scoped operation, the platform does not issue indiscriminate 409 conflicts. Instead, it evaluates the request against Table 12 (`public.side_effect_records`) and `public.idempotency_records` according to the formal protocol:

        | Request Situation | Matching Condition in Table 12 | Authoritative Platform Response & Action | HTTP Status Code |
        | :--- | :--- | :--- | :--- |
        | **Same operation, same payload, already committed** | `client_operation_id` matches, `canonical_argument_hash` matches, `side_effect_status = 'COMMITTED'` | Return existing cached result payload from Table 12 / `idempotency_records`. Zero redundant downstream dispatch. | `HTTP 200 OK` (with header `X-AgentOps-Idempotent-Replay: true`) |
        | **Same operation, same payload, still in-flight** | `client_operation_id` matches, `canonical_argument_hash` matches, `side_effect_status = 'PENDING'` | Operation is currently executing under another worker. Return pending status with pollable status URL and estimated retry-after. | `HTTP 202 Accepted` (`status: PENDING`, `Retry-After: 5`) |
        | **Same operation, different payload** | `client_operation_id` matches, `canonical_argument_hash` differs | Parameter mutation conflict. Operation ID reuse with different arguments is strictly prohibited. | `HTTP 409 Conflict` (RFC 7807 `IDEMPOTENCY_PAYLOAD_MISMATCH`) |
        | **Genuinely new operation, valid request** | `client_operation_id` does NOT exist in Table 12 | Atomically reserve operation in Table 12, commit reservation transaction, and dispatch external request. | `HTTP 200 OK` / `201 Created` (upon execution) |
        | **Unknown downstream outcome** | `client_operation_id` matches, `side_effect_status = 'UNKNOWN'` | Task is held in `AWAITING_RECONCILIATION`. Reconcile via provider query; never blindly replay. | `HTTP 409 Conflict` (RFC 7807 `OPERATION_AWAITING_RECONCILIATION`) |

     2. *Strict 5-Step Non-Holding Reservation Transaction Boundary (DEF-02):*
        To eliminate connection pool exhaustion and prevent catastrophic database deadlocks during third-party API latency spikes, **database transactions and row locks are NEVER held open across external HTTP/gRPC execution**. The execution engine strictly enforces the five-step boundary:
        - **Step 1 (Atomic Reservation):** Open a short, isolated database transaction. Insert the pending reservation into Table 12 (`public.side_effect_records`) with `(tenant_id, client_operation_id, tool_invocation_id, canonical_argument_hash, side_effect_status = 'PENDING', dispatched_at = CLOCK_TIMESTAMP())`. If `(tenant_id, client_operation_id)` already exists, PostgreSQL throws unique constraint violation `23505`; the transaction rolls back, and the engine executes the duplicate protocol in the table above.
        - **Step 2 (Commit Reservation):** **Commit the transaction immediately.** The database connection is released back to the connection pool before any external network activity begins.
        - **Step 3 (External Dispatch):** Dispatch the HTTP/gRPC request to the third-party downstream tool provider using the configured timeout $t_{\\text{timeout}}$ and passing the appropriate idempotency / fencing tokens.
        - **Step 4 (Persist Confirmed Outcome):** Upon receiving a definitive external response (HTTP 200/201 or definitive client error 4xx), open a new short database transaction. Update Table 12 to `side_effect_status = 'COMMITTED'`, store the response digest and payload in `downstream_response`, and commit immediately.
        - **Step 5 (Reconcile Uncertain Outcomes):** If a network timeout, dropped TCP socket, connection reset, or 5xx server error occurs during Step 3, the outcome is uncertain. Open a new short database transaction, update Table 12 to `side_effect_status = 'UNKNOWN'`, transition `public.tasks.task_execution_state = 'AWAITING_RECONCILIATION'`, and commit immediately. **Automated worker retries are strictly barred.**

     3. *Multi-Channel Downstream Provider Reconciliation Protocol (DEF-03):*
        The platform explicitly acknowledges that after an external network drop or timeout, the caller may have **never received an `external_transaction_id`** from the provider. The `SideEffectReconciler` daemon probes downstream state using a strict priority hierarchy of correlation identifiers:
        - *Channel A (External Transaction ID):* Used if an external transaction reference was previously captured in intermediate stream chunking or returned in a partial transport envelope.
        - *Channel B (Stable Provider Idempotency Key):* Used when the downstream provider supports querying transaction history by the client-provided `Idempotency-Key` header (e.g. Stripe `GET /v1/events?idempotency_key=...`, payment gateways).
        - *Channel C (Stable Platform Logical Operation Reference):* Used when the provider supports querying operations by external correlation identifier, client order number, or platform request ID (`client_operation_id` or `tool_invocation_id`).
        - *Channel D (Manual SRE Escalation - Fail Closed):* If the downstream provider supports none of Channels A, B, or C, or if the provider query returns an ambiguous or indeterminate status, the operation **strictly remains in `side_effect_status = 'UNKNOWN'`** with `public.tasks.task_execution_state = 'AWAITING_RECONCILIATION'`. The reconciler alerts the SRE team via PagerDuty for manual out-of-band resolution. **Under no circumstances is an uncertain external side effect blindly replayed.**

     4. *Trusted Ingress Timestamp Provenance & Request Authentication (DEF-04):*
        - *Ingress Timestamp Provenance:* The authoritative request arrival timestamp $t_{\\text{ingress}}$ is stamped strictly by the trusted edge API Gateway / Ingress Envoy proxy upon receiving the HTTP transport frame:
          $$t_{\\text{ingress}} = \\text{gateway\\_arrival\\_wall\\_clock}()$$
          Caller-supplied timestamps in HTTP headers (`X-Request-Timestamp`) or JSON bodies are **strictly untrusted client telemetry**. The platform never relies on caller timestamps for ingress verification or replay protection.
        - *Request Authentication & Integrity:* Ingress requests must present a valid, cryptographically verified RS256 JWT or SPIFFE mTLS certificate. The gateway validates that the caller has active entitlement for `tenant_id` and authorized scope for the requested tool operation.
        - *Tenant-Scoped Operation Identity:* `client_operation_id` is namespaced strictly to `tenant_id`. Unique constraints and ledger lookups enforce composite keys `(tenant_id, client_operation_id)`.
        - *Operation-ID Reuse & Anti-Replay Rules:*
          - A caller cannot refresh an expired request by submitting a fresh timestamp with an old operation ID because the unique constraint on `(tenant_id, client_operation_id)` permanently collides in Table 12, triggering the idempotency protocol above.
          - A caller submitting a new operation ID is treated as a genuinely new operation, subject to tenant quota, authorization, rate limiting, and the 5-step reservation protocol.
          - The gateway enforces $|t_{\\text{ingress}} - t_{\\text{gateway\\_clock}}| \\le 5\\text{s}$ (NTP synchronized) to prevent internal gateway queuing delays from skewing ingress records.

     5. *Tier 1 — Active Response Cache (24 to 72 Hours):* Full response payload is cached in `public.idempotency_records`. Matching incoming calls within this horizon return cached results immediately (<10ms).
     6. *Tier 2 — Compact Tombstone Retention (30 to 90 Days):* When the full payload cache expires, response bodies are purged to reclaim storage, but compact tombstone records `(tenant_id, idempotency_key, canonical_argument_hash, executed_at, terminal_status)` are retained in `public.idempotency_records`. If a delayed duplicate arrives within 30-90 days, the tombstone is matched and downstream returns `HTTP 410 Gone` with RFC 7807 detail ("Operation was previously executed but payload has aged out. Re-execution is barred. Contact operations for reconciliation.").
     7. *Tier 3 — Permanent Business Ledger & Durable Operation Identity (`public.side_effect_records`):*
        - Every operation is bound to a durable `(tenant_id, client_operation_id)` with composite unique constraint `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)` in Table 12.
        - Table 12 stores `(tenant_id, tool_invocation_id, client_operation_id, external_transaction_id, idempotency_key, executed_at, downstream_response)` **permanently** (never dropped or pruned by tombstone expiration).
        - *Privacy, GDPR & Archival Requirements:* To comply with GDPR/CCPA right-to-be-forgotten, sensitive PII payloads in `downstream_response` are scrubbed or encrypted with tenant-specific keys, while relational references `(tenant_id, client_operation_id, external_transaction_id, executed_at, canonical_argument_hash)` are preserved indefinitely. Cold storage archival preserves foreign keys and cryptographic digests.\n   """
    text = text[:idx1] + p2_new + text[idx2:]
    print("Replaced p2 successfully!")
else:
    print(f"Could not find p2 slice: idx1={idx1}, idx2={idx2}")

# 3. Add Outbox CAS predicates to Section 5.3.3
p3_marker = """*Downstream Side-Effect Boundary:* Fencing tokens within PostgreSQL protect internal database state; downstream external side-effect fencing relies on the 4 capability profiles established in Section 5.3.2."""

p3_addition = """*Downstream Side-Effect Boundary:* Fencing tokens within PostgreSQL protect internal database state; downstream external side-effect fencing relies on the 4 capability profiles established in Section 5.3.2.

**Complete Transactional Outbox State Mutation & Lease Ownership CAS Predicates (DEF-06):**
In Table 22 (`public.transactional_outbox`), every claim-owned mutation executed by a publisher daemon must bind the complete ownership predicate:
`created_at = :created_at AND tenant_id = :tenant_id AND id = :id AND claimed_by = :publisher_id AND lease_generation = :lease_generation AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID AND lease_expires_at > clock_timestamp()`.

```sql
-- 1. Outbox Heartbeat Extension CAS:
UPDATE public.transactional_outbox
SET lease_expires_at = clock_timestamp() + INTERVAL '30 seconds'
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND claimed_by = :publisher_id
  AND lease_generation = :lease_generation
  AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID
  AND lease_expires_at > clock_timestamp()
  AND published = FALSE;

-- 2. Outbox Successful Completion CAS:
UPDATE public.transactional_outbox
SET published = TRUE,
    published_at = clock_timestamp()
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND claimed_by = :publisher_id
  AND lease_generation = :lease_generation
  AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID
  AND lease_expires_at > clock_timestamp()
  AND published = FALSE;

-- 3. Outbox Transient Failure & Exponential Retry Scheduling CAS:
UPDATE public.transactional_outbox
SET publish_attempts = publish_attempts + 1,
    next_attempt_at = clock_timestamp() + (INTERVAL '1 second' * POWER(2, LEAST(publish_attempts + 1, 6))) + (random() * INTERVAL '1 second'),
    claimed_by = NULL,
    lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
    lease_expires_at = NULL,
    last_error = :error_detail
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND claimed_by = :publisher_id
  AND lease_generation = :lease_generation
  AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID
  AND lease_expires_at > clock_timestamp();

-- 4. Outbox Poison-Message Quarantine CAS (After 5 Consecutive Failures):
UPDATE public.transactional_outbox
SET is_poison = TRUE,
    dead_lettered_at = clock_timestamp(),
    claimed_by = NULL,
    lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
    lease_expires_at = NULL,
    last_error = 'Quarantined to dead-letter: ' || :error_detail
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND claimed_by = :publisher_id
  AND lease_generation = :lease_generation
  AND lease_generation <> '00000000-0000-0000-0000-000000000000'::UUID
  AND lease_expires_at > clock_timestamp()
  AND publish_attempts >= 5;

-- 5. Outbox Administrative Redrive Query (SRE Operator / Outbox Manager):
UPDATE public.transactional_outbox
SET is_poison = FALSE,
    publish_attempts = 0,
    claimed_by = NULL,
    lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
    lease_expires_at = NULL,
    next_attempt_at = clock_timestamp(),
    last_error = 'Administratively redriven by operator at ' || clock_timestamp()::text
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND is_poison = TRUE;
```"""

if p3_marker in text:
    text = text.replace(p3_marker, p3_addition)
    print("Replaced p3 successfully!")
else:
    print("p3_marker not found")

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Saved updated Master Architecture!")

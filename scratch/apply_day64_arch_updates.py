import os

base_dir = "agentops-platform"
arch_path = os.path.join(base_dir, "docs", "AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md")

with open(arch_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update Section 5.3.2: 5-step non-holding reservation commit sequence (D63-02, D63-03, D63-04)
# Let's find Section 5.3.2 slice around "2. *Strict 5-Step Non-Holding Reservation"
idx1 = text.find('2. *Strict 5-Step Non-Holding Reservation Transaction Boundary (DEF-02):*')
idx2 = text.find('5. *Tier 1 — Active Response Cache', idx1)

assert idx1 != -1 and idx2 != -1, f"Could not find Section 5.3.2 slice: idx1={idx1}, idx2={idx2}"

p_sec532_new = """2. *Strict 5-Step Non-Holding Reservation Transaction Boundary & Terminal State Machine (DEF-02, D63-02, D63-03):*
        To eliminate connection pool exhaustion and prevent catastrophic database deadlocks during third-party API latency spikes, **database transactions and row locks are NEVER held open across external HTTP/gRPC execution**. The execution engine strictly enforces the five-step boundary with rigorous terminal state classifications:
        - **Step 1 (Atomic Reservation):** Open a short, isolated database transaction. Insert the pending reservation into Table 12 (`public.side_effect_records`) with `(tenant_id, client_operation_id, business_operation_key, tool_invocation_id, canonical_argument_hash, side_effect_status = 'PENDING', dispatched_at = CLOCK_TIMESTAMP())`.
          - *Transport Collision Check:* If `(tenant_id, client_operation_id)` already exists, PostgreSQL throws unique constraint violation `23505`; the transaction rolls back, and the engine executes the duplicate transport protocol in the table above.
          - *Business Collision Check (D63-03):* If `business_operation_key` is supplied and already exists in Table 12 in `PENDING` or `COMMITTED` status, partial unique index `idx_side_effects_business_op` throws `23505`; the transaction rolls back, and the request is rejected with `HTTP 409 Conflict` (`BUSINESS_OPERATION_ALREADY_EXISTS`), preventing semantic duplicate actions under fresh transport IDs.
        - **Step 2 (Commit Reservation Immediately):** **Commit the transaction immediately.** The database connection is released back to the connection pool before any external network activity begins.
        - **Step 3 (External Dispatch):** Dispatch the HTTP/gRPC request to the third-party downstream tool provider using the configured timeout $t_{\\text{timeout}}$ and passing the appropriate idempotency / fencing tokens.
        - **Step 4 (Persist Definitive Outcome — D63-02):**
          - *Definitive Success (`COMMITTED`):* Upon receiving definitive external confirmation of state mutation (HTTP 200 OK, 201 Created, 204 No Content with positive confirmation), open a new short database transaction. Update Table 12 to `side_effect_status = 'COMMITTED'`, store the response digest and payload in `downstream_response`, and commit immediately.
          - *Definitive Rejection (`REJECTED`):* Upon receiving definitive external rejection confirming zero state mutation (HTTP 400 Bad Request / syntax validation failure, 401 Unauthorized, 403 Forbidden, 404 Not Found on target resource, 422 Unprocessable Entity), open a new short database transaction. Update Table 12 to `side_effect_status = 'REJECTED'`, store the rejection error in `downstream_response`, and commit immediately. Automated retries are permanently halted; the agent plan receives the rejection error directly.
          - *Rate Limiting (HTTP 429):* The request was rejected at provider ingress prior to execution. Table 12 transitions to `side_effect_status = 'REJECTED'` with backoff telemetry; this is **NEVER** classified as `COMMITTED`.
          - *Downstream Conflict (HTTP 409):* Inspect provider response body. If the provider indicates duplicate replay of an existing successful mutation, record as `COMMITTED`. If the provider indicates a business conflict or state machine rejection, record as `REJECTED`.
          - *Strict Invariant:* Under no circumstances is receipt of a 4xx response inferred as `COMMITTED`.
        - **Step 5 (Reconcile Uncertain Outcomes — `UNKNOWN`):** If a network timeout, dropped TCP socket, connection reset, HTTP 500/502/503/504 gateway error, or malformed/unparseable response occurs during Step 3, the outcome is uncertain (cannot determine whether provider processed mutation before socket termination). Open a new short database transaction, update Table 12 to `side_effect_status = 'UNKNOWN'`, transition `public.tasks.task_execution_state = 'AWAITING_RECONCILIATION'`, and commit immediately. **Automated worker retries are strictly barred.**

     3. *Provider Reconciliation Contracts & Capability Matrix (DEF-03, D63-04):*
        The platform explicitly repudiates assumptions that arbitrary third-party providers support universal idempotency-key querying. Downstream reconciliation capabilities are documented per provider and API version:

        | Downstream Provider & API Version | Supported Lookup Mechanism | Key Retention Window | Authoritative Query Supported? | Indeterminate / Timeout Behavior |
        | :--- | :--- | :--- | :---: | :--- |
        | **Stripe API (v2024-06-20+)** | Primary resource lookup by `external_transaction_id` (e.g. `ch_...`, `pi_...`). Metadata search for specific resources. Arbitrary idempotency-key search across all endpoints is **not supported**. | 24 Hours | YES (for specific resource IDs) | If no transaction ID was captured, probe resource list by client metadata; if inconclusive, fail closed to Channel D (manual SRE). |
        | **AWS Services (v2012-08-10)** | Service-specific `ClientRequestToken` (e.g. EC2 `RunInstances`, SQS `SendMessageBatch`). Describe calls with client tokens. | Bounded (typically 24h) | YES (service-specific) | If service does not support token query, fail closed to Channel D. |
        | **OpenAI / Anthropic APIs** | Supports `Idempotency-Key` header on dispatch for in-flight deduplication. Independent query endpoint by key alone is **not supported**. | In-flight / ephemeral | NO (dispatch deduplication only) | Cannot query past completion by key. Fail closed to Channel D (SRE manual inspection of model usage logs). |
        | **Legacy / Unversioned REST (Profile 4)** | Neither tokens nor idempotency keys supported. | None | NO | Strictly fail-closed to Channel D. Task held in `AWAITING_RECONCILIATION`. Zero blind retries. |

        *Reconciliation Hierarchy:*
        - *Channel A (External Transaction ID):* Used if an external transaction reference was captured in transport headers or stream chunks.
        - *Channel B (Provider Idempotency Key):* Used **only** when the provider's official API version documents querying transaction history by client `Idempotency-Key`.
        - *Channel C (Stable Platform Logical Operation Reference):* Used when the provider supports querying operations by external correlation identifier or client order ID.
        - *Channel D (Manual SRE Escalation - Fail Closed):* Where no verified, authoritative lookup mechanism exists, or if queries return ambiguous results, the operation **strictly remains in `side_effect_status = 'UNKNOWN'`** with `public.tasks.task_execution_state = 'AWAITING_RECONCILIATION'`. The reconciler alerts the SRE team via PagerDuty for manual out-of-band resolution. **Zero blind retries.**

     4. *Trusted Ingress Identity, Ingress Timestamp Provenance & Business Keys (DEF-04, D63-03):*
        - *Authoritative Ingress Timestamp Provenance:* The request arrival timestamp $t_{\\text{ingress}}$ is stamped strictly by the trusted edge API Gateway / Ingress Envoy proxy upon receiving the HTTP transport frame:
          $$t_{\\text{ingress}} = \\text{gateway\\_arrival\\_wall\\_clock}()$$
          Caller-supplied timestamps in HTTP headers (`X-Request-Timestamp`) or JSON bodies are **strictly untrusted client telemetry**. The platform never relies on caller timestamps for ingress verification or replay protection.
        - *Request Authentication & Integrity:* Ingress requests must present a valid, cryptographically verified RS256 JWT or SPIFFE mTLS certificate. The gateway validates that the caller has active entitlement for `tenant_id` and authorized scope for the requested tool operation.
        - *Transport-Level vs Business-Level Identity (D63-03):*
          - *Transport-Level Identity (`client_operation_id`):* Scoped to `(tenant_id, client_operation_id)`. Deduplicates network retries, transport-level duplicate requests, and gateway resubmissions.
          - *Domain Business-Operation Identity (`business_operation_key`):* For tools that execute irreversible mutations or financial transactions (e.g. payments, bookings, account creation), the domain schema mandates an explicit business key:
            `business_operation_key = sha256(tenant_id || ":" || tool_name || ":" || domain_business_ref)`
            Table 12 enforces uniqueness via partial index `idx_side_effects_business_op`. Submitting a new `client_operation_id` for the same underlying business action is rejected with `HTTP 409 Conflict`, preventing business-level replays.
          - *Limits & Anti-Pattern Repudiation:* Universal business deduplication is explicitly disclaimed. Non-mutating read queries, search queries, or general model interactions do NOT require a business key. Only domain-annotated mutating tools (`x-agentops-business-key: true`) enforce business-level deduplication.
        - *The gateway enforces $|t_{\\text{ingress}} - t_{\\text{gateway\\_clock}}| \\le 5\\text{s}$ (NTP synchronized) to prevent internal gateway queuing delays from skewing ingress records.*

     """

text = text[:idx1] + p_sec532_new + text[idx2:]
print("Updated Section 5.3.2 successfully!")

# 2. Update Table 12 definition in Section 6.3 (D63-02, D63-03)
idx_t12 = text.find('#### Table 12: `public.side_effect_records`')
idx_t13 = text.find('#### Table 13: `public.idempotency_records`', idx_t12)
assert idx_t12 != -1 and idx_t13 != -1, "Could not find Table 12 block"

new_t12 = """#### Table 12: `public.side_effect_records`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Business Operation Key (D63-03):** `business_operation_key VARCHAR(256)` (Optional domain business reference for financial/mutating tools)
- **Side Effect Status Enumeration (D63-02):** `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'PENDING'` (`PENDING`, `COMMITTED`, `REJECTED`, `UNKNOWN`, `COMPENSATED`)
- **Foreign Keys:** `CONSTRAINT fk_side_effects_invocation FOREIGN KEY (tenant_id, tool_invocation_id) REFERENCES public.tool_invocations (tenant_id, id) ON DELETE CASCADE`
- **Unique Constraints & Indices:**
  - `CONSTRAINT uq_side_effects_invocation UNIQUE (tenant_id, tool_invocation_id)`
  - `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)`
  - `CREATE UNIQUE INDEX idx_side_effects_business_op ON public.side_effect_records (tenant_id, business_operation_key) WHERE business_operation_key IS NOT NULL AND side_effect_status IN ('PENDING', 'COMMITTED');`
- **RLS Enforcement:** `ALTER TABLE public.side_effect_records FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at`
- **Retention & Lifecycle:** Permanent operational ledger for saga compensations, audit, and business anti-replay
- **Authoritative Writer:** Tool Invocation Runner & Side-Effect Reconciler

"""

text = text[:idx_t12] + new_t12 + text[idx_t13:]
print("Updated Table 12 definition successfully!")

# 3. Update Outbox Administrative Redrive in Section 5.3.3 (D63-05)
idx_redrive = text.find('-- 5. Outbox Administrative Redrive Query (SRE Operator / Outbox Manager):')
idx_redrive_end = text.find('```', idx_redrive)
assert idx_redrive != -1 and idx_redrive_end != -1, "Could not find administrative redrive block"

new_redrive = """-- 5. Outbox Administrative Redrive Query with Concurrency & Active-Lease Safeguards (DEF-06, D63-05):
-- Requires: (1) is_poison = TRUE, (2) no active lease (expired or null), (3) atomic CAS, (4) immutable audit record.
UPDATE public.transactional_outbox
SET is_poison = FALSE,
    publish_attempts = 0,
    claimed_by = NULL,
    lease_generation = '00000000-0000-0000-0000-000000000000'::UUID,
    lease_expires_at = NULL,
    next_attempt_at = clock_timestamp(),
    last_error = 'Administratively redriven by operator ' || :admin_principal_id || ' at ' || clock_timestamp()::text || '. Reason: ' || :redrive_reason
WHERE created_at = :created_at
  AND tenant_id = :tenant_id
  AND id = :id
  AND is_poison = TRUE
  AND (lease_expires_at IS NULL OR lease_expires_at < clock_timestamp());"""

text = text[:idx_redrive] + new_redrive + text[idx_redrive_end:]
print("Updated Administrative Redrive query successfully!")

# 4. Update Table 15 / Section 6.3 for Session Reaper pg_signal_backend limitations & controls (D63-06)
idx_reaper = text.find('Privileged Termination Identity (`agentops_session_reaper`):* Terminating active database backends')
idx_reaper_end = text.find('6. *Independent Immutable Audit Logging', idx_reaper)
assert idx_reaper != -1 and idx_reaper_end != -1, "Could not find reaper section in Table 15"

new_reaper = """Privileged Termination Identity & Security Qualification (`agentops_session_reaper`) (DEF-07, D63-06):*
         - *PostgreSQL Engine Capability Boundary Acknowledgment:* Terminating active database backends requires signaling privileges. In PostgreSQL 14+, the built-in role `pg_signal_backend` allows signaling backends of any non-superuser role. PostgreSQL **does not natively support per-target-role grant filtering** for signaling. The platform explicitly acknowledges this engine boundary: PostgreSQL role privileges alone cannot restrict `agentops_session_reaper` to signaling only `agentops_catalog_admin`.
         - *Multi-Layered Security Containment & Target Allowlist:*
           1. *Role Hardening:* `agentops_session_reaper` has `NOINHERIT`, `NOSUPERUSER`, `NOCREATEROLE`, `NOCREATEDB`, and `LOGIN` strictly with Vault dynamic mTLS credentials.
           2. *Target-Role Allowlist Wrapper:* The reaper's SQL execution is constrained strictly to terminating sessions matching the target role in the current database:
              ```sql
              SELECT pg_terminate_backend(pid)
              FROM pg_stat_activity
              WHERE pid = :target_pid
                AND usename = 'agentops_catalog_admin'
                AND datname = current_database()
                AND pid <> pg_backend_pid();
              ```
           3. *Webhook Request Authentication & Replay Protection:* The Vault lease revocation webhook connects via mTLS with dedicated SPIFFE ID `spiffe://agentops.internal/vault/lease-revoker`. The webhook verifies an HMAC-SHA256 signature and validates a cryptographic nonce and timestamp: $|t_{\\text{req}} - t_{\\text{now}}| \\le 30\\text{s}$. Nonces are tracked to prevent replay attacks.
           4. *Immutable Audit:* Every termination invocation is audited via `pgaudit` to WORM SIEM with target PID, role, client IP, and Vault lease ID.
           5. *SRE Emergency Runbook:* Manual administrative session termination is maintained as an isolated bastion runbook completely separated from the webhook interface.
         - *Security Qualification Declaration:* Defense-in-depth relies on the application wrapper and Vault trust boundary, because PostgreSQL 16 does not natively enforce per-user signal filtering at the grant level.
       """

text = text[:idx_reaper] + new_reaper + text[idx_reaper_end:]
print("Updated Session Reaper security qualification successfully!")

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Saved updated Master Architecture for Day 6.4!")

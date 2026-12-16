import os

base_dir = "agentops-platform"

# ==============================================================================
# 1. UPDATE AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md
# ==============================================================================
arch_path = os.path.join(base_dir, "docs", "AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md")
with open(arch_path, "r", encoding="utf-8") as f:
    arch = f.read()

# 1a. Update CC-08 in Section 5.3 / Table 11
i1 = arch.find('    5. *Stage 5 (Dual Dispatch, OPA Canonical String Evaluation')
i2 = arch.find('  - *Logical Invocation Identity', i1)
assert i1 != -1 and i2 != -1, f"Stage 5 markers not found: i1={i1}, i2={i2}"

new_stage5 = """    5. *Stage 5 (Dual Dispatch, OPA Canonical String Evaluation & Execution Dispatch - DAY6-CC-08):*
       - *Ingress Parser & Lexical Normalization Invariants (DAY6.2-CC-08):*
         a) *Strict Duplicate Key Rejection:* JSON parsers (Pydantic V2 / RFC 8259) enforce strict rejection of duplicate object keys. Ingress requests containing duplicate keys (e.g. `{"account": "A", "account": "B"}`) are immediately aborted with `HTTP 400 Bad Request`. Duplicate keys are never resolved by "last-one-wins" or "first-one-wins".
         b) *Numeric Precision & Range Bounds:* In accordance with RFC 8785 Section 3.2.2.3 and ECMAScript IEEE 754 64-bit binary float specification, JSON numbers must fall within safe integer bounds $[-2^{53}+1, 2^{53}-1]$. Numeric values requiring arbitrary precision (e.g., 128-bit crypto ints or high-precision decimals) must be explicitly schema-defined as strings. `NaN`, `Infinity`, and unrepresentable types are strictly prohibited.
         c) *Unsupported JSON Types:* Functions, undefined values, and circular object references fail schema validation immediately.
       - *Authoritative Decoupled Verification Architecture:*
         a) *Application PEP Canonical Serialization:* The application runner / PEP serializes the normalized arguments using an audited RFC 8785 library into canonical UTF-8 bytes $B_{\\text{canonical}}$ and string $S_{\\text{canonical}} = \\text{UTF-8}(B_{\\text{canonical}})$.
         b) *Runner Hash Computation:* The runner computes $H_{\\text{canonical}} = \\text{SHA256}(B_{\\text{canonical}})$.
         c) *OPA Input Envelope:* The runner constructs the OPA input envelope providing:
            - `input.arguments`: Structured parsed JSON object enabling Rego policy rules to inspect fields directly (e.g., `input.arguments.amount <= 10000`, `input.arguments.destination_account`).
            - `input.canonical_arguments_str`: The raw canonical string $S_{\\text{canonical}}$.
            - `input.argument_hash`: The claimed hash $H_{\\text{canonical}}$.
         d) *OPA String Digest Assertion:* OPA Rego evaluates domain policy rules against `input.arguments` and computes the cryptographic assertion directly on the pre-serialized canonical string:
            ```rego
            allow {
                crypto.sha256(input.canonical_arguments_str) == input.argument_hash
                # domain authorization rules evaluate on structured input.arguments
                input.arguments.amount <= 10000
            }
            ```
            Because `crypto.sha256` operates directly on `input.canonical_arguments_str`, OPA performs zero internal re-marshaling.
         e) *PEP AST Round-Trip Invariance Check:* Prior to dispatch, the runner PEP validates that deserializing $S_{\\text{canonical}}$ yields an AST identical to `input.arguments`, ensuring the string hashed by OPA represents the exact structured data evaluated by policy.
         f) *Immutable Execution Dispatch:* Execution dispatch transmits the exact immutable bytes $B_{\\text{canonical}}$ downstream to the tool provider/sandbox, guaranteeing 100% authorization-to-execution invariance.
"""
arch = arch[:i1] + new_stage5 + arch[i2:]

# 1b. Update CC-07 in Section 5.3.2
i1 = arch.find('   - *Multi-Tier Idempotency, Durable Operation Identity & Anti-Replay Architecture')
i2 = arch.find('   - *Fencing Authority & Local State Enforcement:*', i1)
assert i1 != -1 and i2 != -1, f"Idempotency markers not found: i1={i1}, i2={i2}"

new_idempotency_block = """   - *Multi-Tier Idempotency, Durable Operation Identity & Anti-Replay Architecture (DAY6-CC-07, DAY6.2-CC-07):*
     1. *Tier 1 — Active Response Cache (24 to 72 Hours):* Full response payload is cached in `public.idempotency_records`. Matching incoming calls within this horizon return cached results immediately (<10ms).
     2. *Tier 2 — Compact Tombstone Retention (30 to 90 Days):* When the full payload cache expires, response bodies are purged to reclaim storage, but compact tombstone records `(tenant_id, idempotency_key, canonical_argument_hash, executed_at, terminal_status)` are retained in `public.idempotency_records`. If a delayed duplicate arrives within 30-90 days, the tombstone is matched and downstream returns `HTTP 410 Gone` with RFC 7807 detail ("Operation was previously executed but payload has aged out. Re-execution is barred. Contact operations for reconciliation.").
     3. *Tier 3 — Permanent Business Ledger & Durable Operation Identity (`public.side_effect_records`):* 
        - Every operation is bound to a durable `(tenant_id, client_operation_id)` with composite unique constraint `CONSTRAINT uq_side_effects_tenant_op UNIQUE (tenant_id, client_operation_id)` in Table 12.
        - Table 12 (`public.side_effect_records`) stores `(tenant_id, tool_invocation_id, client_operation_id, external_transaction_id, idempotency_key, executed_at, downstream_response)` **permanently** (never dropped or pruned by tombstone expiration).
        - *Atomic Reservation Protocol:* Before invoking any external tool, the runner atomically inserts a record into Table 12 with `side_effect_status = 'PENDING'`. Concurrent requests for the same `(tenant_id, client_operation_id)` encounter a unique constraint conflict (`23505`) and are serialized or rejected with `HTTP 409 Conflict`.
        - *Durable State Transitions:*
          - `PENDING` $\\to$ `COMMITTED`: External execution succeeds (HTTP 200/201); response payload is recorded.
          - `PENDING` $\\to$ `UNKNOWN`: Network timeout, dropped socket, or 5xx error. Task transitions to `AWAITING_RECONCILIATION`. Automated retries are strictly prohibited.
          - `UNKNOWN` $\\to$ `COMMITTED`: Reconciler probe queries downstream API using `external_transaction_id` and confirms mutation succeeded.
          - `UNKNOWN` $\\to$ `COMPENSATED`: Reconciler confirms mutation failed or executes distributed saga compensation.
          - *Unresolvable UNKNOWN Failure Mode:* If the downstream provider lacks query capability or cannot confirm the outcome, automated retries fail closed; the task remains in `AWAITING_RECONCILIATION` and alerts SRE for manual reconciliation.
        - *Privacy, GDPR & Archival Requirements:* Table 12 records are permanent. To comply with GDPR/CCPA right-to-be-forgotten, sensitive PII payloads in `downstream_response` are scrubbed or encrypted with tenant-specific keys, while relational references `(tenant_id, client_operation_id, external_transaction_id, executed_at, canonical_argument_hash)` are preserved indefinitely. Cold storage archival preserves foreign keys and cryptographic digests.
        - *Replay Protection Beyond Tombstone Horizon:* If a delayed duplicate arrives after Tier 2 tombstone pruning, Table 12 permanent records are matched and the request is rejected with `HTTP 409 Conflict`.
     4. *Tier 4 — Ingress Maximum Replay Horizon (Clock-Skew & Age Bounds):* The API gateway validates incoming RFC 3339 timestamps and rejects requests where `abs(CLOCK_TIMESTAMP() - X-Request-Timestamp) > 24 hours` with `HTTP 400 Bad Request` (`REQUEST_EXPIRED`). Callers cannot refresh an expired request by supplying a fresh timestamp because `client_operation_id` is permanently registered in Table 12.
     5. *Strict Idempotency Key Reuse Rules:* An idempotency key can **never** be reused for a different payload or different logical operation. Any key reuse with mismatched argument hash raises `HTTP 422 Unprocessable Entity` (`IDEMPOTENCY_PAYLOAD_MISMATCH`).
     6. *Downstream Provider Retention Expiry & Reconciler Protocol:* When recovering after a severe network partition exceeding the downstream provider's retention window, the AgentOps reconciler **never blindly resubmits**. It issues a read query searching for `external_transaction_id`. If unconfirmed, it fails closed to `AWAITING_RECONCILIATION`.
"""
arch = arch[:i1] + new_idempotency_block + arch[i2:]

# 1c. Update CC-04 in Section 5.4
i1 = arch.find('  - *Role Assumptions & Administrative Role-Switching Threat Model (DAY6-CC-04):*')
i2 = arch.find('  - *Negative Tenant-Isolation Test Cases:*', i1)
assert i1 != -1 and i2 != -1, f"Role markers not found: i1={i1}, i2={i2}"

new_role_block = """  - *Role Assumptions & Administrative Role-Switching Threat Model (DAY6-CC-04, DAY6.2-CC-04):*
    1. *Application Role Isolation:* Standard application runtime sessions connect strictly as `agentops_app_role` (which does NOT possess `BYPASSRLS` or superuser privileges).
    2. *PostgreSQL Architectural Boundary Acknowledgment:* `FORCE ROW LEVEL SECURITY` does not constrain superusers or roles with `BYPASSRLS`. The platform explicitly documents that RLS does not protect against privileged administrative roles. Administrative isolation relies strictly on credential quarantine, network barriers, and active session termination.
    3. *NOINHERIT & SET ROLE Prohibition:* While `agentops_app_role` is created with `NOINHERIT`, PostgreSQL `NOINHERIT` prevents automatic privilege inheritance but does not prevent an explicit `SET ROLE` if membership was granted. Therefore, the role definition contract strictly forbids granting `agentops_app_role` membership in `agentops_admin`, `agentops_catalog_admin`, or `postgres`. Any `SET ROLE` attempt raises `ERROR: permission denied to set role`.
    4. *Network-Layer Isolation (`pg_hba.conf`):* The administrative role `agentops_catalog_admin` (which holds `BYPASSRLS` to manage global provider catalog rows where `tenant_id IS NULL`) is restricted strictly to the dedicated SRE administrative bastion IP subnet via `pg_hba.conf` requiring mutual TLS (mTLS) with client certificate verification. Any TCP connection originating from application container subnets attempting to authenticate as `agentops_catalog_admin` is rejected at the network/TLS handshake layer.
    5. *Ephemeral Dynamic Credentials & Active Session Termination via HashiCorp Vault:*
       - `agentops_catalog_admin` does not use static passwords. SRE operators obtain dynamic credentials with a strict 1-hour Time-To-Live (TTL) via HashiCorp Vault.
       - *Active Session Termination:* Because PostgreSQL catalog credential expiration does not disconnect existing established TCP sessions, Vault lease expiration/revocation triggers an automated webhook executing `SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE usename = 'agentops_catalog_admin';`. In addition, `pg_stat_activity` is monitored with `idle_session_timeout = '15min'` and `statement_timeout = '5min'`.
    6. *Independent Immutable Audit Logging (`pgaudit`):* Every connection and SQL statement executed by `agentops_catalog_admin` is captured by `pgaudit` and streamed out-of-band to an immutable WORM SIEM (AWS CloudWatch / S3 Object Lock) outside the PostgreSQL host's security domain.
    7. *Forced RLS:* All tenant-scoped tables enforce `ALTER TABLE ... FORCE ROW LEVEL SECURITY;`, ensuring that table owners cannot bypass policies.
"""
arch = arch[:i1] + new_role_block + arch[i2:]

# 1d. Update CC-06 in Section 5.3.3
i1 = arch.find('**Subsequent State Mutation & CAS Lease Heartbeat:**')
i2 = arch.find('#### 5.3.4 Logical Invocation Identity', i1)
assert i1 != -1 and i2 != -1, f"State mutation markers not found: i1={i1}, i2={i2}"

new_state_mutation = """**Subsequent State Mutation & Comprehensive Fenced CAS Updates (DAY6.2-CC-06):**
All subsequent worker operations (heartbeat extensions, state transitions, failure recording, cancellation confirmation, and task completion) must verify lease ownership and fencing generation via Compare-And-Swap (CAS):

```sql
-- 1. Heartbeat Extension CAS:
UPDATE public.tasks
SET lease_expires_at = clock_timestamp() + INTERVAL '30 seconds',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();

-- 2. Transition from CLAIMED to RUNNING:
UPDATE public.tasks
SET task_execution_state = 'RUNNING',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();

-- 3. Task Completion CAS:
UPDATE public.tasks
SET task_execution_state = 'COMPLETED',
    completed_at = clock_timestamp(),
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();

-- 4. Failure Recording CAS:
UPDATE public.tasks
SET task_execution_state = 'FAILED',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id
  AND lease_expires_at > clock_timestamp();

-- 5. Cancellation Confirmation CAS:
UPDATE public.tasks
SET cancellation_state = 'CONFIRMED',
    task_execution_state = 'CANCELLED',
    updated_at = clock_timestamp()
WHERE tenant_id = :tenant_id
  AND id = :task_id
  AND fencing_token = :fencing_token
  AND worker_id = :worker_id;
```

*Preemption Invariant:* If any CAS update returns 0 affected rows, the worker immediately recognizes that its lease expired or a newer worker generation was allocated. The worker must immediately abort tool execution and discard local state.
*Downstream Side-Effect Boundary:* Fencing tokens within PostgreSQL protect internal database state; downstream external side-effect fencing relies on the 4 capability profiles established in Section 5.3.2.

"""
arch = arch[:i1] + new_state_mutation + arch[i2:]

# 1e. Update CC-09 in Section 5.12.2
i1 = arch.find('       a) *Out-of-Band Administrative Recovery Channel & Signed Tombstone Linkage')
i2 = arch.find('       b) Never silently reuses sequence numbers;', i1)
assert i1 != -1 and i2 != -1, f"DR markers not found: i1={i1}, i2={i2}"

new_dr_block = """       a) *Out-of-Band Administrative Recovery Channel & Signed Tombstone Linkage (DAY6-CC-09, DAY6.2-CC-09):*
          - The tombstone declaration is **NOT** emitted by the crashed local subsystem or the PostgreSQL host.
          - Instead, an independent SRE disaster recovery CLI (`agentops-dr`), executed from a secure administrative bastion via dedicated SRE IAM role with hardware MFA, queries S3 Object Lock, identifies the last valid cryptographically verified anchor receipt, prompts for security officer hardware token (YubiKey/PKCS#11 HSM) signature, and uploads the tombstone record explicitly linking to the prior verified state:
            ```json
            {
                "event_type": "AUDIT_UNRECOVERABLE_INTERVAL_DECLARED",
                "prev_anchored_seq": N,
                "prev_anchor_manifest_hash": "<SHA256_DIGEST_OF_PREVIOUS_ANCHOR>",
                "prev_tsa_token_id": "<RFC3161_TOKEN_IDENTIFIER>",
                "loss_window_start_seq": N + 1,
                "declared_at": "2026-11-24T15:00:00Z",
                "authorizing_security_officer_spiffe_id": "spiffe://agentops.internal/secops/officer/dr-admin",
                "hardware_token_signature": "<ED25519_SIGNATURE>"
            }
            ```
          - *Host Compromise Isolation:* AWS IAM bucket policies strictly prohibit the PostgreSQL database host or worker container instance profiles from writing to the S3 disaster recovery prefix. Even a full root compromise of the PostgreSQL database host cannot forge or backdate recovery tombstones.
          - *Acknowledged Loss Boundary:* Unanchored in-flight events lost during host destruction cannot be reconstructed; the tombstone documents the auditable loss boundary.
"""
arch = arch[:i1] + new_dr_block + arch[i2:]

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(arch)

print("Updated master architecture successfully! New size:", len(arch))

# ==============================================================================
# 2. UPDATE AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md
# ==============================================================================
roadmap_path = os.path.join(base_dir, "docs", "AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md")
with open(roadmap_path, "r", encoding="utf-8") as f:
    roadmap = f.read()

# Update Section 3 e05 Existing Table Transition
i1 = roadmap.find('    *Targeted Privilege & Role-Switching Invariants (DAY6-CC-02):*')
i2 = roadmap.find('- **DDL Actions:**', i1)
assert i1 != -1 and i2 != -1, f"Roadmap e05 markers not found: i1={i1}, i2={i2}"

new_e05_priv_review = """    *Complete Effective Privilege Review & Role-Switching Invariants (DAY6-CC-02, DAY6.2-CC-02):*
    1. *Targeted Object Scope:* Revocations in `e05` are strictly isolated to `public.audit_events_historical_v3`. Runtime application roles (`agentops_runtime`, `agentops_app_role`) explicitly retain all required operational permissions (`SELECT, INSERT, UPDATE, DELETE`) on active production tables (`tasks`, `agent_executions`, `principals`, etc.).
    2. *Table Ownership & Inherited Membership:* `public.audit_events_historical_v3` is owned by `agentops_admin` (or migration runner), strictly NOT `agentops_app_role`. No ownership privileges bleed to runtime.
    3. *Grants to PUBLIC:* Explicitly revoked via `REVOKE ALL ON TABLE public.audit_events_historical_v3 FROM PUBLIC;`.
    4. *Sequences, Functions & Views:* Permissions on historical sequence `audit_events_id_seq` are revoked from runtime roles. Security-definer functions (`lookup_public_credential()`, `reject_audit_event_mutation()`) enforce `SET search_path = pg_catalog, public` and perform zero mutations on `audit_events_historical_v3`. No write-capable views exist over the historical table.
    5. *Default Privileges:* `ALTER DEFAULT PRIVILEGES IN SCHEMA public REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON TABLES FROM PUBLIC, agentops_runtime, agentops_app_role;` prevents future object privilege bleed.
    6. *NOINHERIT and SET ROLE Defense:* While `agentops_app_role` is created with `NOINHERIT`, PostgreSQL `NOINHERIT` prevents automatic privilege inheritance but does not prevent an explicit `SET ROLE` if membership was granted. Therefore, the security specification strictly prohibits granting `agentops_app_role` membership in `agentops_admin`, `agentops_catalog_admin`, or `postgres`. Any attempt to execute `SET ROLE agentops_admin` or `SET ROLE agentops_catalog_admin` throws `ERROR: permission denied to set role`.
    7. *Database Triggers vs External WORM:* In-database triggers are defense-in-depth against accidental application mutation; absolute regulatory WORM immutability is guaranteed exclusively by AWS S3 Object Lock (Compliance Mode).
    8. *Runtime Verification Backlog:* Physical PostgreSQL catalog introspection queries (`has_table_privilege()`, `information_schema.table_privileges`) are catalogued in the evidence backlog for live execution during Phase 4.2.
"""
roadmap = roadmap[:i1] + new_e05_priv_review + roadmap[i2:]

with open(roadmap_path, "w", encoding="utf-8") as f:
    f.write(roadmap)

print("Updated roadmap successfully! New size:", len(roadmap))

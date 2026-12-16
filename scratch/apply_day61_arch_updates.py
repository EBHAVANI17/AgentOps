import os

base_dir = 'agentops-platform'
arch_path = os.path.join(base_dir, 'docs', 'AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md')

with open(arch_path, 'r', encoding='utf-8') as f:
    arch = f.read()

# 1. Update Stage 5 in Section 5.3 / Table 11 (DAY6-CC-08)
i1 = arch.find('    5. *Stage 5 (Dual Dispatch & OPA Evaluation):*')
i2 = arch.find('  - *Logical Invocation Identity')
assert i1 != -1 and i2 != -1 and i1 < i2, f"Stage 5 markers not found: i1={i1}, i2={i2}"

new_stage5 = """    5. *Stage 5 (Dual Dispatch, OPA Canonical String Evaluation & Execution Dispatch - DAY6-CC-08):*
       - *Flaw in OPA Internal Marshaling:* OPA's built-in `json.marshal(input.arguments)` does NOT guarantee RFC 8785 JSON Canonicalization Scheme (JCS) compliance (e.g., number representations, key sort order in edge cases, Unicode escapes). Re-marshaling inside OPA can produce character differences from the runner's RFC 8785 serializer, causing spurious authorization rejections or hash mismatches.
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

# 2. Update Claim CTE in Section 5.3.3 / Table 9 (DAY6-CC-06)
i1 = arch.find('WITH claimed_task AS (')
i2 = arch.find('**Subsequent State Mutation & CAS Lease Heartbeat:**')
assert i1 != -1 and i2 != -1 and i1 < i2, f"Claim CTE markers not found: i1={i1}, i2={i2}"

new_claim_cte = """WITH claimed_task AS (
    SELECT id, tenant_id, recovery_state FROM public.tasks
    WHERE tenant_id = :tenant_id
      AND (
          task_execution_state = 'QUEUED'
          OR (task_execution_state IN ('CLAIMED', 'RUNNING') AND lease_expires_at < clock_timestamp())
      )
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
    attempt_count = t.attempt_count + 1,
    task_execution_state = 'CLAIMED'
FROM advanced_token a
WHERE t.tenant_id = a.tenant_id AND t.id = a.task_id
RETURNING t.id, t.fencing_token, t.attempt_count, t.recovery_state, t.lease_expires_at;
```

"""
arch = arch[:i1] + new_claim_cte + arch[i2:]

# 3. Update Multi-Tier Idempotency in Section 5.3.2 (DAY6-CC-07)
i1 = arch.find('   - *Multi-Tier Idempotency Retention Architecture')
i2 = arch.find('   - *Fencing Authority & Local State Enforcement:*')
assert i1 != -1 and i2 != -1 and i1 < i2, f"Idempotency markers not found: i1={i1}, i2={i2}"

new_idempotency_block = """   - *Multi-Tier Idempotency, Durable Operation Identity & Anti-Replay Architecture (DAY6-CC-07):*
     1. *Tier 1 — Active Response Cache (24 to 72 Hours):* Full response payload is cached in `public.idempotency_records`. Matching incoming calls within this horizon return cached results immediately (<10ms).
     2. *Tier 2 — Compact Tombstone Retention (30 to 90 Days):* When the full payload cache expires, response bodies are purged to reclaim storage, but compact tombstone records `(tenant_id, idempotency_key, canonical_argument_hash, executed_at, terminal_status)` are retained in `public.idempotency_records`. If a delayed duplicate arrives within 30-90 days, the tombstone is matched and downstream returns `HTTP 410 Gone` with RFC 7807 detail ("Operation was previously executed but payload has aged out. Re-execution is barred. Contact operations for reconciliation.").
     3. *Tier 3 — Permanent Business Ledger & Durable Operation Identity (`public.side_effect_records`):* 
        - Every operation is bound to a durable `(tenant_id, client_operation_id)` and stable `logical_invocation_id`.
        - Table 12 (`public.side_effect_records`) stores `(tenant_id, tool_invocation_id, external_transaction_id, idempotency_key, executed_at, downstream_response)` **permanently** (never dropped or pruned by tombstone expiration).
        - *Replay Protection Beyond Tombstone Horizon:* If a delayed duplicate request arrives after the Tier 2 tombstone has aged out, the platform checks the permanent business ledger in Table 12. Because the operation identity exists permanently, the request is recognized as a previously committed operation and rejected with `HTTP 409 Conflict` (or returns the recorded transaction reference), completely barring duplicate physical execution.
     4. *Tier 4 — Ingress Maximum Replay Horizon (Clock-Skew & Age Bounds):* The API gateway validates incoming RFC 3339 timestamps and rejects any request where `abs(CLOCK_TIMESTAMP() - X-Request-Timestamp) > 24 hours` (or >15 minutes for high-risk financial tools) with `HTTP 400 Bad Request` (`REQUEST_EXPIRED`), mathematically guaranteeing that requests older than the tombstone horizon can never be submitted as fresh mutations.
     5. *Strict Idempotency Key Reuse Rules:* An idempotency key can **never** be reused for a different payload or different logical operation. If a request supplies an existing `idempotency_key` with a differing argument hash or operation identity, the platform immediately aborts with `HTTP 422 Unprocessable Entity` (`IDEMPOTENCY_PAYLOAD_MISMATCH`).
     6. *Downstream Provider Retention Expiry & Reconciler Protocol:* When recovering after a severe network partition or outage that exceeds the downstream provider's idempotency retention window (e.g., Stripe 24-hour key expiration), the AgentOps reconciler **never blindly resubmits** the request. Instead, it issues a read-only query against the downstream API searching for transactions matching `external_transaction_id`. If the outcome remains unknown, automated retries fail closed and the task halts in `AWAITING_RECONCILIATION` for manual SRE verification.
"""
arch = arch[:i1] + new_idempotency_block + arch[i2:]

# 4. Update Role Assumptions in Section 5.4 / Table 16 (DAY6-CC-04)
i1 = arch.find('  - *Role Assumptions & BYPASSRLS Administration:*')
i2 = arch.find('  - *Negative Tenant-Isolation Test Cases:*')
assert i1 != -1 and i2 != -1 and i1 < i2, f"Role markers not found: i1={i1}, i2={i2}"

new_role_block = """  - *Role Assumptions & Administrative Role-Switching Threat Model (DAY6-CC-04):*
    1. *Application Role Isolation:* Standard application runtime sessions connect strictly as `agentops_app_role` (which does NOT possess `BYPASSRLS` or superuser privileges).
    2. *NOINHERIT & SET ROLE Prohibition:* While `agentops_app_role` is created with `NOINHERIT`, PostgreSQL `NOINHERIT` prevents automatic privilege inheritance but does not prevent an explicit `SET ROLE` if membership was granted. Therefore, the role definition contract strictly forbids granting `agentops_app_role` membership in `agentops_admin`, `agentops_catalog_admin`, or `postgres`. Any `SET ROLE` attempt raises `ERROR: permission denied to set role`.
    3. *Network-Layer Isolation (`pg_hba.conf`):* The administrative role `agentops_catalog_admin` (which holds `BYPASSRLS` to manage global provider catalog rows where `tenant_id IS NULL`) is restricted strictly to the dedicated SRE administrative bastion IP subnet via `pg_hba.conf` requiring mutual TLS (mTLS) with client certificate verification. Any TCP connection originating from application container subnets attempting to authenticate as `agentops_catalog_admin` is rejected at the network/TLS handshake layer.
    4. *Ephemeral Dynamic Credentials via HashiCorp Vault:* `agentops_catalog_admin` does not use static passwords. SRE operators obtain dynamic credentials with a strict 1-hour Time-To-Live (TTL) via HashiCorp Vault. In an incident, Vault immediately revokes all active leases, terminating administrative database sessions.
    5. *Independent Immutable Audit Logging (`pgaudit`):* Every connection and SQL statement executed by `agentops_catalog_admin` is captured by `pgaudit` and streamed out-of-band to an immutable WORM SIEM (AWS CloudWatch / S3 Object Lock) outside the PostgreSQL host's security domain.
    6. *Forced RLS:* All tenant-scoped tables enforce `ALTER TABLE ... FORCE ROW LEVEL SECURITY;`, ensuring that table owners cannot bypass policies.
"""
arch = arch[:i1] + new_role_block + arch[i2:]

# 5. Update Out-of-Band Recovery in Section 5.12.2 (DAY6-CC-09)
i1 = arch.find('       a) *Out-of-Band Administrative Recovery Channel')
i2 = arch.find('       b) Never silently reuses sequence numbers;')
assert i1 != -1 and i2 != -1 and i1 < i2, f"Recovery markers not found: i1={i1}, i2={i2}"

new_recovery_block = """       a) *Out-of-Band Administrative Recovery Channel & Signed Tombstone Linkage (DAY6-CC-09):* The tombstone declaration is **NOT** emitted by the crashed local subsystem. Instead, an independent SRE disaster recovery CLI (`agentops-dr`), executed from a secure administrative bastion via IAM role with MFA, queries S3 Object Lock, identifies the last valid cryptographically verified anchor receipt, prompts for security officer hardware token (YubiKey/PKCS#11) signature, and uploads the tombstone record explicitly linking to the prior verified state:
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
          This tombstone is committed directly to AWS S3 Object Lock (Compliance Mode) with an RFC 3161 TSA signed token before replacement daemon bootstrap. AWS S3 Object Lock in Compliance Mode strictly prevents backdated overwrites, conflicting declarations, or deletion of tombstone records.
"""
arch = arch[:i1] + new_recovery_block + arch[i2:]

with open(arch_path, 'w', encoding='utf-8') as f:
    f.write(arch)

print('Updated master architecture successfully! New size:', len(arch))

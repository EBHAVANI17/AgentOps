import os

arch_path = r"agentops-platform\docs\AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"
with open(arch_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update Table 22 columns
old_t22_cols = """  - `claimed_by VARCHAR(128)`: Identifier of active outbox publishing worker holding lease.
  - `lease_expires_at TIMESTAMPTZ`: Heartbeat lease expiration timestamp."""

new_t22_cols = """  - `claimed_by VARCHAR(128)`: Identifier of active outbox publishing worker holding lease.
  - `lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'::UUID`: Unique random lease generation token minted per claim, binding completion and heartbeat updates (eliminates stale publisher races).
  - `lease_expires_at TIMESTAMPTZ`: Heartbeat lease expiration timestamp."""

if old_t22_cols in text:
    text = text.replace(old_t22_cols, new_t22_cols)
    print("Master Arch: Updated Table 22 columns with lease_generation")

# 2. Update Section 5.3.2 Idempotency Retention & Fencing Authority
old_p1_retention = """   - *Idempotency Retention Expiry:* Downstream idempotency records enforce an explicit retention horizon (e.g., 24 hours). If a request arrives after retention expiry (`CLOCK_TIMESTAMP() > retention_expires_at`), the downstream gateway bars automatic replay and returns `410 Gone / 422 Unprocessable`, preventing expired requests from silently executing as new mutations."""

new_p1_retention = """   - *Multi-Tier Idempotency Retention Architecture (DAY6-CC-07):*
     1. *Tier 1 — Active Response Cache (24 to 72 Hours):* Full response payload is cached in `idempotency_records`. Matching incoming calls within this horizon return cached results immediately (<10ms).
     2. *Tier 2 — Compact Tombstone Retention (30 to 90 Days):* When the full payload cache expires, response bodies are purged to reclaim storage, but compact tombstone records `(tenant_id, idempotency_key, canonical_argument_hash, executed_at, terminal_status)` are retained. If a delayed duplicate arrives within 30-90 days, the tombstone is matched and downstream returns `HTTP 410 Gone` with RFC 7807 detail ("Operation was previously executed but payload has aged out. Re-execution is barred. Contact operations for reconciliation.").
     3. *Tier 3 — Permanent Business Ledger (`public.side_effect_records`):* Permanent operational records preserve `(tenant_id, tool_invocation_id, external_transaction_id, executed_at)` indefinitely for saga compensations and financial auditability.
     4. *Tier 4 — Ingress Maximum Replay Horizon (T_max = 24 Hours):* Ingress gateway rejects any request where `abs(CLOCK_TIMESTAMP() - X-Request-Timestamp) > 24 hours` with `HTTP 400 Bad Request`, mathematically guaranteeing that requests older than the tombstone horizon can never be submitted as fresh mutations.
   - *Fencing Authority & Local State Enforcement:* While a cryptographically signed SPIFFE JWT verifies that the token was minted by the authoritative platform controller and binds `(tenant_id, task_id, fencing_token)`, the downstream service **MUST** maintain local authoritative state: `current_registered_token BIGINT NOT NULL DEFAULT 0` bound to the target resource. A valid signature alone cannot bypass the downstream service's local monotonic comparison (`fencing_token > current_registered_token`)."""

if old_p1_retention in text:
    text = text.replace(old_p1_retention, new_p1_retention)
    print("Master Arch: Updated Section 5.3.2 Idempotency Retention & Fencing Authority")

# 3. Update Table 11 / Pipeline in Section 5.3
old_t11_pipeline = """- **Separation of Architectural Concerns (DAY5-CC-08):**
  - *Logical Invocation Identity (`public.tool_invocations`):* `logical_invocation_id` represents the stable semantic tool call within the agent DAG plan.
  - *Physical Execution Attempt (`public.task_attempts`):* `attempt_id UUID` (Table 7) tracks the physical worker process execution instance and heartbeat. A single logical tool invocation may span multiple physical attempts during recovery.
  - *External Correlation Ledger (`public.side_effect_records`):* `external_transaction_id` (Table 12) tracks the third-party external transaction reference, ensuring clean three-tier separation of concerns."""

new_t11_pipeline = """- **Separation of Architectural Concerns & Normalization Pipeline (DAY5-CC-08, DAY6-CC-08):**
  - *Five-Stage Argument Normalization & Canonicalization Pipeline:*
    1. *Stage 1 (Ingress Schema Validation):* Pydantic V2 / JSON Schema validates types and constraints against versioned tool schemas.
    2. *Stage 2 (Semantic Schema Normalization):* Application normalization (Unicode NFC, whitespace trimming, enum lowercasing) is applied **strictly** to schema-annotated fields; business payloads and verbatim strings remain unmodified.
    3. *Stage 3 (RFC 8785 Canonicalization):* Deterministic JSON Canonicalization Scheme (JCS) formats JSON (lexicographical key sorting in UTF-16 code units, ECMA-262 IEEE 754 number formatting, strict whitespace elimination) to produce immutable UTF-8 bytes $B_{\\text{canonical}}$.
    4. *Stage 4 (Cryptographic Digest):* Computes `canonical_argument_hash = SHA256(B_{\\text{canonical}})`.
    5. *Stage 5 (Dual Dispatch & OPA Evaluation):* OPA Rego evaluates the parsed semantic representation while asserting `crypto.sha256(json.marshal(input.arguments)) == input.argument_hash`, and execution dispatch transmits the exact canonical bytes $B_{\\text{canonical}}$ downstream, guaranteeing 100% authorization-to-execution invariance.
  - *Logical Invocation Identity (`public.tool_invocations`):* `logical_invocation_id` represents the stable semantic tool call within the agent DAG plan.
  - *Physical Execution Attempt (`public.task_attempts`):* `attempt_id UUID` (Table 7) tracks the physical worker process execution instance and heartbeat. A single logical tool invocation may span multiple physical attempts during recovery.
  - *External Correlation Ledger (`public.side_effect_records`):* `external_transaction_id` (Table 12) tracks the third-party external transaction reference, ensuring clean three-tier separation of concerns."""

if old_t11_pipeline in text:
    text = text.replace(old_t11_pipeline, new_t11_pipeline)
    print("Master Arch: Updated Section 5.3 / Table 11 Normalization Pipeline")

# 4. Update Section 5.12.2 Out-of-band DR Trust Path
old_dr_tombstone = """       a) Emits an immutable tombstone record `AUDIT_UNRECOVERABLE_INTERVAL_DECLARED(loss_window_start_seq=N+1, declared_at=CLOCK_TIMESTAMP())` anchored to S3."""

new_dr_tombstone = """       a) *Out-of-Band Administrative Recovery Channel (DAY6-CC-09):* The tombstone declaration is **NOT** emitted by the crashed local subsystem. Instead, an independent SRE disaster recovery CLI (`agentops-dr`), executed from a secure administrative bastion via IAM role with MFA, queries S3 Object Lock, prompts for security officer hardware token (YubiKey/PKCS#11) signature, and uploads the tombstone record `AUDIT_UNRECOVERABLE_INTERVAL_DECLARED(loss_window_start_seq=N+1, declared_at=CLOCK_TIMESTAMP())` directly to AWS S3 Object Lock (Compliance Mode) with an RFC 3161 TSA signed token before bootstrap."""

if old_dr_tombstone in text:
    text = text.replace(old_dr_tombstone, new_dr_tombstone)
    print("Master Arch: Updated Section 5.12.2 Out-of-band DR Trust Path")

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(text)
print("Finished updating master architecture.")

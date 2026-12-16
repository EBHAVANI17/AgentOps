import os

base_dir = "agentops-platform"
adr_path = os.path.join(base_dir, "docs", "AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md")

with open(adr_path, "r", encoding="utf-8") as f:
    text = f.read()

# Update header
text = text.replace(
    "## Comprehensive Architectural Decisions — Day 6.3 Final Specification Defect Remediation & Freeze Revalidation",
    "## Comprehensive Architectural Decisions — Day 6.4 Final Integrity, Side-Effect Semantics & Security Qualification"
)

# Update ADR-05
old_adr5 = """- **Status:** **ACCEPTED (HARDENED IN DAY 6.3 REMEDIATION — DEF-06)**
- **Context:** Publishing events to external message brokers within application code risks dual-write inconsistencies when transactions commit but network publishes fail. Unpublishable broker messages cause infinite retry loops. Fencing tokens and lease ownership checks must be complete across all outbox lifecycle mutations.
- **Decision:** Persist outbound events in `public.transactional_outbox` within the same ACID transaction as the state transition. Track publication lifecycle with `claimed_by`, `lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'`, `publish_attempts`, `is_poison`, and `dead_lettered_at`. Enforce complete CAS predicates across all mutations binding: (1) record identity `(created_at, tenant_id, id)`, (2) publisher identity `claimed_by = :publisher_id`, (3) unique `lease_generation`, (4) non-sentinel check `lease_generation <> '000...000'`, and (5) active unexpired lease `lease_expires_at > CLOCK_TIMESTAMP()`. Enforce bounded retries (max 5 attempts with exponential backoff); quarantine poison messages to dead-letter queue after 5 failures. Provide administrative redrive query for operator intervention.
- **Consequences:** Guarantees at-least-once event delivery; eliminates stale publisher split-brain races; prevents Head-of-Line broker blocking from poison messages; enables controlled operator redrives."""

new_adr5 = """- **Status:** **ACCEPTED (HARDENED IN DAY 6.4 REMEDIATION — DEF-06, D63-05)**
- **Context:** Publishing events to external message brokers within application code risks dual-write inconsistencies when transactions commit but network publishes fail. Unpublishable broker messages cause infinite retry loops. Administrative redrive must not bypass concurrency protection or active publisher leases.
- **Decision:** Persist outbound events in `public.transactional_outbox` within the same ACID transaction as the state transition. Track publication lifecycle with `claimed_by`, `lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'`, `publish_attempts`, `is_poison`, and `dead_lettered_at`. Enforce complete CAS predicates across all publisher mutations binding record identity, publisher identity, unique generation, non-sentinel status, and active unexpired lease. Quarantine poison messages after 5 failures. Implement administrative redrive with independent concurrency safeguards: (1) requires `is_poison = TRUE`, (2) validates no active publisher lease `(lease_expires_at IS NULL OR lease_expires_at < CLOCK_TIMESTAMP())`, (3) executes atomic CAS resetting generation to sentinel, (4) requires authorized administrative principal, (5) emits immutable audit evidence in Table 24 (`public.audit_events`) recording operator ID, timestamp, and redrive reason, and (6) enforces downstream consumer deduplication.
- **Consequences:** Guarantees at-least-once event delivery; eliminates stale publisher split-brain races; prevents Head-of-Line broker blocking; guarantees race-free administrative redrive with complete audit accountability."""

if old_adr5 in text:
    text = text.replace(old_adr5, new_adr5)
    print("Replaced ADR-05 successfully!")
else:
    print("Could not find old_adr5 (already replaced?)")

# Update ADR-10 using index
idx1 = text.find('### ADR-10: Capability-Based Downstream Fencing')
idx2 = text.find('Classify downstreams into the 4 explicit capability profiles:', idx1)

if idx1 != -1 and idx2 != -1:
    new_adr10_preamble = """### ADR-10: Capability-Based Downstream Fencing, Atomic Protocol & Retention Expiry (REV11-01, DAY5-CC-07)
- **Status:** **ACCEPTED (HARDENED IN DAY 6.4 REMEDIATION — D63-02, D63-03, D63-04, D63-05)**
- **Context:** Holding database row locks open across external network calls causes deadlocks. Conflating 4xx client errors with successful execution causes false commitments. Fresh operation IDs risk semantic business-level replays. Assuming universal provider idempotency lookup is unsupported by provider APIs.
- **Decision:** Prohibit open database transactions across external network calls; enforce strict 5-step non-holding reservation commit sequence with rigorous terminal states:
  - `COMMITTED`: Definitive downstream success confirming state mutation (HTTP 200/201/204).
  - `REJECTED`: Definitive client rejection confirming zero state mutation (HTTP 400/401/403/404/422). Automated retries halted.
  - `UNKNOWN`: Uncertain outcome (timeouts, 5xx, socket drops). Automated retries strictly prohibited; task enters `AWAITING_RECONCILIATION`.
  - `COMPENSATED`: Previously committed side effect successfully reversed via compensating saga transaction with cryptographic proof.
  - Rate limiting (429) transitions to `REJECTED` (with backoff), never `COMMITTED`. Receipt of a 4xx response is NEVER inferred as `COMMITTED`.
  Distinguish transport idempotency (`client_operation_id`) from domain business identity: mutating tool schemas define `business_operation_key`; Table 12 enforces uniqueness via partial index `idx_side_effects_business_op` on `(tenant_id, business_operation_key)`, rejecting duplicate business actions under new transport IDs with `HTTP 409 Conflict`. Document concrete provider reconciliation capability contracts (Stripe, AWS, OpenAI, legacy REST); where no verified query mechanism exists, fail closed to Channel D (manual SRE). """
    text = text[:idx1] + new_adr10_preamble + text[idx2:]
    print("Replaced ADR-10 successfully!")
else:
    print(f"Could not find ADR-10 slice: idx1={idx1}, idx2={idx2}")

with open(adr_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Saved updated ADR Register for Day 6.4!")

import os

base_dir = "agentops-platform"
adr_path = os.path.join(base_dir, "docs", "AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md")

with open(adr_path, "r", encoding="utf-8") as f:
    text = f.read()

# Update header
text = text.replace(
    "## Comprehensive Architectural Decisions — Day 6.1 Final Freeze Integrity Hardening",
    "## Comprehensive Architectural Decisions — Day 6.3 Final Specification Defect Remediation & Freeze Revalidation"
)

# Update ADR-02
old_adr2 = """- **Status:** **ACCEPTED (HARDENED IN DAY 5.1 REMEDIATION)**
- **Context:** The implementation roadmap previously treated existing tables (`agents`, `agent_credentials`, `audit_events`) as new tables, creating collision hazards during migration execution. Table partitioning definitions in Section 6.3 violated PostgreSQL 16 declarative partitioning rules."""

new_adr2 = """- **Status:** **ACCEPTED (HARDENED IN DAY 6.3 REMEDIATION — DEF-01)**
- **Context:** The implementation roadmap previously treated existing tables (`agents`, `agent_credentials`, `audit_events`) as new tables, creating collision hazards during migration execution. Table partitioning definitions in Section 6.3 violated PostgreSQL 16 declarative partitioning rules. Historical audit privileges risked bleed if default privileges were not set per-creator role."""

text = text.replace(old_adr2, new_adr2)

old_adr2_dec = """Alter existing `agents` in-place, deprecate `agent_credentials`, rename `audit_events` to `audit_events_historical_v3` with targeted revocations strictly on the historical table (preserving active table grants). Restrict partitioning to leaf entities (Tables 19, 22, 24) with partition keys strictly included in composite primary keys."""

new_adr2_dec = """Alter existing `agents` in-place, deprecate `agent_credentials`, rename `audit_events` to `audit_events_historical_v3` with targeted revocations strictly on the historical table (`REVOKE ALL PRIVILEGES ON TABLE public.audit_events_historical_v3 FROM PUBLIC, agentops_runtime, agentops_app_role; GRANT SELECT ... TO agentops_auditor, agentops_runtime, agentops_app_role`). Set explicit default privileges for every object-creating role (`FOR ROLE agentops_admin`, `FOR ROLE postgres`, `FOR ROLE agentops_catalog_admin`). Restrict partitioning to leaf entities (Tables 19, 22, 24) with partition keys strictly included in composite primary keys."""

text = text.replace(old_adr2_dec, new_adr2_dec)

# Update ADR-05
old_adr5 = """- **Status:** **ACCEPTED (HARDENED IN DAY 5.1 REMEDIATION)**
- **Context:** Publishing events to external message brokers within application code risks dual-write inconsistencies when transactions commit but network publishes fail. Unpublishable broker messages (e.g. malformed payloads or persistent broker rejections) cause infinite retry loops that block subsequent outbox messages (Head-of-Line blocking).
- **Decision:** Persist outbound events in `public.transactional_outbox` within the same ACID transaction as the state transition. Track publication lifecycle with `publish_attempts INT NOT NULL DEFAULT 0`, `last_error TEXT`, `is_poison BOOLEAN NOT NULL DEFAULT FALSE`, and `dead_lettered_at TIMESTAMPTZ`. Enforce bounded retries (max 5 attempts with exponential backoff); messages failing 5 times are quarantined (`is_poison = TRUE`, `dead_lettered_at = CLOCK_TIMESTAMP()`) to a dead-letter queue, allowing subsequent outbox events to publish unimpeded. Provide administrative redrive API for operator intervention.
- **Consequences:** Guarantees at-least-once event delivery; eliminates ghost events during database rollbacks; prevents Head-of-Line broker blocking from poison messages."""

new_adr5 = """- **Status:** **ACCEPTED (HARDENED IN DAY 6.3 REMEDIATION — DEF-06)**
- **Context:** Publishing events to external message brokers within application code risks dual-write inconsistencies when transactions commit but network publishes fail. Unpublishable broker messages cause infinite retry loops. Fencing tokens and lease ownership checks must be complete across all outbox lifecycle mutations.
- **Decision:** Persist outbound events in `public.transactional_outbox` within the same ACID transaction as the state transition. Track publication lifecycle with `claimed_by`, `lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'`, `publish_attempts`, `is_poison`, and `dead_lettered_at`. Enforce complete CAS predicates across all mutations binding: (1) record identity `(created_at, tenant_id, id)`, (2) publisher identity `claimed_by = :publisher_id`, (3) unique `lease_generation`, (4) non-sentinel check `lease_generation <> '000...000'`, and (5) active unexpired lease `lease_expires_at > CLOCK_TIMESTAMP()`. Enforce bounded retries (max 5 attempts with exponential backoff); quarantine poison messages to dead-letter queue after 5 failures. Provide administrative redrive query for operator intervention.
- **Consequences:** Guarantees at-least-once event delivery; eliminates stale publisher split-brain races; prevents Head-of-Line broker blocking from poison messages; enables controlled operator redrives."""

assert old_adr5 in text, "Could not find old_adr5 in ADR"
text = text.replace(old_adr5, new_adr5)

# Update ADR-10
old_adr10 = """- **Status:** **ACCEPTED (HARDENED IN DAY 5.1 REMEDIATION)**
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and fails during network partitions. Database CAS alone cannot prevent an already-dispatched external call from executing on a third-party server. Replaying expired downstream idempotency keys causes duplicate actions. Downstream fencing checks that only verify `token >= current_token` risk executing duplicate mutations on replay when tokens match.
- **Decision:** Prohibit database transactions across external network calls. Formally distinguish database CAS (which protects internal state) from downstream side-effect fencing (which requires downstream protocol support). Classify downstreams into a 4-profile capability matrix:"""

new_adr10 = """- **Status:** **ACCEPTED (HARDENED IN DAY 6.3 REMEDIATION — DEF-02, DEF-03, DEF-04, DEF-05)**
- **Context:** Holding database row locks open across arbitrary third-party network calls exhausts database connection pools and causes deadlocks. Conflating outbox delivery, idempotency, fencing, and sagas obscures distinct failure modes. External timeouts frequently occur before an `external_transaction_id` is returned. Ingress timestamps from callers cannot be trusted.
- **Decision:** Prohibit open database transactions across external network calls; enforce a strict 5-step non-holding reservation commit sequence (reserve `PENDING` $\\to$ commit reservation $\\to$ dispatch external request $\\to$ persist confirmed outcome $\\to$ reconcile uncertain outcomes). Formally separate outbox delivery (at-least-once), idempotency (duplicate prevention), downstream fencing (stale generation rejection), and saga compensation (backward rollback). Enforce complete concurrent idempotency protocol (return cached 200 for committed match, return 202 pending for in-flight match, reject 409 for parameter mismatch). Support multi-channel provider reconciliation (Channels A-D: transaction ID, provider idempotency key, logical operation reference, manual SRE fail-closed). Enforce trusted ingress timestamps stamped strictly by edge gateway proxy with authenticated JWT/mTLS. Classify downstreams into the 4 explicit capability profiles:"""

assert old_adr10 in text, "Could not find old_adr10 in ADR"
text = text.replace(old_adr10, new_adr10)

with open(adr_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Updated Architecture Decision Register for Day 6.3!")

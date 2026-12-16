import os

arch_path = r"agentops-platform\docs\AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"
with open(arch_path, "r", encoding="utf-8") as f:
    text = f.read()

# 1. Update Table 22
old_t22_block = """- **Poison-Message & Bounded Retry Columns (DAY5-CC-10):**
  - `publish_attempts INT NOT NULL DEFAULT 0`: Incremented on each failed publication attempt.
  - `last_error TEXT`: Error message and diagnostic payload from message broker failure.
  - `is_poison BOOLEAN NOT NULL DEFAULT FALSE`: Quarantined state after 5 failed attempts, preventing Head-of-Line blocking.
  - `dead_lettered_at TIMESTAMPTZ`: Timestamp of quarantine to dead-letter storage.
- **Foreign Keys:** `CONSTRAINT fk_outbox_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **RLS Enforcement:** `ALTER TABLE public.transactional_outbox FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy:** Range partitioned by `created_at` (daily partitions)
- **Retention & Lifecycle:** Ephemeral queue; processed records deleted after published"""

new_t22_block = """- **Poison-Message, Lease & Bounded Retry Columns (DAY5-CC-10):**
  - `claimed_by VARCHAR(128)`: Identifier of active outbox publishing worker holding lease.
  - `lease_expires_at TIMESTAMPTZ`: Heartbeat lease expiration timestamp.
  - `next_attempt_at TIMESTAMPTZ`: Earliest timestamp for next retry attempt (exponential backoff with jitter).
  - `publish_attempts INT NOT NULL DEFAULT 0`: Number of physical network dispatch attempts.
  - `last_error TEXT`: Error message and diagnostic payload from message broker failure.
  - `is_poison BOOLEAN NOT NULL DEFAULT FALSE`: Quarantined state after 5 failed attempts, preventing Head-of-Line blocking.
  - `dead_lettered_at TIMESTAMPTZ`: Timestamp of quarantine to dead-letter storage.
- **Foreign Keys:** `CONSTRAINT fk_outbox_tenant FOREIGN KEY (tenant_id) REFERENCES public.tenants (id) ON DELETE CASCADE`
- **RLS Enforcement:** `ALTER TABLE public.transactional_outbox FORCE ROW LEVEL SECURITY;`
- **Partitioning Strategy & Lifecycle Safety (DAY5-CC-03):** Range partitioned by `created_at` (daily partitions). Leaf sink entity with zero inbound foreign keys from other tables. Partitions pre-created 7 days in advance with default catch-all partition preventing insert failures.
- **Retention & Lifecycle:** Ephemeral queue; processed records deleted after published; 30-day archival retention"""

if old_t22_block in text:
    text = text.replace(old_t22_block, new_t22_block)
    print("SUCCESS: Updated Table 22 in Master Architecture")
else:
    print("WARNING: old_t22_block not found")

# 2. Update Table 24
old_t24_block = """- **Immutability Boundaries (DAY5-CC-05):** Application-level append-only enforced via `BEFORE UPDATE OR DELETE OR TRUNCATE` trigger (defense-in-depth against accidental application mutation). Absolute regulatory WORM immutability and non-repudiation are guaranteed strictly by external AWS S3 Object Lock (Compliance Mode) with 5-minute micro-anchors and RFC 3161 TSA signed tokens.
- **Partitioning Strategy:** Range partitioned by `timestamp` (monthly partitions)
- **Retention & Lifecycle:** 7-year regulatory retention; anchored to external S3 Object Lock (Compliance Mode)"""

new_t24_block = """- **Immutability Boundaries (DAY5-CC-05):** Application-level append-only enforced via `BEFORE UPDATE OR DELETE OR TRUNCATE` trigger (defense-in-depth against accidental application mutation). Absolute regulatory WORM immutability and non-repudiation are guaranteed strictly by external AWS S3 Object Lock (Compliance Mode) with 5-minute micro-anchors and RFC 3161 TSA signed tokens.
- **Partitioning Strategy & Lifecycle Safety (DAY5-CC-03):** Range partitioned by `timestamp` (monthly partitions). Leaf sink entity with zero inbound foreign keys from child tables. Partitions pre-created 7 days in advance with default catch-all partition (`audit_events_default`). No partition may be detached or dropped without verified 7-year WORM compliance attestation (`audit_partition_archival_attestations`). Detached partitions can be re-attached or reloaded from S3 Parquet archives for regulatory audits.
- **Retention & Lifecycle:** 7-year regulatory retention; anchored to external S3 Object Lock (Compliance Mode)"""

if old_t24_block in text:
    text = text.replace(old_t24_block, new_t24_block)
    print("SUCCESS: Updated Table 24 in Master Architecture")
else:
    print("WARNING: old_t24_block not found")

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(text)
print("Finished updating Master Architecture for Tables 22 and 24")

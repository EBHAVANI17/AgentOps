file_path = r"agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

old_sec512 = """#### 5.12.2 Failure Recovery, Buffer Saturation & Gap Detection
- **Network Outage / S3 Unavailability:** If S3 is unreachable, local WAL segments remain preserved on disk indefinitely. The collector retries uploads with exponential backoff.
- **WAL Buffer Saturation Policy (90% Threshold):** If the local disk WAL buffer reaches 90% capacity:
  1. *Immediate Alert Routing:* Critical P1 alert routed to SRE and on-call engineers.
  2. *Ingress Admission Shedding:* API gateway activates admission control, rejecting new incoming agent creation and ingest requests with `503 Service Unavailable (AUDIT_BUFFER_SATURATION)` adhering to RFC 7807.
  3. *Worker Claim Pause:* Distributed schedulers cease issuing new task claims to workers.
  4. *Graceful In-Flight Draining:* In-flight tasks are permitted to complete or checkpoint; WAL writer prioritizes remote micro-anchoring to restore buffer headroom below 70% before lifting admission shedding.
- **Collector Crash:** Upon restart, the out-of-process daemon scans local WAL files, identifies un-anchored sequence segments, verifies existing S3 state, and resumes upload from the last confirmed sequence number.
- **Independent Verification API:** The platform exposes `/v1/audit/verify-inclusion`, taking an `event_id` and returning the cryptographic Merkle proof linking it to an immutable S3 Object Lock anchor."""

new_sec512 = """#### 5.12.2 Failure Recovery, Host/Disk Loss Recovery & Buffer Saturation
- **Host Loss and Local Disk Failure Recovery Model:**
  1. *Disaster Boundary:* If an execution host or local NVMe storage volume suffers catastrophic hardware destruction, un-anchored in-flight events residing strictly in local volatile RAM or un-synced disk buffers are permanently lost. This vulnerability window is bounded strictly by the 5-minute micro-anchoring interval and synchronous `O_SYNC` flushing.
  2. *Survival of Anchored History:* Every WAL segment that completed the 9-step recycling protocol is permanently immutable in AWS S3 Object Lock (Compliance Mode) with a validated RFC 3161 timestamp token. S3 retention is enforced at the storage tier and survives total destruction of the local host.
  3. *Post-Disaster Daemon Recovery:* When a replacement host is provisioned, the audit collector daemon queries the remote S3 Object Lock bucket via `ListObjectsV2` and `GetObjectRetention` to identify the highest verified sequence number (`seq_end`). The daemon initializes the new local sequence generator at `seq_end + 1`, preventing sequence collisions or unrecorded gaps.
  4. *AnchorReceipt Persistence & Location:* Receipts are stored locally at `/var/log/agentops/audit/anchor_receipts.json` using atomic append with `O_SYNC` and synchronized into `public.audit_events.anchor_receipt`. Under no circumstances is a local WAL segment marked eligible for recycling until its corresponding `AnchorReceipt` is durably flushed to disk.
- **WAL Buffer Saturation Policy (90% Threshold):** If the local disk WAL buffer reaches 90% capacity:
  1. *Immediate Alert Routing:* Critical P1 alert routed to SRE and on-call engineers.
  2. *Ingress Admission Shedding:* API gateway activates admission control, rejecting new incoming agent creation and ingest requests with `503 Service Unavailable (AUDIT_BUFFER_SATURATION)` adhering to RFC 7807.
  3. *Worker Claim Pause:* Distributed schedulers cease issuing new task claims to workers.
  4. *Graceful In-Flight Draining:* In-flight tasks are permitted to complete or checkpoint; WAL writer prioritizes remote micro-anchoring to restore buffer headroom below 70% before lifting admission shedding.
- **Independent Verification API:** The platform exposes `/v1/audit/verify-inclusion`, taking an `event_id` and returning the cryptographic Merkle proof linking it to an immutable S3 Object Lock anchor."""

assert old_sec512 in content, "old_sec512 not found"
content = content.replace(old_sec512, new_sec512)
print("Updated Section 5.12.2 successfully")

# Also update Table 6 in Section 6 to include recovery_state
old_table6 = """#### Table 6: `public.tasks`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Fencing & State Columns:**
  - `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'` (Permitted: `QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`)
  - `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED'` (Permitted: `NOT_STARTED`, `PENDING`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`)
  - `fencing_token BIGINT NOT NULL DEFAULT 0` (Denormalized active lease generation counter, atomically synchronized from `task_fencing_tokens`)
  - `worker_id VARCHAR(128)` (Identifier of worker node currently holding lease)
  - `lease_expires_at TIMESTAMPTZ` (Heartbeat expiry timestamp; enforced via CAS queries)"""

new_table6 = """#### Table 6: `public.tasks`
- **Domain:** Reliability and Data Plane
- **Ownership Classification:** `TENANT_OWNED`
- **Primary Key:** `(tenant_id, id)`
- **Tenant Key:** `tenant_id UUID NOT NULL`
- **Fencing & State Columns:**
  - `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'` (Permitted: `QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`)
  - `recovery_state VARCHAR(32) NOT NULL DEFAULT 'CLEAN_START'` (Permitted: `CLEAN_START`, `RESUMING_IN_FLIGHT`, `RECONCILIATION_REQUIRED`)
  - `side_effect_status VARCHAR(32) NOT NULL DEFAULT 'NOT_STARTED'` (Permitted: `NOT_STARTED`, `IN_PROGRESS`, `COMMITTED`, `UNKNOWN`, `COMPENSATED`)
  - `fencing_token BIGINT NOT NULL DEFAULT 0` (Denormalized active lease generation counter, atomically synchronized from `task_fencing_tokens`)
  - `worker_id VARCHAR(128)` (Identifier of worker node currently holding lease)
  - `lease_expires_at TIMESTAMPTZ` (Heartbeat expiry timestamp; enforced via CAS queries)"""

assert old_table6 in content, "old_table6 not found"
content = content.replace(old_table6, new_table6)
print("Updated Table 6 successfully")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

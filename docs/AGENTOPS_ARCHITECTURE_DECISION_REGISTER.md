# AgentOps 4.0 — Authoritative Architecture Decision Register (ADR)
## Consolidated Technical Decisions — Day 3.1 Acceptance Hardening

**Document ID:** `AGENTOPS-4.0-ARCHITECTURE-DECISION-REGISTER`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 3.1 Acceptance Hardening (24 November 2026)  
**Target Completion:** Sunday, 29 November 2026  
**Operational Mode:** `100% OFFLINE DOCUMENTATION-ONLY SPECIFICATION`  
**Standing Invariants:** Architecture `V3.4.10` (**FROZEN**) | SQL Contract `Revision 1.10` (**FROZEN**) | Alembic Head `881bcb83d7fa` (**FROZEN**)  
**Runtime Authorizations:** Stage 5 PostgreSQL 16 (Port 54329) `STRICTLY UNAUTHORIZED / STANDING HOLD` | Phase 4.2+ Implementation `NOT AUTHORIZED`  

---

## 1. Executive Summary

This register establishes the authoritative collection of architectural decisions governing the AgentOps 4.0 Enterprise Platform. Every major design choice, distributed systems trade-off, isolation boundary, and reliability protocol is documented with its technical context, decision rationale, and operational consequences.

In Day 2 of the Six-Day Sprint, ADR-04, ADR-09, ADR-11, and ADR-12 have been updated to incorporate the complete resolutions for findings `AUDIT3-01` through `AUDIT3-04`.

---

## 2. Master Architecture Decision Records (ADR-01 through ADR-12)

### ADR-01: Five-Plane Separation of Concerns
- **Status:** **ACCEPTED**
- **Context:** AI agent systems frequently intermingle LLM prompt evaluation, tool execution, state persistence, and human approvals into monolithic runtimes, leading to uncontrolled blast radii and cascading failures.
- **Decision:** Strictly partition platform architecture into five distinct operational planes:
  1. *Enterprise Control Plane:* Identity, policies, registries, approvals, model catalogs.
  2. *Agent Orchestration Plane:* Workflow DAGs, multi-agent coordination, ReAct reasoning loops.
  3. *Agent Execution Plane:* Multi-tier sandboxes, model routing, watchdog monitoring, context compaction.
  4. *Reliability and Data Plane:* PostgreSQL 16 task ledger, transactional outbox/inbox, lease fencing.
  5. *Intelligence and Observability Plane:* Sensitive data scrubbing, continuous eval, WORM audit trails.
- **Consequences:** Clear blast radii; independent operational scaling; strict least-privilege service communication.

### ADR-02: PostgreSQL 16 as the Sole Authoritative Source of Truth, Partitioning Invariants & Baseline Transitions (DAY5-CC-02, DAY5-CC-03)
- **Status:** **ACCEPTED (HARDENED IN DAY 5.1 REMEDIATION)**
- **Context:** Relying on ephemeral stores (Redis) for distributed state machines results in split-brain execution and state drift during node crashes. Furthermore, PostgreSQL 16 enforces strict relational rules: every primary and unique key on a partitioned table must include the partition key column, and child tables referencing partitioned parents must include the partition key in foreign keys. Evolving from historical Alembic baseline `881bcb83d7fa` requires forward-compatible handling of existing tables (`agents`, `agent_credentials`, `audit_events`) without collision.
- **Decision:** 
  1. Mandate PostgreSQL 16 with ACID transactions and forced Row-Level Security (`FORCE ROW LEVEL SECURITY`) as the sole authoritative state store. Redis is restricted strictly to caching and ephemeral pub/sub transport.
  2. Restrict declarative table partitioning strictly to Table 19 (`memory_records`: LIST by `tenant_id`, PK `(tenant_id, id)`), Table 22 (`transactional_outbox`: RANGE by `created_at`, PK `(created_at, tenant_id, id)`), and Table 24 (`audit_events`: RANGE by `timestamp`, PK `(timestamp, tenant_id, id)`). All other 21 tables (such as `tasks`, `task_attempts`, `task_checkpoints`, `tool_invocations`) remain standard relational tables with composite primary keys `(tenant_id, id)` to preserve composite foreign key integrity without artificial partition keys.
  3. Enforce the Existing-Table Transition Strategy from frozen baseline `881bcb83d7fa`: alter `public.agents` in-place with `ADD COLUMN IF NOT EXISTS`; deprecate `public.agent_credentials` for backwards compatibility; rename existing unpartitioned `public.audit_events` to `audit_events_historical_v3` before creating canonical partitioned Table 24.
- **Consequences:** Strong transactional consistency; zero dual-write state drift; fully compliant with PostgreSQL 16 partition constraints; clean migration path from frozen baseline `881bcb83d7fa` without collision.

### ADR-03: Zero-Trust Cryptographic Identity via SPIFFE/SPIRE & RS256 JWT
- **Status:** **ACCEPTED**
- **Context:** Autonomous agents delegating work across sub-agents risk confused-deputy attacks and privilege escalation.
- **Decision:** Issue short-lived (1-hour) cryptographic JWT tokens bound to verified SPIFFE IDs. Enforce the Dual-Authorization Invariant: an agent cannot execute any tool that the initiating user lacks authority to invoke directly.
- **Consequences:** Prevents privilege escalation; requires automated JWKS key rotation infrastructure.

### ADR-04: Multi-Tier Isolation Sandboxing, Workload Trust Profiles & Hardware Isolation (AUDIT3-04)
- **Status:** **ACCEPTED (HARDENED IN DAY 3.1 CORRECTION)**
- **Context:** Untrusted tool execution risks host system compromise. GPU workloads cannot be virtualized in userspace by gVisor (`runsc`). Bubblewrap provides namespace and filesystem isolation but does not independently configure or manage cgroup resource limits. Model signatures prove weight provenance at rest, not runtime execution safety. Exposing NVIDIA GPU nodes (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`) exposes the proprietary host driver attack surface.
- **Decision:** Establish four explicit workload trust profiles:
  1. *Untrusted CPU Workloads (Tier 3 gVisor):* Syscall virtualization (`runsc`), isolated network namespace, no direct device access, drop RFC 1918/3927.
  2. *Trusted GPU Workloads (Tier 2 Hardened Bubblewrap + External cgroup v2 Supervisor):* Restrict strictly to static allowlisted host binaries and pre-approved signed model artifacts. Enforce memory/CPU limits via host cgroups prior to invocation. Minimal device mounts (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`). Completely revoke network access (`--unshare-net`). Require dual admin approval. Dedicated physical host deployment or verified hardware confidential computing enclaves (AMD SEV-SNP, Intel TDX, NVIDIA CC) for high-assurance tenants.
  3. *Untrusted GPU Workloads (FAILS CLOSED / REJECTED):* Untrusted arbitrary user code requesting GPU acceleration is **rejected with 403 Forbidden (`UNTRUSTED_GPU_PROHIBITED`)** because host GPU drivers cannot be safely isolated against kernel exploits without hardware-level virtualization.
  4. *Unsupported Hardware/Runtime Combinations:* Fails closed with 400 Bad Request.
- **Consequences:** Eliminates unsafe claims of Bubblewrap as security-equivalent to gVisor; strictly blocks untrusted GPU execution; protects host kernel from driver vulnerabilities; documents distinct threat protections of confidential compute technologies.

### ADR-05: Transactional Outbox/Inbox, Monotonic Fencing Tokens & Poison-Message Quarantine (DAY5-CC-10)
- **Status:** **ACCEPTED (HARDENED IN DAY 6.4 REMEDIATION — DEF-06, D63-05)**
- **Context:** Publishing events to external message brokers within application code risks dual-write inconsistencies when transactions commit but network publishes fail. Unpublishable broker messages cause infinite retry loops. Administrative redrive must not bypass concurrency protection or active publisher leases.
- **Decision:** Persist outbound events in `public.transactional_outbox` within the same ACID transaction as the state transition. Track publication lifecycle with `claimed_by`, `lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'`, `publish_attempts`, `is_poison`, and `dead_lettered_at`. Enforce complete CAS predicates across all publisher mutations binding record identity, publisher identity, unique generation, non-sentinel status, and active unexpired lease. Quarantine poison messages after 5 failures. Implement administrative redrive with independent concurrency safeguards: (1) requires `is_poison = TRUE`, (2) validates no active publisher lease `(lease_expires_at IS NULL OR lease_expires_at < CLOCK_TIMESTAMP())`, (3) executes atomic CAS resetting generation to sentinel, (4) requires authorized administrative principal, (5) emits immutable audit evidence in Table 24 (`public.audit_events`) recording operator ID, timestamp, and redrive reason, and (6) enforces downstream consumer deduplication.
- **Consequences:** Guarantees at-least-once event delivery; eliminates stale publisher split-brain races; prevents Head-of-Line broker blocking; guarantees race-free administrative redrive with complete audit accountability.

### ADR-06: Strict Tenant-Scoped Approvals with Atomic CAS Nonces
- **Status:** **ACCEPTED**
- **Context:** Human-in-the-loop approvals risk replay attacks and cross-tenant authorization bypass if nonces are consumed non-atomically.
- **Decision:** Enforce composite unique constraints `(tenant_id, nonce)` on `public.interactive_approvals`. Require atomic single-statement CAS consumption queries:
  ```sql
  UPDATE public.interactive_approvals
  SET status = 'CONSUMED', consumed_at = clock_timestamp(), ...
  WHERE tenant_id = :tenant_id AND nonce = :nonce AND status = 'ISSUED' AND expires_at > clock_timestamp()
  RETURNING id;
  ```
  Bind approvals to immutable RFC 8785 argument hashes (`arguments_hash`).
- **Consequences:** Permanently prevents approval replay; serialized by PostgreSQL row locks; blocks tampering.

### ADR-07: Declarative Partitioned pgvector for Cross-Tenant Memory Isolation
- **Status:** **ACCEPTED**
- **Context:** Approximate Nearest Neighbor (ANN) vector indices shared across multiple tenants can bleed embedding representations during graph traversal.
- **Decision:** Declaratively partition `public.memory_records` by `LIST (tenant_id)`. Build dedicated per-partition HNSW vector indices. Separate immutable `SYSTEM_FACTS` from dynamic `USER_OBSERVATIONS`.
- **Consequences:** Absolute physical separation of embedding graphs; eliminates cross-tenant vector leakage.

### ADR-08: Kahn's Algorithm for Workflow DAGs with Reverse-Chronological Sagas
- **Status:** **ACCEPTED**
- **Context:** Recursive or cyclic agent delegations cause infinite loops, deadlocks, and catastrophic billing.
- **Decision:** Validate DAG acyclicity statically via Kahn's topological sort algorithm (`400 Bad Request`). Enforce tree depth $\le 3$ and active sub-agents $\le 8$. Disambiguate cancellation states (`REQUESTED` $\to$ cooperative token $\to$ `ACK_CANCELLING` within 5s $\to$ watchdog kill). Execute compensating rollbacks in reverse chronological order based on `public.side_effect_records`.
- **Consequences:** Deterministic workflow execution; bounded resource consumption; safe failure recovery.

### ADR-09: Cryptographic Audit Chaining, Immutability Boundaries & Disaster Recovery Sequence Rehydration (AUDIT3-03, DAY5-CC-05, DAY5-CC-09)
- **Status:** **ACCEPTED (HARDENED IN DAY 5.1 REMEDIATION)**
- **Context:** In-database audit tables are vulnerable to administrator tampering; in-database triggers alone do not protect against privileged superuser bypass. S3 ETags for multipart uploads are composite MD5 hashes that do not prove full-object content integrity or WORM retention. Host or local disk destruction risks unanchored event loss. Post-disaster recovery relying naively on `MAX(seq) + 1` from remote storage can mask intermediate micro-segment losses and fail to identify missing audit blocks.
- **Decision:** 
  1. Clearly establish audit immutability boundaries: in-database triggers (`trg_audit_immutable`) provide defense-in-depth against accidental application mutation. Absolute regulatory WORM immutability and non-repudiation are guaranteed exclusively by external AWS S3 Object Lock in **Compliance Mode** with 7-year retention hold and RFC 3161 TSA signed tokens.
  2. Out-of-process collector writes local `O_SYNC` WAL. Recycles WAL segments only after completing the 9-step verification:
     - Seal WAL segment upon 1,000 events or 5 minutes; compute binary SHA-256 digest across entire segment payload.
     - Upload segment to AWS S3 Object Lock bucket via TLS 1.3 / PrivateLink with SHA-256 trailer.
     - Extract S3 Object Version ID (`x-amz-version-id`).
     - Verify full-object SHA-256 checksum (`x-amz-checksum-sha256`) bit-for-bit across concatenated payload (multipart composite ETags strictly discarded).
     - Query `GetObjectRetention`: verify `ObjectLockMode == 'COMPLIANCE'` and `RetainUntilDate >= clock_timestamp() + INTERVAL '7 years'`.
     - Submit Merkle root to external RFC 3161 TSA and validate signed timestamp token.
     - Durably persist verified `AnchorReceipt` locally with `O_SYNC` (binding version ID, full-object SHA-256, sequence range `[seq_start, seq_end]`, TSA token).
     - Verify receipt persisted on disk; only then unlink original WAL segment.
  3. Post-Disaster Full Sequence Rehydration: When provisioning a replacement host, the audit collector executes full sequence traversal via `ListObjectsV2`, extracts `[seq_start, seq_end]` boundaries and SHA-256 checksums from all object metadata, and performs contiguous gap detection ($seq_{i+1}.\text{start} == seq_i.\text{end} + 1$) and duplicate detection across the entire historical range. Taking a naive maximum sequence number is strictly prohibited. If an unanchored micro-segment was lost during host destruction, an explicit audit gap alert is logged before initializing sequence generation at verified $\text{seq\_end} + 1$.
- **Consequences:** Eliminates ETag ambiguity; bounds local host destruction exposure to the active 5-minute micro-anchor; guarantees detection of historical micro-segment loss during disaster recovery; non-repudiation verified by RFC 3161 TSA.

### ADR-10: Capability-Based Downstream Fencing, Atomic Protocol & Retention Expiry (REV11-01, DAY5-CC-07)
- **Status:** **ACCEPTED (HARDENED IN DAY 6.4 REMEDIATION — D63-02, D63-03, D63-04, D63-05)**
- **Context:** Holding database row locks open across external network calls causes deadlocks. Conflating 4xx client errors with successful execution causes false commitments. Fresh operation IDs risk semantic business-level replays. Assuming universal provider idempotency lookup is unsupported by provider APIs.
- **Decision:** Prohibit open database transactions across external network calls; enforce strict 5-step non-holding reservation commit sequence with rigorous terminal states:
  - `COMMITTED`: Definitive downstream success confirming state mutation (HTTP 200/201/204).
  - `REJECTED`: Definitive client rejection confirming zero state mutation (HTTP 400/401/403/404/422). Automated retries halted.
  - `UNKNOWN`: Uncertain outcome (timeouts, 5xx, socket drops). Automated retries strictly prohibited; task enters `AWAITING_RECONCILIATION`.
  - `COMPENSATED`: Previously committed side effect successfully reversed via compensating saga transaction with cryptographic proof.
  - Rate limiting (429) transitions to `REJECTED` (with backoff), never `COMMITTED`. Receipt of a 4xx response is NEVER inferred as `COMMITTED`.
  Distinguish transport idempotency (`client_operation_id`) from domain business identity: mutating tool schemas define `business_operation_key`; Table 12 enforces uniqueness via partial index `idx_side_effects_business_op` on `(tenant_id, business_operation_key)`, rejecting duplicate business actions under new transport IDs with `HTTP 409 Conflict`. Document concrete provider reconciliation capability contracts (Stripe, AWS, OpenAI, legacy REST); where no verified query mechanism exists, fail closed to Channel D (manual SRE). Classify downstreams into the 4 explicit capability profiles:
  - *Profile 1 (Fencing-Supported):* Downstream service must implement the 5-step atomic protocol: (1) evaluate token against registered generation; (2) reject `token < current_token` with `412 Precondition Failed`; (3) if `token == current_token` and operation/payload matches, return cached response (safe duplicate replay); (4) if `token == current_token` and payload differs, reject with `409 Conflict` (same-token concurrent execution attempt); (5) if `token > current_token`, advance token generation, bind request digest, and execute mutation.
  - *Profile 2 (Idempotency-Supported):* Downstream service enforces idempotency keys with versioned RFC 8785 preimage.
  - *Profile 3 (Dual Fencing & Idempotency):* Combines Profile 1 atomic protocol with Profile 2 key deduplication.
  - *Profile 4 (No Downstream Guarantees):* Enforces lease runway preflight check ($t_{\text{lease\_exp}} - \text{now}() \ge 5\text{s} + t_{\text{timeout}}$). If call times out or terminates ambiguously, task transitions to `UNKNOWN` and automated retries are permanently prohibited until external reconciliation confirms disposition.
  If downstream retention period (e.g. 24h for Stripe) expires before retry/reconciliation, automated replay is strictly prohibited and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Eliminates database starvation and deadlock hazards; prevents duplicate transactions after downstream retention window expires; eliminates same-token duplicate execution hazards; explicitly bounds external side-effect guarantees.

### ADR-11: Atomic Worker-Claim CTE, Positive Predicate & Workflow Resumption Protocol (AUDIT3-01)
- **Status:** **ACCEPTED (HARDENED IN DAY 3.1 CORRECTION)**
- **Context:** When a task commits an initial external side effect and crashes before subsequent tool invocations, simplistic `side_effect_status = 'NOT_STARTED'` predicates permanently strand the workflow. Database claim queries missing monotonic fencing increments risk split-brain execution across workers.
- **Decision:** Distinguish task-level aggregate recovery state (`recovery_state`: `CLEAN_START`, `RESUMING_IN_FLIGHT`, `RECONCILIATION_REQUIRED`) from per-invocation side-effect records. Worker task-claiming queries execute an atomic CTE claiming eligible tasks via a positive dual predicate:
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
  ```
  On resumption (`RESUMING_IN_FLIGHT`), workers rehydrate from the latest checkpoint, inspect `side_effect_records`, skip already-committed tool calls, and resume at the unexecuted step. Tasks in `AWAITING_RECONCILIATION` (`RECONCILIATION_REQUIRED`) are strictly non-claimable by automated workers.
- **Consequences:** Eliminates split-brain execution; guarantees monotonic fencing generation on every claim; provides safe, deterministic resumption of partially executed workflows without duplicate external calls.

### ADR-12: Canonical RFC 8785 (JCS) JSON Preimage with Schema-Governed Normalization (AUDIT3-02)
- **Status:** **ACCEPTED (HARDENED IN DAY 3.1 CORRECTION)**
- **Context:** String delimiter concatenation (`v1:tenant:...`) is vulnerable to delimiter injection. Blanket whitespace trimming or blanket Unicode NFC normalization alters valid business strings (passwords, code blocks, literal IDs). Discrepancies between authorization evaluation and downstream dispatch create security bypass risks.
- **Decision:** Strictly separate logical `tool_invocation_id` (stable across retries) from physical `attempt_id` (ephemeral). Derive the idempotency key using a versioned canonical JSON object serialized strictly via RFC 8785 (JCS):
  $$\text{IdempotencyKey} = \text{sha256}(\text{UTF8}(\text{JCS}(\text{preimage\_object})))$$
  Enforce schema-governed field-specific normalization: whitespace trimming and NFC normalization occur **only on explicitly annotated fields**. The authorization policy engine and downstream dispatch evaluate and transmit the **exact same effective argument dictionary**. Enforce RFC 8785 constraints (acyclic trees, IEEE 754 number representation rules, lexicographical key sorting). If downstream provider retention expires, automated replay is blocked and task transitions to `AWAITING_RECONCILIATION`.
- **Consequences:** Permanently prevents delimiter injection attacks; preserves business data fidelity; guarantees deterministic deduplication across worker retries; isolates distinct logical calls within the same turn.

---

## 3. Register Governance Summary

```
================================================================================
ARCHITECTURE DECISION REGISTER STATUS:
================================================================================
TOTAL DECISIONS DOCUMENTED: 12 (ADR-01 THROUGH ADR-12)
DECISION STATE: 100% ACCEPTED ARCHITECTURAL SPECIFICATIONS
DAY 3.1 CORRECTION PASS (24 NOV 2026): ADR-04, ADR-09, ADR-10, ADR-11, ADR-12 FULLY HARMONIZED
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
================================================================================
```

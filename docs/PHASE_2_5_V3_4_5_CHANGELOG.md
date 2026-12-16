# AgentOps Phase 2.5 — V3.4.4 to V3.4.5 Changelog
## Chronological Record of Targeted Security & Integrity Corrections

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Chronological Changelog of Targeted Security Corrections from V3.4.4 to V3.4.5  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Overview & Remediation Motivation

The V3.4.5 release systematically resolves all review findings (`C15`–`C20`) identified during the independent security review of V3.4.4.

### Key Remediation Highlights:
1. **Clarified Dispatcher Identity & Connection Pooling (`C15`):**  
   Formally resolved the distinction between `SESSION_USER` (shared database role `agentops_dispatcher`), `CURRENT_USER` (definer owner role `agentops_db_owner`), and individual Dispatcher Workload Instances. Clarified that `SESSION_USER` identifies the shared role, not individual container instances. Prohibited caller-supplied identity parameters or custom GUCs. Specified PgBouncer dedicated pool and session/transaction mode behavior.
2. **Specified SPIFFE SVID Validation & Proxy Architecture (`C16`):**  
   Addressed PostgreSQL’s native engine limitation regarding SPIFFE URI SAN parsing. Formulated the Envoy mTLS identity proxy architecture for production SPIFFE SAN validation, and documented the dual-SAN / RFC 2253 Subject Common Name (`CN=dispatcher.internal.agentops.net`) fallback for direct PostgreSQL mTLS mapping via `pg_ident.conf`. Defined certificate rotation (30m) and revocation procedures.
3. **Formalized Transaction Ownership & Failure Persistence Timelines (`C17`):**  
   Explicitly defined caller transaction ownership for `claim_approval_for_dispatch`. Clarified that returning `status = 'failed'` is durable only upon successful caller `COMMIT`. Provided complete transaction timelines for normal claims, dead-letter persistence, caller process crashes, and network partitions.
4. **Executable 12-Field Binding & Dynamic In-Database Digest Recomputation (`C18`):**  
   Provided an authoritative 12-field binding matrix. Implemented dynamic in-database SHA-256 digest recomputation from `payload_snapshot` arguments rather than relying solely on column equality. Established a global deadlock-free row-locking hierarchy: `approval_outbox` $\to$ `approvals` $\to$ `approval_results`.
5. **Three-Tier Distributed Fencing & Provider Classification (`C19`):**  
   Disentangled database fencing, worker runtime fencing, and external side-effect fencing. Formally acknowledged that local `SIGTERM`/`SIGKILL` cannot prevent in-flight network requests. Defined Provider Capability Classes (Class A, B, C) and reaffirmed that $K_{\text{ext}}$ is invariant across retries and generations.
6. **Stateless Worker Recovery & Lifecycle Identifiers (`C20`):**  
   Specified crash recovery for ephemeral/stateless worker containers without persistent volumes. Clarified the relationship among the five lifecycle identifiers (`execution_id`, `jti`, `assignment_generation`, `dispatch_attempt`, and $K_{\text{ext}}$). Disclosed that database result uniqueness does not guarantee that an external side-effect executed only once.

---

## 2. Detailed Changelog by Finding ID

### 2.1 C15 — Authenticated Dispatcher Identity and Connection Pooling
- **Previous State (V3.4.4):** Stated that `claimed_by_dispatcher_id = SESSION_USER` records the dispatcher identity, implying an individual workload identity.
- **Defect Identified:** In clustered deployments, all dispatcher instances authenticate as the shared role `agentops_dispatcher`. `SESSION_USER` identifies only the shared role, not the individual pod.
- **V3.4.5 Resolution:**
  - Defined the three-layer identity model: Workload Instance (ephemeral pod), Session User (database role), and Execution User (`SECURITY DEFINER` owner).
  - Explicitly disclosed that `claimed_by_dispatcher_id` records the shared role `agentops_dispatcher`.
  - Prohibited unauthenticated caller parameters (`p_dispatcher_pod_id`) and untrusted GUCs (`SET agentops.dispatcher_id`).
  - Specified dedicated PgBouncer pool configuration (`pool_size=20`, `auth_user=agentops_dispatcher`, session vs transaction pooling).

---

### 2.2 C16 — SPIFFE SVID and PostgreSQL Certificate Mapping
- **Previous State (V3.4.4):** Listed a SPIFFE URI and a `pg_ident.conf` mapping without specifying how PostgreSQL validates URI SANs.
- **Defect Identified:** Native PostgreSQL `cert` authentication inspects the certificate Common Name (`CN`), not URI SANs.
- **V3.4.5 Resolution:**
  - Explicitly documented the PostgreSQL native URI SAN limitation.
  - Specified two supported deployment architectures:
    1. **Option A (Production Envoy Proxy):** Envoy validates `spiffe://agentops.internal/ns/control-plane/sa/dispatcher` in the URI SAN, verifies against the SPIRE trust bundle, and proxies to PostgreSQL.
    2. **Option B (Direct Dual-SAN / CN Mapping):** Workload certificates include both URI SAN and `CN=dispatcher.internal.agentops.net`, mapped via `pg_ident.conf`.
  - Defined 60m TTL, 30m rotation via SPIRE agent, and role revocation via `ALTER ROLE agentops_dispatcher NOLOGIN;`.

---

### 2.3 C17 — Durable Failure-State Transaction Semantics
- **Previous State (V3.4.4):** Stated that returning `outbox_status = 'failed'` durably commits without specifying caller transaction boundaries.
- **Defect Identified:** In PostgreSQL, a function cannot commit a caller's transaction. If the caller crashes or rolls back, the update is lost.
- **V3.4.5 Resolution:**
  - Formally assigned transaction ownership to the Dispatcher Daemon: `BEGIN` ... `SELECT claim_for_dispatch` ... `COMMIT`.
  - Stated that `status = 'failed'` is durable **only if the caller commits**.
  - Documented caller contract: upon receiving `outbox_status = 'failed'`, the caller **must immediately commit** to finalize dead-letter state.
  - Provided comprehensive sequence timelines for: Normal Claim, Dead-Letter Persistence, Caller Crash (rollback), and Uncertain Commit (network partition recovery).

---

### 2.4 C18 — Complete Approval-to-Execution Binding & In-Database Digest Recomputation
- **Previous State (V3.4.4):** Checked column equality between `approvals.tool_arguments_digest` and `outbox.payload_snapshot ->> 'tool_arguments_digest'`.
- **Defect Identified:** Column-to-column equality does not verify that the stored digest matches the actual payload arguments being executed.
- **V3.4.5 Resolution:**
  - Formulated authoritative 12-field binding matrix.
  - Added dynamic in-database SHA-256 digest recomputation from `payload_snapshot -> 'tool_arguments'`.
  - Defined global row-lock acquisition order: `approval_outbox` $\to$ `approvals` $\to$ `approval_results` to guarantee deadlock-free concurrency.

---

### 2.5 C19 — Database, Worker, and External-Side-Effect Fencing
- **Previous State (V3.4.4):** Described `SIGTERM`/`SIGKILL` as worker fencing.
- **Defect Identified:** Process termination is local and cannot prevent in-flight network requests from reaching external providers.
- **V3.4.5 Resolution:**
  - Disentangled the three fencing domains: Database (engine-level), Worker (local process termination limitation acknowledged), and External (provider-dependent).
  - Established Provider Capability Classification:
    - **Class A:** Native idempotency key + status API $\to$ query before retry.
    - **Class B:** Native idempotency key, no status API $\to$ replay stable key.
    - **Class C:** Non-idempotent $\to$ 0 automatic retries, halt and flag for manual reconciliation.
  - Verified $K_{\text{ext}}$ invariant excludes attempt and generation.

---

### 2.6 C20 — Durable Deduplication and Ephemeral Recovery
- **Previous State (V3.4.4):** Mentioned RocksDB worker storage, implying local disk persistence is required.
- **Defect Identified:** Kubernetes worker pods are often stateless and ephemeral.
- **V3.4.5 Resolution:**
  - Removed reliance on local persistent disk.
  - Specified recovery flow for stateless/ephemeral worker restarts via outbox lease expiration and re-claim under Generation $N+1$.
  - Mapped out-of-band result recovery for Class A/B providers using stable $K_{\text{ext}}$.
  - Disclosed that database result uniqueness does not guarantee that external side-effects executed only once.

---

## 3. Deliverables Status & Boundaries

| Deliverable Path | Purpose | Status |
| :--- | :--- | :--- |
| `docs/PHASE_2_5_V3_4_5_ARCHITECTURE.md` | Authoritative normative specification for V3.4.5 Dispatcher Architecture. | COMPLETE |
| `docs/PHASE_2_5_V3_4_5_CHANGELOG.md` | Detailed chronological diffs and finding resolutions from V3.4.4 to V3.4.5. | COMPLETE |
| `docs/PHASE_2_5_V3_4_5_FINDING_TRACEABILITY.md` | Comprehensive finding traceability matrix mapping C15–C20 and ATT-01 to ATT-18. | COMPLETE |
| `docs/PHASE_2_5_V3_4_5_VERIFICATION_REPORT.md` | Verification report documenting test audits, unexecuted DB status, and PG test plan. | COMPLETE |

---

## 4. Unchanged Baselines & Strict Scope Adherence
- **Baseline Freeze:** Alembic migration head `881bcb83d7fa` remains untouched.
- **Codebase Freeze:** `0` files modified under `app/`.
- **Database Freeze:** `0` live DDL/DML statements executed.
- **Test Freeze:** `0` test files modified in `tests/` or `scratch/`.
- **Progression Gate:** Status remains **`HOLD — NOT APPROVED`**. Track 2 and Track 3 remain strictly blocked.

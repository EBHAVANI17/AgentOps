# AgentOps Phase 2.5 — V3.4.5 to V3.4.6 Changelog
## Chronological Record of Targeted Security & Integrity Corrections

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Chronological Changelog of Targeted Security Corrections from V3.4.5 to V3.4.6  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Overview & Remediation Motivation

The V3.4.6 release comprehensively resolves all twelve critical and high-severity findings (`C21`–`C32`) identified during the independent security audit of V3.4.5.

### Key Remediation Highlights:
1. **Resolved RFC 8785 JCS Database Digest Incompatibility (`C21`):**  
   Eliminated the false claim that PostgreSQL `jsonb::text` satisfies RFC 8785 JCS canonicalization. Formulated the Dual-Boundary Architecture: the Gateway generates canonical UTF-8 bytes ($B_{\text{args}}$) using audited JCS serializers and stores them in `canonical_tool_arguments_utf8`. The database computes SHA-256 over those exact canonical UTF-8 bytes.
2. **Implemented True Dynamic Execution-Binding Recomputation (`C22`):**  
   Replaced stored-column comparisons with dynamic in-database reconstruction of the canonical 9-key execution binding object ($O_{\text{bind}}$), computing its SHA-256 digest on the fly and asserting strict equality with `v_approval.execution_binding_digest`.
3. **Guaranteed Fail-Closed Cast & Exception Protection (`C23`):**  
   Introduced defensive pre-cast regex validation for UUIDs, SHA-256 hex digests, mandatory keys, and JSONB types. Malformed payloads transition to `status = 'failed'` with committed dead-letter records, completely avoiding unhandled PL/pgSQL transaction aborts.
4. **Enforced Authoritative Worker Authorization & Multi-Tenant Binding (`C24`, `C25`):**  
   Integrated `claim_approval_for_dispatch` with `public.system_actors`. Asserts under row lock that `assigned_worker_id` belongs to an active, registered worker authorized for the tenant and the specific tool. Completed the 12-field binding matrix.
5. **Universal Deadlock-Free Lock Hierarchy (`C26`):**  
   Defined the complete lock protocol across all system transactions (claim, revocation, cancellation, expiration, result ingestion, and recovery), enforcing strict ascending order: `approval_outbox` (1) $\to$ `approvals` (2) $\to$ `approval_results` (3).
6. **Unambiguous Length-Prefixed Idempotency Key & Provider Rules (`C27`, `C28`):**  
   Redefined $K_{\text{ext}}$ with 4-byte big-endian length prefixing bound to the immutable arguments digest. Documented provider capability classes (Class A, B, C), retention limits (24h), and payload mismatch rules, removing all universal exactly-once claims.
7. **Disentangled Stateless Worker Deduplication (`C29`):**  
   Separated transport deduplication (`jti`), in-flight worker process tracking, database result uniqueness, and external provider caching. Defined crash recovery for stateless Kubernetes pods without persistent volumes.
8. **Active Session Termination on Revocation (`C30`):**  
   Specified that `ALTER ROLE ... NOLOGIN` must be accompanied by `pg_terminate_backend` and PgBouncer pool eviction to actively terminate established connections.
9. **Hardened Local Envoy-to-PostgreSQL Trust Boundary (`C31`):**  
   Specified local UNIX domain socket isolation (`0770` permissions, group `envoy_access`), PostgreSQL `peer` authentication, and disabled TCP listeners (`listen_addresses = ''`).
10. **Provider-Aware Outbox State Machine (`C32`):**  
    Updated outbox state machine and claim SQL: expired Class C operations are blocked from automated re-claim and transition to `ambiguous_requires_manual_reconciliation`.

---

## 2. Detailed Changelog by Finding ID

### 2.1 C21 — Canonical Argument Digest Recomputation
- **Previous State (V3.4.5):** Proposed SQL computed `digest((v_outbox.payload_snapshot -> 'tool_arguments')::text, 'sha256')`, which hashes PostgreSQL JSONB serialization rather than RFC 8785 JCS bytes.
- **Defect Identified:** JSONB serialization differs from RFC 8785 for floating-point numbers, negative zero, and Astral Unicode sorting.
- **V3.4.6 Resolution:**
  - Specified Dual-Boundary Architecture: Gateway JCS serializer produces canonical UTF-8 bytes and stores them as `canonical_tool_arguments_utf8` in `payload_snapshot`.
  - Database stored procedure computes SHA-256 directly over `convert_to(payload_snapshot ->> 'canonical_tool_arguments_utf8', 'UTF8')`.
  - Stored procedure verifies that computed hash matches `approvals.tool_arguments_digest`.
  - Worker parses and validates arguments directly from `canonical_tool_arguments_utf8`.

---

### 2.2 C22 — Dynamic Execution-Binding Digest Recomputation
- **Previous State (V3.4.5):** Procedure merely compared `v_approval.execution_binding_digest` with `v_outbox.payload_snapshot ->> 'execution_binding_digest'`.
- **Defect Identified:** Stored-column comparison does not verify that the binding digest actually matches the underlying execution context.
- **V3.4.6 Resolution:**
  - Defined authoritative 9-attribute canonical binding object ($O_{\text{bind}}$).
  - In `claim_approval_for_dispatch`, dynamically reconstructed the canonical RFC 8785 JSON text from authoritative row fields.
  - Computed `encode(digest(convert_to(v_reconstructed_binding_text, 'UTF8'), 'sha256'), 'hex')`.
  - Asserted computed digest matches `v_approval.execution_binding_digest`.

---

### 2.3 C23 — Fail-Closed Payload Validation & Cast Protection
- **Previous State (V3.4.5):** Procedure executed direct casts (e.g., `(payload_snapshot ->> 'action_id')::uuid`) without pre-validation.
- **Defect Identified:** Malformed UUID strings or unexpected JSON types trigger unhandled PL/pgSQL exceptions, rolling back the transaction and preventing durable dead-letter recording.
- **V3.4.6 Resolution:**
  - Added pre-cast structural and format guards.
  - Verified `jsonb_typeof(payload_snapshot) == 'object'`.
  - Verified mandatory key presence.
  - Verified UUID formats via regex: `^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`.
  - Verified SHA-256 digest formats via regex: `^[0-9a-f]{64}$`.
  - If any check fails, procedure sets `v_tamper_reason`, updates outbox to `'failed'`, and returns cleanly without raising an unhandled exception.

---

### 2.4 C24 & C25 — Authoritative Worker Assignment & Full Relational Binding
- **Previous State (V3.4.5):** Checked only `assigned_worker_id IS NOT NULL` without validating that the worker exists or is authorized.
- **Defect Identified:** Any non-empty string was accepted, allowing cross-tenant or unauthorized worker execution.
- **V3.4.6 Resolution:**
  - Added query against `public.system_actors` under row lock (`FOR SHARE`).
  - Asserted worker exists, is active, belongs to `v_approval.tenant_id`, and has `v_approval.tool_identifier` in `assigned_tools`.
  - Formulated comprehensive 12-field matrix distinguishing approval-time immutable fields from dispatch-time lease fields.

---

### 2.5 C26 — Complete Universal Deadlock-Free Lock Hierarchy
- **Previous State (V3.4.5):** Stated lock order without providing transaction inventories or lock modes for revocation and result ingestion.
- **Defect Identified:** Without enforcing the lock order across all database transactions, deadlocks could occur during concurrent claims and revocations.
- **V3.4.6 Resolution:**
  - Documented strict global lock hierarchy: `approval_outbox` (1) $\to$ `approvals` (2) $\to$ `approval_results` (3).
  - Formulated complete transaction inventory covering Dispatch Claim, Revocation, Expiration, Result Ingestion, and Lease Recovery.
  - Mandated that revocation transactions MUST acquire outbox row locks *before* approval row locks.

---

### 2.6 C27 & C28 — Length-Prefixed Idempotency Key & Provider Capabilities
- **Previous State (V3.4.5):** $K_{\text{ext}}$ used raw string concatenation and omitted the payload digest.
- **Defect Identified:** Variable-length strings without length prefixing risk delimiter collision; omitting the arguments digest weakens payload binding.
- **V3.4.6 Resolution:**
  - Redefined $K_{\text{ext}}$ with 4-byte big-endian length prefixing bound to `tool_arguments_digest`.
  - Documented Provider Capability Classes (Class A, B, C) with retention limits, concurrent duplicate rules, and payload conflict behavior.
  - Removed all claims of universal exactly-once execution.

---

### 2.7 C29 — Stateless Worker Deduplication & Crash Recovery
- **Previous State (V3.4.5):** Claimed in-flight process deduplication on stateless workers.
- **Defect Identified:** Replacement stateless workers cannot inspect a previous worker's memory.
- **V3.4.6 Resolution:**
  - Disentangled four deduplication layers: Transport (`jti`), Local Process Map, Database Unique Index, and Provider Idempotency Cache.
  - Specified recovery flow for stateless/ephemeral workers via lease expiration and re-claim under Generation $N+1$.

---

### 2.8 C30 — Active Session Termination on Revocation
- **Previous State (V3.4.5):** Stated that `ALTER ROLE ... NOLOGIN` terminates access.
- **Defect Identified:** `NOLOGIN` prevents new logins but leaves existing open sessions active.
- **V3.4.6 Resolution:**
  - Added execution of `pg_terminate_backend(pid)` against all active sessions for `agentops_dispatcher`.
  - Added administrative `PAUSE` and `KILL` commands for PgBouncer connection pool eviction.

---

### 2.9 C31 — Hardened Envoy-to-PostgreSQL Trust Boundary
- **Previous State (V3.4.5):** Mentioned UNIX socket or loopback without detailing OS permissions or authentication methods.
- **Defect Identified:** Untrusted local processes could connect to an unauthenticated socket.
- **V3.4.6 Resolution:**
  - Specified dedicated UNIX domain socket (`0770` permissions, group `envoy_access`).
  - Configured PostgreSQL `peer` authentication mapping OS user `envoy-service-account` to `agentops_dispatcher`.
  - Disabled all TCP listeners (`listen_addresses = ''`).

---

### 2.10 C32 — Provider-Aware Outbox State Machine & Reclamation
- **Previous State (V3.4.5):** The claim procedure automatically reclaimed any expired claimed/dispatched record.
- **Defect Identified:** Reclaiming Class C operations contradicts the rule prohibiting retries on non-idempotent providers.
- **V3.4.6 Resolution:**
  - Updated outbox claim query: automatic lease reclamation is restricted to `provider_capability_class IN ('class_a', 'class_b')`.
  - Expired Class C operations permanently transition to `ambiguous_requires_manual_reconciliation`.

---

## 3. Deliverables Status & Boundaries

| Deliverable Path | Purpose | Status |
| :--- | :--- | :--- |
| `docs/PHASE_2_5_V3_4_6_ARCHITECTURE.md` | Authoritative normative specification for V3.4.6 Dispatcher Architecture. | COMPLETE |
| `docs/PHASE_2_5_V3_4_6_CHANGELOG.md` | Detailed chronological diffs and finding resolutions from V3.4.5 to V3.4.6. | COMPLETE |
| `docs/PHASE_2_5_V3_4_6_FINDING_TRACEABILITY.md` | Comprehensive finding traceability matrix mapping C21–C32 and ATT-01 to ATT-18. | COMPLETE |
| `docs/PHASE_2_5_V3_4_6_VERIFICATION_REPORT.md` | Verification report documenting test audits, unexecuted DB status, and PG test plan. | COMPLETE |

---

## 4. Unchanged Baselines & Strict Scope Adherence
- **Baseline Freeze:** Alembic migration head `881bcb83d7fa` remains untouched.
- **Codebase Freeze:** `0` files modified under `app/`.
- **Database Freeze:** `0` live DDL/DML statements executed.
- **Test Freeze:** `0` test files modified in `tests/` or `scratch/`.
- **Progression Gate:** Status remains **`HOLD — NOT APPROVED`**. Track 2 and Track 3 remain strictly blocked.

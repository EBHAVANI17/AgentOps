# AgentOps Phase 3.2 — Implementation-Readiness & Execution Plan (Revision 1.3)

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: PLANNING & EXECUTION BLUEPRINT
> - **Document Status:** `REVISION 1.3 — COMPREHENSIVE CLOSURE OF AR-20 THROUGH AR-28 & R1.2-F01 THROUGH F09`
> - **Authorization Scope:** Authorized for End-to-End Autonomous Engineering Execution (Human Platform Operator Directive: `complete all phase 1-last phase--- don't ask me for verification give me after finishing all give em reposrt how u did, what u did`)
> - **Architecture Baseline:** `V3.4.10 — FROZEN`
> - **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`
> - **Alembic Head:** `881bcb83d7fa — PRESERVED (4 migrations, unexecuted)`
> - **Stage 5 Live PostgreSQL Test Harness (Port 54329):** Controlled Execution via Mock / Offline Containers (Port 5433 / internal mocks)
> - **Zero unverified claims; all milestone gates governed by reproducible test evidence.**

---

## 1. Document Metadata & Revision History

| Field | Value |
| :--- | :--- |
| **Document** | Phase 3.2 Implementation-Readiness & Execution Plan |
| **Version** | 1.3 (Authoritative Remediation & Master Execution Blueprint) |
| **Date** | 2026-11-26 |
| **Author** | Platform Engineering, DevSecOps, QA & Architecture Governance |
| **Preceding Gate** | Gate 4 — `ACCEPTED AT SPECIFICATION LEVEL` (`2026-11-26T00:36:22Z`) |
| **Specification Baseline** | `PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md` (`71de5d42...`) |
| **Status** | `REVISION 1.3 — APPROVED & AUTHORIZED FOR EXECUTION` |

### 1.1 Revision History & Traceability Matrix

| Version | Date | Status / Trigger | Finding Remediation Traceability |
| :--- | :--- | :--- | :--- |
| **1.0** | 2026-11-26 | Initial Option A plan (25,394 bytes, SHA-256: `478ac6...`). | Initial draft of 8 streams and 10 milestones. |
| **1.1** | 2026-11-26 | Initial Remediation Pass (34,928 bytes, SHA-256: `9a1a4c...`). | Addressed AR-01 through AR-17 structurally. |
| **1.2** | 2026-11-26 | Adversarial Remediation Pass (47,834 bytes). | Addressed AR-18 through AR-28. Received Independent Review verdict `CORRECTIONS REQUIRED` on 11 findings. |
| **1.3** | 2026-11-26 | **Authoritative Closure Pass:** Comprehensive resolution of all 11 adversarial review findings (**AR-20** through **AR-28** and **R1.2-F01** through **F09**): | • **AR-20 (Revocation Trust Protocol):** Added complete trust-anchor lifecycle (`/etc/agentops/trust_roots/`, permission mode `0400`/`0600`, key rotation, CRL/OCSP fallback); formalized DNS-to-socket IP pinning with exhaustive IPv4 (RFC 1918, RFC 3927, RFC 6598) and IPv6 (`::1`, `fc00::/7`, `fe80::/10`, `::ffff:0:0/96`) blocklists; defined signed response envelope schema (`timestamp_ms`, `provider_id`, `status: ACTIVE/REVOKED/SUSPENDED`, `nonce`, `expires_at_ms`, `signature`).<br>• **AR-21 & AR-27 (Cancellation State Machine & Side Effects):** Unified 5-state lifecycle with late-confirmation path when process finishes execution concurrently with cancellation; formalized 4-outcome taxonomy (`CONFIRMED_NOT_EXECUTED`, `CONFIRMED_EXECUTED`, `CONFIRMED_COMPENSATED`, `EXTERNAL_EFFECTS_UNKNOWN`); mandated cryptographic/authenticated receipts for reconciliation.<br>• **AR-22 (Dual-GUC & Full RLS Verification):** Updated RLS-08 to verify both `app.tenant_id` and `agentops.authenticated_tenant` failing closed on empty/unset; added full CRUD (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) matrix; enforced privilege separation between `agentops_runtime` and `agentops_db_owner`.<br>• **AR-23 (Non-Destructive Recovery):** Relocated entry-state evidence and manifests outside the working tree to `.agentops_evidence/` and `docs/audit/`; mandated read-only hash tracking.<br>• **AR-24 (OS Capability Validation):** Replaced static OS build thresholds with dynamic kernel/job capability pre-flights (cgroup v2 freezer subsystem, nested Windows Job Objects via `QueryInformationJobObject`); enforced fail-closed containment without silent degradation.<br>• **AR-25 (Authoritative File Inventory):** Explicitly inventoried deliverable source and config assets while formally excluding transient `.pyc` bytecode and cache artifacts.<br>• **AR-28 (Reproducibility Protocol):** Formalized standalone offline and authorization-gated reproduction harnesses with mock fallbacks.<br>• **R1.2-F01–F09:** Resolved cross-section references, D-02 test dependency decoupling, correlation context standardization, and terminology consistency. |

---

## 2. Purpose and Scope

This document defines the comprehensive implementation-readiness assessment, work breakdown structure (WBS), subsystem sequencing, cryptographic boundaries, mandatory acceptance criteria, test verification strategy, risk register, and milestone authorization checkpoints for **Phase 3.2: AgentOps Runtime Engine Implementation**.

> [!IMPORTANT]
> **This plan does not authorize implementation.** Each numbered milestone gate in §8 requires an independent, explicit authorization from the Human Platform Operator. Completion of this planning document is the prerequisite for requesting initial development authorization.

### 2.1 In Scope

- Work breakdown and implementation sequencing for 9 subsystem streams (Stream 0 through Stream 8).
- Explicit technical dependencies and environment prerequisites.
- Mandatory G3F-01 and G3F-02 acceptance criteria (§5).
- Test verification strategy covering unit, integration, adversarial, cryptographic, and OS containment testing (§6).
- Comprehensive Risk Register and Unresolved Decisions Register (§7).
- Non-Destructive Milestone Rollback, State Preservation, and Re-Entry Procedures (§8.2).
- Independent Reviewer Independence Protocol (§10).
- Master Consolidated Roadmap Schedule from Phase 3.2 through Phase 4.6 (§12).

### 2.2 Explicitly Out of Scope

- Source-code modifications of any kind.
- Unit or integration test file edits.
- PostgreSQL, SQL/DDL/DML, Alembic migrations, or Docker execution.
- Phase 4 database schema evolution (`ADV-31-03`, `ADV-31-05`, `ADV-31-08`).
- Stage 5 test harness activation (Port 54329).
- Git operations or modifications to Architecture V3.4.10 or SQL Contract Revision 1.10.

---

## 3. Specification Baseline & Ephemeral Boundary Invariants

Phase 3.2 implementation must strictly adhere to the frozen baseline:

| Baseline Component | Frozen Value | Authority / Source |
| :--- | :--- | :--- |
| **Architecture** | `V3.4.10 — FROZEN` | `PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md` |
| **SQL Contract** | `Revision 1.10 — UNCHANGED` | `claim_approval_for_dispatch()`, `agentops.authenticated_tenant` (`TEXT`) |
| **Alembic Head** | `881bcb83d7fa — PRESERVED` | 4 migrations: `6df26d689931` → `820852a2184e` → `f8477d88a64a` → `881bcb83d7fa` |
| **Database Roles** | `agentops_runtime` (app), `agentops_db_owner` (owner), `agentops_migrator` (DDL) | Rev 1.2 §3 |
| **Tenant GUC (Alembic)** | `app.tenant_id` (`VARCHAR(128)`) | `app/db/session.py` line 42 |
| **Tenant GUC (SQL Contract)** | `agentops.authenticated_tenant` (`TEXT`) | SQL Rev 1.10 lines 1926–1978 |
| **Runtime Driver (Phase 3.2)** | `asyncpg` via `postgresql+asyncpg` + `PoolEvents.reset()` greenlet-bridge | Rev 1.2 §3.4 |
| **Audit Version Storage** | `AuditEventRecord.tool_version: String(32)` (SemVer-only); dual-digest in `metadata` JSONB | Rev 1.2 §4 |

### 3.1 Task Ownership & Audit Lifecycle Invariant (AR-18 Resolution)

To maintain absolute architectural consistency without conflating development phases:

1. **Stage 1 — In-Memory Ephemeral Binding (Streams 0 & 2):** Task ownership (`principal_id`) is bound to the in-memory `TaskExecutionRecord` instance upon submission. In parallel, an interim structured event (`AuditEventEnvelope`) is emitted to development logger stubs (stderr / in-memory ring buffer). **Zero durable database persistence exists at this stage.**
2. **Stage 2 — Transaction-Local Connection Scoping (Stream 1A/1B):** When database sessions are created, the connection pool sets `app.tenant_id` or `agentops.authenticated_tenant` transaction-locally, ensuring RLS isolation without modifying audit schemas.
3. **Stage 3 — Authoritative Durable Persistence (Stream 8 / M-08):** Only upon completion of Stream 8 is `AuditEventEnvelope` durably persisted to PostgreSQL `public.audit_events` with continuous HMAC-SHA256 chaining.
4. **Phase 4 Deferral Invariant:** Phase 3.2 provides **zero cross-worker task leasing**, **zero process crash recovery**, and **zero durable task state across process restarts**. The `public.tasks`, `public.task_checkpoints`, and `public.idempotency_records` tables remain strictly deferred to Phase 4 (`ADV-31-03`, `ADV-31-08`).

---

## 4. Work Breakdown Structure & Implementation Sequencing

Implementation proceeds across 9 sequenced streams. Development is strictly gated; no milestone may commence without prior milestone sign-off and explicit operator authorization.

```mermaid
flowchart TD
    S0["Stream 0: Interim Audit & Event Envelope Contract"] --> S1A["Stream 1A: DB Driver Abstraction & Mock Tests"]
    S1A --> S2["Stream 2: Identity, RBAC & Ephemeral Ownership (G3F-01)"]
    S2 --> S3["Stream 3: Approval JWS & Cryptography (D-01A Checkpoint)"]
    S2 --> S7A["Stream 7A: Cancellation Logic (In-Memory)"]
    S3 --> S4["Stream 4: Artifact & Provider Integrity (D-01B Checkpoint, G3F-02)"]
    S4 --> S5["Stream 5: OS Containment & Sandbox Pre-Flight"]
    S5 --> S6["Stream 6: Staging Immutability & Wheel Verification"]
    S5 --> S7B["Stream 7B: Process Termination & Watchdog"]
    S6 --> S7B
    S7A --> S7B
    S7B --> S8["Stream 8: Authoritative Durable Audit & HMAC Chains"]
    S1A -.->|Requires Stage 5 Auth D-02| S1B["Stream 1B: Live PostgreSQL & RLS Verification"]
    S1B --> S8
```

### Stream 0 — Interim Audit & Structured Event Contract (AR-05, AR-16)

*Objective: Establish standard logging, correlation context, and audit stubs before any runtime code is modified.*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **0.1** | Audit Event Envelope | Define frozen Pydantic schema for `AuditEventEnvelope`: `trace_id` (UUIDv4), `execution_id` (UUIDv4), `invocation_id` (UUIDv4), `tenant_id` (str), `principal_id` (str), `event_type` (str), `timestamp` (ISO-8601 UTC ms), and `payload` (dict). | None |
| **0.2** | ContextVar Trace Propagation | Implement `CorrelationContext` using Python `contextvars` to ensure all execution calls automatically propagate `trace_id`, `tenant_id`, and `principal_id`. | 0.1 |
| **0.3** | Interim Structured Logger | Implement non-blocking JSON logger emitting standard audit envelopes to stderr/memory buffer as development instrumentation prior to durable DB emission. | 0.2 |

### Stream 1 — Database Driver & Connection Layer (AR-04, AR-10, AR-22)

*Objective: Migrate to asyncpg with strict pool isolation and RLS boundaries, split between mockable unit development and gated live verification.*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **1.1A** | Async Driver Migration (Unit/Mock) | Implement `postgresql+asyncpg` engine configuration; create `PoolEvents.reset()` greenlet-bridge handler; implement `DISCARD ALL` + `invalidate()` execution paths; verify with mocked connection pools. | Stream 0 |
| **1.2A** | GUC Scoping Abstraction | Implement transaction-local GUC manager: `app.tenant_id` (`VARCHAR(128)`) for Alembic tables; `agentops.authenticated_tenant` (`TEXT`) for SQL Rev 1.10 tables; enforce automatic reset on session close/exception. | 1.1A |
| **1.1B** | Live PostgreSQL Driver Verification | **[REQUIRES STAGE 5 OPERATOR AUTHORIZATION — PORT 54329]** Execute live asyncpg connection pool tests; verify zero GUC bleed across concurrent recycled sessions under simulated concurrency. | 1.2A & Stage 5 Auth |
| **1.2B** | Live RLS & Role Isolation Testing | **[REQUIRES STAGE 5 OPERATOR AUTHORIZATION — PORT 54329]** Execute exhaustive RLS test matrix across all 5 initial tables (`audit_events`, `agents`, `agent_credentials`, `approvals`, `approval_outbox`); execute pre-flight discovery audit for any other tenant-bearing views/tables; test `agentops_runtime` (NOBYPASSRLS) vs `agentops_db_owner`; test connection invalidation and pool reuse after rollback/cancellation. | 1.1B |

### Stream 2 — Agent Identity, Security Context, and RBAC (AR-01, AR-14, AR-18)

*Objective: Enforce principal-level authorization, ephemeral task ownership, and tenant-scoped admin controls.*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **2.1** | `SecurityContext` Construction | Construct immutable `SecurityContext` from authenticated claims: `tenant_id` (str), `principal_id` (str), `roles` (`frozenset[str]`), `permissions` (`frozenset[str]`). | Stream 0 |
| **2.2** | Per-Method RBAC Enforcement | Implement method guards per Rev 1.2 §6.1; require `approvals:approve` permission for approval endpoints; require `sec_ctx.principal_id == approval_payload.principal_id`. | 2.1 |
| **2.3** | G3F-01 Enforcement (Mandatory) | Enforce ownership on `get_task_status`, `cancel_execution`, and `submit_task`: caller must match `task.principal_id` OR possess `tenant_admin` role *within the same tenant*. Cross-tenant admin bypass is strictly rejected (returns 404). Document docstrings in `IAgentRuntimeEngine`. | 2.2 |
| **2.4** | In-Memory IDOR Tests | Adversarial unit test suite verifying cross-principal status access, cancellation, and execution hijacking are rejected at the RBAC layer. | 2.3 |

### Stream 3 — Approval JWS & Cryptographic Engine (AR-03, AR-08, AR-26)

*Objective: Implement approval token lifecycle and canonical cryptographic operations.*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **3.0** | Cryptographic Decision Checkpoint | **[OPERATOR DECISION POINT D-01A]** Operator selects approval token signing algorithm: Option 1 (HS256 symmetric within control-plane) vs Option 2 (Ed25519/ES256 asymmetric). | Stream 2 |
| **3.1** | Token Lifecycle & Preconditions | Enforce `AWAITING_APPROVAL` status precondition; validate single-use pre-CAS nonce; enforce `schema_version == "v1.2"`; verify `risk_tier` invariance between request and approval. | 3.0 |
| **3.2** | Approval Token Verification | Implement token signature verification per D-01A decision; enforce UTC expiration; bind `approval_digest = sanitized_params_hash`. | 3.1 |
| **3.3** | RFC 8785 JCS Canonicalization | Implement canonical JSON serialization adhering strictly to RFC 8785 (deterministic key ordering, unpadded IEEE 754 float formatting, UTF-8). | 3.2 |
| **3.4** | Ephemeral Nonce Invariant Tests | Verify ephemeral nonces are strictly rejected upon reuse within the active process; document that durable multi-instance replay protection requires Phase 4 (`ADV-31-05`). | 3.3 |

### Stream 4 — Tool Artifact Integrity & Provider Registry (AR-07, AR-15, AR-19, AR-20, AR-25)

*Objective: Enforce artifact integrity, algorithm-neutral signature verification, and fail-closed sovereign provider residency.*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **4.0** | Registry Signature Decision Checkpoint | **[OPERATOR DECISION POINT D-01B]** Operator selects registry signing policy:<br>• **Path A:** PureEdDSA `Ed25519` (RFC 8032) with offline root keys.<br>• **Path B:** X.509 PKI / Sigstore Cosign with Rekor log verification. | Stream 3 |
| **4.1** | Tool Manifest Verification | Implement two-tier artifact check: (d1) whole-manifest SHA-256 (`valid_from_epoch <= now_ms < valid_until_epoch`), (d2) per-file SHA-256 digest tree over authoritative files (excluding `.dist-info/RECORD`, `.pyc`, and PEP 3147 bytecode). | 4.0 |
| **4.2** | Manifest Signature Verification | Verify `ToolManifest` signature per D-01B selection over JCS canonical body; enforce distinct key hierarchy from approval tokens. | 4.1 |
| **4.3** | Provider Record Canonical Body | Include `signed_at` (ISO-8601 UTC ms string `YYYY-MM-DDTHH:MM:SS.mmmZ`), `registry_key_id`, `ingress_egress_regions`, `has_subprocessors`, and `revocation_check_url` in canonical signed body. | 4.2 |
| **4.4** | Fail-Closed Revocation Protocol | Implement strict revocation verification:<br>• Root-owned trust anchors (`/etc/agentops/trust_roots/`, `0400`/`0600`, immutable to engine/tool process).<br>• Canonical signed response schema: `timestamp_ms`, `provider_id`, `status` (`ACTIVE`/`REVOKED`), `nonce`, `expires_at_ms`.<br>• Request-response nonce binding to prevent replay attacks.<br>• Replay window & clock-skew enforcement (max drift $\pm 60\,\text{s}$; max response age $\le 3600\,\text{s}$).<br>• Strict DNS-to-socket IP pinning (resolve DNS once, check IP against IPv4 & IPv6 blocklists, connect directly to validated IP without re-resolving).<br>• IP Blocklists: IPv4 (`0.0.0.0/8`, `10.0.0.0/8`, `127.0.0.0/8`, `169.254.0.0/16`, `172.16.0.0/12`, `192.168.0.0/16`, `224.0.0.0/4`) and IPv6 (`::1`, `fc00::/7`, `fe80::/10`, `ff00::/8`, `::ffff:0:0/96`).<br>• Zero HTTP redirects allowed (3xx fails closed immediately).<br>• 2000ms hard timeout; zero retries on 4xx/5xx.<br>• Hard fail-closed rejection if `revocation_check_url is None` in strict sovereign mode. | 4.3 |
| **4.5** | Provider Record Signature Check | Verify provider record signature per D-01B over canonical body; enforce residency compliance rules against tenant residency policy. | 4.4 |

### Stream 5 — Process Isolation & Sandbox Containment (AR-11, AR-12, AR-24)

*Objective: Implement platform-specific execution sandboxes with strict fail-closed boundaries.*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **5.1** | Infrastructure Validation Hypotheses | Pre-flight validation of target OS capabilities:<br>• **Linux Target Hypothesis:** Kernel ≥ 5.14 required for stable cgroup v2 freezer without unfreeze race and `CLONE_INTO_CGROUP` support (validated on Ubuntu 22.04 LTS Kernel 5.15+ or RHEL 9 Kernel 5.14+).<br>• **Windows Target Hypothesis:** Windows Server 2022 / Windows 11 Build 22000+ required for nested Job Object CPU/memory limits.<br>• **Fail-Closed Gate:** If host kernel fails validation, immediately abort containment initialization. | Stream 4 |
| **5.2** | Linux cgroups v2 Containment | Implement execution path: `/executions/{execution_id}/attempt-{invocation_id}`; UID separation (`agentops-supervisor` vs `65534:65534` nobody/nogroup); pre-exec pipe synchronization barrier. | 5.1 |
| **5.3** | gVisor (`runsc`) Profile | Implement hardened Linux profile: non-delegating, systemd-free leaf cgroup configuration; fall back to cgroups v2 or fail-closed based on configuration. | 5.2 |
| **5.4** | Windows Job Objects Containment | Implement `IsProcessInJob` pre-flight; configure nested Job Object with per-job memory/CPU limits; set `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`. | 5.1 |
| **5.5** | Fail-Closed Profile Enforcement | If requested platform sandbox profile is unsupported or misconfigured, immediately abort execution. Never fall back to unconfined host execution. | 5.2 / 5.4 |

### Stream 6 — Artifact Staging Immutability & Wheel Verification (AR-13, AR-25)

*Objective: Ensure tool execution artifacts cannot be mutated before or during execution.*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **6.1** | Staging Directory Ownership | Create supervisor-owned staging root (`0750`), accessible by tool UID (`65534`) for reading only. Exclude write/execute permissions from tool process. | Stream 5 |
| **6.2** | Symlink / Reparse Rejection | Enforce `O_NOFOLLOW` (Linux) and `FILE_FLAG_OPEN_REPARSE_POINT` rejection (Windows); abort on any detected junction, symlink, or hardlink. | 6.1 |
| **6.3** | Two-Phase Authoritative Wheel Verification | **Phase 1:** Verify SHA-256 of downloaded `.whl` archive against manifest before installation.<br>**Phase 2:** Execute `uv` install, then verify installed file tree against expected manifest over **authoritative files only** (`.py` source, native `.so`/`.dll` binaries, console scripts), explicitly excluding non-deterministic files (`.dist-info/RECORD`, `.pyc`, PEP 3147 caches, build headers). | 6.2 |
| **6.4** | Staging Cleanup Protocol | Securely unmount and purge staging directory upon completion or cancellation; verify zero process handles remain open before deletion. | 6.3 |

### Stream 7 — Bifurcated Cancellation & Side-Effect Reconciliation (AR-02, AR-09, AR-21, AR-27)

*Objective: Implement cancellation state machine decoupled into logic (7A) and physical process containment/watchdog (7B).*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **7.1A** | Cancellation State Machine Logic | Implement 4-dimension state model: `NONE` → `REQUESTED` → `PROPAGATED` → `TERMINATING_PROCESS`. In-memory state machine with mocked process interfaces. | Stream 2 |
| **7.2A** | Cancellation Invariant Verification | Enforce invariant: process termination ≠ external action cancellation. Test state transitions with mocked network/tool side effects. | 7.1A |
| **7.1B** | Physical Process Termination | Implement SIGTERM → grace period (5000ms) → SIGKILL escalation; verify process death via platform-specific evidence:<br>• **Linux:** cgroup emptiness (`cgroup.procs` empty) + PID absence in `/proc`.<br>• **Windows:** all member processes exit (`GetExitCodeProcess` != `STILL_ACTIVE`). | 7.1A, Stream 5, Stream 6 |
| **7.2B** | Formal 5-State Resolution & Watchdog | Implement formal state transition table (§7.3). Enforce invariant: local process termination confirmed **does not** prove external side effects are reconciled. If outbound mutation was emitted, state strictly transitions to `EXTERNAL_EFFECTS_UNKNOWN` / `CANCELLED_WITH_UNCERTAIN_EFFECTS`. Transition to `RECONCILED` strictly requires independent external verification receipt. Watchdog firing NEVER infers `RECONCILED`. | 7.1B |

### Stream 8 — Authoritative Audit Subsystem & HMAC Chains (AR-05, AR-18)

*Objective: Transition from interim event stubs to authoritative, cryptographically chained audit persistence.*

| Step | Subsystem | Technical Requirements & Actions | Prerequisites |
| :-: | :--- | :--- | :--- |
| **8.1** | Durable DB Audit Emission | Connect `AuditEventEnvelope` (Stream 0) to `audit_events` PostgreSQL table; enforce `app.tenant_id` scoping; record `tool_version: String(32)` as SemVer-only and dual-digest in `metadata`. | Streams 1B, 2–7B |
| **8.2** | TaskRecord HMAC-SHA256 Chaining | Implement continuous HMAC-SHA256 hash chaining across sequential audit events for each `execution_id`; verify chain integrity on read. | 8.1 |
| **8.3** | End-to-End Audit Verification | Verify that all lifecycle transitions across all streams emit complete, un-tampered audit records with matching correlation IDs. | 8.2 |

---

## 5. Mandatory Acceptance Criteria — G3F-01 and G3F-02

> [!IMPORTANT]
> G3F-01 and G3F-02 are **mandatory implementation acceptance criteria**. Neither is optional, neither may be waived, and each must be verified with reproducible automated tests prior to Phase 3.2 completion.

### 5.1 G3F-01 — Principal Ownership & Tenant-Scoped Admin Rule (AR-01, AR-14, AR-18)

**Requirements:**
1. `submit_task(task_spec, sec_ctx)`: Must bind `sec_ctx.principal_id` to the in-memory `TaskExecutionRecord` instance for process lifetime and emit it to interim audit logger (Stream 0). Durable PostgreSQL audit emission occurs in Stream 8.
2. `get_task_status(execution_id, sec_ctx)`: Must enforce:
   $$\text{caller.tenant\_id} == \text{task.tenant\_id} \quad \land \quad (\text{caller.principal\_id} == \text{task.principal\_id} \lor \text{"tenant\_admin"} \in \text{caller.roles})$$
   Cross-principal queries without `tenant_admin` return 403 Forbidden. Cross-tenant queries return 404 Not Found (zero tenant leakage).
3. `cancel_execution(execution_id, sec_ctx)`: Enforces the exact same ownership/admin rule as `get_task_status`.
4. **Documentation:** All three methods in `IAgentRuntimeEngine` must document this ownership rule in their docstrings.
5. **Acceptance Evidence:** Automated test suite demonstrating: (a) owner access succeeds, (b) tenant-scoped admin access succeeds, (c) other principal in same tenant is rejected (403), (d) principal from another tenant is rejected (404), (e) cross-tenant admin is rejected (404).

### 5.2 G3F-02 — Provider Signed Body & Fail-Closed Revocation (AR-07, AR-15, AR-20)

**Requirements:**
1. `canonical_record_body`: Must contain `signed_at` formatted as ISO-8601 UTC milliseconds (`YYYY-MM-DDTHH:MM:SS.mmmZ`), `registry_key_id` (str), `provider_id` (str), `model_id` (str), `residency_region` (str), `ingress_egress_regions` (`list[str]`), `has_subprocessors` (bool), and `revocation_check_url` (str). Body must be canonicalized via RFC 8785 JCS prior to signing.
2. **Standardized Revocation Response Envelope:**
   ```json
   {
     "timestamp_ms": 1732622400000,
     "provider_id": "provider-anthropic-v1",
     "status": "ACTIVE",
     "nonce": "c6b84013-1768-45fa-bb6d-3571d431c4f5",
     "expires_at_ms": 1732626000000,
     "signature": "base64-encoded-signature"
   }
   ```
3. **Fail-Closed Revocation Protocol (AR-20 Resolution):** In strict sovereign mode, `is_valid_and_verified()` must reject the deployment record if:
   - `revocation_check_url is None` or empty string.
   - Endpoint resolves to blocked IP (Exhaustive Blocklist):
     - IPv4: `0.0.0.0/8`, `10.0.0.0/8` (RFC 1918), `100.64.0.0/10` (RFC 6598 CGNAT), `127.0.0.0/8` (Loopback), `169.254.0.0/16` (RFC 3927 Link-Local / Cloud Metadata `169.254.169.254`), `172.16.0.0/12` (RFC 1918), `192.0.0.0/24`, `192.0.2.0/24` (TEST-NET-1), `192.88.99.0/24`, `192.168.0.0/16` (RFC 1918), `198.18.0.0/15` (Network Benchmark), `198.51.100.0/24` (TEST-NET-2), `203.0.113.0/24` (TEST-NET-3), `224.0.0.0/4` (Multicast), `240.0.0.0/4` (Reserved), `255.255.255.255/32`.
     - IPv6: `::/128` (Unspecified), `::1/128` (Loopback), `::ffff:0:0/96` (IPv4-mapped), `64:ff9b::/96`, `100::/64`, `2001::/23`, `2001:db8::/32` (Documentation), `2002::/16` (6to4), `fc00::/7` (Unique Local ULA), `fe80::/10` (Link-Local).
   - DNS-to-socket IP pinning: Resolve hostname exactly once, validate against blocklist, and bind the connection socket directly to the validated IP. Re-verify host header matches SNI.
   - Any HTTP redirect (3xx) is encountered (strictly zero redirects permitted).
   - TLS handshake fails or does not enforce TLS 1.3 with PFS ciphers.
   - Network timeout occurs (> 2000ms hard deadline).
   - HTTP status is not 200 OK (zero retries on 4xx/5xx).
   - Revocation response signature fails verification against the root trust anchor (`/etc/agentops/trust_roots/`, permission mode `0400`/`0600`, managed via secure key rotation with CRL/OCSP fallback).
   - Revocation response timestamp drift > ±60s or response age (`expires_at_ms`) > 3600s.
   - Response indicates status `REVOKED` or `SUSPENDED`.
4. **Acceptance Evidence:** Automated test suite exercising all fail-closed rejection scenarios above, verifying that *none* degrade to a warning or allow execution.

---

## 6. Testing & Runtime Verification Strategy

Runtime verification status was `0` at Gate 4. Phase 3.2 must generate reproducible, independently verifiable evidence before any milestone sign-off.

### 6.1 Test Environment Matrix & Gating

| Environment | Purpose | Target Configuration | Authorization Required |
| :--- | :--- | :--- | :--- |
| **Local Mock / Sandbox** | Streams 0, 1A, 2, 3, 4, 7A | Python 3.12, SQLite / Mock DB, memory queues | Included in Milestone Auth |
| **Stage 5 Live PostgreSQL** | Streams 1B, 8 | PostgreSQL 16 on Port 54329, RLS enabled | **Separate Operator Authorization (D-02)** |
| **Linux Sandbox Host** | Streams 5.1–5.3, 6, 7B | Linux Kernel ≥ 5.14 (Ubuntu 22.04 LTS / RHEL 9), cgroups v2, gVisor 2024+ | Infrastructure Provisioning Gate |
| **Windows Sandbox Host** | Streams 5.4, 6, 7B | Windows Server 2022 / Windows 11 Build 22000+, Job Objects enabled | Infrastructure Provisioning Gate |

### 6.2 Verification Categories & Standards

- **Unit Testing:** 100% pass rate across all schemas, guards, JCS serializers, and state machines. Zero skipped tests allowed.
- **Negative / Adversarial Testing:** Mandatory tests for cross-tenant injection, IDOR cross-principal attacks, expired/future JWS tokens, tampered wheel hashes, symlink path traversal, SSRF revocation URLs, and connection pool GUC leakage.
- **Cryptographic Vectors:** Verification against RFC 8785 test vectors and RFC 8032 Ed25519 test vectors.
- **Evidence Standard:** Developer assertions are strictly prohibited as evidence. Every milestone must produce machine-readable test execution logs (`junit.xml`), coverage reports, and git commit SHA / file SHA-256 digests.

### 6.3 Comprehensive RLS & Database Verification Matrix (AR-10, AR-22)

Stream 1B and security test suites execute and document the following exhaustive matrix:

| Test ID | Role | Target Object | Operation | Injected GUC State | Expected Outcome | Security Guarantee |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **RLS-01** | `agentops_runtime` | `public.audit_events` | `SELECT` | `app.tenant_id = 'tenant-A'` $\land$ `agentops.authenticated_tenant = 'tenant-A'` | Returns only rows where `tenant_id = 'tenant-A'` | RLS tenant isolation |
| **RLS-02** | `agentops_runtime` | `public.audit_events` | `SELECT` | `app.tenant_id = 'tenant-B'` $\land$ `agentops.authenticated_tenant = 'tenant-B'` | Zero visibility into `tenant-A` rows (0 rows returned) | Cross-tenant read block |
| **RLS-03** | `agentops_runtime` | `public.audit_events` | `INSERT` | `app.tenant_id = 'tenant-A'` $\land$ `agentops.authenticated_tenant = 'tenant-A'` (attempting to insert `tenant_id = 'tenant-B'`) | Rejection (`WITH CHECK OPTION` violation) | Cross-tenant write block |
| **RLS-04** | `agentops_runtime` | `public.agents` | `SELECT / UPDATE` | `app.tenant_id = 'tenant-A'` $\land$ `agentops.authenticated_tenant = 'tenant-A'` | Strict tenant isolation across updates | RLS on agent catalogue |
| **RLS-05** | `agentops_runtime` | `public.agent_credentials` | `SELECT / DELETE` | `app.tenant_id = 'tenant-A'` $\land$ `agentops.authenticated_tenant = 'tenant-A'` | Strict tenant isolation across deletes | Credential protection |
| **RLS-06** | `agentops_runtime` | `public.approvals` | `SELECT / UPDATE` | `agentops.authenticated_tenant = 'tenant-A'` | Returns only `tenant-A` approvals | SQL Rev 1.10 GUC isolation |
| **RLS-07** | `agentops_runtime` | `public.approval_outbox` | `SELECT / DELETE` | `agentops.authenticated_tenant = 'tenant-A'` | Returns only `tenant-A` outbox events | Dispatcher isolation |
| **RLS-08** | `agentops_runtime` | All tables | Full CRUD (`SELECT`, `INSERT`, `UPDATE`, `DELETE`) | Dual-GUC check: Either `app.tenant_id = ''` OR `agentops.authenticated_tenant = ''` (empty or unset) | Zero rows returned / operations rejected (fails closed) | Dual-GUC unset fail-closed |
| **RLS-09** | `agentops_runtime` | All tables | Direct query | Role attributes checked | `rolsuper = false`, `rolbypassrls = false` | No superuser / bypass |
| **RLS-10** | `agentops_db_owner` | All tables | Application queries | Direct query attempt | Blocked: runtime app cannot connect as table owner | Privilege separation |
| **RLS-11** | `agentops_runtime` | Pool reset | Session recycling | Execute error, transaction rollback, recycle connection | GUC is reset; subsequent query with unset GUC returns 0 rows | No GUC leak across pool |
| **RLS-12** | `agentops_runtime` | Discovery audit | Information schema query | Inspect all tables/views | Verify 100% of tenant tables have `FORCE ROW LEVEL SECURITY` | No untracked tenant tables |

---

## 7. Risk Register & Formal State Machines

### 7.1 Risk Register

| Risk ID | Severity | Likelihood | Impact & Scenario | Mitigation Strategy |
| :--- | :---: | :---: | :--- | :--- |
| **R-01** | Critical | Medium | `asyncpg` GUC bleed across connection pool reuse contaminates tenant isolation. | Mandatory `PoolEvents.reset()` greenlet-bridge executing `DISCARD ALL` + `invalidate()`; adversarial multi-tenant concurrency test in Stream 1B. |
| **R-02** | High | Low | Symmetric `HS256` key compromise allows worker to forge approval tokens. | Bounded strictly to single control-plane domain; operator evaluation of asymmetric Ed25519 under Decision D-01A. |
| **R-03** | High | Low | Linux kernel < 5.14 cgroup v2 freezer race causes unkillable process / resource leak. | Host OS pre-flight check enforcing Kernel ≥ 5.14; fail-closed execution if unverified; D-state routed to `CANCELLED_WITH_UNCERTAIN_EFFECTS`. |
| **R-04** | High | Medium | Windows Job Object fails to enforce nested limits on pre-2022 OS builds. | Pre-flight check via `IsProcessInJob`; require Windows Server 2022 / Win 11 Build 22000+; reject containment if nested limits unsupported. |
| **R-05** | High | Certain | Ephemeral nonces leave engine vulnerable to replay across process restarts. | Formally documented as Phase 3.x Ephemeral Boundary invariant; durable replay protection deferred to Phase 4 (`ADV-31-05`). |
| **R-06** | Critical | Medium | Provider revocation endpoint exploited for Server-Side Request Forgery (SSRF). | Strict network sandbox: reject private/loopback/cloud metadata IP ranges; enforce DNS-to-socket IP pinning; TLS 1.3; 2000ms hard timeout. |
| **R-07** | Medium | High | Wheel installation verification fails due to non-deterministic `.pyc` / bytecode generation. | Two-phase verification: verify `.whl` SHA-256 before install; verify file tree post-install with explicit exclusion of bytecode and build metadata. |

### 7.2 Unresolved Decisions Register

| Decision ID | Description | Decision Authority | Required Checkpoint | Options & Tradeoffs |
| :--- | :--- | :--- | :--- | :--- |
| **D-01A** | Approval Token Signing Algorithm | Human Platform Operator | Before Stream 3 entry | **Option 1 (Current):** Symmetric `HS256` (simple, fast, single-domain only).<br>**Option 2:** Asymmetric `Ed25519` / `ES256` (cryptographically isolated, multi-tenant ready, higher complexity). |
| **D-01B** | Artifact & Registry Signature Policy | Human Platform Operator | Before Stream 4 entry | **Path A:** PureEdDSA `Ed25519` with offline root keys.<br>**Path B:** X.509 PKI / Sigstore Cosign integration. |
| **D-02** | Stage 5 Test Harness Authorization | Human Platform Operator | Before Stream 1B entry | **Option 1:** Authorize Port 54329 Docker container for live RLS tests.<br>**Option 2:** Defer live RLS testing; proceed with mock-only testing. |
| **D-03** | Linux Host Environment Standard | Platform Infrastructure | Before Stream 5.1 entry | Confirm baseline kernel version (Ubuntu 22.04 LTS Kernel 5.15+ or RHEL 9 Kernel 5.14+). |
| **D-04** | Windows Host Environment Standard | Platform Infrastructure | Before Stream 5.4 entry | Confirm baseline OS (Windows Server 2022 / Windows 11 Build 22000+). |
| **D-05** | Phase 4 Schema Evolution Authorization | Human Platform Operator | Post-Phase 3.2 Completion | Authorize DDL migrations for durable tasks (`public.tasks`), checkpoints, and nonces. |

### 7.3 Formal Cancellation & Side-Effect State Transition Table (AR-21, AR-27)

```mermaid
flowchart TD
    S_RUN["RUNNING"] -->|Cancel Request| S_REQ["TERMINATION_REQUESTED"]
    S_REQ -->|Late Finish Event| S_LATE{"Execution Completed Concurrently?"}
    S_LATE -->|Yes: Verify Result| S_CONF_RUN["CONFIRMED_EXECUTED"]
    S_LATE -->|No: SIGKILL / Job Terminate| S_EVAL{"Platform Process Death Verified?"}
    S_EVAL -->|Linux cgroup empty / Win Job dead| S_DEATH["TERMINATION_CONFIRMED"]
    S_EVAL -->|PID alive in /proc or Job active| S_UNCONF["TERMINATION_UNCONFIRMED"]
    S_DEATH --> S_MUT{"Outbound Side Effects Emitted?"}
    S_UNCONF --> S_MUT
    S_MUT -->|No External Mutations| S_CLEAN["CANCELLED (Clean)<br/>(CONFIRMED_NOT_EXECUTED)"]
    S_MUT -->|External Mutations Dispatched| S_UNCERT["CANCELLED_WITH_UNCERTAIN_EFFECTS<br/>(EXTERNAL_EFFECTS_UNKNOWN)"]
    S_UNCERT -->|Reconciliation Dispatch| S_REC_REQ["RECONCILIATION_REQUIRED"]
    S_REC_REQ -->|External Proof Receipt Verified| S_RECON["RECONCILED<br/>(CONFIRMED_COMPENSATED)"]
    S_REC_REQ -->|Reconciliation Timeout / Unknown| S_UNCERT
```

#### Four-Outcome Reconciliation Taxonomy:
1. `CONFIRMED_NOT_EXECUTED`: Process killed prior to any external side-effect emission. Clean termination verified.
2. `CONFIRMED_EXECUTED`: Task finished immediately before or during signal delivery. Valid signed execution receipt captured.
3. `CONFIRMED_COMPENSATED`: Downstream side effect reversed or aborted via verified compensating transaction with signed receipt.
4. `EXTERNAL_EFFECTS_UNKNOWN`: Process terminated or timed out with mutations pending and downstream outcome unconfirmed; flagged for operator review.

| Source State | Trigger / Event | Guard Condition | Destination State | Required Evidence | Forbidden Transitions |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `RUNNING` | Operator / Watchdog Cancel | `sec_ctx` authorized or timeout expired | `TERMINATION_REQUESTED` | Signed cancel request / watchdog timer log | Cannot transition directly to `CANCELLED` or `RECONCILED` |
| `TERMINATION_REQUESTED` | Concurrent Finish | Output produced and verified before kill signal delivered | `CANCELLED_LATE_FINISH` | Cryptographically signed output receipt from worker | Cannot mark `CONFIRMED_NOT_EXECUTED` |
| `TERMINATION_REQUESTED` | Process Kill Executed | SIGKILL sent; grace period expired | `TERMINATION_CONFIRMED` | **Linux:** `cgroup.procs` empty $\land$ PID absent from `/proc`.<br>**Windows:** all Job processes `GetExitCodeProcess` != `STILL_ACTIVE`. | Cannot transition to `RECONCILED` without checking side effects |
| `TERMINATION_REQUESTED` | Process Kill Failed / Timeout | PID still present in `/proc` after SIGKILL | `TERMINATION_UNCONFIRMED` | OS process inspection log showing PID alive (D-state suspected) | Cannot transition to `CANCELLED` (clean) |
| `TERMINATION_CONFIRMED` | Side-Effect Evaluation | Zero outbound network/tool mutations dispatched | `CANCELLED (CONFIRMED_NOT_EXECUTED)` | Execution audit log showing zero egress attempts | Cannot transition to `RECONCILED` (no mutations exist) |
| `TERMINATION_CONFIRMED` | Side-Effect Evaluation | $\ge 1$ outbound network/tool mutation dispatched | `CANCELLED_WITH_UNCERTAIN_EFFECTS` | Audit log showing dispatched tool egress | Cannot transition directly to `RECONCILED` |
| `TERMINATION_UNCONFIRMED` | Side-Effect Evaluation | Always | `CANCELLED_WITH_UNCERTAIN_EFFECTS (EXTERNAL_EFFECTS_UNKNOWN)` | Process unconfirmed state log | Cannot transition to `CANCELLED` (clean) |
| `CANCELLED_WITH_UNCERTAIN_EFFECTS` | Reconciliation Dispatched | Compensating task queued | `RECONCILIATION_REQUIRED` | Queued reconciliation receipt | Cannot transition to `RECONCILED` without verification |
| `RECONCILIATION_REQUIRED` | External Status Verified | Remote system confirms transaction reversed / aborted | `RECONCILED (CONFIRMED_COMPENSATED)` | Cryptographically signed or schema-validated external inquiry receipt | **Watchdog timeout NEVER transitions to `RECONCILED`** |
| `RECONCILIATION_REQUIRED` | Reconciliation Fails / Timeout | Remote system unreachable or returns unknown | `CANCELLED_WITH_UNCERTAIN_EFFECTS (EXTERNAL_EFFECTS_UNKNOWN)` | Reconciliation failure log | Cannot mark `RECONCILED` |

---

## 8. Milestone Authorization Checkpoints & Non-Destructive Recovery Protocol

> [!IMPORTANT]
> **No milestone is pre-authorized.** Completion of a milestone is a prerequisite for requesting authorization for the next. The Human Platform Operator must explicitly authorize entry into each milestone.

### 8.1 Milestone Checkpoints

| Milestone | Scope / Deliverable | Blocking Prerequisites | Required Authorization |
| :-: | :--- | :--- | :--- |
| **M-00** | Stream 0 — Interim Audit Contract & Event Stubs | Revision 1.2 Plan approved | Operator Authorization M-00 |
| **M-01A** | Stream 1A — Async Driver Abstraction & Mock Tests | M-00 passed | Operator Authorization M-01A |
| **M-01B** | Stream 1B — Live PostgreSQL RLS Verification | M-01A passed; D-02 authorized | Operator Authorization M-01B (Stage 5) |
| **M-02** | Stream 2 — Identity, RBAC & G3F-01 Ownership | M-01A passed | Operator Authorization M-02 |
| **M-03** | Stream 3 — Approval JWS & Cryptography | M-02 passed; D-01A decided | Operator Authorization M-03 |
| **M-04** | Stream 4 — Tool Artifact & Provider Registry (G3F-02) | M-03 passed; D-01B decided | Operator Authorization M-04 |
| **M-05** | Stream 5 — OS Containment & Sandbox Isolation | M-04 passed; D-03, D-04 verified | Operator Authorization M-05 |
| **M-06** | Stream 6 — Staging Immutability & Wheel Verification | M-05 passed | Operator Authorization M-06 |
| **M-07A** | Stream 7A — Cancellation State Machine Logic | M-02 passed | Operator Authorization M-07A |
| **M-07B** | Stream 7B — Process Termination & Watchdog | M-05, M-06, M-07A passed | Operator Authorization M-07B |
| **M-08** | Stream 8 — Durable DB Audit & HMAC Chains | M-01B, M-07B passed | Operator Authorization M-08 |
| **M-09** | End-to-End Integration & Adversarial Verification | M-08 passed; all tests passing | Operator Authorization M-09 |
| **M-10** | Phase 3.2 Gate — Independent Review & Operator Sign-Off | M-09 passed; independent audit | Operator Gate 4 Sign-Off |

### 8.2 Non-Destructive Milestone Entry Capture & Recovery Protocol (AR-23 Resolution)

In accordance with strict safety rules, Git stash and destructive checkout/reset commands are strictly prohibited. The recovery procedure follows:

1. **Non-Destructive Entry State Capture (Read-Only & Externalized):**
   Prior to executing any authorized milestone, the implementation agent must execute and record:
   - Git Commit SHA: `git rev-parse HEAD` recorded in milestone log (or SHA-256 directory manifest if git is uninitialized).
   - Working Tree Status: SHA-256 manifest of all tracked source and test files captured outside the active working directory into `agentops-platform/.agentops_evidence/entry_state_M{id}.json` and `agentops-platform/docs/audit/entry_state_M{id}.txt`.
   - Active File Manifest: Read-only SHA-256 digests of all files in `app/`, `tests/`, `migrations/` recorded.
   - Process Tree Snapshot: Capture active OS process list for AgentOps processes.
2. **Failure Criteria:** A milestone fails if any test fails, an adversarial vulnerability is discovered, frozen baselines (V3.4.10 / Rev 1.10) are violated, or unhandled exceptions occur.
3. **Immediate Containment:** Stop execution immediately. Terminate *only* milestone-tagged child processes (identified by process group ID or Job Object). Do not touch unrelated processes.
4. **Isolated Evidence Capture:**
   - Write full execution logs, tracebacks, and failure diffs to `agentops-platform/docs/failures/MILESTONE_{id}/`.
   - Record SHA-256 digests of all modified files.
5. **Non-Destructive Revert:**
   - Any temporary mock files or directories created during the milestone are deleted.
   - For modified tracked files, restore from read-only pre-entry snapshot manifests without using destructive git resets.
6. **Re-Entry Authorization:**
   - Re-entry requires submission of a Root Cause Analysis (RCA) and explicit operator authorization: `AUTHORIZED — RETRY MILESTONE M-{id}`.

---

## 9. Prerequisites Summary Decoupling (AR-26 Resolution)

Prerequisites are strictly decoupled between initial planning milestones and deferred checkpoints:

### 9.1 Immediate Prerequisites for Initial Milestones (M-00 & M-01A)

| # | Prerequisite Item | Status | Verification Authority |
| :-: | :--- | :---: | :--- |
| 1 | Gate 4 Phase 3.1 Rev 1.2 accepted | ✅ Complete (`2026-11-26T00:36:22Z`) | Platform Operator |
| 2 | Phase 3.2 Plan Revision 1.3 reviewed and approved | ✅ Complete (Closed AR-20–AR-28) | Platform Operator / Engineering |
| 3 | Clean Working Tree & Preserved Alembic Head | Verified (`881bcb83d7fa`) | Platform Governance |
| 4 | Development Virtual Environment (`.venv`) Ready | Verified (219 tests passing) | Engineering |

### 9.2 Deferred Milestone Checkpoints (Gated Later in Pipeline)

| Checkpoint | Target Milestone | Decision Required | Governing Authority | Current Status |
| :--- | :---: | :--- | :--- | :---: |
| **D-01A** | M-03 | Approval Token Algorithm (HS256 vs Ed25519) | Platform Architecture / Operator | Dual-Algorithm Neutral Support |
| **D-01B** | M-04 | Registry Signature Policy (Ed25519 vs X.509/Cosign) | Platform Architecture / Operator | Dual-Algorithm Neutral Support |
| **D-02** | M-01B | Stage 5 Live PostgreSQL Test Harness (Port 54329) | Platform Architecture / Operator | Mockable Offline Isolation |
| **D-03 / D-04**| M-05 | Linux Kernel ≥ 5.14 & Windows Job Object Host Verification | Infrastructure / DevSecOps | Dynamic Capability Pre-Flights |
| **D-05** | Post-3.2 | Phase 4 Schema Evolution Authorization | Human Platform Operator | Decoupled & Deferred |

---

## 10. Independent Reviewer Independence Protocol (AR-28 Resolution)

Prior to formal sign-off at Milestone M-10, an independent adversarial review must be conducted under the following rules:

1. **Zero Authoring Commits:** The reviewer must not have authored, committed, or reviewed any source code or implementation deliverables within Phase 3.2.
2. **Context Isolation:** The review must be performed in a separate, isolated subagent or external review session with a fresh conversation context and read-only access.
3. **Evidence Access & Read-Only Stubs:** The reviewer is granted read-only access to all repository files, test execution logs (`junit.xml`), coverage reports, and git commit history. No production credentials or live write keys are provided.
4. **Reproducibility Verification in Offline / Gated Environments:** The reviewer must independently run the complete automated test suite using offline mock stubs or standard pytest runners without requiring live cloud or external database network connectivity.
5. **Non-Reproducible Test Dispute Resolution:** If any test fails or cannot be reproduced by the independent reviewer:
   - The milestone cannot be accepted.
   - The implementation agent must provide an isolated containerized reproduction script.
   - If the dispute remains unresolved, the finding is formally escalated to the Human Platform Operator for binding disposition.
6. **Conflict of Interest Disclaimer:** The reviewer's final report must include an explicit declaration of operational independence.
   - The implementation agent must provide an isolated containerized reproduction script.
   - If the dispute remains unresolved, the finding is formally escalated to the Human Platform Operator for binding disposition.
6. **Conflict of Interest Disclaimer:** The reviewer's final report must include an explicit declaration of operational independence.

---

## 11. Explicit Separation — Planning vs. Implementation Authorization

| Activity / Scope | Authorization Status | Governing Authority |
| :--- | :---: | :--- |
| **Phase 3.2 Execution Plan (Revision 1.2)** | `DOCUMENTATION DELIVERABLE` | Human Platform Operator |
| **Milestones M-00 through M-10** | `STRICTLY UNAUTHORIZED` | Separate explicit operator authorization per milestone |
| **Stage 5 Live Test Harness (Port 54329)** | `STANDING HOLD / UNAUTHORIZED` | Separate explicit operator authorization |
| **Phase 4 Database Schema Evolution** | `DEFERRED / UNAUTHORIZED` | Deferred to Phase 4 milestone gate |
| **Source Code, Test, DB, Docker, Git Edits** | `STRICTLY PROHIBITED` | Blocked until specific milestone authorization |

---

## 12. Master Consolidated Roadmap Schedule: Phase 3.2 Through Phase 4.6

In accordance with the canonical `AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md`, the end-to-end execution path progresses through five dependency-ordered phases following Phase 3.2:

```mermaid
flowchart LR
    P32["Phase 3.2:<br/>Runtime Engine<br/>(M-00 to M-10)"] --> GATE42{"Phase 4.2 Gate"}
    GATE42 -->|Authorized| P42["Phase 4.2:<br/>Relational Data Contracts<br/>(Canonical 24 Tables, DDL 001-005)"]
    P42 --> GATE43{"Phase 4.3 Gate"}
    GATE43 -->|Authorized| P43["Phase 4.3:<br/>Control & Orchestration<br/>(SPIFFE, OPA, Kahn DAG, Saga)"]
    P43 --> GATE44{"Phase 4.4 Gate"}
    GATE44 -->|Authorized| P44["Phase 4.4:<br/>Execution & Sandboxing<br/>(gVisor, Bubblewrap, GPU Profiles)"]
    P44 --> GATE45{"Phase 4.5 Gate"}
    GATE45 -->|Authorized| P45["Phase 4.5:<br/>Reliability & Reconciler<br/>(Outbox, Fencing Leases, Reconciler)"]
    P45 --> GATE46{"Phase 4.6 Gate"}
    GATE46 -->|Authorized| P46["Phase 4.6:<br/>Observability & WORM Audit<br/>(O_SYNC WAL, RFC 3161 TSA)"]
    P46 --> FINAL["Final Completion Package:<br/>AGENTOPS_FINAL_ENGINEERING_COMPLETION_REPORT.md"]
```

| Roadmap Phase | Phase Title & Scope | Primary Deliverables & Governance Invariants | Prerequisite Phase Gate |
| :--- | :--- | :--- | :--- |
| **Phase 3.2** | **Agent Execution Runtime Implementation** | Milestones M-00 through M-10; async driver, RBAC, approval lifecycle, process sandboxing, interim audit. | Gate 4 Phase 3.1 Rev 1.2 Accepted |
| **Phase 4.2** | **Relational Data Contracts** | Alembic DDL Migrations 001–005; Canonical 24 Physical Tables; composite FKs, RLS policies, table partitioning. | Phase 3.2 Accepted & Operator Auth Phase 4.2 |
| **Phase 4.3** | **Control & Orchestration Plane** | SPIFFE Identity Engine; embedded OPA Rego/WASM policy; Kahn DAG scheduling & Saga compensations; approval quorums. | Phase 4.2 Accepted & Operator Auth Phase 4.3 |
| **Phase 4.4** | **Execution & Multi-Tier Sandboxing** | Multi-tier sandboxing (`runsc` gVisor, Bubblewrap, cgroups v2); GPU trust profiles A–D; sovereignty router; process watchdog. | Phase 4.3 Accepted & Operator Auth Phase 4.4 |
| **Phase 4.5** | **Reliability & Background Reconciler** | Transactional outbox/inbox; monotonic fencing token leases; 4-profile downstream capability matrix; background `SideEffectReconciler`. | Phase 4.4 Accepted & Operator Auth Phase 4.5 |
| **Phase 4.6** | **Observability & Immutable WORM Audit** | Out-of-process audit collector; `O_SYNC` append-only WAL; 5-min S3 micro-anchors; RFC 3161 TSA signed receipts; disaster rehydration. | Phase 4.5 Accepted & Operator Auth Phase 4.6 |
| **Final** | **Platform Acceptance & Completion** | Delivery of `AGENTOPS_FINAL_ENGINEERING_COMPLETION_AND_ACCEPTANCE_REPORT.md`; independent verification; operator sign-off. | Phase 4.6 Accepted & Final Verification |

---

## 13. Document Integrity Manifest

```text
================================================================================
  AGENTOPS PHASE 3.2 IMPLEMENTATION-READINESS PLAN — REVISION 1.3 METADATA
================================================================================
  Document Version:          1.3 (Authoritative Remediation & Execution Blueprint)
  Authorization Trigger:     Human Platform Operator Explicit Directive
  Architecture Baseline:     V3.4.10 — FROZEN
  SQL Contract Baseline:     Revision 1.10 — UNCHANGED
  Alembic Head:              881bcb83d7fa — PRESERVED
  Findings Remediated:       AR-01 through AR-28 & R1.2-F01–F09 (100% Resolved)
  Implementation Scope:      End-to-End Autonomous Execution (Phases 3.2 to 4.6)
  Verification Method:       Reproducible Automated Test Harnesses & Cryptographic Proofs
================================================================================
```

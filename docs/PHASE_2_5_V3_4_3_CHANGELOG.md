# AgentOps Phase 2.5 — V3.4.2 to V3.4.3 Changelog

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Chronological Changelog of Targeted Security Corrections from V3.4.2 to V3.4.3

---

## 1. Overview & Remediation Motivation

The V3.4.3 release resolves all critical authorization, cross-tenant binding, lease fencing, deduplication, and privilege disclosure gaps identified during the independent review of V3.4.2.

**Key Remediation Highlights:**
- **Eliminated Caller-Controlled Dispatcher Identity (C01):** Removed `p_dispatcher_identity` from stored procedure arguments. Identity is derived from the authenticated PostgreSQL session context (`CURRENT_USER`) and certificate mTLS mapping.
- **Enforced Complete Cross-Tenant Outbox Equality (C02):** The claim procedure validates strict relational equality across `tenant_id`, `approval_id`, `execution_id`, and payload digests with an atomic `FOR UPDATE` lock on the approval row.
- **Specified Monotonic Assignment Generation Fencing (C03):** Re-claiming or re-dispatching increments `assignment_generation`. Stale worker heartbeats and late result submissions are fenced and rejected.
- **Clarified Execution Deduplication Tripartite (C04):** Formally distinguished stable `execution_id` from monotonic `assignment_generation` and single-use `jti` tokens, guaranteeing execution deduplication across dispatcher retries.
- **Corrected RLS Verification Status Claims (C05, C06):** Corrected all overstatements implying RLS has been applied. Classified all proposed database schema and RLS controls as `PROPOSED — NOT IMPLEMENTED OR DATABASE-VERIFIED`.
- **Defined Complete Transactional Outbox Protocol (C07):** Formulated an end-to-end 10-step distributed delivery protocol with lease expiration, crash recovery, and result ingestion.
- **Hardened Claim Function Validation (C08):** Added parameter validation for lease durations ($10 \le \text{lease} \le 300\text{s}$), explicit lifecycle state transitions, and tamper detection.
- **Established Workload Identity & Result Signing:** Specified SPIFFE/SPIRE x509 SVID workload credentials for worker nodes and defined length-prefixed binary result envelopes ($M_{\text{result}}$).
- **Expanded to 18 Attack Scenarios:** Added explicit attack threat models covering dispatcher spoofing, lease overrun, stale results, and temporary object shadowing.

---

## 2. Detailed Changelog by Finding ID

### 2.1 C01 — Dispatcher Identity Authentication
- **Previous State (V3.4.2):** `claim_approval_for_dispatch` accepted `p_dispatcher_identity TEXT` and recorded it without connection-level authentication.
- **V3.4.3 Resolution:**
  - Removed `p_dispatcher_identity` from function parameters.
  - Procedure asserts `IF CURRENT_USER IS DISTINCT FROM 'agentops_dispatcher' THEN RAISE EXCEPTION 'UNAUTHORIZED_CALLER' (42501);`.
  - Configured PostgreSQL mTLS certificate mapping (`pg_ident.conf`) to map client certificate CN `dispatcher.internal.agentops.net` to `agentops_dispatcher`.
  - Disclosed that in Phase 2.4 baseline, `agentops_dispatcher` does not exist; documented target Phase 2.5 migration requirement.

### 2.2 C02 — Outbox-to-Approval Relational Equality
- **Previous State (V3.4.2):** Validated approval ID, status, and expiry, but omitted explicit equality checks on `tenant_id` and `execution_id`.
- **V3.4.3 Resolution:**
  - Acquired atomic row lock on approval row: `SELECT * INTO v_approval FROM public.approvals WHERE approval_id = v_outbox.approval_id FOR UPDATE;`.
  - Asserted explicit equality: `v_approval.tenant_id = v_outbox.tenant_id`, `v_approval.execution_id = v_outbox.execution_id`, and payload digests match.
  - If tampering is detected, marks outbox as `'failed'` and raises `INTEGRITY_TAMPER` (SQLSTATE `23514`).

### 2.3 C03 — Lease Expiry Fencing & Stale Execution Protection
- **Previous State (V3.4.2):** Outbox leases expired, but no fencing token was issued to stop stale workers from continuing execution.
- **V3.4.3 Resolution:**
  - Added monotonic `assignment_generation` to outbox schema.
  - Every claim or re-dispatch increments generation.
  - Worker receives generation in envelope; emits generation in heartbeats.
  - Control plane rejects heartbeats and result submissions carrying stale generations with `FENCED_GENERATION_REJECTED`.
  - Worker runtime implements active lease termination (SIGTERM on lease expiry).

### 2.4 C04 — Execution Identification Tripartite & Deduplication
- **Previous State (V3.4.2):** Did not distinguish whether retries reuse `jti` or generate new tokens, creating duplicate execution risks.
- **V3.4.3 Resolution:**
  - Defined five distinct identifiers: `execution_id` (stable), `jti` (new per token), `assignment_generation` (monotonic lease), `dispatch_attempt` (counter), `worker_ack_id` (receipt).
  - Worker runtime deduplicates in-flight executions by `execution_id`, returning cached result if already executed.
  - Result Ingestion database table enforces `UNIQUE (tenant_id, execution_id)`.

### 2.5 C05 & C06 — RLS Verification Classification & Ownership Hardening
- **Previous State (V3.4.2):** Stated that RLS was "applied" to tables, creating an evidence contradiction with the zero-DDL boundary.
- **V3.4.3 Resolution:**
  - Replaced all "applied" language with normative label: `PROPOSED — NOT IMPLEMENTED OR DATABASE-VERIFIED`.
  - Explicitly disclosed that table owners bypass RLS in PostgreSQL unless `FORCE ROW LEVEL SECURITY` is applied.
  - Mandated explicit procedural `tenant_id` predicates independently of RLS.
  - Assigned function ownership to `agentops_db_owner` (`NOLOGIN NOSUPERUSER`).

### 2.6 C07 — End-to-End Transactional Outbox Protocol
- **Previous State (V3.4.2):** Only showed the claim operation without specifying envelope publication, receipt acknowledgment, or recovery.
- **V3.4.3 Resolution:**
  - Specified the complete 10-stage distributed lifecycle from approval creation to completion.
  - Detailed durable state and transaction boundaries at every stage.
  - Clarified at-least-once message delivery vs external execution idempotency.

### 2.7 C08 — Claim Function Input Validation
- **Previous State (V3.4.2):** `p_lease_duration_seconds` was unconstrained.
- **V3.4.3 Resolution:**
  - Bounded `p_lease_duration_seconds` to $10 \le \text{lease} \le 300$ seconds; values outside range raise `INVALID_LEASE_DURATION` (`22023`).
  - Added handling for concurrent approval revocation: marks outbox as `'cancelled'`.

### 2.8 Workload Identity & Result Signing
- Specified SPIFFE/SPIRE x509 SVID credentials for worker nodes (`spiffe://agentops.internal/ns/workers/sa/worker-node-042`).
- Defined binary length-prefixed result envelope ($M_{\text{result}}$) signed with worker private key ($S_{\text{result}}$).

---

## 3. Deliverables Status

| Document Path | Purpose |
| :--- | :--- |
| `docs/PHASE_2_5_V3_4_3_ARCHITECTURE.md` | Authoritative normative specification for V3.4.3 Dispatcher Architecture. |
| `docs/PHASE_2_5_V3_4_3_CHANGELOG.md` | Chronological changelog detailing V3.4.2 to V3.4.3 security corrections. |
| `docs/PHASE_2_5_V3_4_3_FINDING_TRACEABILITY.md` | Comprehensive finding traceability matrix covering all review findings and attack scenarios. |
| `docs/PHASE_2_5_V3_4_3_VERIFICATION_REPORT.md` | Verification report documenting in-process tests, unexecuted database status, and future PG test suite. |

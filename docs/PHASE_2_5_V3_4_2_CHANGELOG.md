# AgentOps Phase 2.5 — V3.4.1 to V3.4.2 Changelog

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Chronological Changelog of Architectural Shift from Worker-Direct Claims to Dispatcher-Mediated Outbox Execution

---

## 1. Overview & Architectural Motivation

The V3.4.2 release resolves the critical authorization flaws identified in V3.4.1. Specifically, V3.4.1 allowed untrusted worker containers to connect directly to PostgreSQL and pass caller-controlled `p_worker_actor_id` and `p_claimed_tenant_id` parameters, resulting in confused-deputy and cross-tenant impersonation vulnerabilities.

**Major Shift in V3.4.2:**
- **Adoption of Model 1 (Trusted Dispatcher-Mediated Execution):** Workers are formally isolated from PostgreSQL. Workers have zero database credentials and zero network routes to port 5432.
- **Control-Plane Mediation:** The trusted **Outbox Dispatcher** connects to PostgreSQL using the existing Phase 2.4 `agentops_runtime` role and atomically claims work using `FOR UPDATE SKIP LOCKED`.
- **Multi-Stage Lifecycle:** Approvals are not prematurely consumed; they transition through lease-protected states (`approved → claimed → dispatched → acknowledged → executing → completed`).
- **Cryptographic Envelope Hardening:** The Gateway-signed execution envelope now explicitly binds `approval_id`, `assigned_worker_id`, `dispatch_attempt`, and lease bounds.
- **Authenticated Result Ingestion:** Worker results are signed with $K_{\text{worker-priv}}$ and ingested by a trusted control-plane API that binds the result to the original execution record.

---

## 2. Detailed Changelog by Topic

### 2.1 Elimination of Worker Direct Database Access
- **Previous State (V3.4.1):** Workers connected to PostgreSQL under `agentops_worker` and called `agentops.claim_and_fetch_approval_context(p_approval_id, p_token_id, p_worker_actor_id, p_claimed_tenant_id)`.
- **V3.4.2 Resolution:**
  - Role `agentops_worker` is **formally eliminated**.
  - Worker pods in `10.0.20.0/24` are blocked from PostgreSQL at the network firewall layer.
  - The procedure `agentops.claim_and_fetch_approval_context` is deprecated and replaced by the control-plane procedure `public.claim_approval_for_dispatch`.
  - Worker impersonation via SQL parameters is mathematically eliminated because workers cannot execute SQL queries.

### 2.2 Role Bootstrap Alignment & Dispatcher Identity
- **Previous State (V3.4.1):** Inconsistently referenced non-existent roles (`agentops_definer`, `agentops_worker`) not present in `scripts/bootstrap_db_roles.py`.
- **V3.4.2 Resolution:**
  - Preserves the frozen Phase 2.4 bootstrap script without modification.
  - The Outbox Dispatcher authenticates to PostgreSQL using the existing Phase 2.4 application login role: **`agentops_runtime`** over mTLS (`dispatcher.internal.agentops.net`).
  - Documented that a dedicated `agentops_dispatcher` role will be introduced in a future Phase 2.5 migration when database changes are formally authorized.

### 2.3 Resilient Outbox & Lease-Based Lifecycle
- **Previous State (V3.4.1):** Marking an approval `'consumed'` upon initial claim risked stranding the execution if the worker or dispatcher crashed before tool invocation.
- **V3.4.2 Resolution:**
  - Introduced `public.approval_outbox` table with atomic leasing.
  - Lifecycle: `approved → claimed → dispatched → acknowledged → executing → completed`.
  - Atomic claiming uses `SELECT ... FOR UPDATE SKIP LOCKED` inside `public.claim_approval_for_dispatch`.
  - If a dispatcher crashes before message delivery, `claim_lease_expires_at` elapses, enabling automatic re-claim by another dispatcher without duplicating side effects.

### 2.4 Cryptographic Envelope & Assigned Worker Binding
- **Previous State (V3.4.1):** Gateway JWT omitted `approval_id` and did not bind the specific assigned worker.
- **V3.4.2 Resolution:**
  - Envelope explicitly binds `approval_id` and `assigned_worker_id`.
  - Worker Runtime asserts local container identity matches `claims["assigned_worker_id"]` before executing.
  - Envelope binds `tool_arguments_digest`, `execution_binding_digest`, and unique `jti`.
  - Worker recomputes arguments and binding digests from received payloads prior to execution.

### 2.5 Result Authentication & Verification
- **Previous State (V3.4.1):** Result ingestion and verification were unspecified.
- **V3.4.2 Resolution:**
  - Worker signs result payload using its Ed25519 private key: $S_{\text{result}} = \text{Sign}(K_{\text{worker-priv}}, M_{\text{result}})$.
  - Result Ingestion API (part of Gateway TCB) authenticates worker public key and verifies signature against `public.system_actors`.
  - Result Ingestion service updates approval and outbox records to `'completed'`.
  - Untrusted workers cannot alter relational approval status or authorization columns.

### 2.6 Table Owner RLS Bypass Hardening
- **Previous State (V3.4.1):** Table owner RLS bypass risks were acknowledged in audit but unaddressed in specification.
- **V3.4.2 Resolution:**
  - Applied `ALTER TABLE public.approvals FORCE ROW LEVEL SECURITY;` and `ALTER TABLE public.approval_outbox FORCE ROW LEVEL SECURITY;`.
  - Enforced that all procedural queries maintain explicit `tenant_id` predicates independently of RLS as mandatory defense-in-depth.

### 2.7 14-Point Attack Analysis Added
- Formulated an explicit, comprehensive 14-point threat matrix covering cross-tenant access, worker impersonation, envelope replay, tampering, misdirected assignment, dispatcher crashes, concurrent claims, search-path shadowing, and key revocation.

---

## 3. Deliverables Status

| Document Path | Purpose |
| :--- | :--- |
| `docs/PHASE_2_5_V3_4_2_ARCHITECTURE.md` | Authoritative normative specification for Model 1 Dispatcher-Mediated Architecture. |
| `docs/PHASE_2_5_V3_4_2_CHANGELOG.md` | Chronological changelog detailing V3.4.1 to V3.4.2 architectural corrections. |
| `docs/PHASE_2_5_V3_4_2_FINDING_TRACEABILITY.md` | Comprehensive finding traceability matrix covering all review findings and attack scenarios. |
| `docs/PHASE_2_5_V3_4_2_VERIFICATION_REPORT.md` | Verification report documenting in-process tests, unexecuted database status, and future PG test suite. |

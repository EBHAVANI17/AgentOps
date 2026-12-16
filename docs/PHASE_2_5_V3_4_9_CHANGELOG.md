# AgentOps Phase 2.5 — V3.4.8 to V3.4.9 Changelog
## Chronological Record of Targeted Security & Integrity Corrections

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Chronological Changelog of Targeted Security Corrections from V3.4.8 to V3.4.9  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Overview & Remediation Motivation

The V3.4.9 release systematically resolves all findings (`C59`–`C95`) identified during the independent security audit of V3.4.8.

### Key Remediation Highlights:
1. **Elimination of Caller-Controlled Tenant GUCs & Immutable Derivation (`C59`, `C83`):**  
   Completely eliminated caller-settable GUCs (`agentops.current_tenant`). Replaced caller-supplied `p_tenant_id` parameters in stored procedures with immutable primary-key tenant derivations from locked database rows (`public.approvals` and `public.approval_outbox`).
2. **Cryptographic Worker Identity & Ingestion TCB Boundary (`C60`, `C84`, `C85`, `C86`, `C87`, `C93`):**  
   Specified Gateway TCB verification of Ed25519 worker signatures over canonical envelopes. Enforced race-free uniqueness constraints (`uq_approval_results_execution`), dual lease validity checks (outbox claim lease and assignment lease), explicit non-NULL parameter validation, and allowed status enums.
3. **Monotonic Generation Authority & Reassignment Provenance (`C61`, `C62`, `C66`, `C71`, `C72`, `C75`, `C88`, `C89`):**  
   Established single authoritative generation ownership in `public.approvals.active_generation`. Reassignment advances generation monotonically ($g_{n+1} = g_n + 1$); generation reset to 1 is permanently eliminated. Claim preserves generation and increments dispatch attempts. Verified scheduler actor tenant alignment.
4. **Class C Reconciliation & Operator Terminal Resolution (`C65`, `C77`, `C78`, `C80`, `C90`, `C91`, `C94`):**  
   Replaced invalid aggregate query locking with single-row `SELECT ... FOR UPDATE`. Restored strict Outbox $\to$ Approvals $\to$ Assignments locking and update order. Stored query `FOUND` status in local boolean variables. Authored complete `resolve_ambiguous_class_c_approval()` requiring operator authentication, minimum 10-character audit justifications, and terminal state transitions.
5. **Executable Database Privilege Model & Extension Schema Management (`C64`, `C69`, `C81`, `C92`, `C95`):**  
   Supplied complete role bootstrap DDL, non-login function ownership (`agentops_db_owner`), extension postcondition verification, and standard RLS configuration without `FORCE ROW LEVEL SECURITY`.
6. **Reproducible $K_{\text{ext}}$ Vectors (`C67`, `C70`, `C79`):**  
   Updated Python implementation with explicit `ValueError` validation and provided 6 verified test vectors covering standard, boundary, and edge cases.
7. **Explicit Remote SPIFFE Identity Audit & Local Socket Isolation Model (`C68`):**  
   Formulated the exact boundary between network mTLS authentication, Envoy sidecar peer mapping, shared database role identity (`SESSION_USER`), and request audit correlation.

---

## 2. Detailed Changelog by Finding ID

### 2.1 C59 & C83 — Tenant Isolation & Derivation
- **Previous State (V3.4.8):** RLS used caller-settable GUC `current_setting('agentops.current_tenant', true)` and procedures accepted `p_tenant_id` from callers.
- **Defect Identified:** Any SQL caller could issue `SET LOCAL agentops.current_tenant = 'tenant-b'` or pass a forged tenant string.
- **V3.4.9 Resolution:**
  - Removed all custom GUC reliance.
  - In `assign_worker_to_approval`, `ingest_approval_result`, and `claim_approval_for_dispatch`, tenant identity is derived directly from locked primary-key rows.
  - Actor tenant alignment is verified against `public.system_actors`.

### 2.2 C60, C84, C85, C86, C87, C93 — Trusted Ingestion & Fencing
- **Previous State (V3.4.8):** Stored `p_worker_signature_hex` without verification; checked only assignment expiry; used race-prone `EXISTS` check; accepted NULLs in status check.
- **Defect Identified:** Unauthenticated worker submission; race condition on concurrent ingestion; lease validation gaps.
- **V3.4.9 Resolution:**
  - Defined Gateway TCB signature verification boundary over canonical envelope.
  - Enforced dual lease validity: `v_outbox.claim_lease_expires_at > clock_timestamp()` and `v_assignment.expires_at > clock_timestamp()`.
  - Added race-free uniqueness enforcement via `uq_approval_results_execution`.
  - Enforced explicit non-NULL and enum checks for `p_result_status`.

### 2.3 C61, C62, C66, C71, C72, C75, C88, C89 — Generation & Assignment Provenance
- **Previous State (V3.4.8):** Assignment procedure inserted generation 1 on reassignment; claim procedure independently advanced generation; scheduler actor ID was unverified.
- **Defect Identified:** Generation resets; dual generation authorities; unauthenticated scheduler actor assertion.
- **V3.4.9 Resolution:**
  - Anchored generation strictly to `public.approvals.active_generation`.
  - Reassignment monotonically advances generation ($g_{n+1} = g_n + 1$).
  - Claim preserves generation and increments `dispatch_attempt`.
  - Asserted `v_outbox.execution_id = p_execution_id` and verified outbox update affected exactly 1 row.
  - Bound scheduler actor to `v_scheduler.tenant_id = v_approval.tenant_id`.

### 2.4 C65, C77, C78, C80, C90, C91, C94 — Class C Reconciliation & Resolution
- **Previous State (V3.4.8):** Used `SELECT count(*) ... FOR UPDATE` (invalid aggregate lock); evaluated `IF FOUND` after approval update; omitted `resolve_ambiguous_class_c_approval()`.
- **Defect Identified:** Row locking failure; lock order inversion; missing operator terminal resolution implementation.
- **V3.4.9 Resolution:**
  - Replaced aggregate query with single-row `SELECT * INTO v_approval ... FOR UPDATE`.
  - Restored strict Outbox $\to$ Approvals $\to$ Assignments acquisition and update order.
  - Preserved `FOUND` status in local boolean `v_assignment_found`.
  - Authored complete `resolve_ambiguous_class_c_approval()` requiring operator authentication in `system_actors`, audit justification (min 10 chars), and immutable terminal transitions.

### 2.5 C64, C69, C81, C92, C95 — Privilege Model & Extension Management
- **Previous State (V3.4.8):** Used `FORCE ROW LEVEL SECURITY` without policies for function owner; omitted extension postcondition check.
- **Defect Identified:** Function owner locked out of tables; extension could exist in wrong schema.
- **V3.4.9 Resolution:**
  - Used `ENABLE ROW LEVEL SECURITY` without `FORCE`, enabling table owner procedures to enforce relational predicates.
  - Revoked all table DML from application roles.
  - Added extension verification and relocation DDL.

### 2.6 C67, C70, C79 — $K_{\text{ext}}$ Vectors & Exceptions
- **Previous State (V3.4.8):** Used Python `assert`; vector 1 was uncalculated.
- **Defect Identified:** Disablable assertions; unverified test vector.
- **V3.4.9 Resolution:**
  - Replaced assertions with explicit `ValueError` exceptions.
  - Verified 6 deterministic test vectors with exact preimage lengths and SHA-256 digests.

### 2.7 C68 — Remote SPIFFE Identity & Socket Isolation
- **Previous State (V3.4.8):** Conflated UNIX socket peer auth with remote workload identity.
- **Defect Identified:** PostgreSQL sees shared role `agentops_dispatcher`; individual remote pod identity was not correlated.
- **V3.4.9 Resolution:**
  - Documented physical isolation of socket (`0770`, group `envoy_access`).
  - Specified audit logging correlation connecting Envoy mTLS client SPIFFE SAN and connection ID with PostgreSQL backend PID.

---

## 3. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until independent review accepts V3.4.9 architecture and authorizes disposable harness integration testing.

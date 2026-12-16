# AgentOps Phase 2.5 — V3.4 to V3.4.1 Changelog

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Chronological Changelog of Targeted Security Corrections between Track 1 V3.4 and V3.4.1

---

## 1. Overview & Remediation Goals

The V3.4.1 release implements targeted security corrections addressing the critical findings identified during the V3.4 self-audit:
- **Zero changes** to application code under `app/`.
- **Zero test file modifications**.
- **Zero Alembic migrations** created, edited, or executed.
- **Zero live database modifications** against PostgreSQL.
- **Strict freeze** of the Phase 2.4 baseline at migration script head `881bcb83d7fa`.
- **Preservation** of all V3.4 deliverables as historical evidence.

---

## 2. Detailed Changelog by Finding

### 2.1 Critical Correction A: Multi-Tenant Isolation
- **Problem in V3.4:** The proposed `claim_and_fetch_approval_context` updated `public.approvals` using `WHERE approval_id = p_approval_id AND status = 'approved'` without a tenant predicate. A worker authorized for Tenant A could claim an approval belonging to Tenant B if it obtained the approval ID.
- **Resolution in V3.4.1:**
  1. **Authoritative Worker Tenant Resolution:** The function resolves the authenticated worker's tenant directly from `public.system_actors` via `SELECT tenant_id INTO v_worker_tenant ... WHERE system_actor_id = p_worker_actor_id`.
  2. **Caller Tenant Verification:** Requires parameter `p_claimed_tenant_id` and enforces `IF v_worker_tenant IS DISTINCT FROM p_claimed_tenant_id THEN RAISE EXCEPTION 'TENANT_MISMATCH' (42501)`.
  3. **Row-Level Tenant Predicate:** Enforces `WHERE approvals.approval_id = p_approval_id AND approvals.tenant_id = v_worker_tenant`.
  4. **Fail-Closed Confidentiality:** If the approval belongs to another tenant, 0 rows are updated, and the function raises generic `APPROVAL_NOT_CLAIMABLE` (SQLSTATE `P0002`), disclosing zero existence information across tenant boundaries.

### 2.2 Critical Correction B: Atomic Token Registration & Approval Claiming
- **Problem in V3.4:** Token registry insertion and approval state update were described as separate decoupled operations, creating a race condition where failures between the two left inconsistent security state.
- **Resolution in V3.4.1:**
  1. **Unified Stored Procedure Transaction:** Both operations are consolidated inside `agentops.claim_and_fetch_approval_context`.
  2. **Lock Order 1 (Token Registration):** Executes `INSERT INTO agentops.token_consumption_registry ... VALUES (p_token_id, v_worker_tenant, p_approval_id, ...)`. Replay attempts immediately trigger `23505 (unique_violation)` on the primary key, aborting the transaction before touching the approval row.
  3. **Lock Order 2 (Approval State Transition):** Executes `UPDATE public.approvals SET status = 'consumed' ... WHERE approval_id = p_approval_id AND tenant_id = v_worker_tenant AND status = 'approved'`.
  4. **Atomic Rollback:** If the approval cannot be claimed (already consumed, wrong tenant, expired), the procedure raises `P0002`, rolling back the token insertion cleanly.
  5. **Concurrency Serialization:** Deterministic lock order guarantees concurrent claims on the same approval or duplicate tokens fail safely without deadlock.

### 2.3 High Correction C: Client Nonce Fixed Issuance Lifecycle
- **Problem in V3.4:** Nonce validity was ambiguously described as a "sliding window", which could permit authorization lifespans to be extended indefinitely on replay. The primary key also omitted `actor_type`, creating collision risks between agents and operators.
- **Resolution in V3.4.1:**
  1. **Fixed Issuance Contract:** Nonce validity is strictly fixed from client generation timestamp: $T_{\text{client}} - 30\text{s} \le T_{\text{gw}} \le T_{\text{client}} + 900\text{s}$. Repeated presentations never extend validity.
  2. **Actor Type in Uniqueness Scope:** Primary key expanded to `(tenant_id, actor_type, actor_id, nonce)`.
  3. **Pruning & Reuse Prevention:** Expired records are pruned by `expires_at < clock_timestamp()`. Replay of pruned nonces is blocked at the Gateway timestamp validation stage ($T_{\text{client}} < T_{\text{gw}} - 900\text{s}$) before any database query is issued.

### 2.4 Correction D: JWT Timestamp Example Prose & Clock Skew
- **Problem in V3.4:** Timestamp `1795000000` was described as "Fri Nov 20 2026". The example timestamp is ~5.8 hours ahead of execution time, which would fail strict clock skew checks if evaluated live.
- **Resolution in V3.4.1:**
  1. **Prose Correction:** Explicitly noted that epoch `1795000000` is **Wednesday, November 18, 2026 at 11:06:40 UTC** and `1795000300` is **Wednesday, November 18, 2026 at 11:11:40 UTC**.
  2. **Test Fixture Labeling:** Clearly labeled the example as a static illustrative fixture.
  3. **Controlled-Clock Testing:** Specified that automated tests evaluate token timestamps against mock clock providers or dynamic `Date.now()` to test boundaries without clock skew false rejections.
  4. **Byte Length Correction:** Corrected the reported byte length of canonical Vector 6 from 524 to the exact **642 bytes** (the SHA-256 digest `a30c5b4...` remains unchanged).

### 2.5 Correction E: SECURITY DEFINER Hardening
- **Problem in V3.4:** The function definition lacked an explicit privilege and ownership contract, schema qualification consistency, and clarification of RLS implications.
- **Resolution in V3.4.1:**
  1. **Hardened Search Path:** Specified `SET search_path = pg_catalog, public, agentops, pg_temp;`.
  2. **Schema Qualification:** All database objects are explicitly schema-qualified (`public.system_actors`, `agentops.token_consumption_registry`, `public.approvals`).
  3. **NOLOGIN Ownership:** Function owner must be `agentops_db_owner` (or dedicated `agentops_definer`) with `NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS`.
  4. **Strict DAC Revocation:** Direct table access on `approvals`, `token_consumption_registry`, and `system_actors` is strictly revoked from `agentops_worker`. PUBLIC EXECUTE is revoked; execute permission is granted exclusively to `agentops_worker`.
  5. **Static SQL:** Zero dynamic SQL execution; all queries are static compiled PL/pgSQL.

---

## 3. Deliverables Summary

| Document Path | Purpose |
| :--- | :--- |
| `docs/PHASE_2_5_V3_4_1_ARCHITECTURE.md` | Authoritative normative specification for Track 1 Security & Integrity Contract V3.4.1. |
| `docs/PHASE_2_5_V3_4_1_CHANGELOG.md` | Chronological changelog of targeted corrections from V3.4 to V3.4.1. |
| `docs/PHASE_2_5_V3_4_1_FINDING_TRACEABILITY.md` | Comprehensive finding traceability matrix covering all review findings and audit discoveries. |
| `docs/PHASE_2_5_V3_4_1_VERIFICATION_REPORT.md` | Verification report documenting in-process tests and unexecuted database status. |

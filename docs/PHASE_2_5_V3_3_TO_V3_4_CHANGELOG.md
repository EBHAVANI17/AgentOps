# AgentOps Phase 2.5 — V3.3 to V3.4 Changelog

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Chronological Changelog of Targeted Remediations between Track 1 V3.3 and V3.4

---

## 1. Overview & Remediation Goals

The V3.4 release resolves all 20 specific review findings identified during the independent review of V3.3. This is a targeted documentation and consistency release:
- **Zero changes** to application code under `app/`.
- **Zero Alembic migrations** created, edited, or executed.
- **Zero live database modifications** against PostgreSQL.
- **Strict freeze** of the Phase 2.4 baseline at migration script head `881bcb83d7fa`.

---

## 2. Detailed Changelog by Category

### Category A: Evidence & Verification Accuracy
1. **Git Repository Status Disclosed (Finding V3.4-01):**
   - Corrected earlier claims implying Git file tracking or `git status` clean tree verification.
   - Disclosed that `c:\Users\Bhavani\Agent Op\agentops-platform` is not initialized as a Git repository (`fatal: not a git repository`).
   - Recorded that source file integrity cannot be tracked via Git in this environment.
2. **Alembic Revision Distinction (Finding V3.4-02):**
   - Distinguished `alembic heads` (migration script head on filesystem) from `alembic current` (database applied revision).
   - Confirmed `alembic heads` outputs `881bcb83d7fa (head)`.
   - Explicitly marked applied database revision as `UNVERIFIED / NOT CONNECTED` because no PostgreSQL engine is running.
3. **Honest PostgreSQL Test Classification (Finding V3.4-03):**
   - Corrected test classification: zero executed database tests is classified strictly as `BLOCKED / NOT EXECUTED (No live PostgreSQL engine)`.
   - Never represented simulations as PostgreSQL verification.
4. **Reconciled Actor & Tool Concurrency Suite Counts (Finding V3.4-04):**
   - Reconciled the previous "14 tests" claim: the suite contains **4 test functions** that execute **17 distinct test cases/assertions**.
   - Updated test runner output in `scratch/test_actor_and_tool_concurrency.py` to clearly display the 4 function / 17 case breakdown.
5. **Direct Output Evidence Alignment (Finding V3.4-05):**
   - Audited all 73 reported passing tests against direct terminal command executions.
   - Marked all database invariants as specification-only requirements pending live database engine provisioning.

---

### Category B: Cryptographic Contract Consistency
6. **Authoritative JWT Audience Unified (Finding V3.4-06):**
   - Reconciled the conflict between `agentops-worker-runtime` and `agentops-postgres`.
   - Established `agentops-worker-runtime` as the single authoritative audience claim across all documents, examples, and tests.
   - Clarified that PostgreSQL does not consume or verify JWTs; the execution worker runtime is the sole consumer and verifier.
7. **JWT `typ` and `kid` Standardized (Finding V3.4-07):**
   - Standardized `typ: "agentops-tool-auth+jwt"` (RFC 7519 explicit typing) across all specifications and tests.
   - Standardized `kid: "kms-gw-key-2026-v1"` across all specifications, examples, and tests.
8. **Removed `crv` from JWS Protected Header (Finding V3.4-08):**
   - Removed `crv: "Ed25519"` from the JWT protected header in accordance with RFC 7515.
   - Clarified that curve `Ed25519` is a JWK parameter residing in the JWKS public key registry, not a registered JWS header parameter.
9. **Active Timestamps Configured in JWT Example (Finding V3.4-09):**
   - Replaced expired March 2026 timestamps with active illustrative November 2026 timestamps (`iat: 1795000000`, `exp: 1795000300`).
   - In dynamic tests, ensured timestamps are generated from `Date.now()`.
10. **Exact Canonical 12-Key SHA-256 Digest Calculated (Finding V3.4-10):**
    - Replaced empty SHA-256 hash placeholder (`e3b0c4...`) with the exact canonical SHA-256 digest of the 12-key binding vector (Vector 6):
      `a30c5b45793d1de39000b3c0eebd7cf4498f7e199dc173d8e8b5dc45db1f1050`.

---

### Category C: Security & Execution Invariants
11. **Complete Worker Verification Invariant Formulated (Finding V3.4-11):**
    - Specified the normative invariant: $D_{\text{JWT}} = D_{\text{DB}} = \text{SHA256}(\text{JCS}(B_{\text{DB}}))$.
    - Defined explicit failure modes and abort handling if any equality fails.
12. **Mandatory Argument Recomputation Invariant (Finding V3.4-12):**
    - Specified the argument invariant: $A_{\text{EXEC}} = \text{SHA256}(\text{JCS}(\text{tool\_arguments\_to\_execute})) = A_{\text{JWT}} = A_{\text{DB}}$.
    - Prevents argument tampering between gateway ingestion and worker dispatch.
13. **Worker Database Access Contradiction Resolved (Finding V3.4-13):**
    - Resolved the contradiction between worker context reading and `REVOKE ALL ON approvals`.
    - Defined a narrow, least-privilege `SECURITY DEFINER` function: `agentops.claim_and_fetch_approval_context(p_approval_id, p_token_id, p_worker_actor_id)`.
    - Workers are strictly denied table-level `SELECT` or `UPDATE` on `approvals`, preserving defense-in-depth while enabling atomic claiming.
14. **Persistent Atomic Token Replay Protection (Finding V3.4-14):**
    - Defined `agentops.token_consumption_registry` table with `token_id UUID PRIMARY KEY`.
    - Replaces stateless `jti` checks with database-level primary key uniqueness to guarantee distributed replay protection.
15. **Client Nonce Lifecycle & Scope Specified (Finding V3.4-15):**
    - Specified 128-bit hex entropy, uniqueness scope `(tenant_id, actor_id, nonce)`, 900-second (15m) sliding validity window, and persistent replay rejection via `client_request_nonces`.
16. **Realistic Network Partition & Commit Semantics (Finding V3.4-16):**
    - Removed promises of instantaneous client drop detection or rollback of committed transactions.
    - Explicitly classified connection drops during `COMMIT` as `UNCERTAIN`, requiring caller idempotent re-query using the 16-field equivalence tuple.

---

### Category D: Schema & Traceability
17. **Conflicting 30-Column Schema Inventories Reconciled (Finding V3.4-17):**
    - Eliminated disparate column names between delivery reports and detailed specifications.
    - Established one authoritative 30-column inventory matching `ck_approvals_binding_consistency` and `trg_enforce_approval_lifecycle_transitions`.
18. **Consistent Schema Usage Across All Deliverables (Finding V3.4-18):**
    - Ensured that Architecture, Verification Report, and Traceability deliverables use the exact same 30-column definitions.
19. **Idempotency Constraint & Procedure Clause Aligned (Finding V3.4-19):**
    - Aligned table-level constraint `uq_approvals_tenant_idempotency` with the stored procedure's `ON CONFLICT ON CONSTRAINT uq_approvals_tenant_idempotency DO NOTHING` clause.
20. **Comprehensive Traceability Matrix Compiled (Finding V3.4-20):**
    - Compiled `PHASE_2_5_V3_4_FINDING_TRACEABILITY.md` mapping all 20 findings to corrected sections, required verification, actual status, and limitations.

---

## 3. Deliverable Document Summary

| Document Path | Purpose |
| :--- | :--- |
| `docs/PHASE_2_5_V3_4_ARCHITECTURE.md` | Authoritative normative specification for Track 1 Security & Integrity Contract V3.4. |
| `docs/PHASE_2_5_V3_4_VERIFICATION_REPORT.md` | Verification report documenting 73 passing in-process tests and unexecuted database status. |
| `docs/PHASE_2_5_V3_4_FINDING_TRACEABILITY.md` | Master finding traceability matrix covering all 20 review findings. |
| `docs/PHASE_2_5_V3_3_TO_V3_4_CHANGELOG.md` | Chronological changelog of V3.3 to V3.4 targeted corrections. |

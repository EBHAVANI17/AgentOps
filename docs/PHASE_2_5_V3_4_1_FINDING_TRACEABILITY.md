# AgentOps Phase 2.5 — Track 1 V3.4.1 Finding Traceability Matrix

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Traceability Matrix for V3.4.1 Critical Security Corrections (Tenant Isolation, Atomic Replay, Nonce Lifecycle, and Privilege Hardening)

---

## 1. Master Traceability Matrix

| Finding ID | Finding Description | Corrected Specification Section | Required Verification | Actual Verification Status | Remaining Limitation / Blocker |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **V341-A01** | Missing tenant isolation in `claim_and_fetch_approval_context` | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 4.1, 4.2 | Authoritative worker tenant resolution via `system_actors`, parameter match check, and row-level `tenant_id` predicate. | **SPECIFICATION COMPLETE.** Defined complete function signature, authorization checks, and fail-closed behavior. | Requires live PostgreSQL test with cross-tenant fixtures. |
| **V341-A02** | Separate token-registry insert and approval update | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 4.2, 4.3 | Consolidate token replay insert and approval state update into one atomic procedure transaction with deterministic lock ordering. | **SPECIFICATION COMPLETE.** Formulated single atomic procedure with PK token insert and row-locked approval update. | Requires live PostgreSQL concurrency execution. |
| **V341-A03** | Replay nonce "sliding window" vulnerability | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 2.1, 2.2 | Replace sliding window with fixed issuance-based validity window ($T_{\text{client}} \pm \Delta T$); add `actor_type` to PK. | **SPECIFICATION COMPLETE.** Defined fixed 900s issuance window, clock skew bounds, and `(tenant_id, actor_type, actor_id, nonce)` PK. | Gateway integration test required. |
| **V341-A04** | Timestamp example prose & clock skew error | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 3.2, 3.3 | Correct epoch `1795000000` prose to Wednesday Nov 18, 2026; correct byte length to 642 bytes; label static fixture. | **VERIFIED.** Exact UTC datetimes calculated and documented; 642 byte length verified via Python canonicalizer. | None. |
| **V341-A05** | Incomplete `SECURITY DEFINER` privilege hardening | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 5.1, 5.2, 5.3 | Define NOLOGIN owner, hardened `search_path`, schema qualification, PUBLIC REVOKE, worker DAC denial, and static SQL. | **SPECIFICATION COMPLETE.** Formulated full privilege matrix, schema grants, and injection protections. | Database execution required to verify PostgreSQL privilege enforcement. |
| **V3.4-01** | Git status & source integrity overclaim | `PHASE_2_5_V3_4_1_VERIFICATION_REPORT.md` Section 4.2 | Verify Git status output honestly; disclose lack of `.git` repository. | **VERIFIED.** Exit code 1 documented (`fatal: not a git repository`). | Git unavailable; source integrity not trackable via Git. |
| **V3.4-02** | Confused `alembic heads` with `alembic current` | `PHASE_2_5_V3_4_1_VERIFICATION_REPORT.md` Section 4.3 | Distinguish script head from database applied revision. | **VERIFIED.** Script head `881bcb83d7fa` verified via `alembic heads`. `alembic current` marked UNVERIFIED / NOT CONNECTED. | Live PostgreSQL connection required to verify applied database revision. |
| **V3.4-03** | PostgreSQL test misclassification | `PHASE_2_5_V3_4_1_VERIFICATION_REPORT.md` Section 4.1 | Classify 0 executed database tests as BLOCKED / NOT EXECUTED. | **VERIFIED.** Database test status explicitly set to `BLOCKED / NOT EXECUTED`. | Requires provisioning PostgreSQL 14+ engine. |
| **V3.4-04** | Actor/tool test count mismatch (14 vs 17) | `PHASE_2_5_V3_4_1_VERIFICATION_REPORT.md` Section 3.6 | Reconcile test functions, test cases, and assertions. | **VERIFIED.** Breakdown documented: 4 Test Functions, 17 distinct test cases/assertions, all 17 passing. | Concurrency logic verified in Python simulation; live PostgreSQL locks unexecuted. |
| **V3.4-05** | Verification claims unsupported by command output | `PHASE_2_5_V3_4_1_VERIFICATION_REPORT.md` Section 2, 3 | Audit every claim against direct tool execution outputs. | **VERIFIED.** All 73 passing tests supported by direct runtime command outputs. | Database assertions marked as specification requirements. |
| **V3.4-06** | JWT audience conflict (`agentops-worker-runtime` vs `agentops-postgres`) | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 3.1 | Establish single authoritative audience and explain recipient role. | **VERIFIED.** Authoritative audience: `agentops-worker-runtime`. Reconciled across architecture, Node.js test, and report. | None. PostgreSQL does not consume JWTs. |
| **V3.4-07** | JWT `typ` and `kid` inconsistency across documents | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 3.1 | Unify `typ: "agentops-tool-auth+jwt"` and `kid: "kms-gw-key-2026-v1"`. | **VERIFIED.** Reconciled across architecture, Node.js suite, and verification report. | None. |
| **V3.4-08** | Inappropriate `crv` in JWT protected header | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 3.1 | Remove `crv` from RFC 7515 JWS protected header; preserve `Ed25519` in JWKS. | **VERIFIED.** Header contains only standard parameters (`alg`, `typ`, `kid`). Tested in Node.js suite. | None. |
| **V3.4-11** | Incomplete worker verification invariant | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 3.1 | Formulate tripartite invariant: $D_{\text{JWT}} = D_{\text{DB}} = \text{SHA256}(\text{JCS}(B_{\text{DB}}))$. | **VERIFIED.** Fully formulated with explicit component definitions and abort conditions. | Must be enforced in Phase 2.5 worker implementation. |
| **V3.4-12** | Missing argument recomputation invariant | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 3.1 | Require worker to recompute argument digest: $A_{\text{EXEC}} = A_{\text{JWT}} = A_{\text{DB}}$. | **VERIFIED.** Fully formulated with RFC 8785 canonical argument serialization. | Implementation must enforce before tool dispatch. |
| **V3.4-17** | Conflicting 30-column approval schema inventories | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 4.1 | Reconcile schema table to authoritative 30 columns across all documents. | **VERIFIED.** Exactly 30 columns categorized into 4 mutually exclusive groups. | Schema migration deferred to Phase 2.5 implementation. |
| **V3.4-19** | Idempotency constraint vs procedure usage mismatch | `PHASE_2_5_V3_4_1_ARCHITECTURE.md` Section 4.2 | Align table constraint name `uq_approvals_tenant_idempotency` with procedure `ON CONFLICT ON CONSTRAINT`. | **VERIFIED.** Procedure explicitly specifies `ON CONFLICT ON CONSTRAINT uq_approvals_tenant_idempotency DO NOTHING`. | Requires PostgreSQL execution to verify syntax. |

---

## 2. Review Gate Tracking

- **Current Decision:** `HOLD — NOT APPROVED YET`
- **Application Modifications:** `0` files modified under `app/`.
- **Database Modifications:** `0` Alembic migrations created/executed.
- **Track 2 / Track 3:** Strictly blocked until independent review accepts V3.4.1 and authorizes progression.

# AgentOps Phase 2.5 — Track 1 V3.4 Finding Traceability Matrix

**Document Version:** 3.4  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Comprehensive Traceability of Findings T1-R01 through T1-R21, V3.1-V3.3 Refinements, and V3.4 Targeted Remediations

---

## 1. Master Traceability Matrix

| Finding ID | Finding Description | Corrected Specification Section | Required Verification | Actual Verification Status | Remaining Limitation / Blocker |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **V3.4-01** | Git status & source integrity overclaim | `PHASE_2_5_V3_4_VERIFICATION_REPORT.md` Section 4.2 | Verify Git status output honestly; disclose lack of `.git` repository. | **VERIFIED.** Exit code 1 documented (`fatal: not a git repository`). | Git unavailable; source integrity not trackable via Git. |
| **V3.4-02** | Confused `alembic heads` with `alembic current` | `PHASE_2_5_V3_4_VERIFICATION_REPORT.md` Section 4.3 | Distinguish script head from database applied revision. | **VERIFIED.** Script head `881bcb83d7fa` verified via `alembic heads`. `alembic current` marked UNVERIFIED / NOT CONNECTED. | Live PostgreSQL connection required to verify applied database revision. |
| **V3.4-03** | PostgreSQL test misclassification | `PHASE_2_5_V3_4_VERIFICATION_REPORT.md` Section 4.1 | Classify 0 executed database tests as BLOCKED / NOT EXECUTED. | **VERIFIED.** Database test status explicitly set to `BLOCKED / NOT EXECUTED`. | Requires provisioning PostgreSQL 14+ engine. |
| **V3.4-04** | Actor/tool test count mismatch (14 vs 17) | `PHASE_2_5_V3_4_VERIFICATION_REPORT.md` Section 3.6 | Reconcile test functions, test cases, and assertions. | **VERIFIED.** Breakdown documented: 4 Test Functions, 17 distinct test cases/assertions, all 17 passing. | Concurrency logic verified in Python simulation; live PostgreSQL locks unexecuted. |
| **V3.4-05** | Verification claims unsupported by command output | `PHASE_2_5_V3_4_VERIFICATION_REPORT.md` Section 2, 3 | Audit every claim against direct tool execution outputs. | **VERIFIED.** All 73 passing tests supported by direct runtime command outputs. | Database assertions marked as specification requirements. |
| **V3.4-06** | JWT audience conflict (`agentops-worker-runtime` vs `agentops-postgres`) | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 2.3 | Establish single authoritative audience and explain recipient role. | **VERIFIED.** Authoritative audience: `agentops-worker-runtime`. Reconciled in architecture, JS test, and report. | None. PostgreSQL does not consume JWTs. |
| **V3.4-07** | JWT `typ` and `kid` inconsistency across documents | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 2.3 | Unify `typ: "agentops-tool-auth+jwt"` and `kid: "kms-gw-key-2026-v1"`. | **VERIFIED.** Reconciled across architecture, Node.js suite, and verification report. | None. |
| **V3.4-08** | Inappropriate `crv` in JWT protected header | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 2.3 | Remove `crv` from RFC 7515 JWS protected header; preserve `Ed25519` in JWKS. | **VERIFIED.** Header contains only standard parameters (`alg`, `typ`, `kid`). Tested in Node.js suite. | None. |
| **V3.4-09** | Expired March 2026 timestamps in JWT example | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 2.3 | Use active illustrative November 2026 timestamps or explicit placeholders. | **VERIFIED.** Configured `iat: 1795000000` (Nov 20, 2026) and `exp: 1795000300`. Dynamic test uses `Date.now()`. | None. |
| **V3.4-10** | Empty SHA-256 binding digest in JWT example | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 2.3 | Compute exact canonical 12-key SHA-256 digest for example vector. | **VERIFIED.** Canonical Vector 6 calculated: `a30c5b45793d1de39000b3c0eebd7cf4498f7e199dc173d8e8b5dc45db1f1050`. | None. |
| **V3.4-11** | Incomplete worker verification invariant | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 3.1 | Formulate tripartite invariant: $D_{\text{JWT}} = D_{\text{DB}} = \text{SHA256}(\text{JCS}(B_{\text{DB}}))$. | **VERIFIED.** Fully formulated with explicit component definitions and abort conditions. | Must be enforced in Phase 2.5 worker implementation. |
| **V3.4-12** | Missing argument recomputation invariant | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 3.2 | Require worker to recompute argument digest: $A_{\text{EXEC}} = A_{\text{JWT}} = A_{\text{DB}}$. | **VERIFIED.** Fully formulated with RFC 8785 canonical argument serialization. | Implementation must enforce before tool dispatch. |
| **V3.4-13** | Worker database access contradiction | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 3.3 | Specify narrow `SECURITY DEFINER` function without granting table `SELECT`. | **VERIFIED.** Defined `agentops.claim_and_fetch_approval_context`; table `SELECT` remains strictly revoked for `agentops_worker`. | Stored function DDL must be tested on live PostgreSQL. |
| **V3.4-14** | Distributed token replay vulnerability (stateless `jti`) | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 3.4 | Define persistent atomic database token replay table with primary key uniqueness. | **VERIFIED.** Defined `agentops.token_consumption_registry` with `PRIMARY KEY (token_id)`. | Live table DDL and unique violation testing required. |
| **V3.4-15** | Undefined client nonce lifecycle | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 2.2 | Specify nonce entropy (128-bit), scope `(tenant, actor, nonce)`, 15m window, and replay rejection. | **VERIFIED.** Defined `client_request_nonces` table with atomic `INSERT ... ON CONFLICT DO NOTHING`. | Live testing on gateway database. |
| **V3.4-16** | Unrealistic network-partition & drop assumptions | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 3.5 | Clarify non-instantaneous drop detection; classify uncertain commits as `UNCERTAIN` requiring idempotent query. | **VERIFIED.** Distributed network partition semantics explicitly documented. | Network partition testing required in end-to-end integration. |
| **V3.4-17** | Conflicting 30-column approval schema inventories | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 4.1 | Reconcile schema table to authoritative 30 columns across all documents. | **VERIFIED.** Exactly 30 columns categorized into 4 mutually exclusive groups. | Schema migration deferred to Phase 2.5 implementation. |
| **V3.4-18** | Schema inventory consistency across deliverables | All V3.4 Documents | Standardize the 30-column inventory across architecture, report, and changelog. | **VERIFIED.** Standardized table present in V3.4 Architecture and Verification Report. | None. |
| **V3.4-19** | Idempotency constraint vs procedure usage mismatch | `PHASE_2_5_V3_4_ARCHITECTURE.md` Section 4.2, 4.3 | Align table constraint name `uq_approvals_tenant_idempotency` with procedure `ON CONFLICT ON CONSTRAINT`. | **VERIFIED.** Procedure explicitly specifies `ON CONFLICT ON CONSTRAINT uq_approvals_tenant_idempotency DO NOTHING`. | Requires PostgreSQL execution to verify syntax. |
| **V3.4-20** | Finding traceability matrix mapping completeness | `PHASE_2_5_V3_4_FINDING_TRACEABILITY.md` Section 1 | Map every finding to specification section, required verification, actual status, and limitations. | **VERIFIED.** Complete master matrix compiled. | None. |

---

## 2. Review Tracking & Traceability to Prior Rounds

| Round | Focus Area | Resolution Status in V3.4 |
| :--- | :--- | :--- |
| **T1-R01 to T1-R12** | Core Integrity, Canonicalization, Check Constraints, Table Immutability | Preserved and integrated into V3.4 specification. |
| **T1-R13 to T1-R21** | PostgreSQL 10+ operators, client/gateway signature split, mTLS roles, row locking, tool deprecation | Preserved and reconciled into V3.4 architecture. |
| **V3.1 - V3.3** | Stable external idempotency key, caller transaction ownership, honest testing claims | Preserved and clarified in V3.4 architecture. |
| **V3.4 Targeted** | 20 specific consistency, evidence, and security invariant findings | **100% Resolved in V3.4 Deliverables.** |

---

## 3. Current Project State

- **Current Decision:** `HOLD — NOT APPROVED YET`
- **Application Modifications:** `0` files modified under `app/`.
- **Database Modifications:** `0` Alembic migrations created/executed.
- **Track 2 / Track 3:** Strictly blocked until independent review accepts V3.4 and authorizes progression.

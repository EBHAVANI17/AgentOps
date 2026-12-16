# AgentOps Phase 2.5 — Track 1 V3.4.2 Finding Traceability Matrix

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Traceability Matrix for V3.4.2 Dispatcher-Mediated Architecture, Critical Authorization Findings, and Attack Scenarios

---

## 1. Master Finding Traceability Matrix

| Finding ID | Severity | V3.4.1 Status | V3.4.2 Proposed Resolution | Architecture Section | Required Evidence | Resolution Classification | Remaining Limitations / Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **V342-01** | **Critical** | Worker impersonation in `claim_and_fetch_approval_context` (caller-supplied UUIDs). | **Eliminated worker DB access.** Workers have zero PostgreSQL credentials. Dispatcher (TCB) claims work and assigns to worker. | Section 1, 2, 3 | Architecture design & network firewall rules. | **RESOLVED IN DESIGN.** (Attack vector mathematically eliminated). | Requires future integration test proving firewall blocks worker port 5432. |
| **V342-02** | **Critical** | Unverified `p_token_id` parameter (no cryptographic binding to claim). | **Eliminated.** Stored procedure no longer accepts caller token IDs. Gateway KMS mints envelope binding `jti` directly to `approval_id`. | Section 4, 5 | Architecture design & envelope verification. | **RESOLVED IN DESIGN.** | Envelope verification tested in Node.js; live DB binding awaits PG tests. |
| **V342-03** | **High** | JWT assertion missing `approval_id` claim. | Added mandatory `approval_id` claim to Gateway KMS JWT envelope ($M_{\text{gateway}}$). | Section 5.1 | Inspect JWT claim schema & test fixtures. | **RESOLVED IN DESIGN.** | JWT fixture updated in doc; test runner script preserved. |
| **V342-04** | **High** | JWT assertion missing `assigned_worker_id` claim. | Added mandatory `assigned_worker_id` claim. Worker runtime asserts container ID matches claim before executing. | Section 5.1, 5.2 | Inspect JWT claim schema & worker pre-exec checks. | **RESOLVED IN DESIGN.** | Worker runtime enforcement must be verified in Phase 2.5 implementation. |
| **V342-05** | **High** | Table owner automatically bypasses RLS in PostgreSQL. | Applied `FORCE ROW LEVEL SECURITY` to `approvals` and `approval_outbox`. Enforced mandatory procedural `tenant_id` predicates. | Section 7.2 | Future PostgreSQL RLS bypass integration test. | **SPECIFIED (Design Control).** | Requires active PostgreSQL engine to verify `FORCE RLS` behavior. |
| **V342-06** | **High** | Discrepancy between architecture roles and frozen bootstrap. | Preserved Phase 2.4 bootstrap. Dispatcher connects as existing `agentops_runtime` over mTLS. Dedicated role deferred to Track 3. | Section 3.1 | Inspect `scripts/bootstrap_db_roles.py`. | **RESOLVED IN DESIGN.** | Dedicated dispatcher role deferred to future authorized migration. |
| **V342-07** | **High** | Stranded executions on dispatcher crash (premature consumption). | Outbox multi-stage lifecycle (`claimed → dispatched → acknowledged → executing → completed`) with 60s leases and atomic retry. | Section 4.1, 4.3 | Concurrency lease expiration and recovery test. | **SPECIFIED (Design Control).** | Multi-dispatcher crash simulation requires future integration environment. |
| **V342-08** | **High** | Duplicate delivery and message replay risks. | Worker inspects `jti` and deduplicates in-flight execution; external tool calls use stable $K_{\text{ext}}$ without attempt number. | Section 4.4, 5.1 | External idempotency key stability test (passed in scratch suite). | **RESOLVED IN DESIGN & SIMULATION.** | End-to-end distributed worker deduplication requires live runtime test. |
| **V342-09** | **High** | Untrusted worker result forgery and unauthenticated completion. | Worker produces signed result $S_{\text{result}}$; Result Ingestion API verifies signature and binds result to `approval_id`. | Section 6.2, 6.3 | Result signature verification test. | **SPECIFIED (Design Control).** | Ingestion service implementation deferred to Phase 2.5 application phase. |
| **V342-10** | **Medium** | Nonce sliding window ambiguity. | Formulated fixed issuance-based validity window ($T_{\text{client}} \pm \Delta T$); scoped PK by `(tenant_id, actor_type, actor_id, nonce)`. | Section 2.1 (V3.4.1 carry-over) | Nonce validation formula & table schema. | **RESOLVED IN DESIGN.** | Gateway integration test required in application phase. |
| **V342-11** | **Medium** | JWT timestamp prose error (described as Nov 20). | Corrected prose: `1795000000` is Wednesday Nov 18, 2026 11:06:40 UTC. Labeled static fixture; corrected byte length to 642. | Section 5.1 | Inspect documentation text & Python hash script. | **RESOLVED & VERIFIED.** | None. |
| **V342-12** | **Blocking** | Zero PostgreSQL integration tests executed. | Maintained honest reporting: 0 DB tests executed; status remains `BLOCKED / NOT EXECUTED`. Formulated 10-point PG test suite. | Section 8, 10 | Live execution of `scratch/test_track1_db_invariants.sql`. | **BLOCKED (No PG Engine on Host).** | Requires provisioning a disposable PostgreSQL 14+ database instance. |

---

## 2. 14-Point Attack Analysis Traceability

| Attack ID | Attack Description | Architectural Prevention Invariant | Resolution Status |
| :---: | :--- | :--- | :--- |
| **ATT-01** | Cross-tenant approval execution | Worker has no DB access; Dispatcher verifies tenant equality before emitting envelope. | **RESOLVED IN DESIGN** |
| **ATT-02** | Worker UUID impersonation | Worker has no DB route; Dispatcher assigns work; worker cannot choose identity. | **RESOLVED IN DESIGN** |
| **ATT-03** | Execution envelope replay | Unique `jti` checked against outbox state; expired tokens rejected ($>300\text{s}$). | **RESOLVED IN DESIGN** |
| **ATT-04** | Approval ID tampering | Gateway KMS Ed25519 signature covers `approval_id`; tampering breaks signature. | **RESOLVED IN DESIGN** |
| **ATT-05** | Tool arguments tampering | Worker recomputes `SHA-256(JCS(args))` and compares to signed digest. | **RESOLVED IN DESIGN** |
| **ATT-06** | Misdirected worker assignment | Worker verifies local container ID $\equiv$ `claims["assigned_worker_id"]`. | **RESOLVED IN DESIGN** |
| **ATT-07** | Result payload forgery | Result Ingestion API verifies Worker Ed25519 signature against registry. | **RESOLVED IN DESIGN** |
| **ATT-08** | Dispatcher crash before delivery | Outbox claim lease expires in 60s; another dispatcher reclaims outbox item. | **RESOLVED IN DESIGN** |
| **ATT-09** | Dispatcher duplicate publish | Worker runtime deduplicates based on `jti`; ignores duplicate messages. | **RESOLVED IN DESIGN** |
| **ATT-10** | Concurrent dispatcher claim race | Atomic `SELECT ... FOR UPDATE SKIP LOCKED` inside stored procedure. | **RESOLVED IN DESIGN** |
| **ATT-11** | Search path shadowing | Procedure pins `SET search_path = pg_catalog, public, pg_temp;`. | **RESOLVED IN DESIGN** |
| **ATT-12** | Table owner RLS bypass | `FORCE ROW LEVEL SECURITY` enabled; explicit `tenant_id` predicate required. | **RESOLVED IN DESIGN** |
| **ATT-13** | Revoked KMS key usage | Workers cache JWKS for 60s; KMS revocation bounds validity to $\le 60\text{s}$. | **RESOLVED IN DESIGN** |
| **ATT-14** | Expired lease execution overrun | Stable external idempotency key ($K_{\text{ext}}$) prevents duplicate external side effects. | **RESOLVED IN DESIGN** |

---

## 3. Project Status & Gate Assessment

- **Current Decision:** `HOLD — NOT APPROVED YET`
- **Application Modifications:** `0` files modified under `app/`.
- **Database Modifications:** `0` Alembic migrations created/executed.
- **Track 2 & Track 3:** Strictly blocked until independent review accepts V3.4.2 architecture and authorizes PostgreSQL verification.

# AgentOps Phase 2.5 — Track 1 V3.4.4 Finding Traceability Matrix
## Traceability Matrix for Findings C01–C14 and Attack Scenarios ATT-01–ATT-18

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Traceability Matrix for V3.4.4 Dispatcher Authentication, Fencing, and Transactional Outbox Controls  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Master Finding Traceability Matrix (C01–C14)

| Finding ID | Severity | V3.4.3 Status | V3.4.4 Proposed Resolution | Architecture Section | Required Evidence | Resolution Classification | Remaining Limitations / Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C01** | **Critical** | Derived from `CURRENT_USER` (erroneous in `SECURITY DEFINER`). | **Updated to `SESSION_USER`.** Stored procedure checks `SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'`. | Section 2.1, 5 | PostgreSQL mTLS mapping configuration & connection test. | **PROPOSED (Design Control)** | `agentops_dispatcher` role does not exist in Phase 2.4; requires Phase 2.5 migration. |
| **C02** | **Critical** | Partial outbox-to-approval equality checks. | **Exhaustive 12-point invariant check.** Procedure asserts equality across all 12 approval and snapshot attributes. | Section 4.2, 5 | Stored procedure execution & tamper test cases. | **PROPOSED (Design Control)** | Requires active PostgreSQL engine to verify row locking and equality checks. |
| **C03** | **Critical** | Monotonic generation counter defined, but worker fencing unelaborated. | **Three-Tier Fencing Architecture.** Detail database, worker runtime (watchdog + SIGKILL), and external side-effect fencing. | Section 6.1–6.3 | Fencing token test in distributed runtime. | **PROPOSED (Design Control)** | Fencing logic must be implemented in Worker Runtime and Result Ingestion API. |
| **C04** | **High** | Five identifiers listed, but worker storage schemas unspecified. | **Durable Deduplication Store.** Defined local RocksDB/in-memory schema and step-by-step deduplication logic. | Section 7.1–7.3 | Worker deduplication unit test & unique DB constraint. | **PROPOSED (Design Control)** | Runtime deduplication must be enforced in Phase 2.5 application phase. |
| **C05** | **High** | V3.4.2 described RLS as "applied", contradicting zero-DDL boundary. | **Corrected evidence labels.** Classified all proposed RLS controls as `PROPOSED — NOT IMPLEMENTED OR DATABASE-VERIFIED`. | Section 8 | Documentation audit against database state. | **RESOLVED IN DOCUMENTATION** | None. Labeling accurately reflects unexecuted state. |
| **C06** | **High** | Function owned by `agentops_db_owner`, table-owner RLS bypass noted. | **Procedural Tenant Equality.** Explicit `tenant_id` check in SQL predicates + `FORCE ROW LEVEL SECURITY`. | Section 5, 8 | Database privilege audit on live PostgreSQL. | **PROPOSED (Design Control)** | Requires active PostgreSQL engine to verify owner RLS bypass denial. |
| **C07** | **High** | Outbox delivery protocol outlined. | **End-to-End Delivery Protocol.** Step-by-step transaction boundaries, crash recovery, and result ingestion. | Section 6, 7 | End-to-end integration test across failure modes. | **PROPOSED (Design Control)** | Requires multi-container integration environment. |
| **C08** | **High** | Parameter validation for lease duration bounded. | **Hardened Input Validation.** Bounded $10 \le \text{lease} \le 300\text{s}$; concurrent revocation detection. | Section 5 | Stored procedure boundary tests. | **PROPOSED (Design Control)** | Requires active PostgreSQL engine to test SQL exceptions. |
| **C09** | **Critical** | Used `CURRENT_USER` inside `SECURITY DEFINER` (evaluated to function owner). | **Replaced with `SESSION_USER`.** Asserts `SESSION_USER = 'agentops_dispatcher'`; records `SESSION_USER` as claimer. | Section 2.1–2.3, 5 | PostgreSQL `SECURITY DEFINER` test under separate roles. | **PROPOSED (Design Control)** | Blocked by absence of PostgreSQL engine and non-existent `agentops_dispatcher` role. |
| **C10** | **Critical** | Raised `EXCEPTION` after updating status to `'failed'`, rolling back the update. | **Durable In-Band Failure Recording.** Outbox updated to `'failed'` with `failure_reason`; returned cleanly without rollback. | Section 4.1, 5 | Transaction commit test asserting `'failed'` persists in DB. | **PROPOSED (Design Control)** | Requires active PostgreSQL engine to verify durable commit. |
| **C11** | **High** | Workload identity for dispatcher lacked operational lifecycle specification. | **Dispatcher Workload Architecture.** Specified SPIFFE ID, X.509 SVID rotation (30m), dedicated pool, and role matrix. | Section 3.1–3.3 | SPIFFE/SPIRE agent test & mTLS validation. | **PROPOSED (Design Control)** | Requires deployment of SPIRE infrastructure. |
| **C12** | **High** | Approval-to-execution relational binding omitted several metadata checks. | **Complete 12-Attribute Binding Matrix.** Formally specified and implemented in PL/pgSQL claim procedure. | Section 4.2, 5 | Invariant mismatch tamper test cases. | **PROPOSED (Design Control)** | Requires active PostgreSQL engine. |
| **C13** | **High** | Side-effect fencing across external third-party providers was unclassified. | **Provider Capability Classification.** Defined Class A ($K_{\text{ext}}$ invariant), Class B (ETags), and Class C (mitigation). | Section 6.3 | Idempotency simulation across retries. | **PROPOSED (Design Control)** | External provider integration test. |
| **C14** | **High** | Deduplication lacked durable worker storage specification. | **Durable Worker Deduplication Architecture.** Defined worker execution table, replay check, and unique DB index. | Section 7.2, 7.3 | Multi-attempt replay simulation. | **PROPOSED (Design Control)** | Worker runtime implementation deferred to Phase 2.5. |

---

## 2. 18-Point Attack Scenario Traceability (ATT-01–ATT-18)

| Attack ID | Threat Scenario | Architectural Prevention Invariant | Expected Outcome | Classification |
| :---: | :--- | :--- | :--- | :--- |
| **ATT-01** | Caller spoofs dispatcher identity in SQL | Procedure inspects `SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'`. | Rejected with `UNAUTHORIZED_CALLER` (`42501`). | **PROPOSED** |
| **ATT-02** | Gateway calls dispatch claim function | `EXECUTE` revoked from `agentops_runtime`; granted only to `agentops_dispatcher`. | Rejected with `42501 (insufficient_privilege)`. | **PROPOSED** |
| **ATT-03** | Worker attempts direct DB connection | Workers have zero DB credentials; firewall drops port 5432 from worker subnet. | Network connection dropped. | **DOCUMENTED** |
| **ATT-04** | Outbox tenant diverges from approval tenant | Procedure detects `tenant_id` mismatch; durably updates outbox to `'failed'`. | Durably marked `'failed'`; no transaction rollback. | **PROPOSED** |
| **ATT-05** | Outbox execution ID diverges from approval | Procedure detects `execution_id` mismatch; durably updates outbox to `'failed'`. | Durably marked `'failed'`; no transaction rollback. | **PROPOSED** |
| **ATT-06** | Approval revoked during claim transaction | Row locked `FOR UPDATE`; procedure detects `status != 'approved'`. | Outbox marked `'cancelled'`; no dispatch envelope. | **PROPOSED** |
| **ATT-07** | Concurrent dispatchers race to claim same item | `SELECT ... FOR UPDATE SKIP LOCKED` inside stored procedure. | Exactly one dispatcher claims; second skips item. | **PROPOSED** |
| **ATT-08** | Stale worker executes after lease expired | Re-claim increments `assignment_generation`; old worker heartbeat rejected. | Old worker receives `SIGTERM` followed by `SIGKILL`. | **PROPOSED** |
| **ATT-09** | Stale worker submits result after reassignment | Result Ingestion API asserts generation matches active outbox generation. | Rejected with `FENCED_GENERATION_REJECTED`. | **PROPOSED** |
| **ATT-10** | Dispatcher crashes post-publication | Lease expires in 60s; second dispatcher reclaims, increments generation. | Worker deduplicates by `execution_id`. | **PROPOSED** |
| **ATT-11** | Duplicate message publication | Worker runtime checks local in-flight `execution_id`. | Worker returns duplicate ACK; skips second execution. | **PROPOSED** |
| **ATT-12** | Worker receives new JTI for active execution | Worker deduplicates by `execution_id`, ignoring new token if active/done. | Deduplicated; cached result returned. | **PROPOSED** |
| **ATT-13** | Worker identity is spoofed | Dispatcher validates SPIFFE x509 SVID against assigned worker ID in envelope. | TLS handshake rejected. | **PROPOSED** |
| **ATT-14** | Worker result payload is forged | Result Ingestion API cryptographically verifies $S_{\text{result}}$ using worker key. | Rejected with `INVALID_WORKER_SIGNATURE`. | **PROPOSED** |
| **ATT-15** | PUBLIC role invokes claim function | `REVOKE ALL ON FUNCTION ... FROM PUBLIC;`. | Rejected with `42501 (insufficient_privilege)`. | **PROPOSED** |
| **ATT-16** | Table owner RLS bypass occurs | `FORCE ROW LEVEL SECURITY` specified; explicit `tenant_id` predicate required. | Query fails closed if tenant mismatches. | **PROPOSED** |
| **ATT-17** | Temporary object shadows approvals table | Procedure pins `search_path = pg_catalog, public, pg_temp;`. | Resolves strictly to `public.approvals`. | **PROPOSED** |
| **ATT-18** | Caller passes negative or excessive lease | Procedure asserts $10 \le \text{lease} \le 300$ seconds. | Rejected with `INVALID_LEASE_DURATION` (`22023`). | **PROPOSED** |

---

## 3. Project Status & Gate Assessment

- **Current Status:** **`HOLD — NOT APPROVED YET`**
- **Application Modifications:** `0` files modified under `app/`.
- **Database Modifications:** `0` Alembic migrations created/executed.
- **Track 2 & Track 3:** Strictly blocked until independent review accepts V3.4.4 architecture and authorizes live database testing.

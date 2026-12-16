# AgentOps Phase 2.5 — Track 1 V3.4.3 Finding Traceability Matrix

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED YET`)  
**Scope:** Traceability Matrix for V3.4.3 Dispatcher Authentication, Fencing, and Transactional Outbox Controls

---

## 1. Master Finding Traceability Matrix

| Finding ID | Severity | V3.4.2 Status | V3.4.3 Proposed Resolution | Architecture Section | Required Evidence | Resolution Classification | Remaining Limitations / Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C01** | **Critical** | Dispatcher identity was caller-controlled (`p_dispatcher_identity TEXT`). | **Removed parameter.** Identity derived from PostgreSQL TLS client cert (`CURRENT_USER = 'agentops_dispatcher'`). | Section 2.1, 3.3 | PostgreSQL mTLS mapping configuration & connection test. | **PROPOSED (Design Control).** | `agentops_dispatcher` role does not exist in Phase 2.4; requires Phase 2.5 migration. |
| **C02** | **Critical** | Outbox claim omitted explicit `tenant_id` and `execution_id` equality checks. | **Enforced strict equality.** Procedure asserts `tenant_id`, `execution_id`, and payload digests match with row `FOR UPDATE` lock. | Section 3.1, 3.3 | Stored procedure execution & tamper test cases. | **PROPOSED (Design Control).** | Requires active PostgreSQL engine to verify row locking and equality checks. |
| **C03** | **Critical** | Lease expiry allowed stale workers to execute without fencing. | **Monotonic assignment generation.** Outbox maintains `assignment_generation`. Stale worker heartbeats and results are fenced and rejected. | Section 3.2, 5.1 | Fencing token test in distributed runtime. | **PROPOSED (Design Control).** | Fencing logic must be implemented in Worker Runtime and Result Ingestion API. |
| **C04** | **High** | Retries generating new `jti` could cause duplicate worker execution. | **Separated identifiers.** `execution_id` is stable; `jti` is single-use token. Worker deduplicates by `execution_id`; DB enforces result uniqueness. | Section 4.1, 4.2 | Worker deduplication unit test & unique DB constraint. | **PROPOSED (Design Control).** | Runtime deduplication must be enforced in Phase 2.5 application phase. |
| **C05** | **High** | V3.4.2 described RLS as "applied", contradicting zero-DDL boundary. | **Corrected evidence labels.** Classified all proposed RLS controls as `PROPOSED — NOT IMPLEMENTED OR DATABASE-VERIFIED`. | Section 7.1, 7.2 | Documentation audit against database state. | **RESOLVED IN DOCUMENTATION.** | None. Labeling accurately reflects unexecuted state. |
| **C06** | **High** | SECURITY DEFINER ownership and table-owner RLS bypass unresolved. | **Hardened ownership contract.** Function owned by `agentops_db_owner`. `FORCE RLS` specified; explicit `tenant_id` predicates mandated. | Section 7.2, 7.3 | Database privilege audit on live PostgreSQL. | **PROPOSED (Design Control).** | Requires active PostgreSQL engine to verify owner RLS bypass denial. |
| **C07** | **High** | Dispatcher function did not establish complete outbox protocol. | **Formulated complete 10-step protocol.** Detailed state transitions, crash recovery, lease bounds, ACK handling, and result ingestion. | Section 5.1 | End-to-end integration test across failure modes. | **PROPOSED (Design Control).** | Requires multi-container integration environment. |
| **C08** | **High** | Missing claim function validation (lease bounds, revocation). | **Hardened input validation.** Bounded `p_lease_duration_seconds` ($10-300\text{s}$); added concurrent revocation detection (`cancelled`). | Section 3.3 | Stored procedure boundary tests. | **PROPOSED (Design Control).** | Requires active PostgreSQL engine to test SQL exceptions. |
| **SEC-01** | **High** | Container ID (`worker-pool-node-042`) was self-asserted. | **Workload Identity (SPIFFE/SPIRE).** Workers authenticate via x509 SVID credentials; Dispatcher verifies SAN URI matches assigned worker. | Section 6.1 | SPIRE agent integration & certificate verification. | **PROPOSED (Design Control).** | Requires deployment of SPIFFE/SPIRE infrastructure in Kubernetes cluster. |
| **SEC-02** | **High** | Worker result authenticity and verification unspecified. | **Signed Result Envelope.** Worker signs binary envelope ($M_{\text{result}}$) with $K_{\text{worker-priv}}$; Result Ingestion API verifies signature. | Section 6.2, 6.3 | Result signature verification test. | **PROPOSED (Design Control).** | Result ingestion service implementation deferred to Phase 2.5 application phase. |

---

## 2. 18-Point Attack Scenario Traceability

| Attack ID | Threat Scenario | Architectural Prevention Invariant | Expected Outcome | Classification |
| :---: | :--- | :--- | :--- | :--- |
| **ATT-01** | Caller spoofs dispatcher identity in SQL | `p_dispatcher_identity` removed; identity derived from `CURRENT_USER`. | Rejected with `UNAUTHORIZED_CALLER` (`42501`). | **PROPOSED** |
| **ATT-02** | Gateway calls dispatch claim function | `EXECUTE` revoked from `agentops_runtime`; granted only to `agentops_dispatcher`. | Rejected with `42501 (insufficient_privilege)`. | **PROPOSED** |
| **ATT-03** | Worker attempts direct DB connection | Workers have zero DB credentials; firewall drops port 5432 from worker subnet. | Network connection dropped. | **DOCUMENTED** |
| **ATT-04** | Outbox tenant diverges from approval tenant | Procedure asserts `v_approval.tenant_id = v_outbox.tenant_id`. | Rejected with `INTEGRITY_TAMPER` (`23514`). | **PROPOSED** |
| **ATT-05** | Outbox execution ID diverges from approval | Procedure asserts `v_approval.execution_id = v_outbox.execution_id`. | Rejected with `INTEGRITY_TAMPER` (`23514`). | **PROPOSED** |
| **ATT-06** | Approval revoked during claim transaction | Row locked `FOR UPDATE`; procedure detects `status != 'approved'`. | Outbox marked `'cancelled'`; no dispatch envelope. | **PROPOSED** |
| **ATT-07** | Concurrent dispatchers race to claim same item | `SELECT ... FOR UPDATE SKIP LOCKED` inside stored procedure. | Exactly one dispatcher claims; second skips item. | **PROPOSED** |
| **ATT-08** | Stale worker executes after lease expired | Re-claim increments `assignment_generation`; old worker heartbeat rejected. | Old worker receives termination signal. | **PROPOSED** |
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

- **Current Decision:** `HOLD — NOT APPROVED YET`
- **Application Modifications:** `0` files modified under `app/`.
- **Database Modifications:** `0` Alembic migrations created/executed.
- **Track 2 & Track 3:** Strictly blocked until independent review accepts V3.4.3 architecture and authorizes PostgreSQL verification.

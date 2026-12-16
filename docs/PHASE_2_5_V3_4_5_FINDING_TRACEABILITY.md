# AgentOps Phase 2.5 — Track 1 V3.4.5 Finding Traceability Matrix
## Traceability Matrix for Findings C01–C20 and Attack Scenarios ATT-01–ATT-18

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Traceability Matrix for V3.4.5 Dispatcher Authentication, Fencing, and Transactional Outbox Controls  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Master Finding Traceability Matrix (C01–C20)

| Finding ID | Severity | Root Cause in Prior Specification | V3.4.5 Corrective Specification | Architecture Section | Required Evidence | Current Status | Remaining Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C01–C08** | **High/Crit** | Initial worker-direct DB access and procedural parameter flaws. | Transitioned to Model 1 Dispatcher architecture; hardened claim procedure. | Sections 1–8 | Stored procedure & unit test suite. | **DOCUMENTED** | Requires active PostgreSQL engine. |
| **C09** | **Critical** | `CURRENT_USER` used inside `SECURITY DEFINER` evaluated to function owner (`agentops_db_owner`). | Replaced with `SESSION_USER`. Asserts `SESSION_USER = 'agentops_dispatcher'`. | Section 2.1, 6 | PostgreSQL `SECURITY DEFINER` test under separate roles. | **PROPOSED** | Role `agentops_dispatcher` does not exist in Phase 2.4 baseline. |
| **C10** | **Critical** | `RAISE EXCEPTION` after status update caused transaction rollback, undoing failed status. | Stored procedure updates outbox to `'failed'`, returns cleanly without rollback. | Section 4.1, 6 | Transaction commit test asserting `'failed'` persists in DB. | **PROPOSED** | Requires active PostgreSQL engine. |
| **C11** | **High** | Dispatcher workload identity lacked operational lifecycle specification. | Defined SPIFFE ID, X.509 SVID rotation (30m), dedicated pool, and role matrix. | Section 2.2, 3.2 | SPIFFE/SPIRE agent test & mTLS validation. | **PROPOSED** | Requires deployment of SPIRE infrastructure. |
| **C12** | **High** | Approval-to-execution relational binding omitted several metadata checks. | Complete 12-attribute binding matrix implemented in PL/pgSQL claim procedure. | Section 5.1, 6 | Invariant mismatch tamper test cases. | **PROPOSED** | Requires active PostgreSQL engine. |
| **C13** | **High** | Side-effect fencing across external third-party providers was unclassified. | Defined Provider Capability Classes (Class A, B, C) and invariant $K_{\text{ext}}$. | Section 7.3 | Idempotency simulation across retries. | **PROPOSED** | External provider integration test. |
| **C14** | **High** | Deduplication lacked durable worker storage specification. | Defined worker deduplication logic, replay check, and unique DB index. | Section 8.1–8.3 | Multi-attempt replay simulation. | **PROPOSED** | Worker runtime implementation deferred to Phase 2.5. |
| **C15** | **Critical** | `SESSION_USER` confused with individual container identity; pooling unaddressed. | Clarified `SESSION_USER` identifies shared role `agentops_dispatcher`, not pod. Specified PgBouncer pool isolation. Prohibited untrusted GUCs/parameters. | Section 2.1, 2.2 | PgBouncer session vs transaction pool integration test. | **PROPOSED** | Requires PgBouncer and PostgreSQL test setup. |
| **C16** | **Critical** | Assumed PostgreSQL native cert auth validates SPIFFE URI SANs. | Acknowledged PostgreSQL native URI SAN limitation. Specified Envoy mTLS identity proxy and dual-SAN/CN fallback mapping. | Section 3.1–3.3 | Envoy SPIFFE validation test and `pg_ident.conf` CN test. | **PROPOSED** | Requires SPIRE agent and Envoy deployment. |
| **C17** | **Critical** | Failure update claimed to be durable without specifying caller transaction boundary. | Defined caller transaction ownership (`BEGIN` ... `COMMIT`). Clarified `'failed'` is durable only on commit. Documented rollback and crash recovery timelines. | Section 4.1, 4.2 | Transaction crash and rollback simulation tests. | **PROPOSED** | Requires active PostgreSQL engine. |
| **C18** | **High** | Relied solely on column-to-column equality without recomputing digests from payload. | Implemented dynamic in-database SHA-256 digest recomputation from `payload_snapshot`. Established global row-lock acquisition order: `outbox` $\to$ `approvals` $\to$ `results`. | Section 5.1–5.3, 6 | Dynamic digest recomputation test & concurrent lock test. | **PROPOSED** | Requires active PostgreSQL engine. |
| **C19** | **High** | Claimed `SIGTERM`/`SIGKILL` fenced external side-effects; provider capabilities unclassified. | Disclosed that process killing cannot stop in-flight network requests. Defined Provider Classes A, B, C with rules for status checks, timeouts, and operator review. | Section 7.2, 7.3 | Simulated network partition during external call. | **PROPOSED** | Requires mock external provider framework. |
| **C20** | **High** | Assumed persistent worker disk; unique DB result presented as execution guarantee. | Removed persistent disk reliance; defined stateless/ephemeral container crash recovery. Explicitly disclosed unique result row does not prove exactly-once execution. | Section 8.1–8.3 | Ephemeral worker restart and recovery simulation. | **PROPOSED** | Multi-container distributed test environment. |

---

## 2. 18-Point Attack Scenario Traceability (ATT-01–ATT-18)

| Attack ID | Threat Scenario | Architectural Prevention Invariant | Expected Outcome | Classification |
| :---: | :--- | :--- | :--- | :--- |
| **ATT-01** | Caller spoofs dispatcher identity in SQL | Procedure inspects `SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'`. | Rejected with `UNAUTHORIZED_CALLER` (`42501`). | **PROPOSED** |
| **ATT-02** | Gateway calls dispatch claim function | `EXECUTE` revoked from `agentops_runtime`; granted only to `agentops_dispatcher`. | Rejected with `42501 (insufficient_privilege)`. | **PROPOSED** |
| **ATT-03** | Worker attempts direct DB connection | Workers have zero DB credentials; firewall drops port 5432 from worker subnet. | Network connection dropped. | **DOCUMENTED** |
| **ATT-04** | Outbox tenant diverges from approval tenant | Procedure detects `tenant_id` mismatch; durably updates outbox to `'failed'`. | Durably marked `'failed'`; committed cleanly. | **PROPOSED** |
| **ATT-05** | Outbox execution ID diverges from approval | Procedure detects `execution_id` mismatch; durably updates outbox to `'failed'`. | Durably marked `'failed'`; committed cleanly. | **PROPOSED** |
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

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Application Modifications:** `0` files modified under `app/`.
- **Database Modifications:** `0` Alembic migrations created/executed.
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until independent review accepts V3.4.5 architecture and authorizes live database verification.

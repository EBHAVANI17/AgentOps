# AgentOps Phase 2.5 — Track 1 V3.4.6 Finding Traceability Matrix
## Traceability Matrix for Findings C01–C32 and Attack Scenarios ATT-01–ATT-18

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Traceability Matrix for V3.4.6 Dispatcher Authentication, Fencing, and Transactional Outbox Controls  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Master Finding Traceability Matrix (C01–C32)

| Finding ID | Severity | Root Cause in Prior Specification | V3.4.6 Corrective Specification | Architecture Section | Required Evidence | Current Status | Remaining Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C01–C20** | **High/Crit** | Prior authorization, pooling, fencing, and transaction boundary issues. | Remediated in V3.4.3–V3.4.5; hardened in V3.4.6. | Sections 1–10 | Stored procedure & unit test suite. | **DOCUMENTED** | Requires active PostgreSQL engine. |
| **C21** | **Critical** | Database digest check hashed PostgreSQL `jsonb::text`, violating RFC 8785 JCS. | Dual-Boundary Architecture: Gateway stores canonical UTF-8 bytes; DB hashes exact bytes. | Section 2.1–2.2, 11 | Byte-for-byte SHA-256 test against RFC 8785 vectors. | **PROPOSED** | Requires active PostgreSQL engine. |
| **C22** | **Critical** | Execution-binding digest check was a stored-column comparison, not a calculation. | Stored procedure dynamically reconstructs 9-key canonical JSON string and computes SHA-256. | Section 3.1–3.2, 11 | Dynamic binding calculation test across field permutations. | **PROPOSED** | Requires active PostgreSQL engine. |
| **C23** | **Critical** | Unhandled cast exceptions on malformed payloads aborted transactions. | Defensive pre-cast regex validation for UUIDs, SHA-256 digests, and JSONB types. | Section 4.1–4.2, 11 | Malformed payload boundary test cases. | **PROPOSED** | Requires active PostgreSQL engine. |
| **C24** | **Critical** | `assigned_worker_id` only checked for `IS NOT NULL`, allowing unauthorized workers. | Locked cross-reference with `public.system_actors` (active status, tenant, tool authorization). | Section 5.1, 11 | Worker authorization & tenant isolation test. | **PROPOSED** | Requires `system_actors` table and active DB engine. |
| **C25** | **High** | 12-field binding matrix overstated what the SQL actually enforced. | Completed binding matrix with explicit SQL verification of all 12 attributes. | Section 5.2, 11 | Invariant mismatch tamper test suite. | **PROPOSED** | Requires active PostgreSQL engine. |
| **C26** | **High** | Declared lock order across tables lacked transaction inventory and deadlock proof. | Specified universal lock hierarchy (`outbox` $\to$ `approvals` $\to$ `results`) across all 5 transactions. | Section 6.1 | Multi-threaded lock concurrency test. | **PROPOSED** | Requires concurrent TCP database clients. |
| **C27** | **High** | $K_{\text{ext}}$ used raw string concatenation and omitted the arguments digest. | 4-byte big-endian length-prefixed binary tuple bound to `tool_arguments_digest`. | Section 7.1 | Delimiter collision unit test. | **PROPOSED** | Application runtime test. |
| **C28** | **High** | Idempotency guarantees overstated; provider retention limits ignored. | Documented Provider Capability Classes (Class A, B, C), 24h retention limits, and 4h retry cap. | Section 7.2 | Provider mock retention test. | **PROPOSED** | Requires mock provider framework. |
| **C29** | **High** | In-flight process deduplication contradicted stateless/ephemeral worker models. | Disentangled 4 deduplication layers; specified crash recovery via lease expiration and re-claim. | Section 8.1–8.2 | Ephemeral pod crash recovery simulation. | **PROPOSED** | Multi-container runtime test. |
| **C30** | **High** | `ALTER ROLE ... NOLOGIN` does not terminate existing open sessions. | Added `pg_terminate_backend` execution and PgBouncer administrative `PAUSE`/`KILL`. | Section 9 | Role revocation and session kill test. | **PROPOSED** | Requires live PostgreSQL and PgBouncer. |
| **C31** | **High** | Envoy-to-PostgreSQL connection path was unspecified and lacked socket security. | Local UNIX domain socket (`0770`, `postgres:envoy_access`), `peer` authentication, 0 TCP listeners. | Section 10 | Unix socket permission & peer auth test. | **PROPOSED** | Host environment infrastructure test. |
| **C32** | **High** | Claim procedure automatically reclaimed expired Class C non-idempotent operations. | Outbox state machine updated; Class C expired records transition to `ambiguous` (no auto-reclaim). | Section 7.2, 11 | Class C timeout recovery test. | **PROPOSED** | Requires active PostgreSQL engine. |

---

## 2. 18-Point Attack Scenario Traceability (ATT-01–ATT-18)

| Attack ID | Threat Scenario | Architectural Prevention Invariant | Expected Outcome | Classification |
| :---: | :--- | :--- | :--- | :--- |
| **ATT-01** | Caller spoofs dispatcher identity in SQL | Procedure inspects `SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'`. | Rejected with `UNAUTHORIZED_CALLER` (`42501`). | **PROPOSED** |
| **ATT-02** | Gateway calls dispatch claim function | `EXECUTE` revoked from `agentops_runtime`; granted only to `agentops_dispatcher`. | Rejected with `42501 (insufficient_privilege)`. | **PROPOSED** |
| **ATT-03** | Worker attempts direct DB connection | Workers have zero DB credentials; firewall blocks port 5432; TCP disabled. | Network connection dropped. | **DOCUMENTED** |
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
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until independent review accepts V3.4.6 architecture and authorizes live database verification.

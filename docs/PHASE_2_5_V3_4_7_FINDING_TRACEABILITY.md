# AgentOps Phase 2.5 — Track 1 V3.4.7 Finding Traceability Matrix
## Traceability Matrix for Findings C01–C44 and Attack Scenarios ATT-01–ATT-18

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Traceability Matrix for V3.4.7 Dispatcher Authentication, Fencing, and Transactional Outbox Controls  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Master Finding Traceability Matrix (C01–C44)

| Finding ID | Severity | Root Cause in Prior Specification | V3.4.7 Corrective Specification | Architecture Section | Required Evidence | Current Status | Remaining Blockers |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **C01–C32** | **High/Crit** | Initial worker-direct access, JSONB text digest flaw, cast crashes, lock omissions. | Fully addressed in V3.4.3–V3.4.6; hardened in V3.4.7. | Sections 1–10 | Stored procedure & unit test suite. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires live PostgreSQL engine. |
| **C33** | **Critical** | Unescaped SQL string concatenation was not genuinely compliant with RFC 8785 JCS. | Enforced strict POSIX allowlist regexes on all 9 fields, mathematically eliminating RFC 8785 escaping differences. | Section 2.1–2.2, 8 | Byte-for-byte SHA-256 comparison against Gateway JCS. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C34** | **Critical** | Procedure checked `system_actors` row at claim time without establishing assignment provenance. | Introduced `public.approval_worker_assignments` table to lock and verify assignment provenance and generation. | Section 3.1–3.2, 8 | Assignment provenance & authorization tests. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C35** | **Critical** | Expired Class C operations were excluded from auto-claim but never transitioned, stalling indefinitely. | Implemented `reconcile_expired_class_c_outbox()` procedure to transition expired records to `ambiguous`. | Section 4.1 | Automated reconciliation transaction test. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C36** | **Critical** | Fail-closed validation had holes: NULL lease duration passed; NULL columns corrupted generation. | Added explicit `IS NULL` checks, `COALESCE` arithmetic, approval `expires_at IS NULL` check, and payload `approval_id`. | Section 8 | Boundary and null-value fuzzing tests. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C37** | **High** | Declared lock hierarchy omitted `system_actors` and worker assignments table. | Formulated universal 5-table ascending lock order across all 6 system transactions. | Section 5.1 | Multi-session concurrency test suite. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** | Requires active multi-session PostgreSQL harness. |
| **C38** | **High** | $K_{\text{ext}}$ binary encoding was ambiguous; 4-hour retry window cutoff was not enforced in SQL. | Defined 4-byte big-endian binary encoding; enforced strict 4-hour cutoff in claim procedure. | Section 6.1–6.2, 8 | Key encoding test & retry cutoff boundary test. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Application runtime test. |
| **C39** | **High** | Assignment generation was incremented but not bound to worker JWT or verified at ingestion. | Bound generation to Gateway JWT claims; verified generation match in result ingestion UPDATE query. | Section 3.2 | Generation fencing multi-worker race test. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** | Requires multi-container runtime environment. |
| **C40** | **High** | Procedure retrieved approval by ID alone without compound tenant scoping. | Added compound tenant predicate: `WHERE approval_id = ... AND approvals.tenant_id = ...`. | Section 8 | Cross-tenant approval isolation test. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C41** | **High** | Conflation between database role identity (`SESSION_USER`) and individual container instances. | Clarified `SESSION_USER` identifies shared role; instance identity authenticated by Envoy via SPIFFE SVID. | Section 7 | Envoy SPIFFE validation & connection log audit. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** | Requires SPIRE and Envoy deployment. |
| **C42** | **High** | Envoy-to-PostgreSQL local socket trust boundary lacked filesystem and authentication details. | Specified local UNIX socket (`0770`, `postgres:envoy_access`), peer authentication, and 0 TCP listeners. | Section 7 | Socket DAC permissions & peer auth test. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** | Host environment infrastructure test. |
| **C43** | **High** | Called unqualified `digest()` with `public` in search path, vulnerable to shadowing. | Isolated `pgcrypto` into schema `extensions`; pinned search path and qualified `extensions.digest()`. | Section 8 | Search path shadowing attack test. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | Requires active PostgreSQL engine. |
| **C44** | **High** | 12-field binding matrix did not distinguish SQL-verified from component-verified fields. | Reconciled matrix to explicitly document which software component enforces each field check. | Section 9 | Documentation audit against SQL implementation. | **RESOLVED BY SPECIFICATION — not yet runtime verified** | None. Matrix matches SQL implementation. |

---

## 2. 18-Point Attack Scenario Traceability (ATT-01–ATT-18)

| Attack ID | Threat Scenario | Architectural Prevention Invariant | Expected Outcome | Classification |
| :---: | :--- | :--- | :--- | :--- |
| **ATT-01** | Caller spoofs dispatcher identity in SQL | Procedure inspects `SESSION_USER IS DISTINCT FROM 'agentops_dispatcher'`. | Rejected with `UNAUTHORIZED_CALLER` (`42501`). | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-02** | Gateway calls dispatch claim function | `EXECUTE` revoked from `agentops_runtime`; granted only to `agentops_dispatcher`. | Rejected with `42501 (insufficient_privilege)`. | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-03** | Worker attempts direct DB connection | Workers have zero DB credentials; firewall blocks port 5432; TCP disabled. | Network connection dropped. | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-04** | Outbox tenant diverges from approval tenant | Compound lookup `WHERE approval_id = ... AND tenant_id = ...` fails. | Durably marked `'failed'`; committed cleanly. | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-05** | Outbox execution ID diverges from approval | Procedure detects `execution_id` mismatch; durably updates outbox to `'failed'`. | Durably marked `'failed'`; committed cleanly. | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-06** | Approval revoked during claim transaction | Row locked `FOR UPDATE`; procedure detects `status != 'approved'`. | Outbox marked `'cancelled'`; no dispatch envelope. | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-07** | Concurrent dispatchers race to claim same item | `SELECT ... FOR UPDATE SKIP LOCKED` inside stored procedure. | Exactly one dispatcher claims; second skips item. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** |
| **ATT-08** | Stale worker executes after lease expired | Re-claim increments `assignment_generation`; old worker heartbeat rejected. | Old worker receives `SIGTERM` followed by `SIGKILL`. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** |
| **ATT-09** | Stale worker submits result after reassignment | Result Ingestion API asserts generation matches active outbox generation. | Rejected with `FENCED_GENERATION_REJECTED`. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** |
| **ATT-10** | Dispatcher crashes post-publication | Lease expires in 60s; second dispatcher reclaims, increments generation. | Worker deduplicates by `execution_id`. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** |
| **ATT-11** | Duplicate message publication | Worker runtime checks local in-flight `execution_id`. | Worker returns duplicate ACK; skips second execution. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** |
| **ATT-12** | Worker receives new JTI for active execution | Worker deduplicates by `execution_id`, ignoring new token if active/done. | Deduplicated; cached result returned. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** |
| **ATT-13** | Worker identity is spoofed | Dispatcher validates SPIFFE x509 SVID against assigned worker ID in envelope. | TLS handshake rejected. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** |
| **ATT-14** | Worker result payload is forged | Result Ingestion API cryptographically verifies $S_{\text{result}}$ using worker key. | Rejected with `INVALID_WORKER_SIGNATURE`. | **BLOCKED BY INFRASTRUCTURE VERIFICATION** |
| **ATT-15** | PUBLIC role invokes claim function | `REVOKE ALL ON FUNCTION ... FROM PUBLIC;`. | Rejected with `42501 (insufficient_privilege)`. | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-16** | Table owner RLS bypass occurs | `FORCE ROW LEVEL SECURITY` specified; explicit `tenant_id` predicate required. | Query fails closed if tenant mismatches. | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-17** | Temporary object shadows approvals table | Procedure pins `search_path = pg_catalog, extensions, pg_temp;`. | Resolves strictly to `public.approvals`. | **RESOLVED BY SPECIFICATION — not yet runtime verified** |
| **ATT-18** | Caller passes negative, NULL, or excessive lease | Parameter checked: `p_lease IS NOT NULL AND 10 <= p_lease <= 300`. | Rejected with `INVALID_LEASE_DURATION` (`22023`). | **RESOLVED BY SPECIFICATION — not yet runtime verified** |

---

## 3. Project Status & Gate Assessment

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Application Modifications:** `0` files modified under `app/`.
- **Database Modifications:** `0` Alembic migrations created/executed.
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until independent review accepts V3.4.7 architecture and authorizes live database verification.

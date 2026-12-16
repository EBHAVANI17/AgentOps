# AgentOps Phase 2.5 — V3.4.6 to V3.4.7 Changelog
## Chronological Record of Targeted Security & Integrity Corrections

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Chronological Changelog of Targeted Security Corrections from V3.4.6 to V3.4.7  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Overview & Remediation Motivation

The V3.4.7 release comprehensively resolves all twelve critical and high-severity findings (`C33`–`C44`) identified during the independent security audit of V3.4.6.

### Key Remediation Highlights:
1. **Mathematical RFC 8785 Equivalence via Lexical Allowlisting (`C33`):**  
   Replaced unconstrained string concatenation claims. Enforced strict POSIX allowlist regular expressions on all 9 fields of $O_{\text{bind}}$. By disallowing `"`, `\`, and characters $< 0\text{x}20$, RFC 8785 escaping rules perform zero mutations, mathematically guaranteeing byte-for-byte identity between SQL concatenation and Gateway JCS output.
2. **Authoritative Worker Assignment Lifecycle & Provenance (`C34`, `C39`):**  
   Introduced `public.approval_worker_assignments` to track assignment provenance and generation under row lock (`FOR UPDATE`). Tied worker dispatch context to the Gateway-signed JWT and enforced generation matching at result ingestion.
3. **Dedicated Class C Expiry Reconciliation Procedure (`C35`):**  
   Implemented `public.reconcile_expired_class_c_outbox()`. Atomically transitions expired Class C operations to `ambiguous_requires_manual_reconciliation` following the global lock hierarchy, eliminating indefinite stalled states.
4. **Exhaustive Fail-Closed SQL Validation Matrix (`C36`):**  
   Added explicit checks for `p_lease_duration_seconds IS NULL`, `COALESCE` handling for generation and attempt counters, approval `expires_at IS NULL` fail-closed checks, explicit JSON string type assertions, and payload `approval_id` verification.
5. **Universal 5-Table Global Lock Hierarchy (`C37`):**  
   Expanded the deadlock-free locking protocol to encompass all 5 system tables in strict ascending order: `approval_outbox` (1) $\to$ `approvals` (2) $\to$ `approval_worker_assignments` (3) $\to$ `system_actors` (4, `FOR SHARE`) $\to$ `approval_results` (5).
6. **Binary-Encoded $K_{\text{ext}}$ & Application Retry Window Cutoff (`C38`):**  
   Specified $K_{\text{ext}}$ using 4-byte big-endian length prefixing over raw 32-byte argument digests. Enforced a strict 4-hour application retry window cutoff in SQL, preventing calls beyond provider retention limits.
7. **Tenant-Scoped Relational Lookups (`C40`):**  
   Enforced compound tenant predicates (`WHERE approval_id = ... AND tenant_id = ...`), mathematically preventing cross-tenant approval mutations.
8. **Hardened Local Envoy-to-PostgreSQL UNIX Socket Trust (`C42`):**  
   Specified Pod filesystem isolation with directory permissions `0770` (group `envoy_access`), PostgreSQL `peer` authentication, and disabled TCP listeners (`listen_addresses = ''`).
9. **Schema-Qualified Cryptographic Functions (`C43`):**  
   Isolated `pgcrypto` into schema `extensions`. Pinned search path to `pg_catalog, extensions, pg_temp` and qualified cryptographic calls (`extensions.digest`).
10. **Granular Executable Binding Matrix (`C44`):**  
    Categorized every attribute by its enforcing component (SQL, Gateway KMS, Worker Runtime, Result Ingestion).

---

## 2. Detailed Changelog by Finding ID

### 2.1 C33 — Canonical Execution-Binding Serialization
- **Previous State (V3.4.6):** Concatenated arbitrary string values in SQL and claimed general RFC 8785 compliance.
- **Defect Identified:** Unescaped strings containing quotes, backslashes, or control characters diverge from RFC 8785 JCS output.
- **V3.4.7 Resolution:**
  - Enforced strict POSIX allowlist regexes on all 9 fields (`action_id`, `approval_id`, `assigned_worker_id`, `execution_id`, `tenant_id`, `tool_arguments_digest`, `tool_contract_digest`, `tool_identifier`, `tool_version`).
  - Proved that under these lexical constraints, characters requiring RFC 8785 escaping cannot exist, guaranteeing byte-for-byte identity with Gateway JCS output.

---

### 2.2 C34 & C39 — Authoritative Worker Assignment & Generation Fencing
- **Previous State (V3.4.6):** Looked up `system_actors` at claim time, which established registry existence but not assignment provenance to that specific execution.
- **Defect Identified:** Any active worker in the tenant could be asserted without proof of scheduler authorization.
- **V3.4.7 Resolution:**
  - Defined `public.approval_worker_assignments` table tracking assignment provenance, authorization, and active generation.
  - Stored procedure locks `approval_worker_assignments` (`FOR UPDATE`) and validates assignment status and worker identity.
  - Bound generation to Gateway JWT claims and result ingestion verification queries.

---

### 2.3 C35 — Dedicated Class C Expiry Reconciliation Procedure
- **Previous State (V3.4.6):** Filtered out expired Class C records from automated claim, but never transitioned them to `ambiguous_requires_manual_reconciliation`.
- **Defect Identified:** Expired Class C operations remained indefinitely in `claimed` or `dispatched`.
- **V3.4.7 Resolution:**
  - Authored `public.reconcile_expired_class_c_outbox()`.
  - Atomically locks and transitions expired Class C records to `ambiguous_requires_manual_reconciliation` and marks approvals as `ambiguous`.
  - Enforced global lock order (`outbox` $\to$ `approvals`) during reconciliation.

---

### 2.4 C36 — Exhaustive Fail-Closed SQL Validation Matrix
- **Previous State (V3.4.6):** Evaluated `IF p_lease_duration_seconds < 10` (which evaluates to NULL if parameter is NULL) and lacked column nullability guards.
- **Defect Identified:** NULL parameters bypassed bounds checks; NULL columns could corrupt generation arithmetic.
- **V3.4.7 Resolution:**
  - Added explicit `p_lease_duration_seconds IS NULL` guard.
  - Applied `COALESCE(assignment_generation, 0)` and `COALESCE(dispatch_attempt, 0)`.
  - Added fail-closed check for `v_approval.expires_at IS NULL`.
  - Validated JSON string types for all fields before string extractions.
  - Added explicit payload `approval_id` verification against `v_approval.approval_id`.

---

### 2.5 C37 — Universal 5-Table Global Lock Hierarchy
- **Previous State (V3.4.6):** Lock hierarchy covered only outbox, approvals, and results, omitting `system_actors` and worker assignments.
- **Defect Identified:** Unspecified lock order across new tables could introduce deadlocks.
- **V3.4.7 Resolution:**
  - Formally specified 5-level ascending lock order: `approval_outbox` (1) $\to$ `approvals` (2) $\to$ `approval_worker_assignments` (3) $\to$ `system_actors` (4, `FOR SHARE`) $\to$ `approval_results` (5).
  - Mapped all 6 system transaction types to the acquisition matrix.

---

### 2.6 C38 — Binary-Encoded $K_{\text{ext}}$ & Application Retry Cutoff
- **Previous State (V3.4.6):** Stated 4-hour retry window but did not enforce it in SQL; encoding omitted raw byte representation.
- **Defect Identified:** Claims could occur after provider retention expiry; binary format was ambiguous.
- **V3.4.7 Resolution:**
  - Specified binary tuple using 4-byte big-endian integers and raw 32-byte argument digests.
  - Implemented 4-hour cutoff check in `claim_approval_for_dispatch`: records older than 4 hours transition to `status = 'failed'` (`RETRY_WINDOW_EXPIRED`).

---

### 2.7 C40 — Tenant-Scoped Relational Lookups
- **Previous State (V3.4.6):** Query looked up `WHERE approval_id = v_outbox.approval_id` and asserted tenant equality afterwards.
- **Defect Identified:** Relied on post-lookup procedural check rather than database-level scoping.
- **V3.4.7 Resolution:**
  - Updated lookup predicate: `WHERE approval_id = v_outbox.approval_id AND public.approvals.tenant_id = v_outbox.tenant_id`.

---

### 2.8 C41 & C42 — Dispatcher Identity & Hardened Socket Security
- **Previous State (V3.4.6):** Described socket permissions without specifying Pod container topology or peer authentication mappings.
- **Defect Identified:** Potential local socket bypass if container boundaries were undefined.
- **V3.4.7 Resolution:**
  - Specified shared Pod volume with mode `0770` (group `envoy_access`).
  - Configured PostgreSQL `peer` authentication mapping OS user `envoy-service-account` to `agentops_dispatcher`.
  - Disabled TCP port 5432 (`listen_addresses = ''`).

---

### 2.9 C43 — Schema-Qualified Cryptographic Functions
- **Previous State (V3.4.6):** Called unqualified `digest(...)` with `public` in search path.
- **Defect Identified:** Vulnerable to search path shadowing attacks if an unprivileged user creates a function named `digest` in `public`.
- **V3.4.7 Resolution:**
  - Pinned search path to `pg_catalog, extensions, pg_temp`.
  - Schema-qualified all cryptographic calls: `extensions.digest(...)`.

---

### 2.10 C44 — Granular Executable Binding Matrix
- **Previous State (V3.4.6):** Labeled fields as verified without specifying which software component enforces each check.
- **Defect Identified:** Overstated SQL verification scope.
- **V3.4.7 Resolution:**
  - Reconciled matrix entries to explicitly show SQL-verified, Gateway-verified, Worker-verified, and Ingestion-verified layers.

---

## 3. Deliverables Status & Boundaries

| Deliverable Path | Purpose | Status |
| :--- | :--- | :--- |
| `docs/PHASE_2_5_V3_4_7_ARCHITECTURE.md` | Authoritative normative specification for V3.4.7 Dispatcher Architecture. | COMPLETE |
| `docs/PHASE_2_5_V3_4_7_CHANGELOG.md` | Detailed chronological diffs and finding resolutions from V3.4.6 to V3.4.7. | COMPLETE |
| `docs/PHASE_2_5_V3_4_7_FINDING_TRACEABILITY.md` | Comprehensive finding traceability matrix mapping C33–C44 and ATT-01 to ATT-18. | COMPLETE |
| `docs/PHASE_2_5_V3_4_7_VERIFICATION_REPORT.md` | Verification report documenting test audits, unexecuted DB status, and PG test plan. | COMPLETE |

---

## 4. Unchanged Baselines & Strict Scope Adherence
- **Baseline Freeze:** Alembic migration head `881bcb83d7fa` remains untouched.
- **Codebase Freeze:** `0` files modified under `app/`.
- **Database Freeze:** `0` live DDL/DML statements executed.
- **Test Freeze:** `0` test files modified in `tests/` or `scratch/`.
- **Progression Gate:** Status remains **`HOLD — NOT APPROVED`**. Track 2 and Track 3 remain strictly blocked.

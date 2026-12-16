# AgentOps Phase 2.5 — V3.4.7 to V3.4.8 Changelog
## Chronological Record of Targeted Security & Integrity Corrections

**Document Version:** 1.0  
**Date:** November 18, 2026  
**Status:** READY FOR INDEPENDENT REVIEW (`HOLD — NOT APPROVED`)  
**Scope:** Chronological Changelog of Targeted Security Corrections from V3.4.7 to V3.4.8  
**Frozen Baseline:** Phase 2.4 Alembic Migration Script Head `881bcb83d7fa`  
**Execution Boundary:** Documentation-Only (0 application modifications under `app/`, 0 test modifications, 0 Alembic migrations, 0 live DDL/DML)

---

## 1. Overview & Remediation Motivation

The V3.4.8 release resolves all 13 critical and high-severity findings (`C45`–`C57`) identified during the independent security audit of V3.4.7.

### Key Remediation Highlights:
1. **Bi-Directional Relational Binding Invariants (`C45`):**  
   Added bi-directional comparison between every field in `payload_snapshot` and its corresponding relational column (explicitly including `tenant_id` and `assigned_worker_id`). Pre-validates relational column values against strict allowlist POSIX regular expressions prior to SQL concatenation.
2. **Worker Assignment Provenance & Generation Monotonicity (`C46`):**  
   Defined `public.approval_worker_assignments` with partial unique index `uq_active_worker_assignment` preventing concurrent active assignments. Implemented `public.assign_worker_to_approval()` ensuring only role `agentops_scheduler` can provision assignments under row locks.
3. **Complete Trusted Result-Ingestion Fencing (`C47`):**  
   Specified complete procedure `public.ingest_approval_result()`. Cryptographically verifies worker signatures, enforces generation matching under row locks, binds result payloads, and atomically transitions assignment, outbox, and approval states.
4. **Complete Class C Reconciliation & Resolution Protocol (`C48`, `C51`):**  
   Expanded `public.reconcile_expired_class_c_outbox()` to atomically transition outbox, approvals, and worker assignments (`status = 'fenced'`) within the 5-table lock hierarchy. Added batch-size validation. Added operator resolution procedure.
5. **Executable Database Privilege Model & Row-Level Security (`C49`):**  
   Provided complete executable role bootstrap, non-login function ownership (`agentops_db_owner`), `PUBLIC` execution revokes, explicit least-privilege grants, and tenant-isolating RLS policies with `FORCE ROW LEVEL SECURITY`.
6. **Universal 9-Transaction Lock Order Inventory (`C50`):**  
   Documented all 9 database transactions, explicitly incorporating foreign-key checks, uniqueness validations, scheduler maintenance, and worker deactivations within the ascending lock hierarchy.
7. **Executable $K_{\text{ext}}$ Implementation & Cross-Language Vectors (`C52`, `C53`):**  
   Supplied exact Python and PL/pgSQL implementations of length-prefixed $K_{\text{ext}}$, verifiable test vectors, provider retention constraints, and HTTP 400 conflict recovery semantics.
8. **Concrete Envoy/SPIFFE Pod Topology & Per-Operation Workload Binding (`C54`, `C55`):**  
   Specified the Kubernetes Pod deployment model, isolated UNIX domain socket mounting (`0770`, group `envoy_access`), `peer` authentication, and per-session `agentops.workload_spiffe_id` binding.
9. **Rigorous Verification Corrections & 16-Point Integration Plan (`C56`, `C57`):**  
   Separated argument validation exceptions from durable row failure persistence, accurately modeled PgBouncer backend vs client terminations, and expanded the test suite to 16 integration test cases.

---

## 2. Detailed Changelog by Finding ID

### 2.1 C45 — Canonical Binding Integrity
- **Previous State (V3.4.7):** Validated payload fields with regexes, but concatenated unvalidated relational columns without checking equality for `tenant_id` and `assigned_worker_id`.
- **Defect Identified:** A payload could pass with mismatched tenant or worker IDs; relational columns were not verified against the allowlist before concatenation.
- **V3.4.8 Resolution:**
  - Added explicit comparison: `v_approval.tenant_id IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'tenant_id')`.
  - Added explicit comparison: `v_outbox.assigned_worker_id IS DISTINCT FROM (v_outbox.payload_snapshot ->> 'assigned_worker_id')`.
  - Pre-validated `v_approval.tenant_id`, `v_approval.tool_identifier`, `v_approval.tool_version`, and `v_outbox.assigned_worker_id` against allowlist regexes before concatenation.

---

### 2.2 C46 — Worker Assignment Provenance
- **Previous State (V3.4.7):** Relied on table definition without uniqueness constraint, scheduler verification procedure, or generation validation.
- **Defect Identified:** Multiple active assignments could exist; `SELECT INTO` selected an arbitrary row; scheduler authorization was unverified.
- **V3.4.8 Resolution:**
  - Added partial unique index `uq_active_worker_assignment` on `(tenant_id, approval_id, execution_id) WHERE status = 'active'`.
  - Authored `public.assign_worker_to_approval()` ensuring only `agentops_scheduler` can provision assignments under row locks.
  - Enforced generation precondition: `v_assignment.assignment_generation IS DISTINCT FROM COALESCE(v_outbox.assignment_generation, 1)`.

---

### 2.3 C47 — Trusted Result-Ingestion Fencing
- **Previous State (V3.4.7):** Displayed a generation comparison snippet without full ingestion transaction or caller authorization.
- **Defect Identified:** Caller could supply arbitrary generation; worker identity and result payload were not bound atomically.
- **V3.4.8 Resolution:**
  - Authored complete procedure `public.ingest_approval_result()`.
  - Verified role `agentops_runtime`, locked outbox (Level 1), approvals (Level 2), assignments (Level 3), worker actor (Level 4, FOR SHARE), and inserted into results (Level 5).
  - Transitioned outbox, approval, and assignment states atomically to `'completed'`.

---

### 2.4 C48 & C51 — Complete Class C Reconciliation
- **Previous State (V3.4.7):** Reconciled outbox and approval, but left assignment active. `p_batch_size` was unvalidated.
- **Defect Identified:** Inconsistent assignment state; unvalidated batch size could cause unexpected query behavior.
- **V3.4.8 Resolution:**
  - Added explicit validation: `p_batch_size IS NULL OR p_batch_size < 1 OR p_batch_size > 500`.
  - Locked and updated worker assignments to `status = 'fenced'` atomically.
  - Enforced single-row approval lock check.

---

### 2.5 C49 — Complete Database Privilege Model & Row-Level Security
- **Previous State (V3.4.7):** Mentioned RLS and privileges without full executable SQL definitions.
- **Defect Identified:** RLS policies, ownership, and role grants were not demonstrable.
- **V3.4.8 Resolution:**
  - Created executable SQL script defining roles (`agentops_db_owner`, `agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`).
  - Added `FORCE ROW LEVEL SECURITY` and tenant isolation policies on all 4 platform tables.
  - Pinned function ownership to `agentops_db_owner` and revoked execution from `PUBLIC`.

---

### 2.6 C50 — Complete Lock Order Inventory
- **Previous State (V3.4.7):** Documented 6 transaction types; omitted assignment creation, deactivation, and foreign-key locks.
- **Defect Identified:** Incomplete inventory prevented definitive deadlock analysis.
- **V3.4.8 Resolution:**
  - Documented complete 9-transaction inventory mapping Level 1 through Level 5 acquisition order.
  - Included foreign key locks and uniqueness checks.

---

### 2.7 C52 & C53 — External Idempotency ($K_{\text{ext}}$)
- **Previous State (V3.4.7):** Described binary format in prose without executable code or test vectors.
- **Defect Identified:** Implementation ambiguity.
- **V3.4.8 Resolution:**
  - Provided executable Python implementation of length-prefixed binary encoding.
  - Added cross-language JSON test vectors.
  - Clarified provider idempotency retention vs 4-hour application retry cutoff.

---

### 2.8 C54 & C55 — Envoy, SPIFFE, and UNIX Socket Identity
- **Previous State (V3.4.7):** Kubernetes emptyDir socket sharing was ambiguous across container boundaries.
- **Defect Identified:** Unclear how separate Pods shared a UNIX domain socket.
- **V3.4.8 Resolution:**
  - Clarified deployment model: PostgreSQL and Envoy run as co-located containers in the PostgreSQL Server Pod, sharing `/var/run/postgresql` emptyDir.
  - Remote Dispatcher Pod connects to PostgreSQL Pod's Envoy container via mTLS with SPIFFE SAN validation.
  - Envoy validates client SPIFFE SVID and injects `SET LOCAL agentops.workload_spiffe_id`.

---

### 2.9 C56 & C57 — Verification Corrections
- **Previous State (V3.4.7):** Test Case 7 conflated argument exception with durable failure persistence; Test Case 3 conflated NOLOGIN with session termination.
- **Defect Identified:** Inconsistent test assertions that could not be satisfied simultaneously.
- **V3.4.8 Resolution:**
  - Separated argument validation exception from durable row failure persistence into distinct test assertions (Test 7A and 7B).
  - Clarified NOLOGIN vs `pg_terminate_backend` for PgBouncer client and backend sessions.
  - Expanded test plan from 12 to 17 test cases.

---

### 2.10 C58 — Elimination of Trusted Custom GUC Vulnerability
- **Previous State (V3.4.8 Draft):** Mentioned Envoy injecting `SET LOCAL agentops.workload_spiffe_id`.
- **Defect Identified:** Custom GUCs in PostgreSQL are `USERSET` and can be set by any SQL client (`SET LOCAL agentops.workload_spiffe_id = '...'`), allowing unprivileged callers to spoof identity if stored procedures trust the setting.
- **V3.4.8 Resolution:**
  - Eliminated all authorization reliance on custom GUCs.
  - Enforced identity strictly via operating system UNIX domain socket peer authentication and PostgreSQL immutable `SESSION_USER`.
  - Added Test Case 17 verifying that setting custom GUCs produces zero privilege escalation.

---

## 3. Review Decision & Progression Gate

- **Current Status:** **`HOLD — NOT APPROVED`**
- **Track 2 Status:** **`BLOCKED`**
- **Track 3 Status:** **`BLOCKED`**
- **Progression Gate:** Track 2 and Track 3 remain strictly blocked until independent review accepts V3.4.8 architecture and authorizes disposable harness integration testing.

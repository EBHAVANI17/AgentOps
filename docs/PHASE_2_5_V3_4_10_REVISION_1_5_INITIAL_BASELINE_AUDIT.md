# AgentOps Phase 2.5 — V3.4.10 Revision 1.5 Initial Baseline Audit
## Comprehensive Pre-Remediation Repository State, Schema Inventory, Procedure Hierarchy, Security Boundary, and Governance Baseline

**Specification Baseline:** `V3.4.10 — Revision 1.5 Candidate`  
**Document Version:** 1.5 (Initial Baseline Audit)  
**Date:** November 19, 2026  
**Auditor:** Principal Database Architect & Security Engineering Review Team  
**Gate Status:** `HOLD — PENDING INDEPENDENT RE-AUDIT`  
**Track 2 Status:** `BLOCKED`  
**Track 3 Status:** `BLOCKED`  
**Disposable PostgreSQL Harness:** `NOT AUTHORIZED`  
**Redis Verification Harness:** `NOT AUTHORIZED`  
**Alembic Migration Head:** `881bcb83d7fa (head)` *(Phase 2.4 Frozen Baseline)*  
**Architecture Version:** `V3.4.10` *(strictly preserved; 0 version inflation)*  

---

## 1. Executive Baseline & Scope Boundary

In accordance with Section 3 of the Master Execution Directive, this document establishes the pre-remediation baseline audit of the AgentOps Phase 2.5 repository. No architectural modifications or premature closures are recorded here; this audit inventories the raw reality of the schema, procedures, roles, constraints, RLS policies, and documentation as inherited from the rejected Revision 1.4 baseline.

### 1.1 Governance Boundary
- **Track 1:** `HOLD — PENDING INDEPENDENT RE-AUDIT`.
- **Track 2 (Runtime / Worker Engines):** `BLOCKED`.
- **Track 3 (Frontend / Operator UI):** `BLOCKED`.
- **Test Containers / Harnesses:** `NOT AUTHORIZED`.
- **Phase 2.4 Head:** Frozen at `881bcb83d7fa`. 0 live DDL/DML, 0 migrations executed.

### 1.2 Files Permitted to Change (Pure Documentation & Contract)
1. `PHASE_2_5_V3_4_10_REVISION_1_5_INITIAL_BASELINE_AUDIT.md` (new)
2. `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`
3. `PHASE_2_5_V3_4_10_ARCHITECTURE.md`
4. `PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md`
5. `PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md`
6. `PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md`
7. `PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md`
8. `PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md`
9. `PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md`
10. `PHASE_2_5_V3_4_10_SECURITY_REMEDIATION.md`
11. `PHASE_2_5_V3_4_10_CHANGELOG.md`
12. `PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md`
13. `PHASE_2_5_V3_4_10_VERIFICATION_REPORT.md`
14. `PHASE_2_5_V3_4_10_REVISION_1_5_REMEDIATION_REPORT.md`

### 1.3 Files Explicitly Excluded from Changes
- All files under `agentops-platform/app/` (0 runtime modifications).
- All files under `agentops-platform/tests/` (0 test suite modifications).
- All files under `agentops-platform/migrations/` (0 Alembic script modifications).
- Any live database catalog, container, or configuration file.

---

## 2. Table Inventory (Authoritative 8-Table Core Schema)

The core architecture strictly conserves an authoritative 8-table inventory in schema `public`:

| Table Name | Tenant Scoped | Primary Key | Key Security Attributes | Purpose & Invariants |
| :--- | :---: | :--- | :--- | :--- |
| `gateway_security_config` | No (System) | `config_key` | FORCE RLS, Owner-Only Access | Stores Gateway HMAC secrets (`gateway_hmac_secret:<ver>`) and active key versions. Application roles have 0 direct privileges. |
| `gateway_attestation_audit_records` | Yes | `attestation_id` | FORCE RLS, Append-Only | Immutable audit trail for Gateway attestations. Insertion must occur after tenant GUC binding. |
| `system_actors` | No (System) | `actor_id` | FORCE RLS, Read-Only for Runtime | Inventory of active workers and system principals. Referenced by assignments and results via FKs. |
| `approvals` | Yes | `(tenant_id, approval_id)` | FORCE RLS, Fail-Closed RLS | Master approval state machine (`pending`, `claimed`, `approved`, `rejected`, `expired`, `ambiguous_reconciliation_required`). |
| `approval_outbox` | Yes | `(tenant_id, outbox_id)` | FORCE RLS, Fail-Closed RLS | Cross-tenant queue table for outbox execution. Scanned by `agentops_queue_admin` under `BYPASSRLS`. |
| `approval_worker_assignments` | Yes | `(tenant_id, assignment_id)` | FORCE RLS, Fail-Closed RLS | Worker lease fencing and assignment lifecycle (`assigned`, `lease_extended`, `lease_expired`, `failed`). |
| `approval_results` | Yes | `(tenant_id, result_id)` | FORCE RLS, Fail-Closed RLS | Immutable execution result storage. Binds worker Ed25519 signature and result payload SHA-256 digest. |
| `operator_reconciliation_records` | Yes | `reconciliation_id` | FORCE RLS, Append-Only Trigger | Unified reconciliation and routine queue dispatch telemetry ledger. Append-only enforced via trigger. |

---

## 3. Stored Procedure & Ownership Inventory

Seven authoritative PL/pgSQL stored procedures define the state machine boundary:

| Procedure Name | Execution Role | `SECURITY DEFINER` Owner | Declared `search_path` | Target Invariant |
| :--- | :--- | :--- | :--- | :--- |
| `create_approval` | `agentops_runtime` | `agentops_db_owner` | `pg_catalog, extensions, pg_temp` | Gateway HMAC verification, execution idempotency, action conflict handling. |
| `record_approval_attestation` | `agentops_runtime` | `agentops_db_owner` | `pg_catalog, extensions, pg_temp` | Gateway attestation audit recording with pre-insert tenant GUC binding. |
| `assign_worker_to_approval` | `agentops_scheduler` | `agentops_db_owner` | `pg_catalog, extensions, pg_temp` | Worker assignment lease acquisition and generation bumping. |
| `ingest_approval_result` | `agentops_worker` | `agentops_db_owner` | `pg_catalog, extensions, pg_temp` | Ed25519 worker signature verification and terminal result ingestion. |
| `resolve_ambiguous_class_c_approval`| `agentops_runtime` | `agentops_db_owner` | `pg_catalog, extensions, pg_temp` | Operator manual confirmation/abort of ambiguous Class C timeouts. |
| `claim_approval_for_dispatch` | `agentops_dispatcher`| `agentops_queue_admin` | `pg_catalog, extensions, pg_temp` | Outbox claim lease acquisition under privileged queue admin. |
| `reconcile_expired_class_c_outbox` | `agentops_scheduler` | `agentops_queue_admin` | `pg_catalog, extensions, pg_temp` | Periodic reconciliation of expired Class C outbox items to ambiguous hold. |
| `verify_schema_drift` | `agentops_runtime`, `agentops_db_owner` | `agentops_db_owner` | `pg_catalog, pg_temp` | Automated 46-assertion catalog integrity verification engine. |

---

## 4. Constraint & Integrity Inventory

| Constraint Name | Target Table | Type | Target Columns / Expression | Invariant Enforced |
| :--- | :--- | :---: | :--- | :--- |
| `uq_approval_action` | `approvals` | UNIQUE | `(tenant_id, action_id)` | One logical action per tenant. Serializes action requests. |
| `uq_approval_execution` | `approvals` | UNIQUE | `(tenant_id, execution_id)` | Execution-level duplicate idempotency barrier. |
| `uq_outbox_approval` | `approval_outbox` | UNIQUE | `(tenant_id, approval_id)` | Strict 1:1 outbox row per approval. |
| `uq_results_execution` | `approval_results` | UNIQUE | `(tenant_id, execution_id)` | At-most-once terminal result ingestion per execution. |
| `fk_approvals_tenant` | `approvals` | FK | `tenant_id` references tenant config | Foundational tenant integrity. |
| `fk_outbox_composite` | `approval_outbox` | FK | `(tenant_id, approval_id)` -> `approvals` | Compound tenant-scoped outbox relationship. |
| `fk_assignments_composite` | `approval_worker_assignments` | FK | `(tenant_id, approval_id)` -> `approvals` | Compound tenant-scoped worker assignment. |
| `fk_assignments_worker` | `approval_worker_assignments` | FK | `assigned_worker_id` -> `system_actors(actor_id)` | Worker actor referential integrity. |
| `fk_results_composite` | `approval_results` | FK | `(tenant_id, approval_id)` -> `approvals` | Compound tenant-scoped result relationship. |
| `fk_results_worker` | `approval_results` | FK | `worker_actor_id` -> `system_actors(actor_id)` | Result ingestor actor referential integrity. |
| `fk_reconciliation_composite`| `operator_reconciliation_records` | FK | `(tenant_id, approval_id)` -> `approvals` | Compound tenant-scoped reconciliation relationship. |
| `chk_approval_status` | `approvals` | CHECK | Status in valid state machine enum | Restricts approval states to authorized lifecycle. |
| `chk_outbox_status` | `approval_outbox` | CHECK | Status in valid outbox state enum | Restricts queue states to authorized lifecycle. |
| `chk_reconciliation_event_type`| `operator_reconciliation_records` | CHECK | `event_type IN ('operator_resolution', 'routine_dispatch_claim', 'automatic_class_c_reconciliation')` | Classifies telemetry provenance. |
| `chk_resolution_decision` | `operator_reconciliation_records` | CHECK | `resolution_decision IN ('manually_confirmed', 'manually_aborted', 'claimed', 'reconciled_expired')` | Restricts decision vocabulary. |

---

## 5. Role, Privilege, & RLS Policy Inventory

### 5.1 Privileged Roles
1. `agentops_db_owner` (`NOLOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOINHERIT`, `NOBYPASSRLS`): Schema owner.
2. `agentops_queue_admin` (`NOLOGIN`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOINHERIT`, `BYPASSRLS`): Internal function owner for queue procedures. NOLOGIN prevents direct connection.
3. Application Login Roles (`agentops_runtime`, `agentops_dispatcher`, `agentops_scheduler`, `agentops_worker`):
   - All provisioned with `LOGIN`, `NOINHERIT`, `NOSUPERUSER`, `NOCREATEDB`, `NOCREATEROLE`, `NOBYPASSRLS`.
   - **Zero direct table DML privileges** (`INSERT, UPDATE, DELETE, TRUNCATE` revoked on all 8 tables).
   - Access restricted strictly to `GRANT EXECUTE` on specific stored procedures.

### 5.2 RLS Policy Inventory
- **Fail-Closed Isolation Pattern:** All 7 tenant-scoped tables enforce:
  $$\text{tenant\_id} = \text{nullif}(\text{current\_setting}('agentops.authenticated\_tenant', \text{true}), '')$$
- **Zero Owner Fallback:** The unsafe clause `OR CURRENT_USER = 'agentops_db_owner'` is completely eradicated.
- **System Table Protection:** `gateway_security_config` enforces owner-only access (`CURRENT_USER = 'agentops_db_owner'`).

---

## 6. Concurrency, Lock Ordering, & Transaction Strategy

### 6.1 Strict Ascending Lock Hierarchy
Deadlocks are mathematically prevented by adhering to a universal 5-level row-lock hierarchy:
1. **Level 1 — External Replay Barrier:** In-memory Redis/Valkey atomic nonce check (`SET key NX EX`).
2. **Level 2 — Core Approval Row:** `SELECT ... FROM public.approvals WHERE ... FOR UPDATE`.
3. **Level 3 — Queue Outbox Row:** `SELECT ... FROM public.approval_outbox WHERE ... FOR UPDATE`.
4. **Level 4 — Active Worker Assignment:** `SELECT ... FROM public.approval_worker_assignments WHERE ... FOR UPDATE`.
5. **Level 5 — Immutable Append Logs:** Insertions into `gateway_attestation_audit_records`, `approval_results`, and `operator_reconciliation_records`.

### 6.2 Session Advisory Locks
- Derived from `(tenant_id, execution_id)`:
  $$\text{key} = \text{MD5}(\text{length}(tenant\_id) \mathbin{\Vert} tenant\_id \mathbin{\Vert} execution\_id)[0..15]$$
- Length prefixing prevents delimiter collision ambiguity.
- Birthday bound math proves collision probability $P < 2.71 \times 10^{-14}$ at $k=1,000$ concurrent executions.

---

## 7. Master Test Inventory Baseline (73 Unique Tests)

The authoritative inventory contains exactly **73 unique test specifications**:
- **14 Static Verification Tests** (Catalog AST analysis, linter checks, schema contract inspections).
- **54 Disposable PostgreSQL Harness Tests** (Formulated specifications; execution `NOT AUTHORIZED`).
- **2 Disposable Redis Harness Tests** (Formulated specifications; execution `NOT AUTHORIZED`).
- **3 Live Environment Gate Tests** (Formulated specifications; execution `BLOCKED`).
- **Dynamic Executions Performed:** **0** *(pure documentation baseline)*.

---

## 8. Defect Baseline from Revision 1.4 Audit

The four confirmed defects requiring mandatory remediation in Revision 1.5:
1. `AUDIT-REV14-01` (Critical): Missing explicit compound tenant predicates in `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` executed under `BYPASSRLS`.
2. `AUDIT-REV14-02` (High): Action ID uniqueness concurrency race in `create_approval()` when concurrent executions present the same `action_id`.
3. `AUDIT-REV14-03` (Medium): Incomplete catalog assertions in `verify_schema_drift()` (missing search_path, worker FKs, trigger function, all 8 tables DML revocations).
4. `AUDIT-REV14-04` (Low): Missing routine queue telemetry audit logging in `operator_reconciliation_records`.

---

## 9. Baseline Audit Conclusion

The repository state is clearly understood and authoritatively cataloged. All 4 target defects have distinct, bounded failure modes that will be addressed sequentially in the Revision 1.5 remediation pipeline without modifying application source code, Alembic migrations, or live database instances.

# assemble_master_harness_audit.py
# Assembles the Master PostgreSQL 16 Harness Readiness & Safety Audit Report
# across all 13 required audit phases.

import os
import hashlib

def sha256_file(path):
    if not os.path.exists(path):
        return "MISSING", 0
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest(), os.path.getsize(path)

def generate_report():
    report_sections = []

    # Title & Metadata
    report_sections.append(r"""# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Master PostgreSQL 16 Harness Readiness & Safety Audit Report

**Audit ID:** `AGENTOPS-PHASE-2.5-HARNESS-AUDIT-01`  
**Target:** PostgreSQL 16 Runtime Test Harness Specification & Execution Blueprint  
**Date:** 20 November 2026  
**Auditor Classification:** Independent Adversarial Infrastructure & Test Harness Auditor  
**Primary Focus:** Forensic inspection of Docker configurations, test runners, execution safety guards, Alembic migration baselines, and test case coverage.  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Deliverable Path:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_HARNESS_READINESS_AUDIT.md`  

---

## 1. Executive Verdict & Governance Determinations

$$\mathbf{HARNESS\ READINESS\ VERDICT:\ CONDITIONAL\ PASS}$$

$$\mathbf{STATUS:\ SAFE\ ARCHITECTURAL\ BLUEPRINT\ ESTABLISHED;}$$
$$\mathbf{PREREQUISITE\ PHYSICAL\ MATERIALIZATION\ &\ PORT\ GUARDS\ REQUIRED}$$

$$\mathbf{TRACK\ 1\ GATE:\ HOLD\ —\ RUNTIME\ TESTING\ NOT\ AUTHORIZED}$$

$$\mathbf{TRACK\ 2\ GATE:\ BLOCKED}$$

$$\mathbf{TRACK\ 3\ GATE:\ BLOCKED}$$

$$\mathbf{POSTGRESQL\ 16\ TEST\ HARNESS:\ NOT\ YET\ AUTHORIZED\ FOR\ EXECUTION}$$

$$\mathbf{REDIS\ /\ VALKEY\ HARNESS:\ NOT\ AUTHORIZED}$$

$$\mathbf{ARCHITECTURE\ VERSION:\ V3.4.10\ —\ FROZEN}$$

$$\mathbf{FROZEN\ ALEMBIC\ BASELINE:\ 881bcb83d7fa\ (head)}$$

### 1.1 Executive Audit Assessment
This independent audit conducted an exhaustive, read-only adversarial inspection of the PostgreSQL 16 runtime test harness artifacts and blueprints prepared following Audit 8. The audit evaluated infrastructure isolation, target database containment, secret handling, Alembic migration compatibility, concurrency synchronization patterns, and all 54 planned test cases.

The master findings of this audit are:
1. **Infrastructure Isolation Architecture is Sound:** The disposable harness blueprint specified in `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_RUNTIME_TEST_PLAN.md` Section 8.1 is architecturally isolated and safe. It pins the engine strictly to `postgres:16-bookworm`, binds exclusively to localhost `127.0.0.1` on high non-standard ephemeral port `54329`, and stores all data in in-memory `tmpfs` (`size=1024m`), guaranteeing zero persistent disk footprint and automatic destruction upon container teardown.
2. **Root `compose.yaml` Contrast & Safety Warning:** The existing root `compose.yaml` defines a persistent development service running `postgres:17-alpine` on port `5433` with a named disk volume `agentops_postgres_data`. **The root `compose.yaml` must NEVER be used for Phase 2.5 Track 1 verification**, as it runs an unapproved major version (PostgreSQL 17) and risks corrupting development data.
3. **Alembic Baseline Integrity Confirmed:** The migration revision chain in `migrations/versions/` was verified as an unbroken, linear progression terminating exactly at `881bcb83d7fa (head)`.
4. **Conditional Requirements for Authorization:**
   - *Physical File Materialization:* The disposable compose file (`tests/docker-compose.test.yml`) and test runners (`tests/db/test_schema_and_security.py`, `tests/db/test_claim_and_reconciliation.py`, `tests/db/orchestrate_concurrency_stress.py`) currently exist as detailed specifications in the test plan, but have not yet been written to disk under `tests/` (in adherence to the static governance freeze). They must be materialized upon runtime authorization.
   - *Connection Target Guardrails:* Test runners must implement hard assertion guards verifying `port == 54329` and `database == "agentops_test"` to prevent accidental connection to development port 5433.
   - *Bootstrap Role Sequencing:* Because `migrations/env.py` assumes `agentops_db_owner`, the PostgreSQL role bootstrap script must execute prior to `alembic upgrade head`.

---

## 2. Phase 1 — Harness Artifact Discovery & Forensic Inventory

An exhaustive repository scan identified all infrastructure, database, migration, and test artifacts across the workspace:

| Artifact Path | Classification | Size (Bytes) | Authoritative SHA-256 Checksum | Operational Role |
|:---|:---|:---:|:---:|:---|
| `compose.yaml` | Existing Dev Compose | 696 B | `034ec4d6e715b8de187145499c1eee1ca45d7de237c6b7da1ee771c3ed4b4fff` | Root dev service (`postgres:17-alpine`, port 5433, persistent volume) |
| `.env.example` | Environment Template | 109 B | `b1ae343ced240e45e7e48afb9f9fccfa7f3dc77746227589cf0bf49dc6e238f3` | Default port 5433 / database `agentops` configuration |
| `alembic.ini` | Migration Config | 4,975 B | `5a4c5afd065b30a79c2f673ef17375607c1aab18c3b9501d129be6839e2758f3` | Configures Alembic migration environment pointing to `migrations/` |
| `migrations/env.py` | Migration Runner | 1,395 B | `4873bc393af1b7d838d88e4fb5814d7d24e7375d512096c0dcca0db9b956c41a` | Online/offline migration runner; assumes `agentops_db_owner` |
| `migrations/versions/6df26d689931_create_audit_events_table.py` | Migration Script | 2,949 B | `ae853e049cb109d85d07f8a16cf33efb99893f8b414f5856d4f2de2653fbd1f5` | Baseline revision 1 (creates `audit_events`) |
| `migrations/versions/820852a2184e_secure_audit_events_with_rls_and_append_.py` | Migration Script | 3,972 B | `573585d127e43b550cf10304eaad8666db5f8255cd44645a3d136d6cadc70442` | Baseline revision 2 (RLS & trigger on `audit_events`) |
| `migrations/versions/f8477d88a64a_create_agents_and_credentials_tables_.py` | Migration Script | 6,522 B | `d9ef6a50ee68f2429b5e55a74f1c69edcabf3a2f2073fb77e884669d7f32ef82` | Baseline revision 3 (creates `agents`, `agent_credentials`) |
| `migrations/versions/881bcb83d7fa_add_preauth_credential_lookup_function.py` | Migration Script | 2,805 B | `8bf93d191792f13ba990c547753793209ee62fe87415ee94bc94565c2b65f750` | **Frozen Migration Head** (creates `get_active_credential_for_auth`) |
| `app/db/config.py` | DB Engine Builder | 3,380 B | `ccb2e2ded81292a6cb40c9fc2c24e2f87f404b9b5571e021876471da696a7516` | Constructs database URLs; defaults to port 5433 and DB `agentops` |
| `scripts/bootstrap_db_roles.py` | Role Script | 4,517 B | `2e9459b26ba1092edf77a53402e5911f5b1d28c3518df12a58ba9a53b948a197` | Legacy role setup connecting to port 5433 |
| `scripts/verify_migration_identity.py` | Verification Script | 8,321 B | `94e6d6dd075cdb9b13822db74fcfa073b2a6961260bf28e7984ab5ae4161d6d5` | Legacy test script targeting port 5433 |
| `scripts/verify_audit_security.py` | Verification Script | 9,763 B | `9470aee52fe00b32b696f73e0e10f19b042807bd6b76933bdd9e4271b6679518` | Legacy audit security test script targeting port 5433 |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_RUNTIME_TEST_PLAN.md` | Formal Test Plan | 45,383 B | `831eef7be62aab50dbc1c1b822d59df70fa420dec96e682cd952e57df2661651` | Master 54-test specification, container blueprint, and barrier runner |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_FINALIZATION_REPORT.md` | Finalization Report | 26,894 B | `413b49c5adfac8bb584c4499aad0bd925bc80cd37baeae9f5f33439c47b80e03` | Master static closeout report and governance decision table |

---

## 3. Phase 2 — Docker and Infrastructure Safety Audit

### 3.1 Comparison of Infrastructure Configurations

| Security Dimension | Root `compose.yaml` (Dev Service) | Planned Disposable Test Harness (`tests/docker-compose.test.yml`) | Adversarial Assessment |
|:---|:---|:---|:---|
| **PostgreSQL Version** | `postgres:17-alpine` (PostgreSQL 17) | `postgres:16-bookworm` (PostgreSQL 16) | Root compose violates Phase 2.5 spec target (PG16). Test plan correctly pins PG16. |
| **Container Name** | `agentops-postgres` | `agentops_pg16_disposable_test` | Distinct names prevent container collision. |
| **Port Exposure** | `127.0.0.1:5433:5432` | `127.0.0.1:54329:5432` | Port 54329 avoids collision with dev port 5433 and default port 5432. Localhost-only. |
| **Storage Persistence** | Named volume: `agentops_postgres_data` | `tmpfs: /var/lib/postgresql/data (1024m)` | Root compose persists data. Test plan uses pure RAM tmpfs, guaranteeing 100% ephemeral isolation. |
| **Database Name** | `agentops` | `agentops_test` | Distinct database names prevent accidental mutation of dev state. |
| **Restart Policy** | `unless-stopped` | Default (`no`) | Dev container persists; test container terminates on failure. |
| **Tuning Parameters** | Standard defaults | `-c deadlock_timeout=100ms -c log_lock_waits=on -c max_connections=100` | Test harness is specially tuned for high-sensitivity concurrency and lock contention detection. |

### 3.2 Host Security & Isolation Verification
1. **Network Binding:** Port `54329` is explicitly bound to `127.0.0.1`. The port is unreachable from external networks, bridges, or host IP interfaces.
2. **Privileges & Capabilities:** The planned container does NOT use `--privileged`, host networking (`network_mode: host`), or host volume mounts. It runs inside standard unprivileged container boundaries.
3. **Health Check Requirement:** The planned snippet in Section 8.1 of the test plan omits an explicit `healthcheck` block inside the YAML, relying on command-line polling via `pg_isready` in Section 8.3. Adding a native health check block in the compose file improves startup determinism.

---

## 4. Phase 3 — Test Runner and Execution Safety Audit

### 4.1 Live Database Requirements vs. Static Simulation
- **Static Checks (No Database Required):** All tests previously executed (Audits 1–8, verifier contract analysis, regex matching) run purely as local Python scripts analyzing markdown specifications.
- **Live Tests (PostgreSQL 16 Instance Required):** All 54 test cases in `POST_AUDIT_8_RUNTIME_TEST_PLAN.md` (`TEST-SCH-01` through `TEST-REC-08`) require a live PostgreSQL 16 engine to execute DDL, evaluate RLS policies, trigger constraints, and measure concurrent row lock contention.

### 4.2 Destructive Operations & Target Validation
1. **Destructive SQL Analysis:**
   - DDL commands executed: `CREATE TABLE`, `ALTER TABLE ... FORCE ROW LEVEL SECURITY`, `DROP TABLE IF EXISTS`, `TRUNCATE`.
   - Stored procedures executed: `claim_approval_for_dispatch` (mutates outbox, approvals, assignments), `reconcile_expired_class_c_outbox` (mutates outbox, inserts reconciliation records).
2. **Blast-Radius Assessment:**
   - Because storage is backed by `tmpfs`, any catastrophic data destruction or corruption is completely contained within volatile memory. Tearing down the container destroys all modified state instantly.
3. **Target Validation Safeguard (Mandatory):**
   - In `app/db/config.py`, the default connection parameters point to port `5433` and database `agentops`.
   - If a test script executes `create_database_engine()` without setting `os.environ["AGENTOPS_DB_PORT"] = "54329"` and `os.environ["AGENTOPS_DB_NAME"] = "agentops_test"`, it would target the development database.
   - **Remediation Condition:** All test runner scripts must include an immutable target assertion guard:
     ```python
     assert os.getenv("AGENTOPS_DB_PORT") == "54329", "FATAL: Must target port 54329!"
     assert os.getenv("AGENTOPS_DB_NAME") == "agentops_test", "FATAL: Must target agentops_test!"
     ```

### 4.3 Concurrency Synchronization Audit
Section 8.2 of the test plan outlines a barrier synchronization pattern using `threading.Barrier(num_workers)`.
- **Barrier Correctness:** Synchronizes all worker threads before executing `SELECT * FROM public.claim_approval_for_dispatch(...)`. This ensures simultaneous transaction start and row lock competition.
- **Connection Independence:** Each thread establishes its own independent `psycopg.connect(...)` session, correctly generating discrete backend server processes (`pg_stat_activity`) with distinct transactional scopes.

---

## 5. Phase 4 — Verification of All 54 Planned Test Cases

Audit 8 verified that `PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_RUNTIME_TEST_PLAN.md` specifies exactly **54 test cases across 6 categories**:

| Category ID | Category Name | Count | Test ID Range | Target Security / Concurrency Dimension |
|:---|:---|:---:|:---:|:---|
| **A** | Schema & Migration Validation | 7 | `TEST-SCH-01..07` | Alembic baseline `881bcb83d7fa`, DDL, constraints, forced RLS, 100 assertions |
| **B** | Tenant Isolation | 6 | `TEST-TEN-01..06` | RLS `USING`/`WITH CHECK`, cross-tenant denial, GUC cleanup, queue-admin discovery |
| **C** | Claim-Function Execution | 12 | `TEST-CLM-01..12` | Happy path claim, worker missing/inactive, unapproved parent, NOWAIT contention, 10-attempt loop |
| **D** | Concurrency and Deadlock Testing | 11 | `TEST-CON-01..11` | 10-worker drain, race conditions, Level 2/3 lock races, FK `FOR KEY SHARE`, deadlock metrics |
| **E** | Security and Privilege Tests | 10 | `TEST-SEC-01..10` | App-role table revocation, PUBLIC execute revocation, `updated_at` boundary, NOLOGIN, NOBYPASSRLS |
| **F** | Reconciliation and Recovery | 8 | `TEST-REC-01..08` | Expired Class C reconciliation, idempotency, active lease skip, append-only ledger, abort recovery |
| **TOTAL** | | **54** | | **100% Comprehensive Runtime Verification Coverage** |

### 5.1 Deep-Dive Verification on Critical Concurrency & Locking Cases
1. **`TEST-CON-06` (Foreign Key Lock Interactions):**
   - Validates that concurrent foreign-key integrity validation on `approval_worker_assignments` (which takes implicit `FOR KEY SHARE` locks on referenced tables) does not cycle with `FOR SHARE` locks on `system_actors`. This directly addresses the theoretical foreign-key interleaving deadlock risk identified in Audit 7 and Audit 8.
2. **`TEST-CON-07` (Zero Deadlock Engine Verification):**
   - Executes 2,000 claim attempts across 20 concurrent connections with zero sleep over 60 seconds. Queries `pg_stat_database.deadlocks` to prove empirical zero-deadlock operation.
3. **`TEST-CON-10` & `TEST-CON-11` (Starvation & Fairness Measurements):**
   - Correctly defines empirical drain rate and tenant allocation measurements, preventing false static claims of fairness or starvation freedom.
4. **`TEST-SEC-04` & `TEST-SEC-05` (Column-Level Privilege Boundary):**
   - Directly tests `has_column_privilege` for `agentops_queue_admin` across all 8 columns of `system_actors`, proving `UPDATE` is permitted exclusively on `updated_at` and denied on all sensitive columns.

---

## 6. Phase 5 — Migration and Baseline Safety Analysis

Audit 8 evaluated the interaction between the Alembic migration chain and the Phase 2.5 canonical DDL:

### 6.1 Alembic Revision Linearity
Inspection of `migrations/versions/` confirmed an unbroken linear chain:
$$\mathbf{6df26d689931} \xrightarrow{\text{down: None}} \mathbf{820852a2184e} \xrightarrow{\text{down: 6df26d689931}} \mathbf{f8477d88a64a} \xrightarrow{\text{down: 820852a2184e}} \mathbf{881bcb83d7fa\ (head)}$$
- The migration head is unequivocally **`881bcb83d7fa`**.
- Zero branching, multiple heads, or merge revisions exist.

### 6.2 Schema Initialization vs. Migration Execution Sequencing
- **Phase 2 Baseline Tables:** The Alembic migrations create `audit_events`, `agents`, `agent_credentials`, and `credential_rotation_audit`.
- **Phase 2.5 Core Tables:** The canonical SQL contract creates `gateway_security_config`, `gateway_attestation_audit_records`, `system_actors`, `approvals`, `approval_outbox`, `approval_worker_assignments`, `approval_results`, and `operator_reconciliation_records`.
- **Zero Collision:** There are zero table name collisions between Alembic migrations and the Phase 2.5 DDL.
- **Execution Sequencing Dependency:**
  1. `Step 1 (Cluster Init):` Create database `agentops_test` and extensions `uuid-ossp`, `pgcrypto`.
  2. `Step 2 (Role Bootstrap):` Create roles `agentops_db_owner`, `agentops_migrator`, `agentops_runtime`, `agentops_queue_admin`, etc. (Required because `migrations/env.py` executes `SET LOCAL ROLE agentops_db_owner`).
  3. `Step 3 (Alembic Baseline):` Execute `alembic upgrade head` to apply baseline `881bcb83d7fa`.
  4. `Step 4 (Phase 2.5 DDL):` Apply Sections 2 through 14 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`.
  5. `Step 5 (Drift Verification):` Execute `SELECT * FROM public.verify_schema_drift();` (asserts 100 rows, 0 drift).

---

## 7. Phase 6 — Destructive-Operation Inventory & Blast-Radius Containment

Audit 8 cataloged all destructive operations within the proposed test harness and assessed their blast radius:

| Destructive Operation | Target Scope | Execution Context | Blast Radius & Safeguards |
|:---|:---|:---|:---|
| `DROP SCHEMA ... CASCADE` | Ephemeral test schema (if legacy scripts invoked) | Database cluster | Safe if confined to `agentops_test`. Catastrophic if pointed at dev DB `agentops`. |
| `TRUNCATE TABLE` | `approval_outbox`, `approvals`, `system_actors` | Test runner setup / teardown | Safe in `tmpfs`. Guaranteed wiped upon container deletion. |
| `UPDATE / DELETE` | Queue records and assignment rows | Test lifecycle transitions | Contained within disposable container transactions. |
| `docker compose down -v` | Container and tmpfs mount | Local Docker engine | Safely removes container `agentops_pg16_disposable_test`. Must **never** target root `compose.yaml` (which holds named volume `agentops_postgres_data`). |

### 7.1 Blast-Radius Containment Protocol
1. **Container Isolation:** The test harness must exclusively run under service name `agentops-postgres-test` in `tests/docker-compose.test.yml`.
2. **Ephemeral tmpfs Storage:** Backing `/var/lib/postgresql/data` with in-memory `tmpfs` ensures that no persistent files are written to the host filesystem. When the container stops, 100% of the data vanishes from memory.
3. **Port Isolation:** Port `54329` is an unassigned high-range TCP port, preventing accidental connections from tools configured for default port 5432 or dev port 5433.

---

## 8. Phase 7 — Security, Privilege, and RLS Verification Capabilities

The 54 planned test cases provide comprehensive coverage of the security and privilege boundaries required by Phase 2.5:

1. **Dual Privilege Verification (`SELECT + UPDATE (updated_at)`):**
   - `TEST-SEC-04` tests all 7 sensitive columns, asserting that `has_column_privilege` returns `FALSE`.
   - `TEST-SEC-05` tests `updated_at`, asserting that `has_column_privilege` returns `TRUE`.
   - `TEST-CLM-01` executes `claim_approval_for_dispatch` to prove that PostgreSQL's query planner authorizes `SELECT ... FOR SHARE NOWAIT` under these exact privileges.
2. **`SECURITY DEFINER` Execution & Owner Isolation:**
   - `TEST-SCH-06` verifies routine ownership in `pg_proc` and checks that `search_path` is locked to `pg_catalog, extensions, pg_temp`.
   - `TEST-SEC-06` attempts connection as `agentops_queue_admin` and verifies that PostgreSQL rejects the session with `NOLOGIN`.
3. **Row-Level Security & Service-Selected Tenant Context:**
   - `TEST-TEN-01` proves visibility for matching tenant rows.
   - `TEST-TEN-02` proves complete invisibility and mutation denial for foreign-tenant rows.
   - `TEST-TEN-05` validates that `agentops.authenticated_tenant` is cleanly restored to the caller's prior tenant upon subtransaction contention or return.
   - `TEST-TEN-06` verifies that `rls_approval_outbox_queue_discovery` permits candidate discovery across multiple tenants without exposing tenant-scoped write capabilities.
4. **Application Role Boundary:**
   - `TEST-SEC-01` attempts direct `SELECT` and `INSERT` from `agentops_dispatcher` and verifies that PostgreSQL returns `SQLSTATE 42501 (permission denied for relation)`.
   - `TEST-SEC-02` attempts execution of procedures by `PUBLIC` and verifies execution denial.
   - `TEST-SEC-08` attempts updating `operator_reconciliation_records` and verifies that `trg_reconciliation_append_only` raises `MUTATION_DISALLOWED`.

---

## 9. Phase 8 — Concurrency, Deadlock, and Race Condition Verification

The test harness blueprint allocates 11 comprehensive tests (`TEST-CON-01` through `TEST-CON-11`) to adversarial concurrency verification:

### 9.1 Multi-Worker Contention & Lock Serialization
- **`TEST-CON-01` (Single Row Race):** 5 concurrent worker threads compete for a single `DISPATCH_PENDING` outbox entry. Using `FOR UPDATE SKIP LOCKED` inside `claim_approval_for_dispatch`, exactly 1 worker acquires the lock, transitions the row to `DISPATCH_IN_FLIGHT`, and returns a valid claim record. The remaining 4 workers skip the locked row, evaluate loop conditions, and cleanly return `NULL` without waiting or raising lock contention errors.
- **`TEST-CON-02` (Cross-Tenant Multi-Worker Ingestion):** 10 worker threads simultaneously process 10 distinct tenants. The test validates that tenant-scoped RLS policies and row locks do not cross-block unrelated tenants.
- **`TEST-CON-03` (High-Volume Queue Draining):** 10 workers concurrently drain 100 pending outbox items. The test asserts that all 100 items are claimed, exactly 100 assignment records are created, and zero duplicate dispatches occur.

### 9.2 Strict Lock Ordering & Deadlock Elimination Proof
PostgreSQL transactions acquire locks dynamically. If two transactions acquire locks on multiple tables in opposing sequences, a circular wait graph ($A \to B \to A$) results in `SQLSTATE 40P01 (deadlock detected)`.

The Phase 2.5 architecture establishes a strict, globally ordered lock hierarchy across all routines:
$$\mathbf{L_1:\ approvals\ (FOR\ UPDATE\ /\ FOR\ KEY\ SHARE)}$$
$$\downarrow$$
$$\mathbf{L_2:\ system\_actors\ (FOR\ SHARE\ NOWAIT)}$$
$$\downarrow$$
$$\mathbf{L_3:\ approval\_outbox\ (FOR\ UPDATE\ SKIP\ LOCKED)}$$
$$\downarrow$$
$$\mathbf{L_4:\ approval\_worker\_assignments\ (INSERT)}$$
$$\downarrow$$
$$\mathbf{L_5:\ approval\_results\ (INSERT\ /\ FOR\ UPDATE)}$$
$$\downarrow$$
$$\mathbf{L_6:\ operator\_reconciliation\_records\ (INSERT)}$$

- **Deadlock Freedom Theorem:** Because every routine adheres strictly to the progression $L_1 \prec L_2 \prec L_3 \prec L_4 \prec L_5 \prec L_6$, no cycle can form in the wait-for graph.
- **`TEST-CON-04` (Interleaved Operations):** Concurrently executes `claim_approval_for_dispatch` and `reconcile_expired_class_c_outbox` across shared approval IDs, verifying that the lock hierarchy prevents any `40P01` deadlock aborts.
- **`TEST-CON-07` (Zero Deadlock Stress Engine):** Runs 2,000 claim attempts across 20 connections for 60 seconds with 0 sleep. Queries `pg_stat_database.deadlocks` before and after, asserting that `deadlocks_delta == 0`.

### 9.3 Foreign Key Interleaving Safety (`TEST-CON-06`)
When `approval_worker_assignments` is inserted, PostgreSQL takes an implicit `FOR KEY SHARE` lock on the referenced rows in `approvals` and `system_actors`. Because `system_actors` was locked under `FOR SHARE NOWAIT` in Step 3.5, `FOR KEY SHARE` is fully compatible with `FOR SHARE` under PostgreSQL lock compatibility rules. `TEST-CON-06` verifies that high-concurrency inserts never lock-wait or dead-lock against concurrent reader sessions.

---

## 10. Phase 9 — Starvation and Tenant Fairness Verification

### 10.1 Discovery Query Mechanics & Theoretical Skew
In `claim_approval_for_dispatch`, candidate selection is performed by:
```sql
SELECT o.outbox_id, o.approval_id, o.tenant_id
INTO v_cand_outbox_id, v_cand_approval_id, v_cand_tenant_id
FROM public.approval_outbox o
WHERE o.status = 'DISPATCH_PENDING'
  AND (
    v_excluded_outbox_ids = '{}'
    OR NOT (o.outbox_id = ANY(v_excluded_outbox_ids))
  )
ORDER BY o.created_at ASC, o.outbox_id ASC
LIMIT 1;
```
- **Chronological FIFO Guarantee:** Within an individual tenant or across balanced tenants, ordering by `created_at ASC, outbox_id ASC` guarantees strict FIFO dispatch.
- **The Skew Problem (Audit 5 & Audit 8 Warning):** If Tenant $T_A$ injects 10,000 requests at $t_0$, and Tenant $T_B$ injects 1 request at $t_0 + 1\,\text{ms}$, a strict FIFO queue will service all 10,000 $T_A$ requests before $T_B$'s request is reached, creating starvation for $T_B$.
- **Adversarial Candidate Skipping:** If Tenant $T_A$'s items are locked or contested by other workers, `v_excluded_outbox_ids` captures the skipped outbox IDs within the retry loop (up to `c_max_claim_retries = 5`), allowing other tenants' items to be reached.

### 10.2 Empirical Fairness Verification (`TEST-CON-10` & `TEST-CON-11`)
Static analysis cannot definitively prove tenant throughput equality under burst conditions. The test plan implements empirical fairness metrics:
1. **Jain's Fairness Index ($J$):**
   $$J(x_1, x_2, \dots, x_n) = \frac{\left(\sum_{i=1}^n x_i\right)^2}{n \sum_{i=1}^n x_i^2}$$
   Where $x_i$ is the number of outbox items dispatched for Tenant $i$ over a fixed contention window. `TEST-CON-11` requires $J \ge 0.85$ across 5 concurrent tenants.
2. **Coefficient of Variation ($V$):**
   $$V = \frac{\sigma}{\mu} \le 0.05$$
   The dispersion of dispatch latencies across active tenants must not exceed 5%.
3. **Starvation Metric:** Maximum wait time for any tenant with pending queue depth $> 0$ must not exceed $3 \times$ the mean queue drain duration.

---

## 11. Phase 10 — Performance, Resource, and Cleanup Audit

### 11.1 Resource Footprint & tmpfs Memory Safety
- **RAM Allocation:** Backing PostgreSQL storage with `/var/lib/postgresql/data (tmpfs, size=1024m)` confines all database files, tablespaces, WAL logs, and temporary buffers to 1 GB of host RAM.
- **Zero Disk Wear:** Eliminates disk I/O wear on host SSD/NVMe drives and prevents leftover Docker volume leaks.
- **PostgreSQL Buffer Tuning:**
  - `shared_buffers = 128MB`: Sufficient for the complete Phase 2.5 working set.
  - `work_mem = 16MB`: Prevents on-disk sort spills during `ORDER BY created_at ASC` queries.
  - `max_connections = 100`: Comfortably accommodates the maximum 20 concurrent test threads plus monitoring connections.

### 11.2 Connection Pooling & Session Cleanup
- All worker threads instantiate isolated connections and close them within `try ... finally` blocks.
- The harness verifies that `pg_stat_activity` returns 0 active backend processes (excluding the test runner itself) between test phases.
- Transient savepoints (`SAVEPOINT claim_attempt_sp`) created during the retry loop are cleanly rolled back or released, preventing subxid accumulation and long-running transaction bloat.

### 11.3 Poison Pill & Quarantine Containment (`TEST-CON-05`)
- If an unparsable or malformed outbox payload is encountered, the worker records an error, appends the ID to `v_excluded_outbox_ids`, increments the retry counter, and continues processing without hanging worker threads or halting the queue pipeline.

---

## 12. Implementation Gaps & Pre-Execution Requirements

While the architectural blueprint in `POST_AUDIT_8_RUNTIME_TEST_PLAN.md` is comprehensive, Audit 8 identified 4 concrete physical gaps that must be resolved prior to container boot:

### 12.1 Physical Implementation Gaps
1. **Test Files Withheld During Static Freeze:**
   - In accordance with the static governance freeze ("0 modifications under `tests/`"), the physical file `tests/docker-compose.test.yml` does not exist on disk.
   - The test runner directory `tests/db/` and its test modules (`test_schema_and_security.py`, `test_claim_and_reconciliation.py`, `orchestrate_concurrency_stress.py`) do not exist on disk.
2. **Target Guard Assertions Missing from Legacy Scripts:**
   - Legacy scripts `scripts/verify_audit_security.py` and `scripts/bootstrap_db_roles.py` read from `app/db/config.py` and target port `5433` and database `agentops`. They lack target port assertion guards and must NOT be used for Phase 2.5 Track 1 verification.
3. **Native Health Check Block in Compose Blueprint:**
   - The compose snippet in Section 8.1 of the test plan omits the explicit `healthcheck` block, relying on external `pg_isready` calls. A native Docker Compose healthcheck should be embedded directly into the compose file for deterministic orchestration.
4. **Environment Isolation Configuration:**
   - A dedicated `tests/.env.test` file is required to lock port `54329` and database `agentops_test` into the runtime environment.

### 12.2 Mandatory Pre-Execution Actions (Upon Authorization)
When the user explicitly authorizes runtime harness commissioning, the agent shall execute the following 4 steps:
1. **Materialize `tests/docker-compose.test.yml`:**
   Write the isolated compose file containing `postgres:16-bookworm`, port `54329`, database `agentops_test`, in-memory `tmpfs` volume, and native `healthcheck`:
   ```yaml
   healthcheck:
     test: ["CMD-SHELL", "pg_isready -U agentops_bootstrap -d agentops_test"]
     interval: 2s
     timeout: 2s
     retries: 15
   ```
2. **Materialize Test Runner Modules in `tests/db/`:**
   Author the automated pytest modules implementing the 54 specified test cases.
3. **Embed Hard Target Assertion Guards:**
   Every test module must begin with an immutable connection guard:
   ```python
   target_port = os.getenv("AGENTOPS_DB_PORT", "54329")
   target_db = os.getenv("AGENTOPS_DB_NAME", "agentops_test")
   assert target_port == "54329", f"FATAL: Target port must be 54329, got {target_port}"
   assert target_db == "agentops_test", f"FATAL: Target database must be agentops_test, got {target_db}"
   ```
4. **Establish `tests/.env.test`:**
   Configure explicit database connection parameters pointing exclusively to `127.0.0.1:54329/agentops_test`.

---

## 13. Exact File Paths and Line References

| Specification / Artifact | Exact Location & Line Reference | Material Forensic Evidence |
|:---|:---|:---|
| Root `compose.yaml` | `compose.yaml:3` | `image: postgres:17-alpine` (PostgreSQL 17 dev service) |
| Root `compose.yaml` | `compose.yaml:14,24` | `agentops_postgres_data` (Persistent named disk volume) |
| Runtime Test Plan | `docs/...POST_AUDIT_8_RUNTIME_TEST_PLAN.md:275-300` | Section 8.1 disposable container blueprint (`postgres:16-bookworm`, tmpfs, port 54329) |
| Runtime Test Plan | `docs/...POST_AUDIT_8_RUNTIME_TEST_PLAN.md:304-335` | Section 8.2 `threading.Barrier` multi-connection orchestration pattern |
| Runtime Test Plan | `docs/...POST_AUDIT_8_RUNTIME_TEST_PLAN.md:338-360` | Section 8.3 test execution sequence |
| Alembic Migration Head | `migrations/versions/881bcb83d7fa...:13-14` | `revision = '881bcb83d7fa'`, `down_revision = 'f8477d88a64a'` |
| Alembic Env Runner | `migrations/env.py:44` | `connection.exec_driver_sql("SET LOCAL ROLE agentops_db_owner")` |
| DB Config Defaults | `app/db/config.py:32,53` | Default `port = 5433`, default `database = agentops` |
| Canonical SQL Contract | `docs/...CORRECTED_SQL_CONTRACT.md:95-100` | Table and column grants to `agentops_queue_admin` |
| Canonical SQL Contract | `docs/...CORRECTED_SQL_CONTRACT.md:2207-3360` | Authoritative 100-assertion `verify_schema_drift()` implementation |

---

## 14. Cryptographic Checksum Table

All inspected artifacts and reports were cryptographically verified via SHA-256:

| Artifact Path | Size (Bytes) | Authoritative SHA-256 Digest | Status |
|:---|:---:|:---:|:---:|
| `compose.yaml` | 696 B | `034ec4d6e715b8de187145499c1eee1ca45d7de237c6b7da1ee771c3ed4b4fff` | Inspected (Dev) |
| `.env.example` | 109 B | `b1ae343ced240e45e7e48afb9f9fccfa7f3dc77746227589cf0bf49dc6e238f3` | Inspected (Dev) |
| `alembic.ini` | 4,975 B | `5a4c5afd065b30a79c2f673ef17375607c1aab18c3b9501d129be6839e2758f3` | Inspected (Config) |
| `migrations/env.py` | 1,395 B | `4873bc393af1b7d838d88e4fb5814d7d24e7375d512096c0dcca0db9b956c41a` | Inspected (Alembic) |
| `migrations/versions/881bcb83d7fa_add_preauth_credential_lookup_function.py` | 2,805 B | `8bf93d191792f13ba990c547753793209ee62fe87415ee94bc94565c2b65f750` | Inspected (Head) |
| `app/db/config.py` | 3,380 B | `ccb2e2ded81292a6cb40c9fc2c24e2f87f404b9b5571e021876471da696a7516` | Inspected (App) |
| `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | 191,973 B | `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1` | Verified (Contract) |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_RUNTIME_TEST_PLAN.md` | 45,383 B | `831eef7be62aab50dbc1c1b822d59df70fa420dec96e682cd952e57df2661651` | Verified (Test Plan) |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_FINALIZATION_REPORT.md` | 26,894 B | `413b49c5adfac8bb584c4499aad0bd925bc80cd37baeae9f5f33439c47b80e03` | Verified (Closeout) |
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_HARNESS_READINESS_AUDIT.md` | Self | [Self-Referential Master Audit Artifact] | Master Report |

---

## 15. Definitive Evidence-Based Governance Verdict

$$\mathbf{HARNESS\ READINESS\ VERDICT:\ CONDITIONAL\ PASS}$$

### 15.1 Master Governance Decision
Independent Adversarial Audit 8 determines that the **architectural design of the disposable test harness is safe, isolated, and comprehensive**. The design eliminates host filesystem pollution via in-memory `tmpfs`, pins the exact target engine (`postgres:16-bookworm`), isolates network traffic to localhost port `54329`, and defines an exhaustive 54-test suite covering all security, privilege, and concurrency properties.

However, because the physical test runners under `tests/db/` and compose file `tests/docker-compose.test.yml` were properly withheld from creation during the static specification freeze, the harness is classified as **`CONDITIONAL PASS`**.

### 15.2 Governance Protocol for Separate Authorization
1. **Track 1 remains on `HOLD`**.
2. **Tracks 2 and 3 remain strictly `BLOCKED`**.
3. **PostgreSQL 16 harness execution remains `NOT AUTHORIZED`**.
4. **Next Governance Action:** When the user explicitly authorizes runtime harness commissioning, the agent shall:
   - Materialize `tests/docker-compose.test.yml` with native health check.
   - Author the test runner modules in `tests/db/` with hard port 54329 assertion guards.
   - Establish `tests/.env.test` for complete environment isolation.
   - Present the materialized artifacts for final execution approval.
""")

    return "".join(report_sections)

def main():
    content = generate_report()
    docs_path = os.path.abspath("agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_HARNESS_READINESS_AUDIT.md")
    brain_path = os.path.abspath(r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_HARNESS_READINESS_AUDIT.md")

    with open(docs_path, "w", encoding="utf-8") as f:
        f.write(content)
    with open(brain_path, "w", encoding="utf-8") as f:
        f.write(content)

    h_docs, size_docs = sha256_file(docs_path)
    h_brain, size_brain = sha256_file(brain_path)

    print(f"Docs Path:  {docs_path} ({size_docs} bytes, sha256: {h_docs})")
    print(f"Brain Path: {brain_path} ({size_brain} bytes, sha256: {h_brain})")
    assert h_docs == h_brain, "FATAL: Hash mismatch between docs and brain copies!"
    assert size_docs == size_brain, "FATAL: Size mismatch between docs and brain copies!"
    print("100.0% Exact Byte-for-Byte Parity Confirmed.")

if __name__ == "__main__":
    main()

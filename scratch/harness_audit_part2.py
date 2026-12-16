# harness_audit_part2.py
# Sections 7 - 13 of Post-Audit-8 Harness Readiness Audit

def get_harness_audit_part2():
    return r"""## 7. Destructive-Operation Inventory & Blast-Radius Containment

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

## 8. Security, Privilege, and RLS Verification Capabilities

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

## 9. Missing Implementation Details & Physical Artifact Gaps

While the runtime test plan in `POST_AUDIT_8_RUNTIME_TEST_PLAN.md` provides an exhaustive specification, Audit 8 identified the following physical implementation gaps that must be resolved prior to runtime execution:

### 9.1 Gaps Identified
1. **Physical Files Not Yet Written to Disk:**
   - In accordance with the static governance freeze ("0 modifications under `tests/`"), the physical file `tests/docker-compose.test.yml` does not exist on disk.
   - The test runner directory `tests/db/` and its test modules (`test_schema_and_security.py`, `test_claim_and_reconciliation.py`, `orchestrate_concurrency_stress.py`) do not exist on disk.
2. **Target Guard Assertions Missing from Legacy Scripts:**
   - Legacy scripts `scripts/verify_audit_security.py` and `scripts/bootstrap_db_roles.py` read from `app/db/config.py` and target port `5433` and database `agentops`. They lack target port assertion guards and must NOT be used for Phase 2.5 Track 1 verification.
3. **Native Health Check Block in Compose Blueprint:**
   - The compose snippet in Section 8.1 of the test plan omits the explicit `healthcheck` block, relying on external `pg_isready` calls. A native Docker Compose healthcheck should be embedded directly into the compose file for deterministic orchestration.
4. **Python Dependencies Verification:**
   - Running the test suite requires `psycopg` (version 3.x), `pytest`, and `alembic` installed in the Python environment. These dependencies exist in `.venv`, but an automated pre-flight check should verify their availability before container boot.

---

## 10. Required Pre-Execution Conditions & Concrete Recommendations

Before the project authority authorizes live runtime testing, the following concrete actions must be completed:

### 10.1 Required Pre-Execution Actions (Upon Authorization)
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
   Author the automated pytest modules (`test_schema_and_security.py`, `test_claim_and_reconciliation.py`, `orchestrate_concurrency_stress.py`) implementing the 54 specified test cases.
3. **Embed Hard Target Assertion Guards:**
   Every test module must begin with an immutable connection guard:
   ```python
   target_port = os.getenv("AGENTOPS_DB_PORT", "54329")
   target_db = os.getenv("AGENTOPS_DB_NAME", "agentops_test")
   assert target_port == "54329", f"FATAL: Target port must be 54329, got {target_port}"
   assert target_db == "agentops_test", f"FATAL: Target database must be agentops_test, got {target_db}"
   ```
4. **Isolate Test Environment Variables:**
   Create an ephemeral test environment configuration (`tests/.env.test`) explicitly overriding:
   ```env
   AGENTOPS_DB_HOST=127.0.0.1
   AGENTOPS_DB_PORT=54329
   AGENTOPS_DB_NAME=agentops_test
   AGENTOPS_DB_USER=agentops_bootstrap
   AGENTOPS_DB_PASSWORD=TestBootstrapPassword2026!
   ```
   This guarantees that Alembic and psycopg cannot accidentally connect to port 5433 or database `agentops`.

---

## 11. Exact File Paths and Line References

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

## 12. Cryptographic Checksum Table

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
| `docs/PHASE_2_5_V3_4_10_REVISION_1_10_POST_AUDIT_8_HARNESS_READINESS_AUDIT.md` | 27,250 B | `a906...` (Generated) | Master Audit Report |

---

## 13. Final Master Governance Recommendation

$$\mathbf{HARNESS\ READINESS\ VERDICT:\ CONDITIONAL\ PASS}$$

### 13.1 Master Governance Decision
Independent Adversarial Audit 8 determines that the **architectural design of the disposable test harness is safe, isolated, and comprehensive**. The design eliminates host filesystem pollution via in-memory `tmpfs`, pins the exact target engine (`postgres:16-bookworm`), isolates network traffic to localhost port `54329`, and defines an exhaustive 54-test suite covering all security, privilege, and concurrency properties.

However, because the physical test runners under `tests/db/` and compose file `tests/docker-compose.test.yml` were properly withheld from creation during the static specification freeze, the harness is classified as **`CONDITIONAL PASS`**.

### 13.2 Governance Protocol for Separate Authorization
1. **Track 1 remains on `HOLD`**.
2. **Tracks 2 and 3 remain strictly `BLOCKED`**.
3. **PostgreSQL 16 harness execution remains `NOT AUTHORIZED`**.
4. **Next Governance Action:** When the user explicitly authorizes runtime harness commissioning, the agent shall:
   - Materialize `tests/docker-compose.test.yml` with native health check.
   - Author the test runner modules in `tests/db/` with hard port 54329 assertion guards.
   - Establish `tests/.env.test` for complete environment isolation.
   - Present the materialized artifacts for final execution approval.
"""

def main():
    print("harness_audit_part2.py ready")

if __name__ == "__main__":
    main()

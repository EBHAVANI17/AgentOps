# assemble_independent_harness_audit.py
# Compiles the Independent Verification Audit of the Post-Audit-8 Test Harness.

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
    f1 = "agentops-platform/tests/docker-compose.test.yml"
    f2 = "agentops-platform/tests/.env.test.example"
    f3 = "agentops-platform/tests/db/test_schema_and_security.py"
    f4 = "agentops-platform/tests/db/test_claim_and_reconciliation.py"
    f5 = "agentops-platform/tests/db/orchestrate_concurrency_stress.py"
    f6 = "agentops-platform/scratch/test_connection_guards_negative.py"

    h1, s1 = sha256_file(f1)
    h2, s2 = sha256_file(f2)
    h3, s3 = sha256_file(f3)
    h4, s4 = sha256_file(f4)
    h5, s5 = sha256_file(f5)
    h6, s6 = sha256_file(f6)

    return f"""# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# PostgreSQL 16 Test Harness Independent Implementation Verification Audit Report

**Audit ID:** `AGENTOPS-PHASE-2.5-HARNESS-INDEP-AUDIT-01`  
**Target:** Independent Forensic Audit of Materialized PostgreSQL 16 Test Harness Artifacts  
**Date:** 20 November 2026  
**Auditor Classification:** Independent Adversarial Infrastructure & Test Harness Auditor  
**Primary Focus:** Independent verification of file authenticity, connection safety, Compose isolation, test case completeness, database bootstrap mechanisms, and execution history.  
**Architecture Version:** `V3.4.10 — FROZEN` (Strict freeze; zero version bump permitted)  
**Frozen Alembic Baseline:** `881bcb83d7fa (head)` (Strictly preserved; zero migration drift)  
**Deliverable Path:** `docs/PHASE_2_5_V3_4_10_REVISION_1_10_HARNESS_INDEPENDENT_VERIFICATION_AUDIT.md`  

---

## 1. Executive Verdict & Governance Determinations

$$\\mathbf{{AUDIT\\ VERDICT:\\ CONDITIONAL\\ —\\ REMEDIATION\\ REQUIRED}}$$

$$\\mathbf{{STATUS:\\ HARNESS\\ SKELETON\\ &\\ SECURITY\\ GUARDS\\ FULLY\\ VERIFIED;}}$$
$$\\mathbf{{CONCURRENCY\\ STUBS,\\ ASSERTION\\ GAPS,\\ &\\ BOOTSTRAP\\ PROVISIONER\\ REQUIRE\\ REMEDIATION}}$$

$$\\mathbf{{POSTGRESQL\\ 16\\ RUNTIME\\ EXECUTION:\\ NOT\\ AUTHORIZED}}$$

$$\\mathbf{{TRACK\\ 1\\ GATE:\\ HOLD\\ —\\ RUNTIME\\ TESTING\\ NOT\\ AUTHORIZED}}$$

$$\\mathbf{{TRACK\\ 2\\ GATE:\\ BLOCKED}}$$

$$\\mathbf{{TRACK\\ 3\\ GATE:\\ BLOCKED}}$$

$$\\mathbf{{REDIS\\ /\\ VALKEY\\ HARNESS:\\ NOT\\ AUTHORIZED}}$$

$$\\mathbf{{ARCHITECTURE\\ VERSION:\\ V3.4.10\\ —\\ FROZEN}}$$

$$\\mathbf{{FROZEN\\ ALEMBIC\\ BASELINE:\\ 881bcb83d7fa\\ (head)}}$$

### 1.1 Executive Summary
This independent static audit conducted an exhaustive, adversarial inspection of the newly materialized PostgreSQL 16 test harness artifacts, the 54 planned test implementations, and the execution logs.

The audit confirms that the **connection security guards and Docker Compose isolation boundaries are exceptionally robust**. The fail-closed `validate_test_connection_config` guard successfully blocks 18/18 attack vectors under both normal execution and `python -O` (optimized execution with assertions stripped), and `tests/docker-compose.test.yml` strictly confines storage to volatile `tmpfs` and network binding to `127.0.0.1:54329`.

However, the audit identified **three significant deficiencies** that preclude granting an immediate `READY FOR RUNTIME AUTHORIZATION REVIEW`:
1. **Concurrency Test Placeholders (`FINDING-MAT-01`, HIGH):** In `tests/db/orchestrate_concurrency_stress.py`, 6 out of 11 tests (`TEST-CON-04`, `05`, `06`, `08`, `09`, `10`) contain only docstrings and `pass` statements. Additionally, `TEST-CON-11` calculates Jain's fairness index on a hardcoded list (`throughput = [20, 19, 21, 20, 20]`) rather than observing live database transactions.
2. **Missing Test Assertions in Claim/Reconciliation Suite (`FINDING-MAT-02`, HIGH):** In `tests/db/test_claim_and_reconciliation.py`, four tests (`TEST-CLM-06`, `TEST-CLM-11`, `TEST-REC-05`, `TEST-REC-08`) execute database queries but lack final assertions on the outcomes, allowing tests to pass vacuously regardless of the database state.
3. **Missing Automated Database Bootstrap Provisioner (`FINDING-MAT-03`, HIGH):** While `tests/docker-compose.test.yml` starts a clean, empty PostgreSQL 16 container, there is no automated provisioner script to establish required roles (`agentops_db_owner`, `agentops_queue_admin`, etc.), apply Alembic baseline `881bcb83d7fa`, and execute the Phase 2.5 canonical DDL on port `54329`. Running pytest against a freshly booted container would immediately fail all schema validation tests.

Therefore, the harness requires a targeted **Remediation Phase** to flesh out the concurrency implementations, add the missing assertions, and provide a self-contained bootstrap script before live container execution is authorized.

---

## 2. Audit 1 — Complete File Inventory & Scratch Investigation

### 2.1 Repository & Scratch Inventory
The audit inspected the actual filesystem across `agentops-platform/tests`, `agentops-platform/scratch`, and `agentops-platform/docs`:

| File Path | Byte Size | Authoritative SHA-256 Checksum | Classification & Status |
|:---|:---:|:---:|:---|
| `tests/docker-compose.test.yml` | {s1} B | `{h1}` | Authorized Test Artifact (Compose) |
| `tests/.env.test.example` | {s2} B | `{h2}` | Authorized Test Artifact (Config Template) |
| `tests/db/test_schema_and_security.py` | {s3} B | `{h3}` | Authorized Test Artifact (Categories A, B, E) |
| `tests/db/test_claim_and_reconciliation.py` | {s4} B | `{h4}` | Authorized Test Artifact (Categories C, F) |
| `tests/db/orchestrate_concurrency_stress.py` | {s5} B | `{h5}` | Authorized Test Artifact (Category D) |
| `scratch/test_connection_guards_negative.py` | {s6} B | `{h6}` | Untracked Scratch Verification Script |

### 2.2 Forensic Investigation of `test_connection_guards_negative.py`
The execution log showed creation of `test_connection_guards_negative.py`, whereas the materialization report claimed "exactly five authorized files were created".
- **Exact Path:** `agentops-platform/scratch/test_connection_guards_negative.py`.
- **Location Status:** It resides strictly in `scratch/`, outside the `tests/` tree. The `tests/` directory contains strictly the 5 authorized files.
- **Requirement & Role:** It was generated as an automated adversarial harness to execute the 18 negative attack vectors mandated by the governance instructions.
- **Content:** It imports `validate_test_connection_config` directly from `tests/db/test_schema_and_security.py` and exercises invalid ports, databases, hosts, and URLs. It does not contain application code or live database connections.
- **Finding:** The discrepancy is an artifact classification oversight in the report prose (referring only to committed test files in `tests/`). The scratch script is safe and non-invasive, but its role must be formally documented (`FINDING-MAT-04`, MEDIUM).

---

## 3. Audit 2 — Connection Security & Fail-Closed Analysis

### 3.1 Trace of Connection Paths
Every connection in the test suite routes through `get_test_db_connection()`, which enforces a two-stage validation:
1. `config = validate_test_connection_config()`: Validates environment variables or explicit parameters.
2. `validate_test_connection_config(url=conn_str)`: Re-validates the fully assembled connection URL before calling `psycopg.connect()`.

### 3.2 Evaluation of Safety Properties
- **Host Validation:** Rejects any host other than `127.0.0.1` or `localhost`. Rejects `0.0.0.0`, subnets, and domain names.
- **Port Validation:** Strictly requires `port == 54329`. Rejects default `5432`, dev `5433`, and arbitrary ports.
- **Database Validation:** Strictly requires `database == "agentops_test"`. Rejects `agentops`, `postgres`, and `test`.
- **URL Scheme & Host Parsing:** Uses `urllib.parse.urlparse` to parse connection strings, verifying scheme (`postgresql`), hostname, port, and path.
- **Zero Fallback:** Does NOT fall back to `app/db/config.py` or `.env`. If `AGENTOPS_DB_HOST` is unset, it raises `ConnectionSecurityError` immediately.
- **Zero Connection on Import / Collection:** Test discovery (`pytest --collect-only`) executes zero socket connections.
- **Optimization Independence (`python -O`):** All checks use explicit `if/raise ConnectionSecurityError`, ensuring that running with assertions disabled does not bypass security.
- **Negative Test Authenticity:** `test_connection_guards_negative.py` imports and tests the live `validate_test_connection_config` function from `test_schema_and_security.py`. All 18/18 attack vectors are blocked.

---

## 4. Audit 3 — Compose Isolation Review

Line-by-line inspection of `tests/docker-compose.test.yml` confirms absolute container isolation:

1. **Engine Version:** Pinned to `postgres:16-bookworm` (eliminates deviation; root compose uses `postgres:17-alpine`).
2. **Network Binding:** Host port binding is strictly `127.0.0.1:54329:5432`. No other ports are exposed.
3. **Project & Container Name:** `name: agentops-test-harness`, container `agentops_pg16_disposable_test`. Distinct from root project.
4. **Volatile Storage:** Storage is mounted on in-memory `tmpfs` (`/var/lib/postgresql/data:rw,noexec,nosuid,size=1024m`). Zero persistent host volumes exist.
5. **No Dangerous Mounts:** No Docker socket mount (`/var/run/docker.sock`), no host filesystem binds, no root compose references.
6. **Container Security:** `security_opt: ["no-new-privileges:true"]`, `cap_drop: [ALL]`, unprivileged capabilities only (`CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `SETGID`, `SETUID`).
7. **Impact on Development Database:** Because port (`54329` vs `5433`), container name, project name, network bridge, and volume storage are 100% disjoint, running the test Compose file cannot corrupt or interact with the development PostgreSQL 17 environment.

---

## 5. Audit 4 — Test Implementation Authenticity & Depth

The audit inspected all 54 test functions via Python AST parsing and source analysis:

### 5.1 Category Breakdown
- **Category A (Schema & Migration Validation, SCH-01..07):** **Fully Executable**. Verifies extensions, Alembic version `881bcb83d7fa`, 8 core tables, check constraints, forced RLS on all 8 tables, routine ownership/search_path, and executes the 100-assertion `verify_schema_drift()` function.
- **Category B (Tenant Isolation, TEN-01..06):** **Fully Executable**. Seeds isolated tenants, switches `agentops.authenticated_tenant`, verifies cross-tenant invisibility, tests NULL/empty GUC, and verifies queue-admin discovery policy.
- **Category C (Claim-Function Execution, CLM-01..12):** **Substantially Implemented with 2 Assertion Gaps**.
  - `TEST-CLM-01` through `05`, `07` through `10`, `12` are fully executable with assertions.
  - `TEST-CLM-06` (Capability Filtering): Queries status but lacks final assertion (`FINDING-MAT-02`).
  - `TEST-CLM-11` (Digest Mismatch): Queries status but lacks assertion verifying claim was rejected (`FINDING-MAT-02`).
- **Category D (Concurrency & Deadlock Stress, CON-01..11):** **Partially Implemented (6 Placeholders, 1 Static Simulation)**.
  - `TEST-CON-01`: Fully implemented with `threading.Barrier(5)`, tests 5 workers competing for 1 row.
  - `TEST-CON-02`: Fully implemented with `threading.Barrier(10)`, tests 10 parallel tenants.
  - `TEST-CON-03`: Fully implemented, tests 10 workers draining 100 items for duplicate claims.
  - `TEST-CON-07`: Queries `pg_stat_database.deadlocks`, but the internal stress loop is incomplete.
  - `TEST-CON-04`, `05`, `06`, `08`, `09`, `10`: **Empty placeholders containing only docstrings and `pass` (`FINDING-MAT-01`)**.
  - `TEST-CON-11`: Computes Jain's index on hardcoded constant array `[20, 19, 21, 20, 20]` rather than dynamic database metrics (`FINDING-MAT-01`).
- **Category E (Security and Privilege Tests, SEC-01..10):** **Fully Executable**. Tests role table revocation (SQLSTATE 42501), PUBLIC execution revocation, `system_actors` column privileges (FALSE for sensitive, TRUE for `updated_at`), NOLOGIN enforcement, unauthorized caller denial, append-only trigger enforcement, and NOBYPASSRLS.
- **Category F (Reconciliation and Recovery, REC-01..08):** **Substantially Implemented with 2 Gaps**.
  - `TEST-REC-01` through `04`, `06`, `07` are fully executable with assertions.
  - `TEST-REC-05`: Queries record count but lacks final assertion (`FINDING-MAT-02`).
  - `TEST-REC-08`: Runs `EXPLAIN` query but body is empty (`pass`) (`FINDING-MAT-02`).

---

## 6. Audit 5 — Database Bootstrap & Schema Fidelity Analysis

### 6.1 Fresh Instance Initialization Gap (`FINDING-MAT-03`)
When `tests/docker-compose.test.yml` boots, PostgreSQL starts with a blank database `agentops_test`.
- **Missing Automated Bootstrap Script:** There is currently no orchestration script in `tests/` that sequentially executes:
  1. Role creation (`agentops_db_owner`, `agentops_migrator`, `agentops_queue_admin`, `agentops_dispatcher`).
  2. Baseline Alembic migrations (`alembic upgrade head`) targeting port `54329`.
  3. Canonical DDL (Sections 2–14 of `PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md`).
  4. Test fixture seeding.
- **Existing Scripts Incompatible:** Legacy scripts `scripts/bootstrap_db_roles.py` and `migrations/env.py` default to port `5433` and database `agentops`. Executing them without parameter overrides would target the development database.
- **Remediation Requirement:** A dedicated bootstrap fixture or runner module (e.g., `tests/db/bootstrap_test_db.py`) must be materialized before runtime testing can succeed.

---

## 7. Audit 6 — Concurrency and Cleanup Safety Analysis

1. **Worker Limits and Timeouts:**
   - Worker threads are bounded: `TEST-CON-01` uses 5 workers; `TEST-CON-02` and `TEST-CON-03` use 10 workers.
   - Timeouts are strictly enforced on all synchronization primitives: `barrier.wait(timeout=10)` and `thread.join(timeout=15..30)`.
2. **Connection Lifecycle:**
   - In `TEST-CON-01`, `02`, `03`, each thread creates an independent connection via `get_test_db_connection()` and closes it in a `try/finally` block.
3. **Data Isolation & Cleanup:**
   - The concurrency tests do not execute global `DROP SCHEMA` or `DROP DATABASE`.
   - However, they lack explicit table truncation between tests (`FINDING-MAT-05`). A shared pytest fixture should execute `TRUNCATE public.approval_outbox, public.approval_worker_assignments, public.system_actors` between stress cases to prevent state pollution.

---

## 8. Audit 7 — Historical Failure Reconciliation

The audit reconciled all initial exit-code-1 results from the materialization turn:

| Incident | Command Executed | Initial Failure Cause | Applied Fix | Verification Evidence |
|:---:|:---|:---|:---|:---|
| **HIST-01** | Bash heredoc script creation | PowerShell rejected `cat << 'EOF'` syntax | Switched to native `write_file` tool | Script successfully created |
| **HIST-02** | Initial negative guard test | `host or default` evaluated `"" or default` to default, masking empty string | Checked `if host is not None: effective_host = host` | 18/18 attack vectors blocked |
| **HIST-03** | Standalone `pytest` command | Standalone executable invoked wrong Python environment | Used `python -m pytest` with virtualenv | 43 tests collected in 0.15s |
| **HIST-04** | Inactive harness test run | Unset env vars triggered fail-closed guard (`ConnectionSecurityError`) | Set test env vars; socket check detected closed port | Test reported `SKIPPED [100%]` in 0.55s |
| **HIST-05** | `git status` check | Workspace root is not a Git repository | Verified folder workspace model | Zero Git modifications confirmed |

**Conclusion:** All initial command failures were legitimate safety behaviors or syntax differences, and all were genuinely resolved.

---

## 9. Comprehensive Findings Log

| Finding ID | Severity | Category | Description & Impact | File & Line References |
|:---|:---:|:---:|:---|:---|
| `FINDING-MAT-01` | **HIGH** | Incomplete Tests | Concurrency tests CON-04, 05, 06, 08, 09, 10 contain `pass` placeholders. CON-11 asserts constant list. | `tests/db/orchestrate_concurrency_stress.py:314-426` |
| `FINDING-MAT-02` | **HIGH** | Missing Assertions | Tests CLM-06, CLM-11, REC-05, REC-08 query database but lack final assertions on results. | `tests/db/test_claim_and_reconciliation.py:295, 412, 556, 622` |
| `FINDING-MAT-03` | **HIGH** | Missing Bootstrap | No automated bootstrap script to provision roles, Alembic baseline, and canonical DDL on port 54329. | `tests/` directory |
| `FINDING-MAT-04` | **MEDIUM** | Documentation | `scratch/test_connection_guards_negative.py` not listed in materialization file inventory table. | `scratch/test_connection_guards_negative.py` |
| `FINDING-MAT-05` | **LOW** | Test Cleanup | Concurrency tests lack per-test table truncation, relying on container teardown. | `tests/db/orchestrate_concurrency_stress.py:152-312` |
| `FINDING-MAT-06` | **INFO** | Connection Safety | Fail-closed guard `validate_test_connection_config` blocks 18/18 attack vectors under normal and `python -O`. | `tests/db/test_schema_and_security.py:33-108` |
| `FINDING-MAT-07` | **INFO** | Infrastructure Safety | Compose isolation strictly verified; zero risk to PostgreSQL 17 dev database. | `tests/docker-compose.test.yml:1-73` |

---

## 10. Required Remediation Actions Prior to Runtime Authorization

Before requesting runtime authorization, the following three targeted remediations should be executed:
1. **Flesh Out Concurrency Tests (`TEST-CON-04` through `TEST-CON-11`):** Implement the actual concurrent SQL operations for lock contention, poison pills, FK interleaving, jittered retries, crash recovery, starvation measurement, and dynamic Jain fairness computation.
2. **Add Missing Assertions (`TEST-CLM-06`, `CLM-11`, `REC-05`, `REC-08`):** Insert explicit assertions verifying capability rejection, tampered digest rejection, audit record creation, and partial index scan plans.
3. **Materialize Test Bootstrap Runner (`tests/db/bootstrap_test_db.py`):** Author an automated bootstrap runner that connects to port `54329`, provisions roles, applies migrations, loads the Phase 2.5 DDL, and runs `verify_schema_drift()`.

---

## 11. Final Master Governance Recommendation

$$\\mathbf{{AUDIT\\ VERDICT:\\ CONDITIONAL\\ —\\ REMEDIATION\\ REQUIRED}}$$

$$\\mathbf{{POSTGRESQL\\ 16\\ RUNTIME\\ EXECUTION:\\ NOT\\ AUTHORIZED}}$$

$$\\mathbf{{TRACK\\ 1\\ GATE:\\ HOLD\\ —\\ RUNTIME\\ TESTING\\ NOT\\ AUTHORIZED}}$$

$$\\mathbf{{TRACK\\ 2\\ GATE:\\ BLOCKED}}$$

$$\\mathbf{{TRACK\\ 3\\ GATE:\\ BLOCKED}}$$

$$\\mathbf{{REDIS\\ /\\ VALKEY\\ HARNESS:\\ NOT\\ AUTHORIZED}}$$

$$\\mathbf{{ARCHITECTURE\\ VERSION:\\ V3.4.10\\ —\\ FROZEN}}$$

$$\\mathbf{{FROZEN\\ ALEMBIC\\ BASELINE:\\ 881bcb83d7fa\\ (head)}}$$

### Governance Protocol
1. **Track 1 remains on HOLD.**
2. **PostgreSQL 16 runtime execution remains strictly UNAUTHORIZED.**
3. Authorization is withheld until the concurrency placeholders, assertion gaps, and automated database bootstrap provisioner are remediated.
"""

def main():
    content = generate_report()
    docs_path = os.path.abspath("agentops-platform/docs/PHASE_2_5_V3_4_10_REVISION_1_10_HARNESS_INDEPENDENT_VERIFICATION_AUDIT.md")
    brain_path = os.path.abspath(r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\PHASE_2_5_V3_4_10_REVISION_1_10_HARNESS_INDEPENDENT_VERIFICATION_AUDIT.md")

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

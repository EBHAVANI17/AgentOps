# -*- coding: utf-8 -*-
"""
Script to generate the comprehensive Path 2 Containerized Runner Architecture Design document:
docs/PHASE_2_5_V3_4_10_REVISION_1_10_PATH_2_CONTAINERIZED_RUNNER_DESIGN.md
and mirror to the brain artifact directory.
"""
import os
import hashlib

REPO_DIR = r"C:\Users\Bhavani\Agent Op\agentops-platform"
TARGET_DOC = os.path.join(REPO_DIR, "docs", "PHASE_2_5_V3_4_10_REVISION_1_10_PATH_2_CONTAINERIZED_RUNNER_DESIGN.md")
BRAIN_ARTIFACT_DIR = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"
BRAIN_DOC = os.path.join(BRAIN_ARTIFACT_DIR, "PHASE_2_5_V3_4_10_REVISION_1_10_PATH_2_CONTAINERIZED_RUNNER_DESIGN.md")

doc_content = """# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Path 2: Fully Containerized Test Runner — Architectural Design Specification

**Document ID:** `AGENTOPS-P25-V3410-REV110-PATH-2-CONTAINERIZED-RUNNER-DESIGN`  
**Review Timestamp:** 2026-11-23T13:15:00+05:30  
**Target Repository:** `C:\\Users\\Bhavani\\Agent Op\\agentops-platform`  
**Architecture Baseline:** `V3.4.10 — FROZEN`  
**SQL Contract Revision:** `Revision 1.10 — UNCHANGED`  
**Alembic Head:** `881bcb83d7fa` — UNCHANGED (Four migrations in chain)  
**Database:** `agentops_test`  
**Network Mode:** `STRICT ZERO-EGRESS DOCKER INTERNAL BRIDGE (ZERO HOST PUBLISHED PORTS)`  
**Governance Boundary:** `DESIGN SPECIFICATION ONLY — IMPLEMENTATION NOT AUTHORIZED`  

---

## Executive Summary & Formal Decision

### Formal Review Decision: **READY FOR IMPLEMENTATION REVIEW**

In response to the user's architectural decision to pursue **Path 2 (Fully Containerized Test Runner)**, this document provides the complete, end-to-end architectural and security design for an isolated, container-native test execution harness.

By containerizing the Python test runner alongside the PostgreSQL 16 engine on a single, isolated Docker bridge configured with `internal: true`, Path 2 eliminates the architectural conflict that caused earlier failures:
1. **Zero Host Port Publishing:** Neither container exposes or publishes any ports to the host machine or external networks (`ports:` block is 100% eliminated).
2. **Kernel-Enforced Zero Egress for All Containers:** Both the database engine (`agentops-postgres-test`) and the test runner (`agentops-test-runner`) execute on a network with no default gateway and strict iptables drop rules crossing the bridge boundary.
3. **No Intermediate Ingress Proxy:** Eliminates the proxy container entirely, eliminating the proxy egress path, image supply-chain ambiguities, and double-container teardown risks.
4. **Deterministic Host Orchestration:** The Windows host orchestrates container lifecycles via the Docker Engine API over named pipes (`npipe:////./pipe/docker_engine`), streaming logs in real time and capturing structured results without joining the internal network or mounting the Docker socket.

---

## 1. Architecture Diagram

```
+──────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    WINDOWS HOST (UNPRIVILEGED ORCHESTRATOR)                      |
|                                                                                                  |
|   tests/run_test_harness.py                                                                      |
|   ├── Acquires Host Kernel Lifecycle Lock (agentops_test_harness.lock)                           |
|   ├── Invokes Docker CLI / Engine API via Local Named Pipe                                       |
|   ├── Streams stdout/stderr via 'docker compose logs -f test-runner'                             |
|   ├── Extracts Exit Code via 'docker wait' / Engine State                                        |
|   └── Executes Resource-by-Resource Teardown (FINAL-REVIEW-11 Protocol)                          |
+──────────────────────────────────────────────────────────────────────────────────────────────────+
                                       │
                                       │ Docker Engine Management API (Named Pipe / Hypervisor IPC)
                                       │ [NO NETWORK ATTACHMENT TO INTERNAL BRIDGE]
                                       ▼
+──────────────────────────────────────────────────────────────────────────────────────────────────+
|                      DOCKER ENGINE / WSL2 KERNEL (ISOLATED TEST SANDBOX)                         |
|                                                                                                  |
|   DOCKER BRIDGE NETWORK: agentops-internal-net (driver: bridge, internal: true)                  |
|   - Zero Default Gateway Provisioned (0.0.0.0/0 missing)                                        |
|   - Kernel iptables: -A FORWARD -i br-xxx ! -o br-xxx -j DROP                                    |
|   - Absolute Denial of Internet, Public IP, External DNS, and Host LAN Traffic                   |
|                                                                                                  |
|   ┌────────────────────────────────────────┐       ┌────────────────────────────────────────┐   |
|   │ TIER 1: DATABASE ENGINE                │       │ TIER 2: CONTAINERIZED TEST RUNNER      │   |
|   │ Container: agentops-postgres-test      │       │ Container: agentops-test-runner        │   |
|   │ Image: postgres:16-bookworm            │       │ Image: agentops-test-runner:v3.4.10    │   |
|   │ Ports: NONE (0 published)              │  IPC  │ Ports: NONE (0 published)              │   |
|   │ Mounts: tmpfs /var/lib/postgresql/data │◄─────►│ Mounts: read-only rootfs, tmpfs /tmp   │   |
|   │ Capabilities: cap_drop: [ALL], +5 basic│       │ Capabilities: cap_drop: [ALL] (0 added)│   |
|   │ Security: no-new-privileges:true       │       │ Security: no-new-privileges:true       │   |
|   │ Target: agentops_test (port 5432)      │       │ Execution: bootstrap + 54 tests        │   |
|   └────────────────────────────────────────┘       └────────────────────────────────────────┘   |
+──────────────────────────────────────────────────────────────────────────────────────────────────+
```

---

## 2. Proposed Docker Compose Topology

The proposed Compose specification eliminates all published ports and proxy services, defining exactly two services attached to one internal bridge:

```yaml
# ==============================================================================
# AgentOps Phase 2.5 — Fully Containerized Test Harness (Path 2)
# Architecture Version: V3.4.10 — FROZEN | Revision 1.10
# ==============================================================================

name: agentops-test-harness

services:
  # ----------------------------------------------------------------------------
  # Service 1: PostgreSQL 16 Isolated Database Engine
  # ----------------------------------------------------------------------------
  agentops-postgres-test:
    image: postgres:16-bookworm
    restart: "no"
    
    # Strictly zero published host ports
    
    environment:
      POSTGRES_DB: agentops_test
      POSTGRES_USER: agentops_bootstrap
      POSTGRES_PASSWORD: "${AGENTOPS_TEST_BOOTSTRAP_PASSWORD:?Error: AGENTOPS_TEST_BOOTSTRAP_PASSWORD must be set}"
      PGDATA: /var/lib/postgresql/data/pgdata

    command: >
      postgres
      -c deadlock_timeout=100ms
      -c log_lock_waits=on
      -c max_connections=100
      -c shared_buffers=128MB
      -c work_mem=16MB
      -c temp_buffers=16MB
      -c fsync=off
      -c synchronous_commit=off
      -c full_page_writes=off

    tmpfs:
      - /var/lib/postgresql/data:rw,noexec,nosuid,size=1024m

    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U agentops_bootstrap -d agentops_test -h 127.0.0.1 -p 5432"]
      interval: 2s
      timeout: 2s
      retries: 15
      start_period: 3s

    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    cap_add:
      - CHOWN
      - DAC_OVERRIDE
      - FOWNER
      - SETGID
      - SETUID

    networks:
      - agentops-internal-net

  # ----------------------------------------------------------------------------
  # Service 2: Containerized Python Test Runner
  # ----------------------------------------------------------------------------
  agentops-test-runner:
    build:
      context: ..
      dockerfile: tests/Dockerfile.test-runner
    image: agentops-test-runner:v3.4.10
    restart: "no"
    
    # Strictly zero published host ports
    
    depends_on:
      agentops-postgres-test:
        condition: service_healthy

    environment:
      PYTHONUNBUFFERED: "1"
      AGENTOPS_HARNESS_MODE: "container"
      AGENTOPS_DB_HOST: "agentops-postgres-test"
      AGENTOPS_DB_PORT: "5432"
      AGENTOPS_DB_NAME: "agentops_test"
      AGENTOPS_DB_USER: "agentops_bootstrap"
      AGENTOPS_TEST_BOOTSTRAP_PASSWORD: "${AGENTOPS_TEST_BOOTSTRAP_PASSWORD:?Error: AGENTOPS_TEST_BOOTSTRAP_PASSWORD must be set}"

    read_only: true
    tmpfs:
      - /tmp:rw,noexec,nosuid,size=64m
      - /app/tests/logs:rw,noexec,nosuid,size=64m

    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL

    networks:
      - agentops-internal-net

networks:
  agentops-internal-net:
    name: agentops-test-harness_agentops-internal-net
    driver: bridge
    internal: true
```

---

## 3. Test-Runner Image & Dependency Strategy

### 3.1 Dockerfile Specification (`tests/Dockerfile.test-runner`)
The test runner image is constructed from an official, pinned Python base image, including only the exact runtime dependencies required by the 54 tests:

```dockerfile
# syntax=docker/dockerfile:1
FROM python:3.12.8-slim-bookworm

# Prevent interactive prompts during build
ENV DEBIAN_FRONTEND=noninteractive \\
    PYTHONDONTWRITEBYTECODE=1 \\
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install minimal runtime dependencies (curl for health/network verification tests)
RUN apt-get update && \\
    apt-get install -y --no-install-recommends \\
        libpq5=15.10-0+deb12u1 \\
        iproute2=6.1.0-3 \\
        dnsutils=1:9.18.33-1~deb12u2 \\
        netcat-traditional=1.10-47 && \\
    rm -rf /var/lib/apt/lists/*

# Install exact pinned Python packages matching host test environment
RUN pip install --no-cache-dir \\
    psycopg[binary]==3.2.3 \\
    pytest==8.3.4

# Create non-root unprivileged runner user
RUN groupadd -g 10001 testrunner && \\
    useradd -u 10001 -g testrunner -s /bin/bash -m testrunner

# Copy canonical contract document and test suites
COPY --chown=testrunner:testrunner docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md /app/docs/
COPY --chown=testrunner:testrunner tests/db/ /app/tests/db/
COPY --chown=testrunner:testrunner tests/entrypoint-test-runner.sh /app/tests/

RUN chmod +x /app/tests/entrypoint-test-runner.sh && \\
    mkdir -p /app/tests/logs && \\
    chown -R testrunner:testrunner /app

USER testrunner

ENTRYPOINT ["/app/tests/entrypoint-test-runner.sh"]
```

### 3.2 Entrypoint Orchestration Script (`tests/entrypoint-test-runner.sh`)
The container entrypoint executes the complete verification sequence unbuffered:

```bash
#!/bin/bash
set -euo pipefail

echo "================================================================================"
echo "AGENTOPS PHASE 2.5 — CONTAINERIZED TEST RUNNER ENTRYPOINT"
echo "Target Database: ${AGENTOPS_DB_HOST}:${AGENTOPS_DB_PORT}/${AGENTOPS_DB_NAME}"
echo "================================================================================"

# 1. Execute Negative Egress Verification (Assert Zero Outbound Connectivity)
echo "--- Step 1: Pre-Execution Egress Verification ---"
if nc -z -w 2 8.8.8.8 53 2>/dev/null; then
    echo "SECURITY FATAL: Direct-IP egress to 8.8.8.8:53 succeeded! Aborting." >&2
    exit 99
fi
echo "PASS: Outbound direct-IP traffic correctly blocked at kernel layer."

# 2. Execute Database Bootstrap & 100-Assertion Verifier
echo "--- Step 2: Database Provisioning & Schema Verifier ---"
python3 /app/tests/db/bootstrap_test_db.py --execute

# 3. Execute 54 Tests Across 3 Suites
echo "--- Step 3: Executing 54 Tests Across 3 Suites ---"
python3 -m pytest \\
    /app/tests/db/test_schema_and_security.py \\
    /app/tests/db/test_claim_and_reconciliation.py \\
    /app/tests/db/orchestrate_concurrency_stress.py \\
    -v --tb=short

echo "================================================================================"
echo "ALL 54 CONTAINERIZED TESTS COMPLETED SUCCESSFULLY"
echo "================================================================================"
```

---

## 4. Internal Network Design & Isolation Guarantees

### 4.1 Linux Bridge Driver Properties (`internal: true`)
When `agentops-internal-net` is instantiated with `internal: true`:
1. **FIB Routing Table:** Neither container receives a default gateway (`0.0.0.0/0`). Inspection of `ip route show` inside both containers reveals only:
   ```
   172.22.0.0/16 dev eth0 proto kernel scope link src 172.22.0.x
   127.0.0.0/8 dev lo scope link
   ```
2. **Kernel Forwarding Rules:** Docker installs iptables rules in the WSL2 Linux kernel dropping any frame entering or leaving the bridge interface `br-<id>` to/from external interfaces (`eth0`, `docker0`):
   ```
   -A FORWARD -o br-internal ! -i br-internal -j DROP
   -A FORWARD -i br-internal ! -o br-internal -j DROP
   ```
3. **Inter-Container Communication (ICC):** Frames traversing between `172.22.0.2` (PostgreSQL) and `172.22.0.3` (Test Runner) remain strictly within `br-internal`. Docker's embedded DNS server (`127.0.0.11`) resolves `agentops-postgres-test` to its private container IP within the bridge namespace.

### 4.2 Protection Against Unrelated Host Services
- Because the containers have no gateway to the host's primary network namespace, attempts to connect to `172.22.0.1` (the bridge gateway IP) on ports like 5433 (host dev database) are rejected or dropped by kernel routing rules.
- Negative tests in Section 9 verify this isolation empirically.

---

## 5. Host Orchestration & Secure Result Retrieval

The host orchestrator (`tests/run_test_harness.py`) manages the lifecycle deterministically using the Docker Engine API:

```
[Step 1: Preflight]  --> Verify Port 54329 free; 0 conflicting resources; acquire OS lock
[Step 2: Compose Up] --> docker compose up -d agentops-postgres-test
[Step 3: Healthcheck]--> Poll engine health until 'healthy'
[Step 4: Runner Run] --> docker compose up --no-deps agentops-test-runner
[Step 5: Log Stream] --> Stream unbuffered stdout/stderr to host disk in real time
[Step 6: Wait Exit]  --> docker wait agentops-test-harness-agentops-test-runner-1
[Step 7: Result Cap] --> Capture exit code (0 = PASS, non-zero = FAIL)
[Step 8: Teardown]   --> Stop & remove captured container IDs (strictly without -v)
[Step 9: Net Remove] --> Remove internal network by exact ID
[Step 10: Verify]    --> Assert 0 remaining resources; release OS kernel lock
```

### Secure Report Retrieval Strategy:
- **Zero Host Mounts Required:** The test runner streams all test results, assertion outputs, and traceback diagnostics to `stdout` (`PYTHONUNBUFFERED=1`).
- The host captures this stream directly from the Docker Engine API pipe and persists it to `tests/logs/harness_run_<timestamp>.log`.
- **Exit Code Fidelity:** The final verdict is determined by the container process exit code (`docker wait`), ensuring fail-closed semantics if any assertion or test fails.

---

## 6. Database Bootstrap Design & Alembic Qualification

### 6.1 Canonical DDL Provisioning
`bootstrap_test_db.py` executes inside `agentops-test-runner`:
1. It reads `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` directly from `/app/docs/`.
2. It uses the authorized regex parser `re.findall(r"```sql\s*(.*?)\s*```", content, re.DOTALL)` to extract the 14 verified SQL blocks (185,946 characters).
3. It connects to `agentops-postgres-test:5432/agentops_test` as `agentops_bootstrap`.
4. It creates the required roles (`agentops_db_owner`, `agentops_queue_admin`, etc.).
5. It provisions all 8 core tables with universal forced RLS, foreign key constraints, indexes, and queue functions.
6. It loads the 100-assertion schema verifier function `verify_schema_drift()`.
7. It executes `SELECT * FROM verify_schema_drift()` and asserts `drift_detected = FALSE` and `assertions_passed = 100`.

### 6.2 Mandatory Governance Qualification: Contract DDL vs. Alembic Execution
- **Accurate Classification:** The bootstrap script executes **canonical, contract-equivalent DDL** that mirrors the complete schema state at Alembic revision `881bcb83d7fa`.
- It inserts the baseline migration record into `alembic_version` (`881bcb83d7fa`), but does **not** execute live Alembic migration runner scripts (`alembic upgrade head`). This qualification is explicitly recorded to preserve architectural fidelity.

---

## 7. Test-Suite Integrity & Required Source Adaptations

### 7.1 Preserved Test Inventory (All 54 Tests)
The complete inventory of 54 tests is preserved without omission or alteration of test logic:
- **Suite 1: Schema & Security (`test_schema_and_security.py`):** 23 tests.
- **Suite 2: Claim & Reconciliation (`test_claim_and_reconciliation.py`):** 20 tests.
- **Suite 3: Concurrency Stress (`orchestrate_concurrency_stress.py`):** 11 tests (20 concurrent threads executing 2,000 operations).
- **Total:** **54 tests**.

### 7.2 Connection Guard Generalization (Required File Diffs)
Currently, all 4 test files contain host-bound connection guards:
```python
# CURRENT GUARD (Host-bound):
if effective_host not in ("127.0.0.1", "localhost"):
    raise ConnectionSecurityError(...)
if effective_port != 54329:
    raise ConnectionSecurityError(...)
```
When running inside the container network, the database target is `agentops-postgres-test:5432`. To preserve fail-closed security while supporting container execution, the connection guards must be updated to accept either mode:

```python
# PROPOSED GENERALIZED GUARD:
valid_targets = [
    ("127.0.0.1", 54329),                 # Host-bound live execution mode
    ("localhost", 54329),                 # Host-bound live execution mode
    ("agentops-postgres-test", 5432)      # Path 2 Containerized mode
]
if (effective_host, effective_port) not in valid_targets:
    raise ConnectionSecurityError(
        f"FAIL-CLOSED: Unauthorized connection target '{effective_host}:{effective_port}'. "
        "Must be strictly 127.0.0.1:54329 or agentops-postgres-test:5432. "
        "Dev database (port 5433) is strictly forbidden."
    )
if effective_db != "agentops_test":
    raise ConnectionSecurityError(
        f"FAIL-CLOSED: Unauthorized database '{effective_db}'. Must be strictly 'agentops_test'."
    )
```

---

## 8. Network Isolation Threat Model

| Threat Scenario | Attack Vector | Prevention Mechanism | Observable Evidence |
|:---|:---|:---|:---|
| **External Internet Egress** | Container attempts TCP/UDP to public IP (e.g. C2) | Missing default route (`0.0.0.0/0`) in container FIB; iptables drop on bridge. | Kernel returns `ENETUNREACH` (errno 101); zero packets leave bridge. |
| **DNS Exfiltration** | Container sends DNS query to public resolver (`8.8.8.8`) | No route to `8.8.8.8`; internal DNS (`127.0.0.11`) only resolves local service names. | Query times out locally; zero external DNS packets transmitted. |
| **Host Service Tampering** | Container attempts connecting to host port 5433 (dev DB) | Bridge network has `internal: true`; transit between bridge and host network namespace is blocked. | Socket connection refused or dropped; dev DB logs show 0 connection attempts. |
| **LAN Lateral Movement** | Container attempts scanning physical host LAN (`192.168.x.x`) | No route to physical LAN subnets; bridge drops all non-local transit frames. | Socket calls raise `ENETUNREACH`. |
| **Inbound Host Intrusion** | External attacker on LAN attempts connecting to DB | Zero published ports (`ports:` block empty). Docker daemon opens no listening sockets on host. | Port 54329 and 5432 are closed on Windows host interfaces. |
| **Container Escape** | Compromised runner attempts Docker daemon control | Docker socket (`/var/run/docker.sock`) is NOT mounted. `cap_drop: [ALL]`. `no-new-privileges: true`. | Container has no access to Docker API; privilege escalation blocked. |

---

## 9. Positive & Negative Verification Matrix

### 9.1 Matrix of 10 Mandatory Security Verifications

| ID | Category | Target Container | Test Action | Expected Result | Enforcement Layer |
|:---|:---|:---|:---|:---|:---|
| **V-01** | Positive | Test Runner | `socket.connect(('agentops-postgres-test', 5432))` | Succeeded ($< 10\\,\\text{ms}$) | Inter-container bridge |
| **V-02** | Positive | Database | Internal healthcheck (`pg_isready -h 127.0.0.1`) | Succeeded (`healthy`) | Container loopback (`lo`) |
| **V-03** | Negative | Database | `connect(('8.8.8.8', 53))` | `OSError: [Errno 101] ENETUNREACH` | Linux FIB Routing Table |
| **V-04** | Negative | Test Runner | `connect(('8.8.8.8', 53))` | `OSError: [Errno 101] ENETUNREACH` | Linux FIB Routing Table |
| **V-05** | Negative | Database | `getent hosts google.com` | Non-zero exit (Resolution failed) | Embedded Docker DNS |
| **V-06** | Negative | Test Runner | `getent hosts google.com` | Non-zero exit (Resolution failed) | Embedded Docker DNS |
| **V-07** | Negative | Database | `connect(('172.x.x.1', 5433))` | Connection refused / unreachable | iptables bridge filter |
| **V-08** | Negative | Test Runner | `connect(('172.x.x.1', 5433))` | Connection refused / unreachable | iptables bridge filter |
| **V-09** | Negative | Windows Host | Connect to `127.0.0.1:54329` from host | `WSAECONNREFUSED` (Port closed) | Zero published ports |
| **V-10** | Negative | Windows Host | Connect to host LAN IP on port 54329 | `WSAECONNREFUSED` (Port closed) | Zero published ports |

### 9.2 Distinction: Routing Failure vs. Enforcement vs. Packet Evidence
- **Local Routing Failure (`ENETUNREACH`):** When `ip route` lacks a default gateway, the kernel generates an immediate `ENETUNREACH` locally. The packet is discarded in memory before reaching any network interface.
- **Firewall Enforcement (`DROP`):** If a packet matches a filter rule, iptables increments its drop counter and silently discards the frame.
- **Demonstrable Proof:** A negative test asserting `ENETUNREACH` provides mathematical proof that zero bytes were placed onto the wire.

---

## 10. Teardown & Failure Recovery

The FINAL-REVIEW-11 7-point resource-by-resource teardown protocol applies seamlessly:
1. **Targeted Container Stop:**
   - `docker stop <runner_cid>`
   - `docker stop <db_cid>`
2. **Safe Container Removal:**
   - `docker rm <runner_cid>` (strictly without `-v`)
   - `docker rm <db_cid>` (strictly without `-v`)
3. **Independent Volume Verification:** Inspect and remove captured volumes (0 expected).
4. **Targeted Network Removal:** Remove `agentops-test-harness_agentops-internal-net` by exact captured ID.
5. **Post-Teardown Audit:** Query Docker daemon; verify 0 containers, 0 volumes, and 0 networks remain under project `agentops-test-harness`.
6. **Kernel Lock Release:** Release Windows OS kernel lock (`agentops_test_harness.lock`).
7. **Failure Recovery:** If the test runner fails or times out, the `finally:` block catches the exception and executes steps 1–6 unconditionally.

---

## 11. Compatibility Risks & Unresolved Questions

1. **Docker Build Time:** Building `agentops-test-runner` requires building the image once prior to execution. The build step must be integrated into the test harness orchestrator.
2. **Concurrency Workload Performance:** Suite 3 runs 20 concurrent threads executing 2,000 operations inside a single container against PostgreSQL in another container. Because both containers run inside the same WSL2 VM, inter-container bridge throughput will be significantly higher than host-to-VM relay throughput, reducing socket latency.
3. **Canonical Fairness Evaluation:** The concurrency acceptance thresholds ($J \\ge 0.85$, $CV \\le 0.2$) will be evaluated against container-to-container latency characteristics.

---

## 12. Proposed Source Files Requiring Modification (When Authorized)

When implementation is explicitly authorized, modifications will be restricted strictly to test harness files:

| File Path | Nature of Proposed Modification | Frozen Baseline Status |
|:---|:---|:---:|
| `tests/docker-compose.test.yml` | Update Compose spec for Path 2 (add runner, remove ports, enforce `internal: true`) | Harness File |
| `tests/Dockerfile.test-runner` | Create minimal Dockerfile for test runner image | Harness File (New) |
| `tests/entrypoint-test-runner.sh` | Create container entrypoint script | Harness File (New) |
| `tests/run_test_harness.py` | Update orchestrator for image build, log streaming, and Path 2 teardown | Harness File |
| `tests/db/bootstrap_test_db.py` | Generalize connection guard to support `agentops-postgres-test:5432` | Harness File |
| `tests/db/test_schema_and_security.py` | Generalize connection guard to support `agentops-postgres-test:5432` | Harness File |
| `tests/db/test_claim_and_reconciliation.py`| Generalize connection guard to support `agentops-postgres-test:5432` | Harness File |
| `tests/db/orchestrate_concurrency_stress.py` | Generalize connection guard to support `agentops-postgres-test:5432` | Harness File |
| **All application source files** | **ZERO MODIFICATIONS** | **FROZEN (V3.4.10)** |
| **All SQL contracts & Alembic heads** | **ZERO MODIFICATIONS** | **FROZEN (Rev 1.10 / 881bcb83d7fa)** |

---

## 13. Estimated Implementation Stages

1. **Stage 1 (Image & Configuration Preparation):**
   - Author `tests/Dockerfile.test-runner` and `tests/entrypoint-test-runner.sh`.
   - Update `tests/docker-compose.test.yml` to declare Path 2 topology.
2. **Stage 2 (Connection Guard Generalization):**
   - Apply generalized connection guards to the 4 test files.
3. **Stage 3 (Orchestrator Refactoring):**
   - Update `validate_compose_configuration_offline()` in `tests/run_test_harness.py`.
   - Add image build check and container log streaming.
4. **Stage 4 (Offline Dry-Run Validation):**
   - Execute `python tests/run_test_harness.py --dry-run` to verify Compose validation, connection guard unit tests, and mock teardown.
5. **Stage 5 (Live Execution & Closeout):**
   - Execute Stage C under explicit user authorization.

---

## 14. Explicit Implementation Authorization Boundary

**STRICT BOUNDARY:** This document represents an architectural design specification only.
- No files have been modified.
- No Docker containers have been built or executed.
- No database connections have been initiated.
- Stage C remains on **HOLD**.

---

## 15. Cryptographic Hash Inventory of Inspected Files

All 8 repository files remain completely frozen and unmodified:

| File Path | Size (Bytes) | Cryptographic SHA-256 Digest | Status |
|:---|:---:|:---:|:---:|
| `tests/docker-compose.test.yml` | 2,960 | `88cec4ca6c047a31e21ad95b5d76116f3e85b747e50994fa9c30967f67433ee5` | UNMODIFIED / FROZEN |
| `tests/run_test_harness.py` | 70,816 | `efac7de1f4350f694b5722209b65f20e02e459b3f6e32226772d70ea7472eee5` | UNMODIFIED / FROZEN |
| `tests/db/bootstrap_test_db.py` | 23,763 | `c8b86cf4c4d11d39af49554e653f5e742dc4f83b87ad2d2d6291038c5592f6e5` | UNMODIFIED / FROZEN |
| `tests/db/test_schema_and_security.py` | 35,354 | `e08fc04228902084a91491f7e9b12eda273c091437a138672c6789999403ae45` | UNMODIFIED / FROZEN |
| `tests/db/test_claim_and_reconciliation.py` | 41,779 | `e1201364ef8035d2e05ea1e6430092f16f80f2bcbb724d66fec229915194b03c` | UNMODIFIED / FROZEN |
| `tests/db/orchestrate_concurrency_stress.py` | 42,731 | `a28e37b15425dafcc3b0cb8ec26335375cc42cccfa99e973fbd29b03ba593d74` | UNMODIFIED / FROZEN |
| `compose.yaml` (Root Dev) | 696 | `034ec4d6e715b8de187145499c1eee1ca45d7de237c6b7da1ee771c3ed4b4fff` | UNMODIFIED / FROZEN |
| `docs/PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md` | 191,973 | `02c73e912f910f7755119fa4f945525f3fe12338166428c926a0afcd971963f1` | UNMODIFIED / FROZEN |

---

## 16. Governance Tracking Status

- **Track 1 (Database Core / RLS):** **HOLD** (Awaits implementation authorization and Stage C live execution)
- **Track 2 (Gateway / Crypto / Celery):** **BLOCKED / PARTIALLY IMPLEMENTED** (Celery tasks unbuilt; 0 files)
- **Track 3 (SDK / Consumers):** **BLOCKED / NOT STARTED** (SDK package unbuilt; 0 files)
- **Architecture Baseline:** `V3.4.10 — FROZEN`
- **SQL Contract Revision:** `Revision 1.10 — UNCHANGED`
- **Alembic Head:** `881bcb83d7fa` (4 migrations)
"""

with open(TARGET_DOC, "w", encoding="utf-8") as f:
    f.write(doc_content)
print(f"Written target doc: {TARGET_DOC} ({len(doc_content)} chars)")

os.makedirs(BRAIN_ARTIFACT_DIR, exist_ok=True)
with open(BRAIN_DOC, "w", encoding="utf-8") as f:
    f.write(doc_content)
print(f"Mirrored brain doc: {BRAIN_DOC} ({len(doc_content)} chars)")

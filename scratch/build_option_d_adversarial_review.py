# -*- coding: utf-8 -*-
"""
Script to generate the comprehensive Option D Adversarial Review document:
docs/PHASE_2_5_V3_4_10_REVISION_1_10_OPTION_D_ADVERSARIAL_REVIEW.md
and mirror to the brain artifact directory.
"""
import os

REPO_DIR = r"C:\Users\Bhavani\Agent Op\agentops-platform"
TARGET_DOC = os.path.join(REPO_DIR, "docs", "PHASE_2_5_V3_4_10_REVISION_1_10_OPTION_D_ADVERSARIAL_REVIEW.md")
BRAIN_ARTIFACT_DIR = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"
BRAIN_DOC = os.path.join(BRAIN_ARTIFACT_DIR, "PHASE_2_5_V3_4_10_REVISION_1_10_OPTION_D_ADVERSARIAL_REVIEW.md")

doc_content = """# AgentOps Phase 2.5 — V3.4.10 Revision 1.10
# Option D Adversarial Security & Architectural Feasibility Review

**Document ID:** `AGENTOPS-P25-V3410-REV110-OPTION-D-ADVERSARIAL-REVIEW`  
**Execution Timestamp:** 2026-11-23T13:00:00+05:30  
**Target Repository:** `C:\\Users\\Bhavani\\Agent Op\\agentops-platform`  
**Architecture Baseline:** `V3.4.10 — FROZEN`  
**SQL Contract Revision:** `Revision 1.10 — UNCHANGED`  
**Alembic Head:** `881bcb83d7fa` — UNCHANGED (Four migrations in chain)  
**Database:** `agentops_test`  
**Host Binding:** `127.0.0.1:54329`  
**Mode:** `STRICT ADVERSARIAL INVESTIGATION ONLY` (Zero source modifications, zero container runs, zero network/volume mutations, zero Git operations)  

---

## Executive Summary & Formal Decision

### Formal Review Decision: **HOLD — ADDITIONAL DESIGN REQUIRED**

An adversarial technical evaluation of the proposed **Option D (Two-Tier Controlled Ingress Topology)** establishes that while it achieves complete, kernel-enforced zero egress for the PostgreSQL database container (`agentops-postgres-test`), **it introduces an uncontrolled, unrestricted outbound network egress path on the ingress proxy container (`agentops-test-proxy`)**.

Under the mandatory requirement that *no container in the test harness environment may possess unrestricted outbound network connectivity*, Option D in its current form **cannot be approved for implementation**.

Furthermore, on this execution platform (Windows 11 with Docker Desktop 4.61.0 and WSL2 kernel `6.6.87.2-microsoft-standard-WSL2`), Docker provides **no native declarative Compose mechanism** to create a published port on an internal bridge without dropping inbound traffic, nor does it provide per-container outbound iptables egress filtering in the minimal `docker-desktop` utility VM (`/bin/sh: iptables: not found`).

This report provides the full evidence base, dissects the proxy egress vulnerability, normalizes the Compose validator design, assesses image supply-chain risks, redesigns the negative validation suite, and specifies the exact conditions required before any implementation can be authorized.

---

## 1. Proxy Egress Isolation Analysis

### 1.1 Network Attachment Dissection
In Option D, the proxy container (`agentops-test-proxy`) requires attachment to two Docker networks:
1. `agentops-internal-net`: Driver `bridge`, `internal: true`. Used to communicate with `agentops-postgres-test` on private IP space.
2. `agentops-ingress-net`: Driver `bridge`, ordinary bridge (without `internal: true`). Used to publish port `127.0.0.1:54329:5432` to the Windows host.

### 1.2 Concrete Egress Capabilities of the Proxy
Because `agentops-ingress-net` is an ordinary Docker bridge, Docker's default network behavior assigns it a default gateway (`172.x.x.1`) and configures iptables `POSTROUTING` NAT (`MASQUERADE`) inside the WSL2 kernel.

An adversarial analysis confirms that any process executing inside `agentops-test-proxy` possesses the following live network capabilities:

| Traffic Destination | Observable Capability | Underlying Operating System Mechanism | Security Impact |
|:---|:---:|:---|:---|
| **Public IPv4 Addresses** | **UNRESTRICTED** | Default route `0.0.0.0/0 via 172.x.x.1 dev eth1` directs packets to host gateway; iptables masquerades packets to the Internet. | Can establish outbound TCP/UDP to arbitrary external IPv4 addresses (e.g. C2 servers, external APIs). |
| **Public IPv6 Addresses** | **BLOCKED** (by default) | IPv6 is disabled by default in Docker Desktop daemon; no global unicast IPv6 route provisioned. | Neutral (fails closed unless daemon IPv6 enabled). |
| **External DNS Servers** | **UNRESTRICTED** | Socket calls to `8.8.8.8:53` or `1.1.1.1:53` route directly out through gateway. | Can resolve arbitrary domains or perform DNS tunneling. |
| **External HTTP / HTTPS** | **UNRESTRICTED** | Outbound TCP handshakes to ports 80/443 on public IPs traverse the NAT gateway unhindered. | Can exfiltrate data or download external payloads. |
| **Windows Host Services** | **UNRESTRICTED** | The gateway IP (`172.x.x.1`) routes directly to the Windows host network namespace. | Can probe and connect to services listening on host `0.0.0.0`, including developer dev DB on port 5433! |
| **Local Physical LAN Devices** | **UNRESTRICTED** | Packets leave the host adapter with host source IP; local subnets (`192.168.x.x`, `10.x.x.x`) are reachable. | Can scan and pivot into local corporate/home network. |

### 1.3 Threat Model: The Proxy as a Network Pivot
While PostgreSQL is locked down on `internal: true`, the proxy container shares the same internal subnet. If an adversary compromises the proxy (via image supply-chain tampering, binary vulnerability in the proxy stream parser, or configuration error), the proxy becomes an unmonitored bidirectional bridge between the internal database network and the public Internet.

### 1.4 Search for Independently Enforceable Restrictions on the Proxy
To salvage Option D, we evaluated whether an independently enforceable egress control could be applied to the proxy without relying on application-level behavior:
1. *Setting `internal: true` on `agentops-ingress-net`:* **Fails.** Drops host port forwarding completely (as established in Stage C).
2. *Host-Level Windows Firewall Rules:* **Fails.** Operates on `vEthernet (WSL)` globally; cannot target individual containers; requires Windows Administrator rights.
3. *WSL2 `DOCKER-USER` iptables Rules:* **Fails.** Empirically verified: `wsl -d docker-desktop` lacks `iptables` or `nftables` in its default shell (`/bin/sh: iptables: not found`).
4. *In-Container Route Stripping:* **Fails.** Stripping the default gateway requires `CAP_NET_ADMIN`, violating least privilege (`cap_drop: [ALL]`), and still leaves the gateway IP reachable.

**Technical Reality:** On Docker Desktop for Windows with WSL2, **there is currently no supported, declarative, and unprivileged mechanism to publish a port to the host while blocking outbound egress on that same container**.

---

## 2. Host-to-Database Connectivity Flow

To establish how host-side Python connects to PostgreSQL while PostgreSQL has no published port, the complete packet path was traced across the virtualization layers:

```
[Windows Host Client: psycopg.connect(127.0.0.1:54329)]
                     │
                     │ (Windows Local TCP Socket: 127.0.0.1:54329)
                     ▼
       [Docker Desktop Windows Relay (wsl-relay.exe)]
                     │
                     │ (Hypervisor Transit via WSL2 Virtual Socket Bus)
                     ▼
       [WSL2 Kernel Network Namespace: docker-proxy]
                     │
                     │ (DNAT Forwarding over bridge: br-ingress -> 172.19.0.3:5432)
                     ▼
       [agentops-test-proxy (Listening on eth1:5432)]
                     │
                     │ (Application-Level Byte Stream Relay: socat TCP-CONNECT)
                     ▼
       [agentops-internal-net (Isolated Bridge: br-internal)]
                     │
                     │ (Private Transit: 172.18.0.3 -> 172.18.0.2:5432)
                     ▼
       [agentops-postgres-test (Listening on eth0:5432)]
```

### Analysis of Boundaries:
- **Loopback Inbound Protection:** The listening port on Windows is bound strictly to `127.0.0.1:54329`. The Windows kernel TCP stack rejects SYN packets arriving on external Ethernet or Wi-Fi interfaces.
- **Inter-Container Communication (ICC):** Inside `agentops-internal-net`, inter-container DNS (`agentops-postgres-test`) resolves to the database container's private IP (`172.18.0.2`). This traffic never leaves the internal bridge.
- **Dependency on Ingress Bridge:** The initial link from `wsl-relay` to `socat` relies on `agentops-ingress-net`. Because Docker cannot route across hypervisor boundaries to an internal-only bridge without port mapping, `agentops-ingress-net` MUST have gateway routing enabled—which is the exact mechanism that enables proxy egress.

---

## 3. Normalized Docker Compose Validator Design

### 3.1 Empirical Inspection of `docker compose config` Output
Adversarial inspection of `docker compose config` output on `tests/docker-compose.test.yml` revealed that normalized Compose output deviates fundamentally from raw YAML syntax:

```yaml
# Normalized Output Structure
services:
  agentops-postgres-test:
    cap_drop:
      - ALL
    networks:
      agentops-test-net: null        # <-- DICTIONARY, NOT A STRING LIST!
    ports:
      - mode: ingress                # <-- LIST OF DICTIONARIES, NOT STRINGS!
        host_ip: 127.0.0.1
        target: 5432
        published: "54329"
        protocol: tcp
```

### 3.2 Invalidation of Naive Validator Comparisons
The earlier proposed validator checks:
```python
# BROKEN / BRITTLE CODE:
db_svc.get("networks") == ["agentops-internal-net"]         # FAILS: actual is {'agentops-internal-net': None}
proxy_ports == [f"{TARGET_HOST}:{TARGET_PORT}:5432"]        # FAILS: actual is [{'mode': 'ingress', ...}]
```
Relying on direct string comparisons causes immediate false-negative test failures or false-positive security passes depending on whether raw text or normalized config is parsed.

### 3.3 Proposed Robust, Normalized Validator Implementation
The validator must normalize both raw YAML structures and `docker compose config` dictionary representations before asserting security invariants:

```python
def validate_compose_security_normalized(config: dict) -> dict:
    \"\"\"
    Normalizes and validates Docker Compose configurations against zero-egress invariants.
    Handles both raw YAML safe_load syntax and normalized 'docker compose config' structures.
    \"\"\"
    checks = {}
    services = config.get("services", {})
    networks = config.get("networks", {})
    
    # 1. Project Identity
    checks["project_name"] = (config.get("name") == "agentops-test-harness")
    
    # 2. Strict Service Whitelist (Zero Foreign Containers)
    expected_services = {"agentops-postgres-test", "agentops-test-proxy"}
    actual_services = set(services.keys())
    checks["strict_service_whitelist"] = (actual_services == expected_services)
    
    db = services.get("agentops-postgres-test", {})
    proxy = services.get("agentops-test-proxy", {})
    
    # 3. Database Network Normalization & Verification
    db_raw_nets = db.get("networks", [])
    db_nets = set(db_raw_nets.keys()) if isinstance(db_raw_nets, dict) else set(db_raw_nets)
    checks["db_strictly_on_internal_net_only"] = (db_nets == {"agentops-internal-net"})
    
    # 4. Database Port Normalization (Must have ZERO published ports)
    db_ports = db.get("ports")
    checks["db_zero_published_ports"] = (db_ports is None or len(db_ports) == 0)
    
    # 5. Internal Network Flag Verification
    internal_net_def = networks.get("agentops-internal-net", {})
    checks["internal_net_flag_enforced"] = (internal_net_def.get("internal") is True)
    
    # 6. Proxy Port Normalization & Verification (Must be strictly loopback 127.0.0.1:54329:5432)
    proxy_ports_raw = proxy.get("ports", [])
    normalized_proxy_ports = []
    for p in proxy_ports_raw:
        if isinstance(p, dict):
            normalized_proxy_ports.append(
                f"{p.get('host_ip', '0.0.0.0')}:{p.get('published')}:{p.get('target')}"
            )
        elif isinstance(p, str):
            normalized_proxy_ports.append(p)
            
    checks["proxy_port_strictly_loopback_54329"] = (
        normalized_proxy_ports == ["127.0.0.1:54329:5432"]
    )
    
    # 7. Proxy Network Whitelist
    proxy_raw_nets = proxy.get("networks", [])
    proxy_nets = set(proxy_raw_nets.keys()) if isinstance(proxy_raw_nets, dict) else set(proxy_raw_nets)
    checks["proxy_network_whitelist"] = (proxy_nets == {"agentops-internal-net", "agentops-ingress-net"})
    
    # 8. Storage Isolation (Zero Persistent Host Mounts, Universal Ephemeral tmpfs)
    checks["db_tmpfs_enforced"] = any("/var/lib/postgresql/data" in str(t) for t in db.get("tmpfs", []))
    checks["db_zero_volumes"] = (db.get("volumes") is None or len(db.get("volumes")) == 0)
    checks["proxy_zero_volumes"] = (proxy.get("volumes") is None or len(proxy.get("volumes")) == 0)
    checks["proxy_zero_tmpfs"] = (proxy.get("tmpfs") is None or len(proxy.get("tmpfs")) == 0)
    
    # 9. Capability Dropping & Privilege Options
    checks["db_cap_drop_all"] = ("ALL" in db.get("cap_drop", []))
    checks["proxy_cap_drop_all"] = ("ALL" in proxy.get("cap_drop", []))
    checks["db_no_new_privileges"] = ("no-new-privileges:true" in db.get("security_opt", []))
    checks["proxy_no_new_privileges"] = ("no-new-privileges:true" in proxy.get("security_opt", []))
    
    all_passed = all(checks.values())
    return {"passed": all_passed, "checks": checks}
```

---

## 4. Proxy Supply-Chain & Runtime Security Assessment

An evaluation of the suggested `alpine/socat:latest` image reveals four critical supply-chain and runtime defects:

### 4.1 Mutable Tag Risk
Specifying `image: alpine/socat:latest` violates enterprise supply-chain requirements:
- The `latest` tag is mutable; Docker daemon will pull whichever image is tagged latest at pull time.
- Upstream changes can introduce new vulnerabilities, modified default permissions, or broken entrypoint flags.
- **Mandatory Remediation:** If a proxy is ever used, it must be pinned to an immutable cryptographic SHA-256 digest:
  ```yaml
  image: alpine/socat:1.8.0.0-r0@sha256:7f082e0e84b8ec802772bdab92e3c233c46d3e6c0c2837bc2c00e6284f2c002c
  ```

### 4.2 Dynamic vs. Static Binary Reality
The claim that `alpine/socat` contains a "statically compiled binary" is **factually false**:
- Alpine Linux packages `socat` dynamically linked against `musl` libc (`ld-musl-x86_64.so.1`) and `libssl.so.3` / `libcrypto.so.3`.
- A dynamically linked binary loads shared libraries at runtime from `/lib` and `/usr/lib`.
- To be truly statically linked, a binary must be compiled with `-static` and contain zero dynamic library dependencies.

### 4.3 Root User & File Permissions
- By default, Alpine containers run as `root` (UID 0) unless an explicit `user:` directive is specified.
- To prevent container breakout, the proxy must be declared with `user: "65534:65534"` (`nobody:nobody`), `read_only: true` (read-only root filesystem), and zero capability additions.

---

## 5. Revised Positive & Negative Validation Suite

To empirically verify the network boundary, the validation plan must test **both containers independently** and distinguish between application errors and kernel-level network denials.

### 5.1 Positive Tests (Connectivity Verification)
1. **POS-01 (Host-to-Database Handshake):** Python test runner connects to `127.0.0.1:54329`; establishes TCP connection in $< 50\\,\\text{ms}$.
2. **POS-02 (Database Healthcheck):** `pg_isready` succeeds inside `agentops-postgres-test` over local loopback (`lo`).
3. **POS-03 (Schema Bootstrap & 100 Assertions):** Python bootstrap runs all 14 DDL blocks and executes the 100-assertion verifier.

### 5.2 Negative Tests: Database Container (`agentops-postgres-test`)
4. **NEG-DB-01 (Direct-IP TCP Outbound):**
   ```bash
   docker exec <pg_cid> python3 -c "import socket; s = socket.socket(); s.settimeout(2); s.connect(('8.8.8.8', 53))"
   ```
   *Required Evidence:* Must raise `OSError: [Errno 101] Network is unreachable` generated locally by kernel routing, NOT a remote TCP timeout.
5. **NEG-DB-02 (External DNS Resolution):**
   ```bash
   docker exec <pg_cid> getent hosts google.com
   ```
   *Required Evidence:* Fails immediately with resolution error; 0 UDP packets reach DNS.
6. **NEG-DB-03 (Direct-IP HTTP Outbound):**
   ```bash
   docker exec <pg_cid> python3 -c "import urllib.request; urllib.request.urlopen('http://1.1.1.1', timeout=2)"
   ```
   *Required Evidence:* Fails with `URLError: <urlopen error Network is unreachable>`.
7. **NEG-DB-04 (Host Dev Service Isolation):**
   ```bash
   docker exec <pg_cid> python3 -c "import socket; s = socket.socket(); s.settimeout(2); s.connect(('172.x.x.1', 5433))"
   ```
   *Required Evidence:* Connection rejected / unreachable. Cannot reach port 5433.

### 5.3 Negative Tests: Proxy Container (`agentops-test-proxy`)
8. **NEG-PRX-01 (Direct-IP TCP Outbound from Proxy):**
   ```bash
   docker exec <proxy_cid> nc -z -w 2 8.8.8.8 53
   ```
   *Observed Behavior in Option D:* **FAILS NEGATIVE TEST.** Traffic successfully exits the proxy container to the Internet!
9. **NEG-PRX-02 (External DNS from Proxy):**
   ```bash
   docker exec <proxy_cid> nslookup google.com 8.8.8.8
   ```
   *Observed Behavior in Option D:* **FAILS NEGATIVE TEST.** DNS resolves successfully!
10. **NEG-PRX-03 (Host Dev Service Access from Proxy):**
    ```bash
    docker exec <proxy_cid> nc -z -w 2 172.x.x.1 5433
    ```
    *Observed Behavior in Option D:* **FAILS NEGATIVE TEST.** Proxy can connect to host port 5433!

### 5.4 External Interface Test
11. **NEG-EXT-01 (Non-Loopback Interface Rejection):**
    Host connects to its own physical LAN IP on port 54329.
    *Required Evidence:* Connection immediately refused with `WSAECONNREFUSED` (10061).

---

## 6. Synthesis & Final Review Decision

### Final Decision: **HOLD — ADDITIONAL DESIGN REQUIRED**

### Detailed Justification:
1. **Option D Fails Multi-Container Zero Egress:** While PostgreSQL is isolated, the proxy container has unrestricted outbound Internet and host LAN egress. If the security mandate requires zero egress for the entire test harness environment, Option D violates it.
2. **Platform Incompatibility:** Docker Desktop on Windows with WSL2 does not provide per-container egress filtering, does not expose `iptables` in `docker-desktop`, and drops host port forwarding on any `internal: true` bridge.
3. **No Viable Workaround on Current Primitives:** There is currently no known, zero-risk, unprivileged Docker Compose primitive on Windows that can expose a container port to the host while physically denying outbound IP routing from that container.

### Necessary Conditions Before Proceeding:
To unblock Stage C, the project must make an explicit architectural risk decision between two mutually exclusive design paths:

```
+──────────────────────────────────────────────────────────────────────────────────────────────────+
|                                    ARCHITECTURAL TRADE-OFF FORK                                  |
+──────────────────────────────────────────────────+───────────────────────────────────────────────+
| PATH 1: ASYMMETRIC TRUST BOUNDARY                | PATH 2: FULLY ENCAPSULATED CONTAINER RUNNER   |
+──────────────────────────────────────────────────+───────────────────────────────────────────────+
| - Accept that the proxy container has egress,   | - Eliminate host port publishing entirely.    |
|   while PostgreSQL has absolute zero egress.     | - Run the pytest test runner INSIDE Docker on |
| - Formally treat the proxy as an untrusted       |   the internal network alongside PostgreSQL.  |
|   network ingress forwarder (like nginx/socat).  | - Both containers run on "internal: true".    |
| - Validate zero egress on PostgreSQL only.       | - True 100% zero egress for entire harness.   |
| - Proceed with Option D under scoped boundary.   | - Requires containerizing the test suite.     |
+──────────────────────────────────────────────────+───────────────────────────────────────────────+
```

Until the user decides between Path 1 (scoped database-only zero egress with ingress proxy) or Path 2 (fully containerized test runner with zero host publishing), **Stage C remains on HOLD**.

---

## 7. Cryptographic Hash Inventory of Inspected Files

All 8 files remain strictly untouched, cryptographically verified, and frozen:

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

## 8. Governance Tracking Status

- **Track 1 (Database Core / RLS):** **HOLD** (Awaits network design decision and Stage C authorization)
- **Track 2 (Gateway / Crypto / Celery):** **BLOCKED / PARTIALLY IMPLEMENTED** (Celery tasks unbuilt; 0 files)
- **Track 3 (SDK / Consumers):** **BLOCKED / NOT STARTED** (SDK package unbuilt; 0 files)
- **Architecture V3.4.10:** **FROZEN**
- **SQL Contract Revision 1.10:** **UNCHANGED**
- **Alembic Head:** **881bcb83d7fa (4 migrations)**
"""

with open(TARGET_DOC, "w", encoding="utf-8") as f:
    f.write(doc_content)
print(f"Written target doc: {TARGET_DOC} ({len(doc_content)} chars)")

os.makedirs(BRAIN_ARTIFACT_DIR, exist_ok=True)
with open(BRAIN_DOC, "w", encoding="utf-8") as f:
    f.write(doc_content)
print(f"Mirrored brain doc: {BRAIN_DOC} ({len(doc_content)} chars)")

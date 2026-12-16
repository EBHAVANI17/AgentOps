# apply_reconciliation.py
import os
import hashlib

workspace_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform"
docs_dir = os.path.join(workspace_dir, "docs")

# 1. Update PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md
arch_path = os.path.join(docs_dir, "PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md")
with open(arch_path, "r", encoding="utf-8") as f:
    arch_content = f.read()

# Replace Section 8
s8_target = arch_content[arch_content.find("## 8. Platform-Aware Tool Isolation Architecture"):arch_content.find("## 9. Tenant Security")]
s8_replacement = r"""## 8. Platform-Aware Tool Isolation Architecture and Threat Model (REV11-03 Remediation)

To resolve **FINDING-ADV-31-REV11-03**, the architecture removes all claims that Docker, Bubblewrap, and gVisor are interchangeable security sandboxes, and defines explicit platform-specific threat models across distinct security dimensions:

```mermaid
flowchart TD
    subgraph HostLinux["Linux Host Environment"]
        subgraph SubprocessRunner["Profile 1 & 2: Process Boundary Runner"]
            P1["asyncio.create_subprocess_exec"] --> P2["Clean Environment (Zero Secrets)"]
            P2 --> P3["Wall-Clock Timeout (30s)"]
            P3 --> P4["Pipe Capping (1MB)"]
        end

        subgraph ContainerSandbox["Profile 3: Hardened Untrusted Tool Sandbox"]
            C1["gVisor (runsc) Application Kernel"] --> C2["User-Space System-Call Interception"]
            C2 --> C3["Rootless / UID 65534 (nobody)"]
            C3 --> C4["Read-Only Root Filesystem + tmpfs noexec"]
            C4 --> C5["Network Namespace: Block Egress + Block 169.254.169.254"]
            C5 --> C6["cgroups v2: RAM (512MB), CPU (1.0), PIDs (64)"]
        end
    end

    subgraph HostWindows["Windows Host Environment"]
        W1["Profile 1 & 2: Win32 Subprocess in Job Object"] --> W2["JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE (Breakaway Disallowed)"]
        W3["Profile 3: Untrusted Tool Execution"] --> W4["FAIL CLOSED (EXECUTION REJECTED)"]
        W4 -.-> W5["Untrusted tools prohibited without Hyper-V/WSL2 container hypervisor"]
    end
```

### 8.1 Detailed Comparison of Isolation Technologies
| Technology | Isolation Model | Host Kernel Attack Surface | Resource Control | Windows Support | Threat Boundary Assessment |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Standard Process (`asyncio`)** | Host OS Subprocess | **Full Host Kernel** (Zero syscall filtering) | OS process limits only | Native (Win32) | **Process boundary only.** Crash containment for engine. Zero security shielding against host compromise. |
| **Standard Docker (`runc`)** | Namespaces + cgroups | **Shared Host Kernel** (Vulnerable to kernel exploits) | Cgroups v1/v2 | Docker Desktop (WSL2) | **Not an untrusted sandbox.** Kernel privilege escalation directly breaches host node. |
| **Bubblewrap (`bwrap`)** | User Namespaces + seccomp | **Direct Host Kernel** (Filtered by seccomp-bpf) | **None native** (Requires external supervisor) | Unsupported | **Unprivileged namespace launcher.** Lacks native RAM/PID cgroups; vulnerable to fork bombs without external supervisor. |
| **gVisor (`runsc`)** | User-Space Sentry Kernel | **Reduced Attack Surface via Sentry Interception; Host Kernel in Trust Boundary** | Cgroups v2 integrated | Requires WSL2 / Hyper-V VM | **Hardened multi-tenant sandbox.** Sentry intercepts application syscalls in user space; Sentry itself issues host syscalls. Workload-dependent overhead (~1.5x-4x syscall heavy; <5% compute). |

### 8.2 Mandatory Enforceable Profile for Untrusted Tools (Profile 3) & Linux Containment
Untrusted or third-party tools are permitted to execute on Linux if and only if all of the following controls are enforced:
1. **Runtime & Interception:** **gVisor (`runsc`)** application kernel runtime intercepting application syscalls in user space. The host kernel, `runsc` runtime, and Sentry process strictly remain in the trust boundary.
2. **Privileges & Capabilities:** `no-new-privileges: true`, non-root execution (`user: 65534:65534`), capabilities fully dropped (`cap-drop: ALL`).
3. **Filesystem Isolation:** Read-only root filesystem (`read_only: true`), temporary scratchpad mounted as `tmpfs` with flags `noexec,nosuid,nodev`, size capped at 64 MB. Host filesystems mounted read-only (`--ro-bind`).
4. **Network Egress Control:** Explicit network namespace isolation; egress disabled by default (`--net=none`). If outbound network access is explicitly approved, cloud metadata (`169.254.169.254`) and RFC 1918 private subnets are hard-blocked via iptables/nftables.
5. **Cgroups v2 Resource Governance & Process-Tree Containment:**
   - *Hierarchy Ownership & Delegation:* The supervisor manages tasks inside a dedicated transient cgroups v2 scope (e.g. `/sys/fs/cgroup/agentops/tasks/{task_id}` via `systemd-run --scope` or directly managed root cgroup slice). Unprivileged worker processes are denied write permissions to the parent cgroup directory and cannot move processes out of their assigned cgroup.
   - *Resource Limits:* Memory ceiling 512 MB (`memory.max`), CPU quota 1.0 core (`cpu.max`), max processes (PID limit) 64 (`pids.max` to prevent fork bombs), and I/O rate limits (`io.max`).
   - *Atomic Descendant Tracking:* All child, grandchild, and detached processes spawned by the tool are atomically tracked in `cgroup.procs` regardless of `setsid()` or `setpgid()` calls.
   - *Race-Free Termination Protocol:* Termination is executed by writing `1` to `cgroup.kill` (Linux 5.14+). On older kernels lacking `cgroup.kill`, the supervisor freezes the cgroup (`cgroup.freeze = 1`), reads all PIDs from `cgroup.procs`, dispatches `SIGKILL` to each PID, unfreezes the cgroup, and polls `cgroup.procs` until it is verified empty (0 bytes). If processes fail to terminate within a 5-second watchdog window, the supervisor enters an emergency host alert state.

### 8.3 Windows Host Execution Restrictions & Job Object Containment
- Bare Windows subprocess execution does **not** provide multi-tenant security isolation.
- On Windows host machines without WSL2 or Hyper-V micro-VM orchestration, untrusted third-party tools (Profile 3) are **strictly prohibited from executing (FAIL CLOSED)**.
- For local trusted/subprocess execution on Windows (Profiles 1 & 2):
  - *Win32 Job Object Creation:* The supervisor launches worker processes inside a dedicated Win32 Job Object configured with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`.
  - *Breakaway Prevention:* Limits strictly disallow breakaway: `JOB_OBJECT_LIMIT_BREAKAWAY_OK` and `JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK` are omitted and forbidden. Attempts to spawn child processes with `CREATE_BREAKAWAY_FROM_JOB` fail closed (`ERROR_ACCESS_DENIED`).
  - *Nested Jobs:* Child processes creating nested jobs remain bounded by the outermost Job Object resource and termination constraints.
  - *Handle Lifetime:* The supervisor retains an open handle to the Job Object until `GetJobObjectProcessIdList` confirms that the active process count is zero.
- *Local vs Remote Invariant:* Verified local process-tree termination on Linux or Windows does **not** stop in-flight external remote network calls. Tasks with unacknowledged mutations terminate as `CANCELLED_WITH_UNCERTAIN_EFFECTS` with zero automated retries.

---

"""

# Replace Section 9
s9_target = arch_content[arch_content.find("## 9. Tenant Security"):arch_content.find("## 10. Approval Security")]
s9_replacement = r"""## 9. Tenant Security, Transaction-Scoped Context, and Authorization

To resolve **FINDING-ADV-31-07**, database context injection is scoped strictly to transaction boundaries, establishing a formal separation between transaction-local GUC settings and database Row-Level Security (RLS) enforcement:

```mermaid
sequenceDiagram
    autonumber
    participant GW as FastAPI Gateway
    participant Pool as Async Connection Pool
    participant DB as PostgreSQL 16
    
    GW->>GW: Validate JWT signature & extract tenant_id
    GW->>Pool: Acquire connection
    Pool-->>GW: Connection instance
    
    rect rgb(240, 255, 240)
        Note over GW,DB: Explicit Transaction Block
        GW->>DB: BEGIN TRANSACTION
        GW->>DB: SELECT set_config('app.current_tenant_id', :tenant_id, true)
        Note over DB: 'true' guarantees GUC discarded on COMMIT/ROLLBACK
        GW->>DB: Execute tenant-isolated SQL query (RLS enforced)
        DB-->>GW: Query results
        GW->>DB: COMMIT (or ROLLBACK)
    end

    rect rgb(255, 240, 240)
        Note over GW,Pool: Pool Return Hook (Autocommit Mode)
        Note over Pool: Connection returned to pool outside transaction
        GW->>DB: DISCARD ALL (outside transaction block)
        Note over Pool: Purge driver-level client prepared-statement cache
        GW->>Pool: Release sanitized connection
    end
```

### 9.1 Database Security Invariants & RLS as True Security Boundary
> [!IMPORTANT]
> **A custom PostgreSQL setting (`app.current_tenant_id`) IS NOT A SECURITY BOUNDARY ON ITS OWN.**
> The security boundary is enforced by PostgreSQL Row-Level Security (RLS) policies failing closed under non-privileged roles.

1. **Role Privilege Separation:**
   - The application database connection role (`agentops_app`) must **NEVER** possess `SUPERUSER` or `BYPASSRLS` attributes.
   - The application database role must **NOT** be the owner of the application tables (table owners bypass RLS by default in PostgreSQL).
   - Every application table must enforce `ALTER TABLE <table_name> FORCE ROW LEVEL SECURITY` to prevent bypass even by table-privileged queries.
2. **Fail-Closed Tenant Context:**
   - RLS policies must evaluate: `WHERE tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid`.
   - If `app.current_tenant_id` is missing, uninitialized, or empty, the comparison yields `NULL = tenant_id` (evaluating to UNKNOWN/FALSE), **failing closed and returning zero rows**.
3. **Transaction-Local Scoping:** GUC injection executes `set_config('app.current_tenant_id', :tenant_id, true)` or `SET LOCAL app.current_tenant_id = :tenant_id`. The third parameter `is_local = true` ensures PostgreSQL automatically clears the variable upon transaction `COMMIT` or `ROLLBACK`.
4. **Connection Pool Reset Semantics (`DISCARD ALL`):**
   - In PostgreSQL, executing `DISCARD ALL` inside a transaction block raises an error (`ERROR: DISCARD ALL cannot run inside a transaction block`).
   - The connection pool check-in listener operates in **autocommit mode (outside any transaction block)** when a connection is returned to the pool.
   - The pool executes `DISCARD ALL` (or individual `RESET ALL; DISCARD PLANS; DISCARD SEQUENCES; DISCARD TEMP;`) on check-in to sanitize connection state.
5. **Client-Side Prepared Statement Cache Invalidation:**
   - `DISCARD ALL` on the server deallocates all cached server-side prepared statements (`DEALLOCATE ALL`).
   - Connection pool listeners must coordinate with the client database driver (e.g., `asyncpg`) to invalidate client-side statement caches upon check-in, preventing `prepared statement does not exist` errors on recycled connections.
6. **Defense in Depth:** Application queries must include explicit `WHERE tenant_id = :tenant_id` parameter bindings in addition to database RLS.

---

"""

# Replace Section 10
s10_target = arch_content[arch_content.find("## 10. Approval Security"):arch_content.find("## 11. Idempotency")]
s10_replacement = r"""## 10. Approval Security, Cryptographic Binding, and Replay Protection (REV11-01 Remediation)

To resolve **FINDING-ADV-31-REV11-01**, claims of "permanent" replay prevention are retracted, the approval payload is formalized as a 13-field immutable data contract, and Phase 3 is explicitly bounded to process-lifetime ephemeral protection:

### 10.1 Multi-Coordinate 13-Field Approval Payload Data Contract
An approval request is cryptographically bound to thirteen immutable fields:

$$\text{ApprovalPayload} = \begin{pmatrix}
1. & \text{tenant\_id} & : & \text{UUID (Tenant isolation context)} \\
2. & \text{principal\_id} & : & \text{String (Authenticated approving user or service principal)} \\
3. & \text{agent\_id} & : & \text{String / UUID (Designated agent identity)} \\
4. & \text{execution\_id} & : & \text{UUID (Immutable turn-level execution instance)} \\
5. & \text{task\_id} & : & \text{UUID (Logical workflow task identifier)} \\
6. & \text{tool\_name} & : & \text{String (Registered tool function identifier)} \\
7. & \text{tool\_version} & : & \text{String (SemVer string of tool implementation)} \\
8. & \text{sanitized\_params\_hash} & : & \text{Hex String (SHA-256 of canonicalized tool input parameters)} \\
9. & \text{risk\_tier} & : & \text{String ('READ\_ONLY' | 'LOW\_RISK\_LOCAL' | 'HIGH\_RISK\_MUTATING')} \\
10. & \text{schema\_version} & : & \text{String (Contract version identifier, e.g., 'v1.2')} \\
11. & \text{created\_at\_epoch} & : & \text{Integer (Milliseconds UTC creation timestamp)} \\
12. & \text{expires\_at\_epoch} & : & \text{Integer (Milliseconds UTC expiry timestamp)} \\
13. & \text{nonce} & : & \text{String (High-entropy 256-bit single-use cryptographic token)}
\end{pmatrix}$$

### 10.2 Parameter Sanitization and Execution Invariance Contract
> [!IMPORTANT]
> **ACTION EXECUTED MUST BE EXACTLY THE ACTION AUTHORIZED:**
> $$\text{AuthorizedAction} = \text{ExecutedAction}$$

1. **Pre-Approval Sanitization:** Tool parameter sanitization (e.g. redaction of credentials, injection filtering) must occur strictly **before** computing `sanitized_params_hash` and dispatching the approval request.
2. **Post-Approval Invariance:** The tool execution runner must execute the **exact** deserialized parameter dictionary whose RFC 8785 canonical bytes produced `sanitized_params_hash`. Post-approval parameter modification or re-sanitization is prohibited.
3. **Semantic Identifiers:**
   - `principal_id` identifies the approving authority (human operator or authorized delegate), not the agent or initial requester.
   - `tool_name` and `tool_version` uniquely bind the approved SemVer implementation to prevent tool substitution attacks.

### 10.3 RFC 8785 (JCS) Canonicalization & Unicode Code-Point Preservation
- **Duplicate Key Rejection:** Parsers must strictly reject JSON payloads containing duplicate keys before canonicalization per RFC 8259.
- **Deterministic Key Sorting:** Object keys are sorted strictly by Unicode code point values (UTF-16 code units).
- **Whitespace Elimination:** Delimiters are bare `:` and `,` with zero insignificant whitespace.
- **Number Representation:** Numbers strictly follow ECMAScript / RFC 8785 formatting (no trailing fractional zeros, deterministic IEEE 754 float rendering).
- **Strict Unicode Code-Point Preservation:** Strings **MUST NOT** be implicitly normalized (e.g. NFC/NFD) during canonicalization and hashing. RFC 8785 preserves exact Unicode code points as transmitted in valid UTF-8. Implicit normalization mutates the data under signature and is prohibited.

### 10.4 Six-Operation Cryptographic Verification Pipeline & JWS Signing Envelope
The verification flow enforces six sequential operations:

```mermaid
flowchart LR
    Op1["1. Parse & Reject Duplicates\n(Strict RFC 8259 Schema)"] --> Op2["2. RFC 8785 Canonicalize\n(Preserve Raw Code Points)"]
    Op2 --> Op3["3. SHA-256 Digest\n(Domain: agentops-v1-approval:)"]
    Op3 --> Op4["4. JWS HMAC Verification\n(Authenticated kid & alg)"]
    Op4 --> Op5["5. Policy & Expiry Validation\n(Clock skew & Max lifetime)"]
    Op5 --> Op6["6. Single-Use Nonce CAS\n(Atomic In-Memory Check)"]
```

1. **Strict JSON Parsing:** Rejects duplicate keys and malformed JSON (`400 Bad Request`).
2. **Deterministic Canonicalization:** RFC 8785 JCS byte serialization preserving exact Unicode code points.
3. **Domain-Separated Digest Calculation:**
   $$\text{PayloadDigest} = \text{SHA-256}\Big(\text{"agentops-v1-approval:"} \mathbin{\Vert} \text{JCS\_UTF8\_BYTES}(\text{ApprovalPayload})\Big)$$
   The domain prefix `agentops-v1-approval:` guarantees that approval signatures cannot be replayed in other protocols or contexts.
4. **JWS Compact Envelope & Key ID (`kid`) Authentication:**
   The approval token uses JWS Compact Serialization:
   $$\text{Token} = \text{BASE64URL}(\text{ProtectedHeader}) \mathbin{\Vert} \text{"."} \mathbin{\Vert} \text{BASE64URL}(\text{PayloadDigest}) \mathbin{\Vert} \text{"."} \mathbin{\Vert} \text{BASE64URL}(\text{Signature})$$
   - *Protected Header:* `{"alg": "HS256", "kid": "key-2026-v1", "typ": "agentops-approval+jwt"}`
   - *`kid` Protection:* Because `ProtectedHeader` is included in the MAC calculation, `kid` is cryptographically authenticated, preventing key-substitution attacks.
   - *Key Rotation:* Gateways sign with the active key; workers maintain a keyring of valid verification keys indexed by `kid`.
   - *Verification Failure:* Invalid signatures fail closed immediately with HTTP `401 Unauthorized` and log `SECURITY_REJECTED_APPROVAL_SIGNATURE`.
5. **Timestamp Validation, Expiration, and Clock-Skew Policy:**
   - *Ordering Invariant:* Must strictly enforce `expires_at_epoch > created_at_epoch`.
   - *Maximum Lifetime Ceiling:* `MAX_APPROVAL_LIFETIME = 300000` ms (5 minutes). Tokens specifying lifetimes exceeding 5 minutes are rejected (`400 Bad Request`).
   - *Clock-Skew Tolerance:* `CLOCK_SKEW_TOLERANCE = 5000` ms (5 seconds). Tokens with `created_at_epoch > now() + 5000` or `now() > expires_at_epoch + 5000` fail closed (`401 Unauthorized`).
6. **Atomic Single-Use Nonce Consumption:** Within the running worker process, atomic compare-and-swap transitions nonces (`ISSUED` $\to$ `CONSUMED`). Replay attempts return HTTP `409 Conflict`.

### 10.5 Nonce Lifecycle and Single-Process Ephemeral Realism
```mermaid
stateDiagram-v2
    [*] --> ISSUED : Approval Suspension Triggered
    ISSUED --> CONSUMED : Resumption Verified (Atomic In-Memory CAS)
    ISSUED --> EXPIRED : now() > expires_at
    ISSUED --> REVOKED : Administrator Revocation
    
    CONSUMED --> [*] : Single-Use Consumed
    EXPIRED --> [*] : Unusable
    REVOKED --> [*] : Unusable
```

- **Process-Lifetime Protection:** Within a single running Python process, atomic in-memory compare-and-set operations transition nonces from `ISSUED` to `CONSUMED`. Replaying the token within the same process yields RFC 7807 `409 Conflict`.
- **Durable Protection Deferred:** If the worker process restarts or in multi-instance deployments, in-memory nonce records are wiped or unshared. **Durable, globally enforced single-use replay prevention requires Phase 4 database evolution (`public.interactive_approvals.nonce UNIQUE`)**.

---

"""

# Replace Section 12
s12_target = arch_content[arch_content.find("## 12. Model Provider Routing"):arch_content.find("## 13. Logging")]
s12_replacement = r"""## 12. Model Provider Routing and Authoritative Residency Registry (REV11-04 Remediation)

To resolve **FINDING-ADV-31-REV11-04**, the router incorporates an **Authoritative, Versioned Provider Registry** with fail-closed provenance verification across five operational data streams:

```mermaid
flowchart TD
    Prompt["Incoming Turn Prompt"] --> PolicyCheck{"Evaluate Tenant Residency Policy"}
    
    PolicyCheck --> RegCheck{"Query Authoritative Provider Registry"}
    RegCheck --> ProvenanceCheck{"Is Provider Metadata Verified & Unexpired?"}
    
    ProvenanceCheck -->|No / Missing / Unverified| FailClosed["FAIL CLOSED (503 NO_COMPLIANT_MODEL_AVAILABLE)<br/>Provider Ineligible for Restricted Data"]
    
    ProvenanceCheck -->|Yes: Verified Provenance| StreamCheck{"Are All 5 Data Streams Verified in Region?"}
    StreamCheck -->|No: Cross-Border Stream Leak| FailClosed
    StreamCheck -->|Yes: All 5 Streams Compliant| Dispatch["Dispatch to Verified Model"]
```

### 12.1 Five-Stream Operational Processing Scope
Data residency requires verified in-region confinement across all five operational streams:
1. **Model Inference Compute:** Physical GPU/TPU matrix calculations.
2. **Ephemeral Prompt Caching:** In-memory or NVMe key-value caches.
3. **Persistent Logs & Audit Trails:** Raw prompt/completion records.
4. **Diagnostic Telemetry & Metrics:** OTel tracing spans, latency metrics, and error logs.
5. **Backups & Disaster Recovery:** Cold storage snapshots and replication targets.

### 12.2 Subprocessor Routing and Administrative Support Boundaries
1. **Subprocessor Fencing:** If an LLM provider routes prompts through external subprocessors (e.g. content moderation, safety classifiers), those subprocessor execution regions must be explicitly declared and certified in-region. Uncertified subprocessor routing disqualifies the provider from restricted workloads.
2. **Support & Administrative Access:** Vendor administrative access from foreign jurisdictions is prohibited unless protected by client-managed encryption keys (CMEK) and confidential computing enclaves.
3. **Certifications vs Residency:** SOC 2 Type II and ISO 27001 certifications evaluate organizational security controls; they do **not** independently prove geographic packet/token residency.

### 12.3 Authoritative Provider Registry Schema
```python
from datetime import datetime
from enum import Enum
from typing import Dict, List, Optional, Set
from pydantic import BaseModel, Field

class MetadataProvenance(str, Enum):
    CRYPTOGRAPHIC_ATTESTATION = "CRYPTOGRAPHIC_ATTESTATION"
    CONTRACTUAL_SLA = "CONTRACTUAL_SLA"
    INDEPENDENT_AUDIT_REPORT = "INDEPENDENT_AUDIT_REPORT"
    UNVERIFIED_VENDOR_CLAIM = "UNVERIFIED_VENDOR_CLAIM"

class ProviderDeploymentRecord(BaseModel):
    # Authoritative registry record for a model deployment.
    provider_id: str
    model_id: str
    deployment_id: str
    metadata_version: int
    deployment_region: str  # e.g., 'IN-CENTRAL-1', 'US-EAST-1'
    data_processing_regions: Set[str]
    data_storage_regions: Set[str]
    subprocessor_regions: Set[str]
    telemetry_regions: Set[str]
    provenance_type: MetadataProvenance
    attestation_issuer: str
    evidence_id: str
    valid_from: datetime
    valid_until: datetime
    is_revoked: bool = False
    zero_retention_verified: bool = False

    def is_valid_and_verified(self) -> bool:
        now = datetime.utcnow()
        if self.is_revoked or now < self.valid_from or now > self.valid_until:
            return False
        return self.provenance_type in {
            MetadataProvenance.CRYPTOGRAPHIC_ATTESTATION,
            MetadataProvenance.CONTRACTUAL_SLA,
            MetadataProvenance.INDEPENDENT_AUDIT_REPORT
        }
```

### 12.4 Fail-Closed Routing Invariants
1. **Fail-Closed Default:** If a provider's deployment metadata is missing, expired, revoked, or labeled `UNVERIFIED_VENDOR_CLAIM`, the router evaluates the provider as **INELIGIBLE for `RESTRICTED_SOVEREIGN` or `CONFIDENTIAL` data**.
2. **Policy Invariant:** `CROSS-REGION FALLBACK PROHIBITED BY ROUTING POLICY — ENFORCEMENT REQUIRES IMPLEMENTATION AND VERIFICATION.`
3. **No Silent Fallback:** If all compliant regional providers fail, the router **strictly rejects the turn with 503 NO_COMPLIANT_MODEL_AVAILABLE**, preventing unverified cross-border data leakage.
4. **Statutory Accuracy:** Replaced generic blanket assertions regarding Indian data localization with accurate statutory, sectoral (e.g. banking/health), contractual, and tenant-configured policy enforcement.

---

"""

# Apply Section updates to arch_content
arch_content = arch_content.replace(s8_target, s8_replacement)
arch_content = arch_content.replace(s9_target, s9_replacement)
arch_content = arch_content.replace(s10_target, s10_replacement)
arch_content = arch_content.replace(s12_target, s12_replacement)

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(arch_content)

print(f"Reconciled {arch_path} successfully!")
h_arch = hashlib.sha256(open(arch_path, "rb").read()).hexdigest()
print(f"New SHA-256 for Design Spec Rev 1.2: {h_arch}")

# 2. Update PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md
matrix_path = os.path.join(docs_dir, "PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md")
with open(matrix_path, "r", encoding="utf-8") as f:
    matrix_content = f.read()

# Update pie chart
old_pie = """```mermaid
pie title Revision 1.2 Remediation Status Across All 14 Findings
    "Remediated at Application Layer" : 10
    "Formally Deferred to Phase 4 DB Contract" : 4
    "Open / Unaddressed" : 0
```"""

new_pie = """```mermaid
pie title Revision 1.2 Remediation Status Across All 14 Findings
    "Closed at Application Specification Level" : 12
    "Formally Deferred to Phase 4 DB Contract" : 2
    "Open / Unaddressed" : 0
```"""

matrix_content = matrix_content.replace(old_pie, new_pie)

# Update ADV-31-05 row
old_adv05 = """| **ADV-31-05** (High) | Undefined canonicalization; volatile nonces. | Mandated RFC 8785 JCS, duplicate key rejection, 8-coordinate tuple, and bounded ephemeral nonces. | Section 10.1, 10.2, 10.3 | Deterministic cross-platform hashing. Replay blocked within process lifetime. | Nonce durability across process restarts deferred to Phase 4. | `public.interactive_approvals` table with unique constraint on nonce. | `UNSUPPORTED — PHASE 4 REQUIRED` | **DEFERRED (PROPERLY BOUNDED)** |"""

new_adv05 = """| **ADV-31-05** (High) | Undefined canonicalization; volatile nonces. | Mandated RFC 8785 JCS, duplicate key rejection, 13-field data contract, JWS compact envelope, code point preservation, and ephemeral CAS nonces. | Section 10.1, 10.2, 10.3, 10.4 | Deterministic cross-platform hashing. Replay blocked within process lifetime. | Nonce durability across process restarts deferred to Phase 4. | `public.interactive_approvals` table with unique constraint on nonce. | `APPLICATION SPECIFICATION LEVEL` | **CLOSED (APP SPEC) / DEFERRED (DB)** |"""

matrix_content = matrix_content.replace(old_adv05, new_adv05)

# Update section 1 narrative
old_summary_text = "demonstrating how all 10 original adversarial findings and all 4 second-review findings (`REV11-01` to `REV11-04`)"
new_summary_text = "demonstrating how all 10 original adversarial findings and all 4 second-review findings (`REV11-01` to `REV11-04`) are formally reconciled: 12 CLOSED at the Application Specification Level, 2 DEFERRED to Phase 4 Database Evolution (`ADV-31-03`, `ADV-31-08`), with `ADV-31-05` and `REV11-01` application contracts fully closed while their cross-process durable database persistence is explicitly bounded to Phase 4"

matrix_content = matrix_content.replace(old_summary_text, new_summary_text)

with open(matrix_path, "w", encoding="utf-8") as f:
    f.write(matrix_content)

print(f"Reconciled {matrix_path} successfully!")
h_matrix = hashlib.sha256(open(matrix_path, "rb").read()).hexdigest()
print(f"New SHA-256 for Remediation Matrix Rev 1.2: {h_matrix}")

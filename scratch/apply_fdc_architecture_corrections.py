# apply_fdc_architecture_corrections.py
import os
import hashlib

workspace_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform"
docs_dir = os.path.join(workspace_dir, "docs")
arch_path = os.path.join(docs_dir, "PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md")

with open(arch_path, "r", encoding="utf-8") as f:
    arch_content = f.read()

# 1. Enhanced Section 8: FDC-04, FDC-05, FDC-11
s8_target = arch_content[arch_content.find("## 8. Platform-Aware Tool Isolation Architecture"):arch_content.find("## 9. Tenant Security")]

s8_replacement = r"""## 8. Platform-Aware Tool Isolation Architecture and Threat Model (REV11-03 Remediation)

To resolve **FINDING-ADV-31-REV11-03** and audit findings **FDC-04, FDC-05, and FDC-11**, the architecture defines explicit platform-specific threat models, recursive cgroup containment, and safe process creation contracts:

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
        W1["Profile 1 & 2: Win32 Subprocess in Job Object"] --> W2["CREATE_SUSPENDED -> Assign -> Verify -> Resume"]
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

### 8.2 Mandatory Enforceable Profile for Untrusted Tools (Profile 3) & Linux Recursive Subtree Containment (FDC-04)
Untrusted or third-party tools are permitted to execute on Linux if and only if all of the following controls are enforced:
1. **Runtime & Interception:** **gVisor (`runsc`)** application kernel runtime intercepting application syscalls in user space. The host kernel, `runsc` runtime, and Sentry process strictly remain in the trust boundary. Universal sandbox immunity is not claimed.
2. **Privileges & Capabilities:** `no-new-privileges: true`, non-root execution (`user: 65534:65534`), capabilities fully dropped (`cap-drop: ALL`).
3. **Filesystem Isolation:** Read-only root filesystem (`read_only: true`), temporary scratchpad mounted as `tmpfs` with flags `noexec,nosuid,nodev`, size capped at 64 MB. Host filesystems mounted read-only (`--ro-bind`).
4. **Network Egress Control:** Explicit network namespace isolation; egress disabled by default (`--net=none`). If outbound network access is explicitly approved, cloud metadata (`169.254.169.254`) and RFC 1918 private subnets are hard-blocked via iptables/nftables.
5. **Cgroups v2 Hierarchy Ownership & Recursive Subtree Reaping:**
   - *Hierarchy Ownership & Delegation Invariant:* The supervisor creates and manages tasks inside a dedicated transient cgroups v2 slice (e.g. `/sys/fs/cgroup/agentops/tasks/{task_id}` via `systemd-run --scope` or directly managed root cgroup slice). Unprivileged worker processes are strictly denied write permissions to the parent cgroup directory and cannot mount cgroup filesystems or move processes between cgroups.
   - *Resource Limits:* Memory ceiling 512 MB (`memory.max`), CPU quota 1.0 core (`cpu.max`), max processes (PID limit) 64 (`pids.max` to prevent fork bombs), and I/O rate limits (`io.max`).
   - *Atomic Descendant Tracking:* All child, grandchild, and detached processes spawned by the tool are tracked regardless of `setsid()` or `setpgid()`.
   - *Modern Kernel Termination (Linux 5.14+):* Termination is executed by writing `1` to `cgroup.kill` on the task root cgroup.
   - *Older-Kernel Recursive Fallback Protocol (FDC-04 Resolution):*
     Because `cgroup.procs` only lists processes assigned directly to a single cgroup directory and does not enumerate descendant child cgroups, the supervisor executes a verified recursive protocol:
     1. *Initiate Freeze:* Write `1` to `cgroup.freeze` on the root task cgroup directory.
     2. *Verify Frozen State:* The supervisor polls `/sys/fs/cgroup/.../cgroup.events` until it explicitly reports `frozen 1` before PID enumeration. Bounded wait timeout: max 1000 ms. If `frozen 1` is not confirmed within 1000 ms, the supervisor fails closed and raises an uncontained process alert.
     3. *Recursive Subtree Enumeration:* The supervisor recursively traverses all subdirectories under `/sys/fs/cgroup/agentops/tasks/{task_id}`, collecting all PIDs from every descendant `cgroup.procs` file.
     4. *Signal:* Dispatch `SIGKILL` to all enumerated PIDs across the entire subtree.
     5. *Unfreeze & Reap:* Write `0` to `cgroup.freeze` to allow processes to wake and terminate under `SIGKILL`.
     6. *Verified Subtree Emptiness:* The supervisor recursively polls all descendant `cgroup.procs` files until every file is verified empty (0 bytes) and all descendant cgroup directories can be removed (`rmdir`). Bounded watchdog: 5.0 seconds.
     7. *Uninterruptible States & Failure Handling:* If a process remains stuck in uninterruptible sleep (`D` state) or cannot be reaped after 5.0s, the supervisor **never** claims clean termination. The execution transitions to `FAILED_CONTAINMENT_TERMINATION` / `CANCELLED_WITH_UNCERTAIN_EFFECTS` and emits a high-priority host security alarm (`CONTAINMENT_PROCESS_LEAK_ALERT`). The task is never marked cleanly cancelled or completed.

### 8.3 Windows Host Execution Restrictions & Job Object API-Level Contract (FDC-05 & FDC-11)
- Bare Windows subprocess execution does **not** provide multi-tenant security isolation.
- On Windows host machines without WSL2 or Hyper-V micro-VM orchestration, untrusted third-party tools (Profile 3) are **strictly prohibited from executing (FAIL CLOSED)**.
- For local trusted/subprocess execution on Windows (Profiles 1 & 2), the supervisor enforces an **API-level verified creation and containment protocol**:
  1. *Create Process Suspended:* Call `CreateProcessW` with `CREATE_SUSPENDED` flag, `CREATE_NEW_PROCESS_GROUP`, and `bInheritHandles = FALSE`.
  2. *Assign to Job Object:* Call `AssignProcessToJobObject(hJob, hProcess)`.
  3. *Verify Assignment & Limits:* Check return code (`BOOL != 0`). Query `JobObjectBasicLimitInformation` via `QueryInformationJobObject` to confirm:
     - `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` is active.
     - Breakaway flags (`JOB_OBJECT_LIMIT_BREAKAWAY_OK`, `JOB_OBJECT_LIMIT_SILENT_BREAKAWAY_OK`) are **omitted**. Attempts by child processes to call `CreateProcess` with `CREATE_BREAKAWAY_FROM_JOB` fail closed (`ERROR_ACCESS_DENIED`).
  4. *Handle Non-Inheritance & Security Ownership:* The supervisor's handle `hJob` is created with non-inheritable security attributes (`bInheritHandle = FALSE`). Descendant processes cannot inherit, duplicate, or manipulate the supervisor's Job Object handle.
  5. *Resume Thread:* Only after verified assignment and limit enforcement, call `ResumeThread(hThread)` to allow child execution to begin.
  6. *Fail Closed:* If assignment or verification fails, immediately call `TerminateProcess(hProcess, 1)` and close handles, failing closed before any child instructions execute.
  7. *Nested Job Limitations (FDC-11):* Under Windows nested Job Objects, resource limits (CPU rate, memory limits, process count limits) are inherited as the **intersection of the most restrictive limits** in the job hierarchy. Breakaway restrictions apply across the hierarchy.
  8. *Emptiness Verification API Contract (FDC-05):*
     - The supervisor queries process status using `QueryInformationJobObject` with `JobObjectBasicProcessIdList`.
     - Buffer allocation: Dynamically allocate a `JOBOBJECT_BASIC_PROCESS_ID_LIST` buffer.
     - Return code handling: If `QueryInformationJobObject` returns `FALSE` and `GetLastError() == ERROR_MORE_DATA` (or `ERROR_INSUFFICIENT_BUFFER`), the supervisor resizes the buffer to the required size reported in `returnLength` and retries.
     - Emptiness invariant: The Job Object is verified empty **only when** `NumberOfAssignedProcesses == 0` and `NumberOfProcessIdsInList == 0`.
- *Local vs Remote Invariant:* Verified local process-tree termination on Linux or Windows does **not** stop in-flight external remote network calls. Tasks with unacknowledged mutations terminate as `CANCELLED_WITH_UNCERTAIN_EFFECTS` with zero automated retries.

---

"""

# 2. Enhanced Section 9: FDC-06
s9_target = arch_content[arch_content.find("## 9. Tenant Security"):arch_content.find("## 10. Approval Security")]

s9_replacement = r"""## 9. Tenant Security, Transaction-Scoped Context, and Authorization

To resolve **FINDING-ADV-31-07** and audit finding **FDC-06**, database context injection is scoped strictly to transaction boundaries, establishing a formal separation between transaction-local GUC settings and database Row-Level Security (RLS) enforcement:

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
        Note over Pool: Invalidate driver statement & type caches
        GW->>Pool: Release sanitized connection
    end
```

### 9.1 Database Security Invariants & RLS Threat Model
> [!IMPORTANT]
> **A custom PostgreSQL setting (`app.current_tenant_id`) IS NOT A STANDALONE SECURITY BOUNDARY.**
> Setting a custom GUC is an application-level convention. If an application connection can execute arbitrary SQL, it can execute `SET app.current_tenant_id = '...'` to spoof another tenant. RLS provides defense-in-depth against application bugs and missing context, not against a fully compromised database session.

1. **Trusted Computing Boundary:**
   - The application service (FastAPI gateway) is within the trusted boundary for establishing tenant identity from authenticated, server-side JWT context (never raw client input).
   - SQL injection or arbitrary SQL execution under the application role is categorized as an application compromise.
2. **Database-Level Defense in Depth & Role Privilege Separation:**
   - The application database connection role (`agentops_app`) must **NEVER** possess `SUPERUSER` or `BYPASSRLS` attributes.
   - The application database role must **NOT** be the owner of application tables (in PostgreSQL, table owners bypass RLS by default).
   - Every application table must enforce `ALTER TABLE <table_name> FORCE ROW LEVEL SECURITY` to prevent bypass even by table-privileged queries.
   - All RLS policies must enforce both row visibility (`USING`) and write checks (`WITH CHECK`).
   - *Privileged Migration Separation:* Schema migrations and DDL are performed strictly by a separate privileged deployment role (`agentops_admin`), completely distinct from the unprivileged runtime application role (`agentops_app`).
3. **Fail-Closed Tenant Context:**
   - RLS policies must evaluate: `WHERE tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid`.
   - If `app.current_tenant_id` is missing, uninitialized, or empty, the comparison yields `NULL = tenant_id` (evaluating to UNKNOWN/FALSE), **failing closed and returning zero rows**.
4. **Transaction-Local Scoping:** GUC injection executes `set_config('app.current_tenant_id', :tenant_id, true)` or `SET LOCAL app.current_tenant_id = :tenant_id`. The third parameter `is_local = true` ensures PostgreSQL automatically clears the variable upon transaction `COMMIT` or `ROLLBACK`.
5. **Connection Pool Reset Semantics & asyncpg Driver Qualification (FDC-06 Resolution):**
   - *PostgreSQL Restriction:* Executing `DISCARD ALL` inside a transaction block raises an error (`ERROR: DISCARD ALL cannot run inside a transaction block`).
   - *Autocommit Mode:* The connection pool check-in listener operates in autocommit mode outside any transaction block when a connection is returned to the pool.
   - *SQLAlchemy & asyncpg Dual-Cache Qualification:* Under SQLAlchemy 2.0+ with `asyncpg`, two distinct cache layers exist:
     1. SQLAlchemy Dialect Cache: Configured via `create_async_engine(..., prepared_statement_cache_size=0)`. Setting to 0 disables SQLAlchemy's statement cache.
     2. asyncpg Connection-Level Cache & Type Codecs: asyncpg maintains its own internal statement and type codec cache on each connection.
   - Because `DISCARD ALL` deallocates all prepared statements on the PostgreSQL server, any mismatch between server-side state and asyncpg's internal cache causes `PostgresSyntaxError: prepared statement does not exist`.
   - *Architecture Pool Contract:* To safely support `DISCARD ALL`, the connection pool MUST disable prepared statement caching across both layers:
     ```python
     engine = create_async_engine(
         database_url,
         connect_args={"statement_cache_size": 0},
         prepared_statement_cache_size=0,
     )
     ```
   - *Reset Failure Policy:* If `DISCARD ALL` or connection reset raises an exception during check-in, the connection must be immediately invalidated and closed (`pool.invalidate(connection)`), **never returned to the pool for reuse**. If other drivers or versions are deployed, the contract is classified as `DRIVER-SPECIFIC — NOT YET ESTABLISHED` requiring Phase 3.2 verification.

---

"""

# 3. Enhanced Section 10: FDC-01, FDC-02, FDC-07
s10_target = arch_content[arch_content.find("## 10. Approval Security"):arch_content.find("## 11. Idempotency")]

s10_replacement = r"""## 10. Approval Security, Cryptographic Binding, and Replay Protection (REV11-01 Remediation)

To resolve **FINDING-ADV-31-REV11-01** and audit findings **FDC-01, FDC-02, and FDC-07**, claims of "permanent" replay prevention are retracted, the approval payload is formalized as a 13-field immutable data contract, and Phase 3 is explicitly bounded to process-lifetime ephemeral protection:

### 10.1 Multi-Coordinate 13-Field Approval Payload Data Contract
An approval request is cryptographically bound to thirteen immutable fields:

$$\text{ApprovalPayload} = \begin{pmatrix}
1. & \text{tenant\_id} & : & \text{UUID (Tenant isolation context)} \\
2. & \text{principal\_id} & : & \text{String (Authenticated approving user or service principal)} \\
3. & \text{agent\_id} & : & \text{String / UUID (Designated agent identity)} \\
4. & \text{execution\_id} & : & \text{UUID (Immutable turn-level execution instance)} \\
5. & \text{task\_id} & : & \text{UUID (Logical workflow task identifier)} \\
6. & \text{tool\_name} & : & \text{String (Registered tool function identifier)} \\
7. & \text{tool\_version} & : & \text{String (Content-addressed SemVer: "<semver>@sha256:<artifact_hash>")} \\
8. & \text{sanitized\_params\_hash} & : & \text{Hex String (SHA-256 of canonicalized tool input parameters)} \\
9. & \text{risk\_tier} & : & \text{String ('READ\_ONLY' | 'LOW\_RISK\_LOCAL' | 'HIGH\_RISK\_MUTATING')} \\
10. & \text{schema\_version} & : & \text{String (Contract version identifier, e.g., 'v1.2')} \\
11. & \text{created\_at\_epoch} & : & \text{Integer (Milliseconds UTC creation timestamp)} \\
12. & \text{expires\_at\_epoch} & : & \text{Integer (Milliseconds UTC expiry timestamp)} \\
13. & \text{nonce} & : & \text{String (High-entropy 256-bit single-use cryptographic token)}
\end{pmatrix}$$

### 10.2 Parameter Invariance & Separation of Normalization vs Logging (FDC-01 & FDC-02)
> [!IMPORTANT]
> **ACTION EXECUTED MUST BE EXACTLY THE ACTION AUTHORIZED:**
> $$\text{AuthorizedAction} = \text{ExecutedAction}$$

To resolve **FDC-01**, the architecture separates three distinct operations:
1. **Pre-Approval Schema Validation & Deterministic Normalization:**
   - Raw tool call arguments are parsed with strict RFC 8259 JSON parsing; duplicate keys are rejected (`400 Bad Request`).
   - Default value expansion and type validation execute **strictly before** canonicalization. The expanded values are included in the parameter hash.
   - *Removal of Generic Injection Stripping:* Generic "injection stripping" is **excised** as an execution-parameter sanitization guarantee. Untrusted input must be handled through tool-specific schema validation, parameterized operations, authorization policies, and container isolation.
2. **Immutable Execution Parameters:**
   - The tool runner must execute the **exact** deserialized parameter dictionary whose RFC 8785 canonical bytes produced `sanitized_params_hash`.
   - Post-approval parameter modification, type coercion, default injection, or re-sanitization is strictly prohibited.
   - Immediately before tool dispatch, the runner serializes the execution parameter dictionary via RFC 8785 JCS, computes `SHA-256`, and asserts:
     $$\text{recomputed\_params\_hash} == \text{approval.sanitized\_params\_hash}$$
   - Any mismatch aborts execution immediately with `409 Conflict` and emits `SECURITY_PARAMETER_MUTATION_DETECTED`.
3. **Decoupled Logging & Telemetry Redaction:**
   - Credential masking and PII redaction execute strictly on outbound logging and telemetry sinks.
   - Parameter values passed to the tool executor are **never** mutated to perform log redaction.

### 10.3 JCS Numeric Model & Unicode Code-Point Preservation (FDC-02 Resolution)
- **Finite IEEE 754 binary64 Values:** All JSON numeric values must be finite, representable IEEE 754 binary64 values, serialized deterministically per RFC 8785 JCS. Ordinary fractional values (e.g. `1.5`, `0.001`) are fully supported.
- **Safe-Integer Bounds:** Safe integer bounds $[-(2^{53}-1), 2^{53}-1]$ apply strictly to fields defined semantically as integers (e.g. timestamps, counters, pagination offsets).
- **High-Precision Values:** Numeric values requiring precision beyond binary64 (e.g. micro-currency, 128-bit identifiers) must be represented as strings with explicit schema validation.
- **Rejection Rules:** `NaN`, `Infinity`, `-Infinity`, invalid Unicode byte sequences, and duplicate object keys are strictly rejected.
- **Strict Unicode Code-Point Preservation:** Strings **MUST NOT** be implicitly normalized (e.g. NFC/NFD) during canonicalization and hashing. RFC 8785 preserves exact Unicode code points as transmitted in valid UTF-8.

### 10.4 Immutable Tool Artifact Identity (FDC-07 Resolution)
A SemVer string alone does not cryptographically bind an implementation. To prevent tool substitution attacks, `tool_version` is specified as a content-addressed identifier:
$$\text{tool\_version} = \text{"<semver>@sha256:<artifact\_digest>"}$$
- **For Containerized Tools (Profiles 3, 4, 5):** `<artifact_digest>` is the **immutable OCI image manifest digest** (e.g. `sha256:7b8f...`), strictly prohibiting mutable tags (like `:latest`).
- **For Subprocess / In-Process Tools (Profiles 1, 2):** `<artifact_digest>` is the **Tool Manifest Digest** (`SHA-256(JCS(ToolManifest))`), where `ToolManifest` contains:
  1. `tool_name`
  2. `tool_semver`
  3. `schema_digest` (SHA-256 of canonical tool JSON schema)
  4. `entrypoint_digest` (SHA-256 of script or executable binary)
  5. `dependencies_digest` (SHA-256 of locked virtualenv / package manifest)
- *Proposed Phase 4 Schema Extensions (Backward-Incompatible):* Phase 4 database evolution will formally introduce `requester_principal_id`, `delegation_context`, and `policy_decision_id`.

### 10.5 Six-Operation Cryptographic Verification Pipeline & JWS Signing Contract
The verification flow enforces six sequential operations:

```mermaid
flowchart LR
    Op1["1. Parse & Reject Duplicates\n(Strict RFC 8259 Schema)"] --> Op2["2. RFC 8785 Canonicalize\n(Preserve Raw Code Points)"]
    Op2 --> Op3["3. SHA-256 Digest\n(Domain: agentops-v1-approval:)"]
    Op3 --> Op4["4. JWS HMAC Verification\n(Authenticated kid & alg)"]
    Op4 --> Op5["5. Policy & Expiry Validation\n(Clock skew & Max lifetime)"]
    Op5 --> Op6["6. Single-Use Nonce CAS\n(Atomic In-Memory Check)"]
```

1. **Strict JSON Parsing:** Rejects duplicate keys, `NaN`, and malformed JSON (`400 Bad Request`).
2. **Deterministic Canonicalization:** RFC 8785 JCS byte serialization preserving exact Unicode code points.
3. **Domain-Separated Digest Calculation:**
   $$\text{PayloadDigest} = \text{SHA-256}\Big(\text{"agentops-v1-approval:"} \mathbin{\Vert} \text{JCS\_UTF8\_BYTES}(\text{ApprovalPayload})\Big)$$
   The domain prefix `agentops-v1-approval:` guarantees that approval signatures cannot be replayed in other protocols or contexts.
4. **JWS Compact Serialization & Authenticated `kid` Protection:**
   The approval token uses JWS Compact Serialization (RFC 7515 Section 2):
   $$\text{SigningInput} = \text{BASE64URL}(\text{UTF8}(\text{ProtectedHeader})) \mathbin{\Vert} \text{"."} \mathbin{\Vert} \text{BASE64URL}(\text{PayloadBytes})$$
   where `PayloadBytes` is the 32 raw binary bytes of `PayloadDigest`.
   $$\text{Signature} = \text{HMAC-SHA256}(\text{Key}, \text{SigningInput})$$
   $$\text{Token} = \text{BASE64URL}(\text{ProtectedHeader}) \mathbin{\Vert} \text{"."} \mathbin{\Vert} \text{BASE64URL}(\text{PayloadBytes}) \mathbin{\Vert} \text{"."} \mathbin{\Vert} \text{BASE64URL}(\text{Signature})$$
   - *Protected Header:* `{"alg":"HS256","kid":"key-2026-v1","typ":"agentops-approval+jwt"}` (unpadded Base64url). Any unexpected header fields cause immediate rejection (`400 Bad Request`).
   - *`kid` Protection:* Because `ProtectedHeader` is included in `SigningInput`, `kid` is cryptographically authenticated, preventing key-substitution attacks.
   - *Strict Algorithm Allowlisting:* Verifiers strictly allowlist `alg: "HS256"`. Tokens specifying `"none"` or unexpected algorithms fail closed.
   - *Constant-Time Comparison:* Signature verification uses constant-time comparison (`hmac.compare_digest`) to prevent timing side channels.
   - *Symmetric Trust Implications & Asymmetric Option:* HS256 is symmetric; any worker with the verification key can mint tokens. This is acceptable only within a single trusted control-plane domain. For multi-tenant or untrusted worker environments, an asymmetric scheme (`Ed25519` / `EdDSA` or `ES256`) is architecturally required so workers hold only public verification keys.
5. **Timestamp Validation, Expiration, and Clock-Skew Policy:**
   - *Ordering Invariant:* Must strictly enforce `expires_at_epoch > created_at_epoch`.
   - *Maximum Lifetime Ceiling:* `MAX_APPROVAL_LIFETIME = 300000` ms (5 minutes). Tokens specifying lifetimes exceeding 5 minutes are rejected (`400 Bad Request`).
   - *Clock-Skew Tolerance:* `CLOCK_SKEW_TOLERANCE = 5000` ms (5 seconds). Tokens with `created_at_epoch > now() + 5000` or `now() > expires_at_epoch + 5000` fail closed (`401 Unauthorized`).
6. **Atomic Single-Use Nonce Consumption:** Within the running worker process, atomic compare-and-swap transitions nonces (`ISSUED` $\to$ `CONSUMED`). Replay attempts return HTTP `409 Conflict`.

### 10.6 Nonce Lifecycle and Single-Process Ephemeral Realism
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

# 4. Enhanced Section 12: FDC-03
s12_target = arch_content[arch_content.find("## 12. Model Provider Routing"):arch_content.find("## 13. Logging")]

s12_replacement = r"""## 12. Model Provider Routing and Authoritative Residency Registry (REV11-04 Remediation)

To resolve **FINDING-ADV-31-REV11-04** and audit finding **FDC-03**, the router incorporates an **Authoritative, Versioned Provider Registry** with fail-closed provenance verification across five operational data streams:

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

### 12.1 Separation of Data Sovereignty Properties
The architecture strictly decouples four distinct sovereignty properties:
1. **Data Residency:** The physical geographic location of compute hardware and persistent storage volumes.
2. **Data Access Jurisdiction:** The legal extraterritorial reach, government disclosure laws, and personnel citizenship/domicile of provider operators.
3. **Encryption & Key Control:** Customer-Managed Encryption Keys (CMEK) control key release at rest, but do **not** prevent plaintext exposure in memory during active inference execution.
4. **Confidential Computing Assurances:** Hardware enclaves (e.g. AMD SEV-SNP, Intel SGX) protect memory in-use, but only if the entire model pipeline, GPU interconnect, and attestation policies are cryptographically verified.

### 12.2 Five-Stream Operational Processing Scope
Residency requires verified in-region confinement across all five operational streams:
1. **Model Inference Compute:** Physical GPU/TPU matrix calculations.
2. **Ephemeral Prompt Caching:** In-memory or NVMe key-value caches.
3. **Persistent Logs & Audit Trails:** Raw prompt/completion records.
4. **Diagnostic Telemetry & Metrics:** OTel tracing spans, latency metrics, and error logs.
5. **Backups & Disaster Recovery:** Cold storage snapshots and replication targets.

### 12.3 Subprocessor Routing, Infrastructure, and Administrative Support Boundaries (FDC-03 Resolution)
1. **Subprocessor Fencing:** If an LLM provider routes prompts through external subprocessors (e.g. content moderation, safety classifiers, vector embeddings), those subprocessor execution regions must be explicitly declared and certified in-region. Uncertified subprocessor routing disqualifies the provider from restricted workloads.
2. **Infrastructure Scope:** Request queues, routing metadata, CDN nodes, and ingress gateways must be bounded to compliant regions.
3. **Strict Prohibition of Foreign Administrative Access:**
   - To resolve **FDC-03**, blanket exceptions allowing foreign administrative access under CMEK/enclaves are **REMOVED**.
   - CMEK alone cannot prevent a foreign provider administrator from accessing plaintext during active processing.
   - Foreign administrative access is **strictly prohibited** for `RESTRICTED_SOVEREIGN` and `CONFIDENTIAL` workloads.
   - An exception may be granted only if an operator explicitly reviews and accepts a separately evaluated, evidence-backed model where the complete workload, hardware attestation chain, key-release policy, and operational data path are cryptographically verified. Otherwise, foreign administrative access renders the provider ineligible for restricted processing.
4. **Certifications vs Residency:** SOC 2 Type II and ISO 27001 certifications evaluate organizational security controls; they do **not** independently prove geographic packet/token residency.
5. **Evidence Freshness & Revocation:** Evidence records must include an `evidence_id`, `attestation_issuer`, `valid_from`, `valid_until`, and an automated revocation check endpoint.

### 12.4 Authoritative Provider Registry Schema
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

### 12.5 Fail-Closed Routing Invariants
1. **Fail-Closed Default:** If a provider's deployment metadata is missing, expired, revoked, or labeled `UNVERIFIED_VENDOR_CLAIM`, the router evaluates the provider as **INELIGIBLE for `RESTRICTED_SOVEREIGN` or `CONFIDENTIAL` data**.
2. **Policy Invariant:** `CROSS-REGION FALLBACK PROHIBITED BY ROUTING POLICY — ENFORCEMENT REQUIRES IMPLEMENTATION AND VERIFICATION.`
3. **No Silent Fallback:** If all compliant regional providers fail, the router **strictly rejects the turn with 503 NO_COMPLIANT_MODEL_AVAILABLE**, preventing unverified cross-border data leakage.
4. **Statutory Accuracy:** Replaced generic blanket assertions regarding Indian data localization with accurate statutory, sectoral (e.g. banking/health), contractual, and tenant-configured policy enforcement.

---

"""

# Apply replacements
arch_content = arch_content.replace(s8_target, s8_replacement)
arch_content = arch_content.replace(s9_target, s9_replacement)
arch_content = arch_content.replace(s10_target, s10_replacement)
arch_content = arch_content.replace(s12_target, s12_replacement)

with open(arch_path, "w", encoding="utf-8") as f:
    f.write(arch_content)

print("Updated Arch Rev 1.2 with FDC corrections successfully!")
h = hashlib.sha256(open(arch_path, "rb").read()).hexdigest()
print(f"New Hash Arch Rev 1.2: {h}")

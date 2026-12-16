# AgentOps Phase 3.1 Revision 1.2 — Final Reconciliation Report

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> - **Architecture Baseline:** `V3.4.10 — FROZEN`
> - **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`
> - **Alembic Head:** `881bcb83d7fa (4 migrations preserved, unexecuted)`
> - **Phase 3.0 Status:** Formally closed for administrative baseline purposes.
> - **Phase 3.1 Status:** Revision 1.2 — Final Reconciliation Report.
> - **Phase 3.2 Runtime Implementation:** `STRICTLY UNAUTHORIZED / BLOCKED`.
> - **Phase 4 Database Schema Evolution:** `STRICTLY UNAUTHORIZED / DEFERRED`.
> - **Stage 5 Live PostgreSQL Test Harness:** `STRICTLY UNAUTHORIZED — STANDING HOLD (PORT 54329)`.
> - **Governance Compliance:** 100% offline documentation review. Zero Docker operations, zero PostgreSQL connections, zero SQL executions, zero migrations, zero credentials accessed, zero source/test modifications, and **zero Git commands** executed.

---

## 1. Executive Summary & Reconciliation Scope

This deliverable provides the authoritative **Final Reconciliation Report** for **AgentOps Phase 3.1 Revision 1.2**. It directly executes the Phase 3.1 Final Technical Defect Closure Directive, resolving all remaining technical omissions, cryptographic ambiguities, containment race conditions, provider evidence limitations, database isolation threat models, and governance provenance classifications across the Phase 3.1 documentation baseline.

All technical corrections have been directly synchronized into the primary authoritative artifacts:
1. [`docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md) (Authoritative Design Specification).
2. [`docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md) (Remediation Traceability Matrix).
3. [`docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md) (Historical Review with Reconciliation Addendum).
4. [`docs/PHASE_3_1_REV_1_2_ACCEPTANCE_INTEGRITY_CORRECTION_REPORT.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_REV_1_2_ACCEPTANCE_INTEGRITY_CORRECTION_REPORT.md) (Superseded Intermediate Report with Addendum).
5. [`docs/PHASE_3_1_REV_1_2_FINAL_TECHNICAL_CONSISTENCY_CORRECTION_REPORT.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_REV_1_2_FINAL_TECHNICAL_CONSISTENCY_CORRECTION_REPORT.md) (Superseded Technical Report with Addendum).
6. [`docs/PHASE_3_1_REV_1_2_FINAL_CROSS_DOCUMENT_CONSISTENCY_AND_ACCEPTANCE_EVIDENCE_AUDIT.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_REV_1_2_FINAL_CROSS_DOCUMENT_CONSISTENCY_AND_ACCEPTANCE_EVIDENCE_AUDIT.md) (Historical Audit Record with Addendum).

```mermaid
flowchart TD
    subgraph Reconciliation_Sync["Authoritative Revision 1.2 Final Reconciliation Architecture"]
        T1["Target A & B: Approval Cryptographic Contract & Tool Binding\n(Exact JWS SigningInput, Raw Digest Bytes, Authenticated kid, Content-Addressed SemVer)"]
        T2["Target C: Parameter Invariance Contract\n(Pre-Approval Schema Validation, Immutable Parameters, Redacted Telemetry, Pre-Dispatch Assertion)"]
        T3["Target D & E: Process Containment Contracts\n(Linux cgroup.events frozen 1 Verification + Windows Suspended Process Assignment)"]
        T4["Target F: Provider Residency Sovereignty\n(Strict Prohibition of Foreign Admin Access, 5 Independent Data Streams)"]
        T5["Target G & H: PostgreSQL RLS Threat Model & Pool Reset\n(Custom GUC Limitation, NOBYPASSRLS, Dual Cache Layer statement_cache_size=0)"]
        T6["Target I: Governance & Provenance\n(Gate 2 Internal Review, Gate 3 NOT EVIDENCED, Author Remediation Documented)"]
        T7["Target J: Hash Manifest & Evidence Rigor\n(Automated vs Manual Verification Disclosed, Fresh Cryptographic Manifest)"]
    end
    style T1 fill:#d4edda,stroke:#28a745
    style T2 fill:#d4edda,stroke:#28a745
    style T3 fill:#d4edda,stroke:#28a745
    style T4 fill:#d4edda,stroke:#28a745
    style T5 fill:#d4edda,stroke:#28a745
    style T6 fill:#d4edda,stroke:#28a745
    style T7 fill:#d4edda,stroke:#28a745
```

---

## 2. Technical Correction A: JWS Approval Cryptographic Contract & Numeric Model

In Section 10.4 of [`PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md), the approval signature contract and numeric canonicalization are fully formalized:

### 2.1 Exact Signing Input & Signature Construction
Under HS256, the JWS Compact Serialization (RFC 7515 Section 2) is rigorously defined:
$$\text{SigningInput} = \text{BASE64URL}(\text{UTF8}(\text{ProtectedHeader})) \mathbin{\Vert} \text{\".\"} \mathbin{\Vert} \text{BASE64URL}(\text{PayloadBytes})$$

$$\text{Signature} = \text{HMAC-SHA256}(\text{Key}, \text{SigningInput})$$

$$\text{ApprovalToken} = \text{BASE64URL}(\text{ProtectedHeader}) \mathbin{\Vert} \text{\".\"} \mathbin{\Vert} \text{BASE64URL}(\text{PayloadBytes}) \mathbin{\Vert} \text{\".\"} \mathbin{\Vert} \text{BASE64URL}(\text{Signature})$$

- **Transport & Verifier Linkage (`G3-02`, `G3R-03`):** Because `ApprovalToken` carries only the 32-byte `PayloadDigest`, `POST /api/v1/executions/{execution_id}/resume` (where `{execution_id}` is the turn-level UUID, distinct from `task_id`; `ApprovalResumeRequest`) and `IAgentRuntimeEngine.resume_approval()` accept **both** `approval_payload_json: str` (raw UTF-8 JSON of the 13-field `ApprovalPayload`) and `approval_token: str`. Operation 1 preconditions assert `exec_ctx.execution_state == ExecutionState.AWAITING_APPROVAL` and parse `approval_payload_json` strictly per RFC 8259 (rejecting duplicate keys), Operations 2–3 recompute `PayloadDigest`, Operation 4 verifies the JWS signature and asserts `decoded_jws_payload_bytes == PayloadDigest`, `approval_payload.schema_version == "v1.2"`, `approval_payload.risk_tier == exec_ctx.pending_risk_tier`, `approval_payload.nonce == exec_ctx.approval_nonce`, plus coordinate equality (`sanitized_params_hash == exec_ctx.approval_digest`, distinct from `PayloadDigest`) with the suspended `ExecutionContext` before Operation 6 nonce CAS.
- **PayloadBytes Definition:** `PayloadBytes` is defined as the **exact 32 raw binary bytes** of the domain-separated SHA-256 digest:
  $$\text{PayloadDigest} = \text{SHA-256}\Big(\text{"agentops-v1-approval:"} \mathbin{\Vert} \text{JCS\_UTF8\_BYTES}(\text{ApprovalPayload})\Big)$$
- **Protected Header Encoding:** Formatted as unpadded URL-safe Base64 of strict, whitespace-free UTF-8 JSON:
  `{"alg":"HS256","kid":"key-2026-v1","typ":"agentops-approval+jwt"}`
  Any unexpected or unsupported header fields result in immediate rejection (`400 Bad Request`).
- **Authenticated `kid` Protection & Keyring Lifecycle (`G3-05`):** Because `ProtectedHeader` is explicitly included in `SigningInput`, `kid` is cryptographically authenticated. Verifiers resolve `kid` in the control-plane Approval Keyring (`kid -> {key_material_ref, alg: "HS256", status: ACTIVE | VERIFY_ONLY | REVOKED, valid_from_epoch, expires_at_epoch}`): only `ACTIVE` keys sign new tokens, `ACTIVE` / `VERIFY_ONLY` keys within validity bounds verify in-flight tokens, and unknown, `REVOKED`, or expired keys fail closed (`401 Unauthorized`, `SECURITY_KEY_REVOKED_OR_EXPIRED`).
- **Strict Algorithm Allowlisting & Constant-Time Verification:** Verifiers strictly enforce `alg == "HS256"` (tokens with `"none"` or unexpected algorithms fail closed) and verify the MAC via `hmac.compare_digest`.
- **Symmetric Key Trust Boundary & Asymmetric Architectural Option:**
  - *Trust Limitation:* HS256 is symmetric; any worker holding the shared verification key can also forge approval tokens. This trust model is acceptable only within a single trusted control-plane security domain.
  - *Asymmetric Decision Requirement:* If approval verification is delegated to untrusted worker nodes or multi-tenant services, an asymmetric signature scheme (`Ed25519` / `EdDSA` or `ES256`) is architecturally required so workers hold only public verification keys. This is flagged as a formal architectural decision requirement for Phase 3.2.

### 2.2 RFC 8785 Canonical Numeric Model & Type Consistency (FDC-02 / `G3-01`)
- In accordance with RFC 8785 Section 3.2.2.3, numbers are serialized in ECMAScript/IEEE 754 64-bit binary floating-point representation (`binary64`).
- **Allowlisted String Fields vs. Semantic Integer Fields (`G3-01`):** `schema_version` (e.g. `'v1.2'`) and `risk_tier` (`'READ_ONLY' | 'LOW_RISK_LOCAL' | 'HIGH_RISK_MUTATING'`) are strictly typed, allowlisted **`String`** fields. Safe-integer bounds $[-(2^{53}-1), 2^{53}-1]$ apply **strictly to semantically integer fields** (`created_at_epoch`, `expires_at_epoch`, and integer-typed tool arguments).
- **Fractional Numbers:** General numeric parameters within tool arguments are permitted to be fractional (e.g. `1.5`, `0.0025`), provided they are finite representable IEEE 754 binary64 values.
- **Arbitrary-Precision & Prohibited Types:** Fixed-point decimals, currency amounts, or 64-bit integer values outside safe integer bounds MUST be encoded as strings. Non-finite values (`NaN`, `Infinity`, `-Infinity`) and duplicate object keys are strictly prohibited and rejected during parsing.

---

## 3. Technical Correction B: Approval Identity, Requester Binding & Tool Manifest (`ToolManifest`) (FDC-07)

In Section 10.1 and 10.2 of [`PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md), the approval contract is bound to immutable tool artifacts and requester identity:

### 3.1 Dual-Digest `ToolManifest` & Artifact Binding with Trusted Signer Authentication
A SemVer string alone or an OCI image digest alone does not authenticate external configuration or manifest metadata. Both tool registration and `ApprovalPayload.tool_version` (Field 7) must bind **two separate immutable digests**:
1. `tool_manifest_digest = SHA-256(JCS_UTF8_BYTES(ToolManifest))`
2. `artifact_digest` = immutable OCI container image digest (`sha256:...`) **or** exact subprocess package archive digest (`sha256:...`)

- **Dual-Digest Format:** Within the 13-field contract, `tool_version` MUST be formatted as:
  `"<semver>@manifest:sha256:<tool_manifest_digest>+artifact:sha256:<artifact_digest>"`
- **Authenticated `ToolManifest` Coverage:**
  1. `manifest_version`, `tool_name`, `tool_semver`
  2. `interface_schema_digest`: `SHA-256(JCS(ToolJSONSchema))`
  3. `artifact`: `artifact_digest` (OCI image or package archive), `entrypoint`, and per-file `file_digests` (`relative_path` $\to$ `sha256:<hex>`)
  4. `dependency_lock_digest`: `SHA-256` of `uv.lock` / `requirements.lock` / dependency inventory
  5. `runtime_requirements`: pinned runtime/interpreter version, OS, and architecture
  6. `behavior_config`: canonicalized behavior-affecting configuration (timeouts, sandbox profile, egress allowlist, env flags) covered by `tool_manifest_digest` even for containerized tools
  7. `build_provenance`: `builder_id`, `source_commit`, `built_at_epoch`, `signer_key_id`
- **Trusted Signer Authentication, Revocation & Staging Isolation (`G3-03`, `G3-09`, `G3R-08`):** A `signer_identity` string alone is **not** a signature. `ToolManifest` carries a detached asymmetric `manifest_signature` using **normatively mandated PureEdDSA `Ed25519` (RFC 8032)** directly over `"agentops-v1-tool-manifest:" || JCS_UTF8_BYTES(ToolManifest)` (PureEdDSA performs internal SHA-512 per RFC 8032; no external SHA-256 pre-hash; unpadded base64url encoding; UTC millisecond epochs). Signatures verify against an operator-curated Trusted Signer Keyring (`signer_key_id -> {alg: "Ed25519", public_key_b64url, status: ACTIVE | VERIFY_ONLY | REVOKED, valid_from_epoch, expires_at_epoch}`); revoked or expired keys fail closed immediately. To mitigate subprocess TOCTOU and shared-venv drift, Profile 1 & 2 subprocesses run from **immutable, supervisor-owned read-only staging directories** (`agentops-supervisor` owner, distinct from `65534:65534` or restricted Windows subprocess token without `WRITE_DAC`/`TAKE_OWNERSHIP`, `O_NOFOLLOW`/reparse rejection, exact staged-file-set equality check) inside **isolated per-tool venvs (`python -I`)** pinned to `dependency_lock_digest` with post-install wheel hash verification.
- **Immediate Pre-Execution Verification (`G3R-04`):** Before container or subprocess dispatch, the supervisor verifies `signer_key_id` is active/unexpired (`alg == "Ed25519"`, `valid_from_epoch <= now_ms`), verifies `manifest_signature`, recomputes `SHA-256(JCS(ToolManifest)) == approved_tool_manifest_digest`, enforces cross-field assertions (`tool_name`, `tool_semver`, `interface_schema_digest`), and performs two-level artifact verification: (d1) `ToolManifest.artifact.artifact_digest == approved_artifact_digest` and (d2) per-file `sha256(staged_file) == ToolManifest.artifact.file_digests[rel_path]` for Profiles 1–2. Substitution of either manifest or artifact fails closed (`409 Conflict` / `SECURITY_TOOL_INTEGRITY_MISMATCH`).

### 3.2 Requester-to-Approver Identity Binding (`TaskRecord` & `task_record_tag` Contract) (`G3-07`)
- `principal_id` (Field 2) represents the **approving authority**, distinct from the requester. Dual-control (`requester_principal_id != approval.principal_id`) is **unconditionally mandatory for all `HIGH_RISK_MUTATING` tool calls**, and enforced for `LOW_RISK_LOCAL` whenever `ToolManifest.behavior_config.require_dual_control == True`. `IAgentRuntimeEngine` entry points (`step_turn`, `get_task_status`, `suspend_approval`, `resume_approval`, `cancel_execution`) require caller `sec_ctx: SecurityContext` and enforce `sec_ctx.tenant_id == exec_ctx.security_context.tenant_id`.
- Under Revision 1.2's 13-field contract, `task_id` (Field 5) binds to an immutable `TaskRecord` authenticated by `task_record_tag`:
  - **Authenticated Fields (5):** `TaskRecord = {task_id, tenant_id, requester_principal_id, agent_id, created_at_epoch}` serialized via RFC 8785 JCS (duplicate keys rejected per RFC 8259, Unicode code points preserved).
  - **Algorithm, Key ID & Domain Separation:** `task_record_tag = BASE64URL(HMAC-SHA256(K_task[task_key_id], "agentops-v1-task-record:" || JCS_UTF8_BYTES(TaskRecord)))` stored with `task_key_id`. The `"agentops-v1-task-record:"` prefix isolates tags from `"agentops-v1-approval:"` tokens.
  - **Verification Timing & Procedure:** At Operation 5 / pre-dispatch (before tool execution), the verifier looks up `K_task[task_key_id]`, verifies `task_record_tag` via constant-time `hmac.compare_digest`, asserts `TaskRecord.task_id == approval.task_id`, `TaskRecord.tenant_id == approval.tenant_id`, `TaskRecord.agent_id == approval.agent_id`, and `TaskRecord.created_at_epoch <= approval.created_at_epoch`, and extracts `TaskRecord.requester_principal_id` to enforce dual-control.
  - **Key Rotation & Revocation:** `K_task` keyring supports `ACTIVE`, `VERIFY_ONLY`, and `REVOKED` states per `task_key_id`.
  - **Anti-Replacement & Failure Behavior:** Attackers without `K_task` cannot mint `task_record_tag`; swapping in a valid `(TaskRecord, tag)` from another task is blocked by `TaskRecord.task_id == approval.task_id` and write-once immutability per `task_id`. Missing, invalid, revoked, or mismatched records **fail closed** (`401` / `409`, `SECURITY_TASK_RECORD_INTEGRITY_FAILURE`).
- **Proposed Phase 4 Schema Extensions (Backward-Incompatible):** Phase 4 database evolution will additionally promote `requester_principal_id`, `delegation_context`, and `policy_decision_id` directly into `public.interactive_approvals`.

---

## 4. Technical Correction C: Parameter Invariance Contract across Pipeline (FDC-01)

In Section 10.2 and 10.3 of [`PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md), the execution invariance contract is formalized across all pipeline stages:

$$\text{AuthorizedAction} = \text{ExecutedAction}$$

### 4.1 Strict Architectural Separation of Parameter Handling
To prevent semantic ambiguity, parameter handling is strictly segregated into three distinct lifecycle stages:

1. **Stage 1: Pre-Approval Schema Validation & Normalization**
   - The agent proposes raw tool call arguments.
   - The parameter schema engine validates input types, applies defaults, and performs any canonical normalizations.
   - Raw arguments that fail schema validation are rejected immediately.
   - *Security Note:* Generic "injection stripping" or heuristic parameter alteration is explicitly rejected as a security control; parameter values are validated against rigorous schemas.
2. **Stage 2: Immutable Execution Parameters**
   - Once validated, the normalized parameter dictionary is serialized via RFC 8785 JCS, preserving exact Unicode code points.
   - `sanitized_params_hash = SHA-256(JCS_PARAMS_BYTES)`.
   - The exact normalized dictionary is submitted for human/policy approval.
   - What is approved is **identically what executes**. No modification, redaction, or re-sanitization is permitted between approval and execution.
3. **Stage 3: Logging and Telemetry Redaction**
   - Redaction, token masking, and PII suppression are applied **only to telemetry, logging, and audit exports**.
   - Redaction operates on read/export copies of parameters and is strictly prohibited from mutating parameters in the execution path.

### 4.2 Pre-Dispatch Invariance Assertion
Immediately before tool invocation, the tool runner serializes the execution parameter dictionary via RFC 8785 JCS, computes `SHA-256`, and asserts:
$$\text{recomputed\_params\_hash} == \text{approval.sanitized\_params\_hash}$$
Any mismatch aborts execution immediately with `409 Conflict` and emits `SECURITY_PARAMETER_MUTATION_DETECTED`.

---

## 5. Technical Correction D: Linux cgroups v2 Containment & Fallback Invariant (FDC-04)

In Section 8.2 of [`PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md), cgroups v2 topology, ownership, preferred `cgroup.kill`, and older-kernel fallback ordering are formalized (grounded in `https://docs.kernel.org/admin-guide/cgroup-v2.html`):

### 5.1 Supported Topology, Cross-Profile Scope & Ownership (`G3-08`)
- On Linux hosts, supervisor-owned transient cgroups v2 process-tree tracking and termination (`cgroup.kill` or `< 5.14` fallback) apply across **all Linux execution profiles (Profiles 1, 2, and 3)**, preventing `setsid()` / `setpgid()` orphan escapes in Profiles 1 & 2.
- The supported cgroup topology is a **supervisor-owned leaf cgroup with no child delegation** (`/sys/fs/cgroup/agentops/tasks/{task_id}`). For Profile 3, `gVisor (runsc)` runs in non-delegating systemd-free mode inside the pre-created leaf cgroup (host compatibility is **`NOT VERIFIABLE FROM DOCUMENTATION — REQUIRES STAGE 5 RUNTIME VERIFICATION`**).
- Only the supervisor (or `systemd` slice manager) has write permissions to `cgroup.procs`, `cgroup.freeze`, `cgroup.kill`, and `cgroup.subtree_control`. Unprivileged workers (`65534:65534`, no `CAP_SYS_ADMIN`, read-only `/sys/fs/cgroup`) cannot create child cgroups, write `cgroup.procs`, or migrate processes.

### 5.2 Preferred Protocol (Linux 5.14+) vs Older-Kernel Fallback (< 5.14)
- **Preferred (Linux 5.14+):** Write `1` to `cgroup.kill`, which atomically kills the cgroup and any descendants with `SIGKILL` while handling concurrent forks and protecting against process migrations.
- **Older-Kernel Fallback (< 5.14):**
  1. **Initiate Freeze:** Write `1` to `cgroup.freeze`.
  2. **Wait for Frozen State (Configurable Timeout):** Poll `cgroup.events` until `frozen 1` is reported, bounded by a **configurable supervisor timeout** (default `1000 ms`; explicitly **not** a fixed kernel guarantee that freezing completes within one second). If the freeze timeout expires, **do not proceed or mark terminated**: transition `ExecutionState` to `FAILED` (if no egress occurred) or `CANCELLED_WITH_UNCERTAIN_EFFECTS` (if cancellation/egress was active), with `error_detail.reason_code = "FAILED_CONTAINMENT_TERMINATION"`, emit `CONTAINMENT_PROCESS_LEAK_ALERT`, and enter operator recovery.
  3. **Enumerate & Signal While Frozen:** Keeping `cgroup.freeze = 1`, read `cgroup.procs` (and any unexpected descendant `cgroup.procs` if a misconfigured sub-runtime created children) and dispatch `SIGKILL` to each PID.
  4. **Verify Emptiness BEFORE Unfreezing:** Keeping `cgroup.freeze = 1`, poll `cgroup.events` (`populated 0`) and `cgroup.procs` (0 bytes) under a configurable reap watchdog (default `5.0 s`). **Do not unfreeze before establishing the required empty state**, preventing surviving processes from resuming and forking.
  5. **Unfreeze & Remove Cgroup:** Only **after** `populated 0` and empty `cgroup.procs` are confirmed, write `0` to `cgroup.freeze` and `rmdir` the transient cgroup.
  6. **Residual Race Assumptions & `D`-State Handling:** Tasks in uninterruptible sleep (`D` state) cannot complete freezing or deliver `SIGKILL` until I/O finishes, and user-space enumeration lacks `cgroup.kill`'s atomic fork/migration protection against privileged external migrators. On `D`-state hang, freeze timeout, or non-empty cgroup, the supervisor **never** claims clean termination: `ExecutionState` transitions to `FAILED` (`error_detail.reason_code = "FAILED_CONTAINMENT_TERMINATION"`) or `CANCELLED_WITH_UNCERTAIN_EFFECTS` (`reconciliation_required = True`), emits `CONTAINMENT_PROCESS_LEAK_ALERT`, preserves forensics, and requires operator recovery.

---

## 6. Technical Correction E: Windows Job Object Creation, Handle Lifetime & Per-Limit Inheritance (FDC-05, FDC-11, `G3-08`)

In Section 8.3 of [`PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md), the Win32 Job Object contract is formalized (grounded in Microsoft Learn: `Nested Jobs`, `SetInformationJobObject`, `QueryInformationJobObject`):

### 6.1 Safe Creation, Pre-Flight Check & Handle Ownership
1. **Pre-Flight Parent-Job Check (`G3-08`):** Call `IsProcessInJob(GetCurrentProcess(), NULL, &in_job)`. Because `QueryInformationJobObject(hJob, JobObjectExtendedLimitInformation)` inspects local `hJob` configuration and **does NOT return ancestor-job `ActiveProcessLimit` or `JobMemoryLimit` limits**, supervisors requiring strict isolated limits run un-nested or fail closed (`NOT ESTABLISHED — FAIL CLOSED`) when nested under unverified parent jobs.
2. **Create Process Suspended:** Call `CreateProcessW` with `CREATE_SUSPENDED`, `CREATE_NEW_PROCESS_GROUP`, and `bInheritHandles = FALSE`.
3. **Handle Ownership & `KILL_ON_JOB_CLOSE`:** Create the Job Object with `SECURITY_ATTRIBUTES.bInheritHandle = FALSE` and restrictive DACL; prohibit `DuplicateHandle` and cross-process handle exposure. `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` acts **only when the last open handle to the Job Object closes**.
4. **Assign, Configure & Verify Local Limits:** Call `AssignProcessToJobObject(hJob, hProcess)` with `JOBOBJECT_EXTENDED_LIMIT_INFORMATION` (`KILL_ON_JOB_CLOSE`, `ACTIVE_PROCESS`, `PROCESS_MEMORY`, `JOB_MEMORY`, `JOB_TIME`, `DIE_ON_UNHANDLED_EXCEPTION`; breakaway flags omitted). Query `QueryInformationJobObject(hJob, JobObjectExtendedLimitInformation)` to confirm local `hJob` configuration. If assignment fails (`ERROR_ACCESS_DENIED`) or local limits fail verification, call `TerminateProcess(hProcess, 1)` and fail closed.
5. **Resume Thread:** Only after verified assignment and limit verification, call `ResumeThread(hThread)`.
6. **Win32 API Emptiness Verification:** Call `QueryInformationJobObject(hJob, JobObjectBasicProcessIdList, ...)` with a dynamically allocated `JOBOBJECT_BASIC_PROCESS_ID_LIST` buffer; handle `GetLastError() == ERROR_MORE_DATA` by resizing to `NumberOfAssignedProcesses` and retrying. Empty **only** when `NumberOfAssignedProcesses == 0` and `NumberOfProcessIdsInList == 0`.

### 6.2 Per-Limit Nested Job Inheritance Summary
Per Microsoft Learn (`https://learn.microsoft.com/en-us/windows/win32/procthread/nested-jobs`), nested job limits do **not** follow a universal intersection rule:
- **Explicitly documented parent-chain effective limits (most restrictive across parent-job chain):** Per-process user-mode execution time (`PerProcessUserTimeLimit`), `PriorityClass`, `Affinity`, per-process committed memory (`ProcessMemoryLimit`), `SchedulingClass`, and working-set min/max (`MinimumWorkingSetSize`, `MaximumWorkingSetSize`).
- **Immediate-job / non-blanket limits (NOT classified as parent-chain intersection):** `ActiveProcessLimit`, `JobMemoryLimit`, `JOBOBJECT_CPU_RATE_CONTROL_INFORMATION`, and `JOBOBJECT_BASIC_UI_RESTRICTIONS` (if nested under a conflicting parent job, **NOT ESTABLISHED — FAIL CLOSED** unless verified via `QueryInformationJobObject`). `PerJobUserTimeLimit` is tracked per immediate job (parent expiry also terminates nested children).
- **Hierarchical breakaway & individual security:** If the immediate job omits breakaway flags, child processes cannot break away (`ERROR_ACCESS_DENIED`) even if an ancestor allows it; security restrictions (`Restricted Tokens` / `AppContainer`) must be applied individually per process.
- **Last-handle semantics:** `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` fires only when the **last open handle** to that Job Object closes.

---

## 7. Technical Correction F: Model Provider Residency & Foreign Administrative Access (FDC-03)

In Section 12.1 of [`PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md), residency guarantees and vendor access controls are rigorously delineated:

### 7.1 Separation of Data Streams
Data residency compliance requires explicit per-stream boundaries across five independent operational flows:
1. **Ingress and Egress Transport:** TLS termination and reverse proxies must reside within the designated jurisdiction.
2. **Active Inference Compute:** GPUs/TPUs executing prompt tokenization and completion generation must be physically situated within the compliant boundary.
3. **Ephemeral Context Caching:** KV caches, attention caches, and scratch buffers must not persist across regional boundaries.
4. **Logging, Telemetry & Model Training:** Operational telemetry, system metrics, and debug logs must be routed to jurisdiction-compliant sinks. Zero-data-retention (ZDR) contracts must prohibit tenant prompts/completions from being used for provider fine-tuning.
5. **Backup, Replication & Failover:** Storage replication and disaster recovery targets must remain strictly within compliant sovereign zones.

### 7.2 Strict Prohibition of Foreign Administrative Access & Registry Validation (`G3-04`)
- **Cryptographic Reality of Active Memory:** Customer Managed Encryption Keys (CMEK) protect data at rest and in transit, but **do not protect unencrypted plaintext in host memory/VRAM during active model execution**.
- **Enclave Limitations:** Confidential computing enclaves (e.g. AMD SEV-SNP, Intel SGX/TDX, NVIDIA H100/H200 Confidential Computing) mitigate hypervisor snooping, but do not eliminate all administrative attack surfaces or side channels without strict firmware and hypervisor attestation.
- **Authoritative Policy:** Foreign administrative access is **strictly prohibited for restricted tenant workloads**. A vendor policy permitting administrative access from non-compliant jurisdictions disqualifies that deployment for restricted data, regardless of CMEK or general SOC 2 / ISO 27001 certifications.
- **Registry Schema & Validation Fixes (`G3-04`, `G3R-02`):** In Section 12.4 of Design Spec Rev 1.2, `ProviderDeploymentRecord` is `frozen=True, extra="forbid"`, replaces naive `datetime.utcnow()` with timezone-aware `datetime.now(timezone.utc)` (validated via Pydantic field validator), explicitly tracks all 5 aligned operational streams (`ingress_egress_regions` [Stream 1], `data_processing_regions` [Stream 2], `ephemeral_cache_regions` [Stream 3], `data_storage_regions` [Stream 4], `telemetry_regions`/`backup_dr_regions` [Stream 5], plus `subprocessor_regions` gated by `has_subprocessors`), enforces `len(stream_set) >= 1` for every mandatory stream (preventing empty-set `issubset()` bypass), enforces `zero_retention_verified`, `foreign_admin_access_prohibited`, temporal bounds (`valid_from < valid_until`, `signed_at <= now`), and `revocation_check_url` inside `is_valid_and_verified()`, removes the caller-supplied `signature_verified` parameter (requiring `MultiModelRouter` to verify PureEdDSA `Ed25519` `registry_signature` over `"agentops-v1-provider-record:" || JCS_UTF8_BYTES(record_body)` with sorted arrays for `Set[str]` and UTC `Z` strings for `datetime` before instantiating the frozen record), and defines the `DataResidencyPolicy` schema.

---

## 8. Technical Correction G: PostgreSQL RLS Threat Model & Limitations (FDC-06)

In Section 9.1 of [`PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md), the RLS threat boundary is explicitly defined:

### 8.1 Custom GUC Limitation & Threat Model (`G3R-01`)
> [!IMPORTANT]
> **A custom PostgreSQL GUC (`app.tenant_id`) IS NOT A STANDALONE SECURITY BOUNDARY.**
> Setting a custom GUC is an application-level convention. If an application connection can execute arbitrary SQL, it can execute `SET app.tenant_id = '...'` to spoof another tenant. RLS provides defense-in-depth against application bugs and missing context, not against a fully compromised database session.
>
> **Dual-GUC Boundary:** The runtime distinguishes `app.tenant_id` (set by `app/db/session.py` line 42 for Alembic-managed tables `audit_events`, `agents`, `agent_credentials`) from `agentops.authenticated_tenant` (used by SQL Rev 1.10 functions such as `claim_approval_for_dispatch` on `approvals`/`approval_outbox`). Both are transaction-local (`is_local = true`).

1. **Trusted Computing Boundary:** The application service (FastAPI gateway) is within the trusted boundary for establishing tenant identity from authenticated, server-side JWT context (never raw client input). Arbitrary SQL execution under the application role is categorized as an application compromise.
2. **Database Role Privileges:**
   - Application role (`agentops_runtime` — per `app/db/config.py` and Alembic `820852a2184e`, `f8477d88a64a`) must **NEVER** possess `SUPERUSER` or `BYPASSRLS`.
   - Application role must **NOT** be the owner of application tables (table ownership belongs to `agentops_db_owner` per Alembic `881bcb83d7fa`).
   - All tables enforce `ALTER TABLE <table_name> FORCE ROW LEVEL SECURITY`.
   - All RLS policies enforce both row visibility (`USING`) and write checks (`WITH CHECK`).
   - Privileged migrations are executed by a separate deployment role (`agentops_migrator` per `app/db/config.py`).
3. **Fail-Closed Context:** `WHERE tenant_id = NULLIF(current_setting('app.tenant_id', true), '')` (no `::uuid` cast; `tenant_id` is `VARCHAR(128)` in Alembic tables and `TEXT` in SQL Rev 1.10). If unset or empty, yields NULL and returns zero rows.

---

## 9. Technical Correction H: Connection-Pool Reset & Driver Qualification (FDC-06)

In Section 9.1 of [`PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md), driver-specific pool reset semantics are qualified:

1. **Current Driver & Phase 3.2 Target Reset Strategy (`G3R-01`):**
   The current synchronous application runtime (Architecture V3.4.10) uses **synchronous `psycopg` (3.x)** via `postgresql+psycopg` (`app/db/config.py`). The `asyncpg` `AsyncEngine` pool reset strategy below is a **Phase 3.2 architectural contract** for when the runtime migrates to `AsyncEngine`:
   Because SQLAlchemy `2.0.x`'s `PoolEvents.reset()` fires **before** the default `reset_on_return` action (`https://docs.sqlalchemy.org/en/20/core/events.html#sqlalchemy.events.PoolEvents.reset`), the Phase 3.2 architecture configures `pool_reset_on_return=None` (disabling default reset-on-return) and uses a **custom `PoolEvents.reset(dbapi_connection, connection_record, reset_state)` hook**:
   - If `reset_state.terminate_only` is `True`: **skip `DISCARD ALL` and return immediately** (connection is being closed).
   - If `reset_state.asyncio_safe` is `False` (e.g., GC outside an active event loop): call `connection_record.invalidate()` so the unreset connection is discarded and **never returned to the pool**.
   - Otherwise (via SQLAlchemy's greenlet-adapted `AsyncAdapt_asyncpg_connection`): (a) if `not reset_state.transaction_was_reset`, call `dbapi_connection.rollback()`; (b) set `dbapi_connection.autocommit = True`; (c) execute `DISCARD ALL` via cursor; (d) restore `dbapi_connection.autocommit = False`.
2. **Distinction of Three Client-Side Caches (`https://docs.sqlalchemy.org/en/20/dialects/postgresql.html#module-sqlalchemy.dialects.postgresql.asyncpg`):**
   - **SQLAlchemy `asyncpg` dialect prepared-statement cache:** Disabled via `prepared_statement_cache_size=0`.
   - **`asyncpg` driver connection-level statement cache:** Disabled via `connect_args={"statement_cache_size": 0}`.
   - **`asyncpg` type / OID caches:** A separate per-connection cache for PostgreSQL type OIDs/codecs; disabling prepared-statement caches does **not** clear type/OID caches (stale type/OID caches require physical connection invalidation).
3. **Failure & Invalidation Path:** If any reset step fails, call `connection_record.invalidate()` inside the pool listener (and `await conn.invalidate()` on `AsyncConnection` at the application/session layer for unrecoverable driver errors), discarding and closing the physical `asyncpg.Connection` so it **is never returned to the available pool** (`https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html`). *(Specification-level contract; zero runtime verification claimed).*

---

## 10. Technical Correction I: Governance & Finding Dispositions (FDC-08, FDC-09)

In [`docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md), finding dispositions are reconciled to prevent overstated claims:

### 10.1 Four-Part Aggregate Finding Breakdown
The official finding disposition across all 14 findings in the register is formally classified:
- **Original Findings Closed (Specification Level):** `8` findings (`ADV-31-01`, `ADV-31-02`, `ADV-31-04`, `ADV-31-05` (app spec), `ADV-31-06`, `ADV-31-07`, `ADV-31-09`, `ADV-31-10`).
- **Original Findings Deferred to Phase 4 DB Evolution:** `2` findings (`ADV-31-03`, `ADV-31-08`).
- **Second-Review Findings (Author Remediation Documented):** `4` findings (`REV11-01`, `REV11-02`, `REV11-03`, `REV11-04`). Classified as `AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED)`.
- **Runtime Verified Findings:** `0` findings.
- **Total Registered Findings:** `14` findings.

### 10.2 Nuanced Disposition of Finding `ADV-31-05`
- Application specification: **`CLOSED`** (RFC 8785 canonicalization, 13-field contract, JWS compact envelope, ephemeral CAS nonces).
- Persistent database guarantees: **`DEFERRED TO PHASE 4`** (`public.interactive_approvals.nonce UNIQUE`).

### 10.3 Governance Gate Status
| Gate | Governance Gate Title | Status | Scope & Provenance Summary |
| :---: | :--- | :---: | :--- |
| **Gate 1** | Documentation Correction | `DOCUMENTATION CORRECTED` | All three Revision 1.2 deliverables synchronized on disk (incl. `G3-01`..`G3-10` and `G3R-01`..`G3R-09` correction passes). |
| **Gate 2** | Technical Specification Review | `INTERNAL SELF-REVIEW COMPLETED` | **INTERNAL TECHNICAL SPECIFICATION REVIEW — COMPLETED (INTERNAL SELF-REVIEW BY ARCHITECTURE AUTHORS; INDEPENDENT EXTERNAL TECHNICAL REVIEW NOT EVIDENCED)**. |
| **Gate 3** | Independent Adversarial Review | `CONDITIONALLY ACCEPTED (G3 & G3R CORRECTIONS DOCUMENTED — INDEPENDENT RE-REVIEW PENDING)` | Preserved original Gate 3 report (`PHASE_3_1_REV_1_2_GATE_3_INDEPENDENT_ADVERSARIAL_REVIEW.md`, unchanged) and Gate 3 re-review report (`PHASE_3_1_REV_1_2_GATE_3_RE_REVIEW_REPORT.md`, unchanged). Author corrections for `G3-01`–`G3-10` and `G3R-01`–`G3R-09` are documented, **not yet independently re-reviewed**. Gate 3 has NOT been marked `ACCEPTED`. |
| **Gate 4** | Operator Milestone Sign-Off | `PENDING OPERATOR SIGN-OFF` | Preserved blank and unexecuted; requires deliberate operator action. |
| **Gate 5** | Implementation Authorization | `STRICTLY UNAUTHORIZED / GATED` | Phase 3.2 runtime code edits, Phase 4 schema evolution, and Stage 5 live test harness remain blocked. |

### 10.4 Gate 3 Findings Closure Addendum (`G3-01` through `G3-10`)
Following Gate 3 (`CONDITIONALLY ACCEPTED — CORRECTIONS REQUIRED`), author corrections for all 10 Gate 3 findings were incorporated into Revision 1.2 under explicit scoped authorization while preserving the original Gate 3 report unchanged:
- **`G3-01` (High):** Standardized `risk_tier` and `schema_version` as allowlisted `String` fields across Design Spec §§10.1, 10.2.1, 17.1 (`HIGH_RISK_MUTATING`) and Rec. Report §2.2 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-02` (High):** Specified `ApprovalResumeRequest` (`approval_payload_json` + `approval_token`) transport and digest linkage across Design Spec §§10.4, 17.1, 18 and Rec. Report §2.1 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-03` (High):** Mandated PureEdDSA `Ed25519` (RFC 8032) directly over domain-separated canonical bytes (removing SHA-256 pre-hash ambiguity) and added `alg` + `VERIFY_ONLY` + validity epochs to Trusted Signer Keyring across Design Spec §10.2.3 and Rec. Report §3.1 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-04` (High):** Fixed `ProviderDeploymentRecord` `utcnow()` naive datetime bug, added all 5 operational stream region sets, enforced `zero_retention_verified` and `foreign_admin_access_prohibited` inside `is_valid_and_verified()`, and added `Ed25519` registry signature verification across Design Spec §12.4 and Rec. Report §7.2 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-05` (Medium):** Defined `ApprovalSigningKeyring` (`ACTIVE` / `VERIFY_ONLY` / `REVOKED` + `alg: "HS256"` + validity epochs) across Design Spec §10.4 and Rec. Report §2.1 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-06` (Medium):** Added `QUEUED`/`RESUMING` to Table 4.1 (`CANCELLING`), eliminated undefined `FAILED_CONTAINMENT_TERMINATION` enum state (mapped as `error_detail.reason_code` on `FAILED`/`CANCELLED_WITH_UNCERTAIN_EFFECTS`), wired `PROPAGATED` and `RECONCILIATION_REQUIRED`, added `IN_PROGRESS` to `TaskStatusResponse`, and defined post-terminal side-effect reconciliation in Design Spec §§4.1, 4.2, 5.2, 5.3, 6.1, 8.2 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-07` (Medium):** Mandated dual-control unconditionally for `HIGH_RISK_MUTATING` + signed flag for `LOW_RISK_LOCAL`, and bound `sec_ctx: SecurityContext` and `task_id` on `ExecutionContext` and `IAgentRuntimeEngine` across Design Spec §§10.2.4, 18 and Rec. Report §3.2 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-08` (Medium):** Applied supervisor-owned cgroups v2 to Linux Profiles 1–3, qualified `runsc` non-delegation runtime test requirement, and added Windows `IsProcessInJob` pre-flight check + local-only query limitation in Design Spec §§6.1, 8.2, 8.3 and Rec. Report §§5–6 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-09` (Medium):** Mandated immutable read-only supervisor staging directories (`chmod a-w`/ACL) and isolated per-tool virtualenvs (`python -I`) across Design Spec §10.2.3 and Rec. Report §3.1 — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.
- **`G3-10` (Medium):** Placed full verified 21-file inventory in Design Spec §3.1, added Matrix §3B, updated Matrix §4 from `VERIFIED` to `ARCHITECTURALLY SPECIFIED (NOT RUNTIME VERIFIED — PENDING GATE 3/5)`, and qualified `ADV` statuses overlapping `REV11`/`G3` edits — `DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)`.

### 10.5 Gate 3 Re-Review Residual Defects Addendum (`G3R-01` through `G3R-09`)
Following the Gate 3 independent re-review (`PHASE_3_1_REV_1_2_GATE_3_RE_REVIEW_REPORT.md`, `CONDITIONALLY ACCEPTED — CORRECTIONS REQUIRED`), author corrections for all 9 residual defects were incorporated into Revision 1.2 while preserving both independent review reports unchanged:
- **`G3R-01` (Critical):** Aligned PostgreSQL GUC (`app.tenant_id` for Alembic tables vs `agentops.authenticated_tenant` for SQL Rev 1.10), roles (`agentops_runtime`, `agentops_db_owner`, `agentops_migrator`), removed `::uuid` cast, and distinguished current sync `psycopg` from Phase 3.2 `asyncpg` target across Design Spec §§3.1, 9, 9.1, 17.1 and Rec. Report §§8.1, 9 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.
- **`G3R-02` (Critical):** Added `ingress_egress_regions` (Stream 1), `has_subprocessors` gating, `revocation_check_url`, `ConfigDict(frozen=True, extra="forbid")`, `len(stream_set) >= 1` non-empty check, removed caller-supplied `signature_verified`, defined JCS rules for `Set`/`datetime`, added `DataResidencyPolicy` schema, and aligned stream numbering across Design Spec §§12.2, 12.4, 12.5 and Rec. Report §7.2 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.
- **`G3R-03` (High):** Added `AWAITING_APPROVAL` precondition, `nonce` binding before Op 6 CAS, `schema_version == "v1.2"`, `risk_tier` invariance, `approval_digest = sanitized_params_hash` clarification, and `tool_version` SemVer-only in `String(32)` / dual-digest in `metadata` JSONB across Design Spec §§10.4, 10.5, 17.1, 18 and Rec. Report §2.1 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.
- **`G3R-04` (High):** Split `ToolManifest` step (d) into whole-artifact + per-file verification, added `tool_name`/`tool_semver`/`interface_schema_digest`/`valid_from_epoch` checks, and specified unpadded base64url + UTC ms epoch conventions in Design Spec §10.2.3 and Rec. Report §3.1 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.
- **`G3R-05` (High):** Added `sec_ctx.principal_id == approval_payload.principal_id` and `approvals:approve` RBAC checks, changed `SecurityContext.roles`/`permissions` to `frozenset[str]`, added `AgentIdentity` mapping, and documented per-method RBAC permissions in Design Spec §§6.1, 10.2.4, 10.4, 18 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.
- **`G3R-06` (Medium):** Fixed Scenario 6 to `TERMINATED_BY_WATCHDOG`/`RECONCILED`, added `CancellationState.RECONCILED` to §4.2, §5.1, §5.2, §18, and routed D-state/containment leaks strictly to `ExecutionState.FAILED` in Design Spec §§4.2, 5.1, 5.2, 6.1, 8.2, 18 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.
- **`G3R-07` (Medium):** Added per-attempt cgroup path (`/executions/{execution_id}/attempt-{invocation_id}`), `CLONE_INTO_CGROUP`/pipe-barrier pre-exec placement, and `agentops-supervisor` vs `65534:65534` UID separation in Design Spec §8.2 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.
- **`G3R-08` (Medium):** Added identity-separated staging ownership, `O_NOFOLLOW`/reparse rejection, exact-file-set equality check, and post-install wheel hash verification in Design Spec §10.2.3 and Rec. Report §3.1 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.
- **`G3R-09` (Medium):** Qualified §1 revision status and closure language across Design Spec §1, Matrix §§1, 3C, 5, and Rec. Report §§10.3, 10.5, 14 — `DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)`.

---

## 11. Technical Correction J: Hash Manifest & Evidence Rigor (FDC-10)

### 11.1 Verification Actions Actually Performed
- **Filesystem Existence & Inspection:** Verified via direct Python filesystem calls (`os.path.exists`, `open`, `read`).
- **Section-Level Review:** Verified Sections 8, 9, 10, and 12 of Design Spec Rev 1.2, Sections 2, 3, 4, 5 of Remediation Matrix Rev 1.2, and historical reports.
- **Automated Consistency Checks:** Python scripts validated field counts (13), operation counts (6), keyword alignment, and SHA-256 digests. Script drafting syntax adjustments during earlier runs are acknowledged as development formatting fixes; the final execution ran with exit code 0.
- **Cryptographic File Identity:** Hashes computed directly on final on-disk file bytes.
- **Independent Acceptance:** Classified as `NOT EVIDENCED`.
- **Runtime Verification:** Explicitly acknowledged as `ZERO RUNTIME VERIFICATION CLAIMED`.

### 11.2 Authoritative Document Hash Table Across Phase 3.1 Documentation

| Document Name | Relative Path | Byte Size | Line Count | SHA-256 Digest | Status |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **Authoritative Design Spec Rev 1.2** | [`docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md) | 104,327 | 1,132 | `71de5d42ff9149fec029bb78eb5f7109e03e22cf3c5d600e6e61b3d742bc5a48` | **RECONCILED ON DISK** |
| **Remediation Matrix Rev 1.2** | [`docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md) | 24,243 | 134 | `2b8cf4a62516a53540942cd48e9ada26b1d7e341f15606f77c588fc3744fe28e` | **RECONCILED ON DISK** |
| **Second Adversarial Review** | [`docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md) | 34,622 | 452 | `8abcab335b74b7b10613034feea2c663532223cabf1da626339ab14c5a8d19cf` | **RECONCILED (ADDENDUM)** |
| **Acceptance Integrity Report** | [`docs/PHASE_3_1_REV_1_2_ACCEPTANCE_INTEGRITY_CORRECTION_REPORT.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_REV_1_2_ACCEPTANCE_INTEGRITY_CORRECTION_REPORT.md) | 27,522 | 351 | `d593c35fcfea0b5159549b09253395a26e09e276323885b20a9e1433adc3e89b` | **SUPERSEDED (ADDENDUM)** |
| **Final Consistency Report** | [`docs/PHASE_3_1_REV_1_2_FINAL_TECHNICAL_CONSISTENCY_CORRECTION_REPORT.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_REV_1_2_FINAL_TECHNICAL_CONSISTENCY_CORRECTION_REPORT.md) | 28,202 | 374 | `2fa2408b6d0182d93ed0799a9ab5190c0cdcfa7a0d9005f7edb3c0b4c9b54078` | **SUPERSEDED (ADDENDUM)** |
| **Cross-Document Audit Record** | [`docs/PHASE_3_1_REV_1_2_FINAL_CROSS_DOCUMENT_CONSISTENCY_AND_ACCEPTANCE_EVIDENCE_AUDIT.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_REV_1_2_FINAL_CROSS_DOCUMENT_CONSISTENCY_AND_ACCEPTANCE_EVIDENCE_AUDIT.md) | 32,948 | 316 | `c4e5e1167424a698fefa7351dcca79c746081c546785df12bdf9dee371d2eb99` | **HISTORICAL AUDIT (ADDENDUM)**|
| **Final Reconciliation Report** | [`docs/PHASE_3_1_REV_1_2_FINAL_RECONCILIATION_REPORT.md`](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_REV_1_2_FINAL_RECONCILIATION_REPORT.md) | *[Self-Detached]* | *[Self-Detached]* | *[Computed post-write]* | **AUTHORITATIVE RECONCILIATION**|

*(Post-write self-hash procedure: Because a SHA-256 digest of a file cannot be embedded inside that same file without circularity, `PHASE_3_1_REV_1_2_FINAL_RECONCILIATION_REPORT.md` is finalized on disk first, its SHA-256 is then computed directly from final on-disk bytes, written into the detached `.sha256` file, and verified independently against the destination copy in the artifact directory.)*

---

## 12. Frozen Baseline Verification Record

- **Architecture Baseline:** `V3.4.10 — FROZEN`.
- **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`.
- **Alembic Head:** `881bcb83d7fa (4 migrations preserved, unexecuted)`.
- **Stage 5 Live Test Harness:** `PORT 54329 — STANDING HOLD (ZERO CONNECTIONS MADE)`.
- **Phase 3.2 Runtime Implementation:** `STRICTLY UNAUTHORIZED / BLOCKED`.
- **Phase 4 Database Schema Evolution:** `STRICTLY DEFERRED`.
- **Git Operations:** `ZERO GIT COMMANDS EXECUTED`.

---

## 13. Explicit Operator Decision Requirements

Prior to executing milestone sign-off, the Platform Operator must formally resolve the following four criteria:
1. **Acceptance of Architectural Bounding:** Acknowledge that durable multi-node replay protection (`ADV-31-05`), distributed task claiming (`ADV-31-03`), and multi-worker idempotency (`ADV-31-08`) are strictly deferred to Phase 4 database evolution.
2. **Acceptance of Documentation-Only Status:** Acknowledge that all controls across Phase 3.1 Revision 1.2 are `ARCHITECTURALLY SPECIFIED` or `DOCUMENTATION CORRECTED`, and that zero runtime testing has been conducted under this offline review.
3. **Resolution of Gate 3 Provenance:** Formally determine whether internal adversarial reviews satisfy organizational governance or whether an external third-party cryptographic attestation is required prior to Phase 3.2 code modifications.
4. **Enforcement of the Implementation Boundary:** Confirm that executing milestone acceptance for Phase 3.1 architecture **DOES NOT authorize Phase 3.2 implementation or Stage 5 test harness activation**.

---

## 14. Final Acceptance Record and Governance Statement

```markdown
========================================================================================
            AGENTOPS PHASE 3.1 REVISION 1.2 — FINAL ACCEPTANCE RECORD
========================================================================================

FINAL EVALUATION VERDICT:
  [X] DOCUMENTATION CORRECTIONS DOCUMENTED (G3-01 TO G3-10 & G3R-01 TO G3R-09) — PENDING INDEPENDENT GATE 3 RE-REVIEW & OPERATOR SIGN-OFF
  [ ] CONDITIONALLY ACCEPTED — SPECIFIC DOCUMENTATION DEFECTS REMAIN
  [ ] ACCEPTED (INDEPENDENTLY REVIEWED) — NOT REACHED

GOVERNANCE GATING STATEMENT:
  ALL THREE REVISION 1.2 DELIVERABLES UPDATED FOR G3-01 TO G3-10 AND G3R-01 TO G3R-09 ON DISK.
  ORIGINAL GATE 3 REPORT AND GATE 3 RE-REVIEW REPORT PRESERVED UNCHANGED AS INDEPENDENT REVIEW EVIDENCE.
  GATE 1 DOCUMENTATION CORRECTED; GATE 2 INTERNAL SELF-REVIEW (NOT INDEPENDENT);
  GATE 3 CONDITIONALLY ACCEPTED — INDEPENDENT RE-REVIEW PENDING (NOT ACCEPTED);
  GATE 4 PENDING OPERATOR SIGN-OFF (BLANK); ZERO RUNTIME VERIFICATION CLAIMED.
  PHASE 3.2 RUNTIME IMPLEMENTATION REMAINS STRICTLY UNAUTHORIZED.
  PHASE 4 SCHEMA EVOLUTION REMAINS STRICTLY UNAUTHORIZED / DEFERRED.
  STAGE 5 TEST HARNESS (PORT 54329) REMAINS ON STANDING HOLD.

OPERATOR ACCEPTANCE SIGN-OFF BLOCK:
  Phase 3.1 Architecture Acceptance:   [✓] APPROVED — SPECIFICATION LEVEL ONLY
  Operator Decision:                   ACCEPT — PHASE 3.1 REVISION 1.2
                                       SPECIFICATION BASELINE
  Operator Decision Timestamp:         2026-11-26T00:36:22Z (UTC)
  Authorizing Operator Signature:      Platform Operator — explicit conversation
                                       instruction confirmed 2026-11-26T00:36:22Z
  Gate 3 Final Verdict:                ACCEPTED AT SPECIFICATION LEVEL
  Runtime Verification at Sign-Off:    0 RUNTIME VERIFIED
  Explicit Authorization Granted:      NONE — Phase 3.2 / Phase 4 / Stage 5
                                       remain STRICTLY UNAUTHORIZED

SUBSEQUENT IMPLEMENTATION GATE:
  Phase 3.2 Runtime Implementation:    STRICTLY UNAUTHORIZED / GATED
  Stage 5 Test Harness (Port 54329):   STANDING HOLD / UNAUTHORIZED
========================================================================================
```

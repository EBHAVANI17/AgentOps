# AgentOps Phase 3.1 — Independent Adversarial Architecture Review

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> - **Architecture Baseline:** `V3.4.10 — FROZEN`
> - **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`
> - **Alembic Head:** `881bcb83d7fa (4 migrations preserved, unexecuted)`
> - **Phase 3.0 Status:** Formally closed for administrative baseline purposes. Documented technical limitations (shallow immutability, server-side log redaction requirement, absence of general-purpose persistence) remain active constraints.
> - **Stage 5 Live PostgreSQL Test Harness:** `STRICTLY UNAUTHORIZED — STANDING HOLD`.
> - **Phase 4 Database Schema Evolution:** `STRICTLY UNAUTHORIZED / DEFERRED`.
> - **Phase 3.2 Runtime Implementation:** `STRICTLY UNAUTHORIZED / BLOCKED`.
> - **Governance Compliance:** Offline independent design audit only. Zero Docker operations, zero PostgreSQL connections, zero SQL executions, zero migrations, zero credentials accessed, zero source/test modifications, and **zero Git commands** executed.

---

## 1. Executive Verdict

```
================================================================================
FINAL VERDICT: CONDITIONALLY ACCEPTED — CORRECTIONS REQUIRED
================================================================================
```

The Phase 3.1 specification ([PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN.md), 61,107 bytes, 1,011 lines, SHA-256: `32ac6a2e19e0691fd78ec18f37031779e71ba33d2a19f17e7021d7c7336e739d`) is an ambitious, detailed, and structured architecture document. It correctly defines the Three-Tier Model, respects the frozen baselines, establishes comprehensive Python protocol interfaces, and accurately acknowledges that SQL Contract Revision 1.10 lacks durable task entities, multi-turn checkpointing, and general-purpose idempotency.

However, an independent adversarial review of the design reveals **3 Critical findings, 3 High findings, 3 Medium findings, and 1 Low finding**. These defects undermine execution safety, distributed reliability, tenant data sovereignty, and security isolation:

1. **Incomplete State Machine & Ambiguous Side Effects:** The 9-state machine lacks explicit representations for queued tasks, in-flight cancellation cleanup (`CANCELLING`), and uncertain external side effects (`UNKNOWN_SIDE_EFFECT`). Treating external timeouts as generic `FAILED` risks dangerous duplicate executions by automated retry callers.
2. **Subprocess Isolation Falsely Characterized as a Security Sandbox:** Bare OS subprocesses (`asyncio.create_subprocess_exec`) do not constitute a secure sandbox. On Windows, POSIX `nobody` does not exist; on Linux, an unprivileged subprocess without namespaces, seccomp-bpf, and cgroups can probe localhost, access cloud metadata endpoints (`169.254.169.254`), and exhaust system resources.
3. **In-Memory CAS & Local Locks Ineffective in Distributed Systems:** Version-epoch CAS using in-memory `asyncio.Lock` provides zero safety across multi-worker processes or containers. In the absence of database task locking (deferred to Phase 4), concurrent workers can race, duplicate tool executions, and corrupt execution state.
4. **Data Sovereignty Violation in Model Fallback:** Unconstrained fallback from Sarvam to US-hosted OpenAI/Anthropic violates Indian data residency and compliance regulations (RBI, DPDP) for sovereign enterprise tenants.
5. **Non-Standard Canonicalization & Volatile Nonce Storage:** Relying on undefined `canonical_json` creates signature verification failures across languages, and storing approval nonces in memory causes all pending approvals to be lost on worker restart.
6. **Fragile Regex-Only Log Redaction:** Regex scanning of unstructured log lines fails against base64-encoded secrets, novel parameter keys, multi-line credentials, and conversational prompt text.

**Authorization Recommendation:**  
**Phase 3.2 source implementation is STRICTLY UNAUTHORIZED.** Implementation must remain blocked until a corrected specification (Revision 1.1) formally resolves the critical and high findings.

---

## 2. Review Methodology

This review was conducted through an adversarial, zero-trust engineering audit evaluating the Phase 3.1 specification against:
- **Distributed Systems Correctness:** Failure modes under network partitions, concurrent execution races, worker crashes, and split-brain scenarios.
- **Enterprise Security & Isolation:** Multi-tenant boundaries, confused-deputy attack vectors, privilege escalation, and sandbox breakout vulnerabilities.
- **Data Governance & Regulatory Compliance:** Data residency, sovereign AI mandates, and sensitive data leakage in diagnostic telemetry.
- **Forensic Contract Compatibility:** Direct mathematical and relational comparison against the frozen SQL Contract Revision 1.10.
- **Operational Verification:** Forensic verification of file baselines, command-line execution histories, and documentation integrity without executing application code or tests.

---

## 3. Evidence Inventory and Integrity Reconciliation

### 3.1 Complete 17-File Forensic Inventory
A comprehensive read-only SHA-256 hash audit was conducted across all core codebase files, baseline test harnesses, Phase 3.0 deliverables, historical design documents, and the new Phase 3.1 specification:

| # | File Path | Status | Size (bytes) | Lines | Verified SHA-256 Digest |
| :-: | :--- | :---: | :-: | :-: | :--- |
| 1 | `tests/run_test_harness.py` | **FROZEN** | 143,280 | 2,917 | `05597103dcafdd370d0be06bc1fb7d4468c81f23b945670465cc9daf2859f404` |
| 2 | `tests/docker-compose.test.yml` | **FROZEN** | 4,446 | 115 | `38b5095f34cf8ba7d782707b1856cf2e8ffff6d893b1527e35f5b3e11775db30` |
| 3 | `tests/db/bootstrap_test_db.py` | **FROZEN** | 26,618 | 568 | `947351e7aabc1ebf001e1df660434ad8033ae3324aa99c50133e97832e29a7ad` |
| 4 | `app/agents/runtime.py` | **FROZEN (0B)** | 0 | 0 | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| 5 | `app/security/jwt.py` | **FROZEN** | 12,482 | 343 | `45c31369e709698bdf3486b4fd76dcdef05fecba63eb54a63179fb6ab09fae5f` |
| 6 | `app/tools/schemas.py` | **PHASE 3.0** | 5,514 | 168 | `ef9e695592bfb905b781dcf07be2d8ecc433437322061ea1bbebb538d26cd8eb` |
| 7 | `app/main.py` | **PHASE 3.0** | 8,100 | 237 | `49895516c7c27684c47571d5603a00eac5afededcc9497640219a6dadc4ab7c1` |
| 8 | `tests/unit/test_phase3_schemas_and_rfc7807.py` | **PHASE 3.0** | 15,925 | 409 | `5dde665c33d8508942b0a775be486ebb8c2860a941e2d2f5591978e72e407814` |
| 9 | `docs/PHASE_3_0_IMPLEMENTATION_AND_VALIDATION_REPORT.md` | **PHASE 3.0** | 14,837 | 217 | `184162f68d0ee8a3c9c15447fcf048c02442d3d06759d9feea7af0547ee3fd03` |
| 10 | `docs/PHASE_3_0_FINAL_INTEGRITY_AUDIT.md` | **PHASE 3.0** | 20,006 | 248 | `b5a6a7166807b136dc20856a2b1a181897a14d662b06db309e3ee169752190a4` |
| 11 | `docs/PHASE_3_PRODUCT_GAP_ASSESSMENT_AND_IMPLEMENTATION_ROADMAP.md` | **HISTORICAL** | 20,168 | 290 | `689f5b7a05830b3b5f27e03c46a9cba1ad180abd0ddfe4754ebe6e6bbf9bb066` |
| 12 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1.md` | **HISTORICAL** | 31,113 | 353 | `16efd80f2bca5c017b4279330471ca4309ac2fa518733153c1da62d78a0e336f` |
| 13 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_1.md` | **HISTORICAL** | 37,383 | 400 | `44a160538d475cac718f9d7635a17ffd12f7bff3b2fc97ec57696002e0ceee1a` |
| 14 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_2.md` | **HISTORICAL** | 31,287 | 331 | `d5c3869e2082328410a0d4329db80c14dc27866c6fa4d14189a08dd5d5042805` |
| 15 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_3.md` | **HISTORICAL** | 34,752 | 365 | `c5c90211fba339d420e3279f0c00713c140ff22547aeedfeb7b0134411670170` |
| 16 | `docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_4.md` | **HISTORICAL** | 21,330 | 333 | `bbcc9c1afaa40900daf6b02a739027d8327fdc922f9d7a2190647b88d1f15e4c` |
| 17 | `docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN.md` | **TARGET SPEC** | 61,107 | 1,011 | `32ac6a2e19e0691fd78ec18f37031779e71ba33d2a19f17e7021d7c7336e739d` |

### 3.2 Reconciliation of the 10-vs-11 Protected-File Inventory Discrepancy
The previous audit logs referenced two different baseline counts:
- **The 11-File Inventory:** In `docs/PHASE_3_0_FINAL_INTEGRITY_AUDIT.md` (lines 56–66), the 11-file inventory was composed of the **5 frozen codebase files** (Files 1–5 in table above) plus the **6 historical Phase 3 analytical documents** (Files 11–16).
- **The 10-File Operational Inventory:** In the Phase 3.1 completion report, the 10-file operational table tracked the **5 frozen codebase files** (Files 1–5) plus the **5 newly authorized Phase 3.0 files** (Files 6–10), while omitting the historical design documents.
- **Reconciliation Determination:** There was zero data loss, zero file omission, and zero baseline tampering. All 17 files are present, physically verified on disk, and match their historical SHA-256 digests exactly.

### 3.3 Explanation of Command Failures (Exit Code 1)
During preceding steps, four terminal commands exited with code 1. A forensic analysis confirms that all four were benign, non-destructive CLI syntax or shell environment artifacts:
1. `SyntaxError: unterminated string literal (detected at line 11)`: Occurred when `python -c` was executed via PowerShell. PowerShell automatically stripped unescaped double quotes inside Python f-strings, resulting in malformed Python source code.
2. `SyntaxError: unterminated string literal (detected at line 1)`: Same PowerShell inner double-quote stripping collision during an inline JSON parsing attempt.
3. `FileNotFoundError: [WinError 3] The system cannot find the path specified: 'docs'`: Occurred because the command executed in working directory `C:\Users\Bhavani\Agent Op` rather than the child repository directory `C:\Users\Bhavani\Agent Op\agentops-platform`.
4. `SyntaxError: unterminated string literal (detected at line 26)`: Occurred during inline hash checking when nested quotes inside `f'[{ "PASS" ... }]'` collided with PowerShell command-line argument delimiters.
In every instance, the underlying disk files were untouched, and corrected commands (executing via dedicated Python scripts in `scratch/`) succeeded with exit code 0.

---

## 4. State-Machine Audit

The Phase 3.1 specification proposes a 9-state finite state machine (`SUBMITTED`, `VALIDATING`, `PLANNING`, `EXECUTING_TOOL`, `AWAITING_APPROVAL`, `RESUMING`, `COMPLETED`, `FAILED`, `CANCELLED`). An adversarial analysis reveals four major architectural deficiencies:

```mermaid
stateDiagram-v2
    [*] --> SUBMITTED
    SUBMITTED --> QUEUED : DEFECT: Missing Queued State
    QUEUED --> VALIDATING : Worker Claim
    VALIDATING --> PLANNING
    
    PLANNING --> EXECUTING_TOOL : Risk <= SAFE_WRITE
    PLANNING --> AWAITING_APPROVAL : Risk >= SENSITIVE
    PLANNING --> COMPLETED : Final Answer
    
    EXECUTING_TOOL --> UNKNOWN_SIDE_EFFECT : DEFECT: Missing Timeout / Disconnect State
    EXECUTING_TOOL --> CANCELLING : DEFECT: Missing In-Flight Cancel State
    CANCELLING --> CANCELLED : Process Group Killed
    
    AWAITING_APPROVAL --> RESUMING : Valid Token
    AWAITING_APPROVAL --> EXPIRED : DEFECT: Collapsed into Generic FAILED
    
    RESUMING --> EXECUTING_TOOL
```

### 4.1 Missing Queued / Dispatched State
In enterprise execution environments, tasks submitted via an HTTP gateway do not immediately transition from `SUBMITTED` $\to$ `VALIDATING` $\to$ `PLANNING`. When worker pools are saturated, tasks must sit in a durable queue. Without an explicit `QUEUED` state, a task accepted by the gateway has no way to represent queue residency, lease acquisition, worker assignment, or queue-time SLA expiration.

### 4.2 Ambiguity of Uncertain External Side Effects (`UNKNOWN_SIDE_EFFECT`)
When a tool invocation represents an external mutation (e.g. initiating a bank wire, creating a cloud VM, or sending an external email) and the tool subprocess times out or encounters a socket disconnect, the system enters an ambiguous state. The remote API may have succeeded, partially succeeded, or failed.
- **Specification Defect:** Section 8.4 mentions `UNKNOWN_EXTERNAL_EFFECT` in prose, but the state machine forces the task into terminal `FAILED`.
- **Adversarial Hazard:** Downstream client systems, SDKs, and automated workflows interpret `FAILED` as meaning the operation was aborted without side effects. If the caller automatically retries the task, it issues a duplicate external request, leading to double-billing, duplicate transactions, or corrupted external state.

### 4.3 Missing Transitional `CANCELLING` State
When a client requests cancellation while an external tool is actively running in a subprocess, Section 11.1 specifies:
1. State transitions to `CANCELLED`.
2. A `SIGTERM` is sent to the process group.
3. A 5-second grace period is waited.
4. If still running, `SIGKILL` is sent.
- **Specification Defect:** Transitioning to `CANCELLED` *before* the subprocess has actually exited creates a critical race condition. A client receiving `TaskStatus: CANCELLED` assumes all execution has ceased and immediately begins a cleanup or retry task. However, the original subprocess is still executing and mutating external resources for up to 5 seconds!
- **Required Architecture:** The state machine must transition to an intermediate `CANCELLING` state. The task may only transition to terminal `CANCELLED` once the OS process group has completely terminated and file handles are closed.

### 4.4 Collapsing Approval Rejection, Expiry, and Revocation into Generic `FAILED`
The specification transitions `AWAITING_APPROVAL` to `FAILED` regardless of whether the operator actively rejected the action, the 24-hour TTL expired, or an administrator revoked the permission. These are fundamentally distinct governance events requiring separate compliance handling:
- `APPROVAL_REJECTED` (Active human decision to deny).
- `APPROVAL_EXPIRED` (Timeout without operator response).
- `APPROVAL_REVOKED` (Administrative override of a pending request).

---

## 5. Distributed Execution and Concurrency Audit

### 5.1 The In-Memory CAS Fallacy
Section 4.4 and Section 6.1 propose an optimistic concurrency control mechanism utilizing `state_version: int` and an in-process `asyncio.Lock` per `execution_id`.
- **Adversarial Assessment:** This model works **only** within a single Python event loop in a single process. In any multi-worker deployment (e.g., Celery workers, multiple Uvicorn worker processes, or Kubernetes replicas), `asyncio.Lock` provides **zero** protection across process boundaries.
- **Underlying Database Gap:** Under SQL Contract Revision 1.10, there is no `public.tasks` table. Therefore, atomic database CAS (`UPDATE tasks SET state = :new, state_version = state_version + 1 WHERE id = :id AND state_version = :expected`) is physically impossible.
- **Failure Mode:** If two workers receive a task or an approval resumption token simultaneously, both workers read `state_version = 1`, both acquire their local in-process `asyncio.Lock`, both transition to `EXECUTING_TOOL`, and both execute the tool in parallel, completely defeating concurrency safety.

### 5.2 External Side Effects vs. Database CAS
Database CAS can rollback database rows, but it **cannot rollback external tool execution**. If Worker A and Worker B both initiate tool execution due to a concurrency race, the external side effect is permanently duplicated regardless of which worker wins the subsequent CAS update.

---

## 6. Tenant Security and Isolation Audit

### 6.1 Connection-Pool Context Contamination
Section 7.1 proposes injecting tenant context into PostgreSQL using session-level GUCs (`SET LOCAL app.current_tenant_id = :tenant_id`).
- **Adversarial Hazard:** In connection-pooled architectures (e.g. PgBouncer in transaction pooling mode, or SQLAlchemy AsyncEngine connection pools), `SET LOCAL` is only scoped to an explicit transaction block.
- **Exploit Scenario:** If application code executes a query outside a transaction block, or if an unhandled exception terminates a request before the transaction commits or rolls back, the connection may be returned to the pool with `app.current_tenant_id` still set to Tenant A. When Tenant B checks out that connection, it inherits Tenant A's tenant context, allowing Tenant B to read or modify Tenant A's private data.

### 6.2 Confused-Deputy Vulnerability in Principal Permissions
Section 7.2 states that an agent can only execute a tool if:
$$\text{Authorized}(T) \iff (T \in \text{Permitted}_{\text{agent}}) \land (T \in \text{Permitted}_{\text{principal}})$$
- **Adversarial Defect:** While mathematically sound, `app/security/jwt.py` only extracts `sub`, `tenant_id`, and `roles`. It does **not** contain fine-grained tool entitlements. Without a formal, cryptographically signed permission claim or an authenticated RBAC lookup service, the runtime cannot evaluate $T \in \text{Permitted}_{\text{principal}}$ and will either fail open (allowing unprivileged principals to execute admin tools) or fail closed (breaking all tool execution).

---

## 7. Tool Sandbox Audit

### 7.1 Subprocess Execution is Not a Security Sandbox
Section 8.3 describes `asyncio.create_subprocess_exec` as a "Subprocess Sandbox (OS Isolation)" and diagrams "Run as unprivileged user (nobody / sandbox_user)".
- **Fatal Architectural Flaw:** A bare OS subprocess is **not a security sandbox**.
  1. **Platform Incompatibility:** On Windows developer and enterprise hosts, POSIX `nobody` does not exist. Spawning an unprivileged user requires Windows Logon Sessions, restricted tokens, and complex Win32 security APIs that are not implemented.
  2. **Filesystem Exposure:** Unless mounted in a restricted chroot or container mount namespace, an OS subprocess can read any file that the parent FastAPI/Celery process can read, including source code, configuration files, and temporary files.
  3. **Network Probing & Cloud Credential Theft:** Without a network namespace (`CLONE_NEWNET`), the subprocess has full access to the local network. A prompt injection attack can induce an agent tool to query the AWS/GCP/Azure instance metadata service (`http://169.254.169.254/latest/meta-data/`) to steal IAM host credentials, or probe internal database ports (such as PostgreSQL on 5432 or 54329).
  4. **Resource Exhaustion:** Without Linux cgroups, a tool process can allocate arbitrary RAM, causing the host OS Out-Of-Memory (OOM) killer to terminate the main AgentOps gateway process.
- **Required Re-classification:** Subprocess execution must be formally classified as an **Execution Isolation Boundary** (preventing memory corruption of the main runtime), **not a Security Isolation Boundary**. True security sandboxing requires containerized runners (gVisor, Bubblewrap, or Docker containers).

---

## 8. Approval Security Audit

### 8.1 Non-Standard Canonicalization Hazard
Section 9.2 defines:
$$\text{Digest} = \text{SHA-256}\Big(\text{tenant\_id} \,\|\, \text{execution\_id} \,\|\, \text{tool\_name} \,\|\, \text{canonical\_json}(\text{arguments}) \,\|\, \text{nonce}\Big)$$
- **Adversarial Defect:** The specification fails to define `canonical_json`. Standard Python `json.dumps()` has significant differences from browser JavaScript `JSON.stringify()` or Go/Rust JSON encoders in float serialization, trailing zeros, Unicode escape sequences (NFC vs NFD), and whitespace.
- **Failure Mode:** An approval request presented to a human operator via a web portal will generate a different JSON representation upon signing, causing `DIGEST_MISMATCH` and falsely rejecting legitimate administrative approvals.
- **Required Standard:** The specification must mandate **RFC 8785 (JSON Canonicalization Scheme - JCS)**.

### 8.2 Volatile In-Memory Nonce Storage
Section 9.2 stores the approval nonce in an ephemeral in-memory dictionary.
- **Failure Mode:** If an approval is pending (with a 24-hour TTL) and the worker process is restarted or deployed, all pending nonces are erased from memory. When the operator approves the request, the runtime rejects it as `NONCE_NOT_FOUND`, permanently stranding all suspended tasks.

---

## 9. Idempotency and Recovery Audit

### 9.1 Ephemeral Idempotency Ledger Loss
Section 10.1 specifies request deduplication using an in-memory `IdempotencyLedger`.
- **Adversarial Defect:** If a client submits a task and the worker crashes or restarts mid-execution, the idempotency ledger is completely wiped. When the client retries with the same `Idempotency-Key`, the system treats it as a brand-new submission and executes the entire workflow again.
- **Contract Boundary:** Because SQL Contract Revision 1.10 provides no durable idempotency table, the specification must explicitly warn that **Phase 3 idempotency is ephemeral and valid only for single-process test scenarios**.

---

## 10. Model Routing and Data Sovereignty Audit

### 10.1 Unconstrained Fallback Violates Data Sovereignty
Section 12.1 and Section 12.2 define multi-model routing with automated fallback from Sarvam to Anthropic or OpenAI.
- **Regulatory Compliance Risk:** Sarvam AI is an Indian sovereign AI platform hosted in Indian data centers. Many enterprise and government clients in India are legally bound by Reserve Bank of India (RBI) or Digital Personal Data Protection (DPDP) regulations requiring financial and citizen data to remain strictly within Indian borders.
- **Exploit Scenario:** During a transient network glitch or 503 error from Sarvam, the `MultiModelRouter` automatically sends the prompt (containing sensitive customer data) to OpenAI or Anthropic in the United States. This constitutes an immediate illegal cross-border data transfer, exposing the enterprise to severe regulatory fines and legal liability.
- **Required Correction:** The `MultiModelRouter` must enforce tenant-level **Data Residency Policies** that strictly restrict fallback targets to compliant, geographically bounded providers.

---

## 11. Observability and Audit Audit

### 11.1 Brittleness of Regex-Only Redaction
Section 13.2 relies on regex filters to scrub bearer tokens, API keys, and PII from log output.
- **Adversarial Vulnerability:** Regex-based sanitization is notoriously brittle. It fails when:
  1. Secrets are base64-encoded, hex-encoded, or URL-encoded.
  2. Parameters use unexpected key names (`user_auth_credential` instead of `password`).
  3. Tokens contain unusual characters or line breaks (such as PEM-formatted private keys).
  4. Sensitive data is embedded in natural language prompt text or model completions.
- **Required Architecture:** Regex filtering must be supplemented by **Structured Logging with Strict Field Allowlisting**. Only explicitly allowlisted fields may be logged, and all unstructured text fields must undergo semantic scrubbing.

---

## 12. SQL Revision 1.10 Compatibility Audit

Every persistence claim in the Phase 3.1 specification has been forensically verified against the frozen SQL Contract Revision 1.10:

| Capability Claimed | Spec Classification | Forensic Audit Determination | Evidence from Frozen SQL Contract Revision 1.10 |
| :--- | :--- | :---: | :--- |
| **Pre-Authorized Dispatch** | Supported by Current Contract | **VERIFIED** | `public.claim_approval_for_dispatch()` line 1978 enforces `approvals.status = 'approved'`. |
| **Single-Action Result Ingestion** | Supported by Current Contract | **VERIFIED** | `public.ingest_approval_result()` stores execution output for single approval. |
| **Digest Verification on Dispatch** | Supported by Current Contract | **VERIFIED** | Enforced by `TEST-CLM-11` in `tests/run_test_harness.py`. |
| **Multi-Turn ReAct Loop** | Application-Level Only | **VERIFIED** | SQL tables enforce 1:1:1 invariant (`uq_approval_execution`). Cannot store turns in DB. |
| **Subprocess Tool Sandboxing** | Application-Level Only | **VERIFIED** | Pure OS process execution; zero database dependencies. |
| **Model Provider Routing** | Application-Level Only | **VERIFIED** | Pure application-level routing logic. |
| **Durable Task Entity** | Unsupported — Phase 4 | **VERIFIED** | Revision 1.10 contains zero `public.tasks` table. Correctly deferred. |
| **Durable Task Checkpoints** | Unsupported — Phase 4 | **VERIFIED** | `approval_outbox` is immutable single-action snapshot. Correctly deferred. |
| **Durable Idempotency Ledger** | Unsupported — Phase 4 | **VERIFIED** | Revision 1.10 contains zero general-purpose task idempotency tables. Correctly deferred. |
| **Interactive Approval Suspension**| Unsupported — Phase 4 | **VERIFIED WITH CORRECTION** | Spec Section 3 incorrectly suggested queuing interactive approvals to `approval_outbox`. This must be corrected; unapproved items are rejected by `claim_approval_for_dispatch()`. |

---

## 13. Critical, High, Medium, and Low Findings

The following formal findings catalog must be resolved in Revision 1.1:

```mermaid
pie title Findings by Severity
    "CRITICAL" : 3
    "HIGH" : 3
    "MEDIUM" : 3
    "LOW" : 1
```

### FINDING-ADV-31-01 (CRITICAL) — Incomplete FSM and Ambiguity of Uncertain External Side Effects
- **Severity:** CRITICAL
- **Document Section:** 4.1, 4.2, 8.4
- **Technical Issue:** FSM lacks `QUEUED`, `CANCELLING`, and `UNKNOWN_SIDE_EFFECT` states. It collapses all external timeouts and network disconnects into generic `FAILED`.
- **Exploit / Failure Scenario:** A financial tool times out on network drop after debiting an account. Runtime marks task `FAILED`. Automated caller retries task, causing duplicate debit.
- **Evidence:** Section 4.1 lists only 9 states. Section 4.2 transitions `EXECUTING_TOOL` $\to$ `FAILED` on `TOOL_TIMEOUT`.
- **Required Correction:** Add `QUEUED`, `CANCELLING`, and `UNKNOWN_SIDE_EFFECT` states. Forbid automated retries on `UNKNOWN_SIDE_EFFECT`.
- **Blocks Phase 3.2:** **YES**.

### FINDING-ADV-31-02 (CRITICAL) — Bare Subprocess Execution Falsely Characterized as a Security Sandbox
- **Severity:** CRITICAL
- **Document Section:** 8.3
- **Technical Issue:** Proposes bare OS subprocesses as an "OS Isolation Sandbox" and references running as `nobody`. POSIX `nobody` is invalid on Windows; bare subprocesses lack namespace, network, and cgroup isolation.
- **Exploit / Failure Scenario:** Malicious prompt injection executes tool code that queries cloud metadata (`169.254.169.254`), exfiltrating cloud IAM host credentials, or scans local database ports.
- **Evidence:** Section 8.3 diagram states "Run as unprivileged user (nobody / sandbox_user)" and relies on `asyncio.create_subprocess_exec`.
- **Required Correction:** Reclassify subprocess execution as an **Execution Isolation Boundary**. Mandate containerized / namespace-isolated sandboxes for production environments.
- **Blocks Phase 3.2:** **YES**.

### FINDING-ADV-31-03 (CRITICAL) — In-Memory CAS and Local Locks Ineffective in Distributed Architectures
- **Severity:** CRITICAL
- **Document Section:** 4.4, 6.1
- **Technical Issue:** Proposes `asyncio.Lock` and `state_version` CAS in application memory. Provides zero protection across multi-worker processes or containers.
- **Exploit / Failure Scenario:** Two Celery worker processes pick up the same execution or approval resumption. Both acquire their local lock, enter `EXECUTING_TOOL`, and duplicate external side effects.
- **Evidence:** Section 4.4 relies on `asyncio.Lock` per `execution_id`. No database row-level locking exists under Revision 1.10.
- **Required Correction:** Formally bound Phase 3 application testing to single-process ephemeral execution, and explicitly document distributed locking (Redis/PostgreSQL) as a Phase 4 requirement.
- **Blocks Phase 3.2:** **YES**.

### FINDING-ADV-31-04 (HIGH) — Unconstrained Cross-Provider Fallback Violates Data Sovereignty
- **Severity:** HIGH
- **Document Section:** 12.1, 12.2
- **Technical Issue:** Automated fallback routes prompts from Indian-hosted Sarvam to US-hosted OpenAI/Anthropic without evaluating tenant data residency policies.
- **Exploit / Failure Scenario:** Regulated Indian banking data is automatically sent to US data centers during a Sarvam outage, violating RBI/DPDP data localization laws.
- **Evidence:** Section 12.2 defines fallback from Sarvam to OpenAI/Claude with zero data-residency policy guards.
- **Required Correction:** Introduce a tenant Data Residency Policy filter in the `MultiModelRouter` to restrict fallback to geographically compliant providers.
- **Blocks Phase 3.2:** **YES**.

### FINDING-ADV-31-05 (HIGH) — Undefined Canonicalization and Volatile Nonce Storage in Approval Binding
- **Severity:** HIGH
- **Document Section:** 9.2, 9.3
- **Technical Issue:** Formula uses `canonical_json` without defining an RFC standard. Single-use nonces are stored in ephemeral memory.
- **Exploit / Failure Scenario:** Formatting differences between Python and browser JS cause hash mismatches (`DIGEST_MISMATCH`), rejecting valid approvals. Worker restart erases all nonces, stranding all pending approvals.
- **Evidence:** Section 9.2 text does not define RFC 8785. Nonce storage is placed in an in-memory ledger.
- **Required Correction:** Explicitly mandate **RFC 8785 (JCS)** and require durable nonce persistence for production.
- **Blocks Phase 3.2:** **YES**.

### FINDING-ADV-31-06 (HIGH) — Inherent Brittleness of Regex-Only Sensitive Data Redaction
- **Severity:** HIGH
- **Document Section:** 13.2
- **Technical Issue:** Logging protection relies solely on regex pattern matching against raw log strings.
- **Exploit / Failure Scenario:** Base64-encoded tokens, novel parameter keys, or multi-line PEM certificates bypass regex filters and leak into server logs.
- **Evidence:** Section 13.2 relies on regex patterns for redaction.
- **Required Correction:** Supplement regex redaction with structured logging and strict allowlisted field serialization.
- **Blocks Phase 3.2:** **YES**.

### FINDING-ADV-31-07 (MEDIUM) — Inadequate Connection-Pool Isolation for PostgreSQL Session GUCs
- **Severity:** MEDIUM
- **Document Section:** 7.1, 15
- **Technical Issue:** `SET LOCAL app.current_tenant_id` can leak across pooled connections if queries run outside explicit transaction blocks.
- **Exploit / Failure Scenario:** An unhandled error returns a connection to the pool without reset, allowing a subsequent tenant to inherit the previous tenant's ID.
- **Evidence:** Section 7.1 specifies session GUC injection without mandating transaction wrapper isolation.
- **Required Correction:** Mandate that all database operations execute inside an explicit transaction context with connection pool reset hooks (`DISCARD ALL` or `RESET ALL`).
- **Blocks Phase 3.2:** **NO**.

### FINDING-ADV-31-08 (MEDIUM) — Ephemeral Idempotency Ledger Loss on Process Restart
- **Severity:** MEDIUM
- **Document Section:** 10.1, 19.1
- **Technical Issue:** In-memory request deduplication is lost on process restart or across worker replicas.
- **Exploit / Failure Scenario:** Client retries task after a worker crash; restarted worker treats it as a new task, repeating actions.
- **Evidence:** Section 10.1 and 19.1 document in-memory dictionary deduplication for Phase 3.
- **Required Correction:** Formally bound Phase 3 idempotency as ephemeral, single-process only, and defer durable deduplication to Phase 4.
- **Blocks Phase 3.2:** **NO**.

### FINDING-ADV-31-09 (MEDIUM) — Lack of Transitional `CANCELLING` State for Subprocess Cleanup
- **Severity:** MEDIUM
- **Document Section:** 4.1, 11.1
- **Technical Issue:** FSM transitions to `CANCELLED` before child subprocesses are confirmed terminated.
- **Exploit / Failure Scenario:** Client receives `CANCELLED` and starts a new task while the previous subprocess is still executing and mutating resources during its 5-second grace period.
- **Evidence:** Section 4.1 transitions directly to `CANCELLED` while Section 11.1 describes an asynchronous SIGTERM/SIGKILL sequence.
- **Required Correction:** Introduce a `CANCELLING` transitional state that holds until process termination is verified.
- **Blocks Phase 3.2:** **YES**.

### FINDING-ADV-31-10 (LOW) — Documentation Discrepancy in Baseline File Inventory
- **Severity:** LOW
- **Document Section:** Audit / Verification Reports
- **Technical Issue:** Previous audit logs alternated between referencing 10 and 11 protected baseline files.
- **Resolution / Evidence:** Reconciled in Section 3.2 of this report. All 17 files exist and match verified hashes.
- **Required Correction:** Standardize documentation on the full 17-file forensic inventory.
- **Blocks Phase 3.2:** **NO**.

---

## 14. Required Architectural Corrections for Revision 1.1

To achieve full approval, the Phase 3.1 specification must be updated to **Revision 1.1** incorporating the following mandatory changes:

1. **State Machine Expansion:**
   - Add `QUEUED` state between `SUBMITTED` and `VALIDATING`.
   - Add `CANCELLING` transitional state between `EXECUTING_TOOL` and `CANCELLED`.
   - Add `UNKNOWN_SIDE_EFFECT` state for tool timeouts and unverified disconnections.
   - Forbid automated retries on tasks ending in `UNKNOWN_SIDE_EFFECT`.
2. **Subprocess Realism & Sandbox Demarcation:**
   - Rename "Subprocess Sandbox (OS Isolation)" to "Subprocess Execution Runner (Process Boundary)".
   - Explicitly document that OS-level security isolation (gVisor/containers) is an enterprise deployment requirement, not provided by bare Python subprocesses.
3. **Concurrency Boundary Clarification:**
   - Clarify that Phase 3 application testing operates in a **single-process ephemeral execution mode**.
   - Explicitly state that multi-worker distributed locking is deferred to Phase 4 database evolution or a dedicated Redis lock service.
4. **Data Sovereignty Policy Integration:**
   - Add a `DataResidencyPolicy` schema to `MultiModelRouter`.
   - Forbid fallback from domestic/sovereign models (Sarvam) to international models (OpenAI/Anthropic) unless explicitly authorized by the tenant's policy configuration.
5. **Standardized Cryptographic Canonicalization:**
   - Mandate **RFC 8785 (JSON Canonicalization Scheme - JCS)** for canonical argument serialization prior to digest hashing.
   - Bind `principal_id` and `agent_id` into the approval digest.
6. **Structured Logging and Allowlisting:**
   - Specify that sensitive arguments must be redacted at the structured serialization layer prior to emission, using explicit allowlisted schema fields rather than relying solely on post-hoc regex filters.

---

## 15. Unresolved Architectural Decisions

The following trade-offs are documented for operator review:
1. **Containerized vs. Process Tool Sandboxing for Phase 3.4:** While bare subprocesses lack complete security isolation, spinning up Docker containers for every tool call introduces substantial latency and host Docker socket dependencies. *Recommendation:* Implement the subprocess runner for Phase 3.4 offline development, but design a strict interface allowing drop-in containerized sandboxes for production.
2. **Durable vs. Ephemeral Task Idempotency in Phase 3:** In-memory idempotency is lossy across restarts. *Recommendation:* Accept in-memory deduplication strictly for Phase 3 unit testing, with a clear contract disclaimer that production durability requires Phase 4 database evolution.

---

## 16. Final Acceptance Matrix

| Review Area | Spec Status | Adversarial Review Determination | Revision 1.1 Requirement |
| :--- | :---: | :---: | :--- |
| **Three-Tier Architecture** | Section 1 | **ACCEPTED** | Preserved. Clean separation between transport, application, and persistence. |
| **SQL Contract Rev 1.10 Adherence** | Section 15 | **ACCEPTED** | Preserved. Zero schema modifications or invalid table assumptions. |
| **Execution State Machine** | Section 4 | **REVISION REQUIRED** | Add `QUEUED`, `CANCELLING`, and `UNKNOWN_SIDE_EFFECT` states. |
| **Concurrency & CAS** | Section 4.4 | **REVISION REQUIRED** | Document single-process testing boundary; defer distributed CAS to Phase 4. |
| **Tenant Isolation & RLS** | Section 7 | **REVISION REQUIRED** | Enforce transaction wrapping for session GUCs; define principal tool scopes. |
| **Tool Execution Security** | Section 8 | **REVISION REQUIRED** | Reclassify subprocess runner as process boundary, not security sandbox. |
| **Approval Lifecycle** | Section 9 | **REVISION REQUIRED** | Mandate RFC 8785 JCS canonicalization and bind principal/agent IDs. |
| **Model Routing & Sovereignty** | Section 12 | **REVISION REQUIRED** | Enforce tenant data residency policies on model fallback. |
| **Observability & Redaction** | Section 13 | **REVISION REQUIRED** | Supplement regex redaction with structured logging field allowlists. |
| **Phase 4 Deferrals** | Section 17 | **ACCEPTED** | Preserved. Relational schema evolution accurately documented. |

---

## 17. Explicit Implementation Authorization Recommendation

```
================================================================================
PHASE 3.2 IMPLEMENTATION AUTHORIZATION: STRICTLY WITHHELD
================================================================================
```

Under no circumstances should implementation begin on `app/agents/runtime.py` or any Phase 3.2 component. 

The architecture design must first be revised to **Revision 1.1** incorporating the required corrections identified in Section 14. Once Revision 1.1 is authored and verified, it may be resubmitted for final review and implementation gating.

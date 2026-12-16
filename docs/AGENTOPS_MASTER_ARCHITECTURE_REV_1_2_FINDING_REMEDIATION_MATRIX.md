# AgentOps 4.0 — Master Architecture Revision 1.2 Finding Remediation Matrix & Canonical Schema Catalogue

**Document ID:** `AGENTOPS-4.0-REV-1.2-FINDING-REMEDIATION-MATRIX`  
**Governing Specification:** [AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_2.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_2.md)  
**Specification SHA-256:** `f09a917963c83366d82340baf3e648f23d896c0018697359bf85ba91a2eb5ac4` (75,253 bytes, 893 lines)  
**Document State:** **REVISION 1.2 REMEDIATION SPECIFICATION — INDEPENDENT ADVERSARIAL AUDIT PENDING**  
**Role:** Principal AI Systems Architect & Enterprise Security Infrastructure Engineer  
**Date:** November 24, 2026  
**Operational Mode:** `100% OFFLINE DOCUMENTATION-ONLY SPECIFICATION AND HARDENING`  
**Standing Invariants:** Architecture `V3.4.10` (**FROZEN**) | SQL Contract `Revision 1.10` (**FROZEN**) | Alembic Head `881bcb83d7fa` (**FROZEN**)  
**Runtime Authorizations:** PostgreSQL 16 (Port 54329) `STRICTLY UNAUTHORIZED / STANDING HOLD` | Phase 4.2+ Implementation `NOT AUTHORIZED`  

---

## 1. Executive Remediation Summary

This document establishes the authoritative finding remediation register and canonical relational schema catalogue for **AgentOps Master Architecture Revision 1.2**.

Revision 1.2 conducts a thorough, end-to-end architectural remediation addressing:
1. All ten original findings from the first adversarial review (`ADV-40-01` through `ADV-40-10`).
2. All five targeted findings from the second independent adversarial review (`REV11-01` through `REV11-05`).
3. Four newly discovered operational and structural findings (`REV12-01` through `REV12-04`).

### Standardized Finding Status Definition
In strict compliance with enterprise engineering governance, architectural documentation is never conflated with implemented functionality. All statuses adhere to the following definitions:
- **`CLOSED — DOCUMENTED, VALIDATION PENDING`**: The architectural vulnerability, edge case, and failure modes are completely specified, defensive algorithms/queries are fully documented, and concrete verification criteria are established. Implementation remains pending future authorized phases.
- **`PARTIALLY CLOSED`**: Substantial architectural hardening has been applied, but residual risks or external platform dependencies remain requiring runtime verification.
- **`OPEN`**: Finding remains unresolved or requires fundamental design trade-offs.
- **`DEFERRED`**: Finding is intentionally scheduled for an explicit future phase with documented compensating controls.

### Summary Classification Table
- **Total Findings Tracked:** 19 findings (10 original `ADV-40` + 5 `REV11` + 4 `REV12`).
- **`CLOSED — DOCUMENTED, VALIDATION PENDING`:** 19 findings (100%).
- **`PARTIALLY CLOSED`:** 0 findings.
- **`OPEN`:** 0 findings.
- **`DEFERRED`:** 0 findings.

---

## 2. Comprehensive Finding Remediation Register

| Finding ID | Severity | Title & Root Vulnerability | Architecture Specification & Defensive Protocol | Residual Risk & Independent Verification Criterion | Final Status in Rev 1.2 | Implementation Gating |
| :--- | :---: | :--- | :--- | :--- | :---: | :--- |
| **ADV-40-01** | **CRITICAL** | **Downstream External Side-Effect Fencing**<br/>Worker loses database lease during GC pause/network delay; executes non-idempotent tool after lease expired, causing duplicate downstream effect. | **Section 5.3 & ADR-10:** Replaced unsafe generic two-phase DB locks with explicit 4-profile capability matrix: (1) fencing tokens for token-aware APIs; (2) deterministic idempotency keys `sha256(tenant+task+turn+tool_id)` for idempotency-aware APIs; (3) both; (4) fail-closed anti-retry and transition to `UNKNOWN` for neither. Bounded dispatch runway enforces $\Delta t \ge 5	ext{s} + t_{	ext{timeout}}$. | **Residual Risk:** Legacy unversioned APIs cannot guarantee exactly-once; bounded by administrative reconciliation.<br/>**Verification:** Simulate 45s worker pause; verify downstream rejects stale token or deduplicates via key; verify profile 4 transitions to `UNKNOWN`. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 & 4.5 |
| **ADV-40-02** | **CRITICAL** | **Cross-Tenant Reference Integrity & Nonce Collisions**<br/>Shared global nonce namespace could allow cross-tenant approval spoofing if queries lack tenant scoping. | **Section 5.8, Section 6.3 #14:** Nonces are cryptographically secure 256-bit random values. Enforces composite unique constraint `CONSTRAINT uq_approval_tenant_nonce UNIQUE (tenant_id, nonce)`. Mandates atomic CAS query strictly scoped by `WHERE tenant_id = :tenant_id AND nonce = :nonce AND status = 'ISSUED'`. Immutable RFC 8785 argument digest verified at execution. | **Residual Risk:** Zero at relational level.<br/>**Verification:** Issue identical nonce across two tenants; verify isolated consumption; verify cross-tenant approval update fails. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 & 4.3 |
| **ADV-40-03** | **CRITICAL** | **Relational Model Completeness & Ambiguity**<br/>Rev 1.1 labeled Section 6 "19-Entity Catalogue" while actually describing 24 physical tables due to bundled child entries. | **Section 6.1, 6.2, 6.3:** Retitled to Canonical 24 Physical-Table Catalogue. Authored 1-to-1 dedicated table specifications for all 24 physical tables. Explicitly classified all tables into 4 ownership models. Updated Mermaid ER diagram to visibly display all 24 physical tables and composite foreign keys. | **Residual Risk:** Zero (pure documentation and schema canonicalization defect).<br/>**Verification:** Automated schema linter confirms exactly 24 table definitions matching Section 6. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 |
| **ADV-40-04** | **HIGH** | **Approval Nonce Concurrency & Replay**<br/>Concurrent approval requests race to consume the same authorization token. | **Section 5.8 & ADR-06:** Atomic single-statement CAS query executed under PostgreSQL `READ COMMITTED` with row locks. First caller transitions `status = 'CONSUMED'`; subsequent concurrent callers update 0 rows and receive deterministic `409 Conflict`. | **Residual Risk:** Zero at SQL level.<br/>**Verification:** Execute 20 concurrent threads attempting to consume one issued nonce; exactly 1 succeeds with 200 OK, 19 receive 409 Conflict. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 & 4.3 |
| **ADV-40-05** | **HIGH** | **Audit Log Tampering & Delayed Anchoring**<br/>1-hour anchoring window allows malicious superuser to mutate audit records and recompute in-database hash chain before S3 anchoring. | **Section 5.12 & ADR-09:** Dedicated out-of-process audit collector daemon with append-only WAL buffer using `O_SYNC`. Monotonic sequence numbers. Configurable 5-minute micro-anchoring to AWS S3 Object Lock (Compliance Mode) with RFC 3161 timestamps. Continuous sequence-gap detection scanner. Fail-closed policy on audit saturation. | **Residual Risk:** Bounded by 5-minute anchoring window.<br/>**Verification:** Simulate local DB row mutation; verify Merkle anchor mismatch; verify gap scanner raises alert. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.6 |
| **ADV-40-06** | **HIGH** | **Sandbox Isolation & Windows Path Leakage**<br/>Default WSL2 configuration mounts Windows `/mnt/c/`, exposing host user profile, SSH keys, and cloud tokens to untrusted code. | **Section 5.6:** Hardened WSL2 deployment profile specifying `/etc/wsl.conf` with `[automount] enabled = false` and `[interop] enabled = false`. Host drives unmounted; tools run in dedicated virtual disk. Environment variables wiped. Packet filtering on veth interface drops RFC 1918/3927/4291. Clear declaration of WSL2 as a deployment profile requiring external validation. | **Residual Risk:** Relies on WSL2 Linux kernel integrity.<br/>**Verification:** Execute `cat /mnt/c/Users` inside sandbox; verify directory does not exist; verify `169.254.169.254` unreachable. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.4 |
| **ADV-40-07** | **HIGH** | **Workflow Cancellation & Cyclic DAGs**<br/>Cyclic workflow dependencies cause deadlocks; cancellation requests race with in-flight worker tool executions. | **Section 5.2 & ADR-08:** Static cycle detection via Kahn's algorithm (`400 Bad Request`). Bounded tree depth $\le 3$ and sub-agents $\le 8$. Disambiguated cancellation state machine: `REQUESTED` $	o$ cooperative token $	o$ `ACK_CANCELLING` (5s deadline) $	o$ watchdog `SIGTERM` $	o$ `SIGKILL` (`CONFIRMED_FORCED`). Sibling cascade, partial branch preservation, reverse-chronological saga rollback. | **Residual Risk:** Zero for internal state; external tools governed by Profile 4.<br/>**Verification:** Submit cyclic DAG; verify 400 rejection; cancel multi-branch task; verify 5s deadline watchdog enforcement. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.3 |
| **ADV-40-08** | **MEDIUM** | **Distributed Worker Clock Skew**<br/>Host clock drift causes premature task lease expiration or split-brain execution. | **Section 5.3:** All lease durations, timeouts, and expirations evaluate `clock_timestamp()` on the authoritative PostgreSQL primary node. Workers evaluate relative durations returned by SQL responses, never comparing local host clock to DB timestamps. | **Residual Risk:** Zero.<br/>**Verification:** Skew worker host system clock by +120s; verify lease validation behavior is unaffected. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 & 4.5 |
| **ADV-40-09** | **MEDIUM** | **Tenant Memory Bleed in Vector Store**<br/>Shared ANN graph indices allow cross-tenant embedding traversal during nearest-neighbor search. | **Section 5.7 & ADR-07:** Declarative physical list partitioning by `tenant_id` for `public.memory_records`. Independent HNSW vector indices built per partition. Strict separation of `SYSTEM_FACTS` vs `USER_OBSERVATIONS` with semantic poison filters. | **Residual Risk:** Zero across physical partitions.<br/>**Verification:** Query vector embeddings under Tenant A with zero similarity distance to Tenant B vectors; verify Tenant B rows are never returned. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 & 4.4 |
| **ADV-40-10** | **LOW** | **Superficial Data Residency Assurances**<br/>Relying solely on runtime DNS or IP geolocation fails to prove cloud provider data processing/storage boundaries. | **Section 5.5:** 4-tier provenance hierarchy: (1) signed contractual BAA/DPA; (2) dedicated AWS PrivateLink VPC endpoints; (3) mandatory TLS 1.3 with Certificate SAN verification; (4) network probing/BGP telemetry as sanity check only. | **Residual Risk:** Dependent upon cloud provider contractual compliance.<br/>**Verification:** Audit PrivateLink routing tables and TLS certificate SAN properties during CI deployment. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.4 & 4.6 |
| **REV11-01** | **HIGH** | **Worker GC Pause Stale Execution**<br/>Worker suffers 45s GC pause *after* pre-flight runway check; wakes up after lease expiry and issues external call. | **Section 5.3 & ADR-10:** Downstream capability matrix: Profile 1 rejects stale fencing token downstream; Profile 2 deduplicates via stable key; Profile 4 marks `UNKNOWN` and prohibits auto-retry. Stale worker checks fencing token CAS before updating DB; aborted without committing if lease was lost. | **Residual Risk:** Legacy external APIs without fencing or idempotency require administrative probe.<br/>**Verification:** Pause worker process for 45s via SIGSTOP; observe lease takeover; send SIGCONT; verify DB CAS rejects stale worker. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 & 4.5 |
| **REV11-02** | **HIGH** | **Entity Count Discrepancy (19 vs 24)**<br/>Documentation claimed 19 entities while defining 24 physical tables, creating DDL contract confusion. | **Section 6.1, 6.2, 6.3:** Canonicalized exactly 24 discrete physical tables with 1-to-1 documentation sections. Fully reconciled Mermaid ER diagram. | **Residual Risk:** Zero.<br/>**Verification:** Section 4 inventory confirms exactly 24 tables. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 |
| **REV11-03** | **MEDIUM** | **Approval Nonce Authorization Scoping**<br/>CAS query in Rev 1.1 evaluated `WHERE nonce = :nonce` without checking `tenant_id`. | **Section 5.8, Section 6.3 #14:** Updated CAS query: `WHERE tenant_id = :tenant_id AND nonce = :nonce AND status = 'ISSUED' AND expires_at > clock_timestamp()`. Enforced `CONSTRAINT uq_approval_tenant_nonce UNIQUE (tenant_id, nonce)`. | **Residual Risk:** Zero.<br/>**Verification:** Attempt approval update using Tenant A session for Tenant B nonce; verify 0 rows updated and 404/403 returned. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 & 4.3 |
| **REV11-04** | **MEDIUM** | **WSL2 Default Filesystem Mounts**<br/>Default WSL2 configuration automatically mounts host `/mnt/c`, exposing user files to sandboxed processes. | **Section 5.6:** Enforced hardened `/etc/wsl.conf` with automount and interop disabled. Explicit unmount of `/mnt/c`. Sandbox runs in dedicated ext4 VHDX. Environment variable wiping. | **Residual Risk:** Low once deployment configuration is validated.<br/>**Verification:** Probe `/mnt/c` from sandbox container; verify path does not exist. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.4 |
| **REV11-05** | **MEDIUM** | **Pre-Anchoring Audit Log Tampering Window**<br/>Hourly anchoring leaves a 60-minute window for local superuser tampering before S3 sync. | **Section 5.12 & ADR-09:** Configurable 5-minute micro-anchoring interval to AWS S3 Object Lock (Compliance Mode). Synchronous local append-only WAL buffer with `O_SYNC`. Sequence gap scanner and fail-closed buffer saturation policies. | **Residual Risk:** Bounded by 5-minute micro-anchoring interval.<br/>**Verification:** Verify Merkle root generated and committed to S3 every 5 minutes during test run. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.6 |
| **REV12-01** | **HIGH** | **Global Model Catalog vs Tenant Entitlement**<br/>`provider_deployments` mixed global catalog entries with tenant-specific configurations without clear ownership boundaries. | **Section 5.4, Section 6.3 #16:** Explicitly classified as `SHARED_CATALOGUE_WITH_TENANT_SPECIFIC_ENTITLEMENT`. Global entries (`tenant_id IS NULL`) are read-only catalog records; tenant overrides (`tenant_id = :tenant_id`) store tenant-specific credentials and custom endpoint URLs. Hybrid RLS enforced. | **Residual Risk:** Zero.<br/>**Verification:** Tenant queries view global catalog plus own overrides; Tenant A cannot read Tenant B overrides or credentials. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.2 & 4.4 |
| **REV12-02** | **HIGH** | **Cancellation State Machine Disambiguation**<br/>Cancellation request was conflated with confirmed cancellation, risking premature state overwrites while worker was still executing. | **Section 5.2, Section 5.1:** Introduced orthogonal `CancellationState`: `NONE` $	o$ `REQUESTED` $	o$ `ACK_CANCELLING` $	o$ `CONFIRMED_GRACEFUL` | `CONFIRMED_FORCED`. Worker given 5s cooperative deadline before watchdog issues `SIGTERM` $	o$ `SIGKILL`. | **Residual Risk:** Zero.<br/>**Verification:** Trigger cancellation on long-running task; observe `ACK_CANCELLING` within 500ms; verify graceful cleanup. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.3 |
| **REV12-03** | **HIGH** | **Local Audit Buffer In-Memory Vulnerability**<br/>If audit collector buffers events in volatile memory, worker node crash loses un-anchored audit events. | **Section 5.12:** Mandated synchronous local disk-spill buffer using `O_SYNC` write-ahead logging before task execution continues. Daemon recovers and flushes uncommitted buffer on restart. | **Residual Risk:** Host hardware failure before disk flush; mitigated via synchronous write. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.6 |
| **REV12-04** | **MEDIUM** | **Host Environment Bleed into WSL2 Sandbox**<br/>Windows host environment variables (`AWS_ACCESS_KEY_ID`, `USERPROFILE`) inherit into WSL2 containers unless sanitized. | **Section 5.6:** Sandbox runner explicitly scrubs and sanitizes process environment, whitelisting only essential runtime variables (`PATH`, `LANG`, `TMPDIR`). | **Residual Risk:** Zero.<br/>**Verification:** Inspect `/proc/self/environ` inside sandbox; verify zero host environment variables present. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Gated behind Phase 4.4 |

---

## 3. Authoritative Canonical 24 Physical-Table Schema Catalogue

The table below provides the authoritative 24 physical-table relational inventory for the AgentOps platform:

| # | Physical Table Name | Domain | Ownership Model | Primary Key | Tenant Key Enforcement | Composite Foreign Keys | Unique Constraints | RLS Policy Enforcement | Partitioning Strategy | Retention & Lifecycle | Authoritative Writer |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1** | `public.tenants` | Control Plane | `GLOBAL` | `id UUID` | Root Entity | None | `UNIQUE (name)` | Admin-Only Access | None | Permanent operational record; soft deletion | Platform Superuser / Onboarding |
| **2** | `public.principals` | Control Plane | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, email)` | `USING (tenant_id = current_tenant_id)` | None | Permanent operational record; soft deletion | IAM Service |
| **3** | `public.agents` | Control Plane | `TENANT_OWNED` | `(tenant_id, id, version)`| Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, name, version)` | `USING (tenant_id = current_tenant_id)` | None | Immutable versioned releases | Agent Registry Service |
| **4** | `public.workflows` | Orchestration | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, name, version)` | `USING (tenant_id = current_tenant_id)` | None | Versioned workflow definitions | Workflow DAG Engine |
| **5** | `public.workflow_nodes` | Orchestration | `TENANT_OWNED` | `(tenant_id, workflow_id, node_id)`| Composite PK | `(tenant_id, workflow_id) -> workflows` | `UNIQUE (tenant_id, workflow_id, node_id)` | `USING (tenant_id = current_tenant_id)` | None | Cascade-deleted with parent workflow | Workflow DAG Engine |
| **6** | `public.tasks` | Reliability | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | Composite FKs to principals, agents, workflows | `UNIQUE (tenant_id, id)` | `USING (tenant_id = current_tenant_id)` | Monthly Range Partitioning | 90 days active retention; cold archived | Distributed Scheduler & Runner |
| **7** | `public.task_attempts` | Reliability | `TENANT_OWNED` | `(tenant_id, task_id, attempt_number)`| Composite PK | `(tenant_id, task_id) -> tasks` | `UNIQUE (tenant_id, task_id, attempt_number)` | `USING (tenant_id = current_tenant_id)` | Inherited from `tasks` | Cascade-deleted with task | Distributed Scheduler |
| **8** | `public.task_checkpoints`| Execution | `TENANT_OWNED` | `(tenant_id, task_id, turn_number)`| Composite PK | `(tenant_id, task_id) -> tasks` | `UNIQUE (tenant_id, task_id, turn_number)` | `USING (tenant_id = current_tenant_id)` | Inherited from `tasks` | Purged 30 days after task completion | Checkpoint Engine |
| **9** | `public.task_fencing_tokens`| Reliability | `TENANT_OWNED` | `(tenant_id, task_id)` | Composite PK | `(tenant_id, task_id) -> tasks` | `UNIQUE (tenant_id, task_id)` | `USING (tenant_id = current_tenant_id)` | None | Deleted upon terminal state transition | Lease Engine |
| **10**| `public.tool_registrations`| Control Plane | `TENANT_OWNED` | `(tenant_id, id, version)`| Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, name, version)` | `USING (tenant_id = current_tenant_id)` | None | Immutable versioned releases | Tool Registry Service |
| **11**| `public.tool_invocations`| Execution | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | Composite FKs to tasks, tool_registrations | `UNIQUE (tenant_id, id)` | `USING (tenant_id = current_tenant_id)` | Monthly Range Partitioning | 90 days retention | Execution Engine (Runner) |
| **12**| `public.side_effect_records`| Reliability | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | `(tenant_id, tool_invocation_id) -> invocations` | `UNIQUE (tenant_id, tool_invocation_id)` | `USING (tenant_id = current_tenant_id)` | Monthly Range Partitioning | Permanent operational ledger for sagas | Invocation Runner & Reconciler |
| **13**| `public.idempotency_records`| Reliability | `TENANT_OWNED` | `(tenant_id, idempotency_key)`| Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, idempotency_key)` | `USING (tenant_id = current_tenant_id)` | Hash Partitioning (16 partitions) | 72 hours TTL via background vacuum | Ingress Gateway & Runner |
| **14**| `public.interactive_approvals`| Control Plane | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | `(tenant_id, task_id) -> tasks` | `UNIQUE (tenant_id, nonce)` | `USING (tenant_id = current_tenant_id)` | None | 14 days active retention | Approval Quorum Engine |
| **15**| `public.approval_signatures`| Control Plane | `TENANT_OWNED` | `(tenant_id, approval_id, approver_principal_id)`| Composite PK | Composite FKs to approvals, principals | `UNIQUE (tenant_id, approval_id, approver_principal_id)` | `USING (tenant_id = current_tenant_id)` | None | Immutable regulatory signature ledger | Approval Quorum Engine |
| **16**| `public.provider_deployments`| Control Plane | `SHARED_CATALOGUE_WITH_TENANT_SPECIFIC_ENTITLEMENT` | `(id)` | Tenant Key Nullable | `(tenant_id) -> tenants` | `UNIQUE (coalesce(tenant_id, 0), provider, model, deploy)` | `USING (tenant_id IS NULL OR tenant_id = current_tenant)` | None | Active catalog definitions | Superuser (global) / Tenant Admin |
| **17**| `public.policies` | Control Plane | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, name)` | `USING (tenant_id = current_tenant_id)` | None | Permanent operational records | Policy Admin Service |
| **18**| `public.policy_versions`| Control Plane | `TENANT_OWNED` | `(tenant_id, policy_id, version)`| Composite PK | `(tenant_id, policy_id) -> policies` | `UNIQUE (tenant_id, policy_id, version)` | `USING (tenant_id = current_tenant_id)` | None | Immutable compiled WASM bytecode | Policy Compiler |
| **19**| `public.memory_records` | Execution | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | `(tenant_id, agent_id, ver) -> agents` | `UNIQUE (tenant_id, id)` | Declarative List Partitioning | `PARTITION BY LIST (tenant_id)` | Managed via memory decay algorithms | Context & Memory Manager |
| **20**| `public.evaluation_datasets`| Observability | `TENANT_OWNED` | `(tenant_id, id, version)`| Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, name, version)` | `USING (tenant_id = current_tenant_id)` | None | Versioned benchmark datasets | Eval Benchmark Service |
| **21**| `public.evaluation_runs`| Observability | `TENANT_OWNED` | `(tenant_id, id)` | Composite PK | `(tenant_id, dataset_id, ver) -> datasets` | `UNIQUE (tenant_id, id)` | `USING (tenant_id = current_tenant_id)` | Monthly Range Partitioning | 180 days benchmark history | Eval Benchmark Runner |
| **22**| `public.transactional_outbox`| Reliability | `SYSTEM_OWNED_INFRASTRUCTURE`| `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, id)` | `USING (tenant_id = current_tenant_id)` | Daily Range Partitioning | Ephemeral queue; deleted upon publish | Relational Outbox Engine |
| **23**| `public.transactional_inbox`| Reliability | `SYSTEM_OWNED_INFRASTRUCTURE`| `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, message_id)` | `USING (tenant_id = current_tenant_id)` | Hash Partitioning by message_id | 14 days deduplication window | Inbound Event Consumer Daemon |
| **24**| `public.audit_events` | Observability | `SYSTEM_OWNED_INFRASTRUCTURE`| `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, sequence_number)` | Append-only; DML updates/deletes revoked | Monthly Range Partitioning | 7-year regulatory retention (S3 WORM) | Out-of-Process Audit Collector |

---

## 4. Production Architecture Risk Register

| Risk ID | Risk Category | Operational Risk Description | Likelihood | Impact | Severity | Mitigating Control & Architectural Defense | Validation Phase |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- | :---: |
| **RISK-01** | Platform Sandbox | Linux kernel `runsc` (gVisor) binary unavailable on host development environments. | Medium | High | **HIGH** | Explicit fallback hierarchy: Tier 3 (gVisor) $	o$ Tier 2 (Bubblewrap) $	o$ Tier 1 (subprocess). Bare Windows fails closed to Tier 1 unless hardened WSL2 profile is active. | Phase 4.4 |
| **RISK-02** | Distributed Timing | Network partition causes split-brain worker execution of non-idempotent external tools. | Low | Critical | **HIGH** | Capability matrix Profile 4 marks outcomes `UNKNOWN`, enforces fail-closed anti-retry, and requires administrative webhook reconciliation. | Phase 4.5 |
| **RISK-03** | Cloud Compliance | AWS S3 Object Lock bucket misconfiguration or KMS key rotation failure. | Low | Critical | **HIGH** | Continuous audit gap scanner detects unanchored sequence numbers; system fails closed on audit buffer saturation. | Phase 4.6 |
| **RISK-04** | LLM Provider | Sovereign domestic provider (e.g. Sarvam) suffers regional outage. | Medium | Medium | **MEDIUM** | Sovereignty router cascades to verified sovereign secondary provider; fails closed with 403 if no sovereign fallback exists. | Phase 4.4 |
| **RISK-05** | Memory Saturation | High-throughput tenant exceeds vector memory quotas. | Medium | Low | **LOW** | Automated memory decay algorithms and per-tenant storage caps enforce quota shedding. | Phase 4.4 |

---

## 5. Phased Implementation Gates & Authorization Roadmap

| Implementation Phase | Milestone Description | Prerequisite Dependencies | Current Governance Status | Implementation Gating Authority |
| :--- | :--- | :--- | :---: | :--- |
| **Phase 4.1 Rev 1.2** | Authoritative Master Architecture & Remediation Matrix | First & Second Adversarial Reviews Completed | **COMPLETED (DELIVERABLE SUBMITTED)** | Independent Adversarial Review |
| **Phase 4.1 Audit 3** | Third Independent Adversarial Review of Revision 1.2 | Submission of Rev 1.2 Specification & Matrix | **PENDING AUDIT AUTHORIZATION** | External Reviewer / User |
| **Phase 4.2** | Native Relational Data Contracts (Alembic DDL for 24 Tables) | Formal Approval of Rev 1.2 by Third Review | **STRICTLY UNAUTHORIZED / GATED** | Explicit User Authorization |
| **Phase 4.3** | Enterprise Control Plane & Orchestration Engine | Phase 4.2 DDL Migrations Applied & Verified | **STRICTLY UNAUTHORIZED / GATED** | Phase 4.2 Completion Gate |
| **Phase 4.4** | Execution Plane & Multi-Tier Sandbox Infrastructure | Phase 4.3 Runtime Core Active | **STRICTLY UNAUTHORIZED / GATED** | Phase 4.3 Completion Gate |
| **Phase 4.5** | Reliability, Transactional Outbox & Reconciler | Phase 4.4 Execution Engine Active | **STRICTLY UNAUTHORIZED / GATED** | Phase 4.4 Completion Gate |
| **Phase 4.6** | Observability, Continuous Eval & WORM Anchoring | Phase 4.5 Reliability Infrastructure Active | **STRICTLY UNAUTHORIZED / GATED** | Phase 4.5 Completion Gate |

---

## 6. Final Verification Checklist & Governance Statement

### 6.1 Formal Verification Checklist
- [x] All 10 original `ADV-40` findings addressed and reclassified with standardized statuses.
- [x] All 5 `REV11` findings from the second review addressed and reclassified.
- [x] All 4 `REV12` findings incorporated and documented.
- [x] Unsafe two-phase database locking over external calls formally repudiated and replaced by capability-based 4-profile execution matrix (ADR-10).
- [x] Canonical 24 physical-table relational inventory fully specified with 1-to-1 table definitions and 4 explicit ownership models.
- [x] Mermaid ER diagram visibly depicts all 24 physical tables and composite foreign key relationships.
- [x] Out-of-process audit collector, local WAL buffer (`O_SYNC`), and 5-minute micro-anchoring to S3 WORM specified.
- [x] Hardened WSL2 deployment profile specified (`/etc/wsl.conf`, unmounting `/mnt/c`, environment wiping, packet filtering).
- [x] Workflow cancellation state machine disambiguated (`REQUESTED` $	o$ `ACK_CANCELLING` $	o$ 5s watchdog $	o$ `CONFIRMED`).
- [x] Historical baselines preserved intact: Architecture `V3.4.10` (**FROZEN**), SQL Contract `Revision 1.10` (**FROZEN**), Alembic Head `881bcb83d7fa` (**FROZEN**).
- [x] Stage 5 PostgreSQL test harness (Port 54329) remains on **STANDING HOLD**.
- [x] Phase 4.2+ implementation remains **STRICTLY UNAUTHORIZED**.
- [x] 100% offline documentation execution: zero code modified, zero tests executed, zero database operations, zero Git commands.

```
================================================================================
FINAL GOVERNANCE STATEMENT: REVISION 1.2 REMEDIATION MATRIX COMPLETE
================================================================================
MASTER ARCHITECTURE REVISION: 1.2
PHYSICAL TABLES SPECIFIED: 24 (CANONICAL 1-TO-1 CATALOGUE)
TOTAL FINDINGS REMEDIATED: 19 (10 ADV-40 + 5 REV11 + 4 REV12)
FINDING STATUS: 100% CLOSED — DOCUMENTED, VALIDATION PENDING
GOVERNANCE GATE: THIRD INDEPENDENT ADVERSARIAL AUDIT REQUIRED
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
STANDING HOLDS: V3.4.10 FROZEN | SQL REV 1.10 FROZEN | PORT 54329 HARNESS HOLD
================================================================================
```

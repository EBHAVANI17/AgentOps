# AGENTOPS 4.0 — MASTER ARCHITECTURE REVISION 1.1 SECOND INDEPENDENT ADVERSARIAL REVIEW

**Document ID:** `AGENTOPS-4.0-REV-1.1-SECOND-INDEPENDENT-REVIEW`  
**Evaluation Targets:**
- Primary: [AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md) (70,115 bytes, 924 lines, SHA: `6f2bceeebbb03a74fec66881cfe5f15cfc7aef5d350edfb1b51606e775fdcf1f`)
- Secondary: [AGENTOPS_MASTER_ARCHITECTURE_REV_1_1_FINDING_REMEDIATION_MATRIX.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_MASTER_ARCHITECTURE_REV_1_1_FINDING_REMEDIATION_MATRIX.md) (18,594 bytes, 230 lines, SHA: `04ec79244efe0f334d389f17933c123ba24777c5e7a4547fc1d07fd3b726bc8f`)
- Baseline Audit: [AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_INDEPENDENT_REVIEW.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_INDEPENDENT_REVIEW.md) (45,541 bytes, 563 lines, SHA: `74363101b72bf7efacb65a16909dd78bafb7147aff94614e0c576a864cd150a2`)

**Evaluation Role:** Principal Independent AI Infrastructure Architect & Adversarial Systems Auditor  
**Evaluation Timestamp:** 2026-11-24T11:25:00+05:30  
**Current Operational Mode:** `STRICT STATIC / OFFLINE / READ-ONLY ADVERSARIAL AUDIT`  
**Standing Baselines:** Architecture `V3.4.10` (**FROZEN**) | SQL Contract `Revision 1.10` (**FROZEN**) | Alembic Head `881bcb83d7fa` (**FROZEN**)  
**Runtime Authorizations:** PostgreSQL 16 (Port 54329) `STRICTLY UNAUTHORIZED / STANDING HOLD` | Docker `NOT AUTHORIZED` | Phase 4.2+ Implementation `NOT AUTHORIZED`  

---

## 1. Executive Verdict & Summary

$$\mathbf{FINAL\; INDEPENDENT\; AUDIT\; VERDICT:}$$
$$\mathbf{CONDITIONALLY\; ACCEPTED\; —\; SPECIFIC\; CORRECTIONS\; REQUIRED}$$

### Formal Review Decision Summary
This second independent adversarial review confirms that **Master Architecture Specification Revision 1.1** is a substantial, sophisticated, and technically rigorous evolution of the AgentOps 4.0 infrastructure design. By expanding from 47,680 bytes (812 lines) to **70,115 bytes (924 lines)**, Revision 1.1 addresses the foundational weaknesses identified in the first review:
- It disentangles distributed systems concepts (database fencing vs downstream fencing vs idempotency vs reconciliation vs compensation).
- It systematically introduces composite `(tenant_id, parent_id)` foreign keys across child relational entities.
- It details the complete specifications for missing platform entities (DAG workflows, quorum signatures, memory records, provider deployments, evaluation runs).
- It provides an atomic SQL compare-and-swap (CAS) update pattern for approval nonces.
- It defines platform-aware sandboxing with Bubblewrap (`bwrap`) on Linux, gVisor (`runsc`) for untrusted workloads, comprehensive network egress drops, and fail-closed Windows execution.
- It establishes an honest capability implementation-status matrix across seven standardized tiers.

**However, the architecture is NOT YET FULLY ACCEPTED FOR PHASE 4.2 DATA CONTRACTS.**

An uncompromising adversarial audit of the actual specification text and entity relationships demonstrates that **five of the original ten findings cannot be marked CLOSED without targeted architectural refinements**, and **five new targeted findings (`REV11-01` through `REV11-05`) have been identified**:

1. **Downstream Fencing Vulnerability (`ADV-40-01` / `REV11-01`):** While a pre-flight lease runway check ($\ge 5\text{s} + \text{timeout}$) protects against starting invocations on an already-expired lease, it provides **zero protection against post-check worker pauses** (e.g. an unpredicted 45s GC pause or hypervisor preemption occurring *after* the check passes). When the paused worker wakes up, its lease has expired, a second worker has claimed the task and executed, yet the first worker still dispatches its queued HTTP mutation to the external API.
2. **Entity Catalogue Miscount & Grouped Definitions (`ADV-40-03` / `REV11-02`):** The data model is titled "19-Entity Catalogue", but an empirical count of physical tables defined in Section 6 reveals **24 physical tables**. Grouped entries (such as `policies & policy_versions`, `evaluation_runs & datasets`, and `transactional_outbox & inbox`) obscure physical schema boundaries and are missing from the ER diagram.
3. **Approval Nonce Cross-Tenant Scoping (`ADV-40-04` / `REV11-03`):** The atomic CAS SQL query updates `public.interactive_approvals WHERE nonce = :nonce`. Because `nonce` is a globally unique string, if an API endpoint accepts a nonce without explicitly filtering by `tenant_id = :current_tenant_id`, cross-tenant nonce presentation could trigger unauthorized state changes across tenant boundaries.
4. **Audit Pre-Anchoring Tamper Window (`ADV-40-05` / `REV11-05`):** Describing the audit log as "immutable" is an overstatement. The 1-hour Merkle root anchoring interval leaves an up-to-60-minute window where audit events reside exclusively in PostgreSQL, subject to modification or deletion by a compromised superuser before external WORM anchoring occurs.
5. **WSL2 Windows Sandbox Integration Hardening (`ADV-40-06` / `REV11-04`):** A startup probe checking `runsc --version` confirms binary installation inside WSL2, but does not verify that host Windows interop (e.g. automounting `/mnt/c`, sharing Windows environment variables) has been disabled, leaving host filesystem access exposed if container isolation fails.

**Therefore, Phase 4.2 Data Contracts, database migrations, and runtime implementations remain STRICTLY NOT AUTHORIZED.** The architecture must be updated to **Revision 1.2** resolving these targeted findings prior to any contract authorization.

---

## 2. Scope, Mandate, and Execution Boundaries

### 2.1 Scope of Audit
This audit performed an exhaustive, evidence-backed inspection of:
1. `docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md` (the primary specification).
2. `docs/AGENTOPS_MASTER_ARCHITECTURE_REV_1_1_FINDING_REMEDIATION_MATRIX.md` (the claimed remediation matrix).
3. The underlying 25 historical project baseline and analytical files.
4. The exact SQL DDL definitions, primary keys, composite foreign keys, unique constraints, and transaction queries specified in Revision 1.1.

### 2.2 Strict Read-Only Execution Confirmation
In strict adherence to the governing instructions:
- **Zero application source files were modified.**
- **Zero test files were modified or executed.**
- **Zero database connections or SQL queries were executed.**
- **Zero Docker, Compose, or WSL2 containers were started.**
- **Zero credentials, secrets, or `.env` files were inspected.**
- **Zero Git commands (`status`, `commit`, `push`, `branch`) were executed.**
- **Architecture V3.4.10, SQL Contract Revision 1.10, and Alembic Head `881bcb83d7fa` remain completely FROZEN.**

---

## 3. Exhaustive Reassessment of the Original Ten Findings

| Finding ID | Severity | Core Technical Topic | Rev 1.0 Assessment | Rev 1.1 Audit Verdict | Rationale & Remaining Deficiencies |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **ADV-40-01** | **CRITICAL** | External side-effect fencing | OPEN | **PARTIALLY CLOSED** | Pre-flight runway check protects pre-invocation dispatch, but cannot prevent post-check GC pause execution; downstream fencing requires API token support. |
| **ADV-40-02** | **CRITICAL** | Composite tenant foreign keys | OPEN | **PARTIALLY CLOSED** | Most child entities now have composite FKs, but exceptions exist: `provider_deployments` lacks tenant PK, and `interactive_approvals` nonces are global. |
| **ADV-40-03** | **CRITICAL** | Missing platform entities | OPEN | **PARTIALLY CLOSED** | Missing entities now documented, but catalogue claims 19 entities while defining 24 physical tables; ER diagram incomplete. |
| **ADV-40-04** | **HIGH** | Approval nonce concurrency | OPEN | **CLOSED** | Atomic SQL CAS query (`UPDATE ... WHERE nonce = :nonce AND status = 'ISSUED' RETURNING id`) eliminates TOCTOU races. Scoping refinement noted. |
| **ADV-40-05** | **HIGH** | Audit immutability & WORM | OPEN | **PARTIALLY CLOSED** | RFC 8785 and S3 WORM specified, but pre-anchoring 1-hour window leaves database vulnerable to superuser tampering before sync. |
| **ADV-40-06** | **HIGH** | Sandbox profiles & egress | OPEN | **PARTIALLY CLOSED** | Bubblewrap and gVisor specified with network drops, but WSL2 startup probe does not verify host filesystem unmounting (`/mnt/c`). |
| **ADV-40-07** | **HIGH** | DAG cycle check & cancellation | OPEN | **CLOSED** | Kahn's algorithm at registration, concurrency ceiling $\le 8$, and sibling cancellation tokens fully specified. |
| **ADV-40-08** | **MEDIUM** | Lease clock accuracy | OPEN | **CLOSED** | Mandates `clock_timestamp()` on PostgreSQL primary; workers evaluate relative duration, eliminating host clock drift. |
| **ADV-40-09** | **MEDIUM** | Vector memory & poisoning | OPEN | **CLOSED** | Declarative list partitioning by `tenant_id` in `pgvector` with per-partition HNSW indices; separates user facts from system instructions. |
| **ADV-40-10** | **LOW** | Provider residency evidence | OPEN | **CLOSED** | Explicitly acknowledges that DNS/IP observations do not prove internal processing; establishes 4-tier provenance and fail-closed routing. |

---

## 4. Deep Adversarial Analysis of the Six Core Challenges

### 4.1 Challenge A: Downstream Fencing & Stale-Worker Side Effects
The central distributed systems challenge in asynchronous agent runtimes is that **a database fencing token cannot natively fence a third-party non-relational API**.

#### The Simulated Post-Check Failure Trace
```mermaid
sequenceDiagram
    autonumber
    participant W1 as Worker 1 (Lease N)
    participant DB as PostgreSQL 16
    participant W2 as Worker 2 (Lease N+1)
    participant EXT as External Banking API

    W1->>DB: Pre-Flight Check (runway = 25s >= 5s + 10s) -> PASSED
    Note over W1: Worker 1 experiences 45s Stop-The-World GC Pause / Network Partition
    Note over DB: 30s Lease Expires; Worker 1 Heartbeat Lapses
    W2->>DB: Claim Expired Task (SELECT FOR UPDATE SKIP LOCKED)
    DB-->>W2: Claimed! Fencing Token incremented to N+1
    W2->>EXT: POST /charges (Idempotency-Key: task1-turn3-charge)
    EXT-->>W2: 200 OK (Charged $500)
    W2->>DB: Commit Turn 3 (fencing_token = N+1) -> SUCCESS
    Note over W1: Worker 1 wakes up from GC pause!
    W1->>EXT: POST /charges (Idempotency-Key: task1-turn3-charge)
    alt Downstream API Supports Idempotency
        EXT-->>W1: 200 OK (Duplicate Suppressed, Cached Response Returned)
        W1->>DB: Update Turn 3 (fencing_token = N) -> FAILS (0 rows, token stale!)
        Note over W1: Worker 1 detects stale token and self-terminates cleanly
    else Downstream API Does NOT Support Idempotency
        EXT-->>W1: 200 OK (DUPLICATE CHARGE OF $500 EXECUTED!)
        W1->>DB: Update Turn 3 (fencing_token = N) -> FAILS (0 rows)
        Note over W1: Split-Brain Financial Loss: $1,000 charged instead of $500!
    end
```

#### Independent Assessment:
1. **The Pre-Flight Runway Check is Necessary but Insufficient:** It eliminates invocations that would start when a lease is *already* close to expiry, but cannot protect against asynchronous pauses occurring *after* the check completes.
2. **The Role of Downstream Idempotency:** An idempotency key derived from `(task_id, turn_number, tool_name)` successfully prevents duplicate mutations **if and only if the downstream API natively supports and honors idempotency keys**.
3. **The Unprotected Boundary:** For legacy external APIs, unkeyed webhooks, SFTP file writes, or CLI system commands that do NOT support idempotency, **downstream fencing is impossible without an external locking coordinator**.
4. **Required Revision 1.2 Invariant:** The architecture must explicitly classify tools into `IDEMPOTENT_SUPPORTED` and `NON_IDEMPOTENT_EXTERNAL`. For any `NON_IDEMPOTENT_EXTERNAL` tool, the system must enforce a **two-phase lease hold**: Worker 2 cannot claim an expired lease if an active non-idempotent tool invocation is flagged as `DISPATCHED_TO_RUNNER` without first executing an explicit reconciliation probe or requiring human confirmation.

---

### 4.2 Challenge B: Tenant Isolation, Composite Keys, and RLS Bypass Defense

#### Composite Key Audit:
Revision 1.1 successfully converted the primary task and execution entities to composite foreign keys:
- `public.tasks`: `(tenant_id, principal_id) REFERENCES public.principals(tenant_id, id)`
- `public.tasks`: `(tenant_id, agent_id, agent_version) REFERENCES public.agents(tenant_id, id, version)`
- `public.tasks`: `(tenant_id, workflow_id) REFERENCES public.workflows(tenant_id, id)`
- `public.tool_invocations`: `(tenant_id, task_id) REFERENCES public.tasks(tenant_id, id)`

#### Identified Flaws and Exceptions:
1. **Global Nonce Namespace in `interactive_approvals`:**
   Section 6.1 Entity 14 specifies: `CONSTRAINT uq_approval_nonce UNIQUE (nonce)`.
   Because `nonce` is unique across the entire database, nonces exist in a shared global namespace. If an attacker guesses or intercepts a nonce, an API endpoint consuming the nonce without checking tenant ownership could consume an approval belonging to another tenant.
   *Correction:* The unique constraint must be composite: `CONSTRAINT uq_approval_tenant_nonce UNIQUE (tenant_id, nonce)`, and the CAS update query must enforce:
   `WHERE tenant_id = :tenant_id AND nonce = :nonce`.
2. **Provider Deployments Lacks Tenant PK:**
   Section 6.1 Entity 16 specifies primary key `(provider_id, model_id, deployment_id)`. If an enterprise tenant defines a custom private model deployment (e.g. self-hosted Llama-3 on a private VPC), how is it partitioned? The entity definition includes `tenant_id REFERENCES public.tenants(id)` as a nullable column. If nullable, foreign keys from `public.tasks` to custom deployments cannot be composite.
3. **RLS Bypass by Table Owners and Background Workers:**
   In PostgreSQL, the role that owns a table automatically bypasses RLS unless `FORCE ROW LEVEL SECURITY` is explicitly set:
   ```sql
   ALTER TABLE public.tasks FORCE ROW LEVEL SECURITY;
   ```
   Without this statement, any background worker or migrator running as the table owner completely bypasses tenant isolation. Revision 1.1 mandates RLS, but omits the `FORCE` clause requirement.

---

### 4.3 Challenge C: Canonical Physical-Table Inventory Reconciliation

Revision 1.1 introduces an internal inconsistency between its claimed table count and its physical entity definitions. Section 6 is titled "Complete Relational Data Model (PostgreSQL 16) — 19-Entity Catalogue", but an exhaustive audit reveals **24 physical database tables**:

#### Canonical 24 Physical-Table Reconciliation Matrix

| # | Physical Table Name | Catalogue Heading | Claimed in Rev 1.1 | Represented in ER Diagram | Primary Key | Composite Tenant FK |
| :-: | :--- | :--- | :---: | :---: | :--- | :---: |
| **1** | `public.tenants` | 1. `tenants` | Yes (1) | Yes | `(id)` | Root Entity |
| **2** | `public.principals` | 2. `principals` | Yes (2) | Yes | `(tenant_id, id)` | Yes |
| **3** | `public.agents` | 3. `agents` | Yes (3) | Yes | `(tenant_id, id, version)` | Yes |
| **4** | `public.workflows` | 4. `workflows` | Yes (4) | Yes | `(tenant_id, id)` | Yes |
| **5** | `public.workflow_nodes` | 5. `workflow_nodes` | Yes (5) | Yes | `(tenant_id, workflow_id, node_id)` | Yes |
| **6** | `public.tasks` | 6. `tasks` | Yes (6) | Yes | `(tenant_id, id)` | Yes |
| **7** | `public.task_attempts` | 7. `task_attempts` | Yes (7) | Yes | `(tenant_id, task_id, attempt_number)` | Yes |
| **8** | `public.task_checkpoints` | 8. `task_checkpoints` | Yes (8) | Yes | `(tenant_id, task_id, turn_number)` | Yes |
| **9** | `public.task_fencing_tokens` | 9. `task_fencing_tokens` | Yes (9) | **NO** | `(tenant_id, task_id)` | Yes |
| **10**| `public.tool_registrations` | 10. `tool_registrations`| Yes (10) | Yes | `(tenant_id, id, version)` | Yes |
| **11**| `public.tool_invocations` | 11. `tool_invocations` | Yes (11) | Yes | `(tenant_id, id)` | Yes |
| **12**| `public.side_effect_records` | 12. `side_effect_records`| Yes (12) | Yes | `(tenant_id, id)` | Yes |
| **13**| `public.idempotency_records` | 13. `idempotency_records`| Yes (13) | Yes | `(tenant_id, idempotency_key)` | Yes |
| **14**| `public.interactive_approvals`| 14. `interactive_approvals`| Yes (14)| Yes | `(tenant_id, id)` | Yes |
| **15**| `public.approval_signatures` | 15. `approval_signatures`| Yes (15) | Yes | `(tenant_id, approval_id, approver_id)` | Yes |
| **16**| `public.provider_deployments`| 16. `provider_deployments`| Yes (16)| Yes | `(provider_id, model_id, deployment_id)`| Partial |
| **17**| `public.policies` | 17. `policies & policy_versions`| Grouped (17a)| Yes | `(tenant_id, id)` | Yes |
| **18**| `public.policy_versions` | 17. `policies & policy_versions`| Grouped (17b)| **NO** | `(tenant_id, policy_id, version)` | Yes |
| **19**| `public.memory_records` | 18. `memory_records` | Yes (18) | Yes | `(tenant_id, id)` [Partitioned] | Yes |
| **20**| `public.evaluation_datasets` | 19. `evaluation_runs & datasets`| Grouped (19a)| **NO** | `(tenant_id, id, version)` | Yes |
| **21**| `public.evaluation_runs` | 19. `evaluation_runs & datasets`| Grouped (19b)| Yes | `(tenant_id, id)` | Yes |
| **22**| `public.transactional_outbox`| 20. `outbox & inbox` | Grouped (20a)| Yes | `(tenant_id, id)` | Yes |
| **23**| `public.transactional_inbox` | 20. `outbox & inbox` | Grouped (20b)| Yes | `(tenant_id, id)` | Yes |
| **24**| `public.audit_events` | 21. `audit_events` | Yes (21) | Yes | `(id)` | Partial |

**Resolution Required:** The specification must update its terminology from "19-Entity Model" to **"24 Physical Entity Architecture"**, give each table an individual numbered subsection, and update the ER diagram to reflect all 24 physical tables.

---

### 4.4 Challenge D: Audit Integrity, Tamper-Evidence, and WORM Anchoring
Revision 1.1 correctly incorporates RFC 8785 canonicalization, SHA-256 chaining, trigger protections, and AWS S3 Object Lock. However, claiming that this creates an "immutable cryptographic audit ledger" is an adversarial overstatement.

#### The Four Trust Boundaries of Audit Storage:
1. **The Pre-Anchoring Window (T = 0 to 60 min):**
   Audit events are committed to PostgreSQL immediately, but anchored to S3 only once per hour. If an adversary gains root or superuser access to PostgreSQL during that hour, they can alter event rows and recalculate the in-database hash chain before the Merkle root is anchored.
   *Mitigation:* The anchoring interval must be configurable down to 5 minutes, or stream audit events synchronously to an out-of-process immutable logging queue (e.g. AWS CloudWatch Logs with log group retention lock).
2. **AWS Account & IAM Compromise:**
   S3 Object Lock in Compliance Mode prevents even the root AWS account from deleting objects until the retention period expires. However, if the AWS account itself is compromised, an attacker can modify routing or disable logging at the infrastructure boundary.
3. **Tenant Independent Verification:**
   Revision 1.1 states audit events are anchored, but does not provide an API for tenants to independently verify their own Merkle audit proofs without trusting the AgentOps application.
   *Mitigation:* Mandate an exportable RFC 6962 Merkle inclusion proof endpoint (`/v1/audit/verify-inclusion`).

---

### 4.5 Challenge E: Multi-Tier Sandboxing & Network Egress Defense
Revision 1.1 correctly separates Profile 1 (host process), Profile 2 (Bubblewrap), and Profile 3 (gVisor).

#### Critical Gaps in Windows WSL2 Execution:
Section 5.7 specifies: `wsl.exe -d agentops-sandbox -- runsc --version`.
1. **Version Check $
e$ Security Enforcement:** This command only verifies that `runsc` is installed in WSL2. It does not verify that the WSL2 guest kernel is operating with dropped privileges.
2. **WSL2 Host Filesystem Exposure:** By default, WSL2 automatically mounts all Windows host drives under `/mnt/c/`, `/mnt/d/`. If an attacker achieves a container escape inside WSL2, they have direct access to the entire host Windows filesystem!
3. **Mandatory Hardening Requirement:** On Windows hosts, the WSL2 sandbox instance must enforce a hardened `/etc/wsl.conf`:
   ```ini
   [automount]
   enabled = false
   mountFsTab = false
   [interop]
   enabled = false
   appendWindowsPath = false
   ```
   Without these settings, WSL2 cannot be accepted as a production sandbox boundary.

#### Network Egress Drop Rules:
The architecture mandates packet-level drops for RFC 1918 and RFC 3927.
- *Finding:* Dropping destination IP addresses via an HTTP proxy does not prevent direct socket access. The specification must explicitly mandate that packet filtering is enforced at the **Linux network namespace veth/bridge interface using iptables/nftables**, completely independent of the application HTTP client.

---

### 4.6 Challenge F: Model Provider Residency and Five Evidence Classes
Revision 1.1 correctly concedes that runtime IP/DNS observations do not prove internal cloud processing locations.

To establish defensible governance, Revision 1.2 must formally define **Five Standardized Evidence Classes**:
1. **Class 1: Hardware Cryptographic Attestation:** Enclave quotes (e.g. AMD SEV-SNP, Intel SGX) cryptographically proving code execution on physical hardware in a specific jurisdiction.
2. **Class 2: Independent Third-Party Audit Evidence:** SOC 2 Type II, ISO 27001, or FedRAMP High audit reports with certified data center physical site inspections.
3. **Class 3: Contractual SLA & Regulatory DPA:** Legally binding Data Processing Agreements with statutory breach penalties (e.g. GDPR, Indian DPDP Act).
4. **Class 4: Runtime Network & Transport Observations:** Direct VPC PrivateLink connections, dedicated BGP routes, and TLS certificate SAN matching confirming physical traffic ingress to regional data centers.
5. **Class 5: Unverified Vendor Marketing Claims:** Public documentation or website claims lacking audit backing.

**Invariant:** Restrict sovereign tenant data strictly to Classes 1, 2, and 4. Class 5 must fail closed with `403 FORBIDDEN: DATA_RESIDENCY_VIOLATION`.

---

## 5. Internal Consistency & State Machine Review

An audit of the entire specification revealed the following internal consistency findings:
1. **Table Count Discrepancy:** Heading 6 claims "19-Entity Catalogue", but defines 24 physical tables.
2. **ER Diagram Coverage:** The Mermaid ER diagram in Section 6 represents 18 entities, omitting `task_fencing_tokens`, `policy_versions`, `evaluation_datasets`, and `transactional_inbox`.
3. **Cancellation State vs Terminal Task State:** In Section 5.9, `CancellationState` defines `CLEANLY_ABORTED`, but Section 7.1 maps this to `ExecutionState.CANCELLED`. This mapping must be made 100% explicit in a terminal state reconciliation table.
4. **Tool Invocations Composite FK to Tasks:** Section 6.1 Entity 11 defines `tool_invocations` with `FOREIGN KEY (tenant_id, task_id) REFERENCES public.tasks(tenant_id, id)`. This correctly enforces composite tenant isolation.
5. **Phase Reconciliation Alignment:** Section 0 and Section 10 correctly reconcile the phase roadmap: Phase 2.5 (Frozen) $	o$ Phase 3.0 (Accepted) $	o$ Phase 3.1 (Accepted) $	o$ Phase 4.1 (Current Revision Reviews) $	o$ Phase 4.2 (Gated / Blocked).

---

## 6. Prioritized Register of Targeted Revision 1.1 Findings

| Finding ID | Severity | Section in Rev 1.1 | Technical Vulnerability | Required Remediation for Revision 1.2 |
| :--- | :---: | :--- | :--- | :--- |
| **REV11-01** | **HIGH** | Section 5.3 (Domain 3) | Post-check worker GC pause causes stale execution of non-idempotent external tools. | Mandate two-phase locking for `NON_IDEMPOTENT_EXTERNAL` tools blocking lease takeover during in-flight dispatch. |
| **REV11-02** | **HIGH** | Section 6.1 & ER Diagram | Document claims "19-Entity Model" while defining 24 physical tables; ER diagram incomplete. | Reconcile documentation to canonical 24 physical-table catalogue; update ER diagram. |
| **REV11-03** | **MEDIUM** | Section 5.12 & Section 6.1 #14 | `interactive_approvals.nonce` is globally unique; CAS update query lacks tenant scoping. | Update CAS query to `WHERE tenant_id = :tenant_id AND nonce = :nonce`; composite unique constraint. |
| **REV11-04** | **MEDIUM** | Section 5.7 (Domain 7) | WSL2 startup probe does not verify disabling host `/mnt/c` automounts and Windows interop. | Specify hardened `/etc/wsl.conf` with automount and interop disabled. |
| **REV11-05** | **MEDIUM** | Section 5.12 & Section 6.2 #21| 1-hour pre-anchoring window leaves audit logs vulnerable to local superuser tampering before S3 sync. | Define configurable anchoring interval ($\le 5$ min) and S3 failure buffer queue. |

---

## 7. Residual Production Risks & Implementation-Readiness Blockers

Before Phase 4.2 Data Contracts (Alembic DDL) can be authorized, the following implementation-readiness blockers must be resolved in **Master Architecture Revision 1.2**:

1. **Physical Schema Canonicalization:** The 24 physical tables must be formally established with their exact DDL column definitions, composite foreign keys, and indexes.
2. **Downstream Non-Idempotent Tool Policy:** An explicit protocol must be documented for how the system safely halts when calling external services that do not support idempotency keys.
3. **Approval Nonce Tenant Scoping:** Complete tenant scoping of approval lookups and CAS updates must be guaranteed.
4. **Hardened WSL2 Configuration:** Concrete configuration files for Windows sandboxing must be specified.

---

## 8. Final Recommendation & Standing Governance Statement

$$\mathbf{RECOMMENDATION:}$$
**Do not authorize Phase 4.2 implementation or data-contract creation at this time.**  
Direct the authoring of **Revision 1.2 of the Master Architecture Specification**, addressing findings `REV11-01` through `REV11-05` and reconciling the 24 physical-table catalogue.

```
================================================================================
FINAL STATUS: MASTER ARCHITECTURE REVISION 1.1 REVIEW COMPLETE — PHASE 4.2 NOT AUTHORIZED
================================================================================
STANDING HOLDS ACTIVE: ARCHITECTURE V3.4.10 FROZEN | SQL CONTRACT REV 1.10 FROZEN
PORT 54329 TEST HARNESS STANDING HOLD | ZERO CODE MODIFICATIONS EXECUTED
================================================================================
```

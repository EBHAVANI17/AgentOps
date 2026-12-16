# AgentOps 4.0 — Master Architecture Revision 1.1 Second Review Finding Register & Canonical Physical Schema Catalogue

**Document ID:** `AGENTOPS-4.0-REV-1.1-SECOND-REVIEW-FINDING-REGISTER`  
**Evaluation Target:** [AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md)  
**Target Specification SHA-256:** `6f2bceeebbb03a74fec66881cfe5f15cfc7aef5d350edfb1b51606e775fdcf1f` (70,115 bytes, 924 lines)  
**Companion Report:** [AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1_SECOND_INDEPENDENT_REVIEW.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1_SECOND_INDEPENDENT_REVIEW.md)  
**Evaluation Role:** Principal Independent AI Infrastructure Architect & Adversarial Systems Auditor  
**Timestamp:** 2026-11-24T11:25:00+05:30  
**Operating Boundary:** `100% OFFLINE READ-ONLY ADVERSARIAL AUDIT`  
**Standing Invariants:** Architecture `V3.4.10` (**FROZEN**) | SQL Contract `Revision 1.10` (**FROZEN**) | Alembic Head `881bcb83d7fa` (**FROZEN**)  
**Runtime Authorizations:** PostgreSQL 16 (Port 54329) `STRICTLY UNAUTHORIZED / STANDING HOLD` | Phase 4.2+ Implementation `NOT AUTHORIZED`  

---

## 1. Executive Status of the Original Ten Findings

Following exhaustive independent inspection, the original ten findings (`ADV-40-01` through `ADV-40-10`) are reclassified:
- **CLOSED (5 Findings):** `ADV-40-04`, `ADV-40-07`, `ADV-40-08`, `ADV-40-09`, `ADV-40-10`.
- **PARTIALLY CLOSED (5 Findings):** `ADV-40-01`, `ADV-40-02`, `ADV-40-03`, `ADV-40-05`, `ADV-40-06`.
- **OPEN:** 0.
- **DEFERRED:** 0.

---

## 2. Comprehensive Status & Remediation Details for Original Findings

### ADV-40-01 (CRITICAL): External Side-Effect Fencing & Stale-Worker Mitigation
- **Status:** **PARTIALLY CLOSED (Refinement Required)**
- **Governing Section in Rev 1.1:** Section 5.3 (Domain 3), Section 6.1 (#6, #9, #12).
- **Adversarial Failure Scenario:** Worker 1 acquires task lease (token N). Worker 1 passes the pre-flight runway check (`lease_expires_at - clock_timestamp() >= 5s + timeout`). Immediately after the check, Worker 1 suffers an unpredicted 45-second Stop-The-World Python/JVM GC pause or hypervisor thread descheduling. The 30s lease expires on PostgreSQL. Worker 2 claims the expired task via `SELECT FOR UPDATE SKIP LOCKED`, increments token to N+1, executes the tool, and commits. Worker 1 wakes up from its pause. Because the HTTP request payload was already prepared in memory, Worker 1 dispatches the HTTP POST to the external banking API. If the external banking API does not natively support or validate fencing tokens or idempotency keys, a duplicate financial transfer occurs.
- **Concrete Evidence in Rev 1.1:** Section 5.3 correctly defines the pre-flight check and deterministic idempotency key derivation, but acknowledges that non-idempotent tools cannot be protected by idempotency keys alone.
- **Required Correction for Revision 1.2:** Mandate an explicit two-phase execution lock for all tools classified as `NON_IDEMPOTENT_EXTERNAL`. Worker 2 cannot claim an expired lease if a non-idempotent tool is in `ToolInvocationState.DISPATCHED_TO_RUNNER` without first running an automated status reconciliation probe or requiring human operator confirmation.
- **Residual Risk:** Moderate (restricted to non-idempotent external third-party services).

---

### ADV-40-02 (CRITICAL): Cross-Tenant Relational Reference Integrity
- **Status:** **PARTIALLY CLOSED (Refinement Required)**
- **Governing Section in Rev 1.1:** Section 6.1 (Entities #2 to #19).
- **Adversarial Failure Scenario:** In `public.interactive_approvals`, `nonce` is defined with `CONSTRAINT uq_approval_nonce UNIQUE (nonce)`. Because nonces exist in a shared global namespace, if an API endpoint accepts an approval confirmation by `nonce` without scoping to `tenant_id = :current_tenant_id`, an attacker who intercepts or predicts a nonce from Tenant B could present it to approve an action under Tenant A's session.
- **Concrete Evidence in Rev 1.1:** Section 6.1 #14 defines `nonce VARCHAR(64) NOT NULL UNIQUE`, and the CAS update in Section 5.12 matches `WHERE nonce = :nonce` without a `tenant_id` clause.
- **Required Correction for Revision 1.2:**
  1. Update unique constraint: `CONSTRAINT uq_approval_tenant_nonce UNIQUE (tenant_id, nonce)`.
  2. Mandate that all approval queries enforce: `WHERE tenant_id = :tenant_id AND nonce = :nonce`.
  3. Ensure all table definitions mandate `ALTER TABLE ... FORCE ROW LEVEL SECURITY` to prevent table owner bypass.
- **Residual Risk:** Low once composite unique constraint and query scoping are applied.

---

### ADV-40-03 (CRITICAL): Completeness of Relational Platform Entities
- **Status:** **PARTIALLY CLOSED (Refinement Required)**
- **Governing Section in Rev 1.1:** Section 6.1 & 6.2.
- **Adversarial Failure Scenario:** Developers authoring Phase 4.2 Alembic DDL migrations relying on the "19-Entity Catalogue" would encounter grouped entries (e.g. `policies & policy_versions`, `evaluation_runs & datasets`) where physical schema details (indexes, foreign keys) for the child table are condensed, leading to missing migrations or foreign key drift.
- **Concrete Evidence in Rev 1.1:** The section heading states "19-Entity Catalogue", but defines 24 physical tables across numbered headings 1 to 21. The Mermaid ER diagram omits 6 physical tables.
- **Required Correction for Revision 1.2:** Retitle to "24 Physical Entity Architecture", provide exactly one numbered subsection per physical table, and update the ER diagram to represent all 24 physical tables.
- **Residual Risk:** Low (purely a documentation and schema canonicalization defect).

---

### ADV-40-04 (HIGH): Atomic Approval Nonce Concurrency & Replay Protection
- **Status:** **CLOSED**
- **Governing Section in Rev 1.1:** Section 5.12, Section 6.1 #14.
- **Technical Evaluation:** Rev 1.1 explicitly replaced vague descriptions with an atomic single-transaction SQL CAS update query:
  `UPDATE public.interactive_approvals SET status = 'CONSUMED', consumed_at = clock_timestamp() ... WHERE nonce = :nonce AND status = 'ISSUED' AND expires_at > clock_timestamp() RETURNING id;`
  Concurrent execution across multiple workers is strictly serialized by PostgreSQL row-level locks; the first worker commits `CONSUMED`, and subsequent workers update 0 rows, receiving a deterministic `409 Conflict`.
- **Residual Risk:** Zero at the SQL level (scoping refinement handled under `ADV-40-02` / `REV11-03`).

---

### ADV-40-05 (HIGH): Audit-Chain Integrity & External WORM Anchoring
- **Status:** **PARTIALLY CLOSED (Refinement Required)**
- **Governing Section in Rev 1.1:** Section 5.12, Section 6.2 #21.
- **Adversarial Failure Scenario:** Audit events are committed to PostgreSQL immediately, but anchored to S3 Object Lock only once per hour. If a database administrator account is compromised at 14:15, the attacker can update rows created between 14:00 and 14:15, recompute the in-database hash chain, and commit the forged Merkle root to S3 at 15:00 without detection.
- **Concrete Evidence in Rev 1.1:** Section 5.12 specifies "hourly Merkle root anchoring to AWS S3 Object Lock".
- **Required Correction for Revision 1.2:**
  1. Specify configurable micro-anchoring intervals ($\le 5$ minutes) for enterprise tier tenants.
  2. Specify an out-of-process synchronous write to an immutable audit queue (e.g. AWS CloudWatch Logs with log group retention lock) at the moment of event creation.
  3. Frame audit security as **tamper-evident under defined trust assumptions**, not absolute immutability.
- **Residual Risk:** Low (bounded by the anchoring interval).

---

### ADV-40-06 (HIGH): Sandbox Profiles, Egress Restrictions, and Windows Hardening
- **Status:** **PARTIALLY CLOSED (Refinement Required)**
- **Governing Section in Rev 1.1:** Section 5.7 (Domain 7).
- **Adversarial Failure Scenario:** On a Windows development host, the runner executes `wsl.exe -d agentops-sandbox -- runsc --version`. The probe returns exit code 0. However, the default WSL2 configuration automatically mounts the host Windows filesystem under `/mnt/c/`. An untrusted tool running inside WSL2 that breaks out of the container process boundary can read host user files (`/mnt/c/Users/Bhavani/.ssh/`).
- **Concrete Evidence in Rev 1.1:** Section 5.7 defines the version check probe, but omits WSL2 `/etc/wsl.conf` hardening requirements.
- **Required Correction for Revision 1.2:** Mandate that Windows WSL2 sandbox environments enforce `/etc/wsl.conf` with `[automount] enabled = false` and `[interop] enabled = false`.
- **Residual Risk:** Low once WSL2 configuration hardening is validated.

---

### ADV-40-07 (HIGH): DAG Cycle Validation & Sibling Cancellation
- **Status:** **CLOSED**
- **Governing Section in Rev 1.1:** Section 5.2 (Domain 2).
- **Technical Evaluation:** Rev 1.1 incorporates Kahn's topological sort algorithm at workflow registration time, rejecting cyclic dependencies with `400 Bad Request`. It bounds total active sub-agents across the DAG tree to $\le 8$, specifies sibling cancellation token broadcast, and orders saga compensations in reverse chronological order based on `public.side_effect_records`.
- **Residual Risk:** Zero (fully specified).

---

### ADV-40-08 (MEDIUM): Database-Authoritative Lease Clock Accuracy
- **Status:** **CLOSED**
- **Governing Section in Rev 1.1:** Section 5.3 (Domain 3).
- **Technical Evaluation:** All lease expirations, renewals, and time comparisons evaluate `clock_timestamp()` on the PostgreSQL primary node. Workers evaluate relative durations returned by the database, eliminating vulnerability to host clock skew.
- **Residual Risk:** Zero.

---

### ADV-40-09 (MEDIUM): Tenant Memory Isolation & Poisoning Defenses
- **Status:** **CLOSED**
- **Governing Section in Rev 1.1:** Section 5.8 (Domain 8), Section 6.1 #18.
- **Technical Evaluation:** Mandates declarative list partitioning by `tenant_id` for `public.memory_records` with dedicated per-partition HNSW vector indices, preventing cross-tenant index bleeding. It separates `SYSTEM_FACTS` from `USER_OBSERVATIONS` and requires automated semantic filtering or human approval before promoting facts to long-term memory.
- **Residual Risk:** Zero.

---

### ADV-40-10 (LOW): Provider Residency Evidence & Routing Assurance
- **Status:** **CLOSED**
- **Governing Section in Rev 1.1:** Section 5.5 (Domain 5), Section 6.1 #16.
- **Technical Evaluation:** Explicitly acknowledges that runtime DNS/IP observations do not prove internal cloud provider processing or storage locations. Establishes a 4-tier provenance hierarchy, restricts unverified vendors to public/non-sensitive data, and mandates dedicated regional VPC endpoints (AWS PrivateLink) with TLS cert SAN verification for sovereign data.
- **Residual Risk:** Zero.

---

## 3. Register of Targeted Revision 1.1 Findings

| Finding ID | Severity | Section in Rev 1.1 | Technical Failure Scenario | Required Remediation in Revision 1.2 | Implementation Gating |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **REV11-01** | **HIGH** | Section 5.3 | Worker GC pause *after* pre-flight runway check causes stale execution of non-idempotent tools. | Mandate two-phase locking barrier for `NON_IDEMPOTENT_EXTERNAL` tools blocking lease takeover during in-flight dispatch. | Phase 4.2+ Blocked |
| **REV11-02** | **HIGH** | Section 6.1 & ER Diagram | Document claims "19-Entity Model" while defining 24 physical tables; ER diagram incomplete. | Reconcile documentation to canonical 24 physical-table catalogue; update ER diagram. | Phase 4.2+ Blocked |
| **REV11-03** | **MEDIUM** | Section 5.12 & Section 6.1 #14 | `interactive_approvals.nonce` is globally unique; CAS update query lacks tenant scoping. | Update CAS query to `WHERE tenant_id = :tenant_id AND nonce = :nonce`; composite unique constraint. | Phase 4.2+ Blocked |
| **REV11-04** | **MEDIUM** | Section 5.7 | WSL2 startup probe does not verify disabling host `/mnt/c` automounts and Windows interop. | Specify hardened `/etc/wsl.conf` with automount and interop disabled. | Phase 4.2+ Blocked |
| **REV11-05** | **MEDIUM** | Section 5.12 & Section 6.2 #21| 1-hour pre-anchoring window leaves audit logs vulnerable to local superuser tampering before S3 sync. | Define configurable anchoring interval ($\le 5$ min) and out-of-process audit queue. | Phase 4.2+ Blocked |

---

## 4. Canonical 24 Physical-Table Relational Inventory Matrix

Before Phase 4.2 Alembic DDL contracts can be authored, the physical database schema must be formally canonicalized into **24 discrete physical tables**:

| # | Physical Table Name | Architecture Domain | Primary Key | Tenant Key Enforcement | Composite Foreign Keys | Unique Constraints | RLS Enforcement |
| :-: | :--- | :--- | :--- | :--- | :--- | :--- | :---: |
| **1** | `public.tenants` | Control Plane | `id` | Root Entity | N/A | `UNIQUE (name)` | Superuser Only |
| **2** | `public.principals` | Control Plane | `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, id)` | Active RLS |
| **3** | `public.agents` | Control Plane | `(tenant_id, id, version)`| Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, id, version)` | Active RLS |
| **4** | `public.workflows` | Orchestration | `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, name, version)`| Active RLS |
| **5** | `public.workflow_nodes` | Orchestration | `(tenant_id, workflow_id, node_id)`| Composite PK| `(tenant_id, workflow_id) -> workflows`| `UNIQUE (tenant_id, workflow_id, node_id)`| Active RLS |
| **6** | `public.tasks` | Reliability | `(tenant_id, id)` | Composite PK | Composite FKs to principals, agents, workflows | `UNIQUE (tenant_id, id)` | Active RLS |
| **7** | `public.task_attempts` | Reliability | `(tenant_id, task_id, attempt_number)`| Composite PK| `(tenant_id, task_id) -> tasks` | `UNIQUE (tenant_id, task_id, attempt)`| Active RLS |
| **8** | `public.task_checkpoints`| Execution | `(tenant_id, task_id, turn_number)`| Composite PK| `(tenant_id, task_id) -> tasks` | `UNIQUE (tenant_id, task_id, turn)` | Active RLS |
| **9** | `public.task_fencing_tokens`| Reliability | `(tenant_id, task_id)` | Composite PK | `(tenant_id, task_id) -> tasks` | `UNIQUE (tenant_id, task_id)` | Active RLS |
| **10**| `public.tool_registrations`| Control Plane | `(tenant_id, id, version)`| Composite PK| `(tenant_id) -> tenants` | `UNIQUE (tenant_id, id, version)` | Active RLS |
| **11**| `public.tool_invocations`| Execution | `(tenant_id, id)` | Composite PK | Composite FKs to tasks, tool_registrations | `UNIQUE (tenant_id, id)` | Active RLS |
| **12**| `public.side_effect_records`| Reliability | `(tenant_id, id)` | Composite PK | `(tenant_id, tool_invocation_id) -> invocations`| `UNIQUE (tenant_id, tool_invocation_id)`| Active RLS |
| **13**| `public.idempotency_records`| Reliability | `(tenant_id, idempotency_key)`| Composite PK| `(tenant_id) -> tenants`, `tasks` | `UNIQUE (tenant_id, idempotency_key)`| Active RLS |
| **14**| `public.interactive_approvals`| Control Plane | `(tenant_id, id)` | Composite PK| `(tenant_id, task_id) -> tasks` | `UNIQUE (tenant_id, nonce)` | Active RLS |
| **15**| `public.approval_signatures`| Control Plane | `(tenant_id, approval_id, approver_id)`| Composite PK| `(tenant_id, approval_id) -> approvals`| `UNIQUE (tenant_id, approval_id, approver)`| Active RLS |
| **16**| `public.provider_deployments`| Control Plane | `(provider_id, model_id, deployment_id)`| Global/Tenant | Optional `(tenant_id) -> tenants` | `UNIQUE (provider, model, deploy)`| Hybrid RLS |
| **17**| `public.policies` | Control Plane | `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, name)` | Active RLS |
| **18**| `public.policy_versions`| Control Plane | `(tenant_id, policy_id, version)`| Composite PK| `(tenant_id, policy_id) -> policies` | `UNIQUE (tenant_id, policy_id, ver)` | Active RLS |
| **19**| `public.memory_records` | Execution | `(tenant_id, id)` | Declarative Partition| `(tenant_id, agent_id, ver) -> agents`| `UNIQUE (tenant_id, id)` | Physical Partition |
| **20**| `public.evaluation_datasets`| Observability | `(tenant_id, id, version)`| Composite PK| `(tenant_id) -> tenants` | `UNIQUE (tenant_id, name, version)`| Active RLS |
| **21**| `public.evaluation_runs`| Observability | `(tenant_id, id)` | Composite PK | `(tenant_id, dataset_id, ver) -> datasets`| `UNIQUE (tenant_id, id)` | Active RLS |
| **22**| `public.transactional_outbox`| Reliability | `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, id)` | Active RLS |
| **23**| `public.transactional_inbox`| Reliability | `(tenant_id, id)` | Composite PK | `(tenant_id) -> tenants` | `UNIQUE (tenant_id, message_id)` | Active RLS |
| **24**| `public.audit_events` | Observability | `id` | Tenant Column | `(tenant_id) -> tenants` | Append-Only Chained Ledger | Active RLS |

---

## 5. Implementation-Readiness Gate Evaluation

| Implementation Gate | Current Governance Status | Technical Blocker / Justification | Authorization Condition |
| :--- | :---: | :--- | :--- |
| **Phase 4.1 Rev 1.1 Architecture** | **CONDITIONALLY ACCEPTED** | 5 Targeted Findings (`REV11-01` to `REV11-05`) require Revision 1.2. | Remediate in Revision 1.2. |
| **Phase 4.2 Data Contracts (DDL)**| **STRICTLY BLOCKED** | DDL authoring prohibited until Revision 1.2 reconciles 24 physical tables. | Requires Revision 1.2 Independent Approval. |
| **Phase 4.3 Control/Orchestration** | **STRICTLY BLOCKED** | Dependent upon Phase 4.2 data contract approval. | Gated behind Phase 4.2. |
| **Phase 4.4 Execution Sandboxes** | **STRICTLY BLOCKED** | Dependent upon Phase 4.3; requires platform-specific validation. | Gated behind Phase 4.3. |
| **Stage 5 PostgreSQL Test Harness** | **STRICTLY UNAUTHORIZED** | Historical Phase 2.5 harness on port 54329 remains on standing hold. | Separate user authorization required. |

---

## 6. Final Recommendation & Governance Statement

$$\mathbf{RECOMMENDATION:}$$
**Do not authorize Phase 4.2 implementation or data-contract creation at this time.**  
Direct the authoring of **Revision 1.2 of the Master Architecture Specification**, resolving findings `REV11-01` through `REV11-05` and formally canonicalizing the 24 physical-table catalogue.

```
================================================================================
FINAL STATUS: MASTER ARCHITECTURE REVISION 1.1 SECOND REVIEW COMPLETE
================================================================================
PHASE 4.2 DATA CONTRACTS & RUNTIME IMPLEMENTATION REMAIN STRICTLY NOT AUTHORIZED
================================================================================
STANDING HOLDS ACTIVE: ARCHITECTURE V3.4.10 FROZEN | SQL CONTRACT REV 1.10 FROZEN
PORT 54329 TEST HARNESS STANDING HOLD | ZERO CODE MODIFICATIONS EXECUTED
================================================================================
```

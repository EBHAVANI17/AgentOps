# AgentOps 4.0 — Master Architecture Revision 1.1 Finding Remediation Matrix & Production Risk Register

**Document ID:** `AGENTOPS-4.0-REV-1.1-FINDING-REMEDIATION-MATRIX`  
**Target Specification:** [AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md)  
**Target Specification Hash:** `6f2bceeebbb03a74fec66881cfe5f15cfc7aef5d350edfb1b51606e775fdcf1f` (70,115 bytes, 924 lines)  
**Evaluation Role:** Principal Independent AI Infrastructure Architect & Adversarial Systems Auditor  
**Timestamp:** 2026-11-24T11:15:00+05:30  
**Operating Boundary:** `100% OFFLINE DOCUMENTATION-ONLY SPECIFICATION AND HARDENING`  
**Standing Invariants:** Architecture `V3.4.10` (**FROZEN**) | SQL Contract `Revision 1.10` (**FROZEN**) | Alembic Head `881bcb83d7fa` (**FROZEN**)  
**Runtime Authorizations:** PostgreSQL 16 (Port 54329) `STRICTLY UNAUTHORIZED` | Docker `NOT AUTHORIZED` | Phase 4.2+ Implementation `NOT AUTHORIZED`  

---

## 1. Executive Remediation Summary

This remediation matrix establishes the complete, evidence-backed resolution of all **10 formal adversarial findings** catalogued in [AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_INDEPENDENT_REVIEW.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_INDEPENDENT_REVIEW.md), incorporating the operator's advanced production hardening directives.

| Finding ID | Severity | Core Architectural Challenge | Remediation Status in Revision 1.1 | Governing Section in Rev 1.1 |
| :--- | :---: | :--- | :---: | :--- |
| **ADV-40-01** | **CRITICAL** | External side-effect fencing & stale-worker split-brain mutations | **RESOLVED & HARDENED** | Section 5.3 (Domain 3), Section 6.1 (#6, #9, #12) |
| **ADV-40-02** | **CRITICAL** | Cross-tenant reference leakage due to single-column foreign keys | **RESOLVED & HARDENED** | Section 6.1 (All Child Entities #2 to #19) |
| **ADV-40-03** | **CRITICAL** | Relational schema omits 8 foundational platform entities | **RESOLVED & HARDENED** | Section 6.1 (Complete 19-Entity Catalogue) |
| **ADV-40-04** | **HIGH** | Approval nonce replay vulnerability under concurrent presentation | **RESOLVED & HARDENED** | Section 5.12 (Domain 12), Section 6.1 (#14) |
| **ADV-40-05** | **HIGH** | Audit hash-chain vulnerability to database superuser tampering | **RESOLVED & HARDENED** | Section 5.12 (Domain 12), Section 6.2 (#21) |
| **ADV-40-06** | **HIGH** | Profile 2 sandbox missing Bubblewrap; network egress filtering gaps | **RESOLVED & HARDENED** | Section 5.7 (Domain 7) |
| **ADV-40-07** | **HIGH** | Multi-agent DAG cycle deadlocks & lack of sibling cancellation | **RESOLVED & HARDENED** | Section 5.2 (Domain 2) |
| **ADV-40-08** | **MEDIUM** | Distributed lease clock drift across worker nodes | **RESOLVED & HARDENED** | Section 5.3 (Domain 3), Section 6.1 (#6) |
| **ADV-40-09** | **MEDIUM** | Tenant vector memory bleeding & indirect prompt poisoning | **RESOLVED & HARDENED** | Section 5.8 (Domain 8), Section 6.1 (#18) |
| **ADV-40-10** | **LOW** | Static provider registry claiming runtime data residency | **RESOLVED & HARDENED** | Section 5.5 (Domain 5), Section 6.1 (#16) |

---

## 2. Exhaustive Finding Traceability & Remediation Details

### Finding ADV-40-01 (CRITICAL): External Side-Effect Fencing & Stale-Worker Mitigation
- **Adversarial Critique:** Monotonically increasing `fencing_token BIGINT` in `public.tasks` protects internal database state mutations only. If a worker pauses (e.g. 45s GC pause) after acquiring a lease, a second worker claims the task and executes. When Worker 1 wakes up, it dispatches an outbound HTTP mutation to an external non-relational API (e.g. Stripe or Twilio), causing a duplicate real-world mutation before failing its subsequent database update.
- **Remediated Architecture in Rev 1.1 (Section 5.3):**
  1. *Conceptual Demarcation:* Disentangled 6 distinct concepts: Database Fencing, Downstream Fencing, Idempotency/Deduplication, Action Reconciliation, Unknown Outcomes, and Saga Compensation. Explicitly stated that universal exactly-once execution for arbitrary external APIs is mathematically impossible and rejected as an explicit non-goal.
  2. *Pre-Flight Lease Runway Check:* Workers must execute an atomic SQL check immediately before opening an external network socket:
     `SELECT (lease_expires_at - clock_timestamp()) AS runway WHERE id = :task_id AND fencing_token = :worker_token;`
     If `runway < (tool_timeout + 5s)`, dispatch is aborted immediately.
  3. *Downstream Fencing & Idempotency Key Derivation:* All outbound tool requests generate a deterministic idempotency key incorporating `(task_id, turn_number, tool_name, payload_digest)`.
  4. *Non-Idempotent Tool Locking Barrier:* Tools lacking native idempotency are flagged as `NON_IDEMPOTENT_HIGH_RISK`, requiring an exclusive distributed lock row in `public.task_fencing_tokens` that blocks all other workers until receipt confirmation.
- **Measurable Acceptance Criteria:** AC-03 (Split-brain injection tests confirm zero duplicate outbound requests under simulated 45s worker pause).

---

### Finding ADV-40-02 (CRITICAL): Composite Tenant Foreign Keys & Complete Tenant Isolation
- **Adversarial Critique:** In Rev 1.0, child tables used simple foreign keys (e.g. `principal_id REFERENCES public.principals(id)`). Because `principals` has composite identity `(tenant_id, id)`, an attacker or buggy API could forge a task where `tenant_id = 'Tenant-A'` and `principal_id = 'user-from-tenant-b'`, succeeding at the database constraint level.
- **Remediated Architecture in Rev 1.1 (Section 6.1):**
  1. *Composite Foreign Keys on All 19 Entities:* Every child table enforces `FOREIGN KEY (tenant_id, parent_id) REFERENCES parent(tenant_id, id)`.
  2. *Tenant-Scoped Unique Constraints:* All parent tables define `CONSTRAINT uq_entity_tenant UNIQUE (tenant_id, id)`.
  3. *Defense-in-Depth RLS:* Every table enforces `tenant_id = current_setting('app.current_tenant_id', true)`.
  4. *Negative Cross-Tenant Security Tests:* Automated test suite attempts inserting cross-tenant combinations, verifying fail-closed relational rejections.
- **Measurable Acceptance Criteria:** AC-01 (100% of tenant-owned child tables have composite foreign keys; cross-tenant references fail with foreign key violation).

---

### Finding ADV-40-03 (CRITICAL): Missing Relational Platform Entities
- **Adversarial Critique:** Rev 1.0 Section 9.1 listed 11 tables but omitted 8 essential entities required by the 12 domains: workflows, workflow nodes, provider deployments, policies, policy versions, approval signatures, memory records, evaluation runs/datasets, and transactional inbox.
- **Remediated Architecture in Rev 1.1 (Section 6.1 & 6.2):**
  Provided full schema specifications for all **19 core platform entities plus 2 transactional infrastructure entities**:
  1. `public.tenants` (Root boundary)
  2. `public.principals` (Users, service accounts)
  3. `public.agents` (Versioned agent definitions)
  4. `public.workflows` (DAG definitions)
  5. `public.workflow_nodes` (DAG steps and barriers)
  6. `public.tasks` (Authoritative task state)
  7. `public.task_attempts` (Worker assignment logs)
  8. `public.task_checkpoints` (Turn rehydration snapshots)
  9. `public.task_fencing_tokens` (Distributed lease tokens)
  10. `public.tool_registrations` (Tool manifests and hashes)
  11. `public.tool_invocations` (Decoupled execution logs)
  12. `public.side_effect_records` (External mutations)
  13. `public.idempotency_records` (Deduplication ledger)
  14. `public.interactive_approvals` (Approval holds)
  15. `public.approval_signatures` (Quorum signature ledger)
  16. `public.provider_deployments` (Residency metadata)
  17. `public.policies` & `policy_versions` (ABAC Rego versions)
  18. `public.memory_records` (Partitioned vector memory)
  19. `public.evaluation_runs` & `datasets` (Quality benchmarks)
  20. `public.transactional_outbox` & `inbox` (Atomic event delivery)
  21. `public.audit_events` (Cryptographic audit chain)
- **Measurable Acceptance Criteria:** AC-02 (All entities have complete DDL definitions, primary keys, composite foreign keys, unique constraints, and indexes).

---

### Finding ADV-40-04 (HIGH): Atomic Approval Nonce Concurrency & Replay Protection
- **Adversarial Critique:** Stating that `nonce UNIQUE` permanently eliminates replay attacks is false. A UNIQUE constraint blocks duplicate row insertion, but does not provide atomic single-use consumption semantics under concurrent worker requests without an explicit atomic CAS update.
- **Remediated Architecture in Rev 1.1 (Section 5.12, Section 6.1 #14):**
  Mandated atomic single-transaction SQL CAS:
  ```sql
  UPDATE public.interactive_approvals
  SET status = 'CONSUMED',
      consumed_at = clock_timestamp(),
      decided_by = :approver_id,
      decision = :decision,
      decision_token = :signed_token
  WHERE nonce = :nonce 
    AND status = 'ISSUED' 
    AND expires_at > clock_timestamp()
  RETURNING id;
  ```
  If 0 rows are updated, the request is rejected with `409 Conflict (NONCE_ALREADY_CONSUMED_OR_EXPIRED)`.
- **Measurable Acceptance Criteria:** AC-04 (Concurrent presentation of the same nonce across 20 threads results in exactly 1 success and 19 deterministic `409 Conflict` errors).

---

### Finding ADV-40-05 (HIGH): Audit Hash-Chain Integrity & External WORM Anchoring
- **Adversarial Critique:** A SHA-256 hash chain stored in standard PostgreSQL tables is tamper-evident against unprivileged users, but trivially mutable by a database superuser or SQL injection attacker who can rewrite rows and recompute hashes sequentially.
- **Remediated Architecture in Rev 1.1 (Section 5.12, Section 6.2 #21):**
  1. *RFC 8785 Canonicalization:* Event payloads are formatted deterministically (JCS) before hashing.
  2. *Database Triggers & Grant Revocation:* `UPDATE` and `DELETE` privileges are revoked from all application and migration roles. A trigger raises an uncatchable exception on mutation attempts.
  3. *External WORM Anchoring:* An hourly background cron task calculates the Merkle root of recent audit hashes and commits the root to an external **AWS S3 Object Lock bucket in Compliance Mode** with RFC 3161 cryptographic timestamping.
- **Measurable Acceptance Criteria:** AC-05 (Simulated superuser table rewrite is detected by external Merkle root mismatch during periodic audit validation).

---

### Finding ADV-40-06 (HIGH): Sandbox Threat Models, Bubblewrap, and Network Restrictions
- **Adversarial Critique:** Profile 2 lacked a Bubblewrap specification. The network egress policy lacked explicit IPv4/IPv6, DNS rebinding, redirect, and internal subnet filtering rules, risking SSRF and cloud metadata theft.
- **Remediated Architecture in Rev 1.1 (Section 5.7):**
  1. *Bubblewrap (`bwrap`) Profile 2 Specification:* Specified private user namespaces, pivot-root, read-only `/`, tmpfs `/tmp`, and dropped capabilities.
  2. *Comprehensive Network Drop Rules:* Dropped `169.254.169.254` (metadata), `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16` (RFC 1918), `127.0.0.0/8` (loopback), and IPv6 link-local/unique-local (`fe80::/10`, `fc00::/7`).
  3. *DNS Rebinding & Redirect Defense:* Egress HTTP proxy pre-resolves DNS and blocks redirects (`follow_redirects=False`).
  4. *Windows Fail-Closed Health Probe:* Runner manager executes `wsl.exe -d agentops-sandbox -- runsc --version`; if it fails, bare Windows fails closed.
- **Measurable Acceptance Criteria:** AC-06 (Egress probe attempts to `169.254.169.254` and RFC 1918 IPs in Profile 2 and 3 sandboxes are dropped with connection timeout).

---

### Finding ADV-40-07 (HIGH): DAG Cycle Validation & Sibling Cancellation Propagation
- **Adversarial Critique:** The orchestration plane lacked a concrete DAG cycle validation algorithm and lacked sibling cancellation mechanics upon partial branch failure.
- **Remediated Architecture in Rev 1.1 (Section 5.2):**
  1. *Kahn's Topological Sort Algorithm:* Implemented at workflow registration time; cyclic submissions rejected with `400 Bad Request`.
  2. *Global Concurrency Ceiling:* Capped total active sub-agents across workflow tree at $\le 8$.
  3. *Sibling Cancellation Token Broadcast:* When any node encounters terminal failure, cancellation tokens immediately broadcast to all running sibling nodes.
  4. *Reverse Chronological Saga Compensation:* Compensating steps execute in reverse order of confirmed side effects.
- **Measurable Acceptance Criteria:** AC-07 (Submitting a cyclic graph $A 	o B 	o A$ fails registration; simulating branch failure halts sibling agents within 500ms).

---

### Finding ADV-40-08 (MEDIUM): Database-Authoritative Lease Clock Accuracy
- **Adversarial Critique:** Lease renewals evaluated host system time, creating split-brain vulnerabilities under NTP clock drift.
- **Remediated Architecture in Rev 1.1 (Section 5.3):**
  All lease queries evaluate PostgreSQL primary `clock_timestamp()`. Worker nodes calculate remaining intervals from the returned database duration, never host clocks.
- **Measurable Acceptance Criteria:** AC-08 (Injecting 60s host clock skew does not cause premature lease expiration or split-brain claims).

---

### Finding ADV-40-09 (MEDIUM): Tenant Vector Memory Partitioning & Poisoning Defenses
- **Adversarial Critique:** Global vector indices with metadata post-filtering leak information via timing side-channels and degrade recall. Untrusted user facts can poison long-term memory.
- **Remediated Architecture in Rev 1.1 (Section 5.8, Section 6.1 #18):**
  1. *Declarative List Partitioning in `pgvector`:* `public.memory_records` partitioned by `tenant_id`, guaranteeing physical HNSW index isolation.
  2. *Memory Poisoning Defenses:* Separates `SYSTEM_FACTS` from `USER_OBSERVATIONS`; mandates automated semantic filtering or human approval before long-term memory promotion.
- **Measurable Acceptance Criteria:** AC-09 (Vector search queries execute strictly against the tenant's partition; user observations cannot overwrite system instructions).

---

### Finding ADV-40-10 (LOW): Realistic Provider Residency Attestation
- **Adversarial Critique:** Claiming that runtime DNS/IP observations prove data processing location is technically indefensible for multi-region cloud providers.
- **Remediated Architecture in Rev 1.1 (Section 5.5, Section 6.1 #16):**
  1. *Realistic Provenance Qualification:* Explicitly acknowledged that IP/DNS observations cannot prove internal cloud cluster routing.
  2. *Four-Tier Hierarchy:* Classified into Cryptographic Attestations, Independent Audit Reports (SOC 2), Contractual SLAs, and Unverified Vendor Claims.
  3. *Fail-Closed Routing:* Sovereign/confidential data strictly blocks unverified vendors; mandates dedicated regional VPC endpoints (AWS PrivateLink) with TLS cert SAN matching.
- **Measurable Acceptance Criteria:** AC-10 (Sovereign tenant routing to an unverified provider raises `403 FORBIDDEN: DATA_RESIDENCY_VIOLATION`).

---

## 3. Additional Production Architecture Risk Register

| Risk ID | Production Risk Category | Technical Hazard | Architected Defense in Rev 1.1 | Verification Requirement |
| :--- | :--- | :--- | :--- | :--- |
| **RISK-41-01** | **Financial Denial-of-Wallet** | Agent enters high-turn reasoning loop consuming 128k tokens per turn. | Real-time budget velocity breakers: consuming $>50\%$ budget in 3 turns halts execution immediately. | Unit test simulating 3 runaway turns triggers `BUDGET_VELOCITY_BREACH`. |
| **RISK-41-02** | **Cascading Provider Outages** | Cloud LLM provider latency spikes cause worker thread starvation. | Netflix Hystrix-style circuit breaker opens after $50\%$ errors over 20 calls, failing fast for 30s. | Fault-injection test verifies circuit opens and returns fast `503`. |
| **RISK-41-03** | **Worker Rolling Drain Loss** | Kubernetes deployment rolling restart kills worker mid-turn. | SIGTERM trap halts claims, grants 20s drain, or writes emergency suspension checkpoint. | Pod SIGTERM simulation confirms clean suspension without orphaned leases. |
| **RISK-41-04** | **Second-Order Prompt Injection**| Compromised tool outputs malicious instructions into context. | Structured `ToolExecutionOutput` schema parsing and text sanitization before context injection. | Mock tool returning injection payload is neutralized before prompt assembly. |
| **RISK-41-05** | **Regressive Prompt Deployments**| System prompt tweak degrades safety or jailbreak resistance. | Hard release gate: zero regressions allowed on safety benchmark ($0.0\%$ violation rate required). | CI/CD eval harness blocks deployment if safety score drops below $100\%$. |

---

## 4. Phase Reconciliation and Roadmap Mapping

```mermaid
flowchart LR
    subgraph Baselines["Frozen Baselines"]
        B1["Phase 2.5 Harness (V3.4.10 / Rev 1.10)"]
        B2["Alembic Head: 881bcb83d7fa"]
    end

    subgraph DesignPhases["Architecture & Review Phases"]
        D1["Phase 3.0: Transport Schemas (Passed)"]
        D2["Phase 3.1: Ephemeral Runtime (Rev 1.2)"]
        D3["Phase 4.1: Master Architecture Rev 1.0 (Cond. Accepted)"]
        D4["Phase 4.1 Rev 1.1 (CURRENT): Spec Remediation"]
        D5["Phase 4.1 Rev 1.1 Second Review (Pending)"]
    end

    subgraph GatedPhases["Gated Implementation Phases"]
        G1["Phase 4.2: Relational Data Contracts (Alembic DDL)"]
        G2["Phase 4.3: Control & Orchestration Planes"]
        G3["Phase 4.4: Execution Engine & Sandboxes"]
        G4["Phase 4.5: Reliability & Reconciler"]
        G5["Phase 4.6: Observability & Hardening"]
    end

    Baselines --> D1
    D1 --> D2
    D2 --> D3
    D3 --> D4
    D4 --> D5
    D5 -.->|Requires Formal Authorization| G1
    G1 -.-> G2
    G2 -.-> G3
    G3 -.-> G4
    G4 -.-> G5
```

---

## 5. Final Governance Statement

```
================================================================================
FINAL STATUS: MASTER ARCHITECTURE REVISION 1.1 REMEDIATION MATRIX COMPLETE
================================================================================
INDEPENDENT ADVERSARIAL REVIEW REQUIRED — IMPLEMENTATION NOT AUTHORIZED
================================================================================
STANDING HOLDS ACTIVE: ARCHITECTURE V3.4.10 FROZEN | SQL CONTRACT REV 1.10 FROZEN
PORT 54329 TEST HARNESS STANDING HOLD | ZERO CODE MODIFICATIONS EXECUTED
================================================================================
```

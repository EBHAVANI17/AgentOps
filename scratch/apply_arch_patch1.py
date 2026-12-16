import os

file_path = r"agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Update Header / Chronology
old_header = """# AgentOps 4.0 — Authoritative Enterprise Master Architecture Specification
## Consolidated Production Architecture Target — Day 2 Architecture Consolidation

> [!IMPORTANT]
> ### FORMAL GOVERNANCE STATUS: CONSOLIDATED PRODUCTION ARCHITECTURE TARGET
> - **Product Positioning:** Advanced Frontier-Grade AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure.
> - **Architecture State:** **CONSOLIDATED MASTER ARCHITECTURE SPECIFICATION (DAY 2)**. This document consolidates all accepted architectural decisions and resolves findings `AUDIT3-01` through `AUDIT3-04`. It specifies the future enterprise target and does **not** modify, supersede, or silently replace frozen historical baselines."""

new_header = """# AgentOps 4.0 — Authoritative Enterprise Master Architecture Specification
## Consolidated Production Architecture Target — Day 3.1 Acceptance Hardening

> [!IMPORTANT]
> ### FORMAL GOVERNANCE STATUS: CONSOLIDATED PRODUCTION ARCHITECTURE TARGET
> - **Product Positioning:** Advanced Frontier-Grade AI Agent Governance, Orchestration, Execution, and Reliability Infrastructure.
> - **Architecture State:** **AUTHORITATIVE MASTER ARCHITECTURE SPECIFICATION (DAY 3.1 ACCEPTANCE HARDENING — 24 NOVEMBER 2026)**. This document consolidates all accepted architectural decisions and resolves all adversarial findings. It specifies the enterprise target architecture and does **not** modify, supersede, or silently replace frozen historical baselines.
> - **Chronology & Evaluation Date:** Executed and assessed on **24 November 2026**. Sprint target completion remains **Sunday, 29 November 2026**."""

assert old_header in content, "old_header not found"
content = content.replace(old_header, new_header)
print("Updated header successfully")

# 2. Update Lineage diagram
old_lineage = """    P41_DAY2["Phase 4.1 Day 2 (CURRENT): Consolidated Authoritative Master Architecture<br/>[STATUS: AUDIT3-01 TO AUDIT3-04 RESOLVED | SPRINT FREEZE TARGET: 29 NOV 2026]"] -.-> P42"""
new_lineage = """    P41_DAY3["Phase 4.1 Day 3.1 (CURRENT - 24 Nov 2026): Authoritative Master Architecture<br/>[STATUS: ACCEPTANCE HARDENED | SPRINT FREEZE TARGET: 29 NOV 2026]"] -.-> P42"""
assert old_lineage in content, "old_lineage not found"
content = content.replace(old_lineage, new_lineage)
print("Updated lineage successfully")

# 3. Update Section 5.3.1 & 5.3.2 to explicitly distinguish database CAS from downstream external system fencing
old_sec531 = """#### 5.3.1 Repudiation of Unsafe Database Locking Over External Calls (ADV-40-01, REV11-01, ADR-10)
The platform explicitly repudiates holding database transactions or row-level locks open across arbitrary third-party network calls. Holding database locks across external APIs causes connection pool exhaustion, database deadlocks, and worker starvation, and fundamentally cannot prevent an external API from processing a request if the worker crashes after dispatch.

#### 5.3.2 Capability-Based Downstream Execution Matrix
External tool executions are classified into one of four capability profiles, each governing exact dispatch, retry, and recovery behavior:"""

new_sec531 = """#### 5.3.1 Repudiation of Unsafe Database Locking & Distinction Between DB CAS and External Fencing (ADV-40-01, REV11-01, ADR-10)
The platform explicitly repudiates holding database transactions or row-level locks open across arbitrary third-party network calls. Holding database locks across external APIs causes connection pool exhaustion, database deadlocks, and worker starvation.

**Fundamental Architectural Distinction: Database CAS vs External Downstream Fencing:**
It is critical to distinguish internal database lease fencing from external downstream side-effect fencing:
1. *Internal Database CAS Fencing:* Enforced via PostgreSQL queries verifying `fencing_token = :fencing_token AND lease_expires_at > clock_timestamp()`. This guarantees that a stale worker whose lease expired cannot mutate internal platform state, commit checkpoint records, or advance workflow execution.
2. *Downstream External Execution Hazard:* Database CAS **cannot prevent an already-dispatched external HTTP/gRPC request from executing on a third-party server**. If Worker 1 passes pre-flight checks, dispatches a payment request to an external unversioned REST API, and then suffers a 45-second network partition or GC pause, Worker 2 will legitimately claim the task lease via database CAS. However, the external API will still process Worker 1's request.
3. *Downstream Protection Boundary:* Downstream duplicate prevention **cannot be solved by database CAS alone**. It depends entirely on downstream capability profiles (fencing support, idempotency support, or fail-closed anti-retry reconciliation). Under no circumstances does the platform claim that database CAS alone prevents stale external side effects.

#### 5.3.2 Capability-Based Downstream Execution Matrix
External tool executions are classified into one of four capability profiles, each governing exact dispatch, retry, and recovery behavior:"""

assert old_sec531 in content, "old_sec531 not found"
content = content.replace(old_sec531, new_sec531)
print("Updated Section 5.3.1 successfully")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)

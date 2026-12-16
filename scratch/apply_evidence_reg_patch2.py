file_path = r"agentops-platform/docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# 1. Update Header / Chronology
old_hdr = """# AgentOps 4.0 — Validation and Evidence Register
## Comprehensive Truth Register & Evidence Traceability — Day 3 Acceptance Assessment

**Document ID:** `AGENTOPS-4.0-VALIDATION-AND-EVIDENCE-REGISTER`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 3 of Six-Day Architecture Acceptance Sprint (26 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

new_hdr = """# AgentOps 4.0 — Validation and Evidence Register
## Comprehensive Truth Register & Evidence Traceability — Day 3.1 Acceptance Hardening

**Document ID:** `AGENTOPS-4.0-VALIDATION-AND-EVIDENCE-REGISTER`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 3.1 Acceptance Hardening (24 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

assert old_hdr in content, "old_hdr not found"
content = content.replace(old_hdr, new_hdr)
print("Updated Evidence Register Header")

# 2. Update Table Rows
old_rows = """| **Worker Claim CTE** | Atomic monotonic token advance| **REQUIRES DATABASE CONTRACT EVOLUTION** | Section 5.3.3 & ADR-11 | Atomic CTE advancing `task_fencing_tokens` and synchronizing `tasks.fencing_token`; positive filter predicate | Phase 4.2 & 4.5 Authorization |
| **JCS Idempotency Preimage**| Delimiter-safe key derivation| **DOCUMENTED APPLICATION-LEVEL DESIGN** | Section 5.3.4 & ADR-12 | Versioned RFC 8785 canonical JSON preimage object; pre-dispatch schema argument normalization; anti-replay on expired retention | Phase 4.2 & 4.5 Authorization |
| **Fencing Token CAS** | Distributed coordination | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.task_fencing_tokens` | Relational table & monotonic generation DDL unbuilt | Phase 4.2 Authorization Required |
| **Transactional Outbox**| Guaranteed event delivery| **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.transactional_outbox/inbox` | Relational tables & DDL migrations unbuilt | Phase 4.2 Authorization Required |
| **Interactive Approvals**| Tenant-scoped quorums | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.interactive_approvals` | Relational table & DDL migrations unbuilt | Phase 4.2 Authorization Required |
| **Partitioned pgvector**| Long-term agent memory | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.memory_records` | Partitioned DDL & HNSW indices unbuilt | Phase 4.2 Authorization Required |
| **Kahn DAG Engine** | Workflow orchestration | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.2 Specification | Engine unbuilt; topological validator unbuilt | Phase 4.3 Authorization Required |
| **OPA ABAC Runner** | Policy governance | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.10 Specification | Embedded Rego/WASM evaluator unbuilt | Phase 4.3 Authorization Required |
| **Sovereignty Router** | Geo-residency routing | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.4 Specification | Multi-model router & cascade unbuilt | Phase 4.4 Authorization Required |
| **Side-Effect Reconciler**| Uncertain state recovery| **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.3 Profile 4 | Background reconciliation daemon unbuilt | Phase 4.5 Authorization Required |
| **Continuous Eval** | Benchmarking harness | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.12 Specification | Benchmark suite and synthetic judge unbuilt | Phase 4.6 Authorization Required |
| **gVisor Container** | Linux micro-container | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.1 (Profile A) | Linux kernel `runsc` daemon required; Windows fails closed | Phase 4.4 External Dependency |
| **Trusted GPU Sandbox** | Hardened Bubblewrap profile | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.1 (Profile B)| Static allowlisted host binary + verified model weights; minimal `--dev-bind /dev/nvidia0`; network revoked (`--unshare-net`) | Phase 4.4 External Dependency |
| **Hardened WSL2 Profile**| Windows dev sandbox | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.2 Specification | Hardened `/etc/wsl.conf` profile requiring external check | Phase 4.4 External Dependency |
| **9-Step WORM Anchoring**| S3 Compliance Mode | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.12.1 & ADR-09 | Full-object SHA-256 (`x-amz-checksum-sha256`); rejection of multipart ETags; `O_SYNC` `AnchorReceipt`; 90% WAL buffer admission shedding (503 RFC 7807) | Phase 4.6 External Dependency |"""

new_rows = """| **Worker Claim CTE** | Atomic token & resume protocol| **REQUIRES DATABASE CONTRACT EVOLUTION** | Section 5.3.3 & ADR-11 | Atomic CTE advancing `task_fencing_tokens` and synchronizing `tasks.fencing_token`; dual positive predicate (`CLEAN_START`+`NOT_STARTED` or `RESUMING_IN_FLIGHT`+`COMMITTED`) | Phase 4.2 & 4.5 Authorization |
| **JCS Idempotency Preimage**| Delimiter-safe key derivation| **DOCUMENTED APPLICATION-LEVEL DESIGN** | Section 5.3.4 & ADR-12 | Versioned RFC 8785 canonical JSON preimage object; schema-governed field-specific normalization; identical effective arguments for policy/dispatch; anti-replay on expired retention | Phase 4.2 & 4.5 Authorization |
| **Fencing Token CAS** | Distributed coordination | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.task_fencing_tokens` | Relational table & monotonic generation DDL unbuilt | Phase 4.2 Authorization Required |
| **Transactional Outbox**| Guaranteed event delivery| **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.transactional_outbox/inbox` | Relational tables & DDL migrations unbuilt | Phase 4.2 Authorization Required |
| **Interactive Approvals**| Tenant-scoped quorums | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.interactive_approvals` | Relational table & DDL migrations unbuilt | Phase 4.2 Authorization Required |
| **Partitioned pgvector**| Long-term agent memory | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.memory_records` | Partitioned DDL & HNSW indices unbuilt | Phase 4.2 Authorization Required |
| **Kahn DAG Engine** | Workflow orchestration | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.2 Specification | Engine unbuilt; topological validator unbuilt | Phase 4.3 Authorization Required |
| **OPA ABAC Runner** | Policy governance | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.10 Specification | Embedded Rego/WASM evaluator unbuilt | Phase 4.3 Authorization Required |
| **Sovereignty Router** | Geo-residency routing | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.4 Specification | Multi-model router & cascade unbuilt | Phase 4.4 Authorization Required |
| **Side-Effect Reconciler**| Uncertain state recovery| **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.3 Profile 4 | Background reconciliation daemon unbuilt | Phase 4.5 Authorization Required |
| **Continuous Eval** | Benchmarking harness | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.12 Specification | Benchmark suite and synthetic judge unbuilt | Phase 4.6 Authorization Required |
| **gVisor Container** | Linux micro-container | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.1 (Profile A) | Linux kernel `runsc` daemon required; Windows fails closed | Phase 4.4 External Dependency |
| **Trusted GPU Sandbox** | Hardened Bubblewrap profile | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.1 (Profile B)| Static allowlisted host binary + verified model weights; external cgroup v2 supervisor; minimal character devices (`/dev/nvidia0`, `/dev/nvidiactl`, `/dev/nvidia-uvm`); network revoked (`--unshare-net`) | Phase 4.4 External Dependency |
| **Hardened WSL2 Profile**| Windows dev sandbox | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.2 Specification | Hardened `/etc/wsl.conf` profile requiring external check | Phase 4.4 External Dependency |
| **9-Step WORM Anchoring**| S3 Compliance Mode | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.12.1 & ADR-09 | Full-object SHA-256 (`x-amz-checksum-sha256`); rejection of multipart ETags; `O_SYNC` `AnchorReceipt`; host/disk loss disaster recovery model; 90% WAL buffer admission shedding (503 RFC 7807) | Phase 4.6 External Dependency |"""

assert old_rows in content, "old_rows not found"
content = content.replace(old_rows, new_rows)
print("Updated Evidence Register Rows")

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("Evidence register updated successfully")

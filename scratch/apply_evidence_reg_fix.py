file_path = r"agentops-platform/docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md"

with open(file_path, "r", encoding="utf-8") as f:
    content = f.read()

# Replace header and matrix
old_header = """# AgentOps 4.0 — Validation and Evidence Register
## Comprehensive Truth Register & Evidence Traceability — Day 2 Consolidation

**Document ID:** `AGENTOPS-4.0-VALIDATION-AND-EVIDENCE-REGISTER`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 2 of Six-Day Architecture Acceptance Sprint (25 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

new_header = """# AgentOps 4.0 — Validation and Evidence Register
## Comprehensive Truth Register & Evidence Traceability — Day 3 Acceptance Assessment

**Document ID:** `AGENTOPS-4.0-VALIDATION-AND-EVIDENCE-REGISTER`  
**Governing Specification:** [AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md)  
**Sprint Calendar:** Day 3 of Six-Day Architecture Acceptance Sprint (26 November 2026)  
**Target Completion:** Sunday, 29 November 2026"""

assert old_header in content, "old_header not found"
content = content.replace(old_header, new_header)

old_mat_slice = """| **Worker Claim Predicate**| Atomic task eligibility| **REQUIRES DATABASE CONTRACT EVOLUTION** | Section 5.3.3 & ADR-11 | State matrix specified; exclusion query unbuilt | Phase 4.2 & 4.5 Authorization |
| **Logical Invocation ID**| Idempotency scope | **DOCUMENTED APPLICATION-LEVEL DESIGN** | Section 5.3.4 & ADR-12 | Preimage formula specified; separated from attempt ID | Phase 4.2 & 4.5 Authorization |
| **Fencing Token CAS** | Distributed coordination | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.task_fencing_tokens` | Relational table & DDL migrations unbuilt | Phase 4.2 Authorization Required |
| **Transactional Outbox**| Guaranteed event delivery| **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.transactional_outbox/inbox` | Relational tables & DDL migrations unbuilt | Phase 4.2 Authorization Required |
| **Interactive Approvals**| Tenant-scoped quorums | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.interactive_approvals` | Relational table & DDL migrations unbuilt | Phase 4.2 Authorization Required |
| **Partitioned pgvector**| Long-term agent memory | **REQUIRES DATABASE CONTRACT EVOLUTION** | `public.memory_records` | Partitioned DDL & HNSW indices unbuilt | Phase 4.2 Authorization Required |
| **Kahn DAG Engine** | Workflow orchestration | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.2 Specification | Engine unbuilt; topological validator unbuilt | Phase 4.3 Authorization Required |
| **OPA ABAC Runner** | Policy governance | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.10 Specification | Embedded Rego/WASM evaluator unbuilt | Phase 4.3 Authorization Required |
| **Sovereignty Router** | Geo-residency routing | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.4 Specification | Multi-model router & cascade unbuilt | Phase 4.4 Authorization Required |
| **Side-Effect Reconciler**| Uncertain state recovery| **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.3 Profile 4 | Background reconciliation daemon unbuilt | Phase 4.5 Authorization Required |
| **Continuous Eval** | Benchmarking harness | **PROPOSED FUTURE INFRASTRUCTURE** | Section 5.12 Specification | Benchmark suite and synthetic judge unbuilt | Phase 4.6 Authorization Required |
| **gVisor Container** | Linux micro-container | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.1 (Profile A) | Linux kernel `runsc` daemon required; Windows fails closed | Phase 4.4 External Dependency |
| **Bubblewrap Sandbox** | Namespace isolation | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.1 (Profile B - Trusted GPU)| Linux user namespace configuration required; no net access | Phase 4.4 External Dependency |
| **Hardened WSL2 Profile**| Windows dev sandbox | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.6.2 Specification | Hardened `/etc/wsl.conf` profile requiring external check | Phase 4.4 External Dependency |
| **9-Step WORM Anchoring**| S3 Compliance Mode | **REQUIRES EXTERNAL PLATFORM VALIDATION**| Section 5.12.1 & ADR-09 | External AWS S3 Object Lock bucket & TSA token required | Phase 4.6 External Dependency |"""

new_mat_slice = """| **Worker Claim CTE** | Atomic monotonic token advance| **REQUIRES DATABASE CONTRACT EVOLUTION** | Section 5.3.3 & ADR-11 | Atomic CTE advancing `task_fencing_tokens` and synchronizing `tasks.fencing_token`; positive filter predicate | Phase 4.2 & 4.5 Authorization |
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

assert old_mat_slice in content, "old_mat_slice not found"
content = content.replace(old_mat_slice, new_mat_slice)

with open(file_path, "w", encoding="utf-8") as f:
    f.write(content)
print("Updated AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md successfully")

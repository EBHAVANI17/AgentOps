# AgentOps Phase 3.1 Revision 1.2 — Residual Correction Report (`G3R-01` through `G3R-09`)

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> - **Architecture Baseline:** `V3.4.10 — FROZEN`
> - **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`
> - **Alembic Head:** `881bcb83d7fa (4 migrations preserved, unexecuted)`
> - **Phase 3.2 Runtime Implementation:** `STRICTLY UNAUTHORIZED / BLOCKED`
> - **Phase 4 Database Schema Evolution:** `STRICTLY UNAUTHORIZED / DEFERRED`
> - **Stage 5 Live PostgreSQL Test Harness (Port 54329):** `STRICTLY UNAUTHORIZED — STANDING HOLD`
> - **Gate 3 Status:** `NOT ACCEPTED` — Documentation corrections applied; independent Gate 3 re-review and operator sign-off remain pending.

---

## 1. Executive Outcome

The operator-authorized, documentation-only residual correction pass for findings **`G3R-01` through `G3R-09`** from [PHASE_3_1_REV_1_2_GATE_3_RE_REVIEW_REPORT.md](file:///C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e/PHASE_3_1_REV_1_2_GATE_3_RE_REVIEW_REPORT.md) has been completed across all three canonical Phase 3.1 Revision 1.2 deliverables:

1. [PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md)
2. [PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md)
3. [PHASE_3_1_REV_1_2_FINAL_RECONCILIATION_REPORT.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_REV_1_2_FINAL_RECONCILIATION_REPORT.md)

**Gate 3 is NOT accepted by this correction pass.** All 9 residual defects are classified as `DOCUMENTATION CORRECTED` (pending independent Gate 3 re-review) or `NOT VERIFIABLE FROM DOCUMENTATION` where OS/kernel/runtime verification is required in Stage 5. Both prior independent review reports (`PHASE_3_1_REV_1_2_GATE_3_INDEPENDENT_ADVERSARIAL_REVIEW.md` and `PHASE_3_1_REV_1_2_GATE_3_RE_REVIEW_REPORT.md`) remain unmodified.

---

## 2. `G3R-01`–`G3R-09` Correction Table

| ID | Severity | Summary of Defect | Documentation Correction Applied | Disposition |
| :--- | :---: | :--- | :--- | :--- |
| **G3R-01** | Critical | RLS/frozen SQL Contract incompatibility (`app.current_tenant_id`, `agentops_app`/`agentops_admin`, `::uuid`, `asyncpg` vs sync `psycopg`, wrong citation). | Corrected GUC to `app.tenant_id` (Alembic tables) and added explicit dual-GUC boundary with `agentops.authenticated_tenant` (SQL Rev 1.10). Corrected roles to `agentops_runtime`, `agentops_db_owner`, and `agentops_migrator`. Removed `::uuid` cast. Distinguished current sync `psycopg` (`app/db/config.py`) from Phase 3.2 `asyncpg` target. Fixed `claim_approval_for_dispatch()` citation to `PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md` lines 1973–1978 and `tests/db/test_claim_and_reconciliation.py` lines 527–560. | `DOCUMENTATION CORRECTED` |
| **G3R-02** | Critical | Provider residency empty-set `issubset()` bypass, missing Stream 1, missing `DataResidencyPolicy`, caller-supplied `signature_verified`, missing JCS rules. | Added `ingress_egress_regions` (Stream 1), `has_subprocessors`, `revocation_check_url`, `model_config = ConfigDict(frozen=True, extra="forbid")`. Enforced `len(stream_set) >= 1` for every mandatory stream. Removed caller-supplied `signature_verified` parameter. Added JCS serialization rules (`Set[str]` sorted JSON arrays, `datetime` UTC `Z` strings). Defined `DataResidencyPolicy` dataclass and aligned stream numbering (Streams 1–5). | `DOCUMENTATION CORRECTED` |
| **G3R-03** | High | Approval verification gaps: missing `AWAITING_APPROVAL` guard, `nonce` check before CAS, `schema_version`/`risk_tier` invariance, `approval_digest` ambiguity, `tool_version` overflow. | Added `exec_ctx.execution_state == ExecutionState.AWAITING_APPROVAL` precondition, `approval_payload.nonce == exec_ctx.approval_nonce` before Op 6 CAS, `schema_version == "v1.2"`, `risk_tier == exec_ctx.pending_risk_tier`. Clarified `approval_digest` stores `sanitized_params_hash` (not `PayloadDigest`). Documented `tool_version` SemVer-only in `String(32)` and dual-digest in `metadata` JSONB. | `DOCUMENTATION CORRECTED` |
| **G3R-04** | High | `ToolManifest` step (d) `file_digests` dict vs scalar comparison, missing cross-field assertions, missing `valid_from_epoch`, unspecified encoding/epoch units. | Split step (d) into (d1) whole-artifact digest check and (d2) per-file `sha256(staged_file) == file_digests[rel_path]` for Profiles 1–2. Added `tool_name`, `tool_semver`, `interface_schema_digest`, `valid_from_epoch <= now_ms` checks. Mandated unpadded base64url and UTC ms epochs. | `DOCUMENTATION CORRECTED` |
| **G3R-05** | High | Intra-tenant IDOR, missing `approvals:approve` RBAC, `Set[str]` instead of `frozenset[str]`, missing `AgentIdentity` mapping, missing per-method RBAC docs. | Added `sec_ctx.principal_id == approval_payload.principal_id` and `approvals:approve` RBAC checks. Changed `SecurityContext.roles`/`permissions` to `frozenset[str]`. Added `AgentIdentity` → `SecurityContext` mapping and per-method RBAC table on `IAgentRuntimeEngine`. | `DOCUMENTATION CORRECTED` |
| **G3R-06** | Medium | Scenario 6 contradictions (`SUCCEEDED`/`PROCESS_TERMINATED`), missing `RECONCILED` state, D-state routing to `CANCELLED_WITH_UNCERTAIN_EFFECTS`. | Updated Scenario 6 to `TERMINATED_BY_WATCHDOG` / `RECONCILED`. Added `CancellationState.RECONCILED` to §4.2, §5.1, §5.2, §18. Routed D-state/containment leaks strictly to `ExecutionState.FAILED`. Updated §6.1 cancellation sequence (`PREPARING`/`DISPATCHED_TO_RUNNER`/`RUNNING`, `sec_ctx` param). | `DOCUMENTATION CORRECTED` |
| **G3R-07** | Medium | Linux containment spawn race and missing per-invocation cgroup path / UID separation. | Added per-attempt cgroup path (`/executions/{execution_id}/attempt-{invocation_id}`), `CLONE_INTO_CGROUP`/pipe-barrier pre-exec placement, and `agentops-supervisor` vs `65534:65534` UID separation. | `DOCUMENTATION CORRECTED` *(OS enforcement `NOT VERIFIABLE FROM DOCUMENTATION`)* |
| **G3R-08** | Medium | Staging `chmod a-w` bypass under shared UID, missing symlink rejection, exact-file-set check, and post-install venv wheel check. | Added identity-separated staging (`agentops-supervisor` owner vs `65534:65534` / restricted Windows token), `O_NOFOLLOW`/reparse rejection, exact-file-set equality check, and post-install wheel hash verification. | `DOCUMENTATION CORRECTED` *(OS enforcement `NOT VERIFIABLE FROM DOCUMENTATION`)* |
| **G3R-09** | Medium | Unqualified closure language and inconsistent disposition labels. | Updated §1 revision status to `"Revision 1.2 Correction Candidate (Pending Independent Gate 3 Re-Review & Operator Sign-Off)"` and qualified all closure/verdict statements across all three deliverables. | `DOCUMENTATION CORRECTED` |

---

## 3. Exact Files and Sections Changed

1. **`docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md`**
   - **§1** (Revision History): Qualified Revision 1.2 status and updated remediation trigger scope (`G3R-09`).
   - **§3.1** (Baseline Inventory Note): Corrected `claim_approval_for_dispatch()` citation (`G3R-01`).
   - **§4.2, §5.1, §5.2, §6.1**: Added `CancellationState.RECONCILED`, fixed Scenario 6, updated cancellation sequence diagram (`G3R-06`, `G3R-05`).
   - **§8.2**: Added per-invocation cgroup path, atomic spawn barrier, supervisor/child UID separation, and D-state → `FAILED` routing (`G3R-07`, `G3R-06`).
   - **§9, §9.1**: Replaced `app.current_tenant_id`, `agentops_app`, `agentops_admin`, `::uuid`; added dual-GUC boundary (`app.tenant_id` vs `agentops.authenticated_tenant`) and sync `psycopg` vs Phase 3.2 `asyncpg` qualification (`G3R-01`).
   - **§10.2.3, §10.2.4, §10.4, §10.5**: Added two-level artifact verification, cross-field assertions, base64url/UTC ms conventions, identity-separated staging + `O_NOFOLLOW` + exact-file-set + wheel hash checks, dual-control RBAC, `AWAITING_APPROVAL` guard, `nonce` pre-CAS binding, `approval_digest` clarification, and `/executions/{execution_id}/resume` route (`G3R-03`, `G3R-04`, `G3R-05`, `G3R-08`).
   - **§12.2, §12.4**: Aligned 5-stream numbering, added `ingress_egress_regions`, `has_subprocessors`, `revocation_check_url`, `ConfigDict(frozen=True, extra="forbid")`, non-empty stream checks, removed caller `signature_verified`, defined JCS rules, and added `DataResidencyPolicy` (`G3R-02`).
   - **§17.1, §18**: Updated resume route, added `RECONCILED` enum, changed `SecurityContext` sets to `frozenset[str]`, added `AgentIdentity` mapping, added `pending_risk_tier`/`pending_tool_name`, and documented per-method RBAC + `tool_version` `String(32)` boundary (`G3R-03`, `G3R-05`, `G3R-06`).

2. **`docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md`**
   - **§1**: Updated executive summary and pie chart to include `G3R-01`–`G3R-09`.
   - **§3C**: Added complete traceability table for `G3R-01`–`G3R-09`.
   - **§5**: Updated Final Remediation Verdict block.

3. **`docs/PHASE_3_1_REV_1_2_FINAL_RECONCILIATION_REPORT.md`**
   - **§2.1, §3.1, §7.2, §8.1, §9**: Synchronized all technical descriptions with Design Spec corrections (`G3R-01`–`G3R-08`).
   - **§10.3, §10.5, §11.2, §14**: Updated Gate 1/3 statuses, added `G3R-01`–`G3R-09` addendum, updated hash table with final Design Spec and Matrix hashes, and updated Final Acceptance Record (`G3R-09`).

---

## 4. Frozen SQL and Migration Compatibility Evidence

Verified against read-only inspection of frozen repository baselines:
- **`app/db/session.py` (line 42):** Sets `set_config('app.tenant_id', :tenant_id, true)`.
- **`app/db/config.py`:** Uses `postgresql+psycopg` (sync), role `agentops_runtime`, migrator `agentops_migrator`.
- **Alembic Migrations (`6df26d689931` → `820852a2184e` → `f8477d88a64a` → `881bcb83d7fa` HEAD):** `tenant_id` is `VARCHAR(128)`; RLS policies use `app.tenant_id`; roles are `agentops_runtime` and `agentops_db_owner`.
- **`app/db/models.py` (lines 109–112):** `tool_version: String(32)` — dual-digest (~155 chars) is routed to `metadata` JSONB.
- **`docs/PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md`:** `claim_approval_for_dispatch()` uses `agentops.authenticated_tenant` (TEXT) at lines 1926–1978.
- **`app/security/identity.py` & `dependencies.py`:** `AgentIdentity` provides `agent_id`, `tenant_id`, `permissions: frozenset[str]`; `require_permissions(*perms)` enforces RBAC.

---

## 5. Technical Decisions and Unresolved Ambiguities

- **Dual-GUC Boundary:** Rather than altering frozen SQL Rev 1.10 or Alembic migrations, the architecture explicitly separates `app.tenant_id` (Alembic tables) from `agentops.authenticated_tenant` (SQL Rev 1.10 tables).
- **`tool_version` Storage:** `audit_events.tool_version: String(32)` stores SemVer-only; the full dual-digest string is recorded in `audit_events.metadata` JSONB.
- **Unresolved Runtime Questions (Deferred to Stage 5):** `gVisor (runsc)` non-delegating leaf-cgroup compatibility, Linux `< 5.14` freeze timing under D-state I/O, Windows nested Job Object `IsProcessInJob` host policies, and OS-level staging immutability guarantees remain `NOT VERIFIABLE FROM DOCUMENTATION — REQUIRES STAGE 5 RUNTIME VERIFICATION`.

---

## 6. Cross-Document Consistency Results

Automated check (`scratch/validate_and_hash_g3r.py`) confirmed:
- **0 missing required patterns** across all three canonical Revision 1.2 documents.
- **0 active stale usages** of `app.current_tenant_id`, `agentops_app`, `agentops_admin`, or `::uuid` (the 7 regex hits reported by the script are strictly historical defect descriptions in Matrix §3C `G3R-01` summary and explicit negative statements such as *"no `::uuid` cast"*).
- **0 Phase 3.1 Revision 1.3 files** created.

---

## 7. Governance and Historical Mirror Findings

- Both independent Gate 3 reports (`PHASE_3_1_REV_1_2_GATE_3_INDEPENDENT_ADVERSARIAL_REVIEW.md` and `PHASE_3_1_REV_1_2_GATE_3_RE_REVIEW_REPORT.md`) were preserved unchanged.
- **Historical `$brain` Artifact Mirrors:** Four historical addendum/audit files in the `$brain` artifact directory (`PHASE_3_1_REV_1_2_ACCEPTANCE_INTEGRITY_CORRECTION_REPORT.md`, `PHASE_3_1_REV_1_2_FINAL_TECHNICAL_CONSISTENCY_CORRECTION_REPORT.md`, `PHASE_3_1_REV_1_2_FINAL_CROSS_DOCUMENT_CONSISTENCY_AND_ACCEPTANCE_EVIDENCE_AUDIT.md`, and `PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md`) predate the `G3` and `G3R` passes and were **NOT** modified, per governance rules prohibiting unrequested modification of historical records.

---

## 8. Validation Methods and Actual Outcomes

- **Script:** `C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e\scratch\validate_and_hash_g3r.py`
- **Exit Code:** `0`
- **Checks Executed:** Regex stale-pattern scan, required-pattern cross-document check, Revision 1.3 absence check, SHA-256 digest computation, `.sha256` sidecar generation, and artifact directory synchronization.

---

## 9. Final File Sizes and SHA-256 Hashes

| Document | Bytes | Lines | SHA-256 Digest |
| :--- | :---: | :---: | :--- |
| `PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md` | 104,327 | 1,132 | `71de5d42ff9149fec029bb78eb5f7109e03e22cf3c5d600e6e61b3d742bc5a48` |
| `PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md` | 24,243 | 134 | `2b8cf4a62516a53540942cd48e9ada26b1d7e341f15606f77c588fc3744fe28e` |
| `PHASE_3_1_REV_1_2_FINAL_RECONCILIATION_REPORT.md` | 52,373 | 380 | `c07a9d201451baab11ccd4a16c66f39d9bc0c355f7cd1d9eff32d05456ef344c` |

Detached `.sha256` files were written and synced in both `docs/` and the artifact directory.

---

## 10. Remaining Risks Requiring Independent Review

1. Independent Gate 3 re-verification of all 9 `G3R` corrections (`G3R-01`–`G3R-09`).
2. Confirmation that the dual-GUC boundary (`app.tenant_id` vs `agentops.authenticated_tenant`) is unambiguous for Phase 3.2 implementers.
3. Operator decision on whether `Ed25519` asymmetric approval tokens should be mandated immediately in Phase 3.2 instead of symmetric `HS256`.
4. Stage 5 runtime verification of Linux cgroups v2 / `runsc` containment, Windows Job Objects, and staging directory ACL isolation.

---

## 11. Confirmation of Active Holds

All existing holds remain strictly active and unchanged:
- **Architecture `V3.4.10`:** FROZEN
- **SQL Contract `Revision 1.10`:** UNCHANGED
- **Alembic Head `881bcb83d7fa`:** PRESERVED (unexecuted)
- **Phase 3.2 Runtime Implementation:** STRICTLY UNAUTHORIZED / BLOCKED
- **Phase 4 Database Schema Evolution:** STRICTLY UNAUTHORIZED / DEFERRED
- **Stage 5 PostgreSQL Test Harness (Port 54329):** STRICTLY UNAUTHORIZED — STANDING HOLD
- **Gate 3 Acceptance:** NOT ACCEPTED (awaiting independent re-review and operator authorization)

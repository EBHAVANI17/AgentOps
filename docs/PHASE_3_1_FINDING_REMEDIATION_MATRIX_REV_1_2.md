# AgentOps Phase 3.1 — Finding Remediation Matrix (Revision 1.2)

> [!CAUTION]
> ### MANDATORY GOVERNANCE INVARIANT: ZERO-RUNTIME HOLD PRESERVED
> - **Architecture Baseline:** `V3.4.10 — FROZEN`
> - **SQL Contract Baseline:** `Revision 1.10 — UNCHANGED`
> - **Alembic Head:** `881bcb83d7fa (4 migrations preserved, unexecuted)`
> - **Phase 3.0 Status:** Formally closed for administrative baseline purposes.
> - **Phase 3.1 Status:** Revision 1.2 Finding Remediation Matrix.
> - **Stage 5 Live PostgreSQL Test Harness:** `STRICTLY UNAUTHORIZED — STANDING HOLD`.
> - **Phase 4 Database Schema Evolution:** `STRICTLY UNAUTHORIZED / DEFERRED`.
> - **Phase 3.2 Runtime Implementation:** `STRICTLY UNAUTHORIZED / BLOCKED`.
> - **Governance Compliance:** Offline documentation only. Zero Docker operations, zero PostgreSQL connections, zero SQL executions, zero migrations, zero credentials accessed, zero source/test modifications, and **zero Git commands** executed.

---

## 1. Executive Summary

This document provides the authoritative, finding-by-finding traceability matrix demonstrating how all 10 original adversarial findings, all 4 second-review findings (`REV11-01` to `REV11-04`), all 10 Gate 3 findings (`G3-01` to `G3-10`), and all 9 Gate 3 re-review residual defects (`G3R-01` to `G3R-09`) are formally reconciled under a four-part disposition: **8 original findings CLOSED at the Application Specification Level**, **2 original findings DEFERRED to Phase 4 Database Evolution** (`ADV-31-03`, `ADV-31-08`), **4 second-review findings (`REV11-01` to `REV11-04`) with AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED)**, **10 Gate 3 findings DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)**, **9 Gate 3 re-review residual defects DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)**, and **0 runtime-verified findings** (with `ADV-31-05` and `REV11-01` application contracts specified while their cross-process durable database persistence is explicitly bounded to Phase 4) from [PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md) in the Phase 3.1 Architecture Specification Revision 1.2 ([PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md](file:///c:/Users/Bhavani/Agent%20Op/agentops-platform/docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md)). **Section 3B** tracks all 10 Gate 3 findings and **Section 3C** tracks all 9 Gate 3 re-review residual defects.

```mermaid
pie title Revision 1.2 Remediation Status Across All 33 Findings (0 Runtime Verified)
    "Original Findings Closed (Spec Level)" : 8
    "Original Findings Deferred (Phase 4 DB)" : 2
    "Second-Review Author Remediation Documented (Unreviewed)" : 4
    "Gate 3 Documentation Corrected (Re-Review Pending)" : 10
    "Gate 3 Re-Review Residual Corrected (Re-Review Pending)" : 9
```

---

## 2. Four Second-Review Targeted Findings Remediation Matrix (`REV11-01` to `REV11-04`)

| Finding ID | Original Issue | Revision 1.2 Architectural Correction | Exact Spec Section | Enforceable Guarantee | Remaining Limitation | Deferred Phase 4 Dependency | Verification Method | Acceptance Status |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| **REV11-01** (Critical) | Claims of "permanent" replay prevention for in-memory nonces under Rev 1.10. | Excised "permanent" claims. Bounded nonces to single-process ephemeral lifetime. Bounded atomic CAS to process memory. | Sections 10.1–10.5 | Process-lifetime single-use consumption. Replay within same process yields 409 Conflict. | Nonce store lost on process restart or across multi-worker instances. | `public.interactive_approvals` table with unique constraint on nonce (`nonce UNIQUE`). | Unit test verifying in-memory CAS and rejection of replayed nonces in same process. | **AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED)** |
| **REV11-02** (Critical) | Cancellation conflates process death with external action cancellation; moves to `CANCELLED` when side effect is `UNKNOWN`. | Introduced distinct terminal state `CANCELLED_WITH_UNCERTAIN_EFFECTS`. Invariant: process death != external action cancellation. | Sections 4.1, 5.2, 5.3, 6.1 | Tasks with `SideEffectState.UNKNOWN` cannot reach clean `CANCELLED`. Automated retries strictly blocked. | External remote mutation outcome remains unknown until human/API reconciliation. | None (application-level FSM enforcement; future audit trail tables in Phase 4). | State-transition test verifying transition to `CANCELLED_WITH_UNCERTAIN_EFFECTS`. | **AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED)** |
| **REV11-03** (High) | Interchangeable container claims; lack of platform-specific threat model. | Differentiated Docker, Bubblewrap, and gVisor. Mandated gVisor for untrusted code. Enforced fail-closed rejection on bare Windows. | Sections 8.1, 8.2, 8.3 | Untrusted tools run via gVisor on Linux with seccomp/cgroups. Bare Windows execution strictly rejected. | gVisor imposes ~2-5x syscall overhead; not available on bare Windows hosts. | None (host execution environment and runner driver concern). | Unit test verifying fail-closed rejection on Windows without container driver. | **AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED)** |
| **REV11-04** (High) | Unverified provider residency metadata provenance; risk of silent cross-border fallback. | Introduced Authoritative Provider Registry schema with provenance types & Ed25519 signature. Enforced fail-closed routing for missing/unverified metadata. | Sections 12.1–12.5 | Providers with unverified metadata are ineligible for restricted data. Missing compliant model yields 503. | Registry must be administratively curated and signed by platform operator. | None (application-level routing logic in `MultiModelRouter`). | Unit test verifying router returns 503 when primary Indian model fails and US fallback is blocked. | **AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED)** |

---

## 3. Original 10 Adversarial Findings Traceability Matrix (`ADV-31-01` to `ADV-31-10`)

| Finding ID | Original Issue | Revision 1.2 Resolution | Exact Spec Section | Enforceable Guarantee | Remaining Limitation | Deferred Phase 4 Dependency | Capability Classification | Acceptance Status |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :---: |
| **ADV-31-01** (Critical) | Flat 9-state machine; ambiguous side effects. | Decoupled into 4 orthogonal lifecycles (Execution, Tool, Side-Effect, Cancellation); aligned FSM transitions (`G3-06`). | Sections 2.1, 4.1, 5.1 | Orthogonal tracking of process vs real-world mutation. Anti-retry invariant on `UNKNOWN`. | Manual reconciliation required for `UNKNOWN` effects. | None. | `ARCHITECTURALLY SPECIFIED` | **CLOSED (SPEC LEVEL — G3-06 RE-REVIEW PENDING)** |
| **ADV-31-02** (Critical) | Subprocess falsely labeled security sandbox. | Reclassified subprocess as process boundary; cgroups v2 across Linux Profiles 1–3; Windows Job Objects (`G3-08`). | Section 8.1, 8.2, 8.3 | Crash containment for runtime engine; OS process limits specified. | Bare subprocess provides zero security shielding against kernel exploits. | None. | `ARCHITECTURALLY SPECIFIED` | **CLOSED (SPEC LEVEL — REV11/G3-08 RE-REVIEW PENDING)** |
| **ADV-31-03** (Critical) | In-memory CAS and local locks in distributed systems. | Established Concurrency Matrix. Formally bounded Phase 3 to Single-Process Ephemeral Execution. | Section 7.1, 14 | In-process concurrency safety via `asyncio.Lock`. | Multi-worker distributed safe execution unsupported under Rev 1.10. | `public.tasks` table with row-level locks (`SELECT FOR UPDATE SKIP LOCKED`). | `UNSUPPORTED — PHASE 4 REQUIRED` | **DEFERRED (PHASE 4)** |
| **ADV-31-04** (High) | Cross-provider fallback violates data sovereignty. | Enforced `DataResidencyPolicy`, signed 5-stream `ProviderDeploymentRecord`, TZ-aware expiry, ZDR & foreign admin checks (`G3-04`). | Section 12.1–12.4 | Cross-border fallback strictly blocked for restricted tenant data. | Tenant policies and signed registry entries must be curated at onboarding. | None. | `ARCHITECTURALLY SPECIFIED` | **CLOSED (SPEC LEVEL — REV11/G3-04 RE-REVIEW PENDING)** |
| **ADV-31-05** (High) | Undefined canonicalization; volatile nonces. | Mandated RFC 8785 JCS, `String` types (`G3-01`), `/resume` payload+token transport (`G3-02`), `Ed25519` manifest signing (`G3-03`), keyring rotation (`G3-05`), `TaskRecord` HMAC (`G3-07`), ephemeral CAS nonces. | Section 10.1–10.5 | Deterministic cross-platform hashing. Replay blocked within process lifetime. | Nonce durability across process restarts deferred to Phase 4. | `public.interactive_approvals` table with unique constraint on nonce. | `ARCHITECTURALLY SPECIFIED` | **CLOSED (APP SPEC — G3 RE-REVIEW PENDING) / DEFERRED (DB)** |
| **ADV-31-06** (High) | Regex-only sensitive data redaction. | Three-layer pipeline: schema allowlisting prohibiting raw prompts, semantic masking, regex scrubber. | Section 13.1, 13.2, 13.3 | Sensitive headers, prompts, and credentials excluded from loggers by default. | Diagnostic prompt debugging restricted to local encrypted ephemeral sinks. | None. | `ARCHITECTURALLY SPECIFIED` | **CLOSED (SPEC LEVEL)** |
| **ADV-31-07** (Medium) | Pool isolation risks with PostgreSQL session GUCs. | Mandated transaction-local scoping `set_config(..., true)` and custom `PoolEvents.reset()` (`pool_reset_on_return=None`, `DISCARD ALL`, `invalidate()`). | Section 9.1 | Automatic GUC cleanup on transaction commit/rollback; pool reset lifecycle specified. | Requires SQLAlchemy `2.0.x` + `asyncpg` runtime validation in Stage 5. | None. | `ARCHITECTURALLY SPECIFIED` | **CLOSED (SPEC LEVEL)** |
| **ADV-31-08** (Medium) | Ephemeral idempotency ledger loss on restart. | Formally documented that Phase 3 deduplication is ephemeral and lossy across restarts. | Section 11.1, 14 | Request deduplication within single running process. | Deduplication lost upon worker process crash or restart. | `public.idempotency_records` table with unique constraint on request hash. | `UNSUPPORTED — PHASE 4 REQUIRED` | **DEFERRED (PHASE 4)** |
| **ADV-31-09** (Critical/High)| Lack of transitional `CANCELLING` state. | Introduced `CANCELLING` state (incl. `QUEUED`/`RESUMING`), 5s watchdog grace timer, and `CANCELLED_WITH_UNCERTAIN_EFFECTS` (`G3-06`). | Sections 4.1, 5.2, 6.1 | Clean cancellation requires OS containment confirmation and clean side effects. | External APIs lacking cancellation hooks remain uncertain. | None. | `ARCHITECTURALLY SPECIFIED` | **CLOSED (SPEC LEVEL — REV11/G3-06 RE-REVIEW PENDING)** |
| **ADV-31-10** (Low) | Documentation discrepancy in file inventory. | Full 21-file baseline inventory reconciled and SHA-256 verified on disk directly in Section 3.1. | Section 3.1 | Complete hash-verified inventory across all 21 historical and baseline files. | None. | None. | `DOCUMENTATION CORRECTED` | **CLOSED (SPEC LEVEL)** |

---

## 3B. Gate 3 Independent Adversarial Review Findings Traceability (`G3-01` to `G3-10`)

*Source Record:* `PHASE_3_1_REV_1_2_GATE_3_INDEPENDENT_ADVERSARIAL_REVIEW.md` (Preserved unchanged as independent review evidence; original Gate 3 verdict: `CONDITIONALLY ACCEPTED — CORRECTIONS REQUIRED`).

| Gate 3 ID | Severity | Finding Summary | Author Documentation Correction | Spec Section(s) | Final Disposition |
| :---: | :---: | :--- | :--- | :---: | :---: |
| **G3-01** | High | `risk_tier`/`schema_version` type contradiction (`String` vs integer); `Risk=SENSITIVE`. | Standardized as allowlisted `String` fields everywhere; updated §17.1 to `HIGH_RISK_MUTATING`. | §§10.1, 10.2.1, 17.1; Rec. Report §2.2 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-02** | High | Digest-only JWS lacks `ApprovalPayload` transport in `/resume`. | Defined `ApprovalResumeRequest` (`approval_payload_json` + `approval_token`) and digest linkage check. | §§10.4, 17.1, 18; Rec. Report §2.1 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-03** | High | Non-normative `ToolManifest` sig algorithm; keyring lacks `alg` & expiry. | Mandated PureEdDSA `Ed25519` (RFC 8032) over domain-separated bytes; added `alg`, `VERIFY_ONLY`, and validity epochs. | §10.2.3; Rec. Report §3.1 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-04** | High | `ProviderDeploymentRecord` `utcnow()` bug; missing ZDR, admin, stream 2/5, sig checks. | Fixed to `datetime.now(timezone.utc)`; added 5-stream sets, ZDR, `foreign_admin_access_prohibited`, and `Ed25519` registry signature. | §12.4; Rec. Report §7.2 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-05** | Medium | Approval JWS `kid` lacks keyring lifecycle, rotation & revocation rules. | Added `ApprovalSigningKeyring` (`ACTIVE`, `VERIFY_ONLY`, `REVOKED`, `alg: "HS256"`, validity bounds). | §10.4; Rec. Report §2.1 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-06** | Medium | `QUEUED -> CANCELLING` mismatch; undefined `FAILED_CONTAINMENT_TERMINATION`; unused enum values. | Added `QUEUED`/`RESUMING` to Table 4.1; mapped `FAILED` reason code, `PROPAGATED`/`RECONCILIATION_REQUIRED`, `IN_PROGRESS`, post-terminal reconciliation. | §§4.1, 4.2, 5.2, 5.3, 6.1, 8.2 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-07** | Medium | Dual-control trigger undefined; missing caller `SecurityContext` on engine methods. | Mandated dual-control for `HIGH_RISK_MUTATING` + signed flag for `LOW_RISK_LOCAL`; bound `sec_ctx` & `task_id` on engine protocol. | §§10.2.4, 18; Rec. Report §3.2 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-08** | Medium | Linux P1/P2 `killpg` orphan escape; `runsc` leaf-cgroup note; Windows parent-job query limits. | Applied cgroups v2 to Linux P1–P3; qualified `runsc` non-delegation runtime test; added `IsProcessInJob` pre-flight check. | §§6.1, 8.2, 8.3; Rec. Report §§5–6 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-09** | Medium | Subprocess `file_digests` TOCTOU & shared-venv dependency drift. | Mandated read-only staging directories (`chmod a-w`/ACL) and isolated per-tool venvs (`python -I`). | §10.2.3; Rec. Report §3.1 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |
| **G3-10** | Medium | Unqualified `VERIFIED` cells in §4; missing 21-file inventory in §3.1; `ADV`/`REV11` status overlap. | Changed §4 to `ARCHITECTURALLY SPECIFIED (NOT RUNTIME VERIFIED)`; placed 21-file table in §3.1; qualified `ADV` statuses. | Spec §3.1; Matrix §§3, 4, 5 | **DOCUMENTATION CORRECTED (G3 RE-REVIEW PENDING)** |

---

## 3C. Gate 3 Independent Re-Review Residual Defects Traceability (`G3R-01` to `G3R-09`)

*Source Record:* `PHASE_3_1_REV_1_2_GATE_3_RE_REVIEW_REPORT.md` (Preserved unchanged as independent re-review evidence; original verdict: `CONDITIONALLY ACCEPTED — CORRECTIONS REQUIRED` with 9 residual defects).

| G3R ID | Severity | Finding Summary | Documentation Correction | Spec Section(s) | Final Disposition |
| :---: | :---: | :--- | :--- | :---: | :---: |
| **G3R-01** | Critical | RLS/frozen SQL Contract incompatibility: wrong GUC (`app.current_tenant_id`), wrong roles (`agentops_app`/`agentops_admin`), wrong cast (`::uuid`), missing dual-GUC boundary, wrong driver (`asyncpg` vs sync `psycopg`). | Corrected GUC to `app.tenant_id` (Alembic) with explicit `agentops.authenticated_tenant` (SQL Rev 1.10) boundary note. Corrected roles to `agentops_runtime`/`agentops_db_owner`/`agentops_migrator`. Removed `::uuid` cast. Documented sync `psycopg` as current driver with `asyncpg` as Phase 3.2 target. | §§9, 9.1, 17.1 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |
| **G3R-02** | Critical | Provider residency: empty-set bypass via `issubset()`; missing Stream 1 coverage; no `DataResidencyPolicy` schema; caller-supplied `signature_verified`; no JCS serialization rules for `Set`/`datetime`. | Added `ingress_egress_regions` (Stream 1), `has_subprocessors` gating, `revocation_check_url`, `model_config = ConfigDict(frozen=True, extra="forbid")`. Enforced `len(stream_set) >= 1` for each mandatory stream. Removed caller-supplied `signature_verified`. Defined JCS serialization rules. Added `DataResidencyPolicy` schema. Aligned stream numbering. | §§12.2, 12.4, 12.5 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |
| **G3R-03** | High | Approval verification incomplete: missing `AWAITING_APPROVAL` guard, nonce binding, `schema_version`/`risk_tier` invariance checks, `approval_digest` lifecycle ambiguity, `tool_version` overflow. | Added `AWAITING_APPROVAL` precondition, `approval_payload.nonce == exec_ctx.approval_nonce` check, `schema_version == "v1.2"`, `risk_tier == exec_ctx.pending_risk_tier` invariance. Clarified `approval_digest = sanitized_params_hash` vs `PayloadDigest`. Documented `tool_version` SemVer-only in `String(32)`, dual-digest in `metadata` JSONB. | §§10.4 (Ops 1,4,6), 10.5, 17.1, 18 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |
| **G3R-04** | High | ToolManifest: `file_digests` dict vs scalar `approved_artifact_digest` comparison; missing cross-field assertions; missing `valid_from_epoch` check; unspecified encoding/timestamp conventions. | Split step (d) into (d1) whole-artifact + (d2) per-file verification. Added `tool_name`, `tool_semver`, `interface_schema_digest`, `valid_from_epoch` cross-checks. Specified unpadded base64url encoding and UTC ms epoch conventions. | §10.2.3 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |
| **G3R-05** | High | Tenant authorization: intra-tenant IDOR; missing RBAC `approvals:approve`; `Set[str]` instead of `frozenset[str]`; no `AgentIdentity` → `SecurityContext` mapping; missing per-method permission docs. | Added `sec_ctx.principal_id == approval_payload.principal_id` check, `approvals:approve` RBAC requirement. Changed `SecurityContext.roles`/`permissions` to `frozenset[str]`. Added `AgentIdentity` mapping. Added per-method permission table in `IAgentRuntimeEngine`. | §§10.2.4, 10.4 (Op 5), 18 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |
| **G3R-06** | Medium | FSM: Scenario 6 contradictions (`SUCCEEDED`/`PROCESS_TERMINATED` after reconciliation); missing `RECONCILED` state; D-state routing to wrong terminal state. | Fixed Scenario 6 to `TERMINATED_BY_WATCHDOG`/`RECONCILED`. Added `CancellationState.RECONCILED` to §4.2, §5.1 diagram, §5.2 table, §18 enum. Specified D-state → `FAILED` only (never `CANCELLED_WITH_UNCERTAIN_EFFECTS`). | §§4.2, 5.1, 5.2, 6.1, 8.2, 18 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |
| **G3R-07** | Medium | Linux containment race: no per-invocation cgroup path; no atomic spawn barrier; no supervisor/child UID separation. | Added per-attempt cgroup path (`/executions/{execution_id}/attempt-{invocation_id}`), `CLONE_INTO_CGROUP`/pipe-barrier pre-exec placement, supervisor UID (`agentops-supervisor`) vs child UID (`65534:65534`) separation with capability drops. | §8.2 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |
| **G3R-08** | Medium | Staging immutability: `chmod a-w` bypass when tool executes under same UID as supervisor; no symlink rejection; no exact-file-set verification; no post-install venv hash check. | Added identity-separated staging ownership. Added `O_NOFOLLOW`/reparse-point rejection. Added exact-file-set verification assertion. Added post-install wheel hash verification. | §10.2.3 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |
| **G3R-09** | Medium | Governance: unqualified closure language; inconsistent disposition labels; stale historical mirrors. | Corrected §1 revision status to "Correction Candidate (Pending Independent Gate 3 Re-Review & Operator Sign-Off)". Qualified all disposition labels. Stale `$brain` mirrors documented but not modified (separate authorization required). | §§1, 3.1 | **DOCUMENTATION CORRECTED (G3R RE-REVIEW PENDING)** |

---

## 4. Five Mandatory Architecture Properties Specification Traceability

| Property # | Mandated Architecture Invariant | Remediation Realization in Revision 1.2 | Spec Section | Status |
| :---: | :--- | :--- | :---: | :---: |
| **1** | A task cannot be claimed concurrently by multiple workers without an enforceable coordination mechanism. | Concurrency Matrix explicitly bounds Phase 3 to Single-Process execution. Multi-worker safe task claiming is formally classified as **UNSUPPORTED under Revision 1.10** and deferred to Phase 4 (`public.tasks`). | Section 7, Section 14 | **DEFERRED (PHASE 4 DB) / SPECIFIED (SINGLE-PROCESS)** |
| **2** | An unknown external side effect cannot silently become a retryable failure. | Tool timeouts and socket drops decouple from execution state, transitioning `SideEffectState` to `UNKNOWN`. Automated retries are **strictly prohibited**; `CANCELLED_WITH_UNCERTAIN_EFFECTS` is enforced. | Section 5.2, Section 5.3 | **ARCHITECTURALLY SPECIFIED (NOT RUNTIME VERIFIED — PENDING GATE 3/5)** |
| **3** | An approval cannot be replayed or reused with modified parameters. | Mandates **RFC 8785 (JCS)** canonicalization bound to the 13-field `String`/`Integer`-consistent contract, `ApprovalResumeRequest` payload+token linkage, `TaskRecord` HMAC binding, `Ed25519` manifest verification, and ephemeral CAS nonces (`409 Conflict`). | Section 10.1–10.5 | **ARCHITECTURALLY SPECIFIED (NOT RUNTIME VERIFIED — PENDING GATE 3/5)** |
| **4** | A tenant cannot trigger a provider fallback that violates its residency policy. | `DataResidencyPolicy` and `Ed25519`-signed 5-stream `ProviderDeploymentRecord` enforce ZDR, foreign admin prohibition, and TZ-aware expiry, failing closed with `503`. | Section 12.1–12.5 | **ARCHITECTURALLY SPECIFIED (NOT RUNTIME VERIFIED — PENDING GATE 3/5)** |
| **5** | Cancellation cannot be reported as complete before required termination and side-effect conditions are satisfied. | Introduces `CANCELLING` transitional state. Task only reaches clean `CANCELLED` after containment process tree is verified empty AND side effect is `NOT_STARTED` or `CONFIRMED_FAILED`. If `UNKNOWN`, transitions to `CANCELLED_WITH_UNCERTAIN_EFFECTS`. | Section 4.1, Section 6.1, Section 8.2 | **ARCHITECTURALLY SPECIFIED (NOT RUNTIME VERIFIED — PENDING GATE 3/5)** |

---

## 5. Final Remediation Verdict

```
================================================================================
FINAL FINDING DISPOSITION (ORIGINAL 14 + GATE 3 10 + GATE 3 RE-REVIEW 9 FINDINGS):
  - Original Findings:
      8 ORIGINAL FINDINGS CLOSED AT SPEC LEVEL (5 overlapping REV11/G3 edits pending Gate 3 re-review);
      2 ORIGINAL FINDINGS DEFERRED TO PHASE 4 (ADV-31-03, ADV-31-08; plus ADV-31-05 DB nonce);
      4 SECOND-REVIEW FINDINGS AUTHOR REMEDIATION DOCUMENTED (INDEPENDENT REVIEW NOT EVIDENCED);
      0 RUNTIME VERIFIED (14 ORIGINAL TOTAL).
  - Gate 3 Review Findings (G3-01 to G3-10):
      10 GATE 3 FINDINGS DOCUMENTATION CORRECTED — INDEPENDENT RE-REVIEW PENDING;
      0 RUNTIME VERIFIED.
  - Gate 3 Re-Review Residual Defects (G3R-01 to G3R-09):
      9 GATE 3 RE-REVIEW RESIDUAL DEFECTS DOCUMENTATION CORRECTED — INDEPENDENT RE-REVIEW PENDING;
      0 RUNTIME VERIFIED.
================================================================================
GATE 1 (DOCUMENTATION): DOCUMENTATION CORRECTED (G3 + G3R PASS)
GATE 2 (TECHNICAL REVIEW): INTERNAL SELF-REVIEW COMPLETED (NOT INDEPENDENT)
GATE 3 (INDEPENDENT REVIEW): CONDITIONALLY ACCEPTED — G3 & G3R CORRECTIONS DOCUMENTED; INDEPENDENT RE-REVIEW NOT EVIDENCED
GATE 4 (OPERATOR SIGN-OFF): PENDING OPERATOR SIGN-OFF (BLANK)
GATE 5 (IMPLEMENTATION): STRICTLY UNAUTHORIZED / BLOCKED
================================================================================
```

The remediation matrix records all documentation-level corrections for `ADV-31-01`–`ADV-31-10`, `REV11-01`–`REV11-04`, `G3-01`–`G3-10`, and `G3R-01`–`G3R-09`. Phase 3.2 runtime implementation, Phase 4 schema evolution, and Stage 5 test harness execution remain **strictly unauthorized**.

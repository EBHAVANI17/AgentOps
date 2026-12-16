import os

base_dir = "agentops-platform"

# ==============================================================================
# 1. UPDATE AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md
# ==============================================================================
finding_path = os.path.join(base_dir, "docs", "AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md")
with open(finding_path, "r", encoding="utf-8") as f:
    fr = f.read()

# Update header
fr = fr.replace(
    '## Master Finding Lifecycle & Remediation Status — Day 6.1 Final Freeze Integrity and Security Qualification Closure',
    '## Master Finding Lifecycle & Remediation Status — Day 6.2 Independent Architecture Freeze Challenge'
)
fr = fr.replace(
    '**Sprint Calendar:** Day 6.1 Final Freeze Integrity and Security Qualification Closure (24 November 2026)',
    '**Sprint Calendar:** Day 6.2 Independent Architecture Freeze Challenge (24 November 2026)'
)

# Update Authorized Status Terminology to 4-way classification
old_terms = """### Authorized Status Terminology
In accordance with enterprise governance, finding statuses are strictly restricted to the following four categories:
- **`CLOSED — DOCUMENTED, VALIDATION PENDING`**: The architectural defect, failure mode, and recovery path are fully specified in the documentation, with concrete acceptance criteria established. Physical code and database validation are pending authorized future phases.
- **`PARTIALLY CLOSED`**: Material design progress has been achieved, but architectural ambiguities or unmodeled failure paths remain in the specification.
- **`OPEN`**: Finding represents an unaddressed architectural gap or new audit challenge.
- **`DEFERRED`**: Technical risk is acknowledged and formally accepted for initial phases, with defined compensating controls and future phase milestones."""

new_terms = """### Authorized Status Terminology (Day 6.2 Four-Way Governance Taxonomy)
In accordance with enterprise governance for the Day 6.2 Independent Freeze Challenge, findings are evaluated under four mutually exclusive categories:
- **`CLOSED — SPECIFICATION`**: The documented design and relational contracts completely resolve the architectural defect, with concrete acceptance criteria established.
- **`OPEN — SPECIFICATION`**: The architecture documents still contain a logical contradiction, unmodeled failure path, or missing requirement.
- **`RUNTIME PENDING`**: The requirement is specified at the documentation level, but requires physical code execution, database migrations, or live test harness verification.
- **`EXTERNAL ASSURANCE PENDING`**: The requirement depends on an external cloud provider (e.g. AWS S3 Object Lock), third-party payment/tool API, or independent security officer attestation."""

assert old_terms in fr, "old_terms not found in fr"
fr = fr.replace(old_terms, new_terms)

# Update CC-02 row
def replace_row(content, row_prefix, new_row_content):
    idx = content.find(row_prefix)
    assert idx != -1, f"Row prefix {row_prefix} not found"
    idx_end = content.find('\n', idx)
    return content[:idx] + new_row_content + content[idx_end:]

new_cc02 = """| **DAY5-CC-02** | **CRITICAL** | Roadmap Sec 3, Sec 5.1 | Roadmap treats existing baseline tables as fresh unconditional `CREATE TABLE` (`agents`, `agent_credentials`, `audit_events`), causing immediate migration collision. Overly broad revocation in Day 6 risked active table lockouts. | Complete effective privilege review: alter `agents` in-place; deprecate `agent_credentials`; rename `audit_events` to `audit_events_historical_v3`. Revocations strictly isolated to `audit_events_historical_v3` (preserving active table grants); `audit_events_id_seq` revoked; `search_path` isolated on security-definers; `agentops_app_role` barred from `agentops_admin`/`agentops_catalog_admin` membership to prevent `SET ROLE`. External WORM is primary control. | Applying migration against frozen baseline `881bcb83d7fa` succeeds without relation collision; active tables retain runtime grants; SET ROLE rejected. | In-database controls require live catalog introspection verification (`has_table_privilege`). | **CLOSED — SPECIFICATION** (Runtime Pending) | Phase 4.2 & 4.6 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-02**', new_cc02)

# Update CC-04 row
new_cc04 = """| **DAY5-CC-04** | **HIGH** | Master Sec 6.3, Roadmap Sec 3, 5.1 | Table 16 (`provider_deployments`) RLS mutation policy permitted unauthorized tenant creation of global catalog records (`tenant_id IS NULL`). Administrative role-switching and active session termination unaddressed. | Asymmetric RLS policy: SELECT allows `(tenant_id IS NULL OR tenant_id = current_tenant)`; write policy enforces `USING (tenant_id = current_tenant) WITH CHECK (tenant_id = current_tenant AND tenant_id IS NOT NULL)`. Multi-layered admin threat model: acknowledges superuser/`BYPASSRLS` RLS boundary; bars `agentops_app_role` from `agentops_catalog_admin`; `pg_hba.conf` network isolation (mTLS, bastion only); 1-hour Vault TTL; automated active-session termination via `SELECT pg_terminate_backend(pid)`; `pgaudit` to external SIEM; `FORCE ROW LEVEL SECURITY`. | Tenant session executing `INSERT INTO provider_deployments (tenant_id, ...) VALUES (NULL, ...)` fails with RLS check violation; SET ROLE fails; external mTLS enforces bastion boundary; Vault webhook terminates active connections. | Administrative access requires operational bastion and Vault integration. | **CLOSED — SPECIFICATION** (Runtime Pending) | Phase 4.2 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-04**', new_cc04)

# Update CC-06 row
new_cc06 = """| **DAY5-CC-06** | **MEDIUM** | Master Sec 6.3, Roadmap Sec 2.1, 2.2 | Canonical task state machine and column naming contradiction (`status` vs `task_execution_state`, `'PENDING'` vs `'QUEUED'`). Worker claim query lacked lease expiry checks for RUNNING tasks. | Standardized canonical column `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'`; enumerated valid states: `QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`. Reclaims RUNNING tasks only after lease expiry (`task_execution_state = 'RUNNING' AND lease_expires_at < CLOCK_TIMESTAMP()`). Single atomic CTE advances attempt and token; comprehensive CAS updates verify token & lease on heartbeat, completion, failure, cancellation, and retry. Downstream side-effect fencing separated from DB fencing. | Claim CTE query reclaims QUEUED and expired RUNNING tasks; fencing token advances monotonically ($N \\to N+1$); CAS updates reject stale workers; state transitions strictly validated. | Downstream tool side-effect fencing depends on capability profiles. | **CLOSED — SPECIFICATION** (Runtime Pending) | Phase 4.2 & 4.3 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-06**', new_cc06)

# Update CC-07 row
new_cc07 = """| **DAY5-CC-07** | **HIGH** | Master Sec 5.3.2, Roadmap Sec 5.4 | Downstream Profile 1 fencing check omitted duplicate detection vs conflict detection. Replay protection beyond 30-90 day tombstone unmodeled. | Specified 5-step atomic protocol and durable operation identity. Table 12 (`side_effect_records`) defines `UNIQUE (tenant_id, client_operation_id)` and stores operations permanently. Atomic `PENDING` reservation before dispatch; durable transitions (`PENDING`, `COMMITTED`, `UNKNOWN`); unresolvable `UNKNOWN` halts automated claims for SRE reconciliation; GDPR PII scrubbing preserves cryptographic reference IDs; gateway 24-hr age horizon (`abs(t_now - t_req) <= 24h`); key reuse barred (422); reconciler issues read query before downstream retries. | Replay within 72h returns cached response; replay within 30-90d returns 410 Gone; replay past tombstone rejected with 409 Conflict via permanent ledger; concurrent requests serialized via DB constraint; expired ingress rejected with 400. | Downstream service must implement atomic CAS/conditional write. | **CLOSED — SPECIFICATION** (Runtime Pending) | Phase 4.5 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-07**', new_cc07)

# Update CC-08 row
new_cc08 = """| **DAY5-CC-08** | **MEDIUM** | Master Sec 6.3, Roadmap Sec 3 Rev 3 | Master architecture physical schema specification incomplete for tool invocations. OPA `json.marshal` does not guarantee RFC 8785 canonical bytes, risking hash mismatches. Parser behavior unspecified. | Ingress parser rejects duplicate JSON keys (400) and enforces IEEE 754 bounds $[-2^{53}+1, 2^{53}-1]$ (rejects `NaN`, `Infinity`). 5-stage pipeline: runner serializes via RFC 8785 to canonical bytes $B_{\\text{canonical}}$ and string $S_{\\text{canonical}}$, computes $H = \\text{SHA256}(B_{\\text{canonical}})$; runner passes structured `input.arguments` AND raw `input.canonical_arguments_str` to OPA; OPA asserts `crypto.sha256(input.canonical_arguments_str) == input.argument_hash`; PEP verifies AST roundtrip; dispatch transmits exact bytes $B_{\\text{canonical}}$. Table 11 includes all 5 columns. | OPA validates canonical string hash without re-marshaling; PEP confirms AST equality; downstream receives identical bytes. | None at specification level. | **CLOSED — SPECIFICATION** (Runtime Pending) | Phase 4.2 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-08**', new_cc08)

# Update CC-09 row
new_cc09 = """| **DAY5-CC-09** | **MEDIUM** | Master Sec 5.12.2, Roadmap Sec 5.5 | Audit DR sequence rehydration relied on naive maximum sequence number (`MAX(seq) + 1`) without full range gap detection, masking unanchored micro-segment loss. Out-of-band DR tombstone lacked explicit cryptographic linkage. | Out-of-band administrative DR CLI (`agentops-dr`) uploads signed tombstone record `AUDIT_UNRECOVERABLE_INTERVAL_DECLARED` linking explicitly to `prev_anchored_seq = N`, `prev_anchor_manifest_hash`, and `prev_tsa_token_id`. Signed via security officer hardware token (YubiKey/PKCS#11). AWS IAM bucket policy bars database host from writing tombstones, preventing compromised host fabrication. Unanchored in-flight loss boundary acknowledged. Committed to AWS S3 Object Lock (Compliance Mode) with RFC 3161 TSA token before replacement daemon bootstrap. | Rehydration pipeline verifies contiguous chain; gap tombstone links cryptographically to last verified anchor; IAM policy prevents host fabrication; S3 Object Lock blocks conflicting overwrites. | Unanchored in-flight micro-segments lost during catastrophic host destruction cannot be reconstructed. | **CLOSED — SPECIFICATION** (External Assurance Pending) | Phase 4.6 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-09**', new_cc09)

# Update CC-10 row
new_cc10 = """| **DAY5-CC-10** | **HIGH** | Master Sec 6.3, Roadmap Sec 4, 5.4 | Transactional outbox lacked bounded retries and poison quarantine. Zero-UUID sentinel semantics and CAS lease verification omitted non-sentinel check. | Added Table 22 columns: `lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'`, `publish_attempts`, `is_poison`, `dead_lettered_at`. Zero-UUID is explicit sentinel for unclaimed/idle. Claim query allocates fresh `gen_random_uuid()`. Every claim-owned operation (heartbeat, retry scheduling, failure, completion CAS) strictly enforces `lease_generation = :lease_generation AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID`. Poison isolated after 5 retries. | Outbox worker CAS verifies non-zero lease generation across all lifecycle transitions; stale publishers fail CAS; poison messages dead-lettered without blocking broker. | Dead-lettered messages require administrative inspection and remediation. | **CLOSED — SPECIFICATION** (Runtime Pending) | Phase 4.5 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-10**', new_cc10)

# Update Governance Closeout Statement
old_closeout = """CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6.1 FINAL FREEZE INTEGRITY):
================================================================================
TOTAL FINDINGS TRACKED: 33
CLOSED (SPECIFICATION & EVIDENCE DEMONSTRATED): 33 (100.0%)
CONDITIONALLY CLOSED (RUNTIME VALIDATION PENDING): 33 (100.0%)
OPEN FINDINGS: 0 (0.0%)
================================================================================
ALL 33 CUMULATIVE ADVERSARIAL FINDINGS RECONCILED IN AUTHORITATIVE SUITE
DAY 6.1 TECHNICAL ACCEPTANCE: SUBMITTED AND CONDITIONALLY ACCEPTED
ARCHITECTURE FREEZE: PENDING EXPLICIT OPERATOR SIGN-OFF
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
STAGE 5 POSTGRESQL HARNESS: STANDING HOLD"""

new_closeout = """CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6.2 INDEPENDENT FREEZE CHALLENGE):
================================================================================
TOTAL FINDINGS TRACKED: 33
CLOSED — SPECIFICATION: 33 (100.0%)
OPEN — SPECIFICATION: 0 (0.0%)
RUNTIME PENDING (PHASE 4.2+ GATED): 31 (93.9%)
EXTERNAL ASSURANCE PENDING (AWS/S3/VAULT/TSA): 2 (6.1%)
================================================================================
ALL 33 CUMULATIVE ADVERSARIAL FINDINGS RESOLVED AT SPECIFICATION LEVEL
DAY 6.2 EVALUATION VERDICT: PASS — READY FOR OPERATOR FREEZE SIGN-OFF
ARCHITECTURE FREEZE: PENDING EXPLICIT OPERATOR SIGN-OFF
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
STAGE 5 POSTGRESQL HARNESS: STANDING HOLD"""

assert old_closeout in fr, "old_closeout not found in fr"
fr = fr.replace(old_closeout, new_closeout)

with open(finding_path, "w", encoding="utf-8") as f:
    f.write(fr)

print("Updated finding register successfully! New size:", len(fr))

# ==============================================================================
# 2. UPDATE AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md
# ==============================================================================
evidence_path = os.path.join(base_dir, "docs", "AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md")
with open(evidence_path, "r", encoding="utf-8") as f:
    ev = f.read()

# Update header
ev = ev.replace(
    '## Comprehensive Truth Register & Evidence Traceability — Day 6.1 Final Freeze Integrity and Security Qualification Closure',
    '## Comprehensive Truth Register & Evidence Traceability — Day 6.2 Independent Architecture Freeze Challenge'
)
ev = ev.replace(
    '**Sprint Calendar:** Day 6.1 Final Freeze Integrity and Security Qualification Closure (24 November 2026)',
    '**Sprint Calendar:** Day 6.2 Independent Architecture Freeze Challenge (24 November 2026)'
)

# Update Section 3 inventory to Day 6.2 (46 files)
old_inventory = """================================================================================
COMPLETE PLATFORM REPOSITORY INVENTORY (DAY 6.1 FINAL FREEZE — 45 FILES):
================================================================================
1. HISTORICAL BASELINE CODEBASE & TEST HARNESS (8 FILES - FROZEN):
   tests/run_test_harness.py            (143,280 B | SHA: 05597103dcafdd37... - FROZEN)
   tests/docker-compose.test.yml        (  4,446 B | SHA: 38b5095f34cf8ba7... - FROZEN)
   tests/db/bootstrap_test_db.py        ( 26,618 B | SHA: 947351e7aabc1ebf... - FROZEN)
   app/agents/runtime.py                (      0 B | SHA: e3b0c44298fc1c14... - FROZEN)
   app/security/jwt.py                  ( 12,482 B | SHA: 45c31369e709698b... - FROZEN)
   app/tools/schemas.py                 (  5,514 B | SHA: ef9e695592bfb905... - FROZEN)
   app/main.py                          (  8,100 B | SHA: 49895516c7c27684... - FROZEN)
   tests/unit/test_phase3_schemas_and_rfc7807.py ( 15,925 B | SHA: 5dde665c33d85089... - FROZEN)

2. HISTORICAL ARCHITECTURE SPECIFICATIONS & REVIEWS (23 FILES - FROZEN):
   All 23 historical Phase 3, Phase 3.1, and Rev 1.0-1.2 docs verified 100% bit-for-bit.

3. AUTHORITATIVE PLATFORM LIVING SUITE (6 LIVING DOCUMENTS):
   docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md
   docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md
   docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md
   docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md
   docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md
   docs/AGENTOPS_DAY_1_INDEPENDENT_ARCHITECTURE_REVIEW.md

4. FORMAL REVIEW & AUDIT DELIVERABLES (8 DELIVERABLES):
   docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md
   docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md
   docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md
   docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md
   docs/AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md
   docs/AGENTOPS_DAY_6_1_FINAL_FREEZE_INTEGRITY_AND_SECURITY_REPORT.md
================================================================================
TOTAL MANIFEST: 45 TRACKED FILES. ALL 31 HISTORICAL FILES MATCH BIT-FOR-BIT.
================================================================================"""

new_inventory = """================================================================================
COMPLETE PLATFORM REPOSITORY INVENTORY (DAY 6.2 INDEPENDENT CHALLENGE — 46 FILES):
================================================================================
1. HISTORICAL BASELINE CODEBASE & TEST HARNESS (8 FILES - FROZEN):
   tests/run_test_harness.py            (143,280 B | SHA: 05597103dcafdd37... - FROZEN)
   tests/docker-compose.test.yml        (  4,446 B | SHA: 38b5095f34cf8ba7... - FROZEN)
   tests/db/bootstrap_test_db.py        ( 26,618 B | SHA: 947351e7aabc1ebf... - FROZEN)
   app/agents/runtime.py                (      0 B | SHA: e3b0c44298fc1c14... - FROZEN)
   app/security/jwt.py                  ( 12,482 B | SHA: 45c31369e709698b... - FROZEN)
   app/tools/schemas.py                 (  5,514 B | SHA: ef9e695592bfb905... - FROZEN)
   app/main.py                          (  8,100 B | SHA: 49895516c7c27684... - FROZEN)
   tests/unit/test_phase3_schemas_and_rfc7807.py ( 15,925 B | SHA: 5dde665c33d85089... - FROZEN)

2. HISTORICAL ARCHITECTURE SPECIFICATIONS & REVIEWS (23 FILES - FROZEN):
   All 23 historical Phase 3, Phase 3.1, and Rev 1.0-1.2 docs verified 100% bit-for-bit.

3. AUTHORITATIVE PLATFORM LIVING SUITE (6 LIVING DOCUMENTS):
   docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md
   docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md
   docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md
   docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md
   docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md
   docs/AGENTOPS_DAY_1_INDEPENDENT_ARCHITECTURE_REVIEW.md

4. FORMAL REVIEW & AUDIT DELIVERABLES (9 DELIVERABLES):
   docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md
   docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md
   docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md
   docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md
   docs/AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md
   docs/AGENTOPS_DAY_6_1_FINAL_FREEZE_INTEGRITY_AND_SECURITY_REPORT.md
   docs/AGENTOPS_DAY_6_2_INDEPENDENT_ARCHITECTURE_FREEZE_CHALLENGE_REPORT.md
================================================================================
TOTAL MANIFEST: 46 TRACKED FILES. ALL 31 HISTORICAL FILES MATCH BIT-FOR-BIT.
================================================================================"""

assert old_inventory in ev, "old_inventory not found in ev"
ev = ev.replace(old_inventory, new_inventory)

with open(evidence_path, "w", encoding="utf-8") as f:
    f.write(ev)

print("Updated evidence register successfully! New size:", len(ev))

import os

base_dir = 'agentops-platform'

# ==============================================================================
# 1. UPDATE AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md
# ==============================================================================
finding_path = os.path.join(base_dir, 'docs', 'AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md')
with open(finding_path, 'r', encoding='utf-8') as f:
    fr = f.read()

# Update header
fr = fr.replace(
    '## Master Finding Lifecycle & Remediation Status — Day 5.1 Targeted Remediation Hardening',
    '## Master Finding Lifecycle & Remediation Status — Day 6.1 Final Freeze Integrity and Security Qualification Closure'
)
fr = fr.replace(
    '**Sprint Calendar:** Day 6 Formal Architecture Acceptance & Freeze Sign-Off (24 November 2026)',
    '**Sprint Calendar:** Day 6.1 Final Freeze Integrity and Security Qualification Closure (24 November 2026)'
)

def replace_row(content, row_prefix, new_row_content):
    idx = content.find(row_prefix)
    assert idx != -1, f"Row prefix {row_prefix} not found"
    idx_end = content.find('\n', idx)
    return content[:idx] + new_row_content + content[idx_end:]

# CC-02
new_cc02 = """| **DAY5-CC-02** | **CRITICAL** | Roadmap Sec 3, Sec 5.1 | Roadmap treats existing baseline tables as fresh unconditional `CREATE TABLE` (`agents`, `agent_credentials`, `audit_events`), causing immediate migration collision. Overly broad revocation in Day 6 risked active table lockouts. | Existing-Table Transition Strategy: alter `agents` in-place with `ADD COLUMN IF NOT EXISTS`; deprecate `agent_credentials` for backwards compatibility; rename existing `audit_events` to `audit_events_historical_v3`. Target privilege revocations strictly to `audit_events_historical_v3` (preserving active table grants); enforce `NOINHERIT` on `agentops_app_role` and bar membership in `agentops_admin`/`agentops_catalog_admin` to prevent `SET ROLE`. | Applying migration against frozen baseline `881bcb83d7fa` succeeds without relation collision errors; active tables retain runtime grants; SET ROLE is rejected. | Roadmap Section 3 (Rev 1, Rev 5), ADR-01 | Historical audit records preserved read-only. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Phase 4.2 & 4.6 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-02**', new_cc02)

# CC-04
new_cc04 = """| **DAY5-CC-04** | **HIGH** | Master Sec 6.3, Roadmap Sec 3, 5.1 | Table 16 (`provider_deployments`) RLS mutation policy permitted unauthorized tenant creation of global catalog records (`tenant_id IS NULL`). Administrative role-switching threat model unaddressed. | Asymmetric RLS policy: SELECT allows `(tenant_id IS NULL OR tenant_id = current_tenant)`; write policy enforces `USING (tenant_id = current_tenant) WITH CHECK (tenant_id = current_tenant AND tenant_id IS NOT NULL)`. Multi-layered admin threat model: bar `agentops_app_role` from `agentops_catalog_admin` membership; `pg_hba.conf` network isolation (mTLS, bastion only); 1-hour Vault TTL; `pgaudit` to external SIEM; `FORCE ROW LEVEL SECURITY`. | Tenant session executing `INSERT INTO provider_deployments (tenant_id, ...) VALUES (NULL, ...)` fails with RLS check violation; SET ROLE fails; external mTLS enforces bastion boundary. | Master Sec 6.3 Table 16, Roadmap Sec 3 Rev 1 | Global provider additions require administrative credentials. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Phase 4.2 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-04**', new_cc04)

# CC-06
new_cc06 = """| **DAY5-CC-06** | **MEDIUM** | Master Sec 6.3, Roadmap Sec 2.1, 2.2 | Canonical task state machine and column naming contradiction (`status` vs `task_execution_state`, `'PENDING'` vs `'QUEUED'`). Worker claim query lacked lease expiry checks for RUNNING tasks. | Standardized canonical column `task_execution_state VARCHAR(32) NOT NULL DEFAULT 'QUEUED'`; enumerated valid states: `QUEUED`, `CLAIMED`, `RUNNING`, `AWAITING_APPROVAL`, `AWAITING_RECONCILIATION`, `COMPLETED`, `FAILED`, `CANCELLED`. Reclaims RUNNING tasks only after lease expiry (`task_execution_state = 'RUNNING' AND lease_expires_at < CLOCK_TIMESTAMP()`). Single atomic CTE advances attempt and token; CAS updates reject stale workers. | Claim CTE query reclaims QUEUED and expired RUNNING tasks; fencing token advances monotonically ($N \\to N+1$); state transitions strictly validated. | Master Sec 6.3 Table 6, Roadmap Sec 2.1, 2.2, Rev 2 | None. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Phase 4.2 & 4.3 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-06**', new_cc06)

# CC-07
new_cc07 = """| **DAY5-CC-07** | **HIGH** | Master Sec 5.3.2, Roadmap Sec 5.4 | Downstream Profile 1 fencing check omitted duplicate detection vs conflict detection, risking double execution on replay. Replay protection beyond 30-90 day tombstone unmodeled. | Specified 5-step atomic protocol and durable operation identity. Table 12 (`side_effect_records`) stores operations permanently. Replay past tombstone checks permanent ledger and rejects with 409 Conflict. Gateway enforces 24-hr ingress age horizon (`abs(t_now - t_req) <= 24h`). Key reuse barred (422). Reconciler issues read query before downstream retries. | Replay within 72h returns cached response; replay within 30-90d returns 410 Gone; replay past tombstone rejected with 409 Conflict via permanent ledger; expired ingress rejected with 400. | Master Sec 5.3.2, Roadmap Sec 5.4, ADR-10 | Downstream service must implement atomic CAS/conditional write. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Phase 4.5 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-07**', new_cc07)

# CC-08
new_cc08 = """| **DAY5-CC-08** | **MEDIUM** | Master Sec 6.3, Roadmap Sec 3 Rev 3 | Master architecture physical schema specification incomplete for tool invocations. OPA `json.marshal` does not guarantee RFC 8785 canonical bytes, risking hash mismatches. | 5-stage pipeline: runner serializes via RFC 8785 to canonical bytes $B_{\\text{canonical}}$ and string $S_{\\text{canonical}}$, computes SHA-256; runner passes structured `input.arguments` AND raw `input.canonical_arguments_str` to OPA; OPA asserts `crypto.sha256(input.canonical_arguments_str) == input.argument_hash`; PEP verifies AST roundtrip; dispatch transmits exact bytes $B_{\\text{canonical}}$. Table 11 includes all 5 columns. | OPA validates canonical string hash without re-marshaling; PEP confirms AST equality; downstream receives identical bytes. | Master Sec 6.3 Table 11, Roadmap Sec 2.1, Rev 3 | None. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Phase 4.2 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-08**', new_cc08)

# CC-09
new_cc09 = """| **DAY5-CC-09** | **MEDIUM** | Master Sec 5.12.2, Roadmap Sec 5.5 | Audit DR sequence rehydration relied on naive maximum sequence number (`MAX(seq) + 1`) without full range gap detection, masking unanchored micro-segment loss. Out-of-band DR tombstone lacked explicit cryptographic linkage. | Out-of-band administrative DR CLI (`agentops-dr`) uploads signed tombstone record `AUDIT_UNRECOVERABLE_INTERVAL_DECLARED` linking explicitly to `prev_anchored_seq = N`, `prev_anchor_manifest_hash`, and `prev_tsa_token_id`. Tombstone is committed to AWS S3 Object Lock (Compliance Mode) with RFC 3161 TSA token before replacement daemon bootstrap. | Rehydration pipeline verifies contiguous chain; gap tombstone links cryptographically to last verified anchor; S3 Object Lock blocks conflicting overwrites. | Master Sec 5.12.2, Roadmap Sec 5.5, ADR-09 | Lost unanchored micro-segment at host destruction is logged as an explicit forensic audit gap. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Phase 4.6 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-09**', new_cc09)

# CC-10
new_cc10 = """| **DAY5-CC-10** | **HIGH** | Master Sec 6.3, Roadmap Sec 4, 5.4 | Transactional outbox lacked bounded retries and poison quarantine. Zero-UUID sentinel semantics and CAS lease verification omitted non-sentinel check. | Added Table 22 columns: `lease_generation UUID NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'`, `publish_attempts`, `is_poison`, `dead_lettered_at`. Zero-UUID is explicit sentinel for unclaimed/idle. Claim query allocates fresh `gen_random_uuid()`. Claim, heartbeat, retry, and completion CAS queries strictly enforce `lease_generation = :lease_generation AND lease_generation != '00000000-0000-0000-0000-000000000000'::UUID`. Poison isolated after 5 retries. | Outbox worker CAS verifies non-zero lease generation; stale publishers fail CAS; poison messages dead-lettered without blocking broker. | Master Sec 6.3 Table 22, Roadmap Sec 2.2.6, Sec 4, ADR-10 | Dead-lettered messages require administrative inspection and remediation. | **CLOSED — DOCUMENTED, VALIDATION PENDING** | Phase 4.5 Blocked |"""
fr = replace_row(fr, '| **DAY5-CC-10**', new_cc10)

# Update Governance Closeout Statement
old_closeout = """CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6 FORMAL FREEZE):
================================================================================
TOTAL FINDINGS TRACKED: 33
CLOSED (SPECIFICATION & EVIDENCE DEMONSTRATED): 33 (100.0%)
CONDITIONALLY CLOSED (RUNTIME VALIDATION PENDING): 33 (100.0%)
OPEN FINDINGS: 0 (0.0%)
================================================================================
ALL 33 CUMULATIVE ADVERSARIAL FINDINGS RECONCILED IN AUTHORITATIVE SUITE
FORMALLY CLEARED FOR OPERATOR ARCHITECTURE ACCEPTANCE FREEZE SIGN-OFF
PHASE 4.2+ IMPLEMENTATION: STRICTLY NOT AUTHORIZED / GATED
STAGE 5 POSTGRESQL HARNESS: STANDING HOLD"""

new_closeout = """CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6.1 FINAL FREEZE INTEGRITY):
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

assert old_closeout in fr, "old_closeout not found in fr"
fr = fr.replace(old_closeout, new_closeout)

with open(finding_path, 'w', encoding='utf-8') as f:
    f.write(fr)

print('Updated finding register successfully! New size:', len(fr))

# ==============================================================================
# 2. UPDATE AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md
# ==============================================================================
evidence_path = os.path.join(base_dir, 'docs', 'AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md')
with open(evidence_path, 'r', encoding='utf-8') as f:
    ev = f.read()

# Update header
ev = ev.replace(
    '## Comprehensive Truth Register & Evidence Traceability — Day 6 Formal Architecture Acceptance & Freeze Sign-Off',
    '## Comprehensive Truth Register & Evidence Traceability — Day 6.1 Final Freeze Integrity and Security Qualification Closure'
)
ev = ev.replace(
    '**Sprint Calendar:** Day 6 Formal Architecture Acceptance & Freeze Sign-Off (24 November 2026)',
    '**Sprint Calendar:** Day 6.1 Final Freeze Integrity and Security Qualification Closure (24 November 2026)'
)

# Update 44 to 45 manifest in summary
old_manifest_block = """4. FORMAL REVIEW & AUDIT DELIVERABLES (7 DELIVERABLES):
   docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md
   docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md
   docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md
   docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md
   docs/AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md
================================================================================
TOTAL MANIFEST: 44 TRACKED FILES. ALL 31 HISTORICAL FILES MATCH BIT-FOR-BIT.
================================================================================"""

new_manifest_block = """4. FORMAL REVIEW & AUDIT DELIVERABLES (8 DELIVERABLES):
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

assert old_manifest_block in ev, "old_manifest_block not found in ev"
ev = ev.replace(old_manifest_block, new_manifest_block)

with open(evidence_path, 'w', encoding='utf-8') as f:
    f.write(ev)

print('Updated evidence register successfully! New size:', len(ev))

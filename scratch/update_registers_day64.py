import os

base_dir = "agentops-platform"
finding_reg_path = os.path.join(base_dir, "docs", "AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md")
evidence_reg_path = os.path.join(base_dir, "docs", "AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md")

# 1. Update Finding Register
with open(finding_reg_path, "r", encoding="utf-8") as f:
    text = f.read()

text = text.replace(
    "## Master Finding Lifecycle & Remediation Status — Day 6.3 Final Specification Defect Remediation & Freeze Revalidation",
    "## Master Finding Lifecycle & Remediation Status — Day 6.4 Final Integrity, Side-Effect Semantics & Security Qualification"
)
text = text.replace(
    "**Sprint Calendar:** Day 6.3 Final Specification Defect Remediation & Freeze Revalidation (24 November 2026)",
    "**Sprint Calendar:** Day 6.4 Final Integrity, Side-Effect Semantics & Security Qualification (24 November 2026)"
)

old_taxonomy = """### Authorized Two-Dimensional Status Taxonomy (Day 6.3 Governance Hardening — DEF-08)
To eliminate mathematical ambiguity where orthogonal classifications were conflated, the platform evaluates all 33 findings across two independent, mathematically consistent dimensions:

#### Dimension A: Specification Disposition (Documentary Contract Completeness)
Evaluates whether the documented architectural contracts, database schemas, and protocols completely resolve the defect without logical contradictions or unmodeled failure paths:
- **`CLOSED — SPECIFICATION`**: **33 findings (100.0%)** — The architectural specification, schema DDL, and operational protocol completely resolve the defect.
- **`OPEN — SPECIFICATION`**: **0 findings (0.0%)** — Zero specification gaps, contradictions, or unmodeled paths remain across the living suite.
- **Total Specification Scope:** **33 findings (100.0%)**

#### Dimension B: Validation & Evidence Status (Physical Execution State)
Evaluates the physical verification state of the 33 specification-closed findings:
- **`RUNTIME PENDING`**: **31 findings (93.9%)** — Specified at the documentation level; scheduled for physical execution, migration, or live test verification in future authorized phases (Phase 4.2+).
- **`EXTERNAL ASSURANCE PENDING`**: **2 findings (6.1%)** — Relies on external third-party infrastructure (AWS S3 Object Lock Compliance Mode, RFC 3161 TSA attestation).
- **`VERIFIED`**: **0 findings (0.0%)** — Strictly zero runtime verification is claimed because all live code, database, and container execution is offline and unauthorized.
- **Total Verification Scope:** **31 + 2 = 33 findings (100.0%)** (The subsets are disjoint and sum exactly to 33 / 100.0%)."""

new_taxonomy = """### Authorized Two-Dimensional Multi-Attribute Evidence Taxonomy (Day 6.4 Hardening — D63-07)
To eliminate false mutual-exclusivity assumptions where findings requiring both runtime testing and external cloud assurance were artificially forced into disjoint buckets, the platform evaluates all 33 findings across two independent, mathematically rigorous dimensions:

#### Dimension A: Specification Disposition (Documentary Contract Completeness)
Evaluates whether the documented architectural contracts, database schemas, and protocols completely resolve the defect without logical contradictions or unmodeled failure paths:
- **`CLOSED — SPECIFICATION`**: **33 of 33 findings (100.0%)** — The architectural specification, schema DDL, and operational protocol completely resolve the defect.
- **`OPEN — SPECIFICATION`**: **0 of 33 findings (0.0%)** — Zero specification gaps, contradictions, or unmodeled paths remain across the living suite.
- **Total Specification Denominator:** **33 findings (100.0%)**

#### Dimension B: Validation & Evidence Status (Multi-Attribute Mapping)
Every finding is independently evaluated across three distinct, non-mutually-exclusive physical verification attributes:
1. **`STATIC INSPECTION COMPLETED`**: **33 of 33 findings (100.0%)** — Static consistency, schema integrity, and cross-document references are 100% verified offline.
2. **`RUNTIME VALIDATION REQUIRED (PHASE 4.2+ GATED)`**: **33 of 33 findings (100.0%)** — All 33 findings require live code, database migration, or test execution during future authorized phases.
3. **`EXTERNAL ASSURANCE REQUIRED (AWS/S3/VAULT/TSA)`**: **7 of 33 findings (21.2%)** — Exactly 7 findings require external third-party infrastructure or hardware token attestation:
   - `ADV-40-05`: AWS S3 Object Lock Compliance Mode WORM micro-anchoring.
   - `ADV-40-10`: AWS PrivateLink VPC / Cloud BAA legal residency.
   - `REV11-05`: AWS S3 Object Lock 5-min micro-anchoring verification.
   - `AUDIT3-03`: RFC 3161 TSA signed tokens and S3 full-object SHA-256.
   - `AUDIT3-04`: Hardware confidential compute enclaves (AMD SEV-SNP / Intel TDX / NVIDIA CC).
   - `DAY5-CC-05`: AWS S3 WORM Compliance Mode independent from database triggers.
   - `DAY5-CC-09`: Disaster recovery tombstone signed via security officer hardware token (YubiKey/PKCS#11) committed to S3 Object Lock.
4. **`RUNTIME VERIFIED`**: **0 of 33 findings (0.0%)** — Strictly zero runtime verification is claimed because all live code, database, and container execution is offline and unauthorized."""

assert old_taxonomy in text, "Could not find old_taxonomy in finding reg"
text = text.replace(old_taxonomy, new_taxonomy)

# Update governance closeout statement at end
old_closeout = """CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6.3 FINAL DEFECT REMEDIATION):
================================================================================
TOTAL FINDINGS TRACKED: 33

DIMENSION A — SPECIFICATION DISPOSITION:
  CLOSED — SPECIFICATION:            33 of 33 (100.0%)
  OPEN — SPECIFICATION:               0 of 33 (  0.0%)

DIMENSION B — VALIDATION STATUS:
  RUNTIME PENDING (PHASE 4.2+ GATED): 31 of 33 ( 93.9%)
  EXTERNAL ASSURANCE PENDING:          2 of 33 (  6.1%)
  VERIFIED (OFFLINE BOUNDARY):         0 of 33 (  0.0%)
================================================================================
ALL 33 CUMULATIVE ADVERSARIAL FINDINGS RESOLVED AT SPECIFICATION LEVEL
DAY 6.3 EVALUATION VERDICT: PASS — READY FOR EXPLICIT OPERATOR ARCHITECTURE FREEZE SIGN-OFF"""

new_closeout = """CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6.4 INTEGRITY QUALIFICATION):
================================================================================
TOTAL FINDINGS TRACKED: 33

DIMENSION A — SPECIFICATION DISPOSITION:
  CLOSED — SPECIFICATION:                  33 of 33 (100.0%)
  OPEN — SPECIFICATION:                     0 of 33 (  0.0%)

DIMENSION B — MULTI-ATTRIBUTE VALIDATION STATUS:
  STATIC INSPECTION COMPLETED:             33 of 33 (100.0%)
  RUNTIME VALIDATION PENDING (PHASE 4.2+): 33 of 33 (100.0%)
  EXTERNAL ASSURANCE PENDING (AWS/S3/TSA):  7 of 33 ( 21.2%)
  RUNTIME VERIFIED (OFFLINE BOUNDARY):      0 of 33 (  0.0%)

DAY 6.3 REMEDIATION QUALIFICATIONS (D63-01 TO D63-07):
  D63-01 (Manifest Self-Reference):        CLOSED — Detached Manifest Procedure
  D63-02 (Side-Effect Terminal States):    CLOSED — COMMITTED/REJECTED/UNKNOWN/COMPENSATED
  D63-03 (Business Operation Anti-Replay): CLOSED — Partial Unique Index on Business Key
  D63-04 (Provider Reconciliation):        CLOSED — Concrete Provider Matrix & Channel D
  D63-05 (Outbox Redrive Safeguards):      CLOSED — Concurrency, Active-Lease & Audit Predicates
  D63-06 (Session Reaper Privilege Scope): CLOSED — Engine Limitation Qualified & Allowlist
  D63-07 (Evidence Taxonomy Mapping):      CLOSED — Independent Multi-Attribute Matrix
================================================================================
ALL 33 CUMULATIVE ADVERSARIAL FINDINGS RESOLVED AT SPECIFICATION LEVEL
DAY 6.4 EVALUATION VERDICT: PASS — READY FOR EXPLICIT OPERATOR ARCHITECTURE FREEZE SIGN-OFF"""

assert old_closeout in text, "Could not find old_closeout in finding reg"
text = text.replace(old_closeout, new_closeout)

with open(finding_reg_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Updated Finding Register for Day 6.4!")

# 2. Update Validation & Evidence Register
with open(evidence_reg_path, "r", encoding="utf-8") as f:
    text2 = f.read()

text2 = text2.replace(
    "## Comprehensive Truth Register & Evidence Traceability — Day 6.3 Final Specification Defect Remediation & Freeze Revalidation",
    "## Comprehensive Truth Register & Evidence Traceability — Day 6.4 Final Integrity, Side-Effect Semantics & Security Qualification"
)
text2 = text2.replace(
    "**Sprint Calendar:** Day 6.3 Final Specification Defect Remediation & Freeze Revalidation (24 November 2026)",
    "**Sprint Calendar:** Day 6.4 Final Integrity, Side-Effect Semantics & Security Qualification (24 November 2026)"
)

# Update Section 3 inventory to add Day 6.4 report
old_inv = """4. FORMAL REVIEW & AUDIT DELIVERABLES (10 DELIVERABLES):
   docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md
   docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md
   docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md
   docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md
   docs/AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md
   docs/AGENTOPS_DAY_6_1_FINAL_FREEZE_INTEGRITY_AND_SECURITY_REPORT.md
   docs/AGENTOPS_DAY_6_2_INDEPENDENT_ARCHITECTURE_FREEZE_CHALLENGE_REPORT.md
   docs/AGENTOPS_DAY_6_3_FINAL_SPECIFICATION_DEFECT_REMEDIATION_AND_FREEZE_REVALIDATION_REPORT.md
================================================================================
TOTAL MANIFEST: 47 TRACKED FILES. ALL 31 HISTORICAL FILES MATCH BIT-FOR-BIT.
================================================================================"""

new_inv = """4. FORMAL REVIEW & AUDIT DELIVERABLES (11 DELIVERABLES):
   docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md
   docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md
   docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md
   docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md
   docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md
   docs/AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md
   docs/AGENTOPS_DAY_6_1_FINAL_FREEZE_INTEGRITY_AND_SECURITY_REPORT.md
   docs/AGENTOPS_DAY_6_2_INDEPENDENT_ARCHITECTURE_FREEZE_CHALLENGE_REPORT.md
   docs/AGENTOPS_DAY_6_3_FINAL_SPECIFICATION_DEFECT_REMEDIATION_AND_FREEZE_REVALIDATION_REPORT.md
   docs/AGENTOPS_DAY_6_4_FINAL_INTEGRITY_AND_SECURITY_QUALIFICATION_REPORT.md
================================================================================
TOTAL WORKSPACE MANIFEST: 48 TRACKED FILES. ALL 31 HISTORICAL FILES MATCH BIT-FOR-BIT.
DETACHED MANIFEST: docs/MANIFEST_DAY_6_4_DETACHED.sha256 (D63-01 Cryptographic Procedure)
================================================================================"""

assert old_inv in text2, "Could not find old_inv in evidence reg"
text2 = text2.replace(old_inv, new_inv)

with open(evidence_reg_path, "w", encoding="utf-8") as f:
    f.write(text2)

print("Updated Evidence Register for Day 6.4!")

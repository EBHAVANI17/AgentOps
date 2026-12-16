import os

base_dir = "agentops-platform"
finding_reg_path = os.path.join(base_dir, "docs", "AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md")
evidence_reg_path = os.path.join(base_dir, "docs", "AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md")

# 1. Update Finding Register
with open(finding_reg_path, "r", encoding="utf-8") as f:
    text = f.read()

# Update title and metadata
text = text.replace(
    "## Master Finding Lifecycle & Remediation Status — Day 6.2 Independent Architecture Freeze Challenge",
    "## Master Finding Lifecycle & Remediation Status — Day 6.3 Final Specification Defect Remediation & Freeze Revalidation"
)
text = text.replace(
    "**Sprint Calendar:** Day 6.2 Independent Architecture Freeze Challenge (24 November 2026)",
    "**Sprint Calendar:** Day 6.3 Final Specification Defect Remediation & Freeze Revalidation (24 November 2026)"
)

# Update Status Terminology & Metrics for DEF-08
old_metrics = """### Authorized Status Terminology (Day 6.2 Four-Way Governance Taxonomy)
In accordance with enterprise governance for the Day 6.2 Independent Freeze Challenge, findings are evaluated under four mutually exclusive categories:
- **`CLOSED — SPECIFICATION`**: The documented design and relational contracts completely resolve the architectural defect, with concrete acceptance criteria established.
- **`OPEN — SPECIFICATION`**: The architecture documents still contain a logical contradiction, unmodeled failure path, or missing requirement.
- **`RUNTIME PENDING`**: The requirement is specified at the documentation level, but requires physical code execution, database migrations, or live test harness verification.
- **`EXTERNAL ASSURANCE PENDING`**: The requirement depends on an external cloud provider (e.g. AWS S3 Object Lock), third-party payment/tool API, or independent security officer attestation.

### Cumulative Metric Summary (Day 5.1 Remediation Hardening)
- **Total Tracked Findings:** 33 findings
  - 10 Original Master Architecture Findings (`ADV-40-01` to `ADV-40-10`)
  - 5 Second Review Findings (`REV11-01` to `REV11-05`)
  - 4 Targeted Specification Findings (`REV12-01` to `REV12-04`)
  - 4 Day 1 Independent Review Findings (`AUDIT3-01` to `AUDIT3-04`)
  - 10 Day 5 Cross-Document Consistency Findings (`DAY5-CC-01` to `DAY5-CC-10`)
- **Status Breakdown:**
  - `CLOSED — DOCUMENTED, VALIDATION PENDING`: 33 findings (100.0%)
  - `OPEN`: 0 findings (0.0%)
  - `PARTIALLY CLOSED`: 0 findings (0.0%)
  - `DEFERRED`: 0 findings (0.0%)"""

new_metrics = """### Authorized Two-Dimensional Status Taxonomy (Day 6.3 Governance Hardening — DEF-08)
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

assert old_metrics in text, "Could not find old_metrics in finding reg"
text = text.replace(old_metrics, new_metrics)

# Update governance closeout statement at end
old_closeout = """CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6.2 INDEPENDENT FREEZE CHALLENGE):
================================================================================
TOTAL FINDINGS TRACKED: 33
CLOSED — SPECIFICATION: 33 (100.0%)
OPEN — SPECIFICATION: 0 (0.0%)
RUNTIME PENDING (PHASE 4.2+ GATED): 31 (93.9%)
EXTERNAL ASSURANCE PENDING (AWS/S3/VAULT/TSA): 2 (6.1%)
================================================================================
ALL 33 CUMULATIVE ADVERSARIAL FINDINGS RESOLVED AT SPECIFICATION LEVEL
DAY 6.2 EVALUATION VERDICT: PASS — READY FOR OPERATOR FREEZE SIGN-OFF"""

new_closeout = """CONSOLIDATED ADVERSARIAL FINDING REGISTER STATUS (DAY 6.3 FINAL DEFECT REMEDIATION):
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

assert old_closeout in text, "Could not find old_closeout in finding reg"
text = text.replace(old_closeout, new_closeout)

with open(finding_reg_path, "w", encoding="utf-8") as f:
    f.write(text)

print("Updated Finding Register for Day 6.3!")

# 2. Update Validation & Evidence Register
with open(evidence_reg_path, "r", encoding="utf-8") as f:
    text2 = f.read()

text2 = text2.replace(
    "## Comprehensive Truth Register & Evidence Traceability — Day 6.2 Independent Architecture Freeze Challenge",
    "## Comprehensive Truth Register & Evidence Traceability — Day 6.3 Final Specification Defect Remediation & Freeze Revalidation"
)
text2 = text2.replace(
    "**Sprint Calendar:** Day 6.2 Independent Architecture Freeze Challenge (24 November 2026)",
    "**Sprint Calendar:** Day 6.3 Final Specification Defect Remediation & Freeze Revalidation (24 November 2026)"
)

# Update Section 3 inventory to 47 files
old_inv = """COMPLETE PLATFORM REPOSITORY INVENTORY (DAY 6.2 INDEPENDENT CHALLENGE — 46 FILES):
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

new_inv = """COMPLETE PLATFORM REPOSITORY INVENTORY (DAY 6.3 FINAL DEFECT REMEDIATION — 47 FILES):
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

4. FORMAL REVIEW & AUDIT DELIVERABLES (10 DELIVERABLES):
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

assert old_inv in text2, "Could not find old_inv in evidence reg"
text2 = text2.replace(old_inv, new_inv)

with open(evidence_reg_path, "w", encoding="utf-8") as f:
    f.write(text2)

print("Updated Evidence Register for Day 6.3!")

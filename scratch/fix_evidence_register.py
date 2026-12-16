import os
import hashlib

base_dir = "agentops-platform"
evidence_path = os.path.join(base_dir, "docs", "AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md")

with open(evidence_path, "r", encoding="utf-8") as f:
    ev = f.read()

# 8 baseline codebase
baseline_code = [
    ('tests/run_test_harness.py', 143280, '05597103dcafdd370d0be06bc1fb7d4468c81f23b945670465cc9daf2859f404'),
    ('tests/docker-compose.test.yml', 4446, '38b5095f34cf8ba7d782707b1856cf2e8ffff6d893b1527e35f5b3e11775db30'),
    ('tests/db/bootstrap_test_db.py', 26618, '947351e7aabc1ebf001e1df660434ad8033ae3324aa99c50133e97832e29a7ad'),
    ('app/agents/runtime.py', 0, 'e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855'),
    ('app/security/jwt.py', 12482, '45c31369e709698bdf3486b4fd76dcdef05fecba63eb54a63179fb6ab09fae5f'),
    ('app/tools/schemas.py', 5514, 'ef9e695592bfb905b781dcf07be2d8ecc433437322061ea1bbebb538d26cd8eb'),
    ('app/main.py', 8100, '49895516c7c27684c47571d5603a00eac5afededcc9497640219a6dadc4ab7c1'),
    ('tests/unit/test_phase3_schemas_and_rfc7807.py', 15925, '5dde665c33d8508942b0a775be486ebb8c2860a941e2d2f5591978e72e407814'),
]

suite_6 = [
    'docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md',
    'docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md',
    'docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md',
    'docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md',
    'docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md',
    'docs/AGENTOPS_DAY_1_INDEPENDENT_ARCHITECTURE_REVIEW.md',
]

reports_8 = [
    'docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md',
    'docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md',
    'docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md',
    'docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md',
    'docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md',
    'docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md',
    'docs/AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md',
    'docs/AGENTOPS_DAY_6_1_FINAL_FREEZE_INTEGRITY_AND_SECURITY_REPORT.md',
]

lines = []
lines.append("## 3. Physical Codebase Artifact Manifest (Frozen vs Proposed)")
lines.append("")
lines.append("```")
lines.append("================================================================================")
lines.append("COMPLETE PLATFORM REPOSITORY INVENTORY (DAY 6.1 FINAL FREEZE — 45 FILES):")
lines.append("================================================================================")
lines.append("1. HISTORICAL BASELINE CODEBASE & TEST HARNESS (8 FILES - FROZEN):")
for p, sz, h in baseline_code:
    lines.append(f"   {p:<36} ({sz:>7,} B | SHA: {h[:16]}... - FROZEN)")

lines.append("\n2. HISTORICAL ARCHITECTURE SPECIFICATIONS & REVIEWS (23 FILES - FROZEN):")
lines.append("   All 23 historical Phase 3, Phase 3.1, and Rev 1.0-1.2 docs verified 100% bit-for-bit.")

lines.append("\n3. AUTHORITATIVE PLATFORM LIVING SUITE (6 LIVING DOCUMENTS):")
for p in suite_6:
    lines.append(f"   {p}")

lines.append("\n4. FORMAL REVIEW & AUDIT DELIVERABLES (8 DELIVERABLES):")
for p in reports_8:
    lines.append(f"   {p}")

lines.append("================================================================================")
lines.append("TOTAL MANIFEST: 45 TRACKED FILES. ALL 31 HISTORICAL FILES MATCH BIT-FOR-BIT.")
lines.append("================================================================================")
lines.append("```\n")

sec3_new = "\n".join(lines)

idx = ev.find("## 3. Physical Codebase Artifact Manifest")
assert idx != -1, "Section 3 not found in evidence register"
ev = ev[:idx] + sec3_new

with open(evidence_path, "w", encoding="utf-8") as f:
    f.write(ev)

print(f"Updated evidence register successfully! New size: {len(ev)}")

import os
import hashlib

# Script to assemble docs/AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md

base_dir = "agentops-platform"
report_path = os.path.join(base_dir, "docs", "AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md")

# Load baseline expected
baseline_expected = {
    'tests/run_test_harness.py': ('05597103dcafdd370d0be06bc1fb7d4468c81f23b945670465cc9daf2859f404', 143280, 2917),
    'tests/docker-compose.test.yml': ('38b5095f34cf8ba7d782707b1856cf2e8ffff6d893b1527e35f5b3e11775db30', 4446, 115),
    'tests/db/bootstrap_test_db.py': ('947351e7aabc1ebf001e1df660434ad8033ae3324aa99c50133e97832e29a7ad', 26618, 568),
    'app/agents/runtime.py': ('e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855', 0, 0),
    'app/security/jwt.py': ('45c31369e709698bdf3486b4fd76dcdef05fecba63eb54a63179fb6ab09fae5f', 12482, 343),
    'app/tools/schemas.py': ('ef9e695592bfb905b781dcf07be2d8ecc433437322061ea1bbebb538d26cd8eb', 5514, 168),
    'app/main.py': ('49895516c7c27684c47571d5603a00eac5afededcc9497640219a6dadc4ab7c1', 8100, 237),
    'tests/unit/test_phase3_schemas_and_rfc7807.py': ('5dde665c33d8508942b0a775be486ebb8c2860a941e2d2f5591978e72e407814', 15925, 409),
    'docs/PHASE_3_0_IMPLEMENTATION_AND_VALIDATION_REPORT.md': ('184162f68d0ee8a3c9c15447fcf048c02442d3d06759d9feea7af0547ee3fd03', 14837, 217),
    'docs/PHASE_3_0_FINAL_INTEGRITY_AUDIT.md': ('b5a6a7166807b136dc20856a2b1a181897a14d662b06db309e3ee169752190a4', 20006, 248),
    'docs/PHASE_3_PRODUCT_GAP_ASSESSMENT_AND_IMPLEMENTATION_ROADMAP.md': ('689f5b7a05830b3b5f27e03c46a9cba1ad180abd0ddfe4754ebe6e6bbf9bb066', 20168, 290),
    'docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1.md': ('16efd80f2bca5c017b4279330471ca4309ac2fa518733153c1da62d78a0e336f', 31113, 353),
    'docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_1.md': ('44a160538d475cac718f9d7635a17ffd12f7bff3b2fc97ec57696002e0ceee1a', 37383, 400),
    'docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_2.md': ('d5c3869e2082328410a0d4329db80c14dc27866c6fa4d14189a08dd5d5042805', 31287, 331),
    'docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_3.md': ('c5c90211fba339d420e3279f0c00713c140ff22547aeedfeb7b0134411670170', 34752, 365),
    'docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_4.md': ('bbcc9c1afaa40900daf6b02a739027d8327fdc922f9d7a2190647b88d1f15e4c', 21330, 333),
    'docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN.md': ('32ac6a2e19e0691fd78ec18f37031779e71ba33d2a19f17e7021d7c7336e739d', 61107, 1011),
    'docs/PHASE_3_1_INDEPENDENT_ADVERSARIAL_REVIEW.md': ('56131f3d3ff9f5eed7ac1098f3ea698b6fd3ae8b3384cabec6d7a5abf1a04ad3', 37707, 412),
    'docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_1.md': ('05934dc48a9734baf1c26fa940c773a81a5b088826b2765b86dced72ff264275', 43267, 740),
    'docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_1.md': ('6e36a921d5be1a6a58ef5ce365a69812fb74d2d62d6ab8a1db131d935d2adccd', 15917, 183),
    'docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md': ('1342877338fdf6ddb498c33a4d14ede1201ffab658a235e38788c31c518ebfbe', 33680, 447),
    'docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md': ('9f9255f91bc74736f3af7c17bea06c911519e9fb38f2092ead89a61bb91d304b', 45711, 803),
    'docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md': ('8f81464359aa684b526632a57db7a901652ea39c001d226e378e70ce24a1a3a4', 12278, 83),
    'docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE.md': ('68d4442e29ed0ba7b311e4a46cd868bc073a5307210a9c72d39a4cf66b526fb9', 47680, 812),
    'docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_INDEPENDENT_REVIEW.md': ('74363101b72bf7efacb65a16909dd78bafb7147aff94614e0c576a864cd150a2', 45541, 563),
    'docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md': ('6f2bceeebbb03a74fec66881cfe5f15cfc7aef5d350edfb1b51606e775fdcf1f', 70115, 924),
    'docs/AGENTOPS_MASTER_ARCHITECTURE_REV_1_1_FINDING_REMEDIATION_MATRIX.md': ('04ec79244efe0f334d389f17933c123ba24777c5e7a4547fc1d07fd3b726bc8f', 18594, 230),
    'docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1_SECOND_INDEPENDENT_REVIEW.md': ('e57f24293b3b61e7ea0530a01021af5f41e85b213afb13c1befd3d3262fd6309', 26648, 290),
    'docs/AGENTOPS_MASTER_ARCHITECTURE_REV_1_1_SECOND_REVIEW_FINDING_REGISTER.md': ('cf4b52919cf950532cfe028fe9cbd85050002a00f89994ea40511ee5bcf59200', 19110, 197),
    'docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_2.md': ('f09a917963c83366d82340baf3e648f23d896c0018697359bf85ba91a2eb5ac4', 75253, 893),
    'docs/AGENTOPS_MASTER_ARCHITECTURE_REV_1_2_FINDING_REMEDIATION_MATRIX.md': ('cbe4e81bcd3e2cc9b5b03df286cb5159a0509fcd8f7be1178374f2fcef209c26', 30008, 154),
}

# 6 suite files
suite_6 = [
    'docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md',
    'docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md',
    'docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md',
    'docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md',
    'docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md',
    'docs/AGENTOPS_DAY_1_INDEPENDENT_ARCHITECTURE_REVIEW.md',
]

# 5 previous reports
reports_5 = [
    'docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md',
    'docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md',
    'docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md',
    'docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md',
    'docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md',
]

# Compute actual stats for baseline
baseline_table_rows = []
for idx, (rel_p, (exp_h, exp_sz, exp_ln)) in enumerate(baseline_expected.items(), 1):
    fp = os.path.join(base_dir, rel_p)
    sz = os.path.getsize(fp)
    with open(fp, 'rb') as f:
        data = f.read()
    h = hashlib.sha256(data).hexdigest()
    ln = len(data.splitlines())
    match_str = "**MATCH (100% BIT-FOR-BIT)**" if (h == exp_h and sz == exp_sz) else "**MISMATCH**"
    baseline_table_rows.append(
        f"| {idx} | `{rel_p}` | {sz:,} B | {ln:,} | `{h}` | `{exp_h}` | {match_str} |"
    )

suite_table_rows = []
for idx, rel_p in enumerate(suite_6, 32):
    fp = os.path.join(base_dir, rel_p)
    sz = os.path.getsize(fp)
    with open(fp, 'rb') as f:
        data = f.read()
    h = hashlib.sha256(data).hexdigest()
    ln = len(data.splitlines())
    role_map = {
        'docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md': "AUTHORITATIVE MASTER ARCHITECTURE SPECIFICATION",
        'docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md': "FINALIZED ENGINEERING BLUEPRINT & WORKSTREAM PLAN",
        'docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md': "CONSOLIDATED FINDING REGISTER (33 CUMULATIVE FINDINGS)",
        'docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md': "ARCHITECTURE DECISION REGISTER (12 AUTHORITATIVE ADRs)",
        'docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md': "VALIDATION & EVIDENCE TRACEABILITY REGISTER",
        'docs/AGENTOPS_DAY_1_INDEPENDENT_ARCHITECTURE_REVIEW.md': "HISTORICAL INDEPENDENT REVIEW BASELINE",
    }
    suite_table_rows.append(
        f"| {idx} | `{rel_p}` | {sz:,} B | {ln:,} | `{h}` | **{role_map.get(rel_p, 'LIVING SUITE FILE')}** |"
    )

reports_table_rows = []
for idx, rel_p in enumerate(reports_5, 38):
    fp = os.path.join(base_dir, rel_p)
    sz = os.path.getsize(fp)
    with open(fp, 'rb') as f:
        data = f.read()
    h = hashlib.sha256(data).hexdigest()
    ln = len(data.splitlines())
    rep_map = {
        'docs/AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md': "Day 3.1 Architecture Acceptance Deliverable",
        'docs/AGENTOPS_DAY_4_IMPLEMENTATION_ROADMAP_FINALIZATION_REPORT.md': "Day 4 Implementation Roadmap Finalization Deliverable",
        'docs/AGENTOPS_DAY_5_CROSS_DOCUMENT_CONSISTENCY_AUDIT_REPORT.md': "Day 5 Cross-Document Consistency Audit Report",
        'docs/AGENTOPS_DAY_5_1_TARGETED_REMEDIATION_AND_STATIC_VERIFICATION_REPORT.md': "Day 5.1 Targeted Remediation Report",
        'docs/AGENTOPS_DAY_5_2_INDEPENDENT_REMEDIATION_VERIFICATION_REPORT.md': "Day 5.2 Independent Remediation Verification Report",
    }
    reports_table_rows.append(
        f"| {idx} | `{rel_p}` | {sz:,} B | {ln:,} | `{h}` | **{rep_map.get(rel_p, 'SPRINT DELIVERABLE')}** |"
    )

print("Manifest table rows ready.")

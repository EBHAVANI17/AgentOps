import hashlib
import os

repo_root = r"agentops-platform"

files_to_check = [
    # 5 Frozen Core Codebase Files
    "tests/run_test_harness.py",
    "tests/docker-compose.test.yml",
    "tests/db/bootstrap_test_db.py",
    "app/agents/runtime.py",
    "app/security/jwt.py",
    # 5 Phase 3.0 Deliverables / Baseline Files
    "app/tools/schemas.py",
    "app/main.py",
    "tests/unit/test_phase3_schemas_and_rfc7807.py",
    "docs/PHASE_3_0_IMPLEMENTATION_AND_VALIDATION_REPORT.md",
    "docs/PHASE_3_0_FINAL_INTEGRITY_AUDIT.md",
    # 6 Historical Phase 3 Architecture / Analytical Documents
    "docs/PHASE_3_PRODUCT_GAP_ASSESSMENT_AND_IMPLEMENTATION_ROADMAP.md",
    "docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1.md",
    "docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_1.md",
    "docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_2.md",
    "docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_3.md",
    "docs/PHASE_3_ARCHITECTURE_REVIEW_AND_IMPLEMENTATION_READINESS_REV_1_4.md",
    # 7 Phase 3.1 Design, Reviews, and Remediation Documents
    "docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN.md",
    "docs/PHASE_3_1_INDEPENDENT_ADVERSARIAL_REVIEW.md",
    "docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_1.md",
    "docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_1.md",
    "docs/PHASE_3_1_SECOND_INDEPENDENT_ADVERSARIAL_REVIEW.md",
    "docs/PHASE_3_1_AGENT_EXECUTION_ARCHITECTURE_AND_RUNTIME_DESIGN_REV_1_2.md",
    "docs/PHASE_3_1_FINDING_REMEDIATION_MATRIX_REV_1_2.md",
    # 2 Phase 4.1 Master Architecture & First Review Documents
    "docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE.md",
    "docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_INDEPENDENT_REVIEW.md",
    # 2 Phase 4.1 Revision 1.1 Specification & Matrix Documents
    "docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1.md",
    "docs/AGENTOPS_MASTER_ARCHITECTURE_REV_1_1_FINDING_REMEDIATION_MATRIX.md",
    # 2 Phase 4.1 Revision 1.1 Second Independent Review Documents
    "docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_1_SECOND_INDEPENDENT_REVIEW.md",
    "docs/AGENTOPS_MASTER_ARCHITECTURE_REV_1_1_SECOND_REVIEW_FINDING_REGISTER.md",
    # 2 Phase 4.1 Revision 1.2 Master Architecture & Remediation Matrix Deliverables
    "docs/AGENTOPS_ENTERPRISE_PLATFORM_MASTER_ARCHITECTURE_REV_1_2.md",
    "docs/AGENTOPS_MASTER_ARCHITECTURE_REV_1_2_FINDING_REMEDIATION_MATRIX.md",
    # 6 Consolidated Authoritative Suite Documents
    "docs/AGENTOPS_DAY_1_INDEPENDENT_ARCHITECTURE_REVIEW.md",
    "docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md",
    "docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md",
    "docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md",
    "docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md",
    "docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md"
]

results = []
for p in files_to_check:
    full = os.path.join(repo_root, p.replace("/", os.sep))
    data = open(full, "rb").read()
    sha = hashlib.sha256(data).hexdigest()
    sz = len(data)
    lines = len(data.splitlines())
    results.append((p, sha, sz, lines))

print(f"Total checked: {len(results)}")
for r in results:
    print(f"'{r[0]}': ('{r[1]}', {r[2]}, {r[3]}),")

import shutil
import os

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

files_to_mirror = [
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_7_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    'PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md',
    'PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    'PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_CHANGELOG.md',
    'PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md',
    'PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md',
    'PHASE_2_5_V3_4_10_REVISION_1_7_REMEDIATION_PLAN.md',
    'PHASE_2_5_V3_4_10_REVISION_1_7_SCHEMA_VERIFIER_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_7_TEST_MATRIX.md',
    'PHASE_2_5_V3_4_10_REVISION_1_7_REMEDIATION_REPORT.md'
]

for fname in files_to_mirror:
    src = os.path.join(docs_dir, fname)
    dst = os.path.join(artifact_dir, fname)
    if os.path.exists(src):
        shutil.copyfile(src, dst)
        print(f"Mirrored {fname} to artifacts.")
    else:
        print(f"Warning: {src} not found!")

print("All artifacts successfully synchronized!")

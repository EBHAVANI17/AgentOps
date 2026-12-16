import hashlib
import os
import shutil

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

files_to_mirror = [
    'PHASE_2_5_V3_4_10_REVISION_1_8_REMEDIATION_PLAN.md',
    'PHASE_2_5_V3_4_10_REVISION_1_8_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_8_SCHEMA_VERIFIER_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_8_CONCURRENCY_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_REVISION_1_8_TEST_MATRIX.md',
    'PHASE_2_5_V3_4_10_REVISION_1_8_REMEDIATION_REPORT.md',
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    'PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md',
    'PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    'PHASE_2_5_V3_4_10_CHANGELOG.md',
    'PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md',
    'PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md',
    'PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_REVISION_1_7_INDEPENDENT_ADVERSARIAL_AUDIT.md'
]

# Calculate hashes
hashes = {}
for fname in files_to_mirror:
    fpath = os.path.join(docs_dir, fname)
    if os.path.exists(fpath):
        with open(fpath, 'rb') as f:
            hashes[fname] = hashlib.sha256(f.read()).hexdigest()
    else:
        hashes[fname] = 'FILE_NOT_FOUND'

print("Computed hashes for all files:")
for k, v in hashes.items():
    print(f"  {k}: {v[:16]}...")

# Copy to artifact directory
copied = 0
for fname in files_to_mirror:
    src = os.path.join(docs_dir, fname)
    dst = os.path.join(artifact_dir, fname)
    if os.path.exists(src):
        shutil.copy2(src, dst)
        copied += 1
print(f"Successfully copied {copied} files to artifact directory: {artifact_dir}")

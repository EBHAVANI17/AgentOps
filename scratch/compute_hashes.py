import hashlib
import glob
import os

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
target_patterns = [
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
]

print("Calculating SHA-256 hashes:")
hashes = {}
for name in target_patterns:
    path = os.path.join(docs_dir, name)
    if os.path.exists(path):
        with open(path, 'rb') as f:
            h = hashlib.sha256(f.read()).hexdigest()
        hashes[name] = h
        print(f"| `{name}` | `{h}` |")
    else:
        print(f"Missing: {name}")

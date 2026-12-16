import os, hashlib

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
target_docs = [
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_REPORT.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md'
]

print("Current file hashes on disk:")
for d in target_docs:
    p = os.path.join(docs_dir, d)
    with open(p, 'rb') as f:
        h = hashlib.sha256(f.read()).hexdigest()
        sz = os.path.getsize(p)
    print(f"| `{d}` | `{h}` | {sz:,} bytes |")

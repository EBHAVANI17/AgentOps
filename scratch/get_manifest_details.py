import os, hashlib

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
doc_names = [
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_2_REPORT.md'
]

for name in doc_names:
    p = os.path.join(docs_dir, name)
    with open(p, 'rb') as f:
        data = f.read()
    h = hashlib.sha256(data).hexdigest()
    lines = data.decode('utf-8', errors='replace').splitlines()
    print(f"File: {name}")
    print(f"  Path: {p}")
    print(f"  Size: {len(data):,} bytes")
    print(f"  SHA-256: {h}")
    print(f"  Line Range: Lines 1–{len(lines):,}")
    print()

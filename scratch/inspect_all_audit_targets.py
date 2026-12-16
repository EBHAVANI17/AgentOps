import os, hashlib, datetime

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
    'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_REPORT.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md'
]

print("=== SOURCE DOCUMENT MANIFEST INSPECTION ===")
manifest_results = []
for d in target_docs:
    p = os.path.join(docs_dir, d)
    exists = os.path.exists(p)
    if not exists:
        print(f"MISSING: {d}")
        continue
    with open(p, 'rb') as f:
        data = f.read()
        h = hashlib.sha256(data).hexdigest()
        sz = len(data)
    line_count = len(data.split(b'\n'))
    mtime = datetime.datetime.fromtimestamp(os.path.getmtime(p)).isoformat()
    manifest_results.append((d, h, sz, line_count, mtime, p))
    print(f"Inspected: {d} | {sz:,} bytes | {line_count:,} lines | SHA-256: {h}")

# Verify mirror equality between doc 1 and doc 2
d1_hash = manifest_results[0][1]
d2_hash = manifest_results[1][1]
print(f"\nMirror Equality Check: Contract 1 == Contract 2? {d1_hash == d2_hash}")

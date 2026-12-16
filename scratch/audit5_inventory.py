import hashlib
import os

docs = [
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_4_REPORT.md',
    r'c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_4.md'
]

print("| Document Name | File Size (Bytes) | SHA-256 Checksum |")
print("|:---|:---:|:---:|")
hashes = {}
for d in docs:
    fname = os.path.basename(d)
    with open(d, 'rb') as f:
        data = f.read()
    h = hashlib.sha256(data).hexdigest()
    hashes[fname] = (len(data), h)
    print(f"| `{fname}` | {len(data):,} | `{h}` |")

# Check if contract 1 and contract 2 are byte-identical
with open(docs[0], 'rb') as f1, open(docs[1], 'rb') as f2:
    d1 = f1.read()
    d2 = f2.read()
    print("\nSQL Contracts Byte-for-Byte Identical:", d1 == d2)

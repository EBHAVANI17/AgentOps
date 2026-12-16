import os, hashlib, shutil
from generate_81_assertions_v2 import generate_assertions_sql_v2

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

verifier_sql = generate_assertions_sql_v2()

# Compute SHA-256 for key files
files_to_hash = [
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_FRESH_INDEPENDENT_ADVERSARIAL_AUDIT.md'
]

hashes = {}
for fn in files_to_hash:
    fp = os.path.join(docs_dir, fn)
    if os.path.exists(fp):
        with open(fp, 'rb') as f:
            data = f.read()
            hashes[fn] = (hashlib.sha256(data).hexdigest(), len(data))
    else:
        hashes[fn] = ('MISSING', 0)

# Build manifest table rows
manifest_rows = []
for fn in files_to_hash:
    h, sz = hashes[fn]
    desc = "Contract File"
    if 'SCHEMA_VERIFIER' in fn:
        desc = "81 Assertions / Option 2"
    elif 'CLAIM_FUNCTION' in fn:
        desc = "GUC Reset on Early Returns"
    elif 'CONCURRENCY' in fn:
        desc = "Formal Liveness Classification"
    elif 'LOCK_ORDER' in fn:
        desc = "Monotonic Lock Hierarchy"
    elif 'PRIVILEGE' in fn:
        desc = "Option 2 Permissive RLS Matrix"
    elif 'ARCHITECTURE' in fn:
        desc = "Master Architecture (Synchronized)"
    elif 'FRESH_INDEPENDENT' in fn:
        desc = "Independent Audit Findings Baseline"
    elif 'REVISION_1_10_CORRECTED_SQL_CONTRACT' in fn:
        desc = "Exact Byte Mirror (100% Identical)"
    elif 'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT' in fn:
        desc = "Canonical Contract (Synchronized)"
    manifest_rows.append(f"| `{fn}` | `c:\\Users\\Bhavani\\Agent Op\\agentops-platform\\docs\\{fn}` | `{h}` | {sz:,} | {desc} |")

manifest_table = "\n".join(manifest_rows)

template_path = os.path.join(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch', 'report_template.md')
with open(template_path, 'r', encoding='utf-8') as f:
    template = f.read()

report_content = template.replace('__VERIFIER_SQL__', verifier_sql).replace('__MANIFEST_TABLE__', manifest_table)

report_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_2_REPORT.md')
with open(report_path, 'w', encoding='utf-8') as f:
    f.write(report_content)
print(f"Generated {report_path}")

# Copy to artifact directory
artifact_path = os.path.join(artifact_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_2_REPORT.md')
shutil.copyfile(report_path, artifact_path)
print(f"Copied report to artifact directory: {artifact_path}")

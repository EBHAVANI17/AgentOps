import os, glob

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'

# Target docs
docs = [
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_GLOBAL_LOCK_INTERACTION_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_REVISION_1_10_REMEDIATION_REPORT.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md'
]

for d in docs:
    p = os.path.join(docs_dir, d)
    if not os.path.exists(p):
        continue
    with open(p, 'r', encoding='utf-8') as f:
        text = f.read()

    # replace tab followed by ext{ with \text{
    fixed = text.replace('\text{', '\\text{')
    fixed = fixed.replace('\times', '\\times')
    fixed = fixed.replace('\to', '\\to')
    fixed = fixed.replace('\prec', '\\prec')
    fixed = fixed.replace('\min', '\\min')
    fixed = fixed.replace('\max', '\\max')

    # Also make sure double backslashes in math blocks render properly: KaTeX accepts \text{...}
    # If there's a literal tab character before 'ext{', fix it:
    fixed = fixed.replace('\text{', '\\text{')

    if fixed != text:
        with open(p, 'w', encoding='utf-8') as f:
            f.write(fixed)
        print(f"Fixed latex escapes in {d}")
    else:
        print(f"No broken latex in {d}")

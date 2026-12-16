import os, hashlib

p_docs = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
p_art = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

files = [
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md',
    'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md',
    'PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md',
    'PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md',
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md',
    'PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md',
    'PHASE_2_5_V3_4_10_REVISION_1_6_REMEDIATION_REPORT.md'
]

print("=== FINAL SPECIFICATION CHECKSUM INVENTORY ===")
for f in files:
    fd = os.path.join(p_docs, f)
    fa = os.path.join(p_art, f)
    hd = hashlib.sha256(open(fd, 'rb').read()).hexdigest() if os.path.exists(fd) else 'MISSING'
    ha = hashlib.sha256(open(fa, 'rb').read()).hexdigest() if os.path.exists(fa) else 'MISSING'
    print(f'{f}:')
    print(f'  docs   : {hd}')
    print(f'  art    : {ha}')
    print(f'  synced : {hd == ha}')

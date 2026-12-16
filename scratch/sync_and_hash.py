import glob, os, shutil, hashlib

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

files = glob.glob(os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_*.md'))
# Exclude the remediation report itself from the 12 documents count
doc_12 = [f for f in files if 'REVISION_1_3_REMEDIATION_REPORT' not in os.path.basename(f)]
assert len(doc_12) == 12, f'Expected 12 documents, got {len(doc_12)}'

for fpath in doc_12:
    fname = os.path.basename(fpath)
    dest = os.path.join(artifact_dir, fname)
    shutil.copy2(fpath, dest)

hashes = {}
print('=== SHA-256 PARITY MATRIX ===')
for fpath in sorted(doc_12):
    fname = os.path.basename(fpath)
    dest = os.path.join(artifact_dir, fname)
    with open(fpath, 'rb') as f1, open(dest, 'rb') as f2:
        h1 = hashlib.sha256(f1.read()).hexdigest()
        h2 = hashlib.sha256(f2.read()).hexdigest()
    assert h1 == h2, f'Parity mismatch on {fname}'
    hashes[fname] = h1
    print(f'{fname:60} | {h1}')

print('\nAll 12 documents verified identical between docs/ and artifact directory.')

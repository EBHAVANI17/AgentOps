import os, shutil, hashlib

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

parts = ['audit_part1.md', 'audit_part2.md', 'audit_part3.md', 'audit_part4.md']
full_text = ""

for p in parts:
    p_path = os.path.join(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch', p)
    with open(p_path, 'r', encoding='utf-8') as f:
        full_text += f.read() + "\n\n"

audit_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_3.md')
with open(audit_path, 'w', encoding='utf-8') as f:
    f.write(full_text.strip())

h = hashlib.sha256(full_text.strip().encode('utf-8')).hexdigest()
size = len(full_text.strip().encode('utf-8'))
print(f"Generated {audit_path}")
print(f"Size: {size:,} bytes, SHA-256: {h}")

artifact_path = os.path.join(artifact_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_3.md')
shutil.copyfile(audit_path, artifact_path)
print(f"Copied to artifact directory: {artifact_path}")

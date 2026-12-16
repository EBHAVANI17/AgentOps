import os, shutil

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
artifact_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

audit_file = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_3.md')
artifact_file = os.path.join(artifact_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_3.md')

with open(r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch\audit_3_text.md', 'r', encoding='utf-8') as f:
    content = f.read()

with open(audit_file, 'w', encoding='utf-8') as f:
    f.write(content)
print(f"Generated {audit_file} (Size: {len(content):,} bytes)")

shutil.copyfile(audit_file, artifact_file)
print(f"Copied to artifact directory: {artifact_file}")

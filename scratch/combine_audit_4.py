# scratch/combine_audit_4.py
import os, hashlib, shutil

scratch_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\scratch'
docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
art_dir = r'C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e'

parts = ['audit4_part1.md', 'audit4_part2.md', 'audit4_part3.md', 'audit4_part4.md']
full_content = ""

for p in parts:
    p_path = os.path.join(scratch_dir, p)
    with open(p_path, 'r', encoding='utf-8') as f:
        full_content += f.read().strip() + "\n\n"

full_content = full_content.strip() + "\n"

rep_path = os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_4.md')
art_path = os.path.join(art_dir, 'PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_4.md')

with open(rep_path, 'w', encoding='utf-8') as f:
    f.write(full_content)

shutil.copyfile(rep_path, art_path)

sha = hashlib.sha256(full_content.encode('utf-8')).hexdigest()
size = len(full_content.encode('utf-8'))

print(f'Successfully generated {rep_path}')
print(f'Size: {size} bytes')
print(f'SHA-256: {sha}')

import glob, os, re

docs_dir = r'c:\Users\Bhavani\Agent Op\agentops-platform\docs'
files = glob.glob(os.path.join(docs_dir, 'PHASE_2_5_V3_4_10_*.md'))

# Update labels to 'Revision 1.3 — Pending Independent Re-Audit'
for fpath in files:
    with open(fpath, 'r', encoding='utf-8') as f:
        text = f.read()

    text = re.sub(r'\*\*Document Version:\*\*\s*[^\n]+', '**Document Version:** 1.3 (Remediation Candidate — Pending Independent Re-Audit)  ', text)
    text = text.replace('Revision 1.3 — Remediation Candidate', 'Revision 1.3 — Pending Independent Re-Audit')
    text = text.replace('Revision 1.3 Candidate', 'Revision 1.3 — Pending Independent Re-Audit')

    with open(fpath, 'w', encoding='utf-8') as f:
        f.write(text)

print('Updated labels in all 12 documents.')

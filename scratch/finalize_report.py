import os, hashlib, shutil

report_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_4_REMEDIATION_REPORT.md"
artifact_dir = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"

with open(report_path, "r", encoding="utf-8") as f:
    text = f.read()

hashes = {
    'PHASE_2_5_V3_4_10_ARCHITECTURE.md': 'a51f2b830d2a91254d2b08230c407bdd2d39fe353d9b6eb6a3a457ac46c9ac64',
    'PHASE_2_5_V3_4_10_CHANGELOG.md': '51890950b44f25ca575cb7a807d8fd5b50b5c9c725005b97ecf9e403c9f15bc6',
    'PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md': 'c41cfb01a1a36429fef3e09e373a653352bb8d776b621e64695f52b57fddb3a4',
    'PHASE_2_5_V3_4_10_CRYPTOGRAPHIC_BINDING_SPECIFICATION.md': '50adc556e597b65aef46e92eb293ebb4b2e21dcf43086ecae8ba3e3953fc3d2b',
    'PHASE_2_5_V3_4_10_FINDING_TRACEABILITY.md': '3c44625640ae106cb9e0a139011b13fbfb01b33f66a7003a4eaf70a29428dcd7',
    'PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md': 'ba1f79ae37cf0bc8b38a9249f81e438057b8578298372dba79f9d9624284e4d1',
    'PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md': '0a2b5f2f69d2bbc55132094a85811426eee8129ee5f6c9103316945cc47e3b2b',
    'PHASE_2_5_V3_4_10_REMEDIATION_MATRIX.md': '364e9ed6dc2025bf9959ee174471a6b64716e757235ce33a894218b8691e3d55',
    'PHASE_2_5_V3_4_10_RESULT_LIFECYCLE_AND_IDEMPOTENCY.md': 'a2387371d2142a5aafcd1533f59779ff55420b2efd6a74fa87f9f7522cd075eb',
    'PHASE_2_5_V3_4_10_SECURITY_REMEDIATION.md': '9aaae8b7ab11e4af06dc953311a30ae2b1c1c63be62908d6c412396d996c0dd3',
    'PHASE_2_5_V3_4_10_VERIFICATION_REPORT.md': 'cb28bec08c84df65abb960778b0c827582852f03dcc271acc04489a80a2df1b9',
    'PHASE_2_5_V3_4_10_VERIFICATION_REQUIREMENTS.md': '66abec93ea3e36a5a85a9a8a56df072e8778df24fc6a590d1f4f902643df9205',
}

table_lines = [
    "| Document | SHA-256 Checksum |",
    "| :--- | :--- |"
]
for k in sorted(hashes.keys()):
    table_lines.append(f"| `{k}` | `{hashes[k]}` |")

# Find table in text
old_table_start = text.find("| Document | SHA-256 Checksum |")
old_table_end = text.find("\n\n---\n\n## 7.", old_table_start)

new_table_str = "\n".join(table_lines)
# Also compute provisional hash of the report itself
text = text[:old_table_start] + new_table_str + text[old_table_end:]

with open(report_path, "w", encoding="utf-8") as f:
    f.write(text)

# Copy report to artifact directory
dest_report = os.path.join(artifact_dir, os.path.basename(report_path))
shutil.copy2(report_path, dest_report)

rep_hash = hashlib.sha256(open(report_path, "rb").read()).hexdigest()
print(f"Report SHA-256: {rep_hash}")

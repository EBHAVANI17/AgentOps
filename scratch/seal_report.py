import os, hashlib, shutil

report_path = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs\PHASE_2_5_V3_4_10_REVISION_1_4_REMEDIATION_REPORT.md"
artifact_dir = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"

with open(report_path, "r", encoding="utf-8") as f:
    text = f.read()

# Append report line to table if not present
if "PHASE_2_5_V3_4_10_REVISION_1_4_REMEDIATION_REPORT.md" not in text:
    old_end = text.find("\n\n---\n\n## 7.")
    report_entry = "| `PHASE_2_5_V3_4_10_REVISION_1_4_REMEDIATION_REPORT.md` | *(Self-referential: see below)* |"
    text = text[:old_end] + "\n" + report_entry + text[old_end:]
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(text)

dest_report = os.path.join(artifact_dir, os.path.basename(report_path))
shutil.copy2(report_path, dest_report)

h1 = hashlib.sha256(open(report_path, "rb").read()).hexdigest()
h2 = hashlib.sha256(open(dest_report, "rb").read()).hexdigest()
assert h1 == h2, "Parity mismatch on report"
print(f"Final Report SHA-256: {h1} (Parity verified: True)")

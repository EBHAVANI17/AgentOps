import shutil
import os

brain_dir = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"
repo_docs = r"agentops-platform/docs"

files_to_copy = [
    "AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md",
    "AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md",
    "AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md",
    "AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md",
    "AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md",
    "AGENTOPS_DAY_3_ARCHITECTURE_ACCEPTANCE_REPORT.md"
]

for fname in files_to_copy:
    src = os.path.join(repo_docs, fname)
    dst = os.path.join(brain_dir, fname)
    shutil.copy2(src, dst)
    print(f"Copied {fname} to brain directory (Size: {os.path.getsize(dst)} B)")

print("All deliverables copied to brain directory successfully.")

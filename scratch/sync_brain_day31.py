import shutil
import hashlib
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

all_match = True
for fname in files_to_copy:
    src = os.path.join(repo_docs, fname)
    dst = os.path.join(brain_dir, fname)
    shutil.copy2(src, dst)
    src_hash = hashlib.sha256(open(src, "rb").read()).hexdigest()
    dst_hash = hashlib.sha256(open(dst, "rb").read()).hexdigest()
    if src_hash == dst_hash:
        print(f"COPIED & VERIFIED: {fname} | Size: {os.path.getsize(dst)} B | SHA: {src_hash[:16]}...")
    else:
        print(f"FAILED: {fname}")
        all_match = False

print("\nBrain directory sync:", "SUCCESS" if all_match else "FAILED")

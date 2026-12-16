import os
import shutil
import hashlib

brain_dir = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"
base_dir = "agentops-platform"

sync_files = [
    'docs/AGENTOPS_DAY_6_1_FINAL_FREEZE_INTEGRITY_AND_SECURITY_REPORT.md',
    'docs/AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md',
    'docs/AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md',
    'docs/AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md',
    'docs/AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md',
    'docs/AGENTOPS_ARCHITECTURE_DECISION_REGISTER.md',
    'docs/AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md',
]

for rel_p in sync_files:
    src = os.path.join(base_dir, rel_p)
    fname = os.path.basename(rel_p)
    dst = os.path.join(brain_dir, fname)
    shutil.copy2(src, dst)
    
    with open(src, "rb") as f:
        h_src = hashlib.sha256(f.read()).hexdigest()
    with open(dst, "rb") as f:
        h_dst = hashlib.sha256(f.read()).hexdigest()
    assert h_src == h_dst, f"Hash mismatch for {fname}"
    print(f"Synced {fname}: {os.path.getsize(dst):,} bytes (SHA: {h_dst})")

print("\nAll files synchronized to brain artifact directory successfully!")

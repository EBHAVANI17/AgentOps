import os
import shutil

src_dir = "agentops-platform/docs"
brain_dir = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"

files_to_sync = [
    "AGENTOPS_DAY_6_FORMAL_ARCHITECTURE_ACCEPTANCE_AND_FREEZE_REPORT.md",
    "AGENTOPS_AUTHORITATIVE_ENTERPRISE_MASTER_ARCHITECTURE.md",
    "AGENTOPS_ENTERPRISE_IMPLEMENTATION_ROADMAP.md",
    "AGENTOPS_CONSOLIDATED_ADVERSARIAL_FINDING_REGISTER.md",
    "AGENTOPS_VALIDATION_AND_EVIDENCE_REGISTER.md",
    "AGENTOPS_DAY_5_3_RESIDUAL_FINDING_CLOSURE_AND_FREEZE_READINESS_REPORT.md",
]

for fname in files_to_sync:
    src_path = os.path.join(src_dir, fname)
    dest_path = os.path.join(brain_dir, fname)
    if os.path.exists(src_path):
        shutil.copy2(src_path, dest_path)
        sz = os.path.getsize(dest_path)
        print(f"Synced {fname} -> {sz:,} bytes in brain")
    else:
        print(f"ERROR: {src_path} not found!")

print("Day 6 brain synchronization completed successfully.")

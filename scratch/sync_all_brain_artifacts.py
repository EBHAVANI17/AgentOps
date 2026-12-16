# sync_all_brain_artifacts.py
import os, shutil, hashlib

docs_dir = os.path.abspath("agentops-platform/docs")
brain_dir = os.path.abspath("C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e")

files_to_sync = [
    "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md",
    "PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md",
    "PHASE_2_5_V3_4_10_ARCHITECTURE.md",
    "PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md",
    "PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md",
    "PHASE_2_5_V3_4_10_REVISION_1_10_CLAIM_FUNCTION_CORRECTED_SPECIFICATION.md",
    "PHASE_2_5_V3_4_10_LOCK_ORDER_AND_TRANSACTION_MATRIX.md",
    "PHASE_2_5_V3_4_10_REVISION_1_10_CONCURRENCY_ANALYSIS.md",
    "PHASE_2_5_V3_4_10_REVISION_1_10_TARGETED_REMEDIATION_7_REPORT.md",
    "PHASE_2_5_V3_4_10_REVISION_1_10_INDEPENDENT_AUDIT_8.md"
]

def main():
    print("=== SYNCHRONIZING ALL CANONICAL SPECIFICATIONS & REPORTS TO BRAIN ===")
    for fname in files_to_sync:
        src = os.path.join(docs_dir, fname)
        dst = os.path.join(brain_dir, fname)

        shutil.copy2(src, dst)

        src_b = open(src, "rb").read()
        dst_b = open(dst, "rb").read()

        match = (src_b == dst_b)
        print(f"{fname}: {len(src_b)} bytes, MATCH: {match}")
        assert match, f"Mismatch for {fname}!"

    print("\nALL 10 CANONICAL SPECIFICATIONS & REPORTS 100.0% SYNCHRONIZED TO BRAIN ARTIFACTS!")

if __name__ == "__main__":
    main()

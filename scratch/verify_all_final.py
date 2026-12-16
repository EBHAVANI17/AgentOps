# verify_all_final.py
import os, sys, hashlib

docs_dir = os.path.abspath("agentops-platform/docs")
brain_dir = os.path.abspath("C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e")

key_files = [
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
    print("=== FINAL CANONICAL SPECIFICATION AND AUDIT 8 INVENTORY ===")
    all_matched = True
    for fname in key_files:
        d_path = os.path.join(docs_dir, fname)
        b_path = os.path.join(brain_dir, fname)

        d_bytes = open(d_path, "rb").read()
        d_sha = hashlib.sha256(d_bytes).hexdigest()

        if os.path.exists(b_path):
            b_bytes = open(b_path, "rb").read()
            b_sha = hashlib.sha256(b_bytes).hexdigest()
            matched = (d_bytes == b_bytes)
            if not matched:
                all_matched = False
            print(f"{fname}:")
            print(f"  Docs:  {len(d_bytes)} B, SHA: {d_sha}")
            print(f"  Brain: {len(b_bytes)} B, SHA: {b_sha}")
            print(f"  Match: {matched}")
        else:
            print(f"{fname}: NOT IN BRAIN")
            all_matched = False

    print("\n" + ("="*60))
    if all_matched:
        print("ALL CANONICAL SPECIFICATIONS & AUDIT REPORTS 100.0% SYNCHRONIZED!")
    else:
        print("ERROR: Parity mismatch detected!")
        sys.exit(1)

if __name__ == "__main__":
    main()

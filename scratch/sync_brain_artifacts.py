# sync_brain_artifacts.py
import os, shutil, hashlib

docs_dir = os.path.abspath("agentops-platform/docs")
brain_dir = os.path.abspath("C:/Users/Bhavani/.gemini/antigravity/brain/a588a906-e458-44c9-b061-4b438a878e4e")

files_to_sync = [
    "PHASE_2_5_V3_4_10_CORRECTED_SQL_CONTRACT.md",
    "PHASE_2_5_V3_4_10_REVISION_1_10_CORRECTED_SQL_CONTRACT.md",
    "PHASE_2_5_V3_4_10_ARCHITECTURE.md",
    "PHASE_2_5_V3_4_10_PRIVILEGE_AND_RLS_MATRIX.md",
    "PHASE_2_5_V3_4_10_REVISION_1_10_SCHEMA_VERIFIER_CONTRACT.md"
]

def main():
    print("=== SYNCING CANONICAL SPECIFICATIONS TO BRAIN ARTIFACT DIRECTORY ===")
    for fname in files_to_sync:
        src = os.path.join(docs_dir, fname)
        dst = os.path.join(brain_dir, fname)

        shutil.copy2(src, dst)

        src_b = open(src, "rb").read()
        dst_b = open(dst, "rb").read()

        src_sha = hashlib.sha256(src_b).hexdigest()
        dst_sha = hashlib.sha256(dst_b).hexdigest()

        match = (src_b == dst_b)
        print(f"{fname}: {len(src_b)} bytes, SHA: {src_sha[:16]}... MATCH: {match}")
        assert match, f"Mismatch for {fname}!"

    print("\nALL CANONICAL SPECIFICATIONS SYNCHRONIZED TO BRAIN ARTIFACTS: 100.0% PARITY!")

if __name__ == "__main__":
    main()

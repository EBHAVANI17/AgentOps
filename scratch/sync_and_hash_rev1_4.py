import glob, os, shutil, hashlib

docs_dir = r"c:\Users\Bhavani\Agent Op\agentops-platform\docs"
artifact_dir = r"C:\Users\Bhavani\.gemini\antigravity\brain\a588a906-e458-44c9-b061-4b438a878e4e"

# All PHASE_2_5_V3_4_10_*.md files (excluding old revision reports)
files = glob.glob(os.path.join(docs_dir, "PHASE_2_5_V3_4_10_*.md"))
# Filter out old revision 1.3 report if desired, or include the 12 canonical documents + Revision 1.4 report
doc_targets = [f for f in files if "REVISION_1_3" not in os.path.basename(f)]

print(f"Total targets to synchronize: {len(doc_targets)}")

hashes = {}
print("=== SHA-256 PARITY MATRIX (REVISION 1.4 CANDIDATE) ===")
for fpath in sorted(doc_targets):
    fname = os.path.basename(fpath)
    dest = os.path.join(artifact_dir, fname)
    shutil.copy2(fpath, dest)
    with open(fpath, "rb") as f1, open(dest, "rb") as f2:
        h1 = hashlib.sha256(f1.read()).hexdigest()
        h2 = hashlib.sha256(f2.read()).hexdigest()
    assert h1 == h2, f"Parity mismatch on {fname}"
    hashes[fname] = h1
    print(f"{fname:62} | {h1}")

print("\nAll documents verified identical between docs/ and artifact directory.")

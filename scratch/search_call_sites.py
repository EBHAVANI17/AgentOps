# search_call_sites.py
import os

workspace = os.path.abspath("agentops-platform")

print("=== REPOSITORY-WIDE SEARCH FOR PYTHON CALL SITES ===")
py_files = []
for root, dirs, files in os.walk(workspace):
    if ".git" in root or ".venv" in root or "node_modules" in root or "__pycache__" in root:
        continue
    for f in files:
        if f.endswith(".py"):
            py_files.append(os.path.join(root, f))

found_sites = []
for p in py_files:
    rel = os.path.relpath(p, workspace)
    with open(p, "r", encoding="utf-8", errors="ignore") as fp:
        lines = fp.readlines()
    for i, line in enumerate(lines):
        if "verify_schema_drift" in line:
            found_sites.append((rel, i+1, line.strip()))

print(f"Total Python files scanned: {len(py_files)}")
print(f"Total occurrences of 'verify_schema_drift' in Python files: {len(found_sites)}")
for rel, lnum, line in found_sites:
    print(f"  {rel}:{lnum} -> {line}")

# verify_remediation10.py
import ast
import hashlib
import os
import subprocess
import sys

workspace = os.path.abspath("agentops-platform")

print("=== 1. Check Python AST & Compilation on Edited Files ===")
edited_files = [
    "tests/db/bootstrap_test_db.py",
    "tests/db/test_schema_and_security.py"
]

for f in edited_files:
    p = os.path.join(workspace, f)
    data = open(p, "rb").read()
    sha = hashlib.sha256(data).hexdigest()
    ast.parse(data.decode("utf-8"))
    compile(data.decode("utf-8"), f, "exec")
    print(f"PASS: {f} ({len(data):,} B, {len(data.splitlines())} L) sha: {sha}")

print("\n=== 2. Confirm Canonical 5-Column Result Shape in Both Call Sites ===")
with open(os.path.join(workspace, "tests/db/bootstrap_test_db.py"), "r", encoding="utf-8") as f:
    boot_content = f.read()

assert "assertion_id," in boot_content and "drift_detected," in boot_content and "remediation_hint" in boot_content
assert "row[3] is True" in boot_content
assert "assertion_name" not in boot_content
assert "status" not in boot_content.split("Phase 6: Post-Bootstrap")[1].split("Bootstrap Success!")[0]
print("PASS: bootstrap_test_db.py Phase 6 uses exact canonical 5 columns and checks row[3] is True!")

with open(os.path.join(workspace, "tests/db/test_schema_and_security.py"), "r", encoding="utf-8") as f:
    test_content = f.read()

sch07_body = test_content.split("def test_sch_07_verifier_function_self_validation")[1].split("def test_ten_01")[0]
assert "assertion_id," in sch07_body and "drift_detected," in sch07_body and "remediation_hint" in sch07_body
assert "row[3] is True" in sch07_body
assert "assertion_name" not in sch07_body
assert "status" not in sch07_body
assert "len(set(assertion_ids)) != 100" in sch07_body
print("PASS: test_sch_07 uses exact canonical 5 columns, validates unique 100 assertion IDs, and checks row[3] is True!")

print("\n=== 3. Pytest Offline Collection Check (No DB Connections) ===")
res = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/db", "-o", "python_files=test_*.py orchestrate_*.py", "--collect-only", "-q"],
    cwd=workspace,
    capture_output=True,
    text=True
)
print("Return code:", res.returncode)
lines = [l for l in res.stdout.splitlines() if "::" in l]
print(f"Total collected tests: {len(lines)}")
assert len(lines) == 54, f"Expected 54 tests, got {len(lines)}"
print("PASS: Exactly 54 tests collected across suite!")

print("\n=== 4. Test Offline Closed-Port Skip Behavior ===")
env = os.environ.copy()
env["AGENTOPS_DB_HOST"] = "127.0.0.1"
env["AGENTOPS_DB_PORT"] = "54329"
env["AGENTOPS_DB_NAME"] = "agentops_test"
env["AGENTOPS_DB_USER"] = "agentops_test_admin"
env["AGENTOPS_DB_PASSWORD"] = "test_password"

res_run = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/db", "-o", "python_files=test_*.py orchestrate_*.py", "-q"],
    cwd=workspace,
    capture_output=True,
    text=True,
    env=env
)
print("Return code:", res_run.returncode)
for l in res_run.stdout.splitlines()[-3:]:
    print(" ", l)

print("\n=== 5. Connection Guard Negative Tests (python -O) ===")
res_neg = subprocess.run(
    [sys.executable, "-O", "scratch/test_connection_guards_negative.py"],
    cwd=workspace,
    capture_output=True,
    text=True
)
print("Negative test output summary:")
for l in res_neg.stdout.splitlines()[-5:]:
    print(" ", l)

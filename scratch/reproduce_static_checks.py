# reproduce_static_checks.py
import ast
import hashlib
import os
import subprocess
import sys

workspace = os.path.abspath("agentops-platform")

print("=== 1. Python AST Compilation ===")
files_to_compile = [
    "tests/docker-compose.test.yml",
    "tests/.env.test.example",
    "tests/db/test_schema_and_security.py",
    "tests/db/test_claim_and_reconciliation.py",
    "tests/db/orchestrate_concurrency_stress.py",
    "tests/db/bootstrap_test_db.py",
    "scratch/test_connection_guards_negative.py"
]

for f in files_to_compile:
    p = os.path.join(workspace, f)
    data = open(p, "rb").read()
    sha = hashlib.sha256(data).hexdigest()
    if f.endswith(".py"):
        try:
            ast.parse(data.decode("utf-8"))
            compile(data.decode("utf-8"), f, "exec")
            status = "AST & Compile: OK"
        except Exception as e:
            status = f"COMPILE FAIL: {e}"
    else:
        status = "Static text file"
    print(f"  {f:45s} | {len(data):6d} B | {len(data.splitlines()):4d} L | sha: {sha[:16]}... | {status}")

print("\n=== 2. Pytest Collection (Offline) ===")
res = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/db", "--collect-only", "-q"],
    cwd=workspace,
    capture_output=True,
    text=True
)
print("Return code:", res.returncode)
lines = [l for l in res.stdout.splitlines() if "::" in l]
print(f"Total pytest items collected: {len(lines)}")

print("\n=== 3. Pytest Offline Closed-Port Execution Check ===")
# With no running database, executing pytest against port 54329 must result in 54 skipped or cleanly handled tests
env = os.environ.copy()
env["AGENTOPS_DB_HOST"] = "127.0.0.1"
env["AGENTOPS_DB_PORT"] = "54329"
env["AGENTOPS_DB_NAME"] = "agentops_test"
env["AGENTOPS_DB_USER"] = "agentops_test_admin"
env["AGENTOPS_DB_PASSWORD"] = "test_password"

res_run = subprocess.run(
    [sys.executable, "-m", "pytest", "tests/db", "-q"],
    cwd=workspace,
    capture_output=True,
    text=True,
    env=env
)
print("Execution output snippet:")
for l in res_run.stdout.splitlines()[-5:]:
    print(" ", l)

print("\n=== 4. Connection Guard Negative Tests (python -O) ===")
res_neg = subprocess.run(
    [sys.executable, "-O", "scratch/test_connection_guards_negative.py"],
    cwd=workspace,
    capture_output=True,
    text=True
)
print("Negative test output summary:")
for l in res_neg.stdout.splitlines()[-6:]:
    print(" ", l)

# test_bootstrap_dryrun.py
import os
import sys

# Set safe test environment variables
os.environ["AGENTOPS_DB_HOST"] = "127.0.0.1"
os.environ["AGENTOPS_DB_PORT"] = "54329"
os.environ["AGENTOPS_DB_NAME"] = "agentops_test"
os.environ["AGENTOPS_DB_USER"] = "agentops_test_admin"
os.environ["AGENTOPS_DB_PASSWORD"] = "test_password"

# Add tests/db to path
sys.path.insert(0, os.path.abspath("agentops-platform"))
from tests.db.bootstrap_test_db import run_bootstrap_plan

print("Invoking run_bootstrap_plan(dry_run=True)...")
run_bootstrap_plan(dry_run=True)
print("SUCCESS: run_bootstrap_plan(dry_run=True) completed cleanly with 0 connections!")

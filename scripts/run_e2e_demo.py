"""
Offline end-to-end demonstration script (Phase 3.5, Tier-2 mock-based).

Runs the 23-step Automated Incident Remediation & Deployment Rollback E2E
suite against a synthetic in-memory environment and emits a JUnit XML report.

Usage:
    python scripts/run_e2e_demo.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
E2E_DIR = REPO_ROOT / "tests" / "e2e"


def main() -> int:
    import pytest

    report_path = REPO_ROOT / "e2e_report.xml"
    args = [
        "-q",
        str(E2E_DIR),
        f"--junitxml={report_path}",
    ]
    print("=" * 72)
    print("AgentOps Phase 3.5 — 23-Step E2E Demonstration (offline, mock-based)")
    print("Scenario: Automated Incident Remediation & Deployment Rollback")
    print("=" * 72)
    rc = pytest.main(args)
    print("-" * 72)
    print(f"JUnit report written to: {report_path}")
    print(f"Result: {'PASS' if rc == 0 else 'FAIL'}")
    return int(rc)


if __name__ == "__main__":
    sys.exit(main())

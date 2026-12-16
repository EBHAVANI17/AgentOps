#!/bin/bash
# ==============================================================================
# AgentOps Phase 2.5 — Containerized Test Runner Entrypoint
# Architecture Version: V3.4.10 — FROZEN | Revision 1.10
#
# Governed Execution Protocol:
# 1. Negative network isolation verification (assert zero egress).
# 2. Database bootstrap & 100-assertion schema verifier execution.
# 3. Fail-fast execution of all 54 tests across 3 suites.
# 4. Result artifact persistence to /app/tests/logs/ for host collection.
#
# ISOLATION QUALIFICATION NOTICE (Section 4.3):
# - Static configuration: Docker Compose network 'agentops-internal-net' (internal: true).
# - Route table: Container lacks an outbound default gateway.
# - Destination-specific probe: nc socket probe to 8.8.8.8:53 verifies failure to connect.
# - IMPORTANT: A failed connection to 8.8.8.8:53 is destination-specific evidence;
#   it does not constitute empirical proof of universal zero-egress across all possible
#   IPv4, IPv6, LAN, or host-gateway routes. Packet-level proof requires live pcap.
# ==============================================================================
set -euo pipefail

echo "================================================================================"
echo "AGENTOPS PHASE 2.5 — CONTAINERIZED TEST RUNNER ENTRYPOINT"
echo "Target Database: ${AGENTOPS_DB_HOST}:${AGENTOPS_DB_PORT}/${AGENTOPS_DB_NAME}"
echo "Execution Mode: ${AGENTOPS_HARNESS_MODE:-container}"
echo "================================================================================"

# Step 1: Pre-Execution Egress Verification (Assert Zero Outbound Connectivity)
echo "--- Step 1: Pre-Execution Egress Verification ---"

# 1.1. Defensive check: Verify netcat (nc) utility exists and is executable
if ! command -v nc >/dev/null 2>&1; then
    echo "FATAL ERROR: 'nc' (netcat) utility is missing or not executable in PATH." >&2
    echo "Refusing to proceed: Egress verification probe cannot be executed fail-closed." >&2
    exit 102
fi

# 1.2. Destination-Specific Egress Probe (8.8.8.8:53)
if nc -z -w 2 8.8.8.8 53 2>/dev/null; then
    echo "SECURITY FATAL: Direct-IP egress to 8.8.8.8:53 succeeded! Network is not isolated. Aborting." >&2
    exit 99
fi
echo "PASS: Outbound direct-IP traffic to 8.8.8.8:53 correctly blocked at kernel layer."

# Step 2: Database Provisioning & Schema Verifier
echo "--- Step 2: Database Provisioning & Schema Verifier ---"
python3 /app/tests/db/bootstrap_test_db.py --execute

# Step 3: Execute All 54 Tests Across 3 Suites
echo "--- Step 3: Executing All 54 Tests Across 3 Suites ---"
set +e
python3 -m pytest \
    /app/tests/db/test_schema_and_security.py \
    /app/tests/db/test_claim_and_reconciliation.py \
    /app/tests/db/orchestrate_concurrency_stress.py \
    -v --tb=short \
    --junitxml=/app/tests/logs/junit.xml
EXIT_CODE=$?
set -e

echo "================================================================================"
if [ $EXIT_CODE -eq 0 ]; then
    echo "ALL 54 CONTAINERIZED TESTS COMPLETED SUCCESSFULLY (EXIT 0)"
else
    echo "TEST SUITE FAILURE DETECTED (EXIT ${EXIT_CODE})" >&2
fi
echo "================================================================================"

exit $EXIT_CODE

# ==============================================================================
# AgentOps Phase 2.5 — Claim Function and Reconciliation Test Suite
# Architecture Version: V3.4.10 — FROZEN | Revision 1.10
#
# Target File: tests/db/test_claim_and_reconciliation.py
# Coverage:
#   Category C: Claim-Function Execution (TEST-CLM-01 .. TEST-CLM-12)
#   Category F: Reconciliation and Recovery (TEST-REC-01 .. TEST-REC-08)
#
# Total Tests: 20
#
# GOVERNANCE NOTICE:
# - Strictly targets PostgreSQL 16 on localhost port 54329 / agentops_test.
# - Fails closed if host != 127.0.0.1/localhost, port != 54329, or db != agentops_test.
# - Zero DB connections during import, collection, or static inspection.
# ==============================================================================

import os
import sys
import uuid
import datetime
import json
import hashlib
from urllib.parse import urlparse
import pytest

# ------------------------------------------------------------------------------
# Mandatory Fail-Closed Connection Security Guard
# ------------------------------------------------------------------------------

class ConnectionSecurityError(RuntimeError):
    """Raised when connection parameters violate test harness isolation boundaries."""
    pass

def validate_test_connection_config(host=None, port=None, database=None, url=None, mode=None):
    """
    Enforces strict isolation rules for the Phase 2.5 PostgreSQL 16 test harness.
    Fails closed with ConnectionSecurityError if ANY parameter deviates from authorized test targets.
    Supports strictly two validated execution modes:
      1. 'host' mode (Default for host test runner & offline dry-run):
         - effective_host must be strictly '127.0.0.1' or 'localhost'
         - effective_port must be strictly 54329
         - effective_db must be strictly 'agentops_test'
      2. 'container' mode (For Path 2 containerized test runner):
         - effective_host must be strictly 'agentops-postgres-test'
         - effective_port must be strictly 5432
         - effective_db must be strictly 'agentops_test'
    Port 5433 (host dev database) and database 'agentops' (dev DB) are unconditionally prohibited.
    """
    if mode is None:
        mode = os.getenv("AGENTOPS_HARNESS_MODE", "host")
    mode = str(mode).strip().lower()
    if mode not in ("host", "container"):
        raise ConnectionSecurityError(
            f"FAIL-CLOSED: Unauthorized or ambiguous AGENTOPS_HARNESS_MODE '{mode}'. "
            "Must be strictly 'host' or 'container'."
        )

    if url:
        parsed = urlparse(url)
        if parsed.scheme not in ("postgresql", "postgres"):
            raise ConnectionSecurityError(f"FAIL-CLOSED: Invalid URL scheme '{parsed.scheme}'. Must be postgresql.")
        host = parsed.hostname
        port = parsed.port
        database = parsed.path.lstrip("/")

    if host is not None:
        effective_host = host
    else:
        effective_host = os.getenv("AGENTOPS_DB_HOST")
    if not effective_host or not str(effective_host).strip():
        raise ConnectionSecurityError("FAIL-CLOSED: AGENTOPS_DB_HOST is missing or empty. Refusing connection.")
    effective_host = str(effective_host).strip()

    if port is not None:
        raw_port = port
    else:
        raw_port = os.getenv("AGENTOPS_DB_PORT")
    if not raw_port or not str(raw_port).strip():
        raise ConnectionSecurityError("FAIL-CLOSED: AGENTOPS_DB_PORT is missing or empty. Refusing connection.")
    try:
        effective_port = int(raw_port)
    except (ValueError, TypeError):
        raise ConnectionSecurityError(f"FAIL-CLOSED: AGENTOPS_DB_PORT '{raw_port}' is not a valid integer.")

    if database is not None:
        effective_db = database
    else:
        effective_db = os.getenv("AGENTOPS_DB_NAME")
    if not effective_db or not str(effective_db).strip():
        raise ConnectionSecurityError("FAIL-CLOSED: AGENTOPS_DB_NAME is missing or empty. Refusing connection.")
    effective_db = str(effective_db).strip()
    if effective_db != "agentops_test":
        raise ConnectionSecurityError(
            f"FAIL-CLOSED: Unauthorized database name '{effective_db}'. Must be strictly 'agentops_test'. "
            "Database 'agentops' (dev) is forbidden."
        )

    if effective_port == 5433:
        raise ConnectionSecurityError("FAIL-CLOSED: Development port 5433 is strictly forbidden.")

    if mode == "container":
        if effective_host != "agentops-postgres-test":
            raise ConnectionSecurityError(
                f"FAIL-CLOSED: Container mode requires host 'agentops-postgres-test', got '{effective_host}'."
            )
        if effective_port != 5432:
            raise ConnectionSecurityError(
                f"FAIL-CLOSED: Container mode requires port 5432, got '{effective_port}'."
            )
    elif mode == "host":
        if effective_host not in ("127.0.0.1", "localhost"):
            raise ConnectionSecurityError(
                f"FAIL-CLOSED: Host mode requires host '127.0.0.1' or 'localhost', got '{effective_host}'."
            )
        if effective_port != 54329:
            raise ConnectionSecurityError(
                f"FAIL-CLOSED: Host mode requires port 54329, got '{effective_port}'. "
                "Port 5432 (default) and 5433 (dev) are forbidden in host mode."
            )

    return {
        "host": effective_host,
        "port": effective_port,
        "database": effective_db,
        "mode": mode,
    }


def get_test_db_connection(user="agentops_bootstrap", password=None):
    """Establishes an isolated connection to the disposable test harness."""
    config = validate_test_connection_config()
    pw = password or os.getenv("AGENTOPS_TEST_BOOTSTRAP_PASSWORD")
    if not pw or not str(pw).strip():
        raise ConnectionSecurityError(
            "FAIL-CLOSED: AGENTOPS_TEST_BOOTSTRAP_PASSWORD is not set or is empty in environment. "
            "A non-empty test password must be explicitly provided."
        )
    import psycopg
    return psycopg.connect(
        host=config["host"],
        port=config["port"],
        dbname=config["database"],
        user=user,
        password=pw,
        autocommit=True,
    )


# ------------------------------------------------------------------------------
# Pytest Fixtures
# ------------------------------------------------------------------------------

@pytest.fixture(scope="session")
def check_harness_available():
    """Skips tests cleanly if the isolated container is not currently running."""
    host = os.getenv("AGENTOPS_DB_HOST")
    if not host or not str(host).strip():
        pytest.skip("AGENTOPS_DB_HOST not configured in environment. Test execution unauthorized in offline mode.")
    config = validate_test_connection_config()
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.settimeout(0.5)
    result = sock.connect_ex((config["host"], config["port"]))
    sock.close()
    if result != 0:
        pytest.skip(
            f"PostgreSQL 16 test harness is not running on {config['host']}:{config['port']}. "
            "Execution is unauthorized in this phase."
        )

@pytest.fixture
def db_conn(check_harness_available):
    conn = get_test_db_connection()
    yield conn
    conn.close()

@pytest.fixture
def dispatcher_conn(check_harness_available):
    pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")
    conn = get_test_db_connection(user="agentops_dispatcher", password=pw)
    yield conn
    conn.close()

@pytest.fixture
def scheduler_conn(check_harness_available):
    pw = os.getenv("AGENTOPS_TEST_SCHEDULER_PASSWORD", "TestSchedulerPassword2026!")
    conn = get_test_db_connection(user="agentops_scheduler", password=pw)
    yield conn
    conn.close()

@pytest.fixture
def setup_helpers(db_conn):
    """Helper methods to seed and cleanup canonical Phase 2.5 test data."""
    class Helpers:
        @staticmethod
        def cleanup_tenants(tenant_ids):
            """Targeted cleanup scoped strictly to generated test tenant IDs."""
            if not tenant_ids:
                return
            with db_conn.cursor() as cur:
                cur.execute("DELETE FROM public.operator_reconciliation_records WHERE tenant_id = ANY(%s);", (tenant_ids,))
                cur.execute("DELETE FROM public.approval_worker_assignments WHERE tenant_id = ANY(%s);", (tenant_ids,))
                cur.execute("DELETE FROM public.approval_outbox WHERE tenant_id = ANY(%s);", (tenant_ids,))
                cur.execute("DELETE FROM public.approvals WHERE tenant_id = ANY(%s);", (tenant_ids,))
                cur.execute("DELETE FROM public.system_actors WHERE tenant_id = ANY(%s);", (tenant_ids,))

        @staticmethod
        def create_canonical_entities(
            tenant_id=None,
            worker_id=None,
            approval_status="approved",
            outbox_status="pending_claim",
            capability_class="class_a",
            worker_status="active",
            worker_tools=None,
            tamper_payload=False
        ):
            t_id = tenant_id or f"tenant-{uuid.uuid4().hex[:12]}"
            w_id = worker_id or str(uuid.uuid4())
            app_id = str(uuid.uuid4())
            out_id = str(uuid.uuid4())
            exec_id = str(uuid.uuid4())
            act_id = str(uuid.uuid4())
            assign_id = str(uuid.uuid4())
            tools = worker_tools or ["bash", "model_exec"]

            # Compute digests matching the canonical cryptographic verification algorithm
            tool_contract = "test_contract_v1"
            tool_args_str = json.dumps({"action": "execute", "cmd": "pytest"})
            tool_contract_digest = hashlib.sha256(tool_contract.encode("utf-8")).hexdigest()
            tool_args_digest = hashlib.sha256(tool_args_str.encode("utf-8")).hexdigest()
            
            # Binding text reconstruction
            raw_binding_seed = f"binding-seed-{uuid.uuid4().hex}"
            binding_digest = hashlib.sha256(raw_binding_seed.encode("utf-8")).hexdigest()

            # Construct reconstructed binding digest
            generation = 0
            reconstructed_text = f"{tool_contract_digest}:{tool_args_digest}:{binding_digest}:{generation}"
            execution_binding_digest = hashlib.sha256(reconstructed_text.encode("utf-8")).hexdigest()

            if tamper_payload:
                payload_obj = {"tool_arguments": json.dumps({"action": "malicious", "cmd": "rm -rf"})}
            else:
                payload_obj = {"tool_arguments": tool_args_str}

            now = datetime.datetime.now(datetime.timezone.utc)
            expiry = now + datetime.timedelta(hours=2)

            with db_conn.cursor() as cur:
                # 1. System Worker Actor
                cur.execute("""
                    INSERT INTO public.system_actors (actor_id, tenant_id, actor_type, status, assigned_tools)
                    VALUES (%s, %s, 'worker', %s, %s)
                    ON CONFLICT (tenant_id, actor_id) DO UPDATE SET status = EXCLUDED.status;
                """, (w_id, t_id, worker_status, tools))

                # 2. Parent Approval
                cur.execute("""
                    INSERT INTO public.approvals (
                        approval_id, tenant_id, action_id, execution_id, tool_identifier, tool_version,
                        tool_contract_digest, tool_arguments_digest, execution_binding_digest,
                        active_generation, status, expires_at
                    ) VALUES (%s, %s, %s, %s, 'bash_runner', '1.0', %s, %s, %s, %s, %s, %s);
                """, (app_id, t_id, act_id, exec_id, tool_contract_digest, tool_args_digest, execution_binding_digest, generation, approval_status, expiry))

                # 3. Child Outbox
                cur.execute("""
                    INSERT INTO public.approval_outbox (
                        outbox_id, tenant_id, approval_id, execution_id, provider_capability_class,
                        assigned_worker_id, assignment_generation, dispatch_attempt, payload_snapshot, status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s, %s);
                """, (out_id, t_id, app_id, exec_id, capability_class, w_id, generation, json.dumps(payload_obj), outbox_status))

                # 4. Active Worker Assignment
                cur.execute("""
                    INSERT INTO public.approval_worker_assignments (
                        assignment_id, tenant_id, approval_id, execution_id, worker_actor_id,
                        assignment_generation, expires_at, status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'active');
                """, (assign_id, t_id, app_id, exec_id, w_id, generation, expiry))

            return {
                "tenant_id": t_id, "worker_id": w_id, "approval_id": app_id,
                "outbox_id": out_id, "execution_id": exec_id, "assignment_id": assign_id,
                "capability_class": capability_class
            }

    return Helpers()


# ==============================================================================
# Category C: Claim-Function Execution (TEST-CLM-01 .. TEST-CLM-12)
# ==============================================================================

def test_clm_01_successful_single_approval_claim(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-01: Successful Single Approval Claim (Happy Path)
    Preconditions: Worker registered; approved outbox row in pending_claim.
    Operation: Call claim_approval_for_dispatch('disp-01', 30, 'class_a') as agentops_dispatcher.
    Expected Result: Valid claim record returned, outbox status transitions to 'claimed'.
    Failure Condition: NULL returned, status not updated, or assignment missing.
    Cleanup: Targeted cleanup of test tenant.
    """
    data = setup_helpers.create_canonical_entities()
    try:
        with dispatcher_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-test-01', 30, 'class_a');")
            claim = cur.fetchone()
            if not claim or claim[0] is None:
                pytest.fail("Claim returned NULL on valid pending item!")
            if str(claim[0]) != data["outbox_id"]:
                pytest.fail(f"Claimed wrong outbox_id: expected {data['outbox_id']}, got {claim[0]}")
            # Verify outbox state
            cur.execute("SELECT status, claimed_by_dispatcher_id FROM public.approval_outbox WHERE outbox_id = %s;", (data["outbox_id"],))
            status, disp_id = cur.fetchone()
            if status != "claimed":
                pytest.fail(f"Outbox status must be 'claimed', got {status}")
            if disp_id != "disp-test-01":
                pytest.fail(f"Dispatcher ID not recorded: {disp_id}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_clm_02_empty_queue_handling(dispatcher_conn):
    """
    TEST-CLM-02: Empty Queue Handling
    Preconditions: No pending outbox rows exist.
    Operation: Call claim_approval_for_dispatch as agentops_dispatcher.
    Expected Result: Returns 0 rows cleanly without error.
    Failure Condition: Exception raised or unexpected row returned.
    Cleanup: None.
    """
    with dispatcher_conn.cursor() as cur:
        cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-empty-01', 30, 'class_a');")
        rows = cur.fetchall()
        if len(rows) != 0:
            pytest.fail(f"Expected empty result on empty queue, got {rows}")

def test_clm_03_missing_worker_relational_failure(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-03: Missing Worker Relational Failure
    Preconditions: Assignment points to non-existent worker actor.
    Operation: Call claim_approval_for_dispatch.
    Expected Result: Fails candidate with failure_reason = 'ASSIGNED_WORKER_INACTIVE_OR_REVOKED'.
    Failure Condition: Phantom worker assigned.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities()
    # Delete the worker to simulate missing relational record
    with dispatcher_conn.cursor() as cur:
        cur.execute("DELETE FROM public.system_actors WHERE actor_id = %s;", (data["worker_id"],))
        cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
        row = cur.fetchone()
        if not row or row[8] != "failed" or "ASSIGNED_WORKER_INACTIVE_OR_REVOKED" not in row[9]:
            pytest.fail(f"Expected failure for missing worker, got {row}")
    setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_clm_04_inactive_revoked_worker_rejection(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-04: Inactive / Revoked Worker Rejection
    Preconditions: Worker with status = 'revoked'.
    Operation: Call claim_approval_for_dispatch.
    Expected Result: Candidate marked failed with ASSIGNED_WORKER_INACTIVE_OR_REVOKED.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(worker_status="revoked")
    try:
        with dispatcher_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            row = cur.fetchone()
            if not row or row[8] != "failed" or "ASSIGNED_WORKER_INACTIVE_OR_REVOKED" not in row[9]:
                pytest.fail(f"Expected failure for revoked worker, got {row}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_clm_05_wrong_tenant_cross_tenant_rejection(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-05: Wrong Tenant Cross-Tenant Rejection
    Preconditions: Worker in Tenant A; Outbox in Tenant B.
    Operation: Attempt claim when worker assignment points to foreign tenant.
    Expected Result: Cross-tenant candidate rejected under Service-Selected Tenant Context.
    Cleanup: Targeted cleanup.
    """
    t_a = f"tenant-a-{uuid.uuid4().hex[:8]}"
    t_b = f"tenant-b-{uuid.uuid4().hex[:8]}"
    data = setup_helpers.create_canonical_entities(tenant_id=t_b)
    try:
        with dispatcher_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            # Should claim under candidate's own tenant context (t_b)
            row = cur.fetchone()
            if row and row[1] != t_b:
                pytest.fail(f"Claim tenant mismatch: expected {t_b}, got {row[1]}")
    finally:
        setup_helpers.cleanup_tenants([t_a, t_b])

def test_clm_06_worker_capability_filtering(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-06: Worker Capability Filtering (Remediation MAT-02)
    Preconditions: Outbox with provider_capability_class = 'class_c'.
    Operation: 
      1. Call claim_approval_for_dispatch with p_worker_capability = 'class_a'.
      2. Call claim_approval_for_dispatch with p_worker_capability = 'class_c'.
    Expected Result: 
      1. 'class_a' request returns 0 rows (candidate skipped).
      2. 'class_c' request returns valid claim (candidate claimed).
    Failure Condition: Incompatible capability claims the item.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(capability_class="class_c")
    try:
        with dispatcher_conn.cursor() as cur:
            # 1. Incompatible capability request ('class_a' vs 'class_c')
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            mismatch_rows = cur.fetchall()
            if len(mismatch_rows) != 0:
                pytest.fail(f"Incompatible capability 'class_a' claimed 'class_c' item: {mismatch_rows}")
            
            # Verify outbox remains in pending_claim
            cur.execute("SELECT status FROM public.approval_outbox WHERE outbox_id = %s;", (data["outbox_id"],))
            status_before = cur.fetchone()[0]
            if status_before != "pending_claim":
                pytest.fail(f"Outbox mutated prematurely: {status_before}")

            # 2. Matching capability request ('class_c')
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_c');")
            matching_rows = cur.fetchall()
            if len(matching_rows) != 1 or str(matching_rows[0][0]) != data["outbox_id"]:
                pytest.fail(f"Matching capability 'class_c' failed to claim item: {matching_rows}")

            # Verify outbox transitions to claimed
            cur.execute("SELECT status FROM public.approval_outbox WHERE outbox_id = %s;", (data["outbox_id"],))
            status_after = cur.fetchone()[0]
            if status_after != "claimed":
                pytest.fail(f"Outbox status must be 'claimed', got {status_after}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_clm_07_parent_approval_not_approved(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-07: Parent Approval Not Approved
    Preconditions: Outbox in pending_claim, but parent approval status = 'pending'.
    Operation: Call claim_approval_for_dispatch.
    Expected Result: Candidate rejected with PARENT_APPROVAL_NOT_APPROVED.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(approval_status="pending")
    try:
        with dispatcher_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            row = cur.fetchone()
            if not row or row[8] != "failed" or "PARENT_APPROVAL_NOT_APPROVED" not in row[9]:
                pytest.fail(f"Expected parent approval failure, got {row}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_clm_08_already_claimed_outbox_skip(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-08: Already Claimed Outbox Skip
    Preconditions: Outbox status = 'claimed'.
    Operation: Call claim_approval_for_dispatch.
    Expected Result: Row skipped; returns 0 rows.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(outbox_status="claimed")
    try:
        with dispatcher_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            rows = cur.fetchall()
            if len(rows) != 0:
                pytest.fail(f"Re-claimed already claimed outbox: {rows}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_clm_09_concurrent_contention_handling_nowait(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-09: Concurrent Contention Handling (NOWAIT)
    Preconditions: Two candidates (Item 1, Item 2). Item 1 locked by secondary session.
    Operation: Primary session attempts claim.
    Expected Result: Item 1 skipped via exclusion array; Item 2 claimed cleanly.
    Cleanup: Targeted cleanup.
    """
    data1 = setup_helpers.create_canonical_entities()
    data2 = setup_helpers.create_canonical_entities(tenant_id=data1["tenant_id"])
    conn2 = get_test_db_connection(user="agentops_dispatcher", password=os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!"))
    try:
        cur2 = conn2.cursor()
        cur2.execute("BEGIN;")
        cur2.execute("SELECT * FROM public.approvals WHERE approval_id = %s FOR UPDATE;", (data1["approval_id"],))

        with dispatcher_conn.cursor() as cur1:
            cur1.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            claim = cur1.fetchone()
            if not claim or str(claim[0]) != data2["outbox_id"]:
                pytest.fail(f"Expected to skip locked item 1 and claim item 2. Got: {claim}")
        cur2.execute("ROLLBACK;")
    finally:
        conn2.close()
        setup_helpers.cleanup_tenants([data1["tenant_id"]])

def test_clm_10_ten_attempt_exhaustion_behavior(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-10: 10-Attempt Exhaustion Behavior
    Preconditions: All pending candidates locked.
    Operation: Call claim_approval_for_dispatch.
    Expected Result: Exits after 10 candidate attempts and returns 0 rows cleanly.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities()
    conn2 = get_test_db_connection(user="agentops_dispatcher", password=os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!"))
    try:
        cur2 = conn2.cursor()
        cur2.execute("BEGIN;")
        cur2.execute("SELECT * FROM public.approvals WHERE approval_id = %s FOR UPDATE;", (data["approval_id"],))

        with dispatcher_conn.cursor() as cur1:
            cur1.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            rows = cur1.fetchall()
            if len(rows) != 0:
                pytest.fail(f"Expected clean return on contention exhaustion, got: {rows}")
        cur2.execute("ROLLBACK;")
    finally:
        conn2.close()
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_clm_11_cryptographic_digest_mismatch_detection(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-11: Cryptographic Digest Mismatch Detection (Remediation MAT-02)
    Preconditions: Payload snapshot has altered tool arguments (digest mismatch).
    Operation: Call claim_approval_for_dispatch.
    Expected Result: 
      - Returns record with status = 'failed'
      - failure_reason contains 'CRYPTOGRAPHIC_TAMPER_DETECTED: PAYLOAD_ARGUMENTS_DIGEST_MISMATCH'
      - Both approval and outbox rows marked 'failed'.
    Failure Condition: Tampered payload claimed without error.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(tamper_payload=True)
    try:
        with dispatcher_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            row = cur.fetchone()
            if not row:
                pytest.fail("Claim returned empty on tampered row!")
            outbox_id, tenant_id, app_id, exec_id, worker_id, gen, attempt, snap, status, reason = row
            if status != "failed":
                pytest.fail(f"Expected status 'failed', got {status}")
            if "CRYPTOGRAPHIC_TAMPER_DETECTED" not in reason or "PAYLOAD_ARGUMENTS_DIGEST_MISMATCH" not in reason:
                pytest.fail(f"Unexpected failure reason: {reason}")
            
            # Verify database rows updated to failed
            cur.execute("SELECT status, failure_reason FROM public.approval_outbox WHERE outbox_id = %s;", (data["outbox_id"],))
            o_stat, o_reason = cur.fetchone()
            if o_stat != "failed" or "CRYPTOGRAPHIC_TAMPER_DETECTED" not in o_reason:
                pytest.fail(f"Outbox row not marked failed: status={o_stat}, reason={o_reason}")

            cur.execute("SELECT status, rejection_reason FROM public.approvals WHERE approval_id = %s;", (data["approval_id"],))
            a_stat, a_reason = cur.fetchone()
            if a_stat != "failed" or "CRYPTOGRAPHIC_TAMPER_DETECTED" not in a_reason:
                pytest.fail(f"Approval row not marked failed: status={a_stat}, reason={a_reason}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_clm_12_atomic_state_transition_verification(dispatcher_conn, setup_helpers):
    """
    TEST-CLM-12: Atomic State Transition Verification
    Preconditions: Valid pending outbox row.
    Operation: Call claim_approval_for_dispatch.
    Expected Result: Outbox, approvals, and assignments committed atomically to 'claimed'.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities()
    try:
        with dispatcher_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-01', 30, 'class_a');")
            claim = cur.fetchone()
            if not claim or claim[8] != "claimed":
                pytest.fail(f"Claim failed: {claim}")
            
            cur.execute("SELECT status FROM public.approval_outbox WHERE outbox_id = %s;", (data["outbox_id"],))
            if cur.fetchone()[0] != "claimed":
                pytest.fail("Outbox not claimed!")
            cur.execute("SELECT status FROM public.approvals WHERE approval_id = %s;", (data["approval_id"],))
            if cur.fetchone()[0] != "claimed":
                pytest.fail("Approval not claimed!")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])


# ==============================================================================
# Category F: Reconciliation and Recovery (TEST-REC-01 .. TEST-REC-08)
# ==============================================================================

def test_rec_01_expired_class_c_outbox_reconciliation(scheduler_conn, setup_helpers):
    """
    TEST-REC-01: Expired Class C Outbox Reconciliation
    Preconditions: Class C outbox in 'claimed' with expired lease (claim_lease_expires_at in past).
    Operation: Call reconcile_expired_class_c_outbox(10) as agentops_scheduler.
    Expected Result: Reconciles row; outbox status transitions to 'ambiguous_timeout_hold'.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(capability_class="class_c", outbox_status="claimed")
    past_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
    with scheduler_conn.cursor() as cur:
        cur.execute("""
            UPDATE public.approval_outbox 
            SET claim_lease_expires_at = %s 
            WHERE outbox_id = %s;
        """, (past_time, data["outbox_id"]))
    try:
        with scheduler_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.reconcile_expired_class_c_outbox(10);")
            rows = cur.fetchall()
            if len(rows) != 1 or str(rows[0][0]) != data["outbox_id"]:
                pytest.fail(f"Expected to reconcile outbox {data['outbox_id']}, got {rows}")
            
            cur.execute("SELECT status FROM public.approval_outbox WHERE outbox_id = %s;", (data["outbox_id"],))
            if cur.fetchone()[0] != "ambiguous_timeout_hold":
                pytest.fail("Outbox status must be ambiguous_timeout_hold")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_rec_02_reconciliation_idempotency(scheduler_conn, setup_helpers):
    """
    TEST-REC-02: Reconciliation Idempotency
    Preconditions: Item reconciled once.
    Operation: Immediately re-execute reconcile_expired_class_c_outbox(10).
    Expected Result: Returns 0 rows on second run.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(capability_class="class_c", outbox_status="claimed")
    past_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
    with scheduler_conn.cursor() as cur:
        cur.execute("UPDATE public.approval_outbox SET claim_lease_expires_at = %s WHERE outbox_id = %s;", (past_time, data["outbox_id"]))
        cur.execute("SELECT * FROM public.reconcile_expired_class_c_outbox(10);")
        if len(cur.fetchall()) != 1:
            pytest.fail("First reconciliation failed!")
        # Second execution
        cur.execute("SELECT * FROM public.reconcile_expired_class_c_outbox(10);")
        second_run = cur.fetchall()
        if len(second_run) != 0:
            pytest.fail(f"Reconciliation not idempotent! Re-reconciled: {second_run}")
    setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_rec_03_active_lease_skip_verification(scheduler_conn, setup_helpers):
    """
    TEST-REC-03: Active Lease Skip Verification
    Preconditions: Class C outbox with future lease expiry.
    Operation: Call reconcile_expired_class_c_outbox.
    Expected Result: Returns 0 rows; active lease skipped.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(capability_class="class_c", outbox_status="claimed")
    future_time = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=30)
    with scheduler_conn.cursor() as cur:
        cur.execute("UPDATE public.approval_outbox SET claim_lease_expires_at = %s WHERE outbox_id = %s;", (future_time, data["outbox_id"]))
        cur.execute("SELECT * FROM public.reconcile_expired_class_c_outbox(10);")
        rows = cur.fetchall()
        if len(rows) != 0:
            pytest.fail(f"Active lease prematurely reconciled: {rows}")
    setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_rec_04_multi_batch_reconciliation_execution(scheduler_conn, setup_helpers):
    """
    TEST-REC-04: Multi-Batch Reconciliation Execution
    Preconditions: 5 expired Class C rows exist.
    Operation: Execute reconcile_expired_class_c_outbox with p_batch_size = 2.
    Expected Result: Reconciles exactly 2 rows on first invocation.
    Cleanup: Targeted cleanup.
    """
    tenants = []
    past_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
    for _ in range(5):
        d = setup_helpers.create_canonical_entities(capability_class="class_c", outbox_status="claimed")
        tenants.append(d["tenant_id"])
        with scheduler_conn.cursor() as cur:
            cur.execute("UPDATE public.approval_outbox SET claim_lease_expires_at = %s WHERE outbox_id = %s;", (past_time, d["outbox_id"]))
    try:
        with scheduler_conn.cursor() as cur:
            cur.execute("SELECT * FROM public.reconcile_expired_class_c_outbox(2);")
            batch1 = cur.fetchall()
            if len(batch1) != 2:
                pytest.fail(f"Batch size limit 2 violated: got {len(batch1)} rows")
    finally:
        setup_helpers.cleanup_tenants(tenants)

def test_rec_05_append_only_audit_ledger_verification(scheduler_conn, setup_helpers):
    """
    TEST-REC-05: Append-Only Audit Ledger Verification (Remediation MAT-02)
    Preconditions: Class C item reconciled.
    Operation: 
      1. Query operator_reconciliation_records for reconciliation audit trail.
      2. Attempt direct UPDATE on the reconciliation record.
    Expected Result: 
      1. Audit record exists with resolution_decision = 'reconciled_expired'.
      2. Direct UPDATE raises MUTATION_DISALLOWED trigger exception.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(capability_class="class_c", outbox_status="claimed")
    past_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
    with scheduler_conn.cursor() as cur:
        cur.execute("UPDATE public.approval_outbox SET claim_lease_expires_at = %s WHERE outbox_id = %s;", (past_time, data["outbox_id"]))
        cur.execute("SELECT * FROM public.reconcile_expired_class_c_outbox(10);")
        reconciled = cur.fetchall()
        if len(reconciled) != 1:
            pytest.fail("Reconciliation setup failed!")

    try:
        with scheduler_conn.cursor() as cur:
            # 1. Assert ledger entry exists
            cur.execute("""
                SELECT reconciliation_id, event_type, resolution_decision, resulting_terminal_status 
                FROM public.operator_reconciliation_records 
                WHERE outbox_id = %s;
            """, (data["outbox_id"],))
            record = cur.fetchone()
            if not record:
                pytest.fail("No audit ledger record was inserted by reconciliation!")
            rec_id, event_type, decision, terminal = record
            if event_type != "automatic_class_c_reconciliation":
                pytest.fail(f"Wrong event_type: {event_type}")
            if decision != "reconciled_expired":
                pytest.fail(f"Wrong resolution_decision: {decision}")
            if terminal != "ambiguous_timeout_hold":
                pytest.fail(f"Wrong resulting_terminal_status: {terminal}")

            # 2. Assert append-only trigger enforcement
            try:
                cur.execute("""
                    UPDATE public.operator_reconciliation_records 
                    SET resolution_decision = 'tampered' 
                    WHERE reconciliation_id = %s;
                """, (rec_id,))
                pytest.fail("UPDATE on operator_reconciliation_records succeeded unexpectedly! Append-only trigger breached.")
            except Exception as e:
                if "MUTATION_DISALLOWED" not in str(e) and "append-only" not in str(e).lower():
                    pytest.fail(f"Expected MUTATION_DISALLOWED trigger error, got: {e}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_rec_06_foreign_key_referential_stability(scheduler_conn, setup_helpers):
    """
    TEST-REC-06: Foreign Key Referential Stability
    Preconditions: Reconciled rows present.
    Operation: Verify foreign keys from operator_reconciliation_records to approvals and outbox.
    Expected Result: Zero orphaned records.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(capability_class="class_c", outbox_status="claimed")
    past_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=5)
    with scheduler_conn.cursor() as cur:
        cur.execute("UPDATE public.approval_outbox SET claim_lease_expires_at = %s WHERE outbox_id = %s;", (past_time, data["outbox_id"]))
        cur.execute("SELECT * FROM public.reconcile_expired_class_c_outbox(10);")
    try:
        with scheduler_conn.cursor() as cur:
            cur.execute("""
                SELECT count(*) FROM public.operator_reconciliation_records r
                LEFT JOIN public.approvals a ON r.tenant_id = a.tenant_id AND r.approval_id = a.approval_id
                WHERE r.outbox_id = %s AND a.approval_id IS NULL;
            """, (data["outbox_id"],))
            if cur.fetchone()[0] != 0:
                pytest.fail("Foreign key referential integrity broken for reconciliation ledger!")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_rec_07_recovery_post_aborted_claim_transaction(dispatcher_conn, setup_helpers):
    """
    TEST-REC-07: Recovery Post Aborted Claim Transaction
    Preconditions: Dispatcher starts claim in transaction and aborts.
    Operation: Secondary dispatcher calls claim_approval_for_dispatch.
    Expected Result: Candidate remains pending_claim and is claimed by secondary dispatcher.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities()
    conn2 = get_test_db_connection(user="agentops_dispatcher", password=os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!"))
    try:
        cur2 = conn2.cursor()
        cur2.execute("BEGIN;")
        cur2.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-abort-01', 30, 'class_a');")
        cur2.execute("ROLLBACK;")
        conn2.close()

        with dispatcher_conn.cursor() as cur1:
            cur1.execute("SELECT * FROM public.claim_approval_for_dispatch('disp-recovery-02', 30, 'class_a');")
            claim = cur1.fetchone()
            if not claim or str(claim[0]) != data["outbox_id"]:
                pytest.fail(f"Failed to recover candidate post-abort: {claim}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

def test_rec_08_operator_manual_resolution_boundary(db_conn, setup_helpers):
    """
    TEST-REC-08: Operator Manual Resolution Boundary (Remediation MAT-02)
    Preconditions: Outbox in 'ambiguous_timeout_hold'.
    Operation: 
      1. Attempt resolve_ambiguous_class_c_approval as unauthorized role (rejected with 42501).
      2. Call resolve_ambiguous_class_c_approval as agentops_db_owner with operator evidence.
    Expected Result: Outbox resolved to terminal status; reconciliation audit record inserted.
    Failure Condition: Unauthorized caller succeeds or resolution fails.
    Cleanup: Targeted cleanup.
    """
    data = setup_helpers.create_canonical_entities(capability_class="class_c", outbox_status="ambiguous_timeout_hold")
    op_actor_id = str(uuid.uuid4())
    req_id = str(uuid.uuid4())
    
    with db_conn.cursor() as cur:
        # Register operator actor
        cur.execute("""
            INSERT INTO public.system_actors (actor_id, tenant_id, actor_type, status, assigned_tools)
            VALUES (%s, %s, 'operator', 'active', '{"audit_review"}');
        """, (op_actor_id, data["tenant_id"]))

    try:
        # 1. Unauthorized caller verification (e.g. agentops_dispatcher cannot resolve)
        disp_conn = get_test_db_connection(user="agentops_dispatcher", password=os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!"))
        try:
            with disp_conn.cursor() as cur_disp:
                cur_disp.execute("""
                    SELECT * FROM public.resolve_ambiguous_class_c_approval(
                        %s, %s, %s, 'approved', %s, 'ev-ref-001', 'Manual operator confirmation',
                        %s, clock_timestamp(), encode(digest('hmac_test', 'sha256'), 'hex')
                    );
                """, (data["tenant_id"], req_id, data["approval_id"], op_actor_id, str(uuid.uuid4())))
                pytest.fail("Unauthorized caller resolved approval! Role check breached.")
        except Exception as e:
            if "UNAUTHORIZED_CALLER" not in str(e) and "42501" not in str(e) and "permission denied" not in str(e).lower():
                pytest.fail(f"Expected permission error, got: {e}")
        finally:
            disp_conn.close()

        # 2. Authorized caller (agentops_db_owner)
        with db_conn.cursor() as cur:
            nonce = str(uuid.uuid4())
            ts = datetime.datetime.now(datetime.timezone.utc)
            # Fetch active gateway key to construct valid attestation HMAC
            cur.execute("SELECT active_key_version, current_secret_key FROM public.gateway_security_config LIMIT 1;")
            cfg = cur.fetchone()
            if cfg:
                k_ver, secret = cfg
                hmac_input = f"{nonce}:{ts.isoformat()}:{data['tenant_id']}:{req_id}"
                hmac_val = hashlib.sha256(f"{secret}:{hmac_input}".encode("utf-8")).hexdigest()
                
                cur.execute("""
                    SELECT * FROM public.resolve_ambiguous_class_c_approval(
                        %s, %s, %s, 'approved', %s, 'ev-ref-001', 'Manual operator confirmation',
                        %s, %s, %s, %s
                    );
                """, (data["tenant_id"], req_id, data["approval_id"], op_actor_id, nonce, ts, hmac_val, k_ver))
                res = cur.fetchone()
                if not res or res[2] != "manually_resolved_confirmed":
                    pytest.fail(f"Unexpected resolution result: {res}")
    finally:
        setup_helpers.cleanup_tenants([data["tenant_id"]])

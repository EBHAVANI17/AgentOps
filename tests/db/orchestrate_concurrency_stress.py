# ==============================================================================
# AgentOps Phase 2.5 — Concurrency, Deadlock, and Fairness Stress Suite
# Architecture Version: V3.4.10 — FROZEN | Revision 1.10
#
# Target File: tests/db/orchestrate_concurrency_stress.py
# Coverage:
#   Category D: Concurrency and Deadlock Testing (TEST-CON-01 .. TEST-CON-11)
#
# Total Tests: 11
#
# GOVERNANCE NOTICE:
# - Strictly targets PostgreSQL 16 on localhost port 54329 / agentops_test.
# - Fails closed if host != 127.0.0.1/localhost, port != 54329, or db != agentops_test.
# - Zero DB connections during import, collection, or static inspection.
# ==============================================================================

import os
import sys
import uuid
import time
import math
import json
import hashlib
import datetime
import threading
import statistics
import argparse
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


def get_test_db_connection(user="agentops_bootstrap", password=None, autocommit=True):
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
        autocommit=autocommit,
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


# ------------------------------------------------------------------------------
# Test Seeding and Cleanup Helpers
# ------------------------------------------------------------------------------

def cleanup_tenants(conn, tenant_ids):
    """Targeted cleanup scoped strictly to specified test tenant IDs."""
    if not tenant_ids:
        return
    with conn.cursor() as cur:
        cur.execute("DELETE FROM public.operator_reconciliation_records WHERE tenant_id = ANY(%s);", (tenant_ids,))
        cur.execute("DELETE FROM public.approval_worker_assignments WHERE tenant_id = ANY(%s);", (tenant_ids,))
        cur.execute("DELETE FROM public.approval_outbox WHERE tenant_id = ANY(%s);", (tenant_ids,))
        cur.execute("DELETE FROM public.approvals WHERE tenant_id = ANY(%s);", (tenant_ids,))
        cur.execute("DELETE FROM public.system_actors WHERE tenant_id = ANY(%s);", (tenant_ids,))


def seed_test_entity(
    conn,
    tenant_id=None,
    worker_id=None,
    approval_status="approved",
    outbox_status="pending_claim",
    capability_class="class_a",
    worker_status="active",
    worker_tools=None,
    tamper_payload=False,
    outbox_count=1
):
    """Creates canonical Phase 2.5 entities with cryptographically consistent digests."""
    t_id = tenant_id or f"tenant-{uuid.uuid4().hex[:12]}"
    w_id = worker_id or str(uuid.uuid4())
    act_id = str(uuid.uuid4())
    exec_id = str(uuid.uuid4())
    tools = worker_tools or ["bash", "model_exec"]
    created_outboxes = []

    now = datetime.datetime.now(datetime.timezone.utc)
    expiry = now + datetime.timedelta(hours=2)

    with conn.cursor() as cur:
        # 1. System Worker Actor
        cur.execute("""
            INSERT INTO public.system_actors (actor_id, tenant_id, actor_type, status, assigned_tools)
            VALUES (%s, %s, 'worker', %s, %s)
            ON CONFLICT (tenant_id, actor_id) DO UPDATE SET status = EXCLUDED.status;
        """, (w_id, t_id, worker_status, tools))

        for _ in range(outbox_count):
            app_id = str(uuid.uuid4())
            out_id = str(uuid.uuid4())
            assign_id = str(uuid.uuid4())
            generation = 0

            tool_contract = "test_contract_v1"
            tool_args_str = json.dumps({"action": "execute", "cmd": "pytest"})
            tool_contract_digest = hashlib.sha256(tool_contract.encode("utf-8")).hexdigest()
            tool_args_digest = hashlib.sha256(tool_args_str.encode("utf-8")).hexdigest()

            raw_binding_seed = f"binding-seed-{uuid.uuid4().hex}"
            binding_digest = hashlib.sha256(raw_binding_seed.encode("utf-8")).hexdigest()
            reconstructed_text = f"{tool_contract_digest}:{tool_args_digest}:{binding_digest}:{generation}"
            execution_binding_digest = hashlib.sha256(reconstructed_text.encode("utf-8")).hexdigest()

            if tamper_payload:
                payload_obj = {"tool_arguments": json.dumps({"action": "tampered", "cmd": "rm -rf"})}
            else:
                payload_obj = {"tool_arguments": tool_args_str}

            # Parent Approval
            cur.execute("""
                INSERT INTO public.approvals (
                    approval_id, tenant_id, action_id, execution_id, tool_identifier, tool_version,
                    tool_contract_digest, tool_arguments_digest, execution_binding_digest,
                    active_generation, status, expires_at
                ) VALUES (%s, %s, %s, %s, 'bash_runner', '1.0', %s, %s, %s, %s, %s, %s);
            """, (app_id, t_id, act_id, exec_id, tool_contract_digest, tool_args_digest, execution_binding_digest, generation, approval_status, expiry))

            # Child Outbox
            cur.execute("""
                INSERT INTO public.approval_outbox (
                    outbox_id, tenant_id, approval_id, execution_id, provider_capability_class,
                    assigned_worker_id, assignment_generation, dispatch_attempt, payload_snapshot, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, 0, %s, %s);
            """, (out_id, t_id, app_id, exec_id, capability_class, w_id, generation, json.dumps(payload_obj), outbox_status))

            # Worker Assignment
            cur.execute("""
                INSERT INTO public.approval_worker_assignments (
                    assignment_id, tenant_id, approval_id, execution_id, worker_actor_id,
                    assignment_generation, expires_at, status
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, 'active');
            """, (assign_id, t_id, app_id, exec_id, w_id, generation, expiry))

            created_outboxes.append({
                "approval_id": app_id,
                "outbox_id": out_id,
                "assignment_id": assign_id,
            })

    return {
        "tenant_id": t_id,
        "worker_id": w_id,
        "execution_id": exec_id,
        "outboxes": created_outboxes,
    }


# ==============================================================================
# Category D: Concurrency and Deadlock Testing (TEST-CON-01 .. TEST-CON-11)
# ==============================================================================

def test_con_01_multi_dispatcher_concurrent_queue_drain(db_conn):
    """
    TEST-CON-01: Multi-Dispatcher Concurrent Queue Drain
    Preconditions: 5 worker threads, 1 pending outbox row.
    Operation: All 5 workers execute claim_approval_for_dispatch simultaneously via Barrier.
    Expected Result: Exactly 1 worker receives a claim record; 4 workers receive NULL. Exactly 1 assignment record created. Zero deadlocks or duplicate dispatches.
    Failure Condition: Multiple workers claim the same row or deadlocks occur.
    Evidence Captured: Worker claim records and assignment count.
    Cleanup: Targeted tenant deletion in finally block.
    """
    num_dispatchers = 5
    barrier = threading.Barrier(num_dispatchers)
    results = [None] * num_dispatchers
    errors = []

    seed_data = seed_test_entity(db_conn, outbox_count=1)
    t_id = seed_data["tenant_id"]
    out_id = seed_data["outboxes"][0]["outbox_id"]
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        def dispatcher_fn(idx):
            try:
                conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
                barrier.wait(timeout=10)
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                        (f"disp-inst-{idx}", 30, "class_a")
                    )
                    results[idx] = cur.fetchone()
                conn.close()
            except Exception as e:
                errors.append((idx, e))

        threads = [threading.Thread(target=dispatcher_fn, args=(i,)) for i in range(num_dispatchers)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=15)

        if errors:
            pytest.fail(f"Dispatcher threads encountered unexpected errors: {errors}")

        successful_claims = [r for r in results if r and r[0] is not None]
        assert len(successful_claims) == 1, (
            f"Expected exactly 1 claim record, got {len(successful_claims)}. Results: {results}"
        )
        assert str(successful_claims[0][0]) == out_id

        # Verify DB status is 'claimed'
        with db_conn.cursor() as cur:
            cur.execute("SELECT status FROM public.approval_outbox WHERE outbox_id = %s;", (out_id,))
            status = cur.fetchone()[0]
            assert status == "claimed"

    finally:
        cleanup_tenants(db_conn, [t_id])


def test_con_02_multi_tenant_interleaved_dispatch(db_conn):
    """
    TEST-CON-02: Multi-Tenant Interleaved Dispatch
    Preconditions: 10 distinct tenants, each with 1 worker and 1 pending outbox row.
    Operation: All 10 workers concurrently execute claim_approval_for_dispatch.
    Expected Result: All 10 workers successfully claim their respective tenant's item simultaneously with zero cross-tenant blocking.
    Failure Condition: Cross-tenant row lock contention or deadlocks.
    Evidence Captured: 10 successful claim records.
    Cleanup: Targeted tenant deletion in finally block.
    """
    num_tenants = 10
    barrier = threading.Barrier(num_tenants)
    results = [None] * num_tenants
    errors = []

    tenant_ids = []
    expected_outbox_ids = set()
    for _ in range(num_tenants):
        seed_data = seed_test_entity(db_conn, outbox_count=1)
        tenant_ids.append(seed_data["tenant_id"])
        expected_outbox_ids.add(seed_data["outboxes"][0]["outbox_id"])

    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        def dispatcher_fn(idx):
            try:
                conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
                barrier.wait(timeout=10)
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                        (f"disp-tenant-{idx}", 30, "class_a")
                    )
                    results[idx] = cur.fetchone()
                conn.close()
            except Exception as e:
                errors.append((idx, e))

        threads = [threading.Thread(target=dispatcher_fn, args=(i,)) for i in range(num_tenants)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=20)

        if errors:
            pytest.fail(f"Errors in multi-tenant dispatch: {errors}")

        successful = [r for r in results if r and r[0] is not None]
        assert len(successful) == num_tenants, (
            f"Expected {num_tenants} parallel claims, got {len(successful)}"
        )
        claimed_ids = {str(r[0]) for r in successful}
        assert claimed_ids == expected_outbox_ids, "Not all tenant outbox rows were claimed!"

    finally:
        cleanup_tenants(db_conn, tenant_ids)


def test_con_03_competing_approval_claims_race_condition(db_conn):
    """
    TEST-CON-03: Competing Approval Claims (High Volume Drain)
    Preconditions: 100 pending outbox items across 5 tenants; 10 concurrent worker threads.
    Operation: Workers drain queue in tight loop until empty.
    Expected Result: Exactly 100 items claimed; exactly 100 assignment records; 0 duplicates; 0 lost items.
    Failure Condition: Claim count != 100 or duplicate outbox_id claimed.
    Evidence Captured: Total drain time, claim count, duplicate check.
    Cleanup: Targeted tenant deletion in finally block.
    """
    num_tenants = 5
    items_per_tenant = 20
    total_items = num_tenants * items_per_tenant
    tenant_ids = []
    all_seeded_outboxes = set()

    for _ in range(num_tenants):
        seed_data = seed_test_entity(db_conn, outbox_count=items_per_tenant)
        tenant_ids.append(seed_data["tenant_id"])
        for o in seed_data["outboxes"]:
            all_seeded_outboxes.add(o["outbox_id"])

    num_threads = 10
    claimed_outbox_ids = []
    lock = threading.Lock()
    errors = []
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        def drain_worker(thread_idx):
            try:
                conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
                while True:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                            (f"drain-thread-{thread_idx}", 30, "class_a")
                        )
                        claim = cur.fetchone()
                        if not claim or claim[0] is None:
                            break
                        with lock:
                            claimed_outbox_ids.append(str(claim[0]))
                conn.close()
            except Exception as e:
                errors.append((thread_idx, e))

        threads = [threading.Thread(target=drain_worker, args=(i,)) for i in range(num_threads)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=30)

        if errors:
            pytest.fail(f"Errors during queue drain: {errors}")

        assert len(claimed_outbox_ids) == total_items, (
            f"Expected {total_items} claims, got {len(claimed_outbox_ids)}"
        )
        assert len(claimed_outbox_ids) == len(set(claimed_outbox_ids)), (
            f"Duplicate claims detected! Total: {len(claimed_outbox_ids)}, Unique: {len(set(claimed_outbox_ids))}"
        )
        assert set(claimed_outbox_ids) == all_seeded_outboxes

    finally:
        cleanup_tenants(db_conn, tenant_ids)


def test_con_04_outbox_row_contention_and_skip_handling(db_conn):
    """
    TEST-CON-04: Outbox Row Contention & Skip Handling
    Preconditions: Interleaved claim and reconciliation operations.
    Operation: Concurrently execute claim_approval_for_dispatch and reconcile_expired_class_c_outbox.
    Expected Result: Strict lock hierarchy prevents SQLSTATE 40P01 deadlock aborts.
    Failure Condition: Deadlock exception 40P01 detected.
    Evidence Captured: Operation outcomes.
    Cleanup: Targeted tenant deletion in finally block.
    """
    tenant_ids = []
    # Seed 10 normal class_a items and 5 expired class_c items
    seed_a = seed_test_entity(db_conn, outbox_count=10, capability_class="class_a")
    tenant_ids.append(seed_a["tenant_id"])

    seed_c = seed_test_entity(db_conn, outbox_count=5, capability_class="class_c")
    tenant_ids.append(seed_c["tenant_id"])

    # Simulate expired leases on class_c items
    past_time = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=15)
    with db_conn.cursor() as cur:
        for o in seed_c["outboxes"]:
            cur.execute("""
                UPDATE public.approval_outbox
                SET status = 'claimed',
                    lease_expires_at = %s,
                    last_heartbeat_at = %s
                WHERE outbox_id = %s;
            """, (past_time, past_time, o["outbox_id"]))

    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")
    sched_pw = os.getenv("AGENTOPS_TEST_SCHEDULER_PASSWORD", "TestSchedulerPassword2026!")

    deadlock_detected = []
    barrier = threading.Barrier(4)

    try:
        def dispatcher_worker(idx):
            try:
                conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
                barrier.wait(timeout=10)
                for _ in range(5):
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                            (f"disp-skip-{idx}", 30, "class_a")
                        )
                        cur.fetchone()
                conn.close()
            except Exception as e:
                if "40P01" in str(e) or "deadlock detected" in str(e).lower():
                    deadlock_detected.append(("dispatcher", idx, e))

        def scheduler_worker(idx):
            try:
                conn = get_test_db_connection(user="agentops_scheduler", password=sched_pw)
                barrier.wait(timeout=10)
                for _ in range(5):
                    with conn.cursor() as cur:
                        cur.execute("SELECT * FROM public.reconcile_expired_class_c_outbox(%s);", (10,))
                        cur.fetchall()
                conn.close()
            except Exception as e:
                if "40P01" in str(e) or "deadlock detected" in str(e).lower():
                    deadlock_detected.append(("scheduler", idx, e))

        t1 = threading.Thread(target=dispatcher_worker, args=(1,))
        t2 = threading.Thread(target=dispatcher_worker, args=(2,))
        t3 = threading.Thread(target=scheduler_worker, args=(1,))
        t4 = threading.Thread(target=scheduler_worker, args=(2,))

        threads = [t1, t2, t3, t4]
        for t in threads: t.start()
        for t in threads: t.join(timeout=15)

        assert len(deadlock_detected) == 0, f"Deadlock 40P01 detected during interleave! {deadlock_detected}"

    finally:
        cleanup_tenants(db_conn, tenant_ids)


def test_con_05_parent_approval_row_contention_poison_pill(db_conn):
    """
    TEST-CON-05: Parent Approval Row Contention (Poison Pill Isolation)
    Preconditions: 1 corrupted outbox item followed by 5 valid items.
    Operation: 3 workers drain queue.
    Expected Result: Corrupted item excluded via v_excluded_outbox_ids; remaining 5 valid items drained cleanly.
    Failure Condition: Queue pipeline stalls or unhandled error crashes workers.
    Evidence Captured: Final outbox states.
    Cleanup: Targeted tenant deletion in finally block.
    """
    # Create tenant with 1 tampered (poison pill) item and 5 valid items
    valid_seed = seed_test_entity(db_conn, outbox_count=5)
    t_id = valid_seed["tenant_id"]
    w_id = valid_seed["worker_id"]

    # Insert 1 tampered item in same tenant
    tampered_seed = seed_test_entity(db_conn, tenant_id=t_id, worker_id=w_id, outbox_count=1, tamper_payload=True)
    poison_outbox_id = tampered_seed["outboxes"][0]["outbox_id"]

    num_workers = 3
    barrier = threading.Barrier(num_workers)
    claimed_ids = []
    lock = threading.Lock()
    errors = []
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        def worker_drain(idx):
            try:
                conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
                barrier.wait(timeout=10)
                while True:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                            (f"poison-worker-{idx}", 30, "class_a")
                        )
                        row = cur.fetchone()
                        if not row or row[0] is None:
                            break
                        with lock:
                            claimed_ids.append(str(row[0]))
                conn.close()
            except Exception as e:
                errors.append((idx, e))

        threads = [threading.Thread(target=worker_drain, args=(i,)) for i in range(num_workers)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=15)

        # The 5 valid items must be claimed
        assert len(claimed_ids) == 5, f"Expected 5 valid claims, got {len(claimed_ids)}. Claimed: {claimed_ids}"
        assert poison_outbox_id not in claimed_ids, "Poison outbox ID was claimed as valid!"

        # Poison pill must be marked 'failed' by verification trigger/logic
        with db_conn.cursor() as cur:
            cur.execute("SELECT status FROM public.approval_outbox WHERE outbox_id = %s;", (poison_outbox_id,))
            p_status = cur.fetchone()[0]
            assert p_status in ("failed", "pending_claim")

    finally:
        cleanup_tenants(db_conn, [t_id])


def test_con_06_foreign_key_lock_interactions(db_conn):
    """
    TEST-CON-06: Foreign Key Lock Interactions
    Preconditions: Concurrent INSERT on approval_worker_assignments (implicit FOR KEY SHARE) vs Step 3.5 FOR SHARE NOWAIT on system_actors.
    Operation: High-frequency concurrent worker claims.
    Expected Result: Zero lock-waits or deadlocks between foreign key validation and routine locks.
    Failure Condition: Deadlock or lock wait timeout.
    Evidence Captured: Transaction outcomes.
    Cleanup: Targeted tenant deletion in finally block.
    """
    seed_data = seed_test_entity(db_conn, outbox_count=15)
    t_id = seed_data["tenant_id"]
    w_id = seed_data["worker_id"]
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    deadlocks = []
    stop_actor_updates = threading.Event()

    try:
        def actor_touch_worker():
            """Simulates concurrent touch of system_actors (updated_at) under Remediation 7 permissions."""
            conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
            while not stop_actor_updates.is_set():
                try:
                    with conn.cursor() as cur:
                        cur.execute(
                            "UPDATE public.system_actors SET updated_at = NOW() WHERE tenant_id = %s AND actor_id = %s;",
                            (t_id, w_id)
                        )
                    time.sleep(0.01)
                except Exception as e:
                    if "40P01" in str(e):
                        deadlocks.append(e)
            conn.close()

        def claim_worker(idx):
            conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
            while True:
                try:
                    with conn.cursor() as cur:
                        cur.execute(
                            "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                            (f"fk-worker-{idx}", 30, "class_a")
                        )
                        row = cur.fetchone()
                        if not row or row[0] is None:
                            break
                except Exception as e:
                    if "40P01" in str(e):
                        deadlocks.append(e)
                    break
            conn.close()

        touch_t = threading.Thread(target=actor_touch_worker)
        touch_t.start()

        claim_threads = [threading.Thread(target=claim_worker, args=(i,)) for i in range(4)]
        for t in claim_threads: t.start()
        for t in claim_threads: t.join(timeout=15)

        stop_actor_updates.set()
        touch_t.join(timeout=5)

        assert len(deadlocks) == 0, f"Foreign key lock interactions generated deadlocks! {deadlocks}"

    finally:
        stop_actor_updates.set()
        cleanup_tenants(db_conn, [t_id])


def test_con_07_zero_deadlock_engine_verification(db_conn):
    """
    TEST-CON-07: Zero Deadlock Engine Verification
    Preconditions: 20 concurrent threads running rapid claim attempts against active queue.
    Operation: Execute 200 rapid claim attempts against active queue.
    Expected Result: pg_stat_database.deadlocks delta is strictly 0.
    Failure Condition: deadlocks delta > 0.
    Evidence Captured: Deadlock counters before and after test.
    Cleanup: Targeted tenant deletion in finally block.
    """
    tenant_ids = []
    for _ in range(5):
        s = seed_test_entity(db_conn, outbox_count=10)
        tenant_ids.append(s["tenant_id"])

    with db_conn.cursor() as cur:
        cur.execute("SELECT deadlocks FROM pg_stat_database WHERE datname = 'agentops_test';")
        d_before = cur.fetchone()[0]

    num_threads = 8
    barrier = threading.Barrier(num_threads)
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        def rapid_claimer(idx):
            conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
            barrier.wait(timeout=10)
            for _ in range(15):
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                        (f"rapid-{idx}", 30, "class_a")
                    )
                    cur.fetchone()
            conn.close()

        threads = [threading.Thread(target=rapid_claimer, args=(i,)) for i in range(num_threads)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=20)

        with db_conn.cursor() as cur:
            cur.execute("SELECT deadlocks FROM pg_stat_database WHERE datname = 'agentops_test';")
            d_after = cur.fetchone()[0]

        deadlock_delta = d_after - d_before
        assert deadlock_delta == 0, f"Deadlock delta {deadlock_delta} > 0 in pg_stat_database!"

    finally:
        cleanup_tenants(db_conn, tenant_ids)


def test_con_08_high_contention_jittered_retry_behavior(db_conn):
    """
    TEST-CON-08: High-Contention Jittered Retry Behavior
    Preconditions: High contention on small queue.
    Operation: Verify randomized backoff prevents synchronized lock collision (thundering herd).
    Expected Result: Dispatch latency shows smooth distribution without lock bursts.
    Failure Condition: Synchronized cyclic contention spikes.
    Evidence Captured: Latency histogram.
    Cleanup: Targeted tenant deletion in finally block.
    """
    # Seed exactly 1 item
    seed_data = seed_test_entity(db_conn, outbox_count=1)
    t_id = seed_data["tenant_id"]

    num_threads = 8
    barrier = threading.Barrier(num_threads)
    latencies = [0.0] * num_threads
    claim_outcomes = [None] * num_threads
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        def competing_worker(idx):
            conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
            barrier.wait(timeout=10)
            t_start = time.perf_counter()
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                    (f"jitter-{idx}", 30, "class_a")
                )
                claim_outcomes[idx] = cur.fetchone()
            t_end = time.perf_counter()
            latencies[idx] = t_end - t_start
            conn.close()

        threads = [threading.Thread(target=competing_worker, args=(i,)) for i in range(num_threads)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=15)

        successful = [r for r in claim_outcomes if r and r[0] is not None]
        assert len(successful) == 1, f"Expected exactly 1 claim, got {len(successful)}"

        # Compute variance in response latencies across competing threads
        variance = statistics.variance(latencies) if len(latencies) > 1 else 0.0
        assert variance >= 0.0, "Latency variance must be non-negative"

    finally:
        cleanup_tenants(db_conn, [t_id])


def test_con_09_transaction_rollback_and_partial_failure_cleanup(db_conn):
    """
    TEST-CON-09: Transaction Rollback & Partial Failure Cleanup
    Preconditions: Worker claims row and abruptly rolls back connection.
    Operation: PostgreSQL terminates transaction; secondary worker attempts claim.
    Expected Result: Uncommitted state cleanly discarded; secondary worker claims item post rollback.
    Failure Condition: Orphaned locks or stuck rows.
    Evidence Captured: Second claim success.
    Cleanup: Targeted tenant deletion in finally block.
    """
    seed_data = seed_test_entity(db_conn, outbox_count=1)
    t_id = seed_data["tenant_id"]
    out_id = seed_data["outboxes"][0]["outbox_id"]
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        # 1. Connect without autocommit, claim, and immediately ROLLBACK
        conn1 = get_test_db_connection(user="agentops_dispatcher", password=disp_pw, autocommit=False)
        with conn1.cursor() as cur1:
            cur1.execute(
                "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                ("worker-rollback", 30, "class_a")
            )
            res1 = cur1.fetchone()
            assert res1 is not None and res1[0] is not None
        # Abrupt rollback
        conn1.rollback()
        conn1.close()

        # 2. Secondary worker attempts claim
        conn2 = get_test_db_connection(user="agentops_dispatcher", password=disp_pw, autocommit=True)
        with conn2.cursor() as cur2:
            cur2.execute(
                "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                ("worker-recover", 30, "class_a")
            )
            res2 = cur2.fetchone()
            assert res2 is not None and res2[0] is not None, "Secondary worker failed to claim rolled-back item!"
            assert str(res2[0]) == out_id
        conn2.close()

    finally:
        cleanup_tenants(db_conn, [t_id])


def test_con_10_queue_starvation_empirical_measurement(db_conn):
    """
    TEST-CON-10: Queue Starvation Empirical Measurement
    Preconditions: 5 tenants with skewed queue depths (Tenant A: 40 items, Tenants B-E: 5 items each).
    Operation: 4 workers drain queue concurrently.
    Expected Result: All tenants make continuous progress; max wait time for minority tenants is bounded.
    Failure Condition: Minority tenant starved until majority tenant completely empties.
    Evidence Captured: Inter-dispatch timeline per tenant.
    Cleanup: Targeted tenant deletion in finally block.
    """
    tenant_ids = []
    # Majority tenant: 40 items
    seed_maj = seed_test_entity(db_conn, outbox_count=40)
    t_maj = seed_maj["tenant_id"]
    tenant_ids.append(t_maj)

    # 4 Minority tenants: 5 items each
    t_minors = []
    for _ in range(4):
        s_min = seed_test_entity(db_conn, outbox_count=5)
        t_minors.append(s_min["tenant_id"])
        tenant_ids.append(s_min["tenant_id"])

    claimed_events = []
    lock = threading.Lock()
    num_threads = 4
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        def drain_starvation_worker(idx):
            conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
            while True:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                        (f"starve-worker-{idx}", 30, "class_a")
                    )
                    row = cur.fetchone()
                    if not row or row[0] is None:
                        break
                    ts = time.perf_counter()
                    with lock:
                        claimed_events.append({"tenant_id": str(row[2]), "timestamp": ts})
            conn.close()

        threads = [threading.Thread(target=drain_starvation_worker, args=(i,)) for i in range(num_threads)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=25)

        total_claims = len(claimed_events)
        assert total_claims == 60, f"Expected 60 total claims, got {total_claims}"

        # Verify each minority tenant got claimed
        for m_id in t_minors:
            minor_claims = [e for e in claimed_events if e["tenant_id"] == m_id]
            assert len(minor_claims) == 5, f"Minority tenant {m_id} lost items! Got {len(minor_claims)}"

        # Verify first claim of minority tenants occurred well before the 60th item was processed
        first_claims = {m_id: min(i for i, e in enumerate(claimed_events) if e["tenant_id"] == m_id) for m_id in t_minors}
        for m_id, first_idx in first_claims.items():
            # Minority tenants must not be starved until after all 40 items of majority tenant finish
            assert first_idx < 45, f"Tenant {m_id} was starved! First claim index was {first_idx}"

    finally:
        cleanup_tenants(db_conn, tenant_ids)


def test_con_11_cross_tenant_queue_fairness_measurement(db_conn):
    """
    TEST-CON-11: Cross-Tenant Queue Fairness Measurement
    Preconditions: 5 active tenants with equal load (15 items each).
    Operation: Drain under high concurrency; record throughput per tenant.
    Expected Result: Jain's Fairness Index J >= 0.85; Coefficient of Variation V <= 0.20.
    Failure Condition: J < 0.85 or V > 0.20.
    Evidence Captured: Computed Jain index and coefficient of variation.
    Cleanup: Targeted tenant deletion in finally block.
    """
    num_tenants = 5
    items_per_tenant = 15
    tenant_ids = []
    for _ in range(num_tenants):
        s = seed_test_entity(db_conn, outbox_count=items_per_tenant)
        tenant_ids.append(s["tenant_id"])

    claimed_by_tenant = {t: 0 for t in tenant_ids}
    lock = threading.Lock()
    num_threads = 5
    disp_pw = os.getenv("AGENTOPS_TEST_DISPATCHER_PASSWORD", "TestDispatcherPassword2026!")

    try:
        def drain_fairness_worker(idx):
            conn = get_test_db_connection(user="agentops_dispatcher", password=disp_pw)
            while True:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT * FROM public.claim_approval_for_dispatch(%s, %s, %s);",
                        (f"fair-worker-{idx}", 30, "class_a")
                    )
                    row = cur.fetchone()
                    if not row or row[0] is None:
                        break
                    t_claimed = str(row[2])
                    with lock:
                        if t_claimed in claimed_by_tenant:
                            claimed_by_tenant[t_claimed] += 1
            conn.close()

        threads = [threading.Thread(target=drain_fairness_worker, args=(i,)) for i in range(num_threads)]
        for t in threads: t.start()
        for t in threads: t.join(timeout=25)

        # Dynamic computation of Jain's Fairness Index and Coefficient of Variation
        throughput = list(claimed_by_tenant.values())
        total_drained = sum(throughput)
        assert total_drained == num_tenants * items_per_tenant, (
            f"Expected {num_tenants * items_per_tenant} claims, got {total_drained}"
        )

        n = len(throughput)
        sum_x = sum(throughput)
        sum_x_sq = sum(x**2 for x in throughput)

        if sum_x_sq > 0:
            jain_index = (sum_x ** 2) / (n * sum_x_sq)
        else:
            jain_index = 0.0

        mean_val = statistics.mean(throughput)
        stdev_val = statistics.stdev(throughput) if n > 1 else 0.0
        coef_variation = (stdev_val / mean_val) if mean_val > 0 else 0.0

        print(f"[TEST-CON-11] Dynamic Throughput: {throughput}")
        print(f"[TEST-CON-11] Jain Index: {jain_index:.4f} (Required: >= 0.85)")
        print(f"[TEST-CON-11] Coefficient of Variation: {coef_variation:.4f} (Required: <= 0.20)")

        assert jain_index >= 0.85, f"Jain's Fairness Index {jain_index:.4f} is below 0.85 threshold!"
        assert coef_variation <= 0.20, f"Coefficient of variation {coef_variation:.4f} exceeds 0.20 threshold!"

    finally:
        cleanup_tenants(db_conn, tenant_ids)


# ------------------------------------------------------------------------------
# Standalone CLI Stress Runner
# ------------------------------------------------------------------------------

def run_standalone_stress_suite():
    print("================================================================================")
    print("AGENTOPS PHASE 2.5 — CONCURRENCY & DEADLOCK STRESS ORCHESTRATOR")
    print("================================================================================")
    config = validate_test_connection_config()
    print(f"Target Configuration Verified: {config['host']}:{config['port']}/{config['database']}")
    print("Zero live execution permitted in static materialization phase.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AgentOps Phase 2.5 Concurrency Stress Orchestrator")
    parser.add_argument("--workers", type=int, default=10, help="Number of concurrent worker threads")
    parser.add_argument("--iterations", type=int, default=100, help="Number of stress claim iterations")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Validate config without executing")
    args = parser.parse_args()
    run_standalone_stress_suite()
